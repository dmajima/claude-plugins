#!/usr/bin/env bash
# Route the native payload to the same checks. Never relay patch text or paths.
set -u
dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)" || exit 0
command -v jq >/dev/null || exit 0
event="$(cat)"
kind="$(jq -r '.hook_event_name // empty' <<< "$event" 2>/dev/null | tr -d '\r')"
case "$kind" in
  Stop)
    if (( BASH_VERSINFO[0] < 4 )); then
      jq -nc '{systemMessage:"[extension-toolkit] 版は未検査です。Bash 4 以上で手動照合してください。"}'
      exit 0
    fi
    warning="$(bash "$dir/check_version_bump.sh" </dev/null 2>&1)"
    [[ -z "$warning" ]] || jq -nc '{systemMessage:"[extension-toolkit] 配布物の版に不整合があります。配布先ごとのマニフェストと README を検査してください。"}'
    ;;
  PreToolUse)
    tool="$(jq -r '.tool_name // empty' <<< "$event" | tr -d '\r')"
    if [[ "$tool" == Bash ]]; then
      warning="$(bash "$dir/check_version_bump_on_commit.sh" <<< "$event")"
      [[ -n "$warning" ]] || exit 0
      msg='コミット前にプラグインの版を配布先ごとのマニフェストと README で照合してください。'
    elif [[ "$tool" == apply_patch ]]; then
      choices=()
      while IFS= read -r file; do
        advice="$(jq -nc --arg path "$file" '{tool_input:{file_path:$path}}' |
          bash "$dir/enforce_toolkit_routing.sh" 2>&1 | sed -n 's/^  推奨スキル: \([a-z-]*\).*/\1/p')"
        [[ -n "$advice" ]] && choices+=("$advice")
      done < <(jq -r '.tool_input.command // "" | split("\n")[] |
        select(test("^\\*\\*\\* ((Add|Delete|Update) File|Move to): ")) | sub("^\\*\\*\\* [^:]+: "; "")' \
        <<< "$event" | tr -d '\r' | sort -u)
      (( ${#choices[@]} )) || exit 0
      msg="編集対象に応じて次のスキルの手順を確認してください。 ${choices[*]}"
    else
      exit 0
    fi
    jq -nc --arg msg "$msg" '{hookSpecificOutput:{hookEventName:"PreToolUse",additionalContext:$msg}}'
    ;;
esac
exit 0
