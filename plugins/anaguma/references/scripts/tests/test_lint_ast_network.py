"""ネットワークの API の lint の試験（AC-02 (iii)・INV-39。checks/ast_rules.py の check_network）。

表の行: 一時フォルダの配布物に 1 つずつ置いたソースで、決まった規則の違反だけが出ること（違反の無い行は 0 件）。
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
    ("net-001", {S + "core/x.py": ls.py("import socket\n")}, ["ast.network"]),
    ("net-002", {S + "probe/probe_net.py": ls.py("import socket\nimport ssl\nimport http.client\n")}, []),
    ("net-003", {S + "scope/x.py": ls.py("from urllib import request\n")}, ["ast.network"]),
    ("net-004", {S + "report/x.py": ls.py("import urllib.parse\nfrom urllib import parse\n")}, []),
    ("net-005", {S + "tests/test_x.py": ls.py("import http.server\n")}, []),
    ("net-006", {S + "intel/intel_net.py": ls.py("import ssl\nctx = ssl.create_default_context()\nctx.check_hostname = False\n")}, ["ast.tls"]),
    ("net-007", {S + "refresh/refresh_net.py": ls.py("import ssl\nctx = ssl._create_unverified_context()\n")}, ["ast.tls"]),
    ("net-008", {S + "probe/probe_net.py": ls.py("METHOD = 'POST'\n")}, ["ast.method"]),
    ("net-009", {S + "core/netpolicy.py": ls.py("METHODS = ('GET', 'HEAD', 'PUT')\n")}, ["ast.method"]),
    ("net-010", {S + "core/netpolicy.py": ls.py("METHODS = ('GET', 'HEAD')\n")}, []),
    ("net-011", {S + "checks/x.py": ls.py("import asyncio\n")}, ["ast.network"]),
    ("net-012", {S + "hooks/guard.py": ls.py("import http.client\n")}, ["ast.network"]),
    ("net-013", {S + "ledger/x.py": ls.py("import urllib\n")}, ["ast.network"]),
    ("net-014", {S + "intel/intel_net.py": ls.py("import ssl\nmode = ssl.CERT_" + "NONE\n")}, ["ast.tls"]),
    ("net-015", {S + "intel/intel_net.py": ls.py("METHOD = 'POST'\n")}, []),
)


class NetworkImports(unittest.TestCase):
    def test_ac02_fixture_rows(self):
        for row_id, files, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    self.assertEqual(ls.rules(ast_rules.check_network(root)), sorted(expect))

    def test_ac02_distribution(self):
        self.assertEqual(ls.render(ast_rules.check_network()), "")


if __name__ == "__main__":
    unittest.main()
