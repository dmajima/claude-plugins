"""環境変数の読み取りの lint の試験（AC-02 (iv)・08-impl-contracts の 2.1 の 5。checks/ast_rules.py の check_environ）。

表の行: 環境変数を読むのは core/envpolicy.py だけで、読んでよい名前の定数が決まった集合のままであること。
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
NAMES = ("READ_ALLOWED = ('HOME', 'USERPROFILE', 'PATH', 'SYSTEMROOT', 'WINDIR', 'CLAUDE_CODE_SESSION_ATTENDED', "
         "'CLAUDE_CODE_ENTRYPOINT', 'PWD', 'CLAUDE_CODE_REMOTE', 'CLAUDE_CONFIG_DIR')\nHOOK_ONLY_ALLOWED = ('CLAUDE_PLUGIN_ROOT',)\n")
ROWS = (
    ("env-001", {S + "core/paths.py": ls.py("import os\nHOME = os.environ.get('HOME')\n")}, ["ast.environ"]),
    ("env-002", {S + "core/envpolicy.py": ls.py("import os\n" + NAMES + "def get(name):\n    return os.environ.get(name)\n")}, []),
    ("env-003", {S + "core/envpolicy.py": ls.py(NAMES.replace("'WINDIR'", "'WINDIR', 'BB_NOW'"))}, ["ast.environ_names"]),
    ("env-004", {S + "core/envpolicy.py": ls.py(NAMES.split("\n")[0] + "\n")}, ["ast.environ_names"]),
    ("env-005", {S + "scope/x.py": ls.py("from os import getenv\n")}, ["ast.environ"]),
    ("env-006", {S + "probe/x.py": ls.py("from core import envpolicy\nroot = envpolicy.get_plugin_root()\n")}, ["ast.environ"]),
    ("env-007", {S + "hooks/guard.py": ls.py("from core import envpolicy\nroot = envpolicy.get_plugin_root()\n")}, []),
    ("env-008", {S + "tests/test_x.py": ls.py("import os\nvalue = os.environ.get('HOME')\n")}, []),
    ("env-009", {S + "ledger/x.py": ls.py("import os\nos.putenv('A', 'B')\n")}, ["ast.environ"]),
)


class EnvironReads(unittest.TestCase):
    def test_ac02_fixture_rows(self):
        for row_id, files, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    self.assertEqual(ls.rules(ast_rules.check_environ(root)), sorted(expect))

    def test_ac02_distribution(self):
        self.assertEqual(ls.render(ast_rules.check_environ()), "")


if __name__ == "__main__":
    unittest.main()
