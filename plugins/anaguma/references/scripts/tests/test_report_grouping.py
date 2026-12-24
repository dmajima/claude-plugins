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
import re
import unittest
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import test_report_render as trr  # noqa: E402
from core import knowledge, names, output  # noqa: E402
from report import consequences, findings, grouping, links, mask, report_render, sections  # noqa: E402
from scope import args as args_mod  # noqa: E402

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

    def test_fixed_findings_do_not_raise_the_order(self):
        # 直した指摘は、親も子も前に出さない: 直していない指摘のある親が先、直した指摘だけの親は後ろ
        views = [
            view(1, SQL, "a.py", level="critical", state="fixed"), view(2, ERRORS, "e.py", level="critical", state="fixed"),
            view(3, XSS, "x.py"), view(4, SQL, "z.py", level="low"), view(5, XSS, "b.py", level="high", state="fixed"),
        ]
        groups = grouping.build(views)
        self.assertEqual(shape(groups), [(XSS, [[3], [5]]), (SQL, [[4], [1]]), (ERRORS, [[2]])])
        # 同じ場所に直した指摘が混ざるときも、直していない指摘で並べる
        mixed = grouping.build([view(1, SQL, "a.py", (5, 5), "critical", state="fixed"), view(2, XSS, "x.py", level="high"), view(3, SQL, "a.py", (5, 5), "low")])
        self.assertEqual(shape(mixed), [(XSS, [[2]]), (SQL, [[1, 3]])])
        self.assertEqual([item["id"][-1] for item in mixed[1].spots[0].unresolved()], ["3"])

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
        # 再確認で判定できなかった推定の指摘も、人の確認待ちのまま（確認済みに混ぜない）
        spot = grouping.build([view(1, confidence="tentative", state="fix_pending")])[0].spots[0]
        self.assertTrue(findings.spot_waiting(spot))

    def test_group_waiting_ignores_what_is_fixed(self):
        """親の「人の確認待ち」は、直していない箇所だけで決める"""
        rows = (
            ([view(1, confidence="tentative"), view(2, confidence="confirmed", state="fixed")], True),
            ([view(1, confidence="tentative"), view(2)], False),
            ([view(1, state="fixed")], False),
            ([view(1, confidence="tentative", state="fixed")], False),
        )
        for views, expected in rows:
            with self.subTest(views=[(item["state"], item["confidence"]) for item in views]):
                self.assertEqual(findings.group_waiting(grouping.build(views)[0]), expected)

    def test_need_of(self):
        """該当箇所に要ること: 修正・診断担当者の確認（推定）・再確認。修正確認済みの該当箇所は数えない"""
        here = (5, 5)
        rows = (
            ([view(1)], findings.NEED_FIX),
            ([view(1, confidence="tentative")], findings.NEED_CONFIRM),
            ([view(1, confidence="tentative", state="fix_pending")], findings.NEED_CONFIRM),
            ([view(1, state="fix_pending")], findings.NEED_RECHECK),
            ([view(1, state="fixed")], None),
            ([view(1, line=here), view(2, XSS, line=here, confidence="tentative")], findings.NEED_FIX),
            ([view(1, line=here, state="fix_pending"), view(2, XSS, line=here)], findings.NEED_FIX),
            ([view(1, line=here, state="fix_pending"), view(2, XSS, line=here, confidence="tentative")], findings.NEED_CONFIRM),
            ([view(1, line=here, state="fix_pending"), view(2, XSS, line=here, state="fix_pending", confidence="tentative")], findings.NEED_RECHECK),
            ([view(1, line=here, state="fix_pending"), view(2, XSS, line=here, state="fixed")], findings.NEED_RECHECK),
            ([view(1, line=here, state="fixed"), view(2, XSS, line=here, confidence="tentative")], findings.NEED_CONFIRM),
        )
        for views, expected in rows:
            with self.subTest(views=[(item["state"], item["confidence"]) for item in views]):
                self.assertEqual(findings.need_of(grouping.build(views)[0].spots[0]), expected)


class Places(unittest.TestCase):
    def test_place_text(self):
        """所在の文: パス（行）の 名前。行が無ければ、パスと名前の間を空ける"""
        rows = (((3, 3), "find", "src/a.py（3 行）の find"), ((3, 5), "", "src/a.py（3〜5 行）"), ((None, None), "find", "src/a.py の find"), ((None, None), "", "src/a.py"))
        content = object.__new__(findings.FindingContent)
        for line, symbol, expected in rows:
            with self.subTest(expected=expected):
                item = view(1)
                item["finding"]["location"].update(line_start=line[0], line_end=line[1], symbol=symbol)
                self.assertEqual(content.place(item), expected)


class RetestCommands(unittest.TestCase):
    def test_split_by_the_limit_of_one_run(self):
        """再確認の命令は、1 回で指定できる 200 件ごとに分け、直していない ID を 1 回ずつ、欠かさず並べる（黙って切らない）"""
        for count, sizes in ((1, [1]), (200, [200]), (201, [200, 1]), (450, [200, 200, 50])):
            with self.subTest(count=count):
                views = [view(n, line=(n * 10, n * 10)) for n in range(1, count + 1)] + [view(9000, line=(99999, 99999), state="fixed")]
                group = grouping.build(views)[0]
                commands = findings.FindingContent.retest_commands(group)
                ids = [command.text.split(" ids=")[1].split(",") for command in commands]
                self.assertEqual([len(part_ids) for part_ids in ids], sizes)
                self.assertEqual(sorted(item for part_ids in ids for item in part_ids), sorted(item["id"] for item in views[:-1]))
                self.assertTrue(all(command.text.startswith(names.command("retest") + " ids=") for command in commands))
                self.assertEqual(["回に分ける" in command.label for command in commands], [len(sizes) > 1] * len(sizes))
        self.assertEqual(findings.MAX_RETEST_IDS, args_mod.MAX_IDS)
        self.assertEqual(findings.FindingContent.retest_commands(grouping.build([view(1, state="fixed")])[0]), [])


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


PACKAGE_TITLE = "依存 %s（npm）の既知の脆弱性"


def npm(n, name, level, confidence="firm", **extra):
    """依存の指摘 1 件（package-lock.json の n 行。extra は kev・epss など）"""
    item = dict({"ecosystem": "npm", "name": name, "version": "1.0.0", "advisory": "GHSA-0000-0000-000%d" % n, "kev": False, "epss": None, "cvss": []}, **extra)
    return {"n": n, "area": "deps", "viewpoint": "VP-INC-FW-01", "path": "package-lock.json", "line": [n, n], "level": level, "confidence": confidence, "package": item}


