# 範囲の確定から承認までの流れ（3.4 の audit・retest・動的環境の登録。B07・B08・B09・B11・B12・B14）
# AC-08（承認の束縛・非対話は承認なし）・AC-09（顧客の ③⑤⑥）・5.5（質問の形と回答の照合）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import re
import unittest
from datetime import timedelta

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import scope_testlib as lib  # noqa: E402
import scope as common  # noqa: E402
from core import fixedtext, jsonio, names, outputs, paths, reasons, registry, safe_io, window  # noqa: E402
from probe import probe_net  # noqa: E402
from scope import ask  # noqa: E402
from scope import consent as consent_mod  # noqa: E402
from scope import plan as plan_mod  # noqa: E402
from scope import scope_guard  # noqa: E402

RUN = lib.RUN_ID
# B24 が作る反射の確認の値（目印 bb + 16 桁の 16 進と < " ' >）を百分率符号化した形（計画は要求の形の不変条件でこの形だけを通す）
XSS_VALUE = lib.active_value("DYN-A-XSS-REFL")
SAFE_FIRST = ("unknown", "abort", "no_or_unknown", "passive_only", "outsourced_ops", "ai", "accept:k1", "none")
# 利用者に見える問の文・選択肢に丸数字を振らない（条件で出ない問があり、画面の番号が飛ぶため。問は見出しで区別する）
CIRCLED = re.compile("[①-⑳]")


def make(home, step):
    return lib.call(ask, ["ask", "make", "--run", RUN, "--step", step], home.deps)


def record(home, step, inbox):
    return lib.call(ask, ["ask", "record", "--run", RUN, "--step", step, "--inbox", inbox], home.deps)


def plan_make(home):
    return lib.call(plan_mod, ["plan", "make", "--run", RUN], home.deps)


def show(home):
    return lib.call(scope_guard, ["scope", "show", "--run", RUN], home.deps)


def open_window(home, sid="sess-scope-1"):
    """フックを確認した実行の診断区間を始める（入口〔dispatch〕を通す試験の準備。B03 の合格と同じ印と state.session_id）"""
    deps = home.deps
    venv = {"python": "C:/v/Scripts/python.exe", "pyvenv_cfg": "C:/v/pyvenv.cfg", "pyvenv_cfg_sha256": "a" * 64}
    work = {
        "root": safe_io.to_slash(paths.work_dir(deps, RUN)),
        "inbox": safe_io.to_slash(paths.inbox_dir(deps, RUN)),
        "workspace": safe_io.to_slash(paths.workspace_dir(deps, RUN)),
    }
    capability = {"deny_effective": True, "permission_mode": "default", "agent_context": "main", "canary_at": None}
    window.create_window(deps, sid, RUN, home.state()["mode"], venv, "C:/p/references/scripts/entry/bb.sh", work, capability)
    home.update_state(session_id=sid)


def check_question_shape(test, envelope, run_id=RUN):
    """5.5: 4 問以内・各 2〜3 択・header 12 字以内・先頭は安全側・「今後は確認しない」なし・肯定の label に run の末尾 4 桁"""
    questions = envelope["data"]["ask"]["questions"]
    issued = ask.load_issued(envelope_deps[0], run_id, envelope["data"]["step"])
    test.assertLessEqual(len(questions), ask.MAX_QUESTIONS)
    # 同じ呼び出しの問は見出しで区別する（番号を振らない）
    headers = [question["header"] for question in questions]
    test.assertEqual(len(headers), len(set(headers)), headers)
    mark = ask._suffix(run_id)
    for index, question in enumerate(questions):
        test.assertLessEqual(len(question["header"]), 12)
        test.assertTrue(2 <= len(question["options"]) <= ask.MAX_OPTIONS)
        test.assertLessEqual(len(question["question"].split("\n")), ask.MAX_BODY_LINES)
        test.assertIsNone(CIRCLED.search(question["question"]), question["question"])
        codes = issued["option_codes"][index]
        if not question["multiSelect"]:
            test.assertIn(codes[0], SAFE_FIRST)
        for option in question["options"]:
            test.assertNotIn("今後は確認しない", option["label"] + option["description"])
            test.assertIsNone(CIRCLED.search(option["label"] + option["description"]), option)
            # label の末尾の実行の印（#xxxx）は、その選択肢の説明で何かを示す
            if mark in option["label"]:
                test.assertTrue(option["description"].endswith(ask.MARK_NOTE % mark), option["description"])
    test.assertEqual(issued["question_hash"], jsonio.sha256_obj(questions))


envelope_deps = []


class Base(unittest.TestCase):
    mode = "audit"

    def setUp(self):
        self.home = lib.Home(mode=self.mode)
        self.home.set_target()
        envelope_deps[:] = [self.home.deps]

    def tearDown(self):
        self.home.close()

    def asset(self, choice):
        code, env = make(self.home, "asset")
        self.assertEqual(code, 0)
        check_question_shape(self, env)
        return record(self.home, "asset", self.home.answer(env, [[choice]]))


