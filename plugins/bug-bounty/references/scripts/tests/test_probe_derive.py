# 導出値の L1（AC-47・INV-26。応答の本文とヘッダの値そのものを導出値に入れない）。表は tables/ac47_probe_derive.json
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest
from datetime import timedelta

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import probe_testlib as pl  # noqa: E402
from core import jsonio, netpolicy  # noqa: E402
from probe import probe_net  # noqa: E402

_MISSING = object()


def _dig(value, dotted):
    for part in dotted.split("."):
        if isinstance(value, list):
            index = int(part)
            if index >= len(value):
                return _MISSING
            value = value[index]
        elif isinstance(value, dict):
            if part not in value:
                return _MISSING
            value = value[part]
        else:
            return _MISSING
    return value


def _response(spec):
    tls = None
    if spec.get("tls"):
        tls = dict(spec["tls"])
        days = tls.pop("not_after_days", None)
        tls["not_after_epoch"] = int((pl.NOW + timedelta(days=days)).timestamp()) if days is not None else None
    body = spec.get("body", "").encode("utf-8")
    return probe_net.Response(spec.get("status", 200), [tuple(item) for item in spec.get("headers", [])], body, False, tls)


class DeriveTable(unittest.TestCase):
    def test_ac47_derive_rows(self):
        table = pl.load_table("ac47_probe_derive.json")
        for row in table["rows"]:
            spec = row["input"]
            with self.subTest(id=row["id"]):
                target = netpolicy.parse_url(spec["url"])
                derived = probe_net.derive(spec["derive"], _response(spec), target, pl.NOW)
                self.assertEqual(derived["kind"], spec["derive"])
                for dotted, value in row["expect"].items():
                    self.assertEqual(_dig(derived, dotted), value, dotted)
                rendered = jsonio.canonical(derived)
                for text in row.get("absent", []):
                    self.assertNotIn(text, rendered)

    def test_body_never_appears_in_any_derive(self):
        body = ("<html><title>Index of /</title>" + pl.BODY_CANARY + "<b>Traceback (most recent call last)</b></html>").encode("utf-8")
        response = probe_net.Response(200, [("Location", "/x"), ("Set-Cookie", "s=" + pl.BODY_CANARY)], body)
        target = netpolicy.parse_url("https://staging.example.com/s?q=" + pl.BODY_CANARY)
        for kind in probe_net.DERIVE_IDS:
            with self.subTest(kind=kind):
                rendered = jsonio.canonical(probe_net.derive(kind, response, target, pl.NOW))
                self.assertNotIn(pl.BODY_CANARY, rendered)

    def test_ac46_verdict_rows(self):
        table = pl.load_table("ac46_probe_verdict.json")
        for row in table["rows"]:
            spec = row["input"]
            with self.subTest(id=row["id"]):
                target = netpolicy.parse_url(spec.get("url", "https://staging.example.com/"))
                tls = {"version": "TLSv1.3", "cipher": "TLS_AES_128_GCM_SHA256", "bits": 128, "not_after_epoch": None} if spec.get("tls") else None
                response = probe_net.Response(spec["status"], [tuple(item) for item in spec.get("headers", [])], spec.get("body", "").encode("utf-8"), False, tls)
                env = {"version_source": spec.get("version"), "base_urls": [spec.get("base_url", "https://staging.example.com/")]}
                if spec.get("version_request"):
                    item = {"check_class": probe_net.VERSION_CLASS, "finding_id": None, "derive": "version"}
                else:
                    item = {"check_class": spec.get("check_class", "DYN-P-HEADERS"), "finding_id": "BB-11111111-0001", "derive": spec.get("derive")}
                    if "observe_name" in spec:
                        # plan.json の要求は、値があるときだけ observe_name を持つ（LD-59）
                        item["observe_name"] = spec["observe_name"]
                edge = spec.get("edge") or {"block": [], "markers": []}
                hmap = probe_net.breaker.header_map(response.headers)
                found = probe_net.judgement(item, response, hmap, target, edge, env)
                self.assertIn(found["verdict"], probe_net.VERDICTS)
                self.assertIsNone(found["positive_control"])
                for key, value in row["expect"].items():
                    self.assertEqual(found[key], value, key)

    def test_ac46_active_rows(self):
        letters = {
            "A": {"status": 200, "bytes": 10, "sha256": "a" * 64},
            "B": {"status": 200, "bytes": 12, "sha256": "b" * 64},
            "C": {"status": 200, "bytes": 11, "sha256": "c" * 64},
            "N": {"status": 404, "bytes": 9, "sha256": "d" * 64},
            "E": {"status": 200, "bytes": 0, "sha256": "e" * 64},
            "R": {"status": 302, "bytes": 0, "sha256": "f" * 64},
        }
        table = pl.load_table("ac46_probe_active.json")
        observe = probe_net.breaker.load_observe()
        for row in table["rows"]:
            spec = row["input"]
            with self.subTest(id=row["id"]):
                if "sqli" in spec:
                    members = dict((role, letters[value] if value else None) for role, value in spec["sqli"].items())
                    verdict, precondition = probe_net.sqli_verdict(members)
                    self.assertEqual(verdict, row["expect"]["verdict"])
                    self.assertEqual(precondition, row["expect"].get("precondition"))
                    continue
                # クエリは送ったものを渡す（ヘッダ注入の値の改行は netpolicy が拒むので、URL には含めない）
                target = netpolicy.parse_url("https://staging.example.com/p")
                body = spec.get("body", "").encode("utf-8")
                response = probe_net.Response(spec["status"], [tuple(item) for item in spec.get("headers", [])], body)
                hmap = probe_net.breaker.header_map(response.headers)
                item = {"check_class": spec["class"], "finding_id": "BB-11111111-0001", "derive": None}
                found = probe_net.judgement(item, response, hmap, target, {"block": [], "markers": []}, {}, observe, spec["query"])
                for key, value in row["expect"].items():
                    self.assertEqual(found[key], value, key)
                self.assertIsNone(found["version_id"])
                # 判定の欄に本文を含めない
                rendered = jsonio.canonical(found)
                if spec.get("body"):
                    self.assertNotIn(spec["body"][:20], rendered)

    def test_destination_copy_only_for_header_injection(self):
        url = "https://staging.example.com/set?lang=en%0D%0AX-BB-Probe:%20bbx1a2b3c&x=1"
        check_url, original = probe_net.destination_check_url({"check_class": "DYN-A-HDRINJ", "url": url})
        self.assertEqual(check_url, "https://staging.example.com/set?lang=enX-BB-Probe:%20bbx1a2b3c&x=1")
        self.assertEqual(original, "lang=en%0D%0AX-BB-Probe:%20bbx1a2b3c&x=1")
        netpolicy.parse_url(check_url)
        # ほかのクラス・鍵の中の改行・フラグメントは写しを作らない（そのまま判定に通らない）
        self.assertEqual(probe_net.destination_check_url({"check_class": "DYN-A-XSS-REFL", "url": url}), (url, None))
        keyed = "https://staging.example.com/set?la%0Ang=en"
        self.assertEqual(probe_net.destination_check_url({"check_class": "DYN-A-HDRINJ", "url": keyed}), (keyed, None))
        fragment = url + "#f"
        self.assertEqual(probe_net.destination_check_url({"check_class": "DYN-A-HDRINJ", "url": fragment}), (fragment, None))

    def test_withheld_judgement_never_decides(self):
        found = probe_net.withheld_judgement({"block": [], "markers": []})
        self.assertEqual((found["verdict"], found["origin_evidence"], found["version_id"]), ("inconclusive", False, None))

    def test_derive_id_defaults(self):
        self.assertEqual(probe_net.derive_id({"check_class": "DYN-P-COOKIE", "derive": None}), "cookies")
        self.assertEqual(probe_net.derive_id({"check_class": "DYN-A-AUTHZ", "derive": "unknown"}), "status_only")
        self.assertEqual(probe_net.derive_id({"check_class": "DYN-P-HEADERS", "derive": "ownership_token"}), "headers")
        self.assertEqual(probe_net.derive_id({"check_class": "OWNERSHIP", "derive": "headers"}), "ownership_token")
        self.assertEqual(probe_net.derive_id({"check_class": "DYN-X", "derive": None}), "status_only")
        for class_id, kind in probe_net.DERIVE_DEFAULTS.items():
            self.assertIn(kind, probe_net.DERIVE_IDS, class_id)


if __name__ == "__main__":
    unittest.main()
