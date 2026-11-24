# core/paths の試験（AC-03 の解決〔L1。除外の確認は注入〕・INV-46・INV-47・4.3 のフォルダ名・4.1 の場所・
#   LD-71 の実体パスにする前の経路〔os.getcwd() と PWD〕のリンク）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import contextlib
import json
import os
import shutil
import tempfile
import unittest
from datetime import datetime, timezone
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import jsonio, paths, safe_io  # noqa: E402
from core.deps import Deps  # noqa: E402

if _TESTS not in sys.path:
    sys.path.append(_TESTS)
import git_marker  # noqa: E402

DATA_REL = (".claude", ".local", "plugins", "bug-bounty")


def load_table(name):
    with open(os.path.join(_TESTS, "tables", name), encoding="utf-8") as handle:
        return json.load(handle)


def make_dir_link(src, dst):
    try:
        if os.name == "nt":
            import _winapi

            _winapi.CreateJunction(src, dst)
        else:
            os.symlink(src, dst, target_is_directory=True)
        return True
    except (OSError, AttributeError, ImportError):
        return False


def make_deps(home):
    return Deps(now=lambda: datetime(2026, 11, 23, tzinfo=timezone.utc), local_tz=timezone.utc, home_base=home, env={})


def build_layout(root, spec):
    """表の layout を一時フォルダに作る。リンクを作れなければ False"""
    for rel in spec.get("dirs", []):
        os.makedirs(os.path.join(root, rel), exist_ok=True)
    for rel in spec.get("repos", []):
        git_marker.make(os.path.join(root, rel))
    for rel in spec.get("gitfiles", []):
        os.makedirs(os.path.join(root, rel), exist_ok=True)
        with open(os.path.join(root, rel, ".git"), "w", encoding="utf-8") as handle:
            handle.write("gitdir: ../elsewhere/.git/worktrees/wt\n")
        # LD-99 の (4): gitfile の先は受け入れの形（HEAD・commondir の先の objects と refs）を求めるので、worktree の形を置く
        # （前の配置は先が無い gitfile で、写しの find_repo_root だけが受け入れていた）
        main_git = git_marker.make(os.path.join(root, os.path.dirname(rel), "elsewhere"))
        wt_git = os.path.join(main_git, "worktrees", "wt")
        os.makedirs(wt_git, exist_ok=True)
        with open(os.path.join(wt_git, "HEAD"), "w", encoding="utf-8", newline="\n") as handle:
            handle.write("ref: refs/heads/wt\n")
        with open(os.path.join(wt_git, "commondir"), "w", encoding="utf-8", newline="\n") as handle:
            handle.write("../..\n")
    for link in spec.get("links", []):
        if not make_dir_link(os.path.join(root, link["to"]), os.path.join(root, link["link"])):
            return False
    os.makedirs(os.path.join(root, spec["cwd"]), exist_ok=True)
    os.makedirs(os.path.join(root, spec["target"]), exist_ok=True)
    return True


def rel_path(root, rel):
    return os.path.join(root, *rel.split("/"))


@contextlib.contextmanager
def injected_links(root, spec):
    """LD-71 の行の注入（作れないリンクの形）: fake_links のフォルダを is_link_like がリンクとし、realpath は fake_real の写像
    （リンクのフォルダ → 実体のフォルダ）を当ててから求める"""
    links = set(os.path.normcase(rel_path(root, rel)) for rel in spec.get("fake_links", []))
    mapping = [(rel_path(root, link), rel_path(root, real)) for link, real in sorted(spec.get("fake_real", {}).items())]
    if not links and not mapping:
        yield
        return
    real_is_link_like = safe_io.is_link_like
    real_realpath = safe_io.realpath

    def is_link_like(path):
        return os.path.normcase(os.path.abspath(path)) in links or real_is_link_like(path)

    def realpath(path):
        absolute = os.path.abspath(path)
        for link, real in mapping:
            if safe_io.is_within(absolute, link):
                absolute = real + absolute[len(link):]
                break
        return real_realpath(absolute)

    with mock.patch.object(safe_io, "is_link_like", is_link_like), mock.patch.object(safe_io, "realpath", realpath):
        yield


