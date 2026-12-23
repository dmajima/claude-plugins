"""シェルの lint の試験（AC-55。checks/sh_rules.py の check）。

表の行: 全 *.sh とフックの設定（adapters/ の直下の *.json）の command に bash 4 以降の構文（連想配列・mapfile・${var,,}・&>>・|&・
[[ -v ]]・小数の read -t・local -n・0 埋めのブレース展開・wait -n・負の添字 ほか）が無く、*.sh は LF だけ・先頭が #!/usr/bin/env bash・
末尾が改行であること。注記の行（# で始まる行）は構文の走査から除く。フックの設定を JSON として読めなければ違反（adapters/ の下の
フォルダの JSON は設定でないので見ない）。
実物: プラグインの配布物で違反 0 件（macOS の bash 3.2 は実機で未検証のため、この走査が唯一の担保）。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import lint_support as ls  # noqa: E402
from checks import sh_rules  # noqa: E402

SH = ls.SCRIPTS + "run/x.sh"
HEAD = "#!/usr/bin/env bash\nset -eu\n"
ADAPTER = "adapters/claude-code.json"


def hooks(command):
    return json.dumps({"hooks": {"PreToolUse": [{"hooks": [{"type": "command", "command": command}]}]}})


ROWS = (
    ("sh-001", {SH: HEAD + 'name="$1"\nif [ -n "$name" ]; then echo "$name"; fi\n'}, []),
    ("sh-002", {SH: HEAD + "declare -A map\n"}, ["sh.bash4"]),
    ("sh-003", {SH: HEAD + "mapfile -t lines < list.txt\n"}, ["sh.bash4"]),
    ("sh-004", {SH: HEAD + 'echo "${name,,}"\n'}, ["sh.bash4"]),
    ("sh-005", {SH: HEAD + "run &>> log.txt\n"}, ["sh.bash4"]),
    ("sh-006", {SH: HEAD + "run |& tee log.txt\n"}, ["sh.bash4"]),
    ("sh-007", {SH: HEAD + "if [[ -v name ]]; then echo x; fi\n"}, ["sh.bash4"]),
    ("sh-008", {SH: HEAD + "read -r -t 0.5 answer\n"}, ["sh.bash4"]),
    ("sh-009", {SH: HEAD + "# mapfile と declare -A は使わない\n"}, []),
    ("sh-010", {SH: HEAD.replace("\n", "\r\n")}, ["sh.crlf"]),
    ("sh-011", {SH: "set -eu\necho x\n"}, ["sh.shebang"]),
    ("sh-012", {SH: HEAD + "echo x"}, ["sh.newline"]),
    ("sh-013", {ADAPTER: hooks('x="${HOME:-}"; echo "${x^^}"; exit 0')}, ["sh.bash4"]),
    ("sh-014", {SH: HEAD + "f() { local -n ref=$1; }\n"}, ["sh.bash4"]),
    ("sh-015", {SH: HEAD + "for i in {01..10}; do echo $i; done\n"}, ["sh.bash4"]),
    ("sh-016", {SH: HEAD + "wait -n\n"}, ["sh.bash4"]),
    ("sh-017", {SH: HEAD + 'echo "${items[-1]}"\n'}, ["sh.bash4"]),
    ("sh-018", {ADAPTER: hooks('for m in "${HOME:-}"/x/*.json; do if [ -f "$m" ]; then exit 0; fi; done; exit 0')}, []),
    ("sh-019", {SH: HEAD + "read -r -N 3 code\n"}, ["sh.bash4"]),
    ("sh-020", {SH: HEAD + "case $x in a) echo a ;& b) echo b ;; esac\n"}, ["sh.bash4"]),
    # LD-132 の補い 2 の N-2: 版で分けた 1 行の形の EPOCHSECONDS だけを例外にする（bash 3.2・4 では読まれない。bash 5 では環境で上書きされない）
    ("sh-021", {SH: HEAD + 'f() {\n  now=\n  [ "${BASH_VERSINFO[0]:-0}" -ge 5 ] && now=${EPOCHSECONDS:-}\n}\n'}, []),
    ("sh-022", {SH: HEAD + "now=${EPOCHSECONDS:-}\n"}, ["sh.bash4"]),
    ("sh-023", {SH: HEAD + '[ "${BASH_VERSINFO[0]:-0}" -ge 4 ] && now=${EPOCHSECONDS:-}\n'}, ["sh.bash4"]),
    ("sh-024", {SH: HEAD + '[ "${BASH_VERSINFO[0]:-0}" -ge 5 ] && now=${EPOCHREALTIME:-}\n'}, ["sh.bash4"]),
    # 1 行の形の後ろに続けた行は例外にしない（EPOCHSECONDS と ${now,,} の 2 件）
    ("sh-025", {SH: HEAD + '[ "${BASH_VERSINFO[0]:-0}" -ge 5 ] && now=${EPOCHSECONDS:-} && echo "${now,,}"\n'}, ["sh.bash4", "sh.bash4"]),
    ("sh-026", {SH: HEAD + '[ "${BASH_VERSINFO[0]:-0}" -ge 5 ] && now=$EPOCHSECONDS\n'}, ["sh.bash4"]),
    # フックの設定はホストごとの adapters/ の直下の *.json（どのホストの設定も同じに見る）。読めない設定は違反。下のフォルダは見ない
    ("sh-027", {"adapters/other-host.json": hooks('echo "${x,,}"')}, ["sh.bash4"]),
    ("sh-028", {ADAPTER: "{broken"}, ["sh.adapter_json"]),
    ("sh-029", {"adapters/sub/x.json": hooks('echo "${x,,}"')}, []),
    # フックの入口のスクリプト（*.sh）も同じ走査に掛かる
    ("sh-030", {ls.SCRIPTS + "hooks/claude-pre.sh": HEAD + 'if [[ -v h ]]; then exit 0; fi\n'}, ["sh.bash4"]),
    # Codex のフックの設定（adapters/codex.json）の command と、Codex の入口のスクリプト（codex-*.sh）も同じ走査に掛かる
    ("sh-031", {"adapters/codex.json": hooks('bash "${PLUGIN_ROOT}/x.sh" |& cat')}, ["sh.bash4"]),
    ("sh-032", {ls.SCRIPTS + "hooks/codex-pre.sh": "exit 0\n"}, ["sh.shebang"]),
    ("sh-033", {ls.SCRIPTS + "hooks/codex-end.sh": "#!/usr/bin/env bash\nexit 0\n"}, []),
)


class Bash32Syntax(unittest.TestCase):
    def test_ac55_fixture_rows(self):
        for row_id, files, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    self.assertEqual(ls.rules(sh_rules.check(root)), sorted(expect))

    def test_ac55_distribution(self):
        self.assertEqual(ls.render(sh_rules.check()), "")


if __name__ == "__main__":
    unittest.main()
