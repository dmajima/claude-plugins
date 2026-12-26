# B06（tree snapshot）・B30（tree verify）の、作業ツリーの中の入れ子の .git の試験（LD-106 の (2)・LD-107 の (1)。rev-sec-final3 の
# H2・rev-sec-final4 の H-1・M-1）
# - 前の形の git の ls-files --others は、未追跡のフォルダの入れ子の .git（gitfile の gitdir の値・.git のフォルダ・.git のリンク）を
#   読み、その先（HEAD・commondir・objects・refs）を開いた。LD-107 の (1) で B06・B30 は git に作業ツリーをたどらせない（呼ぶのは
#   rev-parse・ls-files -s・check-ignore だけ）。入れ子の .git の確かめ（core/gitprobe）は多層の備えとして残り、ネットワークの
#   綴りなら TARGET_LINK_NETWORK、確かめられなければ検査不能で終わる
# - 記録する実行器（Deps.git）が呼ばれた git（引数と標準入力）を記録する。git に作業ツリーをたどらせる呼び出し（ls-files の
#   --others など・status）は git を起動せずに空の一覧を返し（直しが壊れていても、入れ子の綴りを git に読ませない）、呼ばれた
#   こと自体を失敗にする。ほかの呼び出しは本物の git
# - ネットワークの綴りは gitfile と commondir の中身にだけ書き、リンクの文字列は tree_guard の lstat と readlink の偽物で見せる。
#   実物のリンクはローカルの先だけ（Windows は junction）。どの行も、lstat・stat・open・listdir・readlink・realpath が
#   ネットワークの綴りのパスで呼ばれたら失敗する偽物の下で回す
# - ローカルの対照: 前の形の実際の git が入れ子の .git を読む証拠（gitfile の先が git のフォルダの形なら一覧が「<フォルダ>/」の
#   1 件になり、commondir の値の途中の部分が無いと git が止まる。H-1 の .GIT と core.ignorecase=false、M-1 の junction の先でも
#   同じ。2.41.0.windows.2 で確かめた。失敗の文言は版で違い得るので、終了コードが 0 でないことだけを見る）。同じ配置で B06 は
#   作業ツリーをたどる git を呼ばずに通る
# - 新しい未追跡の一覧は、前の ls-files --others と同じ結果になる（未追跡・無視・追跡・submodule・入れ子のリポジトリ・否定の
#   パターン・無視されたフォルダの下・フォルダだけの規則と同じ名前のファイル。実際の git で突き合わせる）
# - LD-109 の (2)(4): 走査は最初の git の呼び出しより前に動くので、走査が止める行は git を 1 つも呼ばない。走査はフォルダごとに
#   <フォルダ>/.git と <フォルダ>/.gitignore を git と同じ綴りで lstat し直し、畳むのはその lstat が一覧の項目に当たるときだけ（偽物の
#   lstat と、作れる環境ではフォルダごとの大文字小文字の区別の実物で確かめる）
# - 綴りは区切りの文字から組み立てる。ホスト名は予約のドメインだけ。実際のネットワーク・名前解決は使わない
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import contextlib
import os
import stat
import subprocess
import time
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


def _link_stat_for(index):
    """偽物のリンクの lstat（項目ごとに装置と番号を持たせる。LD-109 の (4) の、git と同じ綴りの引き直しでも同じ項目に見えるように）"""
    st = _LinkStat()
    st.st_ino = 900000 + index
    st.st_dev = 4242
    return st


class Followed(AssertionError):
    """リンクの下を一覧・open・stat・realpath した（リンクをたどった）"""


@contextlib.contextmanager
def fake_links(root, spellings):
    """root の下の相対パス（実物は通常のファイルかフォルダ）を、文字列 spellings[rel] のリンクに見せる（tree_guard の lstat と
    readlink の偽物。core/gitprobe にもこの 2 つが渡る）。そのリンクかその下の綴りで os.listdir・os.scandir・os.open・os.stat・
    os.path.realpath が呼ばれたら失敗にする"""
    links = dict((_fold(os.path.join(root, *rel.split("/"))), text) for rel, text in spellings.items())
    stats = dict((key, _link_stat_for(index)) for index, key in enumerate(sorted(links)))
    calls = []
    original_lstat = tree_guard._lstat
    original_readlink = tree_guard._readlink

    def lstat(path):
        key = _fold(path)
        if key in links:
            return stats[key], False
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


# B06・B30 が呼んでよい git の命令（作業ツリーをたどらない）
SAFE_SUBCOMMANDS = frozenset(("rev-parse", "ls-files", "check-ignore"))


def walks_worktree(argv):
    """git に作業ツリーをたどらせる呼び出しか（ls-files の --others などと status）"""
    return ("ls-files" in argv and any(arg in git_ro.LS_FILES_WALK_ARGS for arg in argv)) or "status" in argv


def subcommand(argv):
    return argv[len(git_ro.GLOBAL_FLAGS)] if len(argv) > len(git_ro.GLOBAL_FLAGS) else None


def case_insensitive(folder):
    """folder のファイルシステムが大文字小文字を区別しないか（試しのファイルを作って確かめる）"""
    probe = os.path.join(folder, "CaseProbe.txt")
    tl.write(probe, "x")
    try:
        return os.path.exists(os.path.join(folder, "caseprobe.TXT"))
    finally:
        os.remove(probe)


class Recorder(object):
    """Deps.git の実行器。呼ばれた git（引数と標準入力）を記録して試験用の実行器に渡す。git に作業ツリーをたどらせる呼び出しは、
    git を起動せずに空の一覧を返す（呼ばれたこと自体は試験が失敗にする）"""

    def __init__(self, inner):
        self.inner = inner
        self.calls = []

    def __call__(self, argv, cwd, stdin=None):
        self.calls.append((list(argv), stdin))
        if walks_worktree(argv):
            return git_ro.RawResult(0, "", "")
        if stdin is None:
            return self.inner(argv, cwd)
        return self.inner(argv, cwd, stdin=stdin)

    def walks(self):
        return [argv for argv, _stdin in self.calls if walks_worktree(argv)]

    def ignore_calls(self):
        return [(argv, stdin) for argv, stdin in self.calls if subcommand(argv) == "check-ignore"]

    def subcommands(self):
        return set(subcommand(argv) for argv, _stdin in self.calls)


