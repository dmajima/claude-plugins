"""許可名の /2 の lint の試験（12-desktop-cowork-design の 3.3.1・5.1 の lint の行・13-desktop-contracts の 2 章・6 章・LD-133。
checks/surface_lint.py の check_allowlist）。

表の行: 実物の許可名の写しに変異を当てた fixture で、/2 の形・command_tools と file_tools と check_form と progress_entrypoints の規則・
面の表との突き合わせ（progress_entrypoints は面の表の desktop-code の entrypoints の中だけ。x20 の M3）・フックの設定
（adapters/claude-code.json）の PreToolUse の項目が matcher を持たない（すべての道具の呼び出しに当たる。道具の名前ごとの入り口を置かない。
Cowork の仮想マシンのシェルの入り口は LD-133 で外した。* と空の matcher も置かない）・既定の置き場所の hooks/hooks.json を置かないことを
確かめる。ファイルが無い・読めないときは違反。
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

HOOKS = {"hooks": {"PreToolUse": [{"hooks": []}]}}
VM_HOOK = {"matcher": "mcp__workspace__bash", "hooks": []}


def tree(change=None, hooks=None, profiles=None, drop=(), files_extra=None):
    data = ss.allowlist_data()
    if change is not None:
        change(data)
    prof = ss.profiles_data()
    if profiles is not None:
        profiles(prof)
    files = {
        surface_lint.ALLOWLIST: json.dumps(data, ensure_ascii=False),
        surface_lint.PROFILES: json.dumps(prof, ensure_ascii=False),
        surface_lint.ADAPTER: json.dumps(HOOKS if hooks is None else hooks),
    }
    for rel in drop:
        files.pop(rel)
    files.update(files_extra or {})
    return files


def vm_tool(data):
    data["command_tools"]["mcp__workspace__bash"] = {"status": "observed", "observed": dict(ss.TEST_OBSERVED), "input_keys": ["command"],
                                                     "input": {"command": "command", "timeout": None, "background": None}}
    data["conditional"]["mcp__workspace__bash"] = "bb_forms"


ROWS = (
    ("sa-001", tree(), []),
    # LD-133: 道具の名前ごとの PreToolUse の入り口（Cowork の仮想マシンのシェルの段など）は置かない
    ("sa-002", tree(hooks={"hooks": {"PreToolUse": [{"hooks": []}, VM_HOOK]}}), ["surface.allowlist"]),
    ("sa-003", tree(hooks={"hooks": {"PreToolUse": [{"hooks": []}, {"matcher": "Bash", "hooks": []}]}}), ["surface.allowlist"]),
    ("sa-005", tree(lambda d: d.update({"schema": "bb.window-allowlist/1"})), ["surface.allowlist"]),
    ("sa-007", tree(lambda d: d["command_tools"]["PowerShell"]["input_keys"].append("env")), ["surface.allowlist"]),
    ("sa-010", tree(drop=(surface_lint.ALLOWLIST,)), ["surface.allowlist"]),
    ("sa-011", tree(drop=(surface_lint.ADAPTER,)), ["surface.allowlist"]),
    ("sa-012", tree(lambda d: d["check_form"].update({"re": "("})), ["surface.allowlist"]),
    ("sa-013", tree(drop=(surface_lint.PROFILES,)), ["surface.profiles"]),
    # 観測した名前として足すシェルの道具は、規則（conditional の bb_forms など）に合えば表の形としては読める
    ("sa-014", tree(vm_tool), []),
    # LD-133 の (A)（x20 の M3）: 進捗の道具を通す入口の値は、面の表の desktop-code の入口の値の中だけ
    ("sa-015", tree(lambda d: d.update({"progress_entrypoints": ["claude-desktop", "cli"]})), ["surface.allowlist"]),
    ("sa-016", tree(lambda d: d.update({"progress_entrypoints": ["x-other"]})), ["surface.allowlist"]),
    ("sa-017", tree(lambda d: d.update({"progress_entrypoints": []})), ["surface.allowlist"]),
    ("sa-018", tree(lambda d: d.update({"progress_entrypoints": ["x-other"]}),
                    profiles=lambda p: ss.set_fact(p, "desktop-code", "entrypoints", ["claude-desktop", "x-other"])), []),
    # PreToolUse の項目は matcher を持たない（* は正規表現として読めず、空の値は全部の道具に当たる意味を版の解釈に任せる）
    ("sa-019", tree(hooks={"hooks": {"PreToolUse": [{"matcher": "*", "hooks": []}]}}), ["surface.allowlist"]),
    ("sa-020", tree(hooks={"hooks": {"PreToolUse": [{"matcher": "", "hooks": []}]}}), ["surface.allowlist"]),
    # PreToolUse の項目が無い・形が違う設定は読めないとする
    ("sa-021", tree(hooks={"hooks": {"PreToolUse": []}}), ["surface.allowlist"]),
    ("sa-022", tree(hooks={"hooks": {"PreToolUse": ["x"]}}), ["surface.allowlist"]),
    ("sa-023", tree(hooks={"hooks": {"PostToolUse": [{"matcher": "AskUserQuestion", "hooks": []}]}}), ["surface.allowlist"]),
    # 既定の置き場所の hooks/hooks.json は、マニフェストの hooks の設定と二重に登録されるので置かない
    ("sa-024", tree(files_extra={surface_lint.IMPLICIT_HOOKS: json.dumps(HOOKS)}), ["surface.allowlist"]),
)


class Allowlist(unittest.TestCase):
    def test_fixture_rows(self):
        for row_id, files, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    found = surface_lint.check_allowlist(root)
                    self.assertEqual(sorted(set(ls.rules(found))), sorted(set(expect)), ls.render(found))

    if APPLY_TO_DISTRIBUTION:
        def test_distribution(self):
            self.assertEqual(ls.render(surface_lint.check_allowlist()), "")


if __name__ == "__main__":
    unittest.main()
