# 指摘の集約（report/grouping.py）と、親と該当箇所の中身（report/findings.py）・詳細の一覧の試験
# - 親は観点ごと（依存はパッケージごと）、子は場所ごと。同じ場所の指摘は 1 か所にまとめ、いちばん多くの箇所に当たる観点の親に
#   1 回だけ入れる。どの指摘の ID も、集約の前と後で数が変わらない
# - 一覧は親の行の下に該当箇所の行を並べ、題名と所在を省略しない
# - 1 か所に ID が 2 件以上あるときは、同じ文は 1 回だけ、違う文は ID ごとに書く。共通の対策の案は親に 1 回だけ書く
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
from report import findings, grouping, mask, report_render  # noqa: E402

RUN = trr.RUN
SQL, SQL_PLACE, XSS, ERRORS = "VP-ASW-01", "VP-SQL-01", "VP-ASW-05", "VP-IPA20-05"
LONG_PATH = "src/" + "very_long_folder_name/" * 6 + "handler_with_a_long_name.py"


def view(n, viewpoint=SQL, path="src/a.py", line=None, level="high", detection=None, package=None, config_key=None, state="open", confidence="firm"):
    """grouping が読む欄だけを持つ指摘の見方"""
    start, end = line or (n, n)
    location = {"kind": "file", "path": path, "line_start": start, "line_end": end, "symbol": "", "config_key": config_key, "package": None}
    if package:
        location.update(kind="package", package=dict(zip(("ecosystem", "name", "version"), package)))
    region = detection or (start, end)
    finding = {
        "finding_id": "BB-00000000-%04d" % n,
        "class": {"viewpoint_id": viewpoint},
        "location": location,
        "detection": {"location": {"path": path, "line_start": region[0], "line_end": region[1], "symbol": ""}},
    }
    return {"id": finding["finding_id"], "finding": finding, "level": level, "state": state, "confidence": confidence}


def shape(groups):
    """[(鍵の最後, [[ID の番号, …], …])]"""
    return [(group.key[-1], [[int(item["id"][-4:]) for item in spot.views] for spot in group.spots]) for group in groups]


class SamePlace(unittest.TestCase):
    ROWS = (
        ("同じ観点で行が重なる", view(1, line=(10, 20)), view(2, line=(20, 25)), True),
        ("同じ観点で行が離れている", view(1, line=(10, 20)), view(2, line=(21, 25)), False),
        ("同じ観点でファイルが違う", view(1, line=(10, 20)), view(2, path="src/b.py", line=(10, 20)), False),
        ("違う観点で引用の行が同じ", view(1, line=(10, 20)), view(2, XSS, line=(10, 20)), True),
        ("違う観点で検出の行が同じ", view(1, line=(10, 20), detection=(15, 15)), view(2, XSS, line=(14, 16), detection=(15, 15)), True),
        ("違う観点で行が重なるだけ", view(1, line=(1, 100)), view(2, XSS, line=(50, 50)), False),
        ("設定の鍵が違う", view(1, line=(3, 3), config_key="a"), view(2, line=(3, 3), config_key="b"), False),
        ("同じパッケージの同じ版", view(1, package=("npm", "a", "1.0.0")), view(2, package=("npm", "a", "1.0.0")), True),
        ("同じパッケージの違う版", view(1, package=("npm", "a", "1.0.0")), view(2, package=("npm", "a", "2.0.0")), False),
        ("同じ版でも lockfile が違う", view(1, package=("npm", "a", "1.0.0")), view(2, path="b/package-lock.json", package=("npm", "a", "1.0.0")), False),
        ("依存と、同じ行のコードの指摘", view(1, line=(3, 3), package=("npm", "a", "1.0.0")), view(2, line=(3, 3)), False),
    )

    def test_rows(self):
        for name, first, second, expected in self.ROWS:
            with self.subTest(case=name):
                self.assertIs(grouping.same_place(first, second), expected)
                self.assertIs(grouping.same_place(second, first), expected)


