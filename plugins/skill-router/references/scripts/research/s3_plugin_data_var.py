"""Research S3: probe whether ${CLAUDE_PLUGIN_DATA} is provided in the runtime env.

Run directly (not as a hook) to inspect the result, e.g.:
  "$PY" -I -B -X utf8 references/scripts/research/s3_plugin_data_var.py

Outputs:
  - presence (bool)
  - directory existence and write access
  - sibling variable presence
"""
from __future__ import annotations

import os
import sys
from pathlib import Path


def _check_writable(path: Path) -> bool:
    return path.is_absolute() and path.is_dir() and os.access(path, os.W_OK)


def main() -> int:
    var = "CLAUDE_PLUGIN_DATA"
    raw = os.environ.get(var, "")
    print(f"{var} present: {bool(raw)}")
    if raw:
        path = Path(raw)
        print(f"  exists    : {path.exists()}")
        print(f"  writable  : {_check_writable(path)}")

    print()
    print("Sibling Claude Code variables:")
    for sibling in ("CLAUDE_PLUGIN_ROOT", "CLAUDE_PROJECT_DIR", "CLAUDE_SESSION_ID"):
        val = os.environ.get(sibling, "")
        print(f"  {sibling:<22} present: {bool(val)}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
