#!/usr/bin/env bash
# Source once in a dedicated Bash subshell after checking the request destination.
set +x
set -eu
umask 077
source "$(dirname "${BASH_SOURCE[0]}")/value-host.sh"
NETRC=""; BODY=""; RESP=""; CONTENT_FILE=""; PATH_FILE=""
TITLE_FILE=""; CURLCFG=""; HEADERS=""
cleanup_secrets() {
  local file
  for file in "$NETRC" "$BODY" "$RESP" "$CONTENT_FILE" "$PATH_FILE" "$TITLE_FILE" "$CURLCFG" "$HEADERS"; do
    if [[ -n "$file" ]]; then rm -f -- "$file"; fi
  done
  unset APIKEY TFS_PASS SLACK_TOKEN GOOGLE_DRIVE_TOKEN
}
trap cleanup_secrets EXIT
trap 'exit 1' HUP INT QUIT TERM
RESP=$(mktemp)
chmod 600 "$RESP"

prepare_netrc() {
  [[ "$TFS_HOST" =~ ^[A-Za-z0-9.-]+$ && -n "$TFS_USER" && -n "$TFS_PASS" && -z "$NETRC" ]] || return 1
  case "$TFS_USER$TFS_PASS" in (*$'\n'*|*$'\r'*) return 1 ;; esac
  check_value_host TFS_PASS "$TFS_HOST" || return 1
  NETRC=$(mktemp)
  chmod 600 "$NETRC"
  printf 'machine %s\nlogin %s\npassword %s\n' "$TFS_HOST" "$TFS_USER" "$TFS_PASS" > "$NETRC"
  unset TFS_PASS
}

prepare_body() {
  [[ -z "$BODY" && -z "$CONTENT_FILE" && -z "$PATH_FILE" ]] || return 1
  BODY=$(mktemp)
  CONTENT_FILE=$(mktemp)
  PATH_FILE=$(mktemp)
  chmod 600 "$BODY" "$CONTENT_FILE" "$PATH_FILE"
}

# Parse only the URL type requested by the caller. Keep the approved host unchanged.
parse_backlog_file_url() {
  local mode=${1:-} url=${2:-} path
  FILE_PATH=""; SHARED_FILE_ID=""
  [[ "${SPACE_HOST:-}" =~ ^[A-Za-z0-9.-]+$ && "$url" == "https://$SPACE_HOST/"* ]] || return 1
  case "$url" in (*[[:space:][:cntrl:]]*|*'"'*|*'\'*) return 1 ;; esac
  path=${url#"https://$SPACE_HOST/"}
  path=${path%%[?#]*}
  case "$mode" in
    direct)
      [[ "$path" =~ ^file/([A-Za-z0-9_-]+)/(.*)$ ]] || return 1
      PROJECT_KEY=${BASH_REMATCH[1]}
      FILE_PATH=${BASH_REMATCH[2]}
      ;;
    alias)
      [[ "$path" =~ ^alias/file/([0-9]+)/?$ ]] || return 1
      SHARED_FILE_ID=${BASH_REMATCH[1]}
      ;;
    *) return 1 ;;
  esac
}

prepare_backlog_url() {
  local path=$1 query=${2:-}
  [[ "$SPACE_HOST" =~ ^[A-Za-z0-9.-]+$ && -n "${APIKEY:-}" && "$APIKEY" != available && -n "$path" ]] || return 1
  case "$path$query$APIKEY" in (*[[:space:]]*|*'"'*|*'\'*) return 1 ;; esac
  check_value_host APIKEY "$SPACE_HOST" || return 1
  if [[ -z "$CURLCFG" ]]; then
    CURLCFG=$(mktemp)
    chmod 600 "$CURLCFG"
  fi
  printf 'url = "https://%s/api/v2/%s?apiKey=%s%s"\n' "$SPACE_HOST" "$path" "$APIKEY" "$query" > "$CURLCFG"
}

# Call only in the approved request shell. A transport failure is always one 000.
request_status() {
  HTTP_CODE=$(curl -q -sS --max-time 30 "$@" -w '%{http_code}') || HTTP_CODE=000
}

prepare_comment_json() {
  prepare_body || return 1
  printf '%s' "$COMMENT_TEXT" > "$CONTENT_FILE" || return 1
  jq -n --rawfile content "$CONTENT_FILE" '{ content: $content }' > "$BODY"
}

backlog_get() {
  prepare_backlog_url "$@" || return 1
  request_status -H "Accept: application/json" --config "$CURLCFG" -o "$RESP"
}

backlog_file_headers() {
  [[ -z "$HEADERS" && "$PROJECT_KEY" =~ ^[A-Za-z0-9_-]+$ && "$SHARED_FILE_ID" =~ ^[0-9]+$ ]] || return 1
  prepare_backlog_url "projects/$PROJECT_KEY/files/$SHARED_FILE_ID" || return 1
  HEADERS=$(mktemp) || return 1
  request_status --config "$CURLCFG" -D "$HEADERS" -o /dev/null
}

backlog_comment() {
  [[ "$ISSUE_KEY" =~ ^[A-Za-z0-9_-]+$ && -n "$CONFIRMED_CONTENT" ]] || return 1
  prepare_backlog_url "issues/$ISSUE_KEY/comments" || return 1
  prepare_body || return 1
  printf '%s' "$CONFIRMED_CONTENT" > "$CONTENT_FILE" || return 1
  request_status -X POST --config "$CURLCFG" --data-urlencode "content@${CONTENT_FILE}" -o "$RESP"
}
