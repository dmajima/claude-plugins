# B06（tree snapshot）・B30（tree verify）の、git を呼ぶ前の索引の形の確かめの試験（LD-109 の (12)）
# - git の ls-files -s は索引を読む段で、sparse の形（sdir の拡張）の索引を展開して tree のオブジェクトを .git/objects に書き
#   （既にあれば mtime を更新する）、分割の形（link の拡張）の索引では sharedindex.<16 進> の mtime を更新する。どちらも設定の鍵では
#   止まらないので、git_ro は git を呼ぶ前に索引の頭と拡張の並びだけを厳しく読み（index_extensions）、sdir か link があれば git を
#   呼ばない（細目 sparse_index・split_index）。形が合わなければ git を呼ばない（細目 index_unreadable）
# - 偽物の行: 試験の中で組んだ索引のバイト列（v2・v3・v4。拡張・切り詰め・数の食い違い・余りのバイト・ハッシュの長さ）
# - 実物の行: git が作った v2・v3・v4 のふつうの索引（拡張の EOIE・UNTR を含む）は通り、分割の索引と sparse の索引は、対照（前の形の
#   ls-files は sharedindex・tree の mtime を変える）と、B06・B30 が ls-files を呼ばずに止まり .git に何も書かないこと。sha256 の
#   対象を git で作れる環境では、その形も通る
# - 利用者の保存先のリポジトリの除外の確認（exclusion_detail）には、ふつうの .git ではかけず、git のフォルダが作業ツリーの根の外に
#   ある形にはかける（対象の中を指し得るため）
# - 使い捨てのリポジトリは試験の一時フォルダに作る（tree_testlib.Sandbox）。ネットワークの綴りは使わない
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import hashlib
import os
import struct
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import tree_testlib as tl  # noqa: E402
from core import paths, safe_io, window  # noqa: E402
from tree import git_ro, tree_guard  # noqa: E402

SHA1 = 20
SHA256 = 32
CE_EXTENDED = 0x4000
AGED_S = 3600


def entry_v2(name, hash_size=SHA1, extended=False):
    """v2・v3 の項目（名前の長さを flags に入れ、8 バイトの境まで NUL で詰める）"""
    raw = name.encode("utf-8")
    head = struct.pack(">10I", 0, 0, 0, 0, 0, 0, 0o100644, 0, 0, 0) + bytes(hash_size)
    flags = (CE_EXTENDED if extended else 0) | min(len(raw), 0xFFF)
    body = head + struct.pack(">H", flags) + (struct.pack(">H", 0) if extended else b"") + raw
    size = (len(body) + 8) & ~7
    return body + bytes(size - len(body))


def entry_v4(name, strip, suffix, hash_size=SHA1):
    """v4 の項目（削る長さの varint〔127 まで〕と残りの名前。詰め物は無い）"""
    head = struct.pack(">10I", 0, 0, 0, 0, 0, 0, 0o100644, 0, 0, 0) + bytes(hash_size)
    return head + struct.pack(">H", min(len(name.encode("utf-8")), 0xFFF)) + bytes([strip]) + suffix.encode("utf-8") + b"\0"


def index_bytes(version, entries, extensions=(), hash_size=SHA1, count=None):
    data = b"DIRC" + struct.pack(">II", version, len(entries) if count is None else count) + b"".join(entries)
    for signature, payload in extensions:
        data += signature + struct.pack(">I", len(payload)) + payload
    digest = hashlib.sha256(data).digest() if hash_size == SHA256 else hashlib.sha1(data).digest()
    return data + digest


