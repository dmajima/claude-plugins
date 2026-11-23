"""知識資産の鮮度の lint の試験（AC-27・LD-51・LD-01。checks/knowledge_lint.py の check）。

表の行: 7 つの資産の項目（と表の全体）の鮮度の 6 欄で、version と source_urls（https）の形・日付の形・未来日・層と確認間隔の対応・
次回確認の目安の計算（last_reviewed + review_interval_days）を確かめる。期限切れは違反にしない。today は注入する。
資産が無い・項目の配列が無いときは違反。
実物: プラグインの知識資産で違反 0 件（kb-ld60 の完了の後に有効にした）。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import copy
import datetime
import json
import os
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import lint_support as ls  # noqa: E402
from checks import knowledge_lint  # noqa: E402

# 実物の知識資産への適用（kb-ld60 の完了の後に有効にした。2026-11-23 のメインの連絡）
APPLY_TO_DISTRIBUTION = True

TODAY = datetime.date(2026, 11, 23)
FRESH = {"version": "1", "last_reviewed": "2026-11-01", "next_review_due": "2026-12-06",
         "source_urls": ["https://example.invalid/"], "tier": "monthly", "review_interval_days": 35}


def item(**change):
    value = dict(FRESH, id="X-1")
    value.update(change)
    return value


def assets():
    return {
        "viewpoints": {"items": [item(id="VP-1")]},
        "viewpoints-seeds": {"seeds": dict(FRESH, items=[item(id="SEED-1")], file_items=[item(id="SEED-F1")])},
        "viewpoints-incidents": {"ipa_10t_2026_tags": dict(FRESH)},
        "standards": {"entries": [item(id="STD-1")], "ipa_crosswalk": dict(FRESH), "ipa_todokede_severity": dict(FRESH)},
        "compromised": {"entries": [item(id="CMP-1")]},
        "dynamic-classes": {"classes": [item(id="DYN-1")], "restrictions": [item(id="RST-1")]},
        "sources": {"sources": [item(id="SRC-1")]},
    }


def tree(change=None, drop=None):
    data = copy.deepcopy(assets())
    if change is not None:
        change(data)
    return dict((knowledge_lint.KNOWLEDGE + name + ".json", json.dumps(value)) for name, value in data.items() if name != drop)


def first(name, **change):
    def apply(data):
        data[name][list(data[name])[0]][0].update(change)
    return apply


ROWS = (
    ("kn-001", tree(), TODAY, []),
    ("kn-002", tree(first("viewpoints", version="")), TODAY, ["knowledge.freshness"]),
    ("kn-003", tree(first("viewpoints", last_reviewed="2026-11-24", next_review_due="2026-12-29")), TODAY, ["knowledge.freshness"]),
    ("kn-004", tree(first("sources", last_reviewed="2026/11/01")), TODAY, ["knowledge.freshness"]),
    ("kn-005", tree(first("compromised", tier="multi_year")), TODAY, ["knowledge.freshness"]),
    ("kn-006", tree(first("standards", review_interval_days=36, next_review_due="2026-12-07")), TODAY, ["knowledge.freshness"]),
    ("kn-007", tree(first("dynamic-classes", next_review_due="2026-12-07")), TODAY, ["knowledge.freshness"]),
    ("kn-008", tree(first("viewpoints", source_urls=["http://example.invalid/"])), TODAY, ["knowledge.freshness"]),
    ("kn-009", tree(), datetime.date(2027, 1, 1), []),
    ("kn-010", tree(drop="sources"), TODAY, ["knowledge.asset"]),
    ("kn-011", tree(lambda data: data.__setitem__("viewpoints", {"other": []})), TODAY, ["knowledge.asset"]),
    ("kn-012", tree(lambda data: data["standards"]["ipa_crosswalk"].pop("tier")), TODAY, ["knowledge.freshness"]),
    ("kn-013", tree(first("sources", review_interval_days="35")), TODAY, ["knowledge.freshness"]),
    ("kn-014", tree(lambda data: data["viewpoints-seeds"]["seeds"].update(last_reviewed="2026-02-30")), TODAY, ["knowledge.freshness"]),
    ("kn-015", tree(first("viewpoints", tier="yearly", review_interval_days=400, next_review_due="2027-12-06")), TODAY, []),
)


class Freshness(unittest.TestCase):
    def test_ac27_fixture_rows(self):
        for row_id, files, today, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    self.assertEqual(ls.rules(knowledge_lint.check(root, today=today)), sorted(expect))

    if APPLY_TO_DISTRIBUTION:
        def test_ac27_distribution(self):
            self.assertEqual(ls.render(knowledge_lint.check()), "")


if __name__ == "__main__":
    unittest.main()
