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
# - LD-110 の (1)（M-3）: index.threads が 2 以上だと、git は末尾の EOIE の offset から拡張を読む。対照（前の固定のフラグの
#   ls-files は、対象の index.threads=2 と、EOIE の offset が別の拡張の本体の中の sdir を指す索引で、空の tree を書く。
#   -c index.threads=1 では書かない）と、B06・B30 が git を 1 つも呼ばずに index_unreadable で止まること。EOIE の偽物の行と、
#   拡張の印の許可の一覧の行。git が index.threads で書いた EOIE・IEOT つきの索引は通る
# - LD-110 の (2)（M-4）: objectFormat を使うのは core.repositoryformatversion の最後の値がちょうど 1 のときだけ。対照（版の鍵が無く
#   objectformat=sha256 の対象で、44 バイトの索引の sdir の頭を git が SHA-1 の長さで読んで空の tree を書く）と、B06・B30 が
#   index_unreadable で止まること。設定の行と、版 1 と sha256 の本物の対象が通ること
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


def eoie(offset, heads=(), hash_size=SHA1):
    """git が書く形の EOIE の本体（項目の終わりの offset と、その後ろの拡張の頭〔印と長さの 8 バイト〕の並びのハッシュ）"""
    digest = hashlib.sha256() if hash_size == SHA256 else hashlib.sha1()
    for signature, payload in heads:
        digest.update(signature + struct.pack(">I", len(payload)))
    return struct.pack(">I", offset) + digest.digest()


def m3_index(carrier=b"ZZZZ"):
    """M-3 の形（main の確かめと同じ）: 項目 0・拡張 carrier（本体の頭に sdir・長さ 0 と YYYY・長さ 16 の 2 つの頭）・EOIE（offset 20。
    その 2 つの頭のハッシュ）。前から順に読めば carrier と EOIE、EOIE の offset から読めば sdir。carrier を許可の一覧の印（UNTR）に
    すると、許可の一覧では止まらず EOIE の確かめだけで止まる形になる"""
    inner = [(b"sdir", b""), (b"YYYY", bytes(16))]
    body = b"".join(signature + struct.pack(">I", len(payload)) for signature, payload in inner) + bytes(16)
    return index_bytes(2, [], [(carrier, body), (b"EOIE", eoie(20, inner))])


# M-3 の運び手（git が知らない印と、許可の一覧の印）
M3_CARRIERS = (b"ZZZZ", b"UNTR")


def m4_index():
    """M-4 の形（main の確かめと同じ）: 項目 0 の頭（12）・sdir の頭（8）・24 バイト（計 44）。32 バイトのハッシュとして読めば拡張は
    空、20 バイトとして読めば sdir"""
    return b"DIRC" + struct.pack(">II", 2, 0) + b"sdir" + struct.pack(">I", 0) + b"\x11" * 24


def flags_without_threads():
    """GLOBAL_FLAGS から LD-110 の (1) の -c index.threads=1 を除いた並び（前の固定のフラグ。対照に使う）"""
    flags = list(git_ro.GLOBAL_FLAGS)
    at = flags.index("index.threads=1")
    del flags[at - 1:at + 1]
    return flags


# SHA-1 の空の tree のオブジェクト（M-3・M-4 の対照で git が書く）
EMPTY_TREE = "objects/4b/825dc642cb6eb9a060e54bf8d69288fbee4904"


class _Entries(object):
    """MetaGit の偽物（設定の読み取りの結果を決めて返す。_check_config の objectFormat の段を見る）"""

    def __init__(self, entries):
        self.entries = entries

    def list_config(self, path):
        return self.entries, None, None


