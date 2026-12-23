"""CLI の注入口の lint の試験（AC-02 (iv)・08-impl-contracts の 2.1 の 9。checks/ast_rules.py の check_cli）。

表の行: tests の外で引数の解析器（argparse・optparse・getopt）を使わず、時計・乱数・transport・状態ディレクトリ・ホーム側の基点を
渡す引数の文字列（--now・--seed・--transport・--home-base など）が無いこと。git の固定のフラグなどは当たらない。
入口の許可形の引数の集合は test_core_confinement.Confinement.test_no_cli_injection_points が確かめる（ここでは重ねない）。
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
    ("c-001", {S + "scope/x.py": ls.py("import argparse\n")}, ["ast.cli"]),
    ("c-002", {S + "core/x.py": ls.py("OPTION = '--now'\n")}, ["ast.cli"]),
    ("c-003", {S + "entry/x.py": ls.py("OPTION = '--home-base=/x'\n")}, ["ast.cli"]),
    ("c-004", {S + "tree/git_ro.py": ls.py("FLAGS = ('--no-optional-locks', '--ignore-submodules=all')\n")}, []),
    ("c-005", {S + "tests/run_all.py": ls.py("import argparse\nSEED = '--seed'\n")}, []),
    ("c-006", {S + "inventory/x.py": ls.py("import getopt\n")}, ["ast.cli"]),
    ("c-007", {S + "probe/x.py": ls.py("OPTIONS = ['--transport', '--resolver']\n")}, ["ast.cli", "ast.cli"]),
    ("c-008", {S + "scope/args.py": ls.py("OPTIONS = ('--run', '--inbox', '--env', '--nonce')\n")}, []),
)


class CliInjection(unittest.TestCase):
    def test_ac02_fixture_rows(self):
        for row_id, files, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    self.assertEqual(ls.rules(ast_rules.check_cli(root)), sorted(expect))

    def test_ac02_distribution(self):
        self.assertEqual(ls.render(ast_rules.check_cli()), "")


if __name__ == "__main__":
    unittest.main()
