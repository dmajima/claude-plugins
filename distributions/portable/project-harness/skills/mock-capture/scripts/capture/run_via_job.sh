#!/usr/bin/env bash
# bash run_via_job.sh --project-root <absolute path> --task <task ID> --screen <screen ID> [options]
# The entry point of the capture: launch.mjs verifies the environment and starts Python under a time limit.
set -euo pipefail
script_dir="$(cd "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8
# Node loads nothing that a variable of the caller names.
unset NODE_OPTIONS
# The working folder is this one, never the project.
cd -- "$script_dir"
# The last resort after the budget of launch.mjs: the limit ends its process group, then kills what stays.
limit=600
status=0
timeout --kill-after=30 "$limit" node "$script_dir/launch.mjs" "$@" < /dev/null || status=$?
if [ "$status" -eq 124 ] || [ "$status" -eq 137 ]; then
  echo '{"tool":"mock-capture","exitCode":2,"error":"timeout"}'
  status=2
fi
exit "$status"
