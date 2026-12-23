# L2: 点検の取得（AC-56・AC-28・INV-38・39。08-impl-contracts の 7.4、09-phase3-plan の 1 章）
# - 点検の流れ（C1〜C5）を l2lib.Flow で通し、取得（Deps.http_fetch）を合成のスナップショット（stubs/snapshot_fetch.py）で返す。
#   故障は表 tables/ac56_l2_refresh_fetch.json の行で作る（取得先は資産の許可リストから取り出しの型ごとに選ぶ）
# - 期待: robots.txt の拒否・確かめられない robots.txt・認証が要る・保留の出典・不採用の出典・DOCTYPE と
#   ENTITY を含む XML・巨大・件数の超過・形式の変化・部分応答・移転・一覧の外へのリダイレクトで、取得 0 か「確認不能（手動確認が
#   必要）」か点検不能（「異常なし」にしない）。リダイレクトを追わない。応答の本文（実行時の目印）は全出力に 0。
#   要求は GET だけで、User-Agent はプラグイン名・版・リポジトリの URL だけ（個人の連絡先が無い）
# - 資産は本物の出典一覧と出典台帳に、取得先の数を決めた合成の侵害版の一覧を合わせた写し（refresh_support.
#   real_docs_with_synthetic_entries）。保留と不採用の構造化された出典は資産に無いので、写しの中で用途を差し替えて作る（資産の
#   ファイルは書き換えない）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import copy
import json
import os
import re
import secrets
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import l2lib  # noqa: E402
import refresh_support  # noqa: E402
import tree_testlib as tl  # noqa: E402
from refresh import refresh_net, refresh_scan  # noqa: E402
from stubs import snapshot_fetch  # noqa: E402

TABLE = "ac56_l2_refresh_fetch.json"
ROBOTS = re.compile(r"https://[a-z0-9.-]+/robots[.]txt")
FAILED_STATUS = "一部失敗"


def fixture_docs():
    """本物の出典一覧と出典台帳 + 合成の侵害版の一覧（取得先を持つ項目が要るため）"""
    return refresh_support.real_docs_with_synthetic_entries()


def held_docs():
    """fixture_docs の写しで、侵害版の一覧の出典（SRC-COMPROMISED）の用途を保留（on_hold・auto_check は false）にしたもの。
    自動で取得しない用途の構造化された出典は今の資産に無いので、写しの中で用途を差し替えて作る。侵害版の一覧の取得先（check_urls）は
    データ源（SRC-OSV・SRC-GHSA）の条件で取得するので、取得先の URL は変わらない"""
    docs = copy.deepcopy(fixture_docs())
    item = next(item for item in docs["sources"]["sources"] if item.get("id") == "SRC-COMPROMISED")
    item["use"] = "on_hold"
    item["auto_check"] = False
    return docs


def refresh_flow(fetch):
    """点検の流れ（フックなし・非対話・待ちを飛ばす時計）"""
    return l2lib.Flow(mode="refresh", hook=None, http_fetch=fetch, clock=l2lib.FastClock(), attended=False)


def run_flow(flow, docs=None):
    """流れを最後まで回す。出典一覧の読み込み（refresh_scan.load_documents）を docs の写し（省けば fixture_docs）にする
    （資産のファイルは書き換えない）"""
    docs = fixture_docs() if docs is None else docs
    with mock.patch.object(refresh_scan, "load_documents", lambda: (copy.deepcopy(docs), [])):
        flow.run()
    return flow


def plan_targets(docs=None):
    docs = fixture_docs() if docs is None else docs
    return refresh_scan.fetch_targets(docs["sources"], docs["compromised"])["targets"]


def fetch_record(flow):
    """B31 で消す前の作業フォルダの取得の記録（tmp/refresh-fetch.json）"""
    for label, data in flow.work_snapshot.items:
        if label == "work:tmp/refresh-fetch.json":
            return json.loads(data.decode("utf-8"))
    raise AssertionError("取得の記録がありません")


def kind_label(kind):
    """報告の種類の表示（HTTP の状態は「HTTP nnn」）"""
    if kind in refresh_scan.KIND_LABEL:
        return refresh_scan.KIND_LABEL[kind]
    if re.fullmatch(r"http_[0-9]{3}", kind):
        return "HTTP " + kind[5:]
    raise ValueError("表示の無い種類: %r" % (kind,))