class SelfAudit(Base):
    def test_first_run_asset_plan_approve(self):
        code, env = show(self.home)
        self.assertEqual((code, env["data"]["steps"], env["data"]["scope_status"]), (0, ["asset", "approve"], registry.FILE_MISSING))
        self.assertTrue(env["next"][0]["command"].endswith("ask make --run %s --step asset" % RUN))
        code, env = self.asset(1)
        self.assertEqual((code, env["data"]["asset_class"]), (0, "self"))
        scope_doc, status, loc = scope_guard.load_scope(self.home.deps, self.home.state())
        self.assertEqual((status, scope_doc["asset_class"], scope_doc["confirmed"]), (registry.FILE_OK, "self", None))
        self.home.write_intel(public=3, excluded=1)
        code, env = plan_make(self.home)
        self.assertEqual(code, 0)
        body = env["data"]["body"]
        self.assertEqual(len(body), 8)
        self.assertIn("公開パッケージ 3 件の名前と版を api.osv.dev・www.cisa.gov・api.first.org へ送る", body[3])
        self.assertTrue(body[6].startswith("検査の状態: フック有効・権限モード"))
        self.assertEqual(body[7], fixedtext.get("FT-B1"))
        plan_doc, status, _loc = plan_mod.load_plan(self.home.deps, self.home.state(), RUN)
        self.assertEqual((status, plan_doc["plan_hash"]), (registry.FILE_OK, env["data"]["plan_hash"]))
        self.assertEqual(plan_doc["plan_hash"], common.plan_digest(plan_doc))
        code, env = make(self.home, "approve")
        self.assertEqual(code, 0)
        check_question_shape(self, env)
        options = env["data"]["ask"]["questions"][0]["options"]
        self.assertEqual(options[0]["label"], "中止")
        self.assertIn("#3c4d", options[1]["label"])
        self.assertIn("3 宛先へ 3 件", options[1]["label"])
        self.home.clock.advance(20)
        code, env = record(self.home, "approve", self.home.answer(env, [[1]]))
        self.assertEqual((code, env["data"]["approved"], env["data"]["intel_preapproval"]), (0, True, True))
        scope_doc, status, loc = scope_guard.load_scope(self.home.deps, self.home.state())
        self.assertEqual(scope_doc["confirmed"]["run_id"], RUN)
        self.assertEqual(scope_doc["intel_preapproval"]["run_id"], RUN)
        approval, status = common.read_registered(self.home.deps, loc, common.run_rel(RUN, "approval.json"))
        self.assertEqual(status, registry.FILE_OK)
        ok, detail = scope_guard.check_approval(approval, plan_doc, RUN, plan_doc["target_key"], self.home.clock())
        self.assertEqual((ok, detail), (True, None))
        copy_path = loc.path(common.run_rel(RUN, "ask-approve.json"))
        self.assertIsNotNone(json.loads(safe_io.read_text(copy_path))["used_at"])
        self._assert_logged(loc, "answer_recorded", options[1]["description"])

    def _assert_logged(self, loc, name, text):
        try:
            from runlog import run_log  # noqa: F401
        except ImportError:
            return
        path = loc.path(common.run_rel(RUN, "runlog.jsonl"))
        rows = [json.loads(line) for line in safe_io.read_text(path).splitlines()]
        events = [row["data"] for row in rows if row["type"] == "event" and row["data"]["name"] == name]
        self.assertTrue(events)
        self.assertIn(text, json.dumps(events, ensure_ascii=False))

    def test_without_intel_and_abort(self):
        self.asset(1)
        self.home.write_intel(public=2, excluded=0)
        plan_make(self.home)
        code, env = make(self.home, "approve")
        self.home.clock.advance(5)
        code, env = record(self.home, "approve", self.home.answer(env, [[0]]))
        self.assertEqual((code, env["reasons"], env["data"]["approved"]), (0, ["NOT_APPROVED"], False))
        self.assertTrue(env["next"][0]["command"].endswith("session end --run " + RUN))
        scope_doc, _status, loc = scope_guard.load_scope(self.home.deps, self.home.state())
        self.assertIsNone(scope_doc["confirmed"])
        self.assertEqual(common.read_registered(self.home.deps, loc, common.run_rel(RUN, "approval.json"))[1], registry.FILE_MISSING)

    def test_run_without_intel_clears_preapproval(self):
        self.asset(1)
        self.home.write_intel(public=2, excluded=0)
        plan_make(self.home)
        code, env = make(self.home, "approve")
        self.home.clock.advance(5)
        code, env = record(self.home, "approve", self.home.answer(env, [[2]]))
        self.assertEqual((code, env["data"]["intel_preapproval"]), (0, False))

    def test_plan_changed_after_question(self):
        self.asset(1)
        plan_make(self.home)
        code, env = make(self.home, "approve")
        self.home.clock.advance(1)
        plan_make(self.home)
        code, env = record(self.home, "approve", self.home.answer(env, [[1]]))
        self.assertEqual((code, env["reasons"]), (0, ["NOT_APPROVED"]))

    def test_baseline_recorded_when_cwd_in_target(self):
        self.asset(1)
        self.home.write_tmp(
            "preflight.json",
            {
                "launch_line": "起動位置: 対象の配下",
                "baseline_status": "unrecorded",
                "cwd_in_target": True,
                "baseline": {
                    "sha256": "9" * 64,
                    "paths": [".claude/settings.json", "CLAUDE.md"],
                    "computed_at": jsonio.iso_utc(lib.NOW),
                    "files": {".claude/settings.json": "8" * 64, "CLAUDE.md": "7" * 64},
                },
                "client_version": "2.1.317",
            },
        )
        code, env = plan_make(self.home)
        self.assertIn("承認すると記録する", env["data"]["body"][4])
        self.assertIn("Claude Code 2.1.317", env["data"]["body"][6])
        code, env = make(self.home, "approve")
        self.home.clock.advance(3)
        code, env = record(self.home, "approve", self.home.answer(env, [[1]]))
        self.assertTrue(env["data"]["config_baseline_recorded"])
        scope_doc, _status, _loc = scope_guard.load_scope(self.home.deps, self.home.state())
        self.assertEqual(scope_doc["config_baseline"]["sha256"], "9" * 64)
        self.assertEqual(scope_doc["config_baseline"]["files"], {".claude/settings.json": "8" * 64, "CLAUDE.md": "7" * 64})

    def test_uncomputable_baseline_is_not_recorded(self):
        self.asset(1)
        self.home.write_tmp(
            "preflight.json",
            {"launch_line": "起動位置: 対象の配下", "baseline_status": None, "cwd_in_target": True, "baseline": {"sha256": None, "paths": [], "computed_at": jsonio.iso_utc(lib.NOW)}},
        )
        plan_make(self.home)
        code, env = make(self.home, "approve")
        self.home.clock.advance(3)
        code, env = record(self.home, "approve", self.home.answer(env, [[1]]))
        self.assertEqual((code, env["data"]["config_baseline_recorded"]), (0, False))

    def test_preflight_by_asset_stops_customer_in_target(self):
        # D19: 顧客 × 対話 × cwd が対象の配下 × 対象の .claude/ などあり は ① の回答のときに止める（B05 は区分を知らない）
        self.home.write_tmp(
            "preflight.json",
            {
                "cwd_in_target": True,
                "by_asset": {
                    "self": {"start": True, "stop_code": None, "codes": [], "needs_confirmation": True, "warnings": []},
                    "customer": {"start": False, "stop_code": "CWD_IN_TARGET", "codes": ["CWD_IN_TARGET"], "needs_confirmation": False, "warnings": []},
                },
            },
        )
        code, env = self.asset(2)
        self.assertEqual((code, env["stop"]["code"]), (10, "CWD_IN_TARGET"))
        self.assertIn(self.home.state()["target_realpath"], env["stop"]["next"])
        self.assertIsNone(common.load_run_doc(self.home.deps, RUN)["asset"])
        code, env = self.asset(1)
        self.assertEqual((code, env["data"]["asset_class"]), (0, "self"))

    def test_rerun_step_when_config_changed(self):
        self.asset(1)
        plan_make(self.home)
        code, env = make(self.home, "approve")
        self.home.clock.advance(3)
        record(self.home, "approve", self.home.answer(env, [[1]]))
        self.home.write_tmp("preflight.json", {"baseline_status": "changed"})
        code, env = show(self.home)
        self.assertEqual(env["data"]["steps"], ["rerun", "approve"])
        code, env = make(self.home, "rerun")
        check_question_shape(self, env)
        self.assertIn("対象の Claude 設定の変更", env["data"]["ask"]["questions"][0]["question"])
        code, env = record(self.home, "rerun", self.home.answer(env, [[1]]))
        self.assertEqual((code, env["data"]["confirmed"]), (0, True))


