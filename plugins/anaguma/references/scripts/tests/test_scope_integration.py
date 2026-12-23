# 結合の修正の試験（受容の確認〔LD-18・LD-13〕・rerun の順・今のリモート・最初からやり直す案内・承諾の更新・run_permission）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import unittest
from datetime import timedelta

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import scope_testlib as lib  # noqa: E402
import scope as common  # noqa: E402
from core import jsonio, paths, safe_io  # noqa: E402
from scope import ask  # noqa: E402
from scope import consent as consent_mod  # noqa: E402
from scope import plan as plan_mod  # noqa: E402
from scope import scope_guard  # noqa: E402

RUN = lib.RUN_ID
REMOTE = "https://git.example.com/org/repo.git"
HIGH = [("a" * 64, "BB-1a2b3c4d-0001 を受容（期限 2027-01-31）"), ("b" * 64, "BB-1a2b3c4d-0002 を誤検知（期限 2027-02-28）")]
LOWER = ["c" * 64, "d" * 64]


def make(home, step):
    return lib.call(ask, ["ask", "make", "--run", RUN, "--step", step], home.deps)


def record(home, step, inbox):
    return lib.call(ask, ["ask", "record", "--run", RUN, "--step", step, "--inbox", inbox], home.deps)


def plan_make(home):
    return lib.call(plan_mod, ["plan", "make", "--run", RUN], home.deps)


def write_check(home, high=HIGH, lower=LOWER, overflow=0):
    home.write_tmp(
        ask.ACCEPTANCE_CHECK_FILE,
        {
            "schema": "bb.acceptance-check/1",
            "run_id": RUN,
            "candidates": [{"key": key, "label": label, "description": "理由: 社内の補償で受容・承認者の役割: 開発責任者"} for key, label in high],
            "overflow": overflow,
            "lower": list(lower),
        },
    )


def read_answer(home):
    return json.loads(safe_io.read_text(os.path.join(paths.tmp_dir(home.deps, RUN), ask.ACCEPTANCE_ANSWER_FILE)))


def commands(env):
    return [item.get("command", "") for item in env["next"]]


class Base(unittest.TestCase):
    remote = None

    def setUp(self):
        self.home = lib.Home(remote=self.remote)
        self.home.set_target()

    def tearDown(self):
        self.home.close()

    def asset(self, choice, extra=None):
        code, env = make(self.home, "asset")
        selections = [[choice]] + ([extra] if extra is not None else [])
        return record(self.home, "asset", self.home.answer(env, selections))

    def approve_self(self):
        self.asset(1)
        plan_make(self.home)
        code, env = make(self.home, "approve")
        self.home.clock.advance(5)
        return record(self.home, "approve", self.home.answer(env, [[1]]))


