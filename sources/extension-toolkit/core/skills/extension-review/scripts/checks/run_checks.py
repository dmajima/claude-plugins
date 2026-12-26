#!/usr/bin/env python3
"""run_checks.py - extension-review 機械チェック一括実行スクリプト

automated-checks.md に列挙された全機械チェックを実施し、結果を JSON ファイルに出力する。
新構成（sources/・client-adapters/・distributions/）と旧構成（plugins/<名前>/）を置き場で見分け、それぞれの規則を当てる。
新構成の規格・分類・リンク・生成差分・版・公開範囲・フックの登録の形は、生成器の validate が見る。ここでは見ず、not_checked に残す。

設計上の重要原則:
- 標準出力には進捗のみ、検査結果は --output の UTF-8 JSON に記録する。
- 終了コード 0 は処理完了を表す。検出数、未実施とその理由は JSON で確認する。
- detail フィールドには CWE-532 対策で `mask_preview()` を通した行プレビューを格納し、
  生のシークレット値が混入しても露出しないようにする。

呼び出し方:
    python run_checks.py --target <レビュー対象パス> --output <結果JSONファイルパス> [--scope-root <スコープルート>]

引数:
    --target      レビュー対象のディレクトリまたはファイル（必須）。sources/<名前>/core、distributions/<配布先>/<名前>、
                  plugins/<名前>、リポジトリのルート、その中のディレクトリやファイルのどれでもよい
    --output      検査結果を書き出す JSON ファイルパス（必須）
    --base        旧構成の版比較の基準。省略時は origin/main、main の順に検索
    --scope-root  パストラバーサル防止のため target がこの配下にあることを保証する基準ディレクトリ
                  （省略時は target 自身を scope-root とする）。新構成の正本を渡すときにリポジトリのルートを
                  指定すると、同じプラグインのアダプターも合わせて検査する

出力（JSON ファイル）:
    {
      "target": "...",
      "scope_root": "...",
      "packages": [{"path": "...", "layout": "legacy|source|adapter|output|shared"}],
      "not_checked": [{"what": "...", "reason": "..."}],
      "counts": {...},
      "checks": [{"name": "...", "status": "ok|findings|skipped|error", "issue_count": N}],
      "version_check": {...},
      "issue_count": N,
      "by_severity": {"Critical": n, "High": n, "Medium": n, "Low": n},
      "issues": [
        {"severity": "...", "item": "...", "file": "...", "line": null, "detail": "..."}
      ]
    }

依存:
    PyYAML (requirements.txt 参照)
"""

from __future__ import annotations

import argparse
import ast
import functools
import json
import os
import pathlib
import re
import subprocess
import sys
from typing import Any, Iterator, NamedTuple

try:
    import tomllib
except ImportError:  # TOML を含まない旧環境でも既存の検査を継続する
    tomllib = None

# ログとエラーを UTF-8 にそろえる。
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import yaml


# --------------------------------------------------------------------------- #
# ユーティリティ
# --------------------------------------------------------------------------- #

EXCLUDE_DIRS = {".git", ".venv", "node_modules", "__pycache__", ".tox", ".mypy_cache", ".claude"}

SEVERITY_ORDER = ("Critical", "High", "Medium", "Low")

# DoS 防御: 単一ファイルの読み込み上限（10 MB）
MAX_FILE_BYTES = 10 * 1024 * 1024

# CWE-532 対策: detail に行内容そのままを格納すると偶発的にシークレットが
# 露出する恐れがあるため、英数字を 'x' に置換した「マスク済みプレビュー」を返す。
# 記号・日本語等は維持する（文脈把握用）。
_MASK_PATTERN = re.compile(r"[A-Za-z0-9]")


def mask_preview(line: str, limit: int = 200) -> str:
    """行内容を CWE-532 安全なプレビュー文字列に変換する。"""
    snippet = line.strip()[:limit]
    return _MASK_PATTERN.sub("x", snippet)


class IssueCollector:
    """検出された指摘を蓄積するヘルパ。"""

    def __init__(self, base: str | None = None) -> None:
        self.issues: list[dict[str, Any]] = []
        self.base = base
        self.scope_root: pathlib.Path | None = None
        self.counts: dict[str, int] = {}
        self.version_check: dict[str, Any] = {}
        self.not_checked: list[dict[str, str]] = []

    def count(self, key: str, number: int) -> None:
        self.counts[key] = self.counts.get(key, 0) + number

    def leave(self, what: str, reason: str) -> None:
        """ここで見ていないこと。合格に数えないように、結果に残す。"""
        self.not_checked.append({"what": what, "reason": reason})

    def add(
        self,
        severity: str,
        item: str,
        file: pathlib.Path | str | None,
        detail: str,
        line: int | None = None,
    ) -> None:
        self.issues.append(
            {
                "severity": severity,
                "item": item,
                "file": str(file) if file is not None else None,
                "line": line,
                "detail": detail,
            }
        )

    def by_severity(self) -> dict[str, int]:
        counts = {sev: 0 for sev in SEVERITY_ORDER}
        for issue in self.issues:
            sev = issue.get("severity")
            if sev in counts:
                counts[sev] += 1
        return counts


def assert_in_scope(scope_root: pathlib.Path, file_path: pathlib.Path) -> None:
    """file_path が scope_root 配下であることを検証する（パストラバーサル対策）。"""
    scope_resolved = scope_root.resolve()
    file_resolved = file_path.resolve()
    if file_resolved != scope_resolved and scope_resolved not in file_resolved.parents:
        raise ValueError(f"out of scope: {file_path}")


def _linked(path: pathlib.Path) -> bool:
    """シンボリックリンクと Windows ジャンクションをたどらない。"""
    return path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction())


@functools.lru_cache(maxsize=16)
def _inventory(root: pathlib.Path) -> tuple[pathlib.Path, ...]:
    """検査開始時の対象を固定し、全検査で同じ除外境界を適用する。"""
    if root.is_file():
        return (root,)
    files = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        directory = pathlib.Path(dirpath)
        # .agent/references は検査する。進捗・ログ・試験用コピーは読み込まない。
        dirnames[:] = [
            name for name in sorted(dirnames)
            if name not in EXCLUDE_DIRS
            and not (directory.name == ".agent" and name == ".local")
            and not _linked(directory / name)
        ]
        for filename in sorted(filenames):
            path = directory / filename
            if not _linked(path) and path.is_file():
                files.append(path)
    return tuple(files)


# 構成の見分け。新構成の置き場は conventions-structure.md の 2 節。
OUTPUT_TARGETS = ("portable", "codex", "copilot", "claude-code")
LEGACY_MANIFESTS = {".claude-plugin", ".codex-plugin"}


class Package(NamedTuple):
    """新構成のひとまとまり。layout は source（正本）・adapter・output（配布物）・shared（共有の正本）。"""

    layout: str
    root: pathlib.Path
    host: str | None

    @property
    def name(self) -> str:
        return self.root.parent.name if self.layout == "source" else self.root.name


@functools.lru_cache(maxsize=None)
def new_package(path: pathlib.Path) -> Package | None:
    """新構成の置き場にあるファイルとディレクトリの、属するまとまり。旧構成とほかの場所は None。

    内側の置き場を優先する（検体のリポジトリを含むため）。sources/ はよくある名前なので、
    targets.json か plugin.json があることも確かめる。どちらも、有無だけを見て中は読まない。
    """
    parts = pathlib.Path(os.path.abspath(path)).parts
    for i in range(len(parts) - 3, 0, -1):
        top, first, second = parts[i:i + 3]
        root = pathlib.Path(*parts[:i + 3])
        if top == "sources" and first != "_shared" and second in {"core", "targets.json"}:
            core = root.parent / "core"
            if (core / "plugin.json").is_file() or (root.parent / "targets.json").is_file():
                return Package("source", core, None)
        layout = {"sources": "shared" if first == "_shared" else None,
                  "client-adapters": "adapter" if first in OUTPUT_TARGETS else None,
                  "distributions": "output" if first in OUTPUT_TARGETS else None}.get(top)
        if layout and (len(parts) > i + 3 or root.is_dir()):
            return Package(layout, root, None if layout == "shared" else first)
    return None


def inner_path(path: pathlib.Path, package: Package) -> pathlib.PurePosixPath | None:
    """まとまりのルートからの相対。targets.json は core/ の外にあるので None。"""
    full = pathlib.Path(os.path.abspath(path))
    return pathlib.PurePosixPath(full.relative_to(package.root).as_posix()) if full.is_relative_to(package.root) else None


@functools.lru_cache(maxsize=16)
def copied_outputs(target: pathlib.Path) -> frozenset[pathlib.Path]:
    """正本も検査の対象に入っている配布物。中身は正本の写しなので、同じ指摘を配布先の数だけ重ねない。"""
    found = {package for path in _inventory(target) if (package := new_package(path))}
    sources = {package.root for package in found if package.layout == "source"}
    return frozenset(package.root for package in found if package.layout == "output"
                     and package.root.parents[2] / "sources" / package.name / "core" in sources)


def iter_text_files(root: pathlib.Path, pattern: str = "*", *, copies: bool = False) -> Iterator[pathlib.Path]:
    """copies を付けない限り、正本で検査する配布物を除く。"""
    skipped = frozenset() if copies else copied_outputs(root)
    for path in _inventory(root):
        if pattern != "*" and not path.match(pattern):
            continue
        if skipped and (package := new_package(path)) and package.root in skipped:
            continue
        yield path


def plugin_manifests(target: pathlib.Path, *, copies: bool = False) -> Iterator[tuple[pathlib.Path, pathlib.Path]]:
    """（manifest, プラグインのルート）。旧構成と Claude Code 版は専用のディレクトリ、ほかはルートの plugin.json。"""
    for path in iter_text_files(target, "plugin.json", copies=copies):
        if path.parent.name in LEGACY_MANIFESTS:
            yield path, path.parent.parent
        elif (package := new_package(path)) and inner_path(path, package) == pathlib.PurePosixPath("plugin.json"):
            yield path, path.parent


def read_text_safe(path: pathlib.Path) -> str | None:
    """BOM 付き UTF-16 または UTF-8 → CP932 の順で読み込みを試みる。

    DoS 防御として、`MAX_FILE_BYTES` を超えるファイルは None を返してスキップする。
    OSError や任意のデコードエラーも安全に None で返す。
    """
    try:
        if _linked(path):
            return None
        size = path.stat().st_size
    except OSError:
        return None
    if size > MAX_FILE_BYTES:
        return None
    try:
        with path.open("rb") as stream:
            bom = stream.read(2)
    except OSError:
        return None
    for enc in (("utf-16",) if bom in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "cp932")):
        try:
            return path.read_text(encoding=enc)
        except (UnicodeDecodeError, UnicodeError):
            continue
        except OSError:
            return None
    return None


def split_frontmatter(text: str) -> tuple[dict[str, Any] | None, str, str | None]:
    """`---` 区切りの YAML frontmatter を分離する。

    戻り値: (frontmatter_dict, body, error_message)
    """
    if not re.match(r"^---[ \t]*\n", text):
        return None, text, "frontmatter が存在しない"
    parts = re.split(r"^---[ \t]*$", text, maxsplit=2, flags=re.MULTILINE)
    if len(parts) < 3:
        return None, text, "frontmatter の終端 `---` が見つからない"
    try:
        fm = yaml.safe_load(parts[1]) or {}
    except yaml.YAMLError as exc:
        line = getattr(getattr(exc, "problem_mark", None), "line", 0) + 1
        return None, parts[2], f"YAML パースエラー ({line} 行目)"
    if not isinstance(fm, dict):
        return None, parts[2], "frontmatter が dict ではない"
    return fm, parts[2], None


# --------------------------------------------------------------------------- #
# 個別チェック
# --------------------------------------------------------------------------- #

def check_skill_md_line_count(target: pathlib.Path, collector: IssueCollector) -> None:
    """1. SKILL.md 200 行制約。"""
    for skill_md in iter_text_files(target, "SKILL.md"):
        try:
            line_count = len(skill_md.read_bytes().splitlines())
        except OSError as exc:
            collector.add("High", "SKILL.md 読み込み失敗", skill_md, str(exc))
            continue
        if line_count > 200:
            collector.add(
                "High",
                "SKILL.md 200 行超過",
                skill_md,
                f"{line_count} 行（上限 200）",
            )


