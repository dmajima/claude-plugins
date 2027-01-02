# L2: 報告書とエラーの型・網羅の閉包（AC-29・AC-42・SC-14。08-impl-contracts の 7.4、09-phase3-plan の 1 章）
# - 流れ（l2lib.Flow）で audit・retest を通し、報告書 2 ファイル（要約 summary.md・詳細 detail.md）を確かめる。fixture は
#   指摘 0 件・全件判定不能（関数の改名で静的の再検査が判定不能）・顧客の資産・対象を cwd にした非対話（固定文 K）
# - 期待（共通）: 総合判定の語（PASS・OK・安全・問題なし）が 0。取扱注意（FT-F1・F2）・診断していない範囲（FT-R1・R2）・
#   読み方（FT-C1〜C3）は固定文の正本と逐語。詳細は決めた章立て。要約にコード・パス・再現手順が無い。診断範囲の文がある。
#   各指摘に確度（推定は「診断担当者が確認するまで、修正の依頼に使わない」）
# - 顧客の資産: 両ファイルのヘッダに顧客名・承諾の文書・期間、本文にローカルの絶対パスが無く、詳細に提出前の確認（FT-L・
#   3 項目・確認者の役割と日付の記入欄）
# - AC-42: 観点表に項目を足す・消すと、足した項目は「未実施（判定の記録なし）」で行があり、消した項目の判定の記録は「一覧に無い
#   判定の記録」として数え、診断範囲は「未完了」（穴が黙って消えない）。観点表は報告書の段の間だけメモリの写しにする
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import copy
import os
import re
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import l2lib  # noqa: E402
import tree_testlib as tl  # noqa: E402
from core import fixedtext, knowledge, safe_io  # noqa: E402
from ledger import ledger as ledger_mod  # noqa: E402
from ledger import state_map  # noqa: E402

PARTS = ["## 1 総括", "## 2 診断の概要", "## 3 診断結果", "## 4 指摘の詳細", "## 5 診断範囲", "## 付録"]
SUMMARY_FT = ("FT-F2", "FT-R1", "FT-R2", "FT-C1", "FT-C2", "FT-C3")
DETAIL_FT = ("FT-F1", "FT-R1", "FT-R2", "FT-C1", "FT-C2", "FT-C3")
TARGET_FILES = ("app.py", "web.py", "lib/util.py", "service.py", "requirements.txt")
ABSOLUTE = re.compile(r"(?<![A-Za-z])[A-Za-z]:[\\/]|/home/|/Users/|/tmp/|\\\\\\\\")
SERVICE = "from app import find_order, find_user\n\n\ndef handler(conn):\n    return find_user(conn, \"x\"), find_order(conn, \"1\")\n"
APP_RENAMED = (
    "import sqlite3\n\n"
    "def lookup_user(conn, name):\n"
    "    cur = conn.cursor()\n"
    "    cur.execute(\"SELECT id FROM users WHERE name = ?\", (name,))\n"
    "    return cur.fetchall()\n\n"
    "def lookup_order(conn, order_id):\n"
    "    cur = conn.cursor()\n"
    "    cur.execute(\"SELECT * FROM orders WHERE id = ?\", (order_id,))\n"
    "    return cur.fetchall()\n"
)


def sql_agent(flow, packet, doc):
    """静的の packet の app.py の候補をすべて指摘にする（引用は対象のその行の逐語）。検証は confirm"""
    if doc.get("output_schema") == "bb.verifier-output/1" or doc.get("area") == "verify":
        return l2lib.agent_response(l2lib.verifier_output(doc))
    items = []
    if doc.get("area") == "static":
        with open(os.path.join(flow.target, "app.py"), "r", encoding="utf-8") as handle:
            lines = handle.read().split("\n")
        for cand in doc.get("candidates", []):
            if cand["path"] == "app.py":
                items.append(l2lib.finding_item(cand["viewpoint_ids"][0], "app.py", lines[cand["line"] - 1].strip(),
                                                candidate_id=cand["candidate_id"], rule_id=cand["rule_id"]))
    return l2lib.agent_response(l2lib.clean_output(doc, items))


def read_reports(flow):
    """この実行の報告書の本文（{summary・detail など: 文}）"""
    return flow.own_texts()


def without_allowed(text):
    """総合判定の語の検査から外すもの: 固定文の本文（正本と逐語で別に確かめる。FT-C1 の「安全の証明ではありません」など）・
    出典の題名の引用（IPA「安全なウェブサイトの運用管理に向けての 20 ヶ条」など）・観点の分類名「メモリ安全」"""
    allowed = [value for value in fixedtext.texts().values() if value]
    allowed += [item.get("title") for item in knowledge.items("sources") if isinstance(item.get("title"), str) and item.get("title")]
    for value in sorted(allowed, key=len, reverse=True):
        text = text.replace(value, "")
    return text.replace("メモリ安全", "")