class Parser(unittest.TestCase):
    """index_extensions: 頭と拡張の並びだけを読み、形が合わなければ None"""

    def test_well_formed(self):
        names = ["a.txt", "dir/b.txt", "x" * 0x1000]
        # sha256 の行の EOIE は git が書く形（LD-110 の (1) で、offset とハッシュの合わない EOIE は止まる）
        sha256_entry = entry_v2("a.txt", SHA256)
        sha256_eoie = eoie(12 + len(sha256_entry), (), SHA256)
        rows = (
            ("v2-empty", index_bytes(2, []), []),
            ("v2", index_bytes(2, [entry_v2(name) for name in names]), []),
            ("v3-extended", index_bytes(3, [entry_v2("a.txt", extended=True), entry_v2("b.txt")]), []),
            ("v2-tree", index_bytes(2, [entry_v2("a.txt")], [(b"TREE", b"\x00" * 7)]), [b"TREE"]),
            ("v2-sdir", index_bytes(2, [entry_v2("a.txt")], [(b"sdir", b"")]), [b"sdir"]),
            ("v2-link", index_bytes(2, [entry_v2("a.txt")], [(b"link", b"\x00" * 20), (b"TREE", b"")]), [b"link", b"TREE"]),
            ("v4", index_bytes(4, [entry_v4("a/b", 0, "a/b"), entry_v4("a/c", 1, "c"), entry_v4("zz", 3, "zz")]), []),
            ("sha256", index_bytes(2, [sha256_entry], [(b"EOIE", sha256_eoie)], SHA256), [b"EOIE"]),
        )
        for row_id, data, expected in rows:
            with self.subTest(id=row_id):
                self.assertEqual(git_ro.index_extensions(data, SHA256 if row_id == "sha256" else SHA1), expected)

    def test_end_of_index_entries(self):
        # LD-110 の (1)（M-3）: EOIE は並びの最後で、本体の長さが 4＋ハッシュの長さ、offset が項目の終わり、ハッシュがその前の拡張の
        # 頭の並びのハッシュと同じときだけ通る。git が index.threads が 2 以上のときに見る位置（末尾のハッシュの前の 32 バイト）に
        # EOIE の頭の形があれば、項目の中や別の拡張の本体の中でも止める
        entries = [entry_v2("a.txt"), entry_v2("b.txt")]
        start = 12 + len(b"".join(entries))
        tree = (b"TREE", bytes(7))
        sha256_entries = [entry_v2("a.txt", SHA256)]
        sha256_start = 12 + len(sha256_entries[0])
        well = (
            ("after-tree", index_bytes(2, entries, [tree, (b"EOIE", eoie(start, [tree]))]), SHA1, [b"TREE", b"EOIE"]),
            ("only", index_bytes(2, entries, [(b"EOIE", eoie(start))]), SHA1, [b"EOIE"]),
            ("no-entries", index_bytes(2, [], [(b"EOIE", eoie(12))]), SHA1, [b"EOIE"]),
            ("sha256", index_bytes(2, sha256_entries, [tree, (b"EOIE", eoie(sha256_start, [tree], SHA256))], SHA256), SHA256,
             [b"TREE", b"EOIE"]),
        )
        for row_id, data, hash_size, expected in well:
            with self.subTest(id=row_id):
                self.assertEqual(git_ro.index_extensions(data, hash_size), expected)
        # 拡張の本体の中の EOIE の頭の形（git が見る位置。offset は項目の終わりを指す）と、項目の中の EOIE の頭の形（64 バイトの
        # 項目の gid と size の欄。git が見る位置は項目の 32 バイト目）
        hidden = bytes(8) + b"EOIE" + struct.pack(">I", 24) + eoie(start, [(b"sdir", b"")])
        raw = entry_v2("a")
        planted = raw[:32] + b"EOIE" + struct.pack(">I", 24) + raw[40:]
        self.assertEqual(len(planted), 64)
        bad = (
            ("m3-offset-into-extension", m3_index(), SHA1),
            ("m3-allowed-carrier", m3_index(b"UNTR"), SHA1),
            ("offset-not-entries-end", index_bytes(2, entries, [tree, (b"EOIE", eoie(12, [tree]))]), SHA1),
            ("hash-differs", index_bytes(2, entries, [tree, (b"EOIE", eoie(start, [(b"TREX", bytes(7))]))]), SHA1),
            ("not-last", index_bytes(2, entries, [(b"EOIE", eoie(start)), tree]), SHA1),
            ("twice", index_bytes(2, entries, [(b"EOIE", eoie(start)), (b"EOIE", eoie(start, [(b"EOIE", bytes(24))]))]), SHA1),
            ("size", index_bytes(2, entries, [tree, (b"EOIE", eoie(start, [tree]) + b"\x00")]), SHA1),
            ("hidden-in-extension", index_bytes(2, entries, [(b"UNTR", hidden)]), SHA1),
            ("hidden-in-entry", index_bytes(2, [planted]), SHA1),
            ("sha256-read-size", index_bytes(2, sha256_entries, [(b"EOIE", struct.pack(">I", sha256_start) + bytes(20))], SHA256),
             SHA256),
        )
        for row_id, data, hash_size in bad:
            with self.subTest(id=row_id):
                self.assertIsNone(git_ro.index_extensions(data, hash_size))
        # 対照: 同じ形で EOIE の頭の形が無ければ通る（上の None は EOIE の確かめによる）
        self.assertEqual(git_ro.index_extensions(index_bytes(2, [raw]), SHA1), [])
        self.assertEqual(git_ro.index_extensions(index_bytes(2, entries, [(b"UNTR", bytes(len(hidden)))]), SHA1), [b"UNTR"])

    def test_eoie_hash_is_not_for_security(self):
        # LD-111 の (2): EOIE のハッシュは usedforsecurity=False で作る（FIPS の Python は usedforsecurity を付けない sha1 を断り得る）。
        # usedforsecurity=False のときだけ作れる偽物に差し替えても、git が書く形の EOIE つきの索引（sha1・sha256）は通る
        def fips_like(real):
            def constructor(*args, **kwargs):
                if kwargs.get("usedforsecurity", True):
                    raise ValueError("unsupported hash type")
                return real(*args, **kwargs)

            return constructor

        def refuse(*args, **kwargs):
            raise ValueError("unsupported hash type")

        entries = [entry_v2("a.txt")]
        sha1_index = index_bytes(2, entries, [(b"EOIE", eoie(12 + len(entries[0])))])
        sha256_entries = [entry_v2("a.txt", SHA256)]
        sha256_index = index_bytes(2, sha256_entries, [(b"EOIE", eoie(12 + len(sha256_entries[0]), (), SHA256))], SHA256)
        with mock.patch.dict(git_ro.INDEX_EOIE_HASHES, {SHA1: fips_like(hashlib.sha1), SHA256: fips_like(hashlib.sha256)}):
            with self.assertRaises(ValueError):
                git_ro.INDEX_EOIE_HASHES[SHA1]()
            self.assertEqual(git_ro.index_extensions(sha1_index, SHA1), [b"EOIE"])
            self.assertEqual(git_ro.index_extensions(sha256_index, SHA256), [b"EOIE"])
        # usedforsecurity=False でも作れないハッシュは止める側（EOIE つきの索引は index_unreadable になる）
        with mock.patch.dict(git_ro.INDEX_EOIE_HASHES, {SHA1: refuse}):
            self.assertIsNone(git_ro.index_extensions(sha1_index, SHA1))
        self.assertEqual(git_ro.index_extensions(sha1_index, SHA1), [b"EOIE"])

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

    def plain_ls_files(self, repo, flags=None):
        """git_ro の確かめを通さずに、固定のフラグ（省けば GLOBAL_FLAGS）の ls-files -z -s を直接動かす（対照）"""
        flags = list(git_ro.GLOBAL_FLAGS if flags is None else flags)
        raw = git_ro._spawn(self.sb.git_exe, flags + ["ls-files", "-z", "-s"], repo, self.sb.setup_env())
        self.assertEqual((raw.kind, raw.code), (None, 0), raw.err)

    def assert_b06_and_b30_refused(self, repo, detail):
        """B06 が表の git を 1 つも呼ばずに細目 detail で止まり、B30 も git を呼ばずに検査不能で、.git に何も書かない"""
        self.use_target(repo)
        self.age(repo)
        before = self.git_files(repo)
        self.assert_refused(tree_guard.snapshot_envelope(tl.RUN_ID, deps=self.deps), detail)
        env = tree_guard.verify_envelope(tl.RUN_ID, deps=self.deps)
        self.assertEqual(self.recorder.calls, [])
        self.assertEqual((env["exit"], env["data"]["result"]), (12, "unverifiable"), env["display"])
        self.assertEqual(self.changed(before, self.git_files(repo)), [])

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

    def test_threaded_extensions(self):
        # LD-110 の (1): 対象の設定に index.threads=2 があり、git がその設定で書いた索引（EOIE と IEOT を持つ）は通る（固定のフラグの
        # -c index.threads=1 が勝つので、ls-files は項目の後ろから順に読む）
        repo = self.repo("threads")
        self.sb.git(["config", "index.threads", "2"], repo)
        self.sb.git(["update-index", "--force-write-index"], repo)
        names = git_ro.index_extensions(self.read_index(repo), SHA1)
        self.assertIsNotNone(names)
        self.assertLessEqual({b"EOIE", b"IEOT"}, set(names))
        self.use_target(repo)
        env = tree_guard.snapshot_envelope(tl.RUN_ID, deps=self.deps)
        self.assertEqual((env["exit"], env["data"]["status"]), (0, "ok"), env["display"])
        self.assertTrue(any("ls-files" in argv for argv in self.recorder.calls))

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
        # LD-110 の (2): git が作る sha256 の対象は版 1（objectFormat を使う形）
        version = self.sb.git(["config", "--get", "core.repositoryformatversion"], path)
        self.assertEqual(version.stdout.strip(), "1")
        self.assertIsNotNone(git_ro.index_extensions(self.read_index(path), SHA256))
        self.use_target(path)
        env = tree_guard.snapshot_envelope(tl.RUN_ID, deps=self.deps)
        self.assertEqual((env["exit"], env["data"]["status"]), (0, "ok"), env["display"])
        # LD-110 の (1): index.threads で git に書かせた sha256 の索引（EOIE の本体は 4＋32 バイト・IEOT）も通る
        self.sb.git(["-c", "index.threads=2", "update-index", "--force-write-index"], path)
        self.assertLessEqual({b"EOIE", b"IEOT"}, set(git_ro.index_extensions(self.read_index(path), SHA256) or ()))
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