# パスポータビリティ NG パターン（path-portability.md より抜粋）
# - Windows ドライブレター: 直前が英字でない（URL スキーム https:/ 等の誤検出回避）かつ
#   ドライブ文字 1 文字 + ':' + '\' または '/' に限定
PATH_PORTABILITY_PATTERNS: list[tuple[str, str]] = [
    (r"(?<![A-Za-z])[A-Za-z]:[\\/]", "Windows ドライブレター"),
    (r"/home/|/Users/|/root/", "Unix ユーザディレクトリ絶対パス"),
    (r"%USERPROFILE%|%APPDATA%|%LOCALAPPDATA%", "Windows 環境変数"),
    (r"\$HOME\b|\$\{HOME\}", "シェル HOME 変数"),
    (r"(?<![\w.\\])\\\\[A-Za-z0-9._-]+\\", "UNC パス"),
]

# パスポータビリティ チェックの除外条件
PATH_PORTABILITY_EXCLUDED_FILES = {".gitignore", ".gitattributes"}
PATH_PORTABILITY_EXCLUDED_DIRS = {"evals", "templates", "tests"}

# 新構成は、フックの入口・共通処理・MCP サーバーを Node.js で書くので、ほかのスクリプトと同じに見る。
NODE_SUFFIXES = {".mjs", ".cjs", ".js", ".ts"}
# JSON と Node.js の文字列では、\\ が 2 つで 1 文字になる。正規表現の "\\d+\\." を UNC と取り違えない。
# 旧構成のプラグインの中の JSON だけは、これまでの見方のままにする（結果を変えない）。
ESCAPED_PORTABILITY_PATTERNS = [*PATH_PORTABILITY_PATTERNS[:-1],
                                (r"(?<![\w.\\])\\{4}[A-Za-z0-9._-]+\\{2}(?!\\)", "UNC パス")]
# Windows のフックは、PATH を探さずに絶対パスの PowerShell から起こす（ADR-105）。許すのはこの 1 つだけ。
LAUNCHER_POWERSHELL = r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"


def _strip_backtick_spans(line: str) -> str:
    """バッククォート（`...` `` ``...`` ``）で囲まれた範囲を空白に置換した行を返す。

    マークダウンドキュメント中で「NG 例: `C:\\Users\\...`」のように
    パターンを例示している箇所を誤検出しないため、バッククォート内を検査対象から外す。
    """
    return re.sub(r"`[^`]*`", lambda m: " " * len(m.group(0)), line)


_FENCE_PATTERN = re.compile(r"^(`{3,}|~{3,})(.*)$")


def _shell_code(line: str) -> str:
    """引用内の # は残し、Bash の行末コメント・書式指定子・tr の8進表記を区別する。"""
    quote = ""
    escaped = False
    for i, char in enumerate(line):
        if escaped:
            escaped = False
        elif char == "\\" and quote != "'":
            escaped = True
        elif quote == "$'" and char == "'":
            quote = ""
        elif char == quote:
            quote = ""
        elif not quote:
            if char == "#" and (not i or line[i - 1].isspace()):
                line = line[:i]
                break
            if char in {"'", '"'}:
                quote = "$'" if char == "'" and i and line[i - 1] == "$" else char
    if re.search(r"\bprintf\s", line):
        line = re.sub(r"%[-+0-9.]*[a-zA-Z](?=:)", " ", line)
    # tr の連続したエスケープだけを取り除く。普通の UNC 共有名は数字でも検査する。
    return re.sub(r"(?:\\\\[0-7]{3}){2,}", " ", line)


def iter_inspectable_lines(path: pathlib.Path, text: str):
    """ファイル種別に応じて検査対象行を yield する共通ヘルパ。

    - マークダウン (.md): フェンス付きコードブロック (``` / ~~~) 内・インライン
      バッククォート内は検査対象外。CommonMark 仕様に従いフェンス長を厳密追跡し、
      ネストフェンス（外側 4 個 + 内側 3 個など）も正しく解釈する
    - シェル / Python / PowerShell: 行頭コメント（# / // など）は検査対象外
    - その他: 全行を検査

    yield: (line_num, original_line, sanitized_text)
    """
    suffix = path.suffix
    fence_open_len = 0  # 0 = 非フェンス内、>0 = 開フェンスのバッククォート/チルダ数
    fence_char: str | None = None  # '`' または '~'
    for line_num, line in enumerate(text.splitlines(), start=1):
        if suffix == ".md":
            stripped = line.lstrip()
            match = _FENCE_PATTERN.match(stripped)
            if match:
                marker = match.group(1)
                marker_char = marker[0]
                marker_len = len(marker)
                rest = match.group(2).strip()
                if fence_open_len == 0:
                    # 新規にフェンスを開く
                    fence_open_len = marker_len
                    fence_char = marker_char
                    continue
                else:
                    # フェンス内。CommonMark の閉フェンス条件: 同じ文字 + 開以上の長さ + 後続なし
                    if (
                        marker_char == fence_char
                        and marker_len >= fence_open_len
                        and rest == ""
                    ):
                        fence_open_len = 0
                        fence_char = None
                    # 閉条件を満たさない場合は in fence のまま（内部フェンスとして扱う）
                    continue
            if fence_open_len > 0:
                continue  # フェンス内はスキップ
            yield line_num, line, _strip_backtick_spans(line)
        elif suffix in {".sh", ".bash", ".py", ".ps1", ".yaml", ".yml"}:
            stripped = line.lstrip()
            if stripped.startswith("#"):
                continue
            yield line_num, line, _shell_code(line) if suffix in {".sh", ".bash"} else line
        else:
            yield line_num, line, line


# 自己参照（このスクリプト自身）と marketplace-publish のシークレットスキャン定義は
# パターン文字列を保持する性質上、検査対象から除外する
SELF_REFERENCE_FILE_NAMES = {
    "run_checks.py",
    "secret-scan.md",
    "path-portability.md",
}


def check_path_portability(target: pathlib.Path, collector: IssueCollector) -> None:
    """2. パスポータビリティ Grep。

    検査対象から除外:
    - マークダウンのフェンス付きコードブロック・インラインバッククォート
    - シェル / Python / PowerShell の行頭コメント
    - 自己参照ファイル（run_checks.py / secret-scan.md / path-portability.md）
    """
    for path in iter_text_files(target):
        package = new_package(path)
        if (path.suffix not in {".md", ".json", ".sh", ".bash", ".py", ".ps1", ".yaml", ".yml", ".toml", ".txt"}
                and not (package and path.suffix in NODE_SUFFIXES)):
            continue
        if path.name in PATH_PORTABILITY_EXCLUDED_FILES:
            continue
        if path.name in SELF_REFERENCE_FILE_NAMES:
            continue
        try:
            rel_parts = path.relative_to(target).parts
        except ValueError:
            rel_parts = ()
        if any(part in PATH_PORTABILITY_EXCLUDED_DIRS for part in rel_parts):
            continue
        text = read_text_safe(path)
        if text is None:
            continue
        escaped = (package and path.suffix in NODE_SUFFIXES) or (path.suffix == ".json" and (package or not _inside_legacy_plugin(path)))
        for line_num, line, check_target in iter_inspectable_lines(path, text):
            if package:
                for spelled in (LAUNCHER_POWERSHELL, LAUNCHER_POWERSHELL.replace("\\", "\\\\")):
                    check_target = check_target.replace(spelled, " ")
            for pattern, label in ESCAPED_PORTABILITY_PATTERNS if escaped else PATH_PORTABILITY_PATTERNS:
                if re.search(pattern, check_target):
                    collector.add(
                        "High",
                        f"パスポータビリティ違反: {label}",
                        path,
                        # CWE-532: 行内容を直接保存せず、英数字をマスクしたプレビューに変換
                        mask_preview(line),
                        line=line_num,
                    )
                    break  # 同一行で複数検出しても一度だけ記録


PLACEHOLDER_PATTERN = re.compile(r"\{[a-z][a-z0-9-]*\}")
# プレースホルダ チェックで例外扱いにする値
PLACEHOLDER_KNOWN_TOKENS = {
    "{name}",
    "{id}",
    "{path}",
    "{plugin-name}",
    "{skill-name}",
    "{command-name}",
    "{agent-name}",
    "{hook-name}",
    "{role}",
}


def check_placeholders(target: pathlib.Path, collector: IssueCollector) -> None:
    """3. プレースホルダ残存（`{...}`）。

    検査対象から除外:
    - フェンス付きコードブロック (``` / ~~~) 内
    - インラインバッククォート内
    - templates / template / evals ディレクトリ配下
    - 自己参照ファイル（run_checks.py / path-portability.md 等）
    """
    for path in iter_text_files(target):
        if path.suffix not in {".md", ".json"}:
            continue
        if path.name in SELF_REFERENCE_FILE_NAMES:
            continue
        try:
            rel_parts = path.relative_to(target).parts
        except ValueError:
            rel_parts = ()
        if any(part in {"templates", "template", "evals"} for part in rel_parts):
            continue
        text = read_text_safe(path)
        if text is None:
            continue
        for line_num, line, check_target in iter_inspectable_lines(path, text):
            for match in PLACEHOLDER_PATTERN.finditer(check_target):
                token = match.group(0)
                if token in PLACEHOLDER_KNOWN_TOKENS:
                    continue
                collector.add(
                    "High",
                    "プレースホルダ残存",
                    path,
                    # CWE-532: 行内容はマスク化、トークン名のみ平文で保持
                    f"検出: {token}（行プレビュー: {mask_preview(line)}）",
                    line=line_num,
                )


TEMPLATE_DIR_NAMES = {"templates", "template"}


def _is_under_template_dir(path: pathlib.Path, target: pathlib.Path) -> bool:
    try:
        rel_parts = path.relative_to(target).parts
    except ValueError:
        return False
    return any(part in TEMPLATE_DIR_NAMES for part in rel_parts)


def _manifest_paths(target: pathlib.Path, kind: str, collector: IssueCollector | None = None,
                    manifests: list[pathlib.Path] | None = None
                    ) -> Iterator[tuple[pathlib.Path, pathlib.Path]]:
    """マニフェストに登録された、検査対象内に存在するファイルだけを選ぶ。"""
    inventory = _inventory(target)
    for manifest in manifests if manifests is not None else iter_text_files(target, "plugin.json"):
        if manifest.parent.name not in LEGACY_MANIFESTS or _is_under_template_dir(manifest, target):
            continue
        if kind == "commands" and manifest.parent.name != ".claude-plugin":
            continue
        try:
            data = json.loads(read_text_safe(manifest) or "{}")
        except json.JSONDecodeError:
            continue  # JSON 検査が報告
        if not isinstance(data, dict):
            continue
        entries = data.get(kind, [])
        if not isinstance(entries, list):
            entries = [entries]
        if kind == "skills" and kind in data and not entries and collector:
            collector.add("High", "skills の明示先を検査できません", manifest, "空の配列です")
        for entry in entries:
            found = False
            covered = manifest.parent.parent.is_relative_to(target)
            if isinstance(entry, str) and entry.strip():
                rel = pathlib.PurePosixPath(entry.replace("\\", "/"))
                if not rel.is_absolute() and ".." not in rel.parts and ":" not in entry and rel.parts:
                    source = manifest.parent.parent.joinpath(*rel.parts)
                    covered = covered or source.is_relative_to(target)
                    for path in inventory:
                        if ((kind == "commands" and path.is_relative_to(source) and path.suffix == ".md")
                                or (kind == "skills" and path.name == "SKILL.md"
                                    and (path.parent == source or path.parent.parent == source)
                                    and not _is_under_template_dir(path, target))
                                or (kind == "hooks" and path == source and path.suffix == ".json")):
                            found = True
                            yield manifest, path
                            if path == source:
                                break
            if not found and collector and covered:
                collector.add("High", f"{kind} の明示先を検査できません", manifest,
                              "配布範囲内の実在するファイルまたはディレクトリを指定してください")


def command_files(target: pathlib.Path, collector: IssueCollector | None = None) -> dict[pathlib.Path, pathlib.Path]:
    """キーはコマンドの実体、値は同名スキルを照合するプラグインのルート。

    新構成では Claude Code のアダプター（client-adapters/claude-code/<名前>/commands/）に置く。スキルは正本の側にあり、
    名前の衝突は validate が見る。
    """
    files = {}
    for p in iter_text_files(target, "*.md"):
        if _is_under_template_dir(p, target):
            continue
        if p.match("commands/*.md"):
            files[p] = p.parent.parent
        elif p.match("adapters/claude-commands/*.md"):
            files[p] = p.parent.parent.parent
    if collector:
        for _ in _manifest_paths(target, "skills", collector):
            pass
    for manifest, command in _manifest_paths(target, "commands", collector):
        if command.suffix == ".md":
            files[command] = manifest.parent.parent
    return files


