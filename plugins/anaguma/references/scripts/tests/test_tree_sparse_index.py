# B06（tree snapshot）・B30（tree verify）の索引の読み取りと sparse の設定の試験（LD-109 の (1)。rev-sec-final6 の H-2）
# - git は索引を読むとき、core.sparseCheckout が真で sparse.expectFilesOutsideOfPatterns が偽（既定）なら、skip-worktree の印の項目の
#   名前を作業ツリーの根からのパスとして lstat する（sparse-index.c の clear_skip_worktree_from_present_files。名前は索引の値で、
#   根の外へ出る相対の名前も確かめない）。git_ro は固定のフラグ（GLOBAL_FLAGS）の -c core.sparseCheckout=false・
#   -c sparse.expectFilesOutsideOfPatterns=true・-c index.sparse=false でこれを止める（コマンド行の -c は対象の設定に勝つ）
# - 実物の対照: ls-files -t の印で git の lstat を見る（S は skip-worktree のまま、H は git が lstat して名前を見つけ、印を外した）。
#   固定のフラグの無い git は H、固定のフラグを付けた同じ呼び出し（git_ro._spawn）は S
# - 細工した索引: 索引 v3 のバイト列を試験の中で組み、skip-worktree の印の、根の外に実在する相対の名前（../outside.txt）を置く
#   （ネットワークの綴りは git に渡さない）。B06・B30 の index_entries の argv に 3 つの上書きがあり、同じフラグの ls-files -t で
#   印が残る
# - あわせて: cone と index.sparse=true の対象（索引そのものは sparse の形でない）で、固定のフラグの無い git は索引を読む段で
#   tree のオブジェクトを書く（convert_to_sparse の cache_tree_update。既にあれば mtime を更新する）。固定のフラグを付けた git は
#   .git に何も書かず、B06 と B30 は差分 0
# - 使い捨てのリポジトリは試験の一時フォルダに作る（tree_testlib.Sandbox）。git が無い環境では未実施（環境）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import hashlib
import os
import struct
import unittest

