#!/usr/bin/env bash
# Offline URL parsing and legacy invocation checks. No network, interpreter or account access.
set -euo pipefail
cd "$(dirname "$0")/../.."
http=plugins/connector/references/scripts/http/request-files.sh
legacy=plugins/session-usage/skills/usage-report/references/scripts/aggregate/aggregate.sh
for file in "$http" "$legacy" plugins/deep-test/references/scripts/run/archive_evidence.sh; do
  bash -n "$file"
done
(
  source "$http"
  SPACE_HOST=example.backlog.jp
  parse_backlog_file_url direct 'https://example.backlog.jp/file/PROJ/docs/%20test/?page=1#top'
  [[ "$PROJECT_KEY" == PROJ && "$FILE_PATH" == docs/%20test/ && -z "$SHARED_FILE_ID" ]]
  parse_backlog_file_url direct 'https://example.backlog.jp/file/PROJ/'
  [[ -z "$FILE_PATH" ]]
  parse_backlog_file_url alias 'https://example.backlog.jp/alias/file/123?view=1'
  [[ "$SHARED_FILE_ID" == 123 && "$PROJECT_KEY" == PROJ && -z "$FILE_PATH" ]]
  if parse_backlog_file_url alias 'https://example.backlog.jp/alias/file/123extra'; then exit 1; fi
  if parse_backlog_file_url direct 'https://different.invalid/file/PROJ/docs/'; then exit 1; fi
  if parse_backlog_file_url direct $'https://example.backlog.jp/file/PROJ/docs/\nbad'; then exit 1; fi
  if parse_backlog_file_url direct 'https://example.backlog.jp/file/PROJ/"file"'; then exit 1; fi
  [[ "$SPACE_HOST" == example.backlog.jp ]]
  APIKEY=available
  if prepare_backlog_url 'projects' || [[ -n "$CURLCFG" ]]; then exit 1; fi
  APIKEY=fixture-only
  curl() { printf '000'; return 7; }
  backlog_get 'projects'
  [[ "$HTTP_CODE" == 000 ]]
  curl() { printf '201'; }
  ISSUE_KEY=DEMO-1
  CONFIRMED_CONTENT='line one
line two'
  backlog_comment
  [[ "$HTTP_CODE" == 201 && "$(<"$CONTENT_FILE")" == "$CONFIRMED_CONTENT" ]]
)
if VIRTUAL_ENV= bash "$legacy" --help 2>/dev/null; then
  exit 1
else
  [[ "$?" == 2 ]]
fi
echo 'Backlog URL parsing and virtual environment precondition OK'