class Base(unittest.TestCase):
    def setUp(self):
        self.sb = tl.Sandbox()
        self.recorder = Recorder(self.sb.runner())
        self.deps = self.sb.deps(git=self.recorder)
        self.made = []

    def tearDown(self):
        for link in self.made:
            # junction はフォルダの印なので rmdir で外す（ファイルを指す junction も同じ）。シンボリックリンクは unlink
            for remove in (os.rmdir, os.unlink):
                try:
                    remove(link)
                    break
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

    def assert_network(self, env, links=(), values=(), reasons=("nested_git_network",)):
        self.assertEqual((env["exit"], env["ok"], env["stop"]["code"], env["reasons"]), (10, False, CODE, [CODE]), env["display"])
        self.assertEqual(env["data"]["link_network"],
                         {"count": len(links) + len(values), "paths": sorted(links), "git": sorted(values)})
        self.assertEqual((env["data"]["status"], env["data"]["reasons"]), ("unverifiable", list(reasons)))
        for rel in links:
            self.assertIn("  リンク: " + rel, env["display"])
        for label in values:
            self.assertIn("  git の値: " + label, env["display"])
        labels = "・".join(tree_guard.REASON_LABELS[reason] for reason in reasons)
        self.assertIn("対象の記録: 検査不能（%s）" % labels, env["display"])
        self.assertNotIn(HOST, output.render(env))
        self.assert_stopped_before_ignore()
        self.assertEqual(self.record(tree_guard.BEFORE_NAME)["link_network"]["count"], len(links) + len(values))

    def assert_unverified(self, env, rels, reasons=("nested_git_unverified",)):
        self.assertEqual((env["exit"], env["stop"]), (12, None), env["display"])
        self.assertEqual((env["data"]["status"], env["data"]["reasons"]), ("unverifiable", list(reasons)))
        self.assertEqual(env["data"]["detail"], {"count": len(rels), "paths": sorted(rels)})
        self.assertEqual(env["data"]["link_network"]["count"], 0)
        for rel in sorted(rels)[:tree_guard.LINKS_IN_DISPLAY]:
            self.assertIn(SHOWN + rel, env["display"])
        self.assertNotIn(HOST, output.render(env))
        self.assert_stopped_before_ignore()

    def assert_only_safe_commands(self):
        """呼ばれた git が、作業ツリーをたどらない命令（rev-parse・ls-files -s・check-ignore）だけか"""
        self.assertEqual(self.recorder.walks(), [])
        self.assertLessEqual(self.recorder.subcommands(), SAFE_SUBCOMMANDS)
        for argv, _stdin in self.recorder.calls:
            if subcommand(argv) == "ls-files":
                self.assertEqual(argv[len(git_ro.GLOBAL_FLAGS) + 1:], ["-z", "-s"])

    def assert_stopped_before_ignore(self):
        """走査が止めたので、作業ツリーをたどる git も、無視の判定の git も呼ばれていない。LD-109 の (2) で走査は最初の git の
        呼び出しより前に動くので、表の git は 1 つも呼ばれていない"""
        self.assert_only_safe_commands()
        self.assertEqual(self.recorder.ignore_calls(), [])
        self.assertEqual(self.recorder.calls, [])

    def assert_passes(self, env):
        self.assertEqual((env["exit"], env["data"]["status"], env["data"]["link_network"]["count"]), (0, "ok", 0), env["display"])
        self.assert_only_safe_commands()


class NetworkStops(Base):
    """ネットワークの綴り: B06 は TARGET_LINK_NETWORK で止まり、無視の判定の git も呼ばない（多層の備え）"""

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
                # commondir の先の vendor/common は作業ツリーの中なので、走査はそのリンクも作業ツリーのリンクとして判定する
                # （LD-108 の (2)。入れ子の .git の確かめと両方で当たる）
                target = self.target("top-common-" + name)
                git_folder(os.path.join(target, "vendor", "v", ".git"), commondir="../../common\n")
                git_folder(os.path.join(target, "vendor", "common"))
                with fake_links(target, {"vendor/common/" + name: UNC}) as calls:
                    env = self.snapshot()
                self.assertEqual(calls, [])
                self.assert_network(env, links=["vendor/common/" + name], values=["vendor/v/.git-common/" + name],
                                    reasons=("nested_git_network", "worktree_link_network"))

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
        self.assert_stopped_before_ignore()


