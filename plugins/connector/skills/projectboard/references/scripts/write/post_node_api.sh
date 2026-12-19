#!/usr/bin/env bash
# post_node_api.sh - WBS ノード書き込み API（POST）の共通呼び出しラッパ
#
# 使い方:
#   PB_TENANT=<tenant> \
#     bash "${SKILL_DIR}/references/scripts/write/post_node_api.sh" <PB_DIR> <API_NAME> <BODY_FILE>
#
# 引数:
#   PB_DIR   今回の取得回専用ディレクトリ（cookies.txt が必要。事前に login.sh 実行）
#   API_NAME   呼び出す API 名（下記ホワイトリストのみ許可）
#   BODY_FILE  JSON リクエストボディのファイルパス（jq 等で構築したもの）
#
# 許可 API（base: /wbs/wbs/node/ — 読み取りの getWbsNodes と同一 base。POST を /wbs/project/node/ とする旧記述は誤り。落とし穴 #4）:
#   addNode                  ノード（タスク/パッケージ/マイルストーン）新規作成
#   updateNodeContent        ノードのフィールド更新
#   moveNode                 ノード移動（親変更・並べ替え）
#   moveNodeUpOrDown         兄弟内で上下移動
#   deleteNode               ノード削除
#   reverseWbsNodeActivity   操作の取り消し（operationId 単位の Undo）
#
# 出力:
#   $PB_DIR/pb_write_response.json に保存し、パスを stdout に出力
#
# CSRF: POST には X-XSRF-TOKEN ヘッダが必須（落とし穴 #6）。
#   XSRF-TOKEN Cookie が cookie jar に無い場合は任意 GET で発行させてから読み取る。
#
# 終了コード:
#   0 = 成功 / 1 = HTTP エラー / 2 = SPA フォールバック検知 / 3 = 引数エラー

set -euo pipefail
umask 077
unset PB_EMAIL PB_PASSWORD

PB_DIR="${1:?エラー: PB_DIR を第1引数に指定してください}"
API_NAME="${2:?エラー: API_NAME を第2引数に指定してください}"
BODY_FILE="${3:?エラー: BODY_FILE を第3引数に指定してください}"
: "${PB_TENANT:?エラー: 環境変数 PB_TENANT を設定してください}"

if ! [[ "$PB_TENANT" =~ ^[A-Za-z0-9-]+$ ]]; then
  echo "エラー: PB_TENANT が不正です（英数字とハイフンのみ許可）" >&2
  exit 3
fi

# API 名ホワイトリスト（任意エンドポイントへの POST を防ぐ）
case "$API_NAME" in
  addNode|updateNodeContent|moveNode|moveNodeUpOrDown|deleteNode|reverseWbsNodeActivity) ;;
  *)
    echo "エラー: 許可されていない API 名です: $API_NAME" >&2
    exit 3
    ;;
esac

if [ ! -f "$BODY_FILE" ]; then
  echo "エラー: BODY_FILE が存在しません: $BODY_FILE" >&2
  exit 3
