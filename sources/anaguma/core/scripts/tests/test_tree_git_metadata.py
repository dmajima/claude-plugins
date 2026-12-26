# git を呼ぶ前の .git の値の確かめの試験（LD-96 の (3)・LD-97・LD-99・LD-106。tree/git_ro.py の inspect_metadata と run、B06 の停止）
# - LD-106: 設定の鍵の形（小節の制御文字）・不正な UTF-8・部分 clone の鍵・url.<base>.insteadOf の base・.git の remotes と
#   branches・extensions.refStorage・天井を付けられない根・Windows でない OS の検索と読み取りの権限
# - 使い捨てのリポジトリ（tree_testlib.Sandbox）の .git の値を直接書き、ネットワークや装置の場所の綴りなら git を呼ばずに
#   NETWORK_PATH で返る行と、ローカルの値なら git を呼んで OK になる行を回す（呼ばれた git は記録する実行器で数える）
# - 対象の設定は git_ro が本物の git（git config --file --no-includes --null --list。作業用の空のフォルダで呼ぶ）に解かせる。
#   記録する実行器が数えるのは表の呼び出しだけ
# - どの行も、lstat・stat・open・listdir・readlink・realpath がネットワークの綴りのパスで呼ばれたら失敗する偽物の下で回す
#   （確かめそのものが名前解決・SMB を起こさないこと）
# - git のフォルダの中のリンクは、git_ro の lstat と readlink を偽物に差し替えて見せる（実物のリンクを作らない）
# - 綴りは区切りの文字から組み立てる。ホスト名は予約のドメインだけ。実際のネットワーク・名前解決は使わない
# - git_ro の確かめは Deps のホーム側の基点の下に作業用のフォルダを作るので、inspect_metadata にも必ず試験の Deps を渡す
# - LD-109 の (6)(9): git のフォルダの中の、UTF-8 で表せない名前の項目（ネットワークの綴りのリンクの偽物でも）と、フォルダとふつうの
#   ファイルのほかの種類（FIFO など。偽物の lstat と、Windows でない OS の実物）は、git を呼ばずに細目つきで止まる
# - LD-110 の (6): git のフォルダの直下の fsmonitor--daemon.ipc が Unix のソケットのときだけ通す（偽物の lstat と、Windows でない
#   OS の実物）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import contextlib
import os
import stat
import time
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


def odd_name():
    """UTF-8 で表せない名前（Windows は対にならないサロゲート、ほかの OS は不正なバイト。LD-109 の (6)）"""
    return "caf" + chr(0xD800) if os.name == "nt" else os.fsdecode(b"caf" + bytes([0xE9]))


