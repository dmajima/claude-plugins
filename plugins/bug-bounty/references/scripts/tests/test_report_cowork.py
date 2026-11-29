# 報告書の Cowork の網羅の行の L1（12-desktop-cowork-design の 3.7・LD-119 の (1)(3)・U12。原則 6）
# - Cowork（state.json の surface の面が cowork か基点が work）の retest: 調べていない範囲の表（要約と詳細の 1 部）に
#   「Cowork の動的確認 … 未実施（この版の範囲外）」の行、詳細の 5 部に 3 要素と理由コード OUT_OF_RELEASE_SCOPE（細目の表示名）
# - audit と、CLI・Code の面・面の記録の無い実行には出ない。報告書の形（要約は 50 行以内）は変えない
# - B19 が Cowork の顧客の資産で照会しなかった依存（out_of_release_scope）を、表・実施概要・5 部の依存の記録と照会で数える
# 材料は tests/test_report_render.py の Fixture で作る（通信をしない）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import types
import unittest
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import test_report_render as trr  # noqa: E402
import probe  # noqa: E402
from core import output, paths, reasons, surface, window  # noqa: E402
from intel import intel_net  # noqa: E402
from report import report_render  # noqa: E402

RUN = trr.RUN
CODE = "OUT_OF_RELEASE_SCOPE"
LINE = "Cowork の動的確認: 未実施（この版の範囲外）"
RETEST = {"mode": "retest", "findings": [{"n": 1, "state": "fix_pending"}], "events": [{"name": "retest_selected", "finding_ids": [1]}]}
AUDIT = {"findings": [{"n": 1}]}
RECORDS = {
    "cowork": {"name": "cowork", "provisional": False, "base": "work", "topology": "split", "side": "vm", "entrypoint": None, "reason": "vm_cowork"},
    "unknown_work": {"name": "unknown", "provisional": False, "base": "work", "topology": "split", "side": "vm", "entrypoint": None, "reason": "split_check"},
    "cli": {"name": "cli", "provisional": False, "base": "home", "topology": "same", "side": "host", "entrypoint": "cli", "reason": "host_cli"},
    "desktop": {"name": "desktop-code", "provisional": True, "base": "home", "topology": "same", "side": "host", "entrypoint": "test-desktop-entry", "reason": "host_desktop"},
}
WITHHELD_RESULTS = {
    "counts": {"packages": 2, "ok": 0, "partial": 0, "failed": 0, "not_approved": 0, "out_of_release_scope": 2, "with_advisories": 0},
    "packages": [
        {"ecosystem": "PyPI", "name": "requests", "version": "2.31.0", "status": "out_of_release_scope", "advisories": [], "reasons": [CODE]},
        {"ecosystem": "npm", "name": "left-pad", "version": "1.3.0", "status": "out_of_release_scope", "advisories": [], "reasons": [CODE]},
    ],
    "reasons": [CODE],
    "reason_counts": {CODE: 2},
    "query_summary": {"requests": 0, "by_destination": {"api.osv.dev": 0, "api.first.org": 0, "www.cisa.gov": 0}},
    "release_scope": {"code": CODE, "detail": "egress_tls_relay"},
}


def render(spec, surface_name=None, base_kind=False):
    """(終了コード, 要約, 詳細)。surface_name は state.json の surface に置く記録（None なら欄を置かない）。base_kind に
    home・work・None を渡すと、起動した venv の場所から求めた基点の種類（paths.base_kind）をその値にする（False なら差し替えない）"""
    fixture = trr.Fixture(spec)
    try:
        if surface_name is not None:
            state = window.load_state(fixture.env.deps, RUN)
            state["surface"] = dict(RECORDS[surface_name])
            window.save_state(fixture.env.deps, RUN, state)
        argv = ["report", "render", "--run", RUN]
        if base_kind is False:
            code, envelope, _line = trr.capture(report_render.main, argv, fixture.env.deps)
        else:
            with mock.patch.object(paths, "base_kind", return_value=base_kind):
                code, envelope, _line = trr.capture(report_render.main, argv, fixture.env.deps)
        summary, detail = trr.read_reports(envelope)
        return code, summary.decode("utf-8"), detail.decode("utf-8")
    finally:
        fixture.close()


