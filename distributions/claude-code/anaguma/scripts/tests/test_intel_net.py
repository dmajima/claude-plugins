"""依存の照会の L1（AC-19 の決定論の部分・INV-12・INV-13）と B19 の main の結合。

送信の実体（Deps.http_fetch）は偽物に差し替え、実際の通信をしない。「送信 0」は偽物の呼び出しの回数で測る。
表は tables/ac19_intel_*.json。キャッシュの境界は CACHE_TTL_S から作る〔7.3〕。
"""
import sys
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import contextlib
import datetime
import io
import json
import os
import socket
import time
import unittest

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

import intel_support as support  # noqa: E402
from core import BBError, jsonio, names, paths, safe_io  # noqa: E402
from intel import intel_net, intel_parse, lockfile  # noqa: E402

GHSA = "GHSA-j8r2-6x86-q33q"
CVE = "CVE-2023-32681"
REQUESTS = support.dep("PyPI", "requests", "2.31.0")
KEY = intel_parse.dep_key(REQUESTS)


def _material(vuln_count=None, omit_record=False):
    """基本の材料: requests 2.31.0 に GHSA（別名 CVE）、KEV に掲載、EPSS に値あり。"""
    if vuln_count is None:
        ids = [GHSA]
    else:
        ids = ["PYSEC-2000-%d" % n for n in range(vuln_count)]
    records = {} if omit_record else {GHSA: support.osv_record(GHSA, [CVE], fixed="2.31.0",
                                                               vector="CVSS:3.1/AV:N/AC:H/PR:N/UI:R/S:C/C:H/I:N/A:N",
                                                               label="MODERATE")}
    kev = support.kev_doc([support.kev_entry(CVE)], released=support.NOW.date())
    epss = {CVE: {"cve": CVE, "epss": "0.06", "percentile": "0.93", "date": support.NOW.date().isoformat()}}
    return {("PyPI", "requests", "2.31.0"): ids}, records, kev, epss


def _cache_entry(source, key, data, fetched_at):
    return {"schema": intel_net.CACHE_SCHEMA, "source": source, "key": key,
            "fetched_at": intel_parse.format_timestamp(fetched_at), "data_source": "test", "data": data}


def _stale_query_cache():
    fetched = support.NOW - datetime.timedelta(seconds=intel_net.CACHE_TTL_S + 3600)
    return intel_net.MemoryCache({("osv-query", KEY): _cache_entry(
        "osv-query", KEY, {"vulns": [{"id": GHSA, "modified": "2026-11-01T00:00:00.000Z"}]}, fetched)})


class _Sleeps(object):
    def __init__(self):
        self.values = []

    def __call__(self, seconds):
        self.values.append(seconds)


class FailureTable(unittest.TestCase):
    """照会の故障で「該当なし」を出さない（tables/ac19_intel_failures.json）。"""

    def test_ac19_rows(self):
        table = support.load_table("ac19_intel_failures.json")
        self.assertTrue(table["rows"])
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                self._check(row)

    def _check(self, row):
        given = row["input"]
        expect = row["expect"]
        count = given.get("vuln_count")
        vulns, records, kev, epss = _material(None if count is None else support.const_value(count),
                                              given.get("omit_record", False))
        fake = support.FakeHttp(vulns=vulns, records=records, kev=kev, epss=epss, failures=given.get("failures"))
        cache = _stale_query_cache() if given.get("cache") == "stale" else intel_net.MemoryCache()
        sleeps = _Sleeps()
        doc = intel_net.run_query([REQUESTS], fake, support.clock(), sleeps, cache)
        package = doc["packages"][0]
        self.assertEqual(package["status"], expect["status"])
        if "error" in expect:
            self.assertEqual(package["error"], expect["error"])
        if "freshness" in expect:
            self.assertEqual(package["freshness"], expect["freshness"])
        if "advisory_count" in expect:
            self.assertEqual(package["advisory_count"], expect["advisory_count"])
        self.assertEqual(doc["reasons"], expect["reasons"])
        for target, number in expect.get("calls", {}).items():
            self.assertEqual(fake.count(target), number, target)
        if "sleeps" in expect:
            self.assertEqual(sleeps.values, expect["sleeps"])
        advisories = package["advisories"]
        if "detail_status" in expect:
            self.assertEqual([a["detail_status"] for a in advisories], [expect["detail_status"]])
        if "kev_status" in expect:
            self.assertEqual([a["kev_status"] for a in advisories], [expect["kev_status"]])
        if "epss_status" in expect:
            self.assertEqual([a["epss_status"] for a in advisories], [expect["epss_status"]])
        for name in ("kev_unknown", "epss_unknown", "cache_stale"):
            if name in expect:
                self.assertEqual(doc["counts"][name], expect[name], name)
        if "lookup_failed_packages" in expect:
            self.assertEqual(doc["reason_counts"]["LOOKUP_FAILED"], expect["lookup_failed_packages"])
        # 判定不能を「0 件」と読ませない（INV-13）: 失敗は件数を持たず、理由コードと影響の件数を出す
        if package["status"] == "failed":
            self.assertIsNone(package["advisory_count"])
            self.assertEqual(package["advisories"], [])
            self.assertEqual(package["reasons"], ["LOOKUP_FAILED"])
        failed = doc["counts"]["failed"] + doc["counts"]["partial"]
        self.assertEqual(doc["reason_counts"].get("LOOKUP_FAILED", 0), failed)
        lines = intel_net.impact_lines(doc)
        if failed:
            self.assertIn("%d 件のパッケージが判定不能で、『該当なし』ではありません" % failed, lines)
        # 送った先は固定の宛先の形だけ（リダイレクト先を含めない）
        for call in fake.calls:
            self.assertNotEqual(call["target"], "other")


