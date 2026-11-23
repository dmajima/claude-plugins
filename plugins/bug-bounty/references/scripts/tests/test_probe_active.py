# 能動の確認（U10・LD-54・LD-55）を B26 で通す L1（AC-46・INV-26）。計画の要求をそのまま送り（probe で作り直さない）、
# どの要求も同じ確かめを通り、応答の本文が記録に残らないこと。transport・resolver・時計を差し替え、実際に送らない
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import probe_testlib as pl  # noqa: E402
from probe import probe_net  # noqa: E402

SQLI_PATHS = {
    "sqli_original": "/item?id=bbx-v-original",
    "sqli_original_repeat": "/item?id=bbx-v-original",
    "sqli_true": "/item?id=bbx-v-true",
    "sqli_false": "/item?id=bbx-v-false",
}


def sqli_requests(holder):
    out = []
    for index, role in enumerate(probe_net.SQLI_ROLES, 1):
        out.append(
            {
                "plan_item_id": "i%04d" % index,
                "finding_id": holder.finding(7),
                "method": "GET",
                "url": holder.base_url() + SQLI_PATHS[role],
                "check_class": probe_net.SQLI_CLASS,
                "derive": role,
            }
        )
    return out


def by_target(bodies):
    """要求のパスとクエリで応答を返す transport の既定（本文は合成）"""

    def respond(request, count):
        return pl.response(status=200, body=bodies.get(request.target, b"default"))

    return respond


class Base(unittest.TestCase):
    def run_probe(self, fx):
        code, prepared = fx.prepare()
        self.assertEqual((code, prepared["data"]["prepared"]), (0, True), prepared["display"])
        nonce = fx.nonce_of(prepared)
        fx.write_witness(nonce)
        fx.time.advance(1)
        return fx.run(nonce)

    def results_by_item(self, fx):
        return dict((item["plan_item_id"], item) for item in fx.results()["items"])


class SqliGroup(Base):
    def test_group_verdict_is_written_to_all_four_rows(self):
        fx = pl.Fixture(requests=sqli_requests)
        try:
            fx.transport.default = by_target(
                {"/item?id=bbx-v-original": b"<p>item 1</p>", "/item?id=bbx-v-true": b"<p>item 1</p>", "/item?id=bbx-v-false": b"<p>no item</p>"}
            )
            code, env = self.run_probe(fx)
            self.assertEqual((code, fx.sent()), (0, 4))
            results = fx.rows_of("result")
            self.assertEqual(len(results), 4)
            self.assertEqual([row["derived"]["verdict"] for row in results], ["reproduced"] * 4)
            self.assertEqual([row["derived"]["role"] for row in results], list(probe_net.SQLI_ROLES))
            self.assertEqual(env["data"]["collation"]["unknown"], 0)
            items = self.results_by_item(fx)
            self.assertEqual(set(item["derived"]["verdict"] for item in items.values()), {"reproduced"})
            self.assertNotIn(b"<p>item 1</p>", fx.all_file_bytes())
        finally:
            fx.close()

    def test_unstable_baseline_is_inconclusive(self):
        fx = pl.Fixture(requests=sqli_requests)
        try:
            calls = []

            def respond(request, count):
                calls.append(request.target)
                if request.target == "/item?id=bbx-v-original":
                    return pl.response(body=("<p>token %d</p>" % len(calls)).encode("ascii"))
                return pl.response(body=b"<p>x</p>")

            fx.transport.default = respond
            code, env = self.run_probe(fx)
            results = fx.rows_of("result")
            self.assertEqual([row["derived"]["verdict"] for row in results], ["inconclusive"] * 4)
            self.assertEqual(set(row["derived"]["precondition"] for row in results), {"baseline_unstable"})
        finally:
            fx.close()

    def test_stop_mid_group_writes_pending_rows(self):
        # 2 件目の応答の待ちの最中に停止ファイル。書いていない result を inconclusive で書いてから止める（intent だけの行を残さない）
        fx = pl.Fixture(requests=sqli_requests)
        try:
            fx.transport.script = [pl.response(body=b"a"), pl.response(body=b"a", on_send=lambda request, count: fx.stop_file("global"))]
            code, env = self.run_probe(fx)
            self.assertEqual((code, fx.sent(), env["data"]["stop"]), (0, 2, "user_stop"))
            results = fx.rows_of("result")
            self.assertEqual(len(results), 2)
            self.assertEqual([row["derived"]["verdict"] for row in results], ["inconclusive"] * 2)
            self.assertEqual(env["data"]["collation"]["unknown"], 0)
            rows = fx.runlog_rows()
            stop_index = [index for index, row in enumerate(rows) if row["type"] == "stop"][0]
            self.assertTrue(all(index < stop_index for index, row in enumerate(rows) if row["type"] == "result"))
        finally:
            fx.close()