def section(detail, heading):
    start = detail.index(heading + "\n")
    end = detail.find("\n## ", start + len(heading))
    return detail[start : end if end >= 0 else len(detail)]


def label(detail_id):
    for item in reasons.book().get(CODE)["details"]:
        if item["id"] == detail_id:
            return item["label"]
    raise AssertionError("細目が無い: " + detail_id)


def expected_block():
    item = reasons.book().get(CODE)
    return "\n".join(
        [
            LINE,
            "- 何が起きたか: " + item["what"],
            "- 影響: 動的確認を行わず、静的の再検査だけを行う",
            "- 次の手段: " + item["next"] + " " + report_render.COWORK_DYNAMIC_NEXT,
            "- 理由コード: %s（細目: %s）" % (CODE, label("cowork_dynamic")),
        ]
    )


class CoworkDynamicReport(unittest.TestCase):
    def tearDown(self):
        output.configure(sanitizer=None)

    def test_ld119_retest_on_cowork(self):
        for name in ("cowork", "unknown_work"):
            with self.subTest(surface=name):
                code, summary, detail = render(RETEST, name)
                self.assertEqual(code, 0)
                self.assertLessEqual(summary.count("\n"), report_render.SUMMARY_MAX_LINES)
                row = "| Cowork の動的確認 | 計画なし | 未実施（この版の範囲外） |"
                self.assertIn(row, summary)
                self.assertIn(row, section(detail, "## 1 要約"))
                coverage = section(detail, "## 5 網羅の状況")
                self.assertIn(expected_block(), coverage)
                block = coverage[coverage.index(LINE):coverage.index("### 再確認の対象")]
                # 未実施を「解消」と書かない（原則 6）。版を約束しない
                self.assertNotIn("解消", block)
                self.assertNotIn("0.1.x", block)

    def test_ld119_not_shown_elsewhere(self):
        cases = [(RETEST, None), (RETEST, "cli"), (RETEST, "desktop"), (AUDIT, "cowork"), (AUDIT, None)]
        for spec, name in cases:
            with self.subTest(mode=spec.get("mode", "audit"), surface=name):
                code, summary, detail = render(spec, name)
                self.assertEqual(code, 0)
                for text in (summary, detail):
                    self.assertNotIn(LINE, text)
                    self.assertNotIn("| Cowork の動的確認 |", text)

    def test_ld119_base_kind_work_without_record(self):
        # 面の記録が無くても、起動した venv の場所から求めた基点の種類が work なら Cowork の行を出す（home・None なら出さない）
        row = "| Cowork の動的確認 | 計画なし | 未実施（この版の範囲外） |"
        code, summary, detail = render(RETEST, None, base_kind="work")
        self.assertEqual(code, 0)
        self.assertIn(row, summary)
        self.assertIn(expected_block(), section(detail, "## 5 網羅の状況"))
        for kind in ("home", None):
            with self.subTest(kind=kind):
                code, summary, detail = render(RETEST, None, base_kind=kind)
                self.assertEqual(code, 0)
                self.assertNotIn(LINE, detail)
                self.assertNotIn(row, summary)

    def test_ld119_unreadable_table_still_marks_not_performed(self):
        broken = surface.SurfaceError("面の表の形が違います（試験）")
        with mock.patch.object(surface, "load_profiles", side_effect=broken):
            code, summary, detail = render(RETEST, "cowork")
        self.assertEqual(code, 0)
        self.assertIn("| Cowork の動的確認 | 計画なし | 未実施（この版の範囲外） |", summary)
        self.assertIn(expected_block(), section(detail, "## 5 網羅の状況"))

    def test_ld119_dynamic_count(self):
        # 計画の要求の件数（計画が無ければ「計画なし」）
        count = report_render.Report.cowork_dynamic_count
        self.assertEqual(count(types.SimpleNamespace(m={"plan": {"dynamic": {"count": 3}}})), "計画 3 件")
        self.assertEqual(count(types.SimpleNamespace(m={"plan": {"dynamic": None}})), "計画なし")
        self.assertEqual(count(types.SimpleNamespace(m={"plan": None})), "計画なし")
        self.assertEqual(count(types.SimpleNamespace(m={"plan": {"dynamic": {"count": True}}})), "計画なし")


