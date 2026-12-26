#!/usr/bin/env bash
set -euo pipefail

# 外部 URL の安全な取得ガード（SSRF 対策をツール層で強制）
#
# code-review-spec-inference が外部資料を取得する際、raw `curl` の代わりに本スクリプト
# 経由でのみ HTTP GET を許すことで、ホワイトリスト・内部 IP 拒否・DNS rebinding 対策・
# サイズ/タイムアウト/リダイレクト上限を検査する。ホストの実行許可は別に確認する。
#
# 規範: ${CLAUDE_PLUGIN_ROOT}/references/safe-external-fetch.md
#
# Usage:
#   safe_fetch.sh <url> <allowed_hosts_csv>
#     <url>               取得対象 URL（https のみ許可）
#     <allowed_hosts_csv> credentials.json 等で許可されたホスト名のカンマ区切りホワイトリスト
#
# Exit: 0=成功（本文を stdout）, 1=拒否/失敗（理由を stderr）
# 認証情報はコマンドライン引数に載せない（呼び出し側が netrc 等で付与する場合も本スクリプトは
# ヘッダ・認証を一切付けず、公開資料の取得のみを担う）。

URL="${1:?Usage: safe_fetch.sh <url> <allowed_hosts_csv>}"
ALLOWED_CSV="${2:?Usage: safe_fetch.sh <url> <allowed_hosts_csv>}"

# プロキシが再解決する環境では接続先を保証できない。手動提供を依頼する。
if [[ -n "${https_proxy:-}${HTTPS_PROXY:-}${all_proxy:-}${ALL_PROXY:-}" ]]; then
  echo "ERROR: プロキシ経由の自動取得はできません" >&2
  exit 1
fi
PIN=$(node "$(dirname "$0")/pin.mjs" "$URL" "$ALLOWED_CSV") || exit 1
[[ -n "$PIN" ]] || exit 1
umask 077
body=$(mktemp)
trap 'rm -f -- "$body"' EXIT
# 個人の curl 設定を読まず、転送や URL 展開を許可しない。本文は成功時に限り渡す。
status=$(curl -q -s --globoff --resolve "$PIN" --proto '=https' \
  --max-time 30 --max-filesize 1048576 -o "$body" -w '%{http_code}' -- "$URL") || {
    echo "ERROR: 取得が完了しませんでした" >&2
    exit 1
  }
if [[ ! "$status" =~ ^2[0-9][0-9]$ ]] || (( $(wc -c < "$body") > 1048576 )); then
  echo "ERROR: 転送・エラー・上限超過の場合は取得を停止します" >&2
  exit 1
fi
cat "$body"
