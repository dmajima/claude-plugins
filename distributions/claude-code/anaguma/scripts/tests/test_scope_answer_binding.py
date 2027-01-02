# ask record（B12）と AskUserQuestion の回答の記録の結び付け（LD-86 の (3)(5)(7) の L1。表は tables/ld86_answer_binding.json）
# - 診断区間を始めた実行（state.hook が confirmed）は、全段（asset・approve・rerun・env・layers・retest）で、発行の後に記録され・問の
#   ハッシュが一致し・未使用で・回答が inbox と一致する記録がちょうど 1 件あるときだけ受け付け、記録を使用済みにする
# - 無い・食い違う・使用済み・2 件以上は ANSWER_NOT_BOUND で止め、ファイルを 1 バイトも変えない（同じ質問を出し直さない）
# - 診断区間を始めていない実行は今までどおり受け付け、answer_binding: none を残す
# - LD-129 の (5): Desktop の Code の面の複数選択の回答（文字列の配列。自由記入が先頭）も、CLI の文字列と同じ記録になって受け付け、
#   分けられない配列と 1 つだけ選ぶ問への配列は unparsed で止める（DesktopArrays）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import copy
import json
import os
import unittest
from datetime import timedelta

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import scope_testlib as lib  # noqa: E402
import scope as common  # noqa: E402
from core import askbind, jsonio, reasons, safe_io  # noqa: E402
from scope import ask  # noqa: E402
from scope import consent as consent_mod  # noqa: E402
from scope import plan as plan_mod  # noqa: E402
from scope import scope_guard  # noqa: E402

RUN = lib.RUN_ID
TABLE = lib.load_table("ld86_answer_binding.json")
CODE = "ANSWER_NOT_BOUND"
OTHER_SID = "sess-scope-other"


def make(home, step):
    return lib.call(ask, ["ask", "make", "--run", RUN, "--step", step], home.deps)


def record(home, step, inbox):
    return lib.call(ask, ["ask", "record", "--run", RUN, "--step", step, "--inbox", inbox], home.deps)


def ok(test, result):
    code, env = result
    test.assertEqual(code, 0, env.get("display"))
    return env


def snapshot(root):
    files = {}
    for folder, _dirs, names in os.walk(root):
        for name in names:
            path = os.path.join(folder, name)
            with open(path, "rb") as handle:
                files[os.path.relpath(path, root)] = handle.read()
    return files


# ---- 場面ごとの準備（質問を発行した封筒を返す。前の段の回答はフックの記録の模擬つき）----


def _self_asset(test, home):
    env = ok(test, make(home, "asset"))
    ok(test, record(home, "asset", home.answer(env, [[1]])))


def scenario_asset(test, home):
    return ok(test, make(home, "asset"))


def scenario_approve(test, home):
    _self_asset(test, home)
    ok(test, lib.call(plan_mod, ["plan", "make", "--run", RUN], home.deps))
    env = ok(test, make(home, "approve"))
    home.clock.advance(10)
    return env


def scenario_rerun(test, home):
    _self_asset(test, home)
    home.write_tmp("preflight.json", {"baseline_status": "changed"})
    return ok(test, make(home, "rerun"))


def _env_draft(test, home, url="https://staging.example.com/"):
    _self_asset(test, home)
    ok(test, make(home, "env"))
    home.write_inbox("env-url.txt", "検証環境の URL: %s\n" % url)
    ok(test, record(home, "env", "env-url.txt"))


def scenario_env(test, home):
    _env_draft(test, home)
    return ok(test, make(home, "env"))


def scenario_layers(test, home):
    _env_draft(test, home)
    env = ok(test, make(home, "env"))
    ok(test, record(home, "env", home.answer(env, [[1], [2], [0]])))
    return ok(test, make(home, "layers"))


def scenario_retest(test, home):
    _env_draft(test, home, "http://127.0.0.1:8080/")
    key = home.state()["target_key"][:8]
    ids = ["BB-%s-0001" % key, "BB-%s-0002" % key]
    xss = lib.active_value("DYN-A-XSS-REFL")
    home.write_requests(
        {
            "schema": plan_mod.DYNAMIC_REQUESTS_SCHEMA,
            "run_id": RUN,
            "env_id": "e1",
            "requests": [
                {"finding_id": ids[0], "method": "GET", "url": "http://127.0.0.1:8080/search?q=" + xss, "check_class": "DYN-A-XSS-REFL"},
                {"finding_id": ids[1], "method": "HEAD", "url": "http://127.0.0.1:8080/", "check_class": "DYN-P-HEADERS"},
            ],
            "variants": [{"label": "最新の報告の未解消すべて", "finding_ids": ids}, {"label": "指摘 1 件だけ", "finding_ids": ids[:1]}],
        },
    )
    ok(test, lib.call(plan_mod, ["plan", "make", "--run", RUN], home.deps))
    env = ok(test, make(home, "retest"))
    home.clock.advance(15)
    return env


