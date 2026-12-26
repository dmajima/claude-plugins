#!/usr/bin/env bash
# bash teardown_venv.sh -WorkDir <task/workspace> [--apply] [--outside-git]
set -euo pipefail
script_dir="$(cd "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8
exec node "$script_dir/check-workspace.mjs" teardown "$@"