class CacheTable(unittest.TestCase):
    """キャッシュの TTL の境界と書き換えたキャッシュ（tables/ac19_intel_cache.json）。"""

    def test_ac19_rows(self):
        table = support.load_table("ac19_intel_cache.json")
        self.assertTrue(table["rows"])
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                given = row["input"]
                expect = row["expect"]
                vulns, records, kev, epss = _material()
                failures = [{"target": "querybatch", "kind": "timeout"}] if given["fetch"] == "fail" else []
                fake = support.FakeHttp(vulns=vulns, records=records, kev=kev, epss=epss, failures=failures)
                cache = intel_net.MemoryCache()
                if not given.get("none"):
                    if given.get("future"):
                        fetched = support.NOW + datetime.timedelta(seconds=1)
                    else:
                        fetched = support.NOW - datetime.timedelta(seconds=intel_net.CACHE_TTL_S + given["age_offset"])
                    entry = _cache_entry("osv-query", KEY, {"vulns": [{"id": GHSA, "modified": None}]}, fetched)
                    tamper = given.get("tamper")
                    if tamper == "key":
                        entry["key"] = intel_parse.dep_key(support.dep("PyPI", "other", "1.0"))
                    elif tamper == "schema":
                        entry["schema"] = "bb.intel-cache/0"
                    elif tamper == "data":
                        entry["data"] = {"vulns": [{"id": "bad id"}]}
                    cache.put("osv-query", KEY, entry)
                doc = intel_net.run_query([REQUESTS], fake, support.clock(), None, cache)
                package = doc["packages"][0]
                self.assertEqual(fake.count("querybatch"), expect["querybatch"])
                self.assertEqual(package["freshness"], expect["freshness"])
                self.assertEqual(package["status"], expect["status"])
                if "age_offset" in expect:
                    self.assertEqual(package["age_s"], intel_net.CACHE_TTL_S + expect["age_offset"])
                if package["freshness"] == "fresh":
                    # 照会し直した結果はキャッシュに取得日時つきで書く
                    stored = cache.get("osv-query", KEY)
                    self.assertEqual(stored["fetched_at"], intel_parse.format_timestamp(support.NOW))
                    self.assertEqual(stored["schema"], intel_net.CACHE_SCHEMA)


