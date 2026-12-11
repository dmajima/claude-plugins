# B06（tree snapshot）の、ネットワークや装置の場所を指すリンクでの停止の試験（LD-93 の (1)）
# - 偽物の行（どの OS でも回る）: tree_guard の _lstat と _readlink を差し替え、実物は通常のファイルかフォルダのまま、指定の
#   相対パスをリンクに見せる。walk 方式・git 方式・経路の途中のリンク・.git のリンク・上限での打ち切り・表示の上限を回し、
#   リンクの下を一覧・open・stat・realpath しないこと（たどらないこと）を、呼ばれたら失敗する偽物で確かめる
# - 実物の行: ローカルのリンク（Windows は junction、POSIX はシンボリックリンク）では止まらない。ネットワークの綴りの
#   シンボリックリンク（フォルダ・ファイル・NT の綴り・git で追跡したリンク）は POSIX だけで作る（Windows では、たどると
#   名前解決と SMB が起き得るので作らず「環境」で未実施にする。Linux の selftest で確かめる）
# - LD-100 の (2): . と .. を字句どおりに解いて /net に届く絶対の綴りは、どの OS でも止まる（Windows は区切りで始まる綴りを
#   止め、ほかの OS は解いた経路で /net を判定する）。相対の綴りは、リンクのあるフォルダと結んで解く（判定にフォルダを渡すことは
#   どの OS でも確かめ、/net に届く相対の綴りでの停止は、フォルダが / で始まる OS でだけ回す）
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
UNC_DIR = B + B + HOST + B + "s"
UNC_FILE = B + B + HOST + B + "s" + B + "f.txt"
SLASH_HOST = F + F + HOST + F + "s"
EXT_UNC = B + B + "?" + B + "UNC" + B + HOST + B + "s"
NT_UNC = B + "??" + B + "UNC" + B + HOST + B + "s"
NT_DEVICE = B + "Device" + B + "Mup" + B + HOST + B + "s"
EXT_DRIVE = B + B + "?" + B + "C" + ":" + B + "Users" + B + "x"
NT_SESSIONS = B + "Sessions" + B + "1" + B + "DosDevices" + B + "x" + B + "UNC" + B + HOST
AUTOMOUNT = F + "net" + F + HOST + F + "s"
UP = ".." + F
# LD-100 の (2): . と .. を字句どおりに解くと /net に届く絶対の綴り（途中で /net を通って戻るものを含む）
AUTOMOUNT_DOT = F + "." + F + "net" + F + HOST + F + "s"
AUTOMOUNT_UP = F + "usr" + F + ".." + F + "net" + F + HOST
AUTOMOUNT_THROUGH = F + "tmp" + F + ".." + F + "net" + F + HOST + F + UP + UP + "tmp"
CODE = "TARGET_LINK_NETWORK"


def _fold(path):
    return os.path.normcase(os.path.abspath(path))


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
    """root の下の相対パス（実物は通常のファイルかフォルダ）を、文字列 spellings[rel] のリンクに見せる。あわせて、そのリンクか
    その下の綴りで os.listdir・os.scandir・os.open・os.stat・os.path.realpath（どれもリンクをたどる）が呼ばれたら失敗にする
    （呼ばれた綴りを返す）"""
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
            return safe_io.to_slash(links[key])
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


