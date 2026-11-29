# 確認中・回答の結び付けによる昇格・使うたびの照らし直し（12-desktop-cowork-design の 3.2.2 の 2〜7・LD-113 の (2)〜(6)・
# LD-117・INV-B）の L1
# - 確認中の B11 は最初の 1 回だけ質問を出し（provisional_issued を先に書く）、2 回目は MODE_UNDETERMINED で止める
# - B12 は、最初の問の回答がフックの記録と結び付いたときだけ、記録の前に対話（attended_bound）に上げる。結び付かない・窓が
#   閉じた・最初の問の外の回答は上げない（ANSWER_NOT_BOUND か MODE_UNDETERMINED。状態を変えない）
# - 照らし直し（scope.load_state）: 使用済みの印が無い・回答の記録が無い・窓が閉じた・窓の確認の前・形の違う attended_bound は、
#   確認中に戻して state.json と窓の印に書き、質問を出さない。窓の前に置いた attended_bound（B03 の初期化の外）も使われない
# - 分かれた形（Cowork）は、記録の時刻に時計の幅（面の表の 5 秒）を置く
# - 確認中の最初の質問の前の宛先の入力（env-url.txt。質問ではない）は受ける。CLI の形（provisional の無い undetermined）は今のまま
# - 写しの値の一致: core/askbind の理由の値と preflight/mode・preflight の is_cowork と scope の is_cowork
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import contextlib
import os
import unittest
from datetime import timedelta
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import scope_testlib as lib  # noqa: E402
import scope as common  # noqa: E402
from core import askbind, jsonio, paths, safe_io, window  # noqa: E402
from preflight import mode, preflight  # noqa: E402
from scope import ask, scope_guard  # noqa: E402
from scope import plan as plan_mod  # noqa: E402

RUN = lib.RUN_ID
SID = lib.SESSION_ID


def make(home, step):
    return lib.call(ask, ["ask", "make", "--run", RUN, "--step", step], home.deps)


def record(home, step, inbox):
    return lib.call(ask, ["ask", "record", "--run", RUN, "--step", step, "--inbox", inbox], home.deps)


def args_of(mode_name):
    return {"mode": mode_name, "areas": ["static", "deps", "config"], "report_only": False, "scope_only": False, "non_interactive": False}


def open_window(home, sid=SID):
    """B03 の合格と同じ窓の印と state.session_id（綴りは一時フォルダから作る）"""
    deps = home.deps
    venv_root = safe_io.to_slash(os.path.join(home.root, "venv"))
    venv = {"python": venv_root + "/Scripts/python.exe", "pyvenv_cfg": venv_root + "/pyvenv.cfg", "pyvenv_cfg_sha256": "a" * 64}
    work = {
        "root": safe_io.to_slash(paths.work_dir(deps, RUN)),
        "inbox": safe_io.to_slash(paths.inbox_dir(deps, RUN)),
        "workspace": safe_io.to_slash(paths.workspace_dir(deps, RUN)),
    }
    capability = {"deny_effective": True, "permission_mode": "default", "agent_context": "main", "canary_at": None}
    entry = safe_io.to_slash(os.path.join(home.root, "plugin", "references", "scripts", "entry", "bb.sh"))
    window.create_window(deps, sid, RUN, home.state()["mode"], venv, entry, work, capability)
    home.update_state(session_id=sid)


def surface_record(name):
    cowork = name == "cowork"
    return {
        "name": name,
        "provisional": True,
        "base": "work" if cowork else "home",
        "topology": "split" if cowork else "same",
        "side": "vm" if cowork else "host",
        "entrypoint": "test-cowork" if cowork else "test-desktop",
        "reason": "vm_cowork" if cowork else "host_desktop",
    }


def provisional_attended():
    return {"value": "undetermined", "reason": "attended_missing", "code": "MODE_UNDETERMINED", "entrypoint": None, "provisional": True}


def provisional_home(test, surface="desktop-code", mode_name="audit"):
    """B05 が確認中と決めた後の実行（窓が開き、面の判定の記録がある）"""
    home = lib.Home(mode=mode_name, attended=None)
    test.addCleanup(home.close)
    home.set_target(args=args_of(mode_name))
    open_window(home)
    home.update_state(attended=provisional_attended(), surface=surface_record(surface))
    return home


