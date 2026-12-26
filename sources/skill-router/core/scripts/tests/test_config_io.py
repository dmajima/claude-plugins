"""Unit tests for ``config_io`` - given places, refused storage and guarded appends.

Two invariants live here and nowhere else:

1. The two directories are only taken from the caller.  How they are chosen is
   tested on the Node.js side (``lib/places.mjs``), against the generated package.
2. Every append into ``<base>`` goes through :func:`config_io.open_append`,
   which refuses to follow a link and creates the file owner-only.  Both
   properties fail silently when broken - the write simply lands somewhere else,
   or with wider permissions - so they are pinned rather than assumed.

Run from the repository root::

    # PY is the absolute path to the Python executable in workspace/.venv.
    "$PY" -I -B -X utf8 sources/skill-router/core/scripts/tests/test_config_io.py
"""
from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

_LIB = Path(__file__).resolve().parent.parent / "routing"
sys.path.insert(0, str(_LIB))

import config_io  # noqa: E402


class GivenPlacesTests(unittest.TestCase):
    """The two directories come from ``lib/places.mjs``. Python never decides them.

    A second resolver would erase the boundary between them: ``<base>`` may be
    inside the opened repository, ``<venv-base>`` must not be.
    """

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        env = {k: v for k, v in os.environ.items() if not k.startswith("SKILL_ROUTER_")}
        patch = mock.patch.dict(os.environ, env, clear=True)
        patch.start()
        self.addCleanup(patch.stop)

    def test_the_given_directories_are_used_as_they_are(self) -> None:
        os.environ["SKILL_ROUTER_BASE"] = str(self.root / "base")
        os.environ["SKILL_ROUTER_VENV_BASE"] = str(self.root / "venv")
        self.assertEqual(config_io.resolve_base_dir(), self.root / "base")
        self.assertEqual(config_io.resolve_venv_base(), self.root / "venv")
        self.assertFalse((self.root / "base").exists())

    def test_nothing_else_supplies_a_directory(self) -> None:
        """ほかの変数・ホーム・作業ディレクトリから、代わりの場所を作らないこと。"""
        (self.root / ".git").mkdir()
        os.environ.update(CLAUDE_PLUGIN_DATA=str(self.root), CLAUDE_PROJECT_DIR=str(self.root),
                          HOME=str(self.root), USERPROFILE=str(self.root))
        for value in (None, "", "relative/base"):
            for name in ("SKILL_ROUTER_BASE", "SKILL_ROUTER_VENV_BASE"):
                os.environ.pop(name, None)
                if value is not None:
                    os.environ[name] = value
            for resolve in (config_io.resolve_base_dir, config_io.resolve_venv_base):
                with self.subTest(value=value), self.assertRaises(OSError):
                    resolve()
            self.assertEqual(config_io.embedding_section(), {})


