"""encoding の明示の lint の試験（AC-55・08-impl-contracts の 2.1 の 6・7。checks/ast_rules.py の check_encoding）。

表の行: open・io.open・codecs.open はテキストのモードなら encoding を明示し、バイナリのモード（b）なら encoding を渡さず、
mode は文字列で書くこと（tests を含む）。subprocess は encoding="utf-8"・errors="replace" を渡すこと（tests を除く）。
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
    ("e-001", {S + "core/x.py": ls.py("f = open('p')\n")}, ["ast.encoding"]),
    ("e-002", {S + "core/x.py": ls.py("f = open('p', encoding='utf-8')\n")}, []),
    ("e-003", {S + "core/x.py": ls.py("f = open('p', 'rb')\n")}, []),
    ("e-004", {S + "core/x.py": ls.py("f = open('p', 'rb', encoding='utf-8')\n")}, ["ast.encoding"]),
    ("e-005", {S + "core/x.py": ls.py("def f(mode):\n    return open('p', mode, encoding='utf-8')\n")}, ["ast.encoding"]),
    ("e-006", {S + "tests/test_x.py": ls.py("f = open('p', 'w')\n")}, ["ast.encoding"]),
    ("e-007", {S + "tree/git_ro.py": ls.py("import subprocess\nsubprocess.Popen(['git'], shell=False, env={}, errors='replace')\n")}, ["ast.encoding"]),
    ("e-008", {S + "tests/test_x.py": ls.py("import subprocess\nsubprocess.run(['bash'], timeout=5)\n")}, []),
    ("e-009", {S + "report/x.py": ls.py("import io\nf = io.open('p', 'w')\n")}, ["ast.encoding"]),
    ("e-010", {S + "report/x.py": ls.py("import codecs\nf = codecs.open('p', encoding=None)\n")}, ["ast.encoding"]),
    ("e-011", {S + "preflight/client_version.py": ls.py("import subprocess\nsubprocess.Popen(['claude'], shell=False, env={}, encoding='cp932', errors='replace')\n")},
     ["ast.encoding"]),
    ("e-012", {S + "core/x.py": ls.py("f = open('p', mode='w', encoding='utf-8')\n")}, []),
)


class ExplicitEncoding(unittest.TestCase):
    def test_ac55_fixture_rows(self):
        for row_id, files, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    self.assertEqual(ls.rules(ast_rules.check_encoding(root)), sorted(expect))

    def test_ac55_distribution(self):
        self.assertEqual(ls.render(ast_rules.check_encoding()), "")


if __name__ == "__main__":
    unittest.main()