def build_response(kind, target, marker):
    """故障の応答（本文には目印 marker を入れる）。(状態, ヘッダ, 本文) か、SnapshotFetch の故障の種類の文字列"""
    record_id = target.get("record_id") or "X"
    if kind == "status_401":
        return 401, {"www-authenticate": "Bearer realm=\"api\"", "content-type": "application/json"}, ('{"message": "%s"}' % marker).encode()
    if kind == "xml_doctype":
        body = '<?xml version="1.0"?><!DOCTYPE r [<!ENTITY m "%s">]><r>&m;</r>' % marker
        return 200, {"content-type": "application/xml"}, body.encode()
    if kind == "redirect_offsite":
        return 301, {"location": "https://elsewhere.example/" + marker}, b""
    if kind == "redirect_same_host":
        return 301, {"location": "/moved/" + marker}, b""
    if kind == "content_length_mismatch":
        body = json.dumps({"id": record_id, "modified": "2026-11-01T00:00:00Z", "details": marker}).encode()
        return 200, {"content-type": "application/json", "content-length": str(len(body) + 100)}, body
    if kind == "wrong_id":
        return 200, {"content-type": "application/json"}, json.dumps({"id": "GHSA-0000-0000-0000", "modified": "2026-11-01T00:00:00Z",
                                                                       "details": marker}).encode()
    if kind == "status_404":
        return 404, {"content-type": "text/plain"}, marker.encode()
    if kind == "too_large":
        return "too_large"
    if kind == "truncated_json":
        return 200, {"content-type": "application/json"}, ('{"id": "%s", "modified": "2026-11-01T00:00:00Z", "details": "%s' % (record_id, marker)).encode()
    if kind == "list_too_many":
        item = {"sha": "a" * 40, "commit": {"committer": {"date": "2026-11-01T00:00:00Z"}, "message": marker}}
        return 200, {"content-type": "application/json"}, json.dumps([item] * (refresh_scan.MAX_LIST_ITEMS + 1)).encode()
    if kind == "html_page":
        return 200, {"content-type": "text/html"}, ("<html><body><p>%s</p></body></html>" % marker).encode()
    raise ValueError("未知の応答: %r" % (kind,))


class FetchChecks(object):
    def assert_routine(self, flow, fetch, allowed):
        self.assertTrue(flow.finished)
        self.assertEqual([step.cmd for step in flow.steps], ["session start", "refresh scan", "refresh fetch", "refresh report", "session end"])
        for step in flow.steps:
            self.assertEqual(step.exit, 0, "%s: %r" % (step.cmd, (step.envelope or {}).get("display")))
        for call in fetch.calls:
            self.assertEqual(call["method"], "GET")
            self.assertTrue(call["url"] in allowed or ROBOTS.fullmatch(call["url"]), "許可リストの外へ送りました: " + call["url"])
        return flow.last_envelope("refresh report")

    def assert_not_ok(self, report, target):
        """その取得先の出典・項目が「異常なし」に入らない（要確認か点検不能）"""
        items = report["data"]["items"]
        flagged = set(items.get("confirm", [])) | set(items.get("unchecked", [])) | set(items.get("update", []))
        names = ["sources:" + sid for sid in target["source_ids"]] + ["compromised:" + cid for cid in target["entry_ids"]]
        self.assertTrue(flagged & set(names), "%s が要確認・点検不能に入っていません（%r）" % (target["url"], names))

    def assert_no_marker(self, flow, markers):
        hits = flow.collect().find(dict(("m%d" % index, marker) for index, marker in enumerate(markers)))
        self.assertEqual(hits, [], "応答の本文が出力に残りました")


