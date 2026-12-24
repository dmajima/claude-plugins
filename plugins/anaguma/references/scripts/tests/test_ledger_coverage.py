"""網羅の閉包の L1（AC-42・AC-51 の「異常なし」にならない行）。表は tables/ac42_coverage.json。

観点表の全項目に 指摘なし / 指摘あり / 対象外 / 範囲外 / 対象外（この診断では扱わない）/ 未実施（理由）のどれかが付く。
未判定は blocked（未実施）、LLM の除外は blocked、観点表の増減で穴が黙って消えない。
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

import ledger_support as support  # noqa: E402
from core import knowledge  # noqa: E402
from ledger import coverage  # noqa: E402


def _records(raw):
    return dict((vid, [{"result": result, "reason": reason} for result, reason in items]) for vid, items in raw.items())


class CoverageTable(unittest.TestCase):
    def test_ac42_rows(self):
        table = support.load_table("ac42_coverage.json")
        viewpoints = table["viewpoints"]
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                given = row["input"]
                result = coverage.closure(
                    viewpoints, given["areas"], _records(given["records"]), not_applicable=given.get("not_applicable"), area_skips=given.get("area_skips")
                )
                rows = dict((item["viewpoint_id"], item) for item in result["rows"])
                for vid, (expected, reason) in row["expect"]["rows"].items():
                    self.assertEqual((rows[vid]["result"], rows[vid]["reason"]), (expected, reason), vid)
                if "partial" in row["expect"]:
                    self.assertEqual(sorted(vid for vid, item in rows.items() if item["partial"]), row["expect"]["partial"])
                if "fixed" in row["expect"]:
                    self.assertEqual([item["viewpoint_id"] for item in result["fixed_notes"]], row["expect"]["fixed"])
                if "other" in row["expect"]:
                    self.assertEqual(result["other_mode"], row["expect"]["other"])
                if "unknown" in row["expect"]:
                    self.assertEqual(result["unknown_viewpoints"], row["expect"]["unknown"])
                self.assertEqual(result["annotated"], row["expect"]["annotated"])
                # 全項目に結果がある（表の行 + 固定注記 + audit の外 = 観点表の項目の数）
                self.assertEqual(len(result["rows"]) + len(result["fixed_notes"]) + len(result["other_mode"]), len(viewpoints))
                self.assertEqual(sum(result["counts"].values()), len(result["rows"]))
                # 報告書の区分の語は、結果ごとに 1 つに決まる
                self.assertEqual(coverage.REPORT_GROUPS, {"clean": "実施済み", "finding": "実施済み", "not_applicable": "対象外", "out_of_scope": "対象外",
                                                          "unsupported": "対象外（この診断では扱わない）", "not_performed": "未実施"})
                for item in result["rows"]:
                    self.assertIn(item["result"], coverage.RESULTS)
                    self.assertIn(item["result"], coverage.REPORT_GROUPS)

    def test_real_viewpoints_have_no_silent_gap(self):
        """実際の観点表: 判定の記録が無ければ 0.1.0 の audit の観点はすべて未実施（判定の記録なし）。項目の追加でも穴は消えない"""
        items = knowledge.items("viewpoints")
        result = coverage.closure(items, ["static", "config", "deps"], {})
        self.assertEqual(len(result["rows"]) + len(result["fixed_notes"]) + len(result["other_mode"]), len(items))
        current = [item for item in items if item.get("release") == "0.1.0" and item.get("coverage_scope") == "audit"]
        self.assertTrue(current)
        rows = dict((item["viewpoint_id"], item) for item in result["rows"])
        for item in current:
            self.assertEqual(rows[item["id"]]["result"], "not_performed")
        grown = list(items) + [{"id": "VP-NEW-01", "title": "足した観点", "release": "0.1.0", "coverage_scope": "audit", "areas": ["static"]}]
        records = dict((item["id"], [{"result": "clean", "reason": None}]) for item in current)
        after = coverage.closure(grown, ["static", "config", "deps"], records)
        added = [row for row in after["rows"] if row["viewpoint_id"] == "VP-NEW-01"][0]
        self.assertEqual((added["result"], added["reason"]), ("not_performed", "undetermined"))
        self.assertTrue(after["annotated"])

    def test_merge_records_from_events(self):
        events = [
            {"name": "ledger_ingest", "coverage": [{"viewpoint_id": "VP-S1", "result": "clean", "reason": None}, {"viewpoint_id": "VP-S1", "result": "finding", "reason": None}]},
            {"name": "ledger_ingest", "coverage": [{"viewpoint_id": "VP-C1", "result": "not_applicable", "reason": None}, {"viewpoint_id": "VP-C1", "result": "blocked", "reason": "undetermined"}]},
            {"name": "plan_created", "coverage": [{"viewpoint_id": "VP-X", "result": "clean"}]},
        ]
        merged = coverage.merge_records(events)
        self.assertEqual(sorted(merged), ["VP-C1", "VP-S1"])
        self.assertEqual([item["result"] for item in merged["VP-C1"]], ["blocked"])
        status = coverage.area_status(["static"], {"static": "limit_exceeded"})
        self.assertEqual(status["static"], {"status": "skipped", "reason": "limit_exceeded"})
        self.assertEqual(status["deps"]["reason"], "area_not_selected")


if __name__ == "__main__":
    unittest.main()