class WithheldIntelReport(unittest.TestCase):
    def tearDown(self):
        output.configure(sanitizer=None)

    def test_ld119_withheld_packages_are_counted(self):
        spec = dict(AUDIT, asset="customer", consent={"selected": ["ai", "personal", "return"]}, tmp={"intel_results": WITHHELD_RESULTS})
        code, summary, detail = render(spec, "cowork")
        self.assertEqual(code, 0)
        self.assertLessEqual(summary.count("\n"), report_render.SUMMARY_MAX_LINES)
        self.assertIn("| 照会していない依存（Cowork の顧客の資産） | 2 件 | 未実施（この版の範囲外） |", summary)
        self.assertIn("・Cowork の顧客の資産で照会していない 2 件（この版の範囲外）", section(detail, "## 2 実施概要"))
        coverage = section(detail, "## 5 網羅の状況")
        item = reasons.book().get(CODE)
        block = "\n".join(
            [
                "- 照会していない依存（Cowork の顧客の資産）: 2 件（未実施（この版の範囲外））",
                "  - 何が起きたか: " + item["what"],
                "  - 影響: 2 件のパッケージは照会していません（未照合）",
                "  - 次の手段: " + item["next"] + " " + report_render.COWORK_EGRESS_NEXT,
                "  - 理由コード: %s（細目: %s）" % (CODE, label("egress_tls_relay")),
            ]
        )
        self.assertIn(block, coverage)
        # audit の Cowork では動的確認の行は出さない（動的確認は retest だけ）
        self.assertNotIn(LINE, detail)

    def test_ld119_no_withheld_keeps_text(self):
        # 照会しなかった依存が無ければ、実施概要の文と表は今のまま
        results = dict(WITHHELD_RESULTS, counts=dict(WITHHELD_RESULTS["counts"], out_of_release_scope=0, ok=2), packages=[], reasons=[], reason_counts={}, release_scope=None)
        code, summary, detail = render(dict(AUDIT, tmp={"intel_results": results}), "cowork")
        self.assertEqual(code, 0)
        for text in (summary, detail):
            # 理由コード OUT_OF_RELEASE_SCOPE の what（細目の並び）は対象外の観点の説明にも出るので、行の言い回しで確かめる
            self.assertNotIn(report_render.INTEL_WITHHELD_LABEL, text)
            self.assertNotIn("Cowork の顧客の資産で照会していない", text)
        self.assertIn("照会の承認なし 0 件）。送ったのは", section(detail, "## 2 実施概要"))


class SharedNames(unittest.TestCase):
    def test_ld119_names_match_writers(self):
        # 報告書の写しの名前と文は、書き手（probe・intel_net）の定数と同じ
        self.assertEqual(report_render.COWORK_DYNAMIC_DETAIL, probe.COWORK_DYNAMIC)
        self.assertEqual(report_render.COWORK_DYNAMIC_NEXT, probe.COWORK_DYNAMIC_NEXT)
        self.assertEqual(report_render.RELEASE_SCOPE_CODE, probe.RELEASE_SCOPE_CODE)
        self.assertEqual(report_render.INTEL_WITHHELD_STATUS, intel_net.RELEASE_SCOPE_STATUS)
        self.assertEqual(report_render.COWORK_EGRESS_DETAIL, intel_net.EGRESS_DETAIL)
        self.assertEqual(report_render.COWORK_EGRESS_NEXT, intel_net.EGRESS_HOLD_NEXT)
        self.assertEqual(report_render.NO_SURFACE, probe.NO_SURFACE)
        self.assertEqual(report_render.NO_SURFACE, intel_net.NO_SURFACE)
        for detail_id in ("cowork_dynamic", "egress_tls_relay"):
            self.assertIn(detail_id, reasons.book().detail_ids[CODE])


if __name__ == "__main__":
    unittest.main()
