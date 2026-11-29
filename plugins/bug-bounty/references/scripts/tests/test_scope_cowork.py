# Cowork の範囲の段（12-desktop-cowork-design の 3.4.7・3.7・LD-119 の (1)・LD-126 の (2)(3)・U12・N6・N7）の L1
# - local の動的環境の登録の拒否（OUT_OF_RELEASE_SCOPE の細目 cowork_local。何も書かない）。CLI は今のまま登録する
# - 範囲の持ち越し（K1）: ① の呼び出しに前回からの差分の問を入れる・② はこの実行で結び付いた ① の区分だけで作る・② の問の文に
#   記録の要点を入れ、B12 で今の記録の要点が問の文と一致するときだけ承認を記録する
# - 対象の中の Claude Code の設定（tree の recorded_target_config）: 自身・自社は ② の問の文に数と相対パス（隠し文字・制御文字・
#   長さ・括弧の区切りに当たれば数だけ）、顧客の資産は 1 つでもある（数え切れないを含む）と CWD_IN_TARGET（細目
#   cowork_target_config）で止める。CLI は今のまま
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest
from datetime import timedelta
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import git_marker  # noqa: E402
import scope_testlib as lib  # noqa: E402
import scope as common  # noqa: E402
from core import jsonio, paths, reasons, registry  # noqa: E402
from preflight import preflight  # noqa: E402
from scope import ask  # noqa: E402
from scope import consent as consent_mod  # noqa: E402
from scope import plan as plan_mod  # noqa: E402
from scope import scope_guard  # noqa: E402

RUN = lib.RUN_ID
CUSTOMER = "株式会社サンプル"
TARGET_CONFIG = "tree.tree_guard.recorded_target_config"
KINDS = {"CLAUDE.md": 0, "CLAUDE.local.md": 0, ".claude": 0, ".mcp.json": 0, ".claude-plugin": 0}


def make(home, step):
    return lib.call(ask, ["ask", "make", "--run", RUN, "--step", step], home.deps)


def record(home, step, inbox):
    return lib.call(ask, ["ask", "record", "--run", RUN, "--step", step, "--inbox", inbox], home.deps)


def plan_make(home):
    return lib.call(plan_mod, ["plan", "make", "--run", RUN], home.deps)


COWORK = {"name": "cowork", "provisional": False, "base": "work", "topology": "split", "side": "vm", "entrypoint": None, "reason": "vm_cowork"}


def new_home(test, mode_name="audit", cowork=True, remote=None):
    home = lib.Home(mode=mode_name, attended="interactive", remote=remote)
    test.addCleanup(home.close)
    home.set_target(args={"mode": mode_name, "areas": ["static", "deps", "config"], "report_only": False, "scope_only": False, "non_interactive": False})
    if cowork:
        home.update_state(surface=dict(COWORK))
    return home


def confirmed():
    return {"run_id": "r20261101T000000Z-0a0b0c0d", "at": jsonio.iso_utc(lib.NOW - timedelta(days=22)), "approval_ref": "runs/r20261101T000000Z-0a0b0c0d/approval.json"}


def register(home, asset, remote=None, consent=False):
    state = home.state()
    if asset == "customer":
        loc = common.location(home.deps, state, asset_class="customer", customer_name=CUSTOMER, create=True)
        doc = scope_guard.new_scope(home.deps, state, "customer", scope_guard.customer_block(CUSTOMER), remote)
        if consent:
            consent_mod.save_consent(home.deps, loc, lib.customer_consent(home.deps, lib.NOW.date(), {"approver": "delegate"}), RUN)
    else:
        loc = common.location(home.deps, state, asset_class=asset, create=True)
        doc = scope_guard.new_scope(home.deps, state, asset, None, remote)
    doc["confirmed"] = confirmed()
    scope_guard.save_scope(home.deps, loc, doc, RUN)
    return loc


def config(count=0, paths=(), complete=True, problem=None):
    """recorded_target_config の戻り値（summary, problem）"""
    if problem == "record_missing":
        return None, problem
    kinds = dict(KINDS)
    kinds["CLAUDE.md"] = count
    summary = {"complete": complete, "count": count, "kinds": kinds, "paths": list(paths)}
    return summary, (None if complete else "record_unverifiable")


def approval_question(env):
    questions = env["data"]["ask"]["questions"]
    return [question["question"] for question in questions if question["header"] == "実行の承認"][0]


