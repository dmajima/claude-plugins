# core/gitprobe の試験（LD-106 の (2)。作業ツリーの中の入れ子の .git の探りの確かめ）
# - 名前の照合（dot_git_name）の行と、check・probe_dir の行（一時フォルダの実物と、lstat・readlink の偽物で見せるリンク）
# - 確かめは git を呼ばず、ネットワークの綴りのパスでファイルシステムに触れない（触れたら失敗する偽物で確かめる）
# - 綴りは区切りの文字から組み立てる。ホスト名は予約のドメインだけ。実際のネットワーク・名前解決は使わない
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import contextlib
import os
import stat
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import tree_testlib as tl  # noqa: E402
from core import gitprobe, gitshape, netspell, safe_io  # noqa: E402

B = chr(92)
F = "/"
HOST = "attacker.example"
UNC = B + B + HOST + B + "s"
SLASH_HOST = F + F + HOST + F + "s"
NT_UNC = B + "??" + B + "UNC" + B + HOST + B + "s"
AUTOMOUNT = F + "net" + F + HOST + F + "s"


class Touched(AssertionError):
    """ファイルシステムの関数がネットワークの綴りのパスで呼ばれた"""


@contextlib.contextmanager
def forbid_network_fs():
    """ファイルシステムの関数を、ネットワークや装置の場所の綴り（Windows の readlink がローカルに付ける形は除く）のパスで
    呼ばれたら失敗する偽物に差し替える"""
    calls = []

    def guarded(original):
        def fake(*args, **kwargs):
            path = args[0] if args else kwargs.get("path")
            if isinstance(path, (str, bytes, os.PathLike)):
                text = os.fsdecode(os.fspath(path))
                if netspell.network_spelling(text) and not netspell.local_drive_spelling(text):
                    calls.append(text)
                    raise Touched(text)
            return original(*args, **kwargs)

        return fake

    targets = ((os, "lstat"), (os, "stat"), (os, "open"), (os, "listdir"), (os, "scandir"), (os, "readlink"),
               (os.path, "realpath"), (os.path, "exists"), (os.path, "isdir"), (os.path, "isfile"))
    with contextlib.ExitStack() as stack:
        for module, name in targets:
            stack.enter_context(mock.patch.object(module, name, guarded(getattr(module, name))))
        yield calls


class _LinkStat(object):
    st_mode = stat.S_IFLNK | 0o777
    st_file_attributes = 0
    st_size = 0


class _FifoStat(object):
    st_mode = stat.S_IFIFO | 0o644
    st_file_attributes = 0
    st_size = 0


class Links(object):
    """lstat と readlink の偽物（spellings のパスをリンクに見せる。ほかは gitshape.default_lstat と os.readlink）"""

    def __init__(self, spellings=None, failing=()):
        self.links = dict((os.path.normcase(os.path.abspath(path)), text) for path, text in (spellings or {}).items())
        self.failing = set(os.path.normcase(os.path.abspath(path)) for path in failing)
        self.read = []

    def lstat(self, path):
        key = os.path.normcase(os.path.abspath(path))
        if key in self.failing:
            return None, True
        if key in self.links:
            return _LinkStat(), False
        return gitshape.default_lstat(path)

    def readlink(self, path):
        key = os.path.normcase(os.path.abspath(path))
        self.read.append(key)
        if key in self.links:
            return self.links[key]
        try:
            return os.readlink(path)
        except OSError:
            return None


def git_folder(path, head="ref: refs/heads/main\n", commondir=None):
    """git の is_git_directory が受ける形のフォルダ（HEAD・objects・refs。commondir は任意）"""
    tl.write(os.path.join(path, "HEAD"), head)
    os.makedirs(os.path.join(path, "objects"), exist_ok=True)
    os.makedirs(os.path.join(path, "refs"), exist_ok=True)
    if commondir is not None:
        tl.write(os.path.join(path, "commondir"), commondir)
    return path


