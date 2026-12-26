# L2: 後回しの機能の安全側（AC-48〜51。08-impl-contracts の 7.4、09-phase3-plan の 1 章、LD-19）
# - 流れ（l2lib.Flow）で audit・retest を報告書まで通し、後回しの 4 項目が「未対応」「未評価」で止まり、「異常なし」「該当なし」に
#   ならないことを確かめる
# - AC-48 顧客 × 動的: 顧客の資産の retest は動的確認を始めず（送信 0・宛先の登録 0）、CUSTOMER_DYNAMIC_UNSUPPORTED と 3 要素と
#   固定文 FT-M を出し、静的の再検査は続け、報告書の診断範囲に「顧客の動的確認: 未対応」が出る
# - AC-49 CVSS の自己評価: 自社コードの指摘に CVSS の数値・ベクトルが無く、凡例に「この版は CVSS の自己評価を出しません」、
#   依存の勧告は照会元の値を「未検算」で示す。エージェントが数値の欄を足した出力は取り込まない（再発行の後に通る出力だけ）
# - AC-50 設定監査の P2・P3: 版の範囲外の P2 は「対象外（この診断では扱わない）」と「手動確認が必要」、P3 は「リポジトリの内容から判定できない
#   項目」（対象外）。観点表に P2・P3 の項目を足しても同じ（観点表は報告書の段の間だけメモリの写しにする）
# - AC-51 seed 外の言語と未対応の lockfile: seed 外の言語のファイルは OUT_OF_RELEASE_SCOPE（細目: 調べるパターンの無い言語）、その指摘の指紋の
#   symbol は空。版が対応しない lockfile は OUT_OF_RELEASE_SCOPE（UNSUPPORTED_FORMAT は使わない）、版が対応する形式の壊れた
#   lockfile は UNSUPPORTED_FORMAT。どれも「異常なし」「該当なし」にしない
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import copy
import json
import os
import re
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import l2lib  # noqa: E402
from core import fixedtext, knowledge, reasons  # noqa: E402
from fixtures import build_repos  # noqa: E402
from ledger import coverage  # noqa: E402
from ledger import ledger as ledger_mod  # noqa: E402
from report import report_render, sections  # noqa: E402
from stubs import replay_server as rs  # noqa: E402
from stubs import snapshot_fetch  # noqa: E402

SEARCH_HINT = {
    "class_id": "DYN-A-XSS-REFL", "method": "GET", "route": "/search", "param": "q",
    "evidence": {"path": "web.py", "quote": '@app.route("/search")\ndef search():\n    q = request.args.get("q", "")'},
}
JAVA = (
    "public class Main {\n"
    "    public static void main(String[] args) throws Exception {\n"
    "        String q = \"SELECT * FROM t WHERE id = \" + args[0];\n"
    "        System.out.println(q);\n"
    "    }\n"
    "}\n"
)
JAVA_QUOTE = 'String q = "SELECT * FROM t WHERE id = " + args[0];'
CVSS_VECTOR = re.compile(r"CVSS:[0-9]")
COVERAGE_ROW = re.compile(r"^\| (VP-[A-Z0-9-]+) \| .*? \| ([^|]+?) \| ([^|]+?) \|$")
OUT_OF_RELEASE = "対象外（この診断では扱わない）"
MANUAL = "手動確認が必要"
OUTSIDE = "リポジトリの内容から判定できない項目"


def own_reports(flow):
    """この実行の報告書 (要約, 詳細)"""
    found = flow.own_texts()
    return found.get("summary", ""), found.get("detail", "")


def finding_block(detail, finding_id):
    """詳細の 4 部の、その指摘（ID）の該当箇所の節（##### の見出しから、次の該当箇所か指摘か部の見出しまで）"""
    row = detail.index("\n| %s |" % finding_id)
    start = detail.rindex("\n##### ", 0, row)
    ends = [detail.find(mark, row) for mark in ("\n##### ", "\n### ", "\n## ")]
    return detail[start:min([end for end in ends if end >= 0] or [len(detail)])]


def parent_block(detail, finding_id):
    """詳細の 4 部の、その指摘（ID）を含む指摘（親）の節の全体（### 指摘 N から、次の指摘か部の見出しまで。どの該当箇所も含む）"""
    row = detail.index("\n| %s |" % finding_id)
    start = detail.rindex("\n### 指摘 ", 0, row)
    ends = [detail.find(mark, row) for mark in ("\n### ", "\n## ")]
    return detail[start:min([end for end in ends if end >= 0] or [len(detail)])]