class Detail(unittest.TestCase):
    def tearDown(self):
        output.configure(sanitizer=None)

    def test_list_shows_full_titles_and_places(self):
        """指摘一覧の題名と所在を省略しない（指示 5）"""
        _env, _summary, detail, ids = render({"asset": "self", "findings": [{"n": 1, "path": LONG_PATH, "line": [120, 135], "viewpoint": "VP-IPA20-06"}]})
        listing = part(detail, "## 3 診断結果", "## 4")
        self.assertNotIn(mask.ELLIPSIS, listing)
        self.assertIn("| **1** | **アプリケーションのログの不足**（該当箇所 1 か所。対応: 修正／次のリリースまで／開発担当者） | High | 追跡済み 1 | 未対応 1 |", listing)
        self.assertIn("| 1-1 | %s（120〜135 行）・%s | High | 追跡済み | 未対応 |" % (LONG_PATH.replace("_", "\\_"), ids[0]), listing)

    def test_long_titles_are_not_cut(self):
        """40 字を超える題名（長い名前の依存）と所在を、一覧と詳細の見出しで省略しない（指示 5）。観点の題名は、問題の名前の全部を出す"""
        name = "@example-organization/" + "very-long-package-name-" * 4 + "core"
        package = {"ecosystem": "npm", "name": name, "version": "1.0.0", "advisory": "GHSA-9wx4-h78v-vm56", "kev": False, "epss": None, "cvss": []}
        findings_spec = [
            {"n": 1, "viewpoint": "VP-INC-AI-05", "path": LONG_PATH, "line": [120, 135]},
            {"n": 2, "area": "deps", "viewpoint": "VP-INC-FW-01", "path": LONG_PATH, "line": [3, 3], "package": package},
        ]
        _env, _summary, detail, ids = render({"asset": "self", "findings": findings_spec})
        listing = part(detail, "## 3 診断結果", "## 4")
        self.assertNotIn(mask.ELLIPSIS, listing)
        rows = (
            (1, consequences.name_of("VP-INC-AI-05"), LONG_PATH + "（120〜135 行）"),
            (2, "依存 %s（npm）の既知の脆弱性" % name, "%s（3 行）の %s 1.0.0" % (LONG_PATH, name)),
        )
        for number, title, place in rows:
            with self.subTest(number=number):
                title, place = mask.inline(title), mask.inline(place)
                self.assertGreater(len(place if number == 1 else title), mask.CELL_MAX_CHARS)
                self.assertIn("| **%d** | **%s**（該当箇所 1 か所。対応: " % (number, title), listing)
                self.assertIn("| %d-1 | %s・%s |" % (number, place, ids[number - 1]), listing)
                self.assertIn("\n### 指摘 %d %s\n" % (number, title), detail)
                self.assertIn("\n##### %d-1 %s\n" % (number, place), detail)

    def test_tentative_places_are_kept_apart_in_the_recommendation(self):
        """推定の該当箇所がある指摘の優先対応事項: 重大度・該当箇所・ID・並びは追跡済み以上の該当箇所から決め、推定の該当箇所は、診断担当者の
        確認後に対応する物として分けて示す"""
        spec = {
            "asset": "self",
            "findings": [
                {"n": 1, "path": "src/a.py", "level": "critical", "confidence": "tentative"}, {"n": 2, "path": "src/b.py", "level": "low"},
                {"n": 3, "path": "src/c.py", "viewpoint": XSS, "level": "medium"},
            ],
        }
        _env, summary, detail, ids = render(spec)
        self.assertIn("### 指摘 1 SQL インジェクション", detail)
        self.assertIn("1. 指摘 2「%s」（該当箇所 1 か所（2-1）。指摘 ID %s）。対応内容: 修正。対応の目安: 計画的に（次の改修の機会）。担当: 開発担当者。" % (consequences.name_of(XSS), ids[2]), summary)
        self.assertIn(
            "2. 指摘 1「SQL インジェクション」（該当箇所 1 か所（1-2）。指摘 ID %s。ほかに推定の 1-1 は、診断担当者の確認後に対応）。対応内容: 修正。対応の目安: 余裕のあるときに。" % ids[1],
            summary,
        )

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
        self.assertIn("指摘 2 件・該当箇所 3 か所（指摘 ID 4 件。", "\n".join(env["display"]))
        self.assertIn("対応が必要な指摘は 2 件です（うち推定だけのもの 1 件。重大度の内訳: High 2）。該当箇所は 3 か所です（状態の内訳: 未対応 2・未対応（推定）1）。", summary)
        # 件数の表は、状態ごとの行（推定は別の行）と、重大度の内訳。全体の状況の文と同じ数になる
        for row in ("| 状態 | 該当箇所 | 重大度の内訳 |", "| 未対応 | 2 か所 | High 1・Medium 1 |", "| 未対応（推定） | 1 か所 | High 1 |", "| 修正確認待ち | 0 か所 | ― |", "| 合計 | 3 か所 | High 2・Medium 1 |"):
            self.assertIn("\n%s\n" % row, summary)
        self.assertIn("推定の指摘がある該当箇所: 2-1。", summary)
        self.assertIn("1. 指摘 1「SQL インジェクション」（該当箇所 2 か所（1-1・1-2）。指摘 ID %s・%s・%s）。対応内容: 修正。" % (ids[0], ids[1], ids[2]), summary)
        parent = part(detail, "### 指摘 1 SQL インジェクション", "### 指摘 2")
        self.assertIn("| 該当箇所 | 2 か所（1-1〜1-2） |", parent)
        self.assertIn("| 重大度 | High（High 1・Medium 1） |", parent)
        self.assertIn("- 1-2 は「不必要なエラーメッセージの表示」にも当たります（その該当箇所に併記しています）。", parent)
        for row in ("| 対応内容 | 修正 |", "| 対応の目安 | 次のリリースまで |", "| 担当 | 開発担当者 |"):
            self.assertIn(row, parent)
        # 共通の案は親に 1 回だけ。差分は箇所ごと
        self.assertEqual(parent.count("値をプレースホルダで渡す"), 1)
        self.assertIn("- 根本的解決（AI の案・未検証）（すべての該当箇所に共通）:", parent)
        self.assertEqual(parent.count("assert bound()"), 1)
        for finding_id, diff in ((ids[0], "-a\n+b"), (ids[1], "-c\n+d")):
            self.assertIn(diff, part(parent, "##### 1-%s " % ("1" if finding_id == ids[0] else "2"), "##### ", "### "))
        # 1 か所に ID が 2 件: 表に両方の行、違う文は ID ごと
        second = part(parent, "##### 1-2 src/b.py（20 行）", "##### ", "### ")
        self.assertIn("| %s | SQL インジェクション | Medium | 追跡済み | 未対応 |" % ids[1], second)
        self.assertIn("| %s | 不必要なエラーメッセージの表示 | Low | 追跡済み | 未対応 |" % ids[2], second)
        self.assertIn("**%s（不必要なエラーメッセージの表示）**" % ids[2], second)
        self.assertIn("- 再確認の命令（診断担当者が新しいセッションで実行）: `/anaguma:retest ids=%s,%s,%s`" % (ids[0], ids[1], ids[2]), parent)
        # 該当箇所がすべて推定の指摘は、推定の指摘の表に入り、番号は後ろ
        waiting = part(detail, "#### " + sections.LIST_GROUPS[1], "### ")
        self.assertIn("| **2** | **%s**（該当箇所 1 か所。対応: 推定の確認／直ちに／診断担当者） |" % consequences.name_of(XSS), waiting)
        self.assertNotIn("**1**", waiting)

    def test_place_covers_every_line_of_the_spot(self):
        """1 か所にまとめた指摘の行が違うときは、どの指摘の行も含む範囲を所在にする（代表の行だけでは、残りの行がどこにも出ない）"""
        spec = {"asset": "self", "findings": [{"n": 1, "path": "src/a.py", "line": [10, 20]}, {"n": 2, "path": "src/a.py", "line": [18, 26]}]}
        env, _summary, detail, ids = render(spec)
        self.assertEqual(env["data"]["facts"]["spots"], 1)
        self.assertIn("##### 1-1 src/a.py（10〜26 行）", detail)
        self.assertIn("| 1-1 | src/a.py（10〜26 行）・%s・%s |" % (ids[0], ids[1]), detail)

    def test_order_follows_what_is_left(self):
        """修正確認済みの Critical がある指摘は、未対応の High の指摘より先に並ばず、優先対応事項の 1 件めにもならない"""
        fixed = {"state": "fixed", "regression": {"result": "resolved", "range": "static_only", "version_check": "declared", "confidence": "firm"}}
        spec = {
            "asset": "self",
            "findings": [
                dict(fixed, n=1, path="src/a.py", level="critical"), {"n": 2, "path": "src/b.py", "level": "low"},
                {"n": 3, "path": "src/c.py", "viewpoint": XSS}, dict(fixed, n=4, path="src/d.py", viewpoint=ERRORS, level="critical"),
                {"n": 5, "path": "src/e.py", "viewpoint": "VP-ASW-02", "level": "critical", "confidence": "tentative"},
            ],
        }
        _env, summary, detail, _ids = render(spec)
        titles = [line[4:] for line in detail.split("\n") if line.startswith("### 指摘 ")]
        self.assertEqual([title.split(" ")[1] + " " + title.split(" ", 2)[2][:6] for title in titles], ["1 クロスサイト", "2 SQL イン", "3 不必要なエラ", "4 OS コマン"])
        self.assertIn("1. 指摘 1「%s」（" % consequences.name_of(XSS), summary)
        self.assertIn("2. 指摘 2「SQL インジェクション」（", summary)
        self.assertNotIn("\n3. ", summary)
        # 推定だけの Critical は優先対応事項に混ぜず、診断担当者の対応事項として必ず示す
        self.assertIn("- 診断担当者の対応事項: 推定の指摘の確認と、確度の見直し（該当箇所 4-1。指摘 ID 1 件: Critical 1）。対応の目安: 直ちに", summary)

    def test_order_is_by_severity(self):
        """優先対応事項・一覧・詳細は、重大度の高い順で、同じ重大度の中では KEV に載ったものが先。KEV に載った依存は、影響する機能の呼び出しを追跡
        できれば Critical、分からなければ（推定でも）High として、重大度の順に入れる。EPSS だけでは、重大度の高い指摘を追い越さない"""

        given = [
            npm(1, "kev-used", "low", kev=True, epss=0.01), npm(2, "high-epss", "high", epss=0.9), npm(3, "kev-guess", "medium", "tentative", kev=True),
            {"n": 4, "path": "src/a.py", "level": "critical"}, {"n": 5, "path": "src/b.py", "viewpoint": XSS, "level": "high"},
            {"n": 6, "path": "src/c.py", "viewpoint": ERRORS, "level": "medium"}, {"n": 7, "path": "src/d.py", "viewpoint": "VP-ASW-03", "level": "critical", "confidence": "tentative"},
        ]
        _env, summary, detail, ids = render({"asset": "self", "findings": given})
        titles = [PACKAGE_TITLE % "kev-used", "SQL インジェクション", PACKAGE_TITLE % "kev-guess", PACKAGE_TITLE % "high-epss", consequences.name_of(XSS), consequences.name_of(ERRORS),
                  consequences.name_of("VP-ASW-03")]
        self.assertEqual([line.split(" ", 3)[3] for line in detail.split("\n") if line.startswith("### 指摘 ") and line[7].isdigit()], [mask.inline(title) for title in titles])
        rows = [line.split(" | ") for line in part(detail, "### 指摘一覧", "### ").split("\n") if line.startswith("| **")]
        # KEV に載っていない推定だけの指摘は、重大度が高くても、今までどおり後ろの組に分ける
        self.assertEqual([row[2] for row in rows], ["Critical", "Critical", "High", "High", "High", "Medium", "Critical"])
        self.assertEqual(["か所。KEV 掲載。対応: " in row[1] for row in rows], [True, False, True, False, False, False, False])
        groups = [line[5:] for line in part(detail, "### 指摘一覧", "### ").split("\n") if line.startswith("#### ")]
        self.assertEqual(groups, [sections.LIST_GROUPS[0] + sections.KEV_GUESS_NOTE, sections.LIST_GROUPS[1]])
        heads = [line for line in summary.split("\n") if line[:3] in ("1. ", "2. ", "3. ")]
        self.assertEqual([title in line for title, line in zip(titles, heads)], [True, True, True])
        self.assertIn("対応内容: 部品の更新・置き換え。対応の目安: 直ちに。担当: 開発担当者（依存関係の管理）。", heads[0])
        self.assertIn("（該当箇所 1 か所（3-1。推定）。指摘 ID %s）。対応内容: 推定の確認。対応の目安: 直ちに。担当: 診断担当者。" % ids[2], heads[2])
        self.assertIn("並び順は重大度の高い順で、同じ重大度の中では、", detail)
        # 優先対応事項の「推定の確認」に出した指摘は、診断担当者の対応事項に重ねない（残りの推定は、必ず出す）
        self.assertIn("推定の指摘の確認と、確度の見直し（優先対応事項のほかに、該当箇所 7-1。指摘 ID 1 件: Critical 1）。対応の目安: 直ちに（重大度が High 以上の指摘を含むため）。", summary)

    def test_reason_of_the_level_of_a_listed_package(self):
        """KEV で重大度を引き上げたときは、照会元の区分と、引き上げた理由（呼び出しを追跡できたか、分からないか）を書く。引き上げていなければ書かない"""
        rows = (
            ("low", "firm", True, "- 重大度 Critical: 照会元の区分（GHSA）は Low ですが、KEV（実際に悪用された脆弱性の一覧）に掲載されていて、影響する機能を呼び出す所を、コードで追跡できたので、Critical にしています"),
            ("medium", "tentative", True, "- 重大度 High: 照会元の区分（GHSA）は Medium ですが、KEV（実際に悪用された脆弱性の一覧）に掲載されていて、影響を受ける条件に該当するかを、確認できていないので、High にしています"),
            ("unrated", "tentative", True, "- 重大度 High: 照会元に重大度の区分はありませんが、KEV（実際に悪用された脆弱性の一覧）に掲載されていて、影響を受ける条件に該当するかを、確認できていないので、High にしています"),
            ("critical", "tentative", True, "- 重大度 Critical: 照会元の区分（GHSA）"), ("medium", "firm", False, "- 重大度 Medium: 照会元の区分（GHSA）"),
        )
        for level, confidence, listed, expected in rows:
            with self.subTest(level=level, confidence=confidence, listed=listed):
                detail = render({"asset": "self", "findings": [npm(1, "lib", level, confidence, kev=listed)]})[2]
                self.assertIn("\n%s\n" % expected, detail)
                self.assertIn("ただし、KEV（実際に悪用された脆弱性の一覧）に掲載されたものは、影響する機能を呼び出す所を確認できれば Critical、確認できていなければ High とします", detail)

    def test_listed_advisory_that_is_not_confirmed_beside_another(self):
        """1 つの部品に、追跡済みの勧告（KEV に載っていない）と、KEV に載った推定の勧告があるとき（同じ依存の記録と、別の依存の記録）: 重大度と対応の
        目安は High として扱い、対応内容は部品の更新のまま。推定の該当箇所は分けて示し、その確認は診断担当者の対応事項に出す"""
        guess = npm(2, "lib", "low", "tentative", kev=True)
        follow = "推定の指摘の確認と、確度の見直し（該当箇所 1-1。指摘 ID 1 件: High 1。うち KEV 掲載 1 件）。対応の目安: 直ちに（重大度が High 以上の指摘を含むため）。"
        unknown = "（KEV 掲載: 実際に悪用された報告があります。影響を受ける条件に該当するかは、まだ確認できていません）"
        for other, head in (
            (dict(guess, line=[1, 1]), "（該当箇所 1 か所（1-1）。指摘 ID %s）。"), (dict(guess, path="b/package-lock.json"), "（該当箇所 1 か所（1-2）。指摘 ID %s。ほかに推定の 1-1 は、診断担当者の確認後に対応）。"),
        ):
            with self.subTest(path=other["path"]):
                _env, summary, detail, ids = render({"asset": "self", "findings": [npm(1, "lib", "medium"), other]})
                line = next(line for line in summary.split("\n") if line.startswith("1. "))
                self.assertIn(head % ids[0] + "対応内容: 部品の更新・置き換え。対応の目安: 次のリリースまで。担当: 開発担当者（依存関係の管理）。", line)
                self.assertIn(unknown, line)
                self.assertIn("| **1** | **%s**（該当箇所 " % (PACKAGE_TITLE % "lib"), detail)
                self.assertIn("対応: 部品の更新・置き換え／次のリリースまで／開発担当者（依存関係の管理）） | High |", detail)
                self.assertIn(follow, summary)

    def test_listed_guess_beside_a_pending_recheck(self):
        """追跡済みの側が修正確認待ちで、KEV に載った推定が未対応のとき（別の箇所と、同じ箇所）: 先に行うのは推定の確認（直ちに）。修正確認待ちの
        再確認は、診断担当者の対応事項に、その指摘の重大度の目安で 1 回だけ出し、どちらも重ねない・落とさない"""
        pending = {"state": "fix_pending", "regression": {"result": "indeterminate", "reasons": ["NO_ENV"]}}
        for other, place in (({"path": "b/package-lock.json"}, "1-2"), ({"line": [1, 1]}, "1-1")):
            with self.subTest(other=other):
                given = [dict(npm(1, "lib", "low"), **pending), dict(npm(2, "lib", "low", "tentative", kev=True), **other)]
                _env, summary, detail, ids = render({"asset": "self", "findings": given})
                line = next(line for line in summary.split("\n") if line.startswith("1. "))
                self.assertIn("（該当箇所 1 か所（1-1。推定）。指摘 ID %s）。対応内容: 推定の確認。対応の目安: 直ちに。担当: 診断担当者。" % ids[1], line)
                self.assertIn("対応: 推定の確認／直ちに／診断担当者） | High |", detail)
                follow = [line for line in summary.split("\n") if line.startswith("- 診断担当者の対応事項: ")]
                self.assertEqual([("推定の指摘の確認" in line, "修正確認待ちの再確認（該当箇所 %s）。対応の目安: 余裕のあるときに。" % place in line) for line in follow[:2]], [(False, True), (False, False)])

    def test_no_recheck_while_something_is_left_to_fix(self):
        """同じ箇所に、未対応と修正確認待ちの追跡済みがあるとき: 先に直すので、再確認の案内は出さない（どちらの ID も、修正の対象に書く）"""
        pending = {"state": "fix_pending", "regression": {"result": "indeterminate", "reasons": ["NO_ENV"]}}
        given = [npm(1, "lib", "medium"), dict(npm(2, "lib", "low"), line=[1, 1], **pending)]
        _env, summary, _detail, ids = render({"asset": "self", "findings": given})
        self.assertIn("（該当箇所 1 か所（1-1）。指摘 ID %s・%s）。対応内容: 部品の更新・置き換え。対応の目安: 計画的に" % (ids[0], ids[1]), summary)
        self.assertNotIn("修正確認待ちの再確認", summary)

    def test_critical_recheck_beside_a_listed_guess(self):
        """KEV に載った Critical が修正確認待ちで、同じ部品に KEV の推定が未対応のとき: 重大度の高い再確認を先にし（直ちに）、推定の確認は診断担当者の
        対応事項に出す。優先対応事項の順・影響の文は一覧とそろい、ほかに Critical があっても上位 3 件から落ちない"""
        pending = {"state": "fix_pending", "regression": {"result": "indeterminate", "reasons": ["NO_ENV"]}}
        ahead = [{"n": n, "path": "src/%d.py" % n, "viewpoint": "VP-ASW-%02d" % n, "level": "critical"} for n in (3, 4, 5)]
        for other, place in (({"line": [1, 1]}, "1-1"), ({"path": "b/package-lock.json"}, "1-2")):
            for more in ((), ahead):
                with self.subTest(other=other, more=len(more)):
                    given = [dict(npm(1, "lib", "low", kev=True), **pending), dict(npm(2, "lib", "low", "tentative", kev=True), **other)]
                    _env, summary, detail, _ids = render({"asset": "self", "findings": given + list(more)})
                    line = next(line for line in summary.split("\n") if line.startswith("1. "))
                    self.assertTrue(line.startswith("1. 指摘 1「%s」" % (PACKAGE_TITLE % "lib")), line)
                    self.assertIn("対応内容: 再確認。対応の目安: 直ちに。担当: 診断担当者。", line)
                    self.assertIn("影響する機能を呼び出す所も、コードで確認しました", line)
                    self.assertNotIn("まだ確認できていません", summary)
                    self.assertIn("対応: 再確認／直ちに／診断担当者） | Critical", detail)
                    self.assertIn("推定の指摘の確認と、確度の見直し（該当箇所 %s。指摘 ID 1 件: High 1。うち KEV 掲載 1 件）。対応の目安: 直ちに" % place, summary)
                    self.assertNotIn("修正確認待ちの再確認", summary)

    def test_order_counts_the_traced_finding_that_waits_for_the_recheck(self):
        """推定の確認を先にする指摘でも、優先対応事項の順は、同じ部品の修正確認待ちの追跡済みを数える（一覧の順とそろえる）"""
        pending = {"state": "fix_pending", "regression": {"result": "indeterminate", "reasons": ["NO_ENV"]}}
        given = [
            dict(npm(1, "lib", "low", kev=True, flow=False, epss=0.9), **pending), dict(npm(2, "lib", "low", "tentative", kev=True, epss=0.1), line=[1, 1]),
            npm(3, "other", "low", "tentative", kev=True, epss=0.5),
        ]
        _env, summary, _detail, _ids = render({"asset": "self", "findings": given})
        self.assertEqual([line[:8] for line in summary.split("\n") if line.startswith(("1. ", "2. "))], ["1. 指摘 1「", "2. 指摘 2「"])
        self.assertIn("1. 指摘 1「%s」" % (PACKAGE_TITLE % "lib"), summary)

    def test_how_far_each_advisory_was_traced(self):
        """使っている所をどこまで確かめたかは、勧告ごとに、経路がある・前は追跡済みで今の分析では照合し切れない・名前と版の一致だけ、に分ける。悪性と
        報告された版は、確度と経路によらず、対応が必要と書く"""
        given = [npm(1, "lib", "low"), dict(npm(2, "lib", "low", flow=False), line=[1, 1]), dict(npm(3, "lib", "low", "tentative"), line=[1, 1])]
        given += [dict(npm(n, "lib", "low", confidence, advisory="MAL-2026-000%d" % n, flow=False), line=[1, 1]) for n, confidence in ((4, "firm"), (5, "tentative"))]
        given += [dict(npm(6, "lib", "unrated", advisory="CMP-07", data_source="compromised", flow=False), line=[1, 1])]
        detail = render({"asset": "self", "findings": given})[2]
        for name, note in (
            ("GHSA-0000-0000-0001", findings.DEPS_TRACED), ("GHSA-0000-0000-0002", findings.DEPS_LOST), ("GHSA-0000-0000-0003", findings.DEPS_UNSEEN),
            ("MAL-2026-0004・MAL-2026-0005・CMP-07", findings.DEPS_MALICIOUS),
        ):
            self.assertIn("- %s: %s\n" % (name, note), detail)
        # 侵害版の一覧との一致は、もとになった勧告へのリンクを先に出す（一覧に勧告の ID が無い項目と、一覧に無い番号は、番号だけ）
        entry = next(entry for entry in knowledge.load("compromised")["entries"] if entry["identifiers"]["ghsa"])
        known, name = render({"asset": "self", "findings": [npm(1, "lib", "unrated", advisory=entry["id"], data_source="compromised")]})[2], entry["identifiers"]["ghsa"][0]
        self.assertIn("- 勧告: %s https://github.com/advisories/%s" % (name, name), known)
        self.assertIn(links.COMPROMISED_ENTRY % entry["id"], known)
        self.assertIn("- 勧告: %s\n" % (links.COMPROMISED_ENTRY % "CMP-99"), render({"asset": "self", "findings": [npm(1, "lib", "unrated", advisory="CMP-99", data_source="compromised")]})[2])
        # 別名でまとめて GHSA の ID が先になっても、悪性の部品として書く
        merged = render({"asset": "self", "findings": [npm(1, "lib", "critical", aliases=["MAL-2026-0001"], flow=False)]})[2]
        self.assertIn("### 指摘 1 依存 lib（npm）の侵害された版（悪性のコードの報告）", merged)
        self.assertIn("- %s\n" % findings.DEPS_MALICIOUS, merged)

    def test_reason_of_the_order_follows_the_source(self):
        """先に並べる理由は、台帳に残った古い印（raised_by）でなく、今の照会元の記録から書く。修正確認済みの物は数えない"""
        row, kev, epss = "| %s | " % findings.RAISED_LABEL, findings.RAISED_LABELS["kev"], findings.RAISED_LABELS["epss"]
        fixed = {"state": "fixed", "regression": {"result": "resolved", "range": "static_only", "version_check": "declared", "confidence": "firm"}}
        for given, shown in (
            ([npm(1, "lib", "low", raised_by=["kev", "epss"])], None), ([npm(1, "lib", "low", kev=True, raised_by=[])], kev), ([npm(1, "lib", "low", epss=0.2, raised_by=["kev"])], epss),
            ([npm(1, "lib", "low", kev=True, epss=0.2)], "%s・%s" % (kev, epss)), ([dict(npm(1, "lib", "low", kev=True), **fixed), dict(npm(2, "lib", "low"), line=[1, 1])], None),
        ):
            with self.subTest(shown=shown):
                detail = render({"asset": "self", "findings": given})[2]
                self.assertEqual([line for line in detail.split("\n") if line.startswith(row)], [row + shown + " |"] if shown else [])

    def test_recheck_beside_a_guess_at_the_same_place(self):
        """同じ箇所に、修正確認待ちの追跡済みと、推定の未対応があるとき（KEV に載っていない）: 再確認は優先対応事項だけ、推定の確認は診断担当者の対応
        事項だけに出す。優先対応事項に入り切らなければ、どちらも診断担当者の対応事項に出す"""
        pending = {"state": "fix_pending", "regression": {"result": "indeterminate", "reasons": ["NO_ENV"]}}
        given = [dict(npm(1, "lib", "low"), **pending), dict(npm(2, "lib", "low", "tentative"), line=[1, 1])]
        ahead = [{"n": n, "path": "src/%d.py" % n, "viewpoint": "VP-ASW-%02d" % n} for n in (3, 4, 5)]
        for more, recheck, place in ((), False, "1-1"), (ahead, True, "4-1"):
            with self.subTest(ahead=len(more)):
                _env, summary, _detail, _ids = render({"asset": "self", "findings": given + list(more)})
                self.assertEqual("修正確認待ちの再確認（該当箇所 %s）" % place in summary, recheck)
                self.assertIn("推定の指摘の確認と、確度の見直し（該当箇所 %s。" % place, summary)
                self.assertEqual("対応内容: 再確認。対応の目安: 余裕のあるときに。担当: 診断担当者。" in summary, not recheck)

    def test_more_listed_guesses_than_the_first_three(self):
        """KEV に載った推定の指摘が優先対応事項に入り切らないとき: 残りは「このほか」に KEV 掲載と対応を書き、確認は診断担当者の対応事項に出す（黙って
        落とさない）。押し出された High の指摘も「このほか」に出る"""
        given = [npm(n, "p%d" % n, "medium", "tentative", kev=True, epss=1.0 - n / 10) for n in (1, 2, 3, 4)] + [{"n": 5, "path": "src/a.py"}]
        _env, summary, _detail, _ids = render({"asset": "self", "findings": given})
        self.assertIn("対応が必要な指摘が 2 件あります: 指摘 4「%s」（KEV 掲載。推定の確認／直ちに／診断担当者）、指摘 5「SQL インジェクション」（修正／次のリリースまで／開発担当者）。" % (PACKAGE_TITLE % "p4"), summary)
        self.assertIn("推定の指摘の確認と、確度の見直し（優先対応事項のほかに、該当箇所 4-1。指摘 ID 1 件: High 1。うち KEV 掲載 1 件）。対応の目安: 直ちに", summary)

    def test_other_guess_of_the_listed_package(self):
        """KEV に載った推定の指摘と、載っていない推定の Critical の指摘が、同じ部品にあるとき: 優先対応事項の重大度は一覧と同じで、どちらの ID も出す"""
        given = [npm(1, "lib", "medium", "tentative", kev=True), dict(npm(2, "lib", "critical", "tentative"), line=[1, 1])]
        _env, summary, detail, ids = render({"asset": "self", "findings": given})
        self.assertIn("対応: 推定の確認／直ちに／診断担当者） | Critical |", detail)
        self.assertIn("（該当箇所 1 か所（1-1。推定）。指摘 ID %s・%s）。対応内容: 推定の確認。対応の目安: 直ちに。" % (ids[1], ids[0]), summary)
        self.assertNotIn("推定の指摘の確認と、確度の見直し", summary)

    def test_what_was_confirmed_for_one_of_the_listed(self):
        """KEV に載った勧告が 2 件あり、片方だけ呼び出しを確認できたとき: 部品は Critical で、影響の文は確認できたと書く。確度が追跡済みのままでも、
        呼び出す所の記録が無ければ High にし、確認できたと書かない"""
        used, unknown = "影響する機能を呼び出す所も、コードで確認しました", "影響を受ける条件に該当するかは、まだ確認できていません"
        both = [npm(1, "lib", "low", kev=True), dict(npm(2, "lib", "low", "tentative", kev=True), line=[1, 1])]
        for given, level, yes, no in ((both, "Critical", used, unknown), ([npm(1, "lib", "low", kev=True, flow=False)], "High", unknown, used)):
            with self.subTest(level=level):
                _env, summary, detail, _ids = render({"asset": "self", "findings": given})
                self.assertIn("対応が必要な指摘は 1 件です（重大度の内訳: %s 1）。" % level, summary)
                self.assertIn(yes, summary)
                self.assertNotIn(no, summary)
                self.assertEqual("- %s\n" % findings.DEPS_LOST in detail, level == "High")

    def test_listed_but_already_fixed(self):
        """KEV に載った勧告が修正確認済みで、載っていない推定だけが残る部品は、後ろの組のまま（直したものは、並びと印を変えない）"""
        fixed = {"state": "fixed", "regression": {"result": "resolved", "range": "static_only", "version_check": "declared", "confidence": "firm"}}
        given = [dict(npm(1, "lib", "low", kev=True), **fixed), npm(2, "lib", "low", "tentative"), {"n": 3, "path": "src/a.py", "level": "low"}]
        _env, _summary, detail, _ids = render({"asset": "self", "findings": given})
        apart = part(detail, "#### " + sections.LIST_GROUPS[1], "### ")
        self.assertIn("| **2** | **%s**（該当箇所 1 か所。対応: 推定の確認／修正を依頼する前／診断担当者） | Low |" % (PACKAGE_TITLE % "lib"), apart)
        self.assertNotIn(sections.KEV_GUESS_NOTE, detail)

    def test_work_outside_the_code_is_not_called_done(self):
        """直した（という申告のある）指摘でも、鍵の入れ替えなどコードの外の対応が済んだかは確かめていないので、対応の欄を「不要」だけにせず、再確認の
        結果と、診断担当者の対応事項に書く。コードの修正で終わる指摘と、未対応の指摘（対応内容に書いてある）には書かない"""
        fixed = {"state": "fixed", "regression": {"result": "resolved", "range": "static_only", "version_check": "declared", "confidence": "firm"}}
        pending = {"state": "fix_pending", "regression": {"result": "indeterminate", "reasons": ["REMATCH_FAILED"]}}
        evil, secret, plain = npm(1, "lib", "unrated", advisory="MAL-2026-0001", flow=False), {"n": 2, "viewpoint": "VP-INC-CF-06", "path": "src/a.py"}, {"n": 3, "path": "src/b.py"}
        rows = (
            (dict(evil, **fixed), consequences.MALICIOUS_STEP, "使用の中止と入れ替えが済んでいれば不要"),
            (dict(secret, **fixed), consequences.FIRST_STEPS["VP-INC-CF-06"], "失効と入れ替えが済んでいれば不要"),
            (dict(secret, **pending), consequences.FIRST_STEPS["VP-INC-CF-06"], "再確認／次のリリースまで／診断担当者"),
            (dict(plain, **fixed), None, "不要"), (evil, None, None), (secret, None, None),
        )
        for given, step, handling in rows:
            with self.subTest(given=given):
                _env, summary, detail, _ids = render({"asset": "self", "findings": [given]})
                if handling:
                    self.assertIn("。対応: %s） |" % handling, detail)
                    # 見出し表にも、同じ対応を出す（ただの「不要」のときは、行を出さない）
                    self.assertEqual(re.findall(r"\n\| 対応内容 \| ([^|]+) \|", part(detail, "### 指摘 1 ", "#### ")), [] if handling == "不要" else [handling.partition("／")[0]])
                for text in (summary, detail):
                    self.assertEqual("コードの外の対応が済んだかの確認" in text, step is not None)
                    if step:
                        self.assertIn("直した指摘の、コードの外の対応が済んだかの確認（該当箇所 1-1: %s）。対応の目安: 直ちに。" % step[0], text)
                self.assertEqual("- 確かめていないこと: " in detail, step is not None)
                if step:
                    self.assertIn("\n- 確かめていないこと: %sが済んだか。済んでいなければ、直ちに行ってください\n" % step[0], part(detail, "###### 再確認の結果", "######"))
        # 直した箇所が 2 つ以上あれば、対応ごとに番号を並べる（コードの修正で終わる箇所は入れない）
        more = dict(secret, n=4, path="src/c.py")
        summary = render({"asset": "self", "findings": [dict(item, **fixed) for item in (evil, secret, plain, more)]})[1]
        self.assertIn("（該当箇所 1-1: %s、該当箇所 2-1・2-2: %s）。" % (consequences.MALICIOUS_STEP[0], consequences.FIRST_STEPS["VP-INC-CF-06"][0]), summary)
        # 同じ所のほかの指摘も一緒に直っていても（版を上げて、両方が解消した形）、書き落とさない
        summary = render({"asset": "self", "findings": [dict(evil, **fixed), dict(npm(2, "lib", "medium"), line=[1, 1], **fixed)]})[1]
        self.assertIn("（該当箇所 1-1: %s）。" % consequences.MALICIOUS_STEP[0], summary)
        # 侵害された版は直り、ほかの脆弱性だけが残る部品でも、要約に残る
        summary = render({"asset": "self", "findings": [dict(evil, **fixed), dict(npm(2, "lib", "medium"), path="b/package-lock.json")]})[1]
        self.assertIn("（該当箇所 1-2: %s）。" % consequences.MALICIOUS_STEP[0], summary)

    def test_versions_of_the_finding(self):
        """修正確認済みの版は、題名・当たる版・勧告の数に入れない（侵害された版が今もあるように読めないように）。直したという申告の後は、今の版が分からない
        ので、どの状態でも「使っている」と書かない"""
        fixed = {"state": "fixed", "regression": {"result": "resolved", "range": "static_only", "version_check": "declared", "confidence": "firm"}}
        evil = dict(npm(1, "lib", "unrated", advisory="MAL-2026-0001", flow=False, version="1.0.1"), **fixed)
        other = dict(npm(2, "lib", "medium", version="1.0.2"), path="b/package-lock.json")
        mixed = render({"asset": "self", "findings": [evil, other]})[2]
        self.assertIn("### 指摘 1 %s\n" % (PACKAGE_TITLE % "lib"), mixed)
        self.assertIn("\n- lib（npm）の版 1.0.2 は、公開された勧告 1 件に当たります（1 か所）。\n- %s\n" % findings.DEPS_TRACED, mixed)
        done = render({"asset": "self", "findings": [evil]})[2]
        self.assertIn("### 指摘 1 依存 lib（npm）の侵害された版（悪性のコードの報告）\n", done)
        self.assertIn("\n- lib（npm）の版 1.0.1 は、公開された勧告 1 件に当たります（1 か所）。\n- %s\n" % findings.DEPS_MALICIOUS_FIXED, done)
        self.assertNotIn(findings.DEPS_MALICIOUS, mixed + done)
        pending = {"state": "fix_pending", "regression": {"result": "indeterminate", "reasons": ["NOT_APPROVED"]}}
        waiting = render({"asset": "self", "findings": [dict(npm(1, "lib", "unrated", advisory="MAL-2026-0001", flow=False, version="1.0.1"), **pending)]})[2]
        self.assertIn("\n- lib（npm）の版 1.0.1 は、公開された勧告 1 件に当たります（1 か所）。\n- %s\n" % findings.DEPS_MALICIOUS, waiting)
        self.assertNotIn("使っている lib", mixed + done + waiting)

    def test_same_incident_is_counted_once(self):
        """侵害版の一覧の項目と、そのもとになった勧告は、同じ 1 件の勧告と数える（別名の重ならない勧告は、別に数える）"""
        entry = next(entry for entry in knowledge.load("compromised")["entries"] if entry["identifiers"]["ghsa"] and entry["identifiers"]["pysec"])
        (ghsa,), (pysec,) = entry["identifiers"]["ghsa"], entry["identifiers"]["pysec"]
        listed = npm(1, "lib", "unrated", advisory=entry["id"], data_source="compromised", flow=False)
        by_name = dict(npm(2, "lib", "high", advisory=ghsa, flow=False), line=[1, 1])  # 前の版の台帳の形（別名に一覧の項目が無い）
        by_alias = dict(npm(3, "lib", "high", advisory=pysec, aliases=[entry["id"]], flow=False), line=[1, 1])
        other = dict(npm(4, "lib", "low"), line=[1, 1])
        for given, count in (([listed], 1), ([listed, by_name], 1), ([by_name, by_alias], 1), ([by_name, by_alias, listed], 1), ([listed, by_alias, other], 2), ([by_name, other], 2)):
            with self.subTest(given=[item["n"] for item in given]):
                self.assertIn("は、公開された勧告 %d 件に当たります（1 か所）。" % count, render({"asset": "self", "findings": given})[2])
        # 修正済みの版の記録の有無も、事案ごとに数える（どれか 1 つの勧告に記録があれば、記録が無いとは書かない）
        known = {"ecosystem": "npm", "name": "lib", "version": "1.0.0"}
        for name in (ghsa, pysec):
            lookup = {"tmp": {"intel_results": {"counts": {}, "packages": [dict(known, advisories=[{"advisory_id": name, "aliases": [], "fixed_versions": ["1.0.9"]}])]}}}
            with self.subTest(fixed=name):
                summary = render(dict(lookup, asset="self", findings=[listed, by_name, by_alias]))[1]
                self.assertIn("修正済みの版（照会元の値）: 1.0.9（%s）" % name, summary)
                self.assertNotIn("修正済みの版の記録が無い", summary)
        self.assertIn("修正済みの版の記録が無い勧告が 1 件あります", render(dict(lookup, asset="self", findings=[listed, by_alias, other]))[1])

    def test_listed_and_accepted(self):
        """受容した指摘の重大度も、引き上げた後の値と KEV 掲載の印で書く（受容した後に掲載されたことに気付けるように）"""
        accepted = {"state": "accepted", "suppression": {"kind": "accepted", "reason": "理由", "expires": "2027-03-31"}}
        detail = render({"asset": "self", "findings": [dict(npm(1, "lib", "low", kev=True), **accepted)]})[2]
        self.assertIn("\n  - 重大度: Critical（%s）\n" % findings.KEV_MARK, part(detail, "#### 受容", "#### "))
        plain = render({"asset": "self", "findings": [dict(npm(1, "lib", "low"), **accepted)]})[2]
        self.assertIn("\n  - 重大度: Low\n", part(plain, "#### 受容", "#### "))
        malicious = render({"asset": "self", "findings": [dict(npm(1, "lib", "unrated", advisory="MAL-2026-0001"), **accepted)]})[2]
        self.assertIn("\n  - 重大度: Critical（悪性のコードの報告）\n", part(malicious, "#### 受容", "#### "))

    def test_fixes_of_two_versions(self):
        """同じ勧告に当たる版が 2 つあり、直る版が違うか、片方だけ記録が無ければ、指摘した版ごとに書く。同じなら 1 つにまとめる"""
        first, second = npm(1, "lib", "high", version="1.0.0"), dict(npm(2, "lib", "high", advisory="GHSA-0000-0000-0001", version="2.0.0"), line=[5, 5])
        known = lambda version, fixed: {"ecosystem": "npm", "name": "lib", "version": version, "advisories": [{"advisory_id": "GHSA-0000-0000-0001", "aliases": [], "fixed_versions": fixed}]}  # noqa: E731
        name = "（GHSA-0000-0000-0001）"
        rows = (
            (["1.0.9"], ["2.0.5"], "版 1.0.0: 1.0.9%s。版 2.0.0: 2.0.5%s）" % (name, name)), (["2.0.5"], ["2.0.5"], "2.0.5%s）" % name),
            (["1.0.9"], [], "版 1.0.0: 1.0.9%s。版 2.0.0: 修正済みの版の記録が無い勧告が 1 件あります）" % name), ([], [], None),
        )
        for one, two, expected in rows:
            with self.subTest(one=one, two=two):
                lookup = {"intel_results": {"counts": {}, "packages": [known("1.0.0", one), known("2.0.0", two)]}}
                summary = render({"asset": "self", "findings": [first, second], "tmp": lookup})[1]
                self.assertEqual("。修正済みの版（照会元の値）: %s" % expected in summary, expected is not None)
                self.assertEqual("修正済みの版（照会元の値）" in summary, expected is not None)
                self.assertNotIn("どの勧告も直る版に更新してください", summary)

    def test_malicious_and_listed(self):
        """悪性の報告と KEV の掲載の両方がある部品は、呼び出しを確認できていなくても Critical で、重大度の理由と影響は悪性の部品として書く。先に並べる理由・
        一覧の印・受容の印には、両方を書く"""
        both = npm(1, "lib", "unrated", "tentative", advisory="MAL-2026-0001", kev=True, flow=False)
        _env, summary, detail, _ids = render({"asset": "self", "findings": [both, npm(2, "other", "critical", kev=True)]})
        self.assertIn("\n| **1** | **依存 lib（npm）の侵害された版（悪性のコードの報告）**（該当箇所 1 か所。KEV 掲載。対応: ", detail)
        self.assertIn("） | Critical | 追跡済み 1 | 未対応 1 |\n", detail)
        self.assertIn("\n- 重大度 Critical: 照会元に重大度の区分はありませんが、悪性のコードを含むと報告された版で、使い方によらず危険なので、Critical にしています\n", detail)
        self.assertIn("\n| %s | %s・%s |\n" % (findings.RAISED_LABEL, findings.RAISED_LABELS["malicious"], findings.RAISED_LABELS["kev"]), detail)
        first = next(line for line in summary.split("\n") if line.startswith("1. 指摘 1「依存 lib"))
        self.assertIn("悪性のコードを含むと報告された部品を使い続けることになり、", first)
        self.assertNotIn("KEV 掲載", first)
        accepted = {"state": "accepted", "suppression": {"kind": "accepted", "reason": "理由", "expires": "2027-03-31"}}
        self.assertIn("\n  - 重大度: Critical（悪性のコードの報告・KEV 掲載）\n", render({"asset": "self", "findings": [dict(both, **accepted)]})[2])

    def test_trust_of_a_malicious_package(self):
        """検証の AI が確度を下げるか人の確認に回していても、悪性の部品は追跡済みとして対応を求め、その判断と、変えない理由を根拠に書く。推定の確認には
        回さない"""
        for decision, label in (("downgrade", "確度を下げると判断"), ("needs_human", "人の確認が必要と判断")):
            with self.subTest(decision=decision):
                given = dict(npm(1, "lib", "unrated", "tentative", advisory="MAL-2026-0001", flow=False), verification={"decision": decision, "note": "使われていない", "evidence": []})
                _env, summary, detail, _ids = render({"asset": "self", "findings": [given]})
                self.assertIn("。対応内容: %s、部品の更新・置き換え。対応の目安: 直ちに。" % consequences.MALICIOUS_STEP[0], summary)
                self.assertNotIn("推定", part(detail, "### 指摘 1 ", "## 5"))
                self.assertIn("\n- %s\n" % findings.MALICIOUS_TRUST, detail)
                self.assertIn("\n- 別の AI による検証: %s（" % label, detail)
        self.assertNotIn(findings.MALICIOUS_TRUST, render({"asset": "self", "findings": [npm(1, "lib", "low")]})[2])

    def test_kev_that_could_not_be_checked(self):
        """KEV への掲載を確かめられなかった依存は、重大度を変えずに、その件数を留意事項に書く（低く見えているおそれを黙らない）。無ければ書かない"""
        _env, summary, detail, _ids = render({"asset": "self", "findings": [npm(1, "lib", "medium", kev="unknown"), npm(2, "other", "medium")]})
        note = sections.KEV_UNKNOWN_NOTE % 1
        for text in (summary, detail):
            self.assertIn(note, text)
        self.assertIn("対応が必要な指摘は 2 件です（重大度の内訳: Medium 2）。", summary)
        self.assertIn("掲載を確かめられませんでした（未掲載とは限りません）", detail)
        self.assertNotIn("への掲載を確かめられなかった", render({"asset": "self", "findings": [npm(1, "lib", "medium", kev=True)]})[1])

    def test_numbers_of_the_raised_level(self):
        """引き上げた後の重大度で、全体の状況・件数の内訳・一覧の数がそろう"""
        given = [npm(1, "a", "low", kev=True), npm(2, "b", "low", "tentative", kev=True), npm(3, "c", "low")]
        _env, summary, detail, _ids = render({"asset": "self", "findings": given})
        for text in (summary, detail):
            self.assertIn("（うち推定だけのもの 1 件。重大度の内訳: Critical 1・High 1・Low 1）", text)
            self.assertIn("\n| 未対応 | 2 か所 | Critical 1・Low 1 |\n| 未対応（推定） | 1 か所 | High 1 |\n", text)
            self.assertIn("\n| 合計 | 3 か所 | Critical 1・High 1・Low 1 |\n", text)
        self.assertEqual([line.split(" | ")[2] for line in part(detail, "### 指摘一覧", "### ").split("\n") if line.startswith("| **")], ["Critical", "High", "Low"])

    def test_listed_guess_counts_in_the_priority(self):
        """追跡済みの Low と、KEV に載った推定が 1 つの部品にあるとき: 優先対応事項の順は、一覧と同じ（推定の分も High として数える）。修正済みの版は、
        推定の勧告の物も書く（更新する版を決めるのに要る）"""
        advisories = [{"advisory_id": "GHSA-0000-0000-000%d" % n, "aliases": [], "fixed_versions": [version]} for n, version in ((1, "1.0.1"), (2, "1.2.0"))]
        known = {"intel_results": {"packages": [{"ecosystem": "npm", "name": "lib", "version": "1.0.0", "advisories": advisories}]}}
        given = [npm(1, "lib", "low"), dict(npm(2, "lib", "low", "tentative", kev=True), line=[1, 1]), {"n": 3, "path": "src/a.py", "level": "medium"}]
        _env, summary, _detail, _ids = render({"asset": "self", "findings": given, "tmp": known})
        lines = [line for line in summary.split("\n") if line.startswith(("1. ", "2. "))]
        self.assertEqual([line[:8] for line in lines], ["1. 指摘 1「", "2. 指摘 2「"])
        self.assertIn("修正済みの版（照会元の値）: 1.2.0（GHSA-0000-0000-0002）、1.0.1（GHSA-0000-0000-0001）。どの勧告も直る版に更新してください", lines[0])

    def test_marked_findings_come_first_in_their_level(self):
        """KEV 掲載と示した指摘は、同じ重大度の中で、示していない指摘より先に並ぶ（重大度を決めた勧告と、KEV に載った勧告が別でも）。その中は、EPSS の
        いちばん高い値の順。悪性と報告された部品は、照会元の区分が無くても Critical の中のいちばん先"""
        given = [
            {"n": 1, "path": "src/a.py", "level": "critical"}, npm(2, "plain", "critical", epss=0.9),
            npm(3, "mixed", "critical"), dict(npm(4, "mixed", "low", "tentative", kev=True, epss=0.2), line=[3, 3]),
            npm(5, "listed", "low", kev=True), dict(npm(6, "listed", "low", epss=0.1), line=[5, 5]), npm(7, "evil", "unrated", advisory="MAL-2026-0007", flow=False),
        ]
        _env, summary, detail, _ids = render({"asset": "self", "findings": given})
        rows = [line for line in part(detail, "### 指摘一覧", "### ").split("\n") if line.startswith("| **")]
        self.assertEqual([re.search(r"依存 ([a-z]+)|SQL", row).group(1) for row in rows], ["evil", "mixed", "listed", "plain", None])
        self.assertEqual(["KEV 掲載" in row for row in rows], [False, True, True, False, False])
        self.assertEqual([" | Critical" in row for row in rows], [True] * 5)
        self.assertEqual([line[:8] for line in summary.split("\n") if line.startswith(("1. ", "2. ", "3. "))], ["1. 指摘 1「", "2. 指摘 2「", "3. 指摘 3「"])

    def test_order_of_the_places(self):
        """1 つの指摘の中の該当箇所も、同じ重大度なら、悪性と報告された版、KEV に載ったものの順に先にする"""
        given = [dict(npm(1, "lib", "critical"), path="a.json"), dict(npm(2, "lib", "low", kev=True), path="y.json"), dict(npm(3, "lib", "high"), path="b.json")]
        given += [dict(npm(4, "lib", "unrated", advisory="MAL-2026-0004", flow=False), path="z.json")]
        detail = render({"asset": "self", "findings": given})[2]
        order = lambda detail: [line.split(" ")[2].split("（")[0] for line in detail.split("\n") if line.startswith("##### 1-")]  # noqa: E731
        self.assertEqual(order(detail), ["z.json", "y.json", "a.json", "b.json"])
        # 同じ箇所の、修正確認済みの悪性の版と KEV の掲載は、順を上げない
        fixed = {"state": "fixed", "regression": {"result": "resolved", "range": "static_only", "version_check": "declared", "confidence": "firm"}}
        given = [dict(npm(n, "lib", "critical"), path=path, line=[1, 1]) for n, path in ((1, "a.json"), (2, "b.json"), (3, "c.json"))]
        given += [dict(npm(4, "lib", "low", advisory="MAL-2026-0004"), path="c.json", line=[1, 1], **fixed), dict(npm(5, "lib", "low", kev=True), path="b.json", line=[1, 1], **fixed)]
        self.assertEqual(order(render({"asset": "self", "findings": given})[2]), ["a.json", "b.json", "c.json"])

    def test_nothing_is_cut_silently(self):
        """優先対応事項に入らない指摘は、数・番号・題名・対応を示す（3 件で全部に見えないように）。多ければ残りを数で示し、推定だけの物は必ず番号を出す"""
        views = (SQL, XSS, "VP-ASW-02", "VP-ASW-03", "VP-ASW-04")
        _env, summary, _detail, _ids = render({"asset": "self", "findings": [{"n": n, "viewpoint": vid, "path": "src/%d.py" % n} for n, vid in enumerate(views, 1)]})
        self.assertIn("\n3. 指摘 3", summary)
        self.assertNotIn("\n4. ", summary)
        names_ = [consequences.name_of(vid) for vid in views]
        where = "該当箇所は「3 診断結果」の「指摘一覧」にあります。"
        todo = "修正／次のリリースまで／開発担当者"
        self.assertIn("- このほか、対応が必要な指摘が 2 件あります: 指摘 4「%s」（%s）、指摘 5「%s」（%s）。%s" % (names_[3], todo, names_[4], todo, where), summary)
        self.assertIn("- " + consequences.caveat(), summary)
        # 推定だけの指摘も数え、対応内容で分かるようにする
        todo = "推定の確認／直ちに／診断担当者"
        given = [{"n": n, "viewpoint": vid, "path": "src/%d.py" % n, "confidence": "tentative" if n > 3 else "firm"} for n, vid in enumerate(views, 1)]
        self.assertIn("が 2 件あります: 指摘 4「%s」（%s）、指摘 5「%s」（%s）。%s" % (names_[3], todo, names_[4], todo, where), render({"asset": "self", "findings": given})[1])
        many = [{"n": n, "viewpoint": vid, "path": "src/%d.py" % n, "confidence": "tentative" if n > 8 else "firm"} for n, vid in enumerate(
            views + ("VP-ASW-06", "VP-ASW-07", "VP-ASW-11", "VP-SQL-01", "VP-SQL-03"), 1)]
        summary = render({"asset": "self", "findings": many})[1]
        self.assertIn("対応が必要な指摘が 7 件あります: 指摘 4「", summary)
        self.assertIn("）、ほか 2 件（うち推定だけのものは、指摘 9・10）。" + where, summary)

    def test_handling_of_every_finding(self):
        """どの指摘にも 対応内容・対応の目安・担当 がある: 修正・再確認・推定の確認・不要（修正確認済み）。見つかった秘密は、修正を待たずに失効させる
        ことが、目安で分かる"""
        pending = {"state": "fix_pending", "regression": {"result": "indeterminate", "reasons": ["REMATCH_FAILED"]}}
        fixed = {"state": "fixed", "regression": {"result": "resolved", "range": "static_only", "version_check": "declared", "confidence": "firm"}}
        secret = "見つかった鍵・パスワードなどの失効と入れ替え、修正"
        package = {"ecosystem": "PyPI", "name": "requests", "version": "2.0.0", "advisory": "GHSA-9wx4-h78v-vm56", "kev": False, "epss": None, "cvss": []}
        rows = (
            ({}, ("修正", "次のリリースまで", "開発担当者")),
            ({"level": "critical", "area": "config", "viewpoint": "VP-CFG-01"}, ("修正", "直ちに", "開発・運用担当者")),
            ({"viewpoint": "VP-INC-CF-06"}, (secret, "失効と入れ替えは直ちに、修正は次のリリースまで", "開発担当者")),
            ({"viewpoint": "VP-INC-CF-06", "level": "critical"}, (secret, "直ちに", "開発担当者")),
            ({"viewpoint": "VP-IPA20-12", "level": "medium"},
             ("推測されやすいパスワードの変更、修正", "パスワードの変更は直ちに、修正は計画的に（次の改修の機会）", "開発担当者")),
            ({"area": "deps", "viewpoint": "VP-INC-FW-01", "package": package}, ("部品の更新・置き換え", "次のリリースまで", "開発担当者（依存関係の管理）")),
            (dict(pending, viewpoint="VP-INC-CF-06"), ("再確認", "次のリリースまで", "診断担当者")),
            (dict(pending, level="medium"), ("再確認", "計画的に（次の改修の機会）", "診断担当者")),
            ({"confidence": "tentative"}, ("推定の確認", "直ちに", "診断担当者")),
            ({"confidence": "tentative", "level": "low"}, ("推定の確認", "修正を依頼する前", "診断担当者")),
            (fixed, None),
        )
        for given, expected in rows:
            with self.subTest(given=given):
                detail = render({"asset": "self", "findings": [dict(given, n=1)]})[2]
                self.assertIn("。対応: %s） |" % ("／".join(expected) if expected else "不要"), part(detail, "### 指摘一覧", "### "))
                parent = part(detail, "### 指摘 1 ", "## 5")
                for head, value in zip(findings.HANDLING_HEADS, expected or ()):
                    self.assertIn("| %s | %s |" % (head, value), parent)
                self.assertEqual("| 対応内容 |" in parent, expected is not None)
                self.assertEqual("- 修正したら、診断担当者に再確認を依頼してください。" in parent, expected is not None)

    def test_recheck_is_listed_once(self):
        """修正確認待ちの再確認は、優先対応事項に出していないものだけを、診断担当者の対応事項に 1 回出す（同じ件に、別の目安を付けない）"""
        pending = {"state": "fix_pending", "level": "medium", "regression": {"result": "indeterminate", "reasons": ["REMATCH_FAILED"]}}
        views = (SQL, "VP-ASW-02", "VP-ASW-03")
        given = [{"n": n, "viewpoint": vid, "path": "src/%d.py" % n} for n, vid in enumerate(views, 1)] + [dict(pending, n=4, viewpoint=XSS, path="src/4.py")]
        event = [{"name": "retest_selected", "finding_ids": [4]}]
        line = "- 診断担当者の対応事項: 修正確認待ちの再確認（該当箇所 4-1）。対応の目安: 計画的に（次の改修の機会）。理由: 修正されたかを、まだ判定できていないため。"
        for mode, events in (("audit", []), ("retest", event)):
            with self.subTest(mode=mode):
                summary = render({"asset": "self", "mode": mode, "findings": given, "events": events})[1]
                self.assertIn(line, summary)
                self.assertEqual(summary.count("再確認（該当箇所"), 1)
        # 優先対応事項の「再確認」に出した指摘は、対応事項に重ねない
        summary = render({"asset": "self", "mode": "retest", "findings": [dict(pending, n=1)], "events": [{"name": "retest_selected", "finding_ids": [1]}]})[1]
        self.assertIn("。対応内容: 再確認。対応の目安: 計画的に（次の改修の機会）。担当: 診断担当者。", summary)
        self.assertNotIn("診断担当者の対応事項", summary)
        # 台帳に無い指摘など、ほかに出ない対象は残す
        summary = render({"asset": "self", "mode": "retest", "findings": [{"n": 1}], "events": [{"name": "retest_selected", "finding_ids": [1]}]})[1]
        self.assertIn("判定できていない再確認の対象 1 件の再確認（BB-", summary)

    def test_reach_of_a_package(self):
        """依存の指摘は、使っている所を追跡したか、名前と版の一致だけかを、勧告ごとの根拠に合わせて書く（追跡した物に「確認していません」と書かない）"""

        def package(n, advisory, confidence):
            item = {"ecosystem": "PyPI", "name": "requests", "version": "2.0.0", "advisory": advisory, "kev": False, "epss": None, "cvss": []}
            return {"n": n, "area": "deps", "viewpoint": "VP-INC-FW-01", "path": "requirements.txt", "line": [3, 3], "confidence": confidence, "package": item, "rationale": "使っている"}

        class Traced(trr.Fixture):
            def _finding(self, item):
                finding = super(Traced, self)._finding(item)
                if item["confidence"] == "firm":
                    finding["analysis"]["dataflow"] = [{"path": "src/client.py", "line_start": 4, "line_end": 6, "note": ""}]
                return finding

        first, second = "GHSA-9wx4-h78v-vm56", "PYSEC-2023-74"
        rows = (
            (("firm", "firm"), "- %s\n" % findings.DEPS_TRACED, (findings.DEPS_UNSEEN,)),
            (("tentative", "tentative"), "- %s\n" % findings.DEPS_UNSEEN, (findings.DEPS_TRACED,)),
            (("firm", "tentative"), "- %s: %s\n- %s: %s\n" % (first, findings.DEPS_TRACED, second, findings.DEPS_UNSEEN), ()),
        )
        for levels, expected, absent in rows:
            with self.subTest(levels=levels), mock.patch.object(trr, "Fixture", Traced):
                detail = render({"asset": "self", "findings": [package(1, first, levels[0]), package(2, second, levels[1])]})[2]
                self.assertIn(expected, detail)
                self.assertIn("- requests（PyPI）の版 2.0.0 は、公開された勧告 2 件に当たります（1 か所）。", detail)
                for text in absent:
                    self.assertNotIn(text, detail)
                self.assertEqual("- 使っている所（引用を照合済み）: src/client.py（4〜6 行）" in detail, "firm" in levels)

    def test_how_the_confidence_was_decided(self):
        """確度の根拠は、検証の判断だけでなく、その前の調べ方も、履歴の順に書く（検証の後は、記録の根拠が検証に替わるため）"""

        class Verified(trr.Fixture):
            def _finding(self, item):
                finding = super(Verified, self)._finding(item)
                first = finding["confidence"]["history"][0]
                finding["confidence"].update({"basis": "verifier_confirm", "history": [dict(first, reason="dataflow_traced"), dict(first, reason="verifier_confirm")]})
                return finding

        with mock.patch.object(trr, "Fixture", Verified):
            detail = render({"asset": "self", "findings": [{"n": 1}]})[2]
        self.assertIn("- 調べ方: 入力から処理までの経路を、照合した引用で追跡 → 別の AI による検証で、指摘のとおりと判断\n", detail)
        # 検証の判断の記録があれば、判断は「別の AI による検証」の行に書くので、調べ方には重ねない
        with mock.patch.object(trr, "Fixture", Verified):
            detail = render({"asset": "self", "findings": [{"n": 1, "verification": {"decision": "confirm"}}]})[2]
        self.assertIn("- 調べ方: 入力から処理までの経路を、照合した引用で追跡\n- 別の AI による検証: 指摘のとおりと判断（", detail)

    def test_code_of_what_was_changed(self):
        """未対応でない該当箇所の引用は、指摘したときの物と書く（今のコードと読み違えないように）"""
        fixed = {"state": "fixed", "regression": {"result": "resolved", "range": "static_only", "version_check": "declared", "confidence": "firm"}}
        for given, label in (({}, "該当コード"), (fixed, "該当コード（指摘したときのもの）")):
            with self.subTest(label=label):
                detail = render({"asset": "self", "findings": [dict(given, n=1, snippet="a = 1\n")]})[2]
                self.assertIn("\n- %s:\n" % label, detail)

    def test_reason_of_a_missing_quote(self):
        """引用が無い理由: 秘密の形の規則で見つけた指摘だけ、秘密の値のおそれと書く（ほかの指摘に書くと、秘密も漏れたと読まれる）"""
        spec = {"asset": "self", "findings": [{"n": 1}, {"n": 2, "path": "src/b.py", "viewpoint": "VP-INC-CF-06", "rule": "SEED-SEC-05"}]}
        detail = render(spec)[2]
        plain, secret = (part(detail, "##### %s " % number, "##### ", "### ") for number in ("1-1", "2-1"))
        self.assertIn("\n- 該当コード: 引用の記録がありません\n", plain)
        self.assertIn("\n- 該当コード: 秘密の値を含むおそれがあるので、引用を残していません。", secret)

    def test_package_group(self):
        """依存はパッケージごとに 1 つの指摘。勧告は同じ該当箇所の ID として並ぶ"""

        def package(n, advisory, level, **extra):
            item = {"ecosystem": "PyPI", "name": "requests", "version": "2.0.0", "advisory": advisory, "kev": False, "epss": None, "cvss": []}
            item.update(extra)
            return {"n": n, "area": "deps", "viewpoint": "VP-INC-FW-01", "path": "requirements.txt", "line": [3, 3], "level": level, "package": item}

        env, summary, detail, ids = render({"asset": "self", "findings": [package(1, "GHSA-9wx4-h78v-vm56", "high", kev=True), package(2, "PYSEC-2023-74", "medium")]})
        self.assertEqual((env["data"]["facts"]["groups"], env["data"]["facts"]["spots"]), (1, 1))
        self.assertIn("指摘 1「依存 requests（PyPI）の既知の脆弱性」（該当箇所 1 か所（1-1）。", summary)
        self.assertIn("公開されている弱点（既知の脆弱性）のある部品を使い続けることになり、その弱点を突かれるおそれがあります（KEV 掲載: 実際に悪用された報告があります。"
                      "影響する機能を呼び出す所も、コードで確認しました）", summary)
        block = part(detail, "##### 1-1 requirements.txt（3 行）の requests 2.0.0", "##### 1-2", "## 5")
        self.assertIn("| %s | GHSA-9wx4-h78v-vm56 | Critical |" % ids[0], block)
        self.assertIn("| %s | PYSEC-2023-74 | Medium |" % ids[1], block)
        self.assertIn("- 勧告: GHSA-9wx4-h78v-vm56 https://github.com/advisories/GHSA-9wx4-h78v-vm56", block)
        self.assertIn("- 勧告: PYSEC-2023-74 https://osv.dev/vulnerability/PYSEC-2023-74", block)
        self.assertNotIn("修正済みの版", summary)
        # 照会の結果に修正済みの版があれば、優先対応事項に添える（勧告ごとの値を重ねずに）
        advisories = [{"advisory_id": "GHSA-9wx4-h78v-vm56", "aliases": [], "fixed_versions": ["2.32.0"]}, {"advisory_id": "PYSEC-2023-74", "aliases": [], "fixed_versions": ["2.31.0", "2.32.0"]}]
        known = {"intel_results": {"packages": [{"ecosystem": "PyPI", "name": "requests", "version": "2.0.0", "advisories": advisories}]}}
        _env, summary, _detail, ids = render({"asset": "self", "findings": [package(1, "GHSA-9wx4-h78v-vm56", "high"), package(2, "PYSEC-2023-74", "medium")], "tmp": known})
        fixed = "修正済みの版（照会元の値）: 2.32.0（GHSA-9wx4-h78v-vm56）、2.31.0・2.32.0（PYSEC-2023-74）。どの勧告も直る版に更新してください"
        self.assertIn("（該当箇所 1 か所（1-1）。指摘 ID %s・%s。%s）。対応内容: 部品の更新・置き換え。" % (ids[0], ids[1], fixed), summary)
        malicious = render({"asset": "self", "findings": [package(1, "MAL-2024-0001", "critical")]})[2]
        self.assertIn("### 指摘 1 依存 requests（PyPI）の侵害された版（悪性のコードの報告）", malicious)
        self.assertIn("| 対応内容 | %s、部品の更新・置き換え |" % consequences.MALICIOUS_STEP[0], malicious)
        self.assertIn("| 対応の目安 | 直ちに |", malicious)
        # 重大度が低く付いていても、侵害された版の使用の中止と入れ替えは待たない
        lower = render({"asset": "self", "findings": [package(1, "MAL-2024-0001", "medium")]})[2]
        self.assertIn("| 対応の目安 | 直ちに |", lower)
        self.assertIn("- 重大度 Critical: 照会元の区分（GHSA）は Medium ですが、悪性のコードを含むと報告された版で、使い方によらず危険なので、Critical にしています\n", lower)
        self.assertIn("| %s | %s |" % (findings.RAISED_LABEL, findings.RAISED_LABELS["malicious"]), lower)

    def test_status_of_the_places(self):
        """全体の状況は、未対応・推定・修正確認待ちの該当箇所を分け、受容した数を添える（推定と修正確認待ちを「未対応」に数えない）"""
        pending = {"state": "fix_pending", "regression": {"result": "indeterminate", "reasons": ["NON_INTERACTIVE"]}}
        accepted = {"state": "accepted", "suppression": {"kind": "accepted", "reason": "理由", "expires": "2027-03-31"}}
        rows = (
            ([{"n": 1}, dict(pending, n=2, path="src/b.py"), dict(pending, n=3, path="src/c.py", confidence="tentative"), dict(accepted, n=4, path="src/d.py")],
             "対応が必要な指摘は 1 件です（重大度の内訳: High 1）。該当箇所は 3 か所です（状態の内訳: 未対応 1・修正確認待ち 1・修正確認待ち（推定）1）。"
             "このほか、受容した指摘が 1 件あります（修正したものではありません）。", "| 修正確認待ち（推定） | 1 か所 | High 1 |\n| 修正確認済み | 0 か所 | ― |\n| 合計 | 3 か所 | High 3 |"),
            ([dict(accepted, n=1)], "対応が必要な指摘は 0 件です。このほか、受容した指摘が 1 件あります（修正したものではありません）。", "| 合計 | 0 か所 | ― |"),
        )
        for given, expected, total in rows:
            with self.subTest(count=len(given)):
                _env, summary, detail, _ids = render({"asset": "self", "findings": given})
                for text in (summary, detail):
                    self.assertIn(expected, text)
                    self.assertIn(total, text)
                    self.assertIn("受容した指摘 1 件は、この表に入れていません（件数は、指摘 ID の数です）。", text)
        self.assertIn("\n指摘は 0 件です。このほか、受容した指摘が 1 件あります（修正したものではありません）。\n", detail)

    def test_every_state_of_a_finding_is_written(self):
        """1 つの指摘の該当箇所に、どの状態もそろっているとき、状態の内訳を途中で切らずに全部書く。全体の状況と件数の表とも同じ分け方・同じ数"""
        pending = {"state": "fix_pending", "regression": {"result": "indeterminate", "reasons": ["NO_ENV"]}}
        fixed = {"state": "fixed", "regression": {"result": "resolved", "range": "static_only", "version_check": "declared", "confidence": "firm"}}
        kinds = ({}, {"confidence": "tentative"}, pending, dict(pending, confidence="tentative"), fixed)
        _env, summary, detail, _ids = render({"asset": "self", "findings": [dict(kind, n=n, path="src/%d.py" % n) for n, kind in enumerate(kinds, 1)]})
        needed = "未対応 1・未対応（推定）1・修正確認待ち 1・修正確認待ち（推定）1"
        self.assertIn(" | %s・修正確認済み 1 |\n" % needed, part(detail, "### 指摘一覧", "### "))
        self.assertIn("\n| 状態 | %s・修正確認済み 1 |\n" % needed, detail)
        self.assertIn("（状態の内訳: %s）。" % needed, summary)
        rows = re.findall(r"\n\| ([^|]+) \| 1 か所 \| High 1 \|(?=\n)", summary)
        self.assertEqual(rows, ["未対応", "未対応（推定）", "修正確認待ち", "修正確認待ち（推定）", "修正確認済み"])

    def test_tentative_finding_after_retest_is_still_to_confirm(self):
        """再確認で判定できなかった推定の指摘は、追跡済みの表に混ざらず、診断担当者の対応事項として要約に出る。修正確認済みの該当箇所がある
        親も同じ"""
        spec = {
            "asset": "self",
            "findings": [
                {"n": 1, "confidence": "tentative", "state": "fix_pending", "regression": {"result": "indeterminate", "reasons": ["NON_INTERACTIVE"]}},
                {"n": 2, "path": "src/b.py", "state": "fixed", "regression": {"result": "resolved", "range": "static_only", "version_check": "declared", "confidence": "firm"}},
            ],
        }
        _env, summary, detail, _ids = render(spec)
        self.assertNotIn("SQL インジェクション", part(detail, "#### " + sections.LIST_GROUPS[0], "#### "))
        self.assertIn("**SQL インジェクション**", part(detail, "#### " + sections.LIST_GROUPS[1], "### "))
        self.assertIn("推定の指摘の確認と、確度の見直し（該当箇所 1-1。", summary)
        self.assertIn("推定の指摘がある該当箇所: 1-1。", summary)

    def test_open_tentative_beside_a_pending_one(self):
        """1 か所に、未対応の推定と修正確認待ちがあるとき: 件数の表の「未対応」と全体の状況が合い、推定の指摘の該当箇所の番号が必ず出る"""
        pending = {"state": "fix_pending", "regression": {"result": "indeterminate", "reasons": ["NON_INTERACTIVE"]}}
        given = [dict(pending, n=1, line=[5, 5]), {"n": 2, "line": [5, 5], "viewpoint": XSS, "confidence": "tentative"}]
        env, summary, _detail, ids = render({"asset": "self", "findings": given})
        self.assertEqual(env["data"]["facts"]["spots"], 1)
        self.assertIn("\n| 未対応 | 0 か所 | ― |\n| 未対応（推定） | 1 か所 | High 1 |\n| 修正確認待ち | 0 か所 | ― |\n", summary)
        self.assertIn("該当箇所は 1 か所です（状態の内訳: 未対応（推定）1）。", summary)
        self.assertIn("推定の指摘がある該当箇所: 1-1。", summary)
        self.assertIn("推定の指摘の確認と、確度の見直し（該当箇所 1-1。指摘 ID 1 件: High 1）", summary)
        self.assertIn("」（該当箇所 1 か所（1-1）。指摘 ID %s）。対応内容: 再確認。" % ids[0], summary)

    def test_title_follows_the_recommended_finding(self):
        """親の観点がどれも推定で、同じ場所の別の観点だけが追跡済みのとき: 優先対応事項の題名・ID・影響を、その観点にそろえる"""
        given = [
            {"n": 1, "path": "src/a.py", "line": [5, 5], "confidence": "tentative"}, {"n": 2, "path": "src/b.py", "line": [7, 7], "confidence": "tentative"},
            {"n": 3, "path": "src/a.py", "line": [5, 5], "viewpoint": XSS},
        ]
        _env, summary, detail, ids = render({"asset": "self", "findings": given})
        self.assertIn("### 指摘 1 SQL インジェクション", detail)
        line = next(line for line in summary.split("\n") if line.startswith("1. "))
        self.assertIn("1. 指摘 1 の該当箇所にある「%s」（該当箇所 1 か所（1-1）。指摘 ID %s。ほかに推定の 1-2 は、診断担当者の確認後に対応）" % (consequences.name_of(XSS), ids[2]), line)
        self.assertIn(consequences.of(XSS), line)
        self.assertNotIn(consequences.of(SQL), line)

    def test_impact_is_of_the_parent(self):
        """影響の文は親の観点の文。同じ場所に当たった別の観点の文は、分けて添える（重大度が高くても、親の文と取り替えない）"""
        given = [{"n": 1, "line": [5, 5]}, {"n": 2, "path": "src/b.py", "line": [7, 7]}, {"n": 3, "line": [5, 5], "viewpoint": XSS, "level": "critical"}]
        _env, summary, detail, _ids = render({"asset": "self", "findings": given})
        parent = part(detail, "### 指摘 1 SQL インジェクション", "## 5")
        impact = part(parent, "#### 想定される影響", "#### ")
        self.assertIn("\n- %s。\n" % consequences.of(SQL), impact)
        self.assertIn("\n- 「%s」の影響: %s。\n" % (consequences.name_of(XSS), consequences.of(XSS)), impact)
        self.assertIn("想定される影響: " + consequences.of(SQL), summary)

    def test_fixed_versions_per_advisory(self):
        """優先対応事項の「修正済みの版」: 同じ版の勧告をまとめ、記録の無い勧告と、入り切らない分の数を必ず示す"""

        def text(fixes, locks=1):
            advisories = [{"advisory_id": "GHSA-0000-0000-000%d" % n, "aliases": [], "fixed_versions": versions} for n, versions in enumerate(fixes)]
            known = {"intel_results": {"packages": [{"ecosystem": "npm", "name": "lib", "version": "1.0.0", "advisories": advisories}]}}
            package = {"ecosystem": "npm", "name": "lib", "version": "1.0.0", "kev": False, "epss": None, "cvss": []}
            rows = []
            for lock in range(locks):
                place = {"area": "deps", "viewpoint": "VP-INC-FW-01", "path": "app%d/package-lock.json" % lock, "line": [3, 3]}
                rows += [dict(place, n=len(advisories) * lock + n + 1, package=dict(package, advisory=item["advisory_id"])) for n, item in enumerate(advisories)]
            summary = render({"asset": "self", "findings": rows, "tmp": known})[1]
            found = [line for line in summary.split("\n") if line.startswith("1. ")][0]
            return found[found.index("修正済みの版") : found.index("）。対応内容:")] if "修正済みの版" in found else ""

        head = "修正済みの版（照会元の値）: "
        self.assertEqual(text([["1.2.0"], ["1.2.0"]]), head + "1.2.0（GHSA-0000-0000-0000・GHSA-0000-0000-0001）")
        self.assertEqual(text([["1.2.0"], []]), head + "1.2.0（GHSA-0000-0000-0000）。修正済みの版の記録が無い勧告が 1 件あります")
        self.assertEqual(text([[], []]), "")
        # 同じ版の部品が 2 つの依存の記録にあっても、勧告は 1 回だけ数える
        self.assertEqual(text([["1.2.0"], []], locks=2), text([["1.2.0"], []]))
        many = text([["1.%d.0" % n] for n in range(5)])
        self.assertTrue(many.endswith("1.2.0（GHSA-0000-0000-0002）、ほか 2 とおり（該当箇所の欄にあります）。どの勧告も直る版に更新してください"), many)
        self.assertTrue(text([["1.2.0"]] * 5).endswith("GHSA-0000-0000-0002・ほか 2 件）"))

    def test_recheck_is_done_by_the_auditor(self):
        """修正確認待ちだけの指摘の優先対応事項は、修正でなく再確認。行うのは診断担当者"""
        pending = {"n": 1, "state": "fix_pending", "regression": {"result": "indeterminate", "reasons": ["NON_INTERACTIVE"]}}
        _env, summary, _detail, ids = render({"asset": "self", "findings": [pending]})
        self.assertIn("1. 指摘 1「SQL インジェクション」（該当箇所 1 か所（1-1）。指摘 ID %s）。対応内容: 再確認。対応の目安: 次のリリースまで。担当: 診断担当者。" % ids[0], summary)

    def test_fixed_spot_does_not_raise_the_parent(self):
        """修正確認済みの該当箇所は、親の重大度を上げない（内訳と状態には残る）"""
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
        self.assertIn("対応が必要な指摘は 1 件です（重大度の内訳: Low 1）。該当箇所は 1 か所です（状態の内訳: 未対応 1）。", summary)


if __name__ == "__main__":
    unittest.main()