def check_agent_toml(target: pathlib.Path, collector: IssueCollector) -> None:
    """単体 Codex エージェントは3つの非空文字列が必要。一般の設定 TOML は対象外。"""
    agents = [
        p for p in iter_text_files(target, "*.toml")
        if (p.parent.name == "agents" or (p == target and p.name != "config.toml"))
        and not _is_under_template_dir(p, target)
    ]
    collector.count("toml_agents", len(agents))
    for path in agents:
        if tomllib is None:
            collector.add("High", "TOML 検査未実施", path, "Python 3.11 以上で再検査してください")
            continue
        try:
            data = tomllib.loads(read_text_safe(path) or "")
        except tomllib.TOMLDecodeError:
            collector.add("High", "Codex エージェントの TOML 不正", path, "TOML の構文を確認してください")
            continue
        missing = [
            field for field in ("name", "description", "developer_instructions")
            if not isinstance(data.get(field), str) or not data[field].strip()
        ]
        if missing:
            collector.add("High", "Codex エージェントの必須文字列不足", path, ", ".join(missing))


def check_frontmatter_valid(target: pathlib.Path, collector: IssueCollector) -> None:
    """4a. frontmatter と、YAML のコメントで途中終了する説明文を検査する。"""
    commands = command_files(target, collector)
    collector.count("commands", len(commands))
    candidates = list(commands)
    for key, pattern in (("skills", "SKILL.md"), ("markdown_agents", "agents/*.md")):
        files = [p for p in iter_text_files(target, pattern) if not _is_under_template_dir(p, target)]
        candidates.extend(files)
        collector.count(key, len(files))
    for path in candidates:
        text = read_text_safe(path)
        if text is None:
            collector.add("High", "ファイル読み込み失敗", path, "テキストとして読めない")
            continue
        fm, _, err = split_frontmatter(text)
        if err is not None or fm is None:
            collector.add("Critical", "frontmatter 不正", path, err or "解析できません")
            continue
        if not isinstance(fm.get("description"), str) or not fm["description"].strip():
            collector.add("High", "description 不在または不正", path, "空ではない文字列が必要です")
        # YAML 自身のスカラー終端位置で判定し、引用・複数行の本文中の # は除外する。
        header = re.split(r"^---[ \t]*$", text, maxsplit=2, flags=re.MULTILINE)[1]
        mapping = yaml.compose(header, Loader=yaml.SafeLoader)
        if not isinstance(mapping, yaml.MappingNode):
            continue
        for key, value in mapping.value:
            if key.value != "description" or not isinstance(value, yaml.ScalarNode) or value.style is not None:
                continue
            tail = header[value.end_mark.index:].partition("\n")[0]
            if tail.lstrip().startswith("#"):
                collector.add("High", "description が YAML コメントで途切れています",
                              path, "説明全体を引用し、コメントは別行に分けてください", value.end_mark.line + 1)


def check_json_valid(target: pathlib.Path, collector: IssueCollector) -> None:
    """4b. JSON valid (plugin.json / marketplace.json / その他 .json)。"""
    for path in iter_text_files(target, "*.json"):
        text = read_text_safe(path)
        if text is None:
            collector.add("Critical", "JSON 読み込み失敗", path, "テキストとして読めない")
            continue
        try:
            data = json.loads(text)
            if (path.name in {"plugin.json", "marketplace.json"}
                    and (path.parent.name in {".claude-plugin", ".codex-plugin", "plugins"}
                         or path.parts[-3:] == (".github", "plugin", "marketplace.json"))
                    and not isinstance(data, dict)):
                collector.add("Critical", "マニフェストの形式不正", path, "JSON オブジェクトが必要です")
        except json.JSONDecodeError as exc:
            collector.add("Critical", "JSON 不正", path, str(exc))


def check_section_symbol(target: pathlib.Path, collector: IssueCollector) -> None:
    """5. 禁止記号 U+00A7 の検出。

    自己参照ファイル（このスクリプト自身など）は除外する。
    """
    for path in iter_text_files(target):
        if (path.suffix not in {".md", ".json", ".sh", ".py", ".yaml", ".yml", ".txt"}
                and not (path.suffix in NODE_SUFFIXES and new_package(path))):
            continue
        if path.name in SELF_REFERENCE_FILE_NAMES:
            continue
        text = read_text_safe(path)
        if text is None:
            continue
        for line_num, line, check_target in iter_inspectable_lines(path, text):
            if "\u00a7" in check_target:
                collector.add(
                    "Medium",
                    "U+00A7 記号の使用",
                    path,
                    # CWE-532: 行内容を直接保存せず、英数字をマスクしたプレビューに変換
                    mask_preview(line),
                    line=line_num,
                )


REQUIRED_SECTIONS = ("責務", "責務外", "トリガー条件", "前提", "実行モード判定", "実行フロー", "重要な制約", "参照")


def check_required_sections(target: pathlib.Path, collector: IssueCollector) -> None:
    """6. 必須セクション存在チェック (SKILL.md)。

    括弧の補足のみ許容し、「責務外」を「責務」として数えない。
    """
    heading_pattern = re.compile(r"^ {0,3}##[ \t]+([^（(]+?)(?:\s*(?:（.*）|\(.*\)))?(?:[ \t]+#+)?\s*$")
    for skill_md in iter_text_files(target, "SKILL.md"):
        if _is_under_template_dir(skill_md, target):
            continue
        text = read_text_safe(skill_md)
        if text is None:
            continue
        _, body, _ = split_frontmatter(text)
        headings = {
            match.group(1).strip() for _, _, line in iter_inspectable_lines(skill_md, body)
            if (match := heading_pattern.match(line))
        }
        missing = [sec for sec in REQUIRED_SECTIONS if sec not in headings]
        if missing:
            collector.add(
                "High",
                "必須セクション欠落",
                skill_md,
                f"欠落: {', '.join(missing)}",
            )


def _description_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return " ".join(str(v) for v in value)
    return str(value or "")


def _plugin_descriptions(target: pathlib.Path) -> Iterator[tuple[pathlib.Path, str | None]]:
    """プラグインの説明を持つファイルと、説明を包む項目の名前。"""
    for manifest, _ in plugin_manifests(target):
        yield manifest, None
    for settings in iter_text_files(target, "adapter.json"):
        package = new_package(settings)
        if package and package.layout == "adapter" and inner_path(settings, package) == pathlib.PurePosixPath("adapter.json"):
            yield settings, "display"


def check_description_length(target: pathlib.Path, collector: IssueCollector) -> None:
    """7. description 文字数チェック。

    | 対象 | 目安 |
    | プラグイン description | 80 文字以内。新構成では、共通の既定とアダプターの上書きの両方 |
    | コマンド description | 60 文字以内 |
    | スキル description（旧構成） | 300 文字以内。例外注記がある場合のみ 700 文字まで |
    | スキル description（新構成） | 300 文字は目安。例外注記があれば問わない。上限の 1024 文字は validate が見る |
    | エージェント description | 制限なし |
    """
    # プラグイン
    for manifest, key in _plugin_descriptions(target):
        text = read_text_safe(manifest)
        if text is None:
            continue
        try:
            obj = json.loads(text)
        except json.JSONDecodeError:
            continue
        if key and isinstance(obj, dict):
            obj = obj.get(key)
        if not isinstance(obj, dict):
            continue
        desc = _description_text(obj.get("description"))
        if len(desc) > 80:
            collector.add(
                "Medium",
                "プラグイン description 80 文字超過",
                manifest,
                f"{len(desc)} 文字",
            )
    for skill in iter_text_files(target, "SKILL.md"):
        if _is_under_template_dir(skill, target):
            continue
        fm, body, err = split_frontmatter(read_text_safe(skill) or "")
        if not fm or err:
            continue
        desc = _description_text(fm.get("description"))
        note = any(
            re.search(r"(?:description|説明文|300\s*文?字)\s*(?:の?(?:文字数|上限))?の?例外(?:注記)?(?=[ *：:]|$)", line, re.I)
            for _, _, line in iter_inspectable_lines(skill, body)
        )
        limit = 700 if note else 300
        if new_package(skill):
            if not note and len(desc) > limit:
                collector.add("Medium", "スキル description の目安（300 文字）超過", skill, f"{len(desc)} 文字")
        elif len(desc) > limit:
            collector.add("High", f"スキル description {limit} 文字超過", skill, f"{len(desc)} 文字")
    for cmd_md in command_files(target):
        text = read_text_safe(cmd_md)
        if text is None:
            continue
        fm, _, err = split_frontmatter(text)
        if err is not None or fm is None:
            continue
        desc = _description_text(fm.get("description"))
        if len(desc) > 60:
            collector.add(
                "Medium",
                "コマンド description 60 文字超過",
                cmd_md,
                f"{len(desc)} 文字",
            )


ARGUMENTS_PATTERN = re.compile(r"\$ARGUMENTS")
ROUTING_PATTERN = re.compile(r"^##\s*ルーティング", re.MULTILINE)


def check_argument_hint(target: pathlib.Path, collector: IssueCollector) -> None:
    """7.5. コマンド argument-hint 必須化（ADR-023）。"""
    for cmd_md in command_files(target):
        text = read_text_safe(cmd_md)
        if text is None:
            continue
        fm, body, err = split_frontmatter(text)
        if err is not None or fm is None:
            continue
        has_arguments = bool(ARGUMENTS_PATTERN.search(body))
        has_routing = bool(ROUTING_PATTERN.search(body))
        needs_hint = has_arguments or has_routing
        hint = fm.get("argument-hint")
        if needs_hint and (not isinstance(hint, str) or not hint.strip()):
            collector.add(
                "High",
                "argument-hint 欠落（ADR-023）",
                cmd_md,
                "$ARGUMENTS 参照ありまたはルーティングコマンドだが argument-hint が未定義",
            )
        if hint:
            hint_str = str(hint)
            if "\n" in hint_str:
                collector.add("High", "argument-hint に改行", cmd_md, "単一行に直してください")
            if len(hint_str) > 60:
                collector.add(
                    "Medium",
                    "argument-hint 60 文字超過",
                    cmd_md,
                    f"{len(hint_str)} 文字",
                )


# --------------------------------------------------------------------------- #
# 9. シークレット混入チェック（marketplace-publish の secret-scan.md と同等）
# --------------------------------------------------------------------------- #

FILE_PATTERNS_FULL = [
    r"\.env.*", r".+\.env",
    r".+\.pem", r".+\.key", r".+\.secret", r".+-secret",
    r"id_(rsa|dsa|ecdsa|ed25519)(\..+)?",
    r"credentials\.(json|yaml|yml)",
    r"secrets\.(json|yaml|yml)",
    r".+\.p12", r".+\.pfx", r".+\.kdbx",
    r"\.netrc", r"_netrc",
    r"\.htpasswd", r".+\.htpasswd",
]
EXCLUDE_SUFFIX = (".example", ".sample", ".template")

CONTENT_PATTERNS: dict[str, str] = {
    "aws_access_key": r"AKIA[0-9A-Z]{16}",
    "aws_secret_key": r"aws_secret_access_key\s*=\s*[\"']?[A-Za-z0-9/+=]{40}[\"']?",
    "github_pat": r"ghp_[A-Za-z0-9]{36}",
    "github_oauth": r"gho_[A-Za-z0-9]{36}",
    "github_user_server": r"ghu_[A-Za-z0-9]{36}",
    "github_server_server": r"ghs_[A-Za-z0-9]{36}",
    "github_refresh": r"ghr_[A-Za-z0-9]{36}",
    "slack_token": r"xox[baprs]-[0-9A-Za-z-]{10,}",
    "google_api_key": r"AIza[0-9A-Za-z\-_]{35}",
    "stripe_key": r"sk_live_[0-9a-zA-Z]{24,}",
    "stripe_restricted_key": r"rk_(live|test)_[0-9a-zA-Z]{24,}",
    "anthropic_key": r"sk-ant-(api\d+-)?[A-Za-z0-9\-_]{20,}",
    "openai_key": r"sk-(?!proj-)(?!svcacct-)(?!ant-)[A-Za-z0-9]{48}",
    "openai_proj_key": r"sk-proj-[A-Za-z0-9_-]{20,}",
    "openai_svcacct_key": r"sk-svcacct-[A-Za-z0-9_-]{20,}",
    "private_key_pem": r"-----BEGIN (RSA |EC |OPENSSH |DSA |PGP |)PRIVATE KEY-----",
    "bearer_token": r"Bearer\s+[A-Za-z0-9\-_=]{20,}",
    "generic_password": r"(?i)(password|passwd|secret|api[-_]?key)\s*[:=]\s*[\"']?[A-Za-z0-9+/=_\-\.]{16,}[\"']?",
    "jwt": r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+",
    "azure_storage": r"DefaultEndpointsProtocol=https;AccountName=[A-Za-z0-9]+;AccountKey=[A-Za-z0-9+/=]+",
    "azure_sas_token": r"sig=[A-Za-z0-9%]{20,}(?:&|$)",
    "gcp_private_key_id": r'"private_key_id"\s*:\s*"[a-f0-9]{40}"',
}