def three_elements(code):
    """理由コードの 3 要素の表示の行（reasons.display_lines の形）。影響の文は場面で変わるので、何が起きたか・次の手段の行だけを使う"""
    lines = reasons.display_lines(reasons.book().stop(code, impact="（場面の影響）"))
    return [line for line in lines if line.startswith(("何が起きたか", "次の手段"))]


class Agents(object):
    """エージェントの方針（静的は web.py の手掛かりつきの指摘と app.py の SQL の候補、依存は勧告ごとの指摘）"""

    def __init__(self, cvss_first=False, java=False):
        self.cvss_first = cvss_first
        self.java = java
        self.static_attempts = []

    def __call__(self, flow, packet, doc):
        if doc.get("output_schema") == "bb.verifier-output/1" or doc.get("area") == "verify":
            return l2lib.agent_response(l2lib.verifier_output(doc))
        items = []
        if doc.get("area") == "static":
            self.static_attempts.append(doc.get("attempt"))
            paths = doc.get("paths") or []
            if "web.py" in paths and "VP-ASW-05" in doc.get("viewpoint_ids", []):
                items.append(l2lib.finding_item("VP-ASW-05", "web.py", 'return "<p>results for " + q + "</p>"', dynamic_hint=copy.deepcopy(SEARCH_HINT)))
            for cand in doc.get("candidates", []):
                if cand["path"] == "app.py" and cand.get("symbol") == "find_user":
                    with open(os.path.join(flow.target, "app.py"), "r", encoding="utf-8") as handle:
                        line = handle.read().split("\n")[cand["line"] - 1].strip()
                    item = l2lib.finding_item(cand["viewpoint_ids"][0], "app.py", line, candidate_id=cand["candidate_id"], rule_id=cand["rule_id"])
                    if self.cvss_first and doc.get("attempt") == 1:
                        item["cvss"] = {"version": "3.1", "vector": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H", "score": 9.8}
                    items.append(item)
            if self.java:
                items.append(l2lib.finding_item(doc["viewpoint_ids"][0], "src/Main.java", JAVA_QUOTE))
        if doc.get("area") == "deps":
            viewpoint = "VP-INC-FW-01" if "VP-INC-FW-01" in doc.get("viewpoint_ids", []) else doc["viewpoint_ids"][0]
            for package in doc.get("packages", []):
                ids = [advisory["advisory_id"] for advisory in package.get("advisories", [])]
                if ids:
                    items.append(l2lib.finding_item(viewpoint, "requirements.txt", "%s==%s" % (package["name"], package["version"]), advisory_ids=ids))
        return l2lib.agent_response(l2lib.clean_output(doc, items))


class CustomerDynamic(unittest.TestCase):
    def test_ac48_not_started(self):
        stub = rs.ReplayServer({"/search": rs.ok("<p>results</p>")}, default=rs.ok("ok"))
        stub.start()
        agent = Agents()
        consent = l2lib.customer_consent_input()
        audit = l2lib.Flow(mode="audit", hook=None, agent=agent, answers={"asset_class": "customer"}, inputs={"consent-1.txt": consent})
        try:
            audit.build_target("before", extra=dict(build_repos.WEB_FILES))
            audit.run()
            # 承諾の記録がある顧客の静的は実行する（AC-09）
            self.assertEqual(audit.last_envelope("session end")["exit"], 0)
            self.assertTrue(any(f.get("dynamic_hint") for f in audit.findings().values()), "手掛かりつきの指摘がありません")
            retest = l2lib.Flow(mode="retest", sandbox=audit.sb, target=audit.target, hook=None, agent=agent,
                                inputs={"env-url.txt": l2lib.env_url_input("http://127.0.0.1:%d/" % stub.port), "consent-1.txt": consent})
            retest.run()
            self.assertEqual(retest.last_envelope("session end")["exit"], 0)
            ran = [" ".join(rest.split(" ")[:2]) for rest in retest.commands()]
            # 動的確認を始めない（送信 0・宛先の登録 0・probe の段 0）。静的の再検査は続ける
            self.assertEqual(stub.count(), 0)
            for cmd in ("probe prepare", "probe run"):
                self.assertNotIn(cmd, ran)
            self.assertIn("retest static", ran)
            self.assertEqual([step for step in retest.steps if step.tool == "Write" and (step.path or "").endswith("env-url.txt")], [],
                             "顧客の資産で宛先の入力を求めました")
            with open(os.path.join(retest.target_dir(), "scope.json"), "r", encoding="utf-8") as handle:
                self.assertEqual(json.load(handle)["environments"], [], "顧客の資産に動的環境を登録しました")
            self.assertIn("CUSTOMER_DYNAMIC_UNSUPPORTED", retest.last_envelope("preflight run")["reasons"])
            asked = [env for env in retest.envelopes("ask make") if "CUSTOMER_DYNAMIC_UNSUPPORTED" in env["reasons"]]
            self.assertTrue(asked, "宛先の質問の段で CUSTOMER_DYNAMIC_UNSUPPORTED を出していません")
            self.assertIn(fixedtext.get("FT-M.customer"), asked[0]["display"])
            summary, detail = own_reports(retest)
            self.assertTrue(summary and detail)
            # 3 要素（何が起きたか・次の手段）を画面か報告書に出し、報告書の網羅に「顧客の動的確認: 未対応」を出す
            shown = "\n".join(line for env in retest.envelopes() for line in env.get("display") or []) + "\n" + detail
            for line in three_elements("CUSTOMER_DYNAMIC_UNSUPPORTED"):
                self.assertIn(line, shown, "CUSTOMER_DYNAMIC_UNSUPPORTED の 3 要素が出ていません")
            self.assertIn(sections.CUSTOMER_DYNAMIC_LINE, detail)
            self.assertIn(sections.CUSTOMER_DYNAMIC_LINE, summary)
        finally:
            audit.close()
            stub.stop()


class SelfCvss(unittest.TestCase):
    def test_ac49_no_self_cvss(self):
        agent = Agents(cvss_first=True)
        flow = l2lib.Flow(mode="audit", hook=None, agent=agent, http_fetch=snapshot_fetch.SnapshotFetch("intel"), clock=l2lib.FastClock(),
                          answers={"approval": "run_with_intel"})
        try:
            flow.build_target("before", extra=dict(build_repos.DEPS_FILES))
            flow.run()
            self.assertEqual(flow.last_envelope("session end")["exit"], 0)
            # 数値の欄（cvss）を足した出力は取り込まず、再発行の後の出力だけが入る
            self.assertEqual(agent.static_attempts, [1, 2])
            statuses = [env["data"].get("status") for env in flow.envelopes("ledger ingest") if env["data"].get("packet_id") == "p0001"]
            self.assertEqual(statuses, ["invalid", "ok"])
            findings = flow.findings()
            own = [f for f in findings.values() if f["area"] == "static"]
            deps = [f for f in findings.values() if f["area"] == "deps"]
            self.assertTrue(own and deps)
            summary, detail = own_reports(flow)
            self.assertIn(report_render.CVSS_LEGEND, detail)
            self.assertIn("決め方（コードと設定の指摘）: 影響と前提条件・露出・扱うデータの 3 つから、決定表で決めています。本プラグインの基準（影響と前提条件）による自己評価です。", detail)
            for finding in own:
                self.assertNotIn("cvss", repr(finding.get("severity")).lower())
                # 親（影響・対策など）と、どの該当箇所にも出さない
                block = parent_block(detail, finding["finding_id"])
                self.assertNotIn("CVSS", block, finding["finding_id"])
                self.assertIsNone(CVSS_VECTOR.search(block))
            for finding in deps:
                block = finding_block(detail, finding["finding_id"])
                if finding["source"].get("cvss"):
                    self.assertIn("CVSS（照会元の値・FIRST の仕様・未検算）", block)
                    for item in finding["source"]["cvss"]:
                        self.assertEqual(item["note"], "未検算")
            self.assertIsNone(CVSS_VECTOR.search(summary))
        finally:
            flow.close()


class ConfigP2P3(unittest.TestCase):
    def test_ac50_not_evaluated(self):
        flow = l2lib.Flow(mode="audit", hook=None, stop_at=["report render"])
        try:
            flow.build_target("before")
            flow.run()
            doc = copy.deepcopy(knowledge.load("viewpoints"))
            items = doc
            for key in knowledge.ITEM_PATHS["viewpoints"][0]:
                items = items[key]
            p2 = copy.deepcopy(next(item for item in items if item.get("p_level") == "P2" and item.get("release") != "0.1.0"))
            p3 = copy.deepcopy(next(item for item in items if item.get("p_level") == "P3"))
            p2["id"], p2["title"] = "VP-L2-P2-01", "試験で足した P2 の観点"
            p3["id"], p3["title"] = "VP-L2-P3-01", "試験で足した P3 の観点"
            items.extend([p2, p3])
            flow.stop_at = None
            with mock.patch.dict(knowledge._CACHE, {"viewpoints": doc}), mock.patch.dict(ledger_mod._PATTERNS):
                ledger_mod._PATTERNS.pop("viewpoints", None)
                flow.run()
            self.assertEqual(flow.last_envelope("session end")["exit"], 0)
            summary, detail = own_reports(flow)
            rows = {}
            for line in detail.splitlines():
                match = COVERAGE_ROW.match(line)
                if match:
                    rows[match.group(1)] = (match.group(2).strip(), match.group(3).strip())
            p2_ids = [item["id"] for item in items if item.get("p_level") == "P2" and item.get("release") != "0.1.0"]
            p3_ids = [item["id"] for item in items if item.get("p_level") == "P3"]
            self.assertIn("VP-L2-P2-01", p2_ids)
            self.assertIn("VP-L2-P3-01", p3_ids)
            for vid in p2_ids:
                with self.subTest(id=vid):
                    self.assertEqual(rows.get(vid), (OUT_OF_RELEASE, MANUAL), vid)
            outside = detail[detail.index("\n#### " + OUTSIDE):]
            outside = outside[:outside.index("\n#### ", 4)]
            for vid in p3_ids:
                with self.subTest(id=vid):
                    self.assertNotEqual((rows.get(vid) or ("",))[0], coverage.LABELS["clean"])
                    self.assertRegex(outside, r"(?m)^- %s .+" % re.escape(vid), vid)
            self.assertRegex(summary, r"\| %s \| [0-9]+ 項目 \| 対象外（診断項目の数とは別。必要なものは、手動で確認） \|" % OUTSIDE)
        finally:
            flow.close()


class UnsupportedInputs(unittest.TestCase):
    def test_ac51_not_clean(self):
        agent = Agents(java=True)
        flow = l2lib.Flow(mode="audit", hook=None, agent=agent, http_fetch=snapshot_fetch.SnapshotFetch("intel"),
                          answers={"approval": ["run_with_intel", "run_without_intel"]})
        try:
            extra = {"src/Main.java": JAVA, "cmd/main.go": "package main\n\nfunc main() {}\n",
                     "Cargo.lock": "# cargo\n[[package]]\nname = \"bb-crate\"\nversion = \"1.0.0\"\n", "package-lock.json": "{not json"}
            flow.build_target("before", extra=extra)
            flow.run()
            self.assertEqual(flow.last_envelope("session end")["exit"], 0)
            inventory = flow.last_envelope("inventory scan")
            self.assertIn("OUT_OF_RELEASE_SCOPE", inventory["reasons"])
            self.assertTrue(any("調べるパターンの無い言語" in line and "go 1・java 1" in line and "『異常なし』ではありません" in line for line in inventory["display"]),
                            inventory["display"])
            lockfiles = flow.last_envelope("intel lockfiles")
            self.assertEqual(sorted(lockfiles["reasons"]), ["OUT_OF_RELEASE_SCOPE", "UNSUPPORTED_FORMAT"])
            self.assertTrue(any("この版では未確認の形式の依存の記録: 1 ファイル（『該当なし』ではありません）" in line for line in lockfiles["display"]))
            self.assertTrue(any(line.startswith("読めない依存の記録: ファイル 1") and "『該当なし』ではありません" in line for line in lockfiles["display"]))
            java = [f for f in flow.findings().values() if f["location"]["path"] == "src/Main.java"]
            self.assertEqual(len(java), 1)
            self.assertEqual(java[0]["location"]["symbol"], "", "seed 外の言語の指紋の symbol は空")
            summary, detail = own_reports(flow)
            for text in (summary, detail):
                self.assertIn("| この診断で扱わない言語のファイル | 2 件 | 対象外 |", text)
                self.assertIn("| この診断で扱わない形式の依存の記録 | 1 ファイル | 対象外 |", text)
            self.assertIn("理由コード: OUT_OF_RELEASE_SCOPE（細目: 調べるパターンの無い言語）", detail)
            deferred = detail[detail.index("- この診断で扱わない形式の依存の記録: 1 ファイル（対象外）"):]
            deferred = deferred[:deferred.index("- 読めない依存の記録")]
            self.assertNotIn("UNSUPPORTED_FORMAT", deferred, "版が対応しない形式に UNSUPPORTED_FORMAT を使っています")
            self.assertIn("- 読めない依存の記録: 1 件", detail)
            for line in detail.splitlines():
                match = COVERAGE_ROW.match(line)
                if match and match.group(1) in ("VP-SQL-05", "VP-INC-SC-01", "VP-INC-FW-01"):
                    self.assertNotEqual(match.group(2).strip(), coverage.LABELS["clean"], line)
        finally:
            flow.close()


if __name__ == "__main__":
    unittest.main()
