"""Research S2: observe how Claude Code merges additionalContext from multiple hooks.

The script can play either of two roles, selected by the --role flag, so a
single file can be wired up as two independent UserPromptSubmit hooks for
back-to-back firing.

For each temporary hook in the isolated test profile, use the workspace
interpreter as described in CLAUDE.md. Select --role A or --role B.

Each invocation writes to the research log, then emits a hookSpecificOutput with
a clearly identifiable additionalContext line.  Inspect the next assistant
turn to determine: are both lines present? in order? prefixed correctly?
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path


def _log_path() -> Path:
    base = Path(os.environ.get("SKILL_ROUTER_RESEARCH_DIR", ""))
    if not base.is_absolute() or not base.is_dir() or base.resolve() != base:
        raise OSError("Use an isolated research directory")
    log = base / "s2_hook_concat.log"
    if log.is_symlink() or (log.exists() and (not log.is_file() or log.stat().st_nlink != 1)):
        raise OSError("Use a regular log file")
    return log


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--role", required=True, choices=["A", "B"])
    args = parser.parse_args()

    try:
        json.load(sys.stdin)  # drain stdin so Claude Code does not block
    except (json.JSONDecodeError, ValueError):
        pass

    marker = f"[s2-role-{args.role}] hook payload {datetime.now(timezone.utc).isoformat()}"
    try:
        with _log_path().open("a", encoding="utf-8") as fh:
            fh.write(marker + "\n")
    except OSError:
        pass

    payload = {
        "continue": True,
        "suppressOutput": True,
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": marker,
        },
    }
    json.dump(payload, sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
