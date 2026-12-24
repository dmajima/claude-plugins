"""報告書 2 ファイル（report/report_render.py。B28 `report render --run <R>`）の L1（AC-29・AC-16・AC-17・AC-42・AC-43・
AC-49・AC-50・INV-11・INV-13・INV-19・INV-50）。表は tables/ac29_report_render.json。

一時の対象・登録簿・台帳・実行記録・作業フォルダの材料を ledger_support.Env の上に作り、B28 を直接か dispatch 経由で呼ぶ。
全行で共通に確かめること（要約 50 行以内・総合判定の語なし・「該当なし」なし・章と節の順・固定文の逐語・要約にコードと所在なし・
ローカルの絶対パスなし・表は 5 列以内で、題名・所在・値の列〔UNCUT_COLUMNS〕のほかは 1 セル 40 字以内・どの指摘の ID も該当箇所の
表に 1 回だけ出る）は check_common が持つ。HTML の報告書も、どの行でも同じ材料から作って check_page で確かめる（形の誤りなし・
指摘と該当箇所と ID が過不足なし・固定文・秘密とローカルの絶対パスなし・顧客に渡さない警告なし）。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import contextlib
import html
import io
import json
import os
import re
import unittest
from datetime import datetime, timezone
from unittest import mock

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

import git_marker  # noqa: E402
import ledger_support as support  # noqa: E402
import report_support as rsupport  # noqa: E402
from core import BBError, fixedtext, jsonio, knowledge, output, outputs, paths, reasons, registry, safe_io, window  # noqa: E402
from core import names as core_names  # noqa: E402
from entry import dispatch  # noqa: E402
from inventory import inventory as inventory_mod  # noqa: E402
from ledger import fingerprint  # noqa: E402
from ledger import ledger as ledger_mod  # noqa: E402
from ledger import severity  # noqa: E402
from report import findings as findings_mod  # noqa: E402
from report import mask, report_render, sections  # noqa: E402
from runlog import run_log  # noqa: E402
import scope as scope_common  # noqa: E402
from scope import consent as consent_mod  # noqa: E402
from scope import scope_guard  # noqa: E402
from tree import tree_guard  # noqa: E402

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
# 章立て（利用者と決めた形。outline.py を変えるときは、ここも直す）
CHAPTERS = (
    ("1 総括", ("全体の状況", "優先対応事項", "留意事項")),
    ("2 診断の概要", ("診断対象", "診断方法", "評価基準")),
    ("3 診断結果", ("件数の内訳", "指摘一覧", "受容・撤回した指摘")),
    ("4 指摘の詳細", ("共通の留意事項",)),
    ("5 診断範囲", ("診断した範囲", "診断していない範囲と制約", "項目別の結果")),
    ("付録", ("用語", "参照資料", "免責事項")),
)
SUMMARY_HEADS = ["全体の状況", "優先対応事項", "留意事項", "件数の内訳", "診断していない範囲と制約"]
SUMMARY_FT = ("FT-F2", "FT-R1", "FT-R2", "FT-C1", "FT-C2", "FT-C3")
# 表の見出し（初めの 2 列）→ 省略しない列。ほかの列と、ここに無い表のセルは 40 字以内
UNCUT_COLUMNS = {
    ("番号", "指摘と該当箇所"): 1, ("項目", "内容"): 1, ("指摘 ID", "内容"): 1, ("該当箇所", "指摘 ID"): 2, ("診断項目 ID", "診断項目"): 1, ("用語", "意味"): 1, ("確度", "意味"): 1,
    ("状態", "意味"): 1, ("ファイル", "注意"): 0,
}
# 報告書では使わない語（同じ物の別の名前と、内部の名前）。利用者と決めた語は 該当箇所・推定・未実施・対象外・受容・診断項目・診断範囲・指摘 ID
OLD_WORDS = re.compile(
    r"直っていない|直す場所|確かめてから直す|これから確かめる|人の確認待ち|見送った|受容済み|調べていない|調べた範囲|見えない範囲|範囲外|網羅の状況|注記付き|観点|台帳の ID|"
    r"誰が|放置したとき|修正が入った版（|起こり得ること|直し方|確かめ方|の担当者。|まず直すこと|エージェントの案|エージェントの説明|異常なし|別のエージェント|"
    r"この版で未対応|静的所見|版は未検証|承諾の参照|(?<!法的)助言"
)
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


def read_page(envelope):
    """HTML の報告書の本文"""
    with open(envelope["data"]["html_path"], "rb") as handle:
        data = handle.read()
    if b"\r" in data or data.startswith(b"\xef\xbb\xbf"):
        raise AssertionError("HTML は BOM なし・LF だけ")
    return data.decode("utf-8")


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
        self.env = support.Env(asset_class=spec.get("asset", "self"), local_tz=spec.get("local_tz", timezone.utc))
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
                "document_ref": consent.get("document_ref", "契約書 第 12 号"),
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
        finding["class"]["rule_id"] = item.get("rule")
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
        if package and item.get("confidence", "firm") != "tentative" and package.get("flow", True):
            # 追跡済みの依存は、影響する機能を呼び出す所の記録を持つ（flow が False なら、記録の無くなった再検出の形）
            blank = {"agent": "dependency-analyst", "packet_id": "p0001", "candidate_id": None, "rationale": "", "dataflow_unverified": 0, "quote_occurrences": 1}
            finding["analysis"] = dict(finding["analysis"] or blank, dataflow=[dict(support.CALL_SITE)])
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
        raised = package.get("raised_by", (["kev"] if package.get("kev") is True else []) + (["epss"] if package.get("epss") is not None else []))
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
            "kev": {"listed": True, "date_added": "2026-01-15", "due_date": "2026-02-05", "catalog_version": "2026.11.20"} if package.get("kev") is True
            else {"listed": None, "date_added": None, "due_date": None, "catalog_version": None} if package.get("kev") == "unknown" else None,
            "epss": {"score": package["epss"], "percentile": 0.999, "date": "2026-11-21"} if package.get("epss") is not None else None,
            "fetched_at": "2026-11-22T00:00:00Z",
            "data_source": package.get("data_source", "osv"),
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
            "skipped": body.get("skipped", []),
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
            uncut = None
            in_table = False
            self.assertIsNone(VERDICT.search(outside), name + ": 総合判定の語")
            self.assertNotIn("該当なし", outside, name)
            for base in (env.tmp, safe_io.to_slash(env.tmp)):
                self.assertNotIn(base, text, name + ": ローカルの絶対パス")
            self.assertNotIn(report_render.MASKED_SLOT, text)
            for line in outside.split("\n"):
                if line.startswith("|"):
                    cells = rsupport.table_cells(line)
                    self.assertLessEqual(len(cells), 5, line)
                    if not in_table:
                        uncut = UNCUT_COLUMNS.get(tuple(cells[:2]))
                    for column, cell in enumerate(cells):
                        if column == uncut:
                            self.assertFalse(cell.endswith(mask.ELLIPSIS), "省略しない列: " + line)
                        else:
                            self.assertLessEqual(len(cell), mask.CELL_MAX_CHARS, line)
                in_table = line.startswith("|")
        # 章と節の名前と順が、詳細・要約（節の抜き出し）・HTML で同じ
        heads = [line for line in rsupport.split_fences(detail)[0].split("\n") if re.match(r"#{2,3} (?!指摘 [0-9]+ )", line)]
        wanted = [line for chapter, names in CHAPTERS for line in ["## " + chapter] + ["### " + name for name in names]]
        self.assertEqual(heads, (["## 顧客と承諾", "## 提出前の確認"] if fixture.spec["asset"] == "customer" else []) + wanted)
        self.assertEqual([line[3:] for line in summary.split("\n") if line.startswith("## ")], SUMMARY_HEADS)
        self.assertTrue(summary.startswith("# セキュリティ診断 報告書（要約）: "))
        self.assertIn("・" + report_render.CHAPTER_NOTE + "\n", summary)
        self.assertTrue(detail.startswith("# セキュリティ診断 報告書（詳細）: "))
        self.assertIsNone(OLD_WORDS.search(summary))
        self.assertIsNone(OLD_WORDS.search(rsupport.split_fences(detail)[0]))
        for ft in SUMMARY_FT:
            self.assertIn(fixedtext.get(ft), summary, ft)
        for ft in DETAIL_FT:
            self.assertIn(fixedtext.get(ft), detail, ft)
        listed = [item for item in fixture.spec.get("findings") or [] if item.get("state", "open") in ("open", "fix_pending", "fixed")]
        for item in listed:
            # どの指摘も、いずれか 1 つの該当箇所の表に 1 回だけ出る（集約で消えない・重ねて書かない）
            rows = detail[detail.index("\n## 4 指摘の詳細") : detail.index("\n## 5 診断範囲")]
            self.assertEqual(rows.count("\n| %s |" % fixture.finding_id(item["n"])), 1, item)
        if listed:
            self.assertIn(fixedtext.get("FT-E1"), detail)
            self.assertIn(fixedtext.get("FT-E2"), detail)
            self.assertIn("| 確度 |", detail)
            facts = envelope["data"]["facts"]
            self.assertEqual(facts["findings"], len(listed))
            self.assertEqual(len(re.findall(r"(?m)^### 指摘 [0-9]+ ", detail)), facts["groups"])
            self.assertEqual(len(re.findall(r"(?m)^##### [0-9]+-[0-9]+ ", detail)), facts["spots"])
        self.assertEqual(envelope["data"]["masked"], mask.count_markers(summary) + mask.count_markers(detail))
        # 資産の区分と、プラグイン・資料の版は、報告書に書かない。受託側の手元の記録（対話の別・検査の状態と Claude Code の版・権限モード）は、
        # 詳細にだけ残す（顧客に渡す HTML には書かない）
        page = "".join(rsupport.read_page(read_page(envelope)).text)
        for text in (summary, detail, page):
            for absent in ("資産の区分", "資産区分", "プラグインの版", "参照資料の版"):
                self.assertNotIn(absent, text)
        self.assertRegex(detail, "(?m)^- 検査の状態: フック.*・Claude Code .+。")
        self.assertIn("\n- 権限モードの記録: ", detail)
        self.assertNotRegex(page, "検査の状態|権限モードの記録|対話・非対話|Claude Code *(?:[0-9]|版不明)")
        self.assertNotIn("\n### 版\n", detail)
        self.check_page(fixture, envelope, listed)
        return summary, detail

    def check_page(self, fixture, envelope, listed):
        """HTML の報告書の、どの材料でも変わらない性質"""
        page = read_page(envelope)
        self.assertEqual(rsupport.page_problems(page), [])
        reader = rsupport.read_page(page)
        text = "".join(reader.text)
        self.assertIsNone(VERDICT.search(text), "HTML: 総合判定の語")
        self.assertNotIn("該当なし", text)
        self.assertNotIn("{{", text)
        self.assertIsNone(OLD_WORDS.search(text))
        heads = [html.unescape(re.sub("<[^>]+>", "", head)) for head in re.findall(r'<h2>(.*?)</h2>|<h3 id="[a-z]+">(.*?)</h3>', page[page.index('<section') :]) for head in head if head]
        self.assertEqual(heads, [line for chapter, names in CHAPTERS for line in (chapter,) + names])
        # 診断担当者だけが使う物は、詳細にだけ出す: 理由コード・検証 7 問の結果・観点表の説明文
        for absent in ("理由コード", "決定表の行", "提案ファイルによる件数", findings_mod.GATES_LABEL, findings_mod.DETECTION_LABEL, findings_mod.VERIFY_LABEL, "何が起きたか", "次の手段"):
            self.assertNotIn(absent, text)
        self.assertEqual([code for code in reasons.book().by_code if re.search(r"\b%s\b" % code, text)], [])
        for base in (fixture.env.tmp, safe_io.to_slash(fixture.env.tmp)):
            self.assertNotIn(base, html.unescape(page), "HTML: ローカルの絶対パス")
        for ft in ("FT-F1",) + SUMMARY_FT[1:] + DETAIL_FT[-4:]:
            self.assertIn(fixedtext.get(ft), text, ft)
        # 受託側が顧客に渡す前に見る物（提出前の確認・契約の未確認の警告）は、HTML に出さない
        for absent in (fixedtext.get("FT-L"), "提出前に確認してください", "提出前の確認"):
            self.assertNotIn(absent, text)
        facts = envelope["data"]["facts"]
        self.assertEqual(len([1 for tag, _attrs in reader.tags if tag == "article"]), facts["groups"])
        self.assertEqual(len(reader.with_class("spot")), facts["spots"])
        ids = reader.attrs("id")
        for item in listed:
            self.assertEqual(ids.count(fixture.finding_id(item["n"])), 1, item)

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
        page = read_page(envelope)
        for ref in expect.get("canaries_absent", []):
            value = rsupport.value_of(ref, fixture.values)
            for name, text in (("summary", summary), ("detail", detail), ("envelope", line), ("html", page), ("html の文", html.unescape(page))):
                self.assertNotIn(value, text, "%s: %r" % (name, ref))
        if "masked_min" in expect:
            self.assertGreaterEqual(envelope["data"]["masked"], expect["masked_min"])
        outside, inside = rsupport.split_fences(detail)
        for piece in expect.get("html_only_in_fence", []):
            self.assertNotIn(piece, outside, piece)
            self.assertNotIn(piece, summary, piece)
            self.assertNotIn(piece, page, piece)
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

    def test_folder_and_names_use_the_local_day(self):
        """フォルダとファイルの名前の日付は、利用者の地域の日付（UTC の 15 時 30 分は日本の翌日の 0 時 30 分）"""
        fixture = Fixture({"asset": "self", "findings": [{"n": 1}], "local_tz": support.JST})
        self.addCleanup(fixture.close)
        fixture.env.clock.value = datetime(2026, 11, 23, 15, 30, tzinfo=timezone.utc)
        envelope = self.render(fixture.env)
        self.assertTrue(envelope["data"]["html_path"].endswith("/20261124_reports/Report_target_20261124.html"), envelope["data"]["html_path"])
        self.assertIn("2026-11-24 00:30（UTC+09:00）", read_page(envelope))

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

    def repository(self, spec):
        """対象がリポジトリの材料（報告書は対象の中に置く）"""
        fixture = Fixture(spec)
        self.addCleanup(fixture.close)
        git_marker.make(fixture.env.target)
        return fixture.env

    def test_reports_folder_in_the_way_goes_home(self):
        """報告書のフォルダの名前のファイルが対象にあれば、報告書だけをホーム側に書いて理由を出す（長い診断の結果を失わない）。承諾の
        置き場所の記録は変えず、ホーム側の名前には対象の鍵を付ける"""
        env = self.repository({"asset": "self", "findings": [{"n": 1}]})
        place = outputs.prepare(env.deps, env.key, env.target)
        self.assertEqual(place.kind, outputs.KIND_REPO)
        with open(place.path("20261123_reports"), "w", encoding="utf-8") as handle:
            handle.write("file")
        envelope = self.render(env)
        name = "target-" + env.key[:8]
        folder = safe_io.to_slash(os.path.join(outputs.output_home(env.deps), name, "20261123_reports"))
        self.assertEqual(envelope["data"]["report_dir"], folder)
        self.assertEqual(sorted(os.listdir(folder)), ["Report_%s_20261123.html" % name, "detail.md", "summary.md"])
        self.assertIn(outputs.FALLBACK_LABELS[outputs.REASON_UNWRITABLE], envelope["display"])
        self.assertEqual(outputs.load_record(env.deps, env.key)["kind"], outputs.KIND_REPO)
        # 同じ実行の作り直しは同じ名前
        self.assertEqual(self.render(env)["data"]["html_path"], envelope["data"]["html_path"])
        self.assertEqual(outputs.load_report(env.target_dir, RUN)["dir"], folder)

    def refuse_html(self):
        real = safe_io.write_text

        def write(path, text, roots):
            if path.endswith(".html"):
                raise safe_io.SafeIOError("io", "パスが長すぎます")
            return real(path, text, roots)

        return mock.patch.object(safe_io, "write_text", side_effect=write)

    def test_html_alone_fails(self):
        """HTML だけを書けなければ、要約と詳細を残して理由を出す（Windows の長いパスなど）。同じ実行の前の HTML は、中身が食い違うので消す"""
        fixture = Fixture({"asset": "self", "findings": [{"n": 1}]})
        self.addCleanup(fixture.close)
        env = fixture.env
        first = self.render(env)
        with self.refuse_html():
            envelope = self.render(env)
        self.assertIsNone(envelope["data"]["html_path"])
        self.assertIn(report_render.HTML_FAILED % "パスが長すぎます", envelope["display"])
        self.assertEqual(sorted(os.listdir(first["data"]["report_dir"])), ["detail.md", "summary.md"])
        record = outputs.load_report(env.target_dir, RUN)
        self.assertEqual((sorted(record["files"]), sorted(record["sha256"])), (["detail", "summary"], ["detail", "summary"]))
        events = [event for event in run_log.load(env.deps, env.ctx())["events"] if event.get("name") == report_render.EVENT_NAME]
        self.assertIsNone(events[-1]["html_sha256"])

    def test_html_fails_in_the_repository(self):
        """対象の中で HTML を書けなければ、途中まで書いた物を対象に残さず、3 つともホーム側に置く"""
        env = self.repository({"asset": "self", "findings": [{"n": 1}]})
        real = safe_io.write_text

        def write(path, text, roots):
            if path.endswith(".html") and safe_io.is_within(os.path.abspath(path), safe_io.realpath(env.target)):
                raise safe_io.SafeIOError("io", "書けません")
            return real(path, text, roots)

        with mock.patch.object(safe_io, "write_text", side_effect=write):
            envelope = self.render(env)
        self.assertFalse(safe_io.is_within(envelope["data"]["report_dir"], env.target))
        self.assertEqual(len(os.listdir(envelope["data"]["report_dir"])), 3)
        left = [name for _folder, _dirs, files in os.walk(os.path.join(env.target, ".agent")) for name in files]
        self.assertEqual(left, [])

    def test_disk_errors_go_home(self):
        """対象の中への書き込みが OS の失敗（満杯・開いているファイル）か、その日の番号の使い切りで終わっても、報告書を失わずにホーム側に書く"""
        real, choose = safe_io.write_text, outputs.choose_report

        def write(path, text, roots):
            if path.endswith("detail.md") and safe_io.is_within(os.path.abspath(path), inside):
                raise OSError(28, "No space left on device", path)
            return real(path, text, roots)

        def full(place, *rest):
            if place.kind == outputs.KIND_REPO:
                raise safe_io.SafeIOError("exists", "同じ日の報告書の番号が上限に達しました")
            return choose(place, *rest)

        for name, patched in (("disk", mock.patch.object(safe_io, "write_text", side_effect=write)), ("numbers", mock.patch.object(outputs, "choose_report", side_effect=full))):
            with self.subTest(case=name):
                env = self.repository({"asset": "self", "findings": [{"n": 1}]})
                inside = safe_io.realpath(env.target)
                with patched:
                    envelope = self.render(env)
                self.assertFalse(safe_io.is_within(envelope["data"]["report_dir"], env.target))
                self.assertEqual(len(os.listdir(envelope["data"]["report_dir"])), 3)
                self.assertEqual([item for _folder, _dirs, files in os.walk(os.path.join(env.target, ".agent")) for item in files], [])

    def test_html_failure_of_the_os_does_not_show_a_path(self):
        """OS の失敗の理由は種類だけを出す（文にはパスが入る）"""
        fixture = Fixture({"asset": "self", "findings": [{"n": 1}]})
        self.addCleanup(fixture.close)
        real = safe_io.write_text

        def write(path, text, roots):
            if path.endswith(".html"):
                raise PermissionError(13, "Permission denied", path)
            return real(path, text, roots)

        with mock.patch.object(safe_io, "write_text", side_effect=write):
            envelope = self.render(fixture.env)
        self.assertIn(report_render.HTML_FAILED % "PermissionError", envelope["display"])

    def test_record_cannot_be_written(self):
        """実行 ID との対応の記録だけを書けないときは、書いた 3 ファイルも残さずに止める（次の実行が「記録に無い物」と知らせることになる）"""
        env = self.repository({"asset": "self", "findings": [{"n": 1}]})
        for error in (safe_io.SafeIOError("io", "記録を書けません"), OSError(28, "No space left on device")):
            with self.subTest(error=error.__class__.__name__):
                with mock.patch.object(outputs, "save_report", side_effect=error), self.assertRaises(safe_io.SafeIOError):
                    report_render.main(["report", "render", "--run", RUN], env.deps)
                self.assertEqual([name for _folder, _dirs, files in os.walk(os.path.join(env.target, ".agent")) for name in files], [])

    def test_unknown_reports_are_announced_after_going_home(self):
        """対象の中に書けずホーム側に置いた後も、対象の側に初めから入っていた物（書くのを妨げた、フォルダの名前のファイルも）を知らせる"""
        env = self.repository({"asset": "self", "findings": [{"n": 1}]})
        place = outputs.prepare(env.deps, env.key, env.target)
        os.makedirs(place.path("20261101_reports"))
        with open(os.path.join(place.path("20261101_reports"), "Report_target_20261101.htm"), "w", encoding="utf-8") as handle:
            handle.write("x\n")
        with open(place.path("20261123_reports"), "w", encoding="utf-8") as handle:
            handle.write("file")
        lines = [line for line in self.render(env)["display"] if "記録に無いファイル" in line]
        self.assertEqual(len(lines), 1)
        self.assertIn("2 件あります（20261101_reports に 1 件・20261123_reports に 1 件）", lines[0])

    def test_names_of_the_other_writers(self):
        """対象の版は、開始前の対象の記録（B06）のファイルから読む。名前と形の版が、書き手と同じ"""
        self.assertEqual((report_render.TREE_RECORD, report_render.TREE_SCHEMA), (tree_guard.BEFORE_NAME, tree_guard.SCHEMA))

    def test_revision_of_the_target(self):
        """診断したコードの版（開始前の対象の記録の HEAD）を、詳細と HTML の診断対象に出す。無ければ無いと書く"""
        commit = "0123456789abcdef" * 2 + "01234567"
        unknown = "本番で動いている版と同じかは確認していません"
        rows = (
            ({"method": "git", "git": {"head": commit}}, "コミット 0123456789ab", "作業ツリーの中身を診断しています。コミットしていない変更も含みます。" + unknown),
            ({"method": "walk", "git": None}, "Git の版の記録なし", "作業ツリーの中身を診断しています。" + unknown),
            ({"method": "git", "git": {"head": "<b>x</b>"}}, "Git の版の記録なし", "作業ツリーの中身を診断しています。" + unknown),
            ({"method": "git", "git": {"head": commit}, "run_id": OTHER_RUN}, "記録なし", None),
            (None, "記録なし", None),
        )
        for record, expected, note in rows:
            with self.subTest(record=record):
                fixture = Fixture({"asset": "self", "findings": [{"n": 1}]})
                self.addCleanup(fixture.close)
                if record is not None:
                    path = os.path.join(paths.work_dir(fixture.env.deps, RUN), report_render.TREE_RECORD)
                    with open(path, "w", encoding="utf-8") as handle:
                        json.dump(dict({"schema": "bb.tree/1", "run_id": RUN}, **record), handle)
                envelope = self.render(fixture.env)
                shown = expected + ("（%s）" % note if note else "")
                self.assertIn("- 対象の版: %s\n" % shown, read_reports(envelope)[1].decode("utf-8"))
                self.assertIn('<dt><span class="k">対象の版</span></dt><dd>%s</dd>' % shown, read_page(envelope))

    def test_versions_of_the_tool_are_not_written(self):
        """プラグインと参照資料の版を、どのファイルにも書かない（版に目印の値を入れて確かめる）"""
        real = knowledge.load

        def marked(name):
            return dict(real(name), asset_version="96.95.94")

        fixture = Fixture({"asset": "self", "findings": [{"n": 1}], "tmp": {"intel_results": {"counts": {}, "packages": []}}})
        self.addCleanup(fixture.close)
        with mock.patch.object(paths, "plugin_version", return_value="97.98.99"), mock.patch.object(knowledge, "load", side_effect=marked):
            envelope = self.render(fixture.env)
        texts = [data.decode("utf-8") for data in read_reports(envelope)] + [read_page(envelope)]
        for text in texts:
            self.assertNotIn("97.98.99", text)
            self.assertNotIn("96.95.94", text)

    def test_report_only_points_to_the_run_that_looked(self):
        """報告書だけの実行は「未実施の診断項目の診断」を勧めず、診断範囲を、前に診断した実行の報告書で示す。診断の報告書も、前に
        診断した実行を示す。間の再確認と報告書だけの実行は指さない。前の診断が分からなければ、案内しない"""
        runs = (("r20261101T000000Z-00000001", outputs.COVERAGE_AUDIT), ("r20261102T000000Z-00000002", outputs.COVERAGE_RETEST), ("r20261103T000000Z-00000003", outputs.COVERAGE_NONE))
        for report_only, records, expected in ((True, runs, runs[0][0]), (True, runs[1:], None), (False, runs, runs[0][0]), (False, (), None)):
            with self.subTest(report_only=report_only, records=len(records)):
                fixture = Fixture({"asset": "self", "findings": [{"n": 1}], "args": {"report_only": True, "areas": []} if report_only else {}})
                self.addCleanup(fixture.close)
                env = fixture.env
                for run_id, coverage in records:
                    rsupport.add_report_record(env.target_dir, run_id, env.ctx().roots(env.deps), coverage=coverage)
                summary, detail = (data.decode("utf-8") for data in read_reports(self.render(env)))
                self.assertEqual("項目の診断（依存の照会を承認して再実行）" in summary, not report_only)
                label = "（%s（20261101_reports/Report_app_20261101.html））" % expected
                self.assertEqual("診断範囲は、診断を行った実行の報告書" + mask.inline(label) + "を参照してください。" in summary, report_only and expected is not None)
                self.assertEqual("前の診断の範囲は、その報告書を参照してください" + mask.inline(label) in detail, not report_only and expected is not None)
                self.assertEqual(outputs.load_report(env.target_dir, RUN)["coverage"], outputs.COVERAGE_NONE if report_only else outputs.COVERAGE_AUDIT)

    def test_nothing_can_be_written(self):
        """対象の側にもホーム側にも書けないときは、理由を出して終える（終了コード 13）。途中のファイルと、この実行の報告書の記録を残さない"""
        env = self.repository({"asset": "self", "findings": [{"n": 1}]})

        def write(path, text, roots):
            raise OSError(28, "No space left on device", path)

        with mock.patch.object(safe_io, "write_text", side_effect=write), self.assertRaises(BBError) as caught:
            report_render.main(["report", "render", "--run", RUN], env.deps)
        self.assertEqual(caught.exception.exit_code, 13)
        self.assertIn("報告書を書けませんでした（OSError）", str(caught.exception))
        self.assertNotIn(env.target, str(caught.exception))
        self.assertIsNone(outputs.load_report(env.target_dir, RUN))
        for root in (env.target, outputs.output_home(env.deps)):
            self.assertEqual([name for _folder, _dirs, files in os.walk(root) for name in files if name.endswith((".html", ".md")) and "report" in _folder], [])

    def test_unknown_reports_are_announced(self):
        """対象に初めから入っていた報告書の形のファイルを、画面で知らせる（ファイルの名前は対象の側が決められるので出さない）"""
        env = self.repository({"asset": "self", "findings": [{"n": 1}]})
        self.assertFalse(any("記録に無いファイル" in line for line in self.render(env)["display"]))
        place = outputs.resolve(env.deps, env.key, env.target)
        os.makedirs(place.path("20261101_reports"))
        for name in ("Report_target_20261101.html", "detail.md"):
            with open(os.path.join(place.path("20261101_reports"), name), "w", encoding="utf-8") as handle:
                handle.write("x\n")
        lines = [line for line in self.render(env)["display"] if "記録に無いファイル" in line]
        self.assertEqual(len(lines), 1)
        self.assertIn("2 件あります（20261101_reports に 2 件）", lines[0])

    def test_local_places_in_agent_text(self):
        """エージェントの文と承諾の参照に、対象の根・作業フォルダ・記録の保存先・ホームの絶対パスがあっても、どの報告書にも出さない"""
        fixture = Fixture({"asset": "self"})
        env = fixture.env
        places = [env.target, paths.work_dir(env.deps, RUN), env.target_dir, os.path.dirname(outputs.output_home(env.deps))]
        fixture.close()
        spellings = []
        for place in places:
            slash = safe_io.to_slash(place)
            spellings += [slash, slash.replace("/", "\\"), slash.replace("/", "\\\\"), slash + "/src/a.py"]
            if os.name == "nt":
                spellings += [slash.upper(), "/" + slash[0].lower() + slash[2:]]
        text = "場所: " + " と ".join(spellings) + " です"
        spec = {
            "asset": "customer", "consent": {"document_ref": spellings[0] + "/承諾書.pdf"},
            "findings": [
                {"n": 1, "title": text[:250], "rationale": text, "verification": {"decision": "confirm", "note": text},
                 "remediation": {"diff": text, "root_fix": text, "mitigation": text, "regression_test": text}},
                {"n": 2, "state": "accepted", "suppression": {"kind": "accepted", "reason": text, "expires": "2027-03-31"}},
            ],
        }
        with mock.patch.object(report_render, "_local_places", return_value=list(zip(("対象のフォルダ", "作業フォルダ", "診断の記録の保存先", "ホーム"), places))):
            fixture = Fixture(spec)
            self.addCleanup(fixture.close)
            envelope = self.render(fixture.env)
        summary, detail = (data.decode("utf-8") for data in read_reports(envelope))
        page = html.unescape(read_page(envelope))
        for name, body in (("summary", summary), ("detail", detail), ("html", page)):
            plain = re.sub(r"[\\/]+", "/", body).lower()
            for place in places:
                with self.subTest(file=name, place=os.path.basename(place)):
                    self.assertNotIn(safe_io.to_slash(place).lower()[2 if os.name == "nt" else 0 :], plain)
        self.assertIn("（対象のフォルダ）", page)
        self.assertIn("（作業フォルダ）/src/a.py", page)

    def test_local_places_of_a_run(self):
        """外す場所は、その実行の対象・作業フォルダ・記録の保存先・ホーム"""
        fixture = Fixture({"asset": "self"})
        self.addCleanup(fixture.close)
        env = fixture.env
        found = dict((name, safe_io.to_slash(path)) for name, path in report_render._local_places(env.deps, env.ctx(), RUN))
        home = os.path.abspath(env.deps.home_base)
        for _part in core_names.DATA_ROOT_RELATIVE:
            home = os.path.dirname(home)
        expected = {"対象のフォルダ": env.ctx().target_realpath, "作業フォルダ": paths.work_dir(env.deps, RUN), "診断の記録の保存先": env.target_dir, "ホーム": home}
        self.assertEqual(found, dict((name, safe_io.to_slash(path)) for name, path in expected.items()))
        self.assertTrue(safe_io.is_within(outputs.output_home(env.deps), safe_io.realpath(home)))
        # 記録の保存先が作業領域のリポジトリの側なら、そのリポジトリの場所も外す
        ctx = env.ctx()
        workspace = os.path.join(os.path.dirname(home), "ws")
        ctx.data_root = safe_io.to_slash(os.path.join(workspace, *core_names.DATA_ROOT_RELATIVE))
        found = dict((name, safe_io.to_slash(path)) for name, path in report_render._local_places(env.deps, ctx, RUN))
        self.assertEqual(found["作業領域"], safe_io.to_slash(os.path.abspath(workspace)))
        self.assertEqual((found["ホーム"], len(found)), (safe_io.to_slash(home), 5))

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
        """書く前の最後の走査: 伏せ残しがあればその行かコードの囲いを伏せ、伏せた印の数を差し込む（INV-11）"""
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


class CoverageText(unittest.TestCase):
    """どこまで調べたかの書き方: 台帳に残る指摘と食い違わない・一部だけの種類を「実施済み」にしない・数の見方を書く"""

    def tearDown(self):
        output.configure(sanitizer=None)

    def compose(self, spec):
        fixture = Fixture(spec)
        self.addCleanup(fixture.close)
        summary, detail, report = report_render.compose(report_render.collect(fixture.env.deps, RUN))
        return report, summary, detail

    def test_standing_findings(self):
        """前の実行の指摘が台帳に残る観点は、この実行で検出しなくても「指摘なし」と書かない（受容だけなら、受容と書く）。未実施なら、残る指摘が
        あることを添える"""
        accepted = {"state": "accepted", "suppression": {"kind": "accepted", "reason": "理由", "expires": "2027-03-31"}}
        fixed = {"state": "fixed", "regression": {"result": "resolved", "range": "static_only", "version_check": "declared", "confidence": "firm"}}
        withdrawn = {"state": "withdrawn", "verification": {"decision": "withdraw", "note": "理由", "evidence": [["src/b.py", 3, 4]]}}
        spec = {
            "asset": "self",
            "findings": [{"n": 1}, dict(accepted, n=2, viewpoint="VP-ASW-02"), dict(fixed, n=3, viewpoint="VP-ASW-03"), {"n": 4, "viewpoint": "VP-ASW-05"}, {"n": 5, "viewpoint": "VP-ASW-04"},
                         dict(accepted, n=6, viewpoint="VP-ASW-06"), dict(withdrawn, n=7, viewpoint="VP-ASW-07"), dict(withdrawn, n=8, viewpoint="VP-ASW-11")],
            "events": [{"name": "ledger_ingest", "coverage": [["VP-ASW-01", "clean", None], ["VP-ASW-02", "clean", None], ["VP-ASW-03", "clean", None], ["VP-ASW-04", "finding", None],
                                                              ["VP-ASW-06", "finding", None], ["VP-ASW-07", "finding", None], ["VP-ASW-11", "clean", None]]}],
        }
        detail = self.compose(spec)[2]
        rows = dict((line.split(" | ")[0][2:], line.split(" | ")[2]) for line in detail.split("\n") if line.startswith("| VP-ASW-"))
        self.assertEqual((rows["VP-ASW-01"], rows["VP-ASW-02"]), ("以前の指摘あり（今回の診断では検出なし）", "受容した指摘あり（今回の診断では検出なし）"))
        self.assertEqual((rows["VP-ASW-03"], rows["VP-ASW-04"]), ("指摘なし", "指摘あり"))
        self.assertEqual(rows["VP-ASW-05"], "以前の指摘あり・未実施（判定の記録なし）")
        # 今回見つかったものが受容・撤回した指摘だけの項目は、そう書く（「指摘あり」だけでは、指摘一覧で探しても見つからない）
        self.assertEqual((rows["VP-ASW-06"], rows["VP-ASW-07"]), ("受容した指摘あり（対応が必要な指摘はなし）", "撤回した指摘あり（対応が必要な指摘はなし）"))
        self.assertEqual(rows["VP-ASW-11"], "指摘なし")
        self.assertIn("\n%s\n" % sections.RESULT_NOTE, detail)

    def test_rows_of_a_retest_follow_the_numbers(self):
        """再確認の対象の一覧は、該当箇所の番号の順に並べる（依頼した ID の順ではない）。集約の外の指摘と、台帳に無い指摘は後ろ"""
        resolved = {"regression": {"result": "resolved", "range": "static_only", "version_check": "declared", "confidence": "firm"}, "state": "fixed"}
        pending = {"regression": {"result": "indeterminate", "reasons": ["NO_ENV"]}, "state": "fix_pending"}
        spec = {
            "asset": "self", "mode": "retest",
            "findings": [dict(pending, n=n, path="src/%02d.py" % n) for n in range(1, 11)] + [dict(resolved, n=11, path="src/11.py"), {"n": 12, "state": "withdrawn"}],
            "events": [{"name": "retest_selected", "finding_ids": [12, 11, 10, 2, 1]}],
        }
        detail = self.compose(spec)[2]
        head = "| 該当箇所 | 指摘 ID | 指摘 | 再確認の結果 |"

        def numbers(section):
            text = detail[detail.index(section) :]
            return [line.split(" | ")[0][2:] for line in text[text.index(head) :].split("\n\n")[0].split("\n")[2:]]

        self.assertEqual(numbers("### 項目別の結果"), ["1-1", "1-2", "1-10", "1-11", "―"])
        # 判定できていない対象は、診断していない範囲にも、同じ形で（どの指摘のことか分かるように）出す
        self.assertEqual(numbers("#### 判定できていない再確認の対象"), ["1-1", "1-2", "1-10", "―"])
        self.assertIn("- 外部への照会: 照会していません（この再確認の実行に、照会の記録はありません）", detail)

    def test_names_of_the_languages(self):
        """技術スタックは、言語の名前で書く（在庫の符号のままにしない）。一覧に無いものは、符号のまま出して落とさない"""
        external = {"seed_language": {"php": 4}, "lockfile_format": 0}
        detail = self.compose({"asset": "self", "tmp": {"inventory": {"complete": True, "languages": ["python", "csharp", "php", "zig"], "out_of_release_scope": external}}})[2]
        self.assertIn("- 技術スタック: Python・C#・PHP・zig（ファイルの種類から判定）", detail)
        self.assertIn("- PHP: 4 件", detail)
        codes = set(fingerprint.SEED_LANGUAGES) | set(inventory_mod.TEMPLATE_EXTENSIONS.values()) | set(inventory_mod.OTHER_CODE_EXTENSIONS.values())
        self.assertEqual(codes ^ set(sections.LANGUAGE_NAMES), set())
        self.assertEqual(len(set(sections.LANGUAGE_NAMES.values())), len(codes))

    def test_kinds(self):
        """診断の種類の行: 全部を判定できたときだけ「実施済み」・選んでいない種類の判定は、ほかの種類の物と添える・足しても合わない旨の注"""
        every = {"name": "ledger_ingest", "coverage_all": "clean"}
        note = "種類ごとの数の合計は、判定した診断項目の数（"
        audit = [item for item in knowledge.items("viewpoints") if item.get("release") == "0.1.0" and item.get("coverage_scope") == "audit"]
        only = next(item["id"] for item in audit if item["areas"] == ["static"])
        both = next(item["id"] for item in audit if item["areas"] == ["static", "config"])

        def one(viewpoint):
            return {"name": "ledger_ingest", "coverage": [[viewpoint, "clean", None]]}

        rows = (
            ({"areas": ["static", "config", "deps"]}, every, ("実施済み", "実施済み", "実施済み"), True),
            # 診断していない種類の「ほかの種類の診断で判定したもの」は、その種類の判定に数えないので、合計は食い違わない
            ({"areas": ["static"]}, every, ("実施済み", "未実施（診断の種類を選んでいない）", "未実施（診断の種類を選んでいない）"), False),
            ({"areas": ["static", "config", "deps"]}, one(only), ("一部だけ実施", "未実施", "未実施"), False),
            ({"areas": ["static", "config", "deps"]}, one(both), ("一部だけ実施", "一部だけ実施", "未実施"), True),
        )
        for args, event, expected, noted in rows:
            with self.subTest(args=args, states=expected):
                report, _summary, detail = self.compose({"asset": "self", "args": args, "events": [event]})
                found, text = report.area_rows()
                for (label, state, count), wanted in zip(found, expected):
                    self.assertTrue(state == wanted or (wanted == "未実施" and state.startswith("未実施（")), (label, state))
                    self.assertIn("| %s | %s | %s |" % (label, state, count), detail)
                    self.assertEqual("ほかの種類の診断で判定" in count, state.startswith("未実施") and not count.endswith(" 0 項目"))
                self.assertEqual(text is not None and note in text, noted)
                judged = sum(1 for row in report.coverage["rows"] if row["result"] in ("clean", "finding"))
                self.assertEqual(sum(int(re.match(r"[0-9]+ 項目のうち ([0-9]+) 項目", count).group(1)) for _label, _state, count in found) != judged, noted)

    def test_kinds_that_were_not_performed_are_apart(self):
        """選んでも実施していない種類を、診断方法の「診断の種類」に並べない（総括の「依存の診断はしていません」と食い違うため）。理由も添える"""
        every = {"areas": ["static", "config", "deps"]}
        only = next(item["id"] for item in knowledge.items("viewpoints") if item.get("release") == "0.1.0" and item["areas"] == ["static"])
        detail = self.compose({"asset": "self", "args": every, "events": [{"name": "ledger_ingest", "coverage": [[only, "clean", None]]}]})[2]
        self.assertIn("\n- 診断の種類: 静的（コードの読解）。選んだが実施していない種類: 設定（判定の記録なし）・依存（照会していない）\n", detail)
        detail = self.compose({"asset": "self", "args": every, "events": [{"name": "ledger_ingest", "coverage_all": "clean"}]})[2]
        self.assertIn("\n- 診断の種類: 静的（コードの読解）・設定（設定ファイルの読解）・依存（公開の脆弱性情報との照合）\n", detail)
        self.assertIn("\n- 診断の種類: なし。選んだが実施していない種類: 静的（", self.compose({"asset": "self", "args": {"areas": ["static"]}})[2])

    def test_numbers_with_what_was_fixed(self):
        """「修正確認済みを含めると」は、修正確認済みの該当箇所があるときだけ書く"""
        fixed = {"n": 2, "path": "src/b.py", "state": "fixed", "regression": {"result": "resolved", "range": "static_only", "version_check": "declared", "confidence": "firm"}}
        summary = self.compose({"asset": "self", "findings": [{"n": 1}]})[1]
        self.assertIn("。指摘 1 件・該当箇所 1 か所（指摘 ID 1 件）です。", summary)
        self.assertNotIn("修正確認済みを含めると", summary)
        self.assertIn("修正確認済みを含めると、指摘 1 件・該当箇所 2 か所（指摘 ID 2 件）です。", self.compose({"asset": "self", "findings": [{"n": 1}, fixed]})[1])

    def test_no_files_of_the_kind(self):
        """診断する種類のファイルが無くて packet が 0 件だった段は、「判定の記録なし」でなく、その理由を書く"""
        phases = {"static": {"planned": True, "packets": 0, "reason": None}, "config": {"planned": False, "packets": 0, "reason": None}, "deps": {"planned": True, "packets": 0, "reason": "not_in_areas"}}
        detail = self.compose({"asset": "self", "tmp": {"work": {"limit": None, "phases": phases}}})[2]
        for area, reason in (("static", "この版で調べられる種類のファイルが無い"), ("config", "判定の記録なし"), ("deps", "照会していない")):
            self.assertIn("| %s | 未実施（%s） | " % (sections.AREA_TEXTS[area], reason), detail)

    def test_numbers_of_the_summary(self):
        """リポジトリの内容から判定できない項目は、診断項目の数とは別と書く（足して合わないと読まれないように）"""
        report, summary, detail = self.compose({"asset": "self"})
        outside = len(report.coverage["fixed_notes"])
        self.assertIn("ほかに、リポジトリの内容から判定できない項目が %d 項目あります（対象外）。" % outside, summary)
        self.assertIn("| リポジトリの内容から判定できない項目 | %d 項目 | 対象外（診断項目の数とは別。必要なものは、手動で確認） |" % outside, summary)
        self.assertIn("| この診断で扱わない診断項目 | %d 項目 | 対象外（必要なものは、手動で確認） |" % sum(1 for row in report.coverage["rows"] if row["result"] == "unsupported"), summary)
        self.assertIn("人の専門家による確認は含みません", detail)

    def test_own_places_are_listed(self):
        """読まなかった前の報告書と承諾の置き場所（入れ子のリポジトリの物を含む）の所在を示す"""
        skipped = [{"path": "node_modules", "reason": "dependencies"}, {"path": "sub/.agent/.local/plugins/anaguma", "reason": "local_data"}, {"path": ".claude/.local", "reason": "local_data"}]
        detail = self.compose({"asset": "self", "tmp": {"inventory": {"complete": True, "skipped": skipped}}})[2]
        self.assertIn("| sub/.agent/.local/plugins/anaguma | 報告書と承諾の置き場所の名前なので、読んでいません（中身は確認していません） |", detail)
        self.assertEqual(detail.count("置き場所の名前なので、読んでいません"), 1)

    def test_summary_fits_at_its_longest(self):
        """要約の行がいちばん多くなる材料（顧客・優先対応事項 3 件と、このほかの指摘・推定と再確認と未実施・状態の全部の行・注記の多い実行）でも、
        50 行以内に収め、決めた節をどれも落とさない"""
        levels = ("critical", "high", "medium", "low", "unrated", "unclassified")
        findings = [{"n": n, "path": "src/%d.py" % n, "viewpoint": "VP-ASW-0%d" % n, "level": level, "confidence": "tentative" if n == 6 else "firm"} for n, level in enumerate(levels, 1)]
        findings.append({"n": 7, "path": "src/7.py", "viewpoint": "VP-ASW-07", "level": "low", "state": "fix_pending"})
        findings.append({"n": 8, "path": "src/8.py", "viewpoint": "VP-ASW-07", "level": "low", "state": "fix_pending", "confidence": "tentative"})
        spec = {
            "asset": "customer", "consent": {"selected": []}, "findings": findings,
            "tmp": {
                "preflight": {"report_notes": ["FT-K1", "FT-K2"]},
                "work": {"limit": {"which": "agents", "label": "エージェントの起動の回数", "value": 40, "at": "p0003", "incomplete": 3}, "packets": []},
                "inventory": {"complete": True, "attention": [{"path": "src/x.py", "kind": "bidi", "detail": None, "count": 2, "lines": [3, 9]}],
                              "out_of_release_scope": {"seed_language": {"php": 4}, "lockfile_format": 1}},
                "intel_results": {"counts": {"packages": 5, "failed": 2, "partial": 0, "not_approved": 1, "with_advisories": 0}},
            },
        }
        summary = self.compose(spec)[1]
        self.assertEqual(report_render.SUMMARY_MAX_LINES, 50)
        self.assertLessEqual(summary.count("\n"), 49)
        self.assertEqual([line[3:] for line in summary.split("\n") if line.startswith("## ")], SUMMARY_HEADS)
        follow = "\n- 診断担当者の対応事項: (1) 推定の指摘の確認と、確度の見直し"
        for kept in ("\n3. ", "\n- このほか、対応が必要な指摘が 4 件あります", follow, "(2) 修正確認待ちの再確認（該当箇所 ", "(3) 未実施の診断項目 59 項目の診断", "| ほかの範囲 | ",
                     "\n| 状態 | 該当箇所 | 重大度の内訳 | 重大度が未定のもの |\n", "\n| 修正確認待ち（推定） | 1 か所 | Low 1 | ― |\n",
                     "\n| 合計 | 8 か所 | Critical 1・High 1・Medium 1・Low 3 | 未分類 1・未評価 1 |\n"):
            self.assertIn(kept, summary)
        # 詰めた分（この実行の注記）も、1 行につないで残す
        joined = next(line for line in summary.split("\n") if fixedtext.get("FT-K1") in line)
        for note in (report_render.HOOK_NOTE, fixedtext.get("FT-K2"), sections.CUSTOMER_DYNAMIC_LINE):
            self.assertIn(note, joined[2:].split("／"))

    def test_who_is_a_role_for_a_customer(self):
        """顧客の資産では、「担当」は役割で、どちらの会社が行うかは決めていない旨を添える"""
        for asset, expected in (("customer", True), ("self", False)):
            with self.subTest(asset=asset):
                summary = self.compose({"asset": asset, "consent": {"selected": []}, "findings": [{"n": 1}]})[1]
                self.assertEqual("どちらの会社が行うかは、契約と体制に合わせて決めてください" in summary, expected)


class CompromisedListNote(unittest.TestCase):
    """既知の侵害版の一覧の件数の注記: 依存を診断した実行で、一覧が 0 件のときだけ、0 件の意味（侵害版が無いことを意味しない）を
    診断方法に添える。項目がある一覧（配布物は持ち主の判定で「使う」となった項目を持つ）と、件数を読めないときは添えない"""

    def tearDown(self):
        output.configure(sanitizer=None)

    def detail_with_count(self, count, **spec):
        fixture = Fixture(dict({"asset": "self", "findings": [{"n": 1}]}, **spec))
        try:
            with mock.patch.object(report_render, "_compromised_count", return_value=count) as patched:
                code, envelope, _line = capture(report_render.main, ["report", "render", "--run", RUN], fixture.env.deps)
            self.assertEqual(patched.call_count, 1)
            self.assertEqual((code, envelope["exit"]), (0, 0), envelope)
            return read_reports(envelope)[1].decode("utf-8")
        finally:
            fixture.close()

    def test_note_only_when_empty(self):
        note = "- %s: %s" % (sections.COMPROMISED_HEAD, sections.COMPROMISED_EMPTY_NOTE)
        self.assertIn(note, self.detail_with_count(0).split("\n"))
        for count in (5, None):
            with self.subTest(count=count):
                self.assertNotIn(note, self.detail_with_count(count))

    def test_list_that_could_not_be_read(self):
        """一覧を読めなかった実行では、照合していないと書く（一致が 0 件だったように書かない）。報告書を作るときに読めない場合も、依存の棚卸しのときに
        読めなかった場合も同じ"""
        lost = "- %s: %s" % (sections.COMPROMISED_HEAD, sections.COMPROMISED_LOST_NOTE)
        deps = {"counts": {"compromised": 0}, "reason_counts": {}}
        for count, state, expected in ((5, "loaded", False), (5, "unavailable", True), (None, "loaded", True), (0, "unavailable", True)):
            with self.subTest(count=count, state=state):
                detail = self.detail_with_count(count, tmp={"intel_deps": dict(deps, compromised_list=state)})
                self.assertEqual((lost in detail.split("\n"), "一致した依存: 0 件" in detail), (expected, not expected))
        with mock.patch.object(report_render.knowledge, "load", side_effect=report_render.knowledge.KnowledgeError("読めない")):
            self.assertEqual((report_render._compromised_count(), report_render._compromised_names()), (None, {}))

    def test_only_when_the_dependencies_were_examined(self):
        """依存を診断した実行には、一覧の大きさと、一致した依存の数を分けて書く（一覧の数を、見つかった数と読み違えないように）。依存を診断して
        いない実行（種類を選んでいない・再確認・報告書だけ）には出さない（照合したと読まれないように）"""
        for counts, shown in (({}, "記録なし"), ({"compromised": 0}, "0 件"), ({"compromised": 2}, "2 件")):
            with self.subTest(counts=counts):
                row = "- %s: %s" % (sections.COMPROMISED_HEAD, sections.COMPROMISED_NOTE % (5, shown))
                self.assertIn(row, self.detail_with_count(5, tmp={"intel_deps": {"counts": counts, "reason_counts": {}}}))
        for spec in ({"args": {"areas": ["static"]}}, {"mode": "retest", "events": [{"name": "retest_selected", "finding_ids": [1]}]}, {"args": {"report_only": True, "areas": []}}):
            with self.subTest(spec=spec):
                self.assertNotIn(sections.COMPROMISED_HEAD, self.detail_with_count(5, **spec))


class Unrecorded(unittest.TestCase):
    """照合では勧告か侵害版の一覧に当たったのに、指摘に入っていないものがある依存を、診断担当者の対応事項に出す（解釈の担当の書き落としと、引用の不一致で取り込めなかった
    ものを、黙って落とさない）"""

    WEB, ADMIN = "package-lock.json", "admin/package-lock.json"

    def tearDown(self):
        output.configure(sanitizer=None)

    @staticmethod
    def package(name, version, advisory, **extra):
        return dict({"ecosystem": "npm", "name": name, "version": version, "advisory": advisory, "kev": False, "epss": None, "cvss": []}, **extra)

    def reports(self, findings, public, listed=(), advisories=(), **spec):
        """(要約, 詳細, HTML)。public は (名前, 版, パスの並び)・listed は一覧に当たったもの (項目, 名前, 版, パス)・advisories は照会に当たったもの (名前, 版, 勧告)"""
        name = lambda item: {"ecosystem": "npm", "name": item[0], "version": item[1]}  # noqa: E731
        deps = {
            "counts": {"compromised": len(listed)}, "reason_counts": {}, "public": [dict(name(item), locations=[{"path": path, "line": 3} for path in item[2]]) for item in public],
            "compromised": [dict(name(item[1:]), entry_id=item[0], path=item[3], line=3) for item in listed],
        }
        results = {"counts": {}, "packages": [dict(name(item), status="ok", advisories=[item[2]]) for item in advisories]}
        fixture = Fixture(dict(spec, asset="self", findings=findings, tmp={"intel_deps": deps, "intel_results": results}))
        try:
            code, envelope, _line = capture(report_render.main, ["report", "render", "--run", RUN], fixture.env.deps)
            self.assertEqual(code, 0, envelope)
            summary, detail = (data.decode("utf-8") for data in read_reports(envelope))
            with open(envelope["data"]["html_path"], encoding="utf-8") as handle:
                return summary, detail, handle.read()
        finally:
            fixture.close()

    def without_places(self, expected):
        """要約の形: 依存の記録のパスを除き、同じ版は 1 つにまとめる"""
        head, _paren, rest = expected.partition("（")
        texts = rest[:-1].split("、")
        for path in (self.ADMIN, self.WEB):
            texts = [text.replace("。%s）" % path, "）").replace("（%s）" % path, "") for text in texts]
        return "%s（%s）" % (head, "、".join(dict.fromkeys(texts)))

    def test_lost_matches(self):
        deps = {"n": 1, "area": "deps", "viewpoint": "VP-INC-SC-01", "path": self.WEB, "level": "unrated"}
        debug, lodash = ("debug", "4.4.2", [self.WEB, self.ADMIN]), ("lodash", "4.17.15", [self.WEB])
        by_list = dict(deps, package=self.package("debug", "4.4.2", "CMP-07", data_source="compromised"))
        by_name = dict(deps, package=self.package("debug", "4.4.2", "GHSA-4x49-vf9v-38px"))
        other = {"advisory_id": "GHSA-2222-3333-4444", "aliases": ["CVE-2020-1"]}
        both = [by_list, dict(by_list, n=2, path=self.ADMIN)]
        fixed = dict(by_list, n=2, path=self.ADMIN, state="fixed", regression={"result": "resolved", "range": "static_only", "version_check": "declared", "confidence": "firm"})
        accepted = dict(by_list, n=2, path=self.ADMIN, state="accepted", suppression={"kind": "accepted", "reason": "理由", "expires": "2027-03-31"})
        used = dict(deps, n=3, package=self.package("lodash", "4.17.15", "CVE-2020-1"))  # 別名で記録したもの
        listed = [("CMP-07", "debug", "4.4.2", self.WEB)]
        rows = (
            ("どれも記録がある", both + [used], [debug, lodash], listed, [("lodash", "4.17.15", other)], None),
            ("もう 1 つの依存の記録の分が無い", [by_list], [debug], listed, [], "1 件の確認（debug 4.4.2（侵害された版。%s））" % self.ADMIN),
            ("受容した指摘は、記録がある", [by_list, accepted], [debug], listed, [], None),
            ("検証の AI が誤検知にした後で、悪性と分かった", [by_list, dict(by_name, n=2, path=self.ADMIN, state="withdrawn")], [debug], listed, [], "1 件の確認（debug 4.4.2（侵害された版。%s））" % self.ADMIN),
            ("人が誤検知と決めたもの", [by_list, dict(by_name, n=2, path=self.ADMIN, state="withdrawn", suppression={"kind": "false_positive", "reason": "理由", "expires": "2027-03-31"})],
             [debug], listed, [], None),
            ("検証の AI が誤検知にした、普通の勧告", [dict(used, n=1, state="withdrawn")], [lodash], [], [("lodash", "4.17.15", other)], None),
            ("同じ依存の、ほかの勧告の指摘だけがある", [used], [lodash], [], [("lodash", "4.17.15", {"advisory_id": "GHSA-3333-4444-5555", "aliases": []})], "1 件の確認（lodash 4.17.15（%s））" % self.WEB),
            ("直った版が戻ったのに、書き落とした", [by_list, fixed], [debug], listed, [], "1 件の確認（debug 4.4.2（侵害された版。%s））" % self.ADMIN),
            ("社内の取得元の記録にもある（照会しない分）", [by_list], [("debug", "4.4.2", [self.WEB])], listed + [("CMP-07", "debug", "4.4.2", self.ADMIN)], [],
             "1 件の確認（debug 4.4.2（侵害された版。%s））" % self.ADMIN),
            ("1 つの版に、悪性の報告と、ほかの勧告が当たる", [], [("lodash", "4.17.15", [self.WEB])], [],
             [("lodash", "4.17.15", {"advisory_id": "MAL-2026-1", "aliases": []}), ("lodash", "4.17.15", other)], "1 件の確認（lodash 4.17.15（侵害された版。%s））" % self.WEB),
            ("同じ事案の勧告で記録したもの", [by_name, dict(by_name, n=2, path=self.ADMIN)], [debug], listed, [], None),
            ("指摘が 1 件も無い", [], [debug, lodash], listed, [("lodash", "4.17.15", other)],
             "3 件の確認（debug 4.4.2（侵害された版。%s）、debug 4.4.2（侵害された版。%s）、lodash 4.17.15（%s））" % (self.ADMIN, self.WEB, self.WEB)),
            ("照会で一覧の項目に当たった勧告", [], [lodash], [], [("lodash", "4.17.15", dict(other, compromised=["CMP-99"]))], "1 件の確認（lodash 4.17.15（侵害された版。%s））" % self.WEB),
            ("同じ部品の別の版の指摘だけがある", both, [debug, ("debug", "4.4.1", [self.WEB])], listed, [("debug", "4.4.1", other)], "1 件の確認（debug 4.4.1（%s））" % self.WEB),
        )
        head = "勧告か侵害された版の一覧に当たったのに、対応が必要な指摘に入っていないものがある依存 "
        reason = "依存の記録の照合では当たっていますが、対応が必要な指摘として記録されていないため"  # 修正確認済みと撤回の記録がある場合も、正しい言い方
        for what, findings, public, matched, advisories, expected in rows:
            with self.subTest(what=what):
                summary, detail, page = self.reports(findings, public, matched, advisories)
                self.assertEqual((head in summary, head in detail), (expected is not None,) * 2)
                if expected:
                    self.assertIn("- 診断担当者の対応事項: %s%s。対応の目安: 直ちに。理由: %s。" % (head, expected, reason), detail)
                    # 要約には、所在（依存の記録のパス）を書かない
                    self.assertIn("- 診断担当者の対応事項: %s%s。" % (head, self.without_places(expected)), summary)
                    self.assertNotIn("package-lock.json", summary)
                self.assertEqual("<li><p>%s%s</p>" % (head, expected) in page, expected is not None)

    def test_lost_matches_are_not_called_done(self):
        """対応が必要な指摘に入っていないものがある依存があれば、件数のすぐ後に、そう書く。解釈の担当が「異常なし」と書いていても、依存の診断項目を「指摘なし」に
        せず、診断範囲を「完了」にしない"""
        events = [{"name": "ledger_ingest", "coverage_all": "clean"}, {"name": "ledger_ingest", "coverage": [["VP-INC-FW-01", "blocked", "lookup_failed:2"]]}]
        spec = {"events": events, "args": {"areas": ["static", "config", "deps"]}}
        public, listed = [("debug", "4.4.2", [self.WEB])], [("CMP-07", "debug", "4.4.2", self.WEB)]
        note = "勧告か侵害された版の一覧に当たったのに、対応が必要な指摘に入っていないものがある依存が 1 件あります（「診断担当者の対応事項」を参照）。"
        for matched, lost in ((listed, True), ([], False)):
            with self.subTest(lost=lost):
                summary, detail, page = self.reports([], public, matched, [], **spec)
                for text in (summary, detail):
                    self.assertEqual("対応が必要な指摘は 0 件です。" + note in text, lost)
                self.assertEqual('<p class="premise">' + note in page, lost)
                rows = [line for line in detail.split("\n") if line.startswith(("| VP-INC-SC-01 |", "| VP-INC-FW-01 |"))]
                self.assertEqual(len(rows), 2)
                for row in rows:
                    # 指摘に入っていない依存があることを、ほかの未判定の理由（綴りの順で先のもの）より先に示す
                    other = "指摘なし" if "VP-INC-SC-01" in row else "未実施（照会の失敗。影響 2 件）"
                    self.assertEqual(("未実施（照合では当たったのに、対応が必要な指摘に入っていない依存がある）" in row, other in row), (lost, not lost), row)
                static = next(line for line in detail.split("\n") if line.startswith("| VP-ASW-01 |"))
                self.assertIn("指摘なし", static)
                self.assertIn("- 診断範囲: 未完了。", summary)

    def test_many_lost_matches(self):
        """多ければ残りを数で示す。侵害された版を先に並べ、ほかの勧告の後ろに隠さない"""
        public = [("a%d" % n, "1.0.0", [self.WEB]) for n in range(5)] + [("z%d" % n, "1.0.0", [self.WEB]) for n in range(4)]
        advisories = [(name, version, {"advisory_id": ("MAL-2026-1" if name[0] == "z" else "GHSA-2222-3333-4444"), "aliases": []}) for name, version, _paths in public]
        detail = self.reports([], public, [], advisories)[1]
        shown = "、".join("z%d 1.0.0（侵害された版。%s）" % (n, self.WEB) for n in range(4))
        self.assertIn("対応が必要な指摘に入っていないものがある依存 9 件の確認（%s、ほか 5 件）。" % shown, detail)


if __name__ == "__main__":
    unittest.main()
