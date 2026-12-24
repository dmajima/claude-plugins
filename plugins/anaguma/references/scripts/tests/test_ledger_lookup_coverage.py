"""照会の一部の失敗と網羅の表の L1（LD-74・AC-42・AC-19）。表は tables/ld74_lookup_coverage.json。

- 照会の結果（intel-results.json）に照会の失敗（counts の failed と partial）が 1 件でもあれば、依存の packet の取り込み（B20）で、
  依存の段の観点のエージェントの clean をそのまま網羅の値にしない。報告書（B28）の網羅の表で、clean だけの観点は
  「未実施（照会の失敗。影響 N 件）」、指摘のある観点は「実施済み（一部未判定）」になり、「異常なし」「実施済み」にしない。
  「診断の種類」の表の依存の行も「未実施（照会の失敗。影響 N 件）」にする（report_render.py の _area_skips が coverage.py の
  lookup_failed_area を呼ぶ）
- 失敗なしと、KEV の掲載だけ確かめられない（照会の失敗に数えない）ときは従来どおり。全件が失敗したとき（依存の packet が
  出ない）の既存の扱いは変えない（LD-74 の (2)）
- 影響の件数は、報告書の「照会に失敗した依存」の件数と同じ
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import re
import unittest

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

import ledger_support as support  # noqa: E402
import scope as scope_common  # noqa: E402
from core import window  # noqa: E402
from ledger import ledger  # noqa: E402
from report import outline, report_render, sections  # noqa: E402
from scope import plan as plan_mod  # noqa: E402
from scope import scope_guard  # noqa: E402

RUN = support.RUN
FW01 = "VP-INC-FW-01"
ARGS = {
    "mode": "audit", "non_interactive": False, "areas": ["deps"], "report_only": False, "scope_only": False,
    "finding_ids": [], "report_id": None, "need_target": False,
}
COVERAGE_ROW = re.compile(r"^\| (VP-[A-Z0-9-]+) \| .*? \| ([^|]+?) \| ([^|]+?) \|$")
AREA_ROW = re.compile(r"^\| %s \| ([^|]+?) \| [^|]+ \|$" % re.escape(sections.AREA_TEXTS["deps"]))  # 診断の種類・状況・判定した診断項目
FAILED_ROW = "| 照会に失敗した依存 | %d 件 | 判定不能（照会の失敗） |"


def deps_viewpoints():
    """依存の段で判定する観点（inventory/work.py の area_viewpoints と同じ条件: 0.1.0・areas に deps・網羅の出し方が audit）"""
    return sorted(
        vid
        for vid, item in ledger.viewpoint_table().items()
        if item.get("release") == "0.1.0" and "deps" in (item.get("areas") or []) and item.get("coverage_scope") == "audit"
    )


def advisory(advisory_id, kev_status):
    """照会の結果の助言（intel/intel_net.py の形。値は合成）"""
    return {
        "advisory_id": advisory_id,
        "aliases": [],
        "record_ids": [advisory_id],
        "detail_status": "ok",
        "cvss": [],
        "severity_label": {"level": "high", "source": advisory_id},
        "cwe_ids": ["CWE-79"],
        "kev_status": kev_status,
        "kev": None,
        "epss_status": "ok",
        "epss": {"score": 0.001, "percentile": 0.2, "date": "2026-11-22"},
        "fetched_at": "2026-11-23T00:00:00Z",
        "data_source": "osv",
    }


def intel_doc(row):
    """照会の結果（bb.intel-results/1。counts と reason_counts は intel_net の _document と同じ数え方）"""
    packages = []
    for spec in row["packages"]:
        failed = spec["status"] == "failed"
        advisories = [advisory(aid, row["kev"]) for aid in spec["advisories"]]
        packages.append(
            {
                "ecosystem": "PyPI", "name": spec["name"], "version": spec["version"], "status": spec["status"],
                "advisory_count": None if failed else len(advisories), "advisories": advisories, "withdrawn_excluded": [],
                "freshness": None if failed else "fresh", "fetched_at": None if failed else "2026-11-23T00:00:00Z", "age_s": None if failed else 0.0,
                "error": spec.get("error"), "reasons": ["LOOKUP_FAILED"] if spec["status"] in ("failed", "partial") else [],
            }
        )
    every = [adv for pkg in packages for adv in pkg["advisories"]]
    counts = {
        "packages": len(packages),
        "ok": sum(1 for pkg in packages if pkg["status"] == "ok"),
        "partial": sum(1 for pkg in packages if pkg["status"] == "partial"),
        "failed": sum(1 for pkg in packages if pkg["status"] == "failed"),
        "not_approved": 0, "invalid": 0,
        "with_advisories": sum(1 for pkg in packages if pkg["advisories"]),
        "advisories": len(every), "cache_stale": 0, "kev_listed": 0,
        "kev_unknown": sum(1 for adv in every if adv["kev_status"] == "unknown"),
        "epss_unknown": 0, "epss_missing": 0, "compromised": 0,
    }
    lookup_failed = counts["failed"] + counts["partial"]
    reasons = ["LOOKUP_FAILED"] if lookup_failed or counts["kev_unknown"] else []
    return {
        "schema": ledger.INTEL_RESULTS_SCHEMA, "run_id": RUN, "created_at": support.iso(support.START), "packages": packages, "counts": counts,
        "reasons": reasons, "reason_counts": {"LOOKUP_FAILED": lookup_failed} if reasons else {}, "sources": {},
        "query_summary": {"requests": 1, "by_destination": {}},
    }


class LookupFailureCoverage(unittest.TestCase):
    def test_ac42_lookup_failure_rows(self):
        table = support.load_table("ld74_lookup_coverage.json")
        self.assertIn("LD-74", table["ld"])
        viewpoints = deps_viewpoints()
        self.assertIn(FW01, viewpoints)
        self.assertGreater(len(viewpoints), 1)
        for row in table["rows"]:
            with self.subTest(id=row["id"], what=row["what"]):
                env = support.Env()
                try:
                    self.check_row(env, row, viewpoints)
                finally:
                    env.close()

    def check_row(self, env, row, viewpoints):
        expect = row["expect"]
        lines = ["%s==%s" % (spec["name"], spec["version"]) for spec in row["packages"]]
        env.write_target("requirements.txt", "\n".join(lines) + "\n")
        self.prepare_run(env, len(lines))
        env.write_intel(intel_doc(row))
        with_advisories = [spec for spec in row["packages"] if spec["advisories"]]
        # 依存の packet は助言のある依存だけで作る（inventory/work.py）。全件が失敗した行は助言が 0 件で packet が出ない
        self.assertEqual(bool(with_advisories), row["packet"])
        if row["packet"]:
            data = self.ingest_deps(env, row, viewpoints, with_advisories)
            self.assertEqual(len(data["created"]), sum(len(spec["advisories"]) for spec in with_advisories), data)
        detail = self.render(env)
        rows, area = self.coverage_rows(detail)
        self.assertEqual(rows.get(FW01), tuple(expect["fw01"]))
        for vid in viewpoints:
            if vid != FW01:
                self.assertEqual(rows.get(vid), tuple(expect["others"]), vid)
        self.assertEqual(area, expect["area"])
        # 影響の件数は、報告書の「照会に失敗した依存」の件数と同じ。失敗なしでは「照会に失敗した依存」の行が無い
        if expect["failed"]:
            self.assertIn(FAILED_ROW % expect["failed"], detail)
        else:
            self.assertNotIn("照会に失敗した依存", detail)
            self.assertNotIn("照会の失敗", "\n".join("%s %s" % pair for pair in rows.values()))

    def prepare_run(self, env, public_count):
        """audit の実行（areas は deps）・登録した範囲と計画（照会して実行）"""
        env.start_run(RUN, mode="audit", args=dict(ARGS))
        state = window.load_state(env.deps, RUN)
        loc = scope_common.location(env.deps, state)
        scope_guard.save_scope(env.deps, loc, scope_guard.new_scope(env.deps, state, "self"), RUN)
        plan = {
            "schema": "bb.plan/1",
            "run_id": RUN,
            "mode": "audit",
            "target_key": env.key,
            "created_at": support.iso(support.START),
            "areas": ["deps"],
            "inventory_sha256": None,
            "intel": {"query": True, "destinations": [], "public_count": public_count, "excluded_count": 0, "list_sha256": None},
            "dynamic": None,
            "variants": [],
            "deferred": 0,
            "limits": {},
            "body": ["試験の計画"],
        }
        plan["plan_hash"] = scope_common.plan_digest(plan)
        self.assertEqual(plan_mod.validate_plan(plan), [])
        scope_common.write_registered(env.deps, loc, scope_common.run_rel(RUN, "plan.json"), "plan", plan, RUN)

    def ingest_deps(self, env, row, viewpoints, with_advisories):
        """依存の packet を B20 で取り込む（助言のある依存ごとに VP-INC-FW-01 の指摘、ほかの観点は網羅の欄で clean）"""
        line_of = dict((spec["name"], number) for number, spec in enumerate(row["packages"], 1))
        packet = {
            "schema": "bb.packet/1",
            "agent": "dependency-analyst",
            "area": "deps",
            "attempt": 1,
            "viewpoint_ids": viewpoints,
            "rule_ids": [],
            "candidate_ids": [],
            "advisory_ids": [aid for spec in with_advisories for aid in spec["advisories"]],
            "target_refs": [],
            "candidates": [],
            "packages": [
                {
                    "ecosystem": "PyPI", "name": spec["name"], "version": spec["version"], "status": spec["status"],
                    "advisories": [{"advisory_id": aid, "aliases": []} for aid in spec["advisories"]], "compromised": [],
                    "locations": [{"path": "requirements.txt", "line": line_of[spec["name"]]}],
                }
                for spec in with_advisories
            ],
            "targets": [],
            "paths": ["requirements.txt"],
        }
        items = [
            support.item(FW01, "requirements.txt", "%s==%s" % (spec["name"], spec["version"]), advisory_ids=list(spec["advisories"]), rationale="照会の助言がある版を使っている（合成）")
            for spec in with_advisories
        ]
        coverage = [{"viewpoint_id": vid, "paths": ["requirements.txt"], "result": "finding" if vid == FW01 else "clean"} for vid in viewpoints]
        env.write_packet("p0001", packet)
        env.write_inbox("out-p0001.txt", support.agent_response(support.output_doc("p0001", items, coverage, agent="dependency-analyst")))
        code, envelope = support.call_main(ledger.main, ["ledger", "ingest", "--run", RUN, "--inbox", "out-p0001.txt"], env.deps)
        self.assertEqual(code, 0, envelope)
        self.assertEqual(envelope["data"]["rejected"], [], envelope["data"])
        return envelope["data"]

    def render(self, env):
        code, envelope = support.call_main(report_render.main, ["report", "render", "--run", RUN], env.deps)
        self.assertEqual(code, 0, envelope)
        with open(envelope["data"]["detail_path"], "r", encoding="utf-8") as handle:
            return handle.read()

    @staticmethod
    def coverage_rows(detail):
        """「項目別の結果」の表の行（観点 ID → (結果, 区分)）と、「診断した範囲」の表の依存の行"""
        rows = {}
        area = None
        section = None
        for line in detail.splitlines():
            if line.startswith("### "):
                section = line
                continue
            match = COVERAGE_ROW.match(line)
            if match:
                rows[match.group(1)] = (match.group(2).strip(), match.group(3).strip())
            match = AREA_ROW.match(line)
            if match and section == "### " + outline.section("covered"):
                area = match.group(1).strip()
        return rows, area


if __name__ == "__main__":
    unittest.main()