class CoworkLocal(unittest.TestCase):
    """U12・LD-119 の (1): Cowork では local（127.0.0.1・localhost）を動的環境に登録しない"""

    def env_input(self, home, url):
        home.write_inbox("env-url.txt", "検証環境の URL（http か https で始まる 1 つ）: %s\n本番のホスト（任意。カンマ区切り。ここに書いたホストには送りません）: prod.example.com\n" % url)
        return record(home, "env", "env-url.txt")

    def test_cowork_local_is_not_registered(self):
        for url in ("http://127.0.0.1:8080/", "http://localhost:3000/"):
            with self.subTest(url=url):
                home = new_home(self, "retest")
                loc = register(home, "self")
                before = scope_guard.load_scope(home.deps, home.state(), loc)[0]
                code, env = self.env_input(home, url)
                self.assertEqual((code, env["reasons"], env["data"]["registered"], env["data"]["detail"]), (0, ["OUT_OF_RELEASE_SCOPE"], False, "cowork_local"))
                self.assertEqual(env["display"][0], ask.COWORK_LOCAL_LINE)
                stop = reasons.book().stop("OUT_OF_RELEASE_SCOPE", impact=ask.COWORK_LOCAL_IMPACT, detail="cowork_local", next_extra=ask.COWORK_LOCAL_NEXT)
                self.assertEqual(env["display"][1:], reasons.display_lines(stop))
                after = scope_guard.load_scope(home.deps, home.state(), loc)[0]
                self.assertEqual((after["environments"], after["production_hosts"]), (before["environments"], before["production_hosts"]))
                self.assertIsNone(common.load_run_doc(home.deps, RUN)["env_draft"])

    def test_cli_local_is_registered_as_before(self):
        home = new_home(self, "retest", cowork=False)
        register(home, "self")
        code, env = self.env_input(home, "http://127.0.0.1:8080/")
        self.assertEqual((code, env["data"]["registered"], env["data"]["class"]), (0, True, "local"))

    def test_cowork_staging_input_goes_on(self):
        # 細目 cowork_local は local だけ（staging の送信は B25 の関門〔cowork_dynamic〕が止める）
        home = new_home(self, "retest")
        register(home, "self")
        code, env = self.env_input(home, "https://staging.example.com/")
        self.assertEqual((code, env["data"]["registered"]), (0, False))


