# フックと B01・B03・B31 の python の段がつながる試験（08-impl-contracts の 3.4・5.9。LD-43・SC-7・INV-31）
# B01（session start）の next の canary fire をフックの入力にして guard の canary の段が止めて記録し、
# B03（canary check）がその記録で窓を開き、窓の中の判定が印を使い、B31 で窓が閉じることを確かめる
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import io
import json
import os
import shutil
import tempfile
import unittest
from datetime import datetime, timezone
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import fixedtext, paths, reasons, safe_io, window  # noqa: E402
from core.deps import Deps  # noqa: E402
from entry import dispatch  # noqa: E402
from hooks import guard  # noqa: E402

RUN = "r20261123T010203Z-1a2b3c4d"
SID = "5b82308b-4773-4dea-9424-e47e5e450d22"
CLI = os.path.join(_SCRIPTS, "entry", "cli.py")
TEXTS = fixedtext.FixedTexts({"FT-SC1": "最初の 1 行目", "FT-SC2": "最初の 2 行目", "FT-L": "提出前の確認"})
BOOK = reasons.ReasonBook(
    [{"code": "HOOK_NOT_CONFIRMED", "group": "environment", "order": 13, "stage": "item", "since": "0.1.0", "what": "w", "impact": None, "next": "n", "details": None}]
)


class Clock(object):
    def __init__(self, epoch=1795400000):
        self.t = float(epoch)

    def now(self):
        return datetime.fromtimestamp(self.t, timezone.utc)


class Tokens(object):
    def __init__(self):
        self.count = 0

    def __call__(self, nbytes):
        self.count += 1
        return ("%0" + str(nbytes * 2) + "x") % (0xBEEF00 + self.count)


