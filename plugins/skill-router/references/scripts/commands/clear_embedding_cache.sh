#!/usr/bin/env bash
# clear_embedding_cache.sh - Clear the skill-router embedding cache (Bash 版)
#
# Compatibility entry. The same preview and authorization as router.sh apply.
set -eu
dir="$(cd "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
source "$dir/resolve_base.sh"
case "${1:-}" in -Base|--base) shift ;; esac
[[ $# -ge 1 && "$1" == "$(skill_router_base)" ]] || exit 2
shift
exec bash "$dir/router.sh" "${SKILL_ROUTER_HOST:-claude}" router-embedding-cache --clear "$@"

exit 0