class HeaderInjection(Base):
    def test_planned_url_is_sent_unchanged_and_judged(self):
        path = "/set?lang=en%0D%0AX-BB-Probe:%20bbx1a2b3c"
        fx = pl.Fixture(requests=lambda holder: [holder.request(1, path, "DYN-A-HDRINJ")])
        try:
            fx.transport.default = pl.response(headers=[("X-BB-Probe", "bbx1a2b3c")])
            code, env = self.run_probe(fx)
            self.assertEqual((code, fx.sent()), (0, 1))
            self.assertEqual(fx.transport.calls[0].target, path)
            self.assertEqual(self.results_by_item(fx)["i0001"]["derived"]["verdict"], "reproduced")
            intent = fx.rows_of("intent")[0]
            self.assertEqual(intent["url_redacted"], "https://staging.example.com/set?lang=")
        finally:
            fx.close()

    def test_other_classes_with_newlines_are_refused(self):
        path = "/set?lang=en%0D%0AX-BB-Probe:%20bbx1a2b3c"
        fx = pl.Fixture(requests=lambda holder: [holder.request(1, path, "DYN-A-XSS-REFL")])
        try:
            code, env = self.run_probe(fx)
            self.assertEqual((code, fx.sent()), (0, 0))
            item = self.results_by_item(fx)["i0001"]
            self.assertEqual((item["skip"], item["code"]), ("destination", "OUT_OF_SCOPE"))
        finally:
            fx.close()


class Reflection(Base):
    def test_xss_marker_judged_without_keeping_the_body(self):
        path = "/search?q=bbx1a2b%3C%22%27%3E"
        fx = pl.Fixture(requests=lambda holder: [holder.request(1, path, "DYN-A-XSS-REFL")])
        try:
            fx.transport.default = pl.response(body=("<p>results for bbx1a2b<\"'> " + pl.BODY_CANARY + "</p>").encode("utf-8"))
            code, env = self.run_probe(fx)
            self.assertEqual(self.results_by_item(fx)["i0001"]["derived"]["verdict"], "reproduced")
            self.assertNotIn(pl.BODY_CANARY.encode("utf-8"), fx.all_file_bytes())
            self.assertNotIn(pl.BODY_CANARY, json.dumps(env, ensure_ascii=False))
        finally:
            fx.close()

    def test_redirect_is_judged_without_following(self):
        path = "/go?next=https%3A%2F%2Fbbx1a2b.invalid%2F"
        fx = pl.Fixture(requests=lambda holder: [holder.request(1, path, "DYN-A-REDIRECT")])
        try:
            fx.transport.default = pl.response(status=302, headers=[("Location", "https://bbx1a2b.invalid/")])
            code, env = self.run_probe(fx)
            self.assertEqual(fx.sent(), 1)
            self.assertEqual(self.results_by_item(fx)["i0001"]["derived"]["verdict"], "reproduced")
            self.assertEqual([request.host for request in fx.transport.calls], [pl.STAGING_HOST])
        finally:
            fx.close()


