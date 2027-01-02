"""照会結果の解釈の L1（AC-20: 別名の統合・取り下げの除外・ページング境界・KEV と EPSS の欠損と古い日付）。

純粋関数だけを試す（通信もファイルも使わない）。表は tables/ac20_intel_*.json。境界値は定数から作る〔7.3〕。
"""
import sys
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import datetime
import json
import os
import unittest

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

import intel_support as support  # noqa: E402
from intel import intel_parse  # noqa: E402

TODAY = support.NOW.date()


def _days(spec):
    if isinstance(spec, int):
        return spec
    value = support.const_value(spec)
    return -value if spec.get("neg") else value


def _resolve(value):
    """期待の値の中の {"const": ...} を定数の値にする。"""
    if isinstance(value, dict) and "const" in value:
        return _days(value)
    return value


def _subset(test, actual, expected, label):
    for key, value in expected.items():
        test.assertIn(key, actual, "%s: %s が無い" % (label, key))
        test.assertEqual(actual[key], _resolve(value), "%s: %s" % (label, key))


class MergeTable(unittest.TestCase):
    """別名の統合と取り下げの除外（tables/ac20_intel_merge.json）。"""

    def test_ac20_rows(self):
        table = support.load_table("ac20_intel_merge.json")
        self.assertTrue(table["rows"])
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                given = row["input"]
                records = [intel_parse.sanitize_vuln(doc, doc["id"]) for doc in given["records"]]
                advisories, withdrawn = intel_parse.merge_advisories(records, given["package"][0], given["package"][1],
                                                                     given["unavailable"])
                self.assertEqual(withdrawn, row["expect"]["withdrawn"])
                self.assertEqual(len(advisories), len(row["expect"]["advisories"]))
                for actual, expected in zip(advisories, row["expect"]["advisories"]):
                    view = dict(actual)
                    view["vectors"] = [[c["vector"], c["version"], c["source"]] for c in actual["cvss"]]
                    label = actual["severity_label"]
                    view["severity"] = None if label is None else [label["level"], label["source"]]
                    _subset(self, view, expected, actual["advisory_id"])
                    # 数値のスコアは作らない（CVSS の計算は 0.1.x。表示は「未検算」）
                    self.assertTrue(all(c["score"] is None for c in actual["cvss"]))
                    self.assertFalse(set(actual["aliases"]) & {actual["advisory_id"]})