class AcceptanceConfirmation(Base):
    def test_asset_asks_high_candidates_and_bundles_lower(self):
        # LD-18: High 以上の新しい受容を 3 件まで。3 件に満たなければ Medium と Low をまとめて採用する選択肢を足す（未分類・未評価は
        # まとめて採用の選択肢に入れず、1 件ずつの候補にする。選択肢の文はそのとおりに書く）
        write_check(self.home)
        code, env = make(self.home, "asset")
        questions = env["data"]["ask"]["questions"]
        self.assertEqual([question["header"] for question in questions], ["対象の区分", "受容の確認"])
        self.assertTrue(questions[1]["multiSelect"])
        self.assertEqual(len(questions[1]["options"]), 3)
        self.assertIn("Medium・Low の新しい受容 2 件", questions[1]["options"][2]["label"])
        self.assertIn("未分類・未評価のものは含みません", questions[1]["options"][2]["description"])
        self.assertNotIn("High 未満", json.dumps(questions[1], ensure_ascii=False))
        code, env = record(self.home, "asset", self.home.answer(env, [[1], [0, 2]]))
        self.assertEqual(code, 0)
        self.assertTrue(any(command.endswith("acceptance check --run " + RUN) for command in commands(env)))
        answer = read_answer(self.home)
        self.assertEqual((answer["mode"], answer["confirmed"], answer["unconfirmed"]), ("interactive", [HIGH[0][0]] + LOWER, [HIGH[1][0]]))
        self.assertEqual(answer["question_hash"], ask.load_issued(self.home.deps, RUN, "asset")["question_hash"])

    def test_only_three_high_candidates_are_offered(self):
        four = HIGH + [("e" * 64, "BB-1a2b3c4d-0003 を受容"), ("f" * 64, "BB-1a2b3c4d-0004 を受容")]
        write_check(self.home, high=four, lower=[], overflow=1)
        code, env = make(self.home, "asset")
        options = env["data"]["ask"]["questions"][1]["options"]
        self.assertEqual(len(options), 3)
        self.assertNotIn("BB-1a2b3c4d-0004", json.dumps(options, ensure_ascii=False))
        record(self.home, "asset", self.home.answer(env, [[1], [0, 1, 2]]))
        answer = read_answer(self.home)
        self.assertEqual(len(answer["confirmed"]), 3)
        self.assertEqual(answer["overflow"], 2)

    def test_rerun_with_only_acceptance(self):
        # 2 回目以降（区分を聞かない実行）は rerun の 1 回で受容を確かめる。差分が無ければ受容の問だけ
        self.approve_self()
        write_check(self.home, high=HIGH[:1], lower=[])
        code, env = make(self.home, "rerun")
        questions = env["data"]["ask"]["questions"]
        self.assertEqual([question["header"] for question in questions], ["受容の確認"])
        self.assertEqual([option["label"] for option in questions[0]["options"]][-1], "どれも採用しない")
        code, env = record(self.home, "rerun", self.home.answer(env, [[0]]))
        self.assertEqual((code, env["data"]["confirmed"]), (0, False))
        self.assertTrue(any(command.endswith("acceptance check --run " + RUN) for command in commands(env)))
        self.assertEqual(read_answer(self.home)["confirmed"], [HIGH[0][0]])

    def test_rerun_without_diffs_or_candidates_asks_nothing(self):
        self.approve_self()
        code, env = make(self.home, "rerun")
        self.assertEqual((code, env["data"]["ask"]), (0, None))

    def test_non_interactive_leaves_all_unconfirmed(self):
        # LD-13: 非対話は質問せず、新しい・変わった受容はすべて未確認の受容
        write_check(self.home)
        self.home.update_state(attended={"value": "non_interactive", "reason": "試験"})
        code, env = make(self.home, "asset")
        self.assertEqual((code, env["reasons"], env["data"]["ask"]), (0, ["NON_INTERACTIVE"], None))
        answer = read_answer(self.home)
        self.assertEqual((answer["mode"], answer["confirmed"], answer["question_hash"]), ("non_interactive", [], None))
        self.assertEqual(sorted(answer["unconfirmed"]), sorted([key for key, _label in HIGH] + LOWER))

    def test_none_option_confirms_nothing(self):
        write_check(self.home, high=HIGH[:1], lower=[])
        code, env = make(self.home, "asset")
        record(self.home, "asset", self.home.answer(env, [[1], [1]]))
        answer = read_answer(self.home)
        self.assertEqual((answer["confirmed"], answer["unconfirmed"]), ([], [HIGH[0][0]]))


class RerunOrder(Base):
    def test_approve_waits_for_rerun(self):
        self.approve_self()
        code, env = make(self.home, "approve")
        self.home.write_tmp("preflight.json", {"baseline_status": "changed"})
        code, blocked = make(self.home, "approve")
        self.assertIsNone(blocked["data"]["ask"])
        self.assertEqual(blocked["data"]["rerun_required"], ["config_changed"])
        self.assertTrue(commands(blocked)[0].endswith("ask make --run %s --step rerun" % RUN))
        # 差分の前に出した ② の質問に答えても、rerun に答えるまでは承認を記録しない
        self.home.clock.advance(2)
        code, out = record(self.home, "approve", self.home.answer(env, [[1]]))
        self.assertEqual((code, out["reasons"], out["data"]["approved"]), (0, ["NOT_APPROVED"], False))
        code, env = make(self.home, "rerun")
        record(self.home, "rerun", self.home.answer(env, [[1]]))
        code, env = make(self.home, "approve")
        self.assertIsNotNone(env["data"]["ask"])

    def test_consent_check_points_to_rerun(self):
        # 顧客の再実行で承諾を入力し直すとき、B09 の受理の next に rerun を足す
        state = self.home.state()
        loc = common.location(self.home.deps, state, asset_class="customer", customer_name="株式会社サンプル", create=True)
        doc = scope_guard.new_scope(self.home.deps, state, "customer", scope_guard.customer_block("株式会社サンプル"), None)
        doc["confirmed"] = {"run_id": RUN, "at": jsonio.iso_utc(lib.NOW), "approval_ref": "runs/x/approval.json"}
        scope_guard.save_scope(self.home.deps, loc, doc, RUN)
        self.home.write_tmp("preflight.json", {"baseline_status": "changed"})
        today = lib.NOW.date()
        self.home.write_inbox(
            "consent-1.txt",
            "顧客名: 株式会社サンプル\n承諾書の識別子: SOW-2026-002\n開始: %s\n終了: %s\n" % ((today - timedelta(days=1)).isoformat(), (today + timedelta(days=30)).isoformat()),
        )
        code, env = lib.call(consent_mod, ["consent", "check", "--run", RUN, "--inbox", "consent-1.txt"], self.home.deps)
        self.assertEqual((code, env["data"]["accepted"], env["data"]["rerun_required"]), (0, True, ["config_changed"]))
        self.assertTrue(commands(env)[0].endswith("ask make --run %s --step rerun" % RUN))


