# claude --version の読み取りの試験（AC-13・LD-34・V13・SC-9）
# 版は表示だけ。出力の揺れ・解析不能・無出力・起動できない・時間切れ・見つからない・対象の中の実体は「版不明」で、判定を止めない
# 本物の claude は起動しない（偽の出力の注入・偽の実行ファイル・python の子プロセスで確かめる）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import os
import time
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]
if _TESTS not in sys.path:
    sys.path.append(_TESTS)

from core import envpolicy, safe_io  # noqa: E402
from core.deps import Deps  # noqa: E402
from preflight import client_version as cv  # noqa: E402

import preflight_testlib as tl  # noqa: E402

CLAUDE_NAME = "claude.exe" if os.name == "nt" else "claude"
CHILD_HEAD = "import sys; sys.stdout.reconfigure(encoding='utf-8'); sys.stderr.reconfigure(encoding='utf-8'); "


def child(code):
    return [sys.executable, "-I", "-B", "-c", CHILD_HEAD + code]


class ParseTable(unittest.TestCase):
    def test_ac13_client_version_rows(self):
        rows = tl.load_table("ac13_client_version.json")
        self.assertGreaterEqual(len(rows), 28)
        for row in rows:
            with self.subTest(id=row["id"]):
                self.assertEqual(cv.parse(row["input"]), row["expect"])

    def test_non_text(self):
        for value in (None, b"2.1.317 (Claude Code)", 2, ["2.1.317"]):
            with self.subTest(value=value):
                self.assertIsNone(cv.parse(value))


class Resolve(unittest.TestCase):
    def resolve(self, reader):
        return cv.resolve(Deps(client_version=reader, env={}))

    def test_injected_outputs(self):
        def boom():
            raise RuntimeError("x")

        cases = [
            (lambda: "2.1.317 (Claude Code)\n", "2.1.317", cv.STATUS_OK),
            (lambda: "Claude Code 2.1.400\r\n", "2.1.400", cv.STATUS_OK),
            (lambda: None, None, cv.STATUS_NOT_FOUND),
            (lambda: "", None, cv.STATUS_EMPTY),
            (lambda: "   \n", None, cv.STATUS_EMPTY),
            (lambda: b"2.1.317", None, cv.STATUS_EMPTY),
            (lambda: "Python 3.14.0", None, cv.STATUS_UNPARSED),
            (boom, None, cv.STATUS_READER_ERROR),
        ]
        for reader, version, status in cases:
            with self.subTest(status=status, version=version):
                got = self.resolve(reader)
                self.assertEqual((got["version"], got["status"], got["source"]), (version, status, cv.SOURCE_INJECTED))
                self.assertEqual(got["display"], version or cv.UNKNOWN_LABEL)

    def test_not_found_on_empty_path(self):
        got = cv.resolve(Deps(env={"PATH": ""}))
        self.assertEqual((got["version"], got["display"], got["status"], got["source"]), (None, "版不明", cv.STATUS_NOT_FOUND, cv.SOURCE_PATH))

    def test_no_deps(self):
        # deps が無くても例外にならない（PATH は envpolicy から読む。本物を起動しないよう reader を注入した形と同じ結果の型）
        got = cv.resolve(Deps(client_version=lambda: None))
        self.assertEqual(got["display"], cv.UNKNOWN_LABEL)