class Parser(unittest.TestCase):
    """index_extensions: 頭と拡張の並びだけを読み、形が合わなければ None"""

    def test_well_formed(self):
        names = ["a.txt", "dir/b.txt", "x" * 0x1000]
        rows = (
            ("v2-empty", index_bytes(2, []), []),
            ("v2", index_bytes(2, [entry_v2(name) for name in names]), []),
            ("v3-extended", index_bytes(3, [entry_v2("a.txt", extended=True), entry_v2("b.txt")]), []),
            ("v2-tree", index_bytes(2, [entry_v2("a.txt")], [(b"TREE", b"\x00" * 7)]), [b"TREE"]),
            ("v2-sdir", index_bytes(2, [entry_v2("a.txt")], [(b"sdir", b"")]), [b"sdir"]),
            ("v2-link", index_bytes(2, [entry_v2("a.txt")], [(b"link", b"\x00" * 20), (b"TREE", b"")]), [b"link", b"TREE"]),
            ("v4", index_bytes(4, [entry_v4("a/b", 0, "a/b"), entry_v4("a/c", 1, "c"), entry_v4("zz", 3, "zz")]), []),
            ("sha256", index_bytes(2, [entry_v2("a.txt", SHA256)], [(b"EOIE", b"\x00" * 36)], SHA256), [b"EOIE"]),
        )
        for row_id, data, expected in rows:
            with self.subTest(id=row_id):
                self.assertEqual(git_ro.index_extensions(data, SHA256 if row_id == "sha256" else SHA1), expected)

    def test_malformed(self):
        good = index_bytes(2, [entry_v2("a.txt"), entry_v2("b.txt")], [(b"TREE", b"\x00" * 7)])
        body = good[:-SHA1]
        rows = (
            ("empty", b""),
            ("signature", b"DIRX" + good[4:]),
            ("version-1", good[:4] + struct.pack(">I", 1) + good[8:]),
            ("version-5", good[:4] + struct.pack(">I", 5) + good[8:]),
            ("count-more", index_bytes(2, [entry_v2("a.txt"), entry_v2("b.txt")], count=3)),
            ("count-less", index_bytes(2, [entry_v2("a.txt"), entry_v2("b.txt")], count=1)),
            ("truncated-entry", index_bytes(2, [entry_v2("a.txt"), entry_v2("b.txt")[:-9]])),
            ("truncated-file", good[:40]),
            ("leftover-before-hash", body + b"\x00\x00\x00" + good[-SHA1:]),
            ("extension-overrun", body[:-7 - 8] + b"TREE" + struct.pack(">I", 99) + body[-7:] + good[-SHA1:]),
            ("v2-extended-flags", index_bytes(2, [entry_v2("a.txt", extended=True)])),
            ("padding-not-nul", index_bytes(2, [entry_v2("a.txt")[:-1] + b"x"])),
            ("name-length-mismatch", index_bytes(2, [entry_v2("a.txt").replace(b"a.txt", b"a\0txt")])),
            ("v4-strip-too-long", index_bytes(4, [entry_v4("ab", 0, "ab"), entry_v4("c", 5, "c")])),
            ("v4-suffix-mismatch", index_bytes(4, [entry_v4("ab", 0, "abc")])),
            ("wrong-hash-size", index_bytes(2, [entry_v2("a.txt", SHA256)], hash_size=SHA256)),
        )
        for row_id, data in rows:
            with self.subTest(id=row_id):
                self.assertIsNone(git_ro.index_extensions(data, SHA1))


class Recorder(object):
    """Deps.git の実行器。呼ばれた表の git の引数を記録して、試験用の実行器（本物の git）に渡す"""

    def __init__(self, inner):
        self.inner = inner
        self.calls = []

    def __call__(self, argv, cwd, stdin=None):
        self.calls.append(list(argv))
        if stdin is None:
            return self.inner(argv, cwd)
        return self.inner(argv, cwd, stdin=stdin)


