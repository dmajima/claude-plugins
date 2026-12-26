"""Read Codex's native local plugin configuration without starting another host."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import config_io


_KEY = re.compile(r"([a-zA-Z0-9][\w.-]{0,99})@([a-zA-Z0-9][\w.-]{0,99})", re.ASCII)
_SELECTION = re.compile(r"\./skills(?:/([a-zA-Z0-9][\w.-]*))?/?", re.ASCII)


def _settings() -> dict[str, Any]:
    # tomllib is part of Python 3.11+. No dependency installation in the hook.
    import tomllib

    path = config_io.codex_home() / "config.toml"
    try:
        if config_io.is_reparse_point(path) or path.stat().st_size > 4_194_304:
            return {}
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _inside(root: Path, path: Path) -> bool:
    try:
        return path.resolve(strict=True) == root.resolve(strict=True) / path.relative_to(root)
    except (OSError, ValueError, RuntimeError):
        return False


def selection_for(install: Path, name: str) -> str | None:
    manifest = install / ".codex-plugin" / "plugin.json"
    if not _inside(install, manifest) or not manifest.is_file():
        return None
    meta = json.loads(manifest.read_text(encoding="utf-8"))
    if not isinstance(meta, dict) or meta.get("name") != name:
        return None
    selection = meta.get("skills", "./skills/")
    if not isinstance(selection, str) or not _SELECTION.fullmatch(selection):
        return None
    return selection[2:].rstrip("/")


def registry() -> dict[str, dict[str, str]]:
    """Only enabled user installations. Never pick a random cached prior version."""
    settings = _settings()
    plugins = settings.get("plugins")
    if not isinstance(plugins, dict):
        return {}
    root = config_io.codex_home()
    found = {}
    for key, cfg in plugins.items():
        match = _KEY.fullmatch(key)
        if not match or not isinstance(cfg, dict) or cfg.get("enabled") is not True:
            continue
        name, market = match.groups()
        parent = root / "plugins" / "cache" / market / name
        if not _inside(root, parent):
            continue
        try:
            candidates = [p for p in parent.iterdir() if p.is_dir() and
                          not p.name.startswith(".") and _inside(root, p)]
            if len(candidates) != 1:
                continue
            install = candidates[0]
            selected = selection_for(install, name)
            if selected:
                found[key] = {"installPath": str(install.resolve()), "skills": selected}
        except (OSError, ValueError):
            continue
    return found


def active_skills(install: Path, selection: str) -> list[Path]:
    """Mirror the selected skill directory and honour explicit user exclusions."""
    skill_root = install / selection
    if not _inside(install, skill_root):
        return []
    paths = (skill_root.glob("*/SKILL.md") if selection == "skills"
             else [skill_root / "SKILL.md"])
    settings = _settings().get("skills", {})
    configs = settings.get("config", []) if isinstance(settings, dict) else []
    disabled = {Path(c["path"]) for c in configs if isinstance(c, dict)
                and c.get("enabled") is False and isinstance(c.get("path"), str)}
    return [p for p in paths if _inside(install, p) and p.is_file()
            and p not in disabled and p.parent not in disabled]
