# git を呼ぶ前の .git の値の確かめの試験（LD-96 の (3)。tree/git_ro.py の inspect_metadata と run、B06 の停止）
# - 使い捨てのリポジトリ（tree_testlib.Sandbox）の .git の値を直接書き、ネットワークや装置の場所の綴りなら git を呼ばずに
#   NETWORK_PATH で返る行と、ローカルの値なら git を呼んで OK になる行を回す（呼ばれた git は記録する実行器で数える）
# - どの行も、lstat・stat・open・listdir・readlink・realpath がネットワークの綴りのパスで呼ばれたら失敗する偽物の下で回す
#   （確かめそのものが名前解決・SMB を起こさないこと）
# - git のフォルダの中のリンクは、git_ro の lstat と readlink を偽物に差し替えて見せる（実物のリンクを作らない）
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
from core import netspell, output, paths, safe_io, window  # noqa: E402
from tree import git_ro, tree_guard  # noqa: E402

B = chr(92)
F = "/"
HOST = "attacker.example"
# 設定のファイルに書く綴り（git の設定の書き方。引用の中と外の \\ は 1 つの \ を表す）
CFG_UNC_QUOTED = '"' + B * 4 + HOST + B * 2 + "s" + B * 2 + 'cfg"'
CFG_UNC_ESCAPED = B * 4 + HOST + B * 2 + "s"
CFG_SLASH = F + F + HOST + F + "s" + F + "cfg"
CFG_NT = B * 2 + "??" + B * 2 + "UNC" + B * 2 + HOST
# ファイルにそのまま書く綴り（gitdir の行・commondir・alternates）
RAW_SLASH = F + F + HOST + F + "s" + F + "repo.git"
RAW_NT = B + "??" + B + "UNC" + B + HOST + B + "s"
RAW_UNC = B + B + HOST + B + "s"


class Recorder(object):
    """Deps.git の実行器。呼ばれた git を記録して、試験用の実行器に渡す"""

    def __init__(self, inner):
        self.inner = inner
        self.calls = []

    def __call__(self, argv, cwd):
        self.calls.append((list(argv), cwd))
        return self.inner(argv, cwd)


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


@contextlib.contextmanager
def fake_git_links(spellings):
    """git_ro の lstat と readlink を差し替え、spellings のパス（実物は通常のファイルかフォルダ）をリンクに見せる"""
    links = dict((os.path.normcase(os.path.abspath(path)), text) for path, text in spellings.items())
    original_lstat = git_ro._meta_lstat
    original_readlink = git_ro._meta_readlink

    def lstat(path):
        if os.path.normcase(os.path.abspath(path)) in links:
            return _LinkStat(), False
        return original_lstat(path)

    def readlink(path):
        key = os.path.normcase(os.path.abspath(path))
        return links[key] if key in links else original_readlink(path)

    with mock.patch.object(git_ro, "_meta_lstat", lstat), mock.patch.object(git_ro, "_meta_readlink", readlink):
        yield


class Base(unittest.TestCase):
    def setUp(self):
        self.sb = tl.Sandbox()
        self.repo = self.sb.init_repo(self.sb.path("repo"), {"app.py": "print(1)\n"})
        self.recorder = Recorder(self.sb.runner())
        self.deps = self.sb.deps(git=self.recorder)

    def tearDown(self):
        self.sb.close()

    def git_path(self, *parts):
        return os.path.join(self.repo, ".git", *parts)

    def add_config(self, text):
        tl.append(self.git_path("config"), text)

    def run_toplevel(self, cwd=None):
        with forbid_network_fs() as touched:
            result = git_ro.run("toplevel", cwd=cwd or self.repo, deps=self.deps)
        self.assertEqual(touched, [])
        return result

    def assert_network(self, labels, cwd=None):
        result = self.run_toplevel(cwd)
        self.assertEqual((result.kind, result.code, result.out), (git_ro.NETWORK_PATH, None, ""))
        self.assertEqual(list(result.network), sorted(labels))
        self.assertEqual(self.recorder.calls, [])
        self.assertNotIn(HOST, repr(result.summary()))
        return result

    def assert_passes(self, cwd=None):
        result = self.run_toplevel(cwd)
        self.assertEqual(result.kind, git_ro.OK, (result.code, result.err))
        self.assertEqual(len(self.recorder.calls), 1)
        return result


