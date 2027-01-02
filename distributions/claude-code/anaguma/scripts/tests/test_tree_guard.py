# tree/tree_guard の L1 の試験（T1-06。AC-01 の 4 版・INV-01・上限の N-1 / N / N+1・B06 と B30 の封筒）
# 使い捨てのリポジトリは試験の一時フォルダに作る（tree_testlib.Sandbox）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import contextlib
import io
import json
import os
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import tree_testlib as tl  # noqa: E402
from core import names, output, outputs, paths, registry, safe_io, window  # noqa: E402
from tree import git_ro, tree_guard  # noqa: E402


def make_dir_link(source, link):
    """フォルダへのリンク（POSIX はシンボリックリンク、Windows は作れなければ junction）。作れなければ False"""
    try:
        os.symlink(source, link, target_is_directory=True)
        return True
    except (OSError, NotImplementedError):
        pass
    if os.name == "nt":
        try:
            import _winapi

            _winapi.CreateJunction(source, link)
            return True
        except (OSError, ImportError, AttributeError):
            return False
    return False


def audit_like_reads(target, deps):
    """B06 と B30 の間に診断が対象にすること（読み取りだけ）を模す"""
    if os.path.isdir(os.path.join(target, ".git")):
        head = git_ro.run("head", cwd=target, deps=deps).out.strip()
        for call_id, call in sorted(git_ro.CALLS.items()):
            params = []
            for kind, _ in call.params:
                params.append(head if kind == "rev" else head[:6] if kind == "hex_prefix" else ".claude/.local/")
            git_ro.run(call_id, params, cwd=target, deps=deps)
        git_ro.check_excluded(target, deps)
    for dirpath, dirnames, filenames in os.walk(target):
        dirnames[:] = [name for name in dirnames if name != ".git"]
        for name in filenames:
            safe_io.read_bytes(os.path.join(dirpath, name), max_bytes=1024 * 1024)
    tree_guard.take_snapshot(target, deps=deps)


def changes_of(verdict):
    return set((c["area"], c["path"], c["change"]) for c in verdict["changes"])


class FourVersions(unittest.TestCase):
    """AC-01: 修正前・修正後・一部修正・経路移動の 4 版（追跡・未追跡・無視・空のフォルダ・CRLF・Shift-JIS）で差分 0"""

    def setUp(self):
        self.sb = tl.Sandbox()

    def tearDown(self):
        self.sb.close()

    def _invariant(self, name, git):
        deps = self.sb.deps()
        target = tl.build_version(self.sb, name, git=git)
        raw = tl.raw_digest(target)
        before = tree_guard.take_snapshot(target, deps=deps, run_id=tl.RUN_ID)
        self.assertEqual(before["status"], tree_guard.STATUS_OK, before["reasons"])
        audit_like_reads(target, deps)
        after = tree_guard.take_snapshot(target, deps=deps, phase="after", run_id=tl.RUN_ID)
        verdict = tree_guard.compare(before, after)
        self.assertEqual(verdict["result"], tree_guard.UNCHANGED, verdict["changes"][:5])
        # 試験の側の独立した記録（.git/index を含むバイト列と mtime）も変わらない（INV-01）
        self.assertEqual(tl.raw_digest(target), raw)
        return before

    def test_ac01_four_versions_git(self):
        for name in tl.VERSIONS:
            with self.subTest(version=name):
                record = self._invariant(name, git=True)
                self.assertEqual(record["method"], tree_guard.METHOD_GIT)
                entries = record["entries"]
                for rel in ("README.md", "docs/sjis.txt", "app.py", "notes.txt"):
                    self.assertEqual(entries[rel][0], "f", rel)
                for rel in ("debug.log", "build/out.bin", "empty"):
                    self.assertNotIn(rel, entries)
                self.assertIn(".git/config", record["git_entries"])
                self.assertIn(".git/HEAD", record["git_entries"])
                self.assertNotIn(".git/index", record["git_entries"])
                self.assertIsNotNone(record["git"]["head"])
                if name == "moved":
                    self.assertIn("lib/db.py", entries)

    def test_ac01_four_versions_walk(self):
        for name in tl.VERSIONS:
            with self.subTest(version=name):
                record = self._invariant(name, git=False)
                self.assertEqual(record["method"], tree_guard.METHOD_WALK)
                entries = record["entries"]
                self.assertEqual(entries["empty"], ["d"])
                self.assertEqual(entries["debug.log"][0], "f")
                self.assertIn("build/out.bin", entries)
                self.assertEqual(record["git_entries"], {})