def make_odd(case, folder):
    """folder に表せない名前のふつうのファイルを置き、そのパスを返す（作れない環境では未実施）"""
    path = os.path.join(folder, odd_name())
    try:
        tl.write(path, "x\n")
    except (OSError, UnicodeError, ValueError):
        case.skipTest("環境: UTF-8 で表せない名前のファイルを作れない")
    return path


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

    def assert_refused(self, detail, cwd=None):
        """git を呼ばずに METADATA_LINK（細目 detail）で返る"""
        result = self.run_toplevel(cwd)
        self.assertEqual((result.kind, result.detail, result.code, self.recorder.calls), (git_ro.METADATA_LINK, detail, None, []))
        return result

    def inspect(self, cwd):
        return git_ro.inspect_metadata(cwd, self.deps)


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
        # 前の行の excludes-home（core.excludesFile = ~/.gitignore_global を通す）は LD-102 の (2) と合わないので
        # test_path_settings_are_refused へ移した
        rows = (
            ("hooks-relative", "[core]\n\thooksPath = .githooks\n"),
            ("remote-https", '[remote "origin"]\n\turl = https://example.invalid/x.git\n'),
            ("remote-scp", '[remote "origin"]\n\turl = git@example.invalid:x.git\n'),
            ("comment-after-value", "[core]\n\teditor = vim # " + CFG_SLASH + "\n"),
            ("comment-line", "# path = " + CFG_SLASH + "\n; path = " + CFG_SLASH + "\n"),
            ("quoted-space", '[core]\n\teditor = "vim -f"\n'),
        )
        for row_id, text in rows:
            with self.subTest(id=row_id):
                self.fresh()
                self.add_config(text)
                self.assert_passes()

    def test_includes_are_not_followed(self):
        # LD-99 の (1): include.path・includeIf の path の鍵が 1 つでもあれば、たどらずに git を呼ばない（ローカルの include・
        # ~ で始まる include〔N3〕・引用の中の先頭の空白と末尾の U+3000〔N1〕も同じ。include の先のファイルを読まない）。
        # 前の期待（ローカルの include をたどって中を確かめ、~ の include と includeIf の条件は通す）は LD-99 の (1) と合わない
        rows = (
            ("local", "[include]\n\tpath = ../inc/a.cfg\n"),
            ("home", "[include]\n\tpath = ~/missing-bb-test.cfg\n"),
            ("includeif", '[includeIf "gitdir:' + CFG_SLASH + '"]\n\tpath = ../inc/a.cfg\n'),
            ("upper-case", "[INCLUDE]\nPATH = ../inc/a.cfg\n"),
            ("quoted-space", '[include]\n\tpath = " a.cfg"\n'),
            ("ideographic-space", "[include]\n\tpath = a.cfg" + chr(0x3000) + "\n"),
            ("no-value", "[include]\n\tpath\n"),
        )
        for row_id, text in rows:
            with self.subTest(id=row_id):
                self.fresh()
                included = os.path.join(self.repo, "inc", "a.cfg")
                tl.write(included, "[include]\n\tpath = a.cfg\n")
                self.add_config(text)
                with record_reads() as reads:
                    self.assert_refused(git_ro.DETAIL_INCLUDE)
                self.assertNotIn(os.path.normcase(os.path.abspath(included)), reads)

    def test_include_network_value_is_network(self):
        # include の値そのものがネットワークの綴りなら、include の細目より先に NETWORK_PATH（B06 は TARGET_LINK_NETWORK で止める）
        self.add_config("[include]\n\tpath = %s\n" % CFG_SLASH)
        self.assert_network([".git/config"])

    def test_values_are_read_by_git(self):
        # LD-99 の (1): 値は git が解いたもので判定する（自前の解き方で判定しない）。git の読み方でだけ現れる綴りも当たる
        # （行の継ぎ・引用の中の逃がし・節の見出しと同じ行の変数・大文字の鍵）
        rows = (
            ("escaped-in-quotes", '[core]\n\thooksPath = "' + B * 4 + HOST + B * 2 + 's"\n'),
            ("continuation-inside-quotes", '[core]\n\thooksPath = "' + B + "\n" + CFG_SLASH + '"\n'),
            ("upper-key", "[CORE]\n\tHOOKSPATH = %s\n" % CFG_SLASH),
        )
        for row_id, text in rows:
            with self.subTest(id=row_id):
                self.fresh()
                self.add_config(text)
                self.assert_network([".git/config"])

    def test_relative_value_reaching_net(self):
        # 相対の設定の値は、根・git のフォルダと結んで字句どおりに解いた経路でも /net を見る（Windows でない OS。Windows では
        # /net を見ないのでローカルの値として通る）。core.excludesFile は LD-102 の (2) で鍵だけで止まるので core.hooksPath で確かめる
        self.add_config("[core]\n\thooksPath = " + "../" * 40 + "net/" + HOST + "/x\n")
        if os.name == "nt":
            self.assert_passes()
        else:
            self.assert_network([".git/config"])

    def test_path_settings_are_refused(self):
        # LD-102 の (2): 対象の設定（config・config.worktree）に core.excludesFile・core.attributesFile があれば、値によらず git を
        # 呼ばない（git がパスとして開き、その先のリンクをたどり得るため。~ で始まる値・大文字の鍵も同じ）
        rows = (
            ("excludes-home", "config", "[core]\n\texcludesFile = ~/.gitignore_global\n"),
            ("excludes-relative", "config", "[core]\n\texcludesFile = .bb-excludes\n"),
            ("attributes", "config", "[core]\n\tattributesFile = .bb-attributes\n"),
            ("upper-key", "config", "[CORE]\n\tEXCLUDESFILE = x\n"),
            ("config-worktree", "config.worktree", "[core]\n\tattributesFile = x\n"),
        )
        for row_id, name, text in rows:
            with self.subTest(id=row_id):
                self.fresh()
                if name == "config":
                    self.add_config(text)
                else:
                    tl.write(self.git_path(name), text)
                self.assert_refused(git_ro.DETAIL_PATH_SETTING)

    def worktree_value(self, row_id):
        """行の core.worktree の値（行ごとの新しいリポジトリの根から作る）"""
        root_slash = safe_io.to_slash(self.repo)
        return {
            "parent-of-git-dir": "..",
            "absolute-root": root_slash,
            "absolute-root-other-case": root_slash.upper(),
            "elsewhere": safe_io.to_slash(self.sb.path("elsewhere")),
            "exits-the-root": "../../" + os.path.basename(self.repo),
            "trailing-separator": "../",
            "dot-part": "../.",
            "inner-dotdot": root_slash + "/sub/..",
            "empty": "",
            "sub-folder": "../sub",
        }[row_id]

    def test_worktree_setting(self):
        # LD-102 の (1): core.worktree は、字句どおりに解いた綴りが確かめた根と同じときだけ受ける（ファイルシステムに触れない。
        # 相対の値の先頭の .. で出るフォルダは、探索の中でリンクでないと確かめたものに限る。exits-the-root は根を出て戻る形で、
        # 根そのものはリンクでないと確かめていないので受けない）。通る行は実際の git がその設定で動く。
        # LD-106 の (6): 比べは綴りの完全一致（大文字小文字も揃えない）。前の期待（Windows では absolute-root-other-case を通す）は
        # (6) と合わない（大文字小文字を区別するフォルダでは別のフォルダを作業ツリーにし得る）ので、どの OS でも拒む
        passes = ["parent-of-git-dir", "absolute-root"]
        refused = ["absolute-root-other-case", "elsewhere", "exits-the-root", "trailing-separator", "dot-part", "inner-dotdot", "empty",
                   "sub-folder"]
        for row_id in passes + refused:
            with self.subTest(id=row_id):
                self.fresh()
                os.makedirs(self.sb.path("elsewhere"), exist_ok=True)
                os.makedirs(os.path.join(self.repo, "sub"), exist_ok=True)
                self.add_config("[core]\n\tworktree = %s\n" % self.worktree_value(row_id))
                if row_id in passes:
                    self.assert_passes()
                else:
                    self.assert_refused(git_ro.DETAIL_WORKTREE)
        for row_id, text in (("no-value", "[core]\n\tworktree\n"),
                             ("second-value-differs", "[core]\n\tworktree = ..\n\tworktree = ../sub\n")):
            # 値の無い鍵・2 度目の値が違う鍵（git は後の値を使う）も受けない。config.worktree の鍵も同じ
            with self.subTest(id=row_id):
                self.fresh()
                tl.write(self.git_path("config.worktree"), text)
                self.assert_refused(git_ro.DETAIL_WORKTREE)

    def test_unparsable_config_is_unverified(self):
        # git が読めない設定（形の誤り）は確かめられないとして git を呼ばない
        self.add_config("[core\n\tbare = false\n")
        self.assert_refused(git_ro.DETAIL_CONFIG)

    def test_large_config_is_not_read(self):
        # 大きすぎる設定は git に読ませずに確かめられないとする（LD-99 の (1)）
        with mock.patch.object(git_ro, "META_MAX_BYTES", 16):
            self.assert_refused(git_ro.DETAIL_LIMIT)

    def test_config_worktree(self):
        tl.write(self.git_path("config.worktree"), "[core]\n\thooksPath = %s\n" % CFG_SLASH)
        self.assert_network([".git/config.worktree"])

    def test_key_shape(self):
        # LD-106 の (1): 鍵は「節の名前＋任意の小節（制御文字を含まない）＋変数の名前」の形に限る。小節の CR（git は CRLF だけを
        # LF に変えるので鍵に残る）・TAB・U+0085 は include の鍵や値を隠すのに使えるので、値がローカルでも git を呼ばない
        cr = chr(13)
        rows = (
            ("cr-includeif", '[includeIf "onbranch:[' + cr + 'm]ain"]\n\tpath = bb-mark.cfg\n'),
            ("cr-remote", '[remote "o' + cr + 'rigin"]\n\turl = bb-url-marker\n'),
            ("tab-remote", '[remote "o\trigin"]\n\turl = bb-url-marker\n'),
            ("nel-branch", '[branch "ma' + chr(0x85) + 'in"]\n\tremote = origin\n'),
        )
        for row_id, text in rows:
            with self.subTest(id=row_id):
                self.fresh()
                self.add_config(text)
                self.assert_refused(git_ro.DETAIL_CONFIG_KEY)

    def test_network_value_under_a_strange_key(self):
        # 値のネットワークの綴りは鍵の形より先に見る（小節に CR を入れた remote の url も NETWORK_PATH。B06 は TARGET_LINK_NETWORK）
        self.add_config('[remote "o' + chr(13) + 'rigin"]\n\turl = %s\n' % CFG_UNC_QUOTED)
        self.assert_network([".git/config"])

    def test_invalid_utf8_is_unreadable(self):
        # LD-106 の (1): 設定の読み取りの出力は UTF-8 として厳しく解く（git は値のバイト列をそのまま出す）
        with open(self.git_path("config"), "ab") as handle:
            handle.write(b"[core]\n\teditor = a\xffb\n")
        self.assert_refused(git_ro.DETAIL_CONFIG)


class FakeMetaGit(object):
    """MetaGit の偽物（設定の読み取りの結果を決めて返す。_check_config の段だけを見る）"""

    def __init__(self, entries, detail=None):
        self.entries = entries
        self.detail = detail

    def list_config(self, path):
        return self.entries, None, self.detail