class Base(unittest.TestCase):
    def setUp(self):
        self.sb = tl.Sandbox()
        self.deps = self.sb.deps()
        self.outside = self.sb.path("outside")
        tl.write(os.path.join(self.outside, "sub", "f.txt"), "outside\n")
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

    def walk_target(self, name="walk-target"):
        target = self.sb.path(name)
        tl.write(os.path.join(target, "app.py"), "print(1)\n")
        tl.write(os.path.join(target, "docs", "readme.txt"), "docs\n")
        tl.write(os.path.join(target, "remote.txt"), "remote\n")
        return target

    def git_target(self, tracked_docs=False):
        target = tl.build_version(self.sb, "before", git=True, tag="ln")
        tl.write(os.path.join(target, "docs", "readme.txt"), "docs\n")
        tl.write(os.path.join(target, "remote.txt"), "remote\n")
        if tracked_docs:
            self.sb.git(["add", "-A"], target)
            self.sb.git(["commit", "-q", "-m", "docs"], target)
        return target

    def use_target(self, target):
        real = safe_io.to_slash(safe_io.realpath(target))
        safe_io.ensure_dir(paths.work_dir(self.deps, tl.RUN_ID), paths.roots(self.deps))
        state = window.new_state(tl.RUN_ID, "audit")
        state.update(target_realpath=real, target_key=paths.target_key(real), data_root=safe_io.to_slash(self.sb.base),
                     data_root_kind="home")
        window.save_state(self.deps, tl.RUN_ID, state)

    def snapshot(self, limits=None):
        return tree_guard.snapshot_envelope(tl.RUN_ID, deps=self.deps, limits=limits)

    def before_record(self):
        path = os.path.join(paths.work_dir(self.deps, tl.RUN_ID), tree_guard.BEFORE_NAME)
        return safe_io.read_json(path, max_bytes=64 * 1024 * 1024)

    def assert_stopped(self, env, expected_paths):
        self.assertEqual((env["exit"], env["ok"], env["cmd"]), (10, False, "tree snapshot"), env["display"])
        self.assertEqual(env["stop"]["code"], CODE)
        self.assertEqual(env["reasons"], [CODE])
        self.assertEqual(env["data"]["link_network"], {"count": len(expected_paths), "paths": sorted(expected_paths), "git": []})
        self.assertIn("ネットワークや装置の場所を指すリンクが %d 件" % len(expected_paths), env["display"][0])
        for rel in sorted(expected_paths)[:tree_guard.LINKS_IN_DISPLAY]:
            self.assertIn("  リンク: " + rel, env["display"])
        self.assertTrue(any(line.startswith("何が起きたか: ") for line in env["display"]))
        self.assertTrue(any(line.startswith("次の手段: ") for line in env["display"]))
        # リンクの先の文字列は、表示にも data にも出さない（封筒の全体に現れない）
        self.assertNotIn(HOST, output.render(env))
        # 事前の記録は書く（状態は ok か検査不能。比べる対象は従来どおり）
        record = self.before_record()
        self.assertEqual(record["link_network"]["count"], len(expected_paths))