class Base(unittest.TestCase):
    FILES = {"top.txt": "t\n", "d1/x.txt": "x\n", "d2/y.txt": "y\n", "d2/sub/z.txt": "z\n"}

    def setUp(self):
        try:
            self.sb = tl.Sandbox()
        except RuntimeError:
            self.skipTest("環境: git が見つからない")
        self.recorder = Recorder(self.sb.runner())
        self.deps = self.sb.deps(git=self.recorder)

    def tearDown(self):
        self.sb.close()

    def repo(self, name):
        return self.sb.init_repo(self.sb.path(name), self.FILES)

    def index_path(self, repo):
        return os.path.join(repo, ".git", "index")

    def read_index(self, repo):
        with open(self.index_path(repo), "rb") as handle:
            return handle.read()

    def use_target(self, target):
        real = safe_io.to_slash(safe_io.realpath(target))
        safe_io.ensure_dir(paths.work_dir(self.deps, tl.RUN_ID), paths.roots(self.deps))
        state = window.new_state(tl.RUN_ID, "audit")
        state.update(target_realpath=real, target_key=paths.target_key(real), data_root=safe_io.to_slash(self.sb.base),
                     data_root_kind="home")
        window.save_state(self.deps, tl.RUN_ID, state)
        self.recorder.calls[:] = []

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

    def age(self, repo):
        """.git の下のファイル（索引を除く）の mtime を 1 時間前にする（git が更新したら分かるように）"""
        for rel in self.git_files(repo):
            if rel == "index":
                continue
            path = os.path.join(repo, ".git", *rel.split("/"))
            st = os.lstat(path)
            os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns - AGED_S * 1000000000))

    def changed(self, before, after):
        return sorted(rel for rel in set(before) | set(after) if before.get(rel) != after.get(rel))

    def plain_ls_files(self, repo):
        """git_ro の確かめを通さずに、固定のフラグの ls-files -z -s を直接動かす（対照）"""
        raw = git_ro._spawn(self.sb.git_exe, list(git_ro.GLOBAL_FLAGS) + ["ls-files", "-z", "-s"], repo, self.sb.setup_env())
        self.assertEqual((raw.kind, raw.code), (None, 0), raw.err)

    def assert_refused(self, env, detail):
        """B06 か B30 が、表の git（ls-files を含む）を 1 つも呼ばずに細目 detail で止まった"""
        self.assertEqual(self.recorder.calls, [])
        reasons = env["data"]["reasons"]
        self.assertEqual((env["exit"], reasons), (12, ["git_metadata_link"]), env["display"])
        self.assertIn(tree_guard.GIT_DETAIL_LABELS[detail], env["display"][0])


class RealIndexes(Base):
    """git が作ったふつうの索引（v2・v3・v4。拡張の EOIE・UNTR）は通り、B06 は ls-files を呼ぶ"""

    def test_versions(self):
        for version in ("2", "3", "4"):
            with self.subTest(version=version):
                repo = self.repo("v" + version)
                if version == "3":
                    # git は拡張の flags を持つ項目が無いと v3 を v2 に下げるので、skip-worktree の印を 1 つ付ける
                    self.sb.git(["update-index", "--skip-worktree", "d2/y.txt"], repo)
                self.sb.git(["update-index", "--index-version", version], repo)
                data = self.read_index(repo)
                self.assertEqual(struct.unpack(">I", data[4:8])[0], int(version))
                names = git_ro.index_extensions(data, SHA1)
                self.assertIsNotNone(names)
                self.assertFalse(set(names) & {git_ro.INDEX_EXT_SPARSE, git_ro.INDEX_EXT_SPLIT})
                self.use_target(repo)
                env = tree_guard.snapshot_envelope(tl.RUN_ID, deps=self.deps)
                self.assertEqual((env["exit"], env["data"]["status"]), (0, "ok"), env["display"])
                self.assertTrue(any("ls-files" in argv for argv in self.recorder.calls))

    def test_optional_extensions(self):
        # 名前の頭が大文字の拡張（git が知らなければ読み飛ばすもの）の UNTR・EOIE を持つ v4 の索引も通る
        repo = self.repo("ext")
        self.sb.git(["update-index", "--untracked-cache"], repo)
        self.sb.git(["-c", "index.recordEndOfIndexEntries=true", "update-index", "--index-version", "4", "--force-write-index"], repo)
        names = git_ro.index_extensions(self.read_index(repo), SHA1)
        self.assertIsNotNone(names)
        self.assertLessEqual({b"EOIE", b"UNTR"}, set(names))
        self.use_target(repo)
        env = tree_guard.snapshot_envelope(tl.RUN_ID, deps=self.deps)
        self.assertEqual((env["exit"], env["data"]["status"]), (0, "ok"), env["display"])

    def test_sha256(self):
        path = self.sb.path("sha256")
        os.makedirs(path)
        proc = self.sb.git(["init", "-q", "--object-format=sha256"], path, check=False)
        if proc.returncode != 0:
            self.skipTest("環境: sha256 のリポジトリを作れない（" + proc.stderr.strip()[:80] + "）")
        self.sb.git(["config", "core.autocrlf", "false"], path)
        for rel, text in sorted(self.FILES.items()):
            tl.write(os.path.join(path, *rel.split("/")), text)
        self.sb.git(["add", "-A"], path)
        self.sb.git(["commit", "-q", "-m", "first"], path)
        self.assertIsNotNone(git_ro.index_extensions(self.read_index(path), SHA256))
        self.use_target(path)
        env = tree_guard.snapshot_envelope(tl.RUN_ID, deps=self.deps)
        self.assertEqual((env["exit"], env["data"]["status"]), (0, "ok"), env["display"])
        # 分割の形にすると、sha256 の長さで読んで link を見つけて止まる
        self.sb.git(["update-index", "--split-index"], path)
        self.use_target(path)
        self.assert_refused(tree_guard.snapshot_envelope(tl.RUN_ID, deps=self.deps), git_ro.DETAIL_SPLIT_INDEX)