class CurrentRemote(Base):
    remote = REMOTE

    def test_first_question_and_plan_show_git_remote(self):
        code, env = make(self.home, "asset")
        self.assertIn(REMOTE, env["data"]["ask"]["questions"][0]["question"])
        record(self.home, "asset", self.home.answer(env, [[1]]))
        code, env = plan_make(self.home)
        self.assertIn(REMOTE, env["data"]["body"][0])

    def _preflight(self, recorded, current, status):
        self.home.write_tmp("preflight.json", {"remote": {"recorded": recorded, "current": current, "status": status, "reason": None}})

    def test_preflight_record_wins_and_approval_records_it(self):
        # B05 の照合（preflight.json の remote）があれば、その current と status を使う
        other = "https://git.example.com/org/other.git"
        self._preflight(None, other, "match")
        code, env = make(self.home, "asset")
        self.assertIn("org/other.git", env["data"]["ask"]["questions"][0]["question"])
        record(self.home, "asset", self.home.answer(env, [[1]]))
        plan_make(self.home)
        code, env = make(self.home, "approve")
        self.home.clock.advance(5)
        record(self.home, "approve", self.home.answer(env, [[1]]))
        scope_doc, _status, _loc = scope_guard.load_scope(self.home.deps, self.home.state())
        self.assertEqual(scope_doc["target"]["remote"], other)
        self._preflight(other, REMOTE, "changed")
        diffs = scope_guard.scope_diffs(self.home.deps, self.home.state(), scope_doc, None, lib.NOW.date())
        self.assertEqual([diff["kind"] for diff in diffs], ["remote_changed"])
        self.assertEqual([diff["kind"] for diff in scope_guard.rerun_pending(self.home.deps, self.home.state())], ["remote_changed"])
        code, env = plan_make(self.home)
        self.assertIn("範囲の記録（%s）と違う" % other, env["data"]["body"][0])
        self._preflight(other, None, "unknown")
        diffs = scope_guard.scope_diffs(self.home.deps, self.home.state(), scope_doc, None, lib.NOW.date())
        self.assertEqual([diff["kind"] for diff in diffs], ["remote_unknown"])
        self.assertEqual(scope_guard.rerun_pending(self.home.deps, self.home.state()), [])
        code, env = plan_make(self.home)
        self.assertIn("リモートを読めない", env["data"]["body"][0])
        code, env = make(self.home, "approve")
        self.home.clock.advance(5)
        record(self.home, "approve", self.home.answer(env, [[1]]))
        scope_doc, _status, _loc = scope_guard.load_scope(self.home.deps, self.home.state())
        self.assertEqual(scope_doc["target"]["remote"], other)

    def test_remote_rules(self):
        # B05 と同じ扱い: 追加・削除も変更、読めないときは unknown（変更とは数えない）
        self.assertEqual(scope_guard.remote_difference("a", "b", "ok"), "changed")
        self.assertIsNone(scope_guard.remote_difference("a", "a", "ok"))
        self.assertEqual(scope_guard.remote_difference(None, "b", "ok"), "changed")
        self.assertEqual(scope_guard.remote_difference("a", None, "none"), "changed")
        self.assertEqual(scope_guard.remote_difference("a", None, "unavailable"), "unknown")
        self.assertFalse(scope_guard.remote_changed("a", None, "unavailable"))
        self.home.git.remote = None
        self.assertEqual(scope_guard.git_remote(self.home.deps, self.home.target), (None, "none"))
        self.home.git.missing = True
        self.assertEqual(scope_guard.git_remote(self.home.deps, self.home.target), (None, "unavailable"))


