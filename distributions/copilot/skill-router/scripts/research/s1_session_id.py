"""Research S1: confirm whether UserPromptSubmit stdin JSON provides session_id.

How to run:
  - Use a temporary UserPromptSubmit hook in the isolated profile (see CLAUDE.md).
  - Send synthetic prompts and check whether has_session_id is true in each
    record. No raw identifier is written.

The script reads stdin as JSON, logs presence/absence of the session_id and
transcript_path fields, and always exits 0.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path


def _log_path() -> Path:
    base = Path(os.environ.get("SKILL_ROUTER_RESEARCH_DIR", ""))
    if not base.is_absolute() or not base.is_dir() or base.resolve() != base:
        raise OSError("Use an isolated research directory")
    log = base / "s1_session_id.log"
    if log.is_symlink() or (log.exists() and (not log.is_file() or log.stat().st_nlink != 1)):
        raise OSError("Use a regular log file")
    return log


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        payload = {}
    if not isinstance(payload, dict):
        payload = {}
    record = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "has_session_id": bool(payload.get("session_id")),
        "has_transcript_path": bool(payload.get("transcript_path")),
        "hook_event_name": payload.get("hook_event_name"),
    }
    try:
        with _log_path().open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError:
        pass
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
