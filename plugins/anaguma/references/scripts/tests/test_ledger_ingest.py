"""台帳の取り込み（B20）と retest の対象（B22）の L1（SC-11・SC-12・INV-10・INV-16・AC-21 の取り込み・5.13）。

- エージェントの出力の最後の ```json ブロックだけを検査し、ID は packet の一覧の中だけ（一覧外は blocked）
- 引用は対象の内容と照合し、行番号・CWE などは script が入れる（LLM の値の欄は未知の欄としてスキーマ違反）
- 不正な出力は 1 回だけ再発行、2 回目は blocked。未判定の候補は blocked
- 再検出は同じ指紋の更新（修正確認済みは未対応に戻す）。確度は観点の上限を超えない。文章の欄と断片はマスクする
- finding-verifier の判定（却下には照合できた所在が要る）。依存の勧告は照会の結果から入れる
秘密の形の値は実行時に組み立てる（ファイルに書かない）。
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import unittest
from unittest import mock

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

import ledger_support as support  # noqa: E402
from core import paths  # noqa: E402
from ledger import fingerprint, ledger, severity, state_map  # noqa: E402
from runlog import run_log  # noqa: E402

DB = "\n".join(
    [
        "import os",
        "",
        "class Repo:",
        "    def find(self, uid):",
        "        q = \"SELECT * FROM users WHERE id = \" + uid",
        "        return self.conn.execute(q)",
        "",
    ]
)
API = "def handler(req):\n    return Repo().find(req.args['id'])\n"
SQL_LINE = "        q = \"SELECT * FROM users WHERE id = \" + uid"
# inventory/work.py の packet（bb.packet/1）の形: 候補は candidate_id・path・line・rule_id・viewpoint_ids（配列）
PACKET = {
    "schema": "bb.packet/1",
    "agent": "static-reviewer",
    "area": "static",
    "attempt": 1,
    "viewpoint_ids": ["VP-ASW-01", "VP-INC-CF-06"],
    "rule_ids": ["SEED-PY-SQLI-01", "SEED-SEC-01"],
    "candidate_ids": ["c0001", "c0002"],
    "target_refs": [],
    "candidates": [
        {"candidate_id": "c0001", "path": "src/db.py", "line": 5, "column": 9, "length": 40, "rule_id": "SEED-PY-SQLI-01", "kind": "seed", "viewpoint_ids": ["VP-ASW-01"], "symbol": "Repo.find"},
        {"candidate_id": "c0002", "path": "src/other.py", "line": 1, "column": 1, "length": 5, "rule_id": "SEED-PY-SQLI-01", "kind": "seed", "viewpoint_ids": ["VP-ASW-01"], "symbol": ""},
    ],
    "packages": [],
    "targets": [],
}


def token():
    return "gh" + "p_" + "Q" * 36


class IngestBase(unittest.TestCase):
    def setUp(self):
        self.env = support.Env()
        self.env.write_target("src/db.py", DB)
        self.env.write_target("src/api.py", API)
        self.env.write_target("src/other.py", "x = 1\n")

    def tearDown(self):
        self.env.close()

    def ingest(self, doc, packet_id="p0001", packet=None, raw=None, name=None):
        self.env.write_packet(packet_id, packet if packet is not None else PACKET)
        name = name or "out-%s.txt" % packet_id
        self.env.write_inbox(name, raw if raw is not None else support.agent_response(doc))
        code, envelope = support.call_main(ledger.main, ["ledger", "ingest", "--run", self.env.run_id, "--inbox", name], self.env.deps)
        self.assertEqual(code, 0)
        return envelope

    def sql_item(self, **extra):
        defaults = {
            "candidate_id": "c0001",
            "rule_id": "SEED-PY-SQLI-01",
            "dataflow": [{"path": "src/api.py", "quote": "return Repo().find(req.args['id'])", "note": "入力源"}],
        }
        defaults.update(extra)
        return support.item("VP-ASW-01", "src/db.py", SQL_LINE + "\n        return self.conn.execute(q)", **defaults)

    def view(self):
        view = ledger.load(self.env.deps, self.env.ctx())
        self.assertEqual(view["status"], "ok", view["problems"])
        return view

    def events(self):
        return [event for event in run_log.load(self.env.deps, self.env.ctx())["events"] if event["name"] == "ledger_ingest"]


class StaticIngest(IngestBase):
    def test_finding_is_built_by_script(self):
        secret = token()
        item = self.sql_item(rationale="連結した SQL。見つけた値 " + secret, remediation={"diff": "- q = ... + uid\n+ params", "root_fix": "プレースホルダ", "mitigation": "", "regression_test": "assert True"})
        envelope = self.ingest(support.output_doc("p0001", [item], [{"viewpoint_id": "VP-ASW-01", "paths": ["src/db.py"], "result": "finding"}]))
        self.assertEqual(envelope["data"]["counts"]["created"], 1)
        # 診断区間の印が無い実行（フック未確認）でも次の命令（B16）を出す。ENTRY はスクリプトの場所の bb.sh
        entry, rest = envelope["next"][0]["command"][len('bash "'):].split('" ', 1)
        self.assertTrue(entry.endswith("/references/scripts/entry/bb.sh"))
        self.assertEqual(rest, "work next --run " + self.env.run_id)
        finding = list(self.view()["findings"].values())[0]
        self.assertEqual((finding["location"]["line_start"], finding["location"]["line_end"]), (5, 6))
        self.assertEqual(finding["location"]["symbol"], "Repo.find")
        self.assertEqual(finding["detection"]["location"]["line_start"], 5)  # 候補の行を指紋の範囲にする
        self.assertEqual(finding["class"]["cwe"], ["CWE-89"])  # 知識資産から（LLM の値を使わない）
        self.assertEqual(finding["confidence"]["level"], "firm")
        self.assertEqual(finding["severity"]["level"], "critical")
        self.assertEqual(finding["severity"]["basis"]["row_id"], "high.public_unauth.personal")
        self.assertNotIn(secret, json.dumps(finding, ensure_ascii=False))
        self.assertIn(ledger.MASK_PREFIX, finding["analysis"]["rationale"])
        text = fingerprint.normalize_text(DB)
        expected = fingerprint.for_region("SEED-PY-SQLI-01", "src/db.py", text, 5, 5, "Repo.find", "python")["fingerprint"]
        self.assertEqual(finding["fingerprint"], expected)
        evidence = ledger.evidence_path(self.env.ctx(), finding["finding_id"], finding["snippet"]["sha256"])
        with open(evidence, "rb") as handle:
            data = handle.read()
        self.assertLessEqual(len(data), ledger.SNIPPET_MAX_BYTES)
        self.assertEqual(len(data), finding["snippet"]["bytes"])
        self.assertIn(b"SELECT", data)
        coverage = self.events()[-1]["coverage"]
        self.assertIn({"viewpoint_id": "VP-INC-CF-06", "result": "blocked", "reason": "undetermined"}, coverage)
        self.assertIn({"viewpoint_id": "VP-ASW-01", "result": "blocked", "reason": "undetermined"}, coverage)  # c0002 は未判定
        # finding-verifier に回す検証キュー（inventory/work.py の B16 が読む）
        with open(ledger.verify_queue_path(self.env.deps, self.env.run_id), encoding="utf-8") as handle:
            queue = json.load(handle)
        self.assertEqual((queue["schema"], queue["run_id"]), (ledger.VERIFY_QUEUE_SCHEMA, self.env.run_id))
        self.assertEqual(
            queue["items"],
            [{"target_ref": finding["finding_id"], "source_packet": "p0001", "area": "static", "path": "src/db.py", "line_start": 5, "line_end": 6,
              "viewpoint_id": "VP-ASW-01", "rule_id": "SEED-PY-SQLI-01", "advisory_ids": []}],
        )

    def test_unverified_quote_is_not_ingested(self):
        item = support.item("VP-ASW-01", "src/db.py", "q = \"SELECT * FROM members WHERE id = \" + uid", candidate_id="c0001", rule_id="SEED-PY-SQLI-01")
        coverage = [{"viewpoint_id": "VP-ASW-01", "paths": ["src/db.py"], "result": "finding"}]
        envelope = self.ingest(support.output_doc("p0001", [item], coverage))
        self.assertEqual(envelope["data"]["counts"]["created"], 0)
        self.assertEqual(envelope["data"]["rejected"], [{"index": 0, "reason": "unverified_quote"}])
        self.assertEqual(self.view()["count"], 0)
        entries = [entry for entry in self.events()[-1]["coverage"] if entry["viewpoint_id"] == "VP-ASW-01"]
        self.assertNotIn("finding", [entry["result"] for entry in entries])  # 網羅の欄だけで指摘ありにしない
        self.assertIn({"viewpoint_id": "VP-ASW-01", "result": "blocked", "reason": "finding_unverified"}, entries)

    def test_ids_outside_packet_are_blocked(self):
        items = [
            support.item("VP-ASW-99", "src/db.py", SQL_LINE),
            support.item("VP-ASW-01", "src/db.py", SQL_LINE, rule_id="SEED-JS-SQLI-01"),
            support.item("VP-ASW-01", "src/db.py", SQL_LINE, candidate_id="c9999"),
            support.item("VP-ASW-01", "src/db.py", SQL_LINE, advisory_ids=["GHSA-aaaa-bbbb-cccc"]),
        ]
        envelope = self.ingest(support.output_doc("p0001", items))
        self.assertEqual([item["reason"] for item in envelope["data"]["rejected"]], ["id_outside_packet"] * 4)
        self.assertEqual(self.view()["count"], 0)

    def test_llm_numbers_make_output_invalid_then_blocked(self):
        """LLM が行番号や CWE を書いた出力は未知の欄としてスキーマ違反（1 回目は再発行、2 回目は blocked）"""
        item = self.sql_item()
        item["line"] = 5
        item["cwe"] = "CWE-89"
        doc = support.output_doc("p0001", [item])
        first = self.ingest(doc)
        self.assertEqual((first["data"]["status"], first["data"]["reason"]), ("invalid", "schema"))
        second = self.ingest(doc, packet=dict(PACKET, attempt=2), name="out-p0001-retry.txt")  # B17 の再発行の後
        self.assertEqual(second["data"]["status"], "blocked")
        self.assertEqual(self.view()["count"], 0)
        blocked = self.events()[-1]["coverage"]
        self.assertEqual(sorted(entry["viewpoint_id"] for entry in blocked), ["VP-ASW-01", "VP-INC-CF-06"])

    def test_no_json_block_and_last_block_wins(self):
        envelope = self.ingest(None, raw="本文だけで json ブロックが無い")
        self.assertEqual(envelope["data"]["reason"], "no_json_block")
        doc = support.output_doc("p0001", [self.sql_item()])
        raw = "前置き\n```json\n{\"schema\": \"bb.other/1\"}\n```\n本文\n" + support.agent_response(doc)
        envelope = self.ingest(None, packet_id="p0003", raw=raw.replace("p0001", "p0003"))
        self.assertEqual(envelope["data"]["status"], "ok")

    def test_llm_exclusion_is_blocked(self):
        items = [support.item("VP-ASW-01", "src/db.py", SQL_LINE, candidate_id="c0001", verdict="not_applicable")]
        coverage = [{"viewpoint_id": "VP-INC-CF-06", "paths": ["src"], "result": "out_of_scope"}]
        self.ingest(support.output_doc("p0001", items, coverage))
        entries = self.events()[-1]["coverage"]
        self.assertIn({"viewpoint_id": "VP-ASW-01", "result": "blocked", "reason": "llm_exclusion"}, entries)
        self.assertIn({"viewpoint_id": "VP-INC-CF-06", "result": "blocked", "reason": "llm_exclusion"}, entries)

    def test_outside_seed_is_tentative_and_secret_seed_has_no_snippet(self):
        secret = "AK" + "IA" + "Z" * 16
        self.env.write_target("src/conf.py", "KEY = '" + secret + "'\n")
        items = [
            support.item("VP-ASW-01", "src/db.py", SQL_LINE),
            support.item("VP-INC-CF-06", "src/conf.py", "KEY = '" + secret + "'", rule_id="SEED-SEC-01", candidate_id=None, base_risk=None),
        ]
        self.ingest(support.output_doc("p0001", items))
        findings = sorted(self.view()["findings"].values(), key=lambda f: f["finding_id"])
        self.assertEqual([f["confidence"]["level"] for f in findings], ["tentative", "tentative"])
        self.assertEqual(findings[0]["confidence"]["basis"], "outside_seed")
        self.assertIsNone(findings[1]["snippet"])  # 秘密の形の seed は断片を残さない
        self.assertEqual(findings[1]["severity"]["level"], "unclassified")
        self.assertNotIn(secret, json.dumps(findings, ensure_ascii=False))

    def test_redetection_updates_and_reopens(self):
        self.ingest(support.output_doc("p0001", [self.sql_item()]))
        first = list(self.view()["findings"].values())[0]
        # 次の実行: 行がずれ、空白とコメントだけが変わった
        self.env.start_run(support.RUN2)
        self.env.write_target("src/db.py", "# 先頭に足した行\n\n" + DB.replace(SQL_LINE, SQL_LINE + "  # 直す"))
        packet = dict(PACKET, candidates=[dict(PACKET["candidates"][0], line=7)], candidate_ids=["c0001"])
        moved = support.item(
            "VP-ASW-01", "src/db.py", SQL_LINE + "  # 直す\n        return self.conn.execute(q)", candidate_id="c0001", rule_id="SEED-PY-SQLI-01"
        )
        envelope = self.ingest(support.output_doc("p0001", [moved]), packet=packet)
        self.assertEqual(envelope["data"]["counts"]["updated"], 1, envelope["data"])
        view = self.view()
        self.assertEqual(len(view["findings"]), 1)
        second = view["findings"][first["finding_id"]]
        self.assertEqual(second["fingerprint"], first["fingerprint"])
        self.assertEqual((second["location"]["line_start"], second["last_run_id"]), (7, support.RUN2))
        self.assertEqual(second["confidence"]["level"], "firm")  # 結果で下げない
        # 修正確認済みにした後の再検出は未対応（再発）
        ctx = self.env.ctx()
        ledger.select_for_retest(self.env.deps, ctx, {"args": {"finding_ids": [first["finding_id"]]}})
        ledger.record_regressions(self.env.deps, ctx, [{"finding_id": first["finding_id"], "last_regression": support.regression("resolved", run_id=support.RUN2, confidence="confirmed"), "state": "fixed"}])
        # 同じ実行の別の packet の再検出（H-1: 取り込み済みの p0001 の inbox は B20 が受けないので、次の packet で取り込む）
        self.ingest(support.output_doc("p0002", [moved]), packet_id="p0002", packet=packet)
        reopened = self.view()["findings"][first["finding_id"]]
        self.assertEqual(reopened["state"]["value"], "open")
        self.assertEqual(reopened["state"]["history"][-1]["by"], "redetect")
        self.assertTrue(state_map.load().display(reopened).startswith("未対応（再発。"))


class VerifierIngest(IngestBase):
    def setUp(self):
        IngestBase.setUp(self)
        self.ingest(support.output_doc("p0001", [self.sql_item(dataflow=[])]))
        self.fid = list(self.view()["findings"])[0]

    def verdict(self, decision, evidence=True, gates=None, confidence="firm"):
        return {
            "target_ref": self.fid,
            "gates": gates or dict(("q%d" % number, "pass") for number in range(1, 8)),
            "decision": decision,
            "confidence": confidence,
            "evidence": [{"path": "src/db.py", "quote": SQL_LINE}] if evidence else [],
            "note": "所在を確かめた",
        }

    def run_verifier(self, verdicts, packet_id="p0002"):
        doc = {"schema": "bb.verifier-output/1", "packet_id": packet_id, "agent": "finding-verifier", "verdicts": verdicts}
        packet = {"schema": "bb.packet/1", "agent": "finding-verifier", "area": "verify", "target_refs": [self.fid], "targets": [{"target_ref": self.fid, "path": "src/db.py"}]}
        return self.ingest(doc, packet_id=packet_id, packet=packet)

    def test_confirm_and_gate_failure(self):
        self.assertEqual(self.view()["findings"][self.fid]["confidence"]["level"], "tentative")
        self.run_verifier([self.verdict("confirm")])
        finding = self.view()["findings"][self.fid]
        self.assertEqual((finding["confidence"]["level"], finding["verification"]["decision"]), ("firm", "confirm"))
        gates = dict(("q%d" % number, "pass") for number in range(1, 8))
        gates["q3"] = "fail"
        self.run_verifier([self.verdict("confirm", gates=gates)], packet_id="p0003")
        finding = self.view()["findings"][self.fid]
        self.assertEqual((finding["verification"]["decision"], finding["confidence"]["level"]), ("needs_human", "tentative"))

    def test_withdraw_needs_location(self):
        self.run_verifier([self.verdict("withdraw", evidence=False)])
        finding = self.view()["findings"][self.fid]
        self.assertEqual((finding["state"]["value"], finding["verification"]["decision"]), ("open", "needs_human"))
        self.run_verifier([self.verdict("withdraw")], packet_id="p0003")
        finding = self.view()["findings"][self.fid]
        self.assertEqual(finding["state"]["value"], "withdrawn")
        self.assertEqual(finding["verification"]["evidence"], [{"path": "src/db.py", "line_start": 5, "line_end": 5}])

    def test_target_outside_packet(self):
        verdict = self.verdict("confirm")
        verdict["target_ref"] = "BB-%s-0099" % self.env.key[:8]
        envelope = self.run_verifier([verdict])
        self.assertEqual(envelope["data"]["rejected"], [{"index": 0, "reason": "id_outside_packet"}])


class DepsVerifier(IngestBase):
    """依存の指摘の検証: 影響する機能を呼び出す所を、対象のコードの引用で示したときだけ、追跡済みに上げ、その所を分析に入れる（KEV に載ったものは critical）"""

    CALL, LOCK = "return requests.get(URL, verify=False)", "requests==2.31.0"

    def setUp(self):
        IngestBase.setUp(self)
        self.env.write_target("requirements.txt", self.LOCK + "\n")
        self.env.write_target("src/pay.py", "import requests\n\n\ndef pay():\n    %s\n" % self.CALL)
        advisory = {
            "advisory_id": "GHSA-9wx4-h78v-vm56", "aliases": ["CVE-2024-35195"], "record_ids": ["GHSA-9wx4-h78v-vm56"], "detail_status": "ok", "cvss": [],
            "severity_label": {"level": "medium", "source": "GHSA-9wx4-h78v-vm56"}, "cwe_ids": [], "kev_status": "listed",
            "kev": {"date_added": "2026-01-15", "due_date": "2026-02-05", "catalog_version": "2026.11.20"}, "epss_status": "missing", "epss": None,
            "fetched_at": "2026-11-23T00:00:00Z", "data_source": "osv",
        }
        self.env.write_intel({"schema": "bb.intel-results/1", "packages": [{"ecosystem": "PyPI", "name": "requests", "version": "2.31.0", "status": "ok", "advisories": [advisory]}]})
        self.found = self.analyse("p0001", [])

    def analyse(self, packet_id, dataflow):
        """解釈の担当の出力を取り込む（requests の指摘を返す）"""
        packet = {"agent": "dependency-analyst", "area": "deps", "viewpoint_ids": ["VP-INC-FW-01"], "advisory_ids": ["GHSA-9wx4-h78v-vm56"]}
        item = support.item("VP-INC-FW-01", "requirements.txt", self.LOCK, advisory_ids=["GHSA-9wx4-h78v-vm56"], dataflow=dataflow)
        self.ingest(support.output_doc(packet_id, [item], agent="dependency-analyst"), packet_id=packet_id, packet=packet)
        return next(finding for finding in self.view()["findings"].values() if finding["source"]["advisory_id"] == "GHSA-9wx4-h78v-vm56")

    def verify(self, packet_id, *quotes, **given):
        """検証の担当の出力を取り込む（quotes は (パス, 引用)）"""
        fid = self.found["finding_id"]
        verdict = {
            "target_ref": fid, "gates": dict(("q%d" % number, "pass") for number in range(1, 8)), "decision": given.get("decision", "confirm"),
            "confidence": given.get("confidence", "firm"), "evidence": [{"path": path, "quote": quote} for path, quote in quotes], "note": "所在を確かめた",
        }
        doc = {"schema": "bb.verifier-output/1", "packet_id": packet_id, "agent": "finding-verifier", "verdicts": [verdict]}
        packet = {"schema": "bb.packet/1", "agent": "finding-verifier", "area": "verify", "target_refs": [fid], "targets": [{"target_ref": fid, "path": "requirements.txt"}]}
        self.ingest(doc, packet_id=packet_id, packet=packet)
        return self.view()["findings"][fid]

    def shape(self, finding):
        flow = [(step["path"], step["line_start"]) for step in finding["analysis"]["dataflow"]]
        return severity.confidence_of(finding), severity.level_of(finding), flow

    def test_call_site_shown_by_the_verifier(self):
        self.assertEqual(self.shape(self.found), ("tentative", "high", []))
        lock, call = ("requirements.txt", self.LOCK), ("src/pay.py", self.CALL)
        rows = (
            ((lock,), {}, ("tentative", "high", [])),  # 依存の記録の引用だけ
            ((), {}, ("tentative", "high", [])),  # 引用なし
            ((lock, call, ("src/pay.py", "requests.post(URL)")), {}, ("tentative", "high", [])),  # 照合できない引用が混ざっている
            ((lock, call), {"confidence": "tentative"}, ("tentative", "high", [])),  # 経路の一部だけと答えた
            ((lock, call), {"decision": "downgrade"}, ("tentative", "high", [])),
            ((lock, call), {}, ("firm", "critical", [("src/pay.py", 5)])),
        )
        for number, (quotes, given, expected) in enumerate(rows, 2):
            with self.subTest(number=number):
                finding = self.verify("p%04d" % number, *quotes, **given)
                self.assertEqual(self.shape(finding), expected)
        self.assertEqual(finding["analysis"]["dataflow"][0]["note"], "別の AI による検証で示された所")
        # 次の検出の分析に経路が無ければ、確度はそのままで、重大度は「分からない」に戻る。引用の無い検証では、該当すると読まない
        self.found = self.analyse("p0010", [])
        self.assertEqual(self.shape(self.found), ("firm", "high", []))
        self.assertEqual(self.shape(self.verify("p0011", lock)), ("firm", "high", []))

    def test_reported_as_malicious(self):
        """悪性と報告された版は、使い方によらず危険なので、依存の記録の引用を照合できた時点で、追跡済み・critical にする（台帳の区分は照会元のまま）。検証の
        判断では、確度も下げず、撤回もしない（誤検知という判断は、照合できる引用があっても、人の確認に回す）。次の検出でも変わらない"""
        line = '"node_modules/evil-pkg": {"version": "1.0.1"}'
        self.env.write_target("package-lock.json", '{\n  "packages": {\n    %s\n  }\n}\n' % line)
        known = {"ecosystem": "npm", "name": "evil-pkg", "version": "1.0.1", "advisories": [], "compromised": ["CMP-001"], "locations": [{"path": "package-lock.json", "line": 3}]}
        packet = {"agent": "dependency-analyst", "area": "deps", "viewpoint_ids": ["VP-INC-SC-01"], "advisory_ids": ["CMP-001"], "packages": [known]}
        item = support.item("VP-INC-SC-01", "package-lock.json", line, advisory_ids=["CMP-001"])
        self.ingest(support.output_doc("p0002", [item], agent="dependency-analyst"), packet_id="p0002", packet=packet)
        evil = lambda: next(finding for finding in self.view()["findings"].values() if finding["source"]["advisory_id"] == "CMP-001")  # noqa: E731
        self.found = evil()
        self.assertEqual((self.found["severity"]["level"], self.found["confidence"]["basis"]), ("unrated", "advisory_match"))
        self.assertEqual(self.shape(self.found), ("firm", "critical", []))
        quote = ("package-lock.json", line)
        rows = (("confirm", "tentative", "confirm"), ("downgrade", "tentative", "downgrade"), ("needs_human", "tentative", "needs_human"), ("withdraw", "tentative", "needs_human"), ("confirm", "firm", "confirm"))
        for number, (decision, confidence, expected) in enumerate(rows, 3):
            with self.subTest(decision=decision, confidence=confidence):
                finding = self.verify("p%04d" % number, quote, decision=decision, confidence=confidence)
                self.assertEqual(self.shape(finding), ("firm", "critical", []))
                self.assertEqual((finding["state"]["value"], finding["verification"]["decision"], finding["verification"]["requested"]), ("open", expected, decision))
        self.verify("p0010", quote, decision="withdraw", confidence="tentative")
        self.ingest(support.output_doc("p0011", [item], agent="dependency-analyst"), packet_id="p0011", packet=dict(packet, packet_id="p0011"))
        self.assertEqual((self.shape(evil()), evil()["state"]["value"]), (("firm", "critical", []), "open"))
        # ほかの依存は、照合できる引用があれば撤回する
        self.found = self.analyse("p0012", [])
        self.assertEqual(self.verify("p0013", ("requirements.txt", self.LOCK), decision="withdraw", confidence="tentative")["state"]["value"], "withdrawn")

    def test_reported_as_malicious_after_a_withdrawal(self):
        """検証の AI が誤検知にした依存が、後の照会で悪性と報告された部品と分かったら、未対応に戻す。人が受容の記録で誤検知と決めたものと、悪性でないものは、
        そのまま"""
        lock = ("requirements.txt", self.LOCK)
        self.assertEqual(self.verify("p0002", lock, decision="withdraw", confidence="tentative")["state"]["value"], "withdrawn")
        self.assertEqual(self.analyse("p0003", [])["state"]["value"], "withdrawn")
        path = os.path.join(paths.tmp_dir(self.env.deps, self.env.run_id), "intel-results.json")
        with open(path, encoding="utf-8") as handle:
            lookup = json.load(handle)
        lookup["packages"][0]["advisories"][0]["aliases"].append("MAL-2026-0001")
        self.env.write_intel(lookup)
        finding = self.analyse("p0004", [])
        self.assertEqual((finding["state"]["value"], severity.level_of(finding)), ("open", "critical"))
        chosen = {"kind": "false_positive", "reason": "r", "approver_role": "a", "expires": "2027-01-01", "fingerprint": finding["fingerprint"], "source_sha256": "c" * 64,
                  "confirmed_at": support.iso(support.START)}
        # 受容の期限が切れた後に検証の AI が撤回したものは、受容の記録が残っていても、人が決めた誤検知ではない
        for suppression, expected in ((chosen, ("update", "withdrawn")), (dict(chosen, kind="accepted"), ("transition", "open")), (None, ("transition", "open"))):
            with self.subTest(suppression=(suppression or {}).get("kind")):
                existing = dict(finding, suppression=suppression, state=dict(finding["state"], value="withdrawn"))
                op, merged = ledger._merge_redetected(existing, finding, ledger._Ingest(self.env.deps, self.env.ctx(), self.env.run_id, "p0005", "dependency-analyst"))
                self.assertEqual((op, merged["state"]["value"]), expected)

    def test_path_of_the_analyst_is_kept(self):
        """解釈の担当が示した経路は、検証の引用と取り替えない"""
        self.found = self.analyse("p0002", [{"path": "src/pay.py", "quote": self.CALL, "note": "影響する機能の呼び出し"}])
        finding = self.verify("p0003", ("src/pay.py", "import requests"))
        self.assertEqual(self.shape(finding), ("firm", "critical", [("src/pay.py", 5)]))
        self.assertEqual(finding["analysis"]["dataflow"][0]["note"], "影響する機能の呼び出し")


class DepsIngest(IngestBase):
    def test_advisory_finding_from_intel_results(self):
        self.env.write_target("requirements.txt", "requests==2.31.0\nflask==3.0.0\n")
        advisory = {
            "advisory_id": "GHSA-9wx4-h78v-vm56",
            "aliases": ["CVE-2024-35195"],
            "record_ids": ["GHSA-9wx4-h78v-vm56"],
            "detail_status": "ok",
            "cvss": [{"version": "3.1", "vector": "CVSS:3.1/AV:L/AC:H/PR:H/UI:R/S:U/C:H/I:H/A:N", "score": None, "source": "GHSA-9wx4-h78v-vm56", "fetched_at": "2026-11-23T00:00:00Z"}],
            "severity_label": {"level": "medium", "source": "GHSA-9wx4-h78v-vm56"},
            "cwe_ids": ["CWE-670"],
            "kev_status": "not_listed",
            "kev": None,
            "epss_status": "ok",
            "epss": {"score": 0.001, "percentile": 0.2, "date": "2026-11-22"},
            "fetched_at": "2026-11-23T00:00:00Z",
            "data_source": "osv",
        }
        self.env.write_intel(
            {"schema": "bb.intel-results/1", "packages": [{"ecosystem": "PyPI", "name": "requests", "version": "2.31.0", "status": "ok", "advisories": [advisory]}]}
        )
        packet = {"agent": "dependency-analyst", "area": "deps", "viewpoint_ids": ["VP-INC-FW-01"], "advisory_ids": ["GHSA-9wx4-h78v-vm56", "GHSA-none-none-none"]}
        item = support.item("VP-INC-FW-01", "requirements.txt", "requests==2.31.0", advisory_ids=["GHSA-9wx4-h78v-vm56"])
        unknown = support.item("VP-INC-FW-01", "requirements.txt", "flask==3.0.0", advisory_ids=["GHSA-none-none-none"])
        envelope = self.ingest(support.output_doc("p0004", [item, unknown], agent="dependency-analyst"), packet_id="p0004", packet=packet)
        self.assertEqual(envelope["data"]["rejected"], [{"index": 1, "reason": "advisory_unknown"}])
        finding = list(self.view()["findings"].values())[0]
        self.assertEqual(finding["area"], "deps")
        self.assertEqual(finding["location"]["package"], {"ecosystem": "PyPI", "name": "requests", "version": "2.31.0"})
        self.assertEqual((finding["severity"]["source"], finding["severity"]["level"], finding["severity"]["raised_by"]), ("advisory", "medium", ["epss"]))
        self.assertEqual(finding["source"]["cvss"][0]["note"], "未検算")
        self.assertIn("CWE-670", finding["class"]["cwe"])
        self.assertEqual(finding["detection"]["condition"]["kind"], "advisory")

    def test_listed_in_kev_from_the_lookup_to_the_level(self):
        """照会の結果の KEV の掲載が台帳に入り、重大度に効く。呼び出す所を照合できれば critical。呼び出しの記録が無くなった再検出は、確度が下がらなく
        ても high。KEV を確かめられなかった再検出では、前に確かめた掲載を残す（照会の失敗で、重大度を黙って下げない）。未掲載と分かったときと、CVE が
        無くて KEV の対象でないと分かったときは、残さない"""
        self.env.write_target("requirements.txt", "requests==2.31.0\n")
        self.env.write_target("src/pay.py", "import requests\n\n\ndef pay():\n    return requests.get(URL, verify=False)\n")
        detail = {"date_added": "2026-01-15", "due_date": "2026-02-05", "catalog_version": "2026.11.20"}
        flow = [{"path": "src/pay.py", "quote": "return requests.get(URL, verify=False)", "note": "影響する機能の呼び出し"}]
        rows = (
            ("listed", flow, True, "firm", "critical"), ("listed", [], True, "firm", "high"), ("unknown", flow, True, "firm", "critical"), ("unknown", [], True, "firm", "high"),
            ("not_listed", flow, False, "firm", "medium"), ("unknown", flow, None, "firm", "medium"),
            ("listed", flow, True, "firm", "critical"), ("not_applicable", flow, None, "firm", "medium"), ("unknown", flow, None, "firm", "medium"),
        )
        for number, (status, dataflow, listed, confidence, expected) in enumerate(rows, 4):
            with self.subTest(number=number, status=status, flow=bool(dataflow)):
                advisory = {
                    "advisory_id": "GHSA-9wx4-h78v-vm56", "aliases": ["CVE-2024-35195"], "record_ids": ["GHSA-9wx4-h78v-vm56"], "detail_status": "ok", "cvss": [],
                    "severity_label": {"level": "medium", "source": "GHSA-9wx4-h78v-vm56"}, "cwe_ids": [], "kev_status": status, "kev": detail if status == "listed" else None,
                    "epss_status": "missing", "epss": None, "fetched_at": "2026-11-23T00:00:00Z", "data_source": "osv",
                }
                self.env.write_intel({"schema": "bb.intel-results/1", "packages": [{"ecosystem": "PyPI", "name": "requests", "version": "2.31.0", "status": "ok", "advisories": [advisory]}]})
                packet = {"agent": "dependency-analyst", "area": "deps", "viewpoint_ids": ["VP-INC-FW-01"], "advisory_ids": ["GHSA-9wx4-h78v-vm56"]}
                item = support.item("VP-INC-FW-01", "requirements.txt", "requests==2.31.0", advisory_ids=["GHSA-9wx4-h78v-vm56"], dataflow=dataflow)
                name = "p%04d" % number
                self.ingest(support.output_doc(name, [item], agent="dependency-analyst"), packet_id=name, packet=packet)
                finding = list(self.view()["findings"].values())[0]
                self.assertEqual(((finding["source"]["kev"] or {}).get("listed"), finding["confidence"]["level"], severity.level_of(finding)), (listed, confidence, expected))
                self.assertEqual(severity.kev_unknown(finding), status == "unknown" and listed is None)
                self.assertEqual(finding["severity"]["level"], "medium")

    def test_compromised_entry_from_packet_packages(self):
        """既知の侵害版の一致（packet の packages の compromised の ID）も、照会の結果と同じく所在を照合して入れる"""
        self.env.write_target("package-lock.json", '{\n  "packages": {\n    "node_modules/evil-pkg": {"version": "1.0.1"}\n  }\n}\n')
        packet = {
            "schema": "bb.packet/1",
            "agent": "dependency-analyst",
            "area": "deps",
            "viewpoint_ids": ["VP-INC-SC-01"],
            "advisory_ids": ["CMP-001"],
            "packages": [{"ecosystem": "npm", "name": "evil-pkg", "version": "1.0.1", "advisories": [], "compromised": ["CMP-001"], "locations": [{"path": "package-lock.json", "line": 3}]}],
        }
        item = support.item("VP-INC-SC-01", "package-lock.json", '"node_modules/evil-pkg": {"version": "1.0.1"}', advisory_ids=["CMP-001"])
        self.ingest(support.output_doc("p0005", [item], agent="dependency-analyst"), packet_id="p0005", packet=packet)
        finding = list(self.view()["findings"].values())[0]
        self.assertEqual((finding["source"]["advisory_id"], finding["source"]["data_source"]), ("CMP-001", "compromised"))
        self.assertEqual(finding["severity"]["level"], "unrated")  # 照会元の区分が無い（低く付けない）
        self.assertEqual(finding["location"]["line_start"], 3)


    def test_advisory_that_matches_an_entry(self):
        """照会の結果の勧告が、既知の侵害版の一覧の項目に当たれば（照会の段の compromised）、一覧の版の外の版でも、悪性と報告された部品として
        追跡済み・critical にする。項目の ID は別名に残す。当たらない勧告は、版の一致だけなら推定のまま"""
        self.env.write_target("requirements.txt", "ultralytics==8.3.43\n")
        for number, (listed, expected) in enumerate(((None, ("tentative", "unrated", False)), ([], ("tentative", "unrated", False)), (["CMP-05"], ("firm", "critical", True))), 1):
            with self.subTest(listed=listed):
                advisory = {
                    "advisory_id": "PYSEC-2024-154", "aliases": [], "record_ids": ["PYSEC-2024-154"], "detail_status": "ok", "cvss": [], "severity_label": None,
                    "cwe_ids": [], "kev_status": "not_applicable", "kev": None, "epss_status": "missing", "epss": None, "fetched_at": "2026-11-23T00:00:00Z", "data_source": "osv",
                }
                if listed is not None:
                    advisory["compromised"] = listed
                self.env.write_intel({"schema": "bb.intel-results/1", "packages": [{"ecosystem": "PyPI", "name": "ultralytics", "version": "8.3.43", "status": "ok", "advisories": [advisory]}]})
                packet = {"agent": "dependency-analyst", "area": "deps", "viewpoint_ids": ["VP-INC-SC-01"], "advisory_ids": ["PYSEC-2024-154"]}
                item = support.item("VP-INC-SC-01", "requirements.txt", "ultralytics==8.3.43", advisory_ids=["PYSEC-2024-154"])
                name = "p%04d" % number
                self.ingest(support.output_doc(name, [item], agent="dependency-analyst"), packet_id=name, packet=packet)
                finding = list(self.view()["findings"].values())[0]
                self.assertEqual((severity.confidence_of(finding), severity.level_of(finding), severity.malicious(finding)), expected)
                self.assertEqual((finding["source"]["aliases"], finding["source"]["data_source"]), (listed or [], "osv"))


    def test_marks_are_not_cut(self):
        """別名が多くて切り詰めるときも、侵害版の一覧の項目の ID を残す。同じ ID を 2 回入れない"""
        many = ["CVE-2026-%04d" % number for number in range(70)]
        aliases = ledger._source_of({"advisory_id": "GHSA-2222-3333-4444", "aliases": many, "compromised": ["CMP-05"]})["aliases"]
        self.assertEqual((len(aliases), aliases[0]), (64, "CMP-05"))
        self.assertEqual(ledger._source_of({"advisory_id": "GHSA-2222-3333-4444", "aliases": ["CMP-05"], "compromised": ["CMP-05"]})["aliases"], ["CMP-05"])

    def test_marks_are_not_lost_by_a_failed_lookup(self):
        """侵害版の一覧を読めないか、勧告の詳細を取れなかった再検出では、前に確かめた悪性の報告（MAL- と、一覧の項目）を残す。照会できて、もう当たら
        ないと分かったときは、残さない。ほかの別名は、いつも新しい照会の結果にする"""
        self.env.write_target("requirements.txt", "ultralytics==8.3.43\n")
        full = {"aliases": ["GHSA-2222-3333-4444", "MAL-2024-1"], "compromised": ["CMP-05"]}
        rows = (
            (full, ["CMP-05", "GHSA-2222-3333-4444", "MAL-2024-1"], "critical"),
            ({"aliases": ["MAL-2024-1"], "compromised": None}, ["CMP-05", "MAL-2024-1"], "critical"),  # 一覧を読めない
            ({"aliases": [], "compromised": [], "detail_status": "unavailable"}, ["CMP-05", "MAL-2024-1"], "critical"),  # 詳細を取れない
            ({"aliases": ["CVE-2024-1"], "compromised": []}, ["CVE-2024-1"], "unrated"),  # 照会できて、当たらない
            (full, ["CMP-05", "GHSA-2222-3333-4444", "MAL-2024-1"], "critical"),
            ({"aliases": [], "compromised": [], "detail_status": "partial"}, ["CMP-05", "MAL-2024-1"], "critical"),
        )
        for number, (given, aliases, level) in enumerate(rows, 1):
            with self.subTest(number=number):
                advisory = dict({
                    "advisory_id": "PYSEC-2024-154", "record_ids": ["PYSEC-2024-154"], "detail_status": "ok", "cvss": [], "severity_label": None, "cwe_ids": [],
                    "kev_status": "not_applicable", "kev": None, "epss_status": "missing", "epss": None, "fetched_at": "2026-11-23T00:00:00Z", "data_source": "osv",
                }, **given)
                self.env.write_intel({"schema": "bb.intel-results/1", "packages": [{"ecosystem": "PyPI", "name": "ultralytics", "version": "8.3.43", "status": "ok", "advisories": [advisory]}]})
                packet = {"agent": "dependency-analyst", "area": "deps", "viewpoint_ids": ["VP-INC-SC-01"], "advisory_ids": ["PYSEC-2024-154"]}
                item = support.item("VP-INC-SC-01", "requirements.txt", "ultralytics==8.3.43", advisory_ids=["PYSEC-2024-154"])
                name = "p%04d" % number
                self.ingest(support.output_doc(name, [item], agent="dependency-analyst"), packet_id=name, packet=packet)
                finding = list(self.view()["findings"].values())[0]
                self.assertEqual((finding["source"]["aliases"], severity.level_of(finding)), (aliases, level))


class DepsVersions(IngestBase):
    """同じ部品の版が 2 つ以上あり、同じ勧告（か、侵害版の一覧の同じ項目）に当たるとき、版ごとに 1 件にする（1 件も落とさず、版を取り違えない）"""

    # 1 行目が {、2 行目が "packages" なので、下の記載は 3 行目から始まる
    TOP, NEST = '"node_modules/%s": {\n      "version": "%s"', '"node_modules/app/node_modules/%s": {\n      "version": "%s"'

    def read(self, number, packages, quotes, placed=True):
        """([(勧告の ID, 名前, 版, 行)], 取り込まなかった理由)。packages は (記載の形, 名前, 版)"""
        path = "%d/package-lock.json" % number
        self.env.write_target(path, '{\n  "packages": {\n%s\n  }\n}\n' % ",\n".join("    %s\n    }" % (form % (name, version)) for form, name, version in packages))
        advisory = {
            "advisory_id": "GHSA-2222-3333-4444", "aliases": [], "record_ids": ["GHSA-2222-3333-4444"], "detail_status": "ok", "cvss": [], "severity_label": None, "cwe_ids": [],
            "kev_status": "not_applicable", "kev": None, "epss_status": "missing", "epss": None, "fetched_at": "2026-11-23T00:00:00Z", "data_source": "osv", "compromised": [],
        }
        known = [{"ecosystem": "npm", "name": name, "version": version} for _form, name, version in packages]
        self.env.write_intel({"schema": "bb.intel-results/1", "packages": [dict(package, status="ok", advisories=[advisory]) for package in known]})
        listed = [dict(package, advisories=[], compromised=["CMP-001"], locations=[{"path": path, "line": 3 + 3 * index}] if placed else []) for index, package in enumerate(known)]
        ids = ["GHSA-2222-3333-4444", "CMP-001"]
        packet = {"agent": "dependency-analyst", "area": "deps", "viewpoint_ids": ["VP-INC-SC-01"], "advisory_ids": ids, "packages": listed}
        items = [support.item("VP-INC-SC-01", path, quote, advisory_ids=ids) for quote in quotes]
        name = "p%04d" % number
        envelope = self.ingest(support.output_doc(name, items, agent="dependency-analyst"), packet_id=name, packet=packet)
        found = [finding for finding in self.view()["findings"].values() if finding["location"]["path"] == path]
        return sorted(
            (finding["source"]["advisory_id"], finding["location"]["package"]["name"], finding["location"]["package"]["version"], finding["location"]["line_start"]) for finding in found
        ), [item["reason"] for item in envelope["data"]["rejected"]]

    def test_versions(self):
        top, nest = self.TOP, self.NEST
        two = [(top, "evil", "1.0.1"), (nest, "evil", "11.0.1")]
        both = [("evil", "1.0.1", 3), ("evil", "11.0.1", 6)]
        near = [(top, "evil", "1.0.1"), (nest, "evil", "1.0.1-beta.1")]
        same = [(top, "evil", "2.0.0"), (top, "evil-core", "2.0.0")]  # 1 つの勧告が、名前の違う 2 つの部品に当たる
        named = [(top, "evil", "2.0.0"), (top, "other", "2.0.0")]
        whole = "%s\n    },\n    %s" % (top % two[0][1:], nest % two[1][1:])
        rows = (
            ("版ごとに引用", two, [top % two[0][1:], nest % two[1][1:]], True, both, []),
            ("版ごとに引用（所在が無い）", two, [top % two[0][1:], nest % two[1][1:]], False, both, []),
            ("片方だけ引用", two, [nest % two[1][1:]], True, both[1:], []),
            ("2 つの版にまたがる引用", two, [whole], True, [("evil", "1.0.1", 3), ("evil", "11.0.1", 3)], []),
            ("所在が無く、2 つの版にまたがる引用", two, [whole], False, [], ["ambiguous_package"]),
            ("所在が無く、引用に版が無い", two, ['"node_modules/evil": {'], False, [], ["ambiguous_package"]),
            ("引用に版が無くても、所在で分かる", two, ['"node_modules/evil": {'], True, both[:1], []),
            ("ほかの版の一部に見える版（所在が無い）", near, [top % near[0][1:], nest % near[1][1:]], False, [("evil", "1.0.1", 3), ("evil", "1.0.1-beta.1", 6)], []),
            ("名前の違う 2 つの部品", same, [top % same[0][1:], top % same[1][1:]], True, [("evil", "2.0.0", 3), ("evil-core", "2.0.0", 6)], []),
            ("所在も版も無いが、名前で 1 つに決まる", named, ['"node_modules/other": {'], False, [("other", "2.0.0", 6)], []),
            ("同じ引用が 2 つの部品の所にある", same, ['"version": "2.0.0"\n    }'], True, [], ["ambiguous_package"]),
        )
        for number, (what, packages, quotes, placed, expected, rejected) in enumerate(rows, 1):
            with self.subTest(what=what):
                found, reasons = self.read(number, packages, quotes, placed)
                self.assertEqual(found, sorted((advisory,) + row for advisory in ("CMP-001", "GHSA-2222-3333-4444") for row in expected))
                self.assertEqual(reasons, rejected)

    def test_quote_of_a_version_that_is_not_affected(self):
        """当たる版が 1 つだけなら、引用がほかの版の記載でも、packet の所在の行を示す（当たらない版の行を、指摘の所在にしない）。引用に名前と版があれば、引用の
        行のまま"""
        body = '{\n  "packages": {\n    "node_modules/axios": {\n      "version": "1.7.0"\n    },\n    "node_modules/a/node_modules/axios": {\n      "version": "1.14.1",\n'
        body += '      "resolved": "https://registry.npmjs.org/axios/-/axios-1.14.1.tgz"\n    }\n  }\n}\n'
        self.env.write_target("package-lock.json", body)
        known = {"ecosystem": "npm", "name": "axios", "version": "1.14.1", "advisories": [], "compromised": ["CMP-09"], "locations": [{"path": "package-lock.json", "line": 6}]}
        packet = {"agent": "dependency-analyst", "area": "deps", "viewpoint_ids": ["VP-INC-SC-01"], "advisory_ids": ["CMP-09"], "packages": [known]}
        rows = (
            ('"node_modules/axios": {\n      "version": "1.7.0"', (6, 7)), ('"version": "1.14.1"', (6, 7)),  # 所在の行から、版の行まで
            ('"version": "1.14.1",\n      "resolved": "https://registry.npmjs.org/axios/-/axios-1.14.1.tgz"', (7, 8)), ('"node_modules/a/node_modules/axios": {', (6, 6)),
        )
        for number, (quote, lines) in enumerate(rows, 1):
            with self.subTest(quote=quote):
                name = "p%04d" % number
                item = support.item("VP-INC-SC-01", "package-lock.json", quote, advisory_ids=["CMP-09"])
                self.ingest(support.output_doc(name, [item], agent="dependency-analyst"), packet_id=name, packet=packet)
                (finding,) = self.view()["findings"].values()
                self.assertEqual((finding["location"]["package"]["version"], finding["location"]["line_start"], finding["location"]["line_end"]), ("1.14.1",) + lines)

    def test_versions_in_two_files(self):
        """別の lockfile にある別の版も、それぞれの版で残す（照会していない実行。packet の一覧との一致だけ）"""
        rows = (("a/requirements.txt", "8.3.41"), ("b/requirements.txt", "8.3.42"))
        packages, items = [], []
        for path, version in rows:
            self.env.write_target(path, "ultralytics==%s\n" % version)
            packages.append({"ecosystem": "PyPI", "name": "ultralytics", "version": version, "advisories": [], "compromised": ["CMP-05"], "locations": [{"path": path, "line": 1}]})
            items.append(support.item("VP-INC-SC-01", path, "ultralytics==%s" % version, advisory_ids=["CMP-05"]))
        packet = {"agent": "dependency-analyst", "area": "deps", "viewpoint_ids": ["VP-INC-SC-01"], "advisory_ids": ["CMP-05"], "packages": packages}
        self.ingest(support.output_doc("p0002", items, agent="dependency-analyst"), packet_id="p0002", packet=packet)
        self.assertEqual(sorted((finding["location"]["path"], finding["location"]["package"]["version"]) for finding in self.view()["findings"].values()), sorted(rows))


class RetestSelect(IngestBase):
    def test_b22_selection(self):
        findings = [
            support.make_finding(self.env, 1),
            support.make_finding(self.env, 2, state="accepted", suppression={"kind": "accepted", "reason": "r", "approver_role": "a", "expires": "2027-01-01", "fingerprint": "%064x" % 1002, "source_sha256": "c" * 64, "confirmed_at": support.iso(support.START)}),
            support.make_finding(self.env, 3, state="withdrawn"),
            support.make_finding(self.env, 4, state="fix_pending"),
        ]
        support.seed_ledger(self.env, findings)
        ids = [finding["finding_id"] for finding in findings] + ["BB-%s-0777" % self.env.key[:8]]
        self.env.start_run(support.RUN2, mode="retest", args={"finding_ids": ids})
        code, envelope = support.call_main(ledger.main, ["retest", "select", "--run", support.RUN2], self.env.deps)
        self.assertEqual(code, 0)
        self.assertEqual([item[-4:] for item in envelope["data"]["selected"]], ["0001", "0004"])
        self.assertEqual(sorted((item["finding_id"][-4:], item["reason"]) for item in envelope["data"]["excluded"]), [("0002", "accepted"), ("0003", "withdrawn"), ("0777", "unknown")])
        self.assertTrue(any("受容済み" in line for line in envelope["display"]))
        view = self.view()
        self.assertEqual(view["findings"][ids[0]]["state"]["value"], "fix_pending")
        self.assertEqual(view["findings"][ids[0]]["state"]["history"][-1]["by"], "retest_select")


class DispatchWiring(IngestBase):
    """bb.sh の表（entry/dispatch）から B20・B21・B22・B29 を呼ぶ。next の命令は診断区間の許可形（3.2）に全体一致する"""

    def test_through_dispatch(self):
        from entry import dispatch

        entry = "C:/plugins/anaguma/references/scripts/entry/bb.sh"
        fake_window = {"entry": entry, "capability": {"permission_mode": "auto"}}
        self.env.write_packet("p0001", PACKET)
        self.env.write_inbox("out-p0001.txt", "json ブロックが無い応答")
        with mock.patch.object(ledger.window, "find_window_by_run", return_value=("sid", fake_window, "ok")):
            code, envelope = support.call_main(lambda argv, deps: dispatch.main(argv, deps=deps), ["ledger", "ingest", "--run", self.env.run_id, "--inbox", "out-p0001.txt"], self.env.deps)
        self.assertEqual((code, envelope["data"]["status"]), (0, "invalid"))
        command = envelope["next"][0]["command"]
        self.assertTrue(command.startswith('bash "%s" ' % entry))
        rest = command[len('bash "%s" ' % entry):]
        self.assertEqual(dispatch.classify(rest.split(" "))[0], "B17")
        for argv in (["acceptance", "check", "--run", self.env.run_id], ["retest", "select", "--run", self.env.run_id], ["ledger", "nsm", "--run", self.env.run_id]):
            with self.subTest(argv=argv):
                code, envelope = support.call_main(lambda a, deps: dispatch.main(a, deps=deps), argv, self.env.deps)
                self.assertEqual((code, envelope["ok"]), (0, True))
        steps = [step["cmd"] for step in ledger.window.load_state(self.env.deps, self.env.run_id)["steps"]]
        self.assertEqual(steps, ["ledger ingest", "acceptance check", "retest select", "ledger nsm"])
        header = run_log.load(self.env.deps, self.env.ctx())["header"]
        self.assertEqual(header["permission_mode"]["canary"], "auto")
        self.assertEqual(header["harness_note"], run_log.HARNESS_NOTE)


class MaskText(unittest.TestCase):
    def test_known_forms_are_masked(self):
        long_token = token()
        aws = "AK" + "IA" + "Y" * 16
        password = "pass" + "word" + " = '" + "s" * 30 + "'"
        email = "user" + "@" + "example.com"
        card = "4111" + " 1111" * 3
        text = "a %s b %s c %s d %s e %s" % (long_token, aws, password, email, card)
        masked, found = ledger.mask_text(text)
        for value in (long_token, aws, "s" * 30, email, card):
            self.assertNotIn(value, masked)
        self.assertIn(long_token[:4], masked)  # 24 文字以上は先頭 4 文字と末尾 4 文字
        self.assertIn("［伏せた値: キー・20 文字］", masked)  # 24 文字未満は種別と長さ
        self.assertIn("［伏せた値: パスワード］", masked)  # パスワードは長さによらず全部
        self.assertIn("［個人情報: メールアドレス］", masked)
        self.assertIn("［カード番号: 末尾 1111］", masked)
        self.assertEqual(ledger.mask_text(masked)[0], masked)  # 伏せた後の文は伏せ直さない
        self.assertEqual(len(found), 5)
        self.assertEqual(ledger.mask_text("no secrets here")[1], [])

    def test_hidden_characters_are_removed(self):
        text = ledger._clean_text("a" + chr(0x202E) + "b" + chr(0x200B) + "c\x00d\nok", 100)
        self.assertEqual(text, "abcd\nok")


if __name__ == "__main__":
    unittest.main()