class FakeLinks(Base):
    """偽物の行（どの OS でも回る）"""

    def test_walk_network_links_stop(self):
        target = self.walk_target()
        self.use_target(target)
        spellings = {"docs": UNC_DIR, "remote.txt": UNC_FILE}
        with fake_links(target, spellings) as calls:
            env = self.snapshot()
        self.assert_stopped(env, ["docs", "remote.txt"])
        self.assertEqual(calls, [])
        self.assertEqual(self.before_record()["status"], "ok")

    def test_walk_spellings(self):
        # フォルダ・ファイル・NT の接頭辞・拡張長の UNC・/ 2 つのホスト・NT のオブジェクトの名前空間の根
        rows = [
            ("dir-unc", "docs", UNC_DIR),
            ("file-unc", "remote.txt", UNC_FILE),
            ("dir-nt", "docs", NT_UNC),
            ("dir-ext-unc", "docs", EXT_UNC),
            ("dir-slash-host", "docs", SLASH_HOST),
            ("file-nt-device", "remote.txt", NT_DEVICE),
            # LD-100 の (2): . と .. を解くと /net に届く絶対の綴り（どの OS でも止まる）
            ("dir-automount-dot", "docs", AUTOMOUNT_DOT),
            ("file-automount-up", "remote.txt", AUTOMOUNT_UP),
            ("dir-automount-through", "docs", AUTOMOUNT_THROUGH),
            ("nested-automount-dot", "docs/readme.txt", AUTOMOUNT_DOT),
        ]
        if os.name == "nt":
            # LD-98 の (5): Windows では、列挙の外の NT の根と、区切りで始まるほかの綴りも止める
            rows += [("dir-nt-sessions", "docs", NT_SESSIONS), ("dir-rooted", "docs", F + "tmp" + F + "x")]
        else:
            # LD-98 の (5): Windows でない OS では、自動マウントの場所（/net）を止める
            rows += [("dir-automount", "docs", AUTOMOUNT)]
        for row_id, rel, text in rows:
            with self.subTest(id=row_id):
                target = self.walk_target("walk-" + row_id)
                self.use_target(target)
                with fake_links(target, {rel: text}) as calls:
                    env = self.snapshot()
                self.assert_stopped(env, [rel])
                self.assertEqual(calls, [])

    def test_local_spellings_do_not_stop(self):
        # Windows の readlink がローカルの絶対パスに返す形・相対・POSIX の絶対パス（Windows でない OS だけ。Windows では区切りで
        # 始まる綴りを止める。LD-98 の (5)）。対象の外を指すローカルのリンクは従来どおり
        rows = [("ext-drive", EXT_DRIVE), ("relative-up", ".." + B + "outside")]
        if os.name != "nt":
            rows.append(("posix-absolute", F + "tmp" + F + "x"))
        for row_id, text in rows:
            with self.subTest(id=row_id):
                target = self.walk_target("local-" + row_id)
                self.use_target(target)
                with fake_links(target, {"docs": text}) as calls:
                    env = self.snapshot()
                self.assertEqual((env["exit"], env["stop"], env["data"]["link_network"]),
                                 (0, None, {"count": 0, "paths": [], "git": []}),
                                 env["display"])
                self.assertTrue(env["display"][0].startswith("対象の記録: "))
                self.assertEqual(self.before_record()["entries"]["docs"], ["l", safe_io.to_slash(text)])
                self.assertEqual(calls, [])

    def test_link_folders_are_passed(self):
        # LD-100 の (2): リンクの文字列の判定（core/netspell の link_target_network）に、リンクのあるフォルダ（絶対パス）を base として
        # 渡す。walk 方式の直下と下のフォルダ・git 方式の追跡のパスのリンクと経路の途中のリンク・.git のリンク（文字列はローカルの
        # 相対の綴りで、どれも止まらない）
        seen = {}
        original = netspell.link_target_network

        def spy(value, windows=None, base=None):
            seen.setdefault(value, []).append(None if base is None else os.path.normcase(base))
            return original(value, windows=windows, base=base)

        target = self.walk_target("folders-walk")
        self.use_target(target)
        real = safe_io.realpath(target)
        with fake_links(target, {"remote.txt": "t-remote", "docs/readme.txt": "t-readme"}) as calls, \
                mock.patch.object(netspell, "link_target_network", spy):
            env = self.snapshot()
        self.assertEqual((env["exit"], calls), (0, []), env["display"])
        self.assertEqual(seen.pop("t-remote"), [os.path.normcase(real)])
        self.assertEqual(seen.pop("t-readme"), [os.path.normcase(os.path.join(real, "docs"))])
        target = self.git_target(tracked_docs=True)
        self.use_target(target)
        real = safe_io.realpath(target)
        with fake_links(target, {"docs": "t-docs", "remote.txt": "t-tracked"}) as calls, \
                mock.patch.object(netspell, "link_target_network", spy):
            env = self.snapshot()
        self.assertEqual((env["exit"], calls), (0, []), env["display"])
        # LD-108 の (2): リンクの文字列は git を呼ぶ前の走査で判定し、同じ相対パスは 1 回だけ判定する（索引に docs/readme.txt が
        # あって docs が未追跡のリンクとして一覧に載り、追跡のパスの途中のリンクにもなるが、判定は 1 回。リンクのあるフォルダ〔根〕を渡す）
        self.assertEqual(seen.pop("t-docs"), [os.path.normcase(real)])
        self.assertEqual(seen.pop("t-tracked"), [os.path.normcase(real)])
        with fake_links(target, {".git": "t-git"}) as calls, mock.patch.object(netspell, "link_target_network", spy):
            env = self.snapshot()
        self.assertEqual((env["exit"], env["data"]["reasons"], calls), (12, ["git_dir_link"], []), env["display"])
        self.assertEqual(seen.pop("t-git"), [os.path.normcase(real)])
        # 実物のファイルとフォルダ（リンクでないもの）は判定に回らない
        self.assertEqual(seen, {})

    def test_relative_automount_posix(self):
        # LD-100 の (2): Windows でない OS では、相対の文字列をリンクのあるフォルダと結んで解き、/net に届くリンクで止まる（../ を根の
        # 上まで重ねた綴り・下のフォルダのリンク・途中で /net を通って戻る綴り）。解いてもローカルに届く相対の綴りでは止まらない
        if os.name == "nt":
            self.skipTest("環境: Windows ではリンクのあるフォルダが / で始まらず、相対の文字列は Windows の規則で判定する"
                          "（Linux の selftest で確かめる）")
        rows = [
            ("root-up", "docs", UP * 64 + "net" + F + HOST + F + "s", True),
            ("nested-up", "docs/readme.txt", UP * 64 + "net" + F + HOST, True),
            ("through", "remote.txt", UP * 64 + "net" + F + HOST + F + UP + UP + "tmp", True),
            ("local-up", "docs", UP * 64 + "tmp" + F + "x", False),
            ("local-sibling", "docs", "net" + F + HOST, False),
        ]
        for row_id, rel, text, stops in rows:
            with self.subTest(id=row_id):
                target = self.walk_target("posix-rel-" + row_id)
                self.use_target(target)
                with fake_links(target, {rel: text}) as calls:
                    env = self.snapshot()
                if stops:
                    self.assert_stopped(env, [rel])
                else:
                    self.assertEqual((env["exit"], env["data"]["link_network"]["count"]), (0, 0), env["display"])
                self.assertEqual(calls, [])

    def test_git_untracked_links_stop(self):
        # LD-108 の (2): リンクの文字列は、無視の判定の git を呼ぶ前の走査で判定する。当たれば記録を作らずに止める（前は記録を
        # 作り終えてから止めたので、記録の状態は ok だった）
        target = self.git_target()
        self.use_target(target)
        with fake_links(target, {"docs": UNC_DIR, "remote.txt": NT_UNC}) as calls:
            env = self.snapshot()
        self.assert_stopped(env, ["docs", "remote.txt"])
        self.assertEqual(calls, [])
        record = self.before_record()
        self.assertEqual((record["status"], record["method"], record["reasons"]), ("unverifiable", "git", ["worktree_link_network"]))

    def test_git_link_on_the_path_of_tracked_files(self):
        # 追跡のファイル docs/readme.txt の途中の docs がリンク。ネットワークの綴りなら走査が見つけて止め（LD-108 の (2)）、ローカルの
        # 文字列なら記録に進み、途中のリンクの下の追跡のファイルを開かずに lp と記録する
        target = self.git_target(tracked_docs=True)
        self.use_target(target)
        with fake_links(target, {"docs": EXT_UNC}) as calls:
            env = self.snapshot()
        self.assert_stopped(env, ["docs"])
        self.assertEqual(calls, [])
        self.assertEqual(self.before_record()["reasons"], ["worktree_link_network"])
        with fake_links(target, {"docs": "elsewhere"}) as calls:
            env = self.snapshot()
        self.assertEqual((env["exit"], calls), (0, []), env["display"])
        record = self.before_record()
        self.assertEqual((record["entries"]["docs/readme.txt"], record["entries"]["docs"]), (["lp"], ["l", "elsewhere"]))

    def test_git_area_link(self):
        # git のフォルダの中のリンク: git を呼ぶ前の git_ro の確かめ（LD-97 の (3)。git のフォルダの全体を lstat でたどる）が
        # 見つけ、git を呼ばずに止める。B06 は git の値の所の名前（.git/ の頭つき）として記録する
        target = self.git_target()
        self.use_target(target)
        refs = os.path.normcase(os.path.join(target, ".git", "refs"))
        original_lstat = git_ro._meta_lstat
        original_readlink = git_ro._meta_readlink

        def meta_lstat(path):
            return (_LinkStat(), False) if os.path.normcase(os.path.abspath(path)) == refs else original_lstat(path)

        def meta_readlink(path):
            return UNC_DIR if os.path.normcase(os.path.abspath(path)) == refs else original_readlink(path)

        with fake_links(target, {".git/refs": UNC_DIR}) as calls, \
                mock.patch.object(git_ro, "_meta_lstat", meta_lstat), mock.patch.object(git_ro, "_meta_readlink", meta_readlink):
            env = self.snapshot()
        self.assertEqual(calls, [])
        self.assertEqual((env["exit"], env["stop"]["code"]), (10, CODE), env["display"])
        self.assertEqual(env["data"]["link_network"], {"count": 1, "paths": [], "git": [".git/refs"]})
        self.assertEqual((env["data"]["status"], env["data"]["reasons"]), ("unverifiable", ["git_network"]))
        self.assertNotIn(HOST, output.render(env))

    def test_dot_git_link_is_unverifiable_and_stops(self):
        # .git がネットワークの綴りのリンク: 記録は検査不能（git_dir_link）のまま、B06 は TARGET_LINK_NETWORK で止める
        target = self.git_target()
        self.use_target(target)
        with fake_links(target, {".git": UNC_DIR}) as calls:
            env = self.snapshot()
        self.assert_stopped(env, [".git"])
        self.assertEqual(calls, [])
        self.assertEqual(env["data"]["status"], "unverifiable")
        self.assertIn("対象の記録: 検査不能（.git がリンクです）", env["display"])
        self.assertEqual(self.before_record()["reasons"], ["git_dir_link"])

    def test_limit_stop_keeps_links_seen_before(self):
        # 上限で記録を打ち切っても、それまでに見たネットワークの綴りのリンクで止める（黙って捨てない）
        target = self.sb.path("limit-target")
        tl.write(os.path.join(target, "a-link", "x.txt"), "x\n")
        tl.write(os.path.join(target, "b.txt"), "b\n")
        self.use_target(target)
        with fake_links(target, {"a-link": UNC_DIR}) as calls:
            env = self.snapshot(limits={"entries": 1})
        self.assert_stopped(env, ["a-link"])
        self.assertEqual(calls, [])
        self.assertEqual((env["data"]["status"], env["data"]["reasons"]), ("unverifiable", ["limit_entries"]))
        self.assertIn("対象の記録: 検査不能（記録の件数が上限を超えました）", env["display"])

    def test_display_lists_up_to_the_limit(self):
        target = self.sb.path("many-target")
        names = ["l%02d.txt" % i for i in range(tree_guard.LINKS_IN_DISPLAY + 2)]
        for name in names:
            tl.write(os.path.join(target, name), "x\n")
        self.use_target(target)
        with fake_links(target, dict((name, UNC_FILE) for name in names)):
            env = self.snapshot()
        self.assert_stopped(env, names)
        listed = [line for line in env["display"] if line.startswith("  リンク: ")]
        self.assertEqual(listed, ["  リンク: " + name for name in names[:tree_guard.LINKS_IN_DISPLAY]])
        self.assertIn("  ほか 2 件", env["display"])

    def test_b30_record_keeps_comparable_digest(self):
        # 事後の記録（B30 の take_snapshot）にも数を残すが、比べる対象（digest）には入れない
        target = self.walk_target()
        with fake_links(target, {"docs": UNC_DIR}):
            first = tree_guard.take_snapshot(target, deps=self.deps)
        second = tree_guard.take_snapshot(target, deps=self.deps)
        self.assertEqual(first["link_network"]["count"], 1)
        self.assertEqual(second["link_network"]["count"], 0)
        with fake_links(target, {"docs": UNC_DIR}):
            third = tree_guard.take_snapshot(target, deps=self.deps)
        self.assertEqual(tree_guard.compare(first, third)["result"], tree_guard.UNCHANGED)

    def test_shown_replaces_control_characters(self):
        self.assertEqual(tree_guard._shown("a" + chr(7) + "b" + chr(0x202E) + "c" + chr(0x7F)), "a�b�c�")
        self.assertEqual(tree_guard._shown("docs/日本"), "docs/日本")