PLACEHOLDER_VALUE_PATTERNS = [
    r"\$\{[A-Z_]+\}",
    r"\{\{[a-z_]+\}\}",
    r"<[a-z-]+>",
    r"\$\([A-Z_]+\)",
]


def is_binary_file(path: pathlib.Path) -> bool:
    try:
        with path.open("rb") as stream:
            chunk = stream.read(8192)
    except OSError:
        return False
    if chunk.startswith(b"\xff\xfe") or chunk.startswith(b"\xfe\xff") or chunk.startswith(b"\xef\xbb\xbf"):
        return False
    return b"\x00" in chunk


def is_placeholder_value(value: str) -> bool:
    return any(re.search(pat, value) for pat in PLACEHOLDER_VALUE_PATTERNS)


def check_secrets(target: pathlib.Path, collector: IssueCollector) -> None:
    """テスト・テンプレート・配布物も含めて検査し、内容や値を出力しない。"""
    for path in iter_text_files(target, copies=True):
        if path.name.casefold() == "credentials" and path.parent.name.casefold() in {".aws", ".azure"}:
            collector.add("Critical", "シークレット疑い: ファイル名", path, "クラウド認証ファイル")
        # ファイル名照合
        if not path.name.casefold().endswith(EXCLUDE_SUFFIX):
            for pat in FILE_PATTERNS_FULL:
                if re.fullmatch(pat, path.name, re.IGNORECASE):
                    collector.add(
                        "Critical",
                        "シークレット疑い: ファイル名",
                        path,
                        f"パターン: {pat}",
                    )
                    break
        if is_binary_file(path):
            continue
        text = read_text_safe(path)
        if text is None:
            collector.add("High", "内容検査未完了", path, "サイズ・文字コード・読み取り権限を確認してください")
            continue
        for name, pat in CONTENT_PATTERNS.items():
            for match in re.finditer(pat, text):
                matched = match.group(0)
                if is_placeholder_value(matched):
                    continue
                line_num = text[: match.start()].count("\n") + 1
                # CWE-532: 検出値そのものは記録しない。パターン名のみ記録
                collector.add(
                    "Critical",
                    "シークレット疑い: 内容パターン",
                    path,
                    f"パターン: {name}",
                    line=line_num,
                )
                break  # 同一ファイル内の同パターン重複は省略


def _owner_catalog(scope: pathlib.Path, plugin_dir: pathlib.Path) -> tuple[pathlib.Path, dict] | None:
    """最寄りの Claude カタログのみを許可範囲内で探す。"""
    owner = plugin_dir.resolve()
    for base in (owner, *owner.parents):
        if not base.is_relative_to(scope):
            break
        catalog = base / ".claude-plugin" / "marketplace.json"
        if _linked(catalog.parent) or _linked(catalog) or not catalog.is_file():
            continue
        try:
            data = json.loads(read_text_safe(catalog) or "{}")
        except json.JSONDecodeError:
            return None
        return (base, data) if isinstance(data, dict) else None
    return None