class AnswerChecks(Base):
    def test_other_and_unknown_are_not_affirmative(self):
        code, env = make(self.home, "asset")
        inbox = self.home.answer(env, [[]], other={0: "自社です"})
        code, env = record(self.home, "asset", inbox)
        self.assertEqual((code, env["stop"]["code"]), (10, "ASSET_CLASS_UNKNOWN"))
        self.assertIsNone(scope_guard.load_scope(self.home.deps, self.home.state())[0])

    def test_unknown_asset_stops(self):
        code, env = self.asset(0)
        self.assertEqual((code, env["stop"]["code"]), (10, "ASSET_CLASS_UNKNOWN"))

    def test_wrong_hash_reuse_and_foreign_label(self):
        # 入口（dispatch）を通す試験。フックを確認した実行は診断区間を始めている（診断区間が無いと入口が B04〜B30 を止める。LD-56 の (1)）
        open_window(self.home)
        code, env = make(self.home, "asset")
        bad = dict(env)
        bad["data"] = dict(env["data"], question_hash="0" * 64)
        code, out = lib.call_dispatch(["ask", "record", "--run", RUN, "--step", "asset", "--inbox", self.home.answer(bad, [[1]])], self.home.deps)
        self.assertEqual(code, 2)
        doc = {"schema": "bb.answer/1", "question_hash": env["data"]["question_hash"], "answers": [{"index": 0, "selected": ["発行していない選択肢"], "other": None}]}
        self.home.write_inbox("answer-asset.json", json.dumps(doc, ensure_ascii=False))
        code, out = lib.call_dispatch(["ask", "record", "--run", RUN, "--step", "asset", "--inbox", "answer-asset.json"], self.home.deps)
        self.assertEqual(code, 2)
        code, out = record(self.home, "asset", self.home.answer(env, [[1]]))
        self.assertEqual(code, 0)
        code, out = lib.call_dispatch(["ask", "record", "--run", RUN, "--step", "asset", "--inbox", self.home.answer(env, [[1]])], self.home.deps)
        self.assertEqual(code, 2)
        self.assertIn("使い回し", out["display"][0])

    def test_non_interactive_and_undetermined(self):
        for attended, expected in (("non_interactive", "NON_INTERACTIVE"), ("undetermined", "MODE_UNDETERMINED"), (None, "MODE_UNDETERMINED")):
            with self.subTest(attended=attended):
                self.home.update_state(attended=None if attended is None else {"value": attended, "reason": "試験"})
                code, env = make(self.home, "asset")
                self.assertEqual((code, env["reasons"], env["data"]["ask"]), (0, [expected], None))
                code, env = show(self.home)
                self.assertEqual(env["data"]["steps"], [])

    def test_non_interactive_flag_overrides(self):
        state = self.home.state()
        args = dict(state["args"], non_interactive=True)
        self.home.update_state(args=args)
        code, env = make(self.home, "approve")
        self.assertEqual(env["reasons"], ["NON_INTERACTIVE"])


CUSTOMER_GATES = (
    ("approver_unknown", [[0], [2], [0, 1, 2], [1]], "CONSENT_MISSING"),
    ("coverage_partial", [[1], [1], [0, 1, 2], [1]], "CONSENT_SCOPE"),
    ("coverage_unknown", [[1], [0], [0, 1, 2], [1]], "CONTRACT_UNCONFIRMED"),
    ("ai_missing", [[2], [2], [1, 2], [1]], "AI_PROCESSING_UNCONFIRMED"),
)