class RemoteSettings(Base):
    """LD-106 の (3)(4): 部分 clone の鍵・URL の書き換えの base（鍵の小節）・共有のフォルダの remotes と branches・
    extensions.refStorage"""

    def fresh(self):
        self.tearDown()
        self.setUp()

    def test_partial_clone_keys(self):
        # 部分 clone の鍵があれば、値と git の版によらず git を呼ばない
        rows = (
            ("extensions", "config", "[extensions]\n\tpartialClone = origin\n"),
            ("promisor", "config", '[remote "origin"]\n\tpromisor = true\n'),
            ("promisor-false", "config", '[remote "origin"]\n\tpromisor = false\n'),
            ("filter", "config", '[remote "origin"]\n\tpartialCloneFilter = blob:none\n'),
            ("upper-case", "config", "[EXTENSIONS]\n\tPARTIALCLONE = origin\n"),
            ("config-worktree", "config.worktree", '[remote "origin"]\n\tpromisor = true\n'),
        )
        for row_id, name, text in rows:
            with self.subTest(id=row_id):
                self.fresh()
                if name == "config":
                    self.add_config(text)
                else:
                    tl.write(self.git_path(name), text)
                self.assert_refused(git_ro.DETAIL_PARTIAL_CLONE)

    def test_rewrite_base_network(self):
        # url.<base>.insteadOf・pushInsteadOf の base（鍵の小節）がネットワークの綴りなら、値（接頭辞）がローカルでも NETWORK_PATH
        # （小節の中の \\ は 1 つの \ を表す）
        unc_base = B * 4 + HOST + B * 2 + "s" + B * 2
        rows = (
            ("insteadof-unc", '[url "' + unc_base + '"]\n\tinsteadOf = bbx:\n'),
            ("pushinsteadof-slash", '[url "' + F * 2 + HOST + F + 's/"]\n\tpushInsteadOf = bbx:\n'),
            ("upper-case", '[URL "' + F * 2 + HOST + F + 's/"]\n\tINSTEADOF = bbx:\n'),
        )
        for row_id, text in rows:
            with self.subTest(id=row_id):
                self.fresh()
                self.add_config(text)
                self.assert_network([".git/config"])
        # ローカルの base は通す
        self.fresh()
        self.add_config('[url "https://example.invalid/"]\n\tinsteadOf = bbx:\n')
        self.assert_passes()

    def test_rewrite_bases(self):
        entries = [("url." + F * 2 + "h/s/.insteadof", "x:"), ("url.a.b/.pushinsteadof", "y:"), ("URL.c.InsteadOf", "z:"),
                   ("url.insteadof", "w:"), ("remote.url.insteadof", "v:"), ("url.d.insteadofx", "u:")]
        self.assertEqual(git_ro._rewrite_bases(entries), [F * 2 + "h/s/", "a.b/", "c"])

    def test_remote_files(self):
        # 共有のフォルダの remotes・branches に項目があれば git を呼ばない（フォルダでない remotes も止める側）
        rows = (
            ("remotes-file", ("remotes", "origin"), "URL: bb-remotes-marker\n"),
            ("branches-file", ("branches", "up"), "bb-branches-marker#main\n"),
            ("remotes-subfolder", ("remotes", "sub", "x"), "x\n"),
            ("remotes-not-a-folder", ("remotes",), "x\n"),
        )
        for row_id, parts, content in rows:
            with self.subTest(id=row_id):
                self.fresh()
                tl.write(self.git_path(*parts), content)
                self.assert_refused(git_ro.DETAIL_REMOTE_FILES)
        # 空のフォルダは通す（古い git の雛形は .git/branches を空で作る）
        self.fresh()
        os.makedirs(self.git_path("branches"), exist_ok=True)
        os.makedirs(self.git_path("remotes"))
        self.assert_passes()

    def test_worktree_uses_the_common_remotes(self):
        # git worktree の作業ツリーからも、共有のフォルダ（commondir の先）の remotes を見る
        worktree = self.sb.path("wt")
        self.sb.git(["worktree", "add", "-q", "-b", "wt-branch", worktree], self.repo)
        tl.write(self.git_path("remotes", "origin"), "URL: x\n")
        self.assert_refused(git_ro.DETAIL_REMOTE_FILES, cwd=worktree)

    def test_refstorage(self):
        # LD-106 の (4): extensions.refStorage が files でなければ git を呼ばない（git と同じく大文字小文字を区別する。値の無い鍵・
        # 2 度目の値が違う鍵も受けない）
        rows = (
            ("reftable", "[extensions]\n\trefStorage = reftable\n"),
            ("upper-value", "[extensions]\n\trefStorage = Files\n"),
            ("no-value", "[extensions]\n\trefStorage\n"),
            ("second-value-differs", "[extensions]\n\trefStorage = files\n\trefStorage = reftable\n"),
        )
        for row_id, text in rows:
            with self.subTest(id=row_id):
                self.fresh()
                self.add_config(text)
                self.assert_refused(git_ro.DETAIL_REFSTORAGE)

    def test_refstorage_files_passes_the_check(self):
        # files は通す（v0 のリポジトリの extensions.refStorage の扱いが git の版で違うので、確かめの段だけを偽の読み取りで見る）
        folder = self.git_path()
        for entries, reasons in (([("extensions.refstorage", "files"), ("core.bare", "false")], []),
                                 ([("extensions.refstorage", "reftable")], [git_ro.DETAIL_REFSTORAGE])):
            with self.subTest(entries=entries):
                meta = git_ro.Metadata()
                git_ro._check_config(meta, FakeMetaGit(entries), folder, ".git", "config")
                self.assertEqual((meta.reasons, meta.network), (reasons, []))

    def test_key_shape_after_network(self):
        # 鍵の形が違う並び（list_config が並びと細目 config_key を返す）は、値のネットワークの綴りを先に見てから止める
        folder = self.git_path()
        rows = (([("remote.o" + chr(13) + "rigin.url", RAW_UNC)], [".git/config"], []),
                ([("remote.o" + chr(13) + "rigin.url", "x")], [], [git_ro.DETAIL_CONFIG_KEY]))
        for entries, network, reasons in rows:
            with self.subTest(entries=entries):
                meta = git_ro.Metadata()
                git_ro._check_config(meta, FakeMetaGit(entries, git_ro.DETAIL_CONFIG_KEY), folder, ".git", "config")
                self.assertEqual((meta.network, meta.reasons), (network, reasons))