class Unverified(Base):
    """確かめられない: 検査不能（終了コード 12）で、無視の判定の git も呼ばない（多層の備え）"""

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
    """git が読んでもネットワークに届かない形は通る。呼ぶ git は作業ツリーをたどらない命令だけ（本物の git）"""

    def test_submodule_shape(self):
        # gitfile が上のリポジトリの .git/modules/<名前> を指す（入れ子のリポジトリとして sub の 1 件。中の f.txt は載せない）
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
        # 無視の判定に渡したのは、入れ子のリポジトリのフォルダまで（中のファイルは渡さない）
        sent = b"".join(stdin for _argv, stdin in self.recorder.ignore_calls())
        self.assertIn(b"./vendor/lib\0", sent)
        self.assertNotIn(b"lib.py", sent)

    def test_worktree_inside_the_target(self):
        # 対象の作業ツリーの中の git worktree（gitfile の絶対パスの値と、commondir の「../..」）
        target = self.target()
        self.sb.git(["worktree", "add", "-q", "-b", "wt-branch", os.path.join(target, "wt")], target)
        self.recorder.calls[:] = []
        self.assert_passes(self.snapshot())
        self.assertEqual(self.record(tree_guard.BEFORE_NAME)["entries"].get("wt"), ["d"])

    def test_shapes_git_does_not_follow(self):
        # 先頭が「gitdir: 」でない gitfile・先の無い gitfile（写した worktree など）・HEAD が無効な .git のフォルダ。どれも入れ子の
        # リポジトリとしてフォルダ 1 件になる（前の git の一覧は中のファイルを載せた。記録の形の違いで、安全の判定ではない）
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
    """ローカルの対照: 前の形の実際の git（ls-files --others）は入れ子の .git を読む。同じ配置で、B06 は作業ツリーをたどる git を
    呼ばずに通る（LD-107 の (1)）"""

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
        # B06: git は入れ子の .git を読まない（作業ツリーをたどらない命令だけ）ので、同じ配置で通る
        env = self.snapshot()
        self.assert_passes(env)
        self.assertEqual(self.record(tree_guard.BEFORE_NAME)["entries"].get("vendor/x"), ["d"])

    def test_h1_top_level_case_variant(self):
        # H-1: 最上位の git のフォルダの名前が .GIT で core.ignorecase が偽のとき、前の形の git は .GIT を未追跡のフォルダとして
        # 降り、.GIT/x/.git を読む（真なら降りない）。大文字小文字を区別しないファイルシステムでだけ作れる配置
        if not case_insensitive(self.sb.root):
            self.skipTest("環境: 大文字小文字を区別するファイルシステムでは .GIT を最上位の .git として引けない（Windows で確かめる）")
        target = self.target()
        os.rename(os.path.join(target, ".git"), os.path.join(target, ".GIT"))
        self.assertEqual(sorted(name for name in os.listdir(target) if name.lower() == ".git"), [".GIT"])
        gd = git_folder(self.sb.path("gd"), commondir="missing/x\n")
        tl.write(os.path.join(target, ".GIT", "x", ".git"), "gitdir: " + safe_io.to_slash(gd) + "\n")
        tl.write(os.path.join(target, "new.txt"), "n\n")
        self.sb.git(["config", "core.ignorecase", "true"], target)
        code, listed, err = self.others_raw(target)
        self.assertEqual((code, listed), (0, ["new.txt"]), err)
        self.sb.git(["config", "core.ignorecase", "false"], target)
        code, listed, err = self.others_raw(target)
        self.assertNotEqual(code, 0, listed)
        self.recorder.calls[:] = []
        env = self.snapshot()
        self.assert_passes(env)
        entries = self.record(tree_guard.BEFORE_NAME)["entries"]
        self.assertEqual(sorted(entries), ["app.py", "new.txt"])

    def test_m1_junction_to_a_nested_git(self):
        # M-1: Git for Windows の前の形の git は junction の下へ降り、先の .git を読む。B06 は junction をたどらず、リンク 1 件にする
        if os.name != "nt":
            self.skipTest("環境: junction は Windows だけ（ほかの OS の git はシンボリックリンクの下へ降りない）")
        target = self.target()
        stash = self.sb.path("stash")
        gd = git_folder(self.sb.path("gd"), commondir="missing/x\n")
        tl.write(os.path.join(stash, ".git"), "gitdir: " + safe_io.to_slash(gd) + "\n")
        tl.write(os.path.join(stash, "f.txt"), "f\n")
        link = os.path.join(target, "vendor")
        if not make_dir_link(stash, link):
            self.skipTest("環境: junction を作れない")
        self.made.append(link)
        code, listed, err = self.others_raw(target)
        self.assertNotEqual(code, 0, listed)
        self.recorder.calls[:] = []
        env = self.snapshot()
        self.assert_passes(env)
        entry = self.record(tree_guard.BEFORE_NAME)["entries"]["vendor"]
        self.assertEqual(entry[0], "l")
        self.assertTrue(netspell.local_drive_spelling(entry[1]), entry[1])


class SameAsLsFilesOthers(Base):
    """LD-107 の (1): 新しい未追跡の一覧が、前の git ls-files --others --exclude-standard と同じ結果になる（実際の git で突き合わせ。
    入れ子のリポジトリはフォルダ 1 件で、git が有効なリポジトリとみなす形だけを置く）"""

    IGNORE = "*.log\n!keep.log\nbuild/\nnode_modules/\ndocs/*.tmp\nonlydir/\n/rootonly.txt\n"
    UNTRACKED = ("new.txt", "a.log", "keep.log", "build/new.txt", "build/sub/x.txt", "node_modules/p/index.js", "docs/a.tmp",
                 "docs/b.md", "lib/new.py", "lib/x.log", "onlydir/f.txt", "rootonly.txt", "sub2/rootonly.txt", "deep/a/b/c.txt",
                 "x/onlydir", "space name.txt", "日本語/ファイル.txt")

    def tracked_of(self, target):
        proc = self.sb.git(["ls-files", "-z"], target)
        return set(p for p in proc.stdout.split("\0") if p)

    def test_rows(self):
        target = self.target(files={".gitignore": self.IGNORE, "app.py": "x\n", "lib/util.py": "u\n"})
        # 無視されたフォルダの中の追跡のファイル（git add -f）
        tl.write(os.path.join(target, "build", "tracked.txt"), "t\n")
        self.sb.git(["add", "-f", "build/tracked.txt"], target)
        # submodule（gitlink。中の未追跡のファイルは載らない）
        source = self.sb.init_repo(self.sb.path("sub-source"), {"s.txt": "s\n"})
        self.sb.git(["-c", "protocol.file.allow=always", "submodule", "add", "-q", safe_io.to_slash(source), "mod"], target)
        self.sb.git(["commit", "-q", "-m", "tracked"], target)
        tl.write(os.path.join(target, "mod", "untracked.txt"), "u\n")
        for rel in self.UNTRACKED:
            tl.write(os.path.join(target, *rel.split("/")), "x\n")
        os.makedirs(os.path.join(target, "emptydir"))
        # 入れ子のリポジトリ（無視されないもの・無視されたフォルダの下のもの）
        self.sb.init_repo(os.path.join(target, "vendor", "lib"), {"lib.py": "x = 1\n"})
        self.sb.init_repo(os.path.join(target, "node_modules", "dep"), {"d.js": "x\n"})
        if os.name != "nt":
            try:
                os.symlink("app.py", os.path.join(target, "lnk"))
            except (OSError, NotImplementedError):
                pass
        code, listed, err = self.others_raw(target)
        self.assertEqual(code, 0, err)
        expected = set(path.rstrip("/") for path in listed)
        self.assertIn("vendor/lib", expected)
        self.assertIn("keep.log", expected)
        self.assertNotIn("build/new.txt", expected)
        self.recorder.calls[:] = []
        env = self.snapshot()
        self.assert_passes(env)
        record = self.record(tree_guard.BEFORE_NAME)
        untracked = set(record["entries"]) - self.tracked_of(target)
        self.assertEqual(sorted(untracked), sorted(expected))
        self.assertEqual(record["git"]["untracked_count"], len(expected))

    def others_raw(self, target):
        proc = self.sb.git(["ls-files", "-z", "--others", "--exclude-standard"], target, check=False)
        return proc.returncode, [p for p in proc.stdout.split("\0") if p], proc.stderr

    def blank_lines(self, ignore):
        target = self.target(files={".gitignore": ignore, "app.py": "x\n"})
        for rel in ("docs/b.md", "build/x.txt", "new.txt"):
            tl.write(os.path.join(target, *rel.split("/")), "x\n")
        code, listed, err = self.others_raw(target)
        self.assertEqual((code, sorted(listed)), (0, ["docs/b.md", "new.txt"]), err)
        self.assert_passes(self.snapshot())
        untracked = set(self.record(tree_guard.BEFORE_NAME)["entries"]) - self.tracked_of(target)
        self.assertEqual(sorted(untracked), sorted(listed))

    # 空行（CRLF）か空白だけの行のある .gitignore。git は、末尾に / を付けたフォルダをどれも無視と答えるので、/ を付けずに尋ねる
    def test_blank_crlf_line_does_not_hide_folders(self):
        self.blank_lines(b"build/\r\n\r\n")

    def test_line_of_spaces_does_not_hide_folders(self):
        self.blank_lines(b"build/\n   \n")

    def test_magic_looking_names_are_literal(self):
        # パスの指定の魔法に見える名前（: で始まる）も、頭に ./ を付けて渡すので字句どおりに照らす（全体が止まらない）。
        # Windows はファイル名に : を使えないので、ほかの OS でだけ置く
        if os.name == "nt":
            self.skipTest("環境: Windows はファイル名に : を使えない")
        target = self.target(files={".gitignore": "*.log\n", "app.py": "x\n"})
        for rel in (":(glob)x.log", ":!keep.txt", "a*b.txt"):
            tl.write(os.path.join(target, rel), "x\n")
        code, listed, err = self.others_raw(target)
        self.assertEqual(code, 0, err)
        env = self.snapshot()
        self.assert_passes(env)
        untracked = set(self.record(tree_guard.BEFORE_NAME)["entries"]) - self.tracked_of(target)
        self.assertEqual(sorted(untracked), sorted(path.rstrip("/") for path in listed))


