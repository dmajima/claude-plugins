"""配布物の既知の侵害版の一覧（references/knowledge/compromised.json）の中身と、0.1.0 の照合の L1。

持ち主の判定（2026-12-22）で「使う」となった npm と PyPI の 5 件だけを、判定 use・照合 on で持つことと、照会の結果の解釈
（intel/intel_parse.py の compromised_entries・match_compromised_deps・match_compromised_ids）が配布物の一覧を読み、名前と版の
完全一致と識別子で当たることを確かめる。照合の仕組みそのもの（注記だけの項目を外す・形の違う一覧を読まない）は、合成の一覧で
test_intel_parse.SmallParts.test_compromised_ids と test_intel_lockfile.MainB18.test_compromised_from_knowledge が確かめる。
通信をしない。配布物のファイルは読むだけ。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

from core import knowledge  # noqa: E402
from intel import intel_parse  # noqa: E402

# 持ち主の判定で「使う」となった項目（ID → エコシステム・パッケージ・侵害版の版）。一覧の変更（項目・版の追加と削除）は持ち主の判定を
# 要件にするので、判定が変わったらこの表も同じコミットで直す
ADOPTED = {
    "CMP-05": ("pypi", "ultralytics", ["8.3.41", "8.3.42", "8.3.45", "8.3.46"]),
    "CMP-07": ("npm", "debug", ["4.4.2"]),
    "CMP-09": ("npm", "axios", ["1.14.1", "0.30.4"]),
    "CMP-19": ("pypi", "litellm", ["1.82.7", "1.82.8"]),
    "CMP-20": ("pypi", "telnyx", ["4.87.1", "4.87.2"]),
}
# 各項目の識別子（照会の結果にこの ID が出たら侵害版として扱う。compromised.json の osv_result の規則）
IDENTIFIERS = {
    "CMP-05": {"PYSEC-2024-154"},
    "CMP-07": {"CVE-2025-59144", "GHSA-4x49-vf9v-38px", "MAL-2025-46974"},
    "CMP-09": {"GHSA-fw8c-xr5c-95f9", "MAL-2026-2307"},
    "CMP-19": {"MAL-2026-2144", "PYSEC-2026-2"},
    "CMP-20": {"GHSA-955r-262c-33jc", "PYSEC-2026-3"},
}
DECIDED = "2026-12-22"
QUERY_ECOSYSTEM = {"pypi": intel_parse.ECOSYSTEM_PYPI, "npm": intel_parse.ECOSYSTEM_NPM}


def distribution_list():
    """配布物の一覧（モジュールのキャッシュを使わずに読み直す）"""
    return knowledge.load("compromised", knowledge.asset_path("compromised"))


def dep(ecosystem, name, version, line):
    return {"ecosystem": ecosystem, "name": name, "version": version, "path": "lock", "line": line}


class DistributionList(unittest.TestCase):
    def test_adopted_npm_pypi_entries_only(self):
        """npm と PyPI の 5 件だけを、判定 use（判定の日つき）・照合 on・版の完全一致（範囲なし）で持つ"""
        entries = distribution_list().get("entries")
        self.assertIsInstance(entries, list)
        self.assertEqual(sorted(entry.get("id") for entry in entries), sorted(ADOPTED))
        for entry in entries:
            with self.subTest(id=entry.get("id")):
                ecosystem, package, versions = ADOPTED[entry["id"]]
                self.assertEqual((entry.get("ecosystem"), entry.get("package")), (ecosystem, package))
                self.assertEqual(entry.get("compromised_versions"), versions)
                self.assertIsNone(entry.get("compromised_range"))
                self.assertEqual(entry.get("ref_type"), "version")
                self.assertEqual(entry.get("adoption"), {"verdict": "use", "decided": DECIDED})
                self.assertIs((entry.get("matching") or {}).get("enabled"), True)
                ids = set(value for values in (entry.get("identifiers") or {}).values() for value in values)
                self.assertEqual(ids, IDENTIFIERS[entry["id"]])

    def test_intel_parse_reads_entries(self):
        """compromised_entries が配布物の 5 件を読み、エコシステムを照会の名前（PyPI・npm）にそろえる（照合に使えない項目は無い）"""
        entries = intel_parse.compromised_entries(distribution_list())
        self.assertEqual(len(entries), len(ADOPTED))
        by_id = dict((entry["entry_id"], entry) for entry in entries)
        self.assertEqual(sorted(by_id), sorted(ADOPTED))
        for entry_id, (ecosystem, package, versions) in sorted(ADOPTED.items()):
            with self.subTest(id=entry_id):
                entry = by_id[entry_id]
                self.assertEqual((entry["ecosystem"], entry["name"], entry["versions"]),
                                 (QUERY_ECOSYSTEM[ecosystem], package, versions))
                self.assertEqual(set(entry["ids"]), IDENTIFIERS[entry_id])

    def test_match_versions(self):
        """名前と版の完全一致で当たる: debug 4.4.2・litellm 1.82.8 は当たり、修正の版（debug 4.4.3）・一覧に入れていない版・
        エコシステムの違う同じ名前は当たらない。PyPI の名前は PEP 503 で正規化して比べる"""
        entries = intel_parse.compromised_entries(distribution_list())
        deps = [
            dep(intel_parse.ECOSYSTEM_NPM, "debug", "4.4.2", 1),
            dep(intel_parse.ECOSYSTEM_NPM, "debug", "4.4.3", 2),
            dep(intel_parse.ECOSYSTEM_PYPI, "litellm", "1.82.8", 3),
            dep(intel_parse.ECOSYSTEM_PYPI, "LiteLLM", "1.82.7", 4),
            # 一覧の版に入れていない版（照会の結果の識別子で扱う）と、PyPI の分析が悪性と書いていない版
            dep(intel_parse.ECOSYSTEM_PYPI, "litellm", "1.107.0", 5),
            dep(intel_parse.ECOSYSTEM_PYPI, "ultralytics", "8.3.43", 6),
            dep(intel_parse.ECOSYSTEM_PYPI, "debug", "4.4.2", 7),
            dep(intel_parse.ECOSYSTEM_NPM, "axios", "0.30.4", 8),
            dep(intel_parse.ECOSYSTEM_NPM, "axios", "1.14.0", 9),
        ]
        found = [(match["entry_id"], match["name"], match["version"], match["line"])
                 for match in intel_parse.match_compromised_deps(entries, deps)]
        self.assertEqual(found, [("CMP-07", "debug", "4.4.2", 1), ("CMP-19", "litellm", "1.82.8", 3),
                                 ("CMP-19", "LiteLLM", "1.82.7", 4), ("CMP-09", "axios", "0.30.4", 8)])

    def test_match_identifiers(self):
        """照会の結果の ID（別名を含む）が識別子に当たる項目だけを返す"""
        entries = intel_parse.compromised_entries(distribution_list())
        self.assertEqual(intel_parse.match_compromised_ids(entries, ["MAL-2026-2144"]), ["CMP-19"])
        self.assertEqual(intel_parse.match_compromised_ids(entries, ["CVE-2025-59144", "GHSA-0000-0000-0000"]), ["CMP-07"])
        self.assertEqual(intel_parse.match_compromised_ids(entries, ["PYSEC-2026-3", "PYSEC-2024-154"]), ["CMP-05", "CMP-20"])
        self.assertEqual(intel_parse.match_compromised_ids(entries, ["MAL-2025-46969", "CVE-2024-3094"]), [])


if __name__ == "__main__":
    unittest.main()