def bound_home(test, surface="desktop-code"):
    """確認中の最初の問（①）に答えて対話に上がった実行"""
    home = provisional_home(test, surface)
    code, env = make(home, "asset")
    test.assertEqual(code, 0, env.get("display"))
    code, env = record(home, "asset", home.answer(env, [[1]]))
    test.assertEqual(code, 0, env.get("display"))
    test.assertTrue(askbind.is_bound(home.state()["attended"]))
    return home


def register_self(home):
    state = home.state()
    loc = common.location(home.deps, state, asset_class="self", create=True)
    doc = scope_guard.new_scope(home.deps, state, "self")
    doc["confirmed"] = {"run_id": "r20261101T000000Z-0a0b0c0d", "at": jsonio.iso_utc(lib.NOW - timedelta(days=22)), "approval_ref": "runs/r20261101T000000Z-0a0b0c0d/approval.json"}
    scope_guard.save_scope(home.deps, loc, doc, RUN)
    return loc


class FirstQuestion(unittest.TestCase):
    """確認中の最初の質問と昇格（12 の 3.2.2 の 4・5）"""

    def test_first_question_then_promotion(self):
        home = provisional_home(self)
        code, env = make(home, "asset")
        self.assertEqual(code, 0, env.get("display"))
        state = home.state()
        self.assertEqual(state["provisional_issued"]["question_sha256"], env["data"]["question_hash"])
        self.assertEqual(common.provisional_stage(state), common.PROVISIONAL_ISSUED)
        self.assertFalse(common.may_ask(state))
        # 2 回目の質問は出さない（MODE_UNDETERMINED で止める）
        code2, env2 = make(home, "rerun")
        self.assertEqual((code2, env2["stop"]["code"], env2["data"]["provisional"]), (10, "MODE_UNDETERMINED", "issued"))
        self.assertIn(ask.PROVISIONAL_LINES["issued"], env2["display"])
        # 最初の問の回答がフックの記録と結び付いたら、回答を記録する前に対話に上がる
        hook = None
        inbox = home.answer(env, [[1]])
        for doc in askbind.list_records(home.deps, SID):
            hook = doc
        code3, env3 = record(home, "asset", inbox)
        self.assertEqual(code3, 0, env3.get("display"))
        attended = home.state()["attended"]
        self.assertEqual((attended["value"], attended["reason"], attended["before"], attended["provisional"]), ("interactive", "attended_bound", "attended_missing", False))
        self.assertEqual((attended["bound"]["tool_use_id"], attended["bound"]["step"]), (hook["tool_use_id"], "asset"))
        self.assertEqual(attended["bound"]["question_sha256"], env["data"]["question_hash"])
        _sid, win, _status = window.find_window_by_run(home.deps, RUN)
        self.assertEqual(win["attended"], {"value": "interactive", "reason": "attended_bound"})
        self.assertEqual(common.attended_value(common.load_state(home.deps, RUN)), "interactive")
        scope_doc, _status, _loc = scope_guard.load_scope(home.deps, home.state())
        self.assertEqual(scope_doc["asset_class"], "self")
        # 上がった後は次の段の質問の関門を通る（差分が無いので質問は出ない）
        code4, env4 = make(home, "rerun")
        self.assertEqual((code4, env4["data"]["ask"]), (0, None))

    def test_unbound_answer_stays_provisional(self):
        home = provisional_home(self)
        code, env = make(home, "asset")
        code, env = record(home, "asset", home.answer(env, [[1]], hook_record=False))
        self.assertEqual((code, env["stop"]["code"]), (10, "ANSWER_NOT_BOUND"))
        state = home.state()
        self.assertTrue(mode.is_provisional(state["attended"]))
        self.assertEqual(common.provisional_stage(state), common.PROVISIONAL_ISSUED)
        self.assertIsNone(scope_guard.load_scope(home.deps, state)[0])
        code, env = make(home, "asset")
        self.assertEqual((code, env["stop"]["code"]), (10, "MODE_UNDETERMINED"))

    def test_answer_to_another_question_is_not_promoted(self):
        home = provisional_home(self)
        make(home, "asset")
        # 最初の質問の外の発行の記録（窓の前に置かれた発行の記録などの代わり）
        ask.issue(home.deps, RUN, "rerun", [ask.rerun_question([{"kind": "remote_changed", "detail": None}], RUN)])
        code, env = record(home, "rerun", "answer-rerun.json")
        self.assertEqual((code, env["stop"]["code"]), (10, "MODE_UNDETERMINED"))
        self.assertTrue(mode.is_provisional(home.state()["attended"]))

    def test_window_closed_before_promotion(self):
        home = provisional_home(self)
        code, env = make(home, "asset")
        inbox = home.answer(env, [[1]])
        window.close_window(home.deps, SID)
        code, env = record(home, "asset", inbox)
        self.assertEqual((code, env["stop"]["code"]), (10, "MODE_UNDETERMINED"))
        state = home.state()
        self.assertFalse(askbind.claims_bound(state["attended"]))
        self.assertIsNone(scope_guard.load_scope(home.deps, state)[0])

    def test_env_input_before_the_first_question(self):
        home = provisional_home(self, mode_name="retest")
        register_self(home)
        home.write_inbox("env-url.txt", "検証環境の URL（http か https で始まる 1 つ）: https://staging.example.com/\n")
        code, env = record(home, "env", "env-url.txt")
        self.assertEqual((code, env["data"]["registered"]), (0, False), env.get("display"))
        self.assertEqual(common.provisional_stage(home.state()), common.PROVISIONAL_FRESH)
        code, env = make(home, "env")
        self.assertEqual(code, 0, env.get("display"))
        self.assertEqual(home.state()["provisional_issued"]["question_sha256"], env["data"]["question_hash"])

    def test_cli_shape_is_unchanged(self):
        home = lib.Home(attended="undetermined")
        self.addCleanup(home.close)
        home.set_target(args=args_of("audit"))
        code, env = make(home, "asset")
        self.assertEqual((code, env["reasons"], env["data"]["ask"]), (0, ["MODE_UNDETERMINED"], None))
        self.assertNotIn("provisional_issued", home.state())


