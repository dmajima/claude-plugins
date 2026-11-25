# B06（tree snapshot）・B30（tree verify）の、作業ツリーの中の入れ子の .git の確かめの試験（LD-106 の (2)・rev-sec-final3 の H2）
# - git の ls-files --others は、未追跡のフォルダの入れ子の .git（gitfile の gitdir の値・.git のフォルダ・.git のリンク）を読み、
#   その先（HEAD・commondir・objects・refs）を開く。B06・B30 は呼ぶ前に作業ツリーを lstat でたどって確かめ、ネットワークの
#   綴りなら TARGET_LINK_NETWORK、確かめられなければ検査不能で終わり、--others を呼ばない
# - 記録する実行器（Deps.git）が呼ばれた git を数える。止まる行では、--others の呼び出しは git を起動せずに空の一覧を返す
#   （直しが壊れていても、入れ子の綴りを git に読ませない）。ほかの呼び出し（rev-parse・ls-files -s）は本物の git
# - ネットワークの綴りは gitfile と commondir の中身にだけ書き、リンクの文字列は tree_guard の lstat と readlink の偽物で見せる。
#   実物のリンクはローカルの先だけ（Windows は junction）。どの行も、lstat・stat・open・listdir・readlink・realpath が
#   ネットワークの綴りのパスで呼ばれたら失敗する偽物の下で回す
# - ローカルの対照: 実際の git が入れ子の gitfile を読む証拠（先が git のフォルダの形なら一覧が「<フォルダ>/」の 1 件になり、
#   commondir の値の途中の部分が無いと git が止まる。後者は 2.41.0.windows.2 で確かめた。失敗の文言は版で違い得るので、終了
#   コードが 0 でないことだけを見る）。submodule の形・ふつうの入れ子のリポジトリ・作業ツリーの中の git worktree は通る
# - 綴りは区切りの文字から組み立てる。ホスト名は予約のドメインだけ。実際のネットワーク・名前解決は使わない
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import contextlib
import os
import stat
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import tree_testlib as tl  # noqa: E402
from core import gitshape, netspell, output, paths, safe_io, window  # noqa: E402
from tree import git_ro, tree_guard  # noqa: E402

B = chr(92)
F = "/"
HOST = "attacker.example"
UNC = B + B + HOST + B + "s"
SLASH_HOST = F + F + HOST + F + "s"
NT_UNC = B + "??" + B + "UNC" + B + HOST + B + "s"
CODE = "TARGET_LINK_NETWORK"
SHOWN = "  確かめられない所: "


def _fold(path):
    return os.path.normcase(os.path.abspath(path))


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
    """lstat がリンクを返したときの形（S_ISLNK が真）"""

    st_mode = stat.S_IFLNK | 0o777
    st_file_attributes = 0
    st_size = 0
    st_mtime_ns = 0


class Followed(AssertionError):
    """リンクの下を一覧・open・stat・realpath した（リンクをたどった）"""


@contextlib.contextmanager
def fake_links(root, spellings):
    """root の下の相対パス（実物は通常のファイルかフォルダ）を、文字列 spellings[rel] のリンクに見せる（tree_guard の lstat と
    readlink の偽物。core/gitprobe にもこの 2 つが渡る）。そのリンクかその下の綴りで os.listdir・os.scandir・os.open・os.stat・
    os.path.realpath が呼ばれたら失敗にする"""
    links = dict((_fold(os.path.join(root, *rel.split("/"))), text) for rel, text in spellings.items())
    calls = []
    original_lstat = tree_guard._lstat
    original_readlink = tree_guard._readlink

    def lstat(path):
        if _fold(path) in links:
            return _LinkStat(), False
        return original_lstat(path)

    def readlink(path):
        key = _fold(path)
        if key in links:
            return links[key]
        return original_readlink(path)

    def guarded(original):
        def fake(*args, **kwargs):
            path = args[0] if args else kwargs.get("path")
            if isinstance(path, (str, bytes, os.PathLike)):
                text = _fold(os.fsdecode(os.fspath(path)))
                for link in links:
                    if text == link or text.startswith(link + os.sep):
                        calls.append(text)
                        raise Followed(text)
            return original(*args, **kwargs)

        return fake

    with contextlib.ExitStack() as stack:
        stack.enter_context(mock.patch.object(tree_guard, "_lstat", lstat))
        stack.enter_context(mock.patch.object(tree_guard, "_readlink", readlink))
        for module, name in ((os, "listdir"), (os, "scandir"), (os, "open"), (os, "stat"), (os.path, "realpath")):
            stack.enter_context(mock.patch.object(module, name, guarded(getattr(module, name))))
        yield calls


