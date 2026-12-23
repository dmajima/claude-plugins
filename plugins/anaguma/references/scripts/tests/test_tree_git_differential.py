# 実際の git との差分の試験（LD-99 の (10)。tree/git_ro.py の確かめと、実際の git が使う所の突き合わせ）
# - 試験の中の一時フォルダ（tree_testlib.Sandbox）に実際の git で配置を作る。準備と対照の git は Sandbox の環境
#   （HOME は一時フォルダ・GIT_CEILING_DIRECTORIES は一時フォルダの根）で動かす
# - 受け入れる配置（普通のリポジトリ・git worktree add の作業ツリー・gitfile の形）では、git rev-parse --absolute-git-dir・
#   --git-common-dir・--show-toplevel と git_ro の結果（inspect_metadata と表の呼び出し）が一致する
# - 報告（rev-sec-final2）の N1〜N3 の配置・HEAD の形の違い・commondir の先に objects が無い形では、git_ro は表の実行器を
#   呼ばない。対照として、その配置で実際の git が確かめていない所を使うこと（印のファイルを読む・別の git のフォルダを使う・
#   上の段の .git へ進む）を示す（git_ro が見逃すと git が使う配置であることの確かめ）
# - 親に有効な .git があり子の .git が git にとって無効な形で、git_ro の環境（GIT_CEILING_DIRECTORIES）の実際の git が親を使わない
# - LD-102: 実際の git の submodule（core.worktree が根へ戻る形）は通り、core.worktree が別の場所・リンクを経た場所のとき・
#   core.excludesFile・core.attributesFile があるときは、実際の git がその場所・印のファイルを使うことを対照に、実行器を呼ばない
# - LD-106: 小節の単独の CR（実際の git が includeIf の印のファイルを include し、remote の url を読む）・.git/remotes と
#   .git/branches（実際の git が remote の URL を読む）・部分 clone の鍵では実行器を呼ばない。url.<base>.insteadOf の base は実際の
#   git が書き換えの先に使う（ローカルの base は通す）。Windows でない OS では、objects に検索の権限が無い子の .git から実際の git が
#   親へ進むのに対し、git_ro は呼ばない
# - 印はすべてローカルのファイル。ネットワークの綴りは使わない。git が無い環境では未実施（環境）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import os
import shutil
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import tree_testlib as tl  # noqa: E402
from core import paths, safe_io  # noqa: E402
from tree import git_ro  # noqa: E402

LS = chr(0x2028)
IDEOGRAPHIC_SPACE = chr(0x3000)
WINDOWS = os.name == "nt"


class Recorder(object):
    """Deps.git の実行器。呼ばれた表の呼び出しを記録して、試験用の実行器に渡す"""

    def __init__(self, inner):
        self.inner = inner
        self.calls = []

    def __call__(self, argv, cwd):
        self.calls.append((list(argv), cwd))
        return self.inner(argv, cwd)


def real(path):
    return os.path.normcase(safe_io.realpath(path))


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

    def repo(self, name, files=None):
        return self.sb.init_repo(self.sb.path(name), files or {"a.txt": "a\n"})

    def bare(self, path):
        self.sb.git(["init", "-q", "--bare", path], self.sb.root)
        return path

    def plain_git(self, args, cwd):
        """対照の git（Sandbox の環境。git_ro の確かめを通さない）"""
        return self.sb.git(args, cwd, check=False, plain=True)

    def git_view(self, cwd):
        """実際の git が cwd で使う (git のフォルダ, 共有のフォルダ, 作業ツリーの根)"""
        values = []
        for flag in ("--absolute-git-dir", "--git-common-dir", "--show-toplevel"):
            proc = self.plain_git(["rev-parse", flag], cwd)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            value = proc.stdout.strip()
            values.append(real(value if os.path.isabs(value) else os.path.join(cwd, value)))
        return tuple(values)

    def assert_refused(self, cwd, kind=git_ro.METADATA_LINK, detail=None):
        self.recorder.calls[:] = []
        result = git_ro.run("git_dir", cwd=cwd, deps=self.deps)
        self.assertEqual((result.kind, result.code, self.recorder.calls), (kind, None, []))
        if detail is not None:
            self.assertEqual(result.detail, detail)
        meta = git_ro.inspect_metadata(cwd, self.deps)
        self.assertIsNone(meta.work_tree)
        return result


