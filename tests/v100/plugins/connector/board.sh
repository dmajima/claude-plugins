#!/usr/bin/env bash
# ProjectBoard のスクリプトを、偽の curl で動かす。PATH には、ここで選んだ手元の道具だけを残すので、本物の通信はできない。
#   PB_RUN=<取得回> SCENARIO=<筋書き> bash board.sh <スクリプト> [引数...]
# 要求は、作業ディレクトリの trace に 1 行ずつ残す。想定外の要求には、90 番台の終了コードを返す。
set -eu
umask 022
root="$PWD/workspace/$PB_RUN"
declare -A local_tools
for tool in dirname head tail grep mktemp chmod mkdir rm sed awk jq realpath date cut stat; do
  local_tools[$tool]=$(type -P "$tool")
done
PATH=/nonexistent
for tool in "${!local_tools[@]}"; do hash -p "${local_tools[$tool]}" "$tool"; done

# スクリプトの中から起こす bash にも、同じ境界を引き継ぐ。
bash() ( source "$@" )
# 認証値とセッションのファイルは、本人だけが読める。Windows の Git Bash では、権限の値が意味を持たない。
guarded() { [[ "$OSTYPE" != linux* || "$(stat -c %a "$1")" == 600 ]]; }
curl() {
  local output='' cookie='' method=GET body='' target='' header=''
  [[ "$1" == -q ]] || return 90
  while [[ $# -gt 0 ]]; do
    case "$1" in
      -o) output=$2; shift ;;
      -c) cookie=$2; shift ;;
      -X) method=$2; shift ;;
      --data-binary) body=${2#@}; shift ;;
      --data-urlencode) case "$2" in username@* | password@*) guarded "${2#*@}" || return 98 ;; esac; shift ;;
      -H) if [[ "$2" == @- ]]; then IFS= read -r header; fi; shift ;;
      https://*) target=$1 ;;
    esac
    shift
  done
  [[ "$cookie" == "$root/cookies.txt" ]] || return 91
  guarded "$cookie" || return 98
  case "$target" in
    https://fixture.pm.apps.worksap.com/auth/sign-in)
      if [[ "$method" == GET ]]; then
        [[ ! -s "$cookie" ]] || return 92
        echo 'GET login' >> trace
        printf 'temporary' > "$cookie"
      else
        echo 'POST login' >> trace
        if [[ "$SCENARIO" == bad ]]; then
          printf '/auth/sign-in?error=badCredentials'
        else
          printf 'renewed' > "$cookie"
          printf '/wbs/projects/quick'
        fi
      fi ;;
    https://fixture.pm.apps.worksap.com/wbs/wbs/node/getWbsNodes\?wbsId=abc-123)
      [[ "$output" == "$root/pb_wbsnodes.json" && "$method" == GET ]] || return 93
      echo 'GET tasks' >> trace
      if [[ "$(<"$cookie")" == renewed && "$SCENARIO" == valid ]]; then
        printf '{"displayRoot":{"id":"fresh"}}' > "$output"
        printf 200
      else
        printf '{"error":"expired"}' > "$output"
        printf 401
      fi ;;
    https://fixture.pm.apps.worksap.com/wbs/page/*)
      [[ "$method" == GET && "$(<"$cookie")" == renewed ]] || return 97
      echo "GET ${target#https://fixture.pm.apps.worksap.com}" >> trace
      if [[ "$SCENARIO" == spa ]]; then printf '<!DOCTYPE html><html></html>'; else printf '{"pages":[]}'; fi > "$output"
      printf 200 ;;
    https://fixture.pm.apps.worksap.com/wbs/account/getLoginUserInfo)
      echo 'GET token' >> trace
      printf 'XSRF-TOKEN never-echo\n' > "$cookie"
      printf 403 ;;
    https://fixture.pm.apps.worksap.com/wbs/wbs/node/updateNodeContent)
      [[ "$header" == 'X-XSRF-TOKEN: never-echo' && "$method" == POST ]] || return 94
      [[ "$body" == "$root/pb_body_injected.json" && "$output" == "$root/pb_write_response.json" ]] || return 95
      # ログインの認証値は、書き込みの処理に残さない。
      [[ -z "${PB_EMAIL:-}${PB_PASSWORD:-}" ]] || return 99
      echo "POST ${target##*/}" >> trace
      case "$SCENARIO" in
        write-401|write-403|write-429|write-500)
          printf '{"detail":"never-echo"}' > "$output"
          printf '%s' "${SCENARIO#write-}"
          return 0 ;;
        write-timeout) printf 200; return 28 ;;
        write-spa) printf '<html>never-echo</html>' > "$output"; printf 200; return 0 ;;
        write-invalid) printf 'never-echo' > "$output"; printf 200; return 0 ;;
      esac
      printf '{"result":"accepted"}' > "$output"
      printf 200 ;;
    *) return 96 ;;
  esac
}
if [[ "$SCENARIO" == inject-failure ]]; then
  jq() {
    if [[ "$1" == -e && "$2" == --arg ]]; then return 1; fi
    command jq "$@"
  }
fi
script=$1
shift
source "$script" "$root" "$@"
