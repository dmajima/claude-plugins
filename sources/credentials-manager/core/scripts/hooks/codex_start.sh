#!/usr/bin/env bash
# Supply the notice without creating any project or user settings.
cat >/dev/null
notice='[credentials-manager] 認証情報の実値は入力・表示・記録しない。有無の確認は credentials-reader、管理は credentials-manager を使う。保管先と対象を明示し、操作ごとに許可を確認する。'
if ! command -v jq >/dev/null || (( BASH_VERSINFO[0] < 4 )); then
  notice+=' 入力の自動検査には Bash 4 以上と jq が必要。現在は手動確認する。'
fi
printf '{"hookSpecificOutput":{"hookEventName":"SessionStart","additionalContext":"%s"}}\n' "$notice"
