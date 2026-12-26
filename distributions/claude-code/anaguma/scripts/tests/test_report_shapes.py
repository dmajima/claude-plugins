"""報告書（B28）は、指摘の種類・状態・受容の記録と、照合の記録・再検査の記録がどう組み合わさっても作れる（長い診断の最後に、例外で報告書を失わないため）。

依存の指摘だけにある欄（版・一覧の項目）を、コードや設定の指摘からも読んでしまう誤りは、1 種類の材料だけの試験では見つからない。組み合わせを全部作り、
例外が無いこと・値の無い欄が文に漏れないこと・要約に所在を書かないことを確かめる。文の中身は、ほかの試験が確かめる。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

import test_report_render as trr  # noqa: E402
from core import output  # noqa: E402
from report import report_render  # noqa: E402

LOCK, OTHER = "web/package-lock.json", "admin/package-lock.json"
JUDGED = {"result": "resolved", "range": "static_only", "version_check": None, "confidence": "firm"}
UNSURE = {"result": "indeterminate", "range": "static_only", "version_check": None, "reasons": ["REMATCH_FAILED"]}


def kept(kind, expires="2027-03-31"):
    return {"suppression": {"kind": kind, "reason": "理由", "expires": expires}}


STATES = (
    dict(state="open"), dict(state="open", confidence="tentative"), dict(kept("accepted", "2026-01-01"), state="open"), dict(state="fix_pending"),
    dict(state="fix_pending", regression=UNSURE), dict(state="fixed", regression=JUDGED), dict(kept("accepted"), state="accepted"),
    dict(state="withdrawn"), dict(kept("false_positive"), state="withdrawn"), dict(kept("accepted", "2026-01-01"), state="withdrawn"),
)


def package(name, version, advisory, aliases=(), kev=False, ecosystem="npm"):
    given = {"ecosystem": ecosystem, "name": name, "version": version, "advisory": advisory, "aliases": list(aliases), "kev": kev, "epss": None, "cvss": []}
    return {"area": "deps", "viewpoint": "VP-INC-SC-01", "path": LOCK, "level": "medium", "package": given}


KINDS = (
    dict(area="static", viewpoint="VP-ASW-01", path="src/a.py"), dict(area="config", viewpoint="VP-ASW-09", path="conf/nginx.conf"),
    package("lodash", "4.17.15", "GHSA-2222-3333-4444"), package("lodash", "4.17.15", "CVE-2020-1", kev=True), package("debug", "4.4.1", "GHSA-2222-3333-4444", kev="unknown"),
    package("debug", "4.4.2", "CMP-07"), package("debug", "4.4.2", "GHSA-4x49-vf9v-38px", ["MAL-2025-46974"]), package("debug", "4.4.2", "MAL-2099-1", ecosystem="PyPI"),
)


def element(verdict, version, listed=()):
    return {"static": verdict, "basis": "x", "codes": [] if verdict != "U" else ["REMATCH_FAILED"], "lines": [[1, 1]], "version": version, "listed": list(listed)}


# 再検査の記録の要素（None は、その指摘の記録が無い）。最後の 2 つは、版の欄が無い記録（ファイルが無くなった・依存でない指摘）
ELEMENTS = (
    None, [], [element("R", "4.4.2", ["CMP-07"])], [element("U", "9.9.9")], [element("V", "9.9.9")], [element("U", "1.14.1", ["CMP-09"]), element("U", "4.4.2", ["CMP-07"])],
    [element("U", None)], [{"static": "U", "basis": "lockfile_missing", "codes": ["REMATCH_FAILED"], "lines": []}], [{"static": "V", "basis": "x", "codes": [], "lines": [[1, 1]]}],
)


def lookups():
    """照合の記録: 無し・当たりなし・侵害版の一覧と勧告に当たったもの（記録のある版と、指摘の無い版。照会の結果が無いときも）"""
    name = {"ecosystem": "npm", "name": "debug", "version": "4.4.2"}
    new = {"ecosystem": "PyPI", "name": "telnyx", "version": "4.87.1"}
    places = [{"path": path, "line": line} for path, line in ((LOCK, 3), (OTHER, None))]
    deps = {"counts": {"compromised": 1}, "reason_counts": {}, "public": [dict(name, locations=places), dict(new, locations=places[:1])],
            "compromised": [dict(name, entry_id="CMP-07", path=LOCK, line=3), dict(new, entry_id="CMP-20", path=None, line=None)]}
    advisories = [{"advisory_id": "GHSA-4x49-vf9v-38px", "aliases": [], "compromised": ["CMP-07"]}, {"advisory_id": "CVE-2020-1", "aliases": ["GHSA-3333-4444-5555"], "compromised": None}]
    empty = {"counts": {"compromised": 0}, "reason_counts": {}, "public": [], "compromised": []}
    results = {"counts": {}, "packages": [dict(name, status="ok", advisories=advisories), dict(new, status="failed", advisories=[])]}
    return ({}, {"intel_deps": empty, "intel_results": {"counts": {}, "packages": []}}, {"intel_deps": deps, "intel_results": results}, {"intel_deps": deps})


class Shapes(unittest.TestCase):
    def tearDown(self):
        output.configure(sanitizer=None)

    def compose(self, findings, mode, tmp, elements=None):
        """報告書の 3 つの本文。elements は、指摘の番号 → 再検査の要素（None は記録なし）"""
        fixture = trr.Fixture({"mode": mode, "asset": "self", "findings": findings, "tmp": tmp})
        try:
            if mode == "retest":
                rows = [
                    {"finding_id": fixture.finding_id(item["n"]), "origin": "s", "requests": [], "elements": [dict(one, kind="advisory" if "package" in item else "quote", path=item["path"]) for one in elements[item["n"]]]}
                    for item in findings if elements[item["n"]] is not None
                ]
                fixture._tmp("retest_static", {"findings": rows, "skipped": []})
                fixture._event({"name": "retest_selected", "finding_ids": [item["n"] for item in findings]})
            summary, detail, report = report_render.compose(report_render.collect(fixture.env.deps, trr.RUN))
            page, _found = report_render.compose_html(report)
        finally:
            output.configure(sanitizer=None)
            fixture.close()
        for text in (summary, detail, page):
            self.assertTrue(text)
            self.assertNotIn("None", text)
        for path in (LOCK, OTHER, "src/a.py", "conf/nginx.conf"):
            self.assertNotIn(path, summary)

    def test_everything_at_once(self):
        """全部の種類と状態の指摘が 1 つの台帳にあるとき、照合の記録と再検査の記録のどの形でも作れる"""
        findings = [dict(kind, n=number, **state) for number, (kind, state) in enumerate(((kind, state) for kind in KINDS for state in STATES), 1)]
        for index, tmp in enumerate(lookups()):
            with self.subTest(mode="audit", lookup=index):
                self.compose(findings, "audit", tmp)
        for shift in range(len(ELEMENTS)):
            with self.subTest(mode="retest", shift=shift):
                self.compose(findings, "retest", lookups()[0], dict((item["n"], ELEMENTS[(item["n"] + shift) % len(ELEMENTS)]) for item in findings))

    def alone(self, kind):
        """1 種類の指摘だけの台帳で、どの状態でも作れる（ほかの指摘が無いときの空の並び）"""
        findings = [dict(kind, n=number, **state) for number, state in enumerate(STATES, 1)]
        for given in [findings] + [[dict(item, n=1)] for item in findings]:
            with self.subTest(states=[item["state"] for item in given]):
                self.compose(given, "audit", lookups()[2])
                self.compose(given, "retest", {}, dict((item["n"], ELEMENTS[-1 if "package" not in kind else 5]) for item in given))

    def test_code_alone(self):
        self.alone(KINDS[0])

    def test_config_alone(self):
        self.alone(KINDS[1])

    def test_dependency_alone(self):
        self.alone(KINDS[2])

    def test_compromised_alone(self):
        self.alone(KINDS[5])

    def test_no_findings(self):
        """指摘が 1 件も無いとき"""
        for index, tmp in enumerate(lookups()):
            with self.subTest(lookup=index):
                self.compose([], "audit", tmp)
        self.compose([], "retest", {}, {})


if __name__ == "__main__":
    unittest.main()