class Ceiling(Base):
    """LD-106 の (5): 天井（GIT_CEILING_DIRECTORIES）を付けられないとき、根が最上位でない限り git を呼ばない。Windows でない OS では、
    受け入れの判定で objects・refs の検索の権限と HEAD の読み取りの権限も求める"""

    def test_parent_with_a_list_separator(self):
        repo = self.sb.init_repo(self.sb.path("a" + os.pathsep + "b", "repo"), {"a.txt": "a\n"})
        self.assertIsNone(git_ro.ceiling_for(repo))
        self.assertTrue(git_ro.ceiling_missing(repo))
        self.assert_refused(git_ro.DETAIL_CEILING, cwd=repo)
        # 天井を付けられる根・最上位の根（親が無い）は止めない
        self.assertFalse(git_ro.ceiling_missing(self.repo))
        self.assertFalse(git_ro.ceiling_missing(os.path.abspath(os.sep)))

    @unittest.skipIf(os.name == "nt", "環境: Windows では検索と読み取りの権限を見ない（LD-106 の (5) は Windows でない OS の備え）")
    def test_permissions_on_posix(self):
        for row_id, rel, mode, need in (("objects", ("objects",), 0o600, os.X_OK), ("refs", ("refs",), 0o600, os.X_OK),
                                        ("head", ("HEAD",), 0o200, os.R_OK)):
            with self.subTest(id=row_id):
                path = self.git_path(*rel)
                original = stat.S_IMODE(os.stat(path).st_mode)
                os.chmod(path, mode)
                try:
                    if os.access(path, need):
                        self.skipTest("環境: 権限を外せない（root など）")
                    self.recorder.calls[:] = []
                    self.assert_refused(git_ro.DETAIL_NOT_ACCEPTED)
                finally:
                    os.chmod(path, original)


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

    def test_relative_gitdir_reaching_net(self):
        # LD-99 の (7): 相対の gitdir の行は、作業ツリーの根と結んで字句どおりに解いた経路でも確かめる（netspell の base）。
        # Windows でない OS では /net に届けば NETWORK_PATH、Windows ではドライブの根より上に出るので正規の形でない。どちらも
        # git を呼ばず、/net の下を lstat しない
        target = self.gitfile_target("gitdir: " + "../" * 40 + "net/" + HOST + "/s\n")
        if os.name == "nt":
            result = self.run_toplevel(target)
            self.assertEqual((result.kind, self.recorder.calls), (git_ro.METADATA_LINK, []))
        else:
            self.assert_network([".git"], cwd=target)

    def test_gitdir_missing_local_does_not_call_git(self):
        # LD-97: gitdir の先が無い・フォルダでないときは確かめた git のフォルダが無いので、git を呼ばない
        target = self.gitfile_target("gitdir: ../nowhere/.git\n")
        result = self.run_toplevel(target)
        self.assertEqual((result.kind, self.recorder.calls), (git_ro.METADATA_LINK, []))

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
    """objects/info/alternates（LD-99 の (2): バイト列のまま LF だけで分け、空の行と # で始まる行のほかに 1 行でもあれば git を
    呼ばない。たどらない）"""

    def alternates(self, root, text):
        tl.write(os.path.join(root, ".git", "objects", "info", "alternates"), text)

    def test_network_lines(self):
        quoted = '"' + B * 2 + B * 2 + HOST + B * 2 + 's"'
        for row_id, line in (("slash", RAW_SLASH), ("nt", RAW_NT), ("quoted", quoted)):
            with self.subTest(id=row_id):
                self.recorder.calls[:] = []
                self.alternates(self.repo, "# comment " + RAW_SLASH + "\n" + line + "\n")
                self.assert_network([".git/objects/info/alternates"])

    def test_local_alternates_are_not_followed(self):
        # 前の期待（ローカルの先なら通し、先の alternates をたどる）は LD-99 の (2) と合わない。どの形の行でも、先の
        # alternates を読まずに止める（N1 の閉じた引用の後ろの 1 文字・U+2028・CR だけの行・先頭の空白の # も同じ）
        other = self.sb.init_repo(self.sb.path("other"), {"o.txt": "o\n"})
        other_objects = safe_io.to_slash(os.path.join(other, ".git", "objects"))
        nested = os.path.join(other, ".git", "objects", "info", "alternates")
        tl.write(nested, "# nothing\n")
        rows = (
            ("absolute", other_objects + "\n"),
            ("relative", "../../other/.git/objects\n"),
            ("quoted", '"' + other_objects + '"\n'),
            ("quoted-then-char", '"' + other_objects + '"x\n'),
            ("line-separator", "../alt" + chr(0x2028) + "x\n"),
            ("carriage-return-only", "\r\n"),
            ("space-before-hash", " # not a comment for git\n"),
            ("bom-before-hash", chr(0xFEFF) + "# not a comment for git\n"),
            ("no-final-newline", other_objects),
        )
        for row_id, text in rows:
            with self.subTest(id=row_id):
                self.recorder.calls[:] = []
                self.alternates(self.repo, text)
                with record_reads() as reads:
                    self.assert_refused(git_ro.DETAIL_ALTERNATES)
                self.assertNotIn(os.path.normcase(os.path.abspath(nested)), reads)

    def test_comment_only_passes(self):
        self.alternates(self.repo, "# " + RAW_SLASH + "\n\n#\r\n")
        self.assert_passes()

    def test_alternates_of_the_worktree_git_dir(self):
        # git のフォルダ（worktree の側）の objects/info/alternates も見る
        worktree = self.sb.path("wt")
        self.sb.git(["worktree", "add", "-q", "-b", "wt-branch", worktree], self.repo)
        tl.write(self.git_path("worktrees", "wt", "objects", "info", "alternates"), "../x\n")
        self.assert_refused(git_ro.DETAIL_ALTERNATES, cwd=worktree)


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

    def assert_link_refused(self, spellings):
        with fake_git_links(spellings):
            result = self.run_toplevel()
        self.assertEqual((result.kind, self.recorder.calls), (git_ro.METADATA_LINK, []))

    def test_top_level_links(self):
        # LD-97 の (3): git のフォルダの中のリンクは、深さによらず git を呼ばない（ネットワークなら NETWORK_PATH、ほかは
        # METADATA_LINK。hooks を共有のフォルダへつなぐ運用も止まる）
        os.makedirs(self.git_path("hooks"), exist_ok=True)
        with fake_git_links({self.git_path("hooks"): RAW_UNC}):
            self.assert_network([".git/hooks"])
        self.assert_link_refused({self.git_path("hooks"): "../shared-hooks"})

    @unittest.skipIf(os.name == "nt", "環境: Windows ではリンクのあるフォルダが / で始まらず、相対の文字列は Windows の規則で判定する（Linux の selftest で確かめる）")
    def test_relative_link_text_reaching_net(self):
        # .git の中のリンクの相対の文字列は、リンクのあるフォルダと結んで字句どおりに解いた経路でも /net を見る（netspell の base）
        os.makedirs(self.git_path("hooks"), exist_ok=True)
        with fake_git_links({self.git_path("hooks"): "../" * 40 + "net/" + HOST + "/s"}):
            self.assert_network([".git/hooks"])

    def test_links_at_any_depth(self):
        os.makedirs(self.git_path("info"), exist_ok=True)
        tl.write(self.git_path("info", "exclude"), "# none\n")
        for path in (self.git_path("config"), self.git_path("info", "exclude"), self.git_path("refs", "heads")):
            with self.subTest(path=os.path.relpath(path, self.repo)):
                self.assert_link_refused({path: "../../elsewhere"})
        with fake_git_links({self.git_path("info", "exclude"): RAW_UNC}):
            self.assert_network([".git/info/exclude"])
        with fake_git_links({self.git_path("refs", "heads"): RAW_UNC}):
            self.assert_network([".git/refs/heads"])
        loose = self.git_path("objects", "ab")
        os.makedirs(loose, exist_ok=True)  # コミットの番号は時刻で変わり、ab で始まる記録が先にあることがある
        tl.write(os.path.join(loose, "cdef"), "x")
        self.assert_link_refused({os.path.join(loose, "cdef"): "../../elsewhere"})

    def test_unrepresentable_link_name_is_unverified(self):
        # LD-109 の (6)（I-10）: 表せない名前のリンクは、ネットワークの綴り（偽物）でも、所の名前に生の名前を入れずに、細目
        # name_unrepresentable で git を呼ばない（前は network に生の名前が入り、B06 が記録を書けずに終了 1 になった）。表せない名前の
        # フォルダも中へ降りずに同じ（中のリンクの所の名前に生の名前が入らない）
        os.makedirs(self.git_path("hooks"), exist_ok=True)
        odd = make_odd(self, self.git_path("hooks"))
        with fake_git_links({odd: RAW_UNC}):
            result = self.run_toplevel()
            meta = self.inspect(self.repo)
        self.assertEqual((result.kind, result.detail, result.network, self.recorder.calls),
                         (git_ro.METADATA_LINK, git_ro.DETAIL_NAME_UNREPRESENTABLE, (), []))
        self.assertEqual((meta.unverified, meta.network), ([".git/hooks"], []))
        os.remove(odd)
        folder = os.path.join(self.git_path("info"), odd_name())
        try:
            os.makedirs(folder)
        except (OSError, UnicodeError, ValueError):
            self.skipTest("環境: UTF-8 で表せない名前のフォルダを作れない")
        tl.write(os.path.join(folder, "x"), "x\n")
        with fake_git_links({os.path.join(folder, "x"): RAW_UNC}):
            result = self.run_toplevel()
        self.assertEqual((result.kind, result.detail, result.network), (git_ro.METADATA_LINK, git_ro.DETAIL_NAME_UNREPRESENTABLE, ()))

    def test_unrepresentable_file_name_passes_the_check(self):
        # 表せない名前のふつうのファイルは所の名前を作らないので、git_ro の確かめは通す（tree_guard の git のフォルダの記録が
        # name_unrepresentable で止める。test_tree_nested_git の Unrepresentable）
        os.makedirs(self.git_path("hooks"), exist_ok=True)
        make_odd(self, self.git_path("hooks"))
        self.assert_passes()

    def test_special_files_are_refused(self):
        # LD-109 の (9)（I-14）: git のフォルダの中の、フォルダとふつうのファイルのほかの種類（FIFO・ソケット・装置）は、git が開いて
        # 待つので、リンクと同じく git を呼ばない（偽物の lstat で FIFO に見せる。どの OS でも回る）
        os.makedirs(self.git_path("info"), exist_ok=True)
        tl.write(self.git_path("info", "exclude"), "# none\n")
        tl.write(self.git_path("packed-refs"), "# pack-refs with: peeled\n")
        original = git_ro._meta_lstat
        for rel in ("info/exclude", "packed-refs", "index"):
            with self.subTest(rel=rel):
                target = os.path.normcase(self.git_path(*rel.split("/")))

                class _Fifo(object):
                    st_mode = stat.S_IFIFO | 0o644
                    st_file_attributes = 0
                    st_size = 0

                def lstat(path, target=target):
                    return (_Fifo(), False) if os.path.normcase(os.path.abspath(path)) == target else original(path)

                self.recorder.calls[:] = []
                with mock.patch.object(git_ro, "_meta_lstat", lstat):
                    result = self.run_toplevel()
                self.assertEqual((result.kind, result.detail, self.recorder.calls), (git_ro.METADATA_LINK, git_ro.DETAIL_SPECIAL_FILE, []))

    @unittest.skipUnless(hasattr(os, "mkfifo"), "環境: FIFO を作れない（Windows）")
    def test_real_fifos_are_refused(self):
        # Windows でない OS の実物: .git/info/exclude と packed-refs が FIFO なら、git を呼ばずに止まる（前は ls-files・check-ignore・
        # rev-parse が開いて 30 秒の時間切れまで待った）
        os.makedirs(self.git_path("info"), exist_ok=True)
        for rel in ("info/exclude", "packed-refs"):
            path = self.git_path(*rel.split("/"))
            if os.path.exists(path):
                os.remove(path)
            os.mkfifo(path)
        started = time.monotonic()
        result = self.run_toplevel()
        self.assertLess(time.monotonic() - started, 20)
        self.assertEqual((result.kind, result.detail, self.recorder.calls), (git_ro.METADATA_LINK, git_ro.DETAIL_SPECIAL_FILE, []))

    def test_fsmonitor_socket_passes(self):
        # LD-110 の (6)（I-17）: git のフォルダの直下の fsmonitor--daemon.ipc が Unix のソケットのときだけ通す（macOS の git の内蔵
        # fsmonitor の常駐が置く。固定のフラグの core.fsmonitor=false で git は触れず、ソケットは open しても待たない）。ほかの名前の
        # ソケット・下のフォルダの同じ名前のソケット・大文字小文字の違う名前のソケット・その名前の FIFO と装置は今どおり止める
        # （偽物の lstat。どの OS でも回る）
        os.makedirs(self.git_path("info"), exist_ok=True)
        rows = (
            ("socket", "fsmonitor--daemon.ipc", stat.S_IFSOCK, True),
            ("other-name", "other--daemon.ipc", stat.S_IFSOCK, False),
            ("nested", "info/fsmonitor--daemon.ipc", stat.S_IFSOCK, False),
            ("case", "FSMONITOR--DAEMON.IPC", stat.S_IFSOCK, False),
            ("fifo", "fsmonitor--daemon.ipc", stat.S_IFIFO, False),
            ("device", "fsmonitor--daemon.ipc", stat.S_IFCHR, False),
        )
        original = git_ro._meta_lstat
        for row_id, rel, kind, passes in rows:
            with self.subTest(id=row_id):
                path = self.git_path(*rel.split("/"))
                tl.write(path, "")
                target = os.path.normcase(path)

                class _Special(object):
                    st_mode = kind | 0o644
                    st_file_attributes = 0
                    st_size = 0

                def lstat(candidate, target=target, special=_Special):
                    return (special(), False) if os.path.normcase(os.path.abspath(candidate)) == target else original(candidate)

                self.recorder.calls[:] = []
                try:
                    with mock.patch.object(git_ro, "_meta_lstat", lstat):
                        if passes:
                            self.assert_passes()
                        else:
                            result = self.run_toplevel()
                            self.assertEqual((result.kind, result.detail, self.recorder.calls),
                                             (git_ro.METADATA_LINK, git_ro.DETAIL_SPECIAL_FILE, []))
                finally:
                    os.remove(path)

    @unittest.skipIf(os.name == "nt", "環境: Unix のソケットを作れない（Windows）")
    def test_real_fsmonitor_socket_passes(self):
        # Windows でない OS の実物: git のフォルダの直下の fsmonitor--daemon.ipc に Unix のソケットを置いても git を呼ぶ。同じソケットを
        # ほかの名前にすると止まる
        import socket

        if not hasattr(socket, "AF_UNIX"):
            self.skipTest("環境: Unix のソケットを作れない")
        path = self.git_path("fsmonitor--daemon.ipc")
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            server.bind(path)
        except OSError as exc:
            self.skipTest("環境: ソケットを置けない（" + type(exc).__name__ + "）")
        finally:
            server.close()
        self.assertTrue(stat.S_ISSOCK(os.lstat(path).st_mode))
        self.recorder.calls[:] = []
        self.assert_passes()
        os.rename(path, self.git_path("other.ipc"))
        self.recorder.calls[:] = []
        result = self.run_toplevel()
        self.assertEqual((result.kind, result.detail, self.recorder.calls), (git_ro.METADATA_LINK, git_ro.DETAIL_SPECIAL_FILE, []))

    def test_walk_failures_are_unverified(self):
        # 一覧に失敗したとき・件数の上限を超えたときは、確かめられないとして git を呼ばない（LD-97 の (4)）
        real_listdir = os.listdir

        def failing(path, *args, **kwargs):
            if os.path.normcase(os.fspath(path)) == os.path.normcase(self.git_path("refs")):
                raise PermissionError("denied")
            return real_listdir(path, *args, **kwargs)

        with mock.patch.object(os, "listdir", failing):
            result = self.run_toplevel()
        self.assertEqual((result.kind, self.recorder.calls), (git_ro.METADATA_LINK, []))
        with mock.patch.object(git_ro, "WALK_MAX_ENTRIES", 3):
            result = self.run_toplevel()
        self.assertEqual((result.kind, self.recorder.calls), (git_ro.METADATA_LINK, []))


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

    B06_LINE = "対象の記録: 検査不能（%s）。終了時の不変の確認は「検査不能」になります"

    def before_record(self):
        return safe_io.read_json(os.path.join(paths.work_dir(self.deps, tl.RUN_ID), tree_guard.BEFORE_NAME), max_bytes=64 * 1024 * 1024)

    def test_b06_unrepresentable_link_name(self):
        # LD-109 の (6)（I-10）: 最上位の .git/hooks の、表せない名前のネットワークの綴りのリンク（偽物）で、B06 は終了 1（記録を
        # 書けない）でなく、理由（細目 name_unrepresentable）を持って止まる。生の名前と値は表示にも記録にも出さない
        os.makedirs(self.git_path("hooks"), exist_ok=True)
        odd = make_odd(self, self.git_path("hooks"))
        self.use_target()
        with fake_git_links({odd: RAW_UNC}):
            env = tree_guard.snapshot_envelope(tl.RUN_ID, deps=self.deps)
        self.assertEqual((env["exit"], env["data"]["reasons"], self.recorder.calls), (12, ["git_metadata_link"], []), env["display"])
        self.assertEqual(env["data"]["detail"]["detail"], git_ro.DETAIL_NAME_UNREPRESENTABLE)
        self.assertEqual(env["display"][0], self.B06_LINE % tree_guard.GIT_DETAIL_LABELS[git_ro.DETAIL_NAME_UNREPRESENTABLE])
        self.assertEqual(self.before_record()["link_network"], {"count": 0, "paths": [], "git": []})
        self.assertNotIn(HOST, output.render(env))

    @unittest.skipUnless(hasattr(os, "mkfifo"), "環境: FIFO を作れない（Windows）")
    def test_b06_fifos_stop_before_git(self):
        # LD-109 の (9)（I-14）: Windows でない OS で、.git/info/exclude と packed-refs が FIFO なら、B06 は git を呼ばずに止まる
        # （前は git が開いて 30 秒の時間切れまで待った）
        self.use_target()
        os.makedirs(self.git_path("info"), exist_ok=True)
        for rel in ("info/exclude", "packed-refs"):
            path = self.git_path(*rel.split("/"))
            if os.path.exists(path):
                os.remove(path)
            os.mkfifo(path)
        started = time.monotonic()
        env = tree_guard.snapshot_envelope(tl.RUN_ID, deps=self.deps)
        self.assertLess(time.monotonic() - started, 20)
        self.assertEqual((env["exit"], env["data"]["reasons"], self.recorder.calls), (12, ["git_metadata_link"], []), env["display"])
        self.assertEqual(env["data"]["detail"]["detail"], git_ro.DETAIL_SPECIAL_FILE)
        self.assertEqual(env["display"][0], self.B06_LINE % tree_guard.GIT_DETAIL_LABELS[git_ro.DETAIL_SPECIAL_FILE])

    def test_b06_local_values_unchanged(self):
        self.add_config("[core]\n\thooksPath = .githooks\n")
        self.use_target()
        env = tree_guard.snapshot_envelope(tl.RUN_ID, deps=self.deps)
        self.assertEqual((env["exit"], env["data"]["status"]), (0, "ok"), env["display"])
        self.assertGreater(len(self.recorder.calls), 0)