def make_dir_link(source, link):
    """ローカルのフォルダへのリンク（Windows は junction、POSIX はシンボリックリンク）。作れなければ False"""
    if os.name == "nt":
        try:
            import _winapi

            _winapi.CreateJunction(source, link)
            return True
        except (OSError, ImportError, AttributeError):
            return False
    try:
        os.symlink(source, link, target_is_directory=True)
        return True
    except (OSError, NotImplementedError):
        return False


def git_folder(path, head="ref: refs/heads/main\n", commondir=None):
    """git の is_git_directory が受ける形のフォルダ（HEAD・objects・refs。commondir は任意）"""
    tl.write(os.path.join(path, "HEAD"), head)
    os.makedirs(os.path.join(path, "objects"), exist_ok=True)
    os.makedirs(os.path.join(path, "refs"), exist_ok=True)
    if commondir is not None:
        tl.write(os.path.join(path, "commondir"), commondir)
    return path


class Recorder(object):
    """Deps.git の実行器。呼ばれた git を記録して試験用の実行器に渡す。refuse_others が真なら、--others の呼び出しは git を
    起動せずに空の一覧を返す（呼ばれたこと自体は試験が失敗にする）"""

    def __init__(self, inner):
        self.inner = inner
        self.refuse_others = True
        self.calls = []

    def __call__(self, argv, cwd):
        self.calls.append(list(argv))
        if self.refuse_others and "--others" in argv:
            return git_ro.RawResult(0, "", "")
        return self.inner(argv, cwd)

    def others(self):
        return [argv for argv in self.calls if "--others" in argv]


class Base(unittest.TestCase):
    def setUp(self):
        self.sb = tl.Sandbox()
        self.recorder = Recorder(self.sb.runner())
        self.deps = self.sb.deps(git=self.recorder)
        self.made = []

    def tearDown(self):
        for link in self.made:
            try:
                if os.name == "nt" and os.path.isdir(link):
                    os.rmdir(link)
                elif os.path.lexists(link):
                    os.unlink(link)
            except OSError:
                pass
        self.sb.close()

    def target(self, name="top", files=None):
        target = self.sb.init_repo(self.sb.path(name), files or {"app.py": "print(1)\n"})
        self.use_target(target)
        self.recorder.calls[:] = []
        return target

    def use_target(self, target):
        real = safe_io.to_slash(safe_io.realpath(target))
        safe_io.ensure_dir(paths.work_dir(self.deps, tl.RUN_ID), paths.roots(self.deps))
        state = window.new_state(tl.RUN_ID, "audit")
        state.update(target_realpath=real, target_key=paths.target_key(real), data_root=safe_io.to_slash(self.sb.base),
                     data_root_kind="home")
        window.save_state(self.deps, tl.RUN_ID, state)

    def snapshot(self, limits=None):
        with forbid_network_fs() as touched:
            env = tree_guard.snapshot_envelope(tl.RUN_ID, deps=self.deps, limits=limits)
        self.assertEqual(touched, [])
        return env

    def verify(self):
        with forbid_network_fs() as touched:
            env = tree_guard.verify_envelope(tl.RUN_ID, deps=self.deps)
        self.assertEqual(touched, [])
        return env

    def record(self, name):
        path = os.path.join(paths.work_dir(self.deps, tl.RUN_ID), name)
        return safe_io.read_json(path, max_bytes=64 * 1024 * 1024)

    def assert_network(self, env, links=(), values=()):
        self.assertEqual((env["exit"], env["ok"], env["stop"]["code"], env["reasons"]), (10, False, CODE, [CODE]), env["display"])
        self.assertEqual(env["data"]["link_network"],
                         {"count": len(links) + len(values), "paths": sorted(links), "git": sorted(values)})
        self.assertEqual((env["data"]["status"], env["data"]["reasons"]), ("unverifiable", ["nested_git_network"]))
        for rel in links:
            self.assertIn("  リンク: " + rel, env["display"])
        for label in values:
            self.assertIn("  git の値: " + label, env["display"])
        self.assertIn("対象の記録: 検査不能（%s）" % tree_guard.REASON_LABELS["nested_git_network"], env["display"])
        self.assertNotIn(HOST, output.render(env))
        self.assertEqual(self.recorder.others(), [])
        self.assertEqual(self.record(tree_guard.BEFORE_NAME)["link_network"]["count"], len(links) + len(values))

    def assert_unverified(self, env, rels):
        self.assertEqual((env["exit"], env["stop"]), (12, None), env["display"])
        self.assertEqual((env["data"]["status"], env["data"]["reasons"]), ("unverifiable", ["nested_git_unverified"]))
        self.assertEqual(env["data"]["detail"], {"count": len(rels), "paths": sorted(rels)})
        self.assertEqual(env["data"]["link_network"]["count"], 0)
        for rel in sorted(rels)[:tree_guard.LINKS_IN_DISPLAY]:
            self.assertIn(SHOWN + rel, env["display"])
        self.assertNotIn(HOST, output.render(env))
        self.assertEqual(self.recorder.others(), [])

    def assert_passes(self, env):
        self.assertEqual((env["exit"], env["data"]["status"], env["data"]["link_network"]["count"]), (0, "ok", 0), env["display"])
        self.assertEqual(len(self.recorder.others()), 1)