class ConfigValues(Base):
    """.git/config のすべての値（include.path・includeIf・core.excludesFile・core.attributesFile・core.hooksPath・remote の url）"""

    ROWS = (
        ("include-quoted", "[include]\n\tpath = %s\n" % CFG_UNC_QUOTED),
        ("include-slash", "[include]\n\tpath = %s\n" % CFG_SLASH),
        ("includeif", '[includeIf "gitdir:**"]\n\tpath = %s\n' % CFG_SLASH),
        ("excludes-escaped", "[core]\n\texcludesFile = %s\n" % CFG_UNC_ESCAPED),
        ("attributes", "[core]\n\tattributesFile = %s\n" % CFG_SLASH),
        ("hooks", "[core]\n\thooksPath = %s\n" % CFG_UNC_QUOTED),
        ("remote-url", '[remote "origin"]\n\turl = %s\n' % CFG_UNC_QUOTED),
        ("worktree-nt", "[core]\n\tworktree = %s\n" % CFG_NT),
        ("continuation", "[include]\n\tpath = " + B + "\n" + CFG_SLASH + "\n"),
        ("same-line-header", "[include] path = %s\n" % CFG_SLASH),
        ("no-spaces", "[include]\npath=%s\n" % CFG_SLASH),
        ("crlf", "[include]\r\n\tpath = %s\r\n" % CFG_SLASH),
    )

    def fresh(self):
        """行ごとに新しいリポジトリにする（前の行の一時フォルダは消す）"""
        self.tearDown()
        self.setUp()

    def test_network_values_stop_without_git(self):
        for row_id, text in self.ROWS:
            with self.subTest(id=row_id):
                self.fresh()
                self.add_config(text)
                self.assert_network([".git/config"])

    def test_local_values_pass(self):
        rows = (
            ("hooks-relative", "[core]\n\thooksPath = .githooks\n"),
            ("remote-https", '[remote "origin"]\n\turl = https://example.invalid/x.git\n'),
            ("remote-scp", '[remote "origin"]\n\turl = git@example.invalid:x.git\n'),
            ("excludes-home", "[core]\n\texcludesFile = ~/.gitignore_global\n"),
            ("comment-after-value", "[core]\n\teditor = vim # " + CFG_SLASH + "\n"),
            ("comment-line", "# path = " + CFG_SLASH + "\n; path = " + CFG_SLASH + "\n"),
            ("quoted-space", '[core]\n\teditor = "vim -f"\n'),
        )
        for row_id, text in rows:
            with self.subTest(id=row_id):
                self.fresh()
                self.add_config(text)
                self.assert_passes()

    def test_local_include_chain_is_followed(self):
        # .git/config → ../inc/a.cfg → b.cfg（同じフォルダ）の中のネットワークの値で止まる（ローカルの include を隠れ蓑にさせない）
        tl.write(os.path.join(self.repo, "inc", "a.cfg"), "[include]\n\tpath = b.cfg\n")
        tl.write(os.path.join(self.repo, "inc", "b.cfg"), "[core]\n\thooksPath = %s\n" % CFG_SLASH)
        self.add_config("[include]\n\tpath = ../inc/a.cfg\n")
        self.assert_network([".git/config"])

    def test_include_loop_terminates(self):
        # 循環する include でも確かめは終わり、git に任せる（git 自身が循環を「深さの上限」で止める）
        tl.write(os.path.join(self.repo, "inc", "a.cfg"), "[include]\n\tpath = b.cfg\n")
        tl.write(os.path.join(self.repo, "inc", "b.cfg"), "[include]\n\tpath = a.cfg\n")
        self.add_config("[include]\n\tpath = ../inc/a.cfg\n")
        result = self.run_toplevel()
        self.assertNotIn(result.kind, (git_ro.NETWORK_PATH, git_ro.METADATA_LINK))
        self.assertEqual(len(self.recorder.calls), 1)

    def test_home_include_is_not_followed(self):
        # ~ で始まる include は利用者のホームの設定なので、たどらない（無いファイルなら git は黙って飛ばす）
        self.add_config("[include]\n\tpath = ~/missing-bb-test.cfg\n")
        self.assert_passes()

    def test_includeif_condition_is_not_a_value(self):
        # includeIf の条件（小節）は開かれない文字列なので見ない。path の値がローカルなら通る
        self.add_config('[includeIf "gitdir:' + CFG_SLASH + '"]\n\tpath = ../none.cfg\n')
        self.assert_passes()

    def test_config_worktree(self):
        tl.write(self.git_path("config.worktree"), "[core]\n\thooksPath = %s\n" % CFG_SLASH)
        self.assert_network([".git/config.worktree"])


