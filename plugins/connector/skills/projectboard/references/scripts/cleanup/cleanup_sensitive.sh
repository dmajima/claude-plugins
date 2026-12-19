#!/usr/bin/env bash
# --create <workspace> で発行した取得回を <workspace> <取得回> で片付ける。
set -euo pipefail
script_dir="$(cd "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
exec node "$script_dir/run-dir.mjs" "$@"