class VersionRequest(Base):
    def test_version_id_from_the_version_request(self):
        source = {"kind": "header", "name": "X-App-Version", "pattern": "^([0-9a-f]{7,40})$"}

        def requests(holder):
            version = holder.request(0, "/", probe_net.VERSION_CLASS, derive="version", finding=False)
            version["plan_item_id"] = "i0000"
            return [version, holder.request(1, "/a", "DYN-P-HEADERS")]

        fx = pl.Fixture(requests=requests, version_source=source)
        try:
            fx.transport.default = pl.response(headers=[("X-App-Version", "abc1234def")])
            code, env = self.run_probe(fx)
            self.assertEqual((code, fx.sent()), (0, 2))
            items = self.results_by_item(fx)
            self.assertEqual(items["i0000"]["derived"]["version_id"], "abc1234def")
            self.assertEqual(items["i0000"]["derived"]["kind"], "version")
            self.assertIsNone(items["i0001"]["derived"]["version_id"])
        finally:
            fx.close()

    def test_version_request_needs_a_version_source(self):
        def requests(holder):
            version = holder.request(0, "/", probe_net.VERSION_CLASS, derive="version", finding=False)
            version["plan_item_id"] = "i0000"
            return [version]

        fx = pl.Fixture(requests=requests)
        try:
            code, env = self.run_probe(fx)
            self.assertEqual(fx.sent(), 0)
            item = self.results_by_item(fx)["i0000"]
            self.assertEqual((item["skip"], item["code"]), ("class", "OUT_OF_SCOPE"))
        finally:
            fx.close()

    def test_version_path_is_relative_to_the_base_url(self):
        # LD-59 の (5): kind path の版の経路は base_url の経路（/app/）からの相対。B24 は /app/version.txt を要求に置く
        source = {"kind": "path", "name": "/version.txt", "pattern": "^([0-9a-f]{7,40})"}

        def requests(holder):
            version = holder.request(0, "/app/version.txt", probe_net.VERSION_CLASS, derive="version", finding=False)
            version["plan_item_id"] = "i0000"
            return [version, holder.request(1, "/app/a", "DYN-P-HEADERS")]

        fx = pl.Fixture(env="staging_app", requests=requests, version_source=source)
        try:
            fx.transport.default = pl.response(body=b"abc1234def\n")
            code, env = self.run_probe(fx)
            self.assertEqual((code, fx.sent()), (0, 2), env["display"])
            items = self.results_by_item(fx)
            self.assertEqual(items["i0000"]["derived"]["version_id"], "abc1234def")
            self.assertIsNone(items["i0001"]["derived"]["version_id"])
        finally:
            fx.close()


class CookieObserveName(Base):
    """B24 の要求の observe_name（LD-59 の (2)）が plan.json から判定まで届き、その名前の Cookie だけで決まること。
    応答は、名前の Cookie（sid）に Secure があり、関係の無い Cookie（p）に Secure が無い形"""

    def derived_for(self, observe_name):
        def requests(holder):
            item = holder.request(1, "/account", "DYN-P-COOKIE", derive="cookie_secure")
            if observe_name is not None:
                item["observe_name"] = observe_name
            return [item]

        fx = pl.Fixture(requests=requests)
        try:
            fx.transport.default = pl.response(headers=[("Set-Cookie", "sid=1; Secure; HttpOnly"), ("Set-Cookie", "p=2")])
            code, env = self.run_probe(fx)
            self.assertEqual((code, fx.sent()), (0, 1), env["display"])
            self.assertEqual(fx.plan["dynamic"]["requests"][0].get("observe_name"), observe_name)
            return self.results_by_item(fx)["i0001"]["derived"]
        finally:
            fx.close()

    def test_named_cookie_decides(self):
        self.assertEqual(self.derived_for("sid")["verdict"], "not_reproduced")

    def test_named_cookie_missing(self):
        derived = self.derived_for("session")
        self.assertEqual((derived["verdict"], derived["precondition"]), ("inconclusive", "needs_state_change"))

    def test_without_a_name_every_cookie_counts(self):
        self.assertEqual(self.derived_for(None)["verdict"], "reproduced")