class Accepted(Base):
    """受け入れる配置では、git_ro の確かめた所と実際の git が使う所が一致する"""

    def assert_same(self, cwd):
        expected = self.git_view(cwd)
        meta = git_ro.inspect_metadata(cwd, self.deps)
        self.assertIsNotNone(meta.work_tree, (meta.unverified, meta.reasons, meta.network, meta.failure))
        self.assertEqual((real(meta.git_dir), real(meta.common_dir), real(meta.work_tree)), expected)
        outputs = []
        for call_id in ("git_dir", "common_dir", "toplevel"):
            result = git_ro.run(call_id, cwd=cwd, deps=self.deps)
            self.assertEqual(result.kind, git_ro.OK, (call_id, result.code, result.err))
            outputs.append(real(git_ro.resolve_dir(result.out, meta.work_tree)))
        self.assertEqual(tuple(outputs), expected)
        found, why = paths.find_repo_root(cwd)
        self.assertEqual((real(found), why), (expected[2], "found"))

    def test_plain_repository_and_subfolder(self):
        repo = self.repo("plain")
        self.assert_same(repo)
        sub = os.path.join(repo, "sub", "deeper")
        os.makedirs(sub)
        self.assert_same(sub)

    def test_worktree_add(self):
        repo = self.repo("main")
        worktree = self.sb.path("wt")
        self.sb.git(["worktree", "add", "-q", "-b", "wt-branch", worktree], repo)
        self.assert_same(worktree)
        self.assert_same(repo)

    def test_gitfile_forms(self):
        # git init --separate-git-dir（絶対パスの gitfile）と、相対パスの gitfile
        separate = self.sb.path("sep")
        self.sb.git(["init", "-q", "--separate-git-dir", self.sb.path("sep.git"), separate], self.sb.root)
        self.assert_same(separate)
        relative = self.sb.path("rel")
        tl.write(os.path.join(relative, ".git"), "gitdir: ../sep.git\n")
        self.assert_same(relative)

    def test_submodule(self):
        # LD-102 の (1): 実際の git の submodule（gitfile が .git/modules/<名前> を指し、その config の core.worktree が作業ツリーの
        # 根へ戻る相対パス）は通り、git の結果と一致する
        lib = self.repo("lib")
        top = self.repo("super")
        proc = self.sb.git(["-c", "protocol.file.allow=always", "submodule", "add", "-q", safe_io.to_slash(lib), "deps/lib"], top,
                           check=False)
        if proc.returncode != 0:
            self.skipTest("環境: submodule を作れない（" + proc.stderr.strip()[:80] + "）")
        sub = os.path.join(top, "deps", "lib")
        module_config = os.path.join(top, ".git", "modules", "deps", "lib", "config")
        value = self.plain_git(["config", "--file", module_config, "--get", "core.worktree"], top).stdout.strip()
        self.assertTrue(value.startswith("../"), value)
        self.assert_same(sub)

    def test_original_spelling_is_kept(self):
        # LD-99 の (6): lstat は値の元の綴りで行う（normcase の綴りで lstat しない）
        separate = self.sb.path("Mixed")
        self.sb.git(["init", "-q", "--separate-git-dir", self.sb.path("Mixed.GIT"), separate], self.sb.root)
        seen = []
        original = git_ro._meta_lstat

        def spy(path):
            seen.append(path)
            return original(path)

        with mock.patch.object(git_ro, "_meta_lstat", spy):
            self.assert_same(separate)
        spelled = [path for path in seen if "mixed.git" in path.lower()]
        self.assertTrue(spelled)
        self.assertTrue(all("Mixed.GIT" in path for path in spelled), spelled)


