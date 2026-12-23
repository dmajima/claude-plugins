# フックと B01・B03・B31 の python の段がつながる試験（08-impl-contracts の 3.4・5.9。LD-43・SC-7・INV-31）
# B01（session start）の next の canary fire をフックの入力にして guard の canary の段が止めて記録し、
# B03（canary check）がその記録で診断区間を始め、診断区間の中の判定が印を使い、B31 で診断区間が終わることを確かめる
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

from core import askbind, fixedtext, paths, reasons, safe_io, window  # noqa: E402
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
        self.home = os.path.join(self.tmp, "home", ".claude", ".local", "plugins", "anaguma")
        self.clock = Clock()
        # LD-129 の (2): フックの環境の入口の値（guard の canary の段が canary の記録の hook_entrypoint に写す）が無いと B03 が止めるので、
        # CLI のセッションの値を渡す
        self.deps = Deps(now=self.clock.now, token_hex=Tokens(), local_tz=timezone.utc, home_base=self.home, env={"CLAUDE_CODE_ENTRYPOINT": "cli"})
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
        # 診断区間の中: 封筒の next の形は通り、ほかは止まる
        rest = "args validate --run %s --inbox args.txt" % RUN
        self.assertEqual(self.window_decide("Bash", {"command": 'bash "%s" %s' % (self.entry, rest), "timeout": 600000}).code, "allow.form.B04")
        self.assertEqual(self.window_decide("Write", {"file_path": os.path.join(win["work"]["inbox"], "args.txt"), "content": ""}).code, "allow.write")
        self.assertEqual(self.window_decide("Write", {"file_path": os.path.join(win["work"]["workspace"], "note.md"), "content": ""}).code, "allow.write")
        self.assertEqual(self.window_decide("Write", {"file_path": paths.state_json_path(self.deps, RUN), "content": ""}).code, "deny.write_area")
        self.assertEqual(self.window_decide("Edit", {"file_path": "x"}).code, "deny.edit_family")
        self.assertEqual(self.window_decide("Bash", {"command": self.fire}).code, "deny.canary")
        self.assertEqual(self.window_decide("Agent", {"subagent_type": "anaguma:static-reviewer", "run_in_background": False}).code, "allow.agent")
        self.assertEqual(self.window_decide("Skill", {"skill": "anaguma:audit-static"}).code, "allow.skill")
        close = 'bash "%s" window close --run %s' % (self.entry, RUN)
        self.assertEqual(self.window_decide("Bash", {"command": close}).code, "allow.close")
        # B03 が診断区間を始めるときに封印を置く（LD-87 の (1)）
        self.assertEqual(window.read_seal(self.deps, SID)[0]["run_id"], RUN)
        # B31 で診断区間が終わると印が消える。封印は残るので、封印のモードで止める（LD-87 の (2)。hook.jsonl は残る）
        dispatch.session_end(self.deps, RUN)
        self.assertEqual(window.read_window(self.deps, SID)[1], window.STATUS_MISSING)
        decision = self.window_decide("Edit", {"file_path": "x"})
        self.assertEqual((decision.exit_code, decision.code, decision.lines), (2, "deny.sealed", list(guard.SEAL_LINES)))
        self.assertTrue(window.is_sealed(self.deps, SID))
        self.assertTrue(os.path.exists(paths.hook_log_path(self.deps, SID)))
        self.assertFalse(os.path.exists(paths.canary_path(self.deps, SID)))

    def test_subagent_canary_records_context(self):
        self.start()
        self.assertEqual(self.canary(agent_id="a1", agent_type="anaguma:static-reviewer").exit_code, 2)
        env = dispatch.canary_check(self.deps, RUN, self.nonce)
        self.assertEqual(env["data"]["agent_context"], "subagent:anaguma:static-reviewer")
        self.assertEqual(env["data"]["hook"], "confirmed")