class ControlRemote(Base):
    """LD-106 の (11): 範囲の記録の側でも、制御文字（CR・ESC・U+2028 など）を含むリモートは読めないとして扱い、値を ① の質問・
    計画・scope.json のどれにも出さない（① の質問は「リモートを読めない」と示す）。ふつうのリモートは CurrentRemote のまま"""

    MARK = "bb-remote-mark"
    ROWS = (("cr", "https://evil.example/" + MARK + chr(13) + REMOTE),
            ("esc", REMOTE + chr(27) + "[2K" + MARK),
            ("line-separator", REMOTE + chr(0x2028) + MARK))

    def fresh(self, value):
        self.home.close()
        self.home = lib.Home(remote=value)
        self.home.set_target()

    def test_git_remote_rows(self):
        for row_id, value in self.ROWS:
            with self.subTest(id=row_id):
                self.fresh(value)
                self.assertEqual(scope_guard.git_remote(self.home.deps, self.home.target), (None, "unavailable"))
                self.assertEqual(scope_guard.current_remote(self.home.deps, self.home.state()), (None, "unavailable"))

    def test_question_plan_and_scope_do_not_show_the_value(self):
        for row_id, value in self.ROWS:
            with self.subTest(id=row_id):
                self.fresh(value)
                code, env = make(self.home, "asset")
                self.assertIn("リモートを読めない", env["data"]["ask"]["questions"][0]["question"])
                self.assertNotIn(self.MARK, json.dumps(env, ensure_ascii=False))
                record(self.home, "asset", self.home.answer(env, [[1]]))
                code, env = plan_make(self.home)
                self.assertIn("リモートを読めない", env["data"]["body"][0])
                self.assertNotIn(self.MARK, json.dumps(env, ensure_ascii=False))
                code, env = make(self.home, "approve")
                self.assertNotIn(self.MARK, json.dumps(env, ensure_ascii=False))
                self.home.clock.advance(5)
                record(self.home, "approve", self.home.answer(env, [[1]]))
                scope_doc, _status, _loc = scope_guard.load_scope(self.home.deps, self.home.state())
                self.assertIsNone(scope_doc["target"]["remote"])
                self.assertNotIn(self.MARK, json.dumps(scope_doc, ensure_ascii=False))

    def test_preflight_values_are_checked_too(self):
        # B05 の照合（preflight.json）の今の値に制御文字があっても（B05 は書かないが）、範囲の記録の側は読めないとして扱う
        value = REMOTE + chr(27) + self.MARK
        self.home.write_tmp("preflight.json", {"remote": {"recorded": REMOTE, "current": value, "status": "changed", "reason": None}})
        state = self.home.state()
        self.assertEqual(scope_guard.current_remote(self.home.deps, state), (None, "unavailable"))
        self.assertEqual(scope_guard.remote_state(self.home.deps, state, None), (None, REMOTE, "unknown"))


class RestartAndConsentUpdate(Base):
    def test_changed_plan_says_start_over(self):
        self.asset(1)
        plan_make(self.home)
        code, env = make(self.home, "approve")
        self.home.clock.advance(1)
        plan_make(self.home)
        code, env = record(self.home, "approve", self.home.answer(env, [[1]]))
        self.assertIn("最初からやり直してください", env["display"][0])
        self.assertNotIn("plan make", env["display"][0])

    def test_updated_consent_is_shown_and_asked(self):
        # 期限の切れた承諾を更新するとき、計画の 1 行目は新しい承諾を出し、③⑤⑥ を聞いて新しい承諾を記録する
        today = lib.NOW.date()
        state = self.home.state()
        loc = common.location(self.home.deps, state, asset_class="customer", customer_name="株式会社サンプル", create=True)
        old = lib.customer_consent(self.home.deps, today, {"start": -60, "end": -1})
        consent_mod.save_consent(self.home.deps, loc, old, RUN)
        doc = scope_guard.new_scope(self.home.deps, state, "customer", scope_guard.customer_block("株式会社サンプル"), None)
        scope_guard.save_scope(self.home.deps, loc, doc, RUN)
        run_doc = common.load_run_doc(self.home.deps, RUN)
        new_input = lib.customer_input(today, start=0, end=45, ref="SOW-2026-099")
        run_doc["consent_input"] = new_input
        common.save_run_doc(self.home.deps, RUN, run_doc)
        code, env = plan_make(self.home)
        self.assertIn("SOW-2026-099", env["data"]["body"][0])
        self.assertIn(new_input["end"], env["data"]["body"][0])
        self.assertNotIn(old["period"]["end"], env["data"]["body"][0])
        code, env = make(self.home, "approve")
        self.assertEqual(len(env["data"]["ask"]["questions"]), 4)