def _mutations(sb):
    def app(t):
        return os.path.join(t, "app.py")

    def same_size(t):
        path = app(t)
        st = os.stat(path)
        with open(path, "rb") as f:
            data = f.read()
        changed = data.replace(b"sqlite3", b"sqlite4", 1)
        assert len(changed) == len(data) and changed != data
        tl.write(path, changed)
        os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns))

    def refresh(t):
        index = os.path.join(t, ".git", "index")
        with open(index, "rb") as f:
            old = f.read()
        for rel in ("app.py", "README.md", "lib/util.py"):
            tl.shift_mtime(os.path.join(t, *rel.split("/")))
        sb.git(["update-index", "-q", "--really-refresh"], t)
        with open(index, "rb") as f:
            # 索引のバイト列（stat の情報）は変わる。それでも記録は差分 0（.git/index を除く）
            assert f.read() != old

    return {
        "modify_tracked": lambda t: tl.append(app(t), "# changed\n"),
        "same_size_restore_mtime": same_size,
        "touch_mtime": lambda t: tl.shift_mtime(app(t)),
        "add_untracked": lambda t: tl.write(os.path.join(t, "new.txt"), "new\n"),
        "add_ignored": lambda t: tl.write(os.path.join(t, "debug2.log"), "ignored\n"),
        "delete_tracked": lambda t: os.remove(os.path.join(t, "lib", "util.py")),
        "rename_tracked": lambda t: os.rename(os.path.join(t, "lib", "util.py"), os.path.join(t, "lib", "util2.py")),
        "create_empty_dir": lambda t: os.mkdir(os.path.join(t, "newdir")),
        "remove_empty_dir": lambda t: os.rmdir(os.path.join(t, "empty")),
        "modify_git_config": lambda t: tl.append(os.path.join(t, ".git", "config"), "[bb]\n\tmarker = 1\n"),
        "add_hook": lambda t: tl.write(os.path.join(t, ".git", "hooks", "post-checkout"), "#!/bin/sh\nexit 0\n"),
        "refresh_index_stat": refresh,
        "unstage_file": lambda t: sb.git(["rm", "--cached", "-q", "lib/util.py"], t),
        "commit": lambda t: sb.git(["commit", "--allow-empty", "-q", "-m", "extra"], t),
        "remove_git_dir": lambda t: tl.rmtree_force(os.path.join(t, ".git")),
        "create_git_dir": lambda t: sb.git(["init", "-q"], t),
    }


class FsmonitorWorkFiles(unittest.TestCase):
    """LD-111 の (1)（rev-sec-final7 の I-18）: git の内蔵 fsmonitor の常駐の作業ファイル（fsmonitor--daemon.ipc のソケット・
    fsmonitor--daemon/cookies の下）は、git のフォルダの記録の根の直下と、linked worktree の git のフォルダ（共有のフォルダの
    worktrees/<id>/）の直下の、fsmonitor--daemon で始まる名前とその下を記録しない（常駐が診断の間に書いても、B30 の比べ〔compare〕が
    対象の変化として出さない）。ほかの名前・ほかの深さの項目は今どおり記録する。対象は linked worktree（記録の根は共有のフォルダ）"""

    def setUp(self):
        self.sb = tl.Sandbox()
        self.repo = self.sb.init_repo(self.sb.path("main"), {"app.py": "print(1)\n"})
        self.worktree = self.sb.path("wt")
        self.sb.git(["worktree", "add", "-q", "-b", "wt-branch", self.worktree], self.repo)
        self.area = os.path.join(self.repo, ".git", "worktrees", os.path.basename(self.worktree))
        self.assertTrue(os.path.isdir(self.area))
        self.prefix = ".git/worktrees/" + os.path.basename(self.worktree) + "/"
        self.deps = self.sb.deps()

    def tearDown(self):
        self.sb.close()

    def snapshot(self, phase="before"):
        record = tree_guard.take_snapshot(self.worktree, deps=self.deps, phase=phase, run_id=tl.RUN_ID)
        self.assertEqual(record["status"], tree_guard.STATUS_OK, record["reasons"])
        return record

    def test_work_files_are_not_recorded(self):
        # Windows でもソケットの代わりにふつうのファイルで回す（外すかどうかは名前と所で決まる）
        skipped = ("fsmonitor--daemon.ipc", "fsmonitor--daemon/cookies/1234-0")
        kept = ("other--daemon.ipc", "sub/fsmonitor--daemon.ipc")
        for rel in skipped + kept:
            tl.write(os.path.join(self.area, *rel.split("/")), "x\n")
        # 記録の根の直下（前から外す）と、worktrees の直下（<id> の外。記録する）
        tl.write(os.path.join(self.repo, ".git", "fsmonitor--daemon", "cookies", "1"), "x\n")
        tl.write(os.path.join(self.repo, ".git", "worktrees", "fsmonitor--daemon.ipc"), "x\n")
        before = self.snapshot()
        entries = before["git_entries"]
        for rel in skipped + ("fsmonitor--daemon", "fsmonitor--daemon/cookies"):
            self.assertNotIn(self.prefix + rel, entries)
        for rel in kept + ("sub",):
            self.assertIn(self.prefix + rel, entries)
        self.assertNotIn(".git/fsmonitor--daemon", entries)
        self.assertIn(".git/worktrees/fsmonitor--daemon.ipc", entries)
        self.assertIn(self.prefix + "HEAD", entries)
        # 常駐が書く形（cookies の作成と削除・ソケットの所の書き換え）は変化として出ない
        tl.write(os.path.join(self.area, "fsmonitor--daemon", "cookies", "1234-1"), "y\n")
        os.remove(os.path.join(self.area, "fsmonitor--daemon", "cookies", "1234-0"))
        tl.append(os.path.join(self.area, "fsmonitor--daemon.ipc"), "z\n")
        verdict = tree_guard.compare(before, self.snapshot("after"))
        self.assertEqual(verdict["result"], tree_guard.UNCHANGED, verdict["changes"][:5])
        # ほかの名前・ほかの深さの変化は今どおり出る
        tl.append(os.path.join(self.area, "other--daemon.ipc"), "z\n")
        tl.append(os.path.join(self.area, "sub", "fsmonitor--daemon.ipc"), "z\n")
        tl.append(os.path.join(self.repo, ".git", "worktrees", "fsmonitor--daemon.ipc"), "z\n")
        verdict = tree_guard.compare(before, self.snapshot("after"))
        self.assertEqual(changes_of(verdict), {("git", self.prefix + "other--daemon.ipc", "modified"),
                                               ("git", self.prefix + "sub/fsmonitor--daemon.ipc", "modified"),
                                               ("git", ".git/worktrees/fsmonitor--daemon.ipc", "modified")})

    @unittest.skipIf(os.name == "nt", "環境: Unix のソケットを作れない（Windows）")
    def test_real_socket_in_the_linked_worktree(self):
        # Windows でない OS の実物: linked worktree の git のフォルダの直下の fsmonitor--daemon.ipc の Unix のソケット（git_ro が
        # 通す。LD-110 の (6)）は記録に入らず、常駐がソケットを置き直して cookies を書いても変化として出ない
        import socket
        import stat

        if not hasattr(socket, "AF_UNIX"):
            self.skipTest("環境: Unix のソケットを作れない")
        path = os.path.join(self.area, "fsmonitor--daemon.ipc")

        def bind():
            server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                server.bind(path)
            except OSError as exc:
                self.skipTest("環境: ソケットを置けない（" + type(exc).__name__ + "）")
            finally:
                server.close()

        bind()
        self.assertTrue(stat.S_ISSOCK(os.lstat(path).st_mode))
        tl.write(os.path.join(self.area, "fsmonitor--daemon", "cookies", "1"), "x\n")
        before = self.snapshot()
        self.assertNotIn(self.prefix + "fsmonitor--daemon.ipc", before["git_entries"])
        os.remove(path)
        bind()
        tl.write(os.path.join(self.area, "fsmonitor--daemon", "cookies", "2"), "y\n")
        verdict = tree_guard.compare(before, self.snapshot("after"))
        self.assertEqual(verdict["result"], tree_guard.UNCHANGED, verdict["changes"][:5])


