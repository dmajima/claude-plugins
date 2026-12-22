#!/usr/bin/env bash
# toggle.sh - Toggle skill-router routing on/off (Bash 版)
#
#
# Usage:
#   bash toggle.sh status   # print "skill-router: ON" or "skill-router: OFF"
#   bash toggle.sh off      # create disabled flag at the highest-priority writable base
#   bash toggle.sh on       # remove disabled flag from every layer where it exists

# shellcheck source=resolve_base.sh
source "$(dirname -- "${BASH_SOURCE[0]}")/resolve_base.sh" || exit 1

action="${1:-status}"

# 階層の知識はこのスクリプトに持たない。フックの判定（skill_router_is_disabled）
# と探索リスト（skill_router_disabled_candidates）を resolve_base.sh から共有する。
# ここで判定を書き直すと、正規化の有無が食い違って「OFF にしたのに status は ON、
# on にしても復帰しない」という無音の不整合になる。
invoke_status() {
  if skill_router_is_disabled; then
    echo "skill-router: OFF"
  else
    echo "skill-router: ON"
  fi
}

# Match config_io.require_private_storage before either creating or removing a flag.
private_toggle_base() (
  local base root scope tracked var
  base="$(skill_router_normalise_path "$1")" || return 1
  base="${base%/}"
  skill_router_is_absolute_path "$base" || return 1
  [[ "$base" != *$'\n'* && "$base" != *$'\r'* && "/$base/" != */../* ]] || return 1
  skill_router_path_has_symlink "$base/disabled" && return 1
  [[ ! -e "$base/disabled" || -f "$base/disabled" ]] || return 1
  root="$base"
  while [[ ! -e "$root/.git" && ! -L "$root/.git" ]]; do
    [[ "$root" == */* && "$root" != / ]] || return 0
    root="${root%/*}"
    root="${root:-/}"
  done
  [[ "$root" != "$base" ]] || return 1
  scope="${base#"${root%/}/"}/"
  for var in "${!GIT_@}"; do unset "$var"; done
  tracked="$(git -C "$root" -c core.fsmonitor=false --literal-pathspecs ls-files -- "$scope" 2>/dev/null)" || return 1
  [[ -z "$tracked" ]] || return 1
  git -C "$root" -c core.fsmonitor=false check-ignore --no-index -q -- "$scope" 2>/dev/null
)

invoke_off() {
  local base flag_path
  base="$(skill_router_base)" || return 1
  private_toggle_base "$base" || return 1
  flag_path="$base/disabled"
  if [[ ! -f "$flag_path" ]]; then
    (umask 077; mkdir -p -- "$base" && set -C && : > "$flag_path") 2>/dev/null || return 1
  fi
  echo "skill-router toggled OFF (flag: $flag_path)"
}

invoke_on() {
  local removed=0 base flag_path candidates
  local -a flags=()
  candidates="$(skill_router_disabled_candidates)" || return 1
  [[ -n "$candidates" ]] || return 1
  # Validate all layers first. A tracked project flag must not clear a user flag.
  while IFS= read -r base; do
    [[ -z "$base" ]] && continue
    flag_path="$base/disabled"
    [[ -e "$flag_path" || -L "$flag_path" ]] || continue
    private_toggle_base "$base" || return 1
    flags+=("$flag_path")
  done <<< "$candidates"
  for flag_path in "${flags[@]}"; do
    [[ -e "$flag_path" ]] || continue
    rm -f -- "$flag_path" 2>/dev/null || return 1
    removed=$((removed + 1))
  done
  skill_router_is_disabled && return 1
  echo "skill-router toggled ON (cleared $removed flag(s))"
}

case "${action,,}" in
  status) invoke_status ;;
  off)    invoke_off ;;
  on)     invoke_on ;;
  *)      echo "skill-router: expected status|on|off" >&2; exit 2 ;;
esac || {
  echo "skill-router: toggle failed. Check permissions, links and ignored, untracked storage." >&2
  exit 1
}