class CacheOtherSources(unittest.TestCase):
    def test_vuln_kev_epss_cache(self):
        vulns, records, kev, epss = _material()
        fresh = support.NOW - datetime.timedelta(seconds=intel_net.CACHE_TTL_S)
        stale = support.NOW - datetime.timedelta(seconds=intel_net.CACHE_TTL_S + 1)
        record = intel_parse.sanitize_vuln(records[GHSA], GHSA)
        kev_parsed = intel_parse.sanitize_kev(kev, support.NOW.date())
        cache = intel_net.MemoryCache({
            ("osv-vuln", GHSA): _cache_entry("osv-vuln", GHSA, record, fresh),
            ("kev", "catalog"): _cache_entry("kev", "catalog", kev_parsed, fresh),
            ("epss", CVE): _cache_entry("epss", CVE, {"cve": CVE, "status": "missing"}, fresh),
        })
        fake = support.FakeHttp(vulns=vulns, records=records, kev=kev, epss=epss)
        doc = intel_net.run_query([REQUESTS], fake, support.clock(), None, cache)
        self.assertEqual((fake.count("querybatch"), fake.count("vuln"), fake.count("kev"), fake.count("epss")), (1, 0, 0, 0))
        advisory = doc["packages"][0]["advisories"][0]
        self.assertEqual((advisory["kev_status"], advisory["epss_status"]), ("listed", "missing"))
        self.assertEqual(advisory["freshness"], "cache_fresh")
        # 期限切れの KEV で取得に失敗 → 古さを示して使う
        cache.put("kev", "catalog", _cache_entry("kev", "catalog", kev_parsed, stale))
        fake = support.FakeHttp(vulns=vulns, records=records, kev=kev, epss=epss,
                                failures=[{"target": "kev", "kind": "http_503"}])
        doc = intel_net.run_query([REQUESTS], fake, support.clock(), None, cache)
        self.assertEqual(doc["sources"]["kev"]["status"], "cache_stale")
        self.assertEqual(doc["packages"][0]["advisories"][0]["kev_status"], "listed")
        self.assertEqual(doc["packages"][0]["advisories"][0]["kev"]["freshness"], "cache_stale")

    def test_cache_write_failure_does_not_hide_results(self):
        class Broken(intel_net.MemoryCache):
            def put(self, source, key, entry):
                raise OSError("書けない")
        vulns, records, kev, epss = _material()
        doc = intel_net.run_query([REQUESTS], support.FakeHttp(vulns=vulns, records=records, kev=kev, epss=epss),
                                  support.clock(), None, Broken())
        self.assertEqual(doc["packages"][0]["status"], "ok")
        self.assertGreater(doc["cache_write_errors"], 0)

    def test_file_cache_paths_and_reads(self):
        store = {}
        cache = intel_net.FileCache("C:/data/cache/intel/", store.get, store.__setitem__)
        path = cache.path("osv-query", KEY)
        self.assertTrue(path.startswith("C:/data/cache/intel/osv-query/"))
        self.assertNotIn("requests", path)  # ファイル名に名前を出さない（鍵の SHA-256）
        entry = _cache_entry("osv-query", KEY, {"vulns": []}, support.NOW)
        cache.put("osv-query", KEY, entry)
        self.assertEqual(store[path], jsonio.canonical_bytes(entry))
        self.assertEqual(cache.get("osv-query", KEY), entry)
        store[path] = b"{broken"
        self.assertIsNone(cache.get("osv-query", KEY))

        def boom(_path):
            raise OSError("読めない")
        self.assertIsNone(intel_net.FileCache("x", boom, store.__setitem__).get("osv-query", KEY))


class CompromisedMarks(unittest.TestCase):
    """照会の結果の勧告のうち、既知の侵害版の一覧の項目の識別子に当たるものに、項目の ID を付ける（一覧の決まり osv_result。台帳は、この印で
    悪性と報告された部品を見分ける）。"""

    def test_marks(self):
        def entry(name, **ids):
            return {"id": name, "ecosystem": "pypi", "package": "requests", "compromised_versions": ["9.9.9"], "identifiers": ids, "matching": {"enabled": True}}
        vulns, records, kev, epss = _material()
        other = entry("CMP-902", mal=["MAL-2099-1"])
        for what, listed, expected in (
            ("勧告の ID", {"entries": [other, entry("CMP-901", ghsa=[GHSA])]}, ["CMP-901"]), ("別名", {"entries": [entry("CMP-901", cve=[CVE]), other]}, ["CMP-901"]),
            ("当たらない", {"entries": [other]}, []), ("一覧を読めない", None, None),
        ):
            with self.subTest(what=what):
                fake = support.FakeHttp(vulns=vulns, records=records, kev=kev, epss=epss)
                doc = intel_net.run_query([REQUESTS], fake, support.clock(), None, intel_net.MemoryCache(), compromised_doc=listed)
                self.assertEqual([adv["compromised"] for adv in doc["packages"][0]["advisories"]], [expected])
                self.assertEqual(doc["counts"]["compromised"], len(expected or []))