class Mutations(unittest.TestCase):
    """事前の記録の後に対象を変えると差分ありになり、記録の外の変化（無視・空のフォルダ・索引の stat）は差分 0"""

    def setUp(self):
        self.sb = tl.Sandbox()

    def tearDown(self):
        self.sb.close()

    def test_ac01_mutation_rows(self):
        mutations = _mutations(self.sb)
        deps = self.sb.deps()
        for row in tl.load_table("ac01_tree_mutations.json"):
            with self.subTest(id=row["id"]):
                given = row["input"]
                target = tl.build_version(self.sb, "before", git=given["method"] == "git", tag=row["id"])
                before = tree_guard.take_snapshot(target, deps=deps)
                self.assertEqual(before["method"], given["method"])
                mutations[given["mutation"]](target)
                after = tree_guard.take_snapshot(target, deps=deps, phase="after")
                self.assertEqual(after["status"], tree_guard.STATUS_OK, after["reasons"])
                verdict = tree_guard.compare(before, after)
                self.assertEqual(verdict["result"], row["expect"]["result"], sorted(changes_of(verdict))[:8])
                got = changes_of(verdict)
                for expected in row["expect"]["paths"]:
                    self.assertIn(tuple(expected), got)
                if row["expect"]["result"] == tree_guard.UNCHANGED:
                    self.assertEqual(got, set())


class Limits(unittest.TestCase):
    """上限の N-1 / N / N+1（AC-01「上限を超えたら検査不能と出して差分 0 と書かない」）。上限は注入で小さくする"""

    def setUp(self):
        self.sb = tl.Sandbox()

    def tearDown(self):
        self.sb.close()

    def test_default_limits(self):
        # 0.3 の定数（ファイル 20,000・256 MiB）に合わせた値。変えるときは本試験と取り決めを一緒に直す
        self.assertEqual(tree_guard.DEFAULT_LIMITS["entries"], 20000)
        self.assertEqual(tree_guard.DEFAULT_LIMITS["git_entries"], 20000)
        self.assertEqual(tree_guard.DEFAULT_LIMITS["hash_bytes"], 256 * 1024 * 1024)

    def _expect(self, record, offset, reason):
        if offset <= 0:
            self.assertEqual(record["status"], tree_guard.STATUS_OK, record["reasons"])
        else:
            self.assertEqual(record["status"], tree_guard.STATUS_UNVERIFIABLE)
            self.assertEqual(record["reasons"], [reason])
            self.assertEqual(record["entries"], {})

    def test_walk_entries(self):
        n = 5
        for offset in (-1, 0, 1):
            with self.subTest(offset=offset):
                target = self.sb.path("walk%d" % offset)
                for i in range(n + offset):
                    tl.write(os.path.join(target, "f%02d.txt" % i), "x\n")
                record = tree_guard.take_snapshot(target, deps=self.sb.deps(), limits={"entries": n})
                self._expect(record, offset, "limit_entries")

    def test_git_entries(self):
        n = 5
        for offset in (-1, 0, 1):
            with self.subTest(offset=offset):
                files = dict(("f%02d.txt" % i, "x\n") for i in range(n + offset))
                target = self.sb.init_repo(self.sb.path("git%d" % offset), files)
                record = tree_guard.take_snapshot(target, deps=self.sb.deps(), limits={"entries": n})
                self._expect(record, offset, "limit_entries")

    def test_git_area_entries(self):
        target = self.sb.init_repo(self.sb.path("area"), {"a.txt": "a\n"})
        count = tree_guard.take_snapshot(target, deps=self.sb.deps())["counts"]["git_entries"]
        for offset in (-1, 0, 1):
            with self.subTest(offset=offset):
                record = tree_guard.take_snapshot(target, deps=self.sb.deps(), limits={"git_entries": count - offset})
                self._expect(record, offset, "limit_git_entries")

    def test_hash_bytes(self):
        target = self.sb.init_repo(self.sb.path("bytes"), {"a.txt": "a" * 1000 + "\n"})
        used = tree_guard.take_snapshot(target, deps=self.sb.deps())["counts"]["hashed_bytes"]
        self.assertGreater(used, 1000)
        for offset in (-1, 0, 1):
            with self.subTest(offset=offset):
                record = tree_guard.take_snapshot(target, deps=self.sb.deps(), limits={"hash_bytes": used - offset})
                self._expect(record, offset, "limit_hash_bytes")

    def test_deadline(self):
        target = self.sb.path("deadline")
        tl.write(os.path.join(target, "a.txt"), "a\n")
        limit = 5
        for offset in (-1, 0, 1):
            with self.subTest(offset=offset):
                ticks = iter([0.0] + [float(limit + offset)] * 100)
                deps = self.sb.deps(monotonic=lambda: next(ticks))
                record = tree_guard.take_snapshot(target, deps=deps, limits={"deadline_s": limit})
                self._expect(record, offset, "deadline")


