# 対応の案内の試験: 1 つの部品に当たる勧告の、状態・確度・経路・KEV・重大度・箇所の全部の組み合わせで報告書を組み立てる
# - 対応が必要な指摘は、修正・推定の確認・再確認のどれかの案内に必ず出し、同じ案内を 2 か所に書かない
# - 優先対応事項の重大度・順・影響の文・目安は、指摘一覧とそろえる（KEV に載っていない推定は、順と重大度を上げない）
# - 組み合わせで決まる所（report_render の main_task・weighed_views・recheck_targets・follow_up_items）は、例を挙げる試験だけでは漏れが
#   残ったので、全部の組を見る。材料は 1 回だけ作り、指摘だけを差し替える
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import itertools
import os
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import test_report_render as trr  # noqa: E402
from core import output  # noqa: E402
from ledger import severity  # noqa: E402
from report import findings, grouping, report_render  # noqa: E402

ACTIVE = ("open", "fix_pending")
STATES = {
    "open": {},
    "fix_pending": {"state": "fix_pending", "regression": {"result": "indeterminate", "reasons": ["NO_ENV"]}},
    "fixed": {"state": "fixed", "regression": {"result": "resolved", "range": "static_only", "version_check": "declared", "confidence": "firm"}},
}
# (状態, 追跡のしかた, KEV に載っているか, 照会元の区分)。traced = 経路がある・lost = 確度は追跡済みだが今の分析に経路が無い・guess = 推定
KINDS = tuple(itertools.product(sorted(STATES), ("traced", "lost", "guess"), (True, False), ("low", "critical")))
FEW = tuple(kind for kind in KINDS if kind[0] != "fixed" and kind[1] != "lost")
SAME, APART = ("a", "a", "a"), ("a", "b", "c")  # 同じ箇所・別の箇所（依存の記録のファイル）
CROWD = tuple({"n": n, "path": "src/%d.py" % n, "viewpoint": "VP-ASW-%02d" % n, "level": "high"} for n in (4, 5, 6))


def package(n, kind, folder):
    """同じ部品の勧告の指摘の材料"""
    state, trust, kev, level = kind
    known = {"ecosystem": "npm", "name": "lib", "version": "1.0.0", "advisory": "GHSA-0000-0000-000%d" % n, "kev": kev, "epss": None, "cvss": [], "flow": trust == "traced"}
    item = {"n": n, "area": "deps", "viewpoint": "VP-INC-FW-01", "path": "%s/package-lock.json" % folder, "line": [1, 1], "level": level, "package": known}
    return dict(item, confidence="tentative" if trust == "guess" else "firm", **STATES[state])


def expected_level(kind):
    _state, trust, kev, level = kind
    if level == "critical" or not kev:
        return level
    return "critical" if trust == "traced" else "high"