class Recheck(unittest.TestCase):
    """使うたびの照らし直し（12 の 3.2.2 の 6）"""

    def failed(self, home, problem):
        state = common.load_state(home.deps, RUN)
        self.assertEqual(common.provisional_stage(state), common.PROVISIONAL_FAILED)
        self.assertEqual(state["attended"]["rebind_failed"], problem)
        self.assertEqual(common.attended_value(state), "undetermined")
        # 確認中に戻した値は state.json に残る（ほかの段が記録の値を読んでも対話にならない）
        self.assertEqual(home.state()["attended"]["rebind_failed"], problem)
        code, env = make(home, "rerun")
        self.assertEqual((code, env["stop"]["code"], env["data"]["provisional"]), (10, "MODE_UNDETERMINED", "failed"))
        self.assertIn(ask.PROVISIONAL_LINES["failed"], env["display"])

    def test_bound_survives_a_reload(self):
        home = bound_home(self)
        state = common.load_state(home.deps, RUN)
        self.assertEqual((common.attended_value(state), common.provisional_stage(state)), ("interactive", None))

    def test_used_marker_missing(self):
        home = bound_home(self)
        tool_use_id = home.state()["attended"]["bound"]["tool_use_id"]
        os.remove(askbind.answers_used_path(home.deps, SID, tool_use_id))
        self.failed(home, "used_missing")
        _sid, win, _status = window.find_window_by_run(home.deps, RUN)
        self.assertEqual(win["attended"], {"value": "undetermined", "reason": "attended_missing"})

    def test_answer_record_missing(self):
        home = bound_home(self)
        tool_use_id = home.state()["attended"]["bound"]["tool_use_id"]
        os.remove(askbind.answer_path(home.deps, SID, tool_use_id))
        self.failed(home, "record_missing")

    def test_window_closed(self):
        home = bound_home(self)
        window.close_window(home.deps, SID)
        self.failed(home, "window_closed")

    def test_records_before_the_window(self):
        home = bound_home(self)
        state = home.state()
        state["hook"]["at"] = jsonio.iso_utc(lib.NOW + timedelta(seconds=60))
        window.save_state(home.deps, RUN, state)
        self.failed(home, "before_window")

    def test_forged_bound_is_not_used(self):
        home = provisional_home(self)
        home.update_state(attended={"value": "interactive", "reason": "attended_bound", "code": None})
        self.assertEqual(common.attended_value(home.state()), "undetermined")
        self.failed(home, "bound_invalid")

    def test_bound_written_before_the_window_is_not_used(self):
        # B03 の初期化を経ない値（窓の前に書いた attended_bound と、窓の前の回答の記録と印）でも、照らし直しで使われない
        home = provisional_home(self)
        before = jsonio.iso_utc(lib.NOW - timedelta(seconds=120))
        questions = [ask.rerun_question([{"kind": "remote_changed", "detail": None}], RUN)[0]]
        doc = askbind.build_record("toolu_forged_1", before, questions, lib.claude_answers(questions, [[1]]), "tool_input.answers")
        askbind.write_record(home.deps, SID, doc)
        askbind.mark_used(home.deps, SID, "toolu_forged_1", RUN, "asset")
        forged = askbind.bound_attended(provisional_attended(), "toolu_forged_1", doc["questions_sha256"], "asset", before)
        home.update_state(attended=forged)
        self.failed(home, "before_window")

    def test_cowork_record_within_the_clock_width(self):
        # 分かれた形は、端末の時計の記録の時刻が窓の確認より幅（5 秒）の内で前でも根拠になる
        home = bound_home(self, surface="cowork")
        state = home.state()
        recorded = askbind.read_record(home.deps, SID, state["attended"]["bound"]["tool_use_id"])["recorded_at"]
        state["hook"]["at"] = jsonio.iso_utc(jsonio.parse_iso_utc(recorded) + timedelta(seconds=3))
        state["attended"]["bound"]["bound_at"] = state["hook"]["at"]
        window.save_state(home.deps, RUN, state)
        used_path = askbind.answers_used_path(home.deps, SID, state["attended"]["bound"]["tool_use_id"])
        used = jsonio.loads(safe_io.read_text(used_path))
        used["used_at"] = state["hook"]["at"]
        os.remove(used_path)
        safe_io.create_exclusive(used_path, jsonio.jsonl_line(used), home.roots)
        state = common.load_state(home.deps, RUN)
        self.assertEqual(common.attended_value(state), "interactive")
        self.assertEqual(common.boundary_tolerance(state)[0], 5)


