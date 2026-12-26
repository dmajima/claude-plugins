"""Bind a cleanup preview to one host, directory, operation and set of files."""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "routing"))

import config_io


def checked_root(base: Path, name: str) -> Path:
    """Reject redirected directories before enumerating candidates."""
    root = base / name
    if (not base.is_absolute() or ".." in base.parts or base != config_io.resolve_base_dir()
            or any(config_io.is_reparse_point(p) for p in (root, *root.parents))):
        raise ValueError("Unexpected cleanup directory")
    return root


def _fingerprint(root: Path, path: Path) -> tuple:
    if (not path.is_relative_to(root) or ".." in path.parts
            or any(config_io.is_reparse_point(p) for p in (path, *path.parents))):
        raise ValueError("Unexpected cleanup link")
    info = path.lstat()
    if not path.is_file() or info.st_nlink != 1:
        raise ValueError("Expected a regular private file")
    digest = hashlib.sha256()
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags)
    try:
        if not os.path.samestat(info, os.fstat(fd)):
            raise ValueError("File changed during cleanup")
        while block := os.read(fd, 1024 * 1024):
            digest.update(block)
    finally:
        os.close(fd)
    return (str(path.relative_to(root)), info.st_dev, info.st_ino, info.st_size,
            info.st_mtime_ns, digest.hexdigest())


def preview_or_apply(root: Path, files: list[Path], args: list[str]) -> dict:
    """Delete only the exact files in an unchanged, explicitly confirmed preview."""
    host = os.environ.get("SKILL_ROUTER_HOST", "claude")
    if host not in ("claude", "codex") or (args and (len(args) != 2 or args[0] != "--apply")):
        raise ValueError("Expected --apply <digest>")
    entries = [(path, _fingerprint(root, path)) for path in sorted(files)]
    plan = [host, root.name, str(root.resolve()), [stamp for _, stamp in entries]]
    digest = hashlib.sha256(json.dumps(plan).encode("utf-8")).hexdigest()
    if args:
        if args[1] != digest:
            raise ValueError("Cleanup candidates changed")
        for path, stamp in entries:
            if _fingerprint(root, path) != stamp:
                raise ValueError("Cleanup candidate changed")
            path.unlink()
    return {"digest": digest, "applied": bool(args)}
