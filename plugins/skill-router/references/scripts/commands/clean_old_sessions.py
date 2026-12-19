"""Preview expired router sessions, or remove them after explicit approval."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent))

import cleanup_plan

_AGE_THRESHOLD_SECONDS = 30 * 24 * 60 * 60  # 30 days


def _safe_aged(root: Path, child: Path) -> bool:
    # Only delete directories made by this plugin, including their known files.
    # A new turn updates the file timestamp, not the parent directory's mtime.
    if child.parent != root or not child.is_dir() or child.is_symlink():
        return False
    if root.resolve() != root.parent.resolve() / root.name:
        return False
    if child.resolve() != root.resolve() / child.name:
        return False
    files = list(child.iterdir())
    if not files or any(f.name not in {"prompts.jsonl", "context.jsonl", "route_decisions.jsonl"}
                        or f.is_symlink() or not f.is_file() or f.stat().st_nlink != 1 for f in files):
        return False
    return time.time() - max(p.stat().st_mtime for p in (child, *files)) > _AGE_THRESHOLD_SECONDS


def expired(root: Path):
    for child in root.glob("*"):
        if _safe_aged(root, child):
            yield child


def cleanup(base: Path, args: list[str]) -> dict:
    root = cleanup_plan.checked_root(base, "sessions")
    candidates = sorted(expired(root))
    files = [path for child in candidates for path in child.iterdir()]
    if any(not _safe_aged(root, child) for child in candidates):
        raise ValueError("Session changed")
    result = cleanup_plan.preview_or_apply(root, files, args)
    if result["applied"]:
        for child in candidates:
            child.rmdir()
    return {"expired_sessions": [p.name for p in candidates], **result}


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: clean_old_sessions.py <base> [--apply <digest>]")
    try:
        print(json.dumps(cleanup(Path(sys.argv[1]), sys.argv[2:]), ensure_ascii=False))
    except (ValueError, OSError):
        sys.exit("Could not confirm the session cleanup. Preview the current targets again.")