def scenario_customer_approve(test, home):
    """顧客の初回の承認（③ 承諾者・⑤ 承諾書の範囲・⑥ 契約の確認〔複数選択〕・② 実行の承認の 4 問）を発行した封筒"""
    env = ok(test, make(home, "asset"))
    ok(test, record(home, "asset", home.answer(env, [[2]])))
    ok(test, lib.call(consent_mod, ["consent", "template", "--run", RUN], home.deps))
    home.write_inbox(
        "consent-1.txt",
        "顧客名（組織名）: 株式会社サンプル\n承諾書の識別子（契約書番号・メールの件名とスレッド ID・チケット番号など）: SOW-2026-001\n",
    )
    ok(test, lib.call(consent_mod, ["consent", "check", "--run", RUN, "--inbox", "consent-1.txt"], home.deps))
    ok(test, lib.call(plan_mod, ["plan", "make", "--run", RUN], home.deps))
    env = ok(test, make(home, "approve"))
    home.clock.advance(10)
    return env


SCENARIOS = {
    "asset": scenario_asset,
    "approve": scenario_approve,
    "rerun": scenario_rerun,
    "env": scenario_env,
    "layers": scenario_layers,
    "retest": scenario_retest,
}


class AnswerBinding(unittest.TestCase):
    def home_for(self, step, window):
        spec = TABLE["steps"][step]
        home = lib.Home(mode=spec["mode"])
        self.addCleanup(home.close)
        home.set_target(hook="confirmed" if window else "not_confirmed")
        if window:
            home.update_state(session_id=lib.SESSION_ID)
        return home, spec

    def write_hook(self, home, env, selections, other=None, record_kind="match", sid=None):
        """case の record の作り方でフックの記録を書く（match 以外は inbox と結び付かない記録）"""
        questions = copy.deepcopy(env["data"]["ask"]["questions"])
        if record_kind == "changed_question":
            questions[0]["question"] += "（言い換え）"
        if record_kind == "before_issue":
            issued = jsonio.parse_iso_utc(ask.load_issued(home.deps, RUN, env["data"]["step"])["issued_at"])
            return home.hook_record(env, selections, other, recorded_at=jsonio.iso_utc(issued - timedelta(milliseconds=1)))
        if record_kind == "future":
            return home.hook_record(env, selections, other, recorded_at=jsonio.iso_utc(home.clock() + timedelta(milliseconds=1)))
        if record_kind == "before_window":
            doc = home.hook_record(env, selections, other)
            # 診断区間の確認の時刻を記録より後にする（診断区間を始める前に置いた記録を模す。LD-95 の (4)）
            hook = dict(home.state()["hook"], at=jsonio.iso_utc(jsonio.parse_iso_utc(doc["recorded_at"]) + timedelta(milliseconds=1)))
            home.update_state(hook=hook)
            return doc
        if record_kind == "duplicate":
            home.hook_record(env, selections, other, tool_use_id="toolu_dup_1")
            return home.hook_record(env, selections, other, tool_use_id="toolu_dup_2")
        return home.hook_record(env, selections, other, questions=questions, sid=sid)

    def run_case(self, step, case):
        home, spec = self.home_for(step, case["window"])
        env = SCENARIOS[step](self, home)
        selections = spec["selections"]
        inbox = home.answer(env, selections, hook_record=False)
        kind = case["record"]
        if kind in ("match", "changed_question", "before_issue", "future", "before_window", "duplicate"):
            self.write_hook(home, env, selections, record_kind=kind)
        elif kind == "other_choice":
            home.hook_record(env, spec["other_choice"])
        elif kind == "other_text":
            home.hook_record(env, [[]] + [list(item) for item in selections[1:]], other={0: "後で確かめる"})
        elif kind == "used":
            doc = home.hook_record(env, selections)
            self.assertTrue(askbind.mark_used(home.deps, lib.SESSION_ID, doc["tool_use_id"], RUN, step))
        elif kind == "other_session":
            home.hook_record(env, selections, sid=OTHER_SID)
        before = snapshot(home.root)
        code, out = record(home, step, inbox)
        return home, env, code, out, before

    def test_ld86_binding_rows(self):
        for step in TABLE["steps"]:
            for case in TABLE["cases"]:
                with self.subTest(step=step, case=case["id"]):
                    home, env, code, out, before = self.run_case(step, case)
                    issued = ask.load_issued(home.deps, RUN, step)
                    if case["expect"] == "accepted":
                        self.assertEqual(code, 0, out.get("display"))
                        for name, value in TABLE["steps"][step]["accepted"].items():
                            self.assertEqual(out["data"][name], value, name)
                        binding = issued["answer"]["binding"]
                        if case["window"]:
                            self.assertEqual(binding["answer_binding"], "hook")
                            self.assertTrue(askbind.is_used(home.deps, lib.SESSION_ID, binding["tool_use_id"]))
                        else:
                            self.assertEqual(binding, {"answer_binding": "none"})
                        continue
                    self.assertEqual((code, out["stop"]["code"], out["data"]["binding"]), (10, CODE, case["expect"]), out.get("display"))
                    self.assertEqual(out["display"][0], ask.BINDING_TEXT[case["expect"]])
                    self.assertEqual(out["display"][1:], reasons.display_lines(out["stop"]))
                    self.assertEqual(out["next"], [])
                    self.assertIsNone(issued["used_at"])
                    self.assertEqual(snapshot(home.root), before)

    def test_answer_binding_none_is_logged(self):
        home, spec = self.home_for("asset", False)
        env = scenario_asset(self, home)
        code, out = record(home, "asset", home.answer(env, [[1]], hook_record=False))
        self.assertEqual(code, 0)
        loc = common.location(home.deps, home.state())
        path = loc.path(common.run_rel(RUN, "runlog.jsonl"))
        rows = [json.loads(line) for line in safe_io.read_text(path).splitlines()]
        events = [row["data"] for row in rows if row["type"] == "event" and row["data"]["name"] == "answer_recorded"]
        self.assertEqual([event["answer_binding"] for event in events], ["none"])

    def test_bound_record_is_logged_and_not_reused(self):
        home, spec = self.home_for("asset", True)
        env = scenario_asset(self, home)
        inbox = home.answer(env, [[1]])
        code, out = record(home, "asset", inbox)
        self.assertEqual(code, 0)
        loc = common.location(home.deps, home.state())
        rows = [json.loads(line) for line in safe_io.read_text(loc.path(common.run_rel(RUN, "runlog.jsonl"))).splitlines()]
        events = [row["data"] for row in rows if row["type"] == "event" and row["data"]["name"] == "answer_recorded"]
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["answer_binding"], "hook")
        self.assertTrue(events[0]["tool_use_id"].startswith("toolu_"))
        # 同じ step の質問を発行し直しても、前の記録（発行より前）は使えない
        home.clock.advance(1)
        env = ok(self, make(home, "asset"))
        inbox = home.answer(env, [[1]], hook_record=False)
        code, out = record(home, "asset", inbox)
        self.assertEqual((code, out["data"]["binding"]), (10, "missing"))

    def test_every_reason_has_a_display_line(self):
        self.assertEqual(sorted(ask.BINDING_TEXT), sorted(askbind.NOT_BOUND))

    def test_window_without_session_is_not_bound(self):
        home, spec = self.home_for("asset", True)
        home.update_state(session_id=None)
        env = scenario_asset(self, home)
        inbox = home.answer(env, [[1]], hook_record=False)
        code, out = record(home, "asset", inbox)
        self.assertEqual((code, out["data"]["binding"]), (10, "no_session"))


