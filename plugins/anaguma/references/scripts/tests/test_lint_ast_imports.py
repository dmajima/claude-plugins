"""読み込み先の lint の試験（SC-16・AC-55・08-impl-contracts の 2.1 の 1・3・2.2。checks/ast_rules.py の check_imports）。

表の行: import は標準ライブラリと scripts のパッケージ（試験は試験の部品も）だけ・相対の import なし・sys.path は入口と試験だけが
決まった形で変え、cwd を入れない・入口は scripts のパッケージの import の前に読み込み先を固定する・依存の向き（core と hooks と
checks の読み先）と循環・単独で起動する入口（__main__）は cli.py・guard.py・run_all.py と試験だけ・Windows の低水準の部品（_winapi・
msvcrt）を import してよい本体のファイルは core/safe_io.py だけ（i-019〜i-023。試験は対象の外）。
標準ライブラリは版によらない一覧（STDLIB_ALLOWED）で決める（i-017・i-018 と StdlibList。3.9 には sys.stdlib_module_names が無く、
和を取っていたときは 3.9 だけで試験の import〔_winapi・atexit・builtins〕を指摘した）。
実物: プラグインの配布物で違反 0 件。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import lint_support as ls  # noqa: E402
from checks import ast_rules  # noqa: E402

S = ls.SCRIPTS
ENTRY = "import os\n_SCRIPTS = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))\nsys.path[:0] = [_SCRIPTS]\n"
ROWS = (
    ("i-001", {S + "core/x.py": ls.py("import requests\n")}, ["ast.import"]),
    ("i-002", {S + "core/x.py": ls.py("from scope import args\n")}, ["ast.dependency"]),
    ("i-003", {S + "scope/x.py": ls.py("from . import y\n")}, ["ast.import"]),
    ("i-004", {S + "ledger/x.py": ls.py("sys.path.insert(0, 'x')\n")}, ["ast.sys_path"]),
    ("i-005", {S + "entry/cli.py": ls.py("from core import envpolicy\n")}, ["ast.sys_path"]),
    ("i-006", {S + "entry/cli.py": ls.py(ENTRY + "from core import envpolicy\nif __name__ == '__main__':\n    pass\n")}, []),
    ("i-007", {S + "entry/cli.py": ls.py("from core import envpolicy\n" + ENTRY)}, ["ast.sys_path"]),
    ("i-008", {S + "tests/test_x.py": ls.py("sys.path[:0] = ['']\n")}, ["ast.sys_path"]),
    ("i-009", {S + "tests/test_x.py": ls.py("import os\nsys.path.append(os.path.dirname(__file__))\nimport tree_testlib\nimport stubs\n"),
               S + "tests/tree_testlib.py": ls.py(""), S + "tests/stubs/__init__.py": ls.py("")}, []),
    ("i-010", {S + "hooks/guard.py": ls.py(ENTRY + "from ledger import ledger\n")}, ["ast.dependency", "ast.dependency"]),
    ("i-011", {S + "scope/a.py": ls.py("from probe import b\n"), S + "probe/b.py": ls.py("from scope import a\n")}, ["ast.cycle"]),
    ("i-012", {S + "report/x.py": ls.py("if __name__ == '__main__':\n    pass\n")}, ["ast.main"]),
    ("i-013", {S + "tests/test_x.py": ls.py("import unittest\nif __name__ == '__main__':\n    unittest.main()\n")}, []),
    ("i-014", {S + "checks/x.py": ls.py("from ledger import y\n")}, ["ast.dependency"]),
    ("i-015", {S + "tests/test_x.py": ls.py("import os\nsys.path.insert(0, os.getcwd())\n")}, ["ast.sys_path"]),
    ("i-016", {S + "tests/test_x.py": ls.py("import not_a_local_module\n")}, ["ast.import"]),
    # 3.11 からの標準ライブラリ（3.9 に無い）は、動いている版によらず指摘する
    ("i-017", {S + "tests/test_x.py": ls.py("import tomllib\n")}, ["ast.import"]),
    # 試験が使う標準ライブラリ（Windows だけの _winapi を含む）は、動いている版によらず通す
    ("i-018", {S + "tests/test_x.py": ls.py("import atexit\nimport builtins\nimport _winapi\n")}, []),
    # Windows の低水準の部品（_winapi・msvcrt。ファイルのハンドルを直に作る呼び出しは書き込みの検査が見ない）を import してよいのは
    # core/safe_io.py だけ。ほかの本体のファイルは、import の形（from・別名）によらず指摘する。試験は対象の外
    ("i-019", {S + "core/safe_io.py": ls.py("import _winapi\nimport msvcrt\n")}, []),
    ("i-020", {S + "core/x.py": ls.py("import _winapi\n")}, ["ast.import"]),
    ("i-021", {S + "probe/x.py": ls.py("from msvcrt import open_osfhandle\nimport _winapi as w\n")}, ["ast.import", "ast.import"]),
    ("i-022", {S + "hooks/x.py": ls.py("import msvcrt\n")}, ["ast.import"]),
    ("i-023", {S + "tests/test_x.py": ls.py("import msvcrt\nfrom _winapi import CreateJunction\n")}, []),
)


class ImportTargets(unittest.TestCase):
    def test_ac55_fixture_rows(self):
        for row_id, files, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    self.assertEqual(ls.rules(ast_rules.check_imports(root)), sorted(expect))

    def test_ac55_distribution(self):
        self.assertEqual(ls.render(ast_rules.check_imports()), "")


class StdlibList(unittest.TestCase):
    """標準ライブラリの一覧は、動いている Python の sys.stdlib_module_names（3.10 から）の有無と中身によらない"""

    def test_independent_of_running_version(self):
        before = ast_rules.stdlib_names()
        for value in (frozenset(["tomllib", "zoneinfo"]), frozenset()):
            with self.subTest(names=sorted(value)):
                with mock.patch.object(sys, "stdlib_module_names", value, create=True):
                    self.assertEqual(ast_rules.stdlib_names(), before)
        self.assertNotIn("tomllib", before)
        self.assertTrue({"_winapi", "atexit", "builtins", "ipaddress", "os", "re", "sys"} <= before)


if __name__ == "__main__":
    unittest.main()
