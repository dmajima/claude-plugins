"""許可名の /2 の lint の試験（12-desktop-cowork-design の 3.3.1・5.1 の lint の行・13-desktop-contracts の 2 章・6 章。
checks/surface_lint.py の check_allowlist）。

表の行: 実物の許可名の写しに変異を当てた fixture で、/2 の形・command_tools と file_tools と check_form の規則・
面の表との突き合わせ（cowork の topology が split なら vm の名前がある）・hooks.json の matcher が * でない PreToolUse の入り口の
名前の集合が vm の名前と同じことを確かめる。ファイルが無い・読めないときは違反。
実物: プラグインの許可名・面の表・hooks.json で違反 0 件。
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
import split_support as ss  # noqa: E402
from checks import surface_lint  # noqa: E402

APPLY_TO_DISTRIBUTION = True

HOOKS = {"hooks": {"PreToolUse": [{"matcher": "*", "hooks": []}]}}
VM_HOOK = {"matcher": "mcp__workspace__bash", "hooks": []}


def tree(change=None, hooks=None, profiles=None, drop=()):
    data = ss.allowlist_data()
    if change is not None:
        change(data)
    prof = ss.profiles_data()
    if profiles is not None:
        profiles(prof)
    files = {
        surface_lint.ALLOWLIST: json.dumps(data, ensure_ascii=False),
        surface_lint.PROFILES: json.dumps(prof, ensure_ascii=False),
        surface_lint.HOOKS_JSON: json.dumps(HOOKS if hooks is None else hooks),
    }
    for rel in drop:
        files.pop(rel)
    return files


def drop_vm(data):
    data["command_tools"].pop("mcp__workspace__bash")


ROWS = (
    ("sa-001", tree(), []),
    ("sa-002", tree(hooks={"hooks": {"PreToolUse": [{"matcher": "*", "hooks": []}, VM_HOOK]}}), []),
    ("sa-003", tree(hooks={"hooks": {"PreToolUse": [{"matcher": "*", "hooks": []}, {"matcher": "Bash", "hooks": []}]}}), ["surface.allowlist"]),
    ("sa-004", tree(hooks={"hooks": {"PreToolUse": [{"matcher": "mcp__workspace__bash|mcp__other__bash", "hooks": []}]}}), ["surface.allowlist"]),
    ("sa-005", tree(lambda d: d.update({"schema": "bb.window-allowlist/1"})), ["surface.allowlist"]),
    ("sa-006", tree(lambda d: d["conditional"].update({"mcp__workspace__bash": "bb_forms"})), ["surface.allowlist"]),
    ("sa-007", tree(lambda d: d["command_tools"]["mcp__workspace__bash"]["input_keys"].append("env")), ["surface.allowlist"]),
    ("sa-008", tree(drop_vm), ["surface.allowlist"]),
    ("sa-009", tree(drop_vm, profiles=lambda p: ss.set_fact(p, "cowork", "topology", "same", "assumed")), []),
    ("sa-010", tree(drop=(surface_lint.ALLOWLIST,)), ["surface.allowlist"]),
    ("sa-011", tree(drop=(surface_lint.HOOKS_JSON,)), ["surface.allowlist"]),
    ("sa-012", tree(lambda d: d["check_form"].update({"re": "("})), ["surface.allowlist"]),
    ("sa-013", tree(drop=(surface_lint.PROFILES,)), ["surface.profiles"]),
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