class RequiredItems(unittest.TestCase):
    """承認（approve・retest）の問の文の 1 行目の末尾の必須の項目と、env の ① の宛先（LD-86 の (4)）。行の数は 8 行以内（AC-30）"""

    def home(self, mode, window=True):
        home = lib.Home(mode=mode)
        self.addCleanup(home.close)
        home.set_target(hook="confirmed" if window else "not_confirmed")
        home.update_state(session_id=lib.SESSION_ID)
        return home

    def approval_of(self, env):
        question = env["data"]["ask"]["questions"][-1]
        self.assertIn(question["header"], ("実行の承認", "計画の承認"))
        return question

    def check_lines(self, question, plan_doc, suffix):
        lines = question["question"].split("\n")
        self.assertLessEqual(len(lines), ask.MAX_BODY_LINES)
        self.assertEqual(lines, [plan_doc["body"][0] + suffix] + plan_doc["body"][1:])

    def plan_of(self, home):
        plan_doc, _status, _loc = plan_mod.load_plan(home.deps, home.state(), RUN)
        return plan_doc

    def test_audit_with_intel(self):
        home = self.home("audit")
        _self_asset(self, home)
        home.write_intel(public=3, excluded=1)
        ok(self, lib.call(plan_mod, ["plan", "make", "--run", RUN], home.deps))
        env = ok(self, make(home, "approve"))
        plan_doc = self.plan_of(home)
        suffix = "（送信先 https://api.osv.dev:443・https://www.cisa.gov:443・https://api.first.org:443／計画 %s）" % plan_doc["plan_hash"][:12]
        self.check_lines(self.approval_of(env), plan_doc, suffix)

    def test_audit_without_destinations(self):
        home = self.home("audit")
        _self_asset(self, home)
        ok(self, lib.call(plan_mod, ["plan", "make", "--run", RUN], home.deps))
        env = ok(self, make(home, "approve"))
        plan_doc = self.plan_of(home)
        self.check_lines(self.approval_of(env), plan_doc, "（計画 %s）" % plan_doc["plan_hash"][:12])

    def test_retest_local(self):
        home = self.home("retest")
        env = scenario_retest(self, home)
        plan_doc = self.plan_of(home)
        question = self.approval_of(env)
        # ループバックの環境は問を経ずに登録するので、診断区間を始めた実行でも結び付けの無い登録の印が入る（LD-98 の (7)）
        suffix = "（送信先 http://127.0.0.1:8080／環境 e1 は回答の結び付けの無い登録／計画 %s）" % plan_doc["plan_hash"][:12]
        self.check_lines(question, plan_doc, suffix)
        # 件数・確認クラス・区分は計画本文の行にある（二重に書かない）
        self.assertIn("計 %d 件" % plan_doc["dynamic"]["count"], plan_doc["body"][1])
        self.assertIn("区分 ローカル", plan_doc["body"][0])

    def test_env_question_names_destination_and_version_source(self):
        home = self.home("retest")
        _self_asset(self, home)
        ok(self, make(home, "env"))
        home.write_inbox("env-url.txt", "検証環境の URL: https://staging.example.com/app/\n版の取り方: path /version ^v?([0-9a-f]{7,40})\n")
        ok(self, record(home, "env", "env-url.txt"))
        env = ok(self, make(home, "env"))
        first = env["data"]["ask"]["questions"][0]["question"]
        self.assertTrue(first.endswith("（登録する宛先 https://staging.example.com:443/app/／版の取り方 経路 /version）"), first)
        self.assertNotIn("[0-9a-f]", first)
        # 版の取り方の無い宛先
        home2 = self.home("retest")
        _env_draft(self, home2)
        env = ok(self, make(home2, "env"))
        self.assertTrue(env["data"]["ask"]["questions"][0]["question"].endswith("（登録する宛先 https://staging.example.com:443/／版の取り方 なし（版の確認は申告のみ））"))

    def test_stripped_items_are_not_bound(self):
        """モデルが必須の項目を省いて出した問への回答は、発行と問のハッシュが合わず承認にならない"""
        home = self.home("retest")
        env = scenario_retest(self, home)
        selections = TABLE["steps"]["retest"]["selections"]
        inbox = home.answer(env, selections, hook_record=False)
        shown = copy.deepcopy(env["data"]["ask"]["questions"])
        lines = shown[-1]["question"].split("\n")
        lines[0] = lines[0][: lines[0].rfind("（送信先")]
        shown[-1]["question"] = "\n".join(lines)
        home.hook_record(env, selections, questions=shown)
        code, out = record(home, "retest", inbox)
        self.assertEqual((code, out["stop"]["code"], out["data"]["binding"]), (10, CODE, "missing"))


