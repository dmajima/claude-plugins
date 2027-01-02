"""報告書（B28 `report render`）の、取り込みの終わっていない packet（H-1。LD-131 の補いの (c)）の L1。

発行済み（作業の状態 work.json）で実行記録に取り込みの終わり（ok か blocked）が無い packet は、上限の未判定（LD-79 の (5) の
_limit_records）と同じ形で、その packet の範囲を未判定にする:
- 観点: packet のファイルの viewpoint_ids（読めなければその段の観点すべて）に未判定（not_ingested）の記録を足す。同じ観点にほかの
  packet の「異常なし」があっても「異常なし」にしない（指摘ありは「実施済み（一部未判定）」、それ以外は「未実施（取り込みの
  終わっていない packet …）」）。その段の「診断の種類」は 「未実施」。上限で止めた段は上限の表示を先にする
- ファイル: 詳細の診断範囲の章の一覧に packet・担当・段・試行・ファイル（10 件まで。残りは件数）。要約には件数だけ（所在を出さない）
- 封筒: display に 1 行、data.not_ingested に packet の ID
材料は tests/test_report_render.py の Fixture で作る（一時フォルダの中だけ。通信をしない）
"""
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
from report import mask, report_render, sections  # noqa: E402

RUN = trr.RUN
AUDIT = [item for item in knowledge.items("viewpoints") if item.get("release") == "0.1.0" and item.get("coverage_scope") == "audit"]
STATIC = [item["id"] for item in AUDIT if "static" in (item.get("areas") or [])]
STATIC_ONLY = [item["id"] for item in AUDIT if (item.get("areas") or []) == ["static"]]
CONFIG_ONLY = [item["id"] for item in AUDIT if (item.get("areas") or []) == ["config"]]
PENDING_VPS = STATIC_ONLY[:3]  # 取り込みの終わっていない p0002 の packet のファイルの観点
FILES = ["src/pending_%02d.py" % number for number in range(12)]
NOT_INGESTED = "未実施（%s）" % coverage.REASON_LABELS["not_ingested"]
SKIPPED = "未実施（%s）" % coverage.REASON_LABELS["not_ingested"]  # 「診断の種類」の状況
GROUP = "未実施"  # 観点の行の区分
LIMIT_WORK = {"which": "agents", "label": "エージェントの起動の回数", "value": 40, "at": "p0003", "incomplete": 1}


def make_spec(ingested=False, found=None, limit=False):
    """p0001 が観点表の audit の観点すべてを「異常なし」（found は「指摘あり」）と記録し、p0002（静的）が取り込みを待つ材料。
    ingested が真なら p0002 も取り込み済み（対照）。limit が真なら上限で止めた記録（p0003 が未完了）も置く"""
    entries = [[item["id"], "finding" if item["id"] == found else "clean", None] for item in AUDIT]
    events = [{"name": "ledger_ingest", "packet_id": "p0001", "agent": "static-reviewer", "coverage": entries}]
    if ingested:
        events.append({"name": "ledger_ingest", "packet_id": "p0002", "agent": "static-reviewer", "coverage": [[vid, "clean", None] for vid in PENDING_VPS]})
    packets = [
        {"id": "p0001", "area": "static", "agent": "static-reviewer", "status": "issued", "attempt": 1, "files": ["src/done.py"]},
        {"id": "p0002", "area": "static", "agent": "static-reviewer", "status": "issued", "attempt": 1, "files": list(FILES)},
    ]
    if limit:
        packets.append({"id": "p0003", "area": "static", "agent": "static-reviewer", "status": "incomplete", "attempt": 0, "files": []})
    return {"asset": "self", "events": events, "tmp": {"work": {"limit": LIMIT_WORK if limit else None, "packets": packets}}}