def hook_input(tool, tool_input, **extra):
    data = {"session_id": SID, "cwd": "D:/w", "permission_mode": "acceptEdits", "hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input, "tool_use_id": "toolu_9"}
    data.update(extra)
    return json.dumps(data, ensure_ascii=False).encode("utf-8")


class FlowBase(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-hookflow-"))
        self.home = os.path.join(self.tmp, "home", ".claude", ".local", "plugins", "bug-bounty")
        self.clock = Clock()
        self.deps = Deps(now=self.clock.now, token_hex=Tokens(), local_tz=timezone.utc, home_base=self.home, env={})
        venv = os.path.join(paths.work_dir(self.deps, RUN), ".venv")
        os.makedirs(os.path.join(venv, "Scripts"))
        with open(os.path.join(venv, "pyvenv.cfg"), "w", encoding="utf-8") as handle:
            handle.write("home = C:/base\nversion = 3.9.0\n")
        python = os.path.join(venv, "Scripts", "python.exe")
        with open(python, "wb") as handle:
            handle.write(b"")
        self.interp = dispatch.Interp(python, venv, sys.base_prefix, None, "3.9.0", CLI)
        for patcher in (mock.patch.dict(fixedtext._CACHE, {"table": TEXTS}), mock.patch.dict(reasons._CACHE, {"book": BOOK})):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.allow = guard.load_allowlist()
        self.root = paths.plugin_root()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def start(self):
        env = dispatch.session_start(self.deps, "audit", RUN, self.interp)
        self.entry = env["data"]["entry"]
        self.nonce = env["data"]["canary"]["nonce"]
        self.fire = env["next"][0]["command"]
        self.clock.t += 1
        return env

    def canary(self, env_flags="", **extra):
        raw = hook_input("Bash", {"command": self.fire, "description": "d", "timeout": 600000}, **extra)
        return guard.decide_canary(raw, SID, env_flags, self.deps, self.root, self.allow)

    def window_decide(self, tool, tool_input):
        return guard.decide_window(hook_input(tool, tool_input), SID, self.deps, self.root, self.allow)


class CanaryOpensWindow(FlowBase):
    def test_b01_hook_b03_window_b31(self):
        self.start()
        self.assertTrue(guard.entry_matches(self.entry, self.root, self.allow.entry_relative))
        decision = self.canary()
        self.assertEqual((decision.exit_code, decision.code, decision.lines), (2, "deny.canary", [guard.CANARY_MESSAGE]))
        self.clock.t += 1
        env = dispatch.canary_check(self.deps, RUN, self.nonce)
        self.assertEqual(env["reasons"], [])
        self.assertEqual((env["data"]["hook"], env["data"]["session_id"], env["data"]["permission_mode"], env["data"]["agent_context"]), ("confirmed", SID, "acceptEdits", "main"))
        win, status = window.read_window(self.deps, SID)
        self.assertEqual(status, window.STATUS_OK)
        self.assertEqual(win["entry"], self.entry)
        # 窓の中: 封筒の next の形は通り、ほかは止まる
        rest = "args validate --run %s --inbox args.txt" % RUN
        self.assertEqual(self.window_decide("Bash", {"command": 'bash "%s" %s' % (self.entry, rest), "timeout": 600000}).code, "allow.form.B04")
        self.assertEqual(self.window_decide("Write", {"file_path": os.path.join(win["work"]["inbox"], "args.txt"), "content": ""}).code, "allow.write")
        self.assertEqual(self.window_decide("Write", {"file_path": os.path.join(win["work"]["workspace"], "note.md"), "content": ""}).code, "allow.write")
        self.assertEqual(self.window_decide("Write", {"file_path": paths.state_json_path(self.deps, RUN), "content": ""}).code, "deny.write_area")
        self.assertEqual(self.window_decide("Edit", {"file_path": "x"}).code, "deny.edit_family")
        self.assertEqual(self.window_decide("Bash", {"command": self.fire}).code, "deny.canary")
        self.assertEqual(self.window_decide("Agent", {"subagent_type": "bug-bounty:static-reviewer", "run_in_background": False}).code, "allow.agent")
        self.assertEqual(self.window_decide("Skill", {"skill": "bug-bounty:audit-static"}).code, "allow.skill")
        close = 'bash "%s" window close --run %s' % (self.entry, RUN)
        self.assertEqual(self.window_decide("Bash", {"command": close}).code, "allow.close")
        # B31 で窓が閉じると印が消える（hooks.json の段は印が無ければ guard.sh を起動しない。python の段だけで見ると
        # 「guard.sh が見たのに読み直せない」ので止める側。hook.jsonl は残る）
        dispatch.session_end(self.deps, RUN)
        self.assertEqual(window.read_window(self.deps, SID)[1], window.STATUS_MISSING)
        decision = self.window_decide("Edit", {"file_path": "x"})
        self.assertEqual((decision.exit_code, decision.code), (2, "deny.marker_missing"))
        self.assertTrue(os.path.exists(paths.hook_log_path(self.deps, SID)))
        self.assertFalse(os.path.exists(paths.canary_path(self.deps, SID)))

    def test_subagent_canary_records_context(self):
        self.start()
        self.assertEqual(self.canary(agent_id="a1", agent_type="bug-bounty:static-reviewer").exit_code, 2)
        env = dispatch.canary_check(self.deps, RUN, self.nonce)
        self.assertEqual(env["data"]["agent_context"], "subagent:bug-bounty:static-reviewer")
        self.assertEqual(env["data"]["hook"], "confirmed")


class WindowLost(FlowBase):
    """LD-56 の (1): 窓を開いた実行で窓が無くなったら、入口が B04〜B30 を終了コード 10（HOOK_NOT_CONFIRMED）で止め、B31 は通す"""

    def open(self):
        self.start()
        self.assertEqual(self.canary().exit_code, 2)
        self.assertEqual(dispatch.canary_check(self.deps, RUN, self.nonce)["data"]["hook"], "confirmed")

    def run_cmd(self, *argv):
        out = io.StringIO()
        code = dispatch.main(list(argv), deps=self.deps, out=out)
        text = out.getvalue()
        return code, json.loads(text) if text else None

    def test_closed_window_stops_b04_to_b30(self):
        self.open()
        window.close_for_run(self.deps, RUN)
        for argv in (["args", "validate", "--run", RUN, "--inbox", "args.txt"], ["preflight", "run", "--run", RUN], ["work", "next", "--run", RUN], ["probe", "prepare", "--run", RUN], ["tree", "verify", "--run", RUN]):
            with self.subTest(argv=argv):
                with mock.patch.object(dispatch, "module_main") as handler:
                    code, env = self.run_cmd(*argv)
                handler.assert_not_called()
                self.assertEqual((code, env["exit"], env["ok"]), (10, 10, False))
                self.assertEqual(env["stop"]["code"], "HOOK_NOT_CONFIRMED")
                self.assertEqual(env["display"][0], dispatch.WINDOW_LOST_MESSAGE)
                self.assertEqual(env["display"][1:], reasons.display_lines(env["stop"]))
                self.assertEqual([step["command"].split('" ', 1)[1] for step in env["next"]], ["session end --run " + RUN])
        code, env = self.run_cmd("session", "end", "--run", RUN)
        self.assertEqual(code, 0)

    def test_expired_window_stops(self):
        self.open()
        self.clock.t += window.WINDOW_IDLE_S + 1
        with mock.patch.object(dispatch, "module_main") as handler:
            code, env = self.run_cmd("preflight", "run", "--run", RUN)
        handler.assert_not_called()
        self.assertEqual(code, 10)

    def test_open_window_is_extended(self):
        self.open()
        before = window.read_window(self.deps, SID)[0]["expires_epoch"]
        self.clock.t += 100
        with mock.patch.object(dispatch, "module_main", return_value=lambda argv, deps: 0):
            self.assertEqual(dispatch.main(["preflight", "run", "--run", RUN], deps=self.deps, out=io.StringIO()), 0)
        self.assertEqual(window.read_window(self.deps, SID)[0]["expires_epoch"], before + 100)

    def test_run_without_window_is_not_stopped(self):
        # 窓を開かなかった実行（フック未確認）は従来どおり進む（静的・設定・依存は「フック未稼働」の表示つきで続ける）
        self.start()
        self.assertEqual(dispatch.canary_check(self.deps, RUN, self.nonce)["data"]["hook"], "not_confirmed")
        with mock.patch.object(dispatch, "module_main", return_value=lambda argv, deps: 0):
            self.assertEqual(dispatch.main(["preflight", "run", "--run", RUN], deps=self.deps, out=io.StringIO()), 0)

    def test_window_lost_rule(self):
        confirmed = {"hook": {"status": "confirmed"}}
        for form_id, extended, state, want in (
            ("B04", None, confirmed, True),
            ("B30", None, confirmed, True),
            ("B31", None, confirmed, False),
            ("B03", None, confirmed, False),
            ("B33", None, confirmed, False),
            ("B04", {"run_id": RUN}, confirmed, False),
            ("B04", None, {"hook": {"status": "not_confirmed"}}, False),
            ("B04", None, {"hook": None}, False),
        ):
            with self.subTest(form=form_id, state=state, extended=extended):
                self.assertEqual(dispatch.window_lost(state, extended, form_id), want)


class CanaryNotConfirmed(FlowBase):
    def test_env_flags_keep_window_closed(self):
        # LD-31 の (5): フックの環境に BASH_ENV・ENV があれば窓を開かない
        for flags in ("B", "E", "BE", "X"):
            with self.subTest(flags=flags):
                shutil.rmtree(paths.control_dir(self.deps), ignore_errors=True)
                self.start()
                self.assertEqual(self.canary(env_flags=flags).exit_code, 2)
                env = dispatch.canary_check(self.deps, RUN, self.nonce)
                self.assertEqual((env["data"]["hook"], env["data"]["detail"]), ("not_confirmed", "env_flags"))
                self.assertEqual(env["reasons"], ["HOOK_NOT_CONFIRMED"])
                self.assertEqual(window.read_window(self.deps, SID)[1], window.STATUS_MISSING)

    def test_permission_mode_missing(self):
        self.start()
        self.assertEqual(self.canary(permission_mode=None).exit_code, 2)
        env = dispatch.canary_check(self.deps, RUN, self.nonce)
        self.assertEqual(env["data"]["detail"], "no_permission_mode")

    def test_canary_not_stopped(self):
        # フックが動かなかったとき（記録が無い）は no_record で窓を開かない
        self.start()
        env = dispatch.canary_check(self.deps, RUN, self.nonce)
        self.assertEqual(env["data"]["detail"], "no_record")
        self.assertEqual(window.list_sessions(self.deps), [])
        self.assertEqual(window.read_window(self.deps, SID)[1], window.STATUS_MISSING)

    def test_dot_session_id_is_not_a_window_key(self):
        self.assertFalse(guard.usable_session_id(".hidden"))
        self.assertFalse(guard.usable_session_id(".."))
        self.assertTrue(guard.usable_session_id(SID))
        self.assertIsNone(guard.parse_args(["--phase", "canary", "--sid", ".hidden", "--env-flags", ""]))


if __name__ == "__main__":
    unittest.main()