fi
# BODY_FILE が PB_DIR 配下であることを確認（パストラバーサルで任意ファイルを送信する事故を防止）
BODY_FILE_REAL=$(realpath "$BODY_FILE" 2>/dev/null) || { echo "エラー: BODY_FILE のパス解決に失敗: $BODY_FILE" >&2; exit 3; }
PB_DIR_REAL=$(realpath "$PB_DIR" 2>/dev/null) || { echo "エラー: PB_DIR のパス解決に失敗: $PB_DIR" >&2; exit 3; }
case "$BODY_FILE_REAL" in
  "$PB_DIR_REAL"/*) ;;
  *)
    echo "エラー: BODY_FILE は PB_DIR 配下に配置してください: $BODY_FILE" >&2
    exit 3
    ;;
esac
# ボディが妥当な JSON であることを送信前に検証
if ! jq -e . "$BODY_FILE" > /dev/null 2>&1; then
  echo "エラー: BODY_FILE が妥当な JSON ではありません: $BODY_FILE" >&2
  exit 3
fi

# stomp_session.py 経由で呼ばれた場合、PB_CONNECTION_ID（生きた WebSocket セッションの
# connectionId）をボディの connectionId に注入する。さらに operationId は
# 「connectionId + 単調増加カウンタ」形式が必須のため（JS: operationId=wbsWebSocketId.concat(counter)）、
# ボディの operationId をこの形式で再生成する。
if [ -n "${PB_CONNECTION_ID:-}" ]; then
  if [[ "$PB_CONNECTION_ID" =~ ^[A-Za-z0-9]+$ ]]; then
    # connectionId + epoch ミリ秒（単調増加・ユニーク）を operationId にする
    op_id="${PB_CONNECTION_ID}$(date +%s%N | cut -c1-13)"
    tmp_injected="$PB_DIR/pb_body_injected.json"
    if ! jq -e --arg conn "$PB_CONNECTION_ID" --arg op "$op_id" \
      '.connectionId = $conn | .operationId = $op' "$BODY_FILE" > "$tmp_injected" ||
       ! chmod 600 "$tmp_injected"; then
      echo "エラー: ID の設定に失敗しました" >&2
      exit 3
    fi
    BODY_FILE="$tmp_injected"
  else
    echo "エラー: PB_CONNECTION_ID が不正です" >&2
    exit 3
  fi
fi

BASE="https://${PB_TENANT}.pm.apps.worksap.com"
COOKIE="$PB_DIR/cookies.txt"
OUTFILE="$PB_DIR/pb_write_response.json"
H=(-H 'Accept: application/json' -H 'X-Requested-With: XMLHttpRequest' -H 'Content-Type: application/json')

# cookie jar から XSRF-TOKEN を抽出し、形式検証（ヘッダインジェクション・破損 jar 対策）して返す
read_xsrf_from_jar() {
  local token
  token=$(grep -i 'XSRF-TOKEN' "$COOKIE" 2>/dev/null | tail -n 1 | awk '{print $NF}') || true
  if [[ "${token:-}" =~ ^[A-Za-z0-9._=-]+$ ]]; then
    printf '%s' "$token"
  fi
}

# curl.exe（Windows ネイティブ）は POSIX パスを「@file」埋め込み形式では解釈できないため変換する
to_curl_path() {
  if command -v cygpath > /dev/null 2>&1; then cygpath -w "$1"; else printf '%s' "$1"; fi
}

# 初回送信前のみ XSRF を補う。この GET は 404 でも Set-Cookie を返すことがある。
XSRF=$(read_xsrf_from_jar)
if [ -z "$XSRF" ]; then
  code=$(curl -q -sS --max-time 30 -b "$COOKIE" -c "$COOKIE" "${H[@]:0:4}" \
    "$BASE/wbs/account/getLoginUserInfo" -o /dev/null -w '%{http_code}') || code=000
  if [[ "$code" != 200 && "$code" != 404 ]]; then
    echo "ERROR: http=$code XSRF 取得失敗。未送信です。本人が認証と権限を確認してください。" >&2
    exit 1
  fi
  XSRF=$(read_xsrf_from_jar)
fi
if [ -z "$XSRF" ]; then
  echo "エラー: XSRF-TOKEN を取得できません。ログイン状態を確認してください" >&2
  exit 1
fi

# 承認 1 回につき POST は 1 回。curlrc の retry / location も無効にし、秘密値は標準入力から渡す。
: > "$OUTFILE"
code=$(curl -q -sS --max-time 30 -b "$COOKIE" -c "$COOKIE" "${H[@]}" \
  -H @- -X POST --data-binary @"$(to_curl_path "$BODY_FILE")" \
  -o "$OUTFILE" -w '%{http_code}' "$BASE/wbs/wbs/node/${API_NAME}" \
  <<< "X-XSRF-TOKEN: $XSRF") || code=000

write_unconfirmed() {
  : > "$OUTFILE"
  echo "ERROR: http=$code api=$API_NAME 書き込み結果は未確認です。自動再送しません。" >&2
  echo "本人が認証と権限を確認後、読み取りで反映状態を照合し、未処理が確定した場合のみ再承認を得てください。" >&2
}

if [ "$code" != "200" ]; then
  write_unconfirmed
  exit 1
fi

if head -c 200 "$OUTFILE" | grep -qi '<!DOCTYPE\|<html' 2>/dev/null; then
  echo "ERROR: SPA fallback (HTML が返却)。" >&2
  write_unconfirmed
  exit 2
fi

if ! jq -e -s 'length == 1 and (.[0] | type == "object")' "$OUTFILE" >/dev/null 2>&1; then
  write_unconfirmed
  exit 1
fi

echo "OK: $OUTFILE"