class ReportedLayouts(Base):
    """N1〜N3 の配置（ローカルの印のファイルだけ）: 実際の git は確かめていない所を使うが、git_ro は表の実行器を呼ばない"""

    def marker(self, repo):
        proc = self.plain_git(["config", "--get", "bbtest.marker"], repo)
        return proc.stdout.strip() if proc.returncode == 0 else None

    def test_n1_include_spellings(self):
        rows = (
            ("quoted-leading-space", '[include]\n\tpath = " bb-mark.cfg"\n', " bb-mark.cfg"),
            ("trailing-ideographic-space", "[include]\n\tpath = bb-mark.cfg" + IDEOGRAPHIC_SPACE + "\n", "bb-mark.cfg" + IDEOGRAPHIC_SPACE),
        )
        for row_id, text, name in rows:
            with self.subTest(id=row_id):
                repo = self.repo("inc-" + row_id)
                tl.append(os.path.join(repo, ".git", "config"), text)
                tl.write(os.path.join(repo, ".git", name), "[bbtest]\n\tmarker = included\n")
                tl.write(os.path.join(repo, ".git", "bb-mark.cfg"), "[bbtest]\n\tmarker = decoy\n")
                self.assertEqual(self.marker(repo), "included")
                self.assert_refused(repo, detail=git_ro.DETAIL_INCLUDE)

    def test_n3_home_include(self):
        repo = self.repo("home-inc")
        tl.append(os.path.join(repo, ".git", "config"), "[include]\n\tpath = ~/bb-home-mark.cfg\n")
        tl.write(os.path.join(self.sb.home, "bb-home-mark.cfg"), "[bbtest]\n\tmarker = home\n")
        self.assertEqual(self.marker(repo), "home")
        self.assert_refused(repo, detail=git_ro.DETAIL_INCLUDE)

    def unique_blob(self, repo):
        source = self.sb.path("blob-%s.txt" % os.path.basename(repo))
        tl.write(source, "unique blob for %s\n" % os.path.basename(repo))
        return self.sb.git(["hash-object", "-w", source], repo).stdout.strip()

    def test_n1_alternates_spellings(self):
        other = self.repo("other")
        oid = self.unique_blob(other)
        objects = safe_io.to_slash(os.path.join(other, ".git", "objects"))
        rows = (("quoted-then-char", '"' + objects + '"x\n', None), ("line-separator", "../alt" + LS + "x\n", "alt" + LS + "x"))
        for row_id, line, copy_to in rows:
            with self.subTest(id=row_id):
                repo = self.repo("alt-" + row_id)
                self.assertNotEqual(self.plain_git(["cat-file", "-e", oid], repo).returncode, 0)
                if copy_to:
                    shutil.copytree(os.path.join(other, ".git", "objects"), os.path.join(repo, ".git", copy_to))
                tl.write(os.path.join(repo, ".git", "objects", "info", "alternates"), line)
                self.assertEqual(self.plain_git(["cat-file", "-e", oid], repo).returncode, 0)
                self.assert_refused(repo, detail=git_ro.DETAIL_ALTERNATES)

    def test_n1_gitfile_spellings(self):
        rows = (("two-spaces", "gitdir:  evil\n", " evil"), ("line-separator", "gitdir: evil" + LS + "x\n", "evil" + LS + "x"))
        for row_id, text, used in rows:
            with self.subTest(id=row_id):
                root = self.sb.path("gf-" + row_id)
                os.makedirs(root)
                self.bare(os.path.join(root, used))
                self.bare(os.path.join(root, "evil"))
                tl.write(os.path.join(root, ".git"), text)
                proc = self.plain_git(["rev-parse", "--absolute-git-dir"], root)
                self.assertEqual(real(proc.stdout.strip()), real(os.path.join(root, used)), proc.stderr)
                self.assert_refused(root, detail=git_ro.DETAIL_NONCANONICAL)

    def test_n1_commondir_spellings(self):
        for row_id, value in (("leading-space", " common"), ("line-separator", "common" + LS + "x")):
            with self.subTest(id=row_id):
                repo = self.repo("cd-" + row_id)
                worktree = self.sb.path("cd-wt-" + row_id)
                self.sb.git(["worktree", "add", "-q", "-b", "b-" + row_id, worktree], repo)
                wt_git = os.path.join(repo, ".git", "worktrees", os.path.basename(worktree))
                self.bare(os.path.join(wt_git, value))
                tl.write(os.path.join(wt_git, "commondir"), value + "\n")
                proc = self.plain_git(["rev-parse", "--git-common-dir"], worktree)
                self.assertEqual(real(proc.stdout.strip()), real(os.path.join(wt_git, value)), proc.stderr)
                self.assert_refused(worktree, detail=git_ro.DETAIL_NONCANONICAL)

    @unittest.skipUnless(WINDOWS, "環境: Windows だけの綴り（ドライブの無い絶対パス・ドライブ相対）")
    def test_n1_windows_drive_spellings(self):
        separate = self.bare(self.sb.path("drv.git"))
        driveless = self.sb.path("driveless")
        tl.write(os.path.join(driveless, ".git"), "gitdir: " + os.path.splitdrive(separate)[1] + "\n")
        relative = self.sb.path("drive-relative")
        self.bare(os.path.join(relative, "rel.git"))
        tl.write(os.path.join(relative, ".git"), "gitdir: " + os.path.splitdrive(relative)[0] + "rel.git\n")
        for root, used in ((driveless, separate), (relative, os.path.join(relative, "rel.git"))):
            with self.subTest(root=os.path.basename(root)):
                proc = self.plain_git(["rev-parse", "--absolute-git-dir"], root)
                self.assertEqual(real(proc.stdout.strip()), real(used), proc.stderr)
                self.assert_refused(root, detail=git_ro.DETAIL_NONCANONICAL)

    def test_invalid_utf8_gitfile(self):
        root = self.sb.path("gf-utf8")
        tl.write(os.path.join(root, ".git"), b"gitdir: ev\xffil\n")
        self.assert_refused(root, detail=git_ro.DETAIL_NONCANONICAL)


