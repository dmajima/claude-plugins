"""重大度の L1（AC-25・SC-17・LD-47）。表は tables/ac25_severity.json。

自社コードは決定表の全 60 行（試験の側で骨子から計算し直して比べる）・欠けは未評価・基準で決められないものは未分類・
不明は厳しい側と前提の記録・注記（本プラグインの基準〔影響と前提条件〕による自己評価。LD-134 の (1)）。依存は照会元の区分と
「未検算」の CVSS。基点の入力は base_risk で、IPA の危険度の区分（ipa_risk・ipa_mode）は受け取らない。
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


def expected_level(base_risk, exposure, data_class):
    """LD-47 の骨子（試験の側の計算。決定表の derivation を読まない）"""
    step = {"high": 2, "mid": 1, "low": 0}[base_risk]
    if exposure in ("public_unauth", "unknown"):
        step += 1
    if data_class in ("personal", "credential", "payment", "unknown"):
        step += 1
    return ORDER[min(step, 3)]


def kev_finding(name, level, confidence="firm", listed=False, epss=None, flow=None, unverified=0):
    """並び順と重大度の試験の指摘（要る欄だけ）。listed は KEV に載っているか（None は、掲載を確かめられなかった）。flow は、影響する機能を呼び出す
    所の記録があるか（既定は、確度が推定でなければある）。unverified は、照合できなかった段の数"""
    source = {"kev": {"listed": listed}, "epss": {"score": epss} if epss is not None else None}
    steps = [{"path": "src/use.py"}] if (confidence != "tentative" if flow is None else flow) else []
    analysis = {"dataflow": steps, "dataflow_unverified": unverified}
    return {"finding_id": name, "severity": {"level": level}, "confidence": {"level": confidence}, "source": source, "analysis": analysis}


class DecisionTable(unittest.TestCase):
    def setUp(self):
        self.table = severity.load()

    def test_all_60_rows(self):
        count = 0
        for base_risk in severity.BASE_RISKS:
            for exposure in severity.EXPOSURES:
                for data_class in severity.DATA_CLASSES:
                    with self.subTest(row="%s.%s.%s" % (base_risk, exposure, data_class)):
                        result = self.table.decide({"base_risk": base_risk, "exposure": exposure, "data_class": data_class})
                        self.assertEqual(result["level"], expected_level(base_risk, exposure, data_class))
                        self.assertEqual(result["source"], "decision_table")
                        self.assertEqual(result["basis"]["row_id"], "%s.%s.%s" % (base_risk, exposure, data_class))
                        self.assertNotIn("ipa_risk", result["basis"])
                        self.assertNotIn("ipa_mode", result["basis"])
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
        self.assertEqual(severity.notices(), ["本プラグインの基準（影響と前提条件）による自己評価"])

    def test_base_risk_definitions(self):
        # LD-134 の (1): 基点は本プラグインの基準 base_risk（high・mid・low をそれぞれ本プラグインの言葉で定める）。
        # IPA の危険度の区分（ipa_risk）と能動・受動（ipa_mode）の入力は決定表に無い
        with open(severity.default_path(), encoding="utf-8") as handle:
            doc = json.load(handle)
        self.assertEqual(sorted(doc["inputs"]), ["base_risk", "data_class", "exposure"])
        definitions = dict((item["id"], item.get("definition")) for item in doc["inputs"]["base_risk"])
        self.assertEqual(sorted(definitions), ["high", "low", "mid"])
        for key, text in definitions.items():
            with self.subTest(base_risk=key):
                self.assertTrue(isinstance(text, str) and text.strip())
        self.assertNotIn("ipa_risk", json.dumps(doc, ensure_ascii=False))
        self.assertNotIn("ipa_mode", json.dumps(doc, ensure_ascii=False))
        broken = copy.deepcopy(doc)
        broken["inputs"]["ipa_mode"] = [{"id": "active", "label": "能動"}, {"id": "passive", "label": "受動"}]
        with self.assertRaises(severity.SeverityError):
            severity.DecisionTable(broken)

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
        """並び順は重大度の高い順（KEV に載ったものは、引き上げた後の重大度）。同じ重大度の中では、KEV に載ったもの、EPSS の値が高いものを先にする。
        EPSS だけでは、重大度の高い物を追い越さない"""
        findings = [
            kev_finding("low-kev-used", "low", "firm", True, 0.01), kev_finding("medium-kev-guess", "medium", "tentative", True, 0.02), kev_finding("medium-epss", "medium", "firm", False, 0.9),
            kev_finding("unrated", "unrated"), kev_finding("high-code", "high"), kev_finding("high-epss-low", "high", "firm", False, 0.1), kev_finding("high-kev-guess", "high", "tentative", True, 0.05),
            kev_finding("high-epss-high", "high", "firm", False, 0.8), kev_finding("critical-code", "critical"), kev_finding("low-code", "low"), kev_finding("high-code-2", "high"),
        ]
        expected = ["low-kev-used", "critical-code", "high-kev-guess", "medium-kev-guess", "high-epss-high", "high-epss-low", "high-code", "high-code-2", "unrated", "medium-epss", "low-code"]
        for given in (findings, findings[::-1]):
            self.assertEqual([item["finding_id"] for item in sorted(given, key=severity.priority_key)], expected)

    def test_listed_in_kev_raises_the_level(self):
        """KEV に載った依存は、影響する機能の呼び出しまで追跡できたものを critical、名前と版の一致だけのもの（推定）を high とする。照会元の区分の方が
        高ければ下げない。載っていないもの・掲載を確かめられなかったものは変えない。台帳の値は変えない"""
        rows = (
            ("low", "firm", True, "critical"), ("medium", "confirmed", True, "critical"), ("high", "firm", True, "critical"), ("critical", "firm", True, "critical"), ("unrated", "firm", True, "critical"),
            ("low", "tentative", True, "high"), ("medium", "tentative", True, "high"), ("high", "tentative", True, "high"), ("critical", "tentative", True, "critical"),
            ("unrated", "tentative", True, "high"), ("medium", "firm", False, "medium"), ("medium", "tentative", None, "medium"), ("unrated", "firm", False, "unrated"),
        )
        for recorded, confidence, listed, expected in rows:
            with self.subTest(recorded=recorded, confidence=confidence, listed=listed):
                finding = kev_finding("x", recorded, confidence, listed)
                self.assertEqual(severity.level_of(finding), expected)
                self.assertEqual((severity.recorded_level(finding), finding["severity"]["level"]), (recorded, recorded))
        # 確度は再検出で下がらないので、追跡済みのままでも、呼び出す所の記録が今の分析に無ければ「分からない」（high）にする
        for given in ({"flow": False}, {"unverified": 1}):
            with self.subTest(given=given):
                self.assertEqual(severity.level_of(kev_finding("x", "medium", "firm", True, **given)), "high")
        self.assertEqual(severity.level_of(kev_finding("x", "medium", "tentative", True, flow=True)), "high")
        self.assertEqual(severity.level_of(dict(kev_finding("x", "medium", "firm", True), analysis=None)), "high")
        malicious = [severity.malicious({"source": source}) for source in (
            {"advisory_id": "MAL-2026-1"}, {"advisory_id": "GHSA-2222-3333-4444", "aliases": ["MAL-2026-1"]}, {"advisory_id": "CMP-07", "data_source": "compromised"},
            {"advisory_id": "GHSA-2222-3333-4444", "aliases": ["CVE-2026-1", "CMP-07"], "data_source": "osv"},
            {"advisory_id": "GHSA-2222-3333-4444", "aliases": ["CVE-2026-1"], "data_source": "osv"}, None,
        )]
        self.assertEqual(malicious, [True, True, True, True, False, False])
        # 悪性と報告された部品は、照会元の区分と、台帳の確度によらず、critical で追跡済み以上（台帳の値は変えない）
        for level in ("unrated", "low", "critical"):
            for confidence, expected in (("tentative", "firm"), ("firm", "firm"), ("confirmed", "confirmed")):
                given = kev_finding("x", level, confidence, False)
                self.assertEqual((severity.level_of(given), severity.confidence_of(given), severity.traced(given)), (level, confidence, confidence != "tentative"))
                given["source"]["advisory_id"] = "MAL-2026-1"
                self.assertEqual((severity.level_of(given), severity.confidence_of(given), severity.traced(given)), ("critical", expected, True))
                self.assertEqual((severity.recorded_level(given), given["confidence"]["level"]), (level, confidence))
        self.assertEqual(severity.confidence_of(kev_finding("x", "low", "tentative", True)), "tentative")
        # 同じ critical の中では、悪性と報告された部品、KEV に載ったもの、EPSS の順
        first, second, third = kev_finding("c", "unrated", "tentative", False), kev_finding("b", "low", "firm", True), kev_finding("a", "critical", "firm", False, 0.9)
        first["source"]["advisory_id"] = "MAL-2026-1"
        self.assertEqual([item["finding_id"] for item in sorted([third, second, first], key=severity.priority_key)], ["c", "b", "a"])
        self.assertEqual([severity.kev_unknown(kev_finding("x", "low", "firm", listed)) for listed in (None, True, False)], [True, False, False])
        self.assertFalse(severity.kev_unknown({"source": None}))
        # 自社のコードと設定（照会元の記録が無い）・欄の欠けた指摘でも落ちない
        self.assertEqual(severity.level_of({"severity": {"level": "high"}, "source": None}), "high")
        self.assertIsNone(severity.level_of({}))


if __name__ == "__main__":
    unittest.main()
