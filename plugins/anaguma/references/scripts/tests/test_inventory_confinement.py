"""inventory/ の閉じ込めの試験（2.1 の 2・5・6・7・8・10 と 2.2 の依存の向きを AST で確かめる）。

配布物全体の lint は checks/ の担当（T3-01）。ここは在庫と seed のモジュールが約束を破っていないことだけを見る:
先頭の UTF-8 の再構成・ネットワークと subprocess の API を import しない・open と書き込みの呼び出しを使わない（読み書きは
core.safe_io だけ）・環境変数を読まない・eval と exec を使わない・core のほかは inventory の中だけを import する（例外は
読むためだけの scope と runlog。ALLOWED_PACKAGES の注記）。
"""
import sys
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import ast
import os
import unittest

_SCRIPTS = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
FOLDER = "inventory"
EXPECTED = ("__init__.py", "inventory.py", "seed.py", "symbols.py", "work.py")
WRITE_CALLS = {"replace", "rename", "remove", "unlink", "rmdir", "mkdir", "makedirs", "utime", "chmod", "fchmod", "open",
               "removedirs", "truncate", "symlink", "link", "write", "system", "popen", "startfile"}
FORBIDDEN_IMPORTS = {
    "subprocess", "socket", "ssl", "http", "urllib", "ftplib", "smtplib", "asyncio", "socketserver", "xmlrpc",
    "pickle", "marshal", "ctypes", "importlib", "shelve", "yaml", "requests", "shutil", "tempfile",
}
FORBIDDEN_BUILTINS = {"eval", "exec", "compile", "__import__", "open"}
# scope は診断を始める前の確かめ（承認の記録・承認記録つきの範囲・顧客の承諾）を読むためだけに使う（リードの依頼。書き込まない）。
# runlog は packet の取り込みの記録（実行記録の ledger_ingest・report_rendered の出来事）を読むためだけに使う（H-1。LD-131 の補いの
# (a)。B16・B17 が取り込みの終わっていない packet を数える。書き込まない）
ALLOWED_PACKAGES = {"core", "inventory", "scope", "runlog"}
STDLIB = {"sys", "os", "re", "stat", "fnmatch", "json", "hashlib", "datetime"}


def sources():
    base = os.path.join(_SCRIPTS, FOLDER)
    for name in sorted(os.listdir(base)):
        if name.endswith(".py"):
            path = os.path.join(base, name)
            with open(path, encoding="utf-8") as handle:
                yield name, ast.parse(handle.read(), filename=path)


class Confinement(unittest.TestCase):
    def test_files_exist(self):
        self.assertEqual(sorted(name for name, _tree in sources()), sorted(EXPECTED))

    def test_head_reconfigures_utf8(self):
        for name, tree in sources():
            with self.subTest(name=name):
                body = tree.body
                start = 1 if isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant) else 0
                self.assertIsInstance(body[start], ast.Import)
                self.assertEqual(body[start].names[0].name, "sys")
                calls = [ast.dump(statement) for statement in body[start + 1:start + 3]]
                self.assertTrue(all("reconfigure" in call for call in calls))
                self.assertIn("stdout", calls[0])
                self.assertIn("stderr", calls[1])

    def test_imports_and_calls(self):
        for name, tree in sources():
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".")[0]
                        with self.subTest(name=name, module=alias.name):
                            self.assertNotIn(top, FORBIDDEN_IMPORTS)
                            self.assertIn(top, STDLIB | ALLOWED_PACKAGES)
                elif isinstance(node, ast.ImportFrom):
                    with self.subTest(name=name, module=node.module):
                        self.assertEqual(node.level, 0)
                        top = (node.module or "").split(".")[0]
                        self.assertNotIn(top, FORBIDDEN_IMPORTS)
                        self.assertIn(top, STDLIB | ALLOWED_PACKAGES)
                elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                    with self.subTest(name=name, call=node.func.id):
                        self.assertNotIn(node.func.id, FORBIDDEN_BUILTINS)
                elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "os":
                    with self.subTest(name=name, attr=node.attr):
                        self.assertNotIn(node.attr, WRITE_CALLS)
                        self.assertNotIn(node.attr, ("environ", "getenv", "putenv", "unsetenv", "environb"))
                elif isinstance(node, ast.Attribute) and node.attr in ("environ", "getenv"):
                    with self.subTest(name=name, attr=node.attr):
                        self.fail("環境変数は core/envpolicy の中だけで読む")

    def test_no_hidden_characters_in_sources(self):
        # 隠し文字（書式文字・制御文字）をソースと表にそのまま書かない（試験の中で組み立てる）
        import unicodedata
        tests = os.path.join(_SCRIPTS, "tests")
        files = [os.path.join(_SCRIPTS, FOLDER, name) for name in EXPECTED]
        files += [os.path.join(tests, name) for name in sorted(os.listdir(tests))
                  if name.startswith("test_inventory_") or name == "inventory_support.py"]
        files += [os.path.join(tests, "tables", name) for name in sorted(os.listdir(os.path.join(tests, "tables")))
                  if name in ("ac23_symbols.json", "ac51_seed_scan.json", "ac51_inventory_languages.json",
                              "ac52_inventory_attention.json", "ac54_inventory_budget.json", "ac54_work_budget.json",
                              "ac08_inventory_gate.json")]
        self.assertEqual(len(files), len(set(files)))
        for path in files:
            with open(path, encoding="utf-8") as handle:
                text = handle.read()
            with self.subTest(path=os.path.basename(path)):
                found = sorted(set(hex(ord(ch)) for ch in text
                                   if ch not in "\n\t" and unicodedata.category(ch) in ("Cf", "Cc", "Co", "Cn")))
                self.assertEqual(found, [])

    def test_no_main_guard(self):
        # 単独で起動する入口を置かない（入口は entry/cli.py・hooks/guard.py・tests/run_all.py だけ）
        for name, tree in sources():
            with self.subTest(name=name):
                for node in tree.body:
                    if isinstance(node, ast.If) and "__main__" in ast.dump(node.test):
                        self.fail("if __name__ == '__main__' を置かない")


if __name__ == "__main__":
    unittest.main()