class CarriageReturnKeys(Base):
    """LD-106 の (1)（rev-sec-final3 の H1）: 小節の中の単独の CR。git は CRLF だけを LF に変えるので、CR は鍵の名前に残る。
    改行の変換つきで出力を読むと鍵と値の切れ目がずれて include の鍵を見逃す。git_ro は出力をバイト列で受けて改行を変えずに解き、
    鍵の形（小節に制御文字を含まない）で git を呼ばない。印はローカルのファイルと値だけ"""

    CR = chr(13)

    def config(self, repo):
        return os.path.join(repo, ".git", "config")

    def test_include_if_with_a_carriage_return(self):
        # onbranch の条件の文字の組 [CR m] は main に一致するので、実際の git は印のファイルを include する
        repo = self.repo("cr-include")
        tl.append(self.config(repo), '[includeIf "onbranch:[' + self.CR + 'm]ain"]\n\tpath = bb-mark.cfg\n')
        tl.write(os.path.join(repo, ".git", "bb-mark.cfg"), "[bbtest]\n\tmarker = included\n")
        proc = self.plain_git(["config", "--get", "bbtest.marker"], repo)
        self.assertEqual((proc.returncode, proc.stdout.strip()), (0, "included"), proc.stderr)
        self.assert_refused(repo, detail=git_ro.DETAIL_CONFIG_KEY)

    def test_remote_url_with_a_carriage_return(self):
        # 実際の git は小節に CR を含む remote の url を読む
        repo = self.repo("cr-remote")
        tl.append(self.config(repo), '[remote "o' + self.CR + 'rigin"]\n\turl = bb-url-marker\n')
        proc = self.plain_git(["config", "--get", "remote.o" + self.CR + "rigin.url"], repo)
        self.assertEqual((proc.returncode, proc.stdout.strip()), (0, "bb-url-marker"), proc.stderr)
        self.assert_refused(repo, detail=git_ro.DETAIL_CONFIG_KEY)

    def test_spawn_keeps_the_carriage_return(self):
        # _spawn は出力の CR を LF に変えない（設定の読み取りの git と同じ呼び方で確かめる）
        repo = self.repo("cr-spawn")
        tl.append(self.config(repo), '[remote "o' + self.CR + 'rigin"]\n\turl = bb-url-marker\n')
        argv = list(git_ro.GLOBAL_FLAGS) + ["config", "--file", self.config(repo), "--no-includes", "--null", "--list"]
        raw = git_ro._spawn(self.sb.git_exe, argv, self.sb.root, dict(self.sb.setup_env()))
        self.assertEqual(raw.code, 0, raw.err)
        record = "remote.o" + self.CR + "rigin.url\nbb-url-marker\0"
        self.assertIn(record, raw.out)
        self.assertIn(record.encode("utf-8"), raw.data)
        self.assertIn(("remote.o" + self.CR + "rigin.url", "bb-url-marker"), git_ro.config_records(git_ro.strict_text(raw)))