class WindowLost(FlowBase):
    """LD-56 の (1): 診断区間を始めた実行で診断区間が無くなったら、入口が B04〜B30 を終了コード 10（HOOK_NOT_CONFIRMED）で止め、B31 は通す"""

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

    def test_impact_depends_on_the_seal(self):
        # 影響の文は、診断区間を始めたセッションに封印が残っていれば封印のモードの文、無ければ（SessionEnd のフックが移した・
        # 利用者が外した）フックが止めない側の文（LD-94 の補い）。確かめられないときは止めない側（止める働きを言い過ぎない）
        self.open()
        window.close_for_run(self.deps, RUN)
        cases = (
            (None, dispatch.WINDOW_LOST_IMPACT_SEALED),
            (mock.patch.object(window, "is_sealed", side_effect=OSError("読めない")), dispatch.WINDOW_LOST_IMPACT_UNSEALED),
        )
        for patcher, impact in cases:
            with self.subTest(impact=impact):
                with mock.patch.object(dispatch, "module_main") as handler:
                    if patcher is None:
                        code, env = self.run_cmd("preflight", "run", "--run", RUN)
                    else:
                        with patcher:
                            code, env = self.run_cmd("preflight", "run", "--run", RUN)
                handler.assert_not_called()
                self.assertEqual((code, env["stop"]["code"], env["stop"]["impact"]), (10, "HOOK_NOT_CONFIRMED", impact))
                self.assertEqual(env["display"][1:], reasons.display_lines(env["stop"]))
        os.remove(paths.seal_path(self.deps, SID))
        code, env = self.run_cmd("work", "next", "--run", RUN)
        self.assertEqual((code, env["stop"]["impact"]), (10, dispatch.WINDOW_LOST_IMPACT_UNSEALED))
        self.assertFalse(hasattr(dispatch, "WINDOW_LOST_IMPACT"))
        for text in (dispatch.WINDOW_LOST_IMPACT_SEALED, dispatch.WINDOW_LOST_IMPACT_UNSEALED):
            for word in ('bash "', "window close", "seal.json"):
                self.assertNotIn(word, text)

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
        # 診断区間を始めなかった実行（フック未確認）は従来どおり進む（静的・設定・依存は「フック未稼働」の表示つきで続ける）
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