class GitFile(Base):
    """.git がファイル（gitdir の行）・worktree の commondir"""

    def gitfile_target(self, text):
        target = self.sb.path("gitfile-target")
        tl.write(os.path.join(target, ".git"), text)
        return target

    def test_gitdir_network(self):
        for row_id, value in (("slash", RAW_SLASH), ("nt", RAW_NT), ("unc", RAW_UNC)):
            with self.subTest(id=row_id):
                self.recorder.calls[:] = []
                target = self.gitfile_target("gitdir: %s\n" % value)
                self.assert_network([".git"], cwd=target)

    def test_gitdir_missing_local_passes_to_git(self):
        # ローカルの値は git に任せる（無いフォルダなら git が失敗するだけ）
        target = self.gitfile_target("gitdir: ../nowhere/.git\n")
        result = self.run_toplevel(target)
        self.assertNotIn(result.kind, (git_ro.NETWORK_PATH, git_ro.METADATA_LINK))
        self.assertEqual(len(self.recorder.calls), 1)

    def test_worktree_passes_and_commondir_network_stops(self):
        worktree = self.sb.path("wt")
        self.sb.git(["worktree", "add", "-q", "-b", "wt-branch", worktree], self.repo)
        self.assert_passes(cwd=worktree)
        commondir = self.git_path("worktrees", "wt", "commondir")
        self.assertTrue(os.path.isfile(commondir))
        tl.write(commondir, RAW_SLASH + "\n")
        self.recorder.calls[:] = []
        self.assert_network([".git-dir/commondir"], cwd=worktree)

    def test_worktree_common_config(self):
        # worktree の設定は共有のフォルダ（commondir の先）の config から読まれる
        worktree = self.sb.path("wt")
        self.sb.git(["worktree", "add", "-q", "-b", "wt-branch", worktree], self.repo)
        self.add_config("[core]\n\thooksPath = %s\n" % CFG_SLASH)
        self.assert_network([".git-common/config"], cwd=worktree)


class Alternates(Base):
    """objects/info/alternates の各行（ローカルの先の alternates も 5 段まで）"""

    def alternates(self, root, text):
        tl.write(os.path.join(root, ".git", "objects", "info", "alternates"), text)

    def test_network_lines(self):
        quoted = '"' + B * 2 + B * 2 + HOST + B * 2 + 's"'
        for row_id, line in (("slash", RAW_SLASH), ("nt", RAW_NT), ("quoted", quoted)):
            with self.subTest(id=row_id):
                self.recorder.calls[:] = []
                self.alternates(self.repo, "# comment " + RAW_SLASH + "\n" + line + "\n")
                self.assert_network([".git/objects/info/alternates"])

    def test_local_alternate_and_nested_network(self):
        other = self.sb.init_repo(self.sb.path("other"), {"o.txt": "o\n"})
        self.alternates(self.repo, safe_io.to_slash(os.path.join(other, ".git", "objects")) + "\n")
        self.assert_passes()
        self.alternates(other, RAW_SLASH + "\n")
        self.recorder.calls[:] = []
        self.assert_network([".git/objects/info/alternates"])

    def test_comment_only_passes(self):
        self.alternates(self.repo, "# " + RAW_SLASH + "\n\n")
        self.assert_passes()


class Links(Base):
    """.git と、git のフォルダの中のリンク（git_ro の lstat と readlink の偽物で見せる）"""

    def test_dot_git_link(self):
        dot_git = os.path.join(self.repo, ".git")
        with fake_git_links({dot_git: RAW_UNC}):
            self.assert_network([".git"])
        self.recorder.calls[:] = []
        with fake_git_links({dot_git: safe_io.to_slash(self.sb.path("elsewhere"))}):
            result = self.run_toplevel()
        self.assertEqual((result.kind, self.recorder.calls), (git_ro.METADATA_LINK, []))

    def test_top_level_links(self):
        # 直下のリンク: ネットワークなら止める。ローカル（hooks を共有のフォルダへつなぐ運用など）は止めない
        os.makedirs(self.git_path("hooks"), exist_ok=True)
        with fake_git_links({self.git_path("hooks"): RAW_UNC}):
            self.assert_network([".git/hooks"])
        self.recorder.calls[:] = []
        with fake_git_links({self.git_path("hooks"): "../shared-hooks"}):
            self.assert_passes()

    def test_read_path_links(self):
        # 中身にパスを持つファイル（config）の経路のローカルのリンクは確かめられないので git を呼ばない。持たないファイル
        # （info/exclude・HEAD の ref）のローカルのリンクは止めない
        os.makedirs(self.git_path("info"), exist_ok=True)
        tl.write(self.git_path("info", "exclude"), "# none\n")
        with fake_git_links({self.git_path("config"): "../../config-elsewhere"}):
            result = self.run_toplevel()
        self.assertEqual((result.kind, self.recorder.calls), (git_ro.METADATA_LINK, []))
        with fake_git_links({self.git_path("info", "exclude"): "../../exclude-elsewhere"}):
            self.assert_passes()
        self.recorder.calls[:] = []
        with fake_git_links({self.git_path("info", "exclude"): RAW_UNC}):
            self.assert_network([".git/info/exclude"])
        head_ref = self.git_path("refs", "heads")
        self.recorder.calls[:] = []
        with fake_git_links({head_ref: RAW_UNC}):
            self.assert_network([".git/HEAD"])