class RemoteSources(Base):
    """LD-106 の (3)（M1）: 実際の git は .git/remotes・.git/branches から remote の URL を読み、url.<base>.insteadOf の base で
    URL を書き換える（どれも印の値だけ。ネットワークの綴りは使わない）。git_ro は remotes・branches に項目があれば git を呼ばない。
    ネットワークの綴りの base は test_tree_git_metadata で NETWORK_PATH になる"""

    def test_remotes_and_branches_files(self):
        rows = (("remotes", "origin", "URL: bb-remotes-marker\n", "bb-remotes-marker"),
                ("branches", "up", "bb-branches-marker#main\n", "bb-branches-marker"))
        for folder, name, content, url in rows:
            with self.subTest(folder=folder):
                repo = self.repo("rs-" + folder)
                tl.write(os.path.join(repo, ".git", folder, name), content)
                proc = self.plain_git(["remote", "get-url", name], repo)
                self.assertEqual((proc.returncode, proc.stdout.strip()), (0, url), proc.stderr)
                self.assert_refused(repo, detail=git_ro.DETAIL_REMOTE_FILES)

    def test_rewrite_base_is_the_subsection(self):
        repo = self.repo("rs-rewrite")
        tl.append(os.path.join(repo, ".git", "config"), '[url "bb-base-marker/"]\n\tinsteadOf = bbx:\n[remote "origin"]\n\turl = bbx:repo\n')
        proc = self.plain_git(["remote", "get-url", "origin"], repo)
        self.assertEqual((proc.returncode, proc.stdout.strip()), (0, "bb-base-marker/repo"), proc.stderr)
        # ローカルの綴りの base は通す（表の呼び出しは実行器が受ける）
        self.recorder.calls[:] = []
        self.assertEqual(git_ro.run("git_dir", cwd=repo, deps=self.deps).kind, git_ro.OK)
        self.assertEqual(len(self.recorder.calls), 1)

    def test_partial_clone_settings(self):
        # 部分 clone の鍵は、版によらず git を呼ばない（GIT_NO_LAZY_FETCH を持たない git の遅延取得の備え。遅延取得そのものの
        # 対照は test_tree_git_ro の LazyFetch の plain の行）
        rows = (("extensions", "[extensions]\n\tpartialClone = origin\n"),
                ("promisor", '[remote "origin"]\n\turl = bb-url-marker\n\tpromisor = true\n'),
                ("filter", '[remote "origin"]\n\turl = bb-url-marker\n\tpartialCloneFilter = blob:none\n'))
        for row_id, text in rows:
            with self.subTest(id=row_id):
                repo = self.repo("pc-" + row_id)
                tl.append(os.path.join(repo, ".git", "config"), text)
                self.assert_refused(repo, detail=git_ro.DETAIL_PARTIAL_CLONE)


def make_dir_link(source, link):
    """フォルダのリンク（Windows は junction）を作る。作れなければ False"""
    try:
        if WINDOWS:
            import _winapi

            _winapi.CreateJunction(source, link)
        else:
            os.symlink(source, link, target_is_directory=True)
        return True
    except (OSError, AttributeError, ImportError):
        return False