class Hardening(unittest.TestCase):
    """LD-95 の (5) 質問の出し直し・(6) 承諾の要点を問の文に・補足 結び付けの無い登録の印（LD-98 の (7) のループバックを含む）"""

    def home(self, mode, window=True):
        home = lib.Home(mode=mode)
        self.addCleanup(home.close)
        home.set_target(hook="confirmed" if window else "not_confirmed")
        home.update_state(session_id=lib.SESSION_ID)
        return home

    def events(self, home, name):
        loc = common.location(home.deps, home.state())
        rows = [json.loads(line) for line in safe_io.read_text(loc.path(common.run_rel(RUN, "runlog.jsonl"))).splitlines()]
        return [row["data"] for row in rows if row["type"] == "event" and row["data"]["name"] == name]

    def test_ld95_layers_question_shape(self):
        # 各 3 択以内で「無い」の明示の選択肢を置くため 2 問（前段の層は 1 つ選ぶ問・先頭は安全側）
        questions = [item[0] for item in ask.layers_questions()]
        self.assertEqual([(question["header"], question["multiSelect"]) for question in questions], [("前段の層", False), ("第三者の層", True)])
        self.assertTrue(all(len(question["options"]) <= ask.MAX_OPTIONS for question in questions))
        self.assertEqual([item[2] for item in ask.layers_questions()], [["unknown", "yes", "no"], ["outsourced_ops", "partner_group", "none"]])

    def test_ld95_layers_unknown_is_conservative(self):
        # 層の種類は scope_guard.LAYER_KINDS の順（運用委託・前段の層・取引先）
        both = ["outsourced_ops", "partner_group"]
        rows = (
            ("yes", ["outsourced_ops"], False, ["outsourced_ops", "managed_saas_edge"], True, []),
            ("no", ["none"], False, [], False, []),
            ("no", ["partner_group"], False, ["partner_group"], False, []),
            ("unknown", ["none"], False, ["managed_saas_edge"], True, ["前段の層"]),
            (None, ["none"], False, ["managed_saas_edge"], True, ["前段の層"]),
            ("no", [], False, both, False, ["第三者の層"]),
            ("no", ["none", "outsourced_ops"], False, both, False, ["第三者の層"]),
            ("no", ["none"], True, both, False, ["第三者の層"]),
            (None, [], False, ["outsourced_ops", "managed_saas_edge", "partner_group"], True, ["前段の層", "第三者の層"]),
        )
        for edge, codes, other, kinds, edge_present, unknown in rows:
            with self.subTest(edge=edge, codes=codes, other=other):
                answers = {"layers": {"codes": codes, "labels": [], "descriptions": [], "other": other}}
                if edge is not None:
                    answers["edge"] = {"codes": [edge], "labels": [], "descriptions": [], "other": False}
                self.assertEqual(ask.layer_choice(answers), (kinds, edge_present, unknown))

    def test_ld95_unparsed_layers_are_not_bound(self):
        """区切りが ", " でない層の回答は ANSWER_NOT_BOUND（unparsed）で止め、環境の層を変えない（LD-95 の (1)）"""
        home = self.home("retest")
        env = scenario_layers(self, home)
        questions = env["data"]["ask"]["questions"]
        inbox = home.answer(env, [[2], [0, 1]], hook_record=False)
        raw = {questions[0]["question"]: "無い", questions[1]["question"]: "運用委託,取引先・グループ会社の環境"}
        home.hook_record(env, [[2], [0, 1]], answers=raw)
        scope_before, _status, _loc = scope_guard.load_scope(home.deps, home.state())
        before = snapshot(home.root)
        code, out = record(home, "layers", inbox)
        self.assertEqual((code, out["stop"]["code"], out["data"]["binding"]), (10, CODE, "unparsed"))
        self.assertEqual(out["display"][0], ask.BINDING_TEXT["unparsed"])
        self.assertEqual(snapshot(home.root), before)
        self.assertEqual(scope_guard.load_scope(home.deps, home.state())[0]["environments"], scope_before["environments"])

    def test_ld95_reissue_discards_previous_answer(self):
        home = self.home("audit")
        env = scenario_approve(self, home)
        # 利用者は「中止」と答えた。モデルはそれを記録せずに、同じ質問を出し直す
        first = home.hook_record(env, [[0]])
        env2 = ok(self, make(home, "approve"))
        self.assertEqual(env2["display"], [ask.DISCARDED_LINE % 1])
        marker = safe_io.read_json(askbind.answers_used_path(home.deps, lib.SESSION_ID, first["tool_use_id"]))
        self.assertEqual((marker["reason"], marker["step"]), ("reissued", "approve"))
        self.assertEqual([event["tool_use_ids"] for event in self.events(home, "answer_discarded")], [[first["tool_use_id"]]])
        # 出し直した質問に利用者が答えていないのに「実行」と書いても、捨てた回答は使えない
        inbox = home.answer(env2, [[1]], hook_record=False)
        code, out = record(home, "approve", inbox)
        self.assertEqual((code, out["data"]["binding"]), (10, "used"))
        # 出し直した質問に利用者が答えれば受け付ける（出し直し自体は止めない）
        home.hook_record(env2, [[1]])
        code, out = record(home, "approve", inbox)
        self.assertEqual((code, out["data"]["approved"]), (0, True))
        # 診断区間の無い実行は捨てる記録が無い（結び付けをしない）
        plain = self.home("audit", window=False)
        env = scenario_approve(self, plain)
        self.assertEqual(ok(self, make(plain, "approve"))["display"], [])

    def customer_approve(self, home):
        return scenario_customer_approve(self, home)

    def test_ld95_customer_consent_points_are_bound(self):
        home = self.home("audit")
        env = self.customer_approve(home)
        points = "（顧客 株式会社サンプル・承諾書 SOW-2026-001）"
        coverage = env["data"]["ask"]["questions"][1]
        self.assertEqual(coverage["header"], "承諾書の範囲")
        # 問は見出しで区別し、問の文に丸数字を振らない（条件で出ない問があり、画面の番号が飛ぶため）
        self.assertTrue(coverage["question"].startswith("承諾書" + points + "・受託契約・NDA は"), coverage["question"])
        # 要点を省いた問への回答は、発行と問のハッシュが合わず結び付かない
        selections = [[1], [2], [0], [1]]
        inbox = home.answer(env, selections, hook_record=False)
        shown = copy.deepcopy(env["data"]["ask"]["questions"])
        shown[1]["question"] = shown[1]["question"].replace(points, "")
        home.hook_record(env, selections, questions=shown)
        code, out = record(home, "approve", inbox)
        self.assertEqual((code, out["data"]["binding"]), (10, "missing"))

    def plan_stub(self, env_id="e1"):
        return {
            "body": ["対象: 区分 検証環境・ホスト staging.example.com", "内容: GET / HEAD のみ・計 1 件"],
            "plan_hash": "f" * 64,
            "intel": {"query": False, "destinations": []},
            "dynamic": {"env_id": env_id, "class": "staging", "requests": [{"url": "https://staging.example.com/x"}]},
        }

    def test_ld95_env_consent_in_approval(self):
        run_doc = {"consent_input": {"kind": "env", "approver_role": "情報システム部長", "basis_ref": "TICKET-42"}}
        scope_doc = {"environments": [{"env_id": "e1", "registered_unbound": False}]}
        text = ask.approval_text(self.plan_stub(), run_doc, scope_doc)
        self.assertEqual(
            text.split("\n")[0],
            "対象: 区分 検証環境・ホスト staging.example.com（送信先 https://staging.example.com:443／承諾 情報システム部長・TICKET-42（この実行の入力）／計画 ffffffffffff）",
        )
        self.assertEqual(len(text.split("\n")), 2)
        # 自己申告の根拠は、記録の符号でなく文で示す
        declared = {"consent_input": {"kind": "env", "approver_role": "担当者", "basis_ref": consent_mod.SELF_DECLARED}}
        self.assertIn("承諾 担当者・参照なし（自己申告）（この実行の入力）", ask.approval_text(self.plan_stub(), declared, scope_doc))
        # 顧客の入力・入力なしは承認の 1 行目に承諾を足さない（顧客は ⑤ の問の文に要点を入れる）
        for doc in ({"consent_input": {"kind": "customer", "customer_name": "x"}}, {"consent_input": None}, None):
            with self.subTest(run_doc=doc):
                self.assertNotIn("この実行の入力", ask.approval_text(self.plan_stub(), doc, scope_doc))

    def test_consent_document_name_is_bound(self):
        # 承諾書のファイルを渡したときは、⑤ の問の文にファイルの名前が入る（問のハッシュで回答に結び付く）
        given = lib.customer_input(document={"name": "承諾書.pdf", "path": "C:/x/承諾書.pdf", "sha256": "0" * 64, "bytes": 1})
        question = ask.customer_questions(given)[1][0]["question"]
        self.assertTrue(question.startswith("承諾書（顧客 株式会社サンプル・承諾書 SOW-2026-001・ファイル 承諾書.pdf）・受託契約・NDA は"), question)

    def test_ld95_unbound_registration_is_shown(self):
        cases = (({"env_id": "e1", "registered_unbound": True}, True), ({"env_id": "e1"}, True), ({"env_id": "e1", "registered_unbound": False}, False))
        for env, shown in cases:
            with self.subTest(env=env):
                text = ask.approval_text(self.plan_stub(), {}, {"environments": [env]})
                self.assertEqual("環境 e1 は回答の結び付けの無い登録" in text, shown)
        # 問を経た登録（e1）は登録した実行の診断区間の有無を記録し、問を経ないループバックの登録（e2）は診断区間の有無によらず結び付けの
        # 無い登録（LD-98 の (7)）
        for window, flag in ((True, False), (False, True)):
            with self.subTest(window=window):
                home = self.home("retest", window=window)
                _env_draft(self, home)
                env = ok(self, make(home, "env"))
                ok(self, record(home, "env", home.answer(env, [[2], [2], [0]])))
                home.write_inbox("env-url.txt", "検証環境の URL: http://127.0.0.1:8080/\n")
                ok(self, make(home, "env"))
                ok(self, record(home, "env", "env-url.txt"))
                scope_doc, _status, _loc = scope_guard.load_scope(home.deps, home.state())
                self.assertEqual([item["registered_unbound"] for item in scope_doc["environments"]], [flag, True])

    def test_ld98_loopback_registration_is_unbound(self):
        """問を経ずに登録したループバックの環境は、診断区間を始めた実行でも結び付けの無い登録（LD-98 の (7)）。承認の問の 1 行目に
        印が入り、その問への回答は今までどおりフックの記録に結び付けてから受け付ける。承認で local の申告を記録しても印は残る"""
        home = self.home("retest")
        env = scenario_retest(self, home)
        scope_doc, _status, _loc = scope_guard.load_scope(home.deps, home.state())
        self.assertEqual([(item["class"], item["registered_unbound"]) for item in scope_doc["environments"]], [("local", True)])
        plan_doc, _status, _loc = plan_mod.load_plan(home.deps, home.state(), RUN)
        first = env["data"]["ask"]["questions"][-1]["question"].split("\n")[0]
        self.assertEqual(first, plan_doc["body"][0] + "（送信先 http://127.0.0.1:8080／環境 e1 は回答の結び付けの無い登録／計画 %s）" % plan_doc["plan_hash"][:12])
        out = ok(self, record(home, "retest", home.answer(env, TABLE["steps"]["retest"]["selections"])))
        self.assertEqual((out["data"]["approved"], out["data"]["local_declaration"]), (True, True))
        self.assertEqual(ask.load_issued(home.deps, RUN, "retest")["answer"]["binding"]["answer_binding"], "hook")
        scope_doc, _status, _loc = scope_guard.load_scope(home.deps, home.state())
        self.assertIsInstance(scope_doc["environments"][0]["local_declaration"], dict)
        self.assertIs(scope_doc["environments"][0]["registered_unbound"], True)


