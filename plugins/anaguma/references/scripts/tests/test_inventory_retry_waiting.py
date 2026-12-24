"""再発行を待つ packet の「未完了」（inventory/work.py の上限の停止。LD-79・AC-54・INV-30）の L1。

- 表 tables/ac54_retry_waiting.json: B16・B17 の呼び出しの並びと、止めたときの data.summary.incomplete・data.limit.incomplete・
  影響の文の件数・work.json の「未完了」の packet。B17 で出し直しを求められたのに上限で出し直せない packet も数える
- 報告書（B28）: その packet の段の観点が「異常なし」にならない（未実施〔診断全体の上限で未完了〕）。work.json は、表の
  1 行目の止め方（再試行の上限 0）で実際に作ったものを報告書の材料（tests/test_report_render.py の Fixture）に渡す
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import re
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import inventory_support as support  # noqa: E402
import test_inventory_work as twork  # noqa: E402
import test_report_render as trr  # noqa: E402
from core import knowledge, output  # noqa: E402
from ledger import coverage  # noqa: E402
from inventory import work  # noqa: E402
from report import report_render, sections  # noqa: E402

TABLE = "ac54_retry_waiting.json"
IMPACT = re.compile(r"packet ([0-9]+) 件を「未完了」")


def run_calls(home, row):
    """表の行の呼び出しを順に行い、(呼び出しごとの (終了コード, 封筒), 最後の work.json)"""
    files = dict(("src/f%02d.py" % i, "x = %d\n" % i) for i in range(row["files"]))
    twork.prepare(home, files, areas=("static",))
    limits = dict(row["limits"], packet_files=1)
    results = []
    for call in row["calls"]:
        if call[0] == "next":
            results.append(twork.next_cmd(home, limits))
        else:
            results.append(twork.retry_cmd(home, call[1], limits))
    return results, home.read_tmp(work.WORK_FILE)


class WaitingTable(unittest.TestCase):
    def test_ac54_waiting_rows(self):
        table = support.load_table(TABLE)
        self.assertEqual(table["ac"], "AC-54")
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                home = support.TempHome()
                try:
                    self.assertEqual(len(row["calls"]), len(row["expect"]))
                    results, doc = run_calls(home, row)
                    for call, expect, (code, env) in zip(row["calls"], row["expect"], results):
                        self._check(call, expect, code, env)
                    incomplete = sorted(packet["id"] for packet in doc["packets"] if packet["status"] == "incomplete")
                    self.assertEqual(incomplete, row["incomplete_ids"])
                    self.assertEqual(doc["limit"]["incomplete"], len(row["incomplete_ids"]))
                finally:
                    home.close()

    def _check(self, call, expect, code, env):
        self.assertEqual((code, env["exit"]), (expect["exit"], expect["exit"]), call)
        data = env["data"]
        if expect["exit"] != 10:
            self.assertEqual((data["packet"]["id"], data["packet"]["attempt"]), (expect["packet"], expect["attempt"]), call)
            return
        self.assertEqual(env["stop"]["code"], "LIMIT_EXCEEDED")
        self.assertEqual(data["limit"]["which"], expect["which"])
        self.assertIsNone(data["packet"])
        # 黙った打ち切り 0: 封筒の summary・limit と影響の文の件数が同じ
        self.assertEqual(data["summary"]["incomplete"], expect["incomplete"], call)
        self.assertEqual(data["limit"]["incomplete"], expect["incomplete"], call)
        impact = [line for line in env["display"] if line.startswith("影響: ")]
        self.assertEqual(len(impact), 1, env["display"])
        shown = IMPACT.search(impact[0])
        self.assertIsNotNone(shown, impact[0])
        self.assertEqual(int(shown.group(1)), expect["incomplete"], impact[0])


def viewpoints_of(area):
    """この版の audit の観点のうち、診断の種類が area だけのもの"""
    out = []
    for item in knowledge.items("viewpoints"):
        if item.get("release") == coverage.RELEASE_CURRENT and item.get("coverage_scope") == "audit" and item.get("areas") == [area]:
            out.append(item["id"])
    return sorted(out)


class WaitingReport(unittest.TestCase):
    """上限で出し直せなかった静的の packet の観点は「異常なし」にならない。設定の観点の「異常なし」は対照"""

    def tearDown(self):
        output.configure(sanitizer=None)

    def test_ac54_waiting_not_clean(self):
        row = next(item for item in support.load_table(TABLE)["rows"] if item["id"] == "ac54-wait-001")
        home = support.TempHome()
        try:
            _results, doc = run_calls(home, row)
        finally:
            home.close()
        static = viewpoints_of("static")
        config = viewpoints_of("config")
        self.assertTrue(static and config)
        work_doc = dict((key, value) for key, value in doc.items() if key not in ("schema", "run_id"))
        spec = {"asset": "self", "events": [{"name": "ledger_ingest", "coverage": [[vid, "clean", None] for vid in config]}],
                "tmp": {"work": work_doc}}
        fixture = trr.Fixture(spec)
        try:
            code, envelope, _line = trr.capture(report_render.main, ["report", "render", "--run", trr.RUN], fixture.env.deps)
            self.assertEqual((code, envelope["exit"]), (0, 0), envelope)
            summary, detail = (data.decode("utf-8") for data in trr.read_reports(envelope))
        finally:
            fixture.close()
        notice = "診断全体の上限（%s）で止めたため、packet 1 件が未完了です" % work.LIMIT_LABELS["retries"]
        self.assertIn(notice, summary)
        self.assertIn(notice, detail)
        skipped = "未実施（%s）" % coverage.REASON_LABELS["limit_exceeded"]
        self.assertIn("| %s | %s |" % (sections.AREA_TEXTS["static"], skipped), detail)
        rows = dict((cells[0], cells[2]) for cells in (line.strip("| ").split(" | ") for line in detail.splitlines()
                                                         if line.startswith("| VP-")) if len(cells) >= 4)
        for vid in static:
            with self.subTest(viewpoint=vid):
                self.assertEqual(rows.get(vid), "未実施（%s）" % coverage.REASON_LABELS["limit_exceeded"])
        for vid in config:
            with self.subTest(viewpoint=vid):
                self.assertEqual(rows.get(vid), coverage.LABELS["clean"])


if __name__ == "__main__":
    unittest.main()