class Unverifiable(unittest.TestCase):
    """検査不能の記録（差分 0 と書かない）"""

    def setUp(self):
        self.sb = tl.Sandbox()

    def tearDown(self):
        self.sb.close()

    def _reasons(self, target, **deps_overrides):
        record = tree_guard.take_snapshot(target, deps=self.sb.deps(**deps_overrides))
        self.assertEqual(record["status"], tree_guard.STATUS_UNVERIFIABLE)
        self.assertEqual(record["entries"], {})
        return record

    def test_target_kinds(self):
        self.assertEqual(self._reasons(self.sb.path("missing"))["reasons"], ["target_missing"])
        tl.write(self.sb.path("file.txt"), "x\n")
        self.assertEqual(self._reasons(self.sb.path("file.txt"))["reasons"], ["target_not_dir"])
        os.makedirs(self.sb.path("real"))
        if not make_dir_link(self.sb.path("real"), self.sb.path("link")):
            self.skipTest("フォルダへのリンクを作れない環境")
        self.assertEqual(self._reasons(self.sb.path("link"))["reasons"], ["target_link"])

    def test_git_dir_link(self):
        other = self.sb.init_repo(self.sb.path("other"), {"a.txt": "a\n"})
        target = self.sb.path("linked")
        tl.write(os.path.join(target, "a.txt"), "a\n")
        if not make_dir_link(os.path.join(other, ".git"), os.path.join(target, ".git")):
            self.skipTest("フォルダへのリンクを作れない環境")
        self.assertEqual(self._reasons(target)["reasons"], ["git_dir_link"])

    def test_core_worktree_elsewhere_stops_before_git(self):
        # LD-102 の (1): 対象の設定の core.worktree が確かめた根と違う所を指すと、git_ro は git を呼ばない（git が別の作業ツリーを
        # 使う形は、git を呼ぶ前に止まる）。前の期待（git を呼んでから toplevel_mismatch）はこの決定と合わない
        target = self.sb.init_repo(self.sb.path("wt-mismatch"), {"a.txt": "a\n"})
        elsewhere = self.sb.path("elsewhere")
        os.makedirs(elsewhere)
        self.sb.git(["config", "core.worktree", elsewhere.replace("\\", "/")], target)
        calls = []
        real = self.sb.runner()

        def runner(argv, cwd):
            calls.append(list(argv))
            return real(argv, cwd)

        self.assertEqual(self._reasons(target, git=runner)["reasons"], ["git_metadata_link"])
        self.assertEqual(calls, [])

    def test_toplevel_mismatch(self):
        # git_ro の確かめを外れて git の作業ツリーの最上位が対象と違ったときの備え（tree_guard の分岐）: rev-parse --show-toplevel
        # だけ別のフォルダを返す実行器で、toplevel_mismatch の検査不能になる
        target = self.sb.init_repo(self.sb.path("top-mismatch"), {"a.txt": "a\n"})
        elsewhere = self.sb.path("elsewhere-top")
        os.makedirs(elsewhere)
        real = self.sb.runner()

        def runner(argv, cwd):
            if "--show-toplevel" in argv:
                return (0, safe_io.to_slash(elsewhere) + "\n", "")
            return real(argv, cwd)

        self.assertEqual(self._reasons(target, git=runner)["reasons"], ["toplevel_mismatch"])

    def test_inv43_safe_directory(self):
        target = self.sb.init_repo(self.sb.path("unsafe"), {"a.txt": "a\n"})
        record = self._reasons(target, git=self.sb.runner({"GIT_TEST_ASSUME_DIFFERENT_OWNER": "1"}))
        self.assertEqual(record["reasons"], ["safe_directory"])
        ok = tree_guard.take_snapshot(target, deps=self.sb.deps())
        verdict = tree_guard.compare(ok, record)
        self.assertEqual(verdict["result"], tree_guard.UNVERIFIABLE)
        self.assertEqual(verdict["reasons"], ["safe_directory"])

    def test_git_failures(self):
        target = self.sb.init_repo(self.sb.path("fail"), {"a.txt": "a\n"})
        for kind in (git_ro.TIMEOUT, git_ro.OUTPUT_LIMIT, git_ro.EXEC_ERROR):
            with self.subTest(kind=kind):
                record = self._reasons(target, git=lambda argv, cwd, k=kind: git_ro.RawResult(None, "", "", k))
                self.assertEqual(record["reasons"], ["git_error"])
                self.assertEqual(record["detail"]["kind"], kind)
        record = self._reasons(target, env=dict(self.sb.env, PATH=""))
        self.assertEqual(record["detail"]["kind"], git_ro.GIT_MISSING)

    def test_crafted_index_paths_are_not_read(self):
        # 細工した索引のパス（対象の外・Windows のドライブ・代替データストリーム）は読まずに ["u"] にする
        target = self.sb.init_repo(self.sb.path("crafted"), {"a.txt": "a\n"})
        real = self.sb.runner()
        oid = "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391"
        bad = ["../outside.txt", "sub/../../x.txt", "/etc/hostname"]
        if os.name == "nt":
            bad += ["C:/Windows/win.ini", "a.txt:stream"]

        def runner(argv, cwd):
            if "ls-files" in argv and "-s" in argv:
                return (0, "".join("100644 %s 0\t%s\0" % (oid, p) for p in ["a.txt"] + bad), "")
            return real(argv, cwd)

        reads = []
        original = safe_io.read_bytes

        def spy(path, *args, **kwargs):
            reads.append(path)
            return original(path, *args, **kwargs)

        with mock.patch.object(tree_guard.safe_io, "read_bytes", side_effect=spy):
            record = tree_guard.take_snapshot(target, deps=self.sb.deps(git=runner))
        self.assertEqual(record["status"], tree_guard.STATUS_OK, record["reasons"])
        for rel in bad:
            self.assertEqual(record["entries"][rel], ["u"], rel)
        self.assertEqual(record["entries"]["a.txt"][0], "f")
        target_real = safe_io.realpath(target)
        # プラグイン自身の資産（evidence/do-not-read.json など）は、プロセスの中で初めて使うときに読み込まれて使い回される。
        # 先に走った試験によって見張りに映るかどうかが変わるので数えない（確かめるのは対象の読み取りだけ）
        assets = safe_io.realpath(paths.references_root())
        target_reads = [path for path in reads if not safe_io.is_within(safe_io.realpath(path), assets)]
        self.assertTrue(target_reads)
        for path in target_reads:
            self.assertTrue(safe_io.is_within(safe_io.realpath(path), target_real), path)

    def test_unreadable_root(self):
        target = self.sb.path("unlistable")
        tl.write(os.path.join(target, "a.txt"), "a\n")
        with mock.patch.object(tree_guard, "_listdir", return_value=([], True)):
            self.assertEqual(self._reasons(target)["reasons"], ["unreadable_root"])

    def test_index_unparsed(self):
        target = self.sb.init_repo(self.sb.path("garbage"), {"a.txt": "a\n"})
        real = self.sb.runner()

        def runner(argv, cwd):
            if "ls-files" in argv and "-s" in argv:
                return (0, "garbage\0", "")
            return real(argv, cwd)

        self.assertEqual(self._reasons(target, git=runner)["reasons"], ["index_unparsed"])