class ScanBeforeGit(Base):
    """LD-109 の (2): 作業ツリーの走査は、最初の git の呼び出し（git_ro の中の版と設定の読み取りを含む）より前に動く。作業ツリーの
    リンクがネットワークの綴り（偽物）なら、git を 1 つも起動せずに止まる（git の起動はすべて git_ro._spawn を通るので、そこで数える）"""

    @contextlib.contextmanager
    def spawned(self):
        calls = []
        original = git_ro._spawn

        def spy(exe, argv, *args, **kwargs):
            calls.append(list(argv))
            return original(exe, argv, *args, **kwargs)

        with mock.patch.object(git_ro, "_spawn", spy):
            yield calls

    def test_b06_stops_before_any_git(self):
        target = self.git_target(tracked_docs=True)
        self.use_target(target)
        with self.spawned() as calls, fake_links(target, {"docs": UNC_DIR}) as followed:
            env = self.snapshot()
        self.assertEqual((calls, followed), ([], []))
        self.assert_stopped(env, ["docs"])
        record = self.before_record()
        self.assertEqual((record["method"], record["reasons"], record["git"]), ("git", ["worktree_link_network"], None))
        # 対照: リンクが無ければ、同じ見張りの下で git を起動する（表の ls-files -s を含む）
        with self.spawned() as calls:
            env = self.snapshot()
        self.assertEqual((env["exit"], env["data"]["status"]), (0, "ok"), env["display"])
        self.assertTrue(any("ls-files" in argv for argv in calls), calls)

    def test_b30_stops_before_any_git(self):
        target = self.git_target(tracked_docs=True)
        self.use_target(target)
        self.assertEqual(self.snapshot()["exit"], 0)
        with self.spawned() as calls, fake_links(target, {"docs": UNC_DIR}) as followed:
            env = tree_guard.verify_envelope(tl.RUN_ID, deps=self.deps)
        self.assertEqual((calls, followed), ([], []))
        self.assertEqual((env["exit"], env["data"]["result"], env["data"]["reasons"]), (12, "unverifiable", ["worktree_link_network"]),
                         env["display"])
        self.assertNotIn(HOST, output.render(env))