class CustomerAudit(Base):
    def _consent(self, document=None):
        code, env = self.asset(2)
        self.assertEqual((code, env["data"]["asset_class"]), (0, "customer"))
        self.assertTrue(env["next"][0]["command"].endswith("consent template --run " + RUN))
        code, env = lib.call(consent_mod, ["consent", "template", "--run", RUN], self.home.deps)
        self.home.write_inbox(
            "consent-1.txt",
            "顧客名（組織名）: 株式会社サンプル\n承諾書の識別子（契約書番号・メールの件名とスレッド ID・チケット番号など）: SOW-2026-001\n"
            + ("%s %s\n" % (consent_mod.CUSTOMER_TEMPLATE[3], document) if document else ""),
        )
        code, env = lib.call(consent_mod, ["consent", "check", "--run", RUN, "--inbox", "consent-1.txt"], self.home.deps)
        self.assertEqual((code, env["data"]["accepted"]), (0, True))
        code, env = plan_make(self.home)
        self.assertEqual(code, 0)
        self.assertIn("顧客 株式会社サンプル", env["data"]["body"][0])
        return make(self.home, "approve")

    def test_customer_four_questions_and_records(self):
        code, env = self._consent()
        questions = env["data"]["ask"]["questions"]
        self.assertEqual([question["header"] for question in questions], ["承諾者", "承諾書の範囲", "契約の確認", "実行の承認"])
        check_question_shape(self, env)
        # 必須の選択肢は label で分かる（選び忘れると AI_PROCESSING_UNCONFIRMED で止まる）
        issued = ask.load_issued(self.home.deps, RUN, "approve")
        ai_label = questions[2]["options"][issued["option_codes"][2].index("ai")]["label"]
        self.assertEqual(ai_label, "AI サービスでの処理（必須）")
        self.home.clock.advance(10)
        code, env = record(self.home, "approve", self.home.answer(env, [[1], [2], [0], [1]]))
        self.assertEqual((code, env["data"]["approved"]), (0, True))
        self.assertIn(consent_mod.warning_line(["個人データの扱い", "契約終了時の返却と削除"]), env["display"])
        state = self.home.state()
        loc = common.location(self.home.deps, state)
        self.assertIn("/customers/", safe_io.to_slash(loc.target_dir))
        consent_doc, status = consent_mod.load_consent(self.home.deps, loc)
        self.assertEqual(status, registry.FILE_OK)
        self.assertEqual(consent_mod.gate_codes("customer", consent_doc), [])
        self.assertEqual((consent_doc["approver_role"], consent_doc["verified_by_role"]), ("access_admin", "operator"))
        scope_doc, status, _loc = scope_guard.load_scope(self.home.deps, state)
        self.assertEqual((scope_doc["asset_class"], scope_doc["customer"]["name"]), ("customer", "株式会社サンプル"))
        self.assertTrue(safe_io.exists(loc.path(common.run_rel(RUN, "ask-asset.json"))))

    def document(self, data=b"%PDF-1.7 consent"):
        """利用者の手元の承諾書のファイル"""
        path = os.path.join(self.home.root, "手元", "承諾書 サンプル.pdf")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(data)
        return path

    def consents(self):
        """対象のリポジトリの中の承諾の置き場所（指示 3）"""
        return os.path.join(self.home.target, *names.OUTPUT_ROOT_RELATIVE, os.path.basename(self.home.target), outputs.CONSENTS_DIR)

    def test_document_goes_from_the_input_to_the_consents_folder(self):
        """承諾書のファイル: 入力（B09）では対象に何も書かず、承認（B12）で、承諾の記録と一緒に consents/ へ写す"""
        path = self.document()
        _code, env = self._consent(path)
        self.assertFalse(os.path.exists(os.path.join(self.home.target, ".agent")))
        questions = env["data"]["ask"]["questions"]
        self.home.clock.advance(10)
        code, env = record(self.home, "approve", self.home.answer(env, [[1], [2], [0, 1, 2], [1]]))
        self.assertEqual((code, env["data"]["approved"]), (0, True))
        self.assertEqual(sorted(os.listdir(self.consents())), ["consent.json", "consent_20261123.md", "承諾書 サンプル.pdf"])
        self.assertIn("承諾書の写し: 承諾書 サンプル.pdf", env["display"])
        self.assertIn("承諾の記録の保存先: " + safe_io.to_slash(safe_io.realpath(self.consents())), env["display"])
        doc, status = consent_mod.load_consent(self.home.deps, common.location(self.home.deps, self.home.state()))
        self.assertEqual((status, doc["document"]["stored_as"], doc["document"]["sha256"]), (registry.FILE_OK, "承諾書 サンプル.pdf", jsonio.sha256_hex(b"%PDF-1.7 consent")))
        # 期間は聞かず、記録もしない。人が確かめる問に、期間の中かを入れる
        self.assertNotIn("period", doc)
        self.assertEqual(questions[1]["header"], "承諾書の範囲")
        self.assertIn("今日の日付（承諾の期間の中か）を許していますか", questions[1]["question"])
        self.assertIn(consent_mod.PERIOD_NOTE, safe_io.read_text(os.path.join(self.consents(), "consent_20261123.md")))

    def test_document_changed_after_the_input(self):
        """入力の後に中身が変わった承諾書は写さず、理由と、利用者が置く場所を示す。承諾の記録は残す"""
        path = self.document()
        _code, env = self._consent(path)
        self.document(b"%PDF-1.7 other")
        self.home.clock.advance(10)
        code, env = record(self.home, "approve", self.home.answer(env, [[1], [2], [0, 1, 2], [1]]))
        self.assertEqual((code, env["data"]["approved"]), (0, True))
        self.assertEqual(sorted(os.listdir(self.consents())), ["consent.json", "consent_20261123.md"])
        self.assertIn("承諾書の写しを保存できませんでした（入力の後にファイルの中身が変わりました）", env["display"])
        self.assertIn("承諾書の写し（ファイル）は、上の保存先のフォルダに置いてください", env["display"])
        doc, _status = consent_mod.load_consent(self.home.deps, common.location(self.home.deps, self.home.state()))
        self.assertIsNone(doc["document"])

    def test_nothing_is_stored_when_the_consent_is_not_enough(self):
        """承諾が足りずに止めたときは、承諾書も記録も対象に置かない"""
        _code, env = self._consent(self.document())
        self.home.clock.advance(10)
        code, env = record(self.home, "approve", self.home.answer(env, CUSTOMER_GATES[0][1]))
        self.assertEqual((code, env["stop"]["code"]), (10, CUSTOMER_GATES[0][2]))
        self.assertFalse(os.path.exists(os.path.join(self.home.target, ".agent")))

    def test_customer_gates_stop_without_records(self):
        for name, selections, expected in CUSTOMER_GATES:
            with self.subTest(case=name):
                self.tearDown()
                self.setUp()
                code, env = self._consent()
                # 承認は計画の作成より後（注入した時計を進めてから答える。同じ時刻の中止ではなく顧客の確かめで止まることを見る）
                self.home.clock.advance(10)
                code, env = record(self.home, "approve", self.home.answer(env, selections))
                self.assertEqual((code, env["stop"]["code"]), (10, expected))
                loc = common.location(self.home.deps, self.home.state())
                self.assertEqual(consent_mod.load_consent(self.home.deps, loc), (None, registry.FILE_MISSING))
                self.assertEqual(common.read_registered(self.home.deps, loc, common.run_rel(RUN, "approval.json"))[1], registry.FILE_MISSING)

    def test_customer_gate_comes_before_the_same_time_check(self):
        # 計画と同じ時刻に答えても、顧客の確かめの停止（終了コード 10 と理由コード）が先に出る（同じ時刻の中止で隠さない）
        _name, selections, expected = CUSTOMER_GATES[0]
        code, env = self._consent()
        code, env = record(self.home, "approve", self.home.answer(env, selections))
        self.assertEqual((code, env["stop"]["code"]), (10, expected))
        loc = common.location(self.home.deps, self.home.state())
        self.assertEqual(common.read_registered(self.home.deps, loc, common.run_rel(RUN, "approval.json"))[1], registry.FILE_MISSING)

    def test_customer_without_consent_input_cannot_be_asked(self):
        self.asset(2)
        common.location(self.home.deps, self.home.state(), create=True)
        doc = common.load_run_doc(self.home.deps, RUN)
        self.assertEqual(doc["asset"]["class"], "customer")
        plan_make(self.home)
        code, env = make(self.home, "approve")
        self.assertEqual((code, env["stop"]["code"]), (10, "CONSENT_MISSING"))


class RetentionItems(Base):
    def test_reports_and_consent_in_the_output_folder(self):
        """保持の期限の提案（計画の 1 行）は、今の置き場所（yyyyMMdd_reports/・consents/）と、版 0.1.0 の reports/<R>/ の両方を数える。
        期限の内の物と、名前の形の違うフォルダは数えない。提案だけで、消さない"""
        deps = self.home.deps
        loc = common.location(deps, self.home.state(), asset_class="customer", customer_name="株式会社サンプル", create=True)
        place = common.output_of(deps, loc, create=True)
        old = lib.NOW.timestamp() - 91 * 86400
        folders = {
            place.path("20260801_reports"): old, place.path("20261122_reports"): lib.NOW.timestamp(), place.path("memo_reports"): old,
            loc.path(outputs.LEGACY_REPORTS_DIR + "/r20260801T000000Z-0a0b0c0d"): old,
        }
        for folder, when in folders.items():
            os.makedirs(folder)
            os.utime(folder, (when, when))
        consent = {"created_at": jsonio.iso_utc(lib.NOW - timedelta(days=366))}
        found = sorted((item["kind"], item["path"]) for item in plan_mod.retention_items(loc, consent, place))
        self.assertEqual(found, [("consent", "consents/consent.json"), ("report_copy", "20260801_reports"), ("report_copy", "20261122_reports"),
                                 ("report_copy", "reports/r20260801T000000Z-0a0b0c0d")])
        line, count = plan_mod.retention_line(deps, loc, None, consent, place)
        self.assertEqual(count, 3)
        self.assertIn("証拠・断片・報告書の副本 2 件、承諾・実行の記録 1 件", line)
        self.assertTrue(all(os.path.isdir(folder) for folder in folders))


