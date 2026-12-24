# 報告書の顧客の動的確認の未対応の行（AC-48・LD-76 の (2)）と、report_rendered の ledger_seq（LD-77 の受け渡し）の L1
# - 顧客の資産の audit と retest: summary.md と detail.md の留意事項に「顧客の動的確認: 未対応」、detail の診断範囲の章に同じ行と
#   固定文 FT-M.customer・3 要素（何が起きたか・次の手段は理由コードの一覧の逐語、影響は場面の文）・理由コード
# - 自身・自社の資産には出ない。報告書の形（要約は 50 行以内）は変えない
# - report_rendered の出来事に、collect が読んだ台帳の行数（ledger_seq。封筒の data の ledger_rows と同じ値）を残す
# 材料は tests/test_report_render.py の Fixture で作る（通信をしない）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import test_report_render as trr  # noqa: E402
from core import fixedtext, output, reasons  # noqa: E402
from report import outline, report_render  # noqa: E402
from runlog import run_log  # noqa: E402

RUN = trr.RUN
CODE = "CUSTOMER_DYNAMIC_UNSUPPORTED"
LINE = "顧客の環境への動的確認（動いている環境に要求を送る確認）は、この診断では行いません。"
IMPACTS = {"audit": "動的確認を行わず、静的・依存・設定の診断だけを行う", "retest": "動的確認を行わず、静的の再検査だけを行う"}
CONSENT = {"selected": ["ai", "personal", "return"]}
RETEST = {"mode": "retest", "findings": [{"n": 1, "state": "fix_pending"}], "events": [{"name": "retest_selected", "finding_ids": [1]}]}
SPECS = {
    "customer_audit": {"asset": "customer", "consent": CONSENT, "findings": [{"n": 1}]},
    "customer_retest": dict(RETEST, asset="customer", consent=CONSENT),
    "self_audit": {"asset": "self", "findings": [{"n": 1}]},
    "company_retest": dict(RETEST, asset="company"),
}
EVENT_FIELDS = ("summary_sha256", "detail_sha256", "findings", "tentative", "indeterminate", "not_performed", "annotated", "masked", "residual_masked")


def render(spec):
    """(終了コード, 封筒, 要約, 詳細, report_rendered の出来事の並び)"""
    fixture = trr.Fixture(spec)
    try:
        code, envelope, _line = trr.capture(report_render.main, ["report", "render", "--run", RUN], fixture.env.deps)
        summary, detail = trr.read_reports(envelope)
        events = [event for event in run_log.load(fixture.env.deps, fixture.env.ctx())["events"] if event.get("name") == report_render.EVENT_NAME]
        return code, envelope, summary.decode("utf-8"), detail.decode("utf-8"), events
    finally:
        fixture.close()


def section(detail, name):
    """詳細の節（report/outline.py の節の id。見出しから次の章か節まで）"""
    start = detail.index("\n### " + outline.section(name) + "\n") + 1
    ends = [detail.find(mark, start) for mark in ("\n## ", "\n### ")]
    return detail[start : min([end for end in ends if end >= 0] or [len(detail)])]


def expected_block(mode):
    item = reasons.book().get(CODE)
    return "\n".join(
        [
            LINE,
            "- " + fixedtext.get("FT-M.customer"),
            "- 何が起きたか: " + item["what"],
            "- 影響: " + IMPACTS[mode],
            "- 次の手段: " + item["next"],
            "- 理由コード: " + CODE,
        ]
    )


class CustomerDynamicReport(unittest.TestCase):
    def tearDown(self):
        output.configure(sanitizer=None)

    def test_ld76_report_lines(self):
        for name in ("customer_audit", "customer_retest", "self_audit", "company_retest"):
            spec = SPECS[name]
            mode = spec.get("mode", "audit")
            with self.subTest(case=name):
                code, envelope, summary, detail, _events = render(spec)
                self.assertEqual((code, envelope["exit"]), (0, 0))
                self.assertLessEqual(summary.count("\n"), report_render.SUMMARY_MAX_LINES)
                coverage = section(detail, "limits")
                notes = section(detail, "notes")
                if spec["asset"] == "customer":
                    self.assertIn(LINE, summary)
                    self.assertIn("- " + LINE, notes)
                    self.assertIn(expected_block(mode), coverage)
                    # 版を約束しない（「次の版」「0.1.x」で対応すると書かない）
                    self.assertNotIn("0.1.x", coverage)
                else:
                    for text in (summary, detail):
                        self.assertNotIn(LINE, text)
                        self.assertNotIn(fixedtext.get("FT-M.customer"), text)


class ReportEvent(unittest.TestCase):
    def tearDown(self):
        output.configure(sanitizer=None)

    def test_ld77_event_ledger_seq(self):
        code, envelope, _summary, _detail, events = render(SPECS["self_audit"])
        self.assertEqual(code, 0)
        self.assertEqual(len(events), 1)
        self.assertGreater(envelope["data"]["ledger_rows"], 0)
        self.assertEqual(events[0]["ledger_seq"], envelope["data"]["ledger_rows"])
        # 既存の欄は残る
        for key in EVENT_FIELDS:
            self.assertIn(key, events[0])


if __name__ == "__main__":
    unittest.main()