class CanaryOnceAndSeal(FlowBase):
    """LD-87 の (1)(5) と LD-89 の (1): B03 は 1 回限りで、診断区間を始めるときに封印を置く。Bash の道具の環境の印があれば始めない"""

    def test_second_canary_check_is_refused_without_change(self):
        self.start()
        self.assertEqual(self.canary().exit_code, 2)
        self.assertEqual(dispatch.canary_check(self.deps, RUN, self.nonce)["data"]["hook"], "confirmed")
        before = window.load_state(self.deps, RUN)
        win_before = window.read_window(self.deps, SID)[0]
        with self.assertRaises(dispatch.UsageError) as caught:
            dispatch.canary_check(self.deps, RUN, self.nonce)
        self.assertEqual(caught.exception.exit_code, 2)
        self.assertEqual(caught.exception.message, dispatch.CANARY_TWICE_MESSAGE)
        self.assertEqual(window.load_state(self.deps, RUN), before)
        self.assertEqual(window.read_window(self.deps, SID)[0], win_before)
        # CLI の形（dispatch.main）でも終了コード 2 の短い封筒で、状態は変わらない
        out = io.StringIO()
        self.assertEqual(dispatch.main(["canary", "check", "--run", RUN, "--nonce", self.nonce], deps=self.deps, out=out), 2)
        env = json.loads(out.getvalue())
        self.assertEqual((env["exit"], env["reasons"], env["display"]), (2, [], [dispatch.CANARY_TWICE_MESSAGE]))
        self.assertEqual(window.load_state(self.deps, RUN), before)

    def test_refused_also_after_not_confirmed(self):
        # 診断区間を始めなかった実行（not_confirmed）でも 2 回目は使い方の誤り（診断区間の消失の検出を外す経路を作らない）
        self.start()
        self.assertEqual(dispatch.canary_check(self.deps, RUN, self.nonce)["data"]["hook"], "not_confirmed")
        with self.assertRaises(dispatch.UsageError):
            dispatch.canary_check(self.deps, RUN, self.nonce)

    def test_seal_is_placed_with_the_window(self):
        self.start()
        self.canary()
        dispatch.canary_check(self.deps, RUN, self.nonce)
        seal, status = window.read_seal(self.deps, SID)
        self.assertEqual((status, seal["run_id"], seal["session_id"]), (window.STATUS_OK, RUN, SID))

    def test_session_end_tells_to_use_a_new_session(self):
        # 診断区間を始めて封印を置いた実行の B31 は、display の最後に「新しいセッションで」の 1 行を出す（診断区間を終えた後も封印のモード）
        self.start()
        self.canary()
        dispatch.canary_check(self.deps, RUN, self.nonce)
        out = io.StringIO()
        self.assertEqual(dispatch.main(["session", "end", "--run", RUN], deps=self.deps, out=out), 0)
        env = json.loads(out.getvalue())
        self.assertEqual(env["display"][-1], dispatch.SEALED_SESSION_MESSAGE)
        self.assertEqual(env["display"].count(dispatch.SEALED_SESSION_MESSAGE), 1)
        # 封印のモードの理由文と同じ趣旨（新しいセッションで作業する）。命令や解除の方法は書かない
        self.assertIn("新しいセッション", guard.SEAL_LINES[1])
        for word in ("window close", "bash \"", "seal.json", "削除", "消して"):
            self.assertNotIn(word, dispatch.SEALED_SESSION_MESSAGE)

    def test_session_end_without_window_has_no_seal_line(self):
        # 診断区間を始めなかった実行（HOOK_NOT_CONFIRMED）は封印が無いので出さない
        self.start()
        self.assertEqual(dispatch.canary_check(self.deps, RUN, self.nonce)["data"]["hook"], "not_confirmed")
        env = dispatch.session_end(self.deps, RUN)
        self.assertNotIn(dispatch.SEALED_SESSION_MESSAGE, env["display"])

    def test_seal_failure_closes_the_window(self):
        # 封印を置けなければ診断区間も終えて、始めなかった扱い（封印の無い診断区間を残さない）
        self.start()
        self.canary()
        with mock.patch.object(window, "create_seal", side_effect=safe_io.SafeIOError("io", "書けない")):
            env = dispatch.canary_check(self.deps, RUN, self.nonce)
        self.assertEqual((env["data"]["hook"], env["data"]["detail"], env["reasons"]), ("not_confirmed", "unsafe_paths", ["HOOK_NOT_CONFIRMED"]))
        self.assertEqual(window.read_window(self.deps, SID)[1], window.STATUS_MISSING)
        self.assertFalse(window.is_sealed(self.deps, SID))
        self.assertEqual(window.load_state(self.deps, RUN)["hook"]["status"], "not_confirmed")

    def test_bash_tool_environment_keeps_window_closed(self):
        # LD-89 の (1): フックの環境の記録が通っても、bb.sh を起動した側の環境に印があれば診断区間を始めない（名前だけを表示する）
        for flags, names in (("B", "BASH_ENV"), ("EP", "ENV・PS4"), ("F", "BASH_FUNC_*（環境の関数）"), ("BEFSOP", "BASH_ENV・ENV・BASH_FUNC_*（環境の関数）・SHELLOPTS・BASHOPTS・PS4")):
            with self.subTest(flags=flags):
                shutil.rmtree(paths.control_dir(self.deps), ignore_errors=True)
                self.start()
                self.assertEqual(self.canary().exit_code, 2)
                env = dispatch.canary_check(self.deps, RUN, self.nonce, entry_flags=flags)
                self.assertEqual((env["data"]["hook"], env["data"]["detail"], env["reasons"]), ("not_confirmed", "env_flags", ["HOOK_NOT_CONFIRMED"]))
                # LD-120 の (3)（補い 2）: CLI の B03 の不合格にも原因の例の 1 行と incident.md への案内を出す
                self.assertEqual(env["display"], [dispatch.ENTRY_ENV_MESSAGE % names, dispatch.NOT_CONFIRMED_CAUSE_MESSAGE])
                self.assertEqual(window.read_window(self.deps, SID)[1], window.STATUS_MISSING)
                self.assertFalse(window.is_sealed(self.deps, SID))
        # 印が無ければ開く（対照）
        shutil.rmtree(paths.control_dir(self.deps), ignore_errors=True)
        self.start()
        self.canary()
        env = dispatch.canary_check(self.deps, RUN, self.nonce, entry_flags="")
        self.assertEqual((env["data"]["hook"], env["display"]), ("confirmed", []))


