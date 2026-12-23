"""書き込みの閉じ込めの lint の試験（AC-02 (v)・AC-55・08-impl-contracts の 2.1 の 6。checks/ast_rules.py の check_writes）。

表の行: ファイルを変える呼び出し（書き込みの open・os の変更・shutil・tempfile・パスの書き込み・ファイルへのログ）は
core/safe_io.py の中だけで、読み取りの open と自前の API（registry.touch など）は当たらないこと。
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
    ("w-001", {S + "core/x.py": ls.py("f = open('p', 'w', encoding='utf-8')\n")}, ["ast.write"]),
    ("w-002", {S + "core/safe_io.py": ls.py("import os\nos.replace('a', 'b')\nf = open('p', 'wb')\n")}, []),
    ("w-003", {S + "report/x.py": ls.py("import os\nos.remove('p')\n")}, ["ast.write"]),
    ("w-004", {S + "ledger/x.py": ls.py("import shutil\nshutil.rmtree('p')\n")}, ["ast.write", "ast.write"]),
    ("w-005", {S + "report/x.py": ls.py("f = open('p', 'rb')\ng = open('q', encoding='utf-8')\n")}, []),
    ("w-006", {S + "inventory/x.py": ls.py("def f(mode):\n    return open('p', mode)\n")}, ["ast.write"]),
    ("w-007", {S + "entry/x.py": ls.py("from core import registry, safe_io\nregistry.touch(1, 2)\nsafe_io.write_bytes('p', b'', [])\n")}, []),
    ("w-008", {S + "scope/x.py": ls.py("import pathlib\npathlib.Path('p').write_text('x', encoding='utf-8')\n")}, ["ast.write"]),
    ("w-009", {S + "refresh/x.py": ls.py("import tempfile\n")}, ["ast.write"]),
    ("w-010", {S + "tests/test_x.py": ls.py("f = open('p', 'w', encoding='utf-8')\n")}, []),
    ("w-011", {S + "checks/x.py": ls.py("f = open('p', 'a', encoding='utf-8')\n")}, ["ast.write"]),
    ("w-012", {S + "report/x.py": ls.py("import logging\nhandler = logging.FileHandler('x.log')\n")}, ["ast.write"]),
    ("w-013", {S + "probe/x.py": ls.py("f = open('p', mode='r+', encoding='utf-8')\n")}, ["ast.write"]),
    ("w-014", {S + "intel/x.py": ls.py("import os\nfd = os.open('p', os.O_RDONLY)\n")}, ["ast.write"]),
)


class WriteCalls(unittest.TestCase):
    def test_ac02_fixture_rows(self):
        for row_id, files, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    self.assertEqual(ls.rules(ast_rules.check_writes(root)), sorted(expect))

    def test_ac02_distribution(self):
        self.assertEqual(ls.render(ast_rules.check_writes()), "")


if __name__ == "__main__":
    unittest.main()
