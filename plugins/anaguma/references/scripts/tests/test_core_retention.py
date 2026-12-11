# core/retention の試験（AC-53。境界は定数から作り、表に値を書き写さない）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import unittest
from datetime import date, datetime, timedelta, timezone

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import jsonio, retention  # noqa: E402

JST = timezone(timedelta(hours=9))
TODAY = date(2026, 11, 23)


def load_table(name):
    with open(os.path.join(_TESTS, "tables", name), encoding="utf-8") as handle:
        return json.load(handle)


def stamp(days_ago, tz=JST):
    """today の days_ago 日前の地域の正午を UTC の時刻にする"""
    local = datetime(TODAY.year, TODAY.month, TODAY.day, 12, 0, 0, tzinfo=tz) - timedelta(days=days_ago)
    return jsonio.iso_utc(local)


def item(kind, days_ago, **extra):
    field = retention.KINDS[kind][1] or "created_at"
    result = {"kind": kind, "path": "x/" + kind, field: stamp(days_ago)}
    result.update(extra)
    return result


class RetentionTable(unittest.TestCase):
    def test_ac53_rows(self):
        table = load_table("ac53_retention.json")
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                kind = row["input"]["kind"]
                limit = retention.limit_days(kind, retention.policy())
                days = (limit or 0) + row["input"]["offset"]
                self.assertEqual(retention.is_due(item(kind, days), TODAY, JST), row["expect"]["due"])

    def test_proposals_and_no_deletion(self):
        items = [item("evidence", retention.EVIDENCE_DAYS + 1), item("consent", retention.RECORDS_DAYS), item("ledger_row", 9999)]
        before = [dict(entry) for entry in items]
        props = retention.proposals(items, TODAY, JST)
        self.assertEqual([entry["kind"] for entry in props], ["evidence"])
        self.assertEqual(props[0]["age_days"], retention.EVIDENCE_DAYS + 1)
        self.assertEqual(items, before)
        self.assertIn("1 件", retention.summary_line(props))
        self.assertIsNone(retention.summary_line([]))

    def test_local_date_boundary(self):
        # UTC の 15:30 は JST の翌日 0:30。日付の差は地域の日付で数える
        ts = "2026-08-24T15:30:00.000Z"
        self.assertEqual(retention.age_days(ts, TODAY, JST), (TODAY - date(2026, 8, 25)).days)
        self.assertEqual(retention.age_days(ts, TODAY, timezone.utc), (TODAY - date(2026, 8, 24)).days)


class RetentionPolicy(unittest.TestCase):
    def test_longer_only_with_basis(self):
        pol = retention.policy({"evidence_days": retention.EVIDENCE_DAYS + 30, "basis": "default"})
        self.assertEqual(pol["evidence_days"], retention.EVIDENCE_DAYS)
        self.assertIn("evidence_days", pol["clamped"])
        pol = retention.policy({"evidence_days": retention.EVIDENCE_DAYS + 30, "basis": "contract"})
        self.assertEqual(pol["evidence_days"], retention.EVIDENCE_DAYS + 30)
        pol = retention.policy({"records_days": 30, "basis": "default"})
        self.assertEqual(pol["records_days"], 30)
        for bad in (0, -1, True, "90", None):
            with self.subTest(bad=bad):
                self.assertEqual(retention.policy({"evidence_days": bad})["evidence_days"], retention.EVIDENCE_DAYS)

    def test_customer_end_lists_customer_items(self):
        items = [
            item("evidence", 1, customer_key="c1"),
            item("consent", 1, customer_key="c1"),
            item("ledger_row", 1, customer_key="c1"),
            item("evidence", 1, customer_key="c2"),
        ]
        listed = retention.customer_end(items, "c1")
        self.assertEqual(sorted(entry["kind"] for entry in listed), ["consent", "evidence"])

    def test_unknown_kind(self):
        with self.assertRaises(ValueError):
            retention.is_due({"kind": "other", "created_at": stamp(1)}, TODAY, JST)


if __name__ == "__main__":
    unittest.main()