class ReadSteps(FlowBase):
    """LD-85 の穴の補い: 対象を読む段（B15〜B20・B22〜B30）は、起動した時点で終了コードによらず state.read_steps に残る"""

    def test_ids_agree_with_consent(self):
        from scope import consent

        self.assertEqual(dispatch.READ_FORMS, consent.READ_STEP_IDS)
        self.assertEqual(window.new_state(RUN, "audit")["read_steps"], [])

    def run_with(self, argv, result):
        with mock.patch.object(dispatch, "module_main", return_value=result):
            return dispatch.main(list(argv), deps=self.deps, out=io.StringIO())

    def test_recorded_whatever_the_exit_code(self):
        self.start()

        def raising(argv, deps):
            raise RuntimeError("段の途中の失敗")

        self.assertEqual(self.run_with(["inventory", "scan", "--run", RUN], lambda argv, deps: 1), 1)
        self.assertEqual(self.run_with(["work", "retry", "--run", RUN, "--packet", "p0001"], lambda argv, deps: 13), 13)
        self.assertEqual(self.run_with(["retest", "select", "--run", RUN], raising), 1)
        self.assertEqual(self.run_with(["inventory", "scan", "--run", RUN], lambda argv, deps: 0), 0)
        state = window.load_state(self.deps, RUN)
        self.assertEqual(state["read_steps"], ["B15", "B17", "B22"])
        # state.steps は終了コード 0 の段だけ（従来どおり）
        self.assertEqual([step["cmd"] for step in state["steps"]], ["session start", "inventory scan"])

    def test_other_steps_are_not_recorded(self):
        self.start()
        for argv in (["preflight", "run", "--run", RUN], ["scope", "show", "--run", RUN], ["ask", "make", "--run", RUN, "--step", "env"], ["acceptance", "check", "--run", RUN]):
            with self.subTest(argv=argv):
                self.run_with(argv, lambda argv, deps: 0)
        self.assertEqual(window.load_state(self.deps, RUN)["read_steps"], [])

    def test_unreadable_state_does_not_run_the_step(self):
        self.start()
        safe_io.write_bytes(paths.state_json_path(self.deps, RUN), b"not json\n", paths.roots(self.deps))
        called = []
        with mock.patch.object(dispatch, "module_main", return_value=lambda argv, deps: called.append(1) or 0):
            code = dispatch.main(["inventory", "scan", "--run", RUN], deps=self.deps, out=io.StringIO())
        self.assertEqual(code, 12)
        self.assertEqual(called, [])

    def test_old_state_without_the_field(self):
        # 欄の無い古い state.json でも記録できる（欄は任意）
        self.start()
        state = window.load_state(self.deps, RUN)
        del state["read_steps"]
        window.save_state(self.deps, RUN, state)
        self.run_with(["probe", "prepare", "--run", RUN], lambda argv, deps: 10)
        self.assertEqual(window.load_state(self.deps, RUN)["read_steps"], ["B25"])