class RunPermission(Base):
    def test_non_interactive_needs_confirmed_scope(self):
        self.home.update_state(attended={"value": "non_interactive", "reason": "試験"})
        result = scope_guard.run_permission(self.home.deps, self.home.state(), RUN, "inventory")
        self.assertEqual((result["ok"], result["code"]), (False, "SCOPE_UNCONFIRMED"))
        state = self.home.state()
        loc = common.location(self.home.deps, state, asset_class="self", create=True)
        doc = scope_guard.new_scope(self.home.deps, state, "self")
        doc["confirmed"] = {"run_id": RUN, "at": jsonio.iso_utc(lib.NOW), "approval_ref": "runs/x/approval.json"}
        scope_guard.save_scope(self.home.deps, loc, doc, RUN)
        for stage in ("inventory", "work"):
            result = scope_guard.run_permission(self.home.deps, self.home.state(), RUN, stage)
            self.assertEqual((result["ok"], result["basis"]), (True, "confirmed_scope"), stage)

    def test_non_interactive_customer_needs_consent(self):
        self.home.update_state(attended={"value": "non_interactive", "reason": "試験"})
        state = self.home.state()
        loc = common.location(self.home.deps, state, asset_class="customer", customer_name="株式会社サンプル", create=True)
        doc = scope_guard.new_scope(self.home.deps, state, "customer", scope_guard.customer_block("株式会社サンプル"), None)
        doc["confirmed"] = {"run_id": RUN, "at": jsonio.iso_utc(lib.NOW), "approval_ref": "runs/x/approval.json"}
        scope_guard.save_scope(self.home.deps, loc, doc, RUN)
        result = scope_guard.run_permission(self.home.deps, self.home.state(), RUN, "work")
        self.assertEqual((result["ok"], result["code"]), (False, "CONSENT_MISSING"))

    def test_interactive_inventory_then_work(self):
        result = scope_guard.run_permission(self.home.deps, self.home.state(), RUN, "inventory")
        self.assertEqual((result["ok"], result["code"]), (False, "ASSET_CLASS_UNKNOWN"))
        self.asset(1)
        self.assertTrue(scope_guard.run_permission(self.home.deps, self.home.state(), RUN, "inventory")["ok"])
        plan_make(self.home)
        result = scope_guard.run_permission(self.home.deps, self.home.state(), RUN, "work")
        self.assertEqual((result["ok"], result["code"]), (False, "NOT_APPROVED"))
        code, env = make(self.home, "approve")
        self.home.clock.advance(5)
        record(self.home, "approve", self.home.answer(env, [[1]]))
        result = scope_guard.run_permission(self.home.deps, self.home.state(), RUN, "work")
        self.assertEqual((result["ok"], result["basis"]), (True, "this_run"))
        self.home.clock.advance(1)
        plan_make(self.home)
        result = scope_guard.run_permission(self.home.deps, self.home.state(), RUN, "work")
        self.assertEqual((result["ok"], result["detail"]), (False, "approval_plan_mismatch"))

    def test_work_needs_approval_after_plan(self):
        # 承認は計画の作成より後に作られたものだけ（600 秒の期限と used_at は probe 用なので見ない）
        self.asset(1)
        plan_make(self.home)
        state = self.home.state()
        loc, plan, _ps, _approval, _as = scope_guard.load_plan_and_approval(self.home.deps, state, RUN)
        created = jsonio.parse_iso_utc(plan["created_at"])
        approval = {
            "schema": "bb.approval/1",
            "run_id": RUN,
            "plan_hash": plan["plan_hash"],
            "question_hash": "b" * 64,
            "choice": "照会して実行",
            "created_at": jsonio.iso_utc(created - timedelta(seconds=1)),
            "expires_at": jsonio.iso_utc(created - timedelta(seconds=1) + timedelta(seconds=scope_guard.APPROVAL_TTL_S)),
            "used_at": None,
            "permission_mode": None,
            "local_declaration": False,
        }
        common.write_registered(self.home.deps, loc, common.run_rel(RUN, "approval.json"), "approval", approval, RUN)
        result = scope_guard.run_permission(self.home.deps, state, RUN, "work")
        self.assertEqual((result["ok"], result["detail"]), (False, "approval_before_plan"))
        approval["created_at"] = jsonio.iso_utc(created + timedelta(seconds=1))
        approval["expires_at"] = jsonio.iso_utc(created + timedelta(seconds=1 + scope_guard.APPROVAL_TTL_S))
        common.write_registered(self.home.deps, loc, common.run_rel(RUN, "approval.json"), "approval", approval, RUN)
        self.home.clock.advance(3600)
        self.assertTrue(scope_guard.run_permission(self.home.deps, state, RUN, "work")["ok"])

    def test_work_checks_recorded_customer_consent(self):
        # ② の後（B16・B17）の顧客は、記録した承諾が開始の条件を満たすこと（入力の期間だけでは足りない）
        today = lib.NOW.date()
        self.asset(2)
        run_doc = common.load_run_doc(self.home.deps, RUN)
        run_doc["consent_input"] = lib.customer_input(today, start=-1, end=30)
        common.save_run_doc(self.home.deps, RUN, run_doc)
        common.location(self.home.deps, self.home.state(), asset_class="customer", customer_name="株式会社サンプル", create=True)
        plan_make(self.home)
        code, env = make(self.home, "approve")
        self.home.clock.advance(5)
        record(self.home, "approve", self.home.answer(env, [[1], [2], [0, 1, 2], [1]]))
        state = self.home.state()
        self.assertTrue(scope_guard.run_permission(self.home.deps, state, RUN, "work")["ok"])
        self.home.clock.advance(31 * 86400)
        result = scope_guard.run_permission(self.home.deps, state, RUN, "work")
        self.assertEqual((result["ok"], result["code"]), (False, "CONSENT_EXPIRED"))

    def test_interactive_customer_input_period(self):
        self.asset(2)
        result = scope_guard.run_permission(self.home.deps, self.home.state(), RUN, "inventory")
        self.assertEqual((result["ok"], result["code"]), (False, "CONSENT_MISSING"))
        run_doc = common.load_run_doc(self.home.deps, RUN)
        run_doc["consent_input"] = lib.customer_input(lib.NOW.date(), start=-1, end=2)
        common.save_run_doc(self.home.deps, RUN, run_doc)
        self.assertTrue(scope_guard.run_permission(self.home.deps, self.home.state(), RUN, "inventory")["ok"])
        self.home.clock.advance(3 * 86400)
        result = scope_guard.run_permission(self.home.deps, self.home.state(), RUN, "inventory")
        self.assertEqual((result["ok"], result["code"]), (False, "CONSENT_EXPIRED"))
        with self.assertRaises(ValueError):
            scope_guard.run_permission(self.home.deps, self.home.state(), RUN, "send")


