#!/usr/bin/env bash
# Offline checks for the executable examples extracted from Markdown. Uses temporary fixtures only.
set -euo pipefail
cd "$(dirname "$0")/../.."
review=plugins/deep-code-review/references/scripts
skills=plugins/deep-code-review/skills/pr-review/references/scripts
connector=plugins/connector
for file in "$review"/comments/*.mjs "$review"/validation/*.mjs "$skills"/state/*.mjs; do
  node --check "$file"
done
for file in "$connector/references/scripts/http/request-files.sh" "$review/comments/redact.sh" "$review/scope/select-base.sh"; do
  bash -n "$file"
done
(
  source "$connector/references/scripts/http/request-files.sh"
  TFS_HOST=fixture.invalid TFS_USER=sample TFS_PASS=sample
  prepare_netrc
  test -s "$NETRC" && test -z "${TFS_PASS:-}"
  prepare_body
  test -f "$PATH_FILE"
  SPACE_HOST=fixture.invalid APIKEY=sample
  prepare_backlog_url projects '&count=100'
  grep -q 'apiKey=sample&count=100' "$CURLCFG"
  if prepare_backlog_url $'bad\npath'; then exit 1; fi
)
(
  # No repository operation. Select the first available simulated reference.
  git() { [[ "${*: -1}" == refs/remotes/origin/main ]]; }
  [[ "$(source "$review/scope/select-base.sh")" == origin/main ]]
)
redacted=$(printf 'token=sample\n-----BEGIN PRI''VATE KEY-----\nsample\n-----END PRIVATE KEY-----\nok' | bash "$review/comments/redact.sh")
[[ "$redacted" != *sample* && "$redacted" == *ok ]]
cmp "$connector/skills/github/references/scripts/graphql/review-threads.graphql" "$skills/graphql/review-threads.graphql"
grep -q 'pageInfo { hasNextPage endCursor }' "$skills/graphql/review-threads.graphql"
jq -n --arg content '本文' --arg path '//test' --argjson sl 2 --argjson el 5 \
  -f "$connector/skills/azure/references/scripts/comments/thread.jq" |
  jq -e '.comments[0].content == "本文" and .threadContext.filePath == "/test"' >/dev/null
for activity in CREATE CONVERT_TYPE UPDATE_PROPERTY; do
  case "$activity" in
    CREATE) fields=(--arg title '本文' --arg pre '' --arg parentId parent) ;;
    CONVERT_TYPE) fields=() ;;
    UPDATE_PROPERTY) fields=(--arg status chosen --argjson progress 50) ;;
  esac
  jq -n --arg activity "$activity" --arg pid sample --arg wbsId sample --arg nodeId node "${fields[@]}" \
    -f "$connector/skills/projectboard/references/scripts/write/build-node.jq" |
    jq -e --arg activity "$activity" '.activityType == $activity and
      (if $activity == "CREATE" then .addNodes[0].preSiblingId == null and .addNodes[0].data.title == "本文"
       elif $activity == "CONVERT_TYPE" then .updateNodes[0].newFieldValueMap.plannedDuration == 0
       else .updateNodes[0].newFieldValueMap.progress == 50 end)' >/dev/null
done
node --input-type=module <<'JS'
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { mkdirSync, mkdtempSync, readFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { runInNewContext } from 'node:vm'

const scripts = 'plugins/deep-code-review/references/scripts/'
function run(file, args, input = '', status = 0) {
  const proc = spawnSync(process.execPath, [file, ...args], {input, encoding: 'utf8'})
  assert.equal(proc.status, status, proc.stderr)
  return proc.stdout
}
const escape = scripts + 'comments/escape-references.mjs'
const input = '#1 @test [#2](url) `@code`\n~~~\n#3\n~~~'
const safe = run(escape, [], input)
assert.equal(safe, '\\#1 \\@test [#2](url) `@code`\n~~~\n#3\n~~~')
run(escape, ['--check'], safe)
run(escape, ['--check'], input, 1)
run(escape, [], '<img src="fixture">', 1)
const author = scripts + 'comments/check-author.mjs'
run(author, ['github'], '{"current_user":"demo","author":"Demo"}')
run(author, ['github'], '{"current_user":"demo","author":""}', 2)
run(author, ['azure'], '{"current_user":"a@example.invalid","author":"b@example.invalid"}', 1)
run(author, ['ntlm'], JSON.stringify({current_user:'A\\demo', author:'Demo@a'}))
run(author, ['ntlm'], JSON.stringify({current_user:'A\\demo', author:'B\\demo'}), 2)
const check = scripts + 'validation/validate-output.mjs'
run(check, ['env'], '## env-setup 結果\n### 既にインストール済み\n- gh 2.0')
run(check, ['env'], '## env-setup 結果\n### インストール失敗', 1)
const spec = {expected_behavior_summary: 'ok', requirements: [], acceptance_criteria: [], conflicts: [], sources_used: []}
run(check, ['spec'], JSON.stringify(spec))
spec.sources_used.push({type:'external-link',priority:1})
run(check, ['spec'], JSON.stringify(spec), 1)

const root = mkdtempSync(join(tmpdir(), 'review-round-'))
try {
  const task = join(root, '.agent/.local/work/20261214_01_fixture')
  mkdirSync(task, {recursive: true})
  const start = 'plugins/deep-code-review/skills/pr-review/references/scripts/state/start-review.mjs'
  const load = file => JSON.parse(readFileSync(join(task, 'finding-thread-map' + file + '.json'), 'utf8'))
  run(start, [task, '4', 'a'.repeat(40)])
  run(start, [task, '4', 'b'.repeat(40)])
  assert.equal(load('').review_run, 2)
  assert.equal(load('.prev').head_sha, 'a'.repeat(40))
  run(start, [task, '5', 'a'.repeat(40)], '', 1)
  assert.equal(load('').review_run, 2)
} finally { rmSync(root, {recursive: true, force: true}) }
const metrics = readFileSync('plugins/deep-test/skills/test-run-performance/references/scripts/metrics/navigation.js','utf8')
const measure = runInNewContext(metrics, {performance: { getEntriesByType: type => type === 'navigation'
  ? [{requestStart:5, responseEnd:20}] : [] }})
const result = await measure()
assert.equal(result.response_time_ms, 15)
assert.equal(result.largest_contentful_paint_ms, null)
console.log('Offline reference checks passed')
JS
