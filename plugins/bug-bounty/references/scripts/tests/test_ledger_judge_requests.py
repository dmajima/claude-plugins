"""B24 の動的な再確認の要求の作り方の L1（LD-54・LD-55・U10）。表は tables/ld54_judge_requests.json。

- 能動の 6 クラス（XSS-REFL・REDIRECT・HDRINJ・ERROR・SQLI-CMP・PATH）は指摘の dynamic_hint と環境の base_urls[0] から、
  送る値を judge.active_values の 1 か所が実行の nonce から決めて作る（モデルが値を書く経路は無い）。認可は作らない
- 受動の確認は観点の判断の規則（probe の derive）が決まるものだけ。経路は規則と同じクラスの受動の hint（param は null）の
  route、hint が無ければ設定の指摘だけ / 。版の識別子を取る要求は先頭の 1 件
- 値は nonce が同じなら同じ、違えば違う。要求の URL は core/netpolicy の形の検査を通る（HDRINJ の CR LF は除く）
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import re
import unittest
from urllib.parse import unquote

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

import ledger_support as support  # noqa: E402
from core import netpolicy  # noqa: E402
from ledger import judge, ledger  # noqa: E402

FINDING_ID = "BB-12345678-0001"
NONCE = "0123456789abcdef0123456789abcdef"
OTHER_NONCE = "fedcba9876543210fedcba9876543210"
DERIVES = (
    "reflection",
    "location",
    "header_injection",
    "error_markers",
    "sqli_original",
    "sqli_true",
    "sqli_false",
    "sqli_original_repeat",
    "path_traversal:unix",
    "path_traversal:windows",
)


def finding_of(spec):
    finding = {"finding_id": FINDING_ID, "area": spec["area"], "class": {"viewpoint_id": spec["viewpoint"]}}
    hint = spec.get("hint")
    if hint is not None:
        finding["dynamic_hint"] = dict(hint, method="GET", evidence={"path": "src/app.py", "line_start": 3, "line_end": 3})
    return finding


def env_of(base, version_source=None):
    return None if base is None else {"env_id": "e1", "base_urls": [base], "version_source": version_source}


def split_url(url):
    """(経路, param, 値)。値は百分率符号化を解いたもの"""
    rest = url.split("://", 1)[1]
    path_query = rest[rest.index("/") :]
    path, _sep, query = path_query.partition("?")
    if not query:
        return path, None, None
    key, _sep, value = query.partition("=")
    return path, key, unquote(value)


class RequestTable(unittest.TestCase):
    def setUp(self):
        self.classes = judge._dynamic_classes()
        self.assertTrue(self.classes, "知識資産の dynamic-classes.json を読めない")

    def test_rows(self):
        table = support.load_table("ld54_judge_requests.json")
        for row in table["rows"]:
            spec = row["input"]
            with self.subTest(id=row["id"], what=row["what"]):
                requests = judge.build_requests(finding_of(spec), env_of(spec["base"]), self.classes, NONCE)
                self.assertEqual(len(requests), len(row["expect"]), requests)
                for request, expect in zip(requests, row["expect"]):
                    marker = "bb" + judge.request_token(NONCE, FINDING_ID, request["check_class"])
                    self.assertEqual((request["kind"], request["finding_id"]), ("check", FINDING_ID))
                    self.assertEqual(
                        (request["derive"], request["check_class"], request["method"], request["param"]),
                        (expect["derive"], expect["check_class"], expect["method"], expect["param"]),
                    )
                    path, key, value = split_url(request["url"])
                    self.assertEqual(path, expect["path"])
                    self.assertEqual(key, expect["param"])
                    if expect["value"] is None:
                        self.assertIsNone(value)
                    else:
                        self.assertRegex(value, expect["value"].replace("{M}", re.escape(marker)))
                    if expect["netpolicy"] is None:
                        target = netpolicy.parse_url(request["url"])
                        self.assertEqual(target.url, request["url"])
                    else:
                        with self.assertRaises(netpolicy.UrlRejected) as caught:
                            netpolicy.parse_url(request["url"])
                        self.assertEqual(caught.exception.detail, expect["netpolicy"])

    def test_derive_ids_are_the_agreed_set(self):
        """probe（T2-02）と合わせた derive の ID（変えるときは probe と同時に変える）"""
        found = set()
        for class_id in ledger.HINT_CLASSES:
            found.update(derive for derive, _value in judge.active_values(class_id, "0" * 16))
        self.assertEqual(found, set(DERIVES))
        self.assertEqual(judge.active_values("DYN-A-AUTHZ", "0" * 16), [])
        self.assertEqual(
            sorted(rule for _class_id, _method, rule in judge.PASSIVE_RULES.values()),
            sorted(["frame_protection", "csp_present", "cookie_secure", "cookie_secure", "https_valid"]),
        )

    def test_values_follow_the_nonce(self):
        """値は実行の nonce・指摘・クラスだけで決まる（同じなら同じ・違えば違う）。目印に nonce そのものを出さない"""
        spec = {"viewpoint": "VP-ASW-01", "area": "static", "hint": {"class_id": "DYN-A-SQLI-CMP", "route": "/users", "param": "id"}}
        first = judge.build_requests(finding_of(spec), env_of("http://127.0.0.1:8080/"), self.classes, NONCE)
        again = judge.build_requests(finding_of(spec), env_of("http://127.0.0.1:8080/"), self.classes, NONCE)
        other = judge.build_requests(finding_of(spec), env_of("http://127.0.0.1:8080/"), self.classes, OTHER_NONCE)
        self.assertEqual(first, again)
        self.assertNotEqual([item["url"] for item in first], [item["url"] for item in other])
        xss = {"viewpoint": "VP-ASW-05", "area": "static", "hint": {"class_id": "DYN-A-XSS-REFL", "route": "/search", "param": "q"}}
        url = judge.build_requests(finding_of(xss), env_of("http://127.0.0.1:8080/"), self.classes, NONCE)[0]["url"]
        self.assertNotIn(NONCE, url)
        self.assertNotEqual(judge.request_token(NONCE, FINDING_ID, "DYN-A-XSS-REFL"), judge.request_token(NONCE, "BB-12345678-0002", "DYN-A-XSS-REFL"))

    def test_builders_can_be_replaced_per_class(self):
        """要求を作る関数はクラスごとに差し替えられる（REQUEST_BUILDERS）"""
        self.assertEqual(sorted(judge.REQUEST_BUILDERS), sorted(ledger.HINT_CLASSES))
        self.assertEqual(sorted(ledger.HINT_PASSIVE_CLASSES), sorted(set(class_id for class_id, _method, _rule in judge.PASSIVE_RULES.values())))
        spec = {"viewpoint": "VP-ASW-05", "area": "static", "hint": {"class_id": "DYN-A-XSS-REFL", "route": "/search", "param": "q"}}
        original = judge.REQUEST_BUILDERS["DYN-A-XSS-REFL"]
        judge.REQUEST_BUILDERS["DYN-A-XSS-REFL"] = lambda finding, env, classes, nonce: []
        try:
            self.assertEqual(judge.build_requests(finding_of(spec), env_of("http://127.0.0.1:8080/"), self.classes, NONCE), [])
        finally:
            judge.REQUEST_BUILDERS["DYN-A-XSS-REFL"] = original
        self.assertEqual(len(judge.build_requests(finding_of(spec), env_of("http://127.0.0.1:8080/"), self.classes, NONCE)), 1)


class VersionRequest(unittest.TestCase):
    def test_header_and_path_sources(self):
        header = judge.version_request(env_of("http://127.0.0.1:8080/", {"kind": "header", "name": "X-App-Version", "pattern": "^(.+)$"}))
        self.assertEqual(
            header,
            {"kind": "version", "finding_id": None, "method": "GET", "url": "http://127.0.0.1:8080/", "check_class": "VERSION", "derive": "version_id", "route": "/", "param": None},
        )
        # kind=path の name は host の根からの経路（probe の version_of が要求の経路と name を比べる）
        path = judge.version_request(env_of("https://staging.example.com/app/", {"kind": "path", "name": "/version.txt", "pattern": "^(.+)$"}))
        self.assertEqual((path["url"], path["route"]), ("https://staging.example.com/version.txt", "/version.txt"))
        nested = judge.version_request(env_of("http://127.0.0.1:8080/", {"kind": "path", "name": "/app/build/version", "pattern": "^(.+)$"}))
        self.assertEqual(nested["url"], "http://127.0.0.1:8080/app/build/version")

    def test_no_request_without_a_usable_source(self):
        for source in (None, {"kind": "path", "name": "/../secret", "pattern": "x"}, {"kind": "path", "name": "version.txt", "pattern": "x"}, {"kind": "cookie", "name": "v", "pattern": "x"}):
            with self.subTest(source=source):
                self.assertIsNone(judge.version_request(env_of("http://127.0.0.1:8080/", source)))
        self.assertIsNone(judge.version_request(None))


if __name__ == "__main__":
    unittest.main()