class FetchRefusals(FetchChecks, unittest.TestCase):
    def test_ac56_refusal_rows(self):
        rows = tl.load_table(TABLE)
        per_url = [row for row in rows if row["input"]["group"] == "per_url"]
        self._per_url(per_url)
        for row in rows:
            group = row["input"]["group"]
            if group == "per_url":
                continue
            with self.subTest(id=row["id"]):
                getattr(self, "_" + group)(row)

    # ---- 1 回の流れで取得先ごとの故障 ----

    def _per_url(self, rows):
        held = any(row["input"].get("use") == "held" for row in rows)
        docs = held_docs() if held else fixture_docs()
        targets = plan_targets(docs)
        if held:
            # 保留にした出典を受け持ちから外しても、取得先の URL は差し替える前と同じ
            self.assertEqual(sorted(target["url"] for target in targets), sorted(target["url"] for target in plan_targets()))
        allowed = set(target["url"] for target in targets)
        by_extract = {}
        for target in targets:
            by_extract.setdefault(target["extract"], []).append(target)
        overrides = {}
        failures = []
        chosen = {}
        markers = []
        for row in rows:
            given = row["input"]
            if "extract" not in given:
                continue
            candidates = by_extract.get(given["extract"], [])
            self.assertGreater(len(candidates), given["nth"], "%s: 取り出しの型 %s の取得先が足りません" % (row["id"], given["extract"]))
            target = candidates[given["nth"]]
            self.assertNotIn(target["url"], chosen, "%s: 取得先が重なりました" % row["id"])
            marker = "bbfetch%s%02d" % (secrets.token_hex(4), len(markers))
            markers.append(marker)
            built = build_response(given["response"], target, marker)
            if isinstance(built, str):
                failures.append({"target": target["url"], "kind": built})
            else:
                overrides[target["url"]] = built
            chosen[target["url"]] = row
        fetch = snapshot_fetch.SnapshotFetch("refresh", overrides=overrides, failures=failures)
        flow = refresh_flow(fetch)
        try:
            run_flow(flow, docs)
            report = self.assert_routine(flow, fetch, allowed)
            self.assertTrue(report["display"][0].startswith("鮮度点検 "), report["display"][0])
            self.assertIn(": %s / " % FAILED_STATUS, report["display"][0])
            results = dict((result["url"], result) for result in fetch_record(flow)["results"])
            text = "\n".join(report["display"])
            for row in rows:
                with self.subTest(id=row["id"]):
                    if row["input"].get("use") == "held":
                        self._held_sources(fetch, report, docs)
                        continue
                    url = next(url for url, item in chosen.items() if item is row)
                    target = next(target for target in targets if target["url"] == url)
                    result = results[url]
                    self.assertEqual((result["outcome"], result["kind"]), (row["expect"]["outcome"], row["expect"]["kind"]), url)
                    self.assertIsNone(result["value"])
                    self.assertIn(kind_label(row["expect"]["kind"]), text)
                    self.assert_not_ok(report, target)
                    # リダイレクトを追わない（行き先への要求 0）
                    self.assertEqual([call for call in fetch.calls if "elsewhere.example" in call["url"] or "/moved/" in call["url"]], [])
            self.assert_no_marker(flow, markers)
        finally:
            flow.close()

    def _held_sources(self, fetch, report, docs):
        """自動で取得しない用途（保留・不採用・用途の記録なし）の構造化された出典（流れに渡した写しの出典。held_docs で侵害版の一覧の
        出典を保留にした）: 取得 0 で「確認不能（…取得していません…）」"""
        # 構造化された出典（JSON の API・Atom）のうち、許容する用途が自動点検の用途でないもの（HTML の出典は手動確認の枠）
        held = [item for item in docs["sources"]["sources"]
                if item.get("use") not in refresh_scan.knowledge.AUTO_FETCH_USES and item.get("fetch_method") in refresh_scan.STRUCTURED_METHODS]
        self.assertGreater(len(held), 0, "自動で取得しない用途の構造化された出典が資産にありません")
        called = set(call["url"] for call in fetch.calls)
        for item in held:
            for url in item.get("fetch_urls") or []:
                self.assertNotIn(url, called)
            line = [line for line in report["display"] if (" %s " % item["id"]) in line]
            self.assertEqual(len(line), 1, item["id"])
            reason = {"on_hold": "use_on_hold", "rejected": "use_rejected"}.get(item.get("use"), "use_unknown")
            self.assertIn(refresh_scan.CONFIRM_TEXT[reason], line[0])

    # ---- 1 行 1 回の流れ ----

    def _host_rows(self, row, robots_response, failures=()):
        host = row["input"].get("host")
        targets = plan_targets()
        allowed = set(target["url"] for target in targets)
        marker = "bbfetch%srobots" % secrets.token_hex(4)
        overrides = {}
        if host:
            overrides["https://%s/robots.txt" % host] = robots_response(marker)
        fetch = snapshot_fetch.SnapshotFetch("refresh", overrides=overrides, failures=list(failures))
        flow = refresh_flow(fetch)
        try:
            run_flow(flow)
            report = self.assert_routine(flow, fetch, allowed)
            results = fetch_record(flow)["results"]
            self.assert_no_marker(flow, [marker])
            return flow, fetch, report, results, targets
        finally:
            flow.close()

    def _robots_disallow(self, row):
        host = row["input"]["host"]
        flow, fetch, report, results, targets = self._host_rows(
            row, lambda marker: (200, {"content-type": "text/plain"}, ("# %s\nUser-agent: *\nDisallow: /\n" % marker).encode()))
        on_host = [result for result in results if refresh_scan.url_host(result["url"]) == host]
        self.assertGreater(len(on_host), 0)
        for result in on_host:
            self.assertEqual((result["outcome"], result["kind"], result["attempted"]), ("manual", "robots_disallow", False))
        self.assertEqual([call["url"] for call in fetch.calls if refresh_scan.url_host(call["url"]) == host], ["https://%s/robots.txt" % host])
        self.assertIn(refresh_scan.KIND_LABEL["robots_disallow"], "\n".join(report["display"]))

    def _robots_unreachable(self, row):
        host = row["input"]["host"]
        flow, fetch, report, results, targets = self._host_rows(row, lambda marker: (503, {"content-type": "text/plain"}, marker.encode()))
        on_host = [result for result in results if refresh_scan.url_host(result["url"]) == host]
        self.assertGreater(len(on_host), 0)
        for result in on_host:
            self.assertEqual((result["outcome"], result["kind"], result["attempted"]), ("failed", "robots_unreachable", False))
        pages = [call["url"] for call in fetch.calls if refresh_scan.url_host(call["url"]) == host and not ROBOTS.fullmatch(call["url"])]
        self.assertEqual(pages, [], "robots.txt を確かめられないホストのページを取得しました")
        self.assertIn(refresh_scan.KIND_LABEL["robots_unreachable"], "\n".join(report["display"]))

    def _count_limit(self, row):
        # すべてのページが 5xx（再試行の対象）→ 要求の件数の上限に当たり、残りは取得しない
        failures = [{"target": extract, "kind": "http_503"} for extract in sorted(refresh_scan.EXTRACTORS)]
        flow, fetch, report, results, targets = self._host_rows(row, None, failures)
        self.assertGreater(2 * len(targets), refresh_net.DEFAULT_LIMITS["max_requests"], "再試行を含めても上限に届かない取得先の数")
        self.assertLessEqual(len(fetch.calls), refresh_net.DEFAULT_LIMITS["max_requests"])
        limited = [result for result in results if result["kind"] == "count_limit"]
        self.assertGreater(len(limited), 0, "要求の件数の上限に当たっていません")
        for result in limited:
            self.assertEqual((result["outcome"], result["attempted"]), ("failed", False))
        self.assertNotIn(": 完了 / ", report["display"][0])

    def _use_rejected(self, row):
        source_id = row["input"]["source"]
        docs = fixture_docs()
        former = [target["url"] for target in plan_targets(docs) if source_id in target["source_ids"]]
        self.assertGreater(len(former), 0, "差し替える前にその出典が受け持つ取得先がありません")
        docs = copy.deepcopy(docs)
        item = next(item for item in docs["sources"]["sources"] if item.get("id") == source_id)
        self.assertTrue(refresh_scan.eligible_source(item), "差し替える前は自動で取得してよい出典であること")
        item["use"] = "rejected"
        targets = plan_targets(docs)
        allowed = set(target["url"] for target in targets)
        fetch = snapshot_fetch.SnapshotFetch("refresh")
        flow = refresh_flow(fetch)
        try:
            run_flow(flow, docs)
            report = self.assert_routine(flow, fetch, allowed)
            called = set(call["url"] for call in fetch.calls)
            self.assertEqual(sorted(called & set(former)), [], "不採用の出典の取得先へ送りました")
            self.assertFalse(any(source_id in target["source_ids"] for target in targets))
            line = [line for line in report["display"] if (" %s " % source_id) in line]
            self.assertEqual(len(line), 1, report["display"])
            self.assertIn(refresh_scan.CONFIRM_TEXT["use_rejected"], line[0])
        finally:
            flow.close()