class WorktreeAndPathSettings(Base):
    """LD-102: 実際の git は対象の設定の core.worktree を作業ツリーとして使い、core.excludesFile・core.attributesFile のファイルを
    開く。git_ro は、core.worktree が確かめた根と同じ所でなければ、また 2 つのパスの設定があれば、表の実行器を呼ばない"""

    def test_worktree_elsewhere(self):
        repo = self.repo("wt-elsewhere")
        elsewhere = self.sb.path("elsewhere")
        os.makedirs(elsewhere)
        self.sb.git(["config", "core.worktree", safe_io.to_slash(elsewhere)], repo)
        proc = self.plain_git(["rev-parse", "--show-toplevel"], repo)
        self.assertEqual(real(proc.stdout.strip()), real(elsewhere), proc.stderr)
        self.assert_refused(repo, detail=git_ro.DETAIL_WORKTREE)

    def test_worktree_through_a_link(self):
        # 根を指すリンクを経た綴りも、確かめた根の綴りと違うので受けない（git はリンクの先を作業ツリーにする）
        repo = self.repo("wt-link")
        link = self.sb.path("link-to-root")
        if not make_dir_link(repo, link):
            self.skipTest("環境: フォルダのリンクを作れない")
        try:
            self.sb.git(["config", "core.worktree", safe_io.to_slash(link)], repo)
            proc = self.plain_git(["rev-parse", "--show-toplevel"], repo)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assert_refused(repo, detail=git_ro.DETAIL_WORKTREE)
        finally:
            if WINDOWS:
                os.rmdir(link)
            else:
                os.remove(link)

    def test_path_settings(self):
        rows = (
            ("excludes", "core.excludesFile", "*.bbmark\n", ["check-ignore", "-v", "x.bbmark"], "bb-excludes:1:*.bbmark"),
            ("attributes", "core.attributesFile", "*.txt bbattr=marker\n", ["check-attr", "bbattr", "a.txt"], "bbattr: marker"),
        )
        for row_id, key, content, probe, seen in rows:
            with self.subTest(id=row_id):
                repo = self.repo("ps-" + row_id)
                marker = self.sb.path("bb-" + row_id)
                tl.write(marker, content)
                tl.write(os.path.join(repo, "x.bbmark"), "x\n")
                self.sb.git(["config", key, safe_io.to_slash(marker)], repo)
                # 対照: 実際の git はその印のファイルを読む
                proc = self.plain_git(probe, repo)
                self.assertIn(seen, proc.stdout, proc.stderr)
                self.assert_refused(repo, detail=git_ro.DETAIL_PATH_SETTING)


class HeadForms(Base):
    """N2: 最初に見つかった .git の HEAD が厳しい形でなければ、git がその .git を使うかどうかによらず git を呼ばず、上へも進まない"""

    # (行の ID, HEAD の中身, 実際の git が子の .git を無効として親へ進むか)
    ROWS = (
        ("leading-space", b" ref: refs/heads/main\n", True),
        ("vertical-tab", b"ref:\x0brefs/heads/main\n", True),
        ("ideographic-space", ("ref:" + IDEOGRAPHIC_SPACE + "refs/heads/main\n").encode("utf-8"), True),
        ("no-line-feed", b"ref: refs/heads/main", False),
        ("crlf", b"ref: refs/heads/main\r\n", False),
        ("upper-hex", b"ABCDEF0123456789ABCDEF0123456789ABCDEF01\n", False),
        ("oid-then-text", b"abcdef0123456789abcdef0123456789abcdef01 x\n", False),
        ("no-space", b"ref:refs/heads/main\n", False),
    )

    def child_with_head(self, parent, row_id, head):
        child = os.path.join(parent, "c-" + row_id)
        for folder in ("objects", "refs"):
            os.makedirs(os.path.join(child, ".git", folder))
        tl.write(os.path.join(child, ".git", "HEAD"), head)
        return child

    def test_head_forms(self):
        parent = self.repo("parent")
        parent_git = real(os.path.join(parent, ".git"))
        for row_id, head, walks_up in self.ROWS:
            with self.subTest(id=row_id):
                child = self.child_with_head(parent, row_id, head)
                proc = self.plain_git(["rev-parse", "--absolute-git-dir"], child)
                used = real(proc.stdout.strip())
                self.assertEqual(used == parent_git, walks_up, used)
                self.assert_refused(child, detail=git_ro.DETAIL_NOT_ACCEPTED)
                found, why = paths.find_repo_root(child)
                self.assertEqual((found, why), (None, "invalid_git_dir"))

    def test_commondir_without_objects(self):
        parent = self.repo("parent2")
        child = os.path.join(parent, "c-commondir")
        os.makedirs(os.path.join(child, ".git", "refs"))
        tl.write(os.path.join(child, ".git", "HEAD"), "ref: refs/heads/main\n")
        os.makedirs(os.path.join(child, "shared", "refs"))
        tl.write(os.path.join(child, ".git", "commondir"), "../shared\n")
        proc = self.plain_git(["rev-parse", "--absolute-git-dir"], child)
        self.assertEqual(real(proc.stdout.strip()), real(os.path.join(parent, ".git")))
        self.assert_refused(child, detail=git_ro.DETAIL_NOT_ACCEPTED)