class ApprovalTable(unittest.TestCase):
    """照会の承認（tables/ac19_intel_approval.json）。"""

    def test_ac19_rows(self):
        table = support.load_table("ac19_intel_approval.json")
        self.assertTrue(table["rows"])
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                given = row["input"]
                plan = given["plan"]
                if plan is not None:
                    plan = dict(plan, list_sha256="a" * 64 if given["list"] == "match" else "b" * 64)
                preapproval = given["preapproval"]
                if preapproval is not None:
                    preapproval = dict(preapproval, approved_at="2026-11-23T02:59:00.000Z",
                                       run_id=support.RUN_ID if preapproval["run_id"] == "self" else
                                       "r20261120T000000Z-00000000")
                allowed, refusal = intel_net.approved_destinations(plan, "a" * 64, preapproval, support.RUN_ID,
                                                                   given["attended"])
                self.assertEqual(sorted(allowed), row["expect"]["allowed"])
                self.assertEqual(refusal, row["expect"]["refusal"])

    def test_not_approved_sends_nothing(self):
        vulns, records, kev, epss = _material()
        for allowed in (frozenset(), frozenset([intel_parse.DEST_KEV, intel_parse.DEST_EPSS])):
            with self.subTest(allowed=sorted(allowed)):
                fake = support.FakeHttp(vulns=vulns, records=records, kev=kev, epss=epss)
                doc = intel_net.run_query([REQUESTS], fake, support.clock(), None, intel_net.MemoryCache(), allowed)
                self.assertEqual(fake.calls, [])
                self.assertEqual(doc["packages"][0]["status"], "not_approved")
                self.assertIsNone(doc["packages"][0]["advisory_count"])
                self.assertEqual(doc["reasons"], ["NOT_APPROVED"])
                self.assertEqual(doc["query_summary"]["requests"], 0)

    def test_send_layer_refuses_unapproved_destination(self):
        # 呼び手の確かめとは別に、送信の入口でも承認の無い宛先へ送らない（二重の担保）
        fake = support.FakeHttp()
        run = intel_net._QueryRun(fake, support.clock(), None, None, frozenset([intel_parse.DEST_OSV]), None, None)
        for destination, method, url in ((intel_parse.DEST_KEV, "GET", intel_net.KEV_URL),
                                         (intel_parse.DEST_EPSS, "GET", intel_net.epss_url(["CVE-2021-44228"]))):
            with self.subTest(destination=destination):
                with self.assertRaises(intel_net.FetchError) as caught:
                    run.send(destination, method, url, None, 1024)
                self.assertEqual(caught.exception.kind, "not_approved")
        with self.assertRaises(intel_net.FetchError) as caught:
            run.send(intel_parse.DEST_OSV, "GET", intel_net.KEV_URL, None, 1024)
        self.assertEqual(caught.exception.kind, "policy")
        self.assertEqual(fake.calls, [])

    def test_partial_approval(self):
        vulns, records, kev, epss = _material()
        fake = support.FakeHttp(vulns=vulns, records=records, kev=kev, epss=epss)
        doc = intel_net.run_query([REQUESTS], fake, support.clock(), None, intel_net.MemoryCache(),
                                  frozenset([intel_parse.DEST_OSV]))
        self.assertEqual((fake.count("kev"), fake.count("epss")), (0, 0))
        advisory = doc["packages"][0]["advisories"][0]
        self.assertEqual((advisory["kev_status"], advisory["epss_status"]), ("unknown", "unknown"))
        self.assertEqual(doc["sources"]["kev"]["status"], "not_approved")
        self.assertIn("LOOKUP_FAILED", doc["reasons"])


class DestinationTable(unittest.TestCase):
    """固定の宛先と接続してよいアドレス（tables/ac19_intel_destination.json）。"""

    def test_urls(self):
        table = support.load_table("ac19_intel_destination.json")
        for row in table["urls"]:
            with self.subTest(id=row["id"]):
                self.assertEqual(intel_net.fixed_url_ok(row["destination"], row["method"], row["url"]), row["ok"])

    def test_addresses(self):
        table = support.load_table("ac19_intel_destination.json")
        for row in table["addresses"]:
            with self.subTest(id=row["id"]):
                self.assertEqual(intel_net.is_public_address(row["address"]), row["public"])

    def test_url_builders(self):
        self.assertEqual(intel_net.osv_vuln_url("RHSA-2023:1234"), "https://api.osv.dev/v1/vulns/RHSA-2023%3A1234")
        for bad in ("../x", "", "a b"):
            with self.assertRaises(intel_net.FetchError):
                intel_net.osv_vuln_url(bad)
        with self.assertRaises(intel_net.FetchError):
            intel_net.epss_url(["CVE-2021-44228", "requests"])
        with self.assertRaises(intel_net.FetchError):
            intel_net.epss_url([])

    def test_policy_check_blocks_sending(self):
        vulns, records, kev, epss = _material()
        fake = support.FakeHttp(vulns=vulns, records=records, kev=kev, epss=epss)
        doc = intel_net.run_query([REQUESTS], fake, support.clock(), None, None, None, None, lambda url: False)
        self.assertEqual(fake.calls, [])
        self.assertEqual(doc["packages"][0]["error"], "policy")