class SplitIndex(Base):
    """分割の形の索引: 対照（前の形の ls-files は sharedindex の mtime を更新する）と、B06・B30 は ls-files を呼ばずに止まり
    .git に何も書かない"""

    def make(self):
        repo = self.repo("split")
        self.sb.git(["update-index", "--split-index"], repo)
        shared = [name for name in os.listdir(os.path.join(repo, ".git")) if name.startswith("sharedindex.")]
        self.assertTrue(shared)
        self.assertIn(git_ro.INDEX_EXT_SPLIT, git_ro.index_extensions(self.read_index(repo), SHA1))
        return repo

    def test_control_writes_sharedindex(self):
        repo = self.make()
        self.age(repo)
        before = self.git_files(repo)
        self.plain_ls_files(repo)
        changed = self.changed(before, self.git_files(repo))
        self.assertTrue(changed and all(rel.startswith("sharedindex.") for rel in changed), changed)

    def test_b06_and_b30_stop_without_writing(self):
        repo = self.make()
        self.use_target(repo)
        self.age(repo)
        before = self.git_files(repo)
        self.assert_refused(tree_guard.snapshot_envelope(tl.RUN_ID, deps=self.deps), git_ro.DETAIL_SPLIT_INDEX)
        env = tree_guard.verify_envelope(tl.RUN_ID, deps=self.deps)
        self.assertEqual(self.recorder.calls, [])
        self.assertEqual((env["exit"], env["data"]["result"]), (12, "unverifiable"), env["display"])
        self.assertEqual(self.changed(before, self.git_files(repo)), [])


class SparseIndex(Base):
    """sparse の形の索引（sdir の拡張）: 対照（前の形の ls-files は tree のオブジェクトの mtime を更新する）と、B06・B30 は ls-files を
    呼ばずに止まり .git に何も書かない"""

    def make(self):
        repo = self.repo("sparse")
        proc = self.sb.git(["sparse-checkout", "set", "--cone", "d1"], repo, check=False)
        if proc.returncode != 0:
            self.skipTest("環境: sparse-checkout の cone を使えない（" + proc.stderr.strip()[:80] + "）")
        self.sb.git(["config", "index.sparse", "true"], repo)
        self.sb.git(["sparse-checkout", "reapply"], repo)
        self.assertIn(git_ro.INDEX_EXT_SPARSE, git_ro.index_extensions(self.read_index(repo), SHA1))
        return repo

    def test_control_writes_tree_objects(self):
        repo = self.make()
        self.age(repo)
        before = self.git_files(repo)
        self.plain_ls_files(repo)
        changed = self.changed(before, self.git_files(repo))
        self.assertTrue(changed and all(rel.startswith("objects/") for rel in changed), changed)

    def test_b06_and_b30_stop_without_writing(self):
        repo = self.make()
        self.use_target(repo)
        self.age(repo)
        before = self.git_files(repo)
        self.assert_refused(tree_guard.snapshot_envelope(tl.RUN_ID, deps=self.deps), git_ro.DETAIL_SPARSE_INDEX)
        env = tree_guard.verify_envelope(tl.RUN_ID, deps=self.deps)
        self.assertEqual(self.recorder.calls, [])
        self.assertEqual((env["exit"], env["data"]["result"]), (12, "unverifiable"), env["display"])
        self.assertEqual(self.changed(before, self.git_files(repo)), [])

    def test_sparse_settings_removed_still_stop(self):
        # 設定から sparse の鍵を消しても、索引そのものが sparse の形なら止まる（git は索引の形で展開する）
        repo = self.make()
        for key in ("index.sparse",):
            self.sb.git(["config", "--unset", key], repo, check=False)
        for key in ("core.sparseCheckout", "core.sparseCheckoutCone"):
            self.sb.git(["config", "--worktree", "--unset", key], repo, check=False)
        self.use_target(repo)
        self.assert_refused(tree_guard.snapshot_envelope(tl.RUN_ID, deps=self.deps), git_ro.DETAIL_SPARSE_INDEX)


