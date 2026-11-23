"""版確認（B23 の judge.version_decision）の L2（AC-15・SC-20）。表は tables/ac15_l2_version_check.json。

本物の git で一時のリポジトリを作り（P〔修正前〕→ H〔修正。対象の HEAD〕→ C、P の子で H と同じ木の S〔squash〕、親の無い X、
タグ、浅い clone、同じ先頭 7 桁を持つ 2 つのコミット）、git_ro の読み取りの呼び出し表だけを通して、祖先関係 8 種と未コミットの
修正の判定を期待表と突き合わせる。修正前のコミット（H の祖先）を返す配備は、全桁・短縮・タグのどれでも確認済みにしない。
git の書き込みの命令（init・commit・commit-tree・hash-object・clone）は準備にだけ使い、判定の側は読み取りの命令だけを呼ぶ
（呼び出しを記録して確かめる）。判定の前後で対象の .git は変わらない
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import hashlib
import os
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import tree_testlib  # noqa: E402
from core import safe_io  # noqa: E402
from ledger import judge  # noqa: E402
from tree import git_ro  # noqa: E402

TABLE = "ac15_l2_version_check.json"
APP_P = "def find(conn, uid):\n    return conn.execute(\"SELECT * FROM t WHERE id = \" + uid)\n"
APP_H = "def find(conn, uid):\n    return conn.execute(\"SELECT * FROM t WHERE id = ?\", (uid,))\n"
FIX_PATHS = ["app.py"]
VERSION_SOURCE = {"kind": "header", "name": "X-App-Version", "pattern": "^([0-9a-f]{7,64}|v[0-9.]+)$"}
REQUIRED_KINDS = ("同一", "祖先（修正前のコミット）", "子孫", "無関係", "タグ（修正を含む）", "短縮 SHA の曖昧", "浅い clone", "squash 後の不一致")
READ_COMMANDS = ("rev-parse", "merge-base", "ls-files")
# 同じ先頭を持つ 2 つのコミットを作るための生のコミットの形（合成の名前と固定の時刻）
COMMIT_TEMPLATE = (
    "tree %s\nparent %s\n"
    "author bb-fixture <bb-fixture@example.invalid> 1767225600 +0000\n"
    "committer bb-fixture <bb-fixture@example.invalid> 1767225600 +0000\n\n"
    "ambiguous %d\n"
)
AMBIGUOUS_TRIES = 2000000


class Repos(object):
    """試験のリポジトリ一式（Sandbox の一時のフォルダの中。git の HOME も一時のフォルダ）"""

    def __init__(self):
        self.sb = tree_testlib.Sandbox()
        try:
            self._build()
        except BaseException:
            self.sb.close()
            raise

    def close(self):
        self.sb.close()

    def _out(self, args, cwd=None):
        return self.sb.git(list(args), cwd or self.linear).stdout.strip()

    def _build(self):
        sb = self.sb
        self.linear = sb.init_repo(sb.path("linear"), {"app.py": APP_P}, "P")
        oids = {"P": self._out(["rev-parse", "HEAD"])}
        tree_testlib.write(os.path.join(self.linear, "app.py"), APP_H)
        sb.git(["add", "-A"], self.linear)
        sb.git(["commit", "-q", "-m", "H"], self.linear)
        oids["H"] = self._out(["rev-parse", "HEAD"])
        tree_h = self._out(["rev-parse", "HEAD^{tree}"])
        oids["C"] = self._out(["commit-tree", tree_h, "-p", oids["H"], "-m", "C"])
        oids["S"] = self._out(["commit-tree", tree_h, "-p", oids["P"], "-m", "S squash"])
        oids["X"] = self._out(["commit-tree", tree_h, "-m", "X unrelated"])
        for name, oid in (("next", "C"), ("squash", "S"), ("other", "X")):
            sb.git(["branch", name, oids[oid]], self.linear)
        sb.git(["tag", "v1.2.0", oids["P"]], self.linear)
        sb.git(["tag", "v1.3.0", oids["C"]], self.linear)
        self.oids = oids
        self.object_format = self._out(["rev-parse", "--show-object-format"])
        self.ambiguous = self._ambiguous_pair(tree_h, oids["H"])
        self.shallow = sb.path("shallow")
        url = "file:///" + safe_io.to_slash(self.linear).lstrip("/")
        sb.git(["clone", "-q", "--depth", "1", "--no-single-branch", url, self.shallow], sb.root)
        self.paths = {"linear": self.linear, "shallow": self.shallow}

    def _ambiguous_pair(self, tree, parent, width=7):
        """同じ先頭 width 桁を持つ 2 つのコミットを書き込み、その先頭を返す（生のコミットのハッシュを数えて誕生日の衝突を探す）"""
        algorithm = "sha256" if self.object_format == "sha256" else "sha1"
        seen = {}
        for number in range(AMBIGUOUS_TRIES):
            body = (COMMIT_TEMPLATE % (tree, parent, number)).encode("ascii")
            oid = hashlib.new(algorithm, b"commit %d\0" % len(body) + body).hexdigest()
            prefix = oid[:width]
            if prefix not in seen:
                seen[prefix] = (oid, body)
                continue
            for want, data in (seen[prefix], (oid, body)):
                raw = self.sb.path("ambiguous-commit.txt")
                tree_testlib.write(raw, data)
                made = self._out(["hash-object", "-t", "commit", "-w", raw])
                if made != want:
                    raise AssertionError("準備のコミットの識別子が計算と違います: %s / %s" % (made, want))
            return prefix
        raise AssertionError("同じ先頭のコミットを作れませんでした")

    def identifier(self, spec):
        if "commit" in spec:
            return self.oids[spec["commit"]]
        if "short" in spec:
            return self.oids[spec["short"]][: spec["len"]]
        if "tag" in spec:
            return spec["tag"]
        if "ambiguous" in spec:
            return self.ambiguous[: spec["ambiguous"]]
        return spec["literal"]


def worktree_bytes(kind):
    if kind == "changed":
        return (APP_H + "# local edit\n").encode("utf-8")
    if kind == "crlf":
        return APP_H.replace("\n", "\r\n").encode("utf-8")
    raise AssertionError("作業ツリーの指定が違う: %r" % (kind,))


class GitAncestry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repos = Repos()

    @classmethod
    def tearDownClass(cls):
        cls.repos.close()

    def decide(self, repo_path, identifiers):
        calls = []
        runner = self.repos.sb.runner()

        def recording(argv, cwd):
            calls.append(list(argv))
            return runner(argv, cwd)

        deps = self.repos.sb.deps(git=recording)
        decision = judge.version_decision(repo_path, identifiers, VERSION_SOURCE, True, FIX_PATHS, deps)
        return decision, calls

    def assert_read_only(self, calls):
        self.assertTrue(calls)
        for argv in calls:
            self.assertEqual(tuple(argv[: len(git_ro.GLOBAL_FLAGS)]), git_ro.GLOBAL_FLAGS)
            self.assertIn(argv[len(git_ro.GLOBAL_FLAGS)], READ_COMMANDS)
            for forbidden in git_ro.FORBIDDEN_ARGS:
                self.assertNotIn(forbidden, argv)

    def test_ac15_ancestry_rows(self):
        repos = self.repos
        git_dirs = dict((name, tree_testlib.raw_digest(os.path.join(path, ".git"))) for name, path in repos.paths.items())
        kinds = set()
        for row in tree_testlib.load_table(TABLE):
            spec = row["input"]
            with self.subTest(id=row["id"], kind=row["kind"]):
                kinds.add(row["kind"])
                path = repos.paths[spec["repo"]]
                app = os.path.join(path, "app.py")
                if spec.get("worktree"):
                    tree_testlib.write(app, worktree_bytes(spec["worktree"]))
                try:
                    decision, calls = self.decide(path, [repos.identifier(spec["identifier"])])
                finally:
                    tree_testlib.write(app, APP_H)
                self.assertEqual((decision["value"], decision["detail"]), (row["expect"]["value"], row["expect"]["detail"]))
                self.assert_read_only(calls)
                if decision["value"] == "verified":
                    # 確認済みは、修正（対象の HEAD）を含む版だけ（解いたコミットが HEAD そのものか、HEAD の子孫）
                    self.assertEqual(decision["head"], repos.oids["H"])
                    self.assertIn(decision["resolved"], (repos.oids["H"], repos.oids["C"]))
        for kind in REQUIRED_KINDS:
            self.assertIn(kind, kinds)
        # 修正前のコミット（HEAD の祖先）を返す配備は、全桁・短縮・タグのどれでも確認済みにしない
        before = repos.oids["P"]
        for identifier in (before, before[:7], before[:12], "v1.2.0"):
            with self.subTest(pre_fix=identifier):
                decision, calls = self.decide(repos.linear, [identifier])
                self.assertEqual((decision["value"], decision["detail"]), ("unverifiable", "not_contained"))
                self.assert_read_only(calls)
        # 判定は読み取りだけで、対象の .git（索引を含む）を変えない
        for name, path in repos.paths.items():
            self.assertEqual(tree_testlib.raw_digest(os.path.join(path, ".git")), git_dirs[name], name)


if __name__ == "__main__":
    unittest.main()