def make_bare_shape(path, config_text=None):
    """bare の形のフォルダ（HEAD・objects・refs。config を書くこともある）"""
    for folder in ("objects", "refs"):
        os.makedirs(os.path.join(path, folder), exist_ok=True)
    tl.write(os.path.join(path, "HEAD"), "ref: refs/heads/main\n")
    if config_text is not None:
        tl.write(os.path.join(path, "config"), config_text)
    return path


@contextlib.contextmanager
def record_reads():
    """safe_io.read_bytes に渡ったパスを記録する（読まなかったことを確かめる）"""
    from core import safe_io as sio

    seen = []
    real = sio.read_bytes

    def spy(path, *args, **kwargs):
        seen.append(os.path.normcase(os.path.abspath(path)))
        return real(path, *args, **kwargs)

    with mock.patch.object(sio, "read_bytes", spy):
        yield seen


class BareShapes(Base):
    """LD-97 の (2): git の探索の順で、無効な .git は上へ続け、bare の形の段なら git を呼ばない（3 つの配置）"""

    NETWORK_CONFIG = "[include]\n\tpath = %s\n" % CFG_SLASH

    def assert_bare(self, cwd, config_path):
        with record_reads() as reads:
            result = self.run_toplevel(cwd)
        self.assertEqual((result.kind, self.recorder.calls), (git_ro.BARE_REPOSITORY, []))
        self.assertNotIn(os.path.normcase(config_path), reads)
        meta = self.inspect(cwd)
        self.assertTrue(meta.bare)
        self.assertIsNone(meta.work_tree)

    def test_empty_dot_git_and_bare_shape(self):
        # (a) 空の .git のフォルダ（無効）と、同じ段の bare の形のファイル
        target = self.sb.path("bare-a")
        os.makedirs(os.path.join(target, ".git"))
        make_bare_shape(target, self.NETWORK_CONFIG)
        self.assert_bare(target, os.path.join(target, "config"))

    def test_bare_shape_inside_parent_repository(self):
        # (b) 親のリポジトリの部分フォルダにコミットされた bare の形（その中の深い段からも）
        inner = make_bare_shape(os.path.join(self.repo, "vendor", "fixture.git"), self.NETWORK_CONFIG)
        self.sb.git(["add", "-A"], self.repo)
        self.sb.git(["commit", "-q", "-m", "fixture"], self.repo)
        self.assert_bare(inner, os.path.join(inner, "config"))
        self.assert_bare(os.path.join(inner, "objects"), os.path.join(inner, "config"))
        # 親のリポジトリそのものからは、ふつうに呼ぶ
        self.assert_passes()

    def test_bare_shape_outside_any_repository(self):
        # (c) リポジトリの外の bare の形
        outside = make_bare_shape(self.sb.path("bare-c"), self.NETWORK_CONFIG)
        self.assert_bare(outside, os.path.join(outside, "config"))

    def test_invalid_first_dot_git_refuses(self):
        # 最初に見つかった .git が無効（HEAD が ref: refs/ でも 16 進の oid でもない・空のフォルダ）なら、上へ続けずに git を
        # 呼ばない（親に有効なリポジトリがあっても、git の判定との食い違いで別の .git を使わせない）
        for row_id, head in (("bad-head", "garbage\n"), ("empty", None)):
            with self.subTest(id=row_id):
                inner = os.path.join(self.repo, row_id)
                os.makedirs(os.path.join(inner, ".git"))
                if head is not None:
                    make_bare_shape(os.path.join(inner, ".git"))
                    tl.write(os.path.join(inner, ".git", "HEAD"), head)
                result = self.run_toplevel(inner)
                self.assertEqual((result.kind, self.recorder.calls), (git_ro.METADATA_LINK, []))
                meta = self.inspect(inner)
                self.assertEqual((meta.bare, meta.work_tree, meta.unverified), (False, None, [".git"]))

    def test_bare_shape_at_the_found_level(self):
        # 有効な .git のある段でも、その段のフォルダ自身が bare の形なら git を呼ばない（止める側）
        make_bare_shape(self.repo)
        with record_reads() as reads:
            result = self.run_toplevel()
        self.assertEqual((result.kind, self.recorder.calls), (git_ro.BARE_REPOSITORY, []))
        self.assertNotIn(os.path.normcase(self.git_path("config")), reads)


