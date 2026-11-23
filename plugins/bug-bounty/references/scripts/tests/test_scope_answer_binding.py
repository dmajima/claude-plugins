# ask record（B12）と AskUserQuestion の回答の記録の結び付け（LD-86 の (3)(5)(7) の L1。表は tables/ld86_answer_binding.json）
# - 窓を開いた実行（state.hook が confirmed）は、全段（asset・approve・rerun・env・layers・retest）で、発行の後に記録され・問の
#   ハッシュが一致し・未使用で・回答が inbox と一致する記録がちょうど 1 件あるときだけ受け付け、記録を使用済みにする
# - 無い・食い違う・使用済み・2 件以上は ANSWER_NOT_BOUND で止め、ファイルを 1 バイトも変えない（同じ質問を出し直さない）
# - 窓を開いていない実行は今までどおり受け付け、answer_binding: none を残す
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
from scope import plan as plan_mod  # noqa: E402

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
    ok(test, lib.call(plan_mod, ["plan", "make", "--run", RUN], home.deps))
    env = ok(test, make(home, "retest"))
    home.clock.advance(15)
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
            issued = ask.load_issued(home.deps, RUN, env["data"]["step"])["issued_at"]
            return home.hook_record(env, selections, other, recorded_at=issued)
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
        if kind in ("match", "changed_question", "before_issue", "duplicate"):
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
        self.check_lines(question, plan_doc, "（送信先 http://127.0.0.1:8080／計画 %s）" % plan_doc["plan_hash"][:12])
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


if __name__ == "__main__":
    unittest.main()