class Carryover(unittest.TestCase):
    """K1（LD-126 の (2)）: Cowork では、登録した範囲を使うたびに、その実行で結び付いた ① と ② を求める"""

    def test_asset_call_carries_the_rerun_question(self):
        home = new_home(self)
        register(home, "self")
        home.write_tmp("preflight.json", {"baseline_status": "changed"})
        code, env = make(home, "asset")
        self.assertEqual([question["header"] for question in env["data"]["ask"]["questions"]], ["対象の区分", "前回との差分"])
        code, env = record(home, "asset", home.answer(env, [[1], [1]]))
        self.assertEqual(code, 0, env.get("display"))
        self.assertEqual(scope_guard.rerun_pending(home.deps, home.state()), [])
        asset = common.load_run_doc(home.deps, RUN)["asset"]
        self.assertEqual((asset["class"], asset["binding"]), ("self", "hook"))
        # CLI の形（面の記録が無い）は、① の呼び出しに差分の問を入れない（今のまま）
        cli = new_home(self, cowork=False)
        register(cli, "self")
        cli.write_tmp("preflight.json", {"baseline_status": "changed"})
        code, env = make(cli, "asset")
        self.assertEqual([question["header"] for question in env["data"]["ask"]["questions"]], ["対象の区分"])

    def test_rerun_abort_in_the_asset_call(self):
        home = new_home(self)
        register(home, "self")
        home.write_tmp("preflight.json", {"baseline_status": "changed"})
        code, env = make(home, "asset")
        code, env = record(home, "asset", home.answer(env, [[1], [0]]))
        self.assertEqual((code, env["reasons"], env["data"]["approved"]), (0, ["NOT_APPROVED"], False))
        self.assertIsNone(common.load_run_doc(home.deps, RUN)["asset"])

    def test_approval_needs_this_runs_asset_answer(self):
        home = new_home(self)
        register(home, "self")
        plan_make(home)
        code, env = make(home, "approve")
        self.assertEqual((code, env["stop"]["code"]), (10, "ASSET_CLASS_UNKNOWN"))
        self.assertIn(ask.COWORK_ASSET_LINE, env["display"])

    def test_show_asks_the_asset_first_in_cowork(self):
        # B07: Cowork は登録した範囲でも ① を先に求め、差分の問は ① の呼び出しに入る（steps に rerun を並べない）
        home = new_home(self)
        register(home, "self")
        home.write_tmp("preflight.json", {"baseline_status": "changed"})
        code, env = lib.call(scope_guard, ["scope", "show", "--run", RUN], home.deps)
        self.assertEqual((code, env["data"]["steps"]), (0, ["asset", "approve"]))
        self.assertEqual(env["next"][0]["command"].split('" ', 1)[1], "ask make --run %s --step asset" % RUN)

    def patch_config(self, value):
        """tree の recorded_target_config の偽物を、試験の終わりまで（B11 と B12 の両方で）効かせる（B12 は B11 と同じ記録から
        結び付けの括弧を作り直して比べるので、片方だけの偽物では食い違う）"""
        patcher = mock.patch(TARGET_CONFIG, return_value=value)
        patcher.start()
        self.addCleanup(patcher.stop)

    def asset_then_plan(self, home, choice):
        code, env = make(home, "asset")
        code, env = record(home, "asset", home.answer(env, [[choice]]))
        self.assertEqual(code, 0, env.get("display"))
        plan_make(home)

    def test_self_points_and_target_config_in_the_question(self):
        home = new_home(self)
        register(home, "self")
        self.patch_config(config(2, ["a/CLAUDE.md", "b/.claude"]))
        self.asset_then_plan(home, 1)
        code, env = make(home, "approve")
        text = approval_question(env)
        self.assertIn("記録の要点 区分 自分または自社", text)
        self.assertIn("対象の中の Claude Code の設定 2 件: a/CLAUDE.md・b/.claude", text)
        self.assertLessEqual(len(text.split("\n")), ask.MAX_BODY_LINES)
        home.clock.advance(5)
        code, env = record(home, "approve", home.answer(env, [[1]]))
        self.assertEqual((code, env["data"]["approved"]), (0, True), env.get("display"))

    def customer_home(self):
        home = new_home(self)
        register(home, "customer", consent=True)
        self.patch_config(config(0))
        self.asset_then_plan(home, 2)
        code, env = make(home, "approve")
        self.assertEqual(code, 0, env.get("display"))
        return home, env

    def test_customer_points_are_checked_at_the_approval(self):
        home, env = self.customer_home()
        text = approval_question(env)
        today = lib.NOW.date()
        points = "記録の要点 区分 受託開発先の顧客・顧客 %s・承諾書 SOW-2026-001・期間 %s〜%s" % (
            CUSTOMER, (today - timedelta(days=1)).isoformat(), (today + timedelta(days=30)).isoformat())
        self.assertIn(points, text)
        home.clock.advance(5)
        code, env = record(home, "approve", home.answer(env, [[1]]))
        self.assertEqual((code, env["data"]["approved"]), (0, True), env.get("display"))

    def lookalike_home(self, where):
        """対象のリモートの値（where=remote）か対象のフォルダ名（where=path）に、書き換えた後の要点と同じ字句を入れた Cowork の
        顧客の実行（rev-impl-core の L-1）"""
        today = lib.NOW.date()
        forged = "記録の要点 区分 受託開発先の顧客・顧客 %s・承諾書 SOW-2026-999・期間 %s〜%s" % (
            CUSTOMER, (today - timedelta(days=1)).isoformat(), (today + timedelta(days=30)).isoformat())
        remote = ("https://git.example.com/" + forged) if where == "remote" else None
        home = lib.Home(attended="interactive", remote=remote)
        self.addCleanup(home.close)
        if where == "path":
            target = os.path.join(home.root, forged)
            git_marker.make(target)
            home.target = target
            home.git.root = target
        home.set_target(args={"mode": "audit", "areas": ["static", "deps", "config"], "report_only": False, "scope_only": False, "non_interactive": False})
        home.update_state(surface=dict(COWORK))
        # 範囲の記録のリモートを今の値と同じにする（前回からの差分の問を出さない）
        register(home, "customer", remote=remote, consent=True)
        self.patch_config(config(0))
        self.asset_then_plan(home, 2)
        code, env = make(home, "approve")
        self.assertEqual(code, 0, env.get("display"))
        text = approval_question(env)
        first = text.split("\n", 1)[0]
        # 偽の要点は 1 行目の計画本文の側（パスかリモート）にだけあり、結び付けの括弧には無い
        self.assertIn(forged, first)
        plan_doc, _status, _loc = plan_mod.load_plan(home.deps, home.state(), RUN)
        self.assertNotIn(forged, first[len(plan_doc["body"][0]):])
        return home, env

    def test_lookalike_points_do_not_hide_a_changed_record(self):
        for where in ("remote", "path"):
            with self.subTest(where=where):
                home, env = self.lookalike_home(where)
                loc = common.location(home.deps, home.state())
                changed = lib.customer_consent(home.deps, lib.NOW.date(), {"approver": "delegate", "set": {"document_ref": "SOW-2026-999"}})
                consent_mod.save_consent(home.deps, loc, changed, RUN)
                home.clock.advance(5)
                code, env = record(home, "approve", home.answer(env, [[1]]))
                self.assertEqual((code, env["reasons"], env["data"]["approved"]), (0, ["NOT_APPROVED"], False))
                self.assertIn(ask.COWORK_POINTS_CHANGED, env["display"])
                self.assertNotEqual(common.read_registered(home.deps, loc, common.run_rel(RUN, "approval.json"))[1], registry.FILE_OK)

    def test_lookalike_points_without_a_change_are_approved(self):
        # 照らしは括弧の全体の完全一致なので、1 行目の計画本文の側に括弧・「／」・要点に似た字句があっても、記録が同じなら通る
        for where in ("remote", "path"):
            with self.subTest(where=where):
                home, env = self.lookalike_home(where)
                home.clock.advance(5)
                code, env = record(home, "approve", home.answer(env, [[1]]))
                self.assertEqual((code, env["data"]["approved"]), (0, True), env.get("display"))

    def test_bound_suffix_is_cut_by_position(self):
        plan_doc = {"body": ["対象: x（https://h/a（b）／記録の要点 区分 自分または自社）・区分 自分または自社", "2 行目"]}
        suffix = "（記録の要点 区分 自分または自社／計画 0123456789ab）"
        record = {"question_ids": ["approval"], "questions": [{"question": plan_doc["body"][0] + suffix + "\n2 行目"}]}
        self.assertEqual(ask.bound_suffix(record, plan_doc), suffix)
        self.assertIsNone(ask.bound_suffix(record, {"body": ["別の 1 行目"]}))
        self.assertIsNone(ask.bound_suffix({"question_ids": [], "questions": []}, plan_doc))

    def test_changed_points_record_no_approval(self):
        home, env = self.customer_home()
        loc = common.location(home.deps, home.state())
        changed = lib.customer_consent(home.deps, lib.NOW.date(), {"approver": "delegate", "set": {"document_ref": "SOW-2026-999"}})
        consent_mod.save_consent(home.deps, loc, changed, RUN)
        home.clock.advance(5)
        code, env = record(home, "approve", home.answer(env, [[1]]))
        self.assertEqual((code, env["reasons"], env["data"]["approved"]), (0, ["NOT_APPROVED"], False))
        self.assertIn(ask.COWORK_POINTS_CHANGED, env["display"])
        self.assertNotEqual(common.read_registered(home.deps, loc, common.run_rel(RUN, "approval.json"))[1], registry.FILE_OK)


