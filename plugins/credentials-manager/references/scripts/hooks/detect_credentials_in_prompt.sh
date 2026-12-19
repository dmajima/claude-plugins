#!/usr/bin/env bash
# detect_credentials_in_prompt.sh (Bash 版)
#
# credentials-manager プラグインの UserPromptSubmit フック。
#
# ユーザーが投入したプロンプトに認証情報らしい文字列が含まれている場合、
# 値の保護だけを案内し、保存やストア照合を促さない。
#
# 設計: フェイルオープン (例外時も exit 0)

set +e

# 前提を欠くときは、保護が外れたことを stderr に 1 行出して終了する（SessionStart のフックも同じ前提を自己診断して知らせる）
if ! command -v jq >/dev/null 2>&1; then
  echo "[credentials-manager] jq が無いため、検査を省略します" >&2
  exit 0
fi
if [[ -z "${BASH_VERSINFO:-}" || "${BASH_VERSINFO[0]}" -lt 4 ]]; then
  echo "[credentials-manager] bash 4 以上が必要なため、検査を省略します（${BASH_VERSION:-?}）" >&2
  exit 0
fi

# 秘密情報のパターン（PreToolUse のフックと共有する）
hooks_dir="${BASH_SOURCE[0]%/*}"
[[ $hooks_dir == "${BASH_SOURCE[0]}" ]] && hooks_dir=.
# shellcheck source=lib/credential_patterns.sh
if ! source "$hooks_dir/lib/credential_patterns.sh" 2>/dev/null; then
  echo "[credentials-manager] lib/credential_patterns.sh を読み込めないため、検査を省略します" >&2
  exit 0
fi

stdin="$(cat)"
# 空白以外の文字が無ければ終了する。"${stdin//[[:space:]]/}" で空白を除去する判定は、空白の多い大きな入力
# （貼り付けたログ等）で入力長の二乗の時間がかかり、adapters/claude-code.json の timeout を超えて検査が無言で欠落するため使わない
if [[ ! $stdin =~ [^[:space:]] ]]; then
  exit 0
fi

# 入力が CRED_INPUT_MAX（4 MB）を超える場合は、照合に timeout（10 秒）近くかかるため、照合せずに控えめに通知する
if (( ${#stdin} > CRED_INPUT_MAX )); then
  reason="ユーザープロンプトが 4 MB を超え、全体を照合できない"
else
  # JSON 解析（無効なら exit 0）
  prompt="$(printf '%s' "$stdin" | jq -er '.prompt // empty' 2>/dev/null)"
  if [[ -z "$prompt" ]]; then
    exit 0
  fi

  # 照合は bash 組み込みの正規表現で行う（grep に渡すと、- で始まる PEM のパターンをオプションと解釈して
  # エラーで終了し、検出されなかった。大きな入力でも grep の起動を待たずに済む）
  if ! cred_find_secret "$prompt"; then
    exit 0
  fi
  cred_reason "ユーザープロンプトに"
  reason=$CRED_REASON
fi

message="[credentials-manager] ${reason}。この通知だけで保存・適用しない。値は全マスクし、断片も復唱・記録せず、再入力を求めない。実値があれば処理を停止する。credentials-reader にも値を渡さない。"

jq -nc --arg msg "$message" '{
  continue: true,
  suppressOutput: true,
  hookSpecificOutput: {
    hookEventName: "UserPromptSubmit",
    additionalContext: $msg
  }
}'

exit 0