class ReportChecks(object):
    def reports_of(self, flow):
        self.assertTrue(flow.finished)
        self.assertEqual(flow.last_envelope("session end")["exit"], 0, flow.last_envelope("session end")["display"])
        found = read_reports(flow)
        self.assertEqual(sorted(found), ["detail", "html", "summary"])
        return found["summary"], found["detail"]

    def assert_common(self, flow, summary, detail):
        for name, text in (("summary", summary), ("detail", detail)):
            plain = without_allowed(text)
            self.assertIsNone(re.search(r"\bPASS\b|\bOK\b", plain), name)
            for word in ("問題なし", "安全"):
                self.assertNotIn(word, plain, "%s に総合判定の語「%s」" % (name, word))
            self.assertRegex(text, r"- 診断範囲: (完了|未完了)。")
        for ft in SUMMARY_FT:
            self.assertIn(fixedtext.get(ft), summary, ft)
        for ft in DETAIL_FT:
            self.assertIn(fixedtext.get(ft), detail, ft)
        heads = [line for line in detail.splitlines() if line.startswith("## ") and line not in ("## 顧客と承諾", "## 提出前の確認")]
        self.assertEqual(heads, PARTS, "詳細の章立て")
        # 要約: コード・パス・再現手順が無い
        self.assertNotIn("```", summary)
        self.assertNotIn("再現手順", summary)
        for rel in TARGET_FILES:
            self.assertNotIn(rel, summary, "要約に対象のパス " + rel)
        self.assertNotIn(safe_io.to_slash(flow.target), summary)
        # 各指摘に確度
        for finding_id, finding in flow.findings().items():
            # 親の見出し表の確度と、該当箇所の表のその ID の行の確度
            row = detail.index("\n| %s |" % finding_id)
            block = detail[detail.rindex("\n### 指摘 ", 0, row):row]
            match = re.search(r"\| 確度 \| ([^|]+) \|", block)
            self.assertIsNotNone(match, finding_id)
            cells = [cell.strip() for cell in detail[row + 1:detail.index("\n", row + 1)].strip("|").split(" | ")]
            self.assertEqual(cells[3], state_map.confidence_label(finding["confidence"]["level"]), finding_id)
            if finding["confidence"]["level"] == "tentative":
                self.assertIn("診断担当者が確認するまで、修正の依頼に使わない", match.group(1))


class ReportShapes(ReportChecks, unittest.TestCase):
    def test_ac29_report_rows(self):
        for fixture in ("zero_findings", "all_undetermined", "customer", "cwd_target_unattended"):
            with self.subTest(id=fixture):
                getattr(self, "_" + fixture)()

    def _zero_findings(self):
        flow = l2lib.Flow(mode="audit", hook=None)
        try:
            flow.build_target("before")
            flow.run()
            summary, detail = self.reports_of(flow)
            self.assertEqual(flow.findings(), {})
            self.assert_common(flow, summary, detail)
            self.assertIn("指摘 0 件", flow.last_envelope("report render")["display"][-1] + "\n".join(flow.last_envelope("report render")["display"]))
        finally:
            flow.close()

    def _all_undetermined(self):
        audit = l2lib.Flow(mode="audit", hook=None, agent=sql_agent)
        try:
            target = audit.build_target("before", extra={"service.py": SERVICE})
            audit.run()
            self.assertEqual(len(audit.findings()), 2, "SQL の候補 2 件が指摘になっていません")
            # 修正で関数を改名する（呼び出し側には古い名前の参照が残る → 静的の再検査は判定不能）
            tl.write(os.path.join(target, "app.py"), APP_RENAMED)
            audit.sb.git(["add", "-A"], target)
            audit.sb.git(["commit", "-q", "-m", "rename"], target)
            retest = l2lib.Flow(mode="retest", sandbox=audit.sb, target=target, hook=None, agent=sql_agent,
                                inputs={"env-url.txt": l2lib.env_url_input("http://127.0.0.1:9/")})
            retest.run()
            summary, detail = self.reports_of(retest)
            judged = retest.last_envelope("retest judge")
            self.assertIsNotNone(judged)
            self.assertIn("判定不能 2 件", "\n".join(judged["display"]), judged["display"])
            states = sorted(f["state"]["value"] for f in retest.findings().values())
            self.assertNotIn("resolved", states)
            self.assertIn("判定不能 2 件", summary)
            self.assert_common(retest, summary, detail)
        finally:
            audit.close()

    def _customer(self):
        flow = l2lib.Flow(mode="audit", hook=None, agent=sql_agent, answers={"asset_class": "customer"},
                          inputs={"consent-1.txt": l2lib.customer_consent_input(name="株式会社サンプル", ref="SOW-2026-001")})
        try:
            flow.build_target("before")
            flow.run()
            summary, detail = self.reports_of(flow)
            self.assert_common(flow, summary, detail)
            self.assertIn("- 顧客: 株式会社サンプル（", summary)
            self.assertIn("## 顧客と承諾", detail)
            self.assertIn("- 承諾の文書: SOW-2026-001", detail)
            self.assertRegex(detail, r"- 期間: [0-9]{4}-[0-9]{2}-[0-9]{2}")
            self.assertIn("## 提出前の確認", detail)
            self.assertIn(fixedtext.get("FT-L"), detail)
            self.assertIn("- 確認者の役割: （記入）", detail)
            self.assertIn("- 確認日: （記入）", detail)
            for name, text in (("summary", summary), ("detail", detail)):
                self.assertIsNone(ABSOLUTE.search(text), "%s にローカルの絶対パス: %r" % (name, ABSOLUTE.search(text)))
                for root in (flow.sb.root, flow.sb.home, flow.target):
                    self.assertNotIn(safe_io.to_slash(root), safe_io.to_slash(text))
            self.assertNotIn("資産の区分", detail)
        finally:
            flow.close()

    def _cwd_target_unattended(self):
        sb = tl.Sandbox()
        try:
            first = l2lib.Flow(mode="audit", hook=None, sandbox=sb)
            target = first.build_target("before")
            first.cwd = os.path.join(target, "lib")
            first.run()
            summary, detail = self.reports_of(first)
            self.assertIn(fixedtext.get("FT-K1"), detail)
            self.assertNotIn(fixedtext.get("FT-K2"), detail)
            second = l2lib.Flow(mode="audit", hook=None, sandbox=sb, target=target, cwd=os.path.join(target, "lib"), attended=False)
            second.run()
            summary, detail = self.reports_of(second)
            self.assert_common(second, summary, detail)
            for ft in ("FT-K1", "FT-K2"):
                self.assertIn(fixedtext.get(ft), detail, ft)
                self.assertIn(fixedtext.get(ft), summary, ft)
        finally:
            sb.close()