class Build(unittest.TestCase):
    def test_same_viewpoint_is_one_group(self):
        groups = grouping.build([view(1), view(2, path="src/b.py"), view(3, XSS, path="src/c.py"), view(4, path="src/c.py", line=(90, 95))])
        self.assertEqual(shape(groups), [(SQL, [[1], [2], [4]]), (XSS, [[3]])])

    def test_shared_place_goes_to_the_viewpoint_with_more_places(self):
        # 2 の場所は SQL と ERRORS の両方に当たる。SQL は 3 か所・ERRORS は 1 か所なので SQL の親に入れ、ERRORS は残す
        views = [view(2, ERRORS, line=(5, 5), level="critical"), view(1, line=(5, 5)), view(3, path="src/b.py"), view(4, path="src/c.py")]
        groups = grouping.build(views)
        self.assertEqual(shape(groups), [(SQL, [[1, 2], [3], [4]])])
        self.assertEqual(groups[0].also(), [((grouping.KIND_VIEWPOINT, ERRORS), 1)])
        self.assertEqual([item["id"][-1] for item in groups[0].own_views()], ["1", "3", "4"])

    def test_other_places_of_the_shared_viewpoint_are_linked(self):
        views = [view(1, line=(5, 5)), view(2, ERRORS, line=(5, 5)), view(3, path="src/b.py"), view(4, ERRORS, path="src/z.py", level="low")]
        groups = grouping.assign_numbers(grouping.build(views))
        self.assertEqual(shape(groups), [(SQL, [[1, 2], [3]]), (ERRORS, [[4]])])
        self.assertEqual([spot.number for spot in groups[1].linked], ["1-1"])

    def test_tie_goes_to_the_higher_severity_then_the_order(self):
        tie = grouping.build([view(1, XSS, line=(5, 5), level="medium"), view(2, line=(5, 5), level="high")])
        self.assertEqual(shape(tie), [(SQL, [[2, 1]])])
        same = grouping.build([view(1, XSS, line=(5, 5)), view(2, line=(5, 5))])
        self.assertEqual(shape(same), [(XSS, [[1, 2]])])

    def test_packages_are_grouped_by_name(self):
        views = [
            view(1, "VP-INC-FW-01", "requirements.txt", (3, 3), package=("PyPI", "Requests", "2.0.0")),
            view(2, "VP-INC-SC-01", "requirements.txt", (3, 3), package=("PyPI", "requests", "2.0.0")),
            view(3, "VP-INC-FW-01", "app/requirements.txt", (9, 9), package=("PyPI", "requests", "2.1.0")),
            view(4, "VP-INC-FW-01", "requirements.txt", (4, 4), package=("npm", "requests", "2.0.0")),
        ]
        self.assertEqual(shape(grouping.build(views)), [("requests", [[3], [1, 2]]), ("requests", [[4]])])

    def test_clusters_merge_through_a_wider_range(self):
        groups = grouping.build([view(1, line=(10, 11)), view(2, line=(20, 21)), view(3, line=(5, 30))])
        self.assertEqual(shape(groups), [(SQL, [[1, 2, 3]])])

    def test_every_finding_is_kept_once(self):
        # 観点・場所・重大度を組み合わせた並びで、どの順に渡しても ID が 1 回ずつ残る
        views = [
            view(n, viewpoint, path, line, level)
            for n, (viewpoint, path, line, level) in enumerate(
                itertools.product((SQL, SQL_PLACE, XSS), ("src/a.py", "src/b.py"), ((1, 5), (3, 3), (40, 41)), ("high", "low")), 1
            )
        ]
        alternate = [item for item in views if views.index(item) % 2] + [item for item in views if not views.index(item) % 2]
        for order in (views, list(reversed(views)), alternate):
            groups = grouping.build(order)
            ids = [item["id"] for group in groups for spot in group.spots for item in spot.views]
            self.assertEqual(sorted(ids), sorted(item["id"] for item in views))
            self.assertEqual(len(ids), len(set(ids)))
            self.assertTrue(all(any(grouping.key_of(item) == group.key for item in spot.views) for group in groups for spot in group.spots))

    def test_order_and_numbers(self):
        # 親は中の指摘のいちばん先の並び順、子は重大度 → パス → 行
        views = [view(1, XSS, "z.py"), view(2, SQL, "b.py", (9, 9), "medium"), view(3, SQL, "a.py", (7, 7), "low"), view(4, SQL, "b.py", (2, 2), "medium")]
        groups = grouping.assign_numbers(grouping.build(views))
        self.assertEqual(shape(groups), [(XSS, [[1]]), (SQL, [[4], [2], [3]])])
        self.assertEqual([(group.number, [spot.number for spot in group.spots]) for group in groups], [(1, ["1-1"]), (2, ["2-1", "2-2", "2-3"])])

    def test_empty(self):
        self.assertEqual(grouping.build([]), [])


