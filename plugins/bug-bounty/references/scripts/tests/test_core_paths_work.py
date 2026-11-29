# core/paths の作業フォルダ W の基点と分かれた形の記録の場所の試験（12-desktop-cowork-design の 3.4.2・13-desktop-contracts の 4.1）
# - 起動した venv の場所から基点を求める（base_from_prefix）・W を基点から求める（work_folder_of_base）
# - W の確かめ（work_folder_problems）の各規則（版管理の印・直下のふつうのファイル・W/.claude の中身・リンク・ネットワークの綴り・
#   ホームとの重なり・プラグインのフォルダの W_OK）と、B04 の「対象が W の直下」（work_target_problem。W の実行かは面の記録と
#   base_kind のどちらかで決める）
# - 記録の名前が core/surface の定数と同じこと・パスの関数の形
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import os
import shutil
import tempfile
import unittest
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import paths, safe_io, surface  # noqa: E402
from core.deps import Deps  # noqa: E402

RUN = "r20261129T010203Z-1a2b3c4d"
SID = "s-1"
REL = (".claude", ".local", "plugins", "bug-bounty")
# 差し替える前の W_OK の確かめ（試験の多くは paths.plugin_writable を偽にする。プラグインのフォルダは開発の木で書けるため）
REAL_PLUGIN_WRITABLE = paths.plugin_writable


def _link_dir(target, link):
    """Windows はシンボリックリンクの代わりに junction（権限が要らない）でフォルダのリンクを作る"""
    if os.name == "nt":
        import _winapi

        _winapi.CreateJunction(target, link)
        return
    os.symlink(target, link, target_is_directory=True)


def _unlink_dir(link):
    """リンクそのものだけを外す（先には触れない。Windows の junction は rmdir で外す）"""
    if os.name == "nt":
        os.rmdir(link)
    else:
        os.remove(link)


class Names(unittest.TestCase):
    def test_names_match_surface(self):
        # surface は paths を import するので、paths は名前を自分で持つ（同じ値であること）
        for name in ("ANCHOR_NAME", "SPLIT_WINDOW_NAME", "CANARY_SEEN_DIR", "CANARY_FAIL_NAME", "HOOKRUN_DIR", "SEALED_SPLIT_DIR"):
            with self.subTest(name=name):
                self.assertEqual(getattr(paths, name), getattr(surface, name))

    def test_builders(self):
        deps = Deps(home_base=os.path.join(tempfile.gettempdir(), "bb-names", *REL))
        base = paths.home_base(deps)
        session = os.path.join(base, "control", SID)
        root_sha = "ab" * 32
        self.assertEqual(paths.anchor_path(deps, SID), os.path.join(session, "split.json"))
        self.assertEqual(paths.split_window_path(deps, SID), os.path.join(session, "split-window.json"))
        self.assertEqual(paths.canary_seen_dir(deps, SID), os.path.join(session, "canary-seen"))
        self.assertEqual(paths.canary_seen_path(deps, SID, root_sha), os.path.join(session, "canary-seen", root_sha + ".json"))
        self.assertEqual(paths.canary_fail_path(deps, SID), os.path.join(session, "canary.fail"))
        self.assertEqual(paths.hookrun_root(deps), os.path.join(base, "hookrun"))
        self.assertEqual(paths.hookrun_dir(deps, RUN), os.path.join(base, "hookrun", RUN))
        self.assertEqual(paths.hookrun_venv_dir(deps, RUN), os.path.join(base, "hookrun", RUN, ".venv"))
        self.assertEqual(paths.sealed_split_path(deps, SID), os.path.join(base, "sealed-ended", "split", SID + ".json"))
        # 形の違う値は使わない（パスを組み立てない）
        for call in (lambda: paths.canary_seen_path(deps, SID, "AB" * 32), lambda: paths.canary_seen_path(deps, SID, "../x"),
                     lambda: paths.hookrun_dir(deps, "../r"), lambda: paths.anchor_path(deps, "a/b"), lambda: paths.sealed_split_path(deps, "..")):
            with self.assertRaises(ValueError):
                call()