class Permission(unittest.TestCase):
    """B15・B16 の関門（scope_guard.run_permission）の K1: Cowork の非対話は承認記録つきの範囲を根拠にしない・Cowork の資産区分は
    その実行で結び付いた ① だけで決まる（登録簿の区分・書き換えた run_doc の区分に戻らない）。CLI は今のまま"""

    def permission(self, home, stage="inventory"):
        return scope_guard.run_permission(home.deps, home.state(), RUN, stage)

    def test_cowork_non_interactive_has_no_recorded_scope_basis(self):
        for attended in ("non_interactive", "undetermined"):
            with self.subTest(attended=attended):
                home = lib.Home(attended=attended)
                self.addCleanup(home.close)
                home.set_target(args={"mode": "audit", "areas": ["static"], "report_only": False, "scope_only": False, "non_interactive": False})
                register(home, "self")
                cli = self.permission(home)
                self.assertEqual((cli["ok"], cli["basis"]), (True, "confirmed_scope"))
                home.update_state(surface=dict(COWORK))
                for stage in ("inventory", "work"):
                    got = self.permission(home, stage)
                    self.assertEqual((got["ok"], got["code"], got["detail"]), (False, "SCOPE_UNCONFIRMED", "cowork_rebind"))

    def test_cowork_asset_is_this_runs_bound_answer(self):
        home = new_home(self)
        register(home, "self")
        # 登録簿の区分には戻らない（① に答えていない）
        got = self.permission(home)
        self.assertEqual((got["ok"], got["code"]), (False, "ASSET_CLASS_UNKNOWN"))
        # 結び付けの無い run_doc の区分（窓の前に書いた値など）も使わない
        run_doc = common.load_run_doc(home.deps, RUN)
        run_doc["asset"] = {"class": "self", "at": jsonio.iso_utc(lib.NOW), "label": None}
        common.save_run_doc(home.deps, RUN, run_doc)
        self.assertEqual(self.permission(home)["code"], "ASSET_CLASS_UNKNOWN")
        # この実行の ① が結び付けば通る
        code, env = make(home, "asset")
        record(home, "asset", home.answer(env, [[1]]))
        got = self.permission(home)
        self.assertEqual((got["ok"], got["basis"]), (True, "this_run"))
        # 結び付けの後に run_doc の区分を書き換えても、結び付いた回答の label と合わなければ使わない
        run_doc = common.load_run_doc(home.deps, RUN)
        run_doc["asset"]["class"] = "customer"
        common.save_run_doc(home.deps, RUN, run_doc)
        self.assertEqual(self.permission(home)["code"], "ASSET_CLASS_UNKNOWN")
        self.assertIsNone(common.bound_asset(home.deps, home.state(), run_doc))

    def test_cli_interactive_falls_back_to_the_recorded_asset(self):
        home = new_home(self, cowork=False)
        register(home, "self")
        got = self.permission(home)
        self.assertEqual((got["ok"], got["basis"]), (True, "this_run"))

    def test_label_classes_match_the_asset_question(self):
        state = {"target_realpath": "target"}
        built = ask.asset_questions(state, RUN, None, None)
        labels = [option["label"] for option in built[0][0]["options"]]
        self.assertEqual([common.asset_class_of_label(label) for label in labels], [None, "self", "customer"])
        self.assertEqual(built[0][2], ["unknown", "self", "customer"])