class ExtensionAllowList(Base):
    """LD-110 の (1): 拡張の印は許可の一覧（TREE・REUC・UNTR・FSMN・EOIE・IEOT）だけを通す。sdir は sparse_index、link は
    split_index、ほかの印（git が知らない大文字の印・小文字の印・綴りの違う印）はすべて index_unreadable"""

    def check(self, folder, data):
        tl.write(os.path.join(folder, "index"), data)
        meta = git_ro.Metadata()
        git_ro._check_index(meta, folder, ".git")
        return meta.reasons

    def test_rows(self):
        folder = self.sb.path("allow")
        os.makedirs(folder)
        entries = [entry_v2("a.txt")]
        rows = [(signature, []) for signature in (b"TREE", b"REUC", b"UNTR", b"FSMN", b"IEOT")]
        rows += [(b"sdir", [git_ro.DETAIL_SPARSE_INDEX]), (b"link", [git_ro.DETAIL_SPLIT_INDEX])]
        rows += [(signature, [git_ro.DETAIL_INDEX_UNREADABLE]) for signature in (b"ZZZZ", b"YYYY", b"tree", b"Tree", b"SDIR", bytes(4))]
        for signature, expected in rows:
            with self.subTest(signature=signature):
                self.assertEqual(self.check(folder, index_bytes(2, entries, [(signature, bytes(4))])), expected)
        # 許可の印の後ろの許可に無い印も止める。確かめた形の EOIE は通る
        start = 12 + len(entries[0])
        self.assertEqual(self.check(folder, index_bytes(2, entries, [(b"TREE", b""), (b"ZZZZ", b"")])), [git_ro.DETAIL_INDEX_UNREADABLE])
        self.assertEqual(self.check(folder, index_bytes(2, entries, [(b"TREE", b""), (b"EOIE", eoie(start, [(b"TREE", b"")]))])), [])
        self.assertEqual(git_ro.INDEX_EXT_ALLOWED, frozenset((b"TREE", b"REUC", b"UNTR", b"FSMN", b"EOIE", b"IEOT")))


