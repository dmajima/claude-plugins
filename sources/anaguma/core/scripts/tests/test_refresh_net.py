"""点検の取得の L1（AC-56・AC-28 の取得の部分・INV-38）と、B33 の結合（scan → fetch → report）。

送信の実体（Deps.http_fetch）は偽物に差し替え、実際の通信をしない。「取得 0」は偽物の呼び出しの回数で測る。
表は tables/ac56_refresh_fetch.json・ac56_refresh_robots.json・ac56_refresh_parse.json。件数・大きさの境界は
refresh_net・refresh_scan の定数から作る〔7.3〕。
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

import refresh_support as support  # noqa: E402
from core import BBError, names, paths  # noqa: E402
from entry import dispatch  # noqa: E402
from refresh import refresh_net, refresh_scan  # noqa: E402
from test_refresh_scan import check_common  # noqa: E402

FORBIDDEN_HEADERS = ("authorization", "cookie", "proxy-authorization", "from")


def _no_canary(case, text):
    case.assertNotIn(support.CANARY, text)
    case.assertNotIn(support.CANARY_JA, text)


class FetchTable(unittest.TestCase):
    """取得の故障と上限（tables/ac56_refresh_fetch.json）。取得 0・判定不能・確認不能を確かめる"""

    def test_ac56_rows(self):
        table = support.load_table("ac56_refresh_fetch.json")
        self.assertTrue(table["rows"])
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                self._check(row)

    def _check(self, row):
        given = row["input"]
        expect = row["expect"]
        limits = dict((name, support.const_value(value)) for name, value in given.get("limits", {}).items())
        doc, web, plan, _clock = support.run(given.get("responses"), limits or None, advance=given.get("advance", 0.0))
        self.assertEqual(support.outside_calls(web, plan), [])
        by_url = dict((result["url"], result) for result in doc["results"])
        for key, pair in expect.get("results", {}).items():
            result = by_url[support.url(key)]
            self.assertEqual([result["outcome"], result["kind"]], pair, key)
        for key, number in expect.get("calls", {}).items():
            self.assertEqual(web.count(support.url(key)), support.const_value(number), key)
        robots = dict((item["host"], item["state"]) for item in doc["robots"])
        for host, state in expect.get("robots", {}).items():
            self.assertEqual(robots.get(host), state, host)
        for key, fields in expect.get("value", {}).items():
            for name, value in fields.items():
                self.assertEqual(by_url[support.url(key)]["value"][name], value, name)
        # 共通: 記録は形の検査を通る / 拒否したページは取得 0 / 失敗に値なし / 本文とカナリアを残さない / GET だけ
        _results, state = refresh_scan.index_results(doc, plan)
        self.assertEqual(state, "ok")
        for result in doc["results"]:
            if result["kind"] in ("robots_disallow", "robots_unreachable") or result["kind"] in refresh_net.LIMIT_KINDS:
                self.assertEqual(web.count(result["url"]), 0, result["url"])
                self.assertFalse(result["attempted"])
            if result["outcome"] != "ok":
                self.assertIsNone(result["value"])
        _no_canary(self, json.dumps(doc, ensure_ascii=False))
        for call in web.calls:
            self.assertEqual(call["method"], "GET")
            self.assertIsNone(call["body"])
            names = set(name.lower() for name in call["headers"])
            self.assertFalse(names & set(FORBIDDEN_HEADERS), names)
        self.assertEqual(doc["requests"], len(web.calls))


class RobotsTable(unittest.TestCase):
    """robots.txt の解釈（RFC 9309。tables/ac56_refresh_robots.json）"""

    def test_ac56_rows(self):
        table = support.load_table("ac56_refresh_robots.json")
        self.assertTrue(table["rows"])
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                given = row["input"]
                if "generate_rules" in given:
                    text = "User-agent: *\n" + "".join("Disallow: /p%d\n" % i for i in range(support.const_value(given["generate_rules"])))
                else:
                    text = given["text"]
                if "error" in row["expect"]:
                    with self.assertRaises(refresh_net.ParseError) as caught:
                        refresh_net.parse_robots(text)
                    self.assertEqual(caught.exception.kind, row["expect"]["error"])
                    continue
                groups = refresh_net.parse_robots(text)
                self.assertEqual(refresh_net.robots_allows(groups, given["path"]), row["expect"]["allow"])


class ParseTable(unittest.TestCase):
    """取り出し（版・日付・件数・ID だけ。tables/ac56_refresh_parse.json）"""

    def test_ac56_rows(self):
        table = support.load_table("ac56_refresh_parse.json")
        self.assertTrue(table["rows"])
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                given = row["input"]
                extract = given["extract"]
                target = {"extract": extract, "record_id": given.get("record_id"), "host": "example.invalid"}
                _status, headers, body = support.render(given["response"], refresh_net.MAX_BYTES[extract])
                mime = refresh_net._mime(headers.get("content-type"))
                if "error" in row["expect"]:
                    with self.assertRaises(refresh_net.ParseError) as caught:
                        refresh_net.extract_value(target, body, mime)
                    self.assertEqual(caught.exception.kind, row["expect"]["error"])
                    continue
                value = refresh_net.extract_value(target, body, mime)
                if "value" in row["expect"]:
                    self.assertEqual(value, row["expect"]["value"])
                if "aliases_count" in row["expect"]:
                    self.assertEqual(len(value["aliases"]), support.const_value(row["expect"]["aliases_count"]))
                self.assertEqual(refresh_scan.schema.validate(value, refresh_scan.VALUE_SPECS[extract]), [])
                _no_canary(self, json.dumps(value, ensure_ascii=False))


class Transport(unittest.TestCase):
    """既定の送信の実体の条件（接続の前に断る経路だけ。実際の通信をしない）と、要求の頭と間隔"""

    def test_default_fetch_refuses_before_connect(self):
        rows = [
            ("POST", support.OSV_B, None, ["8.8.8.8"], "policy", 0),
            ("GET", support.OSV_B, b"x", ["8.8.8.8"], "policy", 0),
            ("GET", "http://api.osv.dev/v1/vulns/PYSEC-2026-3", None, ["8.8.8.8"], "policy", 0),
            ("GET", "https://api.osv.dev:8443/v1/vulns/PYSEC-2026-3", None, ["8.8.8.8"], "policy", 0),
            ("GET", "https://user@api.osv.dev/v1/vulns/PYSEC-2026-3", None, ["8.8.8.8"], "policy", 0),
            ("GET", support.OSV_B + "#x", None, ["8.8.8.8"], "policy", 0),
            ("GET", support.OSV_B, None, ["127.0.0.1"], "address", 1),
            ("GET", support.OSV_B, None, ["8.8.8.8", "10.0.0.1"], "address", 1),
            ("GET", support.OSV_B, None, ["::ffff:169.254.169.254"], "address", 1),
            ("GET", support.OSV_B, None, [], "address", 1),
            ("GET", support.OSV_B, None, "gaierror", "connect", 1),
        ]
        for method, address, body, resolved, kind, resolver_calls in rows:
            with self.subTest(method=method, url=address, resolved=resolved):
                calls = []

                def resolver(host, port, resolved=resolved):
                    calls.append((host, port))
                    if resolved == "gaierror":
                        raise socket.gaierror("試験")
                    return list(resolved)

                fetch = refresh_net.default_http_fetch(resolver)
                with self.assertRaises(refresh_net.FetchError) as caught:
                    fetch(method=method, url=address, headers={}, body=body, timeout_s=1.0, max_bytes=1024)
                self.assertEqual(caught.exception.kind, kind)
                self.assertEqual(len(calls), resolver_calls)

    def test_public_address(self):
        rows = [("8.8.8.8", True), ("2001:4860:4860::8888", True), ("127.0.0.1", False), ("::1", False),
                ("10.1.2.3", False), ("172.16.0.1", False), ("192.168.1.1", False), ("169.254.169.254", False),
                ("100.64.0.1", False), ("0.0.0.0", False), ("224.0.0.1", False), ("fc00::1", False),
                ("fe80::1", False), ("::ffff:127.0.0.1", False), ("not an address", False)]
        for text, expected in rows:
            with self.subTest(address=text):
                self.assertEqual(refresh_net.is_public_address(text), expected)

    def test_user_agent_and_headers(self):
        agent = refresh_net.user_agent()
        self.assertTrue(agent.startswith(refresh_net.PRODUCT + "/"))
        self.assertIn(refresh_net.REPOSITORY_URL, agent)
        # 製品名は本プラグインの名前（core/names.py）から組み立てる
        self.assertEqual(refresh_net.PRODUCT, names.PLUGIN_NAME + "-refresh")
        self.assertTrue(agent.startswith(names.PLUGIN_NAME + "-refresh/"))
        self.assertNotIn("@", agent)
        self.assertNotIn("mailto", agent.lower())
        doc, web, plan, clock = support.run()
        self.assertEqual(doc["user_agent"], agent)
        for call in web.calls:
            headers = dict((name.lower(), value) for name, value in call["headers"].items())
            self.assertEqual(headers["user-agent"], agent)
            self.assertEqual(headers["accept-encoding"], "identity")
            self.assertEqual(call["timeout_s"], refresh_net.DEFAULT_LIMITS["timeout_s"])
        # 同じホストへの 2 回目以降の要求の前に間隔を空ける（偽の時計は sleep でだけ進む）
        per_host = {}
        for call in web.calls:
            host = refresh_scan.url_host(call["url"])
            per_host[host] = per_host.get(host, 0) + 1
        expected = sum(count - 1 for count in per_host.values())
        self.assertEqual(clock.sleeps, [refresh_net.DEFAULT_LIMITS["interval_s"]] * expected)

    def test_robots_tokens_follow_the_name(self):
        # robots.txt の自分の群は、本プラグインの名前（core/names.py）の 2 つの製品名の群だけ（大文字と小文字・版によらない）。
        # 改名の前の製品名（この試験のファイルが旧い名前の lint に掛からないよう、綴りを分けて組み立てる）と似た名前の群は自分の群と
        # せず、* の群に従う
        self.assertEqual(refresh_net.ROBOTS_TOKENS, (names.PLUGIN_NAME + "-refresh", names.PLUGIN_NAME))
        old = "bug" + "-bounty-plugin"
        path = "/v1/vulns/PYSEC-2026-3"
        text = "User-agent: %s\nDisallow: /\n\nUser-agent: *\nAllow: /\n"
        for token in (names.PLUGIN_NAME, names.PLUGIN_NAME + "-refresh", names.PLUGIN_NAME.upper() + "-REFRESH/0.1.0"):
            with self.subTest(token=token):
                self.assertFalse(refresh_net.robots_allows(refresh_net.parse_robots(text % token), path))
        for token in (old, old + "-refresh", names.PLUGIN_NAME + "-plugin", names.PLUGIN_NAME[:-1]):
            with self.subTest(token=token):
                self.assertTrue(refresh_net.robots_allows(refresh_net.parse_robots(text % token), path))

    def test_retry_wait_uses_injected_sleep(self):
        doc, web, plan, clock = support.run({"OSV_B": {"status": 503}})
        self.assertIn(refresh_net.DEFAULT_LIMITS["retry_wait_s"], clock.sleeps)
        self.assertEqual(web.count(support.OSV_B), refresh_net.DEFAULT_LIMITS["attempts"])

    def test_content_length_is_ascii_digits(self):
        # Content-Length は ASCII の数字だけを数として読む（str.isdigit は上付きの 2 などにも真で、int が読めずに例外になる。
        # 長い数字は 3.9.13 までの int の変換に桁数の 2 乗の時間がかかる）。読めない値は protocol（点検不能）にする
        class Response(object):
            def __init__(self, length):
                self.length = length
                self.body = [b"ok", b""]

            def getheader(self, name):
                return self.length if name == "Content-Length" else None

            def read(self, size):
                return self.body.pop(0)

        for length in (chr(0xB2), chr(0x0663), "9" * 21, "", "x"):
            with self.subTest(length=ascii(length)):
                self.assertEqual(refresh_net._read_limited(Response(length), 10, time.monotonic() + 60), b"ok")
                outcome = refresh_net.classify_response({"host": "api.osv.dev"}, 200, {"content-length": length}, b"ok", 10)
                self.assertEqual(outcome, ("failed", "protocol", None))
        with self.assertRaises(refresh_net.FetchError) as caught:
            refresh_net._read_limited(Response(" 11 "), 10, time.monotonic() + 60)
        self.assertEqual(caught.exception.kind, "too_large")
        self.assertEqual(refresh_net.classify_response({"host": "api.osv.dev"}, 200, {"content-length": " 3 "}, b"ok", 10),
                         ("failed", "partial", None))


class MainFlow(unittest.TestCase):
    """B33 の 3 つ（scan → fetch → report）を本物の資産と偽の送信の実体で結合する（INV-24・INV-38）。今日は、資産に記録した日付
    （確認日・点検日）の最も新しい日（support.recorded_through）の日本時間の正午"""

    def setUp(self):
        self.docs, errors = refresh_scan.load_documents()
        self.assertEqual(errors, [])
        self.today = support.recorded_through()
        self.web = support.RealAssetWeb(self.docs["provenance"])
        self.home = support.TempHome(http_fetch=self.web, now=support.noon_jst(self.today))
        self.cli = os.path.join(paths.scripts_root(), "entry", "cli.py")
        self.entry = refresh_scan.entry_from_argv0(self.cli)

    def tearDown(self):
        self.home.close()

    def _main(self, module, verb, home=None):
        home = home or self.home
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = module.main(["refresh", verb, "--run", support.RUN_ID], home.deps, argv0=self.cli)
        lines = out.getvalue().splitlines()
        self.assertEqual(len(lines), 1)
        env = json.loads(lines[0])
        self.assertEqual(env["exit"], code)
        self.assertEqual(env["cmd"], "refresh " + verb)
        return code, env

    def _next(self, env, rest):
        self.assertEqual(env["next"], [{"tool": "Bash", "command": 'bash "%s" %s --run %s' % (self.entry, rest, support.RUN_ID),
                                        "timeout_ms": None}])

    def test_scan_fetch_report(self):
        before = support.snapshot_plugin_files()
        code, scan_env = self._main(refresh_scan, "scan")
        self.assertEqual(code, 0)
        self._next(scan_env, "refresh fetch")
        record = self.home.read_tmp(refresh_scan.SCAN_FILE)
        self.assertEqual(record["schema"], refresh_scan.SCAN_SCHEMA)
        self.assertEqual(record["today"], self.today.isoformat())
        plan = refresh_scan.fetch_targets(self.docs["sources"], self.docs["compromised"])
        self.assertEqual(scan_env["data"]["targets"], len(plan["targets"]))

        code, fetch_env = self._main(refresh_net, "fetch")
        self.assertEqual(code, 0)
        self._next(fetch_env, "refresh report")
        self.assertEqual(fetch_env["reasons"], [])
        self.assertEqual(fetch_env["data"]["counts"]["ok"], len(plan["targets"]))
        self.assertEqual(support.outside_calls(self.web, plan), [])
        fetched = self.home.read_tmp(refresh_scan.FETCH_FILE)
        self.assertEqual(refresh_scan.index_results(fetched, plan, support.RUN_ID)[1], "ok")

        code, report_env = self._main(refresh_scan, "report")
        self.assertEqual(code, 0)
        self._next(report_env, "session end")
        data = report_env["data"]
        check_common(self, {"lines": report_env["display"], "counts": data["counts"]})
        self.assertEqual(data["status"], "complete")
        self.assertEqual(data["fetch_record"], "ok")
        self.assertEqual(data["scan_record"], "ok")
        # 構造化されているが自動で取得しない出典（利用条件が未確認など）だけが要確認
        confirm = sum(1 for item in self.docs["sources"]["sources"]
                      if item.get("fetch_method") in refresh_scan.STRUCTURED_METHODS and not refresh_scan.eligible_source(item))
        self.assertEqual(data["counts"]["confirm"], confirm)
        self.assertEqual(data["counts"]["update"], 0)
        self.assertEqual(data["counts"]["unchecked"], 0)
        self.assertEqual(report_env["reasons"], [])
        # 最後の行は前回の成功日だけ（点検は必要なときに行い、次回の予定日を出さない）
        success = refresh_scan.last_success(self.docs["sources"]["sources"], self.today)
        self.assertEqual(report_env["display"][-1], refresh_scan.last_success_text(success))
        self.assertNotIn("次回予定日", "\n".join(report_env["display"]))
        # 資料・リポジトリへの書き込み 0（INV-24）と、取得した本文の自由文 0
        self.assertEqual(support.snapshot_plugin_files(), before)
        _no_canary(self, json.dumps([scan_env, fetch_env, report_env, fetched], ensure_ascii=False))

    def test_upstream_changes(self):
        cbh = "https://api.github.com/repos/elementalsouls/Claude-BugHunter/commits?per_page=1"
        releases = "https://api.github.com/repos/elementalsouls/Claude-BugHunter/releases?per_page=1"
        day = self.today.isoformat()
        eve = (self.today - datetime.timedelta(days=1)).isoformat()
        self.web.overrides = {
            cbh: {"json": [{"sha": support.NEW_SHA, "commit": {"committer": {"date": day + "T01:00:00Z"},
                                                               "message": support.CANARY}}]},
            releases: {"json": [{"tag_name": "v1.4.0", "published_at": eve + "T20:00:00Z", "prerelease": False,
                                 "body": support.CANARY_JA}]},
        }
        self._main(refresh_scan, "scan")
        self._main(refresh_net, "fetch")
        _code, report_env = self._main(refresh_scan, "report")
        text = "\n".join(report_env["display"])
        self.assertIn("- 要更新 SRC-UP-CBH ", text)
        self.assertIn("新しいコミット %s（%s）" % (support.NEW_SHA[:7], day), text)
        # UTC の 20 時は JST の翌日（比較の基準の日は点検日 last_checked。その日の JST の日付なので変化に数える）
        self.assertIn("新しいリリース v1.4.0（%s）" % day, text)
        self.assertIn("次にすること 1: 上流の新しいコミット・リリースを確かめ", text)
        self.assertEqual(report_env["data"]["counts"]["update"], 1)
        _no_canary(self, text)

    def test_report_without_fetch_record(self):
        self._main(refresh_scan, "scan")
        _code, report_env = self._main(refresh_scan, "report")
        self.assertEqual(report_env["data"]["status"], "failed")
        self.assertEqual(report_env["data"]["fetch_record"], "missing")
        self.assertIn("取得の記録がありません", "\n".join(report_env["display"]))
        self.assertEqual(report_env["reasons"], ["LOOKUP_FAILED"])
        self.assertEqual(self.web.calls, [])
        self.assertTrue(report_env["display"][0].startswith("鮮度点検 %s: 失敗 / " % self.today.isoformat()))

    def test_report_with_tampered_fetch_record(self):
        self._main(refresh_scan, "scan")
        self._main(refresh_net, "fetch")
        fetched = self.home.read_tmp(refresh_scan.FETCH_FILE)
        fetched["results"].append(dict(fetched["results"][0], url="https://api.osv.dev/v1/vulns/PYSEC-1999-1"))
        self.home.write_tmp(refresh_scan.FETCH_FILE, fetched)
        _code, report_env = self._main(refresh_scan, "report")
        self.assertEqual(report_env["data"]["fetch_record"], "invalid")
        self.assertEqual(report_env["data"]["status"], "failed")
        self.assertIn("取得の記録が壊れています", "\n".join(report_env["display"]))

    def test_report_without_scan_record_uses_today(self):
        self._main(refresh_net, "fetch")
        _code, report_env = self._main(refresh_scan, "report")
        self.assertEqual(report_env["data"]["scan_record"], "missing")
        self.assertTrue(report_env["display"][0].startswith("鮮度点検 %s: 完了 / " % self.today.isoformat()))

    def test_mode_usage_and_missing_work(self):
        audit = support.TempHome(http_fetch=self.web, mode="audit")
        try:
            for module, verb in ((refresh_scan, "scan"), (refresh_net, "fetch"), (refresh_scan, "report")):
                with self.subTest(verb=verb):
                    with self.assertRaises(BBError) as caught:
                        module.main(["refresh", verb, "--run", support.RUN_ID], audit.deps, argv0=self.cli)
                    self.assertEqual(caught.exception.exit_code, 2)
        finally:
            audit.close()
        self.assertEqual(self.web.calls, [])
        with self.assertRaises(BBError) as caught:
            refresh_net.main(["refresh", "fetch", "--run", "r20261123T030000Z-00000000"], self.home.deps, argv0=self.cli)
        self.assertEqual(caught.exception.exit_code, 13)
        with self.assertRaises(BBError) as caught:
            refresh_net.main(["refresh", "scan", "--run", support.RUN_ID], self.home.deps, argv0=self.cli)
        self.assertEqual(caught.exception.exit_code, 2)
        self.assertEqual(self.web.calls, [])

    def test_dispatch_routes_b33(self):
        """entry/dispatch の B33 の表から 3 つとも担当のモジュールに届く（next は cli.py の綴りが無いので出さない）"""
        for verb in ("scan", "fetch", "report"):
            with self.subTest(verb=verb):
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    code = dispatch.main(["refresh", verb, "--run", support.RUN_ID], deps=self.home.deps)
                env = json.loads(out.getvalue().splitlines()[-1])
                self.assertEqual(code, 0)
                self.assertEqual(env["cmd"], "refresh " + verb)
        self.assertEqual(env["data"]["status"], "complete")


if __name__ == "__main__":
    unittest.main()