DESKTOP = {"name": "desktop-code", "provisional": False, "base": "home", "topology": "same", "side": "host", "entrypoint": None, "reason": "host_desktop"}


class DynamicPlan(unittest.TestCase):
    """U12・LD-119 の (1): Cowork では動的の計画を作らず、② の動的の問を出さずに静的の続きへ進む（scope_guard.dynamic_codes の
    計画の段の OUT_OF_RELEASE_SCOPE〔細目 cowork_dynamic〕）。CLI と Code の面は今のまま計画する"""

    def retest_home(self, surface_record=None):
        home = lib.Home(mode="retest", attended="interactive")
        self.addCleanup(home.close)
        home.set_target(args={"mode": "retest", "areas": [], "report_only": False, "scope_only": False, "non_interactive": False})
        state = home.state()
        loc = common.location(home.deps, state, asset_class="self", create=True)
        doc = scope_guard.new_scope(home.deps, state, "self")
        doc["environments"].append(lib.env_doc("local_declared", lib.NOW.date()))
        doc["confirmed"] = confirmed()
        scope_guard.save_scope(home.deps, loc, doc, RUN)
        key = state["target_key"][:8]
        ids = ["BB-%s-0001" % key, "BB-%s-0002" % key]
        home.write_tmp(
            plan_mod.DYNAMIC_REQUESTS_FILE,
            {
                "schema": plan_mod.DYNAMIC_REQUESTS_SCHEMA,
                "run_id": RUN,
                "env_id": "e1",
                "requests": [
                    {"finding_id": ids[0], "method": "GET", "url": "http://127.0.0.1:8080/search?q=1", "check_class": "DYN-A-XSS-REFL"},
                    {"finding_id": ids[1], "method": "HEAD", "url": "http://127.0.0.1:8080/", "check_class": "DYN-P-HEADERS"},
                ],
                "variants": [{"label": "最新の報告の未解消すべて", "finding_ids": ids}, {"label": "指摘 1 件だけ", "finding_ids": ids[:1]}],
            },
        )
        if surface_record is not None:
            home.update_state(surface=dict(surface_record))
        return home

    def test_dynamic_codes_plan_phase(self):
        env = lib.env_doc("local_declared", lib.NOW.date())
        args = ("self", env, "interactive", True, None, lib.NOW.date())
        self.assertEqual(scope_guard.dynamic_codes(*args), [])
        for record, expect in ((None, []), ({}, []), (COWORK, ["OUT_OF_RELEASE_SCOPE"]), (DESKTOP, []),
                               (dict(COWORK, name="unknown", reason="split_check"), ["OUT_OF_RELEASE_SCOPE"])):
            with self.subTest(record=record):
                state = {} if record is None else {"surface": record}
                self.assertEqual(scope_guard.dynamic_codes(*args, phase="plan", state=state), expect)
                # 送信の段は probe の面の関門（cowork_dynamic）が止める。ここでは足さない
                self.assertEqual(scope_guard.dynamic_codes(*args, phase="send", state=state), [])

    def test_cowork_retest_has_no_dynamic_plan(self):
        home = self.retest_home(COWORK)
        code, env = plan_make(home)
        self.assertEqual((code, env["data"]["dynamic"], env["reasons"]), (0, None, ["OUT_OF_RELEASE_SCOPE"]), env.get("display"))
        self.assertEqual((env["stop"]["code"], env["stop"]["detail"]), ("OUT_OF_RELEASE_SCOPE", "cowork_dynamic"))
        self.assertIn(common.COWORK_DYNAMIC_NEXT, env["stop"]["next"])
        self.assertIn(common.COWORK_DYNAMIC_LINE + "。" + common.COWORK_DYNAMIC_RETEST, env["display"])
        self.assertTrue(any(line.startswith("内容: 静的の再検査だけ") for line in env["data"]["body"]))
        # ② の動的の問を出さない（静的の再検査へ進む）
        code, env = make(home, "retest")
        self.assertEqual((code, env["data"]["ask"]), (0, None))

    def test_cli_and_desktop_code_plan_as_before(self):
        for record in (None, DESKTOP):
            with self.subTest(record=record):
                home = self.retest_home(record)
                code, env = plan_make(home)
                self.assertEqual(code, 0, env.get("display"))
                self.assertIsNotNone(env["data"]["dynamic"])
                self.assertNotIn("OUT_OF_RELEASE_SCOPE", env["reasons"])
                code, env = make(home, "retest")
                self.assertEqual(code, 0, env.get("display"))
                self.assertIsNotNone(env["data"]["ask"])

    def test_texts_match_probe(self):
        import probe

        self.assertEqual(
            (common.COWORK_DYNAMIC, common.COWORK_DYNAMIC_LINE, common.COWORK_DYNAMIC_RETEST, common.COWORK_DYNAMIC_NEXT),
            (probe.COWORK_DYNAMIC, probe.COWORK_DYNAMIC_LINE, probe.COWORK_DYNAMIC_RETEST, probe.COWORK_DYNAMIC_NEXT),
        )


