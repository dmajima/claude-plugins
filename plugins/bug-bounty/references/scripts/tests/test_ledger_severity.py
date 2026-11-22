"""重大度の L1（AC-25・SC-17・LD-47）。表は tables/ac25_severity.json。

自社コードは決定表の全 60 行（試験の側で骨子から計算し直して比べる）・欠けは未評価・表に無い種別は未分類・
不明は厳しい側と前提の記録・注記（IPA の危険度基準を基に作成・自己評価）。依存は照会元の区分と「未検算」の CVSS。
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import copy
import json
import os
import unittest

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

import ledger_support as support  # noqa: E402
from ledger import ledger, severity  # noqa: E402

ORDER = ("low", "medium", "high", "critical")


def expected_level(ipa_risk, exposure, data_class):
    """LD-47 の骨子（試験の側の計算。決定表の derivation を読まない）"""
    step = {"high": 2, "mid": 1, "low": 0}[ipa_risk]
    if exposure in ("public_unauth", "unknown"):
        step += 1
    if data_class in ("personal", "credential", "payment", "unknown"):
        step += 1
    return ORDER[min(step, 3)]


class DecisionTable(unittest.TestCase):
    def setUp(self):
        self.table = severity.load()

    def test_all_60_rows(self):
        count = 0
        for ipa_risk in severity.IPA_RISKS:
            for exposure in severity.EXPOSURES:
                for data_class in severity.DATA_CLASSES:
                    with self.subTest(row="%s.%s.%s" % (ipa_risk, exposure, data_class)):
                        result = self.table.decide({"ipa_risk": ipa_risk, "exposure": exposure, "data_class": data_class, "ipa_mode": "active"})
                        self.assertEqual(result["level"], expected_level(ipa_risk, exposure, data_class))
                        self.assertEqual(result["source"], "decision_table")
                        self.assertEqual(result["basis"]["row_id"], "%s.%s.%s" % (ipa_risk, exposure, data_class))
                        strict = [axis for axis, value in (("exposure", exposure), ("data_class", data_class)) if value == "unknown"]
                        self.assertEqual(result["basis"]["assumed_strict"], strict)
                        count += 1
        self.assertEqual(count, 60)

    def test_ac25_rows(self):
        doc = support.load_table("ac25_severity.json")
        for row in doc["rows"]:
            with self.subTest(id=row["id"]):
                result = self.table.decide(row["input"]["inputs"])
                self.assertEqual(result["level"], row["expect"]["level"])
                self.assertEqual(result["basis"]["row_id"], row["expect"]["row_id"])
                if "assumed_strict" in row["expect"]:
                    self.assertEqual(result["basis"]["assumed_strict"], row["expect"]["assumed_strict"])
        self.assertEqual(severity.notices(), ["IPA の危険度基準を基に作成", "自己評価"])

    def test_advisory_rows(self):
        doc = support.load_table("ac25_severity.json")
        for row in doc["advisory_rows"]:
            with self.subTest(id=row["id"]):
                result = severity.from_advisory(row["input"])
                self.assertEqual(result["level"], row["expect"]["level"])
                self.assertEqual(result["source"], "advisory")
                self.assertEqual(result["raised_by"], row["expect"]["raised_by"])
                self.assertEqual(result["basis"]["label_source"], row["expect"]["label_source"])
                advisory = dict(row["input"], advisory_id="GHSA-aaaa-bbbb-cccc", aliases=["CVE-2026-0001"], data_source="osv")
                source = ledger._source_of(advisory)
                for item in source["cvss"]:
                    self.assertEqual(item["note"], severity.CVSS_NOTE)
                    self.assertIsNone(item["score"])

    def test_never_lower_than_unrated_rank(self):
        self.assertFalse(severity.at_least("unrated", "low"))
        self.assertFalse(severity.at_least("unclassified", "high"))
        self.assertTrue(severity.at_least("critical", "high"))
        self.assertFalse(severity.at_least("medium", "high"))
        self.assertEqual(severity.label("unrated"), "未評価")
        self.assertEqual(severity.label("unclassified"), "未分類")

    def test_mutated_table_is_refused(self):
        """行の値を規則と違う値に書き換えた・行を消した・fallbacks を変えた写しは読み込みで拒む"""
        with open(severity.default_path(), encoding="utf-8") as handle:
            doc = json.load(handle)
        lowered = copy.deepcopy(doc)
        lowered["rows"][0]["level"] = "low"
        dropped = copy.deepcopy(doc)
        dropped["rows"] = dropped["rows"][1:]
        fallback = copy.deepcopy(doc)
        fallback["fallbacks"]["missing_input"] = "low"
        strict = copy.deepcopy(doc)
        strict["rows"][4]["assumed_strict"] = []
        for name, mutated in (("lowered", lowered), ("dropped", dropped), ("fallback", fallback), ("strict", strict)):
            with self.subTest(name=name):
                with self.assertRaises(severity.SeverityError):
                    severity.DecisionTable(mutated)

    def test_priority_order(self):
        """並び順は KEV → EPSS → 重大度（優先度は軸にしない）"""
        findings = [
            {"finding_id": "a", "severity": {"level": "critical"}, "source": None},
            {"finding_id": "b", "severity": {"level": "low"}, "source": {"kev": {"listed": True}, "epss": {"score": 0.1}}},
            {"finding_id": "c", "severity": {"level": "high"}, "source": {"kev": {"listed": False}, "epss": {"score": 0.9}}},
        ]
        self.assertEqual([item["finding_id"] for item in sorted(findings, key=severity.priority_key)], ["b", "c", "a"])


if __name__ == "__main__":
    unittest.main()