@contextlib.contextmanager
def scripted_link(root, rel, texts):
    """rel（実物は通常のファイル）を、読むたびに texts の次の文字列を返すリンクに見せる（最後の文字列を繰り返す）。tree_guard の
    _readlink そのものを差し替えるので、区切りを / にする前の綴り（\\ を含む文字列）もそのまま見せられる。読んだ文字列の並びを返す"""
    key = _fold(os.path.join(root, *rel.split("/")))
    seen = []
    original_lstat = tree_guard._lstat
    original_readlink = tree_guard._readlink

    def lstat(path):
        return (_LinkStat(), False) if _fold(path) == key else original_lstat(path)

    def readlink(path):
        if _fold(path) != key:
            return original_readlink(path)
        text = texts[min(len(seen), len(texts) - 1)]
        seen.append(text)
        return text

    with mock.patch.object(tree_guard, "_lstat", lstat), mock.patch.object(tree_guard, "_readlink", readlink):
        yield seen


class LinkTextRecord(Base):
    """LD-109 の (7): リンクの文字列は戻せる形で記録する（UTF-8 で表せないときは ["l", \\ を \\\\ にして表せないバイトを \\xNN に
    した文字列, "b"]）。表せないバイトだけが違う差し替えも、もともと \\x と 16 進を含む表せる文字列との差し替えも、B30 が変化として
    報告する。ネットワークの判定は今のまま（サロゲートを U+FFFD にした文字列）"""

    def raw(self, low):
        """表せない文字列（Windows は対にならないサロゲート、ほかの OS は不正なバイトを os.fsdecode で戻したもの）"""
        if os.name == "nt":
            return "x" + chr(0xD800 + low)
        return os.fsdecode(b"x" + bytes([0xE0 + low]))

    def recorded(self, low):
        """raw(low) の記録の文字列（元のバイト列を UTF-8 として解き、表せないバイトを \\xNN にしたもの）"""
        if os.name == "nt":
            data = chr(0xD800 + low).encode("utf-8", "surrogatepass")
        else:
            data = bytes([0xE0 + low])
        return "x" + "".join(B + "x%02x" % byte for byte in data)

    def entry(self, low):
        """raw(low) の記録（印 b つき）"""
        return ["l", self.recorded(low), "b"]

    def verify(self):
        return tree_guard.verify_envelope(tl.RUN_ID, deps=self.deps)

    def test_b30_sees_a_swap_of_unrepresentable_bytes(self):
        for method in ("walk", "git"):
            with self.subTest(method=method):
                target = self.walk_target("record-walk") if method == "walk" else self.git_target()
                self.use_target(target)
                with fake_links(target, {"docs": self.raw(9)}) as calls:
                    env = self.snapshot()
                self.assertEqual((env["exit"], calls), (0, []), env["display"])
                self.assertEqual(self.before_record()["entries"]["docs"], self.entry(9))
                # 同じ文字列なら差分 0
                with fake_links(target, {"docs": self.raw(9)}):
                    env = self.verify()
                self.assertEqual((env["exit"], env["data"]["result"]), (0, "unchanged"), env["display"])
                # 表せないバイトだけが違う文字列に差し替えると、変化として報告する（前は両方とも U+FFFD の記録で差分 0 だった）
                with fake_links(target, {"docs": self.raw(8)}) as calls:
                    env = self.verify()
                self.assertEqual((env["exit"], env["data"]["result"], calls), (12, "changed", []), env["display"])
                self.assertIn({"area": "worktree", "path": "docs", "change": "modified"}, env["data"]["changes"])

    def test_representable_text_is_unchanged(self):
        # 表せる文字列の記録は今のまま
        target = self.walk_target("record-plain")
        self.use_target(target)
        with fake_links(target, {"docs": "t-" + chr(0x65E5) + "x"}):
            self.assertEqual(self.snapshot()["exit"], 0)
        self.assertEqual(self.before_record()["entries"]["docs"], ["l", "t-" + chr(0x65E5) + "x"])

    def test_network_judgment_is_unchanged(self):
        # 表せない文字が混じったネットワークの綴りも、今と同じく止まる（判定はサロゲートを U+FFFD にした文字列）。記録は JSON に書ける
        target = self.walk_target("record-network")
        self.use_target(target)
        with fake_links(target, {"docs": UNC_DIR + self.raw(9)}) as calls:
            env = self.snapshot()
        self.assertEqual(calls, [])
        self.assert_stopped(env, ["docs"])
        entry = self.before_record()["entries"]["docs"]
        self.assertEqual((entry[0], entry[2]), ("l", "b"))
        self.assertTrue(entry[1].endswith(self.recorded(9)), entry[1])

    def test_not_confused_with_a_plain_text_of_escapes(self):
        # LD-109 の (7) の残り: 表せない文字列の記録の文字列（\xNN の並び）と、もともとその並びを含む表せる文字列は、印 b で分かれる
        # （前は同じ記録になり、その差し替えを B30 が見なかった）。_readlink を直に差し替えて、区切りを / にする前の綴りを見せる
        target = self.walk_target("record-confusion")
        self.use_target(target)
        plain = self.recorded(9)
        with scripted_link(target, "docs", [self.raw(9)]):
            self.assertEqual(self.snapshot()["exit"], 0)
        self.assertEqual(self.before_record()["entries"]["docs"], self.entry(9))
        with scripted_link(target, "docs", [plain]):
            env = self.verify()
        self.assertEqual((env["exit"], env["data"]["result"]), (12, "changed"), env["display"])
        self.assertIn({"area": "worktree", "path": "docs", "change": "modified"}, env["data"]["changes"])
        after = safe_io.read_json(os.path.join(paths.work_dir(self.deps, tl.RUN_ID), tree_guard.AFTER_NAME), max_bytes=64 * 1024 * 1024)
        self.assertEqual(after["entries"]["docs"], ["l", plain])

    def test_entry_form_is_one_to_one(self):
        # 戻せる形は、元のバイト列ごとに 1 つに決まる（もともとの \ は \\ に、表せないバイトは \xNN に）
        if os.name == "nt":
            first, second = "a" + B + "x" + chr(0xD800), "a" + chr(0xD800) + B + "x"
            self.assertEqual(tree_guard._link_entry(first), ["l", "a" + B + B + "x" + B + "xed" + B + "xa0" + B + "x80", "b"])
        else:
            first = os.fsdecode(b"a" + bytes([92]) + b"xe9" + bytes([0xE9]))
            second = os.fsdecode(b"a" + bytes([0xE9]) + bytes([92]) + b"xe9")
            self.assertEqual(tree_guard._link_entry(first), ["l", "a" + B + B + "xe9" + B + "xe9", "b"])
        self.assertNotEqual(tree_guard._link_entry(first), tree_guard._link_entry(second))
        self.assertEqual(tree_guard._link_entry("a" + B + "xe9"), ["l", "a" + B + "xe9"])
        self.assertEqual(tree_guard._link_entry(None), ["l", None])

    def test_real_symlink_bytes(self):
        # Windows でない OS の実物: 不正なバイトを持つシンボリックリンクの文字列（ローカルの相対）を差し替える
        if os.name == "nt":
            self.skipTest("環境: Windows では不正なバイトの文字列のシンボリックリンクを作れない（偽物の行で確かめる）")
        target = self.walk_target("record-real")
        link = os.path.join(target, "lnk")
        try:
            os.symlink(b"x" + bytes([0xE9]), os.fsencode(link))
        except (OSError, NotImplementedError):
            self.skipTest("環境: シンボリックリンクを作れない")
        self.use_target(target)
        self.assertEqual(self.snapshot()["exit"], 0)
        self.assertEqual(self.before_record()["entries"]["lnk"], ["l", "x" + B + "xe9", "b"])
        os.remove(link)
        os.symlink(b"x" + bytes([0xE8]), os.fsencode(link))
        env = self.verify()
        self.assertEqual((env["exit"], env["data"]["result"]), (12, "changed"), env["display"])
        self.assertIn({"area": "worktree", "path": "lnk", "change": "modified"}, env["data"]["changes"])