class B24ValueShapes(Base):
    """B24（ledger/judge.py の active_values）が作る値の形（目印 M = bb + 16 桁の 16 進。百分率符号化済みの ?param=値）が、
    宛先の判定を通り、クラスごとの判定に掛かること（2026-11-23 の impl-t203b との合意の形）"""

    def test_shapes(self):
        marker = "bb0123456789abcdef"
        quote = probe_net.urllib.parse.quote
        cases = [
            ("DYN-A-XSS-REFL", "reflection", "/s?q=" + quote(marker + "<\"'>", safe=""), pl.response(body=("<p>" + marker + "<\"'></p>").encode("ascii"))),
            ("DYN-A-REDIRECT", "location", "/go?next=" + quote("https://%s.invalid/" % marker, safe=""), pl.response(status=302, headers=[("Location", "https://%s.invalid/" % marker)])),
            ("DYN-A-HDRINJ", "header_injection", "/l?lang=" + quote(marker + "\r\nX-BB-Probe: " + marker, safe=""), pl.response(headers=[("X-BB-Probe", marker)])),
            ("DYN-A-ERROR", "error_markers", "/i?id=" + quote(marker + "x", safe=""), pl.response(status=500, body=b"Traceback (most recent call last):")),
            ("DYN-A-PATH", "path_traversal:unix", "/d?file=" + quote("../" * 8 + "etc/passwd", safe=""), pl.response(body=b"root:x:0:0:root:/root:/bin/sh\n")),
        ]

        def requests(holder):
            return [holder.request(index, path, check_class, derive=derive) for index, (check_class, derive, path, _r) in enumerate(cases, 1)]

        for index, (check_class, _derive, _path, reply) in enumerate(cases, 1):
            with self.subTest(check_class=check_class):
                fx = pl.Fixture(requests=lambda holder, index=index: [requests(holder)[index - 1]])
                try:
                    fx.transport.default = reply
                    code, env = self.run_probe(fx)
                    self.assertEqual((code, fx.sent()), (0, 1), env["display"])
                    derived = self.results_by_item(fx)["i%04d" % index]["derived"]
                    self.assertEqual(derived["verdict"], "reproduced")
                    self.assertEqual(fx.transport.calls[0].target, cases[index - 1][2])
                    # 実行記録と probe-results.json には、送った値（目印）も応答の本文も残らない（承認した plan.json は送る URL を持つ）
                    for rel in ("runs/%s/runlog.jsonl" % pl.RUN_ID, "runs/%s/probe-results.json" % pl.RUN_ID):
                        with open(fx.loc.path(rel), "rb") as handle:
                            data = handle.read()
                        self.assertNotIn(marker.encode("ascii"), data, rel)
                        self.assertNotIn(b"root:x:0:0", data, rel)
                        self.assertNotIn(b"Traceback", data, rel)
                finally:
                    fx.close()

    def test_passive_rule_ids_and_version_derive(self):
        source = {"kind": "header", "name": "X-App-Version", "pattern": "^([0-9a-f]{7,40})$"}

        def requests(holder):
            version = holder.request(0, "/", probe_net.VERSION_CLASS, derive="version_id", finding=False)
            return [version, holder.request(1, "/", "DYN-P-HEADERS", derive="frame_protection"), holder.request(2, "/", "DYN-P-COOKIE", derive="cookie_secure")]

        fx = pl.Fixture(requests=requests, version_source=source)
        try:
            fx.transport.default = pl.response(headers=[("X-App-Version", "abc1234def"), ("X-Frame-Options", "DENY"), ("Set-Cookie", "sid=1; Secure; HttpOnly")])
            code, env = self.run_probe(fx)
            items = self.results_by_item(fx)
            self.assertEqual(items["i0000"]["derived"]["version_id"], "abc1234def")
            self.assertEqual((items["i0001"]["derived"]["verdict"], items["i0002"]["derived"]["verdict"]), ("not_reproduced", "not_reproduced"))
            self.assertTrue(items["i0001"]["derived"]["origin_evidence"])
        finally:
            fx.close()


class SameChecksForActive(Base):
    def test_active_requests_pass_the_same_gates(self):
        # 能動の要求も、承認・witness・停止ファイル・宛先の確かめを同じに通る（witness が無ければ送信 0）
        path = "/search?q=bbx1a2b%3C%22%27%3E"
        fx = pl.Fixture(requests=lambda holder: [holder.request(1, path, "DYN-A-XSS-REFL")])
        try:
            code, prepared = fx.prepare()
            nonce = fx.nonce_of(prepared)
            fx.time.advance(1)
            code, env = fx.run(nonce)
            self.assertEqual((code, fx.sent(), env["stop"]["code"]), (0, 0, "HOOK_NOT_CONFIRMED"))
        finally:
            fx.close()

    def test_active_request_to_out_of_scope_address_is_not_sent(self):
        path = "/search?q=bbx1a2b%3C%22%27%3E"
        fx = pl.Fixture(requests=lambda holder: [holder.request(1, path, "DYN-A-XSS-REFL")])
        try:
            fx.resolver.table[pl.STAGING_HOST] = ["8.8.8.8"]
            code, env = self.run_probe(fx)
            self.assertEqual(fx.sent(), 0)
            self.assertEqual(self.results_by_item(fx)["i0001"]["code"], "OUT_OF_SCOPE")
        finally:
            fx.close()


if __name__ == "__main__":
    unittest.main()