class Aggregates(unittest.TestCase):
    def test_level_confidence_and_state(self):
        views = [view(1, level="critical", state="fixed", confidence="confirmed"), view(2, level="low", confidence="tentative"), view(3, level="medium", state="fix_pending")]
        # 直していない指摘から決める（直した指摘の重大度で親を重く見せない）
        self.assertEqual((findings.level_of(views), findings.confidence_of(views), findings.state_of(views)), ("medium", "firm", "open"))
        self.assertEqual((findings.level_of(views[:1]), findings.confidence_of(views[:1]), findings.state_of(views[:1])), ("critical", "confirmed", "fixed"))
        # 未分類・未評価は Low より前（severity.order_rank）
        self.assertEqual(findings.level_of([view(1, level="low"), view(2, level="unrated")]), "unrated")

    def test_waiting(self):
        spot = grouping.build([view(1, confidence="tentative"), view(2, XSS, line=(1, 1), confidence="firm")])[0].spots[0]
        self.assertFalse(findings.spot_waiting(spot))
        spot = grouping.build([view(1, confidence="tentative")])[0].spots[0]
        self.assertTrue(findings.spot_waiting(spot))
        spot = grouping.build([view(1, confidence="tentative", state="fix_pending")])[0].spots[0]
        self.assertFalse(findings.spot_waiting(spot))


def render(spec):
    """(封筒, 要約, 詳細)"""
    fixture = trr.Fixture(spec)
    try:
        code, envelope, _line = trr.capture(report_render.main, ["report", "render", "--run", RUN], fixture.env.deps)
        if code != 0:
            raise AssertionError(envelope)
        summary, detail = trr.read_reports(envelope)
        return envelope, summary.decode("utf-8"), detail.decode("utf-8"), [fixture.finding_id(number) for number in range(1, 20)]
    finally:
        fixture.close()


def part(text, start, *ends):
    """start の行から、ends のどれかで始まる次の行の前まで"""
    begin = text.index("\n" + start) + 1
    stops = [text.find("\n" + end, begin + 1) for end in ends]
    return text[begin : min([stop for stop in stops if stop >= 0] or [len(text)])]


REMEDY = {"diff": "-a\n+b\n", "root_fix": "値をプレースホルダで渡す", "mitigation": "", "regression_test": "assert bound()\n"}