class EnvRegistration(Base):
    mode = "retest"

    def setUp(self):
        Base.setUp(self)
        self.asset(1)

    def test_local_is_registered_without_questions(self):
        code, env = make(self.home, "env")
        self.assertTrue(env["data"]["need_input"])
        self.assertTrue(env["next"][1]["command"].endswith("ask record --run %s --step env --inbox env-url.txt" % RUN))
        self.home.write_inbox("env-url.txt", "検証環境の URL: http://127.0.0.1:8080/\n")
        code, env = record(self.home, "env", "env-url.txt")
        self.assertEqual((code, env["data"]["registered"], env["data"]["class"]), (0, True, "local"))
        scope_doc, _status, _loc = scope_guard.load_scope(self.home.deps, self.home.state())
        local = scope_doc["environments"][0]
        self.assertEqual((local["class"], local["consent_ref"], scope_guard.env_class(local)), ("local", None, "local_undeclared"))

    def test_staging_questions_and_ownership(self):
        self.home.write_inbox("env-url.txt", "検証環境の URL: https://staging.example.com/\n本番のホスト: www.example.com\n")
        code, env = record(self.home, "env", "env-url.txt")
        self.assertEqual((code, env["data"]["registered"]), (0, False))
        code, env = make(self.home, "env")
        check_question_shape(self, env)
        self.assertEqual([question["header"] for question in env["data"]["ask"]["questions"]], ["設定の変更", "環境の条件", "所有確認"])
        code, env = record(self.home, "env", self.home.answer(env, [[2], [2], [1]]))
        self.assertEqual((code, env["data"]["class"]), (0, "staging"))
        commands = [item["command"] for item in env["next"]]
        self.assertTrue(any(command.endswith("consent template --run " + RUN) for command in commands))
        self.assertTrue(any(command.endswith("scope token --run %s --env e1" % RUN) for command in commands))
        scope_doc, _status, _loc = scope_guard.load_scope(self.home.deps, self.home.state())
        self.assertEqual(scope_doc["production_hosts"], ["www.example.com"])
        self.assertEqual(scope_doc["environments"][0]["ownership"]["method"], "well_known")

    def test_production_host_and_bad_url_are_not_registered(self):
        self.home.write_inbox("env-url.txt", "検証環境の URL: https://www.example.com/\n本番のホスト: www.example.com\n")
        code, env = record(self.home, "env", "env-url.txt")
        self.assertEqual((code, env["reasons"]), (0, ["PROD_UNSUPPORTED"]))
        self.home.write_inbox("env-url.txt", "http://0x7f.1:8080/")
        code, env = record(self.home, "env", "env-url.txt")
        self.assertEqual(env["reasons"], ["OUT_OF_SCOPE"])

    def test_condition_not_yes_is_production(self):
        self.home.write_inbox("env-url.txt", "https://10.1.2.3:8443/")
        record(self.home, "env", "env-url.txt")
        code, env = make(self.home, "env")
        self.assertEqual(len(env["data"]["ask"]["questions"]), 2)
        code, env = record(self.home, "env", self.home.answer(env, [[2], [0]]))
        self.assertEqual((code, env["data"]["class"], env["reasons"]), (0, "production", ["PROD_UNSUPPORTED"]))


