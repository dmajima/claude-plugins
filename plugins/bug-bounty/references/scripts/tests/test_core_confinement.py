# core/ と entry/ の閉じ込めの試験（AC-02 の (iv)・(v)・(vi)、2.1 の 2・5・6・7・8・10 を、この 2 フォルダについて AST で確かめる）
# 配布物全体の lint は checks/ の担当（T3-01）。ここは基盤のモジュールが約束を破っていないことだけを見る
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

FOLDERS = ("core", "entry")
WRITE_CALLS = {"replace", "rename", "remove", "unlink", "rmdir", "mkdir", "makedirs", "utime", "chmod", "fchmod", "open", "removedirs", "truncate", "symlink", "link"}
FORBIDDEN_IMPORTS = {
    "subprocess", "socket", "ssl", "http", "urllib", "ftplib", "smtplib", "asyncio", "socketserver", "xmlrpc",
    "pickle", "marshal", "ctypes", "importlib", "shelve", "yaml", "requests",
}
FORBIDDEN_BUILTINS = {"eval", "exec", "compile", "__import__"}
FORBIDDEN_OS = {"system", "popen", "execv", "execve", "execl", "execlp", "execvp", "spawnv", "spawnl", "spawnve", "startfile", "fork"}
EXPECTED = ("core/" + name for name in (
    "__init__.py", "deps.py", "safe_io.py", "paths.py", "registry.py", "window.py", "envpolicy.py", "jsonio.py",
    "schema.py", "reasons.py", "output.py", "fixedtext.py", "knowledge.py", "retention.py",
))


def sources():
    for folder in FOLDERS:
        base = os.path.join(_SCRIPTS, folder)
        for name in sorted(os.listdir(base)):
            if name.endswith(".py"):
                path = os.path.join(base, name)
                with open(path, encoding="utf-8") as handle:
                    yield folder + "/" + name, ast.parse(handle.read(), filename=path)


class Confinement(unittest.TestCase):
    def test_files_exist(self):
        for rel in EXPECTED:
            with self.subTest(rel=rel):
                self.assertTrue(os.path.isfile(os.path.join(_SCRIPTS, *rel.split("/"))))

    def test_head_reconfigures_utf8(self):
        for rel, tree in sources():
            with self.subTest(rel=rel):
                body = tree.body
                self.assertIsInstance(body[0], ast.Import)
                self.assertEqual(body[0].names[0].name, "sys")
                calls = [ast.dump(statement) for statement in body[1:3]]
                self.assertTrue(all("reconfigure" in call for call in calls))
                self.assertIn("stdout", calls[0])
                self.assertIn("stderr", calls[1])

    def test_no_forbidden_calls_or_imports(self):
        for rel, tree in sources():
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        with self.subTest(rel=rel, module=alias.name):
                            self.assertNotIn(alias.name.split(".")[0], FORBIDDEN_IMPORTS)
                elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                    with self.subTest(rel=rel, module=node.module):
                        self.assertNotIn(node.module.split(".")[0], FORBIDDEN_IMPORTS)
                elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                    with self.subTest(rel=rel, call=node.func.id):
                        self.assertNotIn(node.func.id, FORBIDDEN_BUILTINS)
                elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "os":
                    with self.subTest(rel=rel, attr=node.attr):
                        self.assertNotIn(node.attr, FORBIDDEN_OS)

    def test_writes_only_in_safe_io(self):
        for rel, tree in sources():
            if rel == "core/safe_io.py":
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in ("os", "shutil"):
                    with self.subTest(rel=rel, attr=node.attr):
                        self.assertFalse(node.value.id == "shutil" or node.attr in WRITE_CALLS)
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "open":
                    with self.subTest(rel=rel, call="open"):
                        self.fail("open は safe_io の中だけ")

    def test_environ_only_in_envpolicy(self):
        for rel, tree in sources():
            if rel == "core/envpolicy.py":
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.Attribute) and node.attr in ("environ", "getenv", "putenv", "unsetenv", "environb"):
                    with self.subTest(rel=rel, attr=node.attr):
                        self.fail("環境変数は envpolicy の中だけで読む")

    def test_no_cli_injection_points(self):
        # 時計・乱数・transport・状態ディレクトリ・home を CLI の引数で渡せない（AC-02 (iv)）
        for rel, tree in sources():
            if not rel.startswith("entry/"):
                continue
            for node in ast.walk(tree):
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    names = [alias.name for alias in node.names] + ([node.module] if isinstance(node, ast.ImportFrom) and node.module else [])
                    with self.subTest(rel=rel):
                        self.assertNotIn("argparse", names)
        options = set()
        # B01 の --base は決まった語 work だけを取る（場所は渡さない。W は bash の作業ディレクトリ、python の基点は venv の場所から
        # 求める。12-desktop-cowork-design の 3.4.2 の 1・6）
        b01_forms = (("B01", dispatch.PY_B01_FORM), ("B01", dispatch.REST_B01_WORK_FORM), ("B01", dispatch.PY_B01_WORK_FORM))
        for _form_id, form in dispatch.REST_FORMS + b01_forms:
            options.update(token for token in form.split(" ") if token.startswith("--"))
        self.assertEqual(options, {"--mode", "--run", "--nonce", "--inbox", "--env", "--step", "--packet", "--plan-hash", "--base"})
        for form in (dispatch.REST_B01_WORK_FORM, dispatch.PY_B01_WORK_FORM):
            with self.subTest(form=form):
                tokens = form.split(" ")
                self.assertEqual(tokens[tokens.index("--base") + 1], "work")


if __name__ == "__main__":
    unittest.main()
