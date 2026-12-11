# B07 の質問の場面（scope show の steps・need_consent・next）と、その場面から承認の記録までの通し（AC-08・AC-09 の L1）
# - 表（ac08_scope_steps.json）: retest で範囲が未登録・登録簿と一致しない → asset だけ（retest と env の場面を出さない）、
#   記録済みの顧客の承諾が期間内 → approve だけ、期限切れ・記録なし → 承諾の入力要求（scope-only でも同じ）
# - scope-only（mode=scope の計画・「登録する」の選択肢・承諾と範囲の記録）・記録済みの承諾での 2 回目（② の 1 問だけ）・
#   期限切れの承諾の記録し直し・rerun の問の中止（承認を記録しない）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest
from datetime import timedelta

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import scope_testlib as lib  # noqa: E402
import scope as common  # noqa: E402
from core import jsonio, registry, safe_io  # noqa: E402
from scope import ask  # noqa: E402
from scope import consent as consent_mod  # noqa: E402
from scope import plan as plan_mod  # noqa: E402
from scope import scope_guard  # noqa: E402

RUN = lib.RUN_ID
TABLE = "ac08_scope_steps.json"
CUSTOMER = "株式会社サンプル"
SUFFIX = "#" + RUN[-4:]


def make(home, step):
    return lib.call(ask, ["ask", "make", "--run", RUN, "--step", step], home.deps)


def record(home, step, inbox):
    return lib.call(ask, ["ask", "record", "--run", RUN, "--step", step, "--inbox", inbox], home.deps)


def show(home):
    return lib.call(scope_guard, ["scope", "show", "--run", RUN], home.deps)


def plan_make(home):
    return lib.call(plan_mod, ["plan", "make", "--run", RUN], home.deps)


def rests(envelope):
    """next の Bash の命令の REST（ENTRY の後ろ）の並び"""
    return [item["command"].split('" ', 1)[1] for item in envelope["next"] if item.get("tool") == "Bash"]


def args_of(mode, scope_only=False):
    return {"mode": mode, "areas": [] if scope_only else ["static", "deps", "config"], "report_only": False, "scope_only": scope_only, "non_interactive": False}


def new_home(test, mode="audit", attended="interactive", scope_only=False):
    home = lib.Home(mode=mode, attended=attended)
    test.addCleanup(home.close)
    home.set_target(args=args_of(mode, scope_only))
    return home


def confirmed():
    return {"run_id": "r20261101T000000Z-0a0b0c0d", "at": jsonio.iso_utc(lib.NOW - timedelta(days=22)), "approval_ref": "runs/r20261101T000000Z-0a0b0c0d/approval.json"}


def register(home, asset, consent=None):
    """前の実行で確認済みの範囲（と顧客の承諾の記録）を置く。consent は valid・expired・missing"""
    state = home.state()
    today = lib.NOW.date()
    if asset == "customer":
        loc = common.location(home.deps, state, asset_class="customer", customer_name=CUSTOMER, create=True)
        doc = scope_guard.new_scope(home.deps, state, "customer", scope_guard.customer_block(CUSTOMER), None)
        spec = {"valid": {"approver": "delegate"}, "expired": {"start": -60, "end": -1}}.get(consent)
        if spec is not None:
            consent_mod.save_consent(home.deps, loc, lib.customer_consent(home.deps, today, spec), RUN)
    else:
        loc = common.location(home.deps, state, asset_class=asset, create=True)
        doc = scope_guard.new_scope(home.deps, state, asset)
    doc["confirmed"] = confirmed()
    scope_guard.save_scope(home.deps, loc, doc, RUN)
    return loc