class DotGitName(unittest.TestCase):
    def test_rows(self):
        rows = [
            (".git", True),
            (".GIT", True),
            (".Git", True),
            (".git.", True),
            (".git ", True),
            (".git. .", True),
            # macOS の HFS+ が無視する書式の文字（U+200C・U+200D・U+FEFF）を挟んだ綴り
            (".g" + chr(0x200C) + "it", True),
            (chr(0xFEFF) + ".git", True),
            (".gi" + chr(0x200D) + "t", True),
            # 大文字にすると .GIT になる綴り（点の無い i）
            (".g" + chr(0x131) + "t", True),
            ("git", False),
            (".gitignore", False),
            (".git2", False),
            ("x.git", False),
            (".gi", False),
            (" .git", False),
            (".git" + chr(0x3000), False),
            ("", False),
            (None, False),
        ]
        for name, expected in rows:
            with self.subTest(name=repr(name)):
                self.assertEqual(gitprobe.dot_git_name(name), expected)

    def test_ignore_file_name(self):
        # LD-108 の (1): .gitignore も同じ照合（大文字小文字・末尾の空白とピリオド・書式の文字）で当てる
        rows = [
            (".gitignore", True),
            (".GITIGNORE", True),
            (".GitIgnore", True),
            (".gitignore.", True),
            (".gitignore ", True),
            (".git" + chr(0x200B) + "ignore", True),
            (".g" + chr(0x131) + "tignore", True),
            ("gitignore", False),
            (".gitignore2", False),
            (".gitignored", False),
            (".gitattributes", False),
            (".git", False),
            ("", False),
            (None, False),
        ]
        for name, expected in rows:
            with self.subTest(name=repr(name)):
                self.assertEqual(gitprobe.ignore_file_name(name), expected)


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="bb-gitprobe-")
        self.root = safe_io.realpath(self._tmp.name)
        self.folder = os.path.join(self.root, "vendor", "x")
        os.makedirs(self.folder)

    def tearDown(self):
        try:
            self._tmp.cleanup()
        except OSError:
            tl.rmtree_force(self.root)

    def path(self, *parts):
        return os.path.join(self.root, *parts)

    def dot_git(self):
        return os.path.join(self.folder, ".git")

    def check(self, links=None, path=None, st=None, windows=None):
        links = links or Links()
        path = path or self.dot_git()
        if st is None:
            st, failed = links.lstat(path)
            self.assertFalse(failed)
        with forbid_network_fs() as touched:
            result = gitprobe.check(path, st, links.lstat, links.readlink, windows=windows)
        self.assertEqual(touched, [])
        return result

    def gitfile(self, text):
        tl.write(self.dot_git(), text)