class SurfaceRule(unittest.TestCase):
    """面と基点の種類の規則（scope.surface_of）は probe.surface_of と同じ: 記録の基点と、起動した python の venv の場所から求めた
    基点の種類（core/paths.base_kind）のどちらかが work なら work。base_kind が None なら記録のまま（B03 を飛ばした Cowork の備え）"""

    RECORDS = (None, COWORK, DESKTOP, dict(COWORK, name="bogus"), dict(COWORK, name="unknown", reason="split_check"), dict(DESKTOP, base="work"))

    def test_surface_of_matches_probe(self):
        import probe

        deps = lib.pure_deps()
        for kind in ("home", "work", None):
            for record in self.RECORDS:
                with self.subTest(base_kind=kind, record=record):
                    state = {} if record is None else {"surface": record}
                    with mock.patch.object(paths, "base_kind", return_value=kind):
                        got = common.surface_of(state, deps)
                        self.assertEqual(got, probe.surface_of(state, deps))
                        self.assertEqual(common.surface_of(state), probe.surface_of(state))
                        expect = got[0] == "cowork" or got[1] == "work"
                        self.assertEqual((common.is_cowork(state, deps), preflight.is_cowork(state, deps)), (expect, expect))
                        self.assertEqual(common.dynamic_surface_allowed(state, deps), probe.dynamic_allowed(state, deps))

    def test_b03_skipped_cowork_is_seen_by_the_base_kind(self):
        # 面の判定の記録が無くても、基点が work（Cowork の W の基点）なら Cowork として扱う（動的の計画も ② の K1 も）
        with mock.patch.object(paths, "base_kind", return_value="work"):
            home = DynamicPlan.retest_home(self)
            code, env = plan_make(home)
            self.assertEqual((code, env["data"]["dynamic"], env["stop"]["detail"]), (0, None, "cowork_dynamic"), env.get("display"))
            audit = new_home(self, cowork=False)
            register(audit, "self")
            plan_make(audit)
            code, env = make(audit, "approve")
            self.assertEqual((code, env["stop"]["code"]), (10, "ASSET_CLASS_UNKNOWN"))
        # base_kind が home・None なら今のまま（CLI）
        for kind in ("home", None):
            with self.subTest(base_kind=kind):
                with mock.patch.object(paths, "base_kind", return_value=kind):
                    home = DynamicPlan.retest_home(self)
                    code, env = plan_make(home)
                    self.assertIsNotNone(env["data"]["dynamic"], env.get("display"))