class RetestPlan(Base):
    mode = "retest"

    def setUp(self):
        Base.setUp(self)
        self.asset(1)
        self.home.write_inbox("env-url.txt", "http://127.0.0.1:8080/")
        record(self.home, "env", "env-url.txt")
        key = self.home.state()["target_key"][:8]
        self.ids = ["BB-%s-0001" % key, "BB-%s-0002" % key, "BB-%s-0003" % key]
        self.home.write_requests(
            {
                "schema": plan_mod.DYNAMIC_REQUESTS_SCHEMA,
                "run_id": RUN,
                "env_id": "e1",
                "requests": [
                    {"finding_id": self.ids[0], "method": "GET", "url": "http://127.0.0.1:8080/search?q=" + XSS_VALUE, "check_class": "DYN-A-XSS-REFL"},
                    {"finding_id": self.ids[1], "method": "HEAD", "url": "http://127.0.0.1:8080/", "check_class": "DYN-P-HEADERS"},
                    {"finding_id": self.ids[2], "method": "GET", "url": "http://127.0.0.1:8080/api/deleteUser", "check_class": "DYN-A-ERROR"},
                    {"finding_id": self.ids[2], "method": "POST", "url": "http://127.0.0.1:8080/", "check_class": "DYN-P-HEADERS"},
                ],
                "variants": [{"label": "最新の報告の未解消すべて", "finding_ids": self.ids[:2]}, {"label": "指摘 1 件だけ", "finding_ids": self.ids[:1]}],
            },
        )

    def test_dynamic_plan_variants_and_local_declaration(self):
        code, env = plan_make(self.home)
        self.assertEqual(code, 0)
        dynamic = env["data"]["dynamic"]
        self.assertEqual((dynamic["class"], dynamic["count"], env["data"]["excluded"]), ("local", 2, 2))
        self.assertLessEqual(dynamic["bash_timeout_ms"], 600000)
        self.assertEqual(dynamic["bash_timeout_ms"], (dynamic["deadline_s"] + 30) * 1000)
        self.assertEqual(len(env["data"]["variants"]), 2)
        self.assertIn("NEEDS_STATE_CHANGE", env["reasons"])
        self.assertNotIn(fixedtext.get("FT-B1"), env["data"]["body"])
        code, env = make(self.home, "retest")
        check_question_shape(self, env)
        questions = env["data"]["ask"]["questions"]
        self.assertEqual([question["header"] for question in questions], ["再確認の対象", "計画の承認"])
        self.assertIn(ask.LOCAL_DECLARATION, questions[1]["options"][1]["description"])
        # 変種の選択肢は、その変種の計画（承認が結び付く計画）の要求の件数を出し、承認の件数は「最大」と書く
        planned, _status, _loc = plan_mod.load_plan(self.home.deps, self.home.state(), RUN)
        counts = [common.variant_plan(planned, variant)["dynamic"]["count"] for variant in planned["variants"]]
        self.assertEqual(counts, [2, 1])
        for index, count in enumerate(counts):
            self.assertIn("（要求 %d 件）" % count, questions[0]["options"][index + 1]["description"])
        self.assertIn("GET/HEAD 最大 %d 件" % planned["dynamic"]["count"], questions[1]["options"][1]["label"])
        self.assertIn("「再確認の対象」で選んだ対象の要求だけ", questions[1]["options"][1]["description"])
        # 対象の問は「既定」を言わず、先頭の選択肢（Enter で選ばれる安全側の「中止」）の働きを示す
        self.assertEqual(questions[0]["options"][0]["label"], "中止")
        self.assertNotIn("既定", questions[0]["question"])
        self.assertIn("先頭の「中止」を選ぶと、再確認をしません", questions[0]["question"])
        self.home.clock.advance(15)
        code, env = record(self.home, "retest", self.home.answer(env, [[2], [1]]))
        self.assertEqual((code, env["data"]["approved"], env["data"]["local_declaration"]), (0, True, True))
        state = self.home.state()
        plan_doc, _status, _loc = plan_mod.load_plan(self.home.deps, state, RUN)
        self.assertEqual(env["data"]["plan_hash"], plan_doc["variants"][1]["plan_hash"])
        scope_doc, _status, _loc = scope_guard.load_scope(self.home.deps, state)
        self.assertEqual(scope_guard.env_class(scope_doc["environments"][0]), "local")
        ok, detail, used = scope_guard.consume_approval(self.home.deps, state, RUN, env["data"]["plan_hash"])
        self.assertEqual((ok, detail), (True, None))
        decision = scope_guard.check_destination(scope_doc, "e1", plan_doc["dynamic"]["requests"][0]["url"], "GET", lambda host, port: ["127.0.0.1"])
        self.assertTrue(decision.allow)

    def test_stale_plan_is_not_approved(self):
        plan_make(self.home)
        code, env = make(self.home, "retest")
        self.home.clock.advance(scope_guard.APPROVAL_TTL_S + 1)
        code, env = record(self.home, "retest", self.home.answer(env, [[1], [1]]))
        self.assertEqual((code, env["reasons"]), (0, ["NOT_APPROVED"]))

    def test_same_time_as_plan_is_not_approved(self):
        # 計画の作成と同じ時刻（時計を進めない）の承認は記録せず、NOT_APPROVED の停止（stop）を返す
        plan_make(self.home)
        code, env = make(self.home, "retest")
        code, env = record(self.home, "retest", self.home.answer(env, [[1], [1]]))
        self.assertEqual((code, env["reasons"], env["data"]["approved"]), (0, ["NOT_APPROVED"], False))
        self.assertEqual((env["stop"]["code"], env["stop"]["impact"]), ("NOT_APPROVED", ask.SAME_TIME_IMPACT_RETEST))
        self.assertEqual(env["display"][0], ask.RESTART_SAME_TIME)
        loc = common.location(self.home.deps, self.home.state())
        self.assertEqual(common.read_registered(self.home.deps, loc, common.run_rel(RUN, "approval.json"))[1], registry.FILE_MISSING)

    def test_hook_not_confirmed_still_plans_local(self):
        self.home.update_state(hook={"status": "not_confirmed", "detail": "no_record", "at": jsonio.iso_utc(lib.NOW)})
        code, env = plan_make(self.home)
        self.assertIsNotNone(env["data"]["dynamic"])
        self.assertIn(fixedtext.get("FT-B2.hook"), env["data"]["body"][6])

    def set_version_source(self, source):
        state = self.home.state()
        scope_doc, _status, loc = scope_guard.load_scope(self.home.deps, state)
        scope_doc["environments"][0]["version_source"] = source
        scope_guard.save_scope(self.home.deps, loc, scope_doc, RUN)

    def write_requests(self, requests, bind=True):
        return self.home.write_requests(
            {"schema": plan_mod.DYNAMIC_REQUESTS_SCHEMA, "run_id": RUN, "env_id": "e1", "requests": requests, "variants": []}, bind=bind
        )

    VERSION = {"kind": "version", "finding_id": None, "method": "GET", "url": "http://127.0.0.1:8080/", "check_class": "VERSION", "derive": "version_id", "route": "/", "param": None}

    def test_version_request_is_the_only_request_without_a_finding(self):
        """finding_id の無い要求のうち、計画に入れるのは版の要求（kind=version・check_class が VERSION）だけで、指摘の要求の前に置く
        （LD-55 の (2)）。環境に version_source が無ければ入れない。2 件目の版の要求・kind の無い要求は除く"""
        xss = {"kind": "check", "finding_id": self.ids[0], "method": "GET", "url": "http://127.0.0.1:8080/search?q=" + XSS_VALUE, "check_class": "DYN-A-XSS-REFL", "derive": "reflection"}
        stray = {"kind": "check", "finding_id": None, "method": "GET", "url": "http://127.0.0.1:8080/", "check_class": "DYN-P-HEADERS", "derive": None}
        unmarked = dict(self.VERSION, kind="check")
        self.write_requests([self.VERSION, dict(self.VERSION), stray, unmarked, xss])
        code, env = plan_make(self.home)
        self.assertEqual(code, 0)
        self.assertEqual((env["data"]["dynamic"]["count"], env["data"]["excluded"]), (1, 4))
        plan_doc, _status, _loc = plan_mod.load_plan(self.home.deps, self.home.state(), RUN)
        self.assertEqual([item["check_class"] for item in plan_doc["dynamic"]["requests"]], ["DYN-A-XSS-REFL"])
        self.set_version_source({"kind": "header", "name": "X-App-Version", "pattern": "^(.+)$"})
        code, env = plan_make(self.home)
        self.assertEqual((env["data"]["dynamic"]["count"], env["data"]["excluded"]), (2, 3))
        plan_doc, _status, _loc = plan_mod.load_plan(self.home.deps, self.home.state(), RUN)
        requests = plan_doc["dynamic"]["requests"]
        self.assertEqual(
            requests[0],
            {"plan_item_id": "i0001", "finding_id": None, "method": "GET", "url": "http://127.0.0.1:8080/", "check_class": "VERSION", "derive": "version_id"},
        )
        self.assertEqual([(item["plan_item_id"], item["finding_id"]) for item in requests[1:]], [("i0002", self.ids[0])])

    def test_hdrinj_request_is_planned_with_the_b24_url(self):
        """ヘッダ注入（U10）の要求だけは値の中の符号化した改行を除いた写しで宛先を判定し、計画には B24 の URL をそのまま
        入れる（probe も計画の URL をそのまま送る）。ほかのクラスの符号化した改行・生の改行・鍵の中の改行・ほかの制御文字・
        フラグメントは今のまま拒む"""
        marker = "bb0123456789abcdef"
        url = "http://127.0.0.1:8080/lang?l=%s%%0D%%0AX-BB-Probe%%3A%%20%s" % (marker, marker)

        def request(fid, check_class, target):
            return {"kind": "check", "finding_id": fid, "method": "GET", "url": target, "check_class": check_class, "derive": "header_injection"}

        rejected = [
            request(self.ids[1], "DYN-A-XSS-REFL", url),
            request(self.ids[1], "DYN-A-HDRINJ", url.replace("%0D%0A", "\r\n")),
            request(self.ids[1], "DYN-A-HDRINJ", "http://127.0.0.1:8080/lang?l%0A=" + marker),
            request(self.ids[1], "DYN-A-HDRINJ", url.replace("%0D%0A", "%0D%0A%00")),
            request(self.ids[1], "DYN-A-HDRINJ", url + "#x"),
        ]
        self.write_requests([request(self.ids[0], "DYN-A-HDRINJ", url)] + rejected)
        code, env = plan_make(self.home)
        self.assertEqual(code, 0)
        self.assertEqual((env["data"]["dynamic"]["count"], env["data"]["excluded"]), (1, len(rejected)))
        self.assertIn("OUT_OF_SCOPE", env["reasons"])
        plan_doc, _status, _loc = plan_mod.load_plan(self.home.deps, self.home.state(), RUN)
        self.assertEqual(
            [(item["finding_id"], item["check_class"], item["url"]) for item in plan_doc["dynamic"]["requests"]],
            [(self.ids[0], "DYN-A-HDRINJ", url)],
        )

    def test_plan_body_lists_the_planned_requests(self):
        """承認画面の要求ごとの表示（LD-54 の (2)）: 計画本文の 2 行目は計画の dynamic.requests（計画ダイジェストに含まれる値）
        から作り、承認の質問の本文も同じ行になる。群ごとに経路・パラメータ・確認のクラス・件数を出し、版の要求は「版の確認」。
        送る値は本文にも質問にも出さない。変種が無ければ承認の件数は計画の件数そのもの"""
        self.set_version_source({"kind": "header", "name": "X-App-Version", "pattern": "^(.+)$"})
        # 送る値は中立の値にする（LD-59 の (6)）。表示に出ないことだけを確かめる
        marker = "bb0123456789abcdef"
        hint_run = "r20261120T010000Z-aaaaaaaa"
        xss = {"kind": "check", "finding_id": self.ids[0], "method": "GET", "url": "http://127.0.0.1:8080/search?q=" + XSS_VALUE,
               "check_class": "DYN-A-XSS-REFL", "derive": "reflection", "route": "/search", "param": "q", "hint_run_id": hint_run}
        error = {"kind": "check", "finding_id": self.ids[1], "method": "GET", "url": "http://127.0.0.1:8080/items?id=" + marker + "x", "check_class": "DYN-A-ERROR", "derive": "error_markers", "route": "/items", "param": "id"}
        self.write_requests([self.VERSION, xss, error])
        code, env = plan_make(self.home)
        self.assertEqual(code, 0)
        plan_doc, _status, _loc = plan_mod.load_plan(self.home.deps, self.home.state(), RUN)
        self.assertEqual(plan_doc["dynamic"]["count"], 3)
        line = env["data"]["body"][1]
        self.assertEqual(line, plan_doc["body"][1])
        self.assertEqual(line, plan_mod.content_line(plan_doc["dynamic"]))
        classes = plan_mod._dynamic_classes()
        self.assertIn("計 3 件（版の確認: GET /・1 件／", line)
        self.assertIn("%s %s: GET /search のパラメータ q・1 件" % (self.ids[0], classes["DYN-A-XSS-REFL"]["title"]), line)
        self.assertIn("%s %s: GET /items のパラメータ id・1 件" % (self.ids[1], classes["DYN-A-ERROR"]["title"]), line)
        # 手掛かりから作った要求の古さ（LD-59 の (1)）: 計画に写した hint_run_id から「監査の時点」の文を出す
        self.assertEqual([item.get("hint_run_id") for item in plan_doc["dynamic"]["requests"]], [None, hint_run, None])
        self.assertIn("）。参照系の確認は監査の時点 %s のコード。" % hint_run, line)
        code, env = make(self.home, "retest")
        check_question_shape(self, env)
        questions = env["data"]["ask"]["questions"]
        self.assertEqual([question["header"] for question in questions], ["計画の承認"])
        self.assertEqual(questions[0]["question"].split("\n")[1], line)
        self.assertIn("GET/HEAD 3 件", questions[0]["options"][1]["label"])
        self.assertNotIn("最大", questions[0]["options"][1]["label"])
        for text in (line, questions[0]["question"], json.dumps(questions, ensure_ascii=False)):
            self.assertNotIn(marker, text)

    def test_static_only_classes_are_not_planned(self):
        """SQL 注入の比較とパス・トラバーサルは static_only（LD-134 の (2)）。古い要求のファイルに残っていても、確認クラスの
        表に送るクラスが無いので計画に入れない（OUT_OF_RELEASE_SCOPE）"""
        xss = {"kind": "check", "finding_id": self.ids[0], "method": "GET", "url": "http://127.0.0.1:8080/search?q=" + XSS_VALUE, "check_class": "DYN-A-XSS-REFL", "derive": "reflection"}
        removed = [
            {"kind": "check", "finding_id": self.ids[1], "method": "GET", "url": "http://127.0.0.1:8080/items?id=1", "check_class": "DYN-A-SQLI-CMP", "derive": None},
            {"kind": "check", "finding_id": self.ids[2], "method": "GET", "url": "http://127.0.0.1:8080/download?file=a", "check_class": "DYN-A-PATH", "derive": None},
        ]
        self.write_requests([xss] + removed)
        code, env = plan_make(self.home)
        self.assertEqual(code, 0)
        self.assertEqual((env["data"]["dynamic"]["count"], env["data"]["excluded"]), (1, 2))
        self.assertIn("OUT_OF_RELEASE_SCOPE", env["reasons"])
        plan_doc, _status, _loc = plan_mod.load_plan(self.home.deps, self.home.state(), RUN)
        self.assertEqual([item["check_class"] for item in plan_doc["dynamic"]["requests"]], ["DYN-A-XSS-REFL"])
        # 承諾の記録の許可された行為（確認クラスのうち検証環境で使えるもの）にも入らない
        self.assertFalse({"DYN-A-SQLI-CMP", "DYN-A-PATH", "STATIC-SQLI", "STATIC-PATH"} & set(ask._allowed_actions("staging")))

    def test_hint_run_and_observed_name_are_copied(self):
        """手掛かりから作った要求の hint_run_id（承認画面の監査の run_id）と observe_name（観察する Cookie の名前）を計画に写す。
        値の無い・形の違う欄は計画に持たない（LD-59 の (1)(2)）"""
        base = {"kind": "check", "method": "GET", "url": "http://127.0.0.1:8080/login", "check_class": "DYN-P-COOKIE", "derive": "cookie_secure"}
        self.write_requests(
            [
                dict(base, finding_id=self.ids[0], hint_run_id="r20261120T010203Z-0a1b2c3d", observe_name="sid"),
                dict(base, finding_id=self.ids[1], hint_run_id=None, observe_name=None),
                dict(base, finding_id=self.ids[2], hint_run_id="run-1", observe_name="a=b"),
            ]
        )
        code, env = plan_make(self.home)
        self.assertEqual(code, 0)
        plan_doc, _status, _loc = plan_mod.load_plan(self.home.deps, self.home.state(), RUN)
        extra = [dict((key, item[key]) for key in ("hint_run_id", "observe_name") if key in item) for item in plan_doc["dynamic"]["requests"]]
        self.assertEqual(extra, [{"hint_run_id": "r20261120T010203Z-0a1b2c3d", "observe_name": "sid"}, {}, {}])
        self.assertEqual(plan_mod.validate_plan(plan_doc), [])

    def test_version_request_alone_is_not_planned(self):
        """指摘の要求が 1 件も残らなければ、版の要求だけの計画を作らない"""
        self.set_version_source({"kind": "header", "name": "X-App-Version", "pattern": "^(.+)$"})
        self.write_requests([self.VERSION, {"kind": "check", "finding_id": self.ids[2], "method": "GET", "url": "http://127.0.0.1:8080/api/deleteUser", "check_class": "DYN-A-ERROR", "derive": "error_markers"}])
        code, env = plan_make(self.home)
        self.assertEqual(code, 0)
        self.assertIsNone(env["data"]["dynamic"])
        self.assertIn("NEEDS_STATE_CHANGE", env["reasons"])