class MetadataDetailLabels(unittest.TestCase):
    """LD-106 の (12): B06・B30 の検査不能の表示は、git_ro が git を呼ばなかった細目（GitResult.detail）ごとの文。細目が無い・
    知らない細目は git_metadata_link の文のまま。文は preflight の GIT_DETAIL_LABELS と同じ（tree は preflight を読み込まない）"""

    B06_LINE = "対象の記録: 検査不能（%s）。終了時の不変の確認は「検査不能」になります"
    B30_LINE = "対象の不変: 検査不能（%s）。「差分 0」とは書きません"

    def setUp(self):
        self.sb = tl.Sandbox()
        self.calls = []
        real = self.sb.runner()

        def runner(argv, cwd):
            self.calls.append(list(argv))
            return real(argv, cwd)

        self.deps = self.sb.deps(git=runner)

    def tearDown(self):
        self.sb.close()

    def use_target(self, name):
        target = self.sb.init_repo(self.sb.path(name), {"a.txt": "a\n"})
        real = safe_io.to_slash(safe_io.realpath(target))
        safe_io.ensure_dir(paths.work_dir(self.deps, tl.RUN_ID), paths.roots(self.deps))
        state = window.new_state(tl.RUN_ID, "audit")
        state.update(target_realpath=real, target_key=paths.target_key(real), data_root=safe_io.to_slash(self.sb.base),
                     data_root_kind="home")
        window.save_state(self.deps, tl.RUN_ID, state)
        self.calls[:] = []
        return target

    def test_labels_match_preflight_and_cover_details(self):
        from preflight import preflight

        self.assertEqual(tree_guard.GIT_DETAIL_LABELS, preflight.GIT_DETAIL_LABELS)
        self.assertEqual(set(tree_guard.GIT_DETAIL_LABELS), set(git_ro.DETAILS))

    def test_b06_line_per_detail(self):
        # git_ro.run を細目つきの METADATA_LINK を返す偽物にして、すべての細目の文を確かめる
        self.use_target("per-detail")
        rows = [(detail, tree_guard.GIT_DETAIL_LABELS[detail]) for detail in git_ro.DETAILS]
        rows += [(None, tree_guard.REASON_LABELS["git_metadata_link"]), ("unknown_detail", tree_guard.REASON_LABELS["git_metadata_link"])]
        for detail, label in rows:
            with self.subTest(detail=detail):

                def fake_run(call_id, params=(), cwd=None, deps=None, d=detail):
                    return git_ro.GitResult(call_id, [], None, "", "", git_ro.METADATA_LINK, detail=d)

                with mock.patch.object(git_ro, "run", fake_run):
                    env = tree_guard.snapshot_envelope(tl.RUN_ID, deps=self.deps)
                self.assertEqual((env["exit"], env["data"]["reasons"]), (12, ["git_metadata_link"]), env["display"])
                self.assertEqual(env["display"][0], self.B06_LINE % label)
                self.assertEqual(env["data"]["detail"]["detail"], detail)

    def test_b06_real_details(self):
        # 実際の git_ro の確かめで出る細目（include・部分 clone・core.excludesFile・remotes の項目）
        rows = (
            ("include", "[include]\n\tpath = x.inc\n", None, git_ro.DETAIL_INCLUDE),
            ("partial-clone", "[extensions]\n\tpartialClone = origin\n", None, git_ro.DETAIL_PARTIAL_CLONE),
            ("path-setting", "[core]\n\texcludesFile = x.ignore\n", None, git_ro.DETAIL_PATH_SETTING),
            ("remote-files", None, ("remotes", "origin"), git_ro.DETAIL_REMOTE_FILES),
        )
        for row_id, config, extra, detail in rows:
            with self.subTest(id=row_id):
                target = self.use_target("real-" + row_id)
                if config is not None:
                    tl.append(os.path.join(target, ".git", "config"), config)
                if extra is not None:
                    tl.write(os.path.join(target, ".git", *extra), "URL: x\n")
                env = tree_guard.snapshot_envelope(tl.RUN_ID, deps=self.deps)
                self.assertEqual((env["exit"], env["data"]["reasons"], self.calls), (12, ["git_metadata_link"], []), env["display"])
                self.assertEqual(env["display"][0], self.B06_LINE % tree_guard.GIT_DETAIL_LABELS[detail])
                self.assertNotIn(tree_guard.REASON_LABELS["git_metadata_link"], env["display"][0])

    def test_b30_line_uses_the_detail_of_the_after_record(self):
        target = self.use_target("b30")
        self.assertEqual(tree_guard.snapshot_envelope(tl.RUN_ID, deps=self.deps)["exit"], 0)
        tl.append(os.path.join(target, ".git", "config"), "[include]\n\tpath = x.inc\n")
        self.calls[:] = []
        env = tree_guard.verify_envelope(tl.RUN_ID, deps=self.deps)
        self.assertEqual((env["exit"], env["data"]["result"], env["data"]["reasons"], self.calls),
                         (12, "unverifiable", ["git_metadata_link"], []), env["display"])
        self.assertEqual(env["display"][0], self.B30_LINE % tree_guard.GIT_DETAIL_LABELS[git_ro.DETAIL_INCLUDE])


