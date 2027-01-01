"""許可名の /2 の lint の試験（12-desktop-cowork-design の 3.3.1・5.1 の lint の行・13-desktop-contracts の 2 章・6 章・LD-133。
checks/surface_lint.py の check_allowlist）。

表の行: 実物の許可名の写しに変異を当てた fixture で、/2 の形・command_tools と file_tools と check_form と progress_entrypoints の規則・
面の表との突き合わせ（progress_entrypoints は面の表の desktop-code の entrypoints の中だけ。x20 の M3）と、フックの設定（hooks/hooks.json）の
突き合わせを確かめる。ファイルが無い・読めないときは違反。
フックの設定（sa-002〜sa-004・sa-019〜sa-060）: 事象はちょうど 4 つ・PreToolUse の項目が matcher を持たない（すべての道具の呼び出しに当たる。
道具の名前ごとの入り口を置かない。Cowork の仮想マシンのシェルの入り口は LD-133 で外した。* と空の matcher も置かない）・起動の行の全体が
決めた形（/bin/bash を特権モード〔-p〕で起こし、共有のランチャーに、種類・入口・機能の ID・目印を渡す 1 つの綴り）と同じ・shell は bash・
onFailure は守りが block でほかが continue・ランチャーと入口が配布物にある。PATH で bash を探す形・特権モードでない形・$BASH の形・
空白の重ね・引数や目印の過不足・種類や機能の ID の取り違え・別のルートの変数・末尾の改行 1 つは、どれも違反。
実物: プラグインの許可名・面の表・フックの設定で違反 0 件。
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
import surface_support as ss  # noqa: E402
from checks import surface_lint  # noqa: E402

APPLY_TO_DISTRIBUTION = True

PRE = '/bin/bash -p "${CLAUDE_PLUGIN_ROOT}/scripts/_shared/launch/launch.sh" guard "${CLAUDE_PLUGIN_ROOT}/hooks/run.mjs" window-guard PreToolUse'
# ランチャーの読む一覧。目印は、現行の入口が見る記録（references/safety/window.md の 8 章）
LIST = """plugin anaguma
marker window-guard PreToolUse .claude/.local/plugins/anaguma/control/*/window.json
marker window-guard PreToolUse .claude/.local/plugins/anaguma/control/*/seal.json
marker window-guard PreToolUse .claude/.local/plugins/anaguma/pending/*.json
marker window-guard PreToolUse .claude/.local/plugins/anaguma/clear-handoff/ended/*.json
marker answer-record PostToolUse .claude/.local/plugins/anaguma/control/*/window.json
marker session-end SessionEnd .claude/.local/plugins/anaguma/control/*/seal.json
marker session-end SessionEnd .claude/.local/plugins/anaguma/control/*/window.json
marker session-start SessionStart .claude/.local/plugins/anaguma/sealed-ended/*.json
marker session-start SessionStart .claude/.local/plugins/anaguma/control/*/seal.json
marker session-start SessionStart .claude/.local/plugins/anaguma/control/*/window.json
marker session-start SessionStart .claude/.local/plugins/anaguma/clear-handoff/ended/*.json
end
"""
PENDING = "marker window-guard PreToolUse .claude/.local/plugins/anaguma/pending/*.json\n"


def hooks_data(change=None):
    """決めた形のフックの設定（4 つの事象・各 1 項目・ハンドラ 1 つ）。change はその辞書を変える関数"""
    hooks = {}
    for event, (_kind, _feature, on_failure, _markers) in surface_lint.HOOK_LINES.items():
        entry = {"hooks": [{"type": "command", "timeout": 30, "command": surface_lint.hook_command(event), "shell": "bash", "onFailure": on_failure}]}
        if event == "PostToolUse":
            entry["matcher"] = "AskUserQuestion"
        hooks[event] = [entry]
    data = {"hooks": hooks}
    if change is not None:
        change(data)
    return data


def tree(change=None, hooks=None, profiles=None, drop=(), files_extra=None, hooks_text=None, launch_list=LIST):
    data = ss.allowlist_data()
    if change is not None:
        change(data)
    prof = ss.profiles_data()
    if profiles is not None:
        profiles(prof)
    files = {
        surface_lint.ALLOWLIST: json.dumps(data, ensure_ascii=False),
        surface_lint.PROFILES: json.dumps(prof, ensure_ascii=False),
        surface_lint.HOOKS: hooks_text if hooks_text is not None else json.dumps(hooks_data(hooks)),
        surface_lint.HOOK_ENTRY: "// x\n",
        surface_lint.LAUNCH_LIST: launch_list,
        surface_lint.LAUNCHER: "#!/bin/bash\n",
    }
    for rel in drop:
        files.pop(rel)
    files.update(files_extra or {})
    return files


def handler(event, **values):
    """event のハンドラの欄を変える関数"""
    return lambda data: data["hooks"][event][0]["hooks"][0].update(values)


def without(event, key):
    """event のハンドラから欄 key を外す関数"""
    return lambda data: data["hooks"][event][0]["hooks"][0].pop(key)


def entries(event, value):
    """event の項目の並びを差し替える関数"""
    return lambda data: data["hooks"].update({event: value})


def another(matcher):
    """PreToolUse に、matcher つきの項目を足す関数（起動の行はほかの項目と同じ）"""
    return lambda data: data["hooks"]["PreToolUse"].append(dict(data["hooks"]["PreToolUse"][0], matcher=matcher))


BAD = ["surface.allowlist"]


def vm_tool(data):
    data["command_tools"]["mcp__workspace__bash"] = {"status": "observed", "observed": dict(ss.TEST_OBSERVED), "input_keys": ["command"],
                                                     "input": {"command": "command", "timeout": None, "background": None}}
    data["conditional"]["mcp__workspace__bash"] = "bb_forms"


ROWS = (
    ("sa-001", tree(), []),
    # LD-133: 道具の名前ごとの PreToolUse の入り口（Cowork の仮想マシンのシェルの段など）は置かない
    ("sa-002", tree(hooks=another("mcp__workspace__bash")), BAD),
    ("sa-003", tree(hooks=another("Bash")), BAD),
    ("sa-004", tree(hooks_text="{broken"), BAD),
    ("sa-005", tree(lambda d: d.update({"schema": "bb.window-allowlist/1"})), BAD),
    ("sa-007", tree(lambda d: d["command_tools"]["PowerShell"]["input_keys"].append("env")), BAD),
    ("sa-010", tree(drop=(surface_lint.ALLOWLIST,)), BAD),
    ("sa-011", tree(drop=(surface_lint.HOOKS,)), BAD),
    ("sa-012", tree(lambda d: d["check_form"].update({"re": "("})), BAD),
    ("sa-013", tree(drop=(surface_lint.PROFILES,)), ["surface.profiles"]),
    # 観測した名前として足すシェルの道具は、規則（conditional の bb_forms など）に合えば表の形としては読める
    ("sa-014", tree(vm_tool), []),
    # LD-133 の (A)（x20 の M3）: 進捗の道具を通す入口の値は、面の表の desktop-code の入口の値の中だけ
    ("sa-015", tree(lambda d: d.update({"progress_entrypoints": ["claude-desktop", "cli"]})), BAD),
    ("sa-016", tree(lambda d: d.update({"progress_entrypoints": ["x-other"]})), BAD),
    ("sa-017", tree(lambda d: d.update({"progress_entrypoints": []})), BAD),
    ("sa-018", tree(lambda d: d.update({"progress_entrypoints": ["x-other"]}),
                    profiles=lambda p: ss.set_fact(p, "desktop-code", "entrypoints", ["claude-desktop", "x-other"])), []),
    # PreToolUse の項目は matcher を持たない（* は正規表現として読めず、空の値は全部の道具に当たる意味を版の解釈に任せる）
    ("sa-019", tree(hooks=lambda d: d["hooks"]["PreToolUse"][0].update({"matcher": "*"})), BAD),
    ("sa-020", tree(hooks=lambda d: d["hooks"]["PreToolUse"][0].update({"matcher": ""})), BAD),
    # 項目が無い・形が違う設定は読めないとする
    ("sa-021", tree(hooks=entries("PreToolUse", [])), BAD),
    ("sa-022", tree(hooks=entries("PreToolUse", ["x"])), BAD),
    ("sa-023", tree(hooks=entries("PreToolUse", [{"hooks": []}])), BAD),
    ("sa-024", tree(hooks=entries("PreToolUse", [{"hooks": ["x"]}])), BAD),
    # 事象はちょうど 4 つ（欠ける・余る）
    ("sa-025", tree(hooks=lambda d: d["hooks"].pop("PreToolUse")), BAD),
    ("sa-026", tree(hooks=lambda d: d["hooks"].pop("SessionStart")), BAD),
    ("sa-027", tree(hooks=lambda d: d["hooks"].update({"Stop": d["hooks"]["SessionEnd"]})), BAD),
    ("sa-028", tree(hooks_text=json.dumps({"hooks": []})), BAD),
    # 起動の行が起こすファイルが無い
    ("sa-029", tree(drop=(surface_lint.HOOK_ENTRY,)), BAD),
    ("sa-030", tree(drop=(surface_lint.LAUNCHER,)), BAD),
    # shell と onFailure
    ("sa-031", tree(hooks=without("PostToolUse", "shell")), BAD),
    ("sa-032", tree(hooks=handler("SessionEnd", shell="powershell")), BAD),
    ("sa-033", tree(hooks=handler("PreToolUse", onFailure="continue")), BAD),
    ("sa-034", tree(hooks=without("PreToolUse", "onFailure")), BAD),
    ("sa-035", tree(hooks=handler("SessionStart", onFailure="block")), BAD),
    # 起動の行の形（PATH で bash を探す・特権モードでない・$BASH・空白の重ね・大文字の -P・ほかの選択肢・末尾の改行）
    ("sa-040", tree(hooks=handler("PreToolUse", command=PRE)), []),
    ("sa-041", tree(hooks=handler("PreToolUse", command=PRE.replace("/bin/bash", "bash"))), BAD),
    ("sa-042", tree(hooks=handler("PreToolUse", command=PRE.replace("/bin/bash -p", "/bin/bash"))), BAD),
    ("sa-043", tree(hooks=handler("PreToolUse", command=PRE.replace("/bin/bash", '"$BASH"'))), BAD),
    ("sa-044", tree(hooks=handler("PreToolUse", command=PRE.replace("/bin/bash -p", "/bin/bash  -p"))), BAD),
    ("sa-045", tree(hooks=handler("PreToolUse", command=PRE.replace(" -p ", " -P "))), BAD),
    ("sa-046", tree(hooks=handler("PreToolUse", command=PRE.replace(" -p ", " -x -p "))), BAD),
    ("sa-047", tree(hooks=handler("PreToolUse", command=PRE + "\n")), BAD),
    ("sa-048", tree(hooks=handler("PreToolUse", command=PRE + " x")), BAD),
    ("sa-049", tree(hooks=handler("PreToolUse", command=PRE.replace("${CLAUDE_PLUGIN_ROOT}", "${PLUGIN_ROOT}"))), BAD),
    # 種類・入口・機能の ID・事象の取り違えと過不足。目印を行に書くと、守りが止めた文と一緒にモデルへ届く
    ("sa-050", tree(hooks=handler("PreToolUse", command=PRE.replace(" guard ", " lifecycle "))), BAD),
    ("sa-051", tree(hooks=handler("PreToolUse", command=PRE.replace("/hooks/run.mjs", "/scripts/hooks/guard.mjs"))), BAD),
    ("sa-052", tree(hooks=handler("PreToolUse", command=PRE.replace("window-guard", "answer-record"))), BAD),
    ("sa-053", tree(hooks=handler("PreToolUse", command=PRE.replace(" PreToolUse", ""))), BAD),
    ("sa-054", tree(hooks=handler("PreToolUse", command=PRE.replace("PreToolUse", "PostToolUse"))), BAD),
    ("sa-055", tree(hooks=handler("PreToolUse", command=PRE + ' ".claude/.local/plugins/anaguma/pending/*.json"')), BAD),
    ("sa-056", tree(hooks=without("PreToolUse", "command")), BAD),
    ("sa-057", tree(hooks=handler("SessionEnd", command=surface_lint.hook_command("SessionStart"))), BAD),
    ("sa-058", tree(hooks=handler("PostToolUse", command=surface_lint.hook_command("PreToolUse"))), BAD),
    # ランチャーの読む一覧（目印が 1 つでも欠けると、その記録だけのときに守りが起きない。終わりの行が無い一覧は使われない）
    ("sa-060", tree(drop=(surface_lint.LAUNCH_LIST,)), BAD),
    ("sa-061", tree(launch_list=""), BAD),
    ("sa-062", tree(launch_list=LIST.replace(PENDING, "")), BAD),
    ("sa-063", tree(launch_list=LIST.replace("plugins/anaguma/pending", "plugins/other/pending")), BAD),
    ("sa-064", tree(launch_list=LIST.replace("plugin anaguma", "plugin other")), BAD),
    ("sa-065", tree(launch_list=LIST[:-len("end\n")]), BAD),
    ("sa-066", tree(launch_list=LIST[:-1]), BAD),
    ("sa-067", tree(launch_list=LIST.replace("window-guard PreToolUse .claude/.local/plugins/anaguma/pending", "window-guard Stop .claude/.local/plugins/anaguma/pending")), BAD),
    ("sa-068", tree(launch_list=LIST.replace("end\n", PENDING + "end\n")), BAD),
    ("sa-069", tree(launch_list=LIST.replace("\n", "\r\n")), BAD),
    # 目印の行の順は問わない
    ("sa-070", tree(launch_list=LIST.replace(PENDING, "").replace("end\n", PENDING + "end\n")), []),
)


class Allowlist(unittest.TestCase):
    def test_fixture_rows(self):
        for row_id, files, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    found = surface_lint.check_allowlist(root)
                    self.assertEqual(sorted(set(ls.rules(found))), sorted(set(expect)), ls.render(found))

    def test_hook_command(self):
        # 起動の行を組み立てる部品の綴りを、書き写した綴りと比べる（部品だけの直しで、起動の行が変わらないように）
        self.assertEqual(surface_lint.hook_command("PreToolUse"), PRE)
        self.assertEqual([line[2] for line in surface_lint.HOOK_LINES.values()], ["block", "continue", "continue", "continue"])

    if APPLY_TO_DISTRIBUTION:
        def test_distribution(self):
            self.assertEqual(ls.render(surface_lint.check_allowlist()), "")


if __name__ == "__main__":
    unittest.main()