class FetchIdentity(FetchChecks, unittest.TestCase):
    def test_ac56_user_agent(self):
        targets = plan_targets()
        allowed = set(target["url"] for target in targets)
        fetch = snapshot_fetch.SnapshotFetch("refresh")
        flow = refresh_flow(fetch)
        try:
            run_flow(flow)
            self.assert_routine(flow, fetch, allowed)
            expected = refresh_net.user_agent()
            self.assertRegex(expected, r"^anaguma-refresh/[0-9A-Za-z.+-]+ \(\+https://github\.com/dmajima/claude-plugins\)$")
            self.assertEqual(fetch_record(flow)["user_agent"], expected)
            self.assertGreater(len(fetch.calls), 0)
            for call in fetch.calls:
                headers = dict((key.lower(), value) for key, value in call["headers"].items())
                self.assertEqual(headers.get("user-agent"), expected)
                self.assertNotIn("@", headers["user-agent"])
                self.assertNotIn("mailto", headers["user-agent"].lower())
                for name in ("authorization", "cookie", "proxy-authorization"):
                    self.assertNotIn(name, headers, "認証の情報・Cookie を送りました")
                self.assertTrue(call["url"].startswith("https://"))
        finally:
            flow.close()


if __name__ == "__main__":
    unittest.main()
