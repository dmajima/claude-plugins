"""引数の無い retest の既定の対象（B22 `retest select`）の L1（LD-77・spec 5.2 の retest の入力・付録 F の retest の計画）。

- 既定の対象は「最新の報告の未解消すべて」: 最新の報告（B28 が完了の記録 report_rendered に残した台帳の行数 ledger_seq が最も
  大きい報告）の時点で台帳にあった指摘のうち、いま未対応・修正確認待ちのもの。指摘の first_run_id・last_run_id の一致では選ばない
- 途中で止まった retest（B22 の後、報告の前に止まった実行）の後の引数なしの retest も、未解消の指摘を選ぶ
- 同じ秒に始まった 2 つの実行は、run_id の文字列の順ではなく記録の順（台帳の行数）で最新を決める
- 0 件のときは、何が起きたか・影響・次の手段（指摘の ID を指定して retest）の 3 要素を display に出す
- 報告の指定（report=）はその報告の時点の指摘から選ぶ。完了の記録の無い報告・実行記録を検査できない報告は「最新」に使わず、
  件数を出す。完了の記録のある報告が無いときは台帳の未解消すべて
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

import ledger_support as support  # noqa: E402
import report_support as rsupport  # noqa: E402
import scope as scope_common  # noqa: E402
from core import outputs, window  # noqa: E402
from ledger import judge, ledger  # noqa: E402
from report import report_render  # noqa: E402
from runlog import run_log  # noqa: E402
from scope import scope_guard  # noqa: E402

RUN = support.RUN
RUN2 = support.RUN2
RUN3 = support.RUN3
RUN4 = "r20261126T010203Z-4d5e6f7a"
# 同じ秒に始まった 2 つの実行（先に始まった実行の末尾のほうが大きい。文字列の順では後の実行が前になる）
SAME_EARLY = "r20261124T050607Z-ffffffff"
SAME_LATE = "r20261124T050607Z-00000000"
AUDIT_ARGS = {
    "mode": "audit", "non_interactive": False, "areas": ["static"], "report_only": False, "scope_only": False,
    "finding_ids": [], "report_id": None, "need_target": False,
}
RETEST_ARGS = dict(AUDIT_ARGS, mode="retest")
EMPTY_IMPACT = "影響: retest の対象が 0 件のため、この実行では指摘を確かめません"
EMPTY_NEXT = "次の手段: 確かめたい指摘の ID を指定して retest をやり直してください（指摘の ID は報告書の指摘一覧にあります）"


class RetestDefault(unittest.TestCase):
    def setUp(self):
        self.env = support.Env()
        self.scope_done = False

    def tearDown(self):
        self.env.close()

    # ---- 材料 ----

    def audit(self, run_id, numbers):
        """audit の実行 run_id で、番号の指摘を台帳に入れる（未対応）。指摘の ID の並びを返す"""
        self.start(run_id, "audit")
        findings = [support.make_finding(self.env, number) for number in numbers]
        support.seed_ledger(self.env, findings)
        return [finding["finding_id"] for finding in findings]

    def start(self, run_id, mode, **args):
        self.env.start_run(run_id, mode=mode, args=dict(AUDIT_ARGS if mode == "audit" else RETEST_ARGS, **args))
        if not self.scope_done:
            state = window.load_state(self.env.deps, run_id)
            loc = scope_common.location(self.env.deps, state)
            scope_guard.save_scope(self.env.deps, loc, scope_guard.new_scope(self.env.deps, state, "self"), run_id)
            self.scope_done = True

    def report(self):
        """今の実行の報告書を B28 で作る（完了の記録 report_rendered に、報告が映した台帳の行数 ledger_seq が入る）"""
        code, envelope = support.call_main(report_render.main, ["report", "render", "--run", self.env.run_id], self.env.deps)
        self.assertEqual(code, 0, envelope)
        events = [event for event in run_log.load(self.env.deps, self.env.ctx())["events"] if event["name"] == "report_rendered"]
        self.assertEqual(events[-1]["ledger_seq"], ledger.load(self.env.deps, self.env.ctx())["count"])
        return events[-1]["ledger_seq"]

    def add_report(self, run_id):
        """報告書のある実行の記録だけを置く（完了の記録は無い）"""
        rsupport.add_report_record(self.env.target_dir, run_id, self.env.ctx().roots(self.env.deps))

    def select(self, run_id, **args):
        """retest の実行 run_id を始めて B22 を呼ぶ（引数を渡さなければ既定の対象）"""
        self.start(run_id, "retest", **args)
        code, envelope = support.call_main(ledger.main, ["retest", "select", "--run", run_id], self.env.deps)
        self.assertEqual(code, 0, envelope)
        return envelope

    def judge(self, fid, result):
        """B27 の書き手で回帰結果を書く（状態は judge.STATE_AFTER）"""
        record = support.regression(result, run_id=self.env.run_id, version_check=None, range_="static_only", confidence="firm")
        ledger.record_regressions(self.env.deps, self.env.ctx(), [{"finding_id": fid, "last_regression": record, "state": judge.STATE_AFTER[result], "confidence": None}])

    def state_of(self, fid):
        view = ledger.load(self.env.deps, self.env.ctx())
        self.assertEqual(view["status"], run_log.STATUS_OK, view["problems"])
        return view["findings"][fid]["state"]["value"]

    def assert_selection(self, envelope, selected, scope, report):
        data = envelope["data"]
        self.assertEqual((data["selected"], data["scope"], data["report"]), (selected, scope, report), envelope["display"])
        event = [item for item in run_log.load(self.env.deps, self.env.ctx())["events"] if item["name"] == "retest_selected"][-1]
        self.assertEqual((event["finding_ids"], event["scope"], event["report"], event["ledger_seq"]), (selected, scope, report, data["ledger_seq"]))

    def empty_lines(self, envelope):
        return [line for line in envelope["display"] if line.startswith(("何が起きたか: ", "影響: ", "次の手段: "))]

    # ---- 試験 ----

    def test_ld77_after_stopped_retest(self):
        """audit → retest（報告まで）→ B22 の後で止まった retest → 引数なしの retest が未解消の指摘を選ぶ"""
        first, second = self.audit(RUN, [1, 2])
        self.report()
        self.assert_selection(self.select(RUN2), [first, second], "latest_report", RUN)
        self.judge(first, "unresolved")
        self.judge(second, "resolved")
        seq = self.report()
        self.assert_selection(self.select(RUN3), [first], "latest_report", RUN2)
        # この retest は B22 の後で止まった（報告が無い）。指摘の last_run_id は RUN3、first_run_id は RUN
        self.assertFalse(outputs.has_report(self.env.target_dir, RUN3))
        again = self.select(RUN4)
        self.assert_selection(again, [first], "latest_report", RUN2)
        self.assertEqual(again["data"]["ledger_seq"], seq)
        self.assertEqual(self.state_of(first), "fix_pending")
        self.assertEqual(self.state_of(second), "fixed")
        self.assertEqual(self.empty_lines(again), [])
        self.assertIn("対象の選び方: 最新の報告（%s）の時点の指摘のうち、未解消（未対応・修正確認待ち）のもの" % RUN2, again["display"])

    def test_ld77_same_second_runs(self):
        """同じ秒に始まった 2 つの実行（文字列の順は逆）の後で、記録の順の最新（後の実行）の報告から選ぶ"""
        (first,) = self.audit(RUN, [1])
        self.report()
        self.select(SAME_EARLY)
        self.judge(first, "unresolved")
        early_seq = self.report()
        (second,) = self.audit(SAME_LATE, [2])
        late_seq = self.report()
        self.assertGreater(late_seq, early_seq)
        self.assertGreater(SAME_EARLY, SAME_LATE)  # run_id の文字列の順では先の実行が後に並ぶ
        again = self.select(RUN3)
        self.assert_selection(again, [first, second], "latest_report", SAME_LATE)

    def test_ld77_report_snapshot(self):
        """最新の報告の後に入った指摘は選ばない（報告の時点で台帳にあった指摘だけ）。報告の指定も同じ"""
        (first,) = self.audit(RUN, [1])
        self.report()
        (second,) = self.audit(RUN2, [2])  # この audit は報告の前に止まった
        latest = self.select(RUN3)
        self.assert_selection(latest, [first], "latest_report", RUN)
        self.assertEqual(self.state_of(second), "open")
        named = self.select(RUN4, report_id=RUN)
        self.assert_selection(named, [first], "report", RUN)
        self.assertIn("対象の選び方: 指定した報告（%s）の時点の指摘のうち、未解消（未対応・修正確認待ち）のもの" % RUN, named["display"])

    def test_ld77_zero_targets_display(self):
        """既定の選び方（と報告の指定）で 0 件のとき、理由と次の手段の 3 要素を display に出す。ID の指定の 0 件には出さない"""
        cases = [
            ("最新の報告に未解消が無い", "latest", "何が起きたか: 最新の報告（%s）の時点の指摘に、未解消（未対応・修正確認待ち）のものがありません" % RUN2),
            ("指定した報告に完了の記録が無い", "named", "何が起きたか: 指定した報告（%s）の完了の記録（台帳の位置）がありません" % RUN3),
            ("報告も未解消も無い", "none", "何が起きたか: 台帳に未解消（未対応・修正確認待ち）の指摘がありません"),
            ("ID の指定（対象外だけ）", "ids", None),
        ]
        for name, kind, what in cases:
            with self.subTest(name=name):
                self.tearDown()
                self.setUp()
                (first,) = self.audit(RUN, [1])
                if kind == "none":
                    self.select(RUN2, finding_ids=[first])
                    self.judge(first, "resolved")
                    envelope = self.select(RUN4)
                    self.assert_selection(envelope, [], "all_unresolved", None)
                else:
                    self.report()
                    self.select(RUN2)
                    self.judge(first, "resolved")
                    self.report()
                    if kind == "latest":
                        envelope = self.select(RUN4)
                        self.assert_selection(envelope, [], "latest_report", RUN2)
                    elif kind == "named":
                        self.add_report(RUN3)  # 書いた後に完了の記録の前で止まった報告
                        envelope = self.select(RUN4, report_id=RUN3)
                        self.assert_selection(envelope, [], "report", RUN3)
                        self.assertIsNone(envelope["data"]["ledger_seq"])
                    else:
                        envelope = self.select(RUN4, finding_ids=[first])
                        self.assertEqual(envelope["data"]["excluded"], [{"finding_id": first, "reason": "fixed"}])
                self.assertEqual(envelope["display"][0], "retest の対象: 0 件（修正確認待ちにしました）")
                expected = [] if what is None else [what, EMPTY_IMPACT, EMPTY_NEXT]
                self.assertEqual(self.empty_lines(envelope), expected)

    def test_ld77_unusable_reports(self):
        """完了の記録の無い報告・実行記録を検査できない報告は「最新」に使わず、件数を出す。使える報告が無ければ台帳の未解消すべて"""
        (first,) = self.audit(RUN, [1])
        self.report()
        (second,) = self.audit(RUN2, [2])
        # RUN2 の報告: 版 0.1.0 の報告のフォルダと、台帳の行数の無い完了の記録（記録を足す前の形）
        os.makedirs(os.path.join(self.env.target_dir, outputs.LEGACY_REPORTS_DIR, RUN2))
        run_log.append_event(self.env.deps, self.env.ctx(), "report_rendered", {"summary_sha256": "0" * 64, "detail_sha256": "0" * 64})
        # RUN3 の報告: 実行記録の連鎖が壊れている
        (third,) = self.audit(RUN3, [3])
        self.report()
        with open(self.env.runlog_path(RUN3), "ab") as handle:
            handle.write(b'{"seq": 99}\n')
        envelope = self.select(RUN4)
        self.assert_selection(envelope, [first], "latest_report", RUN)
        self.assertEqual((envelope["data"]["unrecorded"], envelope["data"]["uncheckable"]), (1, 1))
        self.assertIn("対象の選び方に使わなかった報告: 完了の記録（台帳の位置）が無い 1 件・実行記録を検査できない 1 件", envelope["display"])
        self.assertEqual((self.state_of(second), self.state_of(third)), ("open", "open"))
        # 使える報告が無いとき（記録の無い報告だけ）: 台帳の未解消すべて
        self.tearDown()
        self.setUp()
        ids = self.audit(RUN, [1, 2])
        self.add_report(RUN)
        envelope = self.select(RUN2)
        self.assert_selection(envelope, ids, "all_unresolved", None)
        self.assertEqual((envelope["data"]["unrecorded"], envelope["data"]["uncheckable"]), (1, 0))
        self.assertIn("対象の選び方: 台帳の未解消（未対応・修正確認待ち）のすべて（完了の記録のある報告がありません）", envelope["display"])


if __name__ == "__main__":
    unittest.main()