class NetworkStops(Base):
    """ネットワークの綴り: B06 は TARGET_LINK_NETWORK で止まり、--others を呼ばない"""

    def test_gitfile_values(self):
        for row_id, value in (("unc", UNC), ("slash-host", SLASH_HOST), ("nt", NT_UNC)):
            with self.subTest(id=row_id):
                target = self.target("top-" + row_id)
                tl.write(os.path.join(target, "vendor", "x", ".git"), "gitdir: " + value + "\n")
                tl.write(os.path.join(target, "vendor", "x", "f.txt"), "f\n")
                self.assert_network(self.snapshot(), values=["vendor/x/.git"])

    def test_relative_gitfile_reaching_net(self):
        # 相対の値は入れ子のフォルダと結んで解く。Windows でない OS では /net に届けば止まり、Windows ではドライブの根より上に
        # 出るので正規の形でない（検査不能）
        target = self.target()
        tl.write(os.path.join(target, "vendor", "x", ".git"), "gitdir: " + "../" * 64 + "net/" + HOST + "/s\n")
        env = self.snapshot()
        if os.name == "nt":
            self.assert_unverified(env, ["vendor/x/.git"])
        else:
            self.assert_network(env, values=["vendor/x/.git"])

    def test_dot_git_folder_commondir(self):
        target = self.target()
        git_folder(os.path.join(target, "vendor", "y", ".git"), commondir=SLASH_HOST + "\n")
        self.assert_network(self.snapshot(), values=["vendor/y/.git/commondir"])

    def test_gitfile_target_commondir(self):
        # gitfile の値の先（対象の外のローカルの git のフォルダ）の commondir
        target = self.target()
        git_folder(self.sb.path("gd"), commondir=UNC + "\n")
        tl.write(os.path.join(target, "vendor", "z", ".git"), "gitdir: ../../../gd\n")
        self.assert_network(self.snapshot(), values=["vendor/z/.git-dir/commondir"])

    def test_dot_git_link(self):
        target = self.target()
        tl.write(os.path.join(target, "vendor", "w", ".git"), "placeholder\n")
        with fake_links(target, {"vendor/w/.git": UNC}) as calls:
            env = self.snapshot()
        self.assertEqual(calls, [])
        self.assert_network(env, links=["vendor/w/.git"])

    def test_links_inside_nested_git_folder(self):
        # git の is_git_directory が触れる所（HEAD・objects・refs・commondir と、commondir の先の objects・refs）のリンク。
        # commondir の相対の値は .git のフォルダが基点（vendor/v/.git から ../../common で vendor/common）
        for name in ("HEAD", "objects", "refs", "commondir"):
            with self.subTest(name=name):
                target = self.target("top-" + name.lower())
                git_folder(os.path.join(target, "vendor", "v", ".git"), commondir="../../common\n")
                git_folder(os.path.join(target, "vendor", "common"))
                with fake_links(target, {"vendor/v/.git/" + name: NT_UNC}) as calls:
                    env = self.snapshot()
                self.assertEqual(calls, [])
                self.assert_network(env, values=["vendor/v/.git/" + name])
        for name in ("objects", "refs"):
            with self.subTest(common=name):
                target = self.target("top-common-" + name)
                git_folder(os.path.join(target, "vendor", "v", ".git"), commondir="../../common\n")
                git_folder(os.path.join(target, "vendor", "common"))
                with fake_links(target, {"vendor/common/" + name: UNC}) as calls:
                    env = self.snapshot()
                self.assertEqual(calls, [])
                self.assert_network(env, values=["vendor/v/.git-common/" + name])

    def test_case_variant_name(self):
        # 綴りの違う名前（.GIT）も .git として確かめる（Windows の既定では git の stat が .GIT も開く）
        target = self.target()
        git_folder(os.path.join(target, "vendor", "u", ".GIT"), commondir=UNC + "\n")
        self.assert_network(self.snapshot(), values=["vendor/u/.GIT/commondir"])

    def test_ignored_folder_is_checked(self):
        # git が無視するフォルダの中も確かめる（止める側に倒す。git の除外の規則をなぞらない）
        target = self.target(files={"app.py": "print(1)\n", ".gitignore": "ignored/\n"})
        tl.write(os.path.join(target, "ignored", "v", ".git"), "gitdir: " + UNC + "\n")
        self.assert_network(self.snapshot(), values=["ignored/v/.git"])

    def test_findings_before_the_limit_are_kept(self):
        # 件数の上限で打ち切っても、それまでに見つけたネットワークの綴りで止める（黙って捨てない）。走査はフォルダごとに中を
        # 数えてから下のフォルダへ名前の順に降りるので、根の 3 件（a・app.py・b）と a/.git の後、b の中で上限を超える
        target = self.target()
        tl.write(os.path.join(target, "a", ".git"), "gitdir: " + UNC + "\n")
        for i in range(5):
            tl.write(os.path.join(target, "b", "z%d.txt" % i), "z\n")
        env = self.snapshot(limits={"worktree_walk": 4})
        self.assertEqual((env["exit"], env["stop"]["code"]), (10, CODE), env["display"])
        self.assertEqual(env["data"]["link_network"], {"count": 1, "paths": [], "git": ["a/.git"]})
        self.assertEqual(env["data"]["reasons"], ["limit_worktree"])
        self.assertIn("対象の記録: 検査不能（%s）。%s" % (tree_guard.REASON_LABELS["limit_worktree"], tree_guard.WALK_HINT),
                      env["display"])
        self.assertEqual(self.recorder.others(), [])


