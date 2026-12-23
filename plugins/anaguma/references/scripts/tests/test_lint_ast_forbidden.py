"""使わない呼び出しの lint の試験（AC-02 (vi)・08-impl-contracts の 2.1 の 10。checks/ast_rules.py の check_forbidden）。

表の行: eval・exec・compile・__import__・逆直列化（pickle・marshal・yaml）・ctypes・importlib・os.system・os.exec* など、
shell=False でない shell の指定が、tests の外で 0 件であること（re.compile のような属性は当たらない）。
実物: プラグインの配布物で違反 0 件。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import lint_support as ls  # noqa: E402
from checks import ast_rules  # noqa: E402

S = ls.SCRIPTS
ROWS = (
    ("f-001", {S + "core/x.py": ls.py("value = eval('1')\n")}, ["ast.forbidden"]),
    ("f-002", {S + "core/x.py": ls.py("import pickle\n")}, ["ast.forbidden"]),
    ("f-003", {S + "ledger/x.py": ls.py("import os\nos.system('ls')\n")}, ["ast.forbidden"]),
    ("f-004", {S + "scope/x.py": ls.py("import re\npattern = re.compile('a')\n")}, []),
    ("f-005", {S + "entry/x.py": ls.py("import importlib\n")}, ["ast.forbidden"]),
    ("f-006", {S + "probe/x.py": ls.py("import subprocess\nsubprocess.run(['x'], shell=True)\n")}, ["ast.forbidden"]),
    ("f-007", {S + "tests/test_x.py": ls.py("exec('x = 1')\n")}, []),
    ("f-008", {S + "report/x.py": ls.py("runner = exec\n")}, ["ast.forbidden"]),
    ("f-009", {S + "intel/x.py": ls.py("import os\nos.execv('/bin/sh', [])\n")}, ["ast.forbidden"]),
    ("f-010", {S + "core/x.py": ls.py("import yaml\n")}, ["ast.forbidden"]),
    ("f-011", {S + "checks/x.py": ls.py("import multiprocessing\n")}, ["ast.forbidden"]),
    ("f-012", {S + "tree/git_ro.py": ls.py("import subprocess\nsubprocess.Popen(['git'], shell=False)\n")}, []),
    ("f-013", {S + "inventory/x.py": ls.py("from marshal import loads\n")}, ["ast.forbidden"]),
    ("f-014", {S + "core/x.py": ls.py("code = compile('1', 'x', 'eval')\n")}, ["ast.forbidden"]),
)


class ForbiddenCalls(unittest.TestCase):
    def test_ac02_fixture_rows(self):
        for row_id, files, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    self.assertEqual(ls.rules(ast_rules.check_forbidden(root)), sorted(expect))

    def test_ac02_distribution(self):
        self.assertEqual(ls.render(ast_rules.check_forbidden()), "")


if __name__ == "__main__":
    unittest.main()