def consent_input(home, ref="SOW-2026-001", start=-1, end=30):
    """顧客の承諾の入力要求（B08）に返事を書き、B09 に受け付けさせる"""
    code, env = lib.call(consent_mod, ["consent", "template", "--run", RUN], home.deps)
    if (code, env["data"]["kind"]) != (0, "customer"):
        raise AssertionError(env)
    today = lib.NOW.date()
    home.write_inbox(
        env["data"]["inbox_name"],
        "顧客名（組織名）: %s\n承諾書の識別子（契約書番号・メールの件名とスレッド ID・チケット番号など）: %s\n開始（YYYY-MM-DD）: %s\n終了（YYYY-MM-DD）: %s\n"
        % (CUSTOMER, ref, (today + timedelta(days=start)).isoformat(), (today + timedelta(days=end)).isoformat()),
    )
    return lib.call(consent_mod, ["consent", "check", "--run", RUN, "--inbox", env["data"]["inbox_name"]], home.deps)


def approval_status(home):
    loc = common.location(home.deps, home.state())
    return common.read_registered(home.deps, loc, common.run_rel(RUN, "approval.json"))[1]


class ShowSteps(unittest.TestCase):
    """B07 の steps・need_consent・next（retest の未登録は asset だけ。顧客の承諾が足りなければ承諾の入力要求）"""

    def test_ac08_show_steps_rows(self):
        for row in lib.load_table(TABLE)["rows"]:
            spec, expect = row["input"], row["expect"]
            with self.subTest(id=row["id"]):
                home = new_home(self, spec["mode"], spec.get("attended", "interactive"), spec.get("scope_only", False))
                if spec["scope"] in ("self", "customer"):
                    register(home, spec["scope"], spec.get("consent"))
                elif spec["scope"] == "mismatch":
                    loc = register(home, "self")
                    # 登録簿のハッシュと合わない中身に置き換える（INV-49。記録を使わない）
                    safe_io.write_bytes(loc.path(scope_guard.SCOPE_REL), b'{"schema": "bb.scope/1"}\n', home.roots)
                code, env = show(home)
                self.assertEqual(code, 0)
                self.assertEqual((env["data"]["steps"], env["data"]["need_consent"]), (expect["steps"], expect["need_consent"]))
                self.assertEqual(rests(env), [rest.replace("<R>", RUN) for rest in expect["next"]])
                if "display0" in expect:
                    self.assertEqual(env["display"][0], expect["display0"])
                if "diffs" in expect:
                    self.assertEqual([diff["kind"] for diff in env["data"]["diffs"]], expect["diffs"])
                if spec["mode"] == "retest":
                    # 範囲が無いうちは動的環境の登録（env）と計画の承認（retest）の場面を出さない
                    self.assertNotIn("env", env["data"]["steps"])
                    self.assertNotIn("retest", env["data"]["steps"])