class Verify(Base):
    """B30（tree verify）も同じ（作業ツリーをたどる git を呼ばず、入れ子の .git の確かめで止まる）"""

    def test_b30_network_stops_before_ignore(self):
        target = self.target()
        self.assertEqual(self.snapshot()["exit"], 0)
        self.recorder.calls[:] = []
        tl.write(os.path.join(target, "vendor", "x", ".git"), "gitdir: " + UNC + "\n")
        env = self.verify()
        self.assertEqual((env["exit"], env["data"]["result"], env["data"]["reasons"]), (12, "unverifiable", ["nested_git_network"]),
                         env["display"])
        self.assert_stopped_before_ignore()
        self.assertNotIn(HOST, output.render(env))
        after = self.record(tree_guard.AFTER_NAME)
        self.assertEqual(after["link_network"], {"count": 1, "paths": [], "git": ["vendor/x/.git"]})

    def test_b30_unverified_lists_paths(self):
        target = self.target()
        self.assertEqual(self.snapshot()["exit"], 0)
        self.recorder.calls[:] = []
        tl.write(os.path.join(target, "vendor", "x", ".git"), "gitdir:  ../gd\n")
        env = self.verify()
        self.assertEqual((env["exit"], env["data"]["result"], env["data"]["reasons"]), (12, "unverifiable", ["nested_git_unverified"]))
        self.assertIn(SHOWN + "vendor/x/.git", env["display"])
        self.assert_stopped_before_ignore()

    def test_b30_unchanged_with_the_new_list(self):
        # 事前と事後の記録が同じ一覧の作り方で揃い、変えていなければ差分 0（無視・入れ子のリポジトリ・未追跡を含む）
        target = self.target(files={".gitignore": "*.log\n", "app.py": "x\n"})
        for rel in ("new.txt", "a.log", "deep/d.txt"):
            tl.write(os.path.join(target, *rel.split("/")), "x\n")
        self.sb.init_repo(os.path.join(target, "vendor", "lib"), {"lib.py": "x = 1\n"})
        self.assertEqual(self.snapshot()["exit"], 0)
        self.recorder.calls[:] = []
        env = self.verify()
        self.assertEqual((env["exit"], env["data"]["result"]), (0, "unchanged"), env["display"])
        self.assert_only_safe_commands()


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
        self.assert_stopped_before_ignore()
        # 記録の entries の上限（2 件）は走査の件数（6 件）に掛からない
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
        self.assert_stopped_before_ignore()

    def test_nested_git_folder_is_not_walked(self):
        # git は名前が .git の項目の中へ降りないので、走査もその中を数えない（入れ子のリポジトリの objects を数えない）
        target = self.target()
        nested = self.sb.init_repo(os.path.join(target, "vendor", "lib"), {"lib.py": "x = 1\n"})
        count = sum(len(files) + len(dirs) for _root, dirs, files in os.walk(os.path.join(nested, ".git")))
        self.assertGreater(count, 6)
        self.recorder.calls[:] = []
        # 根の app.py・vendor と、vendor の lib、lib の .git・lib.py（5 件）
        env = self.snapshot(limits={"worktree_walk": 5})
        self.assertEqual((env["exit"], env["data"]["status"]), (0, "ok"), env["display"])


REPLACED = chr(0xFFFD)
B06_UNVERIFIED = "対象の記録: 検査不能（%s）。終了時の不変の確認は「検査不能」になります"


