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
from report import consequences, report_render  # noqa: E402

BLANK = {"withdrawn": False, "cvss": [], "kev": None, "epss": None, "fetched_at": None, "aliases": [], "data_source": "compromised"}


def package_lock(top, nested):
    """debug が直下と入れ子の 2 か所にある package-lock.json"""
    packages = {"": {"name": "app", "version": "1.0.0"}}
    for key, version in (("node_modules/debug", top), ("node_modules/a/node_modules/debug", nested)):
        packages[key] = {"version": version, "resolved": "https://registry.npmjs.org/debug/-/debug-%s.tgz" % version}
    return json.dumps({"name": "app", "lockfileVersion": 3, "requires": True, "packages": packages}, indent=2).split("\n")


class Recheck(flow.Base):
    def tearDown(self):
        output.configure(sanitizer=None)
        flow.Base.tearDown(self)

    def after(self, spec, before, changed):
        """指摘 1 件の lockfile を changed に変えて再確認した後の (指摘, 要約, 詳細, HTML)"""
        self.write({spec["path"]: before})
        fid = self.seed([dict({"kind": "advisory", "source": BLANK, "level": "unrated"}, **spec)], {})[0]
        self.env.write_target(spec["path"], flow.lines(changed))
        self.retest()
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
            ("telnyx==4.87.2", "open", "unresolved", "4.87.2（この版も、同じ勧告か、侵害された版の一覧の同じ項目に当たります）", step + "、部品の更新・置き換え"),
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
                self.assertEqual("再確認のときの版" in detail, now is not None)
                if now:
                    self.assertIn("\n- 再確認のときの版: %s\n" % now, detail)
                    self.assertIn("<p>再確認のときの版: %s。</p>" % now, page)
                self.assertIn("\n- telnyx（PyPI）の版 4.87.1 は、公開された勧告 1 件に当たります（1 か所）。\n", detail)
                self.assertNotIn("使っている telnyx", detail + page)
                self.assertIn("\n| 対応内容 | %s |\n" % action, detail)
                self.assertIn("### 指摘 1 依存 telnyx（PyPI）の侵害された版（悪性のコードの報告）\n", detail)
                # 直した（という申告のある）間は、鍵の入れ替えが済んだかの確認を、要約の対応事項に残す
                self.assertEqual("コードの外の対応が済んだかの確認（該当箇所 1-1: %s）" % step in summary, state != "open")

    def test_nested_version_remains(self):
        """直下の版だけを上げ、入れ子に侵害された版が残るときは、解消にしない"""
        spec = {"path": "package-lock.json", "ecosystem": "npm", "name": "debug", "version": "4.4.2", "advisory_id": "CMP-07"}
        finding, _summary, detail, _page = self.after(spec, package_lock("4.4.2", "4.4.2"), package_lock("4.4.3", "4.4.2"))
        self.assertEqual((finding["state"]["value"], finding["last_regression"]["result"]), ("open", "unresolved"))
        self.assertIn("\n- 再確認のときの版: 4.4.3（この版が勧告に当たるかは、確かめていません）\n", detail)


if __name__ == "__main__":
    unittest.main()
