"""報告書 2 ファイル（report/report_render.py。B28 `report render --run <R>`）の L1（AC-29・AC-16・AC-17・AC-42・AC-43・
AC-49・AC-50・INV-11・INV-13・INV-19・INV-50）。表は tables/ac29_report_render.json。

一時の対象・登録簿・台帳・実行記録・作業フォルダの材料を ledger_support.Env の上に作り、B28 を直接か dispatch 経由で呼ぶ。
全行で共通に確かめること（要約 50 行以内・総合判定の語なし・「該当なし」なし・7 部の順・固定文の逐語・要約にコードと所在なし・
ローカルの絶対パスなし・表は 5 列以内で、題名・所在・内容の列〔2 列目〕のほかは 1 セル 40 字以内・どの指摘の ID も該当箇所の表に
1 回だけ出る）は check_common が持つ。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import contextlib
import io
import json
import os
import re
import unittest
from unittest import mock

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

import git_marker  # noqa: E402
import ledger_support as support  # noqa: E402
import report_support as rsupport  # noqa: E402
from core import BBError, fixedtext, jsonio, knowledge, output, outputs, paths, registry, safe_io, window  # noqa: E402
from entry import dispatch  # noqa: E402
from ledger import ledger as ledger_mod  # noqa: E402
from ledger import severity  # noqa: E402
from report import mask, report_render, sections  # noqa: E402
from runlog import run_log  # noqa: E402
import scope as scope_common  # noqa: E402
from scope import consent as consent_mod  # noqa: E402
from scope import scope_guard  # noqa: E402

RUN = support.RUN
OTHER_RUN = support.RUN2
CUSTOMER_NAME = "株式会社テスト顧客"
ARGS = {
    "audit": {
        "mode": "audit", "non_interactive": False, "areas": ["static", "deps", "config"], "report_only": False, "scope_only": False,
        "finding_ids": [], "report_id": None, "need_target": False,
    },
    "retest": {
        "mode": "retest", "non_interactive": False, "areas": ["static", "deps", "config"], "report_only": False, "scope_only": False,
        "finding_ids": [], "report_id": None, "need_target": False,
    },
}
SECTIONS = ("# 診断の報告書（詳細）", "## 冒頭の注記", "## 1 要約", "## 2 実施概要", "## 3 指摘一覧", "## 4 指摘詳細", "## 5 網羅の状況", "## 6 撤回・受容", "## 7 付録")
SUMMARY_FT = ("FT-F2", "FT-R1", "FT-R2", "FT-C1", "FT-C2", "FT-C3")
DETAIL_FT = ("FT-F1", "FT-R1", "FT-R2", "FT-C1", "FT-C2", "FT-C3", "FT-D1", "FT-D2", "FT-D3", "FT-D4")
# 総合判定の語（固定文 FT-C1 の「安全の証明ではありません」や、IPA の資料名の「安全な〜」は判定の語ではない）
VERDICT = re.compile(r"PASS|(?<![A-Za-z])OK(?![A-Za-z])|問題な[しい]|問題は?ありません|安全(?:です|である|と判断|を確認|と評価|でした)|合格|総合判定")


def expand(text):
    """FT: は固定文の逐語、FTW: は未確認の項目名を差し込んだ FT-W"""
    if text.startswith("FT:"):
        return fixedtext.get(text[3:])
    if text.startswith("FTW:"):
        return consent_mod.warning_line(text[4:].split("・"))
    return text


def capture(main, argv, deps):
    """main を呼び、(終了コード, 封筒, 標準出力の最後の行)。差し替える標準出力は reconfigure を持つ TextIOWrapper"""
    raw = io.BytesIO()
    out = io.TextIOWrapper(raw, encoding="utf-8", newline="\n")
    with contextlib.redirect_stdout(out):
        code = main(argv, deps)
    out.flush()
    lines = raw.getvalue().decode("utf-8").splitlines()
    return code, (json.loads(lines[-1]) if lines else None), (lines[-1] if lines else "")


def via_dispatch(argv, deps):
    return dispatch.main(argv, deps=deps)


class Fixture(object):
    """表の input から一時の対象・登録簿・台帳・実行記録・作業フォルダの材料を作る"""

    def __init__(self, spec):
        self.spec = spec
        self.values = rsupport.canaries()
        self.viewpoints = dict((item.get("id"), item) for item in knowledge.items("viewpoints"))
        self.env = support.Env(asset_class=spec.get("asset", "self"))
        self.paths = []
        try:
            self._build()
        except Exception:
            self.env.close()
            raise

    def close(self):
        self.env.close()

    def finding_id(self, number):
        return "BB-%s-%04d" % (self.env.key[:8], number)

    def _build(self):
        env = self.env
        spec = self.spec
        mode = spec.get("mode", "audit")
        args = dict(ARGS[mode])
        args.update(spec.get("args") or {})
        env.start_run(RUN, mode=mode, args=args)
        state = window.load_state(env.deps, RUN)
        state["steps"] = [{"cmd": "session start", "at": support.iso(support.START)}]
        if spec.get("hook") == "confirmed":
            state["hook"] = {"status": "confirmed", "detail": None, "at": support.iso(support.START)}
        if spec.get("attended"):
            state["attended"] = {"value": spec["attended"], "reason": "試験"}
        window.save_state(env.deps, RUN, state)
        self._scope(state, spec.get("asset", "self"))
        findings = [self._finding(item) for item in spec.get("findings") or []]
        if findings:
            support.seed_ledger(env, findings)
        for event in spec.get("events") or []:
            self._event(event)
        for key, doc in sorted((spec.get("tmp") or {}).items()):
            self._tmp(key, doc)
        if spec.get("previous_report"):
            os.makedirs(os.path.join(env.target_dir, "reports", spec["previous_report"]))

    def _scope(self, state, asset):
        env = self.env
        customer = scope_guard.customer_block(CUSTOMER_NAME) if asset == "customer" else None
        doc = scope_guard.new_scope(env.deps, state, asset, customer=customer)
        registry.write_registered(env.deps, env.key, env.target_dir, "scope.json", "scope", doc, RUN, data_root=env.data_root, target_realpath=env.target)
        consent = self.spec.get("consent")
        if asset == "customer" and consent is not None:
            given = {
                "document_ref": "契約書 第 12 号",
                "customer_name": CUSTOMER_NAME,
                "document": None,
                "input_sha256": "0" * 64,
            }
            record = consent_mod.customer_record(env.deps, RUN, given, "access_admin", "full", set(consent.get("selected", [])))
            consent_mod.save_consent(env.deps, scope_common.location(env.deps, state), record, RUN)

    def _finding(self, item):
        env = self.env
        number = item["n"]
        fingerprint = "%064x" % (number + 5000)
        regression = None
        if item.get("regression"):
            given = item["regression"]
            regression = support.regression(
                given["result"],
                run_id=OTHER_RUN if given.get("run") == "other" else RUN,
                k=given.get("k"),
                n=given.get("n"),
                version_check=given.get("version_check", "verified"),
                range_=given.get("range", "staging"),
                confidence=given.get("confidence"),
                reasons=given.get("reasons"),
            )
            regression["static_outlook"] = given.get("static_outlook")
        suppression = None
        if item.get("suppression"):
            given = item["suppression"]
            suppression = {
                "kind": given["kind"],
                "reason": rsupport.build(given["reason"], self.values),
                "approver_role": "情報システム部の責任者",
                "expires": given.get("expires"),
                "fingerprint": fingerprint,
                "source_sha256": "0" * 64,
                "confirmed_at": support.iso(support.START),
            }
        finding = support.make_finding(
            env,
            number,
            state=item.get("state", "open"),
            regression=regression,
            confidence=item.get("confidence", "firm"),
            level=item.get("level", "high"),
            suppression=suppression,
            fingerprint=fingerprint,
        )
        finding["area"] = item.get("area", "static")
        viewpoint = item.get("viewpoint", "VP-ASW-01")
        finding["class"]["viewpoint_id"] = viewpoint
        finding["detection"]["class"] = viewpoint
        path = rsupport.build(item["path"], self.values) if item.get("path") else "src/a.py"
        self.paths.append(path)
        line = item.get("line", [number, number])
        finding["location"].update({"path": path, "line_start": line[0], "line_end": line[1]})
        finding["detection"]["location"].update({"path": path, "line_start": line[0], "line_end": line[1]})
        title = (self.viewpoints.get(viewpoint) or {}).get("title") or viewpoint
        finding["title"] = ("%s（%s）" % (title, path))[:300]
        package = item.get("package")
        if package:
            self._package(finding, item, package, path, title)
        if item.get("title"):
            finding["title"] = rsupport.build(item["title"], self.values)[:300]
        if item.get("rationale"):
            finding["analysis"] = {
                "agent": "static-reviewer", "packet_id": "p0001", "candidate_id": None,
                "rationale": rsupport.build(item["rationale"], self.values), "dataflow": [], "dataflow_unverified": 0, "quote_occurrences": 1,
            }
        if item.get("remediation"):
            finding["remediation"] = dict(
                (name, rsupport.build(item["remediation"].get(name, ""), self.values)) for name in ("diff", "root_fix", "mitigation", "regression_test")
            )
        if item.get("verification"):
            given = item["verification"]
            finding["verification"] = {
                "decision": given["decision"],
                "requested": given["decision"],
                "gates": dict((gate, "pass") for gate in ledger_mod.GATES),
                "confidence": "firm",
                "note": rsupport.build(given.get("note", ""), self.values),
                "evidence": [{"path": rel, "line_start": start, "line_end": end} for rel, start, end in given.get("evidence", [])],
                "evidence_unverified": 0,
                "at": support.iso(support.START),
                "run_id": RUN,
                "packet_id": "p0002",
            }
        if item.get("snippet") is not None:
            data = rsupport.build(item["snippet"], self.values).encode("utf-8")
            digest = jsonio.sha256_hex(data)
            target = ledger_mod.evidence_path(env.ctx(), finding["finding_id"], digest)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "wb") as handle:
                handle.write(data)
            finding["snippet"] = {"evidence_id": digest, "sha256": digest, "bytes": len(data)}
        return finding

    @staticmethod
    def _package(finding, item, package, path, title):
        name, version, advisory = package["name"], package["version"], package["advisory"]
        finding["location"].update(
            {"kind": "package", "symbol": "", "config_key": None, "package": {"ecosystem": package["ecosystem"], "name": name, "version": version}}
        )
        finding["detection"]["condition"] = {
            "kind": "advisory", "path": path, "ecosystem": package["ecosystem"], "name": name, "version": version, "advisory_id": advisory,
        }
        raised = (["kev"] if package.get("kev") else []) + (["epss"] if package.get("epss") is not None else [])
        finding["severity"] = {
            "level": item.get("level", "high"),
            "source": "advisory",
            "basis": {"base_risk": None, "exposure": None, "data_class": None, "row_id": None, "assumed_strict": [], "label_source": "GHSA"},
            "raised_by": raised,
        }
        finding["source"] = {
            "advisory_id": advisory,
            "aliases": list(package.get("aliases", [])),
            "withdrawn": False,
            "cvss": [
                {"version": cvss.get("version"), "vector": cvss["vector"], "score": cvss.get("score"), "source": cvss.get("source"),
                 "fetched_at": "2026-11-22T00:00:00Z", "note": severity.CVSS_NOTE}
                for cvss in package.get("cvss", [])
            ],
            "kev": {"listed": True, "date_added": "2026-01-15", "due_date": "2026-02-05", "catalog_version": "2026.11.20"} if package.get("kev") else None,
            "epss": {"score": package["epss"], "percentile": 0.999, "date": "2026-11-21"} if package.get("epss") is not None else None,
            "fetched_at": "2026-11-22T00:00:00Z",
            "data_source": "osv",
        }
        finding["title"] = ("%s（%s）: %s %s（%s）" % (title, path, name, version, advisory))[:300]

    def _event(self, event):
        env = self.env
        ctx = env.ctx()
        name = event["name"]
        if name == "probe_capability":
            run_log.append_capability(env.deps, ctx, permission_witness=event.get("witness"))
            return
        fields = dict((key, value) for key, value in event.items() if key != "name")
        if name == "ledger_ingest":
            if "coverage_all" in fields:
                # この版の audit の観点の全部に同じ結果（網羅が「完了」になる形）
                result = fields.pop("coverage_all")
                fields["coverage"] = [
                    [vid, result, None]
                    for vid, item in sorted(self.viewpoints.items())
                    if item.get("release") == "0.1.0" and item.get("coverage_scope") == "audit"
                ]
            fields["coverage"] = [{"viewpoint_id": vid, "result": result, "reason": reason} for vid, result, reason in fields["coverage"]]
            fields.setdefault("status", "ok")
        if name == "retest_selected":
            fields["finding_ids"] = [self.finding_id(number) for number in fields["finding_ids"]]
            fields.setdefault("excluded", [])
            fields.setdefault("scope", "ids")
        run_log.append_event(env.deps, ctx, name, fields)

    def _tmp(self, key, doc):
        name, schema_name = report_render.TMP_DOCS[key]
        body = dict(doc)
        if key == "inventory":
            body = self._inventory(body)
        if key == "intel_results":
            body.setdefault("sources", {})
            body.setdefault("reasons", [])
        if key == "work":
            body.setdefault("packets", [])
        body.update({"schema": schema_name, "run_id": RUN})
        with open(os.path.join(paths.tmp_dir(self.env.deps, RUN), name), "w", encoding="utf-8") as handle:
            json.dump(body, handle, ensure_ascii=False)

    @staticmethod
    def _inventory(body):
        attention = body.get("attention", [])
        by_kind = {}
        for item in attention:
            by_kind[item["kind"]] = by_kind.get(item["kind"], 0) + 1
        return {
            "complete": body.get("complete", True),
            "limit": None,
            "counts": {
                "files": 10, "read": 9, "scanned": 8, "bytes_read": 1000, "not_read": 1, "candidates": 3, "attention": len(attention),
                "attention_by_kind": by_kind, "links": 0, "skipped_dirs": 0, "lockfiles": 1, "config_files": 0, "claude_ide": 0,
                "suppression_files": 0, "suppression_inline": 0,
            },
            "attention": attention,
            "suppressions": body.get("suppressions", {"files": [], "inline": []}),
            "out_of_release_scope": body.get("out_of_release_scope", {"seed_language": {}, "lockfile_format": 0}),
            "languages": body.get("languages", []),
            "language_counts": {"python": 8},
            "skipped": [],
            "reasons": [],
        }


def read_reports(envelope):
    with open(envelope["data"]["summary_path"], "rb") as handle:
        summary = handle.read()
    with open(envelope["data"]["detail_path"], "rb") as handle:
        detail = handle.read()
    return summary, detail


class RenderTable(unittest.TestCase):
    def tearDown(self):
        output.configure(sanitizer=None)

    def check_common(self, fixture, envelope, summary_bytes, detail_bytes):
        env = fixture.env
        for name, data in (("summary", summary_bytes), ("detail", detail_bytes)):
            self.assertFalse(data.startswith(b"\xef\xbb\xbf"), name + ": BOM なし")
            self.assertNotIn(b"\r", data, name + ": LF だけ")
        summary = summary_bytes.decode("utf-8")
        detail = detail_bytes.decode("utf-8")
        self.assertLessEqual(summary.count("\n"), report_render.SUMMARY_MAX_LINES, "要約は 50 行以内")
        self.assertNotIn("```", summary, "要約にコードを入れない")
        for path in fixture.paths:
            self.assertNotIn(path, summary, "要約に所在を入れない")
        self.assertNotIn("src/", summary)
        for name, text in (("summary", summary), ("detail", detail)):
            outside, _inside = rsupport.split_fences(text)
            self.assertIsNone(VERDICT.search(outside), name + ": 総合判定の語")
            self.assertNotIn("該当なし", outside, name)
            for base in (env.tmp, safe_io.to_slash(env.tmp)):
                self.assertNotIn(base, text, name + ": ローカルの絶対パス")
            self.assertNotIn(report_render.MASKED_SLOT, text)
            for line in outside.split("\n"):
                if line.startswith("|"):
                    cells = rsupport.table_cells(line)
                    self.assertLessEqual(len(cells), 5, line)
                    # 題名・所在・内容の列（2 列目）は省略しない
                    for cell in cells[:1] + cells[2:]:
                        self.assertLessEqual(len(cell), mask.CELL_MAX_CHARS, line)
        positions = []
        lines = detail.split("\n")
        for heading in SECTIONS:
            self.assertIn(heading, lines, heading)
            positions.append(lines.index(heading))
        self.assertEqual(positions, sorted(positions), "7 部の順")
        for ft in SUMMARY_FT:
            self.assertIn(fixedtext.get(ft), summary, ft)
        for ft in DETAIL_FT:
            self.assertIn(fixedtext.get(ft), detail, ft)
        listed = [item for item in fixture.spec.get("findings") or [] if item.get("state", "open") in ("open", "fix_pending", "fixed")]
        for item in listed:
            # どの指摘も、いずれか 1 つの該当箇所の表に 1 回だけ出る（集約で消えない・重ねて書かない）
            rows = detail[detail.index("\n## 4 指摘詳細") : detail.index("\n## 5 網羅の状況")]
            self.assertEqual(rows.count("\n| %s |" % fixture.finding_id(item["n"])), 1, item)
        if listed:
            self.assertIn(fixedtext.get("FT-E1"), detail)
            self.assertIn(fixedtext.get("FT-E2"), detail)
            self.assertIn("| 資産の区分 |", detail)
            self.assertIn("| 確度 |", detail)
            facts = envelope["data"]["facts"]
            self.assertEqual(facts["findings"], len(listed))
            self.assertEqual(len(re.findall(r"(?m)^### 指摘 [0-9]+ ", detail)), facts["groups"])
            self.assertEqual(len(re.findall(r"(?m)^##### [0-9]+-[0-9]+ ", detail)), facts["spots"])
        self.assertEqual(envelope["data"]["masked"], mask.count_markers(summary) + mask.count_markers(detail))
        return summary, detail

    def test_ac29_rows(self):
        table = support.load_table("ac29_report_render.json")
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                fixture = Fixture(row["input"])
                try:
                    self._check_row(row, fixture)
                finally:
                    fixture.close()

    def _check_row(self, row, fixture):
        argv = ["report", "render", "--run", RUN]
        main = via_dispatch if row.get("via") == "dispatch" else report_render.main
        code, envelope, line = capture(main, argv, fixture.env.deps)
        self.assertEqual((code, envelope["exit"], envelope["cmd"]), (0, 0, "report render"), envelope)
        summary_bytes, detail_bytes = read_reports(envelope)
        summary, detail = self.check_common(fixture, envelope, summary_bytes, detail_bytes)
        expect = row["expect"]
        display = "\n".join(envelope["display"])
        if "next" in expect:
            self.assertEqual(len(envelope["next"]), 1)
            self.assertTrue(envelope["next"][0]["command"].endswith(expect["next"] + " --run " + RUN), envelope["next"])
        for piece in expect.get("summary_has", []):
            self.assertIn(expand(piece), summary, piece)
        for piece in expect.get("summary_lacks", []):
            self.assertNotIn(expand(piece), summary, piece)
        for piece in expect.get("detail_has", []):
            self.assertIn(expand(piece), detail, piece)
        for piece in expect.get("detail_lacks", []):
            self.assertNotIn(expand(piece), detail, piece)
        for piece in expect.get("display_has", []):
            self.assertIn(expand(piece), display, piece)
        for ft in expect.get("detail_ft", []):
            self.assertIn(fixedtext.get(ft), detail, ft)
        for ft in expect.get("detail_ft_absent", []):
            self.assertNotIn(fixedtext.get(ft), detail, ft)
        for piece, count in (expect.get("detail_count") or {}).items():
            self.assertEqual(detail.count(piece), count, piece)
        for ref in expect.get("canaries_absent", []):
            value = rsupport.value_of(ref, fixture.values)
            for name, text in (("summary", summary), ("detail", detail), ("envelope", line)):
                self.assertNotIn(value, text, "%s: %r" % (name, ref))
        if "masked_min" in expect:
            self.assertGreaterEqual(envelope["data"]["masked"], expect["masked_min"])
        outside, inside = rsupport.split_fences(detail)
        for piece in expect.get("html_only_in_fence", []):
            self.assertNotIn(piece, outside, piece)
            self.assertNotIn(piece, summary, piece)
        for piece in expect.get("fence_has", []):
            self.assertIn(piece, inside, piece)


class RenderRecords(unittest.TestCase):
    def tearDown(self):
        output.configure(sanitizer=None)

    def render(self, env, run_id=RUN):
        code, envelope, _line = capture(report_render.main, ["report", "render", "--run", run_id], env.deps)
        self.assertEqual((code, envelope["exit"]), (0, 0), envelope)
        return envelope

    def test_place_and_file_names(self):
        """置き場所は成果物の置き場所の yyyyMMdd_reports/（試験の対象はリポジトリでないのでホーム側）。実行 ID との対応を記録する"""
        fixture = Fixture({"asset": "self", "findings": [{"n": 1}]})
        try:
            env = fixture.env
            envelope = self.render(env)
            place = outputs.resolve(env.deps, env.key, env.target)
            folder = safe_io.to_slash(place.path("20261123_reports"))
            self.assertEqual(envelope["data"]["report_dir"], folder)
            self.assertEqual(envelope["data"]["html_path"], folder + "/Report_target_20261123.html")
            self.assertEqual(envelope["data"]["summary_path"], folder + "/summary.md")
            self.assertEqual(envelope["data"]["detail_path"], folder + "/detail.md")
            record = outputs.load_report(env.target_dir, RUN)
            self.assertEqual((record["dir"], record["ledger_seq"], record["sha256"]), (folder, envelope["data"]["ledger_rows"], envelope["data"]["sha256"]))
            self.assertFalse(os.path.exists(os.path.join(env.target_dir, outputs.LEGACY_REPORTS_DIR)))
        finally:
            fixture.close()

    def test_same_run_rewrites_and_next_run_is_numbered(self):
        """同じ実行でもう一度作れば同じ名前に書き直し、同じ日の次の実行は番号を付けて前の報告書を残す"""
        fixture = Fixture({"asset": "self", "findings": [{"n": 1}]})
        try:
            env = fixture.env
            first = self.render(env)
            again = self.render(env)
            self.assertEqual(again["data"]["detail_path"], first["data"]["detail_path"])
            with open(first["data"]["detail_path"], "rb") as handle:
                kept = handle.read()
            env.start_run(OTHER_RUN, mode="audit", args=dict(ARGS["audit"]))
            second = self.render(env, OTHER_RUN)
            self.assertEqual(second["data"]["report_dir"], first["data"]["report_dir"])
            names = [os.path.basename(second["data"][key]) for key in ("html_path", "summary_path", "detail_path")]
            self.assertEqual(names, ["Report_target_20261123_2.html", "summary_2.md", "detail_2.md"])
            with open(first["data"]["detail_path"], "rb") as handle:
                self.assertEqual(handle.read(), kept)
            # 前回の報告書は、実行 ID と置き場所のフォルダとファイルの名前で示す（ローカルの絶対パスは出さない）
            self.assertEqual(second["data"]["previous_report"], RUN)
            with open(second["data"]["detail_path"], "r", encoding="utf-8") as handle:
                self.assertIn("- 前回の報告書: %s（20261123\\_reports/Report\\_target\\_20261123.html）" % RUN, handle.read())
        finally:
            fixture.close()

    def test_home_side_reason_is_shown(self):
        """対象がリポジトリなのに置けないときは、ホーム側に書き、理由を画面に出す"""
        fixture = Fixture({"asset": "self", "findings": [{"n": 1}]})
        try:
            env = fixture.env
            git_marker.make(env.target)
            with open(os.path.join(env.target, ".agent"), "w", encoding="utf-8") as handle:
                handle.write("file")
            envelope = self.render(env)
            self.assertIn(outputs.FALLBACK_LABELS[outputs.REASON_UNUSABLE], envelope["display"])
            self.assertFalse(safe_io.is_within(envelope["data"]["report_dir"], env.target))
        finally:
            fixture.close()

    def test_event_and_file_hashes(self):
        """書いた 3 ファイルのハッシュを実行記録の report_rendered に残す（台帳は変えない）"""
        fixture = Fixture({"asset": "self", "findings": [{"n": 1}]})
        try:
            env = fixture.env
            rows_before = ledger_mod.load(env.deps, env.ctx())["count"]
            code, envelope, _line = capture(report_render.main, ["report", "render", "--run", RUN], env.deps)
            self.assertEqual(code, 0)
            summary, detail = read_reports(envelope)
            with open(envelope["data"]["html_path"], "rb") as handle:
                page = handle.read()
            loaded = run_log.load(env.deps, env.ctx())
            events = [event for event in loaded["events"] if event.get("name") == report_render.EVENT_NAME]
            self.assertEqual(len(events), 1)
            self.assertEqual(events[0]["summary_sha256"], jsonio.sha256_hex(summary))
            self.assertEqual(events[0]["detail_sha256"], jsonio.sha256_hex(detail))
            self.assertEqual(events[0]["html_sha256"], jsonio.sha256_hex(page))
            digests = {"html": jsonio.sha256_hex(page), "summary": jsonio.sha256_hex(summary), "detail": jsonio.sha256_hex(detail)}
            self.assertEqual(envelope["data"]["sha256"], digests)
            self.assertEqual(ledger_mod.load(env.deps, env.ctx())["count"], rows_before)
            self.assertTrue(envelope["data"]["summary_path"].endswith("_reports/summary.md"))
            self.assertIn("HTML: " + envelope["data"]["html_path"], envelope["display"])
            self.assertIn("要約: " + envelope["data"]["summary_path"], envelope["display"])
        finally:
            fixture.close()

    def test_broken_ledger_chain_is_uncheckable(self):
        """台帳の連鎖が登録簿と一致しなければ検査不能（終了コード 12）で、報告書を書かない（INV-50）"""
        fixture = Fixture({"asset": "self", "findings": [{"n": 1}, {"n": 2}]})
        try:
            env = fixture.env
            with open(env.ledger_path(), "rb") as handle:
                data = handle.read()
            with open(env.ledger_path(), "wb") as handle:
                handle.write(data.replace(b'"seq":2', b'"seq":3', 1))
            code, envelope, _line = capture(via_dispatch, ["report", "render", "--run", RUN], env.deps)
            self.assertEqual((code, envelope["exit"]), (12, 12))
            self.assertFalse(outputs.has_report(env.target_dir, RUN))
            self.assertIsNone(outputs.load_record(env.deps, env.key))
        finally:
            fixture.close()

    def test_usage_error(self):
        with self.assertRaises(BBError) as caught:
            report_render.main(["report", "render", "--run", "not-a-run"], None)
        self.assertEqual(caught.exception.exit_code, 2)

    def test_finalize_masks_residual_and_fills_count(self):
        """書く前の最後の走査: 伏せ残しがあれば文書の全体を伏せ、伏せた印の数を差し込む（INV-11）"""
        values = rsupport.canaries()
        summary = "# 要約\n- 連絡先 " + values["email"] + "\n"
        detail = "# 詳細\n- 伏せた値 " + report_render.MASKED_SLOT + " 件\n- token = " + values["github"] + "\n"
        summary_out, detail_out, count, residual = report_render.finalize(summary, detail)
        self.assertNotIn(values["email"], summary_out)
        self.assertNotIn(values["github"], detail_out)
        self.assertEqual(residual, 2)
        self.assertEqual(count, 2)
        self.assertIn("- 伏せた値 2 件", detail_out)
        self.assertEqual(report_render.finalize(summary_out, detail_out)[3], 0)


class CompromisedListNote(unittest.TestCase):
    """既知の侵害版の一覧の件数の注記: 依存を診断した実行で、一覧が 0 件のときだけ、0 件の意味（侵害版が無いことを意味しない）を
    実施概要に添える。項目がある一覧（配布物は持ち主の判定で「使う」となった項目を持つ）と、件数を読めないときは添えない"""

    def tearDown(self):
        output.configure(sanitizer=None)

    def detail_with_count(self, count):
        fixture = Fixture({"asset": "self", "findings": [{"n": 1}]})
        try:
            with mock.patch.object(report_render, "_compromised_count", return_value=count) as patched:
                code, envelope, _line = capture(report_render.main, ["report", "render", "--run", RUN], fixture.env.deps)
            self.assertEqual(patched.call_count, 1)
            self.assertEqual((code, envelope["exit"]), (0, 0), envelope)
            return read_reports(envelope)[1].decode("utf-8")
        finally:
            fixture.close()

    def test_note_only_when_empty(self):
        note = "- " + sections.COMPROMISED_EMPTY_NOTE
        self.assertIn(note, self.detail_with_count(0).split("\n"))
        for count in (5, None):
            with self.subTest(count=count):
                self.assertNotIn(note, self.detail_with_count(count))


if __name__ == "__main__":
    unittest.main()