class BaseFromPrefix(unittest.TestCase):
    def test_shapes(self):
        root = os.path.join(tempfile.gettempdir(), "bb-prefix", "W")
        base = os.path.join(root, *REL)
        good = os.path.join(base, "work", RUN, ".venv")
        self.assertEqual(paths.base_from_prefix(good), base)
        self.assertEqual(paths.work_folder_of_base(base), root)
        self.assertEqual(paths.work_base_of(root), base)
        bad = [
            None,
            "",
            os.path.join(base, "work", RUN, "venv"),
            os.path.join(base, "work", "r1", ".venv"),
            os.path.join(base, "hookrun", RUN, ".venv"),
            os.path.join(root, ".claude", ".local", "plugins", "other", "work", RUN, ".venv"),
            os.path.join(root, ".claude", "plugins", "bug-bounty", "work", RUN, ".venv"),
            # 基点の形でない venv の場所（試験の python の sys.prefix は selftest で基点の形になるので使わない）
            os.path.join(root, "venv"),
        ]
        for value in bad:
            with self.subTest(value=value):
                self.assertIsNone(paths.base_from_prefix(value))
        for value in (None, "", os.path.join(root, "x"), os.path.join(root, ".claude", ".local", "plugins")):
            with self.subTest(base=value):
                self.assertIsNone(paths.work_folder_of_base(value))


class BaseKind(unittest.TestCase):
    """python の側の基点の種類（起動した venv の場所から。B03 の state.surface に頼らない）"""

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-kind-"))
        self.base = os.path.join(self.tmp, "W", *REL)
        self.prefix = os.path.join(self.base, "work", RUN, ".venv")
        os.makedirs(self.prefix)
        self.home = os.path.join(self.tmp, "home", *REL)
        os.makedirs(self.home)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_kinds(self):
        deps = Deps(home_base=self.base)
        self.assertEqual(paths.base_kind(deps, prefix=self.prefix, home=self.base), "home")
        self.assertEqual(paths.base_kind(deps, prefix=self.prefix, home=self.home), "work")
        # 綴りが違っても同じフォルダなら同じ基点（実体パスで比べる）
        spelled = os.path.join(self.tmp, "W", ".", *REL)
        self.assertEqual(paths.base_kind(Deps(home_base=spelled), prefix=self.prefix, home=self.home), "work")

    def test_undecided(self):
        deps = Deps(home_base=self.base)
        # 既定の sys.prefix（試験の venv か、selftest のホーム側の基点の work/<run_id>/.venv）は、この試験の一時の基点と違う・
        # venv の場所が基点の形でない・deps の基点と違う・deps に基点が無い
        self.assertIsNone(paths.base_kind(deps))
        self.assertIsNone(paths.base_kind(deps, prefix=os.path.join(self.tmp, "venv"), home=self.home))
        self.assertIsNone(paths.base_kind(Deps(home_base=self.home), prefix=self.prefix, home=self.home))
        self.assertIsNone(paths.base_kind(Deps(), prefix=self.prefix, home=self.home))