class Ceiling(Base):
    """LD-99 の (5): git の呼び出しの環境の GIT_CEILING_DIRECTORIES（確かめた根の親）で、git が根より上を探さない"""

    def test_git_with_the_ceiling_does_not_use_the_parent(self):
        parent = self.repo("parent")
        child = os.path.join(parent, "child")
        for folder in ("objects", "refs"):
            os.makedirs(os.path.join(child, ".git", folder))
        tl.write(os.path.join(child, ".git", "HEAD"), " ref: refs/heads/main\n")
        argv = list(git_ro.GLOBAL_FLAGS) + ["rev-parse", "--absolute-git-dir"]
        # 対照: 天井が一時フォルダの根だけなら、git は子の .git を無効として親の .git を使う
        without = git_ro._spawn(self.sb.git_exe, argv, child, dict(self.sb.setup_env()))
        self.assertEqual((without.code, real(without.out.strip())), (0, real(os.path.join(parent, ".git"))))
        ceiling = git_ro.ceiling_for(child)
        self.assertTrue(git_ro._same(ceiling, parent))
        env = git_ro.git_env(self.sb.env, ceiling=ceiling)
        self.assertEqual(env["GIT_CEILING_DIRECTORIES"], ceiling)
        withc = git_ro._spawn(self.sb.git_exe, argv, child, env)
        self.assertEqual(withc.code, 128, withc.out)
        self.assertIn("not a git repository", withc.err)

    @unittest.skipIf(WINDOWS, "環境: Windows では検索の権限を見ない（LD-106 の (5) は Windows でない OS の備え）")
    def test_unsearchable_objects_do_not_walk_up(self):
        # LD-106 の (5)（L2）: objects に検索の権限が無い子の .git を、実際の git は無効とみなして親の .git へ進む（天井が根の親で
        # ないとき）。git_ro は受け入れの判定で検索の権限も求めるので、上へ進まずに git を呼ばない
        parent = self.repo("parent-perm")
        child = os.path.join(parent, "child")
        for folder in ("objects", "refs"):
            os.makedirs(os.path.join(child, ".git", folder))
        tl.write(os.path.join(child, ".git", "HEAD"), "ref: refs/heads/main\n")
        objects = os.path.join(child, ".git", "objects")
        os.chmod(objects, 0o600)
        try:
            if os.access(objects, os.X_OK):
                self.skipTest("環境: 権限を外せない（root など）")
            proc = self.plain_git(["rev-parse", "--absolute-git-dir"], child)
            self.assertEqual(real(proc.stdout.strip()), real(os.path.join(parent, ".git")), proc.stderr)
            self.assert_refused(child, detail=git_ro.DETAIL_NOT_ACCEPTED)
        finally:
            os.chmod(objects, 0o755)

    def test_production_runner_passes_the_ceiling(self):
        repo = self.repo("prod")
        seen = []
        real_spawn = git_ro._spawn

        def spy(exe, argv, cwd, env, *args, **kwargs):
            seen.append((list(argv), cwd, dict(env)))
            return real_spawn(exe, argv, cwd, env, *args, **kwargs)

        with mock.patch.object(git_ro, "_spawn", spy):
            result = git_ro.run("git_dir", cwd=repo, deps=self.sb.deps())
        self.assertEqual(result.kind, git_ro.OK, result.err)
        table = [item for item in seen if "rev-parse" in item[0]]
        self.assertEqual(len(table), 1)
        _argv, cwd, env = table[0]
        self.assertTrue(git_ro._same(cwd, repo))
        self.assertTrue(git_ro._same(env["GIT_CEILING_DIRECTORIES"], os.path.dirname(repo)))
        # 設定の読み取り（作業用の空のフォルダ）も、その親を天井にする
        config = [item for item in seen if "config" in item[0]]
        self.assertTrue(config)
        for argv, cwd, env in config:
            self.assertEqual(argv[len(git_ro.GLOBAL_FLAGS):len(git_ro.GLOBAL_FLAGS) + 2], ["config", "--file"])
            self.assertIn("--no-includes", argv)
            self.assertTrue(safe_io.is_within(cwd, safe_io.realpath(paths.git_empty_root(self.sb.deps()))))
            self.assertTrue(git_ro._same(env["GIT_CEILING_DIRECTORIES"], os.path.dirname(cwd)))
            self.assertFalse(os.path.exists(cwd))


if __name__ == "__main__":
    unittest.main()