class IgnoreFileStops(Base):
    """LD-108 の (1)（M-2）: 名前が .gitignore に当たる項目がリンク・junction・reparse point か、普通のファイルとフォルダ以外なら、
    無視の判定の git（check-ignore）を呼ばずに止める（git は与えたパスの祖先のフォルダの .gitignore を開き、Git for Windows は
    junction をリンクとして拒まずに開く。FIFO は開いて待つ）"""

    def test_fake_links(self):
        rows = (
            ("local", "docs/.gitignore", "../outside-ignore.txt", False),
            ("root", ".gitignore", "elsewhere", False),
            ("upper-case", "docs/.GITIGNORE", "elsewhere", False),
            ("network", "docs/.gitignore", UNC, True),
        )
        for row_id, rel, text, network in rows:
            with self.subTest(id=row_id):
                target = self.target("top-" + row_id)
                tl.write(os.path.join(target, *rel.split("/")), "*.log\n")
                tl.write(os.path.join(target, "docs", "a.log"), "x\n")
                with fake_links(target, {rel: text}) as calls:
                    env = self.snapshot()
                self.assertEqual(calls, [])
                if network:
                    self.assert_network(env, links=[rel], reasons=("worktree_link_network",))
                else:
                    self.assert_unverified(env, [rel], reasons=("ignore_file_unverified",))

    def test_real_junction_control(self):
        # Windows の実物: docs/.gitignore を、「*.log」を書いた対象の外のファイルへの junction にする。本物の git の check-ignore は
        # それをリンクとして拒まずに開こうとする（2.41.0.windows.2 では、ファイルを指す junction の中身は読めず「unable to access
        # 'docs/.gitignore': Permission denied」と警告した。中身を読めれば ./docs/a.log を無視と答える。どちらも git が junction に
        # 触れた証拠）。同じ配置で、B06 は check-ignore を呼ばずに止まる
        if os.name != "nt":
            self.skipTest("環境: junction は Windows だけ")
        target = self.target()
        outside = self.sb.path("outside-ignore.txt")
        tl.write(outside, "*.log\n")
        tl.write(os.path.join(target, "docs", "a.log"), "x\n")
        link = os.path.join(target, "docs", ".gitignore")
        try:
            import _winapi

            _winapi.CreateJunction(outside, link)
        except (OSError, ImportError, AttributeError):
            self.skipTest("環境: junction を作れない")
        self.made.append(link)
        argv = ["check-ignore", "--no-index", "--stdin", "-z"]
        raw = git_ro._spawn(self.sb.git_exe, argv, target, self.sb.setup_env(), stdin=b"./docs/a.log" + bytes([0]))
        self.assertTrue(raw.data == b"./docs/a.log" + bytes([0]) or "docs/.gitignore" in raw.err, (raw.code, raw.data, raw.err))
        env = self.snapshot()
        self.assert_unverified(env, ["docs/.gitignore"], reasons=("ignore_file_unverified",))

    def test_fifo(self):
        # Linux など: .gitignore が FIFO なら、git は開いて待つ（30 秒の時間切れまで戻らない）。走査が見つけて止める
        if not hasattr(os, "mkfifo"):
            self.skipTest("環境: FIFO を作れない（Windows）")
        target = self.target()
        os.makedirs(os.path.join(target, "docs"))
        os.mkfifo(os.path.join(target, "docs", ".gitignore"))
        tl.write(os.path.join(target, "docs", "a.txt"), "x\n")
        started = time.monotonic()
        env = self.snapshot()
        self.assertLess(time.monotonic() - started, 20)
        self.assert_unverified(env, ["docs/.gitignore"], reasons=("ignore_file_unverified",))

    def test_real_fifo_linked_as_git_and_ignore(self):
        # LD-110 の (4)（I-15）の実物（Linux など）: 1 つの FIFO を vendor/x/.git と vendor/x/.gitignore の 2 つの名前でハードリンク
        # する。走査が 2 つの名前の項目を .gitignore として見つけて止める（git は check-ignore で <フォルダ>/.gitignore を開いて待つ）
        if not hasattr(os, "mkfifo"):
            self.skipTest("環境: FIFO を作れない（Windows）")
        target = self.target()
        folder = os.path.join(target, "vendor", "x")
        os.makedirs(folder)
        os.mkfifo(os.path.join(folder, ".git"))
        try:
            os.link(os.path.join(folder, ".git"), os.path.join(folder, ".gitignore"))
        except OSError:
            self.skipTest("環境: FIFO のハードリンクを作れない")
        tl.write(os.path.join(folder, "f.txt"), "f\n")
        started = time.monotonic()
        env = self.snapshot()
        self.assertLess(time.monotonic() - started, 20)
        self.assert_unverified(env, ["vendor/x/.git", "vendor/x/.gitignore"], reasons=("ignore_file_unverified",))

    def test_plain_gitignore_files_pass(self):
        # 対照: 普通のファイルの .gitignore（根と下のフォルダ）と、.gitignore という名前のフォルダは通る
        target = self.target(files={"app.py": "x\n", ".gitignore": "*.log\n"})
        tl.write(os.path.join(target, "docs", ".gitignore"), "*.tmp\n")
        tl.write(os.path.join(target, "docs", "a.tmp"), "x\n")
        os.makedirs(os.path.join(target, "other", ".gitignore"))
        self.recorder.calls[:] = []
        env = self.snapshot()
        self.assert_passes(env)
        self.assertNotIn("docs/a.tmp", self.record(tree_guard.BEFORE_NAME)["entries"])


class LinksBeforeGit(Base):
    """LD-108 の (2): すべてのリンクの文字列のネットワークの判定を、無視の判定の git を呼ぶ前の走査で行う（git が無視するフォルダと
    入れ子のリポジトリの下を含む）"""

    def test_network_links_anywhere_stop_before_ignore(self):
        rows = (
            ("ignored-folder", {"app.py": "x\n", ".gitignore": "build/\n"}, False, "build/out"),
            ("nested-repository", None, True, "vendor/lib/shared"),
            ("untracked", None, False, "notes/remote"),
        )
        for row_id, files, nested, rel in rows:
            with self.subTest(id=row_id):
                target = self.target("top-" + row_id, files=files)
                if nested:
                    self.sb.init_repo(os.path.join(target, "vendor", "lib"), {"lib.py": "x\n"})
                    self.recorder.calls[:] = []
                tl.write(os.path.join(target, *rel.split("/")), "placeholder\n")
                with fake_links(target, {rel: UNC}) as calls:
                    env = self.snapshot()
                self.assertEqual(calls, [])
                self.assert_network(env, links=[rel], reasons=("worktree_link_network",))


