#!/usr/bin/env bash
# check_version_bump_on_commit.sh - PreToolUse Bash|PowerShell フック (Bash 版)
#
#
# `git commit ...` 直前に check_version_bump.sh を呼び出し、
# バージョン未更新のプラグインがある場合は additionalContext で警告する。
# 設計: フェイルオープン

set +e

if ! command -v jq >/dev/null 2>&1; then
  exit 0
fi

stdin="$(cat)"
# 空白以外の文字が無ければ終了する。${stdin//[[:space:]]/} で空白を除去する判定は、空白の多い大きな入力で
# 入力長の二乗の時間がかかるため使わない
[[ ! $stdin =~ [^[:space:]] ]] && exit 0

tool_name="$(printf '%s' "$stdin" | jq -er '.tool_name // empty' 2>/dev/null)"
tool_name=${tool_name%$'\r'}
# Bash と PowerShell の両方を受け入れる
[[ "$tool_name" != "Bash" && "$tool_name" != "PowerShell" ]] && exit 0

cmd="$(printf '%s' "$stdin" | jq -er '.tool_input.command // empty' 2>/dev/null)"
[[ -z "$cmd" ]] && exit 0

if ! [[ "$cmd" =~ git[[:space:]]+commit ]]; then
  exit 0
fi

script_dir="$(cd "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
delegate="$script_dir/check_version_bump.sh"
[[ ! -f "$delegate" ]] && exit 0

# 委譲スクリプトの stderr のみを捕捉して additionalContext に変換
# stdout は /dev/null に捨て、将来 delegate が stdout を使っても混入しない
# 通常のコミットは索引だけを照合。-a や明示的なパス指定時は作業中の版を確認する。
# 引用された本文をトークンに置換してから引数を確認する。入力は評価しない。
args="$(printf '%s' "$cmd" | jq -Rrs '
  gsub("\"(?:\\\\.|[^\"\\\\])*\"|\u0027[^\u0027]*\u0027|\\\\."; "VALUE")
  | sub("^.*?git\\s+commit\\b"; "")
  | sub("[;&|\\n].*$"; ""; "m")
' 2>/dev/null)"
args="${args%$'\r'}"
mode=index
read -r -a words <<< "$args"
skip=0
for word in "${words[@]}"; do
  if ((skip)); then skip=0; continue; fi
  case "$word" in
    --message|--file|--reuse-message|--reedit-message|--author|--date|--template|--trailer|--cleanup)
      skip=1 ;;
    --all|--only|--include|--pathspec-from-file|--pathspec-from-file=*|--) mode=all; break ;;
    --*) ;;
    -?*)
      flags="${word#-}"
      while [[ -n "$flags" ]]; do
        case "${flags:0:1}" in
          a|i|o) mode=all; break 2 ;;
          S) break ;;
          m|F|C|c|t) [[ "${#flags}" == 1 ]] && skip=1; break ;;
        esac
        flags="${flags:1}"
      done ;;
    *) mode=all; break ;;
  esac
done
warnings="$(bash "$delegate" "$mode" </dev/null 2>&1 1>/dev/null)"

if [[ -n "${warnings//[[:space:]]/}" ]]; then
  # additionalContext として stdout に JSON 出力（Claude に警告を届ける）
  jq -n --arg ctx "$warnings" '{"hookSpecificOutput":{"hookEventName":"PreToolUse","additionalContext":$ctx}}'
fi

exit 0
