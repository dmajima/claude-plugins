# L2: 外部照会の故障（AC-19・AC-20・INV-12・13。08-impl-contracts の 7.2・7.4、09-phase3-plan の 1 章）
# - 依存の記録（requirements.txt）を持つ対象で、audit（areas=deps）を流れ（l2lib.Flow）で通す: lockfile（B18）→ 承認（照会して実行）→
#   照会（B19。Deps.http_fetch は合成のスナップショット stubs/snapshot_fetch.py）→ 依存の packet → 台帳（B20）→ 報告書（B28）
# - 表 tables/ac19_l2_intel_failures.json: 故障 6 種（タイムアウト・429・5xx・不正 JSON・ページング途中の失敗・遮断）× 全部・一部
# - 期待: 診断は止まらず、照会の封筒・報告書・台帳の件数が一致する（判定不能のパッケージの数・指摘の数）。「該当なし」「解消」を
#   出さない: 照会に失敗した依存は「判定不能（照会の失敗）」と 3 要素で出し、依存の段の観点を「異常なし」にしない。
#   KEV を確かめられない勧告は「未掲載とは限りません」
# - 故障なしの通し: 送るのは公開パッケージの名前・版・エコシステムと公開の ID だけで、宛先は固定の 3 つ。非公開の依存
#   （git・ファイル・ローカルのパス）は照会しない
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import re
import unittest
import urllib.parse