class BeforeCanary(FlowBase):
    """LD-94 の (3)（案 B）: B03 の前（state.hook が None の間）の B04〜B30 は動いたままで、フック未確認の実行と同じ扱い。
    B03 の前に手順が進んでいた実行（state.steps に session start のほかの段がある・read_steps が空でない）は、canary の記録が
    合っても B03 が合格にしない（診断区間も封印も置かず、not_confirmed・steps_before で、その旨を表示する）"""

    def run_with(self, argv, code):
        with mock.patch.object(dispatch, "module_main", return_value=lambda argv, deps: code) as handler:
            result = dispatch.main(list(argv), deps=self.deps, out=io.StringIO())
        handler.assert_called_once()
        return result

    def assert_not_opened(self, env, detail):
        self.assertEqual((env["data"]["hook"], env["data"]["detail"], env["data"]["session_id"], env["reasons"]),
                         ("not_confirmed", detail, None, ["HOOK_NOT_CONFIRMED"]))
        # LD-120 の (3)（補い 2）: CLI の B03 の不合格にも原因の例の 1 行と incident.md への案内を出す
        self.assertEqual(env["display"], [dispatch.STEPS_BEFORE_MESSAGE, dispatch.NOT_CONFIRMED_CAUSE_MESSAGE])
        self.assertEqual(window.read_window(self.deps, SID)[1], window.STATUS_MISSING)
        self.assertFalse(window.is_sealed(self.deps, SID))
        state = window.load_state(self.deps, RUN)
        self.assertEqual((state["hook"]["status"], state["hook"]["detail"], state["session_id"]), ("not_confirmed", detail, None))
        self.assertEqual(state["steps"][-1]["cmd"], "canary check")
        # pending は使い終わりとして消す（従来どおり）
        self.assertEqual(window.read_pending(self.deps, self.nonce)[0], None)

    def test_steps_before_b03_still_run(self):
        # B03 の前の B04〜B30 は使い方の誤りにしない（試験の土台の多くが B03 を通らずに状態を作る。LD-94 の (3)）
        self.start()
        self.assertEqual(self.run_with(["preflight", "run", "--run", RUN], 0), 0)
        self.assertEqual(self.run_with(["scope", "show", "--run", RUN], 0), 0)
        state = window.load_state(self.deps, RUN)
        self.assertEqual([step["cmd"] for step in state["steps"]], ["session start", "preflight run", "scope show"])
        # LD-98 の (3): 起動した B04〜B30 は steps_started にも残る（終了コードによらない。読む段だけが read_steps にも残る）
        self.assertEqual((state["steps_started"], state["read_steps"]), (["B05", "B07"], []))

    def test_progressed_run_is_not_confirmed(self):
        # canary の記録が合っても、B03 の前に終了コード 0 の段（steps）か、読む段（read_steps）があれば合格にしない
        for argv, read in ((["args", "validate", "--run", RUN, "--inbox", "args.txt"], False), (["preflight", "run", "--run", RUN], False),
                           (["inventory", "scan", "--run", RUN], True), (["probe", "prepare", "--run", RUN], True)):
            with self.subTest(argv=argv):
                shutil.rmtree(paths.control_dir(self.deps), ignore_errors=True)
                self.start()
                self.assertEqual(self.run_with(argv, 0), 0)
                self.assertEqual(bool(window.load_state(self.deps, RUN)["read_steps"]), read)
                self.assertEqual(self.canary().exit_code, 2)
                env = dispatch.canary_check(self.deps, RUN, self.nonce)
                self.assert_not_opened(env, "steps_before")
                # 診断区間を始めなかった実行と同じく、その後の段は進める（診断区間の消失として止めない）
                self.assertEqual(self.run_with(["preflight", "run", "--run", RUN], 0), 0)

    def test_failed_read_step_counts(self):
        # 終了コードが 0 でない読む段は steps に残らないが、read_steps に残るので合格にしない
        self.start()
        self.assertEqual(self.run_with(["inventory", "scan", "--run", RUN], 12), 12)
        state = window.load_state(self.deps, RUN)
        self.assertEqual(([step["cmd"] for step in state["steps"]], state["read_steps"]), (["session start"], ["B15"]))
        self.canary()
        self.assert_not_opened(dispatch.canary_check(self.deps, RUN, self.nonce), "steps_before")

    def test_hook_failure_keeps_its_detail(self):
        # canary の記録が無い（フックが止めなかった）ときは、その理由（no_record）のまま。進んでいた旨の表示は足す
        self.start()
        self.run_with(["preflight", "run", "--run", RUN], 0)
        self.assert_not_opened(dispatch.canary_check(self.deps, RUN, self.nonce), "no_record")

    def test_failed_other_step_counts(self):
        # LD-98 の (3): 終了コードが 0 でない読まない段も、起動の時点で steps_started に残るので合格にしない
        for code in (2, 10, 12, 13):
            with self.subTest(code=code):
                shutil.rmtree(paths.control_dir(self.deps), ignore_errors=True)
                self.start()
                self.assertEqual(self.run_with(["preflight", "run", "--run", RUN], code), code)
                state = window.load_state(self.deps, RUN)
                self.assertEqual(([step["cmd"] for step in state["steps"]], state["read_steps"], state["steps_started"]), (["session start"], [], ["B05"]))
                self.canary()
                self.assert_not_opened(dispatch.canary_check(self.deps, RUN, self.nonce), "steps_before")

    def test_unrecordable_step_is_not_started(self):
        # LD-98 の (3): 記録できなければ（状態が読めない・書けない）段を起動しない（読まない段も）
        self.start()
        safe_io.write_bytes(paths.state_json_path(self.deps, RUN), b"not json\n", paths.roots(self.deps))
        with mock.patch.object(dispatch, "module_main") as handler:
            code = dispatch.main(["preflight", "run", "--run", RUN], deps=self.deps, out=io.StringIO())
        handler.assert_not_called()
        self.assertEqual(code, 12)
        self.start()
        with mock.patch.object(window, "save_state", side_effect=dispatch.BBError("書けない", exit_code=1)):
            with mock.patch.object(dispatch, "module_main") as handler:
                code = dispatch.main(["scope", "show", "--run", RUN], deps=self.deps, out=io.StringIO())
        handler.assert_not_called()
        self.assertEqual(code, 1)

    def test_only_session_start_opens(self):
        # 対照: session start だけ（B04〜B30 を起動していない）なら従来どおり開く。B04〜B30 のほか（refresh の B33）は数えない
        self.start()
        self.assertNotIn("B33", dispatch.WINDOW_FORMS)
        self.canary()
        env = dispatch.canary_check(self.deps, RUN, self.nonce)
        self.assertEqual((env["data"]["hook"], env["display"]), ("confirmed", []))
        self.assertTrue(window.is_sealed(self.deps, SID))
        self.assertEqual(window.load_state(self.deps, RUN)["steps_started"], [])

    def test_rule(self):
        base = window.new_state(RUN, "audit")
        start = {"cmd": "session start", "at": "2026-11-23T01:02:03Z"}
        for steps, read_steps, want in (
            ([], [], False),
            ([start], [], False),
            ([start], None, False),
            ([start, {"cmd": "preflight run", "at": "2026-11-23T01:02:04Z"}], [], True),
            ([{"cmd": "inventory scan", "at": "2026-11-23T01:02:04Z"}], [], True),
            ([start], ["B15"], True),
            ([start, "x"], [], True),
            ([start], "B15", True),
        ):
            with self.subTest(steps=steps, read_steps=read_steps):
                state = dict(base, steps=steps)
                if read_steps is None:
                    del state["read_steps"]
                else:
                    state["read_steps"] = read_steps
                self.assertEqual(dispatch.steps_before_canary(state), want)
        self.assertTrue(dispatch.steps_before_canary(dict(base, steps=None)))
        # LD-98 の (3): steps_started（起動した B04〜B30）が空でない・形が違うときも進んでいた。欄の無い古い状態は空として扱う
        only_start = dict(base, steps=[start])
        for value, want in ((["B05"], True), ("B05", True), (None, False), ([], False)):
            with self.subTest(steps_started=value):
                state = dict(only_start)
                if value is None:
                    del state["steps_started"]
                else:
                    state["steps_started"] = value
                self.assertEqual(dispatch.steps_before_canary(state), want)
        # 使い方の誤りにする案（BEFORE_CANARY_MESSAGE）は採らなかった
        self.assertFalse(hasattr(dispatch, "BEFORE_CANARY_MESSAGE"))
        self.assertEqual(dispatch.WINDOW_FORMS, tuple("B%02d" % number for number in range(4, 31)))