class HdrinjCheckUrl(unittest.TestCase):
    """宛先の判定に渡す URL の写し（ヘッダ注入の確認だけ）は、計画（scope/plan.py）と送信（probe/probe_net.py）の 2 か所で同じ
    （scope は probe を import できないため、同じ関数を 2 か所に持ち、この試験で一致を確かめる）"""

    def test_plan_and_probe_agree(self):
        base = "http://127.0.0.1:8080/lang"
        cases = [
            ("DYN-A-HDRINJ", base + "?l=bb1%0D%0AX-BB-Probe%3A%20bb1"),
            ("DYN-A-HDRINJ", base + "?l=bb1%0d%0aX-BB-Probe%3A%20bb1&page=2"),
            ("DYN-A-HDRINJ", base + "?a=1&l=x%0A%0Dy"),
            ("DYN-A-HDRINJ", base + "?l%0A=bb1"),
            ("DYN-A-HDRINJ", base + "?l=bb1%0D%0Ay#frag"),
            ("DYN-A-HDRINJ", base + "?l=bb1"),
            ("DYN-A-HDRINJ", base),
            ("DYN-A-HDRINJ", None),
            ("DYN-A-XSS-REFL", base + "?l=bb1%0D%0Ay"),
            ("DYN-P-HEADERS", base + "?l=%0A"),
        ]
        for check_class, url in cases:
            item = {"check_class": check_class, "url": url}
            with self.subTest(check_class=check_class, url=url):
                self.assertEqual(plan_mod.destination_check_url(item), probe_net.destination_check_url(item))
        self.assertEqual(plan_mod.HDRINJ_CLASS, probe_net.HDRINJ_CLASS)
        self.assertEqual(plan_mod._ENCODED_NEWLINE.pattern, probe_net._ENCODED_NEWLINE.pattern)
        self.assertEqual(plan_mod.VERSION_CLASS, probe_net.VERSION_CLASS)
        # 値の中の改行だけを除き、鍵の中の改行・ほかのクラスは写しを作らない
        self.assertEqual(plan_mod.destination_check_url({"check_class": "DYN-A-HDRINJ", "url": cases[0][1]})[0], base + "?l=bb1X-BB-Probe%3A%20bb1")
        self.assertEqual(plan_mod.destination_check_url({"check_class": "DYN-A-HDRINJ", "url": base + "?l%0A=bb1"}), (base + "?l%0A=bb1", None))


