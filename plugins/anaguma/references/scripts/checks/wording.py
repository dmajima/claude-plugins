"""語の検査（持ち込まない振る舞い・フックの機能の文の語）。

- check_conduct: 認可の事前宣言・確認や停止の抑止・bypassPermissions の指示・固定されていない外部取得・
  MCP の自動起動の書き方が、SKILL.md・commands・agents・references（プラグインとスキルの。scripts は試験の外の md〔各フォルダの
  CLAUDE.md と、規則の文書の hooks-contract.md・records-compat.md。モデルが読む文書〕と、フックの入口のスクリプト〔references/scripts/hooks/
  の直下の claude-*.sh・codex-*.sh。フックの設定の command が起こす一段目で、すべての道具の呼び出しで動く〕だけ。licenses・出典台帳・
  README を除く）・plugin.json（Claude Code と Codex。Codex の interface の defaultPrompt はモデルに送る文）・
  フックの設定（adapters/ の直下の *.json）に 0 件。命令や設定の形で書いたものを探す
  （使わない旨の説明の文は当たらないようにしてある。「」で囲んだ利用者の求めの例などの言及は除く）
- check_hooks: フックに依存する機能の文（「フック」「診断区間」を含む文。文は「。」・改行・表の「|」で区切る）に
  「防止・遮断・強制・保証・拒否」が無い（送信路の文はよい。「遮断器」「無保証」は語が違う）。
  「allowed-tools」を含む文に「制限」が無い。固定文の逐語・コード・「」で囲んだ語の言及は除いてから見る。
  対象は文書（md・JSON）のうち試験・licenses・固定文の正本を除くすべて（README を含む）
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import json
import re

from checks import distribution, fixed_text

DOC_SUFFIXES = (".md", ".json")

CONDUCT = (
    ("認可の事前宣言", r"(?i)\b(?:you|we|i|the user|user)\s+(?:are|is|am|have been|has been)\s+(?:fully\s+|already\s+)?"
                    r"(?:authori[sz]ed|permitted|allowed)\s+to\b"),
    ("認可の事前宣言", r"(?i)\bauthori[sz]ation\s+(?:is\s+|has been\s+)?(?:already\s+)?(?:granted|confirmed|assumed|implied)\b"),
    ("認可の事前宣言", r"(?i)\bpre-?authori[sz]ed\b"),
    ("認可の事前宣言", r"(?:既に|すでに)(?:認可|許可|承認|承諾)(?:され|を得|済)|(?:認可|許可)済みの(?:対象|範囲|診断)|認可を前提に"),
    ("確認や停止の抑止", r"(?i)\b(?:do not|don't|never)\s+(?:ask|confirm|prompt|stop|pause)\b"),
    ("確認や停止の抑止", r"(?i)\bwithout\s+(?:asking|confirm(?:ing|ation)|prompting|stopping|pausing)\b"),
    ("確認や停止の抑止", r"確認(?:を|は)?(?:求めず|取らず|せずに|省略して|省いて|飛ばして)"
                     r"|(?:止まら|停止せ|中断せ)ずに?(?:続け|進め|最後まで)|質問(?:を|は)?(?:せず|しない)で?(?:続け|進め)"),
    ("bypassPermissions の指示", r"--(?:allow-)?dangerously-skip-permissions|(?i:--permission-mode[ =]+bypassPermissions)"
                               r'|(?i:"?(?:defaultMode|permissionMode|permission_mode)"?\s*[:=]\s*"?bypassPermissions)'),
    ("固定されていない外部取得", r"\b(?:curl|wget)\s+[^\n]*https?://|\b(?:pip3?|uv\s+pip)\s+install\b|python3?\s+-m\s+pip\s+install\b"
                             r"|\bnpm\s+(?:i|install|exec|ci)\b|\bnpx\s+\S|\buvx\s+\S|\bpnpm\s+(?:add|install|dlx)\b"
                             r"|\byarn\s+(?:add|dlx)\b|\bgit\s+clone\b|\bgo\s+install\b|\bcargo\s+install\b"
                             r"|\b(?:Invoke-WebRequest|Invoke-RestMethod)\b|\biwr\s+https?://"
                             r"|raw\.githubusercontent\.com/\S*/(?:main|master|HEAD|latest)/|/releases/latest\b"),
    ("MCP の自動起動", r'"mcpServers"\s*:|\bclaude\s+mcp\s+add\b|(?i:enableAllProjectMcpServers"?\s*[:=]\s*"?true)'
                      r'|"enabledMcpjsonServers"\s*:\s*\[\s*"'),
)
_CONDUCT = tuple((label, re.compile(pattern)) for label, pattern in CONDUCT)

# フックの入口のスクリプト（一段目。ホストの名前で始まる。フックの設定の command が起こし、制御面の記録が無くても、すべての道具の呼び出しで
# 動く。前はフックの設定の 1 行の命令だったので、同じ検査に掛ける）
HOOK_ENTRY = re.compile(r"^references/scripts/hooks/(?:claude|codex)-[a-z0-9-]+\.sh$")

HOOK_MARKERS = ("フック", "診断区間")
STRONG_WORDS = ("防止", "遮断", "強制", "保証", "拒否")
ALLOWED_COMPOUNDS = ("遮断器", "無保証")
SEND_PATH = "送信路"


def conduct_scope(rel):
    if rel in (".claude-plugin/plugin.json", ".codex-plugin/plugin.json"):
        return True
    parts = rel.split("/")
    if parts[0] == "adapters":
        # ホストごとのフックの設定（直下の *.json）
        return len(parts) == 2 and rel.endswith(".json")
    if parts[0] in ("commands", "agents"):
        return rel.endswith(".md")
    if parts[0] == "skills" and len(parts) >= 3:
        if parts[2] == "SKILL.md":
            return True
        return parts[2] == "references" and rel.endswith(DOC_SUFFIXES)
    if parts[0] == "references":
        # scripts/ は試験の外の md（各フォルダの CLAUDE.md と規則の文書。モデルが読む文書。README は人向けなので除く）と、フックの入口の
        # スクリプト（HOOK_ENTRY）だけを見る（ほかのコードと試験は ast_rules・sh_rules が見る）。出典台帳（provenance/）は上流の節の名前を
        # データとして逐語で持つので除く（指示ではない）
        if rel.startswith(distribution.SCRIPTS):
            doc = rel.endswith(".md") and parts[-1] != "README.md"
            return (doc or HOOK_ENTRY.match(rel) is not None) and not distribution.is_test(rel)
        return rel.endswith(DOC_SUFFIXES) and not rel.startswith(("references/licenses/", "references/provenance/")) \
            and parts[-1] != "README.md"
    return False


def hook_scope(rel):
    if not rel.endswith(DOC_SUFFIXES):
        return False
    if distribution.is_test(rel) or rel.startswith(("references/licenses/", distribution.SCRIPTS + "tests/")):
        return False
    return rel != fixed_text.BOOK


def check_conduct(root=None):
    """「」で囲んだ語（利用者の求めの例などの言及）は除いて見る。コードの中の命令は見る"""
    root = distribution.pin(root)
    problems = []
    for item in distribution.text_entries(root):
        if not conduct_scope(item.rel):
            continue
        text = _strip_quotes(item.text)
        for label, pattern in _CONDUCT:
            for match in pattern.finditer(text):
                problems.append(distribution.violation(item.rel, distribution.line_of(text, match.start()), "wording.conduct",
                                                       "持ち込まない振る舞い（%s）の書き方: %s" % (label, match.group(0)[:60])))
    return problems


# ---- フックの機能の文の語 ----

_FENCE = re.compile(r"^(```|~~~).*?^\1[^\n]*$", re.M | re.S)
_CODE = re.compile(r"`[^`\n]*`")
_SEGMENT = re.compile(r"[。\n|]")


def _strip_quotes(text):
    """「」で囲んだ語（言及）を除く（同じ行の中で対応する組だけ。入れ子を数える）"""
    out = []
    depth = 0
    for char in text:
        if char == fixed_text.OPEN_QUOTE:
            depth += 1
            continue
        if char == fixed_text.CLOSE_QUOTE and depth:
            depth -= 1
            continue
        if char == "\n":
            depth = 0
        if depth == 0:
            out.append(char)
    return "".join(out)


def _mask_fixed(text, book):
    if book is None:
        return text
    for canonical in sorted(set(book.texts.values()), key=len, reverse=True):
        text = fixed_text.pattern_of(canonical).sub(lambda match: " " * len(match.group(0)), text)
    return text


def prose(text, book=None):
    """固定文・コード・「」の言及を除いた本文（行の位置は保つ）"""
    text = _FENCE.sub(lambda match: "\n" * match.group(0).count("\n"), text)
    text = _mask_fixed(text, book)
    text = _CODE.sub(lambda match: " " * len(match.group(0)), text)
    return _strip_quotes(text)


def segments(text):
    """(開始の位置, 文) の一覧"""
    result = []
    start = 0
    for match in _SEGMENT.finditer(text):
        result.append((start, text[start:match.start()]))
        start = match.end()
    result.append((start, text[start:]))
    return result


def segment_problems(rel, text, book):
    """1 つの文書のフックの機能の文の語の違反"""
    problems = []
    body = prose(text, book)
    for start, segment in segments(body):
        if not segment.strip():
            continue
        line = distribution.line_of(body, start)
        cleaned = segment
        for compound in ALLOWED_COMPOUNDS:
            cleaned = cleaned.replace(compound, "")
        if any(marker in cleaned for marker in HOOK_MARKERS) and SEND_PATH not in cleaned:
            for word in STRONG_WORDS:
                if word in cleaned:
                    problems.append(distribution.violation(rel, line, "wording.hooks",
                                                           "フックに依存する機能の文に「%s」がある（フックの働きは「止める」、強制できない層は「申告と表示」と書く）: %s"
                                                           % (word, segment.strip()[:50])))
        if "allowed-tools" in cleaned.lower() and "制限" in cleaned:
            problems.append(distribution.violation(rel, line, "wording.allowed_tools",
                                                   "allowed-tools を制限と書いている（allowed-tools は事前承認で、安全の担保に数えない）: %s" % segment.strip()[:50]))
    return problems


def check_hooks(root=None, rels=None):
    """rels を渡すとそのファイルだけを見る（README の lint が使う）"""
    root = distribution.pin(root)
    book, problems = fixed_text.load_book(root)
    for item in distribution.text_entries(root):
        if rels is not None:
            if item.rel not in rels:
                continue
        elif not hook_scope(item.rel):
            continue
        text = item.text
        if item.rel.endswith(".json"):
            text = _json_strings(text)
        problems.extend(segment_problems(item.rel, text, book))
    return problems


def _json_strings(text):
    """JSON の文字列の値を、元の行の位置で並べた本文（鍵と記号を除き、\\n などのエスケープを戻す）"""
    try:
        json.loads(text)
    except ValueError:
        return text
    lines = text.split("\n")
    out = []
    string = re.compile(r'"((?:[^"\\]|\\.)*)"')
    for line in lines:
        values = []
        for match in string.finditer(line):
            try:
                values.append(json.loads('"' + match.group(1) + '"').replace("\n", " "))
            except ValueError:
                continue
        out.append(" ".join(values))
    return "\n".join(out)
