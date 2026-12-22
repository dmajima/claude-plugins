"""点検の走査と報告の L1（AC-27・AC-28・F-8・INV-24・INV-39 の refresh の部分）。

表は tables/ac27_refresh_expiry.json・ac28_refresh_month.json・ac28_refresh_last_success.json・
ac28_refresh_report.json・ac56_refresh_targets.json。期限の境界は core/knowledge の TIER_DAYS から作り、
表に値を書き写さない〔7.3〕。取得は偽の送信の実体で行い、実際の通信をしない。
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import ast
import copy
import datetime
import os
import re
import unittest

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

import refresh_support as support  # noqa: E402
from core import knowledge, paths  # noqa: E402
from refresh import refresh_scan  # noqa: E402

DAY = datetime.timedelta(days=1)
HEADER = re.compile(r"鮮度点検 [0-9]{4}-[0-9]{2}-[0-9]{2}: (完了|一部失敗|失敗) / 要更新 [0-9]+・要確認 [0-9]+・異常なし [0-9]+・点検不能 [0-9]+")
NETWORK_MODULES = ("socket", "ssl", "http", "urllib", "ftplib", "smtplib", "asyncio", "socketserver", "xmlrpc",
                   "telnetlib", "poplib", "imaplib", "nntplib", "selectors", "select", "subprocess")


def _apply(item, changes):
    for name, value in (changes or {}).items():
        if name.startswith("-"):
            item.pop(name[1:], None)
        else:
            item[name] = value
    return item


def _category_map(report):
    found = {}
    for name in ("update", "confirm", "unchecked"):
        for key in report["data"]["items"][name]:
            found[key] = name
    return found


def check_common(case, report):
    """どの報告にも当てはまる約束（F-8・AC-28）: 40 行以内・先頭 1 行の形・カナリアと禁止記号なし・件数の合計"""
    lines = report["lines"]
    case.assertLessEqual(len(lines), refresh_scan.MAX_LINES)
    case.assertRegex(lines[0], HEADER)
    text = "\n".join(lines)
    case.assertNotIn(support.CANARY, text)
    case.assertNotIn(support.CANARY_JA, text)
    case.assertNotIn(chr(0xA7), text)  # \u7981\u6b62\u8a18\u53f7\uff08\u30bb\u30af\u30b7\u30e7\u30f3\u8a18\u53f7\uff09
    for line in lines:
        case.assertNotIn("\n", line)
        # 取得先の URL を表示しない（版・日付・件数・資産の ID と題名だけ）
        case.assertNotIn("api.osv.dev", line)
        case.assertNotIn("api.github.com", line)
    counts = report["counts"]
    case.assertEqual(lines[0].split(" / ", 1)[1], "・".join(
        "%s %d" % (refresh_scan.CATEGORY_LABEL[name], counts[name]) for name in refresh_scan.CATEGORIES))
    case.assertTrue(lines[-1].startswith("前回の成功日: "))
    # 点検は必要なときに行う（定期の実行を前提にしない）: 次回の予定日・月次の目安・点検の状態の警告を出さない
    for word in ("次回予定日", "月次の目安", "点検の状態が不明"):
        case.assertNotIn(word, text)
    case.assertNotIn(" / ", lines[-1])


class ExpiryTable(unittest.TestCase):
    """期限切れの判定（tables/ac27_refresh_expiry.json）"""

    def test_ac27_rows(self):
        table = support.load_table("ac27_refresh_expiry.json")
        self.assertTrue(table["rows"])
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                given = row["input"]
                expect = row["expect"]
                item = support.fresh_fields(given.get("tier", "monthly"))
                reviewed = support.day(item["last_reviewed"])
                due = support.day(item["next_review_due"])
                if given.get("due_shift"):
                    item["next_review_due"] = (due + DAY * given["due_shift"]).isoformat()
                _apply(item, given.get("item"))
                base = reviewed if given.get("base") == "reviewed" else due
                today = base + DAY * given.get("offset", 0)
                state, problems, _reviewed, _due = refresh_scan.judge_item(item, today)
                self.assertEqual(state, expect["state"])
                if "problems" in expect:
                    self.assertEqual(sorted(problems), sorted(expect["problems"]))


class MonthTable(unittest.TestCase):
    """期限が月末・うるう日・年をまたぐときの境界（tables/ac28_refresh_month.json）。次回の予定日は出さない"""

    def test_ac28_rows(self):
        table = support.load_table("ac28_refresh_month.json")
        self.assertTrue(table["rows"])
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                given = row["input"]
                self.assertEqual(sorted(given), ["expiry"])
                spec = given["expiry"]
                item = support.fresh_fields(spec["tier"], spec["reviewed"])
                due = support.day(item["next_review_due"])
                states = [refresh_scan.judge_item(item, due + DAY * offset)[0] for offset in (-1, 0, 1)]
                self.assertEqual(states, row["expect"]["around_due"])


class LastSuccessTable(unittest.TestCase):
    """前回の成功日（出典一覧の last_checked の最新。tables/ac28_refresh_last_success.json）"""

    def test_ac28_rows(self):
        table = support.load_table("ac28_refresh_last_success.json")
        self.assertTrue(table["rows"])
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                items = [{"last_checked": value} for value in row["input"]["values"]]
                info = refresh_scan.last_success(items, support.TODAY)
                self.assertEqual(info["state"], row["expect"]["state"])
                self.assertEqual(info["date"], row["expect"].get("date"))
                text = refresh_scan.last_success_text(info)
                self.assertIn(row["expect"]["text"], text)
                # 記録が無いことを点検の状態の警告にしない（点検は必要なときに行う）
                self.assertNotIn("点検の状態", text)

    def test_no_next_run(self):
        """次回の予定日（月次の目安）を求める部品を持たない"""
        self.assertFalse(hasattr(refresh_scan, "next_run_date"))


class TargetsTable(unittest.TestCase):
    """許可リスト（tables/ac56_refresh_targets.json）。固定の URL の形・利用条件・データ源の条件"""

    def test_ac56_rows(self):
        table = support.load_table("ac56_refresh_targets.json")
        self.assertTrue(table["rows"])
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                given = row["input"]
                expect = row["expect"]
                sources = support.patched(support.sources_doc(), "sources", given.get("sources_patch"))
                compromised = support.patched(support.compromised_doc(), "entries", given.get("compromised_patch"))
                plan = refresh_scan.fetch_targets(sources, compromised)
                urls = [target["url"] for target in plan["targets"]]
                self.assertEqual(urls, sorted(support.url(key) for key in expect["targets"]))
                by_url = dict((target["url"], target) for target in plan["targets"])
                for key, sids in expect.get("sources_of", {}).items():
                    self.assertEqual(by_url[support.url(key)]["source_ids"], sids)
                for key, cids in expect.get("entries_of", {}).items():
                    self.assertEqual(by_url[support.url(key)]["entry_ids"], cids)
                for key, record_id in expect.get("record_id", {}).items():
                    self.assertEqual(by_url[support.url(key)]["record_id"], record_id)
                rejected = sorted((item["id"], item["index"], item["reason"]) for item in plan["rejected"])
                self.assertEqual(rejected, sorted(tuple(item) for item in expect.get("rejected", [])))
                for target in plan["targets"]:
                    self.assertTrue(refresh_scan.url_safe(target["url"]))
                    self.assertEqual(target["path"][0], "/")


class ReportTable(unittest.TestCase):
    """報告（tables/ac28_refresh_report.json）。合成の資産と偽の送信の実体で、区分・状態・行の内容を確かめる"""

    def _report(self, given):
        sources = support.patched(support.sources_doc(), "sources", given.get("sources_patch"))
        compromised = support.patched(support.compromised_doc(), "entries", given.get("compromised_patch"))
        provenance = None if given.get("provenance") == "missing" else support.provenance_doc()
        doc, web, plan, _clock = support.run(given.get("responses"), given.get("limits"), sources, compromised)
        self.assertEqual(support.outside_calls(web, plan), [])
        due = support.day(support.REVIEWED) + DAY * knowledge.TIER_DAYS["monthly"]
        today = due + DAY * given["from_due"] if "from_due" in given else support.TODAY
        scanned = refresh_scan.scan(today, loader=support.loader_for(sources, compromised), names=("compromised", "sources"))
        record = given.get("record", "ok")
        fetch_doc = copy.deepcopy(doc)
        if record == "missing":
            fetch_doc = None
        elif record == "unknown_url":
            extra = dict(fetch_doc["results"][0], url="https://api.osv.dev/v1/vulns/GHSA-2v46-p5h4-2222")
            fetch_doc["results"].append(extra)
        elif record == "bad_value":
            for result in fetch_doc["results"]:
                if result["outcome"] == "ok":
                    result["value"]["note"] = support.CANARY
                    break
        results, state = refresh_scan.index_results(fetch_doc, plan)
        report = refresh_scan.build_report(today, support.JST, scanned, plan, results, state, sources, compromised,
                                           provenance)
        return report, doc

    def test_ac28_rows(self):
        table = support.load_table("ac28_refresh_report.json")
        self.assertTrue(table["rows"])
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                report, doc = self._report(row["input"])
                expect = row["expect"]
                check_common(self, report)
                self.assertEqual(report["status"], expect["status"])
                for name, number in expect.get("counts", {}).items():
                    self.assertEqual(report["counts"][name], number, name)
                categories = _category_map(report)
                for key, name in expect.get("categories", {}).items():
                    self.assertEqual(categories.get(key, "ok"), name, key)
                text = "\n".join(report["lines"])
                for fragment in expect.get("contains", []):
                    self.assertIn(fragment, text)
                for fragment in expect.get("not_contains", []):
                    self.assertNotIn(fragment, text)
                self.assertEqual(report["reasons"], expect.get("reasons", []))
                self.assertNotIn(support.CANARY, repr(doc))
                self.assertNotIn(support.CANARY_JA, repr(doc))

    def test_idempotent(self):
        given = {"responses": {"OSV_A": {"json": {"id": support.GHSA_A, "modified": "2026-11-22T00:00:00Z"}}}}
        first, _doc = self._report(given)
        second, _doc = self._report(given)
        self.assertEqual(first["lines"], second["lines"])
        self.assertEqual(len(set(first["lines"])), len(first["lines"]))  # 同じ行を重ねない

    def test_line_budget(self):
        """要確認の項目が行の上限より多くても 40 行以内（超える分は「ほか」の 1 行）"""
        many = refresh_scan.MAX_LINES + 5
        entries = []
        responses = {}
        for number in range(many):
            vid = "PYSEC-2026-%d" % (100 + number)
            address = "https://api.osv.dev/v1/vulns/" + vid
            entries.append(support.entry("CMP-%03d" % number, [address], {"pysec": [vid]}))
            responses[address] = {"json": {"id": vid, "modified": "2026-11-23T00:00:00Z"}}
        compromised = {"entries": entries}
        sources = support.sources_doc()
        doc, _web, plan, _clock = support.run(responses, None, sources, compromised)
        results, state = refresh_scan.index_results(doc, plan)
        scanned = refresh_scan.scan(support.TODAY, loader=support.loader_for(sources, compromised),
                                    names=("compromised", "sources"))
        report = refresh_scan.build_report(support.TODAY, support.JST, scanned, plan, results, state, sources,
                                           compromised, support.provenance_doc())
        check_common(self, report)
        # 項目 + SRC-COMPROMISED + SRC-KEV（利用条件が未確認）+ SRC-GHSA（GitHub の取得先が無い = 取得先なし）
        self.assertEqual(report["counts"]["confirm"], many + 3)
        text = "\n".join(report["lines"])
        self.assertIn("確認不能（取得先がありません。fetch_urls と extract を確かめる）", text)
        # 出典一覧の項目の行（SRC-COMPROMISED の人の確認待ちの件数）は省かれない
        self.assertIn("原典の変化: 人の確認待ち %d 件" % many, text)
        self.assertTrue(any(line.startswith("- ほか ") for line in report["lines"]))
        self.assertEqual(len(report["lines"]), refresh_scan.MAX_LINES)


class RealAssets(unittest.TestCase):
    """本物の知識資産で、走査と許可リストが成り立つこと（資産の形が変わったら気づく）"""

    def test_scan_counts_follow_assets(self):
        # 今日は資産に記録した日付の最も新しい日以後（その日・月次の項目がすべて期限を過ぎる日・遠い先）。それより前の日は、確認日が
        # 未来の日付として欄の不正に数える（表の ac27-exp-011）
        latest = support.recorded_through()
        for today in (latest, latest + 36 * DAY, datetime.date(2030, 1, 1)):
            with self.subTest(today=today.isoformat()):
                result = refresh_scan.scan(today)
                self.assertEqual(result["asset_errors"], [])
                self.assertEqual(result["summary"]["invalid"], 0)
                expired = sum(1 for unit in result["units"] if unit["next_review_due"] < today.isoformat())
                self.assertEqual(result["summary"]["expired"], expired)
                self.assertEqual(result["summary"]["total"], len(result["units"]))
                self.assertEqual(result["summary"]["oldest_reviewed"], min(unit["last_reviewed"] for unit in result["units"]))

    def test_targets_cover_assets(self):
        docs, errors = refresh_scan.load_documents()
        self.assertEqual(errors, [])
        plan = refresh_scan.fetch_targets(docs["sources"], docs["compromised"])
        self.assertEqual(plan["rejected"], [])
        urls = set(target["url"] for target in plan["targets"])
        for item in docs["sources"]["sources"]:
            if refresh_scan.eligible_source(item):
                self.assertTrue(set(item["fetch_urls"]) <= urls, item["id"])
            else:
                self.assertFalse(set(item.get("fetch_urls") or []) & urls, item["id"])
        for entry in docs["compromised"]["entries"]:
            self.assertTrue(set(entry["check_urls"]) <= urls, entry["id"])
        hosts = set(target["host"] for target in plan["targets"])
        self.assertTrue(hosts <= {"api.osv.dev", "api.github.com"}, hosts)

    def test_freshness_summary(self):
        """報告書の参照資料の行の材料は、走査の最も古い確認日・欄の不正の件数・読めない資産だけ。確認の目安を過ぎた件数（expired）と
        資産ごとの件数（by_asset）は点検の走査と報告だけが使い、報告書に渡さない。点検の記録 last_checked も使わない"""
        later = support.TODAY + 400 * DAY
        self.assertGreater(refresh_scan.scan(later)["summary"]["expired"], 0)
        for today in (support.TODAY, later):
            with self.subTest(today=today.isoformat()):
                summary = refresh_scan.freshness_summary(today)
                result = refresh_scan.scan(today)["summary"]
                self.assertEqual(summary, {"oldest_reviewed": result["oldest_reviewed"], "invalid": result["invalid"],
                                           "asset_errors": result["asset_errors"]})
        # 資産を読めないときも、名前の一覧だけを渡す（走査は止めない）
        def loader(name):
            if name == "sources":
                raise refresh_scan.BBError("試験では読めない資産: " + name)
            return knowledge.load(name)

        summary = refresh_scan.freshness_summary(later, loader)
        self.assertEqual(summary["asset_errors"], ["sources"])
        self.assertEqual(sorted(summary), ["asset_errors", "invalid", "oldest_reviewed"])


class Boundaries(unittest.TestCase):
    def test_no_network_imports(self):
        """refresh のうちネットワークの API を import するのは refresh_net だけ（INV-39）"""
        folder = os.path.join(paths.scripts_root(), "refresh")
        for name in sorted(os.listdir(folder)):
            if not name.endswith(".py"):
                continue
            with open(os.path.join(folder, name), encoding="utf-8") as handle:
                tree = ast.parse(handle.read())
            imported = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    imported.update(alias.name.split(".")[0] for alias in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    imported.add(node.module.split(".")[0])
            network = sorted(imported & set(NETWORK_MODULES))
            with self.subTest(file=name):
                if name == "refresh_net.py":
                    self.assertEqual(network, ["http", "socket", "ssl", "urllib"])
                else:
                    self.assertEqual(network, [])

    def test_entry_from_argv0(self):
        cli = os.path.join(paths.scripts_root(), "entry", "cli.py")
        entry = refresh_scan.entry_from_argv0(cli)
        self.assertTrue(entry.endswith("/entry/bb.sh"))
        self.assertEqual(refresh_scan.next_steps(cli, support.RUN_ID, "refresh fetch")[0]["command"],
                         'bash "%s" refresh fetch --run %s' % (entry, support.RUN_ID))
        for bad in (None, "", os.path.join(paths.scripts_root(), "tests", "run_all.py"), 'C:/a"b/entry/cli.py'):
            with self.subTest(argv0=bad):
                self.assertIsNone(refresh_scan.entry_from_argv0(bad))
                if bad:
                    self.assertEqual(refresh_scan.next_steps(bad, support.RUN_ID, "refresh fetch"), [])

    def test_asset_text_is_cleaned(self):
        """表示に使う資産の文字列の制御文字・隠し文字・改行は空白にする（1 行 1 項目を崩さない）"""
        title = "題名" + chr(0x202E) + "反転" + chr(0x200B) + "\n次の行" + chr(0xFEFF)
        sources = support.patched(support.sources_doc(), "sources", {"SRC-KEV": {"title": title}})
        compromised = support.compromised_doc()
        doc, _web, plan, _clock = support.run(None, None, sources, compromised)
        results, state = refresh_scan.index_results(doc, plan)
        scanned = refresh_scan.scan(support.TODAY, loader=support.loader_for(sources, compromised), names=("compromised", "sources"))
        report = refresh_scan.build_report(support.TODAY, support.JST, scanned, plan, results, state, sources, compromised,
                                           support.provenance_doc())
        check_common(self, report)
        text = "\n".join(report["lines"])
        self.assertIn("- 要確認 SRC-KEV 題名 反転 次の行: ", text)
        for code in (0x202E, 0x200B, 0xFEFF):
            self.assertNotIn(chr(code), text)
        self.assertEqual(refresh_scan._item_id({"id": "CMP" + chr(0x200B) + "-01"}, 4), "#4")
        self.assertEqual(refresh_scan._item_id({"id": "CMP-01"}, 4), "CMP-01")

    def test_run_argument(self):
        self.assertEqual(refresh_scan.run_argument(["refresh", "scan", "--run", support.RUN_ID], "scan"), support.RUN_ID)
        for argv in (["refresh", "scan", "--run"], ["refresh", "report", "--run", support.RUN_ID],
                     ["refresh", "scan", "--run", "r1"], ["refresh", "scan", "--run", support.RUN_ID, "x"],
                     ["refresh", "scan", "--rn", support.RUN_ID], None):
            with self.subTest(argv=argv):
                with self.assertRaises(refresh_scan.BBError) as caught:
                    refresh_scan.run_argument(argv, "scan")
                self.assertEqual(caught.exception.exit_code, 2)


if __name__ == "__main__":
    unittest.main()