class ThreadedRead(Base):
    """LD-110 の (1)（M-3）: 対象の設定の index.threads=2 と、EOIE の offset が別の拡張（運び手。ZZZZ と許可の一覧の UNTR）の本体の
    中の sdir を指す索引。前の固定のフラグの ls-files は EOIE の offset から拡張を読んで空の tree を書き（対照）、-c index.threads=1 を
    足した今の固定のフラグは書かない。B06・B30 は git を 1 つも呼ばずに index_unreadable で止まり、.git に何も書かない（UNTR の形は
    EOIE の確かめだけで止まる）"""

    def make(self, carrier):
        repo = self.repo("threads-" + carrier.decode("ascii").lower())
        self.sb.git(["config", "index.threads", "2"], repo)
        tl.write(self.index_path(repo), m3_index(carrier))
        self.assertIsNone(git_ro.index_extensions(self.read_index(repo), SHA1))
        return repo

    def test_control_reads_from_the_eoie_offset(self):
        for carrier in M3_CARRIERS:
            with self.subTest(carrier=carrier):
                repo = self.make(carrier)
                self.age(repo)
                before = self.git_files(repo)
                self.plain_ls_files(repo)
                self.assertEqual(self.changed(before, self.git_files(repo)), [])
                self.plain_ls_files(repo, flags_without_threads())
                self.assertIn(EMPTY_TREE, self.changed(before, self.git_files(repo)))

    def test_b06_and_b30_stop_without_writing(self):
        for carrier in M3_CARRIERS:
            with self.subTest(carrier=carrier):
                self.assert_b06_and_b30_refused(self.make(carrier), git_ro.DETAIL_INDEX_UNREADABLE)