class Discovery(Base):
    def test_subfolder_uses_the_repository_above(self):
        sub = os.path.join(self.repo, "sub", "deeper")
        os.makedirs(sub)
        self.add_config("[core]\n\thooksPath = %s\n" % CFG_SLASH)
        self.assert_network([".git/config"], cwd=sub)

    def test_worktree_root_without_git(self):
        # B04 の cwd の確かめ（worktree_root）も git を呼ばない
        self.add_config("[core]\n\thooksPath = %s\n" % CFG_SLASH)
        with forbid_network_fs() as touched:
            kind, root = git_ro.worktree_root(self.repo, deps=self.deps)
        self.assertEqual((kind, root, touched, self.recorder.calls), (git_ro.NETWORK_PATH, None, [], []))


class SnapshotStop(Base):
    """B06: git の値がネットワークの綴りなら git を呼ばずに TARGET_LINK_NETWORK で止める"""

    def use_target(self):
        real = safe_io.to_slash(safe_io.realpath(self.repo))
        safe_io.ensure_dir(paths.work_dir(self.deps, tl.RUN_ID), paths.roots(self.deps))
        state = window.new_state(tl.RUN_ID, "audit")
        state.update(target_realpath=real, target_key=paths.target_key(real), data_root=safe_io.to_slash(self.sb.base),
                     data_root_kind="home")
        window.save_state(self.deps, tl.RUN_ID, state)

    def test_b06_stops_on_git_value(self):
        self.add_config("[include]\n\tpath = %s\n" % CFG_UNC_QUOTED)
        self.use_target()
        with forbid_network_fs() as touched:
            env = tree_guard.snapshot_envelope(tl.RUN_ID, deps=self.deps)
        self.assertEqual(touched, [])
        self.assertEqual(self.recorder.calls, [])
        self.assertEqual((env["exit"], env["stop"]["code"], env["reasons"]), (10, "TARGET_LINK_NETWORK", ["TARGET_LINK_NETWORK"]))
        self.assertEqual(env["data"]["link_network"], {"count": 1, "paths": [], "git": [".git/config"]})
        self.assertEqual((env["data"]["status"], env["data"]["reasons"]), ("unverifiable", ["git_network"]))
        self.assertIn("  git の値: .git/config", env["display"])
        self.assertTrue(env["display"][0].startswith("対象の記録: ネットワークや装置の場所を指す git の値が 1 か所あります"))
        self.assertNotIn(HOST, output.render(env))

    def test_b06_metadata_link_is_unverifiable(self):
        self.use_target()
        with fake_git_links({self.git_path("config"): "../../config-elsewhere"}):
            env = tree_guard.snapshot_envelope(tl.RUN_ID, deps=self.deps)
        self.assertEqual((env["exit"], env["data"]["reasons"], self.recorder.calls), (12, ["git_metadata_link"], []))

    def test_b06_local_values_unchanged(self):
        self.add_config("[core]\n\thooksPath = .githooks\n")
        self.use_target()
        env = tree_guard.snapshot_envelope(tl.RUN_ID, deps=self.deps)
        self.assertEqual((env["exit"], env["data"]["status"]), (0, "ok"), env["display"])
        self.assertGreater(len(self.recorder.calls), 0)


class Parser(unittest.TestCase):
    """設定の読み方（値の解き方）"""

    def test_entries(self):
        text = ('[core]\n\teditor = "vim -f" # comment\n\tbare\n[include] path = a' + B + '\n b\n'
                '[remote "or]igin"]\n\turl = x ; c\n[section.sub]\n\tkey = ' + B + '"q' + B + '"\n')
        entries = git_ro._config_entries(text)
        self.assertEqual([(s, n, d) for s, n, _r, d in entries],
                         [("core", "editor", "vim -f"), ("include", "path", "a b"), ("remote", "url", "x"),
                          ("section", "key", '"q"')])


if __name__ == "__main__":
    unittest.main()
