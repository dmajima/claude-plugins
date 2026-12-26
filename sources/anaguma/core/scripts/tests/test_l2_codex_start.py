# L2: Codex のモデルのシェルからの開始の止め（このプラグインを使えるのは Claude Code だけ。間違った場所で動かないための予備の止め）
# - 入口のスキルの起動の部品（bb-start.sh）で B01（参照資料の点検は C1）を、Codex のモデルのシェルの環境（CODEX_THREAD_ID・CODEX_TOOL_CALL_ID・
#   CODEX_CI。Claude Code の入口の値は無い）で起こすと、SURFACE_UNSUPPORTED（細目 host_codex）の封筒（終了コード 10・next は空・display は
#   3 要素）を返し、作業フォルダもホームの下のものも作らない
# - 一時のホームが空の形と、Claude Code の制御面の記録（封印・診断区間の印・pending・/clear の持ち越し・終わったセッションの封印）がある形の
#   どちらでも、ホームと作業ディレクトリの中身は 1 バイトも変わらない
# 利用者のホームと設定に触れない。ネットワークは使わない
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
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import l2lib  # noqa: E402
from core import envpolicy, names, output, reasons, safe_io  # noqa: E402

START_REL = ("scripts", "start", "bb-start.sh")
# (入口のスキル, B01 の --mode)。maintain-references の C1 は --mode refresh
STARTS = (("orchestrator-audit", "audit"), ("orchestrator-audit", "retest"), ("maintain-references", "refresh"))
# Codex のスレッドの ID の形（UUID。値は合成）と、Claude Code のセッションの ID（記録の持ち主。値は合成）
THREAD = "019b4c2e-7a10-7d3e-9b2a-5c8d1e0f3a6b"
CLAUDE_SID = "5b82308b-4773-4dea-9424-e47e5e450d22"
RUN = "r20261123T010203Z-1a2b3c4d"


def expected_envelope():
    stop = reasons.book().stop("SURFACE_UNSUPPORTED", detail="host_codex")
    return output.envelope("session start", None, 10, stop=stop, reasons=["SURFACE_UNSUPPORTED"], display=reasons.display_lines(stop))


def tree(root):
    """root の下のすべて（相対の綴り → 中身のバイト列。フォルダは None）"""
    found = {}
    for folder, dirs, files in os.walk(root):
        for name in dirs:
            found[os.path.relpath(os.path.join(folder, name), root)] = None
        for name in files:
            path = os.path.join(folder, name)
            with open(path, "rb") as handle:
                found[os.path.relpath(path, root)] = handle.read()
    return found


@unittest.skipIf(l2lib.BASH is None, l2lib.env_skip_reason("bash が無い"))
class CodexStart(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-l2-codex-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = os.path.join(self.tmp, "home")
        self.ws = os.path.join(self.tmp, "ws")
        os.makedirs(self.home)
        os.makedirs(self.ws)

    def shell_env(self, call):
        # Codex のモデルのシェルの環境（Claude Code の入口の値は無い）
        env = envpolicy.child_env()
        env["HOME"] = safe_io.to_slash(self.home)
        env["USERPROFILE"] = self.home
        for name in ("CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_REMOTE", "CLAUDE_PROJECT_DIR", "CLAUDE_CODE_SESSION_ATTENDED"):
            env.pop(name, None)
        env["TMP"] = env["TEMP"] = tempfile.gettempdir()
        env["PATH"] = os.path.dirname(os.path.abspath(l2lib.BASH)) + os.pathsep + env.get("PATH", "")
        env.update({"CODEX_THREAD_ID": THREAD, "CODEX_TOOL_CALL_ID": call, "CODEX_CI": "1"})
        return env

    def start(self, skill, mode, index):
        """入口のスキルの起動の部品で B01（C1）を起こす。(終了コード, 封筒〔1 行でなければ None〕)"""
        script = safe_io.to_slash(os.path.join(l2lib.PLUGIN_ROOT, "skills", skill, *START_REL))
        done = subprocess.run([l2lib.BASH, script, "session", "start", "--mode", mode], env=self.shell_env("exec-%s-%04d" % (THREAD[:8], index)),
                              cwd=self.ws, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8",
                              errors="replace", timeout=120)
        lines = [line for line in done.stdout.splitlines() if line.strip()]
        return done.returncode, json.loads(lines[0]) if len(lines) == 1 else None

    def write_claude_records(self):
        base = os.path.join(self.home, *names.DATA_ROOT_RELATIVE)
        seal = '{"created_at":"2026-12-01T00:00:00.000Z","run_id":"%s","schema":"bb.seal/1","session_id":"%s"}\n'
        records = {
            "control/%s/seal.json" % CLAUDE_SID: seal % (RUN, CLAUDE_SID),
            "control/%s/window.json" % CLAUDE_SID: '{"run_id":"%s","schema":"bb.window/1"}\n' % RUN,
            "pending/p1.json": '{"run_id":"%s","schema":"bb.pending/1"}\n' % RUN,
            "clear-handoff/ended/%s.json" % CLAUDE_SID: '{"run_id":"%s","schema":"bb.clear-ended/1","session_id":"%s"}\n' % (RUN, CLAUDE_SID),
            "sealed-ended/%s.json" % CLAUDE_SID: seal % (RUN, CLAUDE_SID),
            "work/%s/state.json" % RUN: '{"run_id":"%s","schema":"bb.state/1","target_realpath":null}\n' % RUN,
        }
        for rel, text in records.items():
            path = os.path.join(base, *rel.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)

    def check_starts(self):
        expected = expected_envelope()
        self.assertEqual(expected["stop"]["detail"], "host_codex")
        before_home, before_ws = tree(self.home), tree(self.ws)
        for index, (skill, mode) in enumerate(STARTS):
            with self.subTest(skill=skill, mode=mode):
                code, envelope = self.start(skill, mode, index)
                self.assertEqual((code, envelope), (10, expected))
                self.assertEqual((envelope["run_id"], envelope["next"], len(envelope["display"])), (None, [], 3))
                self.assertEqual(tree(self.home), before_home)
                self.assertEqual(tree(self.ws), before_ws)
        self.assertFalse(os.path.lexists(os.path.join(self.ws, ".claude")))

    def test_empty_home(self):
        self.check_starts()
        self.assertEqual(os.listdir(self.home), [])

    def test_with_claude_records(self):
        self.write_claude_records()
        self.check_starts()


if __name__ == "__main__":
    unittest.main()