class SameTime(Base):
    # 「計画より後」は created_at が記録の形（ミリ秒）で厳密に後。ミリ秒まで同じ時刻は後とみなさない
    # （check_approval・run_permission・B12 の記録の 3 か所で同じ扱い。試験は注入した時計を進めて決める）

    def _write_approval(self, created):
        state = self.home.state()
        loc, plan, _ps, _approval, _as = scope_guard.load_plan_and_approval(self.home.deps, state, RUN)
        approval = {
            "schema": "bb.approval/1",
            "run_id": RUN,
            "plan_hash": plan["plan_hash"],
            "question_hash": "b" * 64,
            "choice": "実施する（試験）",
            "created_at": jsonio.iso_utc(created),
            "expires_at": jsonio.iso_utc(created + timedelta(seconds=scope_guard.APPROVAL_TTL_S)),
            "used_at": None,
            "permission_mode": None,
            "local_declaration": False,
        }
        common.write_registered(self.home.deps, loc, common.run_rel(RUN, "approval.json"), "approval", approval, RUN)
        return jsonio.parse_iso_utc(plan["created_at"])

    def test_after_plan_rule(self):
        plan_doc = {"created_at": jsonio.iso_utc(lib.NOW)}
        for offset, expected in ((-1, False), (0, False), (0.0004, False), (0.001, True), (5, True)):
            with self.subTest(offset=offset):
                deps = self.home.deps.replace(now=lib.Clock(lib.NOW + timedelta(seconds=offset)))
                self.assertEqual(ask._after_plan(deps, plan_doc), expected)
        for broken in ({}, {"created_at": None}, {"created_at": "2026-11-23T03:00:00Z"}):
            with self.subTest(broken=broken):
                self.assertFalse(ask._after_plan(self.home.deps, broken))

    def test_approval_at_plan_time_is_not_recorded(self):
        # 時計を進めずに（または同じミリ秒の中で）承認すると、記録せず最初からやり直す案内を出す
        for offset in (0, 0.0004):
            with self.subTest(offset=offset):
                home = lib.Home()
                self.addCleanup(home.close)
                home.set_target()
                code, env = make(home, "asset")
                record(home, "asset", home.answer(env, [[1]]))
                plan_make(home)
                code, env = make(home, "approve")
                home.clock.advance(offset)
                code, env = record(home, "approve", home.answer(env, [[1]]))
                self.assertEqual((code, env["reasons"], env["data"]["approved"]), (0, ["NOT_APPROVED"], False))
                # 止めるときは理由コードの停止（stop）を必ず返す（None にしない）
                stop = env["stop"]
                self.assertEqual((stop["code"], stop["impact"]), ("NOT_APPROVED", ask.SAME_TIME_IMPACT))
                self.assertEqual(env["display"], [ask.RESTART_SAME_TIME, "何が起きたか: " + stop["what"], "影響: " + stop["impact"],
                                                  "次の手段: " + stop["next"]])
                self.assertTrue(env["next"][0]["command"].endswith("session end --run " + RUN))
                _loc, _plan, _ps, approval, _as = scope_guard.load_plan_and_approval(home.deps, home.state(), RUN)
                self.assertIsNone(approval)
                scope_doc, _status, _l = scope_guard.load_scope(home.deps, home.state())
                self.assertIsNone(scope_doc["confirmed"])
                self.assertFalse(scope_guard.run_permission(home.deps, home.state(), RUN, "work")["ok"])

    def test_approval_one_millisecond_after_plan(self):
        self.asset(1)
        plan_make(self.home)
        code, env = make(self.home, "approve")
        self.home.clock.advance(0.001)
        code, env = record(self.home, "approve", self.home.answer(env, [[1]]))
        self.assertEqual((code, env["data"]["approved"]), (0, True))
        self.assertTrue(scope_guard.run_permission(self.home.deps, self.home.state(), RUN, "work")["ok"])

    def test_run_permission_equal_time(self):
        self.asset(1)
        plan_make(self.home)
        planned = self._write_approval(lib.NOW)
        self.assertEqual(planned, lib.NOW)
        result = scope_guard.run_permission(self.home.deps, self.home.state(), RUN, "work")
        self.assertEqual((result["ok"], result["code"], result["detail"]), (False, "NOT_APPROVED", "approval_before_plan"))
        self._write_approval(lib.NOW + timedelta(seconds=0.0004))
        result = scope_guard.run_permission(self.home.deps, self.home.state(), RUN, "work")
        self.assertEqual(result["detail"], "approval_before_plan")
        self._write_approval(lib.NOW + timedelta(seconds=0.001))
        self.assertTrue(scope_guard.run_permission(self.home.deps, self.home.state(), RUN, "work")["ok"])


class LocationGuard(Base):
    def test_state_and_registry_data_root_must_agree(self):
        # B05 が決めた保存先（state）と登録簿の固定した保存先が違えば書かない（LD-40。固定し直しの前の古い場所に書かない）
        from core import BBError

        state = self.home.state()
        common.location(self.home.deps, state, asset_class="self", create=True)
        other = os.path.join(self.home.root, "other", ".claude", ".local", "plugins", "anaguma")
        os.makedirs(other)
        moved = self.home.update_state(data_root=safe_io.to_slash(other))
        with self.assertRaises(BBError) as caught:
            common.location(self.home.deps, moved)
        self.assertEqual(caught.exception.exit_code, 12)
        self.home.update_state(data_root=state["data_root"])
        self.assertIsNotNone(common.location(self.home.deps, self.home.state()))


if __name__ == "__main__":
    unittest.main()