class CanaryClearsAnswers(FlowBase):
    """LD-95 の (4): B03 が診断区間を始めるときに、そのセッションの回答の記録（answers）と使用済みの印（answers-used）を消す
    （診断区間の前にモデルが置いた記録を、診断区間の中の B12 に使わせない）。消せなければ診断区間を終えて、始めなかった扱い（封印も置かない）"""

    def put_answers(self, sid=SID):
        roots = paths.roots(self.deps)
        for folder in (askbind.answers_dir(self.deps, sid), askbind.answers_used_dir(self.deps, sid)):
            safe_io.ensure_dir(folder, roots)
            safe_io.write_bytes(os.path.join(folder, "toolu_planted.json"), b"{}\n", roots)

    def has_answers(self, sid=SID):
        return any(os.path.exists(folder) for folder in (askbind.answers_dir(self.deps, sid), askbind.answers_used_dir(self.deps, sid)))

    def test_opening_clears_the_records(self):
        other = "9c2a1f00-0000-4000-8000-000000000001"
        self.start()
        self.assertEqual(self.canary().exit_code, 2)
        self.put_answers()
        self.put_answers(other)
        env = dispatch.canary_check(self.deps, RUN, self.nonce)
        self.assertEqual(env["data"]["hook"], "confirmed")
        self.assertFalse(self.has_answers())
        # ほかのセッションの記録には触れない
        self.assertTrue(self.has_answers(other))

    def test_not_opened_does_not_clear(self):
        # 診断区間を始めなかった実行（結び付けは none）は消さない（診断区間の中の B12 が無い）
        self.start()
        self.put_answers()
        self.assertEqual(dispatch.canary_check(self.deps, RUN, self.nonce)["data"]["hook"], "not_confirmed")
        self.assertTrue(self.has_answers())

    def test_clear_failure_closes_the_window(self):
        self.start()
        self.canary()
        self.put_answers()
        with mock.patch.object(window, "clear_answers", side_effect=safe_io.SafeIOError("io", "消せない")):
            env = dispatch.canary_check(self.deps, RUN, self.nonce)
        self.assertEqual((env["data"]["hook"], env["data"]["detail"], env["reasons"]), ("not_confirmed", "unsafe_paths", ["HOOK_NOT_CONFIRMED"]))
        self.assertEqual(window.read_window(self.deps, SID)[1], window.STATUS_MISSING)
        self.assertFalse(window.is_sealed(self.deps, SID))
        self.assertEqual(window.load_state(self.deps, RUN)["hook"]["status"], "not_confirmed")


