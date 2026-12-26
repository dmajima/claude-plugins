# L2: Codex のセッションの開始の通し（この版の Codex では、診断・再確認・参照資料の点検が開始の時に止まる）
# - Codex のセッションの流れを、フックと入口のスキルの命令で模す: SessionStart のフック → PreToolUse のフック（B01〔C1〕の Bash の呼び出し）
#   → 入口のスキルの起動の部品（bb-start.sh）で B01（C1）を実行 → PostToolUse のフック → SessionEnd のフック
# - フックは Codex のフックの設定（adapters/codex.json）の command を bash -c で起こす（Codex は ${PLUGIN_ROOT} を実行の前に文字として置き換えて
#   シェルで起こす。ここでは環境の値で展開させる。PATH の先頭は試験の bash のフォルダ）。どのフックも 0・出力なしで終わる
# - B01（C1）は Codex のモデルのシェルの環境（CODEX_THREAD_ID・CODEX_TOOL_CALL_ID・CODEX_CI。Claude Code の入口の値は無い）で、
#   SURFACE_UNSUPPORTED（細目 host_codex）の封筒（終了コード 10・next は空・display は 3 要素）を返し、作業フォルダもホームの下のものも作らない
# - 一時のホームが空の形と、Claude Code の制御面の記録（封印・診断区間の印・pending・/clear の持ち越し・終わったセッションの封印）がある形の
#   どちらでも、ホーム・作業ディレクトリ・PLUGIN_DATA の中身は 1 バイトも変わらない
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

import hook_testlib  # noqa: E402
import l2lib  # noqa: E402
from core import envpolicy, names, output, reasons, safe_io  # noqa: E402

START_REL = ("references", "scripts", "start", "bb-start.sh")
# (入口のスキル, B01 の --mode)。maintain-references の C1 は --mode refresh
FLOWS = (("orchestrator-audit", "audit"), ("orchestrator-audit", "retest"), ("maintain-references", "refresh"))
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
        self.data_dir = os.path.join(self.tmp, "plugin-data")
        os.makedirs(self.home)
        os.makedirs(self.ws)

    def base_env(self):
        env = envpolicy.child_env()
        env["HOME"] = safe_io.to_slash(self.home)
        env["USERPROFILE"] = self.home
        for name in ("CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_REMOTE", "CLAUDE_PROJECT_DIR", "CLAUDE_CODE_SESSION_ATTENDED"):
            env.pop(name, None)
        env["TMP"] = env["TEMP"] = tempfile.gettempdir()
        env["PATH"] = os.path.dirname(os.path.abspath(l2lib.BASH)) + os.pathsep + env.get("PATH", "")
        return env

    def hook_env(self):
        # Codex はプラグインのフックに PLUGIN_ROOT・PLUGIN_DATA と、互換の CLAUDE_PLUGIN_ROOT・CLAUDE_PLUGIN_DATA を渡す
        env = self.base_env()
        env["PLUGIN_ROOT"] = env["CLAUDE_PLUGIN_ROOT"] = safe_io.to_slash(l2lib.PLUGIN_ROOT)
        env["PLUGIN_DATA"] = env["CLAUDE_PLUGIN_DATA"] = safe_io.to_slash(self.data_dir)
        return env

    def shell_env(self, call):
        # Codex のモデルのシェルの環境（Claude Code の入口の値は無い）
        env = self.base_env()
        env.update({"CODEX_THREAD_ID": THREAD, "CODEX_TOOL_CALL_ID": call, "CODEX_CI": "1"})
        return env

    def hook(self, event, data):
        """Codex のフックの設定の event の command を bash -c で起こす。(終了コード, 標準出力, 標準エラー)"""
        done = subprocess.run([l2lib.BASH, "-c", hook_testlib.command(event, host="codex")], input=json.dumps(data).encode("utf-8"),
                              env=self.hook_env(), cwd=self.ws, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        return done.returncode, done.stdout.decode("utf-8", "replace"), done.stderr.decode("utf-8", "replace")

    def flow(self, skill, mode, index):
        """1 回の Codex のセッションの流れ。(B01 の終了コード, 封筒〔1 行でなければ None〕, フックの結果の並び)"""
        script = safe_io.to_slash(os.path.join(l2lib.PLUGIN_ROOT, "skills", skill, *START_REL))
        call = "exec-%s-%04d" % (THREAD[:8], index)
        common = {"session_id": THREAD, "transcript_path": None, "cwd": safe_io.to_slash(self.ws), "model": "m"}
        tool = dict(common, turn_id="t1", permission_mode="default", tool_name="Bash", tool_use_id=call,
                    tool_input={"command": 'bash "%s" session start --mode %s' % (script, mode)})
        hooks = [self.hook("SessionStart", dict(common, hook_event_name="SessionStart", source="startup")),
                 self.hook("PreToolUse", dict(tool, hook_event_name="PreToolUse"))]
        done = subprocess.run([l2lib.BASH, script, "session", "start", "--mode", mode], env=self.shell_env(call), cwd=self.ws,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", errors="replace",
                              timeout=120)
        lines = [line for line in done.stdout.splitlines() if line.strip()]
        envelope = json.loads(lines[0]) if len(lines) == 1 else None
        hooks.append(self.hook("PostToolUse", dict(tool, hook_event_name="PostToolUse", tool_response=done.stdout)))
        hooks.append(self.hook("SessionEnd", dict(common, hook_event_name="SessionEnd", reason="other")))
        return done.returncode, envelope, hooks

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

    def check_flows(self):
        expected = expected_envelope()
        self.assertEqual(expected["stop"]["detail"], "host_codex")
        before_home, before_ws = tree(self.home), tree(self.ws)
        for index, (skill, mode) in enumerate(FLOWS):
            with self.subTest(skill=skill, mode=mode):
                code, envelope, hooks = self.flow(skill, mode, index)
                self.assertEqual((code, envelope), (10, expected))
                self.assertEqual((envelope["run_id"], envelope["next"], len(envelope["display"])), (None, [], 3))
                self.assertEqual(hooks, [(0, "", "")] * 4)
                self.assertEqual(tree(self.home), before_home)
                self.assertEqual(tree(self.ws), before_ws)
        self.assertFalse(os.path.lexists(self.data_dir))
        self.assertFalse(os.path.lexists(os.path.join(self.ws, ".claude")))

    def test_empty_home(self):
        self.check_flows()
        self.assertEqual(os.listdir(self.home), [])

    def test_with_claude_records(self):
        self.write_claude_records()
        self.check_flows()


if __name__ == "__main__":
    unittest.main()