class Handling(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = trr.Fixture({"asset": "self", "findings": [package(1, KINDS[0], "a")]})
        cls.material = report_render.collect(cls.fixture.env.deps, trr.RUN)
        cls.built = {}

    @classmethod
    def tearDownClass(cls):
        cls.fixture.close()
        output.configure(sanitizer=None)

    def finding(self, item):
        """材料から作った指摘（同じ材料は 1 回だけ作る。報告書は指摘を書き換えない）"""
        key = repr(item)
        if key not in self.built:
            self.built[key] = self.fixture._finding(item)
        return self.built[key]

    def report(self, kinds, folders, crowd):
        items = [package(n, kind, folder) for n, (kind, folder) in enumerate(zip(kinds, folders), 1)]
        return report_render.Report(dict(self.material, findings=[self.finding(item) for item in items + list(CROWD if crowd else ())]))

    def check(self, kinds, folders, crowd):
        """食い違いの並び（無ければ空）"""
        report = self.report(kinds, folders, crowd)
        group = next(item for item in report.groups if item.kind == grouping.KIND_PACKAGE)
        active = [view for view in group.views if view["state"] in ACTIVE]
        levels = [view["level"] for view in sorted(group.views, key=lambda view: view["id"])]
        bad = [] if levels == [expected_level(kind) for kind in kinds] else ["重大度が %s" % levels]
        items = dict((item["number"], item) for item in report.recommendation_items())
        rest = [item.number for item in report.rest_groups()]
        if sorted(list(items) + rest) != [item.number for item in report.active_groups()]:
            bad.append("優先対応事項と「このほか」を足しても、対応が必要な指摘の全部にならない")
        if not active:
            return bad + ([] if report.handling(group) is None else ["対応の要らない指摘に、対応が付く"])
        return bad + self.told(report, group, active, items) + self.weighed(report, group, active, items)

    @staticmethod
    def told(report, group, active, items):
        """どの指摘にも案内があり、重ねていないか"""
        bad = []
        task, targets = report.main_task(group)
        ahead = frozenset(view["id"] for view in targets) if group.number in items else frozenset()
        confirm = next((item["what"] for item in report.follow_up_items() if item["what"].startswith("推定の指摘の確認")), "")
        recheck = frozenset(view["id"] for _spot, views in report.recheck_targets() for view in views)
        for view in active:
            spot = next(item for item in group.spots if view in item.views)
            if view["confidence"] == "tentative":
                first, later = task == findings.NEED_CONFIRM and view["id"] in ahead, spot.number in confirm
                if not first and not later:
                    bad.append("推定の確認の案内が無い")
                if first and "指摘 ID %d 件" % len(report.waiting) in confirm:
                    bad.append("推定の確認を 2 か所に書いている")
            elif view["state"] == "open":
                if task != findings.NEED_FIX or view not in targets:
                    bad.append("修正の案内が無い")
            else:
                first, later = task == findings.NEED_RECHECK and view["id"] in ahead, view["id"] in recheck
                to_fix = any(other["state"] == "open" and other["confidence"] != "tentative" for other in spot.views)
                if not (first or later or to_fix):
                    bad.append("再確認の案内が無い")
                if first and later:
                    bad.append("再確認を 2 か所に書いている")
        return bad

    @staticmethod
    def weighed(report, group, active, items):
        """優先対応事項の重大度・順・目安・影響の文が、一覧とそろうか"""
        bad = []
        task, targets = report.main_task(group)
        listed = [view for view in active if severity.kev_listed(view["finding"])]
        quiet = [view for view in active if view["confidence"] == "tentative" and view not in listed]  # KEV に載っていない推定
        counted = active if task == findings.NEED_CONFIRM else [view for view in active if view not in quiet]
        top, item = findings.level_of(counted), items.get(group.number)
        if item and item["level"] != top:
            bad.append("優先対応事項の重大度が %s（数えるべき指摘では %s）" % (item["level"], top))
        if item and ("推定" in item["ids"].partition("。指摘 ID")[0]) != (task == findings.NEED_CONFIRM):
            bad.append("推定の断りが、対応内容と合わない")
        if task != findings.NEED_FIX and findings.level_of(targets) != top:
            bad.append("いちばん重い指摘の案内を、先に書いていない")
        if not quiet and list(items) != sorted(items):
            bad.append("優先対応事項の順が、一覧と違う")
        when = report.handling(group)[1]
        if any(view["level"] == "critical" and view["confidence"] != "tentative" for view in active) and when != "直ちに":
            bad.append("追跡済みの Critical があるのに、目安が「%s」" % when)
        if listed and when not in ("直ちに", "次のリリースまで"):
            bad.append("KEV に載っているのに、目安が「%s」" % when)
        used = any(severity.applies(view["finding"]) for view in listed)
        for text in [report.impact_sentence(group, group.views)] + ([item["impact"]] if item else []):
            if listed and ("コードで確認しました" in text) != used:
                bad.append("影響の文が、確かめた範囲と合わない")
        return bad

    def run_all(self, rows):
        wrong = {}
        for kinds, folders, crowd in rows:
            for line in self.check(kinds, folders, crowd):
                wrong.setdefault(line, []).append((kinds, folders[: len(kinds)], crowd))
        self.assertEqual(["%s: %d 通り（例: %s）" % (line, len(found), found[0]) for line, found in sorted(wrong.items())], [])

    def test_two_advisories(self):
        pairs = tuple(itertools.combinations_with_replacement(KINDS, 2))
        self.run_all(itertools.product(pairs, (SAME, APART), (False, True)))

    def test_three_advisories(self):
        triples = tuple(itertools.combinations_with_replacement(FEW, 3))
        self.run_all(itertools.product(triples, (SAME, APART), (False,)))


if __name__ == "__main__":
    unittest.main()
