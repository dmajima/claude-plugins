#!/usr/bin/env bash
# Inspect the local curl configuration; never execute it.
set -eu
export TMPDIR="$PWD"
SPACE_HOST=example.backlog.jp
APIKEY=never-echo
source "$1"
case "$2" in
  request)
    prepare_backlog_url "$3" "$4"
    ;;
  direct|alias)
    if parse_backlog_file_url "$2" "https://different.invalid/$3"; then exit 1; fi
    parse_backlog_file_url "$2" "https://$SPACE_HOST/$3"
    if [[ "$2" == alias ]]; then
      prepare_backlog_url "projects/PROJ/files/$SHARED_FILE_ID"
    else
      printf '%s\n' "$FILE_PATH"
      prepare_backlog_url "projects/$PROJECT_KEY/files/metadata/${FILE_PATH%/*}/" '&count=100'
    fi
    ;;
  *) exit 1 ;;
esac
line=$(<"$CURLCFG")
[[ "$line" == *"?apiKey=$APIKEY"* ]]
printf '%s\n' "${line/$APIKEY/<redacted>}"
