#!/usr/bin/env bash
# bash setup_venv.sh --project-root <absolute path> [--python <absolute path>] [--allow-download <plan digest>]
set -euo pipefail
script_dir="$(cd "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8
# Node loads nothing that a variable of the caller names.
unset NODE_OPTIONS
# The working folder is this one, never the project.
cd -- "$script_dir"
exec node "$script_dir/check-workspace.mjs" setup "$@"