class SendContent(unittest.TestCase):
    """INV-12: 送るのは公開の依存の名前・版・エコシステムと公開の ID だけ。非公開の名前・対象の内容は送らない。"""

    def _public_and_hidden(self):
        files = {
            "requirements.txt": {"lines": ["requests==2.31.0", "-e git+https://example.invalid/r.git#egg=secret-tool",
                                           "flask>=2", ""]},
            "package-lock.json": {"json": {"lockfileVersion": 3, "packages": {
                "": {"name": "secret-app"},
                "node_modules/lodash": {"version": "4.17.21", "resolved": "https://registry.npmjs.org/lodash/-/lodash-4.17.21.tgz"},
                "node_modules/@secret/ui": {"version": "1.0.0", "resolved": "https://npm.corp.example/@secret/ui/-/ui-1.0.0.tgz"},
                "node_modules/secret-local": {"version": "1.0.0", "resolved": "file:../secret-local"}}}},
        }
        return lockfile.collect(sorted(files), support.TableReader(files))

    def test_only_public_fields_are_sent(self):
        doc = self._public_and_hidden()
        public = doc["public"]
        self.assertEqual([(p["ecosystem"], p["name"]) for p in public], [("PyPI", "requests"), ("npm", "lodash")])
        vulns, records, kev, epss = _material()
        fake = support.FakeHttp(vulns=vulns, records=records, kev=kev, epss=epss)
        intel_net.run_query(public, fake, support.clock(), None, intel_net.MemoryCache())
        self.assertTrue(fake.calls)
        sent_triples = []
        for call in fake.calls:
            self.assertTrue(intel_net.fixed_url_ok(urlhost(call["url"]), call["method"], call["url"]), call["url"])
            self.assertEqual(set(call["headers"]) - {"User-Agent", "Accept", "Content-Type"}, set())
            # User-Agent は製品名（本プラグインの名前。core/names.py）とリポジトリの URL だけ
            self.assertEqual(call["headers"]["User-Agent"], "%s (+%s)" % (names.PLUGIN_NAME, names.REPOSITORY_URL))
            if call["target"] == "querybatch":
                body = json.loads(call["body"].decode("utf-8"))
                self.assertEqual(set(body), {"queries"})
                for query in body["queries"]:
                    self.assertLessEqual(set(query), {"package", "version", "page_token"})
                    self.assertEqual(set(query["package"]), {"ecosystem", "name"})
                    sent_triples.append((query["package"]["ecosystem"], query["package"]["name"], query["version"]))
            else:
                self.assertIsNone(call["body"])
        self.assertEqual(sorted(sent_triples), sorted((p["ecosystem"], p["name"], p["version"]) for p in public))
        text = fake.sent_text()
        for hidden in ("secret-tool", "secret-app", "@secret/ui", "secret-local", "flask", "requirements.txt",
                       "package-lock.json", "npm.corp.example", "example.invalid"):
            self.assertNotIn(hidden, text)

    def test_zero_public_sends_nothing(self):
        fake = support.FakeHttp()
        doc = intel_net.run_query([], fake, support.clock(), None, intel_net.MemoryCache())
        self.assertEqual(fake.calls, [])
        self.assertEqual((doc["counts"]["packages"], doc["reasons"], doc["query_summary"]["requests"]), (0, [], 0))

    def test_invalid_entries_are_not_sent(self):
        fake = support.FakeHttp()
        doc = intel_net.run_query([{"ecosystem": "PyPI", "name": "Bad Name", "version": "1.0"},
                                   {"ecosystem": "Maven", "name": "a", "version": "1"}],
                                  fake, support.clock(), None, intel_net.MemoryCache())
        self.assertEqual(fake.calls, [])
        self.assertEqual([p["status"] for p in doc["packages"]], ["invalid", "invalid"])
        self.assertEqual(doc["reasons"], ["UNSUPPORTED_FORMAT"])

    def test_batching_and_epss_chunks(self):
        deps = [support.dep("npm", "p%03d" % i, "1.0.0") for i in range(7)]
        vulns = {("npm", d["name"], "1.0.0"): ["GHSA-2222-3333-%04d" % i] for i, d in enumerate(deps)}
        records = {}
        epss = {}
        for i in range(7):
            vid = "GHSA-2222-3333-%04d" % i
            cve = "CVE-2024-%04d" % (1000 + i)
            records[vid] = support.osv_record(vid, [cve], package=("npm", "p%03d" % i))
            epss[cve] = {"cve": cve, "epss": "0.1", "percentile": "0.5", "date": support.NOW.date().isoformat()}
        fake = support.FakeHttp(vulns=vulns, records=records, kev=support.kev_doc([]), epss=epss)
        doc = intel_net.run_query(deps, fake, support.clock(), None, intel_net.MemoryCache(),
                                  limits={"osv_batch": 3, "epss_batch": 2})
        self.assertEqual(fake.count("querybatch"), 3)
        self.assertEqual(fake.count("epss"), 4)
        self.assertEqual(doc["counts"]["advisories"], 7)
        self.assertEqual(doc["counts"]["kev_listed"], 0)
        self.assertEqual([a["kev_status"] for p in doc["packages"] for a in p["advisories"]], ["not_listed"] * 7)

    def test_detail_limit(self):
        vulns = {("PyPI", "requests", "2.31.0"): ["PYSEC-2024-%d" % n for n in range(5)]}
        records = {vid: support.osv_record(vid) for vid in vulns[("PyPI", "requests", "2.31.0")]}
        fake = support.FakeHttp(vulns=vulns, records=records)
        doc = intel_net.run_query([REQUESTS], fake, support.clock(), None, intel_net.MemoryCache(),
                                  limits={"osv_max_details": 2})
        self.assertEqual(fake.count("vuln"), 2)
        package = doc["packages"][0]
        self.assertEqual(package["status"], "partial")
        self.assertEqual(sorted(a["detail_status"] for a in package["advisories"]), ["ok", "ok", "unavailable",
                                                                                  "unavailable", "unavailable"])
        self.assertEqual(doc["sources"]["osv"]["errors"], {"detail_limit": 3})


