"""One JSON snapshot per set of host settings, including the reverse lookup."""
from __future__ import annotations

import hashlib
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import config_io


MAX_INDEX_BYTES = 4_194_304  # each legacy file, twice that for a combined snapshot
INVERTED_SCHEMA_VERSION = 1
MAX_POSTINGS_PER_KEYWORD = 50


def project() -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR", os.getcwd()))


def _scope(folder: Path | None = None) -> tuple[Path, ...]:
    # Codex only reads its user registry. Claude also applies project overrides.
    if config_io.is_codex():
        return (config_io.codex_home() / "config.toml",)
    return (config_io.claude_home() / "settings.json", folder or project())


def snapshot_path(base: Path, folder: Path | None = None) -> Path:
    """Separate project/profile settings without persisting the working path."""
    key = "\0".join(os.path.normcase(str(p.resolve())) for p in _scope(folder))
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:32]
    return base / f"index-{digest}.json"


# A hook is told which project was opened. A tool is not: it starts wherever the
# agent happens to be, often below the project, and an index is named after the
# project. The two functions below work out what an operation is about. Codex
# has one index for the whole profile and needs neither.


def find_project(base: Path) -> None:
    """Show the nearest index at or above here. Its folder may not be the opened
    project, so the answer names it. Without any index the folder stays as it is.
    """
    here = project()
    owner = next((f for f in (here, *here.parents) if snapshot_path(base, f).is_file()), here)
    os.environ["CLAUDE_PROJECT_DIR"] = str(owner)


def projects_to_build(base: Path) -> list[Path]:
    """Every folder that may be the opened project: the owners of the indexes at
    or above here, and the repository around here (outside any, this folder),
    which may have been opened without getting an index.

    From the top down. The vector cache keeps only the skills of the index built
    last, and that should be the nearest one.
    """
    here = project()
    above = (here, *here.parents)
    root = next((f for f in above if (f / ".git").exists()), here)
    return [f for f in reversed(above) if f == root or snapshot_path(base, f).is_file()]


def _read(path: Path, limit: int) -> bytes:
    """Read up to ``limit`` bytes, waiting briefly for a snapshot being replaced.

    Windows refuses to open a file in the middle of ``os.replace``. Taking that
    for a missing index would drop a recommendation while another session starts.
    """
    tries = 10 if os.name == "nt" else 1
    while True:
        try:
            with path.open("rb") as fh:
                return fh.read(limit)
        except PermissionError:
            tries -= 1
            if not tries:
                raise
            time.sleep(0.01)


def load_index(base: Path) -> dict[str, Any]:
    """Read a single bounded file. Never pair a legacy index with a second file."""
    path = snapshot_path(base)
    if config_io.is_reparse_point(path):
        return {}
    legacy = not path.exists()
    if legacy:
        path = base / "index.json"
    try:
        if config_io.is_reparse_point(path) or not path.is_file():
            return {}
        limit = MAX_INDEX_BYTES if legacy else 2 * MAX_INDEX_BYTES
        raw = _read(path, limit + 1)
        if len(raw) > limit:
            return {}
        index = json.loads(raw.decode("utf-8"))
        if not isinstance(index, dict):
            return {}
        if legacy:
            scopes = index.get("scopes", {})
            for field, expected in zip(("user_settings_path", "project_dir"), _scope()):
                if not isinstance(scopes, dict):
                    return {}
                value = scopes.get(field)
                if value is not None and Path(value).resolve() != expected.resolve():
                    return {}
        elif index.get("snapshot") != path.stem or not isinstance(index.get("inverted"), dict):
            return {}
        return index
    except (OSError, ValueError, TypeError, RecursionError):
        return {}


def build_inverted_index(
    skills: list[dict[str, Any]],
    max_postings: int = MAX_POSTINGS_PER_KEYWORD,
) -> dict[str, Any]:
    raw: dict[str, list[str]] = {}
    for skill in skills:
        for kw in set(skill.get("keywords", []) + skill.get("trigger_phrases", [])):
            kw_norm = kw.strip().lower()
            if not kw_norm:
                continue
            raw.setdefault(kw_norm, []).append(skill["qualified_name"])

    overgeneric: list[str] = []
    pruned: dict[str, list[str]] = {}
    for kw, postings in raw.items():
        unique = sorted(set(postings))
        if len(unique) > max_postings:
            overgeneric.append(kw)
            continue
        pruned[kw] = unique

    return {
        "schema_version": INVERTED_SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "stats": {
            "total_keywords": len(pruned),
            "total_postings": sum(len(v) for v in pruned.values()),
            "skipped_overgeneric_keywords": len(overgeneric),
        },
        "index": pruned,
        "overgeneric": sorted(overgeneric),
    }


def inverted_for(index: dict[str, Any], max_postings: int) -> dict[str, Any]:
    """Reconstruct old postings in memory from the same loaded skill list."""
    if "snapshot" in index:
        return index["inverted"]
    return build_inverted_index(index.get("skills", []), max_postings)