class CallShape(Base):
    """LD-97 の (1): git は確かめた作業ツリーの根を cwd にして呼び、全命令に safe.bareRepository=explicit を付ける"""

    def test_argv_and_cwd(self):
        self.assert_passes()
        argv, cwd = self.recorder.calls[0]
        self.assertEqual(argv[:len(git_ro.GLOBAL_FLAGS)], list(git_ro.GLOBAL_FLAGS))
        index = argv.index("safe.bareRepository=explicit")
        self.assertEqual(argv[index - 1], "-c")
        self.assertTrue(git_ro._same(cwd, self.repo))
        # 部分フォルダからの呼び出しも、git の cwd は確かめた根（git にほかの場所を探させない）
        sub = os.path.join(self.repo, "sub")
        os.makedirs(sub)
        self.recorder.calls[:] = []
        self.assert_passes(cwd=sub)
        self.assertTrue(git_ro._same(self.recorder.calls[0][1], self.repo))

    def test_safe_bare_repository_cannot_be_overridden(self):
        self.assertIn("safe.barerepository", git_ro.PROTECTED_CONFIG)
        self.assertEqual(git_ro.table_violations(), [])


class NoTraversal(Base):
    """LD-97 の (3): 値から作るパスは、共通の上のフォルダから部分ごとに lstat し、途中のリンクの先を一度もたどらない"""

    @contextlib.contextmanager
    def link_with_spy(self, link, text="../somewhere"):
        calls = []
        original_lstat = git_ro._meta_lstat
        original_readlink = git_ro._meta_readlink
        key = os.path.normcase(os.path.abspath(link))

        def lstat(path):
            folded = os.path.normcase(os.path.abspath(path))
            calls.append(folded)
            if folded == key:
                return _LinkStat(), False
            return original_lstat(path)

        def readlink(path):
            return text if os.path.normcase(os.path.abspath(path)) == key else original_readlink(path)

        with mock.patch.object(git_ro, "_meta_lstat", lstat), mock.patch.object(git_ro, "_meta_readlink", readlink):
            yield calls
        self.assertFalse([path for path in calls if path.startswith(key + os.sep)], "リンクの下を lstat した")

    def test_gitdir_through_a_link(self):
        mid = self.sb.path("mid")
        os.makedirs(os.path.join(mid, "real", ".git"))
        target = self.sb.path("gitfile")
        tl.write(os.path.join(target, ".git"), "gitdir: %s\n" % safe_io.to_slash(os.path.join(mid, "real", ".git")))
        with self.link_with_spy(mid):
            result = self.run_toplevel(target)
        self.assertEqual((result.kind, self.recorder.calls), (git_ro.METADATA_LINK, []))
        with self.link_with_spy(mid, RAW_UNC):
            self.assert_network([".git"], cwd=target)

    def test_alternates_through_a_link(self):
        mid = self.sb.path("mid2")
        os.makedirs(os.path.join(mid, "objs", "info"))
        tl.write(os.path.join(mid, "objs", "info", "alternates"), RAW_SLASH + "\n")
        tl.write(self.git_path("objects", "info", "alternates"), safe_io.to_slash(os.path.join(mid, "objs")) + "\n")
        with self.link_with_spy(mid):
            result = self.run_toplevel()
        self.assertEqual((result.kind, self.recorder.calls), (git_ro.METADATA_LINK, []))

    def test_include_through_a_link(self):
        mid = os.path.join(self.repo, "mid3")
        tl.write(os.path.join(mid, "a.cfg"), "[core]\n\thooksPath = %s\n" % CFG_SLASH)
        self.add_config("[include]\n\tpath = ../mid3/a.cfg\n")
        with self.link_with_spy(mid):
            result = self.run_toplevel()
        self.assertEqual((result.kind, self.recorder.calls), (git_ro.METADATA_LINK, []))


