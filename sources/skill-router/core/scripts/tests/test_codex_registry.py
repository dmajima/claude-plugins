"""Unit tests for ``codex_registry`` - the two package layouts Codex installs.

A marketplace that moves from ``.codex-plugin/plugin.json`` to the standard
``plugin.json`` (Agent Plugins v1.0.0) leaves users with both kinds installed at
the same time.  A package whose layout is not recognised disappears from the
recommendations without an error, so each layout is pinned here.

Run from the repository root::

    # PY is the absolute path to the Python executable in workspace/.venv.
    "$PY" -I -B -X utf8 sources/skill-router/core/scripts/tests/test_codex_registry.py
"""
from __future__ import annotations

import json
import os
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

import codex_registry  # noqa: E402

_SCHEMA = "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
_STANDARD = {"$schema": _SCHEMA, "name": "demo", "version": "2.0.0"}
_EARLIER = {"name": "demo", "version": "1.0.0", "skills": "./skills/"}


class SelectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.count = 0

    def _select(self, standard=None, earlier=None):
        """Place the given manifests in a fresh package and ask for its skills."""
        self.count += 1
        install = self.root / str(self.count)
        for path, body in ((install / "plugin.json", standard),
                           (install / ".codex-plugin/plugin.json", earlier)):
            path.parent.mkdir(parents=True, exist_ok=True)
            if body is not None:
                path.write_text(body if isinstance(body, str) else json.dumps(body),
                                encoding="utf-8")
        return codex_registry.selection_for(install, "demo")

    def test_earlier_layout_selects_all_or_one(self) -> None:
        self.assertEqual(self._select(earlier=_EARLIER), "skills")
        self.assertEqual(self._select(earlier={"name": "demo"}), "skills")
        self.assertEqual(self._select(earlier={**_EARLIER, "skills": "./skills/one/"}), "skills/one")
        for other in ("./other/", "skills", "./skills/a/b", "../skills", 3, ["./skills/"]):
            with self.subTest(skills=other):
                self.assertIsNone(self._select(earlier={**_EARLIER, "skills": other}))

    def test_standard_layout_always_uses_the_fixed_directory(self) -> None:
        self.assertEqual(self._select(standard=_STANDARD), "skills")
        # Not a field of the standard: the host ignores it, and so do we.
        self.assertEqual(self._select(standard={**_STANDARD, "skills": "./skills/one/"}), "skills")
        self.assertEqual(self._select(
            standard={**_STANDARD, "extensions": {"com.openai": {"interface": {}}}}), "skills")

    def test_unsupported_or_mismatched_standard_manifest_is_rejected(self) -> None:
        for body in ({**_STANDARD, "$schema": _SCHEMA.replace("1.0.0", "1.1.0")},
                     {**_STANDARD, "name": "other"}, {"$schema": _SCHEMA}):
            with self.subTest(body=body):
                self.assertIsNone(self._select(standard=body))
                self.assertIsNone(self._select(standard=body, earlier=_EARLIER))

    def test_package_with_both_layouts_exposes_what_either_reading_exposes(self) -> None:
        self.assertEqual(self._select(standard=_STANDARD, earlier=_EARLIER), "skills")
        self.assertEqual(self._select(
            standard=_STANDARD, earlier={**_EARLIER, "skills": "./skills/one"}), "skills/one")
        self.assertIsNone(self._select(standard=_STANDARD, earlier={**_EARLIER, "name": "other"}))

    def test_unreadable_manifest_rejects_the_package(self) -> None:
        for broken in ("{", "", "[]", "\ufeff{}", "[" * 100_000):
            with self.subTest(broken=broken[:5]):
                self.assertIsNone(self._select(standard=broken))
                self.assertIsNone(self._select(earlier=broken))
                self.assertIsNone(self._select(standard=_STANDARD, earlier=broken))
                self.assertIsNone(self._select(standard=broken, earlier=_EARLIER))
        self.assertIsNone(self._select())

    def test_unrelated_file_with_the_same_name_is_not_a_manifest(self) -> None:
        for body in ({"name": "something-else"}, {"$schema": "https://example.com/plugin.json"}):
            with self.subTest(body=body):
                self.assertEqual(self._select(standard=body, earlier=_EARLIER), "skills")
                self.assertIsNone(self._select(standard=body))


class RegistryTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.home = Path(self._tmp.name).resolve() / "home"
        patch = mock.patch.dict(os.environ, {"CODEX_HOME": str(self.home), "SKILL_ROUTER_HOST": "codex"})
        patch.start()
        self.addCleanup(patch.stop)

    def _install(self, market: str, version: str, manifest: str, body: dict) -> Path:
        install = self.home / "plugins/cache" / market / "demo" / version
        path = install / manifest
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(body), encoding="utf-8")
        skill = install / "skills/one/SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.write_text("---\nname: one\ndescription: d\n---\n", encoding="utf-8")
        return install

    def _enable(self, *keys: str) -> None:
        self.home.mkdir(parents=True, exist_ok=True)
        (self.home / "config.toml").write_text(
            "".join(f'[plugins."{key}"]\nenabled = true\n' for key in keys), encoding="utf-8")

    def test_both_layouts_are_listed_side_by_side(self) -> None:
        old = self._install("old", "1.0.0", ".codex-plugin/plugin.json", _EARLIER)
        new = self._install("new", "2.0.0", "plugin.json", _STANDARD)
        self._enable("demo@old", "demo@new")
        self.assertEqual(codex_registry.registry(), {
            "demo@old": {"installPath": str(old), "skills": "skills"},
            "demo@new": {"installPath": str(new), "skills": "skills"}})
        for install in (old, new):
            self.assertEqual(codex_registry.active_skills(install, "skills"),
                             [install / "skills/one/SKILL.md"])

    def test_two_cached_versions_are_ambiguous_whatever_their_layout(self) -> None:
        self._install("m", "1.0.0", ".codex-plugin/plugin.json", _EARLIER)
        self._install("m", "2.0.0", "plugin.json", _STANDARD)
        self._enable("demo@m")
        self.assertEqual(codex_registry.registry(), {})


if __name__ == "__main__":
    unittest.main()