def urlhost(url):
    return url.split("/", 3)[2]


class DefaultFetch(unittest.TestCase):
    """既定の送信の実体の、接続の前に止める経路（ここでは名前解決と接続をしない）。"""

    def test_private_address_is_not_connected(self):
        resolved = []

        def resolver(host, port):
            resolved.append((host, port))
            return ["10.0.0.5", "93.184.216.34"]
        fetch = intel_net.default_http_fetch({}, resolver)
        with self.assertRaises(intel_net.FetchError) as caught:
            fetch(method="GET", url=intel_net.KEV_URL, headers={}, body=None, timeout_s=1, max_bytes=10)
        self.assertEqual(caught.exception.kind, "address")
        self.assertEqual(resolved, [("www.cisa.gov", 443)])
        with self.assertRaises(intel_net.FetchError) as caught:
            intel_net.default_http_fetch({}, lambda host, port: [])(method="GET", url=intel_net.KEV_URL, headers={},
                                                                    body=None, timeout_s=1, max_bytes=10)
        self.assertEqual(caught.exception.kind, "address")

    def test_policy_and_proxy_errors(self):
        never = intel_net.default_http_fetch({}, lambda host, port: self.fail("名前解決をしない"))
        for url in ("http://api.osv.dev/v1/querybatch", "https://user:pw@api.osv.dev/", "https://api.osv.dev:99999/",
                    "https://api.osv.dev/#x", "https:///x"):
            with self.subTest(url=url):
                with self.assertRaises(intel_net.FetchError) as caught:
                    never(method="GET", url=url, headers={}, body=None, timeout_s=1, max_bytes=10)
                self.assertEqual(caught.exception.kind, "policy")
        for proxy in ("socks5://p:1080", "http://user:pw@p:8080", "http://p:99999", "http://p:8080/path", 8080):
            with self.subTest(proxy=proxy):
                fetch = intel_net.default_http_fetch({"proxy": proxy}, lambda host, port: self.fail("名前解決をしない"))
                with self.assertRaises(intel_net.FetchError) as caught:
                    fetch(method="GET", url=intel_net.KEV_URL, headers={}, body=None, timeout_s=1, max_bytes=10)
                self.assertEqual(caught.exception.kind, "proxy")

    def test_timeout_kinds(self):
        # 3.9 の socket.timeout は OS の接続の時間切れ（TimeoutError）と別の型（3.10 から同じ）。どちらも timeout に分ける
        for error, kind in ((socket.timeout(), "timeout"), (TimeoutError(), "timeout"), (ConnectionRefusedError(), "connect")):
            with self.subTest(error=error.__class__.__name__):
                def resolver(host, port, error=error):
                    raise error

                fetch = intel_net.default_http_fetch({}, resolver)
                with self.assertRaises(intel_net.FetchError) as caught:
                    fetch(method="GET", url=intel_net.KEV_URL, headers={}, body=None, timeout_s=1, max_bytes=10)
                self.assertEqual(caught.exception.kind, kind)

    def test_number_headers_are_ascii_digits(self):
        # Content-Length と Retry-After は ASCII の数字だけを数として読む（str.isdigit は上付きの 2 などにも真で、int と float が
        # 読めずに例外になる。長い数字は 3.9.13 までの int の変換に桁数の 2 乗の時間がかかる）
        class Response(object):
            def __init__(self, length, body=b"ok"):
                self.length = length
                self.body = [body, b""]

            def getheader(self, name):
                return self.length if name == "Content-Length" else None

            def read(self, size):
                return self.body.pop(0)

        deadline = time.monotonic() + 60
        for length in (chr(0xB2), chr(0x0663), "9" * 21, " 5", "", "x"):
            with self.subTest(length=ascii(length)):
                self.assertEqual(intel_net._read_limited(Response(length), 10, deadline), b"ok")
        with self.assertRaises(intel_net.FetchError) as caught:
            intel_net._read_limited(Response("11"), 10, deadline)
        self.assertEqual(caught.exception.kind, "too_large")
        for value, expected in ((chr(0xB2), 1.0), ("9" * 21, 1.0), ("3", 3.0), (" 4 ", 4.0), (None, 1.0)):
            with self.subTest(retry_after=ascii(value)):
                self.assertEqual(intel_net._retry_after({"retry-after": value}, 1.0), expected)