class HashLength(Base):
    """LD-110 の (2)（M-4）: 索引のハッシュの長さは git と同じ規則で決める（extensions.objectFormat を使うのは、同じ config の
    core.repositoryformatversion の最後の値がちょうど 1 のときだけ。objectFormat があるのに版が 1 でなければ index_unreadable。
    どちらも無ければ SHA-1）"""

    def make(self):
        # 版の鍵を消し、objectformat=sha256 を足す（git は版の鍵が無いと objectFormat を捨てて SHA-1 で読む）
        repo = self.repo("format")
        config = os.path.join(repo, ".git", "config")
        with open(config, "rb") as handle:
            lines = handle.read().decode("utf-8").splitlines(True)
        kept = [line for line in lines if "repositoryformatversion" not in line.lower()]
        self.assertEqual(len(kept), len(lines) - 1)
        tl.write(config, "".join(kept) + "[extensions]\n\tobjectformat = sha256\n")
        tl.write(self.index_path(repo), m4_index())
        # 32 バイトのハッシュとして読めば拡張は空（前は objectFormat だけで決めたので git を呼んだ）。git は 20 バイトとして読み、残りが
        # 8 バイト以上の間だけ頭を読むので sdir を見る（プラグインの厳しい読み方では、余りの 4 バイトで形が合わない）
        self.assertEqual(git_ro.index_extensions(m4_index(), SHA256), [])
        self.assertIsNone(git_ro.index_extensions(m4_index(), SHA1))
        return repo

    def test_control_writes_empty_tree(self):
        repo = self.make()
        self.age(repo)
        before = self.git_files(repo)
        self.plain_ls_files(repo)
        self.assertIn(EMPTY_TREE, self.changed(before, self.git_files(repo)))

    def test_b06_and_b30_stop_without_writing(self):
        self.assert_b06_and_b30_refused(self.make(), git_ro.DETAIL_INDEX_UNREADABLE)

    def test_config_rows(self):
        # _check_config が決める objectFormat と、_check_index が使うハッシュの長さ（None は index_unreadable）
        folder = self.sb.path("cfg")
        tl.write(os.path.join(folder, "config"), "")
        version, fmt = git_ro.FORMAT_VERSION_KEY, git_ro.OBJECT_FORMAT_KEY
        rows = (
            ("none", [], SHA1),
            ("version-1-only", [(version, "1")], SHA1),
            ("version-0-only", [(version, "0")], SHA1),
            ("v1-sha256", [(version, "1"), (fmt, "sha256")], SHA256),
            ("v1-sha1", [(version, "1"), (fmt, "sha1")], SHA1),
            ("format-before-version", [(fmt, "sha256"), (version, "1")], SHA256),
            ("upper-case-keys", [("Core.RepositoryFormatVersion", "1"), ("Extensions.ObjectFormat", "sha256")], SHA256),
            ("last-version-1", [(version, "0"), (version, "1"), (fmt, "sha256")], SHA256),
            ("no-version", [(fmt, "sha256")], None),
            ("no-version-sha1", [(fmt, "sha1")], None),
            ("v0", [(version, "0"), (fmt, "sha256")], None),
            ("v2", [(version, "2"), (fmt, "sha256")], None),
            ("last-version-0", [(version, "1"), (version, "0"), (fmt, "sha256")], None),
            ("spelled-01", [(version, "01"), (fmt, "sha256")], None),
            ("version-without-value", [(version, None), (fmt, "sha256")], None),
            ("format-without-value", [(version, "1"), (fmt, None)], None),
            ("unknown-format", [(version, "1"), (fmt, "sha512")], None),
        )
        for row_id, entries, expected in rows:
            with self.subTest(id=row_id):
                meta = git_ro.Metadata()
                git_ro._check_config(meta, _Entries(entries), folder, ".git", "config")
                self.assertEqual((meta.reasons, git_ro._index_hash_size(meta)), ([], expected))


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
        # LD-110 の (2) で版が 1 でない objectFormat も止まるので、版を 1 にして分からない値の枝を見る
        repo = self.repo("format")
        tl.append(os.path.join(repo, ".git", "config"), "[core]\n\trepositoryformatversion = 1\n[extensions]\n\tobjectFormat = sha512\n")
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