class JudgeKey(Base):
    """LD-109 の (8): リンクの判定の鍵は (相対パス, 文字列)。git を呼ぶ前の走査と記録の段で読んだ文字列が違えば、記録の段の文字列も
    判定する（同じ文字列なら 1 回だけ判定する）"""

    def changing_link(self, root, rel, texts):
        return scripted_link(root, rel, texts)

    def test_text_read_again_is_judged(self):
        # 走査で読んだときはローカルの文字列、記録の段で読み直したときはネットワークの綴り（診断の間の差し替え）。前は相対パスだけを
        # 鍵にしたので、読み直した文字列を判定しなかった
        target = self.git_target()
        self.use_target(target)
        with self.changing_link(target, "remote.txt", ["elsewhere", UNC_FILE]) as seen:
            env = self.snapshot()
        self.assertEqual(seen, ["elsewhere", UNC_FILE])
        self.assert_stopped(env, ["remote.txt"])

    def test_same_text_is_judged_once(self):
        target = self.git_target()
        self.use_target(target)
        judged = []
        original = netspell.link_target_network

        def spy(value, windows=None, base=None):
            judged.append(value)
            return original(value, windows=windows, base=base)

        with self.changing_link(target, "remote.txt", ["t-same"]) as seen, mock.patch.object(netspell, "link_target_network", spy):
            env = self.snapshot()
        self.assertEqual((env["exit"], seen), (0, ["t-same", "t-same"]), env["display"])
        self.assertEqual(judged.count("t-same"), 1)