class ScopeOnlyRegistration(unittest.TestCase):
    """scope-only は mode=scope の計画を作り、② の肯定の選択肢は「登録する」だけ。照会・診断の承認を記録しない"""

    def test_ac09_customer_registers_consent_and_scope(self):
        home = new_home(self, scope_only=True)
        code, env = show(home)
        self.assertEqual((env["data"]["steps"], rests(env)), (["asset", "approve"], ["ask make --run %s --step asset" % RUN]))
        code, env = make(home, "asset")
        code, env = record(home, "asset", home.answer(env, [[2]]))
        self.assertEqual((code, env["data"]["asset_class"]), (0, "customer"))
        self.assertEqual(rests(env), ["consent template --run " + RUN])
        code, env = consent_input(home)
        self.assertEqual((code, env["data"]["accepted"]), (0, True))
        code, env = plan_make(home)
        self.assertEqual(code, 0)
        body = env["data"]["body"]
        self.assertEqual(body[1:4], ["登録の内容: 資産区分・承諾の記録・動的環境 0 件（範囲の登録だけで、診断はしない）", "所有確認: なし", "外部照会: なし（範囲の登録だけ）"])
        plan_doc, status, _loc = plan_mod.load_plan(home.deps, home.state(), RUN)
        self.assertEqual((status, plan_doc["mode"], plan_doc["intel"]["query"], plan_doc["dynamic"]), (registry.FILE_OK, "scope", False, None))
        code, env = make(home, "approve")
        questions = env["data"]["ask"]["questions"]
        self.assertEqual([question["header"] for question in questions], ["承諾者", "承諾書の範囲", "契約の確認", "実行の承認"])
        self.assertEqual([option["label"] for option in questions[3]["options"]], ["中止", "登録する（%s）" % SUFFIX])
        home.clock.advance(10)
        code, env = record(home, "approve", home.answer(env, [[2], [2], [0, 1, 2], [1]]))
        self.assertEqual((code, env["data"]["approved"], env["data"]["choice"], env["data"]["intel_preapproval"]), (0, True, "run_without_intel", False))
        self.assertEqual(env["display"][0], "承認を記録しました（登録する（%s））" % SUFFIX)
        loc = common.location(home.deps, home.state())
        consent_doc, status = consent_mod.load_consent(home.deps, loc)
        self.assertEqual((status, consent_doc["approver_role"]), (registry.FILE_OK, "delegate"))
        self.assertEqual(consent_mod.gate_codes("customer", consent_doc, lib.NOW.date()), [])
        scope_doc, status, _loc = scope_guard.load_scope(home.deps, home.state())
        self.assertEqual((status, scope_doc["asset_class"], scope_doc["customer"]["name"]), (registry.FILE_OK, "customer", CUSTOMER))
        self.assertEqual((scope_doc["confirmed"]["run_id"], scope_doc["intel_preapproval"], scope_doc["environments"]), (RUN, None, []))
        self.assertEqual(approval_status(home), registry.FILE_OK)

    def test_ac08_self_registers_with_one_question(self):
        home = new_home(self, scope_only=True)
        code, env = make(home, "asset")
        record(home, "asset", home.answer(env, [[1]]))
        code, env = plan_make(home)
        plan_doc, _status, _loc = plan_mod.load_plan(home.deps, home.state(), RUN)
        self.assertEqual(plan_doc["mode"], "scope")
        code, env = make(home, "approve")
        questions = env["data"]["ask"]["questions"]
        self.assertEqual([question["header"] for question in questions], ["実行の承認"])
        self.assertEqual([option["label"] for option in questions[0]["options"]], ["中止", "登録する（%s）" % SUFFIX])
        home.clock.advance(5)
        code, env = record(home, "approve", home.answer(env, [[1]]))
        self.assertEqual((code, env["data"]["approved"]), (0, True))
        scope_doc, _status, loc = scope_guard.load_scope(home.deps, home.state())
        self.assertEqual((scope_doc["asset_class"], scope_doc["confirmed"]["run_id"]), ("self", RUN))
        self.assertEqual(consent_mod.load_consent(home.deps, loc), (None, registry.FILE_MISSING))


class RecordedConsent(unittest.TestCase):
    """記録済みの顧客の承諾が期間内で差分が無い 2 回目の audit は、① と入力要求を出さず ② の 1 問だけ。承諾の記録を書き換えない"""

    def test_ac09_recorded_consent_asks_only_the_approval(self):
        home = new_home(self)
        loc = register(home, "customer", "valid")
        before = safe_io.read_text(loc.path(consent_mod.CONSENT_REL))
        recorded, _status = consent_mod.load_consent(home.deps, loc)
        code, env = show(home)
        self.assertEqual((env["data"]["steps"], env["data"]["need_consent"], env["next"]), (["approve"], False, []))
        home.write_intel(public=3, excluded=1)
        plan_make(home)
        code, env = make(home, "approve")
        questions = env["data"]["ask"]["questions"]
        self.assertEqual([question["header"] for question in questions], ["実行の承認"])
        labels = [option["label"] for option in questions[0]["options"]]
        self.assertEqual(labels[0], "中止")
        self.assertTrue(labels[1].startswith("照会して実行"))
        self.assertTrue(labels[2].startswith("照会せず実行"))
        home.clock.advance(5)
        code, env = record(home, "approve", home.answer(env, [[2]]))
        self.assertEqual((code, env["data"]["approved"], env["data"]["choice"], env["data"]["intel_preapproval"]), (0, True, "run_without_intel", False))
        after, status = consent_mod.load_consent(home.deps, common.location(home.deps, home.state()))
        self.assertEqual((status, after), (registry.FILE_OK, recorded))
        self.assertEqual(safe_io.read_text(loc.path(consent_mod.CONSENT_REL)), before)
        scope_doc, _status, _loc = scope_guard.load_scope(home.deps, home.state())
        self.assertEqual((scope_doc["confirmed"]["run_id"], scope_doc["intel_preapproval"]), (RUN, None))