class DeepAlternates(Base):
    """LD-99 の (2): alternates は深さによらず、1 行でもあればたどらずに git を呼ばない（前の期待〔4 段は通す〕は (2) と合わない）"""

    def chain(self, hops):
        previous = self.git_path("objects")
        for index in range(1, hops + 1):
            objects = self.sb.path("alt%d" % index, "objects")
            os.makedirs(objects, exist_ok=True)
            tl.write(os.path.join(previous, "info", "alternates"), safe_io.to_slash(objects) + "\n")
            previous = objects

    def test_depth_six_is_not_ok(self):
        self.chain(6)
        self.assert_refused(git_ro.DETAIL_ALTERNATES)

    def test_depth_one_is_not_followed(self):
        self.chain(1)
        self.assert_refused(git_ro.DETAIL_ALTERNATES)


class FindRepoRootAgreement(Base):
    """LD-99 の (4): preflight などが使う paths.find_repo_root は、git_ro と同じ core/gitshape.discover を使う（写しを持たない）"""

    def test_same_decisions(self):
        from core import paths as core_paths

        sub_with_empty = os.path.join(self.repo, "sub")
        os.makedirs(os.path.join(sub_with_empty, ".git"))
        bare = make_bare_shape(os.path.join(self.repo, "vendor", "x.git"))
        worktree = self.sb.path("wt")
        self.sb.git(["worktree", "add", "-q", "-b", "wt-branch", worktree], self.repo)
        bad_gitfile = self.sb.path("bad-gitfile")
        tl.write(os.path.join(bad_gitfile, ".git"), "gitdir:  " + safe_io.to_slash(self.git_path()) + "\n")
        rows = ((self.repo, self.repo, "found"), (sub_with_empty, None, "invalid_git_dir"), (bare, None, "bare_repository"),
                (os.path.join(bare, "objects"), None, "bare_repository"), (worktree, worktree, "found"),
                (bad_gitfile, None, "invalid_git_dir"))
        for cwd, root, why in rows:
            with self.subTest(cwd=os.path.relpath(cwd, self.sb.root)):
                found, reason = core_paths.find_repo_root(cwd)
                self.assertEqual(reason, why)
                self.assertTrue(found is None if root is None else git_ro._same(found, root))
                meta = self.inspect(cwd)
                if why == "bare_repository":
                    self.assertTrue(meta.bare)
                elif why == "invalid_git_dir":
                    self.assertEqual((meta.unverified, meta.work_tree), ([".git"], None))
                else:
                    self.assertTrue(git_ro._same(meta.work_tree, root))

    def test_no_copy_of_the_judgement(self):
        # 写しをやめた（paths に .git の形の判定の関数を持たない）
        from core import paths as core_paths

        self.assertFalse(hasattr(core_paths, "git_dir_shape"))
        self.assertFalse(hasattr(git_ro, "git_dir_shape"))
        with mock.patch.object(core_paths.gitshape, "discover", wraps=core_paths.gitshape.discover) as spy:
            core_paths.find_repo_root(self.repo)
            git_ro.inspect_metadata(self.repo, self.deps)
        self.assertEqual(spy.call_count, 2)


