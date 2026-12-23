"""シェルの検査。配布物のすべての *.sh と、adapters/ の直下のフックの設定（*.json）の command に、bash 4 以降の構文が無いこと。

macOS の bash 3.2 は実機で未検証のため、この走査が唯一の担保。あわせて、*.sh が LF だけで、
先頭が「#!/usr/bin/env bash」、末尾が改行で終わることを確かめる。行の先頭が # の行（注記）は構文の走査から除く。
フックの入口のスクリプト（references/scripts/hooks/claude-*.sh）は *.sh として走査する。
試験の test_hooks_allowlist.ShellSyntax（フックのファイル）と同じ型を、全 *.sh と command に広げたもの。
例外は 1 つだけ: 版で分けた 1 行の形 `[ "${BASH_VERSINFO[0]:-0}" -ge 5 ] && 名前=${EPOCHSECONDS:-}`
（GUARDED_EPOCHSECONDS）の EPOCHSECONDS は数えない。bash 3.2・4 では前の判定が偽なので読まれない（その版の EPOCHSECONDS は
ただの変数で、環境から入り得る）。bash 5 では組み込みの動的な変数で、環境の値と代入で上書きされない。同じ行のほかの構文は数える。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import json
import re

from checks import distribution

SHEBANG = "#!/usr/bin/env bash"
# ホストごとのフックの設定の置き場所（直下の *.json。Claude Code は adapters/claude-code.json）
ADAPTERS = "adapters/"

# (正規表現, 構文の名前)。決めた一覧（連想配列・mapfile・readarray・${var,,}・read -N・小数の read -t・&>>・|&・[[ -v ]]・
# local -n）と、bash 4 以降で入ったほかの構文
BASH4 = (
    (r"\b(declare|local|typeset|readonly)\s+-[A-Za-z]*A", "連想配列（-A）"),
    (r"\b(declare|local|typeset)\s+-[A-Za-z]*n", "名前参照（-n）"),
    (r"\b(declare|typeset)\s+-[A-Za-z]*g", "declare -g"),
    (r"\b(mapfile|readarray|coproc)\b", "mapfile・readarray・coproc"),
    (r"\$\{[A-Za-z_][A-Za-z0-9_]*(\[[^]]*\])?(,,?|\^\^?)", "大文字・小文字の変換（${var,,}・${var^^}）"),
    (r"\$\{[A-Za-z_][A-Za-z0-9_]*(\[[^]]*\])?@[QEPAaKkUuL]\}", "${var@Q} などの変換"),
    (r"\$\{[A-Za-z_][A-Za-z0-9_]*\[\s*-[0-9]", "負の添字（${arr[-1]}）"),
    (r"\bread\b[^\n#]*\s-[A-Za-z]*N", "read -N"),
    (r"\bread\b[^\n#]*-t\s*[0-9]*\.[0-9]", "小数の read -t"),
    (r"&>>", "&>>"),
    (r"\|&", "|&"),
    (r"\[\[\s+-v\s", "[[ -v ]]"),
    (r"(^|[;&|(]\s*|\bif\s+|\bthen\s+|\bdo\s+)(test|\[)\s+-v\s", "[ -v ]（変数の有無）"),
    (r"\b(EPOCHREALTIME|EPOCHSECONDS|BASHPID|BASH_ARGV0|SRANDOM)\b", "bash 4 以降の変数"),
    (r"printf\s+(-v\s+\S+\s+)?['\"][^'\"]*%\(", "printf の %(...)T"),
    (r"\bshopt\s+-s\s+(globstar|lastpipe|direxpand|autocd|checkjobs|compat\d+)\b", "bash 4 以降の shopt"),
    (r";;&|;&", "case の ;& と ;;&"),
    (r"\bwait\s+-[a-z]*n\b", "wait -n"),
    (r"\{[A-Za-z0-9]+\.\.[A-Za-z0-9]+\.\.-?[0-9]+\}", "増分つきのブレース展開（{a..b..n}）"),
    (r"\{-?0[0-9]+\.\.-?[0-9]+\}", "0 埋めのブレース展開（{01..10}）"),
)
_COMPILED = tuple((re.compile(pattern), label) for pattern, label in BASH4)
# 版で分けた EPOCHSECONDS の 1 行（モジュールの説明の例外）。この形の行だけ、${EPOCHSECONDS:-} を除いてから走査する
GUARDED_EPOCHSECONDS = re.compile(r'^\s*\[ "\$\{BASH_VERSINFO\[0\]:-0\}" -ge 5 \] && [A-Za-z_][A-Za-z0-9_]*=\$\{EPOCHSECONDS:-\}\s*$')


def scan_line(line):
    """1 行の bash 4 以降の構文の名前の一覧"""
    if GUARDED_EPOCHSECONDS.match(line):
        line = line.replace("${EPOCHSECONDS:-}", "")
    return [label for pattern, label in _COMPILED if pattern.search(line)]


def check_script(rel, text):
    problems = []
    if "\r" in text:
        problems.append(distribution.violation(rel, distribution.line_of(text, text.index("\r")), "sh.crlf", "改行は LF だけにする（CR がある）"))
    # CR は sh.crlf が数えるので、1 行目の比べでは除く（同じ原因を 2 件にしない）
    if text.split("\n", 1)[0].rstrip("\r") != SHEBANG or "\n" not in text:
        problems.append(distribution.violation(rel, 1, "sh.shebang", "1 行目は %s にする" % SHEBANG))
    if text and not text.endswith("\n"):
        problems.append(distribution.violation(rel, distribution.count_lines(text), "sh.newline", "末尾を改行で終える"))
    for number, line in enumerate(text.split("\n"), start=1):
        if line.lstrip().startswith("#"):
            continue
        for label in scan_line(line):
            problems.append(distribution.violation(rel, number, "sh.bash4", "bash 4 以降の構文（%s）。bash 3.2 の書き方にする" % label))
    return problems


def hook_commands(data):
    """フックの設定（JSON）の command の文字列の一覧（形が違えば空）"""
    commands = []
    hooks = data.get("hooks") if isinstance(data, dict) else None
    if not isinstance(hooks, dict):
        return commands
    for entries in hooks.values():
        for item in entries if isinstance(entries, list) else []:
            for hook in (item.get("hooks") if isinstance(item, dict) else None) or []:
                if isinstance(hook, dict) and isinstance(hook.get("command"), str):
                    commands.append(hook["command"])
    return commands


def adapter_entries(root):
    """adapters/ の直下の *.json の要素（フックの設定。下のフォルダは見ない）"""
    return [item for item in distribution.text_entries(root, prefixes=(ADAPTERS,), suffixes=(".json",))
            if "/" not in item.rel[len(ADAPTERS):]]


def check(root=None):
    """全 *.sh と、adapters/ の直下のフックの設定の command の違反"""
    root = distribution.pin(root)
    problems = []
    for item in distribution.text_entries(root, suffixes=(".sh",)):
        problems.extend(check_script(item.rel, item.text))
    for item in adapter_entries(root):
        try:
            data = json.loads(item.text)
        except ValueError:
            problems.append(distribution.violation(item.rel, 0, "sh.adapter_json", "フックの設定を JSON として読めない"))
            continue
        for command in hook_commands(data):
            for label in scan_line(command):
                problems.append(distribution.violation(item.rel, 0, "sh.bash4", "command に bash 4 以降の構文（%s）" % label))
    return problems