class FindClaude(unittest.TestCase):
    def setUp(self):
        self.sb = tl.Sandbox(prefix="bb-t107-cv-")
        self.addCleanup(self.sb.close)

    def make(self, folder, name=CLAUDE_NAME, content=b"#!/bin/sh\necho '2.1.317 (Claude Code)'\n"):
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, name)
        tl.write(path, content)
        os.chmod(path, 0o755)
        return path

    def test_path_order_and_skips(self):
        first = self.sb.path("bin1")
        second = self.sb.path("bin2")
        os.makedirs(first)
        expected = self.make(second)
        os.makedirs(os.path.join(first, CLAUDE_NAME))  # 同名のフォルダは実行ファイルではない
        value = os.pathsep.join(["", "relative" + os.sep + "bin", '"' + first + '"', second])
        exe, status = cv.find_claude(value)
        self.assertEqual(status, cv.STATUS_OK)
        self.assertTrue(safe_io.same_path(exe, expected))

    def test_relative_entries_are_not_used(self):
        self.make(self.sb.path("rel", "bin"))
        old = os.getcwd()
        os.chdir(self.sb.path("rel"))
        try:
            self.assertEqual(cv.find_claude("bin" + os.pathsep + "." + os.pathsep + "bin" + os.sep), (None, cv.STATUS_NOT_FOUND))
        finally:
            os.chdir(old)

    def test_first_candidate_inside_target_is_not_run(self):
        target = safe_io.realpath(self.sb.target)
        inside = os.path.join(target, "node_modules", ".bin")
        self.make(inside)
        self.make(self.sb.path("bin"))
        value = os.pathsep.join([inside, self.sb.path("bin")])
        self.assertEqual(cv.find_claude(value, avoid=[target]), (None, cv.STATUS_UNSAFE_PATH))
        exe, status = cv.find_claude(value, avoid=[self.sb.path("elsewhere")])
        self.assertEqual(status, cv.STATUS_OK)

    def test_windows_needs_exe(self):
        folder = self.sb.path("winbin")
        self.make(folder, name="claude")
        self.make(folder, name="claude.cmd")
        self.assertEqual(cv.find_claude(folder, windows=True), (None, cv.STATUS_NOT_FOUND))

    def test_fake_claude_is_unknown_or_parsed(self):
        # 偽の claude を PATH に置く。Windows は PE でないファイル（起動できない → 版不明）、POSIX は版を出すスクリプト
        folder = self.sb.path("fake")
        self.make(folder)
        env = {"PATH": folder}
        out, status, path = cv.read_version_output(env)
        got = cv.resolve(Deps(env=env))
        if os.name == "nt":
            self.assertEqual((out, status), (None, cv.STATUS_EXEC_ERROR))
            self.assertEqual((got["display"], got["status"]), (cv.UNKNOWN_LABEL, cv.STATUS_EXEC_ERROR))
        else:
            self.assertEqual(status, cv.STATUS_OK)
            self.assertEqual((got["version"], got["status"]), ("2.1.317", cv.STATUS_OK))
        self.assertTrue(safe_io.same_path(path, os.path.join(folder, CLAUDE_NAME)))
        self.assertEqual(sorted(os.listdir(folder)), [CLAUDE_NAME])


class Spawn(unittest.TestCase):
    def setUp(self):
        self.sb = tl.Sandbox(prefix="bb-t107-sp-")
        self.addCleanup(self.sb.close)
        self.env = envpolicy.child_env(environ={"PATH": os.path.dirname(sys.executable)})

    def test_output(self):
        out, status = cv._spawn(child("print('2.1.317 (Claude Code)')"), self.env, self.sb.root)
        self.assertEqual(status, cv.STATUS_OK)
        self.assertEqual(cv.parse(out), "2.1.317")

    def test_exit_code(self):
        self.assertEqual(cv._spawn(child("print('2.1.317'); sys.exit(3)"), self.env, self.sb.root), (None, cv.STATUS_EXIT_CODE))

    def test_timeout_stops(self):
        started = time.monotonic()
        out, status = cv._spawn(child("import time; time.sleep(30)"), self.env, self.sb.root, timeout_s=0.5)
        self.assertEqual((out, status), (None, cv.STATUS_TIMEOUT))
        self.assertLess(time.monotonic() - started, 10)

    def test_output_limit(self):
        self.assertEqual(cv._spawn(child("print('x' * 200000)"), self.env, self.sb.root, out_limit=1024), (None, cv.STATUS_OUTPUT_LIMIT))

    def test_exec_error(self):
        self.assertEqual(cv._spawn([self.sb.path("missing.exe"), "--version"], self.env, self.sb.root), (None, cv.STATUS_EXEC_ERROR))

    def test_child_env_is_minimal(self):
        environ = {"PATH": os.path.dirname(sys.executable), "HOME": self.sb.home, "SSL_CERT_FILE": "canary", "CLAUDE_CODE_SESSION_ATTENDED": "1"}
        env = envpolicy.child_env(environ=environ)
        code = "import os; print(','.join(sorted(k for k in os.environ if k.upper() in ('SSL_CERT_FILE', 'CLAUDE_CODE_SESSION_ATTENDED'))))"
        out, status = cv._spawn(child(code), env, self.sb.root)
        self.assertEqual((out.strip(), status), ("", cv.STATUS_OK))

    def test_no_stray_folder_in_cwd(self):
        # Windows の部品が %SystemDrive% などを展開できずに作るフォルダが、子プロセスの作業フォルダに残らない
        cv._spawn(child("print('2.1.317')"), self.env, self.sb.root)
        self.assertFalse(any(name.startswith("%") for name in os.listdir(self.sb.root)))