class Compare(unittest.TestCase):
    def setUp(self):
        self.sb = tl.Sandbox()
        self.target = self.sb.init_repo(self.sb.path("cmp"), {"a.txt": "a\n"})
        self.record = tree_guard.take_snapshot(self.target, deps=self.sb.deps())

    def tearDown(self):
        self.sb.close()

    def test_record_invalid(self):
        tampered = json.loads(json.dumps(self.record))
        tampered["entries"]["a.txt"] = ["f", 2, "0" * 64]
        verdict = tree_guard.compare(self.record, tampered)
        self.assertEqual((verdict["result"], verdict["reasons"]), (tree_guard.UNVERIFIABLE, ["record_invalid"]))
        self.assertEqual(tree_guard.compare(self.record, {"schema": "x"})["reasons"], ["record_invalid"])

    def test_target_changed(self):
        other = tree_guard.take_snapshot(self.sb.init_repo(self.sb.path("cmp2"), {"a.txt": "a\n"}), deps=self.sb.deps())
        self.assertEqual(tree_guard.compare(self.record, other)["reasons"], ["target_changed"])

    def test_same_record_is_unchanged(self):
        verdict = tree_guard.compare(self.record, json.loads(json.dumps(self.record)))
        self.assertEqual((verdict["result"], verdict["changes"]), (tree_guard.UNCHANGED, []))

    def test_own_folder_in_walk_records(self):
        # フォルダも記録する walk の方式では、置き場所までの途中のフォルダが増えたことも、置き場所の中の違いとして数える
        folder = self.sb.path("walked")
        tl.write(os.path.join(folder, "a.txt"), "a\n")
        before = tree_guard.take_snapshot(folder, deps=self.sb.deps())
        own = names.OUTPUT_ROOT_SLASH + "/walked/"
        tl.write(os.path.join(folder, *(own + "consents/consent.json").split("/")), "{}\n")
        after = tree_guard.take_snapshot(folder, deps=self.sb.deps())
        self.assertEqual(after["method"], tree_guard.METHOD_WALK)
        verdict = tree_guard.compare(before, after, own)
        self.assertEqual((verdict["result"], verdict["changes"]), (tree_guard.UNCHANGED, []))
        self.assertEqual(verdict["own_changes"], 7)  # 途中の 4 フォルダ・対象のフォルダ・consents・consent.json
        # 渡さなければ（置き場所の記録が無ければ）、すべて対象の変化に数える
        verdict = tree_guard.compare(before, after)
        self.assertEqual((verdict["result"], len(verdict["changes"]), verdict["own_changes"]), (tree_guard.CHANGED, 7, 0))
        # 途中のフォルダの隣に別の物が増えれば、対象の変化に数える
        tl.write(os.path.join(folder, ".agent", "memo.txt"), "x\n")
        verdict = tree_guard.compare(before, tree_guard.take_snapshot(folder, deps=self.sb.deps()), own)
        self.assertEqual([change["path"] for change in verdict["changes"]], [".agent/memo.txt"])


