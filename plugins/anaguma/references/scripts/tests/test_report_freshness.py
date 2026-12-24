"""報告書の参照資料の行（report/sections.py の reference_note・reference_dates_text と、材料の
refresh/refresh_scan.py の freshness_summary。AC-27）の L1。

確認の目安（next_review_due）を過ぎた資料の件数・資産ごとの内訳・添え書きは、報告書（要約と詳細）のどこにも出さない
（目安を過ぎた資料は、メンテナの点検のコマンドの報告に「要更新 期限切れ」として出る）。留意事項（要約と詳細）には、
資料の記入の不備か読めない資産があるときだけ「参照資料: 記入の不備 N 件・読めない資産 N 件」（0 の項は書かない）を出す。
詳細の付録の参照資料には「参照資料の確認日: 最も古い確認日 X」の 1 行を出し、記入の不備・読めない資産が 0 でなければ同じ行に
件数を足す。点検の記録（last_checked）・次回の予定日・点検の状態の警告は出さない。
通しの試験の材料は tests/test_report_render.py の Fixture で作り、鮮度の材料だけを差し替える（通信をしない）。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import datetime
import os
import unittest
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
sys.path[:0] = [item for item in (os.path.dirname(_TESTS), _TESTS) if item not in sys.path]

import refresh_support  # noqa: E402
import test_report_render as trr  # noqa: E402
from core import jsonio, knowledge, output  # noqa: E402
from refresh import refresh_scan  # noqa: E402
from report import outline, report_render, sections  # noqa: E402

RUN = trr.RUN
SPEC = {"asset": "self", "findings": [{"n": 1}]}
# 報告書のどこにも出さない語（確認の目安を過ぎた資料の件数の行・内訳・添え書きと、点検の記録・予定・状態の警告）
HIDDEN = ("目安を過ぎ", "確認の目安", "参照資料の鮮度", "（内訳: ", "前回の成功日", "点検の状態", "次回予定日", "月次の目安", "last_checked")
DATE_LINE = "- 参照資料の確認日: 最も古い確認日 "
NOTE_HEAD = "- " + sections.REFERENCE_NOTE


def past_due_day():
    """実物の知識資産のどれかが確認の目安を過ぎる最初の日（最も早い next_review_due の翌日）"""
    dues = []
    for name in knowledge.ASSETS:
        data = knowledge.load(name)
        units = list(knowledge.items(name, data)) + [table for _where, table in knowledge.tables(name, data)]
        dues.extend(unit["next_review_due"] for unit in units if isinstance(unit.get("next_review_due"), str))
    if not dues:
        raise AssertionError("知識資産に next_review_due がありません")
    return datetime.date.fromisoformat(min(dues)) + datetime.timedelta(days=1)


def section(detail, name):
    """詳細の節（report/outline.py の節の id。見出しから次の章か節まで）の行"""
    start = detail.index("\n### " + outline.section(name) + "\n") + 1
    ends = [detail.find(mark, start) for mark in ("\n## ", "\n### ")]
    return detail[start : min([end for end in ends if end >= 0] or [len(detail)])].split("\n")


def reference_lines(text):
    """参照資料の確認日と状態の行"""
    return [line for line in text.split("\n") if "最も古い確認日" in line or line.startswith("- 参照資料")]


class ReferenceText(unittest.TestCase):
    """留意事項と付録の行の部品"""

    BASE = {"oldest_reviewed": "2026-11-22", "invalid": 0, "asset_errors": []}

    def test_note_only_for_problems(self):
        """留意事項の行は、記入の不備か読めない資産があるときだけ（0 の項は書かない）"""
        self.assertIsNone(sections.reference_note(self.BASE))
        # 目安を過ぎた件数と資産ごとの件数が材料にあっても出さない
        past_due = dict(self.BASE, expired=38, by_asset={"sources": {"total": 36, "expired": 12, "invalid": 0}})
        self.assertIsNone(sections.reference_note(past_due))
        self.assertEqual(sections.reference_note(dict(past_due, invalid=2)), "診断に使った資料（診断項目の一覧・出典一覧など）: 記入の不備 2 件")
        self.assertEqual(sections.reference_note(dict(past_due, asset_errors=["sources"])), sections.REFERENCE_NOTE + "読めない資産 1 件")
        self.assertEqual(sections.reference_note(dict(past_due, invalid=2, asset_errors=["sources", "standards"])),
                         sections.REFERENCE_NOTE + "記入の不備 2 件・読めない資産 2 件")

    def test_dates_text(self):
        """付録の行は最も古い確認日。記入の不備・読めない資産が 0 でなければ同じ行に件数を足す"""
        self.assertEqual(sections.reference_dates_text(dict(self.BASE, expired=38)), "参照資料の確認日: 最も古い確認日 2026-11-22")
        self.assertEqual(sections.reference_dates_text(dict(self.BASE, invalid=3)), "参照資料の確認日: 最も古い確認日 2026-11-22・記入の不備 3 件")
        self.assertEqual(sections.reference_dates_text(dict(self.BASE, oldest_reviewed=None, invalid=2, asset_errors=["sources"])),
                         "参照資料の確認日: 最も古い確認日 不明・記入の不備 2 件・読めない資産 1 件")

    def test_malformed_material(self):
        """材料の形が違っても値を作らない（日付でない値は「不明」、件数は出さない）"""
        for fresh in (None, [], "x", {"oldest_reviewed": 20261122, "invalid": True, "asset_errors": "sources"},
                      {"oldest_reviewed": "2026-02-30", "invalid": -1, "asset_errors": None},
                      {"oldest_reviewed": "2026/11/22", "invalid": "2", "asset_errors": {"sources": 1}}):
            with self.subTest(fresh=repr(fresh)):
                self.assertIsNone(sections.reference_note(fresh))
                self.assertEqual(sections.reference_dates_text(fresh), "参照資料の確認日: 最も古い確認日 不明")

    def test_real_assets_past_due(self):
        """実物の知識資産が目安を過ぎた日の材料（freshness_summary）からも、件数の行を作らない"""
        later = past_due_day()
        self.assertGreater(refresh_scan.scan(later)["summary"]["expired"], 0)
        fresh = refresh_scan.freshness_summary(later)
        self.assertIsNone(sections.reference_note(fresh))
        self.assertEqual(sections.reference_dates_text(fresh), "参照資料の確認日: 最も古い確認日 " + fresh["oldest_reviewed"])


class ReportedReferences(unittest.TestCase):
    """報告書 2 ファイルの通し（Fixture の対象に report render を当てる）"""

    def tearDown(self):
        output.configure(sanitizer=None)

    def render(self, material=None, on=None):
        """(要約, 詳細, その実行の今日)。material を渡せば、鮮度の材料（freshness_summary の返り値）をそれに差し替える。
        on（日付）を渡せば、その日の時計（UTC の 3 時）で報告書を作る"""
        fixture = trr.Fixture(SPEC)
        try:
            if on is not None:
                fixture.env.clock.value = refresh_support.noon_jst(on)
            argv = ["report", "render", "--run", RUN]
            if material is None:
                code, envelope, _line = trr.capture(report_render.main, argv, fixture.env.deps)
            else:
                with mock.patch.object(refresh_scan, "freshness_summary", return_value=material) as patched:
                    code, envelope, _line = trr.capture(report_render.main, argv, fixture.env.deps)
                # 差し替えた材料が報告書に届いている（空の合格にしない）
                self.assertEqual(patched.call_count, 1)
            self.assertEqual((code, envelope["exit"]), (0, 0), envelope)
            summary, detail = trr.read_reports(envelope)
            return summary.decode("utf-8"), detail.decode("utf-8"), refresh_scan.local_today(fixture.env.deps)
        finally:
            fixture.close()

    def assert_hidden(self, summary, detail):
        for name, text in (("summary", summary), ("detail", detail)):
            for word in HIDDEN:
                self.assertNotIn(word, text, name)

    def test_past_due_not_shown(self):
        """確認の目安を過ぎた資料があっても、要約と詳細のどちらにも「目安を過ぎた」の語と件数・内訳・添え書きが出ない"""
        material = refresh_scan.scan(past_due_day())["summary"]
        # 材料に目安を過ぎた件数と資産ごとの件数がある（記入の不備と読めない資産は無い）
        self.assertGreater(material["expired"], 0)
        self.assertTrue(any(entry["expired"] for entry in material["by_asset"].values()))
        self.assertEqual((material["invalid"], material["asset_errors"]), (0, []))
        summary, detail, _today = self.render(material)
        self.assert_hidden(summary, detail)
        for name, text in (("summary", summary), ("detail", detail)):
            for line in reference_lines(text):
                self.assertNotIn("%d 件" % material["expired"], line, name)
                self.assertNotIn("件", line, name)
        # 留意事項に参照資料の行は無く、詳細の付録に確認日の 1 行だけ
        self.assertEqual(reference_lines(summary), [])
        self.assertEqual(reference_lines(detail), [DATE_LINE + material["oldest_reviewed"]])
        self.assertIn(DATE_LINE + material["oldest_reviewed"], section(detail, "sources"))

    def test_problems_shown(self):
        """資料の記入の不備と読めない資産は、詳細の留意事項と付録に件数が出る（0 の項は書かない）。顧客に渡すことのある要約には、診断できた範囲に
        関わる、読めない資料だけを書く（記入の不備は、受託側が直す物）"""
        base = refresh_scan.scan(past_due_day())["summary"]
        self.assertGreater(base["expired"], 0)
        cases = (
            ({"invalid": 2, "asset_errors": ["sources"]}, "記入の不備 2 件・読めない資産 1 件"),
            ({"invalid": 3, "asset_errors": []}, "記入の不備 3 件"),
            ({"invalid": 0, "asset_errors": ["sources", "standards"]}, "読めない資産 2 件"),
        )
        for change, counts in cases:
            with self.subTest(counts=counts):
                summary, detail, _today = self.render(dict(base, **change))
                errors = len(change["asset_errors"])
                self.assertEqual("- " + sections.UNREADABLE_NOTE % errors in summary.split("\n"), errors > 0)
                self.assertNotIn("記入の不備", summary)
                self.assertIn(NOTE_HEAD + counts, section(detail, "notes"))
                self.assertIn("%s%s・%s" % (DATE_LINE, base["oldest_reviewed"], counts), section(detail, "sources"))
                self.assert_hidden(summary, detail)

    def test_overview_date_line(self):
        """実物の知識資産の材料で、詳細の付録に「参照資料の確認日: 最も古い確認日 X」が出る（要約には出ない）。報告書は、資産に
        記録した日付の最も新しい日に作る（それより前の日では、確認日が未来の日付として欄の不正に数える）"""
        recorded = refresh_support.recorded_through()
        summary, detail, today = self.render(on=recorded)
        self.assertEqual(today, recorded)
        expected = refresh_scan.scan(today)["summary"]
        self.assertEqual((expected["invalid"], expected["asset_errors"]), (0, []))
        jsonio.parse_date(expected["oldest_reviewed"])
        self.assertIn(DATE_LINE + expected["oldest_reviewed"], section(detail, "sources"))
        self.assertEqual(reference_lines(detail), [DATE_LINE + expected["oldest_reviewed"]])
        self.assertEqual(reference_lines(summary), [])
        self.assert_hidden(summary, detail)


if __name__ == "__main__":
    unittest.main()