class CoverageClosure(ReportChecks, unittest.TestCase):
    def test_ac42_viewpoint_changes(self):
        flow = l2lib.Flow(mode="audit", hook=None, stop_at=["report render"])
        try:
            flow.build_target("before")
            flow.run()
            self.assertIsNotNone(flow.paused, "report render の前で止まっていません")
            covered = set()
            for envelope in flow.envelopes("work next"):
                packet = (envelope.get("data") or {}).get("packet")
                if isinstance(packet, dict) and packet.get("path"):
                    covered.add(packet["path"])
            doc = copy.deepcopy(knowledge.load("viewpoints"))
            items = doc
            for key in knowledge.ITEM_PATHS["viewpoints"][0]:
                items = items[key]
            base = next(item for item in items if item["id"] == "VP-ASW-01")
            added = copy.deepcopy(base)
            added["id"] = "VP-L2-ADDED-01"
            added["title"] = "試験で足した観点（L2）"
            removed_id = "VP-ASW-02"
            self.assertTrue(any(item["id"] == removed_id for item in items))
            items[:] = [item for item in items if item["id"] != removed_id] + [added]
            flow.stop_at = None
            with mock.patch.dict(knowledge._CACHE, {"viewpoints": doc}), mock.patch.dict(ledger_mod._PATTERNS):
                ledger_mod._PATTERNS.pop("viewpoints", None)
                flow.run()
            summary, detail = self.reports_of(flow)
            self.assertRegex(detail, r"\| VP-L2-ADDED-01 \| 試験で足した観点（L2） \| 未実施（判定の記録なし） \| 未実施 \|")
            self.assertNotRegex(detail, r"\| %s \|" % removed_id)
            line = re.search(r"診断範囲: 未完了。[^。]+（未実施 ([0-9]+) 項目・対象外 [0-9]+ 項目・一覧に無い判定の記録 1 件）", detail)
            self.assertIsNotNone(line, "消した項目の判定の記録が数えられていません")
            self.assertRegex(summary, r"診断範囲: 未完了。[^。]+（未実施 %s 項目・対象外 [0-9]+ 項目・一覧に無い判定の記録 1 件）" % line.group(1))
            self.assertRegex("\n".join(flow.last_envelope("report render")["display"]), r"・診断範囲: 未完了（未実施 %s 項目・一覧に無い判定の記録 1 件）" % line.group(1))
            rows = [row for row in detail.splitlines() if re.match(r"^\| VP-[A-Z0-9-]+ \| .+ \| 未実施（[^|]+） \| ", row)]
            self.assertIn("VP-L2-ADDED-01", "\n".join(rows))
        finally:
            flow.close()


if __name__ == "__main__":
    unittest.main()