class Unrepresentable(Base):
    """LD-108 の (3)（L-2）: UTF-8 で表せない名前（Linux などの不正なバイト・Windows の対にならないサロゲート）は、終了 1（想定外の
    例外）でなく、理由を持つ検査不能（name_unrepresentable。表示は置き換えを通す）。B06・B30・walk 方式・git のフォルダの記録"""

    def odd_name(self):
        if os.name == "nt":
            return "caf" + chr(0xD800) + ".txt"
        return os.fsdecode(b"caf" + bytes([0xE9]) + b".txt")

    def make(self, folder):
        name = self.odd_name()
        try:
            tl.write(os.path.join(folder, name), "x\n")
        except (OSError, UnicodeError, ValueError):
            self.skipTest("環境: UTF-8 で表せない名前のファイルを作れない")
        return "caf" + REPLACED + ".txt"

    def test_b06_and_b30_untracked(self):
        target = self.target()
        self.assertEqual(self.snapshot()["exit"], 0)
        shown = self.make(target)
        env = self.verify()
        self.assertEqual((env["exit"], env["data"]["result"], env["data"]["reasons"]), (12, "unverifiable", ["name_unrepresentable"]),
                         env["display"])
        self.assertIn(SHOWN + shown, env["display"])
        self.recorder.calls[:] = []
        env = self.snapshot()
        self.assert_unverified(env, [shown], reasons=("name_unrepresentable",))

    def test_tracked(self):
        # 追跡しているファイル（索引の名前は置き換えた綴りで返るので、走査の名前と一致しない）。git が名前を受けられる OS だけ
        if os.name == "nt":
            self.skipTest("環境: Windows の git は対にならないサロゲートの名前を追跡できない")
        target = self.target()
        shown = self.make(target)
        self.sb.git(["add", "-A"], target)
        self.sb.git(["commit", "-q", "-m", "odd"], target)
        self.recorder.calls[:] = []
        env = self.snapshot()
        self.assert_unverified(env, [shown], reasons=("name_unrepresentable",))

    def test_walk_method_and_git_area(self):
        walk = self.sb.path("walk-odd")
        os.makedirs(walk)
        tl.write(os.path.join(walk, "a.txt"), "a\n")
        shown = self.make(walk)
        record = tree_guard.take_snapshot(walk, deps=self.deps)
        self.assertEqual((record["status"], record["reasons"], record["detail"]),
                         ("unverifiable", ["name_unrepresentable"], {"count": 1, "paths": [shown]}))
        target = self.target("git-odd")
        self.make(os.path.join(target, ".git"))
        record = tree_guard.take_snapshot(target, deps=self.deps)
        self.assertEqual((record["status"], record["reasons"], record["detail"]),
                         ("unverifiable", ["name_unrepresentable"], {"count": 1, "paths": [".git/" + shown]}))


class CaseVariantListed(Base):
    """LD-108 の (4)（L-3）: 中へ降りずにフォルダ 1 件に畳むのは、名前がちょうど .git（大文字小文字を区別しないファイルシステムでは
    揃えた .git）の項目を持つフォルダだけ。綴りの違う名前は確かめだけにして中を一覧に載せる（B30 が中の変化を見る）"""

    def variant(self):
        # 区別するファイルシステムでは .GIT（報告の配置）、区別しないファイルシステムでは書式の文字を挟んだ綴り（git の stat は
        # 当たらない。dot_git_name は当たる）
        return ".g" + chr(0x200C) + "it" if case_insensitive(self.sb.root) else ".GIT"

    def test_b30_sees_changes_beside_a_variant(self):
        target = self.target()
        name = self.variant()
        tl.write(os.path.join(target, "sub", name), "")
        tl.write(os.path.join(target, "sub", "a.txt"), "a\n")
        env = self.snapshot()
        self.assert_passes(env)
        entries = self.record(tree_guard.BEFORE_NAME)["entries"]
        self.assertIn("sub/a.txt", entries)
        self.assertIn("sub/" + name, entries)
        tl.append(os.path.join(target, "sub", "a.txt"), "changed\n")
        env = self.verify()
        self.assertEqual((env["exit"], env["data"]["result"]), (12, "changed"), env["display"])
        self.assertIn({"area": "worktree", "path": "sub/a.txt", "change": "modified"}, env["data"]["changes"])

    def test_exact_name_is_still_folded(self):
        # 対照: ちょうど .git（区別しないファイルシステムでは .GIT も）の項目を持つフォルダは 1 件に畳む
        target = self.target()
        names = [".git"] + ([".GIT"] if case_insensitive(self.sb.root) else [])
        for i, name in enumerate(names):
            tl.write(os.path.join(target, "sub%d" % i, name), "")
            tl.write(os.path.join(target, "sub%d" % i, "a.txt"), "a\n")
        self.recorder.calls[:] = []
        env = self.snapshot()
        self.assert_passes(env)
        entries = self.record(tree_guard.BEFORE_NAME)["entries"]
        for i in range(len(names)):
            self.assertEqual(entries.get("sub%d" % i), ["d"])
            self.assertNotIn("sub%d/a.txt" % i, entries)


class ShownInVerify(Base):
    """LD-108 の (6)（I-5）: B30 の差分の行と data の changes のパスは、表示の置き換え（_shown）を通す"""

    def test_changed_name_with_a_direction_control(self):
        target = self.target()
        name = "a" + chr(0x202E) + "txt.exe"
        tl.write(os.path.join(target, name), "x\n")
        self.assertEqual(self.snapshot()["exit"], 0)
        tl.append(os.path.join(target, name), "y\n")
        env = self.verify()
        shown = "a" + REPLACED + "txt.exe"
        self.assertEqual((env["exit"], env["data"]["result"]), (12, "changed"), env["display"])
        self.assertIn("  変更: " + shown, env["display"])
        self.assertIn({"area": "worktree", "path": shown, "change": "modified"}, env["data"]["changes"])
        self.assertNotIn(chr(0x202E), output.render(env))


class IgnoreInputLimit(Base):
    """LD-108 の (8)（I-7）: 無視の判定の git に渡す量が上限を超えたら、git を呼ばずに検査不能（表示に写しの旨を添える）"""

    def test_limit(self):
        target = self.target()
        for i in range(5):
            tl.write(os.path.join(target, "u%d.txt" % i), "x\n")
        with mock.patch.object(tree_guard, "IGNORE_INPUT_LIMIT", 10):
            env = self.snapshot()
        self.assertEqual((env["exit"], env["data"]["reasons"], env["data"]["detail"]), (12, ["limit_ignore_input"], {"stage": "worktree"}),
                         env["display"])
        self.assertEqual(env["display"][0], B06_UNVERIFIED % tree_guard.REASON_LABELS["limit_ignore_input"] + "。" + tree_guard.WALK_HINT)
        self.assertEqual(self.recorder.ignore_calls(), [])
        self.assertEqual(tree_guard.IGNORE_INPUT_LIMIT, 32 * 1024 * 1024)


