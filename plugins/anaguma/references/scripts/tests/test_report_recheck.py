"""再確認（retest）の実際の流れ（B22 対象の選択 → B24 静的の再検査 → B23 版確認 → B27 判定 → B28 報告書）を通し、侵害された版を直した後の
報告書を確かめる。

台帳は指摘した版のままなので、版を変えたのに残っている理由が読み手に分かるように、再検査のときの版と、当たるかどうかを書く。この流れは照会を
しないので、一覧に無い版に上げたものは、直ったとも残っているとも書かない。通信をしない。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import unittest

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

import test_ledger_judge_flow as flow  # noqa: E402
import test_report_render as trr  # noqa: E402
from core import output  # noqa: E402
from ledger import judge, ledger  # noqa: E402
from report import consequences, report_render  # noqa: E402

BLANK = {"withdrawn": False, "cvss": [], "kev": None, "epss": None, "fetched_at": None, "aliases": [], "data_source": "compromised"}


def package_lock(top, *nested):
    """debug が直下（top）と入れ子（nested の順）にある package-lock.json"""
    packages = {"": {"name": "app", "version": "1.0.0"}}
    for key, version in [("node_modules/debug", top)] + [("node_modules/a%d/node_modules/debug" % n, version) for n, version in enumerate(nested)]:
        packages[key] = {"version": version, "resolved": "https://registry.npmjs.org/debug/-/debug-%s.tgz" % version}
    return json.dumps({"name": "app", "lockfileVersion": 3, "requires": True, "packages": packages}, indent=2).split("\n")


class Recheck(flow.Base):
    def tearDown(self):
        output.configure(sanitizer=None)
        flow.Base.tearDown(self)

    def after(self, spec, before, changed, lookup=None, others=(), files=None):
        """指摘のファイル（lockfile など）を changed に変えて再確認した後の (初めの指摘, 要約, 詳細, HTML)。lookup は、この実行の照会の結果（今の流れには無い）。
        others は、ほかの指摘（spec と違う欄）。files は、ほかのファイル"""
        written = self.write(dict({spec["path"]: before}, **(files or {})))
        fid = self.seed([dict({"kind": "advisory", "source": BLANK, "level": "unrated"}, **dict(spec, **other)) for other in [{}] + list(others)], written)[0]
        self.env.write_target(spec["path"], flow.lines(changed))
        self.retest()
        if lookup:
            self.env.write_intel({"schema": ledger.INTEL_RESULTS_SCHEMA, "run_id": flow.RUN2, "packages": [lookup]})
        for verb in ("static", "version", "judge"):
            self.call(verb)
        code, envelope, _line = trr.capture(report_render.main, ["report", "render", "--run", flow.RUN2], self.env.deps)
        self.assertEqual(code, 0, envelope)
        summary, detail = (data.decode("utf-8") for data in trr.read_reports(envelope))
        with open(envelope["data"]["html_path"], encoding="utf-8") as handle:
            return self.finding(fid), summary, detail, handle.read()

    def test_versions(self):
        """telnyx 4.87.1（侵害された版）を、別の侵害された版・一覧に無い版に上げた後と、そのまま・外した後"""
        spec = {"path": "requirements.txt", "ecosystem": "PyPI", "name": "telnyx", "version": "4.87.1", "advisory_id": "CMP-20"}
        step = consequences.MALICIOUS_STEP[0]
        rows = (
            ("telnyx==4.87.2", "open", "unresolved", "4.87.2（侵害された版の一覧の CMP-20 に当たる、悪性のコードを含むと報告された版です）", step + "、部品の更新・置き換え"),
            ("telnyx==4.87.9", "fix_pending", "indeterminate", "4.87.9（この版が勧告に当たるかは、確かめていません）", "再確認"),
            ("telnyx==4.87.1", "open", "unresolved", None, step + "、部品の更新・置き換え"),
            ("flask==3.0.0", "fixed", "resolved", None, "使用の中止と入れ替えが済んでいれば不要"),
        )
        for changed, state, result, now, action in rows:
            with self.subTest(changed=changed):
                self.tearDown()
                self.setUp()
                finding, summary, detail, page = self.after(spec, ["telnyx==4.87.1"], [changed])
                self.assertEqual((finding["state"]["value"], finding["last_regression"]["result"]), (state, result))
                self.assertEqual("再確認のときの、この部品の版" in detail, now is not None)
                if now:
                    self.assertIn("\n- 再確認のときの、この部品の版: %s\n" % now, detail)
                    self.assertIn("<p>再確認のときの、この部品の版: %s。</p>" % now, page)
                self.assertIn("\n- telnyx（PyPI）の版 4.87.1 は、公開された勧告 1 件に当たります（1 か所）。\n", detail)
                self.assertNotIn("使っている telnyx", detail + page)
                self.assertIn("\n| 対応内容 | %s |\n" % action, detail)
                self.assertIn("### 指摘 1 依存 telnyx（PyPI）の侵害された版（悪性のコードの報告）\n", detail)
                self.assertNotIn("再確認で見つかった依存への対応", summary)  # 同じ事案の版なら、未対応の指摘として優先対応事項に出る
                # 直した（という申告のある）間は、鍵の入れ替えが済んだかの確認を、要約の対応事項に残す
                self.assertEqual("コードの外の対応が済んだかの確認（該当箇所 1-1: %s）" % step in summary, state != "open")

    def test_nested_version_remains(self):
        """直下の版だけを上げ、入れ子に侵害された版が残るときは、解消にしない"""
        spec = {"path": "package-lock.json", "ecosystem": "npm", "name": "debug", "version": "4.4.2", "advisory_id": "CMP-07"}
        finding, _summary, detail, _page = self.after(spec, package_lock("4.4.2", "4.4.2"), package_lock("4.4.3", "4.4.2"))
        self.assertEqual((finding["state"]["value"], finding["last_regression"]["result"]), ("open", "unresolved"))
        self.assertIn("\n- 再確認のときの、この部品の版: 4.4.3（この版が勧告に当たるかは、確かめていません）・4.4.2（指摘した版のまま、残っています）\n", detail)

    def assert_told(self, name, summary, detail, page):
        """まだ指摘に入っていない侵害された版を、対応事項に出す（要約には、依存の記録のパスを書かない）"""
        what = "再確認で見つかった依存への対応（%s（侵害された版%%s））: %s" % (name, consequences.MALICIOUS_STEP[0])
        reason = "侵害された版の一覧に当たりますが、対応が必要な指摘に入っていないため（もう一度診断すると、指摘になります）"
        for text, place in ((summary, ""), (detail, "。package-lock.json")):
            self.assertIn("- 診断担当者の対応事項: %s。対応の目安: 直ちに。理由: %s。" % (what % place, reason), text)
        self.assertIn("<li><p>%s</p>" % (what % "。package-lock.json"), page)

    def test_changed_into_another_incident(self):
        """悪性と報告された部品を、別の事案の侵害された版に上げたときも知らせる（指摘は修正確認待ちになり、優先対応事項には再確認とだけ出るため）"""
        spec = {"path": "package-lock.json", "ecosystem": "npm", "name": "axios", "version": "1.7.0", "advisory_id": "MAL-2099-1", "source": dict(BLANK, data_source="osv")}
        lock = lambda version: [line.replace("debug", "axios") for line in package_lock(version, version)]  # noqa: E731
        finding, summary, detail, page = self.after(spec, lock("1.7.0"), lock("1.14.1"))
        self.assertEqual(finding["state"]["value"], "fix_pending")
        self.assert_told("axios 1.14.1", summary, detail, page)

    def test_many_nested_versions(self):
        """同じ部品の記載が要素の上限より多くても、後ろに残った侵害された版を見落とさない（侵害された版の指摘は未対応のまま。普通の指摘なら知らせる）"""
        spec = {"path": "package-lock.json", "ecosystem": "npm", "name": "debug", "version": "4.4.2", "advisory_id": "CMP-07"}
        changed = package_lock(*(["4.4.3"] * (judge.ELEMENTS_MAX + 4) + ["4.4.2"]))
        finding, summary, detail, page = self.after(spec, package_lock("4.4.2"), changed)
        self.assertEqual((finding["state"]["value"], finding["last_regression"]["result"]), ("open", "unresolved"))
        self.assertIn("\n- 再確認のときの、この部品の版: 4.4.3（この版が勧告に当たるかは、確かめていません）・4.4.2（指摘した版のまま、残っています）\n", detail)
        self.tearDown()
        self.setUp()
        plain = dict(spec, version="4.4.1", advisory_id="GHSA-2222-3333-4444", source=dict(BLANK, data_source="osv"), level="medium")
        finding, summary, detail, page = self.after(plain, package_lock("4.4.1"), changed)
        self.assertEqual(finding["state"]["value"], "fix_pending")
        self.assert_told("debug 4.4.2", summary, detail, page)

    def test_changed_into_a_compromised_version(self):
        """普通の脆弱性の指摘を直そうとして、別の事案の侵害された版に上げたら、その版が侵害された版だと書き、使用の中止と鍵の入れ替えを「直ちに」と案内する"""
        spec = {"path": "package-lock.json", "ecosystem": "npm", "name": "axios", "version": "1.7.0", "source": dict(BLANK, data_source="osv"), "level": "medium"}
        lock = lambda version: [line.replace("debug", "axios") for line in package_lock(version, version)]  # noqa: E731
        finding, summary, detail, page = self.after(spec, lock("1.7.0"), lock("1.14.1"))
        self.assertEqual((finding["state"]["value"], finding["last_regression"]["result"]), ("fix_pending", "indeterminate"))
        self.assertIn("\n- 再確認のときの、この部品の版: 1.14.1（侵害された版の一覧の CMP-09 に当たる、悪性のコードを含むと報告された版です）\n", detail)
        self.assert_told("axios 1.14.1", summary, detail, page)

    def test_compromised_version_that_was_there(self):
        """元からある侵害された版は、侵害された版としての指摘があれば重ねて出さない。無ければ（前の版の台帳の、別名に一覧の項目が無い指摘など）、変わったとは
        書かずに知らせる"""
        plain = {"path": "package-lock.json", "ecosystem": "npm", "name": "debug", "source": dict(BLANK, data_source="osv"), "level": "medium"}
        evil = {"version": "4.4.2", "advisory_id": "CMP-07", "source": BLANK}
        told = "再確認で見つかった依存への対応（debug 4.4.2（侵害された版"
        for version, others, expected in (("4.4.2", [], True), ("4.4.2", [evil], False), ("4.4.1", [], True), ("4.4.1", [evil], False)):
            with self.subTest(version=version, others=len(others)):
                self.tearDown()
                self.setUp()
                lock = package_lock("4.4.1", "4.4.2")
                _finding, summary, _detail, _page = self.after(dict(plain, version=version), lock, lock, others=others)
                self.assertEqual(told in summary, expected)
                self.assertNotIn("変わっている", summary)

    def test_findings_in_code(self):
        """依存でない指摘の再確認でも、報告書ができる（依存の版の知らせは、依存の指摘だけを見る）。依存の指摘と一緒なら、その知らせも出す"""
        code = {"kind": "quote", "path": "app/db.py", "lines": [2, 2], "viewpoint": "VP-ASW-01", "level": "high"}
        query = ["def find(db, name):", "    return db.execute(\"SELECT id FROM users WHERE name = '\" + name + \"'\")"]
        plain = {"kind": "advisory", "path": "package-lock.json", "ecosystem": "npm", "name": "debug", "version": "4.4.1", "level": "medium"}
        plain["source"] = dict(BLANK, data_source="osv")
        told = "再確認で見つかった依存への対応（debug 4.4.2（侵害された版"
        for others, files in (([], {}), ([plain], {"package-lock.json": package_lock("4.4.1", "4.4.2")})):
            with self.subTest(others=len(others)):
                self.tearDown()
                self.setUp()
                finding, summary, detail, page = self.after(code, query, query, others=others, files=files)
                self.assertEqual((finding["state"]["value"], finding["last_regression"]["result"]), ("open", "unresolved"))
                for text in (summary, detail, page):
                    self.assertEqual(told in text, bool(others))
                self.assertIn("app/db.py", detail)

    def test_version_that_is_looked_up(self):
        """照会の結果がある実行では、当たるかどうかを書く"""
        spec = {"path": "requirements.txt", "ecosystem": "PyPI", "name": "requests", "version": "2.19.0", "source": dict(BLANK, data_source="osv"), "level": "medium"}
        for advisories, now, state in (([], "2.31.0（この版は、同じ勧告に当たりません）", "fixed"), ([{"advisory_id": "GHSA-test-0001", "aliases": []}], "2.31.0（この版も、同じ勧告に当たります）", "open")):
            with self.subTest(now=now):
                self.tearDown()
                self.setUp()
                lookup = {"ecosystem": "PyPI", "name": "requests", "version": "2.31.0", "status": "ok", "advisories": advisories}
                finding, _summary, detail, _page = self.after(spec, ["requests==2.19.0"], ["requests==2.31.0"], lookup)
                self.assertIn("\n- 再確認のときの、この部品の版: %s\n" % now, detail)
                self.assertEqual(finding["state"]["value"], state)


if __name__ == "__main__":
    unittest.main()
