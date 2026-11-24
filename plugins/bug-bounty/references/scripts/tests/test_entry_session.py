# B01（session start）・B03（canary check）・B31（session end）の python の段の試験（3.2・3.4・4.1・5.8・5.9・5.12・SC-7）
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

from core import BBError, fixedtext, jsonio, paths, reasons, registry, safe_io, schema, window  # noqa: E402
from core.deps import Deps  # noqa: E402
from entry import dispatch  # noqa: E402

RUN = "r20261123T010203Z-1a2b3c4d"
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
        return ("%0" + str(nbytes * 2) + "x") % (0xABC000 + self.count)


class SessionBase(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-sess-"))
        self.home = os.path.join(self.tmp, "home", ".claude", ".local", "plugins", "bug-bounty")
        self.clock = Clock()
        self.deps = Deps(now=self.clock.now, token_hex=Tokens(), local_tz=timezone.utc, home_base=self.home, env={})
        self.roots = paths.roots(self.deps)
        self.venv = os.path.join(paths.work_dir(self.deps, RUN), ".venv")
        os.makedirs(os.path.join(self.venv, "Scripts"))
        with open(os.path.join(self.venv, "pyvenv.cfg"), "w", encoding="utf-8") as handle:
            handle.write("home = C:/base\nversion = 3.9.0\n")
        self.python = os.path.join(self.venv, "Scripts", "python.exe")
        with open(self.python, "wb") as handle:
            handle.write(b"")
        self.interp = dispatch.Interp(self.python, self.venv, sys.base_prefix, None, "3.9.0", CLI)
        patches = [mock.patch.dict(fixedtext._CACHE, {"table": TEXTS}), mock.patch.dict(reasons._CACHE, {"book": BOOK})]
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def start(self, mode="audit"):
        return dispatch.session_start(self.deps, mode, RUN, self.interp)

    def write_canary(self, nonce, sid="s1", **overrides):
        record = {
            "schema": "bb.canary/1",
            "run_id": RUN,
            "nonce_sha256": jsonio.sha256_hex(nonce),
            "session_id": sid,
            "permission_mode": "default",
            "agent_context": "main",
            "agent_id": None,
            "env_flags": "",
            "tool_use_id": "toolu_01",
            "observed_at": jsonio.iso_utc(self.clock.now()),
            "decision": "deny",
        }
        record.update(overrides)
        safe_io.ensure_dir(paths.session_dir(self.deps, sid), self.roots)
        safe_io.write_json(paths.canary_path(self.deps, sid), record, self.roots)


class SessionStart(SessionBase):
    def test_audit_first_time(self):
        env = self.start()
        self.assertEqual((env["exit"], env["ok"], env["cmd"], env["run_id"]), (0, True, "session start", RUN))
        data = env["data"]
        entry = data["entry"]
        self.assertTrue(entry.endswith("/entry/bb.sh"))
        for ch in ('"', "\\", "$", "`"):
            self.assertNotIn(ch, entry)
        self.assertTrue(safe_io.same_path(entry, os.path.join(_SCRIPTS, "entry", "bb.sh")))
        venv_json = safe_io.read_json(paths.venv_json_path(self.deps, RUN))
        self.assertEqual(schema.validate(venv_json, schema.VENV), [])
        self.assertEqual(venv_json["python"], safe_io.to_slash(self.python))
        with open(os.path.join(self.venv, "pyvenv.cfg"), "rb") as handle:
            self.assertEqual(venv_json["pyvenv_cfg_sha256"], jsonio.sha256_hex(handle.read()))
        state = window.load_state(self.deps, RUN)
        self.assertEqual((state["mode"], state["steps"][0]["cmd"], state["hook"]), ("audit", "session start", None))
        for folder in (paths.inbox_dir, paths.workspace_dir, paths.packets_dir, paths.tmp_dir):
            self.assertTrue(safe_io.is_dir_nofollow(folder(self.deps, RUN)))
        nonce = data["canary"]["nonce"]
        self.assertEqual(window.read_pending(self.deps, nonce)[1], window.STATUS_OK)
        commands = [step["command"] for step in env["next"]]
        self.assertEqual(
            commands,
            ['bash "%s" canary fire --run %s --nonce %s' % (entry, RUN, nonce), 'bash "%s" canary check --run %s --nonce %s' % (entry, RUN, nonce)],
        )
        for command, form_id in zip(commands, ("B02", "B03")):
            rest = command.split('" ', 1)[1]
            self.assertTrue(dispatch.match_form(rest.split(" "), dict(dispatch.REST_FORMS)[form_id]) is not None)
        self.assertEqual(env["display"], ["最初の 1 行目", "最初の 2 行目"])

    def test_no_intro_after_first_target(self):
        target = os.path.join(self.tmp, "target")
        os.makedirs(target)
        key = paths.target_key(target)
        registry.ensure_target(self.deps, key, target, "self", None, paths.home_base(self.deps), "home", paths.target_dir(paths.home_base(self.deps), target, key))
        self.assertEqual(self.start()["display"], [])

    def test_refresh_and_selftest(self):
        env = self.start("refresh")
        self.assertIsNone(env["data"]["canary"])
        self.assertEqual([step["command"].split('" ', 1)[1] for step in env["next"]], ["refresh scan --run " + RUN])
        self.assertEqual(env["display"], [])
        self.assertEqual(safe_io.listdir(paths.pending_dir(self.deps)), [])

    def test_stop_file_blocks_start(self):
        safe_io.ensure_dir(paths.control_dir(self.deps), self.roots)
        safe_io.write_bytes(paths.global_stop_path(self.deps), b"", self.roots)
        with self.assertRaises(BBError) as caught:
            self.start("audit")
        self.assertEqual(caught.exception.exit_code, 13)
        self.assertEqual(self.start("selftest")["exit"], 0)

    def test_home_mismatch_is_13(self):
        self.interp.prefix = os.path.join(self.tmp, "other", ".venv")
        with self.assertRaises(BBError) as caught:
            self.start()
        self.assertEqual(caught.exception.exit_code, 13)
        self.assertFalse(os.path.exists(paths.venv_json_path(self.deps, RUN)))

    def test_missing_work_is_13(self):
        shutil.rmtree(paths.work_dir(self.deps, RUN))
        with self.assertRaises(BBError) as caught:
            self.start()
        self.assertEqual(caught.exception.exit_code, 13)

    def test_sweep_and_leftover(self):
        other = "r20261122T000000Z-00000000"
        os.makedirs(paths.work_dir(self.deps, other))
        stale_nonce = window.issue_pending(self.deps, other, "C:/p/entry/bb.sh")
        self.clock.t += window.PENDING_TTL_S + 1
        env = self.start()
        self.assertEqual(env["data"]["swept"], {"windows": 0, "pendings": 1})
        self.assertEqual(env["data"]["leftover_work"], 1)
        self.assertEqual(window.read_pending(self.deps, stale_nonce)[1], window.STATUS_MISSING)
        self.assertTrue(any("残った作業フォルダが 1 件" in line for line in env["display"]))


class CanaryCheck(SessionBase):
    def setUp(self):
        SessionBase.setUp(self)
        self.env = self.start()
        self.nonce = self.env["data"]["canary"]["nonce"]
        self.clock.t += 1

    def test_no_record_is_not_confirmed(self):
        env = dispatch.canary_check(self.deps, RUN, self.nonce)
        self.assertEqual(env["exit"], 0)
        self.assertEqual(env["reasons"], ["HOOK_NOT_CONFIRMED"])
        self.assertEqual((env["data"]["hook"], env["data"]["detail"]), ("not_confirmed", "no_record"))
        state = window.load_state(self.deps, RUN)
        self.assertEqual((state["hook"]["status"], state["hook"]["detail"], state["session_id"]), ("not_confirmed", "no_record", None))
        self.assertEqual(window.read_pending(self.deps, self.nonce)[1], window.STATUS_MISSING)
        self.assertEqual(window.list_sessions(self.deps), [])

    def test_executed_canary(self):
        self.write_canary(self.nonce)
        safe_io.write_bytes(paths.canary_ran_path(self.deps, RUN), b"", self.roots)
        env = dispatch.canary_check(self.deps, RUN, self.nonce)
        self.assertEqual(env["data"]["detail"], "executed")
        self.assertFalse(os.path.exists(paths.window_path(self.deps, "s1")))

    def test_confirmed_opens_window(self):
        self.write_canary(self.nonce, sid="sess-1", permission_mode="acceptEdits")
        env = dispatch.canary_check(self.deps, RUN, self.nonce)
        self.assertEqual(env["reasons"], [])
        self.assertEqual((env["data"]["hook"], env["data"]["session_id"], env["data"]["permission_mode"]), ("confirmed", "sess-1", "acceptEdits"))
        win, status = window.read_window(self.deps, "sess-1")
        self.assertEqual(status, window.STATUS_OK)
        venv_json = safe_io.read_json(paths.venv_json_path(self.deps, RUN))
        self.assertEqual((win["python"], win["pyvenv_cfg_sha256"]), (venv_json["python"], venv_json["pyvenv_cfg_sha256"]))
        self.assertEqual(win["entry"], self.env["data"]["entry"])
        self.assertEqual(win["work"]["inbox"], self.env["data"]["inbox"])
        self.assertTrue(win["capability"]["deny_effective"])
        state = window.load_state(self.deps, RUN)
        self.assertEqual((state["session_id"], state["hook"]["status"]), ("sess-1", "confirmed"))
        self.assertEqual(window.read_pending(self.deps, self.nonce)[1], window.STATUS_MISSING)

    def test_unsafe_venv_path_is_not_confirmed(self):
        self.write_canary(self.nonce)
        record = safe_io.read_json(paths.venv_json_path(self.deps, RUN))
        with mock.patch.object(dispatch, "_venv_record", return_value=dict(record, python='C:/a"b/python.exe')):
            env = dispatch.canary_check(self.deps, RUN, self.nonce)
        self.assertEqual((env["data"]["hook"], env["data"]["detail"]), ("not_confirmed", "unsafe_paths"))
        self.assertFalse(os.path.exists(paths.window_path(self.deps, "s1")))

    def test_main_prints_one_line(self):
        out = io.StringIO()
        code = dispatch.main(["canary", "check", "--run", RUN, "--nonce", self.nonce], deps=self.deps, out=out)
        lines = out.getvalue().splitlines()
        self.assertEqual((code, len(lines)), (0, 1))
        self.assertEqual(json.loads(lines[0])["reasons"], ["HOOK_NOT_CONFIRMED"])


class SessionEnd(SessionBase):
    def test_closes_and_shows_storage(self):
        env = self.start()
        nonce = env["data"]["canary"]["nonce"]
        self.clock.t += 1
        self.write_canary(nonce)
        dispatch.canary_check(self.deps, RUN, nonce)
        target = os.path.join(self.tmp, "customer-target")
        os.makedirs(target)
        key = paths.target_key(target)
        target_dir = paths.target_dir(paths.home_base(self.deps), target, key, customer_name="顧客")
        registry.ensure_target(self.deps, key, target, "customer", paths.customer_key("顧客"), paths.home_base(self.deps), "home", target_dir)
        window.update_state(self.deps, RUN, target_key=key, data_root=safe_io.to_slash(paths.home_base(self.deps)), data_root_kind="home")
        end = dispatch.session_end(self.deps, RUN)
        self.assertEqual((end["exit"], end["data"]["closed"]), (0, 1))
        # 窓を開いて封印を置いた実行は、最後に「新しいセッションで」の 1 行（LD-87）
        self.assertEqual(end["display"], ["保存先: " + safe_io.to_slash(target_dir), "提出前の確認", dispatch.SEALED_SESSION_MESSAGE])
        self.assertFalse(os.path.exists(paths.window_path(self.deps, "s1")))
        self.assertEqual(window.load_state(self.deps, RUN)["steps"][-1]["cmd"], "session end")

    def test_without_target(self):
        # 窓を開かなかった実行（canary の記録が無い）は封印が無いので、新しいセッションの行も出さない
        self.start()
        end = dispatch.session_end(self.deps, RUN)
        self.assertEqual((end["exit"], end["data"]["closed"], end["display"]), (0, 0, []))

    def test_sealed_line_only_while_sealed(self):
        # 窓を開いた実行でも、封印が手で外されていれば出さない（いまの状態を示す）。対象が無くても封印があれば出す
        env = self.start()
        nonce = env["data"]["canary"]["nonce"]
        self.clock.t += 1
        self.write_canary(nonce)
        self.assertEqual(dispatch.canary_check(self.deps, RUN, nonce)["data"]["hook"], "confirmed")
        self.assertTrue(window.is_sealed(self.deps, "s1"))
        state = window.load_state(self.deps, RUN)
        self.assertTrue(dispatch.sealed_by_run(self.deps, state))
        os.remove(paths.seal_path(self.deps, "s1"))
        self.assertFalse(dispatch.sealed_by_run(self.deps, state))
        window.create_seal(self.deps, "s1", RUN)
        end = dispatch.session_end(self.deps, RUN)
        self.assertEqual(end["display"], [dispatch.SEALED_SESSION_MESSAGE])
        # B31 の後も封印は残る（外すのは SessionEnd のフックと利用者の手動の操作）
        self.assertTrue(window.is_sealed(self.deps, "s1"))

    def test_sealed_by_run_rules(self):
        for state in (None, {}, {"hook": None}, {"hook": {"status": "not_confirmed"}, "session_id": "s1"}, {"hook": {"status": "confirmed"}, "session_id": None},
                      {"hook": {"status": "confirmed"}, "session_id": "a/b"}, {"hook": "confirmed", "session_id": "s1"}):
            with self.subTest(state=state):
                self.assertFalse(dispatch.sealed_by_run(self.deps, state))


if __name__ == "__main__":
    unittest.main()
