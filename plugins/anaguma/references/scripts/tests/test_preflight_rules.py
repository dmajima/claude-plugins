# preflight/ の閉じ込めの試験（08-impl-contracts の 2.1 の 1・2・5・6・7・8・10、AC-02 (iv)〜(vi)・AC-55 を AST で確かめる）
# 配布物全体の lint は checks/ の担当（T3-01）。ここは T1-07 のモジュールが約束を守っていることだけを見る
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import ast
import os
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from entry import dispatch  # noqa: E402

FOLDER = "preflight"
EXPECTED = ("__init__.py", "preflight.py", "baseline.py", "mode.py", "client_version.py")
WRITE_CALLS = {"replace", "rename", "remove", "unlink", "rmdir", "mkdir", "makedirs", "utime", "chmod", "fchmod", "open", "removedirs", "truncate", "symlink", "link", "chdir"}
FORBIDDEN_IMPORTS = {
    "socket", "ssl", "http", "urllib", "ftplib", "smtplib", "asyncio", "socketserver", "xmlrpc",
    "pickle", "marshal", "ctypes", "importlib", "shelve", "yaml", "requests", "shutil", "argparse",
}
FORBIDDEN_BUILTINS = {"eval", "exec", "compile", "__import__", "open"}
FORBIDDEN_OS = {"system", "popen", "execv", "execve", "execl", "execlp", "execvp", "spawnv", "spawnl", "spawnve", "startfile", "fork"}
SUBPROCESS_ONLY = "client_version.py"


def sources():
    base = os.path.join(_SCRIPTS, FOLDER)
    for name in sorted(os.listdir(base)):
        if name.endswith(".py"):
            path = os.path.join(base, name)
            with open(path, "r", encoding="utf-8") as handle:
                text = handle.read()
            yield name, text, ast.parse(text, filename=path)


class PreflightRules(unittest.TestCase):
    def test_files(self):
        names = [name for name, _text, _tree in sources()]
        self.assertEqual(sorted(names), sorted(EXPECTED))

    def test_head_reconfigures_utf8(self):
        for name, _text, tree in sources():
            with self.subTest(name=name):
                body = tree.body
                self.assertIsInstance(body[0], ast.Import)
                self.assertEqual(body[0].names[0].name, "sys")
                calls = [ast.dump(statement) for statement in body[1:3]]
                self.assertTrue(all("reconfigure" in call for call in calls))
                self.assertIn("stdout", calls[0])
                self.assertIn("stderr", calls[1])

    def test_imports(self):
        # 読んでよいのは core・tree・preflight と、承諾の開始の条件の正本の scope.consent だけ（scope は preflight を import しない）
        for name, _text, tree in sources():
            for node in ast.walk(tree):
                modules = []
                if isinstance(node, ast.Import):
                    modules = [(alias.name, None) for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    modules = [(node.module, [alias.name for alias in node.names])]
                for module, names in modules:
                    top = module.split(".")[0]
                    with self.subTest(name=name, module=module):
                        self.assertNotIn(top, FORBIDDEN_IMPORTS)
                        if top == "subprocess":
                            self.assertEqual(name, SUBPROCESS_ONLY)
                        if top == "scope":
                            self.assertEqual((module, names), ("scope", ["consent"]))
                        if top in ("entry", "probe", "runlog", "intel", "ledger", "inventory", "report", "refresh", "hooks", "checks", "tests"):
                            self.fail("preflight が読んでよいのは core・tree・preflight・scope.consent だけ: " + module)

    def test_scope_does_not_import_preflight(self):
        # 循環を作らない（scope は tmp/preflight.json を読むだけ）
        base = os.path.join(_SCRIPTS, "scope")
        # 配布物のフォルダが無いときは skip せず失敗にする（LD-63 の (2)）
        self.assertTrue(os.path.isdir(base), "scope がありません（配布物の欠け）")
        for file_name in sorted(os.listdir(base)):
            if not file_name.endswith(".py"):
                continue
            with open(os.path.join(base, file_name), "r", encoding="utf-8") as handle:
                tree = ast.parse(handle.read())
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    tops = [alias.name.split(".")[0] for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    tops = [node.module.split(".")[0]]
                else:
                    continue
                with self.subTest(file=file_name):
                    self.assertNotIn("preflight", tops)

    def test_no_forbidden_calls(self):
        for name, _text, tree in sources():
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                    with self.subTest(name=name, call=node.func.id):
                        self.assertNotIn(node.func.id, FORBIDDEN_BUILTINS)
                if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "os":
                    with self.subTest(name=name, attr=node.attr):
                        self.assertNotIn(node.attr, FORBIDDEN_OS)
                        self.assertNotIn(node.attr, WRITE_CALLS)
                if isinstance(node, ast.keyword) and node.arg == "shell":
                    with self.subTest(name=name, keyword="shell"):
                        self.assertIs(getattr(node.value, "value", None), False)

    def test_environ_only_through_envpolicy(self):
        for name, _text, tree in sources():
            for node in ast.walk(tree):
                if isinstance(node, ast.Attribute) and node.attr in ("environ", "getenv", "putenv", "unsetenv", "environb"):
                    with self.subTest(name=name, attr=node.attr):
                        self.fail("環境変数は envpolicy の中だけで読む")

    def test_subprocess_call_shape(self):
        # Popen は引数の配列・shell=False・encoding="utf-8"・errors="replace"・env を渡す形だけ（2.1 の 7）
        for name, _text, tree in sources():
            for node in ast.walk(tree):
                func = node.func if isinstance(node, ast.Call) else None
                is_subprocess = isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id == "subprocess"
                if is_subprocess and func.attr in ("Popen", "run", "call", "check_call", "check_output", "getoutput", "getstatusoutput"):
                    with self.subTest(name=name):
                        self.assertEqual(name, SUBPROCESS_ONLY)
                        self.assertEqual(node.func.attr, "Popen")
                        keywords = dict((keyword.arg, keyword.value) for keyword in node.keywords)
                        self.assertEqual(getattr(keywords.get("encoding"), "value", None), "utf-8")
                        self.assertEqual(getattr(keywords.get("errors"), "value", None), "replace")
                        self.assertIs(getattr(keywords.get("shell"), "value", None), False)
                        self.assertIn("env", keywords)
                        self.assertIn("stdin", keywords)

    def test_no_main_guard_and_no_hidden_chars(self):
        for name, text, tree in sources():
            with self.subTest(name=name):
                self.assertNotIn("__main__", text)
                self.assertNotIn("\u00a7", text)
                for ch in text:
                    code = ord(ch)
                    self.assertFalse(0x200B <= code <= 0x200F or 0x202A <= code <= 0x202E or 0x2066 <= code <= 0x2069 or code == 0xFEFF, name)
                self.assertNotIn("\r", text)

    def test_handlers_are_registered(self):
        self.assertIsNotNone(dispatch.module_main("B05", ["preflight", "run", "--run", "x"]))
        self.assertIsNotNone(dispatch.module_main("B13", ["mode", "downgrade", "--run", "x"]))
