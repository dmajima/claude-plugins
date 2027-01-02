#!/usr/bin/env python3
"""
convert.py - Markdown to self-contained HTML converter
Usage: python convert.py <input.md> [output.html] [--title TITLE] [--css-template PATH]

Dependencies: markdown, Pygments, Pillow
"""

import argparse
import base64
import html as html_lib
import io
import json
import mimetypes
import os
import re
import stat
import subprocess
import sys
import time
import urllib.request
import urllib.error
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))
try:
    from md_comments import replace_comments
finally:
    sys.path.pop(0)

if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

# Cap for remote fetches (mermaid SVG) to avoid memory-exhaustion from
# oversized responses.
MAX_REMOTE_BYTES = 20 * 1024 * 1024

# 画像圧縮: このサイズを超えるローカル画像は埋め込み前に圧縮する
IMAGE_COMPRESS_THRESHOLD = 200 * 1024  # 200 KB


def _trusted_repositories(given) -> dict:
    """Keep the safe.directory entries of the Git settings the caller passed in the environment.

    Hosts that run commands under a separate account (Codex on Windows) pass them this way, or Git
    refuses a repository that the user owns. Any other setting could run a command or change the answer.
    """
    count = given.get("GIT_CONFIG_COUNT", "")
    pairs = [(given.get(f"GIT_CONFIG_KEY_{i}", ""), given.get(f"GIT_CONFIG_VALUE_{i}"))
             for i in range(int(count) if re.fullmatch("[0-9]{1,3}", count) else 0)]
    values = [value for key, value in pairs if key.lower() == "safe.directory" and value is not None]
    kept = {"GIT_CONFIG_COUNT": str(len(values))} if values else {}
    for i, value in enumerate(values):
        kept.update({f"GIT_CONFIG_KEY_{i}": "safe.directory", f"GIT_CONFIG_VALUE_{i}": value})
    return kept


