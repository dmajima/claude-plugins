"""Unit tests for ``build_index`` helpers.

Run from the repository root with the standard library only::

    # PY is the absolute path to the Python executable in workspace/.venv.
    "$PY" -I -B -X utf8 sources/skill-router/core/scripts/tests/test_build_index.py
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

_LIB = Path(__file__).resolve().parent.parent / "routing"
sys.path.insert(0, str(_LIB))

import build_index  # noqa: E402  (path adjusted above)
import route  # noqa: E402


class DescriptionTests(unittest.TestCase):
    def test_skip_and_trigger_are_separate(self) -> None:
        for marker, negative, prompt in (
            ("SKIP if", 'converting 「secret.html」', "HTML に変換"),
            ("SKIP when", "「secret.md」の文書生成。", "generate documents"),
            ("SKIP for", "plugin updates (「secret」)", "プラグイン更新"),
        ):
            with self.subTest(marker=marker), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "SKILL.md"
                path.write_text(
                    f"---\nname: sample\ndescription: 'Use when 「まとめる」. {marker} {negative}'\n"
                    "trigger:\n  - 'invoice #channel'\n  - 記録を残す # comment\n---\n", encoding="utf-8")
                record = build_index._extract_skill_record(path, path.parent, "p:sample", "p", "m", "user")
                self.assertEqual(record["trigger_phrases"], ["まとめる", "invoice #channel", "記録を残す"])
                self.assertIn("invoice", record["keywords"])
                self.assertNotIn("secret", record["keywords"])
                self.assertNotIn("secret", record["use_when"])
                self.assertEqual(route._skip_phrase_signals([], record, prompt), (1, 0))
                self.assertEqual(route._skip_phrase_signals([], record, "まとめる"), (0, 0))

    def test_inline_triggers(self) -> None:
        data = """---\ntrigger: ["alpha, beta", 'gamma''s', simple]\n---\n"""
        self.assertEqual(build_index._parse_frontmatter(data)["trigger"], ["alpha, beta", "gamma's", "simple"])

    def test_description_match_reaches_mid_even_without_tokens(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "SKILL.md"
            path.write_text(
                "---\nname: sample\ndescription: 「この C# を直して」「この C# を直して」"
                "「同じタスクを再開」「再テスト候補を提示」。 SKIP if only reviewing.\n"
                "trigger: [バグを直して]\n---\n", encoding="utf-8")
            skill = build_index._extract_skill_record(path, path.parent, "p:sample", "p", "m", "user")
        defaults = route.DEFAULT_CONFIG
        for prompt in ("この C# を直して", "同じタスクを再開", "再テスト候補を提示"):
            with self.subTest(prompt=prompt):
                five = route.extract_5w1h(prompt)
                candidates = route.select_candidates(five, {}, {"p:sample": skill}, 1)
                self.assertEqual(candidates, [skill])
                score, reasons = route.score_skill(five, skill, [], defaults["weights"])
                self.assertEqual(route.determine_tier(score, 0, defaults["thresholds"]), "mid")
                self.assertEqual(reasons.count("exact_example=+2.00"), 1)
                weights = {**defaults["weights"], "trigger_phrase": 0.0}
                self.assertLess(route.score_skill(five, skill, [], weights)[0], 4)
        for text in ("バグを直して", "この C# を直してほしくない"):
            self.assertEqual(route.select_candidates(route.extract_5w1h(text), {},
                                                     {"p:sample": skill}, 1), [])

    def test_duplicate_or_excluded_examples_keep_normal_scoring(self) -> None:
        phrase = "HTML に変換"
        skill = {"qualified_name": "p:a", "trigger_phrases": [phrase],
                 "description": f"「{phrase}」", "keywords": ["HTML"]}
        for records in (
            {"p:a": skill, "p:b": {**skill, "qualified_name": "p:b"}},
            {"p:a": {**skill, "description": f"「{phrase}」 SKIP when 「{phrase}」"}},
            {"p:a": {**skill, "skip_keywords_verb": ["変換"], "skip_keywords_noun": ["HTML"]}},
        ):
            with self.subTest(records=records):
                five = route.extract_5w1h(phrase)
                candidates = route.select_candidates(five, {"index": {"html": list(records)}}, records, 50)
                self.assertEqual(candidates, list(records.values()))
                for candidate in candidates:
                    score, reasons = route.score_skill(five, candidate, [], route.DEFAULT_CONFIG["weights"])
                    self.assertLess(score, 4)
                    self.assertFalse(any(r.startswith("exact_example=") for r in reasons))

    def test_folded_description(self) -> None:
        data = "---\nname: summary\ndescription: >-\n  日本語\n  export: weekly\n---\n"
        self.assertEqual(build_index._parse_frontmatter(data)["description"], "日本語 export: weekly")

    def test_exact_examples_distinguish_test_kinds_and_alternative_clauses(self) -> None:
        for prompt, exclusion, allow in (
            ("画面機能テストを実行", "running unit tests", True),
            ("単体テストを実行", "running unit tests", False),
            ("結合テストを実行", "running tests", False),
            ("設計とモックの状態を確認", "publishing a design or creating a mock", True),
            ("モックを作成", "publishing a design or creating a mock", False),
        ):
            with self.subTest(prompt=prompt):
                verbs, nouns = build_index._split_skip_phrases(exclusion)
                skill = {
                    "qualified_name": "p:a", "trigger_phrases": [prompt],
                    "description": f"「{prompt}」 SKIP when {exclusion}",
                    "skip_when": exclusion, "keywords": build_index.extract_keywords(prompt),
                    "skip_keywords_verb": verbs, "skip_keywords_noun": nouns,
                }
                five = route.extract_5w1h(prompt)
                candidates = route.select_candidates(five, {}, {"p:a": skill}, 1)
                self.assertEqual(bool(candidates), allow)
                self.assertEqual(route._skip_phrase_signals([], skill, prompt), (1, 0))
                if allow:
                    score, reasons = route.score_skill(five, skill, [], route.DEFAULT_CONFIG["weights"])
                    self.assertGreaterEqual(score, 4)
                    self.assertIn("skip_phrase_single=-1.00", reasons)


class IsoToEpochTests(unittest.TestCase):
    def test_z_and_offset_yield_same_instant(self) -> None:
        z = build_index._iso8601_to_epoch("2026-05-02T14:58:50Z")
        offset = build_index._iso8601_to_epoch("2026-05-02T23:58:50+09:00")
        self.assertEqual(z, offset)
        self.assertGreater(z, 0)

    def test_milliseconds_accepted(self) -> None:
        self.assertGreater(
            build_index._iso8601_to_epoch("2026-05-02T14:58:50.043Z"),
            0,
        )

    def test_empty_returns_zero(self) -> None:
        self.assertEqual(build_index._iso8601_to_epoch(""), 0)

    def test_none_returns_zero(self) -> None:
        self.assertEqual(build_index._iso8601_to_epoch(None), 0)

    def test_garbage_returns_zero(self) -> None:
        self.assertEqual(build_index._iso8601_to_epoch("not-a-timestamp"), 0)


class EntryScoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.real_dir = self._tmp.name

    def test_scope_match_outranks_recency(self) -> None:
        old_match = {
            "scope": "user",
            "installPath": self.real_dir,
            "lastUpdated": "2020-01-01T00:00:00Z",
        }
        new_mismatch = {
            "scope": "project",
            "installPath": self.real_dir,
            "lastUpdated": "2030-01-01T00:00:00Z",
        }
        self.assertGreater(
            build_index._entry_score(old_match, "user"),
            build_index._entry_score(new_mismatch, "user"),
        )

    def test_path_existence_outranks_recency(self) -> None:
        new_missing = {
            "installPath": "/definitely/does/not/exist",
            "lastUpdated": "2030-01-01T00:00:00Z",
        }
        old_existing = {
            "installPath": self.real_dir,
            "lastUpdated": "2020-01-01T00:00:00Z",
        }
        self.assertGreater(
            build_index._entry_score(old_existing, None),
            build_index._entry_score(new_missing, None),
        )

    def test_recency_picks_latest_when_other_factors_tie(self) -> None:
        older = {"installPath": self.real_dir, "lastUpdated": "2020-01-01T00:00:00Z"}
        newer = {"installPath": self.real_dir, "lastUpdated": "2030-01-01T00:00:00Z"}
        self.assertGreater(
            build_index._entry_score(newer, None),
            build_index._entry_score(older, None),
        )

    def test_installed_at_used_when_last_updated_missing(self) -> None:
        with_installed = {"installPath": self.real_dir, "installedAt": "2030-01-01T00:00:00Z"}
        without_anything = {"installPath": self.real_dir}
        self.assertGreater(
            build_index._entry_score(with_installed, None),
            build_index._entry_score(without_anything, None),
        )

    def test_install_path_breaks_ties_deterministically(self) -> None:
        a = {"installPath": "/path/a"}
        b = {"installPath": "/path/b"}
        self.assertGreater(
            build_index._entry_score(b, None),
            build_index._entry_score(a, None),
        )


class ResolveInstallPathTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        # ``_resolve_install_path`` calls ``Path.resolve(strict=True)`` which
        # canonicalises Windows 8.3 short paths (e.g. ``SOMEUSR~1``) into their
        # long-name form.  Mirror that here so equality assertions hold on
        # any Windows runner regardless of the user profile name length.
        self.real_dir = Path(self._tmp.name).resolve()

    def _v2(self, entries):
        return {"version": 2, "plugins": {"foo@bar": entries}}

    def test_list_picks_highest_score(self) -> None:
        old = {
            "scope": "user",
            "installPath": str(self.real_dir),
            "lastUpdated": "2020-01-01T00:00:00Z",
        }
        new = {
            "scope": "user",
            "installPath": str(self.real_dir),
            "lastUpdated": "2030-01-01T00:00:00Z",
        }
        self.assertEqual(
            build_index._resolve_install_path(
                self._v2([old, new]), "foo@bar", expected_scope="user"
            ),
            self.real_dir,
        )

    def test_list_prefers_scope_match_over_recency(self) -> None:
        good = self.real_dir / "right"
        good.mkdir()
        bogus = self.real_dir / "wrong"
        bogus.mkdir()
        new_mismatch = {
            "scope": "project",
            "installPath": str(bogus),
            "lastUpdated": "2030-01-01T00:00:00Z",
        }
        old_match = {
            "scope": "user",
            "installPath": str(good),
            "lastUpdated": "2020-01-01T00:00:00Z",
        }
        self.assertEqual(
            build_index._resolve_install_path(
                self._v2([new_mismatch, old_match]), "foo@bar", expected_scope="user"
            ),
            good,
        )

    def test_empty_list_returns_none(self) -> None:
        self.assertIsNone(
            build_index._resolve_install_path(self._v2([]), "foo@bar")
        )

    def test_list_with_only_non_dicts_returns_none(self) -> None:
        self.assertIsNone(
            build_index._resolve_install_path(
                self._v2(["garbage", 42, None]), "foo@bar"
            )
        )

    def test_list_with_mixed_types_picks_dict(self) -> None:
        valid = {"installPath": str(self.real_dir), "lastUpdated": "2026-01-01T00:00:00Z"}
        self.assertEqual(
            build_index._resolve_install_path(
                self._v2([valid, "garbage", None]), "foo@bar"
            ),
            self.real_dir,
        )

    def test_dict_form_backward_compat(self) -> None:
        installed = {
            "version": 1,
            "plugins": {"foo@bar": {"installPath": str(self.real_dir)}},
        }
        self.assertEqual(
            build_index._resolve_install_path(installed, "foo@bar"),
            self.real_dir,
        )

    def test_install_path_not_directory_returns_none(self) -> None:
        self.assertIsNone(
            build_index._resolve_install_path(
                self._v2(
                    [{"installPath": "/no/such/path", "lastUpdated": "2026-01-01T00:00:00Z"}]
                ),
                "foo@bar",
            )
        )

    def test_install_path_field_missing_returns_none(self) -> None:
        self.assertIsNone(
            build_index._resolve_install_path(
                self._v2([{"lastUpdated": "2026-01-01T00:00:00Z"}]), "foo@bar"
            )
        )

    def test_no_timestamps_does_not_crash(self) -> None:
        # Both entries lack timestamps; recency degenerates to 0 and the
        # installPath tiebreaker decides.  We just assert it returns a
        # valid Path without raising.
        a = self.real_dir / "a"
        a.mkdir()
        b = self.real_dir / "b"
        b.mkdir()
        result = build_index._resolve_install_path(
            self._v2([{"installPath": str(a)}, {"installPath": str(b)}]),
            "foo@bar",
        )
        self.assertIn(result, {a, b})


class BuildEntryPointSmokeTests(unittest.TestCase):
    """End-to-end coverage for the v0.4 build() with embedding disabled.

    ``embedding.enabled = false`` (the default) is the existing-user
    code path; if it ever started touching the LLM/embedding stack the
    on-disk index would gain unintended fields.  This test pins the
    output schema (SCHEMA_VERSION = 3, ``stats.embedding`` present).
    """

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.addCleanup(self._close_log_handlers)
        self.base = Path(self._tmp.name)
        self._patch_base = mock.patch.object(
            build_index, "resolve_base_dir", return_value=self.base
        )
        self._patch_base.start()
        self.addCleanup(self._patch_base.stop)
        self._patch_read = mock.patch.object(
            build_index, "_read_json", return_value=None
        )
        self._patch_read.start()
        self.addCleanup(self._patch_read.stop)

    @staticmethod
    def _close_log_handlers() -> None:
        import logging as _logging

        for name in ("skill_router.build_index", "skill_router.embedding"):
            lg = _logging.getLogger(name)
            for handler in list(lg.handlers):
                try:
                    handler.close()
                except Exception:
                    pass
                lg.removeHandler(handler)

    def test_build_emits_schema_v3_and_stats_embedding_disabled(self) -> None:
        index = build_index.build()
        self.assertEqual(index["schema_version"], 3)
        self.assertIn("embedding", index["stats"])
        self.assertFalse(index["stats"]["embedding"]["enabled"])
        self.assertEqual(index["stats"]["embedding"]["skills_vectorised"], 0)
        self.assertEqual(index["skills"], [])
        path = build_index.index_store.snapshot_path(self.base)
        self.assertTrue(path.is_file())
        on_disk = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(on_disk["schema_version"], 3)
        self.assertFalse(on_disk["stats"]["embedding"]["enabled"])

    def test_error_log_does_not_follow_a_symlink(self) -> None:
        """例外経路の error.log がリンクを追従しないこと。

        index.json の書き込み失敗は build() 内で処理されるので、
        外側の例外経路を直接発生させる。
        追記先をリンクで奪われると traceback を任意ファイルへ書き込まれる。
        """
        outside = Path(self._tmp.name) / "outside.txt"
        outside.write_text("keep me", encoding="utf-8")
        try:
            os.symlink(outside, self.base / "error.log")
        except (OSError, NotImplementedError, AttributeError):
            self.skipTest("symlink creation not permitted")
        with mock.patch.object(build_index, "build", side_effect=OSError("sample build exception")):
            self.assertEqual(build_index.main(), 1)
        self.assertEqual(outside.read_text(encoding="utf-8"), "keep me")
        self.assertFalse((self.base / "error.log").is_symlink())
        self.assertIn("sample build exception", (self.base / "error.log").read_text(encoding="utf-8"))

    def test_failure_is_told_by_the_exit_code(self) -> None:
        """失敗を 0 で終えないこと。0 では、勧めるスキルが無いことと見分けられない。"""
        with mock.patch.object(build_index, "build", side_effect=ValueError("sample build exception")):
            self.assertEqual(build_index.main(), 1)
        self.assertIn("ValueError", (self.base / "error.log").read_text(encoding="utf-8"))

    def test_refused_storage_has_its_own_code_and_writes_nothing(self) -> None:
        """使わないと決めた置き場では、記録も残さず、失敗とは別の終了コードを返すこと。"""
        refused = build_index.config_io.StorageRefused("TRACKED")
        with mock.patch.object(build_index.config_io, "require_private_storage", side_effect=refused):
            self.assertEqual(build_index.main(), build_index.config_io.EXIT_STORAGE_REFUSED)
        self.assertEqual(list(self.base.iterdir()), [])

    def test_operation_below_the_project_uses_the_project_above(self) -> None:
        """下のフォルダからの操作は、索引のある、いちばん近い上のフォルダをプロジェクトとみなすこと。"""
        project, below = self.base / "project", self.base / "project/src/app"
        below.mkdir(parents=True)
        store = build_index.index_store
        with mock.patch.dict(os.environ, SKILL_ROUTER_HOST="claude", CLAUDE_PROJECT_DIR=str(project)):
            store.snapshot_path(self.base).write_text("{}", encoding="utf-8")
        for start, expected in ((below, project), (project, project), (self.base, self.base)):
            with self.subTest(start=start.name), mock.patch.dict(
                    os.environ, SKILL_ROUTER_HOST="claude", CLAUDE_PROJECT_DIR=str(start)):
                store.find_project(self.base)
                self.assertEqual(Path(os.environ["CLAUDE_PROJECT_DIR"]), expected)

    def test_rebuild_covers_every_folder_that_may_be_the_opened_one(self) -> None:
        """索引のある上のフォルダの全部と、Git のルート（外なら、いるフォルダ）を、近いものを最後にして作ること。"""
        store = build_index.index_store
        top = Path(self._tmp.name).resolve() / "work"
        repo, below, plain = top / "repo", top / "repo/src/app", top / "plain"
        for folder in (repo / ".git", below, plain):
            folder.mkdir(parents=True)

        def covered(folder: Path) -> list[Path]:
            with mock.patch.dict(os.environ, SKILL_ROUTER_HOST="claude", CLAUDE_PROJECT_DIR=str(folder)):
                return store.projects_to_build(self.base)

        def index(folder: Path) -> None:
            with mock.patch.dict(os.environ, SKILL_ROUTER_HOST="claude"):
                store.snapshot_path(self.base, folder).write_text("{}", encoding="utf-8")

        self.assertEqual((covered(below), covered(plain)), ([repo], [plain]))
        index(top)
        self.assertEqual((covered(below), covered(plain)), ([top, repo], [top, plain]))
        index(below)
        self.assertEqual((covered(below), covered(repo)), ([top, repo, below], [top, repo]))

    def test_rebuild_of_an_operation_builds_each_of_them(self) -> None:
        """操作のときだけ、範囲の全部を順に作ること。フックと Codex は、渡された 1 つだけ。"""
        folders = [self.base / "one", self.base / "two"]
        for host, argv, expected in (("claude", ["--find-project"], folders), ("claude", [], [self.base]), ("codex", ["--find-project"], [self.base])):
            built: list[Path] = []
            with self.subTest(host=host, argv=argv), \
                    mock.patch.dict(os.environ, SKILL_ROUTER_HOST=host, CODEX_HOME=str(self.base), CLAUDE_PROJECT_DIR=str(self.base)), \
                    mock.patch.object(build_index.index_store, "projects_to_build", return_value=folders), \
                    mock.patch.object(build_index, "build", side_effect=lambda: built.append(build_index.index_store.project())):
                self.assertEqual(build_index.main(argv), 0)
                self.assertEqual(built, expected)

    def test_rebuild_goes_on_after_a_failure_and_tells_it(self) -> None:
        """1 つの失敗で残りをやめず、終わってから 1 で知らせること。使わない置き場では、すぐに止めること。"""
        folders = [self.base / "one", self.base / "two"]
        refused = build_index.config_io.StorageRefused("TRACKED")
        for error, code, expected in ((ValueError("sample"), 1, folders), (refused, build_index.config_io.EXIT_STORAGE_REFUSED, folders[:1])):
            tried: list[Path] = []

            def fail_first() -> None:
                tried.append(build_index.index_store.project())
                if len(tried) == 1:
                    raise error

            with self.subTest(code=code), \
                    mock.patch.dict(os.environ, SKILL_ROUTER_HOST="claude", CLAUDE_PROJECT_DIR=str(self.base)), \
                    mock.patch.object(build_index.index_store, "projects_to_build", return_value=folders), \
                    mock.patch.object(build_index, "build", side_effect=fail_first):
                self.assertEqual(build_index.main(["--find-project"]), code)
                self.assertEqual(tried, expected)

    def test_unwritable_index_keeps_the_previous_one(self) -> None:
        """`index.json` をディレクトリとして同梱されても例外を外へ出さない。

        `_atomic_write` の OSError が `build()` の外へ抜けると、索引が更新
        されないだけのはずが例外経路に落ちる。前回の索引を据え置いて
        フェイルオープンする。
        """
        build_index.index_store.snapshot_path(self.base).mkdir(parents=True, exist_ok=True)
        index = build_index.build()  # 例外を送出しないこと
        self.assertEqual(index["schema_version"], 3)
        self.assertEqual(build_index.main(), 0)

    def test_concurrent_publications_keep_skills_and_postings_together(self) -> None:
        def publish(number: int) -> None:
            name = f"p:skill{number}"
            skills = [{"qualified_name": name, "keywords": ["test"]}]
            build_index._write_outputs(self.base, {"skills": skills},
                                       build_index.build_inverted_index(skills))
            index = route.load_index(self.base)
            self.assertEqual(index["inverted"]["index"]["test"],
                             [index["skills"][0]["qualified_name"]])

        publish(0)
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(publish, range(1, 25)))
        self.assertEqual(list(self.base.glob(".router-*.tmp")), [])
        before = route.load_index(self.base)
        with mock.patch.object(os, "replace", side_effect=OSError("interrupted")):
            publish(25)
        self.assertEqual(route.load_index(self.base), before)
        self.assertEqual(list(self.base.glob(".router-*.tmp")), [])

    @unittest.skipUnless(os.name == "nt", "only Windows refuses to open a file being replaced")
    def test_reader_waits_for_a_snapshot_being_replaced(self) -> None:
        """置き換えの最中で開けないときは、少し待って読み直し、いつまでも待たないこと。"""
        name = "p:skill"
        build_index._write_outputs(self.base, {"skills": [{"qualified_name": name}]}, {})
        real, failures = Path.open, []

        def refuse(path, *args, **kwargs):
            if path.name.startswith("index-") and len(failures) < limit:
                failures.append(path)
                raise PermissionError(13, "being replaced")
            return real(path, *args, **kwargs)

        for limit, found in ((9, True), (100, False)):
            failures.clear()
            with self.subTest(limit=limit), mock.patch.object(Path, "open", refuse), \
                    mock.patch.object(build_index.index_store.time, "sleep"):
                index = route.load_index(self.base)
                self.assertEqual(bool(index), found)
                self.assertEqual(len(failures), 9 if found else 10)

    def test_shared_plugin_data_separates_claude_projects(self) -> None:
        projects = ["first", "second"]
        for action in ("write", "read"):
            for project in projects:
                path = self.base / project
                with mock.patch.dict(os.environ, SKILL_ROUTER_HOST="claude",
                                     CLAUDE_PROJECT_DIR=str(path)):
                    if action == "write":
                        build_index._write_outputs(self.base, {"project": project}, {})
                    index = route.load_index(self.base)
                    self.assertEqual(index["project"], project)
                    self.assertNotIn(str(path), json.dumps(index))

    def test_legacy_reverse_lookup_is_recomputed_not_mixed(self) -> None:
        legacy = {"skills": [{"qualified_name": "p:one", "keywords": ["word"]}]}
        (self.base / "index.json").write_text(json.dumps(legacy), encoding="utf-8")
        stale = '{"index":{"word":["p:other"]}}'
        other = self.base / "inverted_index.json"
        other.write_text(stale, encoding="utf-8")
        index = route.load_index(self.base)
        inverted = build_index.index_store.inverted_for(index, 50)
        self.assertEqual(inverted["index"]["word"], ["p:one"])
        self.assertEqual(other.read_text(encoding="utf-8"), stale)

    def test_installed_plugins_accepts_the_path_key(self) -> None:
        """`installPath` ではなく `path` を持つスキーマも受けること。"""
        import installed
        (self.base / "installed_plugins.json").write_text(
            json.dumps({"version": 2, "plugins": {
                "p@mkt": [{"path": str(self.base)}]}}), encoding="utf-8")
        catalogue = installed.installed_plugins(self.base)
        self.assertIn("p", catalogue)
        self.assertTrue(catalogue["p"])

    def test_max_postings_per_keyword_is_honoured(self) -> None:
        """テンプレートが配るキーが実際に索引構築へ効くこと。

        以前は `MAX_POSTINGS_PER_KEYWORD` 定数だけが使われており、利用者が
        config.json を編集しても何も起きなかった（診断ケースはこのキーの
        調整を対処方針として提示している）。
        """
        skills = [{"qualified_name": f"p:s{i}", "keywords": ["shared"],
                   "trigger_phrases": []} for i in range(4)]
        wide = build_index.build_inverted_index(skills, max_postings=10)
        self.assertIn("shared", wide["index"])
        narrow = build_index.build_inverted_index(skills, max_postings=3)
        self.assertNotIn("shared", narrow["index"])
        self.assertIn("shared", narrow["overgeneric"])

    def test_max_postings_is_read_from_config_and_clamped(self) -> None:
        """リポジトリ供給の値でも壊れない範囲に収めること。"""
        cfg = self.base / "config.json"
        cfg.write_text(json.dumps(
            {"candidate_filter": {"max_postings_per_keyword": 7}}),
            encoding="utf-8")
        self.assertEqual(build_index.resolve_max_postings(self.base), 7)

        # `1e400` は JSON パースで float('inf') になり、int() が OverflowError を
        # 送出する。捕捉しないと当該リポジトリで索引構築が毎回失敗する。
        for bad, expected in ((0, 1), (-5, 1), (10 ** 9, 500), ("x", 50),
                              (float("inf"), 50), (float("nan"), 50)):
            cfg.write_text(json.dumps(
                {"candidate_filter": {"max_postings_per_keyword": bad}}),
                encoding="utf-8")
            with self.subTest(value=bad):
                self.assertEqual(
                    build_index.resolve_max_postings(self.base), expected)

    def test_embedding_stack_is_not_imported_when_disabled(self) -> None:
        """既定（opt-out）で numpy / fastembed を引き込まないこと。

        route.py が build_index を import するため、ここでモジュール先頭に
        置くとプロンプト経路にまで import 費用が乗る。無効時にモジュール
        グローバルが未束縛のままであることを不変条件として固定する。
        """
        build_index.embedding_client = None
        build_index.embedding_enrich = None
        build_index.build()
        self.assertIsNone(build_index.embedding_client)
        self.assertIsNone(build_index.embedding_enrich)

    def test_invalid_embedding_flag_skips_sdk_import(self) -> None:
        with mock.patch.object(build_index.config_io, "embedding_section",
                               return_value={"enabled": "false"}), mock.patch.object(
                build_index, "_load_embedding_stack", return_value=False) as load:
            build_index.build()
        load.assert_not_called()

    def test_build_passes_user_config_into_embedding_pipeline(self) -> None:
        # The embedding block is owned by <venv-base>, not <base>, so patch
        # that reader.  ensure_skill_vectors is patched to assert it was
        # called with enabled=True and the supplied model name.
        # 埋め込みモジュールは遅延ロードなので、patch する前に束縛しておく。
        self.assertTrue(build_index._load_embedding_stack())
        with mock.patch.object(
            build_index.config_io,
            "embedding_section",
            return_value={"enabled": True, "model": "BAAI/bge-small-en-v1.5"},
        ), mock.patch.object(
            build_index.embedding_enrich,
            "ensure_skill_vectors",
            return_value=({}, None),
        ) as ensure:
            build_index.build()
        self.assertEqual(ensure.call_count, 1)
        cfg = ensure.call_args[0][2]
        self.assertTrue(cfg.enabled)
        self.assertEqual(cfg.model, "BAAI/bge-small-en-v1.5")


if __name__ == "__main__":
    unittest.main()
