# 上限で止めた段の観点の網羅（LD-79 の (5)。fix-ld71 の報告の形）の L1
# - 静的の p0001 が観点を「異常なし」と記録し、p0002 が診断全体の上限で未完了のとき、「診断の種類」の静的は SKIPPED（診断全体の
#   上限で未完了）で、静的の観点の行を「異常なし」にしない: 指摘ありは「指摘あり」・実施済み（一部未判定）、それ以外は
#   「未実施（診断全体の上限で未完了）」（ほかの未判定の理由の記録があっても上限を示す）
# - 上限に当たらない段（依存・設定）の観点と、依存の照会の失敗（LD-74）の表示は変えない。上限が無ければ従来どおり「異常なし」
# - fix-ld71 の再現の形（再試行の上限・静的だけの観点にすべて「異常なし」の記録）は B28 を回して detail.md の行で確かめる
# 材料は tests/test_report_render.py の Fixture で作る（一時フォルダの中だけ。通信をしない）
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
from core import knowledge, output  # noqa: E402
from ledger import coverage  # noqa: E402
from report import report_render, sections  # noqa: E402

RUN = trr.RUN
AUDIT = [item for item in knowledge.items("viewpoints") if item.get("release") == "0.1.0" and item.get("coverage_scope") == "audit"]
STATIC = [item["id"] for item in AUDIT if "static" in (item.get("areas") or [])]
OTHERS = [item["id"] for item in AUDIT if "static" not in (item.get("areas") or [])]
DEPS = [item["id"] for item in AUDIT if (item.get("areas") or []) == ["deps"]]
FOUND = STATIC[0]  # 指摘ありの観点
BLOCKED = STATIC[1]  # 上限より前に並ぶ未判定の理由（id_outside_packet）の記録もある観点
WORK = {
    "limit": {"which": "agents", "label": "エージェントの起動の回数", "value": 40, "at": "2026-11-23T01:30:00.000Z", "incomplete": 1},
    "packets": [{"id": "p0001", "area": "static", "status": "done"}, {"id": "p0002", "area": "static", "status": "incomplete"}],
}
LIMIT = "未実施（%s）" % coverage.REASON_LABELS["limit_exceeded"]
# fix-ld71 の再現の形（再試行の上限・p0001 は発行済み・p0002 は未完了・静的だけの観点にすべて「異常なし」の記録）
STATIC_ONLY = [item["id"] for item in AUDIT if (item.get("areas") or []) == ["static"]]
RETRIES_WORK = {
    "limit": {"which": "retries", "label": "再試行の回数", "value": 0, "at": "p0002", "incomplete": 1},
    "packets": [{"id": "p0001", "area": "static", "status": "issued"}, {"id": "p0002", "area": "static", "status": "incomplete"}],
}


def coverage_event(lookup_failed=False):
    """観点ごとの判定の記録（静的の p0001 と依存・設定の packet の取り込み）"""
    entries = [[vid, "clean", None] for vid in STATIC + OTHERS if vid != FOUND]
    entries += [[FOUND, "finding", None], [BLOCKED, "blocked", "id_outside_packet"]]
    if lookup_failed:
        entries += [[vid, "blocked", coverage.lookup_failed_reason(2)] for vid in DEPS]
    return {"name": "ledger_ingest", "coverage": entries}


def compose(limit=True, lookup_failed=False):
    """(Report, 詳細の本文)。上限の記録（tmp/work.json）の有無と、依存の照会の失敗の記録の有無を選ぶ"""
    spec = {"asset": "self", "events": [coverage_event(lookup_failed)]}
    if limit:
        spec["tmp"] = {"work": WORK}
    fixture = trr.Fixture(spec)
    try:
        m = report_render.collect(fixture.env.deps, RUN)
        _summary, detail, report = report_render.compose(m)
        return report, detail
    finally:
        fixture.close()


def render_detail(found=None):
    """fix-ld71 の再現の形で B28（report render）を回し、(終了コード, detail.md の行)。found は指摘ありにする観点"""
    entries = [[vid, "finding" if vid == found else "clean", None] for vid in STATIC_ONLY]
    fixture = trr.Fixture({"asset": "self", "events": [{"name": "ledger_ingest", "coverage": entries}], "tmp": {"work": RETRIES_WORK}})
    try:
        code, envelope, _line = trr.capture(report_render.main, ["report", "render", "--run", RUN], fixture.env.deps)
        _summary, detail = trr.read_reports(envelope)
        return code, detail.decode("utf-8").splitlines()
    finally:
        fixture.close()