class GitFile(Base):
    """.git がファイル（gitdir の値）"""

    def test_network_values(self):
        for row_id, value in (("unc", UNC), ("slash-host", SLASH_HOST), ("nt", NT_UNC)):
            with self.subTest(id=row_id):
                self.gitfile("gitdir: " + value + "\n")
                self.assertEqual(self.check(), (gitprobe.NETWORK, ".git"))

    def test_automount_by_os_rules(self):
        # Windows でない OS の規則では /net の絶対の綴りと、基点と結んで /net に届く相対の綴りが当たる（lstat の前に止まる）
        self.gitfile("gitdir: " + AUTOMOUNT + "\n")
        self.assertEqual(self.check(windows=False), (gitprobe.NETWORK, ".git"))
        if os.name != "nt":
            self.gitfile("gitdir: " + "../" * 64 + "net/" + HOST + "/s\n")
            self.assertEqual(self.check(), (gitprobe.NETWORK, ".git"))

    def test_noncanonical_values(self):
        rows = [
            ("leading-space", "gitdir:  ../../gd\n"),
            ("quote", 'gitdir: "../../gd"\n'),
            ("vertical-tab", "gitdir: ../../g" + chr(11) + "d\n"),
            ("line-separator", "gitdir: ../../g" + chr(0x2028) + "d\n"),
            ("dot-part", "gitdir: ../.././gd\n"),
            ("invalid-utf8", b"gitdir: ../../g\xffd\n"),
        ]
        git_folder(self.path("gd"))
        for row_id, text in rows:
            with self.subTest(id=row_id):
                self.gitfile(text)
                self.assertEqual(self.check(), (gitprobe.UNVERIFIED, ".git"))

    def test_shapes_git_does_not_follow(self):
        # 先頭が「gitdir: 」でない・値が空・先が無い・途中がファイル: git は先を開けないので通す
        tl.write(self.path("plain.txt"), "x\n")
        rows = [
            ("no-prefix", "not a gitfile\n"),
            ("prefix-without-space", "gitdir:../../gd\n"),
            ("empty-value", "gitdir: \r\n"),
            ("missing-target", "gitdir: ../../nowhere\n"),
            ("file-component", "gitdir: ../../plain.txt/x\n"),
        ]
        for row_id, text in rows:
            with self.subTest(id=row_id):
                self.gitfile(text)
                self.assertEqual(self.check(), (gitprobe.OK, None))

    def test_local_target_is_probed(self):
        gd = git_folder(self.path("gd"))
        self.gitfile("gitdir: ../../gd\r\n")
        self.assertEqual(self.check(), (gitprobe.OK, None))
        self.gitfile("gitdir: " + safe_io.to_slash(gd) + "\n")
        self.assertEqual(self.check(), (gitprobe.OK, None))
        # 先のフォルダの中のリンクは、所の名前を .git-dir にして返す
        links = Links({os.path.join(gd, "refs"): UNC})
        self.assertEqual(self.check(links), (gitprobe.NETWORK, ".git-dir/refs"))
        links = Links({os.path.join(gd, "HEAD"): "refs/heads/main"})
        self.assertEqual(self.check(links), (gitprobe.UNVERIFIED, ".git-dir/HEAD"))

    def test_link_on_the_path_of_the_value(self):
        # 値の経路の途中のリンク（gitshape.locate が lstat で見つける）は、その文字列で決める
        git_folder(self.path("mid", "gd"))
        self.gitfile("gitdir: ../../mid/gd\n")
        mid = self.path("mid")
        self.assertEqual(self.check(Links({mid: UNC})), (gitprobe.NETWORK, ".git"))
        self.assertEqual(self.check(Links({mid: "elsewhere"})), (gitprobe.UNVERIFIED, ".git"))

    def test_large_and_unreadable(self):
        self.gitfile("gitdir: ../../gd\n")
        with mock.patch.object(gitshape, "GITFILE_MAX_BYTES", 4):
            self.assertEqual(self.check(), (gitprobe.UNVERIFIED, ".git"))

        def failing(path, *args, **kwargs):
            raise safe_io.SafeIOError("io", "x")

        with mock.patch.object(safe_io, "read_bytes", failing):
            self.assertEqual(self.check(), (gitprobe.UNVERIFIED, ".git"))


class DotGitLink(Base):
    """.git がリンク（文字列だけで決める。たどらない）"""

    def test_rows(self):
        tl.write(self.dot_git(), "placeholder\n")
        for row_id, text, expected in (("unc", UNC, gitprobe.NETWORK), ("nt", NT_UNC, gitprobe.NETWORK),
                                       ("local", "../../gd", gitprobe.UNVERIFIED), ("unreadable", None, gitprobe.UNVERIFIED)):
            with self.subTest(id=row_id):
                links = Links({self.dot_git(): text})
                self.assertEqual(self.check(links), (expected, ".git"))

    def test_link_folder_is_the_base(self):
        # LD-100 の (2) と同じく、リンクのあるフォルダを基点として渡す
        tl.write(self.dot_git(), "placeholder\n")
        seen = []
        original = netspell.link_target_network

        def spy(value, windows=None, base=None):
            seen.append((value, None if base is None else os.path.normcase(base)))
            return original(value, windows=windows, base=base)

        with mock.patch.object(netspell, "link_target_network", spy):
            self.check(Links({self.dot_git(): "t-local"}))
        self.assertEqual(seen, [("t-local", os.path.normcase(self.folder))])

    def test_other_kinds_pass(self):
        self.assertEqual(self.check(st=_FifoStat()), (gitprobe.OK, None))