class Envelopes(unittest.TestCase):
    """B06 `tree snapshot --run <R>`・B30 `tree verify --run <R>` の封筒・終了コード・記録の置き場所"""

    def setUp(self):
        self.sb = tl.Sandbox()
        self.deps = self.sb.deps()
        self.target = tl.build_version(self.sb, "before", git=True, tag="env")
        self.real = safe_io.to_slash(safe_io.realpath(self.target))
        self.key = paths.target_key(self.real)
        self.target_dir = paths.target_dir(self.sb.base, self.real, self.key)
        safe_io.ensure_dir(paths.work_dir(self.deps, tl.RUN_ID), paths.roots(self.deps))
        state = window.new_state(tl.RUN_ID, "audit")
        state.update(target_realpath=self.real, target_key=self.key, data_root=safe_io.to_slash(self.sb.base), data_root_kind="home")
        window.save_state(self.deps, tl.RUN_ID, state)
        registry.ensure_target(self.deps, self.key, self.real, "self", None, self.sb.base, "home", self.target_dir)

    def tearDown(self):
        self.sb.close()

    def test_b06_b30_unchanged(self):
        env = tree_guard.snapshot_envelope(tl.RUN_ID, deps=self.deps)
        self.assertEqual((env["exit"], env["data"]["status"], env["cmd"]), (0, "ok", "tree snapshot"))
        self.assertTrue(os.path.isfile(env["data"]["record"]))
        json.loads(output.render(env))
        audit_like_reads(self.target, self.deps)
        env = tree_guard.verify_envelope(tl.RUN_ID, deps=self.deps)
        self.assertEqual((env["exit"], env["data"]["result"]), (0, "unchanged"), env["display"])
        self.assertTrue(env["data"]["persisted"])
        self.assertTrue(env["display"][0].startswith("対象の不変: 差分 0"))
        run_dir = os.path.join(self.target_dir, "runs", tl.RUN_ID)
        for name in (tree_guard.BEFORE_NAME, tree_guard.AFTER_NAME):
            self.assertTrue(os.path.isfile(os.path.join(run_dir, name)), name)
        self.assertFalse(safe_io.is_within(safe_io.realpath(run_dir), safe_io.realpath(self.target)))

    def test_b30_changed_exit_12(self):
        tree_guard.snapshot_envelope(tl.RUN_ID, deps=self.deps)
        tl.append(os.path.join(self.target, "app.py"), "# written during the audit\n")
        env = tree_guard.verify_envelope(tl.RUN_ID, deps=self.deps)
        self.assertEqual((env["exit"], env["data"]["result"]), (12, "changed"))
        self.assertTrue(env["display"][0].startswith("対象の不変: 差分あり"))
        self.assertIn("  変更: app.py", env["display"])
        self.assertIn({"area": "worktree", "path": "app.py", "change": "modified"}, env["data"]["changes"])

    def test_b30_own_output_is_not_a_change(self):
        # .gitignore で除外されていない対象では、承諾の記録と報告書が未追跡のファイルとして現れる。置き場所の中の違いは対象の
        # 変化に数えず、件数を示す
        tree_guard.snapshot_envelope(tl.RUN_ID, deps=self.deps)
        place = outputs.prepare(self.deps, self.key, self.real, boundary=self.sb.root)
        self.assertEqual(place.kind, "repo")
        for rel in ("consents/consent.json", "20261224_reports/detail.md"):
            safe_io.ensure_dir(os.path.dirname(place.path(rel)), place.roots())
            safe_io.write_text(place.path(rel), "x\n", place.roots())
        env = tree_guard.verify_envelope(tl.RUN_ID, deps=self.deps)
        self.assertEqual((env["exit"], env["data"]["result"], env["data"]["own_changes"]), (0, "unchanged", 2), env["display"])
        self.assertIn("本プラグインの成果物の置き場所の 2 件を除く", env["display"][0])
        # 置き場所の外（.agent の下のほかの場所・本体）は対象の変化のまま
        tl.write(os.path.join(self.target, ".agent", "memo.md"), "x\n")
        tl.write(os.path.join(os.path.dirname(place.dir), "other", "x.md"), "x\n")
        env = tree_guard.verify_envelope(tl.RUN_ID, deps=self.deps)
        self.assertEqual((env["exit"], env["data"]["result"]), (12, "changed"))
        self.assertEqual(sorted(change["path"] for change in env["data"]["changes"]), [names.OUTPUT_ROOT_SLASH + "/other/x.md", ".agent/memo.md"])

    def test_b30_without_before(self):
        env = tree_guard.verify_envelope(tl.RUN_ID, deps=self.deps)
        self.assertEqual((env["exit"], env["data"]["result"], env["data"]["reasons"]), (12, "unverifiable", ["no_before"]))
        self.assertIn("「差分 0」とは書きません", env["display"][0])

    def test_b30_before_tampered(self):
        tree_guard.snapshot_envelope(tl.RUN_ID, deps=self.deps)
        path = os.path.join(paths.work_dir(self.deps, tl.RUN_ID), tree_guard.BEFORE_NAME)
        record = safe_io.read_json(path, max_bytes=64 * 1024 * 1024)
        record["entries"]["app.py"] = ["f", 1, "0" * 64]
        safe_io.write_json(path, record, paths.roots(self.deps))
        env = tree_guard.verify_envelope(tl.RUN_ID, deps=self.deps)
        self.assertEqual((env["exit"], env["data"]["reasons"]), (12, ["before_invalid"]))

    def test_b06_unverifiable_exit_12(self):
        deps = self.sb.deps(git=self.sb.runner({"GIT_TEST_ASSUME_DIFFERENT_OWNER": "1"}))
        env = tree_guard.snapshot_envelope(tl.RUN_ID, deps=deps)
        self.assertEqual((env["exit"], env["data"]["status"], env["data"]["reasons"]), (12, "unverifiable", ["safe_directory"]))
        self.assertIn("検査不能", env["display"][0])
        env = tree_guard.verify_envelope(tl.RUN_ID, deps=self.deps)
        self.assertEqual((env["exit"], env["data"]["result"]), (12, "unverifiable"))

    def test_git_that_cannot_start(self):
        # git を起動できないときは、要る版を PATH に置くことを案内する。ほかの失敗（時間切れなど）の文は変えない
        absent = "git を起動できません。git 2.38 以降を PATH に置いてください"

        def failing(kind):
            return {"git": lambda argv, cwd: git_ro.RawResult(None, "", "", kind)}

        no_git = {"env": dict(self.sb.env, PATH="")}
        rows = (("not_found", no_git, absent), ("exec_error", failing(git_ro.EXEC_ERROR), absent),
                ("timeout", failing(git_ro.TIMEOUT), "git の読み取りが失敗しました"))
        for row_id, overrides, label in rows:
            with self.subTest(id=row_id):
                env = tree_guard.snapshot_envelope(tl.RUN_ID, deps=self.sb.deps(**overrides))
                self.assertEqual((env["exit"], env["data"]["reasons"]), (12, ["git_error"]))
                self.assertEqual(env["display"][0], "対象の記録: 検査不能（%s）。終了時の不変の確認は「検査不能」になります" % label)
        # 記録の後に git が使えなくなったとき
        self.assertEqual(tree_guard.snapshot_envelope(tl.RUN_ID, deps=self.deps)["exit"], 0)
        env = tree_guard.verify_envelope(tl.RUN_ID, deps=self.sb.deps(**no_git))
        self.assertEqual((env["exit"], env["data"]["reasons"]), (12, ["git_error"]))
        self.assertEqual(env["display"][0], "対象の不変: 検査不能（%s）。「差分 0」とは書きません" % absent)

    def test_b06_target_unknown(self):
        window.update_state(self.deps, tl.RUN_ID, target_realpath=None)
        env = tree_guard.snapshot_envelope(tl.RUN_ID, deps=self.deps)
        self.assertEqual((env["exit"], env["data"]["reasons"]), (12, ["target_unknown"]))

    def test_state_missing_is_exit_13(self):
        other = "r20261123T010203Z-00000000"
        env = tree_guard.snapshot_envelope(other, deps=self.deps)
        self.assertEqual((env["exit"], env["ok"]), (13, False))

    def test_main_argv(self):
        for words, code in ((["tree", "snapshot", "--run", tl.RUN_ID], 0), (["tree", "verify", "--run", tl.RUN_ID], 0)):
            with self.subTest(words=words):
                buffer = io.StringIO()
                with contextlib.redirect_stdout(buffer):
                    self.assertEqual(tree_guard.main(words, deps=self.deps), code)
                lines = buffer.getvalue().splitlines()
                self.assertEqual(len(lines), 1)
                self.assertEqual(json.loads(lines[0])["cmd"], " ".join(words[:2]))
        for words in (["tree", "snapshot", "--run"], ["tree", "verify", "--run", "r1"], ["tree", "verify", "--run", tl.RUN_ID, "--x"], ["tree", "diff", "--run", tl.RUN_ID]):
            with self.subTest(words=words):
                with self.assertRaises(tl.BBError) as caught:
                    tree_guard.main(words, deps=self.deps)
                self.assertEqual(caught.exception.exit_code, 2)
