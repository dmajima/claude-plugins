#!/usr/bin/env bash
# Common entry for skill invocations and command aliases. No host inference.
set -eu
case "${1:-}" in claude|codex) export SKILL_ROUTER_HOST="$1"; shift ;; *) exit 2 ;; esac
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8 PYTHONDONTWRITEBYTECODE=1
dir="$(cd "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
source "$dir/resolve_base.sh"
action="${1:-router-status}"
[[ $# -eq 0 ]] || shift
case "$action" in
  router-toggle)
    [[ $# -le 1 ]] || exit 2
    case "${1:-status}" in status|on|off) exec bash "$dir/toggle.sh" "${1:-status}" ;; *) exit 2 ;; esac ;;
  router-rebuild)
    [[ $# -eq 0 ]] || exit 2
    py="$(skill_router_venv_python 2>/dev/null || skill_router_runtime_python --create)"
    exec "$py" -I -B -X utf8 "$dir/../routing/build_index.py" ;;
  router-status|router-embedding-cache)
    py="$(skill_router_runtime_python --create)"
    state=on
    if skill_router_is_disabled; then state=off; fi
    exec "$py" -I -B -X utf8 "$dir/router_ops.py" "$action" "$state" "$@" ;;
  *) exit 2 ;;
esac
