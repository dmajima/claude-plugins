# B01（session start）・B03（canary check）・B31（session end）の python の段の試験（3.2・3.4・4.1・5.8・5.9・5.12・SC-7）
# LD-129 の (2): B03 はフックの環境の入口の値（canary.json の hook_entrypoint）が面の表の cli と desktop-code の entrypoints に
# あるときだけ面を決める。ここの canary の記録は今の版のフックの形（tool_name・hook_entrypoint つき）で書き、入口の値が無い・
# 一覧に無い記録（古い形を含む）は EntrypointGate で確かめる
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
# write_canary の欄を除く印（古い形の記録を作る）
DROP = object()
TEXTS = fixedtext.FixedTexts({"FT-SC1": "最初の 1 行目", "FT-SC2": "最初の 2 行目", "FT-L": "提出前の確認"})
BOOK = reasons.ReasonBook(
    [{"code": "HOOK_NOT_CONFIRMED", "group": "environment", "order": 13, "stage": "item", "since": "0.1.0", "what": "w", "impact": None, "next": "n", "details": None},
     {"code": "SURFACE_UNSUPPORTED", "group": None, "order": None, "stage": "run", "since": "0.1.0", "what": "sw", "impact": "si", "next": "sn",
      "details": [{"id": "remote", "label": "r"}, {"id": "entrypoint", "label": "e"}, {"id": "split", "label": "s"}]}]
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
            # 今の版のフックが書く欄（LD-129 の (2): 入口の値の無い記録は止まるので、CLI の対話のセッションの値を入れる）
            "tool_name": "Bash",
            "hook_entrypoint": "cli",
            "hook_attended": "1",
            "hook_os": "windows",
            "topology": "same",
        }
        record.update(overrides)
        for key in [key for key, value in overrides.items() if value is DROP]:
            record.pop(key)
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


