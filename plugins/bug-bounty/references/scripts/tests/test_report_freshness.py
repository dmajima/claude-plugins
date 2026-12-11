"""報告書の参照資料の鮮度の行（report/report_render.py の freshness_text・freshness_breakdown。AC-27）の L1。

点検はメンテナが必要なときに /bug-bounty:check-refs で行い、定期の実行を前提にしない。報告書の鮮度の行は、確認日
（last_reviewed）の最も古い日と、確認の目安（next_review_due）を過ぎた資料の件数を出す。目安を過ぎても診断は止めず、
古さを隠さないため、実施概要には資産ごとの内訳と、目安を過ぎた資料も使う旨を添える。点検の記録（last_checked）・
次回の予定日・点検の状態の警告は出さない。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import datetime
import os
import re
import unittest

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

from core import knowledge  # noqa: E402
from refresh import refresh_scan  # noqa: E402
from report import report_render  # noqa: E402

LINE = re.compile(r"参照資料の鮮度: 最も古い確認日 ([0-9]{4}-[0-9]{2}-[0-9]{2}|不明)・確認の目安を過ぎた資料 ([0-9]+) 件")
NOT_SHOWN = ("期限切れ", "前回の成功日", "点検の状態", "次回予定日", "月次の目安", "last_checked")


def summary(expired=0, invalid=0, oldest="2026-11-22", by_asset=None, asset_errors=()):
    return {"total": 10, "valid": 10 - expired - invalid, "expired": expired, "invalid": invalid, "oldest_reviewed": oldest,
            "by_asset": by_asset or {}, "asset_errors": list(asset_errors)}


class FreshnessText(unittest.TestCase):
    def assert_plain(self, text):
        for word in NOT_SHOWN:
            self.assertNotIn(word, text)

    def test_none_expired(self):
        text = report_render.freshness_text(summary())
        self.assertEqual(text, "参照資料の鮮度: 最も古い確認日 2026-11-22・確認の目安を過ぎた資料 0 件")
        self.assertEqual(report_render.freshness_breakdown(summary()), "")
        self.assert_plain(text)

    def test_expired_with_breakdown(self):
        by_asset = {
            "sources": {"total": 36, "expired": 12, "invalid": 0},
            "compromised": {"total": 22, "expired": 22, "invalid": 0},
            "viewpoints": {"total": 116, "expired": 3, "invalid": 0},
            "dynamic-classes": {"total": 28, "expired": 1, "invalid": 0},
            "standards": {"total": 98, "expired": 0, "invalid": 0},
        }
        fresh = summary(expired=38, by_asset=by_asset)
        text = report_render.freshness_text(fresh)
        self.assertEqual(text, "参照資料の鮮度: 最も古い確認日 2026-11-22・確認の目安を過ぎた資料 38 件")
        extra = report_render.freshness_breakdown(fresh)
        # 内訳は core/knowledge の ASSETS の順で、0 件の資産を出さない
        self.assertEqual(extra, "（内訳: 観点表 3 件・既知の侵害版の一覧 22 件・動的確認のクラス表 1 件・出典一覧 12 件。"
                                "目安を過ぎた資料も診断に使い、確認日より後の変化を含まないことがあります）")
        self.assertNotIn("基準対応", extra)
        self.assert_plain(text + extra)

    def test_invalid_and_unreadable(self):
        text = report_render.freshness_text(summary(invalid=2, oldest=None, asset_errors=["sources"]))
        self.assertEqual(text, "参照資料の鮮度: 最も古い確認日 不明・確認の目安を過ぎた資料 0 件・欄の不正 2 件・読めない資産 1 件")

    def test_malformed_material(self):
        """材料の形が違っても値を作らない（件数は 0、内訳は空）"""
        for fresh in (None, [], "x", {"expired": True, "invalid": -1, "by_asset": []},
                      {"expired": 1, "by_asset": {"sources": {"expired": "1"}, "compromised": None, "viewpoints": {"expired": False}}}):
            with self.subTest(fresh=repr(fresh)):
                text = report_render.freshness_text(fresh)
                self.assertRegex(text, LINE)
                self.assertNotIn("欄の不正", text)
                self.assertEqual(report_render.freshness_breakdown(fresh), "")

    def test_labels_cover_assets(self):
        """内訳の表示名は知識資産のすべてにある（資産の名前をそのまま出さない）"""
        self.assertEqual(sorted(report_render.FRESHNESS_LABELS), sorted(knowledge.ASSETS))


class FreshnessFromAssets(unittest.TestCase):
    """実物の知識資産の走査から作った行（期限の翌日にして、目安を過ぎた件数と内訳の合計が走査と同じ）"""

    def test_real_assets_past_due(self):
        dues = []
        for name in knowledge.ASSETS:
            data = knowledge.load(name)
            units = list(knowledge.items(name, data)) + [table for _where, table in knowledge.tables(name, data)]
            dues.extend(unit["next_review_due"] for unit in units if isinstance(unit.get("next_review_due"), str))
        self.assertTrue(dues)
        later = datetime.date.fromisoformat(min(dues)) + datetime.timedelta(days=1)
        fresh = refresh_scan.freshness_summary(later)
        self.assertGreater(fresh["expired"], 0)
        found = LINE.fullmatch(report_render.freshness_text(fresh))
        self.assertIsNotNone(found)
        self.assertEqual(int(found.group(2)), fresh["expired"])
        self.assertEqual(found.group(1), fresh["oldest_reviewed"])
        extra = report_render.freshness_breakdown(fresh)
        numbers = [int(value) for value in re.findall(r" ([0-9]+) 件", extra)]
        self.assertEqual(sum(numbers), fresh["expired"])
        self.assertNotIn("last_success", fresh)

    def test_no_breakdown_before_due(self):
        """どの目安よりも前の日は、目安を過ぎた資料 0 件で内訳なし"""
        fresh = refresh_scan.freshness_summary(datetime.date(2026, 11, 23))
        self.assertEqual(fresh["expired"], 0)
        self.assertEqual(report_render.freshness_breakdown(fresh), "")


if __name__ == "__main__":
    unittest.main()