def _local_dependency_version(root: pathlib.Path, entries: list, name: str) -> str | None:
    """Read only an unambiguous local Claude manifest within the owning catalog."""
    if not re.fullmatch(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", name):
        return None
    sources = [e.get("source") for e in entries if isinstance(e, dict) and e.get("name") == name]
    # 旧構成と、切替済みの新構成（Claude Code 版の配布物）。
    folder = next((f for f in ("plugins", "distributions/claude-code") if sources == [f"./{f}/{name}"]), None)
    if folder is None:
        return None
    path = root
    for part in (*folder.split("/"), name, ".claude-plugin", "plugin.json"):
        path = path / part
        if _linked(path) or not path.resolve().is_relative_to(root):
            return None
    if not path.is_file():
        return None
    try:
        meta = json.loads(read_text_safe(path) or "{}")
    except ValueError:
        return None
    if isinstance(meta, dict) and meta.get("name") == name:
        return meta.get("version")
    return None


def _matches_dependency_version(actual: str | None, constraint: str) -> bool | None:
    """Mirror native/check.mjs. Unsupported syntax or missing evidence is inconclusive."""
    current = _version_tuple(actual)
    if not current or not actual.isascii():
        return None
    for term in constraint.split():
        match = re.fullmatch(r"(>=|<=|>|<|=|~|\^)?([0-9.]+)", term)
        if not match or (bound := _version_tuple(match[2])) is None:
            return None
        op = match[1] or "="
        if op in ("~", "^"):
            fixed = 2 if op == "~" else 1 if bound[0] else 2 if bound[1] else 3
            if current < bound or current[:fixed] != bound[:fixed]:
                return False
        elif not {"=": current == bound, ">": current > bound, "<": current < bound,
                  ">=": current >= bound, "<=": current <= bound}[op]:
            return False
    return True


def _readme_markets(text: str) -> Iterator[dict]:
    for block in re.findall(r"^```(?:json)?[ \t]*\n(\s*\{[\s\S]*?)^```", text, re.MULTILINE):
        try:
            parsed = json.loads(block)
        except ValueError:
            continue
        config = parsed.get("extraKnownMarketplaces") if isinstance(parsed, dict) else None
        if isinstance(config, dict):
            yield config


def _market_source(config) -> str | None:
    src = config.get("source") if isinstance(config, dict) else None
    if not isinstance(src, dict):
        return None
    kind = src.get("source")
    key = {"github": "repo", "git": "url", "directory": "path", "file": "path", "url": "url"}.get(
        kind if isinstance(kind, str) else None)
    source = src.get(key) if key else None
    return source if isinstance(source, str) and source.strip() else None


def _valid_dependency(entry: object) -> bool:
    if isinstance(entry, str):
        return bool(entry.strip())
    if not isinstance(entry, dict) or "name" not in entry:
        return False
    return all(isinstance(entry[key], str) and entry[key].strip()
               for key in ("name", "marketplace", "version") if key in entry)


def _codex_dependency_fields(data: object, path: pathlib.Path, collector: IssueCollector,
                             location: str) -> None:
    """配布メタデータの宣言位置だけを調べ、本文中の例や一般の JSON は対象外にする。"""
    if not isinstance(data, dict):
        return
    for key in ("dependencies", "allowCrossMarketplaceDependenciesOn"):
        if key in data:
            collector.add("High", "M-2-3: Codex 配布定義に Claude 用の依存設定", path,
                          f"{location}.{key} を削除し、必要な機能と代替手順を共通資料に記載してください")


def check_cross_marketplace_readme(target: pathlib.Path, collector: IssueCollector) -> None:
    """11. クロスマーケットプレイス依存時の README D-1/D-2/D-3 揃い検査（R-2-7 / ADR-028）。

    `plugin.json` の `dependencies` 配列に **自プラグイン所属マーケ名と異なる** `marketplace`
    フィールド値を含むエントリが 1 件以上ある場合、対応する README に以下 3 ブロックが
    すべて含まれることを確認する:
        D-1: `/plugin marketplace add` の記載
        D-2: `extraKnownMarketplaces` JSON ブロックの記載
        D-3: 依存プラグインを明示する `/plugin install` の記載
    """
    scope = collector.scope_root or target.resolve()
    for catalog in iter_text_files(target, "marketplace.json"):
        codex = catalog.parts[-3:] == (".agents", "plugins", "marketplace.json")
        if _is_under_template_dir(catalog, target) or (not codex and catalog.parent.name != ".claude-plugin"):
            continue
        try:
            data = json.loads(read_text_safe(catalog) or "{}")
        except json.JSONDecodeError:
            continue
        if codex:
            _codex_dependency_fields(data, catalog, collector, "marketplace")
            entries = data.get("plugins") if isinstance(data, dict) else None
            if isinstance(entries, list):
                for index, entry in enumerate(entries):
                    _codex_dependency_fields(entry, catalog, collector, f"plugins[{index}]")
            continue
        if not isinstance(data, dict):
            continue
        entries = data.get("plugins")
        if "dependencies" in data or (isinstance(entries, list) and any(
                isinstance(entry, dict) and "dependencies" in entry for entry in entries)):
            collector.add("High", "M-2-1: 依存宣言の配置が不正", catalog,
                          "dependencies はプラグインの .claude-plugin/plugin.json に記載してください")
        name = data.get("name")
        if not isinstance(name, str) or not name:
            continue
        if isinstance(entries, list) and any(isinstance(e, dict) and "allowCrossMarketplaceDependenciesOn" in e
                                             for e in entries):
            collector.add("Medium", "M-2-2: 依存許可の配置が不正", catalog, "カタログのルートだけに記載してください")
        readme = catalog.parent.parent / "README.md"
        if not readme.parent.resolve().is_relative_to(scope) or _linked(readme):
            collector.add("High", "M-3-6: README が検査範囲外", catalog,
                          "カタログのルートとリンクでない README.md を含む --scope-root で確認してください")
            continue
        docs = list(_readme_markets(read_text_safe(readme) or "")) if readme.is_file() else []
        own = [config[name] for config in docs if name in config]
        if not any(_market_source(entry) and entry.get("autoUpdate") is True for entry in own):
            collector.add("High", "M-3-6: カタログの自動更新例が不足", readme,
                          "当該市場の source と autoUpdate がある JSON 設定例を確認してください")
        for config in docs:
            for entry in config.values():
                if not _market_source(entry):
                    collector.add("High", "M-3-6: カタログの配布元を確認できません", readme,
                                  "extraKnownMarketplaces の source.source と対応する値を確認してください")
    # 新構成の依存は targets.json で宣言し、Claude Code 版の manifest と README に出る。出た結果を見る。
    for plugin_json in iter_text_files(target, "plugin.json", copies=True):
        if plugin_json.parent.name not in LEGACY_MANIFESTS or _is_under_template_dir(plugin_json, target):
            continue
        plugin_dir = plugin_json.parent.parent
        text = read_text_safe(plugin_json)
        if text is None:
            continue
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            continue  # JSON 不正は別チェックで検出済み

        if plugin_json.parent.name == ".codex-plugin":
            _codex_dependency_fields(data, plugin_json, collector, "plugin")
            if (plugin_dir / "plugin.json").exists():
                collector.add("High", "M-2-3: Codex のマニフェストが競合", plugin_json,
                              "プラグイン直下の plugin.json と .codex-plugin/plugin.json を併置しないでください")
            continue
        if isinstance(data, dict) and "allowCrossMarketplaceDependenciesOn" in data:
            collector.add("Medium", "M-2-2: 依存許可の配置が不正", plugin_json,
                          "allowCrossMarketplaceDependenciesOn はカタログのルートだけに記載してください")
        if not isinstance(data, dict) or "dependencies" not in data:
            continue
        declarations = data["dependencies"]
        if not isinstance(declarations, list):
            collector.add("High", "M-2-1: 依存宣言の型が不正", plugin_json, "dependencies は配列で指定してください")
            continue
        deps = []
        for index, entry in enumerate(declarations):
            if _valid_dependency(entry):
                deps.append(entry)
            else:
                collector.add("High", "M-2-1: 依存宣言の項目が不正", plugin_json,
                              f"dependencies[{index}] の名前と指定した提供元・版には空でない文字列が必要です")
        if not deps:
            continue

        catalog_info = _owner_catalog(scope, plugin_dir)
        owner = catalog_info[1] if catalog_info else None
        owner_mp = owner.get("name") if owner else None
        # An unpublished package may be under construction. Only check local closure
        # for entries already listed in the owning catalog.
        entries = owner.get("plugins") if owner else None
        listed = {e["name"] for e in entries if isinstance(e, dict) and isinstance(e.get("name"), str)} \
            if isinstance(entries, list) else set()
        name = data.get("name")
        if isinstance(name, str) and name in listed:
            for dep in deps:
                local = not isinstance(dep, dict) or dep.get("marketplace") in (None, "", owner_mp)
                required = dep.get("name") if isinstance(dep, dict) else dep
                if local and (required == name or required not in listed):
                    collector.add("High", "M-2-1: 同一カタログ依存を解決できません", plugin_json,
                                  "自己依存または未掲載の依存先を修正してください")
                    continue
                if isinstance(dep, dict) and "version" in dep:
                    actual = _local_dependency_version(catalog_info[0], entries, required) if local else None
                    match = _matches_dependency_version(actual, dep["version"])
                    if match is None:
                        collector.add("High", "M-7-3: 依存先の版は要手動確認", plugin_json,
                                      f"{required} の提供版と指定範囲を照合してください")
                    elif not match:
                        collector.add("High", "M-7-3: 依存先の版が範囲外", plugin_json,
                                      f"{required} の提供版 {actual} は指定範囲を満たしません")
        cross_dep_mps: list[str] = []
        needed = set()
        for entry in deps:
            if not isinstance(entry, dict):
                continue  # 文字列形式は同一マーケ依存で対象外
            mp_name = entry.get("marketplace")
            if not isinstance(mp_name, str) or not mp_name:
                continue
            if owner_mp and mp_name == owner_mp:
                continue  # 同一マーケットプレイス依存は対象外
            cross_dep_mps.append(mp_name)
            if isinstance(entry.get("name"), str):
                needed.add(entry["name"] + "@" + mp_name)

        if not cross_dep_mps:
            continue  # クロスマーケットプレイス依存なし

        if owner is not None:
            allowed = owner.get("allowCrossMarketplaceDependenciesOn")
            missing_mps = sorted(set(cross_dep_mps) - {m for m in (allowed if isinstance(allowed, list) else [])
                                                       if isinstance(m, str)})
            if missing_mps:
                collector.add("High", "M-2-1: 依存先の許可が不足", plugin_json, ", ".join(missing_mps))
        readme = plugin_dir / "README.md"
        if not plugin_dir.resolve().is_relative_to(scope) or _linked(readme):
            collector.add("High", "ADR-028: README が検査範囲外", plugin_json,
                          "プラグインとリンクでない README.md を含む --scope-root で確認してください")
            continue
        if not readme.is_file():
            collector.add(
                "High",
                "README.md 不在（クロスマーケットプレイス依存時 D-1/D-2/D-3 検証不可）",
                plugin_json,
                f"cross marketplace deps: {','.join(cross_dep_mps)}",
            )
            continue
        readme_text = read_text_safe(readme)
        if readme_text is None:
            collector.add(
                "High",
                "README.md 読み込み失敗",
                readme,
                f"cross marketplace deps: {','.join(cross_dep_mps)}",
            )
            continue

        # Each dependency needs its own instructions. A package's own install
        # command and marketplace registration cannot satisfy a dependency.
        sources = {}
        for config in _readme_markets(readme_text):
            sources.update(config)
        # Keep spaces and Windows path separators inside quoted arguments.
        args = re.finditer(
            r"""/plugin[ \t]+marketplace[ \t]+add[ \t]+(?:"([^"\r\n]+)"|'([^'\r\n]+)'|([^\s\x60"']+))(?=\s|\x60|$)""",
            readme_text,
        )
        adds = {m.group(1) or m.group(2) or m.group(3) for m in args}
        installs = set(re.findall(r"/plugin\s+install\s+([\w.-]+@[\w.-]+)", readme_text))
        missing = []
        for name in sorted(set(cross_dep_mps)):
            config = sources.get(name)
            source = _market_source(config)
            if not source or config.get("autoUpdate") is not True:
                missing.append("D-2(" + name + ")")
            else:
                expected = {source}
                if config["source"]["source"] == "github":
                    expected.update({"https://github.com/" + source, "https://github.com/" + source + ".git"})
                if not expected.intersection(adds):
                    missing.append("D-1(" + name + ")")
        missing.extend("D-3(" + item + ")" for item in sorted(needed - installs))
        if missing:
            collector.add(
                "High",
                "ADR-028: クロスマーケットプレイス依存時の README D-1/D-2/D-3 不揃い",
                readme,
                f"missing={','.join(missing)} cross_marketplaces={','.join(cross_dep_mps)}",
            )


# --------------------------------------------------------------------------- #
# 12. PowerShell ベタ起動の hook 検出（Bash 標準方針）
#     旧版は Bash 禁止チェックだったが、リポジトリの Bash 標準化方針 (Phase 9)
#     に伴い、検査ロジックを **反転** させた。
# --------------------------------------------------------------------------- #

# hooks.json の command フィールド先頭が `pwsh ...` / `powershell ...` で始まるパターン
# 通常運用は Bash 起動 (`bash "..."`) なので、PowerShell ベタ起動を Medium 指摘で
# 「フォールバック手順以外は Bash 起動にすべき」と促す。
_HOOK_POWERSHELL_COMMAND_PATTERN = re.compile(r"^\s*(pwsh|powershell)(\.exe)?\s+", re.IGNORECASE)


def _hook_files(target: pathlib.Path, collector: IssueCollector | None = None,
                scope: pathlib.Path | None = None) -> set[tuple[pathlib.Path, str]]:
    """旧構成のフックの設定。既定配置は各プラグイン直下のみ。単体検査でも許可範囲内の登録を照合する。"""
    single = target.is_file()
    if (single and target.suffix != ".json") or new_package(target):
        return set()
    scoped = scope is not None and target.resolve() != scope
    source = target.resolve() if scoped or single else target
    manifests = [m for m in iter_text_files(source, "plugin.json")
                 if m.parent.name in LEGACY_MANIFESTS
                 and not _is_under_template_dir(m, source) and not new_package(m)]
    if scoped and scope is not None:
        for parent in source.parents:
            if not parent.is_relative_to(scope):
                break
            for host in ("claude", "codex"):
                manifest = parent / f".{host}-plugin" / "plugin.json"
                if not _linked(manifest.parent) and not _linked(manifest) and manifest.is_file():
                    manifests.append(manifest)

    def registration(path: pathlib.Path, manifest: pathlib.Path) -> tuple[pathlib.Path, str]:
        original = target if single else target / path.relative_to(source)
        return original, "codex" if manifest.parent.name == ".codex-plugin" else "claude"

    files = set()
    inventory = set(_inventory(source))
    for manifest in manifests:
        default = manifest.parent.parent / "hooks" / "hooks.json"
        if default in inventory:
            files.add(registration(default, manifest))
    for manifest, path in _manifest_paths(source, "hooks", collector, manifests):
        files.add(registration(path, manifest))
    if single and not files and collector:
        try:
            data = json.loads(read_text_safe(target) or "{}")
        except json.JSONDecodeError:
            return files  # JSON 検査で報告
        if isinstance(data, dict) and isinstance(data.get("hooks"), dict):
            collector.add("High", "フックの対象ホストが未確認", target,
                          "登録元を含む --scope-root を指定して配置とマニフェストを確認してください")
    return files


def _hooks(target: pathlib.Path, collector: IssueCollector | None = None, *, scope: pathlib.Path | None = None):
    """ホスト別に明示した配置と既定配置を検査する。Codex には Claude の shell を要求しない。"""
    registry = pathlib.Path(__file__).resolve().parents[4] / "scripts/native/hook-events.json"
    known_events = json.loads(registry.read_text(encoding="utf-8"))
    known_events["claude"] = known_events["claude-code"]
    for path, host in sorted(_hook_files(target, collector, collector.scope_root if collector else scope)):
        try:
            data = json.loads(read_text_safe(path) or "{}")
        except json.JSONDecodeError:
            continue
        root = data.get("hooks") if isinstance(data, dict) else None
        if not isinstance(root, dict) or not root:
            if collector:
                collector.add("High", "hooks 定義がありません", path, host)
            continue
        for event, groups in root.items():
            if collector and event not in known_events[host]:
                collector.add("High", "フックイベント名が未確認", path,
                              f"{host} {event} の綴りと対象ホストの対応版を確認してください")
            if not isinstance(groups, list) or not groups:
                if collector:
                    collector.add("High", "フックイベントの構成不正", path, f"{host} {event}")
                continue
            for group in groups:
                hooks = group.get("hooks") if isinstance(group, dict) else None
                if not isinstance(hooks, list) or not hooks:
                    if collector:
                        collector.add("High", "フック処理がありません", path, f"{host} {event}")
                    continue
                for hook in hooks:
                    if not isinstance(hook, dict) or not hook.get("type"):
                        if collector:
                            collector.add("High", "フック種別がありません", path, f"{host} {event}")
                    elif hook.get("type") == "command":
                        yield path, host, event, hook


HOOK_FILES = {"claude-code": "hooks/hooks.json", "codex": "com.openai/hooks/hooks.json",
              "copilot": "com.github.copilot/hooks/hooks.json"}


def _new_hooks(target: pathlib.Path) -> Iterator[tuple[str, int]]:
    """新構成のフックの（配布先, 登録の数）。形・イベント・起動の行・失敗のときの扱いは validate が見るので、数だけを返す。"""
    for path in iter_text_files(target, "hooks.json"):
        package = new_package(path)
        if not package or package.host not in HOOK_FILES:
            continue
        adapter = package.layout == "adapter"
        if str(inner_path(path, package)) != ("hooks.json" if adapter else HOOK_FILES[package.host]):
            continue
        try:
            data = json.loads(read_text_safe(path) or "{}")
            tables = list(data["features"].values()) if adapter else [data["hooks"]]
            entries = [entry for table in tables for group in table.values() for entry in group]
            yield package.host, sum(len(entry["hooks"]) if "hooks" in entry else 1 for entry in entries)
        except (AttributeError, KeyError, TypeError, json.JSONDecodeError):
            continue  # 形の誤りは validate が報告する


def check_no_bash_invocation(target: pathlib.Path, collector: IssueCollector) -> None:
    """12. PowerShell 直接起動を検出する。"""
    for path, host, event, hook in _hooks(target, scope=collector.scope_root):
        command = hook.get("command")
        if isinstance(command, str) and _HOOK_POWERSHELL_COMMAND_PATTERN.match(command):
            collector.add("Medium", "PowerShell ベタ起動の hook 検出", path, f"{host} {event}")


def check_hook_shell_field(target: pathlib.Path, collector: IssueCollector) -> None:
    """13. ホストの変数名、実行時間の上限、shell 指定の整合性（旧構成）。新構成は登録の数だけを数える。"""
    for host, number in _new_hooks(target):
        collector.count(host.removesuffix("-code") + "_hooks", number)
    for path, host, event, hook in _hooks(target, collector):
        collector.count(host + "_hooks", 1)
        detail = f"{host} {event}"
        if host == "claude" and "shell" not in hook:
            collector.add("High", "hook の `shell` フィールド未指定", path, detail)
        elif "shell" in hook and hook["shell"] != "bash":
            collector.add("High", "hook の `shell` フィールド値が不正", path, detail)
        timeout = hook.get("timeout")
        if type(timeout) not in (int, float) or not timeout > 0:
            collector.add("Medium", "hook の timeout 未指定または不正", path, detail)
        command = hook.get("command")
        if not isinstance(command, str) or not command.strip():
            collector.add("High", "hook の command 未指定または不正", path, detail)
            continue
        var = "CLAUDE_PLUGIN_ROOT" if host == "claude" else "PLUGIN_ROOT"
        # ADR-035: a Claude Code bash hook may start the script with the bash itself ("$BASH"),
        # optionally in privileged mode with exactly one "-p".
        launcher = r'(?:bash|"\$BASH"(?: -p)?)' if host == "claude" and hook.get("shell") == "bash" else "bash"
        if not re.fullmatch(launcher + r' "\$\{' + var + r'\}/[^"\r\n]+\.sh"', command) or "/../" in command:
            collector.add("High", "hook の起動コマンドまたはホスト変数が不正", path,
                          f"{detail} の起点には {var} が必要です")


_MIT_COPYRIGHT_RE = re.compile(r"^Copyright \(c\) (\S+) (.+)$")


def _resolve_mit_template() -> "pathlib.Path | None":
    """MIT 標準文テンプレートのパスを、自分の位置から解決する（mit-license-toolkit が SSOT）。"""
    skills = pathlib.Path(__file__).resolve().parents[3]
    candidate = skills / "mit-license-toolkit" / "references" / "template" / "LICENSE"
    return candidate if candidate.is_file() else None


def _normalize_license_body(body: str) -> "list[str]":
    """copyright 行を除いた行列を返す（MIT テンプレートと比較するため）。"""
    return [line for line in body.splitlines() if not line.startswith("Copyright (c)")]


def check_mit_license(target: pathlib.Path, collector: IssueCollector) -> None:
    """11. プラグイン MIT LICENSE 配備検査（ADR-029）。

    対象: target 配下の旧構成のプラグインと、新構成の正本。正本を含まない検査では、配布物も見る。
    検査項目:
        - プラグイン直下に LICENSE が存在する（Critical）
        - LICENSE 本文が MIT 標準文と一致する（copyright 行除く、Critical）
        - Copyright (c) <year> <holder> 行に year + holder が埋まっている（Critical）
        - plugin.json.license == "MIT"（Critical）
        - README.md に「ライセンス」セクションと LICENSE への相対リンクがある（High）
    """
    template_path = _resolve_mit_template()
    if template_path is None:
        # テンプレート参照不能は環境エラー扱いで High（致命ではないが検証品質低下）
        collector.add(
            "High",
            "ADR-029: MIT LICENSE テンプレートが解決できない（環境エラー）",
            None,
            "プラグインの skills/mit-license-toolkit/references/template/LICENSE が見つかりません",
        )
        return

    template_normalized = _normalize_license_body(template_path.read_text(encoding="utf-8"))

    reviewed_dirs = set()
    for plugin_json, plugin_dir in plugin_manifests(target):
        # references/templates/ 配下のテンプレートファイル（プレースホルダ込み）は除外
        if "templates" in plugin_json.parts:
            continue

        # plugin.json.license == "MIT" 検査
        text = read_text_safe(plugin_json)
        if text is not None:
            try:
                data = json.loads(text)
                license_value = data.get("license") if isinstance(data, dict) else None
                if license_value != "MIT":
                    collector.add(
                        "Critical",
                        "ADR-029: plugin.json.license != \"MIT\"",
                        plugin_json,
                        f"license={license_value!r} (期待値: \"MIT\")",
                    )
            except json.JSONDecodeError:
                pass  # JSON 不正は別チェックで検出済み

        # LICENSE 存在検査
        if plugin_dir in reviewed_dirs:
            continue
        reviewed_dirs.add(plugin_dir)
        license_path = plugin_dir / "LICENSE"
        if not license_path.is_file():
            collector.add(
                "Critical",
                "ADR-029: プラグイン直下 LICENSE 不在",
                license_path,
                "MIT 標準文 + Copyright 行を mit-license-toolkit で配備すること",
            )
            continue

        # LICENSE 本文の MIT 標準文一致検査
        license_text = read_text_safe(license_path)
        if license_text is None:
            collector.add("Critical", "ADR-029: LICENSE 読み込み失敗", license_path, "")
            continue

        if _normalize_license_body(license_text) != template_normalized:
            collector.add(
                "Critical",
                "ADR-029: LICENSE 本文が MIT 標準文と不一致",
                license_path,
                "license-policy.md 節 2.2 の標準文と一字一句一致させること",
            )
            continue

        # Copyright 行検査
        copyright_lines = [line for line in license_text.splitlines() if line.startswith("Copyright (c)")]
        if not copyright_lines:
            collector.add(
                "Critical",
                "ADR-029: LICENSE に Copyright 行がない",
                license_path,
                "Copyright (c) <year> <holder> を含めること",
            )
        else:
            match = _MIT_COPYRIGHT_RE.match(copyright_lines[0])
            if not match:
                collector.add(
                    "Critical",
                    "ADR-029: Copyright 行の書式が不正",
                    license_path,
                    f"line: {copyright_lines[0]}",
                )
            else:
                year, holder = match.group(1).strip(), match.group(2).strip()
                if not year or not holder or "{" in year or "{" in holder:
                    collector.add(
                        "Critical",
                        "ADR-029: Copyright 行に year/holder が空またはプレースホルダ残存",
                        license_path,
                        f"year={year!r} holder={holder!r}",
                    )

        # README ライセンスセクション検査（プラグインのみ、High）
        readme = plugin_dir / "README.md"
        if not readme.is_file():
            collector.add("High", "ADR-029: README.md 不在", readme, "ライセンスの相対リンクが必要です")
        else:
            readme_text = read_text_safe(readme)
            if readme_text is not None:
                has_license_section = bool(
                    re.search(r"^##\s+ライセンス\b", readme_text, re.MULTILINE)
                    or re.search(r"^##\s+License\b", readme_text, re.MULTILINE)
                )
                has_license_link = bool(re.search(r"\[[^\]\n]+\]\((?:\./)?LICENSE\)", readme_text))
                if not (has_license_section and has_license_link):
                    missing = []
                    if not has_license_section:
                        missing.append("「## ライセンス」セクション")
                    if not has_license_link:
                        missing.append("LICENSE への相対リンク")
                    collector.add(
                        "High",
                        "ADR-029: README に「ライセンス」セクションまたは LICENSE リンクが不在",
                        readme,
                        f"missing={','.join(missing)}",
                    )


# --------------------------------------------------------------------------- #
# PSScriptAnalyzer 連携（B-1）は廃止 (Bash 標準運用への移行に伴い、
# extension-toolkit から PSModule / PSScriptAnalyzer 機能を削除)。
# 必要な PowerShell コードレビューは extension-review のメイン LLM レビューで
# カバーする（AST ベースの静的解析は PSGallery 依存のため非対応とする）。
# --------------------------------------------------------------------------- #


# --------------------------------------------------------------------------- #
# Python 子プロセス起動の Start-Job ラッパー必須化チェック（automated-checks.md 実行手順）
# --------------------------------------------------------------------------- #

_PY_DIRECT_INVOCATION_PATTERN = re.compile(
    r"""(?<!\w)              # 単語の先頭
    &\s+                     # PowerShell の `&` 呼び出し演算子
    [^\n]*?                  # 中間（venv パス等）
    python(?:\.exe)?         # python 本体
    [^\n]*?                  # 引数
    \.py\b                   # スクリプト末尾
    """,
    re.VERBOSE,
)
_START_PROCESS_NONEWWINDOW_PATTERN = re.compile(
    r"Start-Process\b[\s\S]{0,400}?-NoNewWindow",
    re.IGNORECASE,
)
_PY_HANG_EXCLUDED_DIRS = {
    "templates", "template", "evals", "checklists",
}
_PY_HANG_EXCLUDED_FILES = {
    "automated-checks.md",
    "powershell-pitfalls.md",
    "scripts-policy.md",
    "python-subprocess-hang-windows.md",
    "run_checks.py",
}


def _path_excluded_for_py_hang(path: pathlib.Path, target: pathlib.Path) -> bool:
    """Python 直起動チェックの除外判定."""
    try:
        rel_parts = path.relative_to(target).parts
    except ValueError:
        rel_parts = ()
    if any(part in _PY_HANG_EXCLUDED_DIRS for part in rel_parts):
        return True
    if path.name in _PY_HANG_EXCLUDED_FILES:
        return True
    return False


def _unsafe_python_lines(lines: list[str], start: int) -> Iterator[tuple[int, str]]:
    """Track Start-Job script blocks within one executable example, not across files."""
    depth = 0
    pending = ""
    for offset, raw in enumerate(lines):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.endswith("`"):
            pending += line[:-1] + " "
            continue
        line = pending + line
        pending = ""
        # Ignore braces in quoted arguments and comments. Keep argument text
        # for detecting a quoted interpreter path.
        tokens = re.sub(r"""'(?:''|[^'])*'|"(?:`.|[^"])*"|#.*""", " ", line)
        if depth == 0 and re.search(r"\bStart-Job\b[^;{}]*\{", tokens, re.I):
            depth = tokens[tokens.index("{"):].count("{") - tokens.count("}")
            if not re.search(r"\}\s*;", tokens):
                depth = max(depth, 0)
                continue
            line = line.rsplit("}", 1)[-1]
            depth = 0
        elif depth:
            depth += tokens.count("{") - tokens.count("}")
            if depth > 0:
                continue
            line = line.rsplit("}", 1)[-1]
            depth = 0
        if (_PY_DIRECT_INVOCATION_PATTERN.search(line)
                or (_START_PROCESS_NONEWWINDOW_PATTERN.search(line)
                    and re.search(r"\bpython(?:3|\.exe)?\b|\$py\b|\.py\b", line, re.I))):
            yield start + offset, line


def check_python_start_job_wrapper(target: pathlib.Path, collector: IssueCollector) -> None:
    """15. Check actual PowerShell launch examples, including runnable fences.

    A Python source file alone does not imply the host shell or require a
    particular .sh filename. Neither a separate helper nor a mention of
    Wait-Job makes an unrelated direct invocation safe.
    """
    if not target.is_dir():
        return
    for pattern in ("*.md", "*.ps1"):
        for path in iter_text_files(target, pattern):
            if _path_excluded_for_py_hang(path, target):
                continue
            text = read_text_safe(path)
            if not text:
                continue
            if path.suffix.lower() == ".md":
                blocks = list(script_fences(text, powershell_only=True))
                for n, _, line in iter_inspectable_lines(path, text):
                    if not _DISPLAY_SAMPLE.search(line):
                        blocks.append((n - 1, [line]))
            else:
                blocks = [(0, text.splitlines())]
            for start, lines in blocks:
                for number, line in _unsafe_python_lines(lines, start + 1):
                    collector.add(
                        "High",
                        "PowerShell からの Python 直起動。Start-Job 経由で実行する",
                        path,
                        mask_preview(line),
                        line=number,
                    )



# --------------------------------------------------------------------------- #
# 16. バージョン更新漏れ検出（versioning.md V-2-1 機械チェック）
# --------------------------------------------------------------------------- #


def _git_program(target: pathlib.Path) -> str | None:
    """PATH から git を探す。検査するリポジトリの中を指す項目と、相対の項目は使わない。

    Windows は、名前だけで起こすと、作業ディレクトリに置かれた git.exe を先に使う。だから絶対パスで起こす。
    """
    name = "git.exe" if os.name == "nt" else "git"
    here = target.resolve()
    opened = [here]
    for place in (here, *here.parents):
        if (place / ".git").exists():
            opened.append(place)
        if (place / ".git").is_dir():
            break
    for item in os.environ.get("PATH", "").split(os.pathsep):
        if not os.path.isabs(item):
            continue
        try:
            program = (pathlib.Path(item) / name).resolve()
            usable = program.is_file() and os.access(program, os.X_OK)
        except OSError:
            continue
        if usable and not any(program.is_relative_to(place) for place in opened):
            return str(program)
    return None


def _git_environment() -> dict[str, str]:
    """git に渡す環境。GIT_ の変数を外し、信頼するリポジトリの指定（safe.directory）だけを残す。

    隔離したアカウントで命令を動かすホスト（Codex の Windows など）は、所有者の違うリポジトリを、GIT_CONFIG_COUNT の組で使えるようにする。
    """
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    count = os.environ.get("GIT_CONFIG_COUNT", "")
    pairs = [(os.environ.get(f"GIT_CONFIG_KEY_{i}", ""), os.environ.get(f"GIT_CONFIG_VALUE_{i}"))
             for i in range(int(count) if re.fullmatch(r"[0-9]{1,3}", count) else 0)]
    trusted = [value for key, value in pairs if key.lower() == "safe.directory" and value is not None]
    for i, value in enumerate(trusted):
        env.update({"GIT_CONFIG_COUNT": str(len(trusted)), f"GIT_CONFIG_KEY_{i}": "safe.directory", f"GIT_CONFIG_VALUE_{i}": value})
    return env


def _git_run(cwd: pathlib.Path, *args: str, data: bytes | None = None, settings: tuple[str, ...] = ()) -> bytes | None:
    """呼び出し元の Git 環境でなく、対象 worktree のみを読み取る。対象は -C で渡し、git はこのスクリプトの場所から起こす。"""
    program = _git_program(cwd)
    if program is None:
        return None
    env = _git_environment()
    env.update(GIT_ALLOW_PROTOCOL="none", GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0")
    try:
        proc = subprocess.run(
            [program, "--no-optional-locks", "-C", str(cwd), "-c", "core.fsmonitor=false", *settings, "--literal-pathspecs", *args],
            cwd=pathlib.Path(__file__).resolve().parent, env=env, input=data, capture_output=True, timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return proc.stdout if proc.returncode == 0 else None


def _without_filters(repo: pathlib.Path) -> tuple[str, ...] | None:
    """作業中の内容を比べるときに Git が起こす変換の命令（filter）を、空で上書きする指定。打ち消せなければ None。

    命令はリポジトリの設定に書かれている。受け取ったリポジトリの設定は信頼できない。
    """
    raw = _git_run(repo, "config", "--null", "--name-only", "--get-regexp", r"^filter\.")
    names = sorted({key.rpartition(".")[0] for key in (raw or b"").decode("utf-8", errors="replace").split("\0") if key})
    if any("=" in name for name in names):
        return None
    return tuple(part for name in names for key, value in (("clean", ""), ("process", ""), ("required", "false")) for part in ("-c", f"{name}.{key}={value}"))


def _versions(repo: pathlib.Path, specs: set[str]) -> dict[str, str | None]:
    """該当履歴のマニフェストだけを一括取得する。新設前のファイルは比較対象外。"""
    if not specs:
        return {}
    lines = sorted(specs)
    if any("\n" in spec or "\r" in spec for spec in lines):
        raise ValueError("Invalid Git path")
    raw = _git_run(repo, "cat-file", "--batch", data=("\n".join(lines) + "\n").encode("utf-8"))
    if raw is None:
        raise ValueError("git cat-file failed")
    result = {}
    start = 0
    for spec in lines:
        end = raw.index(b"\n", start)
        header = raw[start:end]
        start = end + 1
        if header.endswith(b" missing"):
            continue
        size = int(header.split()[-1])
        body = raw[start:start + size]
        start += size + 1
        try:
            record = json.loads(body)
        except (UnicodeError, json.JSONDecodeError):
            record = None
        result[spec] = record.get("version") if isinstance(record, dict) else None
    return result


def _version_tuple(value: Any) -> tuple[int, ...] | None:
    if not isinstance(value, str) or not re.fullmatch(r"(?:0|[1-9]\d{0,14})(?:\.(?:0|[1-9]\d{0,14})){2}", value):
        return None
    return tuple(map(int, value.split(".")))


def check_version_bump(target: pathlib.Path, collector: IssueCollector) -> None:
    """16. 旧構成の版。各変更コミットとその第1親、未コミットの作業と HEAD を区別する。

    「全てのコミットで上げる」は旧構成だけの決まり。新構成は配布物の差で判定するので、validate が見る（ADR-106）。
    """
    status = collector.version_check
    status.update(status="skipped", base=collector.base, commits=0, compared=0)
    manifests = [
        p for p in iter_text_files(target, "plugin.json")
        if p.parent.name in LEGACY_MANIFESTS and not _is_under_template_dir(p, target) and not new_package(p)
    ]
    if not manifests:
        new = any(new_package(p) for p in _inventory(target))
        status["reason"] = "新構成の版は validate で確かめる" if new else "対象プラグインなし"
        return
    directory = target if target.is_dir() else target.parent
    root = _git_run(directory, "rev-parse", "--show-toplevel")
    if not root:
        status["reason"] = "Git リポジトリを特定できません"
        return
    repo = pathlib.Path(root.decode("utf-8").strip()).resolve()
    head = _git_run(repo, "rev-parse", "--verify", "HEAD")
    if not head:
        status["reason"] = "初回コミット前"
        return
    refs = [collector.base] if collector.base else ["origin/main", "main"]
    for ref in refs:
        # 引数に見える名前は、git に渡さない。--end-of-options を rev-parse が受けるのは、Git 2.30 から。
        base = None if ref.startswith("-") else _git_run(repo, "rev-parse", "--verify", ref + "^{commit}")
        if base:
            break
    else:
        status["reason"] = "比較元を解決できません。--base を指定してください"
        if collector.base:
            collector.add("High", "版検査の比較元が無効", target, status["reason"])
        return
    status.update(base=ref, base_sha=base.decode("ascii").strip(), head=head.decode("ascii").strip())
    roots: dict[str, list[pathlib.Path]] = {}
    for manifest in manifests:
        prefix = manifest.resolve().parent.parent.relative_to(repo).as_posix()
        roots.setdefault("" if prefix == "." else prefix + "/", []).append(manifest)

    # ファイル名は NUL で区切り、rename では移動元・移動先の両方を検査する。
    paths = [prefix or "." for prefix in roots]
    history = _git_run(repo, "log", "--first-parent", "--diff-merges=first-parent", "--no-renames",
                       "--format=%x00%x00%H %P", "--name-only", "-z",
                       status["base_sha"] + "..HEAD", "--", *paths)
    settings = _without_filters(repo)
    dirty = None if settings is None else _git_run(repo, "status", "--porcelain=v1", "--no-renames", "--ignore-submodules=dirty", "-z", "--", *paths, settings=settings)
    if history is None or dirty is None:
        status["reason"] = "Git 履歴または変更一覧の取得失敗"
        collector.add("High", "版検査未実施", target, status["reason"])
        return

    checks = []
    specs = set()
    def register(before: str, after: str, changed: list[str]) -> None:
        for prefix, targets in roots.items():
            if not any(name.startswith(prefix) for name in changed):
                continue
            for path in targets:
                rel = path.resolve().relative_to(repo).as_posix()
                prior = f"{before}:{rel}"
                current = f"{after}:{rel}" if after else None
                specs.add(prior)
                if current:
                    specs.add(current)
                checks.append((path, prior, current, after[:12] or "worktree"))

    for chunk in history.decode("utf-8", errors="replace").split("\0\0"):
        header, _, names = chunk.lstrip("\0").partition("\0")
        revisions = header.split()
        if len(revisions) >= 2:
            status["commits"] += 1
            register(revisions[1], revisions[0], names.lstrip("\n").split("\0"))
    if dirty:
        register(status["head"], "", [row[3:] for row in dirty.decode("utf-8", errors="replace").split("\0") if row])

    versions = _versions(repo, specs)
    for manifest, old, new, revision in checks:
        if old not in versions or (new and new not in versions):
            continue  # 導入前、または新設・廃止時のマニフェスト
        if new:
            current = versions[new]
        else:
            try:
                record = json.loads(read_text_safe(manifest) or "{}")
            except json.JSONDecodeError:
                record = None
            current = record.get("version") if isinstance(record, dict) else None
        previous = _version_tuple(versions[old])
        latest = _version_tuple(current)
        status["compared"] += 1
        if not latest or (previous and latest <= previous):
            collector.add("High", f"バージョン更新漏れ: {manifest.parent.parent.name}", manifest,
                          f"{revision} の版を直前の版と照合してください（V-2-1）")
    status["status"] = "completed"


def check_command_skill_name_collision(target: pathlib.Path, collector: IssueCollector) -> None:
    """17. 既定配置と明示配置のコマンド名を同一プラグインのスキル名と比較する。"""
    names = {(s.parent.parent.parent, s.parent.name) for s in iter_text_files(target, "skills/*/SKILL.md")}
    for command, plugin_dir in command_files(target).items():
        if (plugin_dir, command.stem) in names:
            collector.add(
                "Critical", "P-1-7: コマンド名とスキル名が衝突（conventions-naming.md 節 1.1）",
                command, f"{command.relative_to(plugin_dir)} と skills/{command.stem}/ が同じ名前です。",
            )


_SCRIPT_LANGUAGES = {"bash", "sh", "zsh", "shell", "powershell", "ps1", "pwsh", "python", "python3", "py",
                     "js", "javascript", "node", "ts", "typescript"}
_DISPLAY_SAMPLE = re.compile(
    r"(?:擬似コード|疑似コード|参考実装|実行しない|実行禁止|構文例|文法例|出力例|設定例|設定ファイル例|表示例|"
    r"NG\s*(?:/|・|と)\s*OK\s*例|(?:example|display)[ -]only|pseudocode\s*:)", re.I,
)


def script_fences(text: str, *, powershell_only: bool = False) -> Iterator[tuple[int, list[str]]]:
    """CommonMark の閉じフェンスを追跡。表示専用の例と構成データは集計しない。"""
    fence = ""
    language = ""
    context = ""
    body: list[str] = []
    start = 0
    for n, line in enumerate(text.splitlines(), 1):
        match = _FENCE_PATTERN.match(line.lstrip())
        if not fence:
            if match:
                fence = match[1]
                language = (match[2].strip().lower().split() or [""])[0]
                body = []
                start = n
            elif line.strip():
                context = line.strip()
        elif match and match[1][0] == fence[0] and len(match[1]) >= len(fence) and not match[2].strip():
            if powershell_only:
                if language in {"powershell", "ps1", "pwsh"} and not _DISPLAY_SAMPLE.search(context):
                    yield start, body
            elif language in _SCRIPT_LANGUAGES and not _DISPLAY_SAMPLE.search(context):
                if body and not _DISPLAY_SAMPLE.search(body[0]):
                    lines = [s for s in body if not s.startswith(("#", "//"))]
                    if language in {"bash", "sh", "zsh", "shell", "powershell", "ps1", "pwsh"}:
                        # Count commands split over continuation lines once.
                        continuation = "`" if language in {"powershell", "ps1", "pwsh"} else "\\"
                        joined = []
                        for s in lines:
                            if joined and (len(joined[-1]) - len(joined[-1].rstrip(continuation))) % 2:
                                joined[-1] = joined[-1][:-1] + " " + s
                            else:
                                joined.append(s)
                        lines = joined
                    if len(lines) >= 6 or (len(lines) == 5 and any(
                        re.search(r"\b(?:if|for|while|function)\b", s) for s in lines
                    )):
                        yield start, lines
            fence = ""
            context = ""
        elif powershell_only or line.strip():
            body.append(line.strip())


def _uses_shared_setup(plugin: pathlib.Path, files: set[pathlib.Path]) -> bool:
    """環境のスクリプトを共有の正本（sources/_shared/venv/）から使うか。配布物では複製、正本では targets.json の shared で見る。"""
    if all(plugin / "scripts" / "_shared" / "venv" / name in files for name in ("setup_venv.sh", "teardown_venv.sh")):
        return True
    package = new_package(plugin)
    if package is None or package.layout != "source":
        return False
    try:
        shared = json.loads(read_text_safe(plugin.parent / "targets.json") or "").get("shared")
    except (ValueError, AttributeError):
        return False
    return isinstance(shared, list) and "venv" in shared


def _check_python_setup(plugin: pathlib.Path, setup: pathlib.Path, sources: list[pathlib.Path],
                        files: set[pathlib.Path], collector: IssueCollector) -> None:
    """SP-3 の外部依存を静的に検出する。検査対象の Python は実行しない。setup は共通のセットアップの置き場。"""
    local = {p.stem for p in sources} | {p.parent.name for p in sources if p.name == "__init__.py"}
    imports = set()
    for path in sources:
        try:
            tree = ast.parse(read_text_safe(path) or "")
        except (SyntaxError, ValueError, RecursionError):
            collector.add("High", "Python スクリプトの構文不正", path, "外部依存の判定ができません")
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.update(alias.name.partition(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                imports.add(node.module.partition(".")[0])
    if imports - local - sys.stdlib_module_names:
        for name in ("requirements.txt",) if _uses_shared_setup(plugin, files) else ("setup_venv.sh", "teardown_venv.sh", "requirements.txt"):
            path = setup / name
            if path not in files or not (read_text_safe(path) or "").strip():
                collector.add("High", "外部 Python 依存の共通セットアップ不足", path,
                              f"プラグイン共通の {name} が必要です")


def _check_reference_indexes(plugin: pathlib.Path, files: set[pathlib.Path],
                             collector: IssueCollector) -> None:
    """P-8.5-2. references/ の直下の各フォルダは、子孫の相対パスと用途を並べた索引を持つ（claude-md-policy.md）。

    新構成では、索引の見出しを決めず、README を一覧に求めない。正本には references/CLAUDE.md も要る。
    """
    base = plugin / "references"
    package = new_package(plugin)
    grouped: dict[pathlib.Path, list[pathlib.Path]] = {}
    held = False
    for path in sorted(files):
        if not path.is_relative_to(base):
            continue
        rel = path.relative_to(base)
        if package and rel.parts[0] == "scripts":
            continue  # 置き場の誤りとして報告する
        held = True
        if path.name in {"README.md", "CLAUDE.md"} and (
                package or len(rel.parts) <= 2 or not {"template", "templates"}.intersection(rel.parts[:-1])):
            continue
        if len(rel.parts) > 1:
            grouped.setdefault(base / rel.parts[0], []).append(path)
    if package and package.layout == "source" and held and base / "CLAUDE.md" not in files:
        collector.add("High", "共通資料の索引が未確認", base / "CLAUDE.md", "作業ごとに読む資料を示す索引が必要です")
    for folder, children in grouped.items():
        index = folder / "CLAUDE.md"
        body = read_text_safe(index) if index in files else None
        if body is None:
            collector.add("High", "共通資料の索引が未確認", index,
                          "直下フォルダの CLAUDE.md に子孫の相対パスと用途を記載してください")
            continue
        sections = re.split(r"(?m)^##[ \t]+([^\n]+)\n", body)
        contents = {title.strip(): text.strip() for title, text in zip(sections[1::2], sections[2::2])}
        for title in () if package else ("目的", "利用ルール", "ファイル一覧"):
            if not any(key.startswith(title) and text for key, text in contents.items()):
                collector.add("High", "共通資料の索引に必須の説明がない", index, f"{title} を記載してください")
        # A second table may be organized by language or responsibility.
        # Match paths and roles across the index, including those detail tables.
        rows = [line.strip().strip("|").split("|") for line in body.splitlines() if "|" in line]
        for path in children:
            name = re.escape(path.relative_to(folder).as_posix())
            pattern = re.compile(r"(?<![\w./-])(?:\./)?" + name + r"(?![\w./-])")
            matches = [row for row in rows if any(pattern.search(cell) for cell in row)]
            if not matches:
                collector.add("High", "共通資料の索引に相対パスがない", path,
                              "直下フォルダの CLAUDE.md にこの相対パスと用途を記載してください")
            elif not any(any(cell.strip() and not pattern.search(cell) for cell in row) for row in matches):
                collector.add("High", "共通資料の索引に用途がない", path, "ファイル一覧に用途を記載してください")


@functools.lru_cache(maxsize=None)
def _has_legacy_manifest(folder: pathlib.Path) -> bool:
    return any((folder / place / "plugin.json").is_file() for place in LEGACY_MANIFESTS)


def _inside_legacy_plugin(path: pathlib.Path) -> bool:
    """旧構成のプラグインの中のファイルか。manifest の無い書きかけも、plugins/ の下なら含める。"""
    return any(folder.parent.name == "plugins" or _has_legacy_manifest(folder) for folder in pathlib.Path(os.path.abspath(path)).parents)


def _in_legacy_plugin(root: pathlib.Path) -> bool:
    """旧構成のプラグインか、その中のスキルか。どのプラグインにも属さないスキルには、旧構成の置き場の規則を当てない。"""
    root = pathlib.Path(os.path.abspath(root))
    named = root.parent.name == "plugins" or (root.parent.name == "skills" and root.parent.parent.parent.name == "plugins")
    return named or any(_has_legacy_manifest(folder) for folder in (root, *root.parents))


def check_script_layout(target: pathlib.Path, collector: IssueCollector) -> None:
    """18. 実行用の長いフェンス、置き場の誤り、スキル内の重複セットアップを検出する。

    実行ファイルの置き場は、旧構成が references/scripts/、新構成が scripts/（ADR-101）。互いの置き場は誤りにする。
    新構成のスキルの中のセットアップと依存の定義は、validate が見る。
    """
    def skipped(path: pathlib.Path) -> bool:
        parts = path.relative_to(target).parts
        return bool({"templates", "template", "tests", ".agent"}.intersection(parts)) or ("evals" in parts and path.suffix != ".md")

    files = set(iter_text_files(target))
    plugin_dirs = {root for manifest, root in plugin_manifests(target) if not skipped(manifest) and root.is_relative_to(target)}
    skill_dirs = {p.parent for p in iter_text_files(target, "SKILL.md") if not skipped(p) and p.parent.is_relative_to(target)}
    python_sources = []
    for p in iter_text_files(target):
        if skipped(p):
            continue
        parts = p.relative_to(target).parts
        new = new_package(p) is not None
        if p.suffix == ".py" and "scripts" in parts and (new or "references" in parts):
            python_sources.append(p)
        if p.suffix == ".md" and not {"frameworks", "languages"}.intersection(parts):
            for n, lines in script_fences(read_text_safe(p) or ""):
                collector.add("High", "実行用インラインスクリプト", p, f"実行行 {len(lines)} 行。共通処理は "
                              f"{'scripts/' if new else 'references/scripts/'} に配置してください", n)
    for plugin in sorted(plugin_dirs):
        _check_reference_indexes(plugin, files, collector)
        setup = plugin / ("scripts/setup" if new_package(plugin) else "references/scripts/setup")
        _check_python_setup(plugin, setup, [p for p in python_sources if p.is_relative_to(plugin)], files, collector)
    executables = sorted(p for p in files if p.suffix.lower() in {".sh", ".py", ".ps1", ".mjs"})
    requirements = sorted(p for p in files if p.name == "requirements.txt")
    for root in sorted(plugin_dirs | skill_dirs):
        new = new_package(root) is not None
        legacy = not new and _in_legacy_plugin(root)
        for path in executables:
            if not path.is_relative_to(root / "references"):
                continue
            parts = path.relative_to(root / "references").parts
            if parts[0] != "scripts" and not {"templates", "template", "tests", "evals"}.intersection(parts):
                collector.add("High", "references 直下の scripts 外に実行ファイル" if legacy else "references に実行ファイル", path,
                              f"配布する実行ファイルは {'references/scripts/' if legacy else 'scripts/'} に配置してください")
        if new and (root / "references" / "scripts").is_dir():
            collector.add("High", "references/scripts の旧配置", root / "references" / "scripts",
                          "scripts/<業務>/ に配置してください（ADR-101）")
        if not legacy:
            continue
        if (root / "scripts").is_dir():
            collector.add("High", "直下 scripts の旧配置", root / "scripts", "references/scripts/ に配置してください")
        if root in skill_dirs:
            for name in ("setup_venv.sh", "teardown_venv.sh"):
                script = root / "references" / "scripts" / "setup" / name
                if script.is_file():
                    collector.add("High", "スキル固有の仮想環境管理", script, "プラグイン単位に集約してください")
            for file in requirements:
                if file.is_relative_to(root):
                    collector.add("High", "個別スキルの依存定義", file, "プラグイン単位に集約してください")


# path-portability.md の 5 節の「ホストの前提」。旧構成では check.mjs が不合格にする。
# 資料には、生成先の表記を説明するものがあるので、本文だけを見る。
HOST_TERMS = re.compile(r"\b(?:CLAUDE|CODEX)_\w+|\b(?:COPILOT_)?PLUGIN_(?:ROOT|DATA)\b"
                        r"|\.(?:claude|codex)[\\/]|\bAskUserQuestion\b|\bSkill\(")


def check_host_terms(target: pathlib.Path, collector: IssueCollector) -> None:
    """20. 新構成の SKILL.md の本文は全ての配布物で同一なので、ホストの変数・設定ディレクトリ・道具の名前を書かない（ADR-102）。"""
    for skill in iter_text_files(target, "SKILL.md"):
        if not new_package(skill) or _is_under_template_dir(skill, target):
            continue
        text = read_text_safe(skill) or ""
        for number, line in enumerate(text.splitlines(), start=1):
            if found := HOST_TERMS.search(line):
                collector.add("High", "共通の本文にホスト固有の語（ADR-102）", skill,
                              f"{found[0]}。ホストでの行い方は references/host.md、生成先の表記は資料に分けてください", line=number)


# --------------------------------------------------------------------------- #
# メインフロー
# --------------------------------------------------------------------------- #

CHECKS = [
    ("SKILL.md 200 行制約", check_skill_md_line_count),
    ("パスポータビリティ", check_path_portability),
    ("プレースホルダ残存", check_placeholders),
    ("frontmatter valid", check_frontmatter_valid),
    ("JSON valid", check_json_valid),
    ("U+00A7 記号検出", check_section_symbol),
    ("必須セクション存在", check_required_sections),
    ("description 文字数", check_description_length),
    ("argument-hint 必須（ADR-023）", check_argument_hint),
    ("シークレット混入", check_secrets),
    ("クロスマーケ依存時 README D-1/D-2/D-3 揃い（ADR-028 / R-2-7）", check_cross_marketplace_readme),
    ("プラグイン MIT LICENSE 配備（ADR-029）", check_mit_license),
    ("PowerShell ベタ起動の hook 検出（Bash 標準方針、shell-preference.md）", check_no_bash_invocation),
    ("hook の shell フィールド明示（Bash 標準、shell-preference.md）", check_hook_shell_field),
    # PSScriptAnalyzer 静的解析（B-1）は extension-toolkit から削除済み (Bash 標準移行)
    ("Python 直起動禁止 / Start-Job ラッパー必須（automated-checks.md 実行手順）", check_python_start_job_wrapper),
    ("バージョン更新漏れ検出（versioning.md V-2-1）", check_version_bump),
    ("コマンド名とスキル名の衝突（conventions-naming.md 節 1.1 / P-1-7）", check_command_skill_name_collision),
    ("スクリプトの配置と実行用フェンス", check_script_layout),
    ("Codex 単体エージェントの必須項目", check_agent_toml),
    ("共通の本文のホスト固有の語（ADR-102、新構成）", check_host_terms),
]


def _adapters_of(target: pathlib.Path, collector: IssueCollector) -> list[pathlib.Path]:
    """正本（sources/<名前> か その core/）を渡されたら、同じプラグインのアダプターも検査に加える。"""
    here = pathlib.Path(os.path.abspath(target))
    package = new_package(here / "core") if here.parent.name == "sources" else new_package(here)
    if not package or package.layout != "source" or here not in {package.root, package.root.parent}:
        return []
    folder = package.root.parents[2] / "client-adapters"
    found = [path for host in OUTPUT_TARGETS if (path := folder / host / package.name).is_dir() and not _linked(path)]
    inside = [path for path in found if path.resolve().is_relative_to(collector.scope_root)]
    if len(inside) < len(found):
        collector.leave(f"client-adapters/*/{package.name}", "検査範囲の外。--scope-root にリポジトリのルートを指定する")
    return inside


def _list_packages(roots: list[pathlib.Path], collector: IssueCollector) -> list[dict[str, str]]:
    """見つけたプラグインと構成。新構成のうち、ここで見ていないことを not_checked に残す。"""
    layouts = {}
    for root in roots:
        for manifest, plugin in plugin_manifests(root):
            if not new_package(plugin) and not _is_under_template_dir(manifest, root):
                layouts[pathlib.Path(os.path.abspath(plugin))] = ("legacy", plugin.name)
        for path in _inventory(root):
            if package := new_package(path):
                layouts[package.root] = (package.layout, package.name)
        for name in sorted({output.name for output in copied_outputs(root)}):
            collector.leave(f"distributions/*/{name}", "中身は正本で見た。写しであることは validate の生成差分で確かめる")
    for name in sorted({name for layout, name in layouts.values() if layout in {"source", "adapter", "output"}}):
        collector.leave(name, "規格・配置・分類・リンク・生成差分・版・公開範囲・フックの登録の形・証跡は validate で確かめる")

    def shown(path: pathlib.Path) -> str:
        scope = collector.scope_root
        return path.resolve().relative_to(scope).as_posix() if path.resolve().is_relative_to(scope) else str(path)
    return [{"path": shown(path), "layout": layout} for path, (layout, _) in sorted(layouts.items())]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--target", required=True, help="レビュー対象のディレクトリまたはファイル（新構成と旧構成のどちらでもよい）")
    parser.add_argument("--output", required=True, help="検査結果を書き出す JSON ファイルパス")
    parser.add_argument("--base", help="旧構成の版検査の基準コミット。省略時は origin/main、main の順")
    parser.add_argument(
        "--scope-root",
        default=None,
        help="パストラバーサル防止のため target がこの配下にあることを保証する基準ディレクトリ",
    )
    args = parser.parse_args()

    target = pathlib.Path(args.target)
    if not target.exists():
        # 進捗ログは ASCII で出して文字化けを回避
        print(f"[ERROR] target not found: {target}", file=sys.stderr)
        return 2

    scope_root = pathlib.Path(args.scope_root) if args.scope_root else target
    if not scope_root.exists():
        print(f"[ERROR] scope-root not found: {scope_root}", file=sys.stderr)
        return 2
    try:
        assert_in_scope(scope_root, target)
    except ValueError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2

    collector = IssueCollector(args.base)
    collector.scope_root = scope_root.resolve()
    roots = [target, *_adapters_of(target, collector)]
    packages = _list_packages(roots, collector)
    checks = []
    for label, fn in CHECKS:
        prior = len(collector.issues)
        status = "ok"
        try:
            for root in roots:
                fn(root, collector)
            if fn == check_version_bump and collector.version_check.get("status") == "skipped":
                status = "skipped"
            elif len(collector.issues) > prior:
                status = "findings"
            print(f"[{status.upper()}] {label}")
        except Exception as exc:  # noqa: BLE001
            status = "error"
            print(f"[ERROR] check failed: {label}: {type(exc).__name__}", file=sys.stderr)
            collector.add("High", f"check failed: {label}", None, type(exc).__name__)
        checks.append({"name": label, "status": status, "issue_count": len(collector.issues) - prior})
    for item in collector.not_checked:
        print(f"[NOT CHECKED] {item['what']}: {item['reason']}")

    output_path = pathlib.Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    result = {
        "target": str(target),
        "scope_root": str(scope_root),
        "issue_count": len(collector.issues),
        "by_severity": collector.by_severity(),
        "issues": collector.issues,
        "packages": packages,
        "not_checked": collector.not_checked,
        "counts": collector.counts,
        "checks": checks,
        "version_check": collector.version_check,
    }
    output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[DONE] wrote {output_path} (issues={len(collector.issues)})")
    return 1 if any(c["status"] == "error" for c in checks) else 0


if __name__ == "__main__":
    sys.exit(main())
