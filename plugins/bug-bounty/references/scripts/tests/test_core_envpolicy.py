# core/envpolicy の試験（AC-55・INV-44・SC-1・LD-44・AC-02 (iv)）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import shutil
import subprocess
import tempfile
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import envpolicy  # noqa: E402


def load_table(name):
    with open(os.path.join(_TESTS, "tables", name), encoding="utf-8") as handle:
        return json.load(handle)


class ScrubTable(unittest.TestCase):
    def test_ac55_env_rows(self):
        table = load_table("ac55_env_scrub.json")
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                name = row["input"]["name"]
                self.assertEqual(envpolicy.is_scrub_target(name), row["expect"]["scrub"])
                self.assertEqual(envpolicy.is_dangerous_override(name), row["expect"]["override"])

    def test_scrub_removes_names_only(self):
        environ = {
            "SSL_CERT_FILE": "canary-ssl",
            "http_proxy": "canary-proxy",
            "BASH_ENV": "canary-bashenv",
            "LD_PRELOAD": "canary-ld",
            "GIT_DIR": "canary-git",
            "PATH": "/usr/bin",
            "LANG": "C",
        }
        removed = envpolicy.scrub(environ)
        self.assertEqual(removed, sorted(["SSL_CERT_FILE", "http_proxy", "BASH_ENV", "LD_PRELOAD", "GIT_DIR"]))
        self.assertEqual(environ, {"PATH": "/usr/bin", "LANG": "C"})
        for value in removed:
            self.assertNotIn("canary", value)


class ChildEnv(unittest.TestCase):
    def test_canary_values_not_inherited(self):
        environ = {
            "PATH": "/bin",
            "HOME": "/home/u",
            "SSL_CERT_DIR": "canary",
            "LD_LIBRARY_PATH": "canary",
            "DYLD_INSERT_LIBRARIES": "canary",
            "GIT_CONFIG_GLOBAL": "canary",
            "HTTPS_PROXY": "canary",
            "ENV": "canary",
            "PYTHONPATH": "canary",
            "CLAUDE_CODE_MESSAGING_TOKEN": "canary",
        }
        child = envpolicy.child_env({"GIT_TERMINAL_PROMPT": "0", "GIT_PAGER": "cat", "GIT_CONFIG_NOSYSTEM": "1"}, environ=environ, windows=False)
        self.assertEqual(sorted(child), ["GIT_CONFIG_NOSYSTEM", "GIT_PAGER", "GIT_TERMINAL_PROMPT", "HOME", "PATH"])
        self.assertEqual(sum(1 for value in child.values() if value == "canary"), 0)

    def test_rejects_dangerous_extra(self):
        for name in ("GIT_DIR", "SSL_CERT_FILE", "LD_PRELOAD", "all_proxy", "BASH_ENV"):
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    envpolicy.child_env({name: "x"}, environ={})

    def test_git_fixed_values_only(self):
        # LD-53: GIT_ALLOW_PROTOCOL=none・GIT_NO_LAZY_FETCH=1 も固定の値のときだけ渡せる
        child = envpolicy.child_env({"GIT_ALLOW_PROTOCOL": "none", "GIT_NO_LAZY_FETCH": "1", "LC_ALL": "C"}, environ={}, windows=False)
        self.assertEqual(child, {"GIT_ALLOW_PROTOCOL": "none", "GIT_NO_LAZY_FETCH": "1", "LC_ALL": "C"})
        for name, value in (
            ("GIT_ALLOW_PROTOCOL", "file:https"),
            ("GIT_NO_LAZY_FETCH", "0"),
            ("GIT_PAGER", "less"),
            ("GIT_TERMINAL_PROMPT", "1"),
            ("GIT_CONFIG_NOSYSTEM", "0"),
        ):
            with self.subTest(name=name, value=value):
                with self.assertRaises(ValueError):
                    envpolicy.child_env({name: value}, environ={})

    def test_rejects_non_string(self):
        with self.assertRaises(ValueError):
            envpolicy.child_env({"LC_ALL": 1}, environ={})


class GitCeiling(unittest.TestCase):
    """LD-99 の (5): GIT_CEILING_DIRECTORIES は git_ro が確かめた値を git_ceiling で渡すときだけ（extra では渡せない）"""

    B = chr(92)

    def local_parent(self):
        return os.path.dirname(os.path.realpath(_TESTS))

    def test_verified_value_is_passed(self):
        parent = self.local_parent()
        child = envpolicy.child_env(environ={}, git_ceiling=parent)
        self.assertEqual(child[envpolicy.CHILD_GIT_CEILING], parent)
        self.assertNotIn(envpolicy.CHILD_GIT_CEILING, envpolicy.child_env(environ={}))

    def test_extra_cannot_pass_it(self):
        with self.assertRaises(ValueError):
            envpolicy.child_env({envpolicy.CHILD_GIT_CEILING: self.local_parent()}, environ={})

    def test_inherited_value_is_not_passed(self):
        child = envpolicy.child_env(environ={"PATH": "/bin", envpolicy.CHILD_GIT_CEILING: "/"}, windows=False)
        self.assertNotIn(envpolicy.CHILD_GIT_CEILING, child)

    def test_rejected_shapes(self):
        parent = self.local_parent()
        rows = (
            ("relative", "rel" + os.sep + "dir"),
            ("list", parent + os.pathsep + parent),
            ("control", parent + "\n"),
            ("not-normalized", parent + os.sep + "." + os.sep + "x"),
            ("network", self.B * 2 + "attacker.example" + self.B + "s"),
            ("network-slash", "/" * 2 + "attacker.example" + "/" + "s"),
            ("empty", ""),
            ("non-string", 1),
        )
        for row_id, value in rows:
            with self.subTest(id=row_id):
                self.assertFalse(envpolicy.ceiling_allowed(value))
                with self.assertRaises(ValueError):
                    envpolicy.child_env(environ={}, git_ceiling=value)

    @unittest.skipUnless(os.name == "nt", "Windows だけの経路")
    def test_windows_needs_a_drive(self):
        self.assertFalse(envpolicy.ceiling_allowed(self.B + "Users"))
        self.assertTrue(envpolicy.ceiling_allowed(os.path.splitdrive(self.local_parent())[0] + self.B))


