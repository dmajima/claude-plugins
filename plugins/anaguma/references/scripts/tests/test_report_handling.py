# 対応の案内の試験: 1 つの部品に当たる勧告の、状態・確度・経路・KEV・重大度・箇所の組み合わせごとに、報告書の結果を、規則から別に求めた答えと比べる
# - 答え（Expected）は、実装の関数を使わずに、材料だけから求める: 先に行うこと・重大度・一覧と優先対応事項の順・診断担当者の対応事項・添える断り
# - 比べるのは、要約と詳細に実際に出る行（優先対応事項・このほか・診断担当者の対応事項・留意事項）と、一覧の順
# - 組み合わせで決まる所は、例を挙げる試験だけでは漏れが残ったので、全部の組を見る。材料は 1 回だけ作り、指摘だけを差し替える
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import collections
import itertools
import os
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import test_report_render as trr  # noqa: E402
from core import output  # noqa: E402
from report import report_render, sections  # noqa: E402

STATES = {
    "open": {},
    "fix_pending": {"state": "fix_pending", "regression": {"result": "indeterminate", "reasons": ["NO_ENV"]}},
    "fixed": {"state": "fixed", "regression": {"result": "resolved", "range": "static_only", "version_check": "declared", "confidence": "firm"}},
}
Mark = collections.namedtuple("Mark", "kev bad")
# 指摘の種類 = (状態, 追跡のしかた, 印, 照会元の区分)
# 追跡のしかた: traced = 経路がある・lost = 確度は追跡済みだが今の分析に経路が無い・guess = 推定
# 印: kev は、KEV に載っているか（None は、確かめられなかった）。bad は、悪性のコードを含むと報告された版か
LEFT = ("open", "fix_pending")
PLAIN, KEV, UNKNOWN, MAL, BOTH = Mark(False, False), Mark(True, False), Mark(None, False), Mark(False, True), Mark(True, True)
FEW = tuple(itertools.product(LEFT, ("traced", "guess"), (KEV, PLAIN), ("low", "critical"))) + tuple(itertools.product(LEFT, ("traced", "guess"), (MAL,), ("unrated",)))
KINDS = (
    tuple(itertools.product(LEFT, ("traced", "lost", "guess"), (KEV, PLAIN), ("low", "critical")))
    + tuple(itertools.product(LEFT, ("traced", "guess"), (KEV, PLAIN), ("unrated",)))
    + tuple(itertools.product(LEFT, ("traced", "guess"), (UNKNOWN,), ("low",)))
    + tuple(itertools.product(LEFT, ("traced", "lost", "guess"), (MAL,), ("unrated",)))
    + tuple(itertools.product(LEFT, ("guess",), (BOTH, Mark(None, True)), ("unrated",)))
    + (("fixed", "traced", KEV, "critical"), ("fixed", "guess", PLAIN, "low"), ("fixed", "traced", MAL, "low"))
)
PLACES = (("a", "a", "a"), ("a", "b", "c"))  # 同じ箇所・別の箇所（依存の記録のファイル）
# ほかの指摘（自社のコード。KEV とは無関係）の番号と重大度。SMALL は部品の指摘が必ず上位 3 件に入る数、LARGE は押し出される数
SMALL = ((4, "critical"), (5, "medium"))
LARGE = ((4, "critical"), (5, "critical"), (6, "critical"), (7, "high"))
RANK = {"critical": 5, "high": 4, "unrated": 3, "medium": 2, "low": 1}  # 未評価は、High の後で Medium の前
NAMES = (("critical", "Critical"), ("high", "High"), ("medium", "Medium"), ("low", "Low"), ("unrated", "未評価"))
WHEN = {
    "critical": "直ちに", "high": "次のリリースまで", "medium": "計画的に（次の改修の機会）", "low": "余裕のあるときに", "unrated": "重大度を人が決めてから",
}
FIX, CONFIRM, RECHECK = "部品の更新・置き換え", "推定の確認", "再確認"
AUDITOR, DEVELOPER = "診断担当者", "開発担当者（依存関係の管理）"
TITLES = {False: "「依存 lib（npm）の既知の脆弱性」", True: "「依存 lib（npm）の侵害された版（悪性のコードの報告）」"}
STOP = "侵害された版の使用の中止と、その版を動かした環境の鍵・パスワードの入れ替え、"
Row = collections.namedtuple("Row", "n folder state trust mark level")