class Unverified(Base):
    """確かめられない: 検査不能（終了コード 12）で、--others を呼ばない"""

    def test_noncanonical_gitfile_values(self):
        rows = (
            ("leading-space", "gitdir:  ../../../gd\n"),
            ("quote", 'gitdir: "../../../gd"\n'),
            ("vertical-tab", "gitdir: ../../../g" + chr(11) + "d\n"),
            ("line-separator", "gitdir: ../../../g" + chr(0x2028) + "d\n"),
        )
        git_folder(self.sb.path("gd"))
        for row_id, text in rows:
            with self.subTest(id=row_id):
                target = self.target("top-" + row_id)
                tl.write(os.path.join(target, "vendor", "x", ".git"), text)
                self.assert_unverified(self.snapshot(), ["vendor/x/.git"])

    def test_local_link_text(self):
        target = self.target()
        tl.write(os.path.join(target, "vendor", "x", ".git"), "placeholder\n")
        with fake_links(target, {"vendor/x/.git": "../../../elsewhere"}) as calls:
            env = self.snapshot()
        self.assertEqual(calls, [])
        self.assert_unverified(env, ["vendor/x/.git"])

    def test_real_local_link(self):
        # 実物のリンク（ローカルの先。Windows は junction、POSIX はシンボリックリンク）。git はたどるので確かめられない
        target = self.target()
        source = git_folder(self.sb.path("real-gd"))
        link = os.path.join(target, "vendor", "x", ".git")
        os.makedirs(os.path.dirname(link))
        if not make_dir_link(source, link):
            self.skipTest("環境: フォルダへのリンクを作れない")
        self.made.append(link)
        self.assert_unverified(self.snapshot(), ["vendor/x/.git"])

    def test_local_link_inside_nested_git_folder(self):
        target = self.target()
        git_folder(os.path.join(target, "vendor", "v", ".git"))
        with fake_links(target, {"vendor/v/.git/HEAD": "refs/heads/main"}) as calls:
            env = self.snapshot()
        self.assertEqual(calls, [])
        self.assert_unverified(env, ["vendor/v/.git/HEAD"])

    def test_commondir_that_is_not_a_file(self):
        target = self.target()
        git_folder(os.path.join(target, "vendor", "v", ".git"))
        os.makedirs(os.path.join(target, "vendor", "v", ".git", "commondir"))
        self.assert_unverified(self.snapshot(), ["vendor/v/.git/commondir"])

    def test_unlistable_folder_and_lstat_failure(self):
        # 一覧できないフォルダの中の .git は、git が引けることがある（検索の権限だけのフォルダ）ので確かめられない
        target = self.target()
        tl.write(os.path.join(target, "vendor", "locked", "f.txt"), "f\n")
        tl.write(os.path.join(target, "vendor", "odd.txt"), "o\n")
        locked = _fold(os.path.join(target, "vendor", "locked"))
        odd = _fold(os.path.join(target, "vendor", "odd.txt"))
        original_listdir = tree_guard._listdir
        original_lstat = tree_guard._lstat

        def listdir(path):
            return ([], True) if _fold(path) == locked else original_listdir(path)

        def lstat(path):
            return (None, True) if _fold(path) == odd else original_lstat(path)

        with mock.patch.object(tree_guard, "_listdir", listdir), mock.patch.object(tree_guard, "_lstat", lstat):
            env = self.snapshot()
        self.assert_unverified(env, ["vendor/locked", "vendor/odd.txt"])

    def test_display_lists_up_to_the_limit(self):
        target = self.target()
        names = ["d%02d" % i for i in range(tree_guard.LINKS_IN_DISPLAY + 2)]
        for name in names:
            tl.write(os.path.join(target, name, ".git"), 'gitdir: "x"\n')
        env = self.snapshot()
        self.assert_unverified(env, [name + "/.git" for name in names])
        listed = [line for line in env["display"] if line.startswith(SHOWN)]
        self.assertEqual(listed, [SHOWN + name + "/.git" for name in names[:tree_guard.LINKS_IN_DISPLAY]])
        self.assertIn("  ほか 2 件", env["display"])