class WindowsRuntime(unittest.TestCase):
    """Windows の動作に要る変数（SystemRoot・SystemDrive・WINDIR・COMSPEC・PATHEXT）を子プロセスに残す"""

    ENVIRON = {
        "Path": r"C:\bin",
        "SystemRoot": r"C:\Windows",
        "SystemDrive": "C:",
        "windir": r"C:\Windows",
        "ComSpec": r"C:\Windows\system32\cmd.exe",
        "PATHEXT": ".COM;.EXE",
        "HOME": "C:/h",
        "LD_PRELOAD": "canary",
    }

    def test_kept_on_windows_case_insensitive(self):
        child = envpolicy.child_env(environ=dict(self.ENVIRON), windows=True)
        self.assertEqual(
            child,
            {
                "PATH": r"C:\bin",
                "HOME": "C:/h",
                "SYSTEMROOT": r"C:\Windows",
                "SYSTEMDRIVE": "C:",
                "WINDIR": r"C:\Windows",
                "COMSPEC": r"C:\Windows\system32\cmd.exe",
                "PATHEXT": ".COM;.EXE",
            },
        )
        self.assertFalse(set(envpolicy.WINDOWS_RUNTIME) & set(envpolicy.DANGEROUS_OVERRIDE_EXACT))

    def test_not_added_on_posix(self):
        child = envpolicy.child_env(environ={"PATH": "/bin", "HOME": "/h", "SYSTEMROOT": "x", "SYSTEMDRIVE": "y"}, windows=False)
        self.assertEqual(child, {"PATH": "/bin", "HOME": "/h"})
        self.assertEqual(envpolicy.windows_runtime({"SYSTEMROOT": "x"}, windows=False), {})

    @unittest.skipUnless(os.name == "nt", "Windows だけの経路")
    def test_falls_back_to_original_environment(self):
        # 渡した環境に無くても、元の環境から引き継ぐ（git_ro の試験の最小の環境でも欠けない）
        child = envpolicy.child_env(environ={"PATH": envpolicy.get("PATH") or ""})
        for name in ("SYSTEMROOT", "SYSTEMDRIVE", "WINDIR"):
            with self.subTest(name=name):
                self.assertTrue(child.get(name))

    @unittest.skipUnless(os.name == "nt", "Windows だけの経路")
    def test_child_process_keeps_systemroot_without_stray_folder(self):
        cwd = tempfile.mkdtemp(prefix="bb-child-")
        try:
            code = (
                "import os, sys\n"
                "sys.stdout.reconfigure(encoding='utf-8')\n"
                "sys.stderr.reconfigure(encoding='utf-8')\n"
                "sys.stdout.write(os.environ.get('SystemRoot', '') + '|' + os.environ.get('SystemDrive', ''))\n"
            )
            done = subprocess.run(
                [sys.executable, "-I", "-B", "-c", code],
                cwd=cwd,
                env=envpolicy.child_env(environ={"PATH": envpolicy.get("PATH") or ""}),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                timeout=60,
            )
            root, drive = (done.stdout.split("|") + ["", ""])[:2]
            self.assertEqual(done.returncode, 0)
            self.assertTrue(root)
            self.assertTrue(drive)
            self.assertEqual(os.listdir(cwd), [])
        finally:
            shutil.rmtree(cwd, ignore_errors=True)


class ReadAllowed(unittest.TestCase):
    def test_allowed_and_denied_names(self):
        environ = {"HOME": "/h", "CLAUDE_CODE_SESSION_ATTENDED": "1", "SECRET_TOKEN": "x", "CLAUDE_PLUGIN_ROOT": "/p"}
        self.assertEqual(envpolicy.get("HOME", environ), "/h")
        self.assertEqual(envpolicy.get("CLAUDE_CODE_SESSION_ATTENDED", environ), "1")
        with self.assertRaises(ValueError):
            envpolicy.get("SECRET_TOKEN", environ)
        with self.assertRaises(ValueError):
            envpolicy.get("CLAUDE_PLUGIN_ROOT", environ)
        self.assertEqual(envpolicy.get_plugin_root(environ), "/p")
        self.assertEqual(envpolicy.allowed_env(environ), {"HOME": "/h", "CLAUDE_CODE_SESSION_ATTENDED": "1"})


if __name__ == "__main__":
    unittest.main()