class _IdLinkStat(object):
    """lstat がリンクを返したときの形で、装置と番号を持つもの（引き直しの lstat と同じ項目に見せる）"""

    st_mode = stat.S_IFLNK | 0o777
    st_file_attributes = 0
    st_size = 0
    st_mtime_ns = 0
    st_ino = 424242
    st_dev = 4242


class _IdFifoStat(object):
    """lstat が FIFO を返したときの形で、装置と番号を持つもの（2 つの名前で同じ項目に見せる。LD-110 の (4)）"""

    st_mode = stat.S_IFIFO | 0o644
    st_file_attributes = 0
    st_size = 0
    st_mtime_ns = 0
    st_ino = 434343
    st_dev = 4242


class LstatLookup(Base):
    """LD-109 の (4)（I-13）: 走査はフォルダごとに <フォルダ>/.git と <フォルダ>/.gitignore を git と同じ綴りで lstat し直す。畳むのは、
    その lstat が一覧の項目と同じ項目（装置と番号）のときだけ。名前の照合では当たらない名前も、lstat が .git・.gitignore として返せば
    確かめる（細工した NTFS の大文字小文字の表など）。逆に名前の照合に当たっても lstat が当たらなければ畳まない（フォルダごとの
    大文字小文字の区別）。.gitignore の名前の照合は止める側の備えとして残る"""

    @staticmethod
    def exact(path):
        """綴りのまま比べる鍵（大文字小文字を揃えない。<フォルダ>/.git と <フォルダ>/.GIT を分ける）"""
        return os.path.normpath(os.path.abspath(path))

    @contextlib.contextmanager
    def lookup_as(self, mapping):
        """tree_guard の lstat を差し替え、mapping のパス（<フォルダ>/.git など。綴りのまま比べる）を引くと、別の項目の lstat を返す
        （None なら無いことにする）"""
        table = dict((self.exact(path), other) for path, other in mapping.items())
        original = tree_guard._lstat

        def lstat(path):
            key = self.exact(path)
            if key in table:
                other = table[key]
                return (None, False) if other is None else original(other)
            return original(path)

        with mock.patch.object(tree_guard, "_lstat", lstat):
            yield

    @contextlib.contextmanager
    def link_seen_as_ignore(self, folder, name, text):
        """folder/name（実物は通常のファイル）をリンクに見せ、folder/.gitignore の lstat も同じ項目として返す"""
        keys = (self.exact(os.path.join(folder, name)), self.exact(os.path.join(folder, ".gitignore")))
        original_lstat = tree_guard._lstat
        original_readlink = tree_guard._readlink
        fake = _IdLinkStat()

        def lstat(path):
            return (fake, False) if self.exact(path) in keys else original_lstat(path)

        def readlink(path):
            return text if self.exact(path) in keys else original_readlink(path)

        with mock.patch.object(tree_guard, "_lstat", lstat), mock.patch.object(tree_guard, "_readlink", readlink):
            yield

    def test_lookup_finds_a_git_name_the_matching_misses(self):
        # <フォルダ>/.git の lstat が、名前の照合では当たらない項目（gitdata）を返す形。その項目を入れ子の .git として確かめ（値が
        # ネットワークの綴りなら止める）、ローカルなら畳む（前は名前の照合だけで決めたので、確かめも畳みもしなかった）
        git_folder(self.sb.path("gd"))
        for row_id, value in (("network", "gitdir: " + UNC + "\n"), ("local", "gitdir: ../../../gd\n")):
            with self.subTest(id=row_id):
                target = self.target("top-lookup-" + row_id)
                folder = os.path.join(target, "vendor", "x")
                tl.write(os.path.join(folder, "gitdata"), value)
                tl.write(os.path.join(folder, "f.txt"), "f\n")
                with self.lookup_as({os.path.join(folder, ".git"): os.path.join(folder, "gitdata")}):
                    env = self.snapshot()
                if row_id == "network":
                    self.assert_network(env, values=["vendor/x/gitdata"])
                else:
                    self.assert_passes(env)
                    entries = self.record(tree_guard.BEFORE_NAME)["entries"]
                    self.assertEqual(entries.get("vendor/x"), ["d"])
                    self.assertNotIn("vendor/x/f.txt", entries)
                    self.assertNotIn("vendor/x/gitdata", entries)

    def test_lookup_without_a_listed_item_is_checked(self):
        # lstat が当たったのに、一覧の項目のどれとも同じ項目でない（一覧の後に置かれた・番号を持たないファイルシステム）ときも、git が
        # 引く <フォルダ>/.git として確かめる（畳まない）。一覧から .git を抜く偽物で、一覧の後に置かれた形を見せる
        target = self.target()
        folder = os.path.join(target, "vendor", "x")
        tl.write(os.path.join(folder, ".git"), "gitdir: " + UNC + "\n")
        tl.write(os.path.join(folder, "f.txt"), "f\n")
        original = tree_guard._listdir

        def listdir(path):
            names, failed = original(path)
            if self.exact(path) == self.exact(folder):
                names = [name for name in names if name != ".git"]
            return names, failed

        with mock.patch.object(tree_guard, "_listdir", listdir):
            env = self.snapshot()
        self.assert_network(env, values=["vendor/x/.git"])

    def test_lookup_finds_an_ignore_name_the_matching_misses(self):
        # <フォルダ>/.gitignore の lstat が、名前の照合では当たらない項目（ignorefile。リンクに見せる）を返す形で、無視の判定の git を
        # 呼ばずに止まる（前は名前の照合だけで決めたので、ふつうのリンクとして通した）
        for row_id, text, network in (("local", "elsewhere", False), ("network", UNC, True)):
            with self.subTest(id=row_id):
                target = self.target("top-ignore-" + row_id)
                folder = os.path.join(target, "docs")
                tl.write(os.path.join(folder, "ignorefile"), "*.log\n")
                tl.write(os.path.join(folder, "a.log"), "x\n")
                with self.link_seen_as_ignore(folder, "ignorefile", text):
                    env = self.snapshot()
                if network:
                    self.assert_network(env, links=["docs/ignorefile"], reasons=("worktree_link_network",))
                else:
                    self.assert_unverified(env, ["docs/ignorefile"], reasons=("ignore_file_unverified",))

    def test_name_match_without_lookup_is_not_folded(self):
        # フォルダごとに大文字小文字を区別する設定（NTFS のフォルダの印・ext4 の casefold）の形: sub/.GIT はあるが、git と同じ綴りの
        # lstat("sub/.git") は当たらない。git は sub を入れ子のリポジトリとみなさずに中を一覧するので、走査も畳まずに中を載せる
        # （前は根で大文字小文字を区別しないと分かると畳んだので、B30 が sub/a.txt の変化を見なかった）
        target = self.target()
        sub = os.path.join(target, "sub")
        tl.write(os.path.join(sub, ".GIT"), "")
        tl.write(os.path.join(sub, "a.txt"), "a\n")
        with self.lookup_as({os.path.join(sub, ".git"): None}):
            env = self.snapshot()
            self.assert_passes(env)
            entries = self.record(tree_guard.BEFORE_NAME)["entries"]
            self.assertIn("sub/a.txt", entries)
            self.assertIn("sub/.GIT", entries)
            tl.append(os.path.join(sub, "a.txt"), "changed\n")
            env = self.verify()
        self.assertEqual((env["exit"], env["data"]["result"]), (12, "changed"), env["display"])
        self.assertIn({"area": "worktree", "path": "sub/a.txt", "change": "modified"}, env["data"]["changes"])

    def test_same_item_as_git_and_ignore(self):
        # LD-110 の (4)（I-15）: <フォルダ>/.git と <フォルダ>/.gitignore の引き直しが同じ FIFO の項目を返す形（FIFO を 2 つの名前で
        # ハードリンクした形を偽物の lstat で見せる。どの OS でも回る）。.git の項目として畳んでも、2 つの名前の項目をどちらも
        # .gitignore として確かめ、無視の判定の git を呼ばずに止まる（前は .git の枝が先で、.gitignore の確かめを飛ばした）
        target = self.target()
        folder = os.path.join(target, "vendor", "x")
        for name in (".git", ".gitignore"):
            tl.write(os.path.join(folder, name), "")
        tl.write(os.path.join(folder, "f.txt"), "f\n")
        keys = set(self.exact(os.path.join(folder, name)) for name in (".git", ".gitignore"))
        original = tree_guard._lstat
        fake = _IdFifoStat()

        def lstat(path):
            return (fake, False) if self.exact(path) in keys else original(path)

        with mock.patch.object(tree_guard, "_lstat", lstat):
            env = self.snapshot()
        self.assert_unverified(env, ["vendor/x/.git", "vendor/x/.gitignore"], reasons=("ignore_file_unverified",))

    def test_ignore_name_match_still_stops(self):
        # 名前の照合に当たっても <フォルダ>/.gitignore の lstat が当たらない形でも、名前の照合は止める側の備えとして残る
        target = self.target()
        tl.write(os.path.join(target, "docs", ".GITIGNORE"), "*.log\n")
        with fake_links(target, {"docs/.GITIGNORE": "elsewhere"}) as calls, \
                self.lookup_as({os.path.join(target, "docs", ".gitignore"): None}):
            env = self.snapshot()
        self.assertEqual(calls, [])
        self.assert_unverified(env, ["docs/.GITIGNORE"], reasons=("ignore_file_unverified",))

    def test_real_case_sensitive_folder(self):
        # 作れる環境での実物: Windows のフォルダごとの大文字小文字の区別（fsutil の setCaseSensitiveInfo）。根は区別しない
        if os.name != "nt":
            self.skipTest("環境: フォルダごとの大文字小文字の区別は Windows の fsutil で作る（Linux の casefold は作れない環境が多い）")
        if not case_insensitive(self.sb.root):
            self.skipTest("環境: 根が大文字小文字を区別する")
        target = self.target()
        sub = os.path.join(target, "sub")
        os.makedirs(sub)
        try:
            proc = subprocess.run(["fsutil.exe", "file", "setCaseSensitiveInfo", sub, "enable"], stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", errors="replace", timeout=60)
        except (OSError, subprocess.TimeoutExpired):
            proc = None
        if proc is None or proc.returncode != 0:
            self.skipTest("環境: フォルダごとの大文字小文字の区別を設定できない")
        tl.write(os.path.join(sub, ".GIT"), "")
        tl.write(os.path.join(sub, "a.txt"), "a\n")
        if os.path.exists(os.path.join(sub, ".git")):
            self.skipTest("環境: フォルダごとの大文字小文字の区別が効いていない")
        env = self.snapshot()
        self.assert_passes(env)
        entries = self.record(tree_guard.BEFORE_NAME)["entries"]
        self.assertIn("sub/a.txt", entries)
        self.assertIn("sub/.GIT", entries)
        tl.append(os.path.join(sub, "a.txt"), "changed\n")
        env = self.verify()
        self.assertEqual((env["exit"], env["data"]["result"]), (12, "changed"), env["display"])
        self.assertIn({"area": "worktree", "path": "sub/a.txt", "change": "modified"}, env["data"]["changes"])


class ShownAlignment(unittest.TestCase):
    """LD-107 の (2): 表示の置き換え（tree_guard._shown）は、git_ro.has_control_characters が当てる文字（制御文字・行と段落の
    区切り・方向の制御）とサロゲートを U+FFFD にし、ほかは変えない"""

    def test_rows(self):
        replaced = chr(0xFFFD)
        for code in list(range(0, 0x3000)) + [0xFEFF, 0xFFFC]:
            ch = chr(code)
            with self.subTest(code=hex(code)):
                self.assertEqual(tree_guard._shown(ch) == replaced, git_ro.has_control_characters(ch))
        for code in (0x061C, 0x200E, 0x200F, 0x202A, 0x202E, 0x2066, 0x2069, 0x2028, 0x2029, 0x85, 0x1B, 0xD800, 0xDFFF):
            with self.subTest(replaced=hex(code)):
                self.assertEqual(tree_guard._shown("a" + chr(code) + "b"), "a" + replaced + "b")
        self.assertEqual(tree_guard._shown("docs/日本"), "docs/日本")


if __name__ == "__main__":
    unittest.main()