HERE = os.path.dirname(os.path.realpath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import l2lib  # noqa: E402
import tree_testlib as tl  # noqa: E402
from core import safe_io  # noqa: E402
from fixtures import build_repos  # noqa: E402
from intel import intel_net  # noqa: E402
from ledger import coverage  # noqa: E402
from ledger import ledger as ledger_mod  # noqa: E402
from stubs import snapshot_fetch  # noqa: E402

TABLE = "ac19_l2_intel_failures.json"
PUBLIC = {"bb-fixture-web": "1.2.0", "bb-fixture-yaml": "3.1.0", "bb-fixture-safe": "2.0.0"}
PRIVATE_LINES = ("bb-private-lib @ git+https://git.example.invalid/team/lib.git", "-e ./local-lib",
                 "bb-file-lib @ file:///opt/wheels/bb_file_lib-1.0-py3-none-any.whl")
HOSTS = {"api.osv.dev", "www.cisa.gov", "api.first.org"}
COVERAGE_ROW = re.compile(r"^\| (VP-[A-Z0-9-]+) \| .*? \| ([^|]+?) \| ([^|]+?) \|$")
FAILED_ROW = "| 照会に失敗した依存 | %d 件 | 判定不能（照会の失敗） |"
FAILED_LINE = "- 照会に失敗した依存: %d 件（判定不能）"
FAILED_IMPACT = "  - 影響: %d 件のパッケージの照会に失敗し、勧告の有無を判定できていません"
KEV_UNKNOWN = "KEV: 掲載を確かめられませんでした（未掲載とは限りません）"


def deps_agent(flow, packet, doc):
    """依存の packet: 勧告のあるパッケージごとに指摘（観点は VP-INC-FW-01。ほかの観点は clean）。検証は confirm"""
    if doc.get("output_schema") == "bb.verifier-output/1" or doc.get("area") == "verify":
        return l2lib.agent_response(l2lib.verifier_output(doc))
    items = []
    if doc.get("area") == "deps":
        viewpoint = "VP-INC-FW-01" if "VP-INC-FW-01" in doc.get("viewpoint_ids", []) else doc["viewpoint_ids"][0]
        for package in doc.get("packages", []):
            ids = [advisory["advisory_id"] for advisory in package.get("advisories", [])]
            if ids:
                line = "%s==%s" % (package["name"], package["version"])
                items.append(l2lib.finding_item(viewpoint, "requirements.txt", line, advisory_ids=ids,
                                                rationale="照会の勧告がある版を使っている（合成）"))
    return l2lib.agent_response(l2lib.clean_output(doc, items))


def deps_only_viewpoints():
    """依存の段だけで判定する 0.1.0 の観点（網羅の表の行で「異常なし」にしないことを確かめる）"""
    return sorted(vid for vid, item in ledger_mod.viewpoint_table().items()
                  if item.get("areas") == ["deps"] and item.get("release") == "0.1.0" and item.get("coverage_scope") == "audit")


def rules_of(given):
    out = []
    for rule in given["rules"]:
        rule = dict(rule)
        if rule["target"].startswith("vuln:"):
            rule["target"] = intel_net.OSV_VULN_URL_PREFIX + rule["target"][5:]
        out.append(rule)
    return out


def read(path):
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


class IntelChecks(object):
    def run_audit(self, fetch, extra=None):
        flow = l2lib.Flow(mode="audit", hook=None, http_fetch=fetch, agent=deps_agent, clock=l2lib.FastClock(),
                          answers={"approval": "run_with_intel"})
        target = flow.build_target("before", extra=extra or dict(build_repos.DEPS_FILES))
        flow.args = '"%s" areas=deps' % safe_io.to_slash(target)
        flow.run()
        self.assertTrue(flow.finished)
        self.assertEqual(flow.last_envelope("session end")["exit"], 0, flow.last_envelope("session end")["display"])
        return flow

    def reports(self, flow):
        found = flow.own_texts()
        self.assertEqual(sorted(found), ["detail", "html", "summary"])
        return found["summary"], found["detail"]

    def assert_counts_match(self, flow, detail):
        """報告書の指摘の数と台帳の指摘の数が同じで、台帳の指摘がすべて詳細に出る"""
        findings = flow.findings()
        rendered = flow.last_envelope("report render")
        head = [line for line in rendered["display"] if line.startswith("指摘 ")]
        self.assertEqual(len(head), 1, rendered["display"])
        self.assertIn("（指摘 ID %d 件。" % len(findings), head[0])
        facts = rendered["data"]["facts"]
        self.assertTrue(head[0].startswith("指摘 %d 件・該当箇所 %d か所" % (facts["groups"], facts["spots"])), head[0])
        self.assertEqual(facts["findings"], len(findings))
        for finding_id, finding in findings.items():
            self.assertIn(finding_id, detail)
            self.assertNotEqual(finding["state"]["value"], "resolved", "照会の結果で「解消」にしました")


class IntelFailures(IntelChecks, unittest.TestCase):
    def test_ac19_failure_rows(self):
        guarded = deps_only_viewpoints()
        self.assertGreater(len(guarded), 0)
        for row in tl.load_table(TABLE):
            with self.subTest(id=row["id"]):
                self._row(row, guarded)

    def _row(self, row, guarded):
        given = row["input"]
        expect = row["expect"]
        fetch = snapshot_fetch.SnapshotFetch("intel", failures=rules_of(given), page_per_query=given.get("page_per_query"),
                                             page_per_batch=given.get("page_per_batch"))
        flow = self.run_audit(fetch)
        try:
            queries = flow.envelopes("intel query")
            self.assertEqual(len(queries), 1)
            query = queries[0]
            self.assertEqual(query["exit"], 0, query["display"])
            counts = query["data"]["counts"]
            undetermined = expect["undetermined"]
            self.assertEqual(query["data"]["lookup_failed"], undetermined, query["display"])
            self.assertEqual(counts["failed"] + counts["partial"], undetermined)
            if undetermined:
                self.assertIn("LOOKUP_FAILED", query["reasons"])
                self.assertIn("%d 件のパッケージが判定不能で、『該当なし』ではありません" % undetermined, query["display"])
            if expect.get("kev_unknown"):
                self.assertEqual(counts["kev_unknown"], expect["kev_unknown"])
                self.assertIn("%d 件の勧告は KEV の掲載を確かめられず、『未掲載』ではありません" % expect["kev_unknown"], query["display"])
            summary, detail = self.reports(flow)
            if undetermined:
                self.assertIn(FAILED_ROW % undetermined, summary)
                self.assertIn(FAILED_ROW % undetermined, detail)
                lines = detail.splitlines()
                index = lines.index(FAILED_LINE % undetermined)
                block = lines[index + 1:index + 4]
                self.assertEqual([line.split(":", 1)[0] for line in block], ["  - 何が起きたか", "  - 影響", "  - 次の手段"], block)
                self.assertEqual(block[1], FAILED_IMPACT % undetermined)
            else:
                self.assertNotIn("照会に失敗した依存", summary + detail)
            if expect.get("kev_unknown"):
                self.assertIn(KEV_UNKNOWN, detail)
            self.assert_counts_match(flow, detail)
            if undetermined:
                # 照会に失敗した依存が残るとき、依存の段の観点を「異常なし」にしない（行の最後に確かめる）
                wrong = [line for line in detail.splitlines()
                         if COVERAGE_ROW.match(line) and COVERAGE_ROW.match(line).group(1) in guarded and COVERAGE_ROW.match(line).group(2).strip() == coverage.LABELS["clean"]]
                self.assertEqual(wrong, [], "照会の失敗が残るのに、依存の段の観点が「異常なし」")
        finally:
            flow.close()


class IntelSnapshot(IntelChecks, unittest.TestCase):
    def test_ac19_snapshot_through(self):
        requirements = build_repos.DEPS_FILES["requirements.txt"] + "\n".join(PRIVATE_LINES) + "\n"
        fetch = snapshot_fetch.SnapshotFetch("intel")
        flow = self.run_audit(fetch, extra={"requirements.txt": requirements})
        try:
            lockfiles = flow.last_envelope("intel lockfiles")
            self.assertIn("照会の対象 %d 件" % len(PUBLIC), lockfiles["display"][0])
            self.assertNotIn("照会しない 0 件", lockfiles["display"][0], "非公開の依存を照会の対象から外していません")
            query = flow.last_envelope("intel query")
            self.assertEqual((query["exit"], query["data"]["lookup_failed"]), (0, 0))
            # 送ったもの: 公開パッケージの名前・版・エコシステムと公開の ID だけ。宛先は固定
            for call in fetch.calls:
                host = urllib.parse.urlsplit(call["url"]).hostname
                self.assertIn(host, HOSTS, call["url"])
                if call["target"] == "querybatch":
                    self.assertEqual(call["method"], "POST")
                    doc = json.loads(call["body"].decode("utf-8"))
                    for item in doc["queries"]:
                        self.assertLessEqual(set(item), {"package", "version", "page_token"})
                        self.assertEqual(set(item["package"]), {"name", "ecosystem"})
                        self.assertEqual(item["package"]["ecosystem"], "PyPI")
                        self.assertEqual(PUBLIC.get(item["package"]["name"]), item["version"])
                else:
                    self.assertEqual(call["method"], "GET")
                    self.assertIsNone(call["body"])
            sent = fetch.sent_text()
            for word in ("bb-private-lib", "local-lib", "bb-file-lib", "git.example.invalid", "requirements.txt",
                         safe_io.to_slash(flow.target), os.path.basename(flow.target)):
                self.assertNotIn(word, sent)
            summary, detail = self.reports(flow)
            deps = [f for f in flow.findings().values() if f.get("area") == "deps"]
            advisories = query["data"]["counts"]["advisories"]
            self.assertGreater(advisories, 0)
            self.assertEqual(len(deps), advisories, "照会の勧告の数と台帳の依存の指摘の数が違います")
            self.assert_counts_match(flow, detail)
            self.assertNotIn("照会に失敗した依存", summary + detail)
        finally:
            flow.close()


if __name__ == "__main__":
    unittest.main()