class Passes(Base):
    """git が読んでもネットワークに届かない形は通り、--others を呼ぶ（本物の git）"""

    def setUp(self):
        Base.setUp(self)
        self.recorder.refuse_others = False

    def test_submodule_shape(self):
        # gitfile が上のリポジトリの .git/modules/<名前> を指す（git は sub/ を入れ子のリポジトリとして 1 件で出す）
        target = self.target()
        git_folder(os.path.join(target, ".git", "modules", "sub"))
        tl.write(os.path.join(target, "sub", ".git"), "gitdir: ../.git/modules/sub\n")
        tl.write(os.path.join(target, "sub", "f.txt"), "f\n")
        env = self.snapshot()
        self.assert_passes(env)
        entries = self.record(tree_guard.BEFORE_NAME)["entries"]
        self.assertEqual(entries.get("sub"), ["d"])
        self.assertNotIn("sub/f.txt", entries)

    def test_ordinary_nested_repository(self):
        target = self.target()
        self.sb.init_repo(os.path.join(target, "vendor", "lib"), {"lib.py": "x = 1\n"})
        self.recorder.calls[:] = []
        env = self.snapshot()
        self.assert_passes(env)
        self.assertEqual(self.record(tree_guard.BEFORE_NAME)["entries"].get("vendor/lib"), ["d"])

    def test_worktree_inside_the_target(self):
        # 対象の作業ツリーの中の git worktree（gitfile の絶対パスの値と、commondir の「../..」）
        target = self.target()
        self.sb.git(["worktree", "add", "-q", "-b", "wt-branch", os.path.join(target, "wt")], target)
        self.recorder.calls[:] = []
        self.assert_passes(self.snapshot())

    def test_shapes_git_does_not_follow(self):
        # 先頭が「gitdir: 」でない gitfile・先の無い gitfile（写した worktree など）・HEAD が無効な .git のフォルダ
        rows = (
            ("no-prefix", lambda t: tl.write(os.path.join(t, "a", ".git"), "not a gitfile\n")),
            ("missing-target", lambda t: tl.write(os.path.join(t, "b", ".git"), "gitdir: ../../nowhere/.git/worktrees/b\n")),
            ("head-invalid", lambda t: git_folder(os.path.join(t, "c", ".git"), head="garbage\n", commondir="../missing/x\n")),
        )
        for row_id, make in rows:
            with self.subTest(id=row_id):
                target = self.target("top-" + row_id)
                make(target)
                self.assert_passes(self.snapshot())