def package(n, kind, folder):
    """同じ部品の勧告の指摘の材料"""
    state, trust, mark, level = kind
    advisory = ("MAL-2026-000%d" if mark.bad else "GHSA-0000-0000-000%d") % n
    known = {"ecosystem": "npm", "name": "lib", "version": "1.0.0", "advisory": advisory, "epss": None, "cvss": [], "flow": trust == "traced"}
    item = {"n": n, "area": "deps", "viewpoint": "VP-INC-FW-01", "path": "%s/package-lock.json" % folder, "line": [1, 1], "level": level}
    return dict(item, package=dict(known, kev="unknown" if mark.kev is None else mark.kev), confidence="tentative" if trust == "guess" else "firm", **STATES[state])


def other(n, level):
    return {"n": n, "path": "src/%d.py" % n, "viewpoint": "VP-ASW-%02d" % n, "level": level}


def level_of(kind):
    """利用者の決定: KEV に載ったものは、該当すると確認できれば critical、分からなければ high。もとの区分の方が高ければ下げない。悪性と報告された版は、
    使い方によらず critical"""
    _state, trust, mark, level = kind
    if mark.bad:
        return "critical"
    return max(level, "critical" if trust == "traced" else "high", key=RANK.get) if mark.kev else level


def top(rows):
    return max((row.level for row in rows), key=RANK.get)


def weight(rows):
    """並べるときの重さ（小さいほど先）: 重大度 → 悪性の報告があるか → KEV に載ったものがあるか"""
    return (-RANK[top(rows)], not any(row.mark.bad for row in rows), not any(row.mark.kev for row in rows))


