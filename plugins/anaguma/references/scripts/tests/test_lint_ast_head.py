"""先頭の UTF-8 の再構成の lint の試験（AC-55・08-impl-contracts の 2.1 の 2・7.1。checks/ast_rules.py の check_head）。

表の行: すべての .py（tests を含む）で、文書の文字列（と __future__）の後が import sys、その直後が標準出力・標準エラーの
UTF-8 の再構成（直接か hasattr の形）であること。構文の誤りも違反。誤検知ベンチの検体（対象の言語のデータ）は対象外。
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
DIRECT = 'import sys\nsys.stdout.reconfigure(encoding="utf-8")\nsys.stderr.reconfigure(encoding="utf-8")\nimport os\n'
ROWS = (
    ("h-001", {S + "core/x.py": DIRECT}, []),
    ("h-002", {S + "core/x.py": ls.py("import os\n")}, []),
    ("h-003", {S + "core/x.py": '"""文書"""\n' + DIRECT}, []),
    ("h-004", {S + "core/x.py": "import sys\nimport os\n"}, ["ast.head"]),
    ("h-005", {S + "core/x.py": 'import sys\nsys.stderr.reconfigure(encoding="utf-8")\nsys.stdout.reconfigure(encoding="utf-8")\n'}, ["ast.head"]),
    ("h-006", {S + "core/x.py": DIRECT.replace('"utf-8")\nsys.stderr', '"cp932")\nsys.stderr')}, ["ast.head"]),
    ("h-007", {S + "core/x.py": "import os\n" + DIRECT}, ["ast.head"]),
    ("h-008", {S + "core/x.py": DIRECT + "def broken(:\n"}, ["ast.syntax"]),
    ("h-009", {S + "tests/test_x.py": "import unittest\n"}, ["ast.head"]),
    ("h-010", {S + "core/x.py": "from __future__ import annotations\n" + DIRECT}, []),
    ("h-011", {S + "tests/bench/samples/app.py": "import flask\n"}, []),
    ("h-012", {S + "core/x.py": 'import sys\nif hasattr(sys.stdout, "reconfigure"):\n    sys.stdout.reconfigure(encoding="utf-8")\nelse:\n    pass\n'
                                'sys.stderr.reconfigure(encoding="utf-8")\n'}, ["ast.head"]),
)


class Utf8Head(unittest.TestCase):
    def test_ac55_fixture_rows(self):
        for row_id, files, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    self.assertEqual(ls.rules(ast_rules.check_head(root)), sorted(expect))

    def test_ac55_distribution(self):
        self.assertEqual(ls.render(ast_rules.check_head()), "")


if __name__ == "__main__":
    unittest.main()