class SanitizeVuln(unittest.TestCase):
    def _doc(self):
        return {
            "id": "GHSA-2222-3333-4444", "summary": "注入の文言（採らない）", "details": "本文", "credits": [{"name": "x"}],
            "references": [{"url": "https://example.invalid/"}], "aliases": ["CVE-2024-1", "bad id!", "CVE-2024-1"] +
            ["CVE-2024-%d" % (1000 + i) for i in range(100)],
            "modified": "2026-11-01T00:00:00Z", "published": "2026-01-01T09:00:00+09:00",
            "severity": [{"type": "CVSS_V3", "score": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H"},
                         {"type": "CVSS_V3", "score": "CVSS:3.1/garbage"}, {"type": "Ubuntu", "score": "medium"},
                         {"type": "CVSS_V4", "score": "CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:H/VA:H/SC:N/SI:N/SA:N"},
                         {"type": "CVSS_V2", "score": "AV:N/AC:L/Au:N/C:P/I:P/A:P"},
                         {"type": "CVSS_V2", "score": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H"}],
            "database_specific": {"severity": "HIGH", "cwe_ids": ["CWE-79", "bad", "CWE-79"], "github_reviewed": True},
            "affected": [{"package": {"ecosystem": "PyPI", "name": "requests", "purl": "pkg:pypi/requests"},
                          "ranges": [{"type": "GIT", "repo": "x", "events": [{"fixed": "abc"}]},
                                     {"type": "ECOSYSTEM", "events": [{"introduced": "0"}, {"fixed": "2.0"}, {"fixed": "bad version!"}]}],
                          "versions": ["1.0"], "ecosystem_specific": {"x": 1}, "database_specific": {"y": 2}}],
        }

    def test_keeps_structured_fields_only(self):
        out = intel_parse.sanitize_vuln(self._doc(), "GHSA-2222-3333-4444")
        self.assertEqual(sorted(out), ["affected", "aliases", "database_specific", "id", "modified", "published",
                                       "severity", "withdrawn"])
        self.assertNotIn("注入", json.dumps(out, ensure_ascii=False))
        self.assertEqual(out["aliases"][0], "CVE-2024-1")
        self.assertEqual(len(out["aliases"]), intel_parse.MAX_ALIASES)
        self.assertEqual([s["type"] for s in out["severity"]], ["CVSS_V3", "CVSS_V4", "CVSS_V2"])
        self.assertEqual(out["database_specific"], {"severity": "HIGH", "cwe_ids": ["CWE-79"]})
        self.assertEqual(out["affected"], [{"package": {"ecosystem": "PyPI", "name": "requests"},
                                            "ranges": [{"type": "ECOSYSTEM", "events": [{"fixed": "2.0"}]}]}])
        self.assertEqual(out["published"], "2026-01-01T00:00:00.000Z")
        self.assertIsNone(out["withdrawn"])

    def test_idempotent_for_cache(self):
        once = intel_parse.sanitize_vuln(self._doc(), "GHSA-2222-3333-4444")
        self.assertEqual(intel_parse.sanitize_vuln(json.loads(json.dumps(once)), "GHSA-2222-3333-4444"), once)

    def test_errors(self):
        for doc, expected_id, detail in (({"id": "GHSA-2222-3333-4444"}, "GHSA-5555-6666-7777", "id_mismatch"),
                                         ({"id": "bad id"}, "bad id", "id_mismatch"), ([], "x", "shape")):
            with self.subTest(detail=detail, doc=doc):
                with self.assertRaises(intel_parse.ParseError) as caught:
                    intel_parse.sanitize_vuln(doc, expected_id)
                self.assertEqual(caught.exception.detail, detail)
        with self.assertRaises(intel_parse.ParseError) as caught:
            intel_parse.parse_vuln(b"{", "GHSA-2222-3333-4444")
        self.assertEqual(caught.exception.detail, "invalid_json")


class KevTable(unittest.TestCase):
    """KEV の欠損と古い日付（tables/ac20_intel_kev.json）。"""

    def test_ac20_rows(self):
        table = support.load_table("ac20_intel_kev.json")
        self.assertTrue(table["rows"])
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                given = row["input"]
                expect = row["expect"]
                kev_state = None
                if "raw" in given or given.get("kev") is not None:
                    if "raw" in given:
                        doc = given["raw"]
                    else:
                        spec = given["kev"]
                        released = TODAY - datetime.timedelta(days=_days(spec["released_days_ago"]))
                        entries = [dict(item) for item in spec["vulnerabilities"]]
                        doc = support.kev_doc(entries, released=released, count=spec.get("count"),
                                              version=spec["catalogVersion"])
                    body = json.dumps(doc).encode("utf-8")
                    if "parse_error" in expect:
                        with self.assertRaises(intel_parse.ParseError) as caught:
                            intel_parse.parse_kev(body, TODAY)
                        self.assertEqual(caught.exception.detail, expect["parse_error"])
                    else:
                        parsed = intel_parse.parse_kev(body, TODAY)
                        kev_state = {"doc": parsed, "index": intel_parse.kev_index(parsed),
                                     "fetched_at": "2026-11-23T03:00:00.000Z", "freshness": "fresh"}
                advisory = intel_parse.stub_advisory(given["advisory_cves"][0] if given["advisory_cves"] else "GHSA-2222-3333-4444")
                advisory.update({"aliases": given["advisory_cves"][1:], "detail_status": given.get("detail_status", "ok")})
                out = intel_parse.annotate_exploitation(advisory, kev_state, {}, TODAY)
                self.assertEqual(out["kev_status"], expect["kev_status"])
                if "kev" in expect:
                    if expect["kev"] is None:
                        self.assertIsNone(out["kev"])
                    else:
                        _subset(self, out["kev"], expect["kev"], row["id"])


class EpssTable(unittest.TestCase):
    """EPSS の欠損と古い日付（tables/ac20_intel_epss.json）。"""

    def test_ac20_rows(self):
        table = support.load_table("ac20_intel_epss.json")
        self.assertTrue(table["rows"])
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                given = row["input"]
                expect = row["expect"]
                epss_map = None
                if "raw" in given or "rows" in given:
                    if "raw" in given:
                        doc = given["raw"]
                    else:
                        data = []
                        for item in given["rows"]:
                            item = dict(item)
                            item["date"] = (TODAY - datetime.timedelta(days=_days(item.pop("days_ago")))).isoformat()
                            data.append(item)
                        doc = {"status": "OK", "status-code": 200, "version": "1.0", "total": given.get("total", len(data)),
                               "offset": 0, "limit": 100, "data": data}
                    body = json.dumps(doc).encode("utf-8")
                    if "parse_error" in expect:
                        with self.assertRaises(intel_parse.ParseError) as caught:
                            intel_parse.parse_epss(body, given["requested"], TODAY)
                        self.assertEqual(caught.exception.detail, expect["parse_error"])
                    else:
                        epss_map = intel_parse.parse_epss(body, given["requested"], TODAY)
                        self.assertEqual(sorted(epss_map), sorted(given["requested"]))
                        for cve, status in expect.get("entries", {}).items():
                            self.assertEqual(epss_map[cve]["status"], status, cve)
                cves = given["advisory_cves"]
                advisory = intel_parse.stub_advisory(cves[0] if cves else "MAL-2025-1")
                advisory["aliases"] = cves[1:]
                out = intel_parse.annotate_exploitation(advisory, None, epss_map, TODAY)
                self.assertEqual(out["epss_status"], expect["epss_status"])
                if "epss" in expect:
                    if expect["epss"] is None:
                        self.assertIsNone(out["epss"])
                    else:
                        _subset(self, out["epss"], expect["epss"], row["id"])


class QuerybatchTable(unittest.TestCase):
    """querybatch の応答の解釈（tables/ac20_intel_querybatch.json）。"""

    def test_ac20_rows(self):
        table = support.load_table("ac20_intel_querybatch.json")
        self.assertTrue(table["rows"])
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                given = row["input"]
                if "body_hex" in given:
                    body = bytes.fromhex(given["body_hex"])
                elif "body_text" in given:
                    body = given["body_text"].encode("utf-8")
                else:
                    body = json.dumps(given["body"]).encode("utf-8")
                if "parse_error" in row["expect"]:
                    with self.assertRaises(intel_parse.ParseError) as caught:
                        intel_parse.parse_querybatch(body, given["count"], given.get("max_bytes"))
                    self.assertEqual(caught.exception.detail, row["expect"]["parse_error"])
                    continue
                results = intel_parse.parse_querybatch(body, given["count"], given.get("max_bytes"))
                view = [None if r is None else [[[v["id"], v["modified"]] for v in r["vulns"]], r["next_page_token"]]
                        for r in results]
                self.assertEqual(view, row["expect"]["results"])


class Paging(unittest.TestCase):
    """ページング境界（1 クエリ 1,000 件・全体 3,000 件の N-1・N・N+1）。偽の OSV が同じ規則でページを切る。"""

    PER_QUERY = intel_parse.OSV_PAGE_PER_QUERY
    PER_BATCH = intel_parse.OSV_PAGE_PER_BATCH

    def _collect(self, counts, fail_on_call=None, max_pages=50, broken_on_call=None):
        vulns = {}
        deps = []
        for index, count in enumerate(counts):
            item = support.dep("PyPI", "p%d" % index, "1.0")
            deps.append(item)
            vulns[("PyPI", item["name"], "1.0")] = ["PYSEC-2000-%d" % (index * 100000 + n) for n in range(count)]
        fake = support.FakeHttp(vulns=vulns)
        collector = intel_parse.QueryCollector(len(deps), max_pages)
        calls = 0
        while True:
            pending = collector.pending()
            if not pending:
                break
            calls += 1
            if fail_on_call == calls:
                collector.fail(pending)
                break
            queries = []
            for index, token in pending:
                query = {"package": {"ecosystem": "PyPI", "name": deps[index]["name"]}, "version": "1.0"}
                if token is not None:
                    query["page_token"] = token
                queries.append(query)
            _status, _headers, body = fake("POST", "https://api.osv.dev/v1/querybatch", {},
                                           json.dumps({"queries": queries}).encode("utf-8"), 10, 1 << 30)
            results = intel_parse.parse_querybatch(body, len(pending))
            if broken_on_call == calls:
                results[0] = None
            collector.add_page(pending, results)
        return collector, calls, vulns, deps

    def _assert_complete(self, collector, vulns, deps):
        for index, item in enumerate(deps):
            expected = vulns[("PyPI", item["name"], "1.0")]
            got = collector.result(index)
            self.assertIsNotNone(got, item["name"])
            self.assertEqual(sorted(v["id"] for v in got), sorted(expected))

    def test_single_query_boundaries(self):
        n = self.PER_QUERY
        for count, pages in ((n - 1, 1), (n, 1), (n + 1, 2), (2 * n, 2), (2 * n + 1, 3)):
            with self.subTest(count=count):
                collector, calls, vulns, deps = self._collect([count])
                self._assert_complete(collector, vulns, deps)
                self.assertEqual(calls, pages)

    def test_batch_boundaries(self):
        n = self.PER_QUERY
        b = self.PER_BATCH
        self.assertEqual(b % n, 0)
        full = b // n
        cases = (
            [n] * (full - 1) + [n - 1],   # 全体 B-1
            [n] * full,                    # 全体 B
            [n] * full + [1],              # 全体 B+1（4 件目は 2 ページ目）
            [n] * (full - 1) + [n + 1],    # 全体 B+1（1 件が 1 クエリの上限を超える）
            [n + 1] * (full + 2),          # 全体の上限で処理されない照会が何度も残る
        )
        for counts in cases:
            with self.subTest(total=sum(counts), counts=len(counts)):
                collector, calls, vulns, deps = self._collect(counts)
                self._assert_complete(collector, vulns, deps)
                self.assertGreaterEqual(calls, -(-sum(counts) // b))

    def test_failure_mid_paging_discards_partial(self):
        n = self.PER_QUERY
        collector, calls, vulns, deps = self._collect([n + 1, 5], fail_on_call=2)
        self.assertEqual(calls, 2)
        self.assertIsNone(collector.result(0))  # 途中までの n 件を完全として扱わない
        self.assertEqual(len(collector.result(1)), 5)

    def test_broken_result_on_later_page(self):
        n = self.PER_QUERY
        collector, _calls, _vulns, _deps = self._collect([n + 1, n + 1], broken_on_call=2)
        self.assertIsNone(collector.result(0))
        self.assertEqual(len(collector.result(1)), n + 1)

    def test_max_pages(self):
        n = self.PER_QUERY
        collector, calls, _vulns, _deps = self._collect([3 * n + 1], max_pages=2)
        self.assertEqual(calls, 2)
        self.assertIsNone(collector.result(0))

    def test_result_before_any_page(self):
        collector = intel_parse.QueryCollector(1, 3)
        self.assertIsNone(collector.result(0))
        self.assertEqual(collector.pending(), [(0, None)])
        with self.assertRaises(ValueError):
            collector.add_page([(0, None)], [])


class SmallParts(unittest.TestCase):
    def test_timestamps(self):
        cases = [
            ("2026-11-23T10:00:00+09:00", "2026-11-23T01:00:00.000Z"),
            ("2026-11-22T20:00:00-05:00", "2026-11-23T01:00:00.000Z"),
            ("2026-11-23T01:00:00.123456789Z", "2026-11-23T01:00:00.123Z"),
            ("2026-11-23T01:00:00Z", "2026-11-23T01:00:00.000Z"),
            ("2026-02-30T01:00:00Z", None), ("2026-11-23 01:00:00Z", None), ("2026-11-23T01:00:60Z", None),
            ("2026-11-23", None), ("", None), (None, None), (1700000000, None),
        ]
        for text, expected in cases:
            with self.subTest(text=text):
                value = intel_parse.parse_timestamp(text)
                self.assertEqual(None if value is None else intel_parse.format_timestamp(value), expected)
        self.assertEqual(intel_parse.parse_date("2026-11-20T15:00:47.9014Z"), datetime.date(2026, 11, 20))
        self.assertIsNone(intel_parse.parse_date("2026-13-01"))

    def test_ids_and_packages(self):
        self.assertTrue(intel_parse.is_id("GHSA-j8r2-6x86-q33q"))
        self.assertTrue(intel_parse.is_id("RHSA-2023:1234"))
        for bad in ("", "GHSA", "-1", "a b-1", "GHSA-../x", "x" * 200, None):
            self.assertFalse(intel_parse.is_id(bad), bad)
        self.assertTrue(intel_parse.is_cve("CVE-2021-44228"))
        self.assertFalse(intel_parse.is_cve("CVE-21-1"))
        self.assertEqual(intel_parse.pypi_normalize("Zope.Interface__x"), "zope-interface-x")
        self.assertTrue(intel_parse.valid_package("PyPI", "requests", "2.31.0"))
        self.assertFalse(intel_parse.valid_package("PyPI", "Requests", "2.31.0"))  # 正規化した名前だけを送る
        self.assertTrue(intel_parse.valid_package("npm", "@babel/core", "7.24.0"))
        for args in (("npm", "a b", "1.0.0"), ("npm", "a", "1.0 0"), ("Maven", "a", "1.0"), ("npm", "a", None),
                     ("npm", "a", "x" * 65)):
            self.assertFalse(intel_parse.valid_package(*args), args)

    def test_sort_key_order(self):
        ids = ["PYSEC-2024-1", "GHSA-2222-3333-4444", "CVE-2021-10000", "CVE-2021-9999", "CVE-2020-50000", "MAL-2025-1"]
        self.assertEqual(sorted(ids, key=intel_parse.id_sort_key),
                         ["CVE-2020-50000", "CVE-2021-9999", "CVE-2021-10000", "GHSA-2222-3333-4444", "MAL-2025-1",
                          "PYSEC-2024-1"])

    def test_exploitation_sort(self):
        def adv(vid, kev, score, level):
            return {"advisory_id": vid, "kev_status": kev, "epss": None if score is None else {"score": score},
                    "severity_label": None if level is None else {"level": level}}
        items = [adv("CVE-2024-4", "not_listed", 0.9, "critical"), adv("CVE-2024-3", "listed", 0.1, "low"),
                 adv("CVE-2024-2", "unknown", None, "high"), adv("CVE-2024-1", "not_listed", None, None)]
        self.assertEqual([a["advisory_id"] for a in sorted(items, key=intel_parse.exploitation_sort_key)],
                         ["CVE-2024-3", "CVE-2024-2", "CVE-2024-4", "CVE-2024-1"])

    def test_compromised_ids(self):
        doc = {"entries": [
            {"id": "CMP-01", "ecosystem": "os-package", "package": "xz", "compromised_versions": ["5.6.0"],
             "identifiers": {"cve": ["CVE-2024-3094"], "ghsa": ["GHSA-rxwq-x6h5-x525"], "osv": [], "mal": []},
             "matching": {"enabled": True}},
            {"id": "CMP-02", "ecosystem": "npm", "package": "x", "compromised_versions": [],
             "identifiers": {"mal": ["MAL-2025-1"]}, "matching": {"enabled": False}},
        ]}
        entries = intel_parse.compromised_entries(doc)
        self.assertEqual([e["entry_id"] for e in entries], ["CMP-01"])
        self.assertEqual(intel_parse.match_compromised_ids(entries, ["GHSA-rxwq-x6h5-x525", "PYSEC-1"]), ["CMP-01"])
        self.assertEqual(intel_parse.match_compromised_ids(entries, ["MAL-2025-1"]), [])
        self.assertEqual(intel_parse.compromised_entries({"entries": "x"}), [])
        self.assertEqual(intel_parse.compromised_entries(None), [])

    def test_load_json(self):
        for body, detail in ((b"{", "invalid_json"), ("x", "not_bytes"), (b"\xff", "encoding"),
                             (b'{"a": Infinity}', "invalid_json"), (b"[" * 100000 + b"]" * 100000, "invalid_json")):
            with self.subTest(detail=detail):
                with self.assertRaises(intel_parse.ParseError) as caught:
                    intel_parse.load_json(body)
                self.assertEqual(caught.exception.detail, detail)
        self.assertEqual(intel_parse.load_json(b"\xef\xbb\xbf{}"), {})
        with self.assertRaises(intel_parse.ParseError):
            intel_parse.load_json(b"{}", max_bytes=1)

    def test_load_json_int_digits_on_every_version(self):
        # 4300 桁（符号を除く）を超える整数は、Python の版によらず invalid_json（3.9.13 までは上限が無く、変換が桁数の 2 乗の時間）
        self.assertEqual(intel_parse.load_json(b"9" * 4300), int("9" * 4300))
        for body in (b"9" * 4301, b'{"total": -' + b"9" * 4301 + b"}", b"1" * 200000):
            with self.subTest(length=len(body)):
                with self.assertRaises(intel_parse.ParseError) as caught:
                    intel_parse.load_json(body)
                self.assertEqual(caught.exception.detail, "invalid_json")

    def test_epss_value_too_large_for_float(self):
        # 309 桁以上の整数は float にできない（OverflowError）。B19 を落とさず、その行の値の不正（unknown・epss_value）にする
        big = "1" + "0" * 400
        cve = "CVE-2024-0001"
        body = ('{"status-code": 200, "total": 1, "offset": 0, "data": [{"cve": "%s", "epss": %s, "percentile": "0.5",'
                ' "date": "%s"}]}' % (cve, big, TODAY.isoformat())).encode("utf-8")
        self.assertEqual(intel_parse.parse_epss(body, [cve], TODAY)[cve], {"cve": cve, "status": "unknown", "detail": "epss_value"})
        entry = {"cve": cve, "status": "ok", "epss": int(big), "percentile": 0.5, "date": TODAY.isoformat()}
        with self.assertRaises(intel_parse.ParseError) as caught:
            intel_parse.sanitize_epss_entry(entry, cve, TODAY)
        self.assertEqual(caught.exception.detail, "epss_value")