class ConsentRenewal(unittest.TestCase):
    """期限が切れた顧客の承諾を scope-only で記録し直す（B07 の next が承諾の入力要求・③⑤⑥ と ② の 4 問・新しい承諾の記録）"""

    def test_ac09_expired_consent_is_recorded_again(self):
        home = new_home(self, scope_only=True)
        register(home, "customer", "expired")
        code, env = show(home)
        self.assertEqual((env["data"]["steps"], env["data"]["need_consent"]), (["approve"], True))
        self.assertEqual(rests(env), ["consent template --run " + RUN])
        code, env = consent_input(home, ref="SOW-2026-099", start=0, end=60)
        self.assertEqual((code, env["data"]["accepted"]), (0, True))
        code, env = plan_make(home)
        self.assertIn("SOW-2026-099", env["data"]["body"][0])
        plan_doc, _status, _loc = plan_mod.load_plan(home.deps, home.state(), RUN)
        self.assertEqual(plan_doc["mode"], "scope")
        code, env = make(home, "approve")
        self.assertEqual([question["header"] for question in env["data"]["ask"]["questions"]], ["承諾者", "承諾書の範囲", "契約の確認", "実行の承認"])
        home.clock.advance(10)
        code, env = record(home, "approve", home.answer(env, [[1], [2], [0, 1], [1]]))
        self.assertEqual((code, env["data"]["approved"]), (0, True))
        self.assertIn(consent_mod.warning_line(["契約終了時の返却と削除"]), env["display"])
        consent_doc, status = consent_mod.load_consent(home.deps, common.location(home.deps, home.state()))
        today = lib.NOW.date()
        self.assertEqual((status, consent_doc["document_ref"]), (registry.FILE_OK, "SOW-2026-099"))
        self.assertEqual(consent_doc["period"]["end"], (today + timedelta(days=60)).isoformat())
        self.assertEqual(consent_mod.gate_codes("customer", consent_doc, today), [])


class RerunAbort(unittest.TestCase):
    """rerun の問で「中止」を選ぶと NOT_APPROVED で終え、② の承認に進めない（承認を記録しない）"""

    def test_ac08_rerun_abort_records_no_approval(self):
        home = new_home(self)
        register(home, "self")
        home.write_tmp("preflight.json", {"baseline_status": "changed"})
        code, env = show(home)
        self.assertEqual(env["data"]["steps"], ["rerun", "approve"])
        code, env = make(home, "rerun")
        self.assertEqual(env["data"]["ask"]["questions"][0]["options"][0]["label"], "中止")
        code, env = record(home, "rerun", home.answer(env, [[0]]))
        self.assertEqual((code, env["reasons"], env["data"]["approved"]), (0, ["NOT_APPROVED"], False))
        self.assertEqual(rests(env), ["session end --run " + RUN])
        self.assertEqual([diff["kind"] for diff in scope_guard.rerun_pending(home.deps, home.state())], ["config_changed"])
        plan_make(home)
        code, env = make(home, "approve")
        self.assertEqual((env["data"]["ask"], env["data"]["rerun_required"]), (None, ["config_changed"]))
        self.assertEqual(approval_status(home), registry.FILE_MISSING)
        result = scope_guard.run_permission(home.deps, home.state(), RUN, "work")
        self.assertEqual((result["ok"], result["code"]), (False, "NOT_APPROVED"))


if __name__ == "__main__":
    unittest.main()