class Parser(unittest.TestCase):
    """git の出力の読み方（LD-99 の (1)(8)。設定の値そのものは git が解く）"""

    def test_config_list(self):
        out = "core.bare\nfalse\0core.flag\0remote.Origin.url\nx\0core.hookspath\na\nb\0"
        self.assertEqual(git_ro.parse_config_list(out),
                         [("core.bare", "false"), ("core.flag", None), ("remote.Origin.url", "x"), ("core.hookspath", "a\nb")])
        self.assertEqual(git_ro.parse_config_list(""), [])
        for broken in ("core.bare\nfalse", "\nx\0"):
            self.assertIsNone(git_ro.parse_config_list(broken))
            self.assertIsNone(git_ro.config_records(broken))

    def test_config_key_shapes(self):
        # LD-106 の (1): 鍵は「節の名前（英数字と - と .）＋任意の小節（制御文字を含まない）＋変数の名前（英数字と -）」の形に限る
        cr = chr(13)
        good = ("core.bare", "remote.Origin.url", "branch.機能.merge", "url.https://example.invalid/x/.insteadof", "remote.a b.url",
                'remote.a"b.url', "remote..url", "legacy.sub.var", "a-1.b-2", "includeif.gitdir:~/w/.path", "x.y.z.w")
        bad = ("includeif.onbranch:[" + cr + "m]ain.path", "remote.o" + cr + "rigin.url", "remote.o\trigin.url",
               "remote.a" + chr(0x85) + "b.url", "remote.a" + chr(0x2028) + "b.url", "remote.a" + chr(0x7F) + "b.url",
               "remote.x.u" + cr + "rl", "core.ba_re", "core.", ".bare", "nodot", "core bare.x", "core.b are", "")
        for key in good:
            with self.subTest(good=key):
                self.assertTrue(git_ro.config_key_ok(key))
        for key in bad:
            with self.subTest(bad=key):
                self.assertFalse(git_ro.config_key_ok(key))
        # parse_config_list は鍵の形が 1 つでも違えば None。config_records は区切りだけを見る
        out = "core.bare\nfalse\0remote.o" + cr + "rigin.url\nx\0"
        self.assertIsNone(git_ro.parse_config_list(out))
        self.assertEqual(git_ro.config_records(out), [("core.bare", "false"), ("remote.o" + cr + "rigin.url", "x")])

    def test_long_key_is_linear(self):
        # 鍵の形の確かめは後戻りの多い正規表現を使わない（対象の設定の長い鍵で時間を食わない）
        import time

        key = "a" + "." * 200000 + "!"
        started = time.monotonic()
        self.assertFalse(git_ro.config_key_ok(key))
        self.assertLess(time.monotonic() - started, 2.0)

    def test_strict_text(self):
        # LD-106 の (1): 設定の読み取りの出力は _spawn のバイト列を UTF-8 として厳しく解く（改行は変えない）。文字列だけの
        # 返り値（偽の実行器）と不正な UTF-8 は None
        self.assertEqual(git_ro.strict_text(git_ro.RawResult(0, "", "", None, b"k.v\r\nx" + chr(13).encode("ascii") + b"\0")),
                         "k.v\r\nx\r\0")
        self.assertIsNone(git_ro.strict_text(git_ro.RawResult(0, "core.bare\nfalse\0", "", None)))
        self.assertIsNone(git_ro.strict_text(git_ro.RawResult(0, "", "", None, b"core.editor\na\xffb\0")))

    def test_include_keys(self):
        for key in ("include.path", "includeif.gitdir:~/w/.path", "includeIf.GitDir:X.path", "include.sub.path"):
            self.assertTrue(git_ro._include_key(key), key)
        for key in ("core.hookspath", "includes.path", "include.paths", "remote.include.url"):
            self.assertFalse(git_ro._include_key(key), key)

    def test_version(self):
        for out, ok in (("git version 2.41.0.windows.2\n", True), ("git version 2.38.0\n", True), ("git version 3.0\n", True),
                        ("git version 2.39.3 (Apple Git-145)\n", True), ("git version 2.37.9\n", False),
                        ("git version 1.9.5.msysgit.1\n", False), ("", False), ("garbage\n", False),
                        ("git version 2.41.0\ngit version 2.41.0\n", False)):
            with self.subTest(out=out):
                self.assertEqual(git_ro.version_ok(out), ok)


class Version(Base):
    """LD-99 の (8): git の版を固定の git --version（作業用の空のフォルダ）で読み、2.38 より前か読めなければ git を呼ばない"""

    @contextlib.contextmanager
    def fake_version(self, text):
        seen = []
        real = git_ro._meta_runner

        def runner(argv, cwd, ceiling, deps, avoid=()):
            seen.append((list(argv), cwd, ceiling))
            if argv[len(git_ro.GLOBAL_FLAGS):] == ["--version"]:
                return git_ro.RawResult(0, text, "", None)
            return real(argv, cwd, ceiling, deps, avoid)

        with mock.patch.dict(git_ro._VERSION_CACHE, clear=True), mock.patch.object(git_ro, "_meta_runner", runner):
            yield seen

    def test_old_or_unreadable_version_refuses(self):
        for text in ("git version 2.37.1\n", "not a version\n", ""):
            with self.subTest(text=text):
                self.recorder.calls[:] = []
                with self.fake_version(text) as seen:
                    self.assert_refused(git_ro.DETAIL_GIT_VERSION)
                version_call = [item for item in seen if item[0][len(git_ro.GLOBAL_FLAGS):] == ["--version"]]
                self.assertEqual(len(version_call), 1)
                argv, cwd, ceiling = version_call[0]
                # 固定の呼び出し・作業用の空のフォルダ（ホーム側の基点の下。対象の外）・天井はその親
                self.assertEqual(argv, list(git_ro.GLOBAL_FLAGS) + ["--version"])
                self.assertTrue(safe_io.is_within(cwd, safe_io.realpath(paths.git_empty_root(self.deps))))
                self.assertFalse(safe_io.is_within(cwd, safe_io.realpath(self.repo)))
                self.assertTrue(git_ro._same(ceiling, os.path.dirname(cwd)))
                self.assertFalse(os.path.exists(cwd))

    def test_new_version_passes_and_is_reused(self):
        with self.fake_version("git version 2.38.0\n") as seen:
            self.assert_passes()
            self.recorder.calls[:] = []
            self.assert_passes()
        self.assertEqual(len([item for item in seen if item[0][len(git_ro.GLOBAL_FLAGS):] == ["--version"]]), 1)

    def test_production_runner_checks_the_version(self):
        # Deps.git が無い（本番の実行器）とき、設定のファイルが無くても表の呼び出しの前に版を確かめる
        marker = self.sb.path("marker-repo")
        tl.make_git_marker(marker)
        deps = self.sb.deps()
        with self.fake_version("git version 2.30.0\n"), mock.patch.object(git_ro, "_spawn", side_effect=AssertionError("spawned")):
            result = git_ro.run("toplevel", cwd=marker, deps=deps)
        self.assertEqual((result.kind, result.detail), (git_ro.METADATA_LINK, git_ro.DETAIL_GIT_VERSION))
        with self.fake_version("git version 2.41.0\n"):
            result = git_ro.run("toplevel", cwd=marker, deps=deps)
        self.assertEqual(result.kind, git_ro.OK, (result.code, result.err))


if __name__ == "__main__":
    unittest.main()