class GitReadsNested(Base):
    """ローカルの対照: 実際の git の ls-files --others が入れ子の gitfile を読む証拠"""

    def others_raw(self, target):
        proc = self.sb.git(["ls-files", "-z", "--others", "--exclude-standard"], target, check=False)
        return proc.returncode, [p for p in proc.stdout.split("\0") if p], proc.stderr

    def test_git_follows_the_nested_gitfile(self):
        target = self.target()
        tl.write(os.path.join(target, "vendor", "x", "f.txt"), "f\n")
        tl.write(os.path.join(target, "vendor", "x", ".git"), "gitdir: ../../../gd\n")
        # 値の先が無い間は、git は vendor/x をふつうのフォルダとして一覧する
        code, listed, err = self.others_raw(target)
        self.assertEqual(code, 0, err)
        self.assertIn("vendor/x/f.txt", listed)
        # 先を git のフォルダの形にすると、一覧は vendor/x/ の 1 件になる（git が値の先の HEAD・objects・refs を見た）
        gd = git_folder(self.sb.path("gd"))
        code, listed, err = self.others_raw(target)
        self.assertEqual(code, 0, err)
        self.assertIn("vendor/x/", listed)
        self.assertNotIn("vendor/x/f.txt", listed)
        # commondir の値の途中の部分が無いと、git は realpath の失敗で止まる（2.41.0.windows.2。文言は版で違い得る）
        tl.write(os.path.join(gd, "commondir"), "missing/x\n")
        code, listed, err = self.others_raw(target)
        self.assertNotEqual(code, 0, listed)
        # B06: 確かめはローカルの形を通し（リンクもネットワークの綴りも無い）、git の失敗で検査不能になる
        self.recorder.refuse_others = False
        env = self.snapshot()
        self.assertEqual((env["exit"], env["data"]["reasons"]), (12, ["git_error"]), env["display"])
        self.assertEqual(len(self.recorder.others()), 1)


class Verify(Base):
    """B30（tree verify）も --others の前に確かめる"""

    def test_b30_network_stops_before_others(self):
        target = self.target()
        self.recorder.refuse_others = False
        self.assertEqual(self.snapshot()["exit"], 0)
        self.recorder.refuse_others = True
        self.recorder.calls[:] = []
        tl.write(os.path.join(target, "vendor", "x", ".git"), "gitdir: " + UNC + "\n")
        env = self.verify()
        self.assertEqual((env["exit"], env["data"]["result"], env["data"]["reasons"]), (12, "unverifiable", ["nested_git_network"]),
                         env["display"])
        self.assertEqual(self.recorder.others(), [])
        self.assertNotIn(HOST, output.render(env))
        after = self.record(tree_guard.AFTER_NAME)
        self.assertEqual(after["link_network"], {"count": 1, "paths": [], "git": ["vendor/x/.git"]})

    def test_b30_unverified_lists_paths(self):
        target = self.target()
        self.recorder.refuse_others = False
        self.assertEqual(self.snapshot()["exit"], 0)
        self.recorder.refuse_others = True
        self.recorder.calls[:] = []
        tl.write(os.path.join(target, "vendor", "x", ".git"), "gitdir:  ../gd\n")
        env = self.verify()
        self.assertEqual((env["exit"], env["data"]["result"], env["data"]["reasons"]), (12, "unverifiable", ["nested_git_unverified"]))
        self.assertIn(SHOWN + "vendor/x/.git", env["display"])
        self.assertEqual(self.recorder.others(), [])