HERE = os.path.dirname(os.path.realpath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import tree_testlib as tl  # noqa: E402
from core import paths, safe_io, window  # noqa: E402
from tree import git_ro, tree_guard  # noqa: E402

# LD-109 の (1) の 3 つの上書き（-c と値の組）
OVERRIDES = (("-c", "core.sparseCheckout=false"), ("-c", "sparse.expectFilesOutsideOfPatterns=true"), ("-c", "index.sparse=false"))
EMPTY_BLOB = "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391"
# 索引の項目の flags の CE_EXTENDED と、拡張の flags の CE_SKIP_WORKTREE
CE_EXTENDED = 0x4000
CE_SKIP_WORKTREE = 0x4000
AGED_S = 3600


def without_overrides():
    """GLOBAL_FLAGS から LD-109 の (1) の 3 つを除いた並び（前の固定のフラグ。対照に使う）"""
    flags = list(git_ro.GLOBAL_FLAGS)
    out = []
    index = 0
    while index < len(flags):
        if index + 1 < len(flags) and (flags[index], flags[index + 1]) in OVERRIDES:
            index += 2
            continue
        out.append(flags[index])
        index += 1
    return out


def index_v3(entries):
    """索引 v3 のバイト列。entries は (名前, skip-worktree の印を付けるか) の並び。名前は git の verify_path を通さない（細工した
    索引。git update-index では作れない名前も置ける）。拡張は持たない"""
    records = []
    for name, skip in sorted(entries, key=lambda item: item[0].encode("utf-8")):
        raw = name.encode("utf-8")
        head = struct.pack(">10I", 0, 0, 0, 0, 0, 0, 0o100644, 0, 0, 0) + bytes.fromhex(EMPTY_BLOB)
        record = head + struct.pack(">HH", CE_EXTENDED | min(len(raw), 0xFFF), CE_SKIP_WORKTREE if skip else 0) + raw
        size = (len(record) + 8) & ~7
        records.append(record + bytes(size - len(record)))
    data = b"DIRC" + struct.pack(">II", 3, len(records)) + b"".join(records)
    return data + hashlib.sha1(data).digest()


def tags(out):
    """ls-files -t の出力を {名前: 印} にする"""
    found = {}
    for line in (out or "").splitlines():
        tag, _sep, name = line.partition(" ")
        found[name] = tag
    return found


class Recorder(object):
    """Deps.git の実行器。呼ばれた git の引数を記録して、試験用の実行器（本物の git）に渡す"""

    def __init__(self, inner):
        self.inner = inner
        self.calls = []

    def __call__(self, argv, cwd, stdin=None):
        self.calls.append(list(argv))
        if stdin is None:
            return self.inner(argv, cwd)
        return self.inner(argv, cwd, stdin=stdin)

    def index_calls(self):
        """ls-files の呼び出し（B06・B30 では index_entries）"""
        at = len(git_ro.GLOBAL_FLAGS)
        return [argv for argv in self.calls if argv[at:at + 1] == ["ls-files"]]


class Base(unittest.TestCase):
    def setUp(self):
        try:
            self.sb = tl.Sandbox()
        except RuntimeError:
            self.skipTest("環境: git が見つからない")
        self.recorder = Recorder(self.sb.runner())
        self.deps = self.sb.deps(git=self.recorder)

    def tearDown(self):
        self.sb.close()

    def plain_tags(self, repo, config=()):
        """固定のフラグの無い git（対照。Sandbox の環境）の ls-files -t"""
        proc = self.sb.git(list(config) + ["ls-files", "-t"], repo, plain=True)
        return tags(proc.stdout)

    def spawn(self, flags, args, repo):
        raw = git_ro._spawn(self.sb.git_exe, list(flags) + list(args), repo, self.sb.setup_env())
        self.assertEqual((raw.kind, raw.code), (None, 0), raw.err)
        return raw

    def fixed_tags(self, repo, flags=None):
        """固定のフラグ（省けば GLOBAL_FLAGS）を付けた git_ro._spawn の ls-files -t"""
        return tags(self.spawn(git_ro.GLOBAL_FLAGS if flags is None else flags, ["ls-files", "-t"], repo).out)

    def use_target(self, target):
        real = safe_io.to_slash(safe_io.realpath(target))
        safe_io.ensure_dir(paths.work_dir(self.deps, tl.RUN_ID), paths.roots(self.deps))
        state = window.new_state(tl.RUN_ID, "audit")
        state.update(target_realpath=real, target_key=paths.target_key(real), data_root=safe_io.to_slash(self.sb.base),
                     data_root_kind="home")
        window.save_state(self.deps, tl.RUN_ID, state)
        self.recorder.calls[:] = []

    def record(self, name):
        path = os.path.join(paths.work_dir(self.deps, tl.RUN_ID), name)
        return safe_io.read_json(path, max_bytes=64 * 1024 * 1024)

    def assert_overrides(self, argv):
        """argv の命令の前（固定のフラグ）に 3 つの上書きがある"""
        self.assertEqual(argv[:len(git_ro.GLOBAL_FLAGS)], list(git_ro.GLOBAL_FLAGS))
        head = argv[:len(git_ro.GLOBAL_FLAGS)]
        for flag, setting in OVERRIDES:
            index = head.index(setting)
            self.assertEqual(head[index - 1], flag)


class RealSkipWorktree(Base):
    """実物の対照: git update-index --skip-worktree の項目（a.txt）を作業ツリーに残す。対象の設定（config と config.worktree）の
    core.sparseCheckout=true に、固定のフラグのコマンド行の -c が勝つ"""

    def make(self, name):
        repo = self.sb.init_repo(self.sb.path(name), {"a.txt": "a\n", "b.txt": "b\n"})
        self.sb.git(["update-index", "--skip-worktree", "a.txt"], repo)
        return repo

    def test_control_without_sparse(self):
        repo = self.make("plain")
        # sparse の設定が無ければ、git は skip-worktree の名前を確かめない（印は S のまま）
        self.assertEqual(self.plain_tags(repo), {"a.txt": "S", "b.txt": "H"})
        # コマンド行で core.sparseCheckout=true にすると、git は a.txt を lstat して見つけ、印を外す（H）
        self.assertEqual(self.plain_tags(repo, ["-c", "core.sparseCheckout=true"])["a.txt"], "H")

    def test_target_settings_are_overridden(self):
        for row_id in ("config", "config-worktree"):
            with self.subTest(id=row_id):
                repo = self.make("real-" + row_id)
                if row_id == "config":
                    self.sb.git(["config", "core.sparseCheckout", "true"], repo)
                else:
                    self.sb.git(["config", "extensions.worktreeConfig", "true"], repo)
                    self.sb.git(["config", "--worktree", "core.sparseCheckout", "true"], repo)
                # 対照: 固定のフラグの無い git と前の固定のフラグ（3 つの上書きなし）の git は、a.txt を lstat して印を外す
                self.assertEqual(self.plain_tags(repo)["a.txt"], "H")
                self.assertEqual(self.fixed_tags(repo, without_overrides())["a.txt"], "H")
                # 固定のフラグを付けた同じ呼び出しは印を残す（lstat しない）
                self.assertEqual(self.fixed_tags(repo), {"a.txt": "S", "b.txt": "H"})
                # 2 つの鍵はどちらか 1 つでも止める（どちらも PROTECTED_CONFIG で守る）。index.sparse=false だけでは止まらない
                # （3 つ目は tree のオブジェクトの書き込みの備え）
                for flag, setting in OVERRIDES[:2]:
                    self.assertEqual(self.fixed_tags(repo, without_overrides() + [flag, setting])["a.txt"], "S", setting)
                self.assertEqual(self.fixed_tags(repo, without_overrides() + list(OVERRIDES[2]))["a.txt"], "H")


class CraftedIndex(Base):
    """細工した索引: skip-worktree の印の、根の外に実在する相対の名前（../outside.txt）・作業ツリーにある名前・無い名前"""

    NAMES = (("../outside.txt", True), ("a.txt", True), ("missing/x.txt", True))

    def make(self):
        target = self.sb.init_repo(self.sb.path("crafted"), {"a.txt": "a\n"})
        tl.write(self.sb.path("outside.txt"), "outside\n")
        tl.write(os.path.join(target, ".git", "index"), index_v3(self.NAMES))
        self.sb.git(["config", "core.sparseCheckout", "true"], target)
        return target

    def test_control_and_fixed_flags(self):
        target = self.make()
        # 対照: 固定のフラグの無い git は、根の外の ../outside.txt も確かめずに lstat する（見つけて印を外す。無い名前は S のまま）
        self.assertEqual(self.plain_tags(target), {"../outside.txt": "H", "a.txt": "H", "missing/x.txt": "S"})
        self.assertEqual(self.fixed_tags(target, without_overrides())["../outside.txt"], "H")
        # 固定のフラグの git は、どの名前も lstat しない
        self.assertEqual(self.fixed_tags(target), {"../outside.txt": "S", "a.txt": "S", "missing/x.txt": "S"})
        # ls-files -z -s の出力は名前をそのまま出す（記録の形は変わらない。根の外の名前は tree_guard が読まない）
        raw = self.spawn(git_ro.GLOBAL_FLAGS, ["ls-files", "-z", "-s"], target)
        self.assertEqual(sorted(entry[3] for entry in git_ro.parse_index_entries(raw.out)), ["../outside.txt", "a.txt", "missing/x.txt"])

    def test_b06_and_b30(self):
        target = self.make()
        self.use_target(target)
        env = tree_guard.snapshot_envelope(tl.RUN_ID, deps=self.deps)
        self.assertEqual((env["exit"], env["data"]["status"]), (0, "ok"), env["display"])
        calls = self.recorder.index_calls()
        self.assertEqual(len(calls), 1, self.recorder.calls)
        self.assertEqual(calls[0][len(git_ro.GLOBAL_FLAGS):], ["ls-files", "-z", "-s"])
        self.assert_overrides(calls[0])
        # 同じフラグの ls-files -t で印が残る（git は名前を lstat していない）
        self.assertEqual(set(self.fixed_tags(target).values()), {"S"})
        # 根の外の名前は記録の段でも読まない
        self.assertEqual(self.record(tree_guard.BEFORE_NAME)["entries"]["../outside.txt"], ["u"])
        self.recorder.calls[:] = []
        env = tree_guard.verify_envelope(tl.RUN_ID, deps=self.deps)
        self.assertEqual((env["exit"], env["data"]["result"]), (0, "unchanged"), env["display"])
        calls = self.recorder.index_calls()
        self.assertEqual(len(calls), 1, self.recorder.calls)
        self.assert_overrides(calls[0])
        self.assertEqual(set(self.fixed_tags(target).values()), {"S"})


class TreeObjects(Base):
    """あわせて: cone と index.sparse=true の対象（索引そのものは sparse の形〔sdir の拡張〕でない・cache-tree が無効）で、固定の
    フラグの無い git は索引を読む段で tree のオブジェクトを書く（ensure_correct_sparsity → convert_to_sparse → cache_tree_update。
    既にあるオブジェクトは mtime を更新する）。固定のフラグの git は .git に何も書かない"""

    FILES = {"top.txt": "t\n", "d1/x.txt": "x\n", "d2/y.txt": "y\n", "d2/sub/z.txt": "z\n"}

    def make(self, name):
        repo = self.sb.init_repo(self.sb.path(name), self.FILES)
        proc = self.sb.git(["sparse-checkout", "set", "--cone", "d1"], repo, check=False)
        if proc.returncode != 0:
            self.skipTest("環境: sparse-checkout の cone を使えない（" + proc.stderr.strip()[:80] + "）")
        # 索引を sparse でない形で書き直し（index.sparse=false のときの update-index）、cache-tree を無効にしてから index.sparse を真にする
        self.sb.git(["config", "index.sparse", "false"], repo)
        self.sb.git(["update-index", "--no-skip-worktree", "top.txt"], repo)
        self.sb.git(["update-index", "--skip-worktree", "top.txt"], repo)
        self.sb.git(["config", "index.sparse", "true"], repo)
        with open(os.path.join(repo, ".git", "index"), "rb") as handle:
            self.assertNotIn(b"sdir", handle.read())
        return repo

    def git_files(self, repo):
        """.git の下のファイルの {相対パス: (大きさ, mtime)}"""
        found = {}
        top = os.path.join(repo, ".git")
        for dirpath, _dirnames, filenames in os.walk(top):
            for name in filenames:
                path = os.path.join(dirpath, name)
                st = os.lstat(path)
                found[os.path.relpath(path, top).replace(os.sep, "/")] = (st.st_size, st.st_mtime_ns)
        return found

    def age_objects(self, repo):
        """.git/objects の下のファイルの mtime を 1 時間前にする（git が更新したら分かるように）"""
        for dirpath, _dirnames, filenames in os.walk(os.path.join(repo, ".git", "objects")):
            for name in filenames:
                path = os.path.join(dirpath, name)
                st = os.lstat(path)
                os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns - AGED_S * 1000000000))

    def test_fixed_flags_write_nothing(self):
        repo = self.make("cone")
        for row_id, flags, writes in (("without-overrides", without_overrides(), True), ("fixed", git_ro.GLOBAL_FLAGS, False)):
            with self.subTest(id=row_id):
                self.age_objects(repo)
                before = self.git_files(repo)
                self.spawn(flags, ["ls-files", "-z", "-s"], repo)
                after = self.git_files(repo)
                changed = sorted(rel for rel in set(before) | set(after) if before.get(rel) != after.get(rel))
                if writes:
                    # 対照: 前の固定のフラグの git は、読み取りの命令なのに .git/objects に書く
                    self.assertTrue(changed, "対照の前提: 固定のフラグの無い git が tree のオブジェクトを書く")
                    self.assertTrue(all(rel.startswith("objects/") for rel in changed), changed)
                else:
                    self.assertEqual(changed, [])

    def test_b06_and_b30_unchanged(self):
        # B06 と B30 の ls-files -z -s が tree のオブジェクトの mtime を更新すると、B30 は自分の読み取りで「差分あり」になる
        repo = self.make("cone-b")
        self.use_target(repo)
        env = tree_guard.snapshot_envelope(tl.RUN_ID, deps=self.deps)
        self.assertEqual((env["exit"], env["data"]["status"]), (0, "ok"), env["display"])
        before = self.git_files(repo)
        env = tree_guard.verify_envelope(tl.RUN_ID, deps=self.deps)
        self.assertEqual((env["exit"], env["data"]["result"]), (0, "unchanged"), env["display"])
        self.assertEqual(self.git_files(repo), before)
        for argv in self.recorder.index_calls():
            self.assert_overrides(argv)


if __name__ == "__main__":
    unittest.main()