class Permission(unittest.TestCase):
    """B15・B16 の関門（scope_guard.run_permission）: 確認中は、承認記録つきの範囲の根拠で通らない（B05 は確認中を対話の形で
    評価したので、結び付かないまま非対話の根拠で進むと B05 の非対話の関門を迂回できる）。CLI の今の期待は変わらない"""

    def confirmed_home(self):
        home = provisional_home(self)
        register_self(home)
        return home

    def permission(self, home, stage):
        return scope_guard.run_permission(home.deps, home.state(), RUN, stage)

    def test_provisional_does_not_pass_on_the_recorded_scope(self):
        home = self.confirmed_home()
        for stage in ("inventory", "work"):
            with self.subTest(stage=stage, provisional="fresh"):
                got = self.permission(home, stage)
                self.assertEqual((got["ok"], got["code"], got["detail"], got["basis"]), (False, "MODE_UNDETERMINED", "provisional_fresh", None))
        make(home, "asset")
        for stage in ("inventory", "work"):
            with self.subTest(stage=stage, provisional="issued"):
                got = self.permission(home, stage)
                self.assertEqual((got["ok"], got["code"], got["detail"]), (False, "MODE_UNDETERMINED", "provisional_issued"))

    def test_rebind_failure_does_not_pass_on_the_recorded_scope(self):
        home = bound_home(self)
        got = self.permission(home, "inventory")
        self.assertEqual((got["ok"], got["basis"]), (True, "this_run"))
        # inventory は window.load_state で読む。照らし直しは run_permission の中で行い、落ちたら確認中に戻して通さない
        window.close_window(home.deps, SID)
        got = self.permission(home, "inventory")
        self.assertEqual((got["ok"], got["code"], got["detail"]), (False, "MODE_UNDETERMINED", "provisional_failed"))
        self.assertEqual(home.state()["attended"]["rebind_failed"], "window_closed")

    def test_gate_envelope_renders_the_provisional_stop(self):
        from inventory import inventory

        home = self.confirmed_home()
        with mock.patch.object(inventory, "recorded_network", return_value=(0, None)):
            capture = lib.Capture()
            with contextlib.redirect_stdout(capture.stream):
                code = inventory.gate_envelope(home.deps, home.state(), RUN, "inventory", "inventory scan")
        env = lib._lines(capture)
        self.assertEqual((code, env["stop"]["code"], env["data"]["gate"]["detail"]), (10, "MODE_UNDETERMINED", "provisional_fresh"))

    def test_cli_expectations_are_unchanged(self):
        # 面の記録の無い実行: 非対話は承認記録つきの範囲で通り、対話は登録簿の区分に戻る（今のまま）
        for attended, basis in (("non_interactive", "confirmed_scope"), ("undetermined", "confirmed_scope"), ("interactive", "this_run")):
            with self.subTest(attended=attended):
                home = lib.Home(attended=attended)
                self.addCleanup(home.close)
                home.set_target(args=args_of("audit"))
                register_self(home)
                got = scope_guard.run_permission(home.deps, home.state(), RUN, "inventory")
                self.assertEqual((got["ok"], got["basis"]), (True, basis))