class WorkFolderBase(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-wf-"))
        self.w = os.path.join(self.tmp, "W")
        os.makedirs(os.path.join(self.w, "target"))
        self.home = os.path.join(self.tmp, "home", *REL)
        patcher = mock.patch.object(paths, "plugin_writable", return_value=False)
        self.writable = patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, *parts):
        path = os.path.join(self.w, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("x\n")
        return path

    def problems(self, folder=None, home=None):
        return paths.work_folder_problems(self.w if folder is None else folder, paths.plugin_root(), self.home if home is None else home)


class WorkFolderRules(WorkFolderBase):
    def test_clean_folder_passes(self):
        self.assertEqual(self.problems(), [])
        os.makedirs(os.path.join(self.w, *REL))
        os.makedirs(os.path.join(self.w, ".claude", ".local", "plugins", "other-plugin", "data"))
        self.write(".DS_Store")
        self.write("desktop.ini")
        self.write("Thumbs.db")
        self.assertEqual(self.problems(), [])

    def test_vcs_markers_in_w_and_above(self):
        for marker in paths.VCS_MARKERS:
            for where in ("w", "parent"):
                with self.subTest(marker=marker, where=where):
                    folder = self.w if where == "w" else self.tmp
                    path = os.path.join(folder, marker)
                    if marker in (".git", "CVS", ".svn"):
                        os.makedirs(path)
                    else:
                        with open(path, "w", encoding="utf-8") as handle:
                            handle.write("x\n")
                    try:
                        self.assertIn(paths.W_VCS, self.problems())
                    finally:
                        if os.path.isdir(path):
                            os.rmdir(path)
                        else:
                            os.remove(path)
        self.assertEqual(self.problems(), [])

    def test_root_entries(self):
        for name in ("notes.txt", "package.json", ".env", "Makefile"):
            with self.subTest(name=name):
                path = self.write(name)
                self.assertEqual(self.problems(), [paths.W_ROOT_ENTRY])
                os.remove(path)
        # 大文字小文字だけが違う .claude（大文字小文字を区別しないファイルシステムでは .claude として読まれ得る）
        os.makedirs(os.path.join(self.w, ".Claude"))
        self.assertIn(paths.W_ROOT_ENTRY, self.problems())

    def test_root_link(self):
        outside = os.path.join(self.tmp, "outside")
        os.makedirs(outside)
        _link_dir(outside, os.path.join(self.w, "linked"))
        self.assertEqual(self.problems(), [paths.W_ROOT_ENTRY])

    def test_claude_contents(self):
        cases = [
            (".claude", "settings.json"),
            (".claude", "settings.local.json"),
            (".claude", "CLAUDE.md"),
            (".claude", "skills", "x", "SKILL.md"),
            (".claude", ".local", "other.txt"),
            (".claude", ".local", "cache", "x"),
        ]
        for parts in cases:
            with self.subTest(parts=parts):
                path = self.write(*parts)
                self.assertEqual(self.problems(), [paths.W_CLAUDE])
                shutil.rmtree(os.path.join(self.w, ".claude"))
                self.assertFalse(os.path.exists(path))
        # 基点がフォルダでない・.local や plugins がフォルダでない
        for parts in ((".claude", ".local", "plugins", "bug-bounty"), (".claude", ".local", "plugins"), (".claude", ".local")):
            with self.subTest(file=parts):
                self.write(*parts)
                self.assertEqual(self.problems(), [paths.W_CLAUDE])
                shutil.rmtree(os.path.join(self.w, ".claude"))

    def test_claude_links(self):
        outside = os.path.join(self.tmp, "outside")
        os.makedirs(outside)
        for parts in ((".claude",), (".claude", ".local"), (".claude", ".local", "plugins"), (".claude", ".local", "plugins", "bug-bounty")):
            with self.subTest(parts=parts):
                link = os.path.join(self.w, *parts)
                os.makedirs(os.path.dirname(link), exist_ok=True)
                _link_dir(outside, link)
                try:
                    self.assertEqual(self.problems(), [paths.W_CLAUDE])
                finally:
                    _unlink_dir(link)
                    if parts != (".claude",):
                        shutil.rmtree(os.path.join(self.w, ".claude"))
                self.assertTrue(os.path.isdir(outside))
        self.assertEqual(self.problems(), [])

    def test_spelling_and_location(self):
        self.assertEqual(self.problems("relative/W"), [paths.W_NOT_ABSOLUTE])
        self.assertEqual(self.problems(""), [paths.W_NOT_ABSOLUTE])
        for value in (self.w + '"x', self.w + "\nx", self.w + "\x7f"):
            with self.subTest(value=value):
                self.assertEqual(self.problems(value), [paths.W_CHARS])
        # ネットワークの綴りは文字列だけで判定し、OS に渡さない（存在の確かめより前に返る）
        sep = os.sep
        for value in (sep + sep + "server" + sep + "share" + sep + "W", "/" + "/srv/share/W"):
            with self.subTest(network=value):
                self.assertEqual(self.problems(value), [paths.W_NETWORK])
        if os.name != "nt":
            self.assertEqual(self.problems("/" + "net/host/W"), [paths.W_NETWORK])
        root = os.path.abspath(os.sep)
        self.assertEqual(self.problems(root), [paths.W_ROOT])
        self.assertEqual(self.problems(os.path.join(self.tmp, "missing")), [paths.W_MISSING])

    def test_home_overlap(self):
        # ホームが W そのものか W の下（W の基点がホーム側の基点と重なる）
        home_dir = os.path.join(self.w, "user")
        os.makedirs(home_dir)
        self.assertEqual(self.problems(home=os.path.join(home_dir, *REL)), [paths.W_HOME])
        self.assertEqual(self.problems(home=os.path.join(self.w, *REL)), [paths.W_HOME])
        # W がホームの下にあるのはよい（仮想マシンのホームの下に W を置く作りを止めない）
        self.assertEqual(self.problems(home=os.path.join(self.tmp, *REL)), [])

    def test_plugin_writable(self):
        self.writable.return_value = True
        self.assertEqual(self.problems(), [paths.W_PLUGIN_WRITABLE])
        # どの場所が書けても止める（ルート・references・ENTRY とその上のフォルダ・hooks）
        root = paths.plugin_root()
        for part in paths.PLUGIN_READONLY_PARTS:
            target = os.path.join(root, *part.split("/")) if part else root
            with self.subTest(part=part):
                self.writable.side_effect = lambda path, target=target: os.path.normcase(path) == os.path.normcase(target)
                self.assertEqual(self.problems(), [paths.W_PLUGIN_WRITABLE])
        self.writable.side_effect = None
        self.writable.return_value = False
        self.assertEqual(paths.work_folder_problems(self.w, None, self.home), [paths.W_PLUGIN_WRITABLE])
        self.assertEqual(set(paths.PLUGIN_READONLY_PARTS) >= {"", "references", "hooks"}, True)

    def test_real_writable_check_uses_access(self):
        # 書かずに確かめる（12 の 3.4.2 の 2・LD-128 の (5) の L-3）: access の W_OK・持ち主・root
        class St(object):
            st_uid = 1234

        rows = [
            # (access の答え, 今の利用者の uid〔None は POSIX の uid が無い OS〕, 持ち主の uid, 書き換えられるか)
            (True, None, None, True),
            (False, None, None, False),
            (False, 999, 1234, False),
            (False, 1234, 1234, True),
            (False, 0, 1234, True),
        ]
        for answer, uid, owner, expected in rows:
            with self.subTest(access=answer, uid=uid, owner=owner):
                geteuid = None if uid is None else (lambda uid=uid: uid)
                with mock.patch.object(paths.os, "access", return_value=answer) as access, \
                        mock.patch.object(paths.os, "geteuid", geteuid, create=True):
                    self.assertEqual(REAL_PLUGIN_WRITABLE("x", St() if owner else None), expected)
                access.assert_called_once_with("x", os.W_OK)
        # 持ち主を lstat で確かめる（st を渡さないとき。無い場所は書けない側）
        with mock.patch.object(paths.os, "access", return_value=False), mock.patch.object(paths.os, "geteuid", lambda: 4321, create=True):
            self.assertFalse(REAL_PLUGIN_WRITABLE(os.path.join(self.tmp, "missing")))


class PluginTree(unittest.TestCase):
    """L-3: プラグインのルートと、ダイジェストの部分の下の全部のファイルとフォルダを、書き換えられないことで確かめる"""

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-ptree-"))
        self.root = os.path.join(self.tmp, "plugin")
        for rel in ("hooks/hooks.json", "references/safety/a.json", "references/scripts/entry/bb.sh", "references/scripts/core/x.py",
                    "references/scripts/core/__pycache__/x.cpython-312.pyc", "skills/s/SKILL.md"):
            path = os.path.join(self.root, *rel.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as handle:
                handle.write(b"x\n")
        self.flagged = set()
        patcher = mock.patch.object(paths, "plugin_writable", side_effect=self.writable)
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def writable(self, path, st=None):
        return os.path.normcase(os.path.abspath(path)) in self.flagged

    def flag(self, rel):
        self.flagged = {os.path.normcase(os.path.join(self.root, *rel.split("/")) if rel else self.root)}

    def test_every_file_and_folder_is_checked(self):
        self.assertFalse(paths.plugin_tree_problem(self.root))
        for rel in ("", "references", "references/scripts/entry/bb.sh", "hooks/hooks.json", "references/safety", "references/scripts/core",
                    "references/scripts/core/x.py", "references/scripts/core/__pycache__", "references/scripts/core/__pycache__/x.cpython-312.pyc"):
            with self.subTest(rel=rel):
                self.flag(rel)
                self.assertTrue(paths.plugin_tree_problem(self.root))
        # ダイジェストの部分の外（skills）は見ない
        self.flag("skills/s/SKILL.md")
        self.assertFalse(paths.plugin_tree_problem(self.root))

    def test_links_limits_and_missing_parts(self):
        outside = os.path.join(self.tmp, "outside")
        os.makedirs(outside)
        link = os.path.join(self.root, "references", "scripts", "linked")
        _link_dir(outside, link)
        self.assertTrue(paths.plugin_tree_problem(self.root))
        _unlink_dir(link)
        self.assertFalse(paths.plugin_tree_problem(self.root))
        from core import plugindigest

        with mock.patch.object(plugindigest, "MAX_FILES", 3):
            self.assertTrue(paths.plugin_tree_problem(self.root))
        shutil.rmtree(os.path.join(self.root, "hooks"))
        self.assertTrue(paths.plugin_tree_problem(self.root))

    def test_unlistable_folders_count_as_writable(self):
        # N-2: 一覧できない（listdir の OSError）・たどれない（中の lstat の OSError）フォルダは、確かめ切れないので書き換えられる側
        # （bb.sh の bb_dir_listable と同じ。bash の側は test_entry_split_bbsh.TreeWalk）
        real_listdir = os.listdir
        real_lstat = os.lstat
        for rel, broken in (("references/scripts/core", "listdir"), ("references/safety", "listdir"), ("references/scripts/core", "lstat")):
            target = os.path.normcase(os.path.join(self.root, *rel.split("/")))
            with self.subTest(rel=rel, broken=broken):
                def listdir(path, target=target, broken=broken):
                    if broken == "listdir" and os.path.normcase(os.path.abspath(path)) == target:
                        raise PermissionError("x")
                    return real_listdir(path)

                def lstat(path, target=target, broken=broken):
                    if broken == "lstat" and os.path.normcase(os.path.dirname(os.path.abspath(path))) == target:
                        raise PermissionError("x")
                    return real_lstat(path)

                with mock.patch.object(paths.os, "listdir", listdir), mock.patch.object(paths.os, "lstat", lstat):
                    self.assertTrue(paths.plugin_tree_problem(self.root))
        self.assertFalse(paths.plugin_tree_problem(self.root))

    @unittest.skipIf(os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0), "環境: フォルダの r と x の権限を外して確かめるのは root でない POSIX だけ")
    def test_unlistable_folders_on_posix(self):
        folder = os.path.join(self.root, "references", "scripts", "core")
        # r も x も無い・r が無い（x と w だけ・x だけ）・x が無い（r だけ）
        for mode in (0o000, 0o300, 0o100, 0o400):
            with self.subTest(mode=oct(mode)):
                os.chmod(folder, mode)
                try:
                    self.assertTrue(paths.plugin_tree_problem(self.root))
                finally:
                    os.chmod(folder, 0o700)
        self.assertFalse(paths.plugin_tree_problem(self.root))

    def test_problems_use_the_tree(self):
        w = os.path.join(self.tmp, "W")
        os.makedirs(os.path.join(w, "target"))
        self.assertEqual(paths.work_folder_problems(w, self.root), [])
        self.flag("references/scripts/core/x.py")
        self.assertEqual(paths.work_folder_problems(w, self.root), [paths.W_PLUGIN_WRITABLE])


class BaseDirs(WorkFolderBase):
    """L-5: 基点の下の work・pending・control・registry は、無いかリンクでないフォルダ"""

    def test_links_and_files(self):
        base = os.path.join(self.w, *REL)
        os.makedirs(base)
        self.assertFalse(paths.base_dirs_problem(base))
        self.assertEqual(self.problems(), [])
        outside = os.path.join(self.tmp, "outside")
        os.makedirs(outside)
        self.assertEqual(paths.BASE_SUBDIRS, ("work", "pending", "control", "registry"))
        for name in paths.BASE_SUBDIRS:
            with self.subTest(name=name, kind="link"):
                link = os.path.join(base, name)
                _link_dir(outside, link)
                try:
                    self.assertTrue(paths.base_dirs_problem(base))
                    self.assertEqual(self.problems(), [paths.W_BASE_LINK])
                finally:
                    _unlink_dir(link)
            with self.subTest(name=name, kind="file"):
                path = os.path.join(base, name)
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write("x\n")
                try:
                    self.assertTrue(paths.base_dirs_problem(base))
                finally:
                    os.remove(path)
            with self.subTest(name=name, kind="folder"):
                os.makedirs(os.path.join(base, name))
                self.assertFalse(paths.base_dirs_problem(base))
        self.assertEqual(os.listdir(outside), [])


class MountFlag(unittest.TestCase):
    def test_read_only_mark_is_only_recorded(self):
        class Vfs(object):
            def __init__(self, flag):
                self.f_flag = flag

        rdonly = getattr(os, "ST_RDONLY", 1)
        with mock.patch.object(paths.os, "ST_RDONLY", rdonly, create=True):
            for flag, expected in ((rdonly, True), (0, False)):
                with self.subTest(flag=flag):
                    with mock.patch.object(paths.os, "statvfs", lambda root, flag=flag: Vfs(flag), create=True):
                        self.assertEqual(paths.plugin_mount_read_only("x"), expected)

            def broken(root):
                raise OSError("x")

            with mock.patch.object(paths.os, "statvfs", broken, create=True):
                self.assertIsNone(paths.plugin_mount_read_only("x"))
        with mock.patch.object(paths.os, "statvfs", None, create=True):
            self.assertIsNone(paths.plugin_mount_read_only("x"))
        self.assertIn(paths.plugin_mount_read_only(paths.plugin_root()), (True, False, None))


class WorkTarget(WorkFolderBase):
    def test_target_under_work(self):
        base = os.path.join(self.w, *REL)
        os.makedirs(base)
        deps = Deps(home_base=base)
        state = {"surface": {"base": "work"}}
        self.assertIsNone(paths.work_target_problem(deps, state, os.path.join(self.w, "target")))
        self.assertEqual(paths.work_target_problem(deps, state, self.w), paths.TARGET_IS_WORK)
        outside = os.path.join(self.tmp, "outside")
        os.makedirs(outside)
        self.assertEqual(paths.work_target_problem(deps, state, outside), paths.TARGET_OUTSIDE_WORK)
        # 兄弟の名前（W-x）を W の下に数えない
        sibling = self.w + "-x"
        os.makedirs(sibling)
        self.assertEqual(paths.work_target_problem(deps, state, sibling), paths.TARGET_OUTSIDE_WORK)
        # CLI と Code の面（state.surface が無い・base が home）は当てない
        for other in ({}, {"surface": None}, {"surface": {"base": "home"}}, None):
            with self.subTest(state=other):
                self.assertIsNone(paths.work_target_problem(deps, other, outside))
        # 基点が W の形でない（ホーム側の基点の形でない綴り）なら外れ
        self.assertEqual(paths.work_target_problem(Deps(home_base=os.path.join(self.tmp, "x")), state, outside), paths.TARGET_OUTSIDE_WORK)

    def test_target_link_out_of_work(self):
        base = os.path.join(self.w, *REL)
        os.makedirs(base)
        outside = os.path.join(self.tmp, "outside")
        os.makedirs(outside)
        link = os.path.join(self.w, "linked")
        _link_dir(outside, link)
        # 実体パスで比べる（W の中のリンクが W の外を指すなら外）
        self.assertEqual(paths.work_target_problem(Deps(home_base=base), {"surface": {"base": "work"}}, link), paths.TARGET_OUTSIDE_WORK)

    def test_target_must_be_a_direct_child(self):
        # W から対象までの間のフォルダ（W/a）の CLAUDE.md・.claude は、B01 と B06 のどちらも確かめないので、対象は W の直下に限る
        base = os.path.join(self.w, *REL)
        os.makedirs(base)
        deep = os.path.join(self.w, "a", "target")
        os.makedirs(deep)
        deps = Deps(home_base=base)
        state = {"surface": {"base": "work"}}
        self.assertEqual(paths.work_target_problem(deps, state, deep), paths.TARGET_NOT_DIRECT)
        self.assertIsNone(paths.work_target_problem(deps, state, os.path.join(self.w, "a")))
        # 直下に見えるリンクでも、実体が W の中の深い所なら直下でない
        link = os.path.join(self.w, "shortcut")
        _link_dir(deep, link)
        self.assertEqual(paths.work_target_problem(deps, state, link), paths.TARGET_NOT_DIRECT)
        # 綴りに . や .. を含んでも実体パスで決める
        self.assertIsNone(paths.work_target_problem(deps, state, os.path.join(self.w, "a", "target", "..")))
        self.assertEqual(paths.work_target_problem(deps, state, os.path.join(self.w, ".", "a", "target")), paths.TARGET_NOT_DIRECT)

    def test_base_kind_decides_without_the_record(self):
        # B03 を飛ばした・面を残さなかった実行でも、起動した venv の場所から W の実行と分かれば当てる（LD-112 の補い）
        base = os.path.join(self.w, *REL)
        prefix = os.path.join(base, "work", RUN, ".venv")
        os.makedirs(prefix)
        deps = Deps(home_base=base)
        outside = os.path.join(self.tmp, "outside")
        deep = os.path.join(self.w, "a", "target")
        for folder in (outside, deep):
            os.makedirs(folder)
        for state in ({}, None, {"surface": None}, {"surface": {"base": "home"}}):
            with self.subTest(state=state):
                self.assertEqual(paths.work_target_problem(deps, state, outside, prefix=prefix, home=self.home), paths.TARGET_OUTSIDE_WORK)
                self.assertEqual(paths.work_target_problem(deps, state, deep, prefix=prefix, home=self.home), paths.TARGET_NOT_DIRECT)
                self.assertIsNone(paths.work_target_problem(deps, state, os.path.join(self.w, "target"), prefix=prefix, home=self.home))
                # 基点がホーム側の基点（home）と決まる・決まらない（None）なら、面の記録に任せる
                self.assertIsNone(paths.work_target_problem(deps, state, outside, prefix=prefix, home=base))
                self.assertIsNone(paths.work_target_problem(deps, state, outside, prefix=os.path.join(self.tmp, "venv"), home=self.home))


if __name__ == "__main__":
    unittest.main()