class Pending(unittest.TestCase):
    def tearDown(self):
        output.configure(sanitizer=None)

    def fixture(self, packet_file=True, **options):
        fixture = trr.Fixture(make_spec(**options))
        self.addCleanup(fixture.close)
        if packet_file:
            # B16 が書いた packet のファイル（作業の状態は Fixture の work.json のまま）
            fixture.env.write_packet("p0002", {"schema": "bb.packet/1", "agent": "static-reviewer", "area": "static", "attempt": 1,
                                               "viewpoint_ids": list(PENDING_VPS), "files": [{"path": path} for path in FILES],
                                               "candidates": []}, issue=False)
        return fixture

    def compose(self, fixture):
        m = report_render.collect(fixture.env.deps, RUN)
        summary, detail, report = report_render.compose(m)
        return report, summary, detail

    def rows(self, report):
        return dict((row["viewpoint_id"], row) for row in report.coverage["rows"])

    def test_pending_viewpoints_are_not_clean(self):
        self.assertTrue(len(STATIC_ONLY) > len(PENDING_VPS) and CONFIG_ONLY)
        report, _summary, _detail = self.compose(self.fixture())
        self.assertEqual([item["id"] for item in report.pending], ["p0002"])
        self.assertEqual(report.coverage["area_status"]["static"], {"status": "skipped", "reason": "not_ingested"})
        rows = self.rows(report)
        for vid in PENDING_VPS:
            with self.subTest(viewpoint=vid):
                self.assertEqual((rows[vid]["result"], rows[vid]["reason"]), ("not_performed", "not_ingested"))
                self.assertEqual((report.row_result(rows[vid]), report.row_group(rows[vid])), (NOT_INGESTED, GROUP))
        # packet の観点でない観点と、ほかの段の観点は「異常なし」のまま
        for vid in [vid for vid in STATIC_ONLY if vid not in PENDING_VPS] + CONFIG_ONLY:
            with self.subTest(viewpoint=vid):
                self.assertEqual(rows[vid]["result"], "clean")
        self.assertEqual(report.coverage_line(), "診断範囲: 未完了（未実施 %d 項目）" % len(PENDING_VPS))

    def test_finding_viewpoint_is_partial(self):
        report, _summary, _detail = self.compose(self.fixture(found=PENDING_VPS[0]))
        row = self.rows(report)[PENDING_VPS[0]]
        self.assertEqual((row["result"], row["partial"]), ("finding", True))
        self.assertEqual((report.row_result(row), report.row_group(row)), ("指摘あり", "実施済み（一部未判定）"))

    def test_b28_outputs(self):
        fixture = self.fixture()
        code, envelope, _line = trr.capture(report_render.main, ["report", "render", "--run", RUN], fixture.env.deps)
        self.assertEqual((code, envelope["exit"]), (0, 0), envelope)
        summary, detail = (data.decode("utf-8") for data in trr.read_reports(envelope))
        notice = "取り込みの終わっていない packet が 1 件あります"
        self.assertIn(notice, summary)
        self.assertIn(notice, detail)
        # 所在は詳細の一覧だけ（要約にファイルを出さない。一覧の所在は記号を逃がして埋め込む）
        for path in FILES:
            self.assertNotIn(path, summary)
            self.assertNotIn(mask.inline(path), summary)
        self.assertIn("- 取り込みの終わっていない packet の一覧（1 件。範囲は未判定）:", detail)
        listed = [line for line in detail.splitlines() if line.startswith("  - p0002（")]
        self.assertEqual(len(listed), 1, detail)
        self.assertIn("static-reviewer・静的 の段・1 回目の試行・結果の取り込み待ち", listed[0])
        self.assertIn("ファイル 12 件", listed[0])
        self.assertIn("ほか 2 件", listed[0])
        self.assertIn("診断項目 %d 件" % len(PENDING_VPS), listed[0])
        self.assertIn(mask.inline(FILES[0]), listed[0])
        self.assertIn(mask.inline(FILES[9]), listed[0])
        self.assertNotIn(mask.inline(FILES[10]), listed[0])
        self.assertIn("| %s | %s |" % (sections.AREA_TEXTS["static"], SKIPPED), detail)
        for vid in PENDING_VPS:
            row = [line for line in detail.splitlines() if line.startswith("| %s |" % vid)]
            self.assertEqual(len(row), 1, vid)
            self.assertTrue(row[0].endswith(" | %s | %s |" % (NOT_INGESTED, GROUP)), row[0])
        self.assertEqual(envelope["data"]["not_ingested"], ["p0002"])
        self.assertTrue(any(line.startswith("取り込みの終わっていない packet 1 件（p0002）は") for line in envelope["display"]), envelope["display"])

    def test_unreadable_packet_uses_area_viewpoints(self):
        report, _summary, detail = self.compose(self.fixture(packet_file=False))
        rows = self.rows(report)
        for vid in STATIC:
            with self.subTest(viewpoint=vid):
                self.assertNotEqual(rows[vid]["result"], "clean")
        for vid in CONFIG_ONLY:
            self.assertEqual(rows[vid]["result"], "clean", vid)
        self.assertIn("packet のファイルを読めないため、その段の診断項目すべて", detail)
        # ファイルは作業の状態の files（10 件まで）
        self.assertIn("ファイル 12 件", detail)

    def test_ingested_packet_is_unchanged(self):
        report, summary, _detail = self.compose(self.fixture(ingested=True))
        self.assertEqual(report.pending, [])
        self.assertEqual(report.coverage["area_status"]["static"], {"status": "performed", "reason": None})
        rows = self.rows(report)
        for vid in PENDING_VPS:
            self.assertEqual(rows[vid]["result"], "clean", vid)
        self.assertNotIn("取り込みの終わっていない packet", summary)

    def test_limit_is_shown_first(self):
        report, _summary, detail = self.compose(self.fixture(limit=True))
        self.assertEqual(report.coverage["area_status"]["static"], {"status": "skipped", "reason": "limit_exceeded"})
        rows = self.rows(report)
        for vid in PENDING_VPS:
            self.assertEqual((rows[vid]["result"], rows[vid]["reason"]), ("not_performed", "limit_exceeded"), vid)
        # 上限の注記と、取り込みの終わっていない packet の注記の両方を出す
        self.assertIn("診断全体の上限（エージェントの起動の回数）で止めたため、packet 1 件が未完了です", detail)
        self.assertIn("取り込みの終わっていない packet が 1 件あります", detail)

    def test_label(self):
        self.assertEqual(coverage.NOT_INGESTED, "not_ingested")
        self.assertIn("取り込みの終わっていない packet", coverage.reason_label(coverage.NOT_INGESTED))


if __name__ == "__main__":
    unittest.main()