class RefusedStorageTests(unittest.TestCase):
    """Each refusal has its own word: the status of the operations repeats it."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.base = self.repo / ".claude/.local/plugins/skill-router"
        self._git("init", "-q", "--template=")

    def _git(self, *args: str) -> None:
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
        env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        subprocess.run(["git", *args], cwd=self.repo, check=True, env=env)

    def _refused(self, base: Path) -> str:
        with self.assertRaises(config_io.StorageRefused) as caught:
            config_io.require_private_storage(base)
        return caught.exception.reason

    def test_untracked_storage_is_accepted(self) -> None:
        self.base.mkdir(parents=True)
        config_io.require_private_storage(self.base)
        config_io.require_private_storage(self.root / "outside")

    def test_repository_root_and_tracked_storage(self) -> None:
        self.assertEqual(self._refused(self.repo), "REPOSITORY_ROOT")
        self.base.mkdir(parents=True)
        (self.base / "index.json").write_text("{}", encoding="utf-8")
        self._git("add", "-f", "--", ".claude")
        self.assertEqual(self._refused(self.base), "TRACKED")

    def test_redirected_storage(self) -> None:
        outside = self.root / "outside"
        outside.mkdir()
        (self.repo / ".claude").mkdir()
        link = self.repo / ".claude/.local"
        if os.name == "nt":
            import _winapi

            _winapi.CreateJunction(str(outside), str(link))
            self.assertFalse(link.is_symlink())
        else:
            os.symlink(outside, link, target_is_directory=True)
        self.assertEqual(self._refused(self.base), "LINK")

    def test_incomplete_list_is_not_an_answer(self) -> None:
        """Git が誤りを書いたまま 0 で終わった一覧を、「追跡済みは無い」とみなさないこと。"""
        self.base.mkdir(parents=True)
        for text in (b"error: invalid object 040000 0597 for '.claude'\n", b"warning: x\nfatal: bad tree\n"):
            done = subprocess.CompletedProcess([], 0, b"", text)
            with self.subTest(text=text), mock.patch.object(config_io.subprocess, "run", return_value=done):
                self.assertEqual(self._refused(self.base), "GIT_UNAVAILABLE")
                self.assertEqual(config_io.storage_ignored(self.base), (None, None))

    def test_git_cannot_be_started(self) -> None:
        """Git を起こせないときは、使わない理由になり、除外の状態は「分からない」になること。"""
        self.base.mkdir(parents=True)
        for error in (FileNotFoundError("git"), subprocess.TimeoutExpired("git", 3)):
            with self.subTest(error=type(error).__name__), \
                    mock.patch.object(config_io.subprocess, "run", side_effect=error):
                self.assertEqual(self._refused(self.base), "GIT_UNAVAILABLE")
                self.assertEqual(config_io.storage_ignored(self.base), (None, None))


class OpenAppendTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name) / "base"
        self.base.mkdir()
        self.outside = Path(self._tmp.name) / "outside.txt"
        self.outside.write_text("keep me", encoding="utf-8")

    def test_appends_and_creates(self) -> None:
        target = self.base / "error.log"
        with config_io.open_append(target) as fh:
            fh.write("one\n")
        with config_io.open_append(target) as fh:
            fh.write("two\n")
        self.assertEqual(target.read_text(encoding="utf-8"), "one\ntwo\n")

    def test_does_not_follow_a_symlink(self) -> None:
        target = self.base / "error.log"
        try:
            os.symlink(self.outside, target)
        except (OSError, NotImplementedError):
            self.skipTest("symlink creation not permitted")
        with config_io.open_append(target) as fh:
            fh.write("mine\n")
        self.assertEqual(self.outside.read_text(encoding="utf-8"), "keep me")
        self.assertFalse(target.is_symlink())
        self.assertEqual(target.read_text(encoding="utf-8"), "mine\n")

    @unittest.skipIf(os.name == "nt", "POSIX permission bits only")
    def test_new_file_is_owner_only(self) -> None:
        """作成時にモードを与える（chmod 後追いだと umask の窓が開く）。"""
        old = os.umask(0o022)
        self.addCleanup(os.umask, old)
        target = self.base / "prompts.jsonl"
        with config_io.open_append(target) as fh:
            fh.write("x\n")
        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)


class IsReparsePointTests(unittest.TestCase):
    """リンク／ジャンクションの検出。誤検知も見逃しも書き込みを壊す。

    `resolve() != absolute()` で比較すると、8.3 短縮名（`SOMEUSR~1` のような
    形式）を含むパス配下が全て「リダイレクトされている」と判定され、履歴も
    キャッシュも**無音で書かれなくなる**。両辺を `resolve()` に通す形で固定する。
    """

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def test_plain_directory_is_not_a_reparse_point(self) -> None:
        target = self.root / "sessions"
        target.mkdir()
        self.assertFalse(config_io.is_reparse_point(target))

    def test_short_name_path_is_not_a_false_positive(self) -> None:
        """短縮名を含む一時ディレクトリを誤検知しないこと。

        Windows の `%TEMP%` は 8.3 短縮名を含むため、`absolute()` と
        `resolve()` は同じ場所を指しながら文字列が異なる。ここを誤検知すると
        セッション履歴と埋め込みキャッシュが無音で書かれなくなる。
        """
        deep = self.root / "a" / "b" / "embeddings_cache"
        deep.mkdir(parents=True)
        self.assertFalse(config_io.is_reparse_point(deep))

    def test_missing_path_is_not_a_reparse_point(self) -> None:
        self.assertFalse(config_io.is_reparse_point(self.root / "nope"))

    def test_symlinked_directory_is_detected(self) -> None:
        outside = self.root / "outside"
        outside.mkdir()
        link = self.root / "linked"
        try:
            os.symlink(outside, link, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlink creation not permitted")
        self.assertTrue(config_io.is_reparse_point(link))

    def test_symlinked_file_is_detected(self) -> None:
        victim = self.root / "victim.txt"
        victim.write_text("x", encoding="utf-8")
        link = self.root / "leaf"
        try:
            os.symlink(victim, link)
        except (OSError, NotImplementedError):
            self.skipTest("symlink creation not permitted")
        self.assertTrue(config_io.is_reparse_point(link))


class OpenWriteTests(unittest.TestCase):
    """`open_write` は `open_append` と対の防御。同じ水準で固定する。

    切り詰めを伴うぶん追記より破壊的で、リンクを辿れば任意ファイルを空に
    できる。防御コードは削除しても既存テストが緑のままなら意味を失うため、
    リンク非追従・truncate・作成時 0600 をそれぞれ直接検証する。
    """

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name) / "base"
        self.base.mkdir()
        self.outside = Path(self._tmp.name) / "outside.txt"
        self.outside.write_text("keep me", encoding="utf-8")

    def test_hardlinks_are_rejected_before_any_write(self) -> None:
        target = self.base / "linked"
        os.link(self.outside, target)
        for writer in (config_io.open_write, config_io.open_append):
            with self.assertRaises(OSError):
                with writer(target) as fh:
                    fh.write("changed")
            self.assertEqual(self.outside.read_text(encoding="utf-8"), "keep me")

    def test_index_refuses_tracked_storage_and_accepts_unignored_storage(self) -> None:
        import build_index

        env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
        env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        def git(*args):
            subprocess.run(["git", *args], cwd=self.base, check=True, env=env)

        git("init", "-q", "--template=")
        data = self.base / ".claude/.local/plugins/skill-router"
        data.mkdir(parents=True)
        legacy = data / "index.pkl"
        index = data / "index.json"
        for f in (legacy, index):
            f.write_text("original", encoding="utf-8")
        # Not ignored yet: used as it is, and reported with the line to add.
        fresh = self.base / ".claude/.local/fresh"
        fresh.mkdir()
        self.assertEqual(config_io.storage_ignored(fresh), (False, "/.claude/.local/"))
        build_index._write_outputs(fresh, {"count": 2}, {})
        self.assertEqual(build_index.index_store.load_index(fresh)["count"], 2)
        (self.base / ".gitignore").write_text("/.claude/.local/\n", encoding="utf-8")
        self.assertEqual(config_io.storage_ignored(fresh), (True, "/.claude/.local/"))
        git("add", "-f", "--", ".claude/.local/plugins")
        with self.assertRaises(OSError):
            build_index._write_outputs(data, {}, {})
        for f in (legacy, index):
            self.assertEqual(f.read_text(encoding="utf-8"), "original")
        self.assertFalse((data / "inverted_index.json").exists())
        safe = self.base / ".claude/.local/other"
        safe.mkdir()
        build_index._write_outputs(safe, {"count": 1}, {})
        snapshot = build_index.index_store.load_index(safe)
        self.assertEqual(snapshot["count"], 1)
        self.assertEqual(snapshot["inverted"], {})

    def test_ignored_state_follows_our_own_marker_and_is_unknown_outside_git(self) -> None:
        self.assertEqual(config_io.storage_ignored(self.base), (None, None))
        subprocess.run(["git", "init", "-q", "--template="], cwd=self.base, check=True)
        data = self.base / "data/router"
        data.mkdir(parents=True)
        self.assertEqual(config_io.storage_ignored(data), (False, "/data/router/"))
        (data / ".gitignore").write_text("*\n", encoding="utf-8")
        self.assertEqual(config_io.storage_ignored(data), (True, "/data/router/"))

    def test_truncates_on_reopen(self) -> None:
        target = self.base / "vectors.tmp"
        with config_io.open_write(target) as fh:
            fh.write("first-and-longer")
        with config_io.open_write(target) as fh:
            fh.write("second")
        self.assertEqual(target.read_text(encoding="utf-8"), "second")

    def test_binary_mode_writes_bytes(self) -> None:
        target = self.base / "vectors.npz.tmp"
        with config_io.open_write(target, binary=True) as fh:
            fh.write(b"\x00\x01\x02")
        self.assertEqual(target.read_bytes(), b"\x00\x01\x02")

    def test_does_not_follow_a_symlink(self) -> None:
        target = self.base / "manifest.json.tmp"
        try:
            os.symlink(self.outside, target)
        except (OSError, NotImplementedError):
            self.skipTest("symlink creation not permitted")
        with config_io.open_write(target) as fh:
            fh.write("mine")
        self.assertEqual(self.outside.read_text(encoding="utf-8"), "keep me")
        self.assertFalse(target.is_symlink())
        self.assertEqual(target.read_text(encoding="utf-8"), "mine")

    @unittest.skipIf(os.name == "nt", "POSIX permission bits only")
    def test_new_file_is_owner_only(self) -> None:
        old = os.umask(0o022)
        self.addCleanup(os.umask, old)
        target = self.base / "fresh.json"
        with config_io.open_write(target) as fh:
            fh.write("x")
        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)


class LoadRawConfigTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)

    def test_missing_returns_empty(self) -> None:
        self.assertEqual(config_io.load_raw_config(self.base), {})

    def test_malformed_returns_empty(self) -> None:
        (self.base / "config.json").write_text("{[", encoding="utf-8")
        self.assertEqual(config_io.load_raw_config(self.base), {})

    def test_non_dict_returns_empty(self) -> None:
        (self.base / "config.json").write_text("[1,2]", encoding="utf-8")
        self.assertEqual(config_io.load_raw_config(self.base), {})

    def test_embedding_section_reads_the_venv_base(self) -> None:
        (self.base / "config.json").write_text(
            json.dumps({"embedding": {"enabled": True, "weight": 2.0}}),
            encoding="utf-8")
        self.assertTrue(config_io.embedding_enabled(self.base))
        self.assertEqual(config_io.embedding_section(self.base)["weight"], 2.0)

    def test_embedding_requires_explicit_boolean(self) -> None:
        for value in (False, "false", "true", 0, 1, None, ["yes"], {"v": True}):
            (self.base / "config.json").write_text(
                json.dumps({"embedding": {"enabled": value}}), encoding="utf-8")
            self.assertFalse(config_io.embedding_enabled(self.base))

    def test_oversized_config_is_ignored(self) -> None:
        """巨大な config.json を毎プロンプト読み込まないこと。

        `<base>` はリポジトリ供給されうる。index 側の 4 MiB 上限と同種の
        ガードで、上限を超えたら内容を見ずに既定へ倒す。
        """
        path = self.base / "config.json"
        padding = "x" * (config_io._MAX_CONFIG_BYTES + 1)
        path.write_text(json.dumps({"pad": padding, "weights": {"a": 1}}),
                        encoding="utf-8")
        self.assertGreater(path.stat().st_size, config_io._MAX_CONFIG_BYTES)
        self.assertEqual(config_io.load_raw_config(self.base), {})

    def test_config_at_the_limit_is_read(self) -> None:
        path = self.base / "config.json"
        payload = {"weights": {"keyword_overlap": 2.0}}
        path.write_text(json.dumps(payload), encoding="utf-8")
        self.assertLessEqual(path.stat().st_size, config_io._MAX_CONFIG_BYTES)
        self.assertEqual(config_io.load_raw_config(self.base), payload)

    def test_merge_is_recursive_and_non_mutating(self) -> None:
        default = {"a": {"x": 1, "y": 2}, "b": 3}
        override = {"a": {"y": 9}}
        merged = config_io.merge(default, override)
        self.assertEqual(merged, {"a": {"x": 1, "y": 9}, "b": 3})
        self.assertEqual(default["a"]["y"], 2)


if __name__ == "__main__":
    unittest.main()