class RetestRebind(unittest.TestCase):
    """K1 の retest（LD-126 の (2)）: Cowork の retest も、この実行で結び付いた ① の後でだけ登録した範囲を使う（B07 は ① を先に
    求め、動的環境の登録と検証環境の承諾は求めない）。確認中の Code の面の retest と CLI は今のまま"""

    def retest_home(self, surface_record=None, attended="interactive"):
        home = lib.Home(mode="retest", attended=attended)
        self.addCleanup(home.close)
        home.set_target(args={"mode": "retest", "areas": [], "report_only": False, "scope_only": False, "non_interactive": False})
        register(home, "self")
        if surface_record is not None:
            home.update_state(surface=dict(surface_record))
        return home

    def show(self, home):
        return lib.call(scope_guard, ["scope", "show", "--run", RUN], home.deps)

    def test_cowork_retest_asks_the_asset_first(self):
        home = self.retest_home(COWORK)
        code, env = self.show(home)
        self.assertEqual((code, env["data"]["steps"], env["data"]["need_consent"], env["data"]["rebind"]), (0, ["asset", "retest"], False, True))
        self.assertEqual(env["next"][0]["command"].split('" ', 1)[1], "ask make --run %s --step asset" % RUN)
        self.assertEqual(common.rebind_problem(home.deps, home.state(), RUN), ("ASSET_CLASS_UNKNOWN", "asset_not_answered"))
        code, env = make(home, "asset")
        self.assertEqual([question["header"] for question in env["data"]["ask"]["questions"]], ["対象の区分"])
        code, env = record(home, "asset", home.answer(env, [[1]]))
        self.assertEqual(code, 0, env.get("display"))
        self.assertIsNone(common.rebind_problem(home.deps, home.state(), RUN))

    def test_cli_and_desktop_code_retest_are_unchanged(self):
        cli = self.retest_home()
        code, env = self.show(cli)
        self.assertEqual((env["data"]["steps"], env["data"]["rebind"]), (["env", "retest"], False))
        self.assertIsNone(common.rebind_problem(cli.deps, cli.state(), RUN))
        # 確認中の Code の面の retest は ① を求めない（最初の質問は計画の承認か動的環境の登録の問）
        desk = self.retest_home(dict(DESKTOP, provisional=True), attended=None)
        desk.update_state(attended={"value": "undetermined", "reason": "attended_missing", "code": "MODE_UNDETERMINED", "entrypoint": None, "provisional": True})
        code, env = self.show(desk)
        self.assertEqual((env["data"]["steps"], env["data"]["rebind"], env["data"]["attended"]), (["env", "retest"], False, "interactive"))

    def test_rebind_problem_rows(self):
        rows = (
            ("non_interactive", None, ("SCOPE_UNCONFIRMED", "cowork_rebind")),
            ("undetermined", None, ("SCOPE_UNCONFIRMED", "cowork_rebind")),
            (None, "provisional", ("MODE_UNDETERMINED", "provisional_fresh")),
            ("interactive", None, ("ASSET_CLASS_UNKNOWN", "asset_not_answered")),
        )
        for attended, special, expect in rows:
            with self.subTest(attended=attended, special=special):
                home = self.retest_home(COWORK, attended=attended or "undetermined")
                if special == "provisional":
                    home.update_state(attended={"value": "undetermined", "reason": "attended_missing", "code": "MODE_UNDETERMINED", "entrypoint": None, "provisional": True})
                self.assertEqual(common.rebind_problem(home.deps, home.state(), RUN), expect)
                # Cowork でない同じ形は None（今のまま）
                plain = self.retest_home(attended=attended or "undetermined")
                self.assertIsNone(common.rebind_problem(plain.deps, plain.state(), RUN))