class Limit(Base):
    """走査は git が無視するフォルダの中とフォルダも数える。件数の上限は記録の entries（2 万）と別の worktree_walk（50 万。
    LD-106 の (2)）で、本当の歯止めは時間の上限。どちらかを超えたら検査不能で、表示に写しで診断できる旨を添える"""

    B06_LINE = "対象の記録: 検査不能（%s）。終了時の不変の確認は「検査不能」になります。" + tree_guard.WALK_HINT

    def test_default_walk_limit(self):
        self.assertEqual((tree_guard.MAX_WORKTREE_WALK, tree_guard.DEFAULT_LIMITS["worktree_walk"]), (500000, 500000))
        self.assertEqual(tree_guard.DEFAULT_LIMITS["entries"], 20000)

    def test_walk_limit_is_separate_from_entries(self):
        target = self.target(files={"app.py": "print(1)\n", ".gitignore": "build/\n"})
        for i in range(3):
            tl.write(os.path.join(target, "build", "o%d.bin" % i), "x")
        # 走査は根の 3 件（.gitignore・app.py・build。最上位の .git を除く）と build の中の 3 件で 6 件。記録は追跡の 2 件
        env = self.snapshot(limits={"worktree_walk": 5})
        self.assertEqual((env["exit"], env["data"]["reasons"]), (12, ["limit_worktree"]), env["display"])
        self.assertEqual(env["display"][0], self.B06_LINE % tree_guard.REASON_LABELS["limit_worktree"])
        self.assertEqual(env["data"]["detail"], {"stage": "worktree"})
        self.assertEqual(self.recorder.others(), [])
        # 記録の entries の上限（2 件）は走査の件数（6 件）に掛からない
        self.recorder.refuse_others = False
        env = self.snapshot(limits={"worktree_walk": 6, "entries": 2})
        self.assertEqual((env["exit"], env["data"]["status"], env["data"]["entries"]), (0, "ok", 2), env["display"])

    def test_deadline_during_the_walk(self):
        # 時間の上限は 64 件ごとに確かめる。走査の途中で超えると deadline（stage は worktree）で、表示に写しの旨を添える
        target = self.target()
        for i in range(70):
            tl.write(os.path.join(target, "many", "f%02d.txt" % i), "x")
        ticks = iter([0.0] + [1000.0] * 10000)
        self.deps = self.sb.deps(git=self.recorder, monotonic=lambda: next(ticks))
        env = self.snapshot()
        self.assertEqual((env["exit"], env["data"]["reasons"], env["data"]["detail"]), (12, ["deadline"], {"stage": "worktree"}),
                         env["display"])
        self.assertEqual(env["display"][0], self.B06_LINE % tree_guard.REASON_LABELS["deadline"])
        self.assertEqual(self.recorder.others(), [])

    def test_nested_git_folder_is_not_walked(self):
        # git は名前が .git の項目の中へ降りないので、走査もその中を数えない（入れ子のリポジトリの objects を数えない）
        target = self.target()
        nested = self.sb.init_repo(os.path.join(target, "vendor", "lib"), {"lib.py": "x = 1\n"})
        count = sum(len(files) + len(dirs) for _root, dirs, files in os.walk(os.path.join(nested, ".git")))
        self.assertGreater(count, 6)
        self.recorder.refuse_others = False
        self.recorder.calls[:] = []
        # 根の app.py・vendor と、vendor の lib、lib の .git・lib.py（5 件）
        env = self.snapshot(limits={"worktree_walk": 5})
        self.assertEqual((env["exit"], env["data"]["status"]), (0, "ok"), env["display"])


if __name__ == "__main__":
    unittest.main()