def check_local_output(output: Path) -> Optional[bool]:
    """Validate the actual local workspace, independent of cwd and Git overrides.

    Returns whether Git ignores the output and its folder, or None if there is nothing to ask
    Git about. Links and tracked files raise. An unignored output does not: the caller
    reports it, and the skill asks the user whether to add the rule.
    """
    def local_root(path: Path) -> Optional[Path]:
        for parent in path.parents:
            if parent.name.lower() == ".local" and parent.parent.name.lower() == ".agent":
                return parent.parent.parent
        return None

    absolute = Path(os.path.abspath(output))
    resolved = output.resolve()
    root = local_root(absolute)
    if not root and not local_root(resolved):
        return None  # Standalone CLI conversion outside the workspace.
    if not root or absolute != resolved:
        raise ValueError("Linked workspace output")
    for path in (absolute, *absolute.parents):
        try:
            info = path.lstat()
        except FileNotFoundError:
            if path == absolute:
                continue
            raise
        if (stat.S_ISLNK(info.st_mode)
                or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
                or (path == absolute and (info.st_nlink != 1 or not stat.S_ISREG(info.st_mode)))):
            raise ValueError("Linked workspace output")

    # A .git file (linked worktree) is just as significant as a .git directory.
    for parent in absolute.parents:
        try:
            (parent / ".git").lstat()
        except FileNotFoundError:
            continue
        if parent != root:
            raise ValueError("Expected .agent/.local/ at the Git root")
        break
    else:
        return None  # Explicitly selected non-Git project.

    # The project is untrusted: it must not supply the git executable (Windows searches
    # the current directory first), another index, or a remote to fetch missing objects from.
    os.environ["NoDefaultCurrentDirectoryInExePath"] = "1"
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(_trusted_repositories(os.environ))
    env.update(LC_ALL="C", GIT_ALLOW_PROTOCOL="none", GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0")

    def git(*args: str) -> "subprocess.CompletedProcess[bytes]":
        result = subprocess.run(
            ["git", "--no-optional-locks", "-C", str(root), "-c", "core.fsmonitor=false", *args],
            cwd=Path(__file__).resolve().parent, env=env,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10,
        )
        # Git may fail to read a part of the index, leave it out of the list and still return 0.
        if re.search(rb"^(?:error|fatal|BUG): ", result.stderr, re.MULTILINE):
            raise RuntimeError(f"git {args[0]} failed: {result.stderr.decode('utf-8', 'replace').strip()}")
        return result

    def read(*args: str) -> bytes:
        result = git(*args)
        result.check_returncode()
        return result.stdout

    top = read("rev-parse", "--show-toplevel").rstrip(b"\r\n").decode("utf-8")
    if not root.samefile(top):
        raise ValueError("Expected Git root")
    if read("ls-files", "-z", "--", ".agent/.local"):
        raise ValueError("Tracked files in .agent/.local/")
    # Ask about the folder and the file, like the shared scripts: a project can ignore only a part
    # of .agent/.local/, or take one kind of file back out. The answer lists the ignored ones.
    place = absolute.relative_to(root)
    ignored = git("check-ignore", "--no-index", "--", place.parent.as_posix() + "/", place.as_posix())
    if ignored.returncode not in (0, 1):
        ignored.check_returncode()
    return len(ignored.stdout.splitlines()) == 2


def has_background_in_init(diagram_code: str) -> bool:
    """Return True if the mermaid diagram code already specifies background in an init directive.
    例: %%{init: {'themeVariables': {'background': '#ffffff'}}}%%
    """
    pattern = re.compile(r'%%\{.*?%%', re.DOTALL)
    return any('background' in m.group().lower() for m in pattern.finditer(diagram_code))


def fetch_mermaid_svg(diagram_code: str, retries: int = 3, delay: float = 2.0) -> str:
    """Convert mermaid diagram to SVG via mermaid.ink API (with retry)."""
    mermaid_config = {"theme": "default"}
    # init ディレクティブで background が指定されていない場合は themeVariables で白背景を適用
    if not has_background_in_init(diagram_code):
        mermaid_config["themeVariables"] = {"background": "#ffffff"}
    graph_def = {"code": diagram_code, "mermaid": mermaid_config}
    encoded = base64.urlsafe_b64encode(json.dumps(graph_def).encode()).decode().rstrip("=")
    url = f"https://mermaid.ink/svg/{encoded}"
    last_err = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "convert-html/1.0"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                ctype = resp.headers.get("Content-Type", "")
                if ctype.partition(";")[0].strip().lower() != "image/svg+xml":
                    raise ValueError(f"unexpected Content-Type: {ctype}")
                data = resp.read(MAX_REMOTE_BYTES + 1)
                if len(data) > MAX_REMOTE_BYTES:
                    raise ValueError(
                        f"response exceeds {MAX_REMOTE_BYTES // (1024 * 1024)}MB cap"
                    )
                return data.decode("utf-8")
        except Exception as e:
            last_err = e
            if attempt < retries - 1:
                time.sleep(delay)
    return (
        f'<div class="mermaid-error">Mermaid変換エラー ({retries}回試行): '
        f"{html_lib.escape(str(last_err))}"
        f"<br><pre>{html_lib.escape(diagram_code)}</pre></div>"
    )


def compress_image_bytes(img_path: Path, mime: str) -> Optional[bytes]:
    """Return compressed image bytes using Pillow, or None if unavailable/unsupported.
    JPEG: re-encoded at quality=75 with optimize flag.
    PNG:  saved with optimize flag (lossless, but removes metadata).
    Other formats are not compressed.
    """
    try:
        from PIL import Image
    except ImportError:
        return None
    try:
        with Image.open(img_path) as img:
            buf = io.BytesIO()
            if mime == "image/jpeg":
                rgb = img.convert("RGB") if img.mode not in ("RGB", "L") else img
                rgb.save(buf, format="JPEG", quality=75, optimize=True)
            elif mime == "image/png":
                img.save(buf, format="PNG", optimize=True)
            else:
                return None
            return buf.getvalue()
    except Exception:
        return None


def _is_within(parent: Path, child: Path) -> bool:
    """Return True if `child` resolves to a path inside (or equal to) `parent`."""
    try:
        parent_r = parent.resolve()
        child_r = child.resolve()
    except OSError:
        return False
    return child_r == parent_r or parent_r in child_r.parents


def _is_external_path_ref(src: str) -> bool:
    """True for absolute / UNC / drive-anchored paths that must never be joined
    onto base_dir (they would escape it or trigger network filesystem lookups).
    """
    from pathlib import PurePosixPath, PureWindowsPath
    return bool(
        src.startswith(("\\\\", "//"))
        or PureWindowsPath(src).drive
        or PureWindowsPath(src).root
        or PurePosixPath(src).root
    )


# mimetypes does not know these modern formats on every supported Python.
_EXTRA_IMAGE_MIME = {".webp": "image/webp", ".avif": "image/avif"}


def embed_image(src: str, base_dir: Path) -> str:
    """Embed a local image as base64 data URI.
    Images over IMAGE_COMPRESS_THRESHOLD bytes are compressed before encoding.
    Returns original src if the image is remote, not found, or escapes base_dir.
    """
    if src.startswith("data:") or src.startswith("http://") or src.startswith("https://"):
        return src
    if _is_external_path_ref(src):
        # 絶対パス・UNC は base_dir 結合前に拒否（ファイルシステムに触れない）
        return src
    candidate = base_dir / src
    if candidate.is_file() and _is_within(base_dir, candidate):
        img_path = candidate
    else:
        # `src` が base_dir 外を指す場合は埋め込まずに元の src を返す
        return src
    mime, _ = mimetypes.guess_type(str(img_path))
    if not mime:
        mime = _EXTRA_IMAGE_MIME.get(img_path.suffix.lower(), "image/png")
    with open(img_path, "rb") as f:
        raw = f.read()
    if len(raw) > IMAGE_COMPRESS_THRESHOLD:
        compressed = compress_image_bytes(img_path, mime)
        if compressed:
            raw = compressed
    return f"data:{mime};base64,{base64.b64encode(raw).decode()}"


_CODE_FENCE_RE = re.compile(r"^(```+|~~~+)[^\n]*\n.*?^\1[ \t]*$", re.MULTILINE | re.DOTALL)


def shield_code_fences(md_text: str) -> tuple:
    """Replace fenced code blocks (except ```mermaid) with placeholder tokens.

    The raw-text preprocessors (strikethrough / task lists / inline-TOC removal /
    title extraction) use regexes that must never rewrite code content — e.g.
    `~~x~~` inside a shell sample, a `#` comment line, or a literal `## 目次`
    in a Markdown-about-Markdown document. Shield the fences first, run the
    preprocessors, then restore with restore_placeholders() before the real
    markdown conversion. Mermaid fences stay in place so
    process_mermaid_blocks() can find them afterwards.
    Returns (shielded_md_text, {placeholder: original_block}).
    """
    placeholders = {}
    counter = [0]

    def _shield(m):
        if m.group(0).startswith("```mermaid"):
            return m.group(0)
        counter[0] += 1
        key = f"CODEFENCE_PLACEHOLDER_{counter[0]}_END"
        placeholders[key] = m.group(0)
        return key

    return _CODE_FENCE_RE.sub(_shield, md_text), placeholders


def preprocess_strikethrough(md_text: str) -> str:
    """Convert ~~text~~ to <del>text</del> (GFM strikethrough, not in python-markdown)."""
    return re.sub(r"~~(.+?)~~", r"<del>\1</del>", md_text)


def preprocess_task_lists(md_text: str) -> str:
    """Convert GFM task list items (`- [ ]` / `- [x]`) into HTML checkbox markup.

    python-markdown's core list extension treats the literal "[ ]" as plain text,
    so we rewrite the list marker *inline* before markdown conversion.  The
    resulting list item is rendered as a real <li>, and the <input> tag inside
    it bubbles up through markdown unchanged because attribute-less HTML tags
    are passed through.  The ``.task-list-item`` class is added for CSS hooks
    (e.g. to remove the bullet marker and left-align with the checkbox).
    """
    def _sub(match: "re.Match[str]") -> str:
        indent, marker, state, rest = match.group(1), match.group(2), match.group(3), match.group(4) or ""
        checked = ' checked=""' if state.lower() == "x" else ""
        return (
            f'{indent}{marker} <span class="task-list-item">'
            f'<input type="checkbox" disabled{checked}> {rest}</span>'
        )

    # [^\S\n] is any blank but the line end: an item without text must not take in the next block.
    return re.sub(
        r"^([ \t]*)([-*+])[^\S\n]+\[([ xX])\](?:[^\S\n]+(.*))?$",
        _sub,
        md_text,
        flags=re.MULTILINE,
    )


def remove_inline_toc(md_text: str) -> str:
    """Remove hand-written TOC sections (## 目次 heading + content) from markdown body.
    These are replaced by the auto-generated right sidebar TOC.
    """
    # 「## 目次」見出しから次のH2見出しまで（またはファイル末尾まで）を削除
    return re.sub(
        r"^##[^\S\n]+目次[^\S\n]*\n.*?(?=^##\s|\Z)",
        "",
        md_text,
        flags=re.MULTILINE | re.DOTALL,
    )


def strip_toc_links(toc_html: str) -> str:
    """Remove <a href="..."> wrappers from TOC HTML, keeping text only."""
    return re.sub(r"<a[^>]+>(.*?)</a>", r"\1", toc_html, flags=re.DOTALL)


def postprocess_svg(svg: str, background: Optional[str] = "#ffffff") -> str:
    """Post-process mermaid SVG to prevent text clipping and apply background color.

    mermaid.ink が返す SVG には以下の問題がある:

    1. テキストが foreignObject に収まらずクリップされる（特に ER 図・日本語ラベル）
       原因: SVG 内部の <style> が高 specificity の ID セレクタ
             (#mermaid-svg { font-size: 16px }) でフォントを指定しており、
             さらに <div> の inline style に line-height: 1.5 が設定されている。
             16px × 1.5 = 24px が foreignObject の height="21"～"24" をぴったり
             埋めるか超え、日本語フォントの大きなメトリクスで溢れる。
             外部 CSS (.mermaid-figure svg { font-size: 14px }) では
             ID セレクタ (specificity 1,0,0) に負けて効果がない。
       対策: SVG 末尾に <style> ブロックを直接注入し、!important で
             foreignObject 内 div のフォントサイズと行高を上書きする。
             また overflow:visible を設定して万が一の場合も可視化する。

    2. viewBox の宣言寸法が実コンテンツより小さくエッジ付近でクリップされる
       対策: viewBox に PAD px のパディングを加えてコンテンツを収める。

    3. ルート SVG に背景色がない（透過）
       原因: themeVariables.background は mermaid.ink の SVG 出力に反映されない。
             SVG 内部 CSS のテーマ変数として設定されるが、背景矩形は挿入されない。
       対策: 拡張後の viewBox 全体をカバーする <rect fill="..."/> を SVG 先頭に直接注入する。
             background=None を指定した場合（元の図に背景指定がある場合など）は注入しない。
    """
    PAD = 40

    # 1. Expand viewBox
    def expand_viewbox(m):
        try:
            x = float(m.group(1))
            y = float(m.group(2))
            w = float(m.group(3))
            h = float(m.group(4))
            return (
                f'viewBox="{x - PAD} {y - PAD} '
                f'{w + PAD * 2} {h + PAD * 2}"'
            )
        except ValueError:
            return m.group(0)

    svg = re.sub(
        r'viewBox="([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)"',
        expand_viewbox,
        svg,
        count=1,
    )

    # 2. Set overflow="visible" on root <svg> (remove existing attr first)
    svg = re.sub(r'\s+overflow="[^"]*"', '', svg, count=1)
    svg = re.sub(r'(<svg\b)', r'\1 overflow="visible"', svg, count=1)

    # 3. Inject CSS to fix foreignObject text clipping.
    #    - overflow:visible  : foreignObject 外へのはみ出しを許可（安全網）
    #    - font-size:14px    : #mermaid-svg の ID セレクタ(1,0,0) を !important で上書き
    #    - line-height:1.2   : div の inline style line-height:1.5 を !important で上書き
    #      → 14px × 1.2 = 16.8px < foreignObject height="21" を確実に下回る
    FO_CSS = (
        "#mermaid-svg foreignObject{"
        "overflow:visible!important;"
        "}"
        "#mermaid-svg foreignObject>div,"
        "#mermaid-svg foreignObject>div>span,"
        "#mermaid-svg foreignObject p{"
        "font-size:14px!important;"
        "line-height:1.2!important;"
        "}"
    )
    svg = svg.replace("</svg>", f"<style>{FO_CSS}</style></svg>", 1)

    # 4. Inject background rect.
    #    themeVariables.background は mermaid.ink の SVG 出力に反映されないため、
    #    viewBox（拡張済み）全体をカバーする <rect> を SVG の先頭要素として直接挿入する。
    if background:
        vb_match = re.search(
            r'viewBox="([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)"', svg
        )
        if vb_match:
            vx, vy, vw, vh = vb_match.groups()
            bg_rect = (
                f'<rect x="{vx}" y="{vy}" width="{vw}" height="{vh}"'
                f' fill="{background}"/>'
            )
            svg = re.sub(
                r'(<svg\b[^>]*>)',
                lambda m: m.group(1) + bg_rect,
                svg,
                count=1,
            )

    return svg


def wrap_tables(html: str) -> str:
    """Wrap <table> elements in a scrollable container div.

    Using display:block on <table> overrides the browser's table layout engine,
    causing the first column to be laid out at min-content width (width of the
    longest single word) rather than the natural content width.  Wrapping with
    a div and keeping the table as display:table restores correct column widths
    while still enabling horizontal scrolling for wide tables.
    """
    return re.sub(
        r'(<table\b[^>]*>.*?</table>)',
        r'<div class="table-scroll">\1</div>',
        html,
        flags=re.DOTALL,
    )


def normalize_mermaid_newlines(code: str) -> str:
    """Replace literal \\n in mermaid node labels with <br/> for correct rendering.
    mermaid.ink does not always interpret \\n as a line break; <br/> is more reliable.
    """
    return code.replace('\\n', '<br/>')


MERMAID_BLOCK = re.compile(r"```mermaid\s*\n(.*?)```", re.DOTALL)


def process_mermaid_blocks(md_text: str) -> tuple:
    """
    Extract mermaid code blocks from Markdown, replace with placeholders.
    Returns modified md_text and a dict of {placeholder: svg_html}.
    """
    placeholders = {}
    counter = [0]

    def replace_mermaid(m):
        code = normalize_mermaid_newlines(m.group(1).strip())
        counter[0] += 1
        key = f"MERMAID_PLACEHOLDER_{counter[0]}_END"
        svg = fetch_mermaid_svg(code)
        # BOM・先頭空白を除いた先頭がSVG/XML宣言で始まることを厳格チェック
        svg_stripped = svg.lstrip("\ufeff").lstrip()
        if svg_stripped.startswith("<svg") or svg_stripped.startswith("<?xml"):
            # init ディレクティブに background が指定されている場合は注入しない
            background = None if has_background_in_init(code) else "#ffffff"
            svg = postprocess_svg(svg, background=background)
            placeholders[key] = f'<div class="mermaid-figure">{svg}</div>'
        else:
            placeholders[key] = svg
        return f"\n\n{key}\n\n"

    md_text = MERMAID_BLOCK.sub(replace_mermaid, md_text)
    return md_text, placeholders


def restore_placeholders(html: str, placeholders: dict) -> str:
    """Replace placeholder strings with their SVG content in the final HTML."""
    for key, value in placeholders.items():
        html = html.replace(f"<p>{key}</p>", value)
        html = html.replace(key, value)
    return html


_TAG_RE = re.compile(r"""<[A-Za-z](?:[^<>"']++|"[^"]*"|'[^']*')*+>""")
_TAG_SRC_RE = re.compile(r"""src="([^"]+)"|"[^"]*"|'[^']*'""")


def embed_images_in_html(html: str, base_dir: Path) -> str:
    """Find all <img src="..."> and embed local images as base64.
    Text and code that show a src="..." stay as written.
    """
    def replace_src(m):
        return f'src="{embed_image(m.group(1), base_dir)}"' if m.group(1) else m.group()

    return _TAG_RE.sub(lambda tag: _TAG_SRC_RE.sub(replace_src, tag.group()), html)


def get_pygments_css() -> str:
    """Generate Pygments syntax highlight CSS."""
    try:
        from pygments.formatters import HtmlFormatter
        formatter = HtmlFormatter(style="friendly")
        return formatter.get_style_defs(".highlight")
    except ImportError:
        return ""


def read_css_template(css_path: Path) -> str:
    """Read the CSS template file."""
    if css_path.exists():
        return css_path.read_text(encoding="utf-8")
    return ""


def read_js_asset(js_path: Path) -> str:
    """Read a JS asset file."""
    if js_path.exists():
        return js_path.read_text(encoding="utf-8")
    return ""


def load_js_features(js_dir: Path) -> list:
    """Load available JS features from features.json in the JS assets directory.
    Returns a list of dicts: [{"file": "...", "name": "...", "description": "..."}]
    """
    manifest_path = js_dir / "features.json"
    if not manifest_path.exists():
        return []
    with open(manifest_path, encoding="utf-8") as f:
        data = json.load(f)
    return data.get("features", [])


def combine_js_assets(js_dir: Path, selected_files: list) -> str:
    """Read and concatenate selected JS feature files in order.
    Each file is wrapped with a comment header for traceability.
    Filenames containing path separators or `..` are rejected to prevent
    traversal outside js_dir.
    Returns a single JS string safe to embed in <script> tags.
    """
    parts = []
    for filename in selected_files:
        # ファイル名に `/`・`\`・`..` が含まれる場合は拒否（パストラバーサル対策）
        if "/" in filename or "\\" in filename or filename == ".." or filename.startswith(".."):
            print(f"Warning: invalid JS feature filename rejected: {filename}", file=sys.stderr)
            continue
        js_path = js_dir / filename
        if not _is_within(js_dir, js_path):
            print(f"Warning: JS feature path escapes assets dir: {filename}", file=sys.stderr)
            continue
        content = read_js_asset(js_path)
        if content:
            parts.append(f"/* --- {filename} --- */\n{content}")
        else:
            print(f"Warning: JS feature file not found: {js_path}", file=sys.stderr)
    return "\n\n".join(parts)


# One CSS token (CSS Syntax Level 3). Only these five characters are CSS whitespace;
# other Unicode spaces belong to names. A name keeps the space that ends a hex escape.
# The possessive repeats (++ and *+) keep no way back, so an embedded font of several
# megabytes does not cost hundreds of times its size in memory.
_CSS_TOKEN = re.compile(
    r"""(?P<space>[ \t\r\n\f]+)
    | (?P<comment>/\*.*?\*/)
    | (?P<string>"(?:[^"\\\r\n\f]++|\\(?:\r\n|.))*+" | '(?:[^'\\\r\n\f]++|\\(?:\r\n|.))*+')
    | (?P<name>(?:[0-9A-Za-z_-]++ | [^\x00-\x7f]++
        | \\(?:[0-9A-Fa-f]{1,6}(?:\r\n|[ \t\r\n\f])? | [^\r\n\f0-9A-Fa-f]))++)
    | (?P<mark>[{};])
    | (?P<other>[^"'\\])""",
    re.DOTALL | re.VERBOSE,
)
_CSS_QUOTED_URL = re.compile(r"""\([ \t\r\n\f]*["']""")
_CSS_RAW_URL = re.compile(r"\((?:[^\\)]++|\\.)*+\)", re.DOTALL)
_LICENSE_COMMENT = re.compile(r"^/\*!|@license|@preserve|licen[cs]e|copyright|\(c\)|©|ライセンス|著作権", re.IGNORECASE)


def minify_css(css: str) -> str:
    """Drop comments and shrink whitespace. Strings, url(), escapes, custom property values and
    license comments stay as written.

    Spaces inside other values and in selectors shrink to one, because calc() and combinators
    need it. They disappear only next to a brace or a semicolon. Source that cannot be read to
    the end (an open string, comment or url) is returned unchanged.
    """
    out = []
    pos = 0
    gap = False  # Whitespace since the last token.
    cut = False  # A dropped comment since the last token.
    depth = None  # Open brackets in a custom property value, or None outside of one.
    while pos < len(css):
        token = _CSS_TOKEN.match(css, pos)
        if not token or (token.lastgroup == "other" and css.startswith("/*", pos)):
            return css
        kind, text, pos = token.lastgroup, token.group(), token.end()
        if kind == "name" and css.startswith("(", pos):
            if "\\" in text:
                return css  # An escaped name can still spell url.
            if text.lower() == "url" and not _CSS_QUOTED_URL.match(css, pos):
                raw = _CSS_RAW_URL.match(css, pos)
                if not raw:
                    return css
                text, pos = text + raw.group(), raw.end()
        if depth == 0 and text in (";", "}", ")", "]"):
            depth = None
        if depth is not None:  # Scripts can read this value back, spaces included.
            depth += (text in ("(", "[", "{")) - (text in (")", "]", "}"))
            out.append(text)
            continue
        if kind == "space":
            gap = True
            continue
        if kind == "comment" and not _LICENSE_COMMENT.search(text):
            cut = True
            continue
        if text == ":" and out and out[-1].startswith("--"):
            depth = 0
        if out and (gap or cut) and kind != "mark" and out[-1] not in ("{", "}", ";"):
            out.append(" " if gap else "/**/")  # Two tokens must not become one.
        out.append(text)
        gap = cut = False
    return "".join(out)


def minify_js(js: str) -> str:
    """Drop indentation, trailing blanks and empty lines. Comments and line breaks stay.

    A line break can sit inside a literal only as part of a template literal or after a
    backslash. Without either of them, every line starts and ends outside the literals, so this
    cannot change a value. Source with either of them is returned unchanged.
    """
    if "`" in js or re.search(r"\\[\r\n]", js):
        return js
    lines = (line.strip(" \t\r") for line in js.split("\n"))
    return "\n".join(line for line in lines if line)


def read_html_template(template_path: Path) -> str:
    """Read the HTML template file."""
    if template_path.exists():
        return template_path.read_text(encoding="utf-8")
    return ""


def render_html_template(template: str, **kwargs) -> str:
    """Replace {{PLACEHOLDER}} markers in template with provided values.
    Placeholders absent from the template are silently skipped —
    intentional removal by the user is preserved.
    One pass: a marker spelled out in a value (in a document about templates) stays text.
    """
    return re.sub(r"\{\{(\w+)\}\}", lambda m: kwargs.get(m.group(1), m.group(0)), template)


def strip_html_comments(html: str) -> str:
    """Remove all HTML comments (<!-- ... -->).
    Template files use comments for placeholder documentation, and documents for notes to
    their authors; these must not appear in the generated HTML delivered to end users.
    """
    return re.sub(r"<!--.*?-->", "", html, flags=re.DOTALL)


def escape_end_tag(source: str, tag: str) -> str:
    """Keep a script or style element open until its real end tag.

    HTML closes the element at the first </script or </style, even inside a string or a comment.
    The backslash does not change what a string, a regular expression or a url() means.
    """
    return re.sub(f"</(?={tag})", r"<\\/", source, flags=re.IGNORECASE)


def convert_markdown_to_html(md_text: str) -> tuple:
    """Convert markdown to HTML using python-markdown with extensions."""
    import markdown
    extensions = [
        "tables",
        "fenced_code",
        "codehilite",
        "toc",
        "sane_lists",
    ]
    extension_configs = {
        "codehilite": {
            "css_class": "highlight",
            "linenums": False,
            "guess_lang": False,
        },
        "toc": {
            # H1はdoc-titleとして別途表示するため目次から除外
            "toc_depth": "2-6",
            # titleはCSSの::beforeで表示するため設定しない
        },
    }
    md = markdown.Markdown(extensions=extensions, extension_configs=extension_configs)
    body_html = md.convert(md_text)
    toc_html = md.toc if md.toc_tokens else ""
    return body_html, toc_html


def remove_first_h1(html: str) -> str:
    """Remove the first <h1>...</h1> from body HTML (shown separately as doc-title)."""
    return re.sub(r"<h1[^>]*>.*?</h1>", "", html, count=1, flags=re.DOTALL)


def extract_title_from_md(md_text: str) -> str:
    """Extract first H1 heading from markdown as document title. It can be without text."""
    m = re.search(r"^#(?:[^\S\n]+(.*))?$", md_text, re.MULTILINE)
    if m:
        return (m.group(1) or "").strip()
    return "Document"


def build_html(
    title: str,
    toc_html: str,
    body_html: str,
    css: str,
    pygments_css: str,
    combined_js: str,
    html_template: str,
) -> str:
    """Assemble the final self-contained HTML document using the external template."""
    toc_section = ""
    if toc_html and toc_html.strip():
        toc_section = f'<aside id="toc-sidebar">{toc_html}</aside>'

    js_block = f"<script>{escape_end_tag(combined_js, 'script')}</script>" if combined_js.strip() else ""

    # Drop the comments of each part before joining them. The template's comments name the
    # placeholders, so a value with "-->" in it would end them early and spill the rest,
    # including the word <script>, into the page. The title is still Markdown: its code stays.
    title = replace_comments(title, "")
    toc_section, body_html = map(strip_html_comments, (toc_section, body_html))
    return render_html_template(
        strip_html_comments(html_template),
        # Markdown turns an unclosed comment in the body into text. The title is taken as written.
        TITLE=title.replace("<!--", "&lt;!--"),
        CSS=escape_end_tag(css, "style"),
        PYGMENTS_CSS=pygments_css,
        TOC_SIDEBAR=toc_section,
        BODY_HTML=body_html,
        JS_BLOCK=js_block,
    )


def main():
    parser = argparse.ArgumentParser(description="Convert Markdown to self-contained HTML")
    parser.add_argument("input", help="Input .md file path")
    parser.add_argument("output", nargs="?", help="Output .html file path")
    parser.add_argument("--title", help="Document title (default: extracted from first H1)")
    rendering = parser.add_mutually_exclusive_group()
    rendering.add_argument("--allow-mermaid-upload", action="store_false", dest="offline",
                           help="Allow external Mermaid rendering only with explicit approval")
    rendering.add_argument("--offline", action="store_true", default=True,
                        help="Reject Mermaid before upload and omit the template's Google Fonts import")
    parser.add_argument("--no-clobber", action="store_true",
                        help="Create a new HTML file only, failing if the path already exists")
    parser.add_argument(
        "--css-template",
        help=(
            "Path to CSS template file. Default resolution order: "
            "skill-level assets/css/template.css (override), then plugin-level "
            "assets/css/template.css (shared)."
        ),
    )
    parser.add_argument(
        "--js-features",
        help="Comma-separated JS feature filenames to include (default: all features in features.json). "
             "Example: --js-features lightbox.js,other.js",
    )
    parser.add_argument(
        "--html-template",
        help=(
            "Path to HTML skeleton template file. Default resolution order: "
            "skill-level assets/html/template.html (override), then plugin-level "
            "assets/html/template.html (shared)."
        ),
    )
    args = parser.parse_args()

    input_path = Path(args.input)
    if not input_path.exists():
        print(f"Error: Input file not found: {input_path}", file=sys.stderr)
        sys.exit(1)

    output_path = Path(args.output) if args.output else input_path.with_suffix(".html")

    def validate_output() -> Optional[bool]:
        try:
            return check_local_output(output_path)
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
            parser.error(f"Cannot verify .agent/.local/ workspace: {exc}")

    if validate_output() is False:
        # A folder made without a task ID (no-id-...) is used as it is: .gitignore stays unchanged.
        kept = re.search(r"/\.agent/\.local/work/no-id-[^/]+/", output_path.resolve().as_posix(), re.IGNORECASE)
        advice = ("Tell the user that the folder shows up as untracked." if kept
                  else "Ask the user whether to add /.agent/.local/ to .gitignore.")
        print(f"Warning: the output folder is not ignored by Git (ignored: false). Converting anyway. {advice}",
              file=sys.stderr)

    # Path(__file__) = <plugin_root>/scripts/convert-html/convert.py
    plugin_root = Path(__file__).resolve().parents[2]
    skill_root = plugin_root / "skills" / "doc-convert-html"

    def _resolve_asset(relative_path: str) -> Path:
        """Return the first existing path for ``relative_path``.

        Search order: skill-level override, then plugin-level shared asset.
        Falls back to the plugin-level path even if it does not exist, so the
        downstream error message includes the shared location.
        """
        for base in (skill_root, plugin_root):
            candidate = base / relative_path
            if candidate.exists():
                return candidate
        return plugin_root / relative_path

    if args.css_template:
        css_template_path = Path(args.css_template)
    else:
        css_template_path = _resolve_asset("assets/css/template.css")

    if args.html_template:
        html_template_path = Path(args.html_template)
    else:
        html_template_path = _resolve_asset("assets/html/template.html")

    # コメントは、読み取りの前に除く。中身の「# 見出し」が題名に、縦棒が表の区切りに、空行がコメントの終わりにならないようにする。
    # 行の頭のコメントだけは、段落や一覧の分かれ方が変わらないように、中身の無いコメントを残す（最後に消える）。
    # 行の途中には残さない。画像の代わりの文や title の中では、文字として出てしまうため。
    # 元のテキストをタイトル抽出用に保持
    original_md = replace_comments(input_path.read_text(encoding="utf-8"), "<!-- -->", "")
    md_text = original_md

    # Step 0: JSフィーチャー確認（目次有効/無効の判定）
    # toc-toggle.js が選択フィーチャーに含まれる場合のみ目次を出力する
    js_dir = skill_root / "assets" / "js"
    features = load_js_features(js_dir)
    if args.js_features is not None:
        selected_js = [f.strip() for f in args.js_features.split(",") if f.strip()]
    else:
        selected_js = [f["file"] for f in features]
    toc_enabled = "toc-toggle.js" in selected_js

    # Step 1: コードフェンスを退避（mermaid 以外。生テキスト前処理からコード内容を保護）
    md_text, fence_map = shield_code_fences(md_text)

    # Step 1b: 前処理（打ち消し線・GFM タスクリスト）
    md_text = preprocess_strikethrough(md_text)
    md_text = preprocess_task_lists(md_text)

    # Step 2: 手書き目次セクション（## 目次）を削除（目次機能が有効な場合のみ）
    if toc_enabled:
        md_text = remove_inline_toc(md_text)

    # Step 2b: コードフェンスを復元（markdown 変換には元のフェンスを渡す）
    md_text = restore_placeholders(md_text, fence_map)

    # Step 3: Mermaidブロックを先に処理（APIコール）
    if args.offline and MERMAID_BLOCK.search(md_text):
        parser.error("Mermaid requires external rendering. No diagram sent in offline mode.")
    md_text_processed, mermaid_map = process_mermaid_blocks(md_text)

    # Step 4: Markdown → HTML変換
    body_html, toc_html = convert_markdown_to_html(md_text_processed)

    # Step 5: MermaidのSVGを復元
    body_html = restore_placeholders(body_html, mermaid_map)

    # Step 6: ローカル画像をbase64埋め込み
    body_html = embed_images_in_html(body_html, input_path.parent)

    # Step 6b: テーブルを横スクロールラッパーで囲む（列幅の自然計算を維持）
    body_html = wrap_tables(body_html)

    # Step 7: H1はdoc-titleで表示するためbodyから除去
    body_html = remove_first_h1(body_html)

    # Step 8: タイトル決定（前処理前の元テキストから取得。フェンス内の # 行は対象外）
    shielded_original, _ = shield_code_fences(original_md)
    title = args.title or extract_title_from_md(shielded_original)

    # Step 9: 目次処理（目次機能が無効な場合は出力しない。リンクは保持して該当箇所へジャンプ可能にする）
    if not toc_enabled:
        toc_html = ""

    # Step 10: CSS読み込み
    css = read_css_template(css_template_path)
    if args.offline:
        # Keep the template's local font stack. Custom CSS and raw HTML are trusted input.
        css = re.sub(
            r"""(?im)^[ \t]*@import\s+url\(['"]https://fonts\.googleapis\.com/[^'"]+['"]\);[ \t]*$""",
            "", css,
        )
    if not css:
        # An unstyled page would be silently broken output; fail like the
        # HTML-template case instead of continuing with an empty stylesheet.
        print(f"Error: CSS template is empty or not found at {css_template_path}", file=sys.stderr)
        sys.exit(1)

    # Step 11: Pygments CSS
    pygments_css = get_pygments_css()

    # Step 11a: CSS minify（テンプレートCSS + Pygments CSS）
    css = minify_css(css)
    pygments_css = minify_css(pygments_css)

    # Step 12: JSフィーチャー結合（フィーチャー選択は Step 0 で確定済み）
    combined_js = combine_js_assets(js_dir, selected_js)

    # Step 12a: JS minify
    combined_js = minify_js(combined_js)

    # Step 13: HTMLテンプレート読み込み
    html_template = read_html_template(html_template_path)
    if not html_template:
        print(f"Error: HTML template not found at {html_template_path}", file=sys.stderr)
        sys.exit(1)

    # Step 14: HTML生成・出力
    html = build_html(title, toc_html, body_html, css, pygments_css, combined_js, html_template)
    validate_output()
    try:
        with output_path.open("x" if args.no_clobber else "w", encoding="utf-8", newline="\n") as output:
            output.write(html)
    except FileExistsError:
        parser.error(f"Output already exists: {output_path}")
    print(f"Generated: {output_path}")


if __name__ == "__main__":
    main()
