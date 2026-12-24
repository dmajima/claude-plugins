"""静的の再検査（B24 の要素の判定。spec 5.2・付録 D の 4 の 17・19・20 行・AC-22）の L1。表は tables/ac22_judge_static.json。

修正前の内容から台帳と同じ形の検出条件（指紋・正規化した抜粋の SHA-256・字句の数・囲むシンボル・seed の規則）を作り、
修正後の内容に当て直して要素ごとの 残存 R・消滅 V・不明 U を確かめる。対象には書き込まない（試験が一時の対象を作る）。
版を変えた依存は、既知の侵害版の一覧と、同じ実行の依存の照会（B19）の結果（表の intel）で判定する（どちらでも分からなければ不明）
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest
from unittest import mock

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

import judge_support  # noqa: E402
import ledger_support as support  # noqa: E402
from core import knowledge  # noqa: E402
from ledger import judge, ledger  # noqa: E402

content_of = judge_support.content_of
build_finding = judge_support.build_finding


class StaticRecheck(unittest.TestCase):
    def setUp(self):
        self.env = support.Env()

    def tearDown(self):
        self.env.close()

    def apply(self, table, row):
        before = dict((rel, content_of(table, spec)) for rel, spec in row["before"].items())
        for rel, data in before.items():
            self.env.write_target(rel, data)
        finding = build_finding(self.env, 1, row["finding"], before)
        for rel, spec in row["after"].items():
            path = os.path.join(self.env.target, *rel.split("/"))
            if spec is None:
                os.remove(path)
            else:
                self.env.write_target(rel, content_of(table, spec))
        if "intel" in row:
            doc = {"schema": ledger.INTEL_RESULTS_SCHEMA, "run_id": self.env.run_id, "packages": []}
            doc.update(row["intel"])
            self.env.write_intel(doc)
        return finding

    def test_rows(self):
        table = support.load_table("ac22_judge_static.json")
        for row in table["rows"]:
            with self.subTest(id=row["id"], what=row["what"]):
                env = self.env
                self.env = support.Env()
                try:
                    finding = self.apply(table, row)
                    snapshot = self.target_bytes()
                    session = judge._Session(self.env.deps, self.env.ctx())
                    elements = judge.recheck_finding(session, finding)
                    self.assertEqual(len(elements), len(row["expect"]), elements)
                    for element, expect in zip(elements, row["expect"]):
                        self.assertEqual(element["static"], expect["static"], element)
                        self.assertIn(element["static"], judge.VERDICT_VALUES)
                        if "basis" in expect:
                            self.assertEqual(element["basis"], expect["basis"], element)
                        if "codes" in expect:
                            self.assertEqual(element["codes"], expect["codes"])
                        if "path" in expect:
                            self.assertEqual(element["path"], expect["path"])
                        if "listed" in expect:
                            self.assertEqual(element["listed"], expect["listed"], "今の版が当たる、侵害版の一覧の項目")
                        if "lines" in expect:
                            self.assertEqual(element["lines"], expect["lines"])
                        if row["finding"]["kind"] == "advisory" and expect["basis"] not in ("package_removed", "lockfile_missing", "lockfile_unreadable"):
                            self.assertTrue(isinstance(element["version"], str) and element["version"], "今の版を残す（報告書が使う）")
                        if element["static"] == judge.U:
                            self.assertTrue(element["codes"], "不明には理由コードを付ける")
                    # 再検査は対象を読むだけ（書き込まない）
                    self.assertEqual(self.target_bytes(), snapshot)
                finally:
                    self.env.close()
                    self.env = env

    def target_bytes(self):
        found = {}
        for folder, _dirs, names in os.walk(self.env.target):
            for name in names:
                path = os.path.join(folder, name)
                with open(path, "rb") as handle:
                    found[os.path.relpath(path, self.env.target)] = handle.read()
        return found

    def test_unreadable_list_is_unknown(self):
        """既知の侵害版の一覧を読めなければ、一覧との一致の指摘は、版が変わっていても不明（照会に無いだけで消滅にしない）。勧告の指摘は、照会の
        結果で決められる"""
        rows = dict((item["id"], item) for item in support.load_table("ac22_judge_static.json")["rows"])
        for name, expected in (
            ("st-52", (judge.U, "version_changed", ["REMATCH_FAILED"])), ("st-37", (judge.V, "advisory_not_applicable", [])),
            ("st-55", (judge.U, "requery_not_approved", ["NOT_APPROVED"])),
        ):
            with self.subTest(id=name):
                finding = self.apply(support.load_table("ac22_judge_static.json"), rows[name])
                with mock.patch.object(knowledge, "load", side_effect=knowledge.KnowledgeError("読めない")):
                    element = judge.recheck_finding(judge._Session(self.env.deps, self.env.ctx()), finding)[0]
                self.assertEqual((element["static"], element["basis"], element["codes"]), expected)

    def test_search_limit_is_unknown(self):
        """削除を確かめる走査が上限で止まったら、参照 0 件と書かずに不明（REMATCH_FAILED）"""
        table = support.load_table("ac22_judge_static.json")
        row = dict((item["id"], item) for item in table["rows"])["st-10"]
        finding = self.apply(table, row)
        for number in range(5):
            self.env.write_target("src/other%d.py" % number, "x = %d\n" % number)
        session = judge._Session(self.env.deps, self.env.ctx(), limits={"files": 2})
        elements = judge.recheck_finding(session, finding)
        self.assertEqual((elements[0]["static"], elements[0]["basis"], elements[0]["codes"]), (judge.U, "search_incomplete", ["REMATCH_FAILED"]))
        self.assertEqual(session.search_incomplete, 1)

    def test_links_and_skipped_folders_are_not_searched(self):
        """走査は生成物と依存のフォルダ（node_modules など）に降りず、そこに残る参照で不明にしない"""
        table = support.load_table("ac22_judge_static.json")
        row = dict((item["id"], item) for item in table["rows"])["st-10"]
        finding = self.apply(table, row)
        self.env.write_target("node_modules/pkg/index.py", "Repo().find(1)\n")
        self.env.write_target(".git/hooks/x.py", "find()\n")
        session = judge._Session(self.env.deps, self.env.ctx())
        elements = judge.recheck_finding(session, finding)
        self.assertEqual((elements[0]["static"], elements[0]["basis"]), (judge.V, "deleted_no_reference"))
        self.assertFalse([rel for rel in session.files() if rel.startswith(("node_modules/", ".git/"))])


class WithinLimit(unittest.TestCase):
    def pick(self, given):
        """given は (版, 判定, 一覧の項目) の並び。残した要素の (版, 判定) の並び"""
        kept = judge._within_limit([{"version": version, "static": verdict, "listed": listed, "n": n} for n, (version, verdict, listed) in enumerate(given)])
        self.assertEqual([one["n"] for one in kept], sorted(one["n"] for one in kept))  # 並びは元のまま
        return [(one["version"], one["static"]) for one in kept]

    def test_every_version_stays(self):
        """上限を超えても、どの版も 1 つは残る（判定は版の組み合わせで決まるので、変わらない）。上限の内なら、そのまま"""
        limit = judge.ELEMENTS_MAX
        few = [("1.0.0", judge.V, [])] * limit
        self.assertEqual(self.pick(few), [("1.0.0", judge.V)] * limit)
        for last in (("2.0.0", judge.R, []), ("2.0.0", judge.U, ["CMP-07"]), ("2.0.0", judge.U, []), (None, judge.U, [])):
            with self.subTest(last=last):
                self.assertEqual(self.pick(few + [last]), [("1.0.0", judge.V)] * (limit - 1) + [last[:2]])

    def test_too_many_versions(self):
        """版だけで上限を超えれば、残存・侵害された版・不明・消滅の順に残す"""
        limit = judge.ELEMENTS_MAX
        gone = [("0.0.%d" % n, judge.V, []) for n in range(limit)]
        unsure = [("1.0.%d" % n, judge.U, []) for n in range(limit)]
        tail = [("2.0.0", judge.U, ["CMP-07"]), ("3.0.0", judge.R, [])]
        self.assertEqual(self.pick(gone + unsure + tail), [one[:2] for one in unsure[: limit - 2] + tail])
        self.assertEqual(self.pick(gone + tail), [one[:2] for one in gone[: limit - 2] + tail])


if __name__ == "__main__":
    unittest.main()