class EntrypointGate(SessionBase):
    """LD-129 の (2): B03 は、フックの環境の入口の値が面の表の cli と desktop-code の entrypoints（実物では cli・sdk-cli・
    claude-desktop）にあるときだけ窓を開く。無い・一覧に無い値は、窓の無いまま診断を進めず、SURFACE_UNSUPPORTED（細目 entrypoint・
    終了コード 10・session end へ）で止め、その実行の B04〜B30 も止める（今までは cli として窓を開いていた）"""

    def setUp(self):
        SessionBase.setUp(self)
        self.calls = []
        with open(os.path.join(self.venv, "pyvenv.cfg"), "rb") as handle:
            self.cfg = handle.read()

    def fresh(self):
        """subTest ごとに、作業フォルダ・制御面・pending を作り直して B01 からやり直す（venv の偽物は setUp と同じ中身）"""
        for path in (paths.work_dir(self.deps, RUN), paths.control_dir(self.deps), paths.pending_dir(self.deps)):
            if os.path.isdir(path):
                shutil.rmtree(path)
        os.makedirs(os.path.join(self.venv, "Scripts"))
        with open(os.path.join(self.venv, "pyvenv.cfg"), "wb") as handle:
            handle.write(self.cfg)
        with open(self.python, "wb") as handle:
            handle.write(b"")
        nonce = self.start()["data"]["canary"]["nonce"]
        self.clock.t += 1
        return nonce

    def handler(self, argv, deps):
        self.calls.append(list(argv))
        return 0

    def test_listed_values_open_the_window(self):
        for value, name, provisional in (("cli", "cli", False), ("sdk-cli", "cli", False), ("claude-desktop", "desktop-code", True)):
            with self.subTest(value=value):
                nonce = self.fresh()
                self.write_canary(nonce, hook_entrypoint=value)
                env = dispatch.canary_check(self.deps, RUN, nonce)
                self.assertEqual((env["exit"], env["data"]["hook"], env["reasons"]), (0, "confirmed", []))
                surface_record = window.load_state(self.deps, RUN)["surface"]
                self.assertEqual((surface_record["name"], surface_record["provisional"], surface_record["entrypoint"]), (name, provisional, value))
                window.close_for_run(self.deps, RUN)

    def test_other_values_stop_the_run(self):
        rows = (
            ("missing", {"hook_entrypoint": None}, dispatch.UNSUPPORTED_ENTRY_NONE),
            ("legacy_record", {"tool_name": DROP, "hook_entrypoint": DROP, "hook_attended": DROP, "hook_os": DROP, "topology": DROP}, dispatch.UNSUPPORTED_ENTRY_NONE),
            ("unknown", {"hook_entrypoint": "claude-vscode"}, dispatch.UNSUPPORTED_ENTRY_SHOWN % "claude-vscode"),
            ("case", {"hook_entrypoint": "CLI"}, dispatch.UNSUPPORTED_ENTRY_SHOWN % "CLI"),
            ("powershell", {"tool_name": "PowerShell", "hook_entrypoint": "sdk-ts"}, dispatch.UNSUPPORTED_ENTRY_SHOWN % "sdk-ts"),
        )
        for row_id, overrides, shown in rows:
            with self.subTest(row=row_id):
                nonce = self.fresh()
                self.write_canary(nonce, sid="sess-1", **overrides)
                env = dispatch.canary_check(self.deps, RUN, nonce)
                self.assertEqual((env["exit"], env["stop"]["code"], env["stop"]["detail"], env["reasons"]), (10, "SURFACE_UNSUPPORTED", "entrypoint", ["SURFACE_UNSUPPORTED"]))
                self.assertEqual(env["stop"]["impact"], dispatch.UNSUPPORTED_IMPACT)
                self.assertEqual(env["display"][0], dispatch.UNSUPPORTED_MESSAGES["entrypoint"] % shown)
                self.assertEqual(env["display"][1:], reasons.display_lines(env["stop"]))
                self.assertEqual(env["next"][0]["command"].split('" ', 1)[1], "session end --run " + RUN)
                self.assertEqual((env["data"]["hook"], env["data"]["detail"], env["data"]["session_id"]), ("not_confirmed", "surface_unsupported", None))
                # 窓・封印を作らない。pending は消す
                self.assertEqual(window.read_window(self.deps, "sess-1")[1], window.STATUS_MISSING)
                self.assertFalse(window.is_sealed(self.deps, "sess-1"))
                self.assertEqual(window.read_pending(self.deps, nonce)[1], window.STATUS_MISSING)
                state = window.load_state(self.deps, RUN)
                self.assertEqual((state["hook"]["status"], state["hook"]["detail"], state["session_id"]), ("not_confirmed", "surface_unsupported", None))
                self.assertEqual((state["surface"]["name"], state["surface"]["reason"]), ("unknown", "entrypoint"))
                self.assertEqual(schema.validate(state, schema.STATE), [])

    def test_later_steps_are_stopped(self):
        nonce = self.fresh()
        self.write_canary(nonce, hook_entrypoint="claude-vscode")
        self.assertEqual(dispatch.canary_check(self.deps, RUN, nonce)["exit"], 10)
        with mock.patch.object(dispatch, "module_main", return_value=self.handler):
            for argv in (["args", "validate", "--run", RUN, "--inbox", "a.json"], ["preflight", "run", "--run", RUN], ["scope", "show", "--run", RUN],
                         ["probe", "run", "--run", RUN, "--plan-hash", "a" * 64, "--nonce", "b" * 32], ["tree", "verify", "--run", RUN]):
                with self.subTest(argv=argv):
                    out = io.StringIO()
                    code = dispatch.main(argv, deps=self.deps, out=out)
                    env = json.loads(out.getvalue())
                    self.assertEqual((code, env["stop"]["code"], env["stop"]["detail"], env["data"]), (10, "SURFACE_UNSUPPORTED", "entrypoint", {"surface": "unsupported"}))
                    self.assertEqual(env["display"][0], dispatch.UNSUPPORTED_RUN_MESSAGE)
                    self.assertEqual(env["next"][0]["command"].split('" ', 1)[1], "session end --run " + RUN)
            self.assertEqual(self.calls, [])
            # B31 は止めない（この実行は session end で終える）
            out = io.StringIO()
            self.assertEqual(dispatch.main(["session", "end", "--run", RUN], deps=self.deps, out=out), 0)
        self.assertEqual(window.load_state(self.deps, RUN)["steps"][-1]["cmd"], "session end")

    def test_steps_before_canary_still_run(self):
        # LD-94 の (3)（案 B）: B03 の前の B04〜B30 は今のまま動く（state の surface が無い）。B03 が止めた後だけ止める
        self.fresh()
        with mock.patch.object(dispatch, "module_main", return_value=self.handler):
            out = io.StringIO()
            self.assertEqual(dispatch.main(["preflight", "run", "--run", RUN], deps=self.deps, out=out), 0)
        self.assertEqual(self.calls, [["preflight", "run", "--run", RUN]])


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