class Wording(unittest.TestCase):
    """利用者に見える問の文と理由の文の言い方（x20 の UX の M11）: 区分の呼び方を選択肢の名にそろえ、必須の選択肢の選び忘れを
    顧客への確認と分けて示す"""

    NAMES = ("それ以外・分からない", "自分または自社の資産", "受託開発先の顧客の資産")

    def asset_labels(self):
        question, _qid, codes = ask.asset_questions({"target_realpath": "C:/t"}, RUN, None, None)[0]
        labels = dict(zip(codes, [option["label"] for option in question["options"]]))
        return question, labels

    def test_asset_class_names_match_options(self):
        question, labels = self.asset_labels()
        self.assertEqual((labels["unknown"], labels["self"].rsplit(" ", 1)[0], labels["customer"]), self.NAMES)
        book = reasons.load_book()
        what = book.get("ASSET_CLASS_UNKNOWN")["what"]
        for name in self.NAMES:
            self.assertIn("「%s」" % name, what)
        texts = [question["question"]]
        for code, item in sorted(book.by_code.items()):
            if item["since"] == reasons.RELEASE:
                texts.extend(item[key] for key in ("what", "impact", "next") if item[key])
        for text in texts:
            for old in ("自社・自身", "自身・自社", "承諾済みの顧客の環境に限って"):
                self.assertNotIn(old, text)

    def test_ai_processing_stop_separates_forgotten_choice(self):
        contract = ask.customer_questions()[2][0]
        label = contract["options"][0]["label"]
        self.assertTrue(label.endswith("（必須）"))
        item = reasons.load_book().get("AI_PROCESSING_UNCONFIRMED")
        # 選び忘れは選び直せばよいこと（選択肢の名を逐語で示す）と、顧客の了解が要る場合を 1 文の中で分けて示す
        self.assertIn("選び忘れなら", item["next"])
        self.assertIn("「%s」" % label, item["next"])
        self.assertIn("顧客の了解がまだなら", item["next"])
        self.assertIn("（%s）" % contract["header"], item["what"])
        self.assertIn("（%s）" % ask.customer_questions()[1][0]["header"], reasons.load_book().get("CONTRACT_UNCONFIRMED")["what"])


if __name__ == "__main__":
    unittest.main()