class LimitCoverage(unittest.TestCase):
    def tearDown(self):
        output.configure(sanitizer=None)

    def test_ld79_b28_detail_rows(self):
        # 上限前は「| 静的 | 未実施（…） |」なのに静的の観点の行が「| 異常なし | 実施済み |」だった形を、detail.md の行で確かめる
        self.assertTrue(STATIC_ONLY)
        skipped = "未実施（%s）" % coverage.REASON_LABELS["limit_exceeded"]
        for found in (None, STATIC_ONLY[0]):
            with self.subTest(found=found):
                code, lines = render_detail(found)
                self.assertEqual(code, 0)
                self.assertEqual(len([line for line in lines if line.startswith("| %s | %s |" % (sections.AREA_TEXTS["static"], skipped))]), 1)
                for vid in STATIC_ONLY:
                    row = [line for line in lines if line.startswith("| %s |" % vid)]
                    self.assertEqual(len(row), 1, vid)
                    self.assertNotIn("| 異常なし |", row[0])
                    if vid == found:
                        self.assertTrue(row[0].endswith(" | 指摘あり | 実施済み（一部未判定） |"), row[0])
                    else:
                        self.assertTrue(row[0].endswith(" | %s | 未実施 |" % LIMIT), row[0])

    def test_ld79_limited_area_rows(self):
        self.assertTrue(len(STATIC) >= 3 and OTHERS and DEPS)
        report, detail = compose()
        cov = report.coverage
        rows = dict((row["viewpoint_id"], row) for row in cov["rows"])
        self.assertEqual(cov["area_status"]["static"], {"status": "skipped", "reason": "limit_exceeded"})
        self.assertIn("| %s | 未実施（%s） |" % (sections.AREA_TEXTS["static"], coverage.REASON_LABELS["limit_exceeded"]), detail)
        for vid in STATIC:
            row = rows[vid]
            with self.subTest(viewpoint=vid):
                self.assertNotEqual(row["result"], "clean")
                if vid == FOUND:
                    self.assertEqual((row["result"], row["partial"]), ("finding", True))
                    self.assertEqual((report.row_result(row), report.row_group(row)), ("指摘あり", "実施済み（一部未判定）"))
                else:
                    self.assertEqual((row["result"], row["reason"]), ("not_performed", "limit_exceeded"))
                    self.assertEqual(report.row_result(row), LIMIT)
        # 上限に当たらない段の観点は「異常なし」のまま
        for vid in OTHERS:
            self.assertEqual(rows[vid]["result"], "clean", vid)
        self.assertEqual(
            report.coverage_line(),
            "診断範囲: 未完了（未実施 %d 項目・一部未判定 1 項目）" % (len(STATIC) - 1),
        )

    def test_ld79_without_limit_unchanged(self):
        report, _detail = compose(limit=False)
        rows = dict((row["viewpoint_id"], row) for row in report.coverage["rows"])
        self.assertEqual(report.coverage["area_status"]["static"], {"status": "performed", "reason": None})
        self.assertEqual((rows[FOUND]["result"], rows[FOUND]["partial"]), ("finding", False))
        self.assertEqual((rows[BLOCKED]["result"], rows[BLOCKED]["reason"]), ("not_performed", "id_outside_packet"))
        for vid in STATIC[2:]:
            self.assertEqual(rows[vid]["result"], "clean", vid)

    def test_ld79_keeps_lookup_failed(self):
        # 依存の照会の失敗（LD-74）は依存の段の表示のまま。上限は静的の段だけに効く
        report, detail = compose(lookup_failed=True)
        cov = report.coverage
        rows = dict((row["viewpoint_id"], row) for row in cov["rows"])
        failed = coverage.lookup_failed_reason(2)
        self.assertEqual(cov["area_status"]["deps"], {"status": "skipped", "reason": failed})
        self.assertIn("| %s | 未実施（%s） |" % (sections.AREA_TEXTS["deps"], coverage.reason_label(failed)), detail)
        for vid in DEPS:
            self.assertEqual((rows[vid]["result"], rows[vid]["reason"]), ("not_performed", failed), vid)
        self.assertEqual((rows[STATIC[2]]["result"], rows[STATIC[2]]["reason"]), ("not_performed", "limit_exceeded"))


if __name__ == "__main__":
    unittest.main()