class CanaryNotConfirmed(FlowBase):
    def test_env_flags_keep_window_closed(self):
        # LD-31 の (5): フックの環境に BASH_ENV・ENV があれば診断区間を始めない。canary の段の PATH の印（R。フックの環境の PATH に空・相対の
        # 項目・作業ディレクトリの下の項目・仮想環境の中の項目がある）も同じ
        for flags in ("B", "E", "BE", "X", "R", "BR"):
            with self.subTest(flags=flags):
                shutil.rmtree(paths.control_dir(self.deps), ignore_errors=True)
                self.start()
                self.assertEqual(self.canary(env_flags=flags).exit_code, 2)
                env = dispatch.canary_check(self.deps, RUN, self.nonce)
                self.assertEqual((env["data"]["hook"], env["data"]["detail"]), ("not_confirmed", "env_flags"))
                self.assertEqual(env["reasons"], ["HOOK_NOT_CONFIRMED"])
                self.assertEqual(window.read_window(self.deps, SID)[1], window.STATUS_MISSING)
                self.assertFalse(window.is_sealed(self.deps, SID))
                # PATH の印があるときだけ、表示に PATH の 1 行が出る
                self.assertEqual(dispatch.HOOK_PATH_MESSAGE in env["display"], "R" in flags)

    def test_path_flag_or_clean_path(self):
        # PATH の印のある記録では始めず、印の無い記録（項目が無い PATH）では今のまま診断区間を始めて封印を置く
        rows = (("R", "not_confirmed"), ("", "confirmed"))
        for flags, want in rows:
            with self.subTest(flags=flags):
                shutil.rmtree(paths.control_dir(self.deps), ignore_errors=True)
                self.start()
                self.assertEqual(self.canary(env_flags=flags).exit_code, 2)
                record = safe_io.read_json(paths.canary_path(self.deps, SID))
                self.assertEqual(record["env_flags"], flags)
                self.clock.t += 1
                env = dispatch.canary_check(self.deps, RUN, self.nonce)
                self.assertEqual(env["data"]["hook"], want)
                opened = window.read_window(self.deps, SID)[1] == window.STATUS_OK
                self.assertEqual(opened, want == "confirmed")
                self.assertEqual(window.is_sealed(self.deps, SID), want == "confirmed")
                if want == "confirmed":
                    dispatch.session_end(self.deps, RUN)

    def test_permission_mode_missing(self):
        self.start()
        self.assertEqual(self.canary(permission_mode=None).exit_code, 2)
        env = dispatch.canary_check(self.deps, RUN, self.nonce)
        self.assertEqual(env["data"]["detail"], "no_permission_mode")

    def test_canary_not_stopped(self):
        # フックが動かなかったとき（記録が無い）は no_record で診断区間を始めない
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