class RealLinks(Base):
    """実物のリンクの行"""

    def test_local_link_outside_does_not_stop(self):
        target = self.walk_target()
        link = os.path.join(target, "out")
        if not make_dir_link(self.outside, link):
            self.skipTest("環境: フォルダへのリンクを作れない")
        self.made.append(link)
        self.use_target(target)
        env = self.snapshot()
        self.assertEqual((env["exit"], env["data"]["link_network"]["count"]), (0, 0), env["display"])
        entry = self.before_record()["entries"]["out"]
        self.assertEqual(entry[0], "l")
        if os.name == "nt":
            # junction の readlink は拡張長の接頭辞の付いたドライブ文字の形（ネットワークの綴りとして扱わない）
            self.assertTrue(netspell.local_drive_spelling(entry[1]), entry[1])
        self.assertFalse(netspell.link_target_network(entry[1]))

    def _network_symlinks(self, target, rows):
        if os.name == "nt":
            self.skipTest("環境: Windows ではネットワークの綴りのリンクを作らない（たどると名前解決と SMB が起き得る。偽物の行で確かめる）")
        for rel, text in rows:
            link = os.path.join(target, rel)
            try:
                os.symlink(text, link)
            except (OSError, NotImplementedError):
                self.skipTest("環境: シンボリックリンクを作れない")
            self.made.append(link)

    def test_network_symlinks_stop_walk(self):
        target = self.walk_target()
        rows = (("net-dir", UNC_DIR), ("net-file.txt", UNC_FILE), ("net-nt", NT_UNC), ("net-ext", EXT_UNC), ("net-slash", SLASH_HOST))
        self._network_symlinks(target, rows)
        self.use_target(target)
        env = self.snapshot()
        self.assert_stopped(env, [rel for rel, _text in rows])

    def test_network_symlink_tracked_by_git_stops(self):
        # 対象のリポジトリにコミットしたリンク（N2 の前提: core.symlinks・リンクを保つ展開）
        target = self.git_target()
        self._network_symlinks(target, (("shared", UNC_DIR),))
        self.sb.git(["add", "-A"], target)
        self.sb.git(["commit", "-q", "-m", "link"], target)
        self.use_target(target)
        env = self.snapshot()
        self.assert_stopped(env, ["shared"])
        self.assertEqual(self.before_record()["method"], "git")


if __name__ == "__main__":
    unittest.main()