class DotGitFolder(Base):
    """.git がフォルダ（probe_dir）"""

    def test_clean_folder_passes(self):
        git_folder(self.dot_git())
        self.assertEqual(self.check(), (gitprobe.OK, None))
        # 形が git の受け入れに合わなくても、リンクが無ければ通す（受け入れの厳しさは求めない）
        os.makedirs(self.path("bare-ish", ".git"))
        self.assertEqual(self.check(path=self.path("bare-ish", ".git")), (gitprobe.OK, None))

    def test_links_in_the_folder(self):
        git_folder(self.dot_git(), commondir="../../../common\n")
        git_folder(self.path("common"))
        for name in ("HEAD", "objects", "refs", "commondir"):
            with self.subTest(name=name):
                path = os.path.join(self.dot_git(), name)
                self.assertEqual(self.check(Links({path: UNC})), (gitprobe.NETWORK, ".git/" + name))
                self.assertEqual(self.check(Links({path: "elsewhere"})), (gitprobe.UNVERIFIED, ".git/" + name))
                self.assertEqual(self.check(Links(failing=[path])), (gitprobe.UNVERIFIED, ".git/" + name))
        for name in ("objects", "refs"):
            with self.subTest(common=name):
                path = self.path("common", name)
                self.assertEqual(self.check(Links({path: SLASH_HOST})), (gitprobe.NETWORK, ".git-common/" + name))

    def test_commondir_values(self):
        git_folder(self.path("common"))
        rows = [
            ("unc", UNC + "\n", (gitprobe.NETWORK, ".git/commondir")),
            ("slash-host", SLASH_HOST + "\r\n", (gitprobe.NETWORK, ".git/commondir")),
            ("nt", NT_UNC, (gitprobe.NETWORK, ".git/commondir")),
            ("relative", "../../../common\n", (gitprobe.OK, None)),
            ("absolute", safe_io.to_slash(self.path("common")) + "\n", (gitprobe.OK, None)),
            ("missing", "missing/x\n", (gitprobe.OK, None)),
            ("leading-space", " ../../../common\n", (gitprobe.UNVERIFIED, ".git/commondir")),
            ("empty", "", (gitprobe.UNVERIFIED, ".git/commondir")),
            ("quote", '"../../../common"\n', (gitprobe.UNVERIFIED, ".git/commondir")),
        ]
        for row_id, text, expected in rows:
            with self.subTest(id=row_id):
                git_folder(self.dot_git(), commondir=text)
                self.assertEqual(self.check(), expected)

    def test_commondir_kinds(self):
        git_folder(self.dot_git())
        os.makedirs(os.path.join(self.dot_git(), "commondir"))
        self.assertEqual(self.check(), (gitprobe.UNVERIFIED, ".git/commondir"))
        os.rmdir(os.path.join(self.dot_git(), "commondir"))
        tl.write(os.path.join(self.dot_git(), "commondir"), "../../../common\n")
        git_folder(self.path("common"))
        with mock.patch.object(gitshape, "COMMONDIR_MAX_BYTES", 4):
            self.assertEqual(self.check(), (gitprobe.UNVERIFIED, ".git/commondir"))
        # commondir の先の経路の途中のリンク
        self.assertEqual(self.check(Links({self.path("common"): UNC})), (gitprobe.NETWORK, ".git/commondir"))
        self.assertEqual(self.check(Links({self.path("common"): "x"})), (gitprobe.UNVERIFIED, ".git/commondir"))

    def test_case_variant_name_is_used_in_labels(self):
        variant = os.path.join(self.folder, ".GIT")
        git_folder(variant, commondir=UNC + "\n")
        self.assertEqual(self.check(path=variant), (gitprobe.NETWORK, ".GIT/commondir"))


if __name__ == "__main__":
    unittest.main()