class StorageRepository(Base):
    """利用者の保存先のリポジトリの除外の確認（exclusion_detail。git_ro.run の storage）には、ふつうの .git では索引の形の確かめを
    かけない（利用者自身のリポジトリで、対象に書かない約束の外。止めすぎを避ける）。git のフォルダが作業ツリーの根の外にある形（git
    worktree・--separate-git-dir）は対象の中を指し得るのでかける。対象を読む呼び出し（run の既定）にはいつもかける"""

    def excluded_repo(self, path, separate=None):
        os.makedirs(path)
        args = ["init", "-q"] + (["--separate-git-dir", separate] if separate else []) + [path]
        self.sb.git(args, self.sb.root)
        self.sb.git(["config", "core.autocrlf", "false"], path)
        tl.write(os.path.join(path, ".gitignore"), ".claude/.local/\n")
        tl.write(os.path.join(path, "a.txt"), "a\n")
        self.sb.git(["add", "-A"], path)
        self.sb.git(["commit", "-q", "-m", "first"], path)
        self.sb.git(["update-index", "--split-index"], path)
        return path

    def test_plain_storage_repository_is_not_checked(self):
        repo = self.excluded_repo(self.sb.path("store"))
        detail = git_ro.exclusion_detail(repo, self.deps)
        self.assertEqual((detail["state"], detail["reason"]), (paths.EXCLUDED, "excluded"), detail)
        # 同じリポジトリを対象として読む呼び出しは止まる（run の既定）
        self.recorder.calls[:] = []
        result = git_ro.run("remote_url", cwd=repo, deps=self.deps)
        self.assertEqual((result.kind, result.detail, self.recorder.calls), (git_ro.METADATA_LINK, git_ro.DETAIL_SPLIT_INDEX, []))

    def test_storage_with_git_dir_outside_is_checked(self):
        repo = self.excluded_repo(self.sb.path("store-sep"), separate=self.sb.path("store-sep.git"))
        self.recorder.calls[:] = []
        detail = git_ro.exclusion_detail(repo, self.deps)
        self.assertEqual((detail["state"], detail["reason"], detail["detail"]),
                         (paths.UNKNOWN, git_ro.METADATA_LINK, git_ro.DETAIL_SPLIT_INDEX))
        self.assertEqual(self.recorder.calls, [])


class Malformed(Base):
    """形の合わない索引（切り詰め・数の食い違い）・大きすぎる索引・分からない objectFormat は、git を呼ばずに検査不能"""

    def test_rows(self):
        rows = (
            ("truncated", lambda data: data[:12] + data[12:-40]),
            ("count", lambda data: data[:8] + struct.pack(">I", struct.unpack(">I", data[8:12])[0] + 1) + data[12:]),
        )
        for row_id, change in rows:
            with self.subTest(id=row_id):
                repo = self.repo("bad-" + row_id)
                tl.write(self.index_path(repo), change(self.read_index(repo)))
                self.use_target(repo)
                self.assert_refused(tree_guard.snapshot_envelope(tl.RUN_ID, deps=self.deps), git_ro.DETAIL_INDEX_UNREADABLE)

    def test_size_limit(self):
        repo = self.repo("large")
        self.use_target(repo)
        with mock.patch.object(git_ro, "INDEX_MAX_BYTES", 16):
            self.assert_refused(tree_guard.snapshot_envelope(tl.RUN_ID, deps=self.deps), git_ro.DETAIL_LIMIT)
        self.assertEqual(git_ro.INDEX_MAX_BYTES, git_ro.OUT_LIMIT)

    def test_unknown_object_format(self):
        repo = self.repo("format")
        tl.append(os.path.join(repo, ".git", "config"), "[extensions]\n\tobjectFormat = sha512\n")
        self.use_target(repo)
        self.assert_refused(tree_guard.snapshot_envelope(tl.RUN_ID, deps=self.deps), git_ro.DETAIL_INDEX_UNREADABLE)

    def test_missing_index_passes(self):
        # 索引が無い（git は空の索引として扱う）ときは通す
        repo = self.repo("noindex")
        os.remove(self.index_path(repo))
        self.use_target(repo)
        env = tree_guard.snapshot_envelope(tl.RUN_ID, deps=self.deps)
        self.assertEqual((env["exit"], env["data"]["status"]), (0, "ok"), env["display"])


if __name__ == "__main__":
    unittest.main()
