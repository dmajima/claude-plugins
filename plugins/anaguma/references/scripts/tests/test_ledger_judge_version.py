"""版確認（B23。SC-20・AC-15）の L1。表は tables/ac15_judge_version.json。

git は偽物（Deps.git。git_ro が組み立てた argv を解いて、表の repos の状態から返す）。祖先関係 8 種（同一・祖先・子孫・
無関係・タグ・短縮 SHA の曖昧・浅い clone・squash 後の不一致）と、識別子の形・版の取り方の登録の有無・未コミットの修正。
修正前のコミット識別子を返す配備（祖先）を「確認済み」にしない。呼び出しは git_ro の表の ID だけで、書き込みの命令を作らない
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import shutil
import tempfile
import unittest

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

import git_marker  # noqa: E402
import judge_support  # noqa: E402
import ledger_support as support  # noqa: E402
from core.deps import Deps  # noqa: E402
from ledger import judge  # noqa: E402
from tree import git_ro  # noqa: E402

FakeRepo = judge_support.FakeRepo


class VersionTable(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-judge-version-"))
        self.target = os.path.join(self.tmp, "target")
        os.makedirs(self.target)
        # LD-97 の (2): 偽の git（FakeRepo）に答えさせるため、有効な形の .git の目印を置く
        git_marker.make(self.target)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, rel, text):
        path = os.path.join(self.target, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(text.encode("utf-8"))

    def identifier(self, repo, spec):
        if "commit" in spec:
            return repo.oid(spec["commit"])
        if "short" in spec:
            return repo.oid(spec["short"])[: spec["len"]]
        return spec["literal"]

    def run_row(self, table, row):
        spec = row["input"]
        # 行の終わりに対象の中を消すので、行ごとに目印を置き直す（LD-97 の (2)）
        git_marker.make(self.target)
        for rel, text in (spec.get("files") or {}).items():
            self.write(rel, text)
        index = dict((rel, judge.blob_oid(text.encode("utf-8"), 40)) for rel, text in (spec.get("index") or {}).items())
        repo = FakeRepo(table["repos"][spec["repo"]], index=index, failure=spec.get("git"))
        deps = Deps(git=repo, env={})
        identifiers = [self.identifier(repo, item) for item in spec["identifiers"]]
        version_source = {"kind": "header", "name": "X-App-Version", "pattern": "^(.+)$"} if spec.get("version_source", True) else None
        decision = judge.version_decision(self.target, identifiers, version_source, spec.get("dynamic", True), spec.get("fix_paths", []), deps)
        return decision, repo

    def test_ac15_rows(self):
        table = support.load_table("ac15_judge_version.json")
        kinds = set()
        for row in table["rows"]:
            with self.subTest(id=row["id"], kind=row["kind"]):
                decision, repo = self.run_row(table, row)
                kinds.add(row["kind"])
                self.assertEqual((decision["value"], decision["detail"]), (row["expect"]["value"], row["expect"]["detail"]))
                for argv in repo.calls:
                    sub = argv[len(git_ro.GLOBAL_FLAGS)]
                    self.assertIn(sub, ("rev-parse", "merge-base", "ls-files"))
                    for forbidden in git_ro.FORBIDDEN_ARGS:
                        self.assertNotIn(forbidden, argv)
                if decision["value"] == "verified":
                    self.assertIsNotNone(decision["resolved"])
                    self.assertIn(decision["head"], repo.ancestors(decision["resolved"]))
            for item in os.listdir(self.target):
                shutil.rmtree(os.path.join(self.target, item), ignore_errors=True)
        for kind in ("同一", "祖先（修正前のコミット）", "子孫", "無関係", "タグ（修正を含む）", "短縮 SHA の曖昧", "浅い clone", "squash 後の不一致"):
            self.assertIn(kind, kinds)

    def test_pre_fix_identifier_is_never_verified(self):
        """修正前のコミット（HEAD の祖先）を返す配備は、全桁・短縮・タグのどれでも確認済みにしない"""
        table = support.load_table("ac15_judge_version.json")
        repo = FakeRepo(table["repos"]["linear"])
        deps = Deps(git=repo, env={})
        source = {"kind": "path", "name": "/version.txt", "pattern": "^(.+)$"}
        for identifier in (repo.oid("P"), repo.oid("P")[:7], repo.oid("P")[:12], "v1.2.0"):
            with self.subTest(identifier=identifier):
                decision = judge.version_decision(self.target, [identifier], source, True, [], deps)
                self.assertEqual(decision["value"], "unverifiable")
                self.assertEqual(decision["detail"], "not_contained")


if __name__ == "__main__":
    unittest.main()