class Expected(object):
    """規則から求めた答え（部品の指摘の分）"""

    def __init__(self, kinds, folders, others):
        # 悪性と報告された版は、台帳の確度が推定でも、追跡済みとして扱う
        rows = [Row(n, folder, kind[0], "traced" if kind[2].bad else kind[1], kind[2], level_of(kind)) for n, (kind, folder) in enumerate(zip(kinds, folders), 1)]
        self.rows = [row for row in rows if row.state in LEFT]
        self.done = [row for row in rows if row.mark.bad and row.state != "open"]  # 直した（という申告のある）侵害された版。鍵の入れ替えが済んだかは分からない
        self.firm = [row for row in self.rows if row.trust != "guess"]
        self.guess = [row for row in self.rows if row.trust == "guess"]
        listed = [row for row in self.guess if row.mark.kev]  # KEV に載った推定
        # 先に行うこと: 未対応で追跡済みなら更新。無ければ、KEV の推定の確認と再確認のうち重い方（同じなら推定の確認）。どちらも無ければ推定の確認
        if any(row.state == "open" for row in self.firm):
            self.task = FIX
        elif listed and (not self.firm or RANK[top(listed)] >= RANK[top(self.firm)]):
            self.task = CONFIRM
        elif self.firm:
            self.task = RECHECK
        else:
            self.task = CONFIRM if self.guess else None
        self.targets = self.guess if self.task == CONFIRM else self.firm
        # 優先対応事項の重大度と順は、追跡済みの指摘・KEV の推定・先に行うことの対象から決める。一覧は、対応が必要な指摘の全部から決める
        self.counted = [row for row in self.rows if row in self.firm or row in listed or row in self.targets]
        rest = [((-RANK[level], True, True), 1, n) for n, level in others]
        self.first = [n for _weight, _late, n in sorted(rest + ([(weight(self.counted), 0, 1)] if self.firm or listed else []))][:3]
        group = 0 if self.firm or listed else 2 if self.guess else 1  # 追跡済み（KEV の推定を含む）→ 修正確認済みだけ → 推定だけ
        own = [(group, weight(self.rows or [Row(0, "", "", "", PLAIN, "low")]), 0, 1)]
        self.listing = [entry[-1] for entry in sorted([(0,) + entry for entry in rest] + own)]

    def handling(self):
        """(対応内容, 対応の目安, 担当)"""
        if self.task == CONFIRM:
            return CONFIRM, "直ちに" if RANK[top(self.guess)] >= RANK["high"] else "修正を依頼する前", AUDITOR
        if self.task == RECHECK:
            return RECHECK, WHEN[top(self.firm)], AUDITOR
        return (STOP if any(row.mark.bad for row in self.firm) else "") + FIX, WHEN[top(self.counted)], DEVELOPER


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

    def check(self, kinds, folders, others):
        """答えと違う所の並び（無ければ空）"""
        items = [package(n, kind, folder) for n, (kind, folder) in enumerate(zip(kinds, folders), 1)] + [other(n, level) for n, level in others]
        report = report_render.Report(dict(self.material, findings=[self.finding(item) for item in items]))
        want = Expected(kinds, folders, others)
        title = TITLES[any(kind[2].bad for kind in [kind for kind in kinds if kind[0] in LEFT] or kinds)]  # 残っている問題の名前
        leaders = dict((group.number, min(int(view["id"][-4:]) for view in group.views)) for group in report.groups)
        number = next(number for number, leader in leaders.items() if leader == 1)
        group = report.groups[number - 1]
        places = dict((spot.view["finding"]["location"]["path"].split("/")[0], spot.number) for spot in group.spots)
        got = {
            "重大度": [view["level"] for view in sorted(group.views, key=lambda view: view["id"])],
            "一覧の順": [leaders[group.number] for group in report.groups],
            "優先対応事項の順": [leaders[item["number"]] for item in report.recommendation_items()],
        }
        answer = {"重大度": [level_of(kind) for kind in kinds], "一覧の順": want.listing, "優先対応事項の順": want.first}
        bad = ["%s: %s（答えは %s）" % (name, got[name], answer[name]) for name in answer if got[name] != answer[name]]
        lines = report.priority_lines()
        own = [line for line in lines if ". 指摘 %d%s（" % (number, title) in line]
        if want.rows and 1 in want.first:
            bad += self.wrong_item(own, report, want, places, "指摘 %d%s" % (number, title))
        elif own:
            bad.append("優先対応事項にある（答えは無し）")
        bad += self.wrong_rest(lines, want, "指摘 %d%s" % (number, title))
        bad += self.wrong_follow(lines, want, places)
        unknown = sum(1 for row in want.rows if row.mark.kev is None)
        if (sections.KEV_UNKNOWN_NOTE % unknown in report.notes()) != bool(unknown):
            bad.append("KEV を確かめられなかった件数の断り（答えは %d 件）" % unknown)
        return bad

    @staticmethod
    def wrong_item(own, report, want, places, name):
        """優先対応事項の行"""
        if len(own) != 1:
            return ["優先対応事項の行が %d 本" % len(own)]
        line, bad = own[0], []
        spots = sorted(set(places[row.folder] for row in want.targets))
        guess = "。推定" if want.task == CONFIRM else ""
        ids = [view["id"] for view in report.views if int(view["id"][-4:]) in [row.n for row in want.targets]]
        apart = sorted(set(places[row.folder] for row in want.guess) - set(places[row.folder] for row in want.firm)) if want.task != CONFIRM else []
        parts = [
            "%d. %s（該当箇所 %d か所（%s%s）。指摘 ID " % (want.first.index(1) + 1, name, len(spots), "・".join(spots), guess),
            "。対応内容: %s。対応の目安: %s。担当: %s。" % want.handling(),
        ] + ["ほかに推定の %s は、診断担当者の確認後に対応" % "・".join(apart)] * bool(apart)
        bad += ["優先対応事項の行に「%s」が無い" % text for text in parts if text not in line]
        if sorted(ids) != sorted(line.partition("。指摘 ID ")[2].partition("）。対応内容")[0].partition("。")[0].split("・")):
            bad.append("優先対応事項の指摘 ID が違う")
        if not apart and "ほかに推定の" in line:
            bad.append("推定の該当箇所を、別に書いている")
        bad_code = any(row.mark.bad for row in want.counted)
        if ("悪性のコードを含むと報告された部品を使い続ける" in line) != bad_code:
            bad.append("影響の文の悪性の部品の断りが違う")
        listed = [row for row in want.counted if row.mark.kev and not bad_code]  # 悪性の部品があれば、その影響だけを書く
        used = any(row.trust == "traced" for row in listed)
        if ("KEV 掲載" in line, "コードで確認しました" in line, "まだ確認できていません" in line) != (bool(listed), used, bool(listed) and not used):
            bad.append("影響の文の KEV の断りが違う")
        return bad

    @staticmethod
    def wrong_rest(lines, want, name):
        """「このほか」の文"""
        line = next((line for line in lines if line.startswith("- このほか、")), "")
        if not want.rows or 1 in want.first:
            return ["「このほか」にもある"] if name in line else []
        mark = "KEV 掲載。" if any(row.mark.kev for row in want.rows) else ""
        text = "%s（%s%s）" % (name, mark, "／".join(value.partition("（")[0] for value in want.handling()))
        return [] if text in line else ["「このほか」に「%s」が無い" % text]

    @staticmethod
    def wrong_follow(lines, want, places):
        """診断担当者の対応事項（推定の確認・再確認・コードの外の対応の確認）"""
        shown = want.task if 1 in want.first else None  # 優先対応事項に出したものは、重ねない
        guess = [] if shown == CONFIRM else want.guess
        ready = [folder for folder in places if any(row.folder == folder for row in want.firm) and all(row.state == "fix_pending" for row in want.firm if row.folder == folder)]
        ready = [] if shown == RECHECK else ready
        answer = []
        if guess:
            counts = [(name, sum(1 for row in guess if row.level == level)) for level, name in NAMES]
            tally = "・".join("%s %d" % pair for pair in counts if pair[1])
            listed = sum(1 for row in guess if row.mark.kev)
            where = "・".join(sorted(set(places[row.folder] for row in guess)))
            answer.append(
                "推定の指摘の確認と、確度の見直し（該当箇所 %s。指摘 ID %d 件: %s%s）。対応の目安: %s"
                % (where, len(guess), tally, "。うち KEV 掲載 %d 件" % listed if listed else "", "直ちに" if RANK[top(guess)] >= RANK["high"] else "修正を依頼する前")
            )
        if ready:
            level = top([row for row in want.firm if row.folder in ready])
            answer.append("修正確認待ちの再確認（該当箇所 %s）。対応の目安: %s。" % ("・".join(sorted(places[folder] for folder in ready)), WHEN[level]))
        if want.done:
            where = "・".join(sorted(set(places[row.folder] for row in want.done)))
            answer.append("直した指摘の、コードの外の対応が済んだかの確認（該当箇所 %s: %s）。対応の目安: 直ちに。" % (where, STOP.rstrip("、")))
        head = "- 診断担当者の対応事項: "
        found = [line[len(head) :] for line in lines if line.startswith((head + "推定の", head + "修正確認待ち", head + "直した"))]
        if len(found) == len(answer) and all(line.startswith(text) for line, text in zip(found, answer)):
            return []
        return ["診断担当者の対応事項: %s（答えは %s）" % (found, answer)]

    def run_all(self, rows):
        wrong, count = {}, 0
        for kinds, folders, others in rows:
            count += 1
            for line in self.check(kinds, folders, others):
                wrong.setdefault(line.partition(": ")[0].partition("「")[0], []).append((line, kinds, folders[: len(kinds)], len(others)))
        self.assertEqual(["%s ほか %d 通り: %s" % (name, len(found), found[0]) for name, found in sorted(wrong.items())], [])
        self.assertGreater(count, 200)

    def test_two_advisories(self):
        self.run_all(itertools.product(itertools.combinations_with_replacement(KINDS, 2), PLACES, (SMALL,)))

    def test_pushed_out_of_the_first_three(self):
        self.run_all(itertools.product(itertools.combinations_with_replacement(FEW, 2), PLACES, (LARGE,)))

    def test_three_advisories(self):
        self.run_all(itertools.product(itertools.combinations_with_replacement(FEW, 3), PLACES, (SMALL,)))


if __name__ == "__main__":
    unittest.main()