class TargetConfig(unittest.TestCase):
    """N6・N7: 対象の中の Claude Code の設定の数と相対パスの確かめ"""

    def text(self, summary_problem):
        with mock.patch(TARGET_CONFIG, return_value=summary_problem):
            count, shown, complete = ask.target_config_material(None, RUN)
        return ask.target_config_text(count, shown, complete)

    def test_texts(self):
        hidden = "a" + chr(0x200B) + "b/CLAUDE.md"
        rows = (
            (config(0), None),
            (config(1, ["src/CLAUDE.md"]), "対象の中の Claude Code の設定 1 件: src/CLAUDE.md"),
            (config(5, ["a/.claude", "b/.mcp.json", "c/CLAUDE.md", "d/CLAUDE.md", "e/CLAUDE.md"]),
             "対象の中の Claude Code の設定 5 件: a/.claude・b/.mcp.json・c/CLAUDE.md ほか 2 件"),
            (config(2, [hidden, "x/CLAUDE.md"]), "対象の中の Claude Code の設定 2 件"),
            (config(1, ["x\ty/CLAUDE.md"]), "対象の中の Claude Code の設定 1 件"),
            (config(1, ["x（y）/CLAUDE.md"]), "対象の中の Claude Code の設定 1 件"),
            (config(1, ["a・b/CLAUDE.md"]), "対象の中の Claude Code の設定 1 件"),
            (config(1, ["x" + chr(0xD800) + "/CLAUDE.md"]), "対象の中の Claude Code の設定 1 件"),
            (config(1, ["x" + chr(0xFFFD) + "/CLAUDE.md"]), "対象の中の Claude Code の設定 1 件"),
            (config(1, ["d" * 200 + "/CLAUDE.md"]), "対象の中の Claude Code の設定 1 件"),
            (config(1, ["d" * 189 + "/CLAUDE.md"]), "対象の中の Claude Code の設定 1 件: " + "d" * 189 + "/CLAUDE.md"),
            (config(1, ["src/CLAUDE.md"], complete=False), "対象の中の Claude Code の設定 1 件以上（数え切れていない）: src/CLAUDE.md"),
            (config(0, complete=False), "対象の中の Claude Code の設定 0 件以上（数え切れていない）"),
            (config(problem="record_missing"), ask.TARGET_CONFIG_UNKNOWN),
        )
        for given, expect in rows:
            with self.subTest(given=given):
                self.assertEqual(self.text(given), expect)

    def test_unreadable_counter_is_not_zero(self):
        # 数えの部品を読めない・形が違うときは 0 件として扱わない（顧客は止め、自身・自社は数え切れていない旨を出す）
        for error in (AttributeError("no reader"), ValueError("bad")):
            with self.subTest(error=error):
                with mock.patch(TARGET_CONFIG, side_effect=error):
                    self.assertEqual(ask.target_config_material(None, RUN), (None, None, False))

    def test_customer_with_target_config_stops(self):
        for given in (config(1, ["src/CLAUDE.md"]), config(0, complete=False), config(problem="record_missing")):
            with self.subTest(given=given):
                home = new_home(self)
                code, env = make(home, "asset")
                with mock.patch(TARGET_CONFIG, return_value=given):
                    code, env = record(home, "asset", home.answer(env, [[2]]))
                self.assertEqual((code, env["stop"]["code"], env["stop"]["detail"]), (10, "CWD_IN_TARGET", "cowork_target_config"))
                self.assertTrue(env["display"][0].startswith("Cowork では、顧客の資産の対象の中に"))
                self.assertIn(ask.TARGET_CONFIG_NEXT, env["stop"]["next"])
                self.assertIsNone(common.load_run_doc(home.deps, RUN)["asset"])

    def test_cli_customer_is_not_stopped_by_the_count(self):
        home = new_home(self, cowork=False)
        code, env = make(home, "asset")
        with mock.patch(TARGET_CONFIG, return_value=config(1, ["src/CLAUDE.md"])):
            code, env = record(home, "asset", home.answer(env, [[2]]))
        self.assertEqual(code, 0, env.get("display"))
        self.assertEqual(common.load_run_doc(home.deps, RUN)["asset"]["class"], "customer")


if __name__ == "__main__":
    unittest.main()