class ShowSteps(unittest.TestCase):
    """B07（scope_guard.show）: 確認中は最初の質問の前だけ質問の段を返し、登録した範囲でも ① を先に求める"""

    def show(self, home):
        return lib.call(scope_guard, ["scope", "show", "--run", RUN], home.deps)

    def rests(self, env):
        return [item["command"].split('" ', 1)[1] for item in env["next"] if item.get("tool") == "Bash"]

    def test_fresh_asks_the_asset_first_even_when_registered(self):
        home = provisional_home(self)
        register_self(home)
        home.write_tmp("preflight.json", {"baseline_status": "changed"})
        code, env = self.show(home)
        self.assertEqual((code, env["data"]["steps"], env["data"]["attended"]), (0, ["asset", "approve"], "interactive"))
        self.assertEqual(self.rests(env), ["ask make --run %s --step asset" % RUN])
        make(home, "asset")
        code, env = self.show(home)
        self.assertEqual((env["data"]["steps"], env["data"]["attended"], env["next"]), ([], "undetermined", []))

    def test_cli_steps_are_unchanged(self):
        home = lib.Home(attended="interactive")
        self.addCleanup(home.close)
        home.set_target(args=args_of("audit"))
        register_self(home)
        home.write_tmp("preflight.json", {"baseline_status": "changed"})
        code, env = self.show(home)
        self.assertEqual((env["data"]["steps"], env["data"]["attended"]), (["rerun", "approve"], "interactive"))
        undetermined = lib.Home(attended="undetermined")
        self.addCleanup(undetermined.close)
        undetermined.set_target(args=args_of("audit"))
        code, env = self.show(undetermined)
        self.assertEqual((env["data"]["steps"], env["data"]["attended"], env["next"]), ([], "undetermined", []))


class PlanAttended(unittest.TestCase):
    """B14（plan make）: 確認中で最初の質問の前は、計画を対話の形で作る（retest の最初の質問は計画の承認）"""

    def attended_used(self, home):
        seen = []

        def capture(deps, run_id, mode_name, scope_doc, consent_doc, state, attended, asset_class):
            seen.append(attended)
            return None, [], [], 0, 0

        with mock.patch.object(plan_mod, "dynamic_material", side_effect=capture):
            lib.call(plan_mod, ["plan", "make", "--run", RUN], home.deps)
        return seen

    def test_fresh_plans_like_interactive(self):
        home = provisional_home(self, mode_name="retest")
        register_self(home)
        self.assertEqual(self.attended_used(home), ["interactive"])
        home.update_state(provisional_issued={"question_sha256": "a" * 64, "issued_at": jsonio.iso_utc(lib.NOW)})
        self.assertEqual(self.attended_used(home), ["undetermined"])

    def test_cli_plans_are_unchanged(self):
        for attended in ("interactive", "non_interactive", "undetermined"):
            with self.subTest(attended=attended):
                home = lib.Home(mode="retest", attended=attended)
                self.addCleanup(home.close)
                home.set_target(args=args_of("retest"))
                register_self(home)
                self.assertEqual(self.attended_used(home), [attended])


class Copies(unittest.TestCase):
    """写しの値の一致（core は preflight を読まず、preflight は scope を scope.consent のほかに読まない）"""

    def test_reason_values(self):
        self.assertEqual(askbind.UNSET_REASONS, (mode.REASON_MISSING, mode.REASON_EMPTY, mode.REASON_UNEXPECTED))
        self.assertEqual((askbind.REASON_BOUND, askbind.REASON_DOWNGRADED), (mode.REASON_BOUND, mode.REASON_DOWNGRADED))
        self.assertIn(askbind.REASON_BOUND, mode.REASONS)

    def test_is_cowork_matches(self):
        records = [None, {}, surface_record("cowork"), surface_record("desktop-code"), dict(surface_record("desktop-code"), base="work"),
                   dict(surface_record("cowork"), name="unknown", reason="split_check"), dict(surface_record("cowork"), name="bogus")]
        for item in records:
            with self.subTest(record=item):
                state = {"surface": item}
                self.assertEqual(preflight.is_cowork(state), common.is_cowork(state))


if __name__ == "__main__":
    unittest.main()