# ---- LD-129 の (5): Desktop の Code の面の複数選択の回答（文字列の配列。自由記入が先頭）の結び付けの通し ----


def desktop_answers(questions, selections, other=None):
    """Desktop の Code の面の AskUserQuestion の回答の形（問の文 → 回答）。1 つだけ選ぶ問は文字列（CLI と同じ。何も無い問は鍵を
    置かない）。複数選択の問は文字列の配列で、自由記入（その他）が先頭、続いて選んだ label（観測の形。何も無い問は空の配列）"""
    answers = {}
    for index, question in enumerate(questions):
        chosen = selections[index] if index < len(selections) else []
        labels = [question["options"][item]["label"] if isinstance(item, int) else item for item in chosen]
        note = (other or {}).get(index)
        if question["multiSelect"]:
            answers[question["question"]] = ([note] if note else []) + labels
        elif note or labels:
            answers[question["question"]] = note if note else labels[0]
    return answers


class DesktopArrays(unittest.TestCase):
    """Desktop の Code の面の複数選択の配列の回答も、CLI の文字列と同じ回答の記録になり、B12 が受け付ける（関与する層・承諾の ⑥）。
    分けられない配列と 1 つだけ選ぶ問への配列は ANSWER_NOT_BOUND（unparsed）で止め、ファイルを 1 バイトも変えない"""

    def home(self, mode):
        home = lib.Home(mode=mode)
        self.addCleanup(home.close)
        home.set_target(hook="confirmed")
        home.update_state(session_id=lib.SESSION_ID)
        return home

    def test_layers_array_is_bound(self):
        both = ["outsourced_ops", "partner_group"]
        rows = (
            # (第三者の層で選んだ選択肢の位置, 自由記入, 記録される層の種類。前段の層は「無い」)
            ([0, 1], None, both),
            ([1], None, ["partner_group"]),
            ([2], None, []),
            # 自由記入（配列の先頭）と、何も選ばない（空の配列）は「分からない」として両方の層が関与する
            ([0], "顧客に確認中", both),
            ([], None, both),
        )
        for chosen, note, kinds in rows:
            with self.subTest(chosen=chosen, note=note):
                home = self.home("retest")
                env = scenario_layers(self, home)
                questions = env["data"]["ask"]["questions"]
                selections = [[2], chosen]
                other = {1: note} if note else None
                inbox = home.answer(env, selections, other, hook_record=False)
                raw = desktop_answers(questions, selections, other)
                self.assertIsInstance(raw[questions[1]["question"]], list)
                doc = home.hook_record(env, selections, other, answers=raw)
                # CLI の文字列の形の記録と同じ（B12 から見て違いが無い）
                self.assertEqual(doc["answers"], askbind.answer_items(questions, lib.claude_answers(questions, selections, other)))
                out = ok(self, record(home, "layers", inbox))
                self.assertEqual(out["data"]["layers"], kinds)
                binding = ask.load_issued(home.deps, RUN, "layers")["answer"]["binding"]
                self.assertEqual((binding["answer_binding"], binding["tool_use_id"]), ("hook", doc["tool_use_id"]))

    def test_unparsed_arrays_stop_without_changes(self):
        def answers_of(questions, name):
            # inbox は「前段の層 無い・第三者の層 運用委託」。フックの記録は、その選び方の分けられない配列
            edge = questions[0]["options"][2]["label"]
            first = questions[1]["options"][0]["label"]
            if name == "single-select":
                # 1 つだけ選ぶ問（前段の層）への配列
                return {questions[0]["question"]: [edge], questions[1]["question"]: [first]}
            values = {
                "duplicate": [first, first],
                "two-free-texts": ["顧客に確認中", "別の記入", first],
                "not-string": [first, 1],
                "empty-string": ["", first],
            }
            return {questions[0]["question"]: edge, questions[1]["question"]: values[name]}

        for name in ("duplicate", "two-free-texts", "not-string", "empty-string", "single-select"):
            with self.subTest(row=name):
                home = self.home("retest")
                env = scenario_layers(self, home)
                questions = env["data"]["ask"]["questions"]
                inbox = home.answer(env, [[2], [0]], hook_record=False)
                doc = home.hook_record(env, [[2], [0]], answers=answers_of(questions, name))
                self.assertIn("unparsed", [item["kind"] for item in doc["answers"]])
                scope_before, _status, _loc = scope_guard.load_scope(home.deps, home.state())
                before = snapshot(home.root)
                code, out = record(home, "layers", inbox)
                self.assertEqual((code, out["stop"]["code"], out["data"]["binding"]), (10, CODE, "unparsed"), out.get("display"))
                self.assertEqual(out["display"][0], ask.BINDING_TEXT["unparsed"])
                self.assertEqual(snapshot(home.root), before)
                self.assertEqual(scope_guard.load_scope(home.deps, home.state())[0]["environments"], scope_before["environments"])
                self.assertFalse(askbind.is_used(home.deps, lib.SESSION_ID, doc["tool_use_id"]))

    def test_contract_array_is_bound(self):
        # 承諾の ⑥（契約の確認。複数選択）を Desktop の配列（自由記入が先頭）で答えても、承諾と承認の記録まで進む
        home = self.home("audit")
        env = scenario_customer_approve(self, home)
        questions = env["data"]["ask"]["questions"]
        self.assertEqual([(question["header"], question["multiSelect"]) for question in questions],
                         [("承諾者", False), ("承諾書の範囲", False), ("契約の確認", True), ("実行の承認", False)])
        selections = [[1], [2], [0, 1], [1]]
        other = {2: "顧客の法務に確認済み"}
        inbox = home.answer(env, selections, other, hook_record=False)
        raw = desktop_answers(questions, selections, other)
        self.assertEqual(raw[questions[2]["question"]], ["顧客の法務に確認済み"] + [questions[2]["options"][index]["label"] for index in (0, 1)])
        doc = home.hook_record(env, selections, other, answers=raw)
        self.assertEqual(doc["answers"], askbind.answer_items(questions, lib.claude_answers(questions, selections, other)))
        code, out = record(home, "approve", inbox)
        self.assertEqual((code, out["data"]["approved"]), (0, True), out.get("display"))
        issued = ask.load_issued(home.deps, RUN, "approve")
        self.assertEqual((issued["answer"]["binding"]["answer_binding"], issued["answer"]["binding"]["tool_use_id"]), ("hook", doc["tool_use_id"]))
        contract = [item for item in issued["answer"]["items"] if item["question_id"] == "contract"]
        self.assertEqual([(item["labels"], item["other_given"]) for item in contract], [([questions[2]["options"][index]["label"] for index in (0, 1)], True)])

    def test_contract_duplicate_array_is_not_bound(self):
        home = self.home("audit")
        env = scenario_customer_approve(self, home)
        questions = env["data"]["ask"]["questions"]
        selections = [[1], [2], [0], [1]]
        inbox = home.answer(env, selections, hook_record=False)
        raw = desktop_answers(questions, selections)
        raw[questions[2]["question"]] = raw[questions[2]["question"]] * 2
        home.hook_record(env, selections, answers=raw)
        before = snapshot(home.root)
        code, out = record(home, "approve", inbox)
        self.assertEqual((code, out["stop"]["code"], out["data"]["binding"]), (10, CODE, "unparsed"), out.get("display"))
        self.assertIsNone(ask.load_issued(home.deps, RUN, "approve")["used_at"])
        self.assertEqual(snapshot(home.root), before)


if __name__ == "__main__":
    unittest.main()
