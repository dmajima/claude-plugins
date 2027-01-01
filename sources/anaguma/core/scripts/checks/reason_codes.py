"""理由コードの正本の検査。

配布物（SKILL.md・references・scripts・evals・エージェント・コマンド・README）に現れる大文字の符号
（英大文字で始まり、下線でつないだ大文字と数字の語。例 OUT_OF_SCOPE）が、すべて references/severity/reason-codes.json の一覧にあり、
別名を持たないことを確かめる。理由コードでない大文字の名前は次の 2 つで見分ける:
- プログラムの名前: scripts の Python の識別子（AST。試験の識別子を含む）と、*.sh の変数と *.mjs の識別子の名前。どれも配布物から自動で
  集める（*.mjs は、注記と引用符の中を除いた本文の語。引用符の中の符号は理由コードの値になり得るので、集めない）
- NON_REASON: 環境変数・対象の側の設定の鍵・外部の識別子・フックの結果の符号。新しく書くときはここに足す（区分と理由を添える）
試験（tests/・hooks/tests/）は、一覧の外のコードが拒まれることを確かめるために一覧の外の符号を書くので対象外。
共有の部品（scripts/_shared/ のランチャー）の理由の符号は、このプラグインの理由コードではないので対象外（distribution.py の
「検査の対象」の節の (4)）。
フックの判定の符号（allow.fast などの小文字のドット区切り）は形が違うので当たらない。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import ast
import json
import re

from checks import distribution

BOOK = "references/severity/reason-codes.json"
TOKEN = re.compile(r"(?<![A-Za-z0-9_])[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+(?![A-Za-z0-9_])")
EXCLUDE = ("references/licenses/",) + distribution.SHARED  # 試験は distribution.doc_entries が除く
EXCLUDE_SUFFIXES = (".sha256",)

# 理由コードでない大文字の名前（区分ごと。プログラムの識別子と *.sh の変数は自動で集めるので、ここには書かない）
NON_REASON = frozenset((
    # 環境変数（本プラグインが読む・消す・固定する・確かめる名前。core/envpolicy.py・フックの処理・bb.sh・setup の文書）
    "CLAUDE_PLUGIN_ROOT", "CLAUDE_PLUGIN_DATA", "CLAUDE_SKILL_DIR", "CLAUDE_CODE_SESSION_ATTENDED", "CLAUDE_CODE_ENTRYPOINT",
    "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_SESSION_ID", "BASH_ENV", "BASH_REMATCH", "BASH_SOURCE",
    # クラウドのセッションの印（B01 の面の判定）とフックが W を探す候補（面の表の hook_base_sources）
    "CLAUDE_CODE_REMOTE", "CLAUDE_PROJECT_DIR",
    # Python の os の定数（access の W_OK など: B01 がプラグインのフォルダに書けないことを書かずに確かめる。
    # statvfs の ST_RDONLY: プラグインのルートのマウントの読み取り専用の印〔core/paths.py〕）
    "W_OK", "R_OK", "X_OK", "F_OK", "ST_RDONLY",
    # 公開の手順で公開の関門を実物に当てる試験の環境変数（tests/test_lint_surface_gate.py）
    "BB_RELEASE_GATE",
    # 利用者が設定する Claude Code の環境変数（SessionEnd のフックの全体の予算を上げる。本プラグインは読まず、文書で案内するだけ）
    "CLAUDE_CODE_SESSIONEND_HOOKS_TIMEOUT_MS",
    "SSL_CERT_FILE", "SSL_CERT_DIR", "LD_PRELOAD", "LD_LIBRARY_PATH", "DYLD_INSERT_LIBRARIES", "DYLD_LIBRARY_PATH",
    "NODE_OPTIONS", "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "ALL_PROXY", "GIT_CONFIG_NOSYSTEM", "GIT_PAGER",
    "GIT_TERMINAL_PROMPT", "GIT_ALLOW_PROTOCOL", "GIT_NO_LAZY_FETCH", "GIT_DIR", "GIT_SSH_COMMAND", "GIT_CONFIG_GLOBAL",
    "GIT_CEILING_DIRECTORIES", "LC_ALL", "MSYS_NO_PATHCONV", "MSYS2_ARG_CONV_EXCL",
    # 対象の側の名前（秘密を持つ環境変数・フレームワークの設定の鍵。設定監査と seed の説明に現れる）
    "GITHUB_TOKEN", "GH_TOKEN", "NPM_TOKEN", "NODE_AUTH_TOKEN", "PYPI_TOKEN", "PYPI_API_TOKEN", "NODE_ENV",
    "WTF_CSRF_ENABLED", "SESSION_COOKIE_SECURE", "SESSION_COOKIE_HTTPONLY", "CSRF_COOKIE_SECURE", "CSRF_EXEMPT",
    # 外部の識別子（OSV の severity の型・OWASP Top 10 の ID の表記・GitHub のフォルダ名・
    # lint が探す Python の ssl の定数と bash の変数）
    "CVSS_V2", "CVSS_V3", "CVSS_V4", "A01_2025", "ISSUE_TEMPLATE", "CERT_NONE", "BASH_ARGV0",
    # 外部の識別子（Python の tokenize の字句の種類。版によって無いので checks/internal_ids.py が名前で引く）
    "FSTRING_MIDDLE", "TSTRING_MIDDLE",
    # 外部の識別子（Windows のパスの長さの上限〔260 文字〕の名前。長いパスの案内〔references/ops/env-guide.md・references/ops/limits.md〕と core/safe_io.py の
    # 書き込みの失敗の表示と注記が書く）
    "MAX_PATH",
    # 外部の環境変数（開発元のリポジトリの試験に python の場所を渡す。メンテナ向けの手順〔references/ops/release-checks.md〕だけが書く。
    # 本プラグインは読まない）
    "V100_PLUGIN_PYTHON",
    # 共有のランチャーと入口（scripts/_shared/launch/）の理由の符号。守りのフックが判定できずに止めたときに「[anaguma:window-guard] blocked: 」の後ろに
    # 出る（references/ops/incident.md の 1 章の表が、直し方と並べて書く。TIME_LIMIT・INPUT_INVALID はフックの入口と処理も使う）
    "NODE_MISSING", "NODE_TOO_OLD", "HOME_UNKNOWN", "MARKER_UNREADABLE", "DIRECTORY_UNKNOWN", "TIME_LIMIT", "INPUT_INVALID",
    "INPUT_TOO_LARGE", "ENTRY_LOAD",
    # フックの処理（scripts/hooks/guard.mjs・seal.mjs）が入口に返す結果の符号（利用者にもモデルにも、符号ではなく止めの文が出る）
    "WINDOW_FAILED", "WINDOW_DENIED", "CANARY_FAILED", "SESSION_UNKNOWN", "CLEAR_HANDOFF", "WINDOW_MISSING", "PYTHON_UNCONFIRMED",
    "CHECK_FAILED",
))

_SH_NAMES = (
    re.compile(r"(?<![A-Za-z0-9_$])([A-Za-z_][A-Za-z0-9_]*)\+?="),
    re.compile(r"\$\{?([A-Za-z_][A-Za-z0-9_]*)"),
    re.compile(r"\b(?:local|export|readonly|unset|declare|typeset)\s+(?:-[A-Za-z]+\s+)*([A-Za-z_][A-Za-z0-9_]*)"),
)


# *.mjs の本文から除く部分（注記と、引用符・バッククォートの中）と、残りの識別子
_JS_SKIP = re.compile(r"//[^\n]*|/\*.*?\*/|'(?:[^'\\\n]|\\.)*'|\"(?:[^\"\\\n]|\\.)*\"|`(?:[^`\\]|\\.)*`", re.S)
_JS_NAME = re.compile(r"(?<![A-Za-z0-9_$])[A-Za-z_][A-Za-z0-9_]*")


def book_codes(root=None):
    """(コードの集合, 違反)。一覧が無い・読めないときは違反（fail-closed）"""
    root = distribution.pin(root)
    text = distribution.text_of(root, BOOK)
    if text is None:
        return set(), [distribution.violation(BOOK, 0, "reason.book", "理由コードの一覧が無い")]
    try:
        data = json.loads(text)
        codes = set(item["code"] for item in data["items"])
    except (ValueError, KeyError, TypeError):
        return set(), [distribution.violation(BOOK, 0, "reason.book", "理由コードの一覧を読めない")]
    if not codes:
        return set(), [distribution.violation(BOOK, 0, "reason.book", "理由コードの一覧が空")]
    return codes, []


def program_symbols(root=None):
    """scripts の Python の識別子（試験を含む。識別子は理由コードの値ではない）と、*.sh の変数・*.mjs の識別子の名前"""
    root = distribution.pin(root)
    names = set()
    for item in distribution.code_entries(root):
        try:
            tree = ast.parse(item.text)
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Name):
                names.add(node.id)
            elif isinstance(node, ast.Attribute):
                names.add(node.attr)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names.add(node.name)
            elif isinstance(node, ast.arg):
                names.add(node.arg)
            elif isinstance(node, ast.keyword) and node.arg:
                names.add(node.arg)
            elif isinstance(node, ast.alias):
                names.update(part for part in (node.asname or node.name).split("."))
                names.update(node.name.split("."))
            elif isinstance(node, (ast.Global, ast.Nonlocal)):
                names.update(node.names)
    for item in distribution.text_entries(root, suffixes=(".sh",)):
        for pattern in _SH_NAMES:
            names.update(match.group(1) for match in pattern.finditer(item.text))
    for item in distribution.text_entries(root, suffixes=(".mjs",)):
        names.update(_JS_NAME.findall(_JS_SKIP.sub(" ", item.text)))
    return names


def check(root=None):
    """一覧に無い大文字の符号（ファイルと符号ごとに、最初の行と出現の数）"""
    root = distribution.pin(root)
    codes, problems = book_codes(root)
    if problems:
        return problems
    known = codes | NON_REASON | program_symbols(root)
    for item in distribution.doc_entries(root, exclude=EXCLUDE):
        if item.rel.endswith(EXCLUDE_SUFFIXES):
            continue
        seen = {}
        for match in TOKEN.finditer(item.text):
            token = match.group(0)
            if token in known:
                continue
            if token not in seen:
                seen[token] = [distribution.line_of(item.text, match.start()), 0]
            seen[token][1] += 1
        for token in sorted(seen):
            line, count = seen[token]
            problems.append(distribution.violation(
                item.rel, line, "reason.unknown",
                "一覧に無い大文字の符号 %s（%d 箇所）。理由コードなら reason-codes.json の名前にする（別名を作らない）。"
                "理由コードでない名前なら checks/reason_codes.py の NON_REASON に区分と理由を添えて足す" % (token, count)))
    return problems