class StorageTable(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-paths-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_ac03_rows(self):
        table = load_table("ac03_storage_resolution.json")
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                root = os.path.join(self.tmp, row["id"])
                os.makedirs(root)
                spec = row["input"]
                if not build_layout(root, spec):
                    self.skipTest("フォルダのリンクを作れない環境")
                home = os.path.join(root, spec.get("home_under", "home-user"), *DATA_REL)
                deps = make_deps(home)
                calls = []
                checker = None
                if spec["excluded"] is not None:

                    def checker(repo_root, value=spec["excluded"]):
                        calls.append(repo_root)
                        return value

                target = os.path.join(root, spec["target"])
                if "pwd" in spec or "pwd_raw" in spec:
                    decision = self.ld71_decision(deps, root, spec, target, checker)
                else:
                    decision = paths.resolve_data_root(deps, os.path.join(root, spec["cwd"]), target, checker, boundary=root)
                expect = row["expect"]
                self.assertEqual(decision["kind"], expect["kind"])
                self.assertEqual(decision["reason"], expect["reason"])
                if expect["kind"] == "repo":
                    repo_root = os.path.join(root, expect["root"])
                    self.assertTrue(safe_io.same_path(decision["repo_root"], repo_root))
                    self.assertTrue(safe_io.same_path(decision["data_root"], os.path.join(repo_root, *DATA_REL)))
                    self.assertEqual(len(calls), 1)
                    self.assertTrue(safe_io.same_path(calls[0], repo_root))
                elif expect["kind"] == "home":
                    self.assertTrue(safe_io.same_path(decision["data_root"], home))
                else:
                    self.assertIsNone(decision["data_root"])
                if decision["data_root"] is not None:
                    # INV-46: 保存先の実体パスが対象の配下にある件数 0
                    self.assertFalse(safe_io.is_within(safe_io.realpath(decision["data_root"]), safe_io.realpath(target)))

    def ld71_decision(self, deps, root, spec, target, checker):
        """LD-71 の行（pwd か pwd_raw の欄がある）: cwd は os.getcwd() の値（実体パスにする前）。Deps.env の PWD は pwd（一時フォルダ
        からの相対を絶対パスにした値）か pwd_raw（そのままの値）で、null は変数が無い。preflight の decide_root と同じく、
        paths.storage_cwd が選んだ作業ディレクトリを resolve_data_root に渡す"""
        env = {}
        if spec.get("pwd") is not None:
            env[paths.PWD_VAR] = rel_path(root, spec["pwd"])
        elif spec.get("pwd_raw") is not None:
            env[paths.PWD_VAR] = spec["pwd_raw"]
        deps = deps.replace(env=env)
        with injected_links(root, spec):
            chosen = paths.storage_cwd(deps, rel_path(root, spec["cwd"]), boundary=root)
            return paths.resolve_data_root(deps, chosen, target, checker, boundary=root)


class FixedLocation(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-fixed-"))
        build_layout(self.tmp, {"repos": ["ws", "tgt"], "dirs": ["plain"], "cwd": "plain", "target": "tgt"})
        self.home = os.path.join(self.tmp, "home-user", *DATA_REL)
        self.deps = make_deps(self.home)
        self.target = os.path.join(self.tmp, "tgt")
        self.repo_data = os.path.join(self.tmp, "ws", *DATA_REL)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def decide(self, fixed, excluded):
        return paths.decide_data_root(
            self.deps, os.path.join(self.tmp, "plain"), self.target, lambda root: excluded, fixed=fixed, boundary=self.tmp
        )

    def test_fixed_repo_kept(self):
        decision = self.decide({"data_root": self.repo_data, "data_root_kind": "repo"}, paths.EXCLUDED)
        self.assertTrue(decision["fixed_used"])
        self.assertEqual(decision["kind"], "repo")
        self.assertTrue(safe_io.same_path(decision["data_root"], self.repo_data))

    def test_fixed_repo_no_longer_excluded(self):
        decision = self.decide({"data_root": self.repo_data, "data_root_kind": "repo"}, paths.NOT_EXCLUDED)
        self.assertFalse(decision["fixed_used"])
        self.assertEqual(decision["warnings"][0]["code"], "fixed_invalid")
        self.assertEqual(decision["kind"], "home")

    def test_fixed_repo_that_is_target(self):
        decision = self.decide({"data_root": os.path.join(self.target, *DATA_REL), "data_root_kind": "repo"}, paths.EXCLUDED)
        self.assertFalse(decision["fixed_used"])
        self.assertEqual(decision["warnings"][0]["code"], "fixed_invalid")

    def test_fixed_home(self):
        decision = self.decide({"data_root": self.home, "data_root_kind": "home"}, paths.EXCLUDED)
        self.assertTrue(decision["fixed_used"])
        self.assertEqual(decision["kind"], "home")
        other = self.decide({"data_root": os.path.join(self.tmp, "other-home"), "data_root_kind": "home"}, paths.EXCLUDED)
        self.assertFalse(other["fixed_used"])
        self.assertTrue(other["warnings"])


class FolderNames(unittest.TestCase):
    def test_slug_rows(self):
        table = load_table("ac03_folder_names.json")
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                text = row["input"]["text"] * row["input"].get("repeat", 1)
                value = paths.slug(text)
                if "slug" in row["expect"]:
                    self.assertEqual(value, row["expect"]["slug"])
                if "length" in row["expect"]:
                    self.assertEqual(len(value), row["expect"]["length"])

    def test_names_stay_safe(self):
        names = ["Acme", "acme", "..", "a/b", "a\\b", "CON", "顧客", "x" * 300, ""]
        seen = set()
        for name in names:
            with self.subTest(name=name):
                folder = paths.customer_dir_name(name)
                self.assertNotIn("/", folder)
                self.assertNotIn("\\", folder)
                self.assertNotIn("..", folder)
                self.assertLessEqual(len(folder), 64)
                self.assertNotIn(folder, seen)
                seen.add(folder)
        data_root = os.path.join(tempfile.gettempdir(), "bb-data-root")
        for name in names:
            with self.subTest(target=name):
                path = paths.target_dir(data_root, os.path.join(data_root, "..", name or "t"), customer_name=name or None)
                self.assertTrue(safe_io.is_within(os.path.abspath(path), os.path.abspath(data_root)))

    def test_target_key(self):
        key = paths.target_key(_SCRIPTS)
        self.assertEqual(len(key), 64)
        self.assertEqual(key, paths.target_key(os.path.join(_SCRIPTS, "core", "..")))
        self.assertEqual(key, jsonio.sha256_hex(os.path.normcase(os.path.realpath(_SCRIPTS))))


class Locations(unittest.TestCase):
    def test_builders(self):
        deps = make_deps(os.path.join(tempfile.gettempdir(), "bb-loc", *DATA_REL))
        nonce = "0" * 32
        self.assertTrue(paths.pending_path(deps, nonce).endswith(jsonio.sha256_hex(nonce) + ".json"))
        self.assertTrue(paths.nonce_path(deps, "s1", nonce).endswith(os.path.join("s1", "nonce", jsonio.sha256_hex(nonce) + ".json")))
        for function, value in ((paths.session_dir, ".."), (paths.session_dir, "a/b"), (paths.work_dir, "x"), (paths.registry_target_path, "abc")):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    function(deps, value)
        with self.assertRaises(ValueError):
            paths.pending_path(deps, "zz")

    def test_plugin_locations(self):
        self.assertTrue(os.path.isfile(os.path.join(paths.plugin_root(), ".claude-plugin", "plugin.json")))
        self.assertTrue(safe_io.same_path(paths.scripts_root(), _SCRIPTS))
        self.assertNotEqual(paths.plugin_version(), "")


if __name__ == "__main__":
    unittest.main()
