"""subprocess の形の lint の試験（AC-02 (vi)(vii)・SC-9・08-impl-contracts の 2.1 の 7。checks/ast_rules.py の check_subprocess）。

表の行: subprocess を使うのは tree/git_ro.py と preflight/client_version.py だけで、呼び出しは引数の配列・shell=False・env を持ち、
run などは timeout を、Popen は wait か communicate の timeout を持つこと。シェルを通す呼び出しは無いこと。
git の呼び出し表の固定のフラグは test_tree_git_ro.CallTable が確かめる（ここでは重ねない）。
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
GOOD = ("import subprocess\n"
        "def spawn(argv, env):\n"
        "    proc = subprocess.Popen(argv, env=env, shell=False, encoding='utf-8', errors='replace')\n"
        "    proc.wait(timeout=5)\n")
ROWS = (
    ("s-001", {S + "core/x.py": ls.py("import subprocess\n")}, ["ast.subprocess"]),
    ("s-002", {S + "tree/git_ro.py": ls.py(GOOD)}, []),
    ("s-003", {S + "tree/git_ro.py": ls.py(GOOD.replace("Popen(argv", "Popen('git status'"))}, ["ast.subprocess"]),
    ("s-004", {S + "preflight/client_version.py": ls.py(GOOD.replace("env=env, ", ""))}, ["ast.subprocess"]),
    ("s-005", {S + "tree/git_ro.py": ls.py(GOOD.replace("proc.wait(timeout=5)", "proc.wait()"))}, ["ast.subprocess"]),
    ("s-006", {S + "tree/git_ro.py": ls.py("import subprocess\nsubprocess.run(['git'], env={}, shell=False, encoding='utf-8', errors='replace')\n")},
     ["ast.subprocess"]),
    ("s-007", {S + "tree/git_ro.py": ls.py("import subprocess\nout = subprocess.getoutput('ls')\n")}, ["ast.subprocess"]),
    ("s-008", {S + "tree/git_ro.py": ls.py("from subprocess import Popen\n")}, ["ast.subprocess"]),
    ("s-009", {S + "tests/test_x.py": ls.py("import subprocess\nsubprocess.run('ls', shell=True)\n")}, []),
    ("s-010", {S + "tree/git_ro.py": ls.py(GOOD.replace("shell=False, ", ""))}, ["ast.subprocess"]),
    ("s-011", {S + "tree/git_ro.py": ls.py(GOOD.replace("Popen(argv", "Popen('git ' + argv"))}, ["ast.subprocess"]),
)


class SubprocessShape(unittest.TestCase):
    def test_ac02_fixture_rows(self):
        for row_id, files, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    self.assertEqual(ls.rules(ast_rules.check_subprocess(root)), sorted(expect))

    def test_ac02_distribution(self):
        self.assertEqual(ls.render(ast_rules.check_subprocess()), "")


if __name__ == "__main__":
    unittest.main()
