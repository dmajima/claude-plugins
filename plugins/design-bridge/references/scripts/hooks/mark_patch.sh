#!/usr/bin/env bash
# Classify successful patch headers (including moves) under one project lock.
set -uo pipefail
dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)" || exit 0
command -v jq >/dev/null || { echo '[design-bridge] jq が必要です。変更を手動で確認してください。' >&2; exit 0; }
event="$(cat)"
cwd="$(jq -er '.cwd | select(type=="string" and length>0)' 2>/dev/null <<< "$event" | tr -d '\r')"
[[ -n "$cwd" ]] || exit 0
cd -- "$cwd" 2>/dev/null || exit 0
files="$(jq -r 'select(.tool_name=="apply_patch") |
  select((.tool_response | type) != "object" or (.tool_response.success != false and .tool_response.error == null)) |
  .tool_input.command // "" | split("\n")[] |
  select(test("^\\*\\*\\* ((Add|Delete|Update) File|Move to): ")) | sub("^\\*\\*\\* [^:]+: "; "")' \
  2>/dev/null <<< "$event" | tr -d '\r' | sort -u)" || { echo '[design-bridge] パッチの解析に失敗しました。手動で変更を確認してください。' >&2; exit 0; }
[[ -n "$files" ]] && bash "$dir/mark_design_dirty.sh" codex --patch <<< "$files"
exit 0