class MainB19(unittest.TestCase):
    """B19 `intel query --run <R>` の結合（登録簿と照合した plan・scope、データ面のキャッシュ、封筒）。"""

    def setUp(self):
        vulns, records, kev, epss = _material()
        self.fake = support.FakeHttp(vulns=vulns, records=records, kev=kev, epss=epss)
        self.home = support.TempHome(http_fetch=self.fake)
        self.home.write_target("requirements.txt", b"requests==2.31.0\n")
        self.home.write_target("web/package-lock.json", json.dumps({"lockfileVersion": 3, "packages": {
            "": {}, "node_modules/@secret/ui": {"version": "1.0.0", "resolved": "https://npm.corp.example/@secret/ui/-/ui-1.0.0.tgz"}}}).encode("utf-8"))
        self.home.write_inventory(["requirements.txt", "web/package-lock.json"])

    def tearDown(self):
        self.home.close()

    def _main(self, module, verb):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = module.main(["intel", verb, "--run", support.RUN_ID], self.home.deps)
        lines = out.getvalue().splitlines()
        self.assertEqual(len(lines), 1)
        return code, json.loads(lines[0])

    def _prepare(self, attended="interactive", approve=True, preapproval_run=None, network=None, data_root=True):
        self.home.write_state(attended=attended, data_root=data_root)
        code, env = self._main(lockfile, "lockfiles")
        self.assertEqual(code, 0)
        plan = {"schema": "bb.plan/1", "intel": {"query": approve, "destinations": env["data"]["destinations"],
                                                 "public_count": env["data"]["public"],
                                                 "excluded_count": env["data"]["excluded"],
                                                 "list_sha256": env["data"]["list_sha256"]}}
        scope = {"schema": "bb.scope/1", "network": network or {"proxy": None, "tls_verify": True, "ca_file": None},
                 "intel_preapproval": {"destinations": list(intel_parse.DESTINATIONS),
                                       "approved_at": "2026-11-23T02:59:00.000Z",
                                       "run_id": preapproval_run or support.RUN_ID}}
        self.home.register(scope=scope, plan=plan)
        return env

    def test_query_writes_results_and_cache(self):
        self._prepare()
        code, env = self._main(intel_net, "query")
        self.assertEqual(code, 0)
        self.assertEqual((env["cmd"], env["ok"], env["reasons"]), ("intel query", True, []))
        self.assertEqual(env["data"]["approval"], {"allowed": sorted(intel_parse.DESTINATIONS), "refusal": None})
        self.assertIn(env["data"]["netpolicy"], ("checked", "unavailable"))
        self.assertFalse(env["data"]["via_proxy"])
        results = self.home.read_tmp(intel_net.RESULTS_FILE)
        self.assertEqual(results["schema"], intel_net.RESULTS_SCHEMA)
        self.assertEqual([(p["name"], p["status"], p["advisory_count"]) for p in results["packages"]],
                         [("requests", "ok", 1)])
        self.assertEqual(results["packages"][0]["advisories"][0]["advisory_id"], CVE)
        self.assertEqual(results["cache"], "data_root")
        self.assertNotIn("@secret/ui", self.fake.sent_text())
        for call in self.fake.calls:
            self.assertTrue(intel_net.fixed_url_ok(urlhost(call["url"]), call["method"], call["url"]))
        # データ面の cache/intel/ に取得日時つきで書き、24 時間以内の 2 回目は送らない
        cache_root = os.path.join(self.home.data_root, "cache", "intel")
        self.assertEqual(sorted(safe_io.listdir(cache_root)), ["epss", "kev", "osv-query", "osv-vuln"])
        before = len(self.fake.calls)
        code, env = self._main(intel_net, "query")
        self.assertEqual(code, 0)
        self.assertEqual(len(self.fake.calls), before)
        results = self.home.read_tmp(intel_net.RESULTS_FILE)
        self.assertEqual(results["packages"][0]["freshness"], "cache_fresh")

    def test_declined_in_this_run_sends_nothing(self):
        self._prepare(preapproval_run="r20261120T000000Z-00000000")
        code, env = self._main(intel_net, "query")
        self.assertEqual(code, 0)
        self.assertEqual(self.fake.calls, [])
        self.assertEqual(env["reasons"], ["NOT_APPROVED"])
        self.assertEqual(env["data"]["approval"]["refusal"], "NOT_APPROVED")

    def test_non_interactive_uses_preapproval(self):
        self._prepare(attended="non_interactive", preapproval_run="r20261120T000000Z-00000000")
        code, env = self._main(intel_net, "query")
        self.assertEqual((code, env["reasons"]), (0, []))
        self.assertTrue(self.fake.calls)

    def test_plan_without_query_sends_nothing(self):
        self._prepare(approve=False)
        code, env = self._main(intel_net, "query")
        self.assertEqual((code, env["reasons"], self.fake.calls), (0, ["NOT_APPROVED"], []))

    def test_unregistered_plan_is_not_used(self):
        self._prepare()
        plan_path = os.path.join(self.home.target_dir, "runs", support.RUN_ID, "plan.json")
        roots = paths.roots(self.home.deps, data_root=self.home.data_root)
        safe_io.write_bytes(plan_path, b'{"intel": {"query": true}}\n', roots)  # 登録簿と一致しない計画
        code, env = self._main(intel_net, "query")
        self.assertEqual((code, env["reasons"], self.fake.calls), (0, ["NOT_APPROVED"], []))

    def test_proxy_notice(self):
        self._prepare(network={"proxy": "http://proxy.corp.example:8080", "tls_verify": True, "ca_file": None})
        code, env = self._main(intel_net, "query")
        self.assertEqual(code, 0)
        self.assertTrue(env["data"]["via_proxy"])
        self.assertIn("プロキシ経由: 解決後アドレスの検査なし", env["display"])

    def test_memory_cache_without_data_root(self):
        self._prepare(data_root=False)
        code, env = self._main(intel_net, "query")
        self.assertEqual(code, 0)
        self.assertEqual(self.home.read_tmp(intel_net.RESULTS_FILE)["cache"], "memory")

    def test_failure_is_reported_with_count(self):
        self.fake.failures = [{"target": "querybatch", "kind": "http_503", "seen": 0, "used": 0}]
        self._prepare()
        code, env = self._main(intel_net, "query")
        self.assertEqual(code, 0)  # 判定不能も正当な終了
        self.assertEqual(env["reasons"], ["LOOKUP_FAILED"])
        self.assertEqual(env["data"]["lookup_failed"], 1)
        self.assertIn("1 件のパッケージが判定不能で、『該当なし』ではありません", env["display"])

    def test_tampered_or_missing_deps_file(self):
        self.home.write_state()
        with self.assertRaises(BBError) as caught:
            intel_net.main(["intel", "query", "--run", support.RUN_ID], self.home.deps)
        self.assertEqual(caught.exception.exit_code, 1)
        self._prepare()
        path = lockfile.deps_path(self.home.deps, support.RUN_ID)
        doc = safe_io.read_json(path, base=self.home.home)
        doc["public"].append({"ecosystem": "npm", "name": "@secret/ui", "version": "1.0.0"})
        safe_io.write_json(path, doc, self.home.roots)
        with self.assertRaises(BBError) as caught:
            intel_net.main(["intel", "query", "--run", support.RUN_ID], self.home.deps)
        self.assertEqual(caught.exception.exit_code, 12)
        self.assertEqual(self.fake.calls, [])

    def test_usage(self):
        with self.assertRaises(BBError) as caught:
            intel_net.main(["intel", "lockfiles", "--run", support.RUN_ID], self.home.deps)
        self.assertEqual(caught.exception.exit_code, 2)