class Detail(unittest.TestCase):
    def tearDown(self):
        output.configure(sanitizer=None)

    def test_list_shows_full_titles_and_places(self):
        """指摘一覧の題名と所在を省略しない（指示 5）"""
        _env, _summary, detail, ids = render({"asset": "self", "findings": [{"n": 1, "path": LONG_PATH, "line": [120, 135], "viewpoint": "VP-IPA20-06"}]})
        listing = part(detail, "## 3 指摘一覧", "## 4")
        self.assertNotIn(mask.ELLIPSIS, listing)
        self.assertIn("| **1** | **20 ヶ条 6: ウェブアプリケーションのログを保管し、定期的に確認しているか**（該当箇所 1 か所） | High | 追跡済み | 未対応 1 |", listing)
        self.assertIn("| 1-1 | %s（120〜135 行）・%s | High | 追跡済み | 未対応 |" % (LONG_PATH.replace("_", "\\_"), ids[0]), listing)

    def test_parent_and_children(self):
        """同じ観点の指摘は 1 つの親にまとまり、該当箇所が子として並ぶ（指示 6）"""
        env, summary, detail, ids = render(
            {
                "asset": "self",
                "findings": [
                    {"n": 1, "path": "src/a.py", "line": [10, 12], "remediation": dict(REMEDY)},
                    {"n": 2, "path": "src/b.py", "line": [20, 20], "level": "medium", "remediation": dict(REMEDY, diff="-c\n+d\n")},
                    {"n": 3, "path": "src/b.py", "line": [20, 20], "level": "low", "viewpoint": ERRORS},
                    {"n": 4, "path": "src/c.py", "line": [5, 5], "viewpoint": XSS, "confidence": "tentative"},
                ],
            }
        )
        facts = env["data"]["facts"]
        self.assertEqual((facts["groups"], facts["spots"], facts["findings"]), (2, 3, 4))
        self.assertIn("指摘 2 件・該当箇所 3 か所（台帳の ID 4 件。", "\n".join(env["display"]))
        self.assertIn("台帳の未対応・修正確認待ちの指摘は 2 件（High 2。該当箇所は 3 か所）で、うち人の確認待ち（推定）は 1 件", summary)
        self.assertIn("1. 誰が: 開発の担当者。何を: 指摘 1「SQL インジェクション」を修正する（該当箇所 2 か所。%s・%s・%s）。" % (ids[0], ids[1], ids[2]), summary)
        parent = part(detail, "### 指摘 1 SQL インジェクション", "### 指摘 2")
        self.assertIn("| 該当箇所 | 2 か所（1-1〜1-2） |", parent)
        self.assertIn("| 重大度 | High（High 1・Medium 1） |", parent)
        self.assertIn("- 1 か所は、観点「20 ヶ条 5: 不必要なエラーメッセージを返していないか」にも当たります", parent)
        # 共通の案は親に 1 回だけ。差分は箇所ごと
        self.assertEqual(parent.count("値をプレースホルダで渡す"), 1)
        self.assertIn("- 根本的解決（エージェントの案。未検証）（すべての該当箇所に共通）:", parent)
        self.assertEqual(parent.count("assert bound()"), 1)
        for finding_id, diff in ((ids[0], "-a\n+b"), (ids[1], "-c\n+d")):
            self.assertIn(diff, part(parent, "##### 1-%s " % ("1" if finding_id == ids[0] else "2"), "##### ", "### "))
        # 1 か所に ID が 2 件: 表に両方の行、違う文は ID ごと
        second = part(parent, "##### 1-2 src/b.py（20 行）", "##### ", "### ")
        self.assertIn("| %s | SQL インジェクション | Medium | 追跡済み | 未対応 |" % ids[1], second)
        self.assertIn("| %s | 20 ヶ条 5: 不必要なエラーメッセージを返していないか | Low | 追跡済み | 未対応 |" % ids[2], second)
        self.assertIn("**%s（20 ヶ条 5: 不必要なエラーメッセージを返していないか）**" % ids[2], second)
        self.assertIn("- 直した後の再確認（新しいセッションで）: `/anaguma:retest ids=%s,%s,%s`" % (ids[0], ids[1], ids[2]), parent)
        # 該当箇所がすべて推定の指摘は「人の確認待ち」の表に入り、番号は確認済みの後
        waiting = part(detail, "### 人の確認待ち", "## 4")
        self.assertIn("| **2** | **クロスサイト・スクリプティング**（該当箇所 1 か所） |", waiting)
        self.assertNotIn("**1**", waiting)

    def test_package_group(self):
        """依存はパッケージごとに 1 つの指摘。助言は同じ該当箇所の ID として並ぶ"""

        def package(n, advisory, level, **extra):
            item = {"ecosystem": "PyPI", "name": "requests", "version": "2.0.0", "advisory": advisory, "kev": False, "epss": None, "cvss": []}
            item.update(extra)
            return {"n": n, "area": "deps", "viewpoint": "VP-INC-FW-01", "path": "requirements.txt", "line": [3, 3], "level": level, "package": item}

        env, summary, detail, ids = render({"asset": "self", "findings": [package(1, "GHSA-9wx4-h78v-vm56", "high", kev=True), package(2, "PYSEC-2023-74", "medium")]})
        self.assertEqual((env["data"]["facts"]["groups"], env["data"]["facts"]["spots"]), (1, 1))
        self.assertIn("指摘 1「依存 requests（PyPI）の既知の脆弱性」を修正する（該当箇所 1 か所。", summary)
        self.assertIn("既知の脆弱性の助言がある版が使われ続けます（KEV 掲載: 悪用の報告あり）", summary)
        block = part(detail, "##### 1-1 requirements.txt（3 行）の requests 2.0.0", "##### 1-2", "## 5")
        self.assertIn("| %s | GHSA-9wx4-h78v-vm56 | High |" % ids[0], block)
        self.assertIn("| %s | PYSEC-2023-74 | Medium |" % ids[1], block)
        self.assertIn("- 助言: GHSA-9wx4-h78v-vm56 https://github.com/advisories/GHSA-9wx4-h78v-vm56", block)
        self.assertIn("- 助言: PYSEC-2023-74 https://osv.dev/vulnerability/PYSEC-2023-74", block)
        malicious = render({"asset": "self", "findings": [package(1, "MAL-2024-0001", "critical")]})[2]
        self.assertIn("### 指摘 1 依存 requests（PyPI）の侵害された版（悪性のコードの報告）", malicious)

    def test_fixed_spot_does_not_raise_the_parent(self):
        """直した該当箇所は、親の重大度を上げない（内訳と状態には残る）"""
        spec = {
            "asset": "self",
            "findings": [
                {"n": 1, "level": "critical", "state": "fixed", "regression": {"result": "resolved", "range": "static_only", "version_check": "declared", "confidence": "firm"}},
                {"n": 2, "level": "low"},
            ],
        }
        _env, summary, detail, _ids = render(spec)
        parent = part(detail, "### 指摘 1 ", "## 5")
        self.assertIn("| 重大度 | Low（Critical 1・Low 1） |", parent)
        self.assertIn("| 状態 | 未対応 1・修正確認済み 1 |", parent)
        self.assertIn("指摘は 1 件（Low 1。該当箇所は 1 か所）", summary)


if __name__ == "__main__":
    unittest.main()
