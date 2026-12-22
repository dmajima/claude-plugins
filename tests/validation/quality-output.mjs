// Only synthetic records on stdin. No installations, providers or user configuration.
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'

const scripts = new URL('../../plugins/deep-code-review/references/scripts/', import.meta.url)
function run(name, mode, payload, status = 0) {
  const result = spawnSync(process.execPath, [fileURLToPath(new URL(name, scripts)), mode], {
    input: typeof payload === 'string' ? payload : JSON.stringify(payload), encoding: 'utf8'
  })
  assert.equal(result.status, status, mode + ' unexpected status')
  assert.equal(result.stdout, '')
  if (result.status === 0 || name === owner) assert.equal(result.stderr, '')
  return result.stderr.trim()
}
const check = 'validation/validate-output.mjs'
const owner = 'comments/check-author.mjs'
const env = (body, status) => run(check, 'env', '## env-setup 結果\r\n' + body, status)
env('### 既にインストール済み\n- gh 2.0')
env('### 未インストール\n- jq')
env('### インストール実行\n- gh 成功')
const failed = '### インストール失敗・要対応\r\n- gh 不在\r\n'
env(failed, 1)
env(failed + '### 推奨アクション\n \n### 他の項目\n- dummy', 1)
env(failed + '### 推奨アクション\r\n- 導入手順を再確認')
env('### インストール失敗\n- 要対応', 1)
env('### 既にインストール済み', 1)
env('### 未インストール\n \n### インストール実行\n- gh 成功', 1)
for (const divider of ['# 別の報告', '## 別の報告', '  ## 別の報告']) {
  env(failed + divider + '\n### 推奨アクション\n- 別件', 1)
  env(divider + '\n### 既にインストール済み\n- gh 2.0', 1)
}
env('### 未インストール\n- gh\nAuthorization: Basic ***\nAccountKey=***')

const spec = {expected_behavior_summary: '全件表示', requirements: ['全件'], acceptance_criteria: [], conflicts: []}
const source = {type: 'spec', path: 'docs/specs/order.md', priority: 1}
const description = {type: 'description-section', heading: '## 期待挙動', priority: 2}
const link = {type: 'external-link', url: 'https://example.invalid/', priority: 3}
const validate = (sources_used, status, override) => run(check, 'spec', {...spec, sources_used, ...override}, status)
validate([source, description])
validate([description])
validate([description, {type: 'comment', priority: 5}], 0, {conflicts: ['説明は全件、過去コメントは10件']})
for (const fetch_status of ['success', 'skipped', 'failure']) validate([description, {...link, fetch_status}])
validate([link], 1)
validate([{...source, priority: 2}], 1)
validate([description, source], 1)
validate([{type: 42, priority: 1}], 1)
validate([{type: 'x', priority: false}], 1)
const types = ['spec', 'description-section', 'external-link', 'description-path', 'comment', 'bot-comment', 'commit-message']
const valid = types.map((type, i) => ({type, priority: i + 1, ...(i === 2 && {fetch_status: 'success'})}))
validate(valid)
for (const item of valid) validate([{...item, priority: item.priority === 1 ? 2 : 1}], 1)
validate([{type: 'external-lnk', priority: 3}], 1)
for (const sample of [
  'Basic\t' + 'A'.repeat(8), 'Bearer example', 'github_pat_' + 'Q'.repeat(73),
  ['ey' + 'J12345678', 'eyJabcdefgh', '12345678'].join('.'), 'AIza' + '0'.repeat(35), 'xoxb-' + '0'.repeat(10),
  '-----BEGIN TEST PRIVATE KEY-----', 'AccountKey=example', 'SharedAccessKey=example',
  'https://example.invalid/?sig=example', 'authorization: example'
]) {
  for (const error of [
    env('### 未インストール\n- ' + sample, 1),
    validate([], 1, {expected_behavior_summary: sample})
  ]) assert.ok(error === 'Potential credentials in report', 'expected only a generic warning')
}
validate([null], 1)
for (const row of [{requirements: false}, {acceptance_criteria: [1]}, {conflicts: {}}, {expected_behavior_summary: ' '}])
  validate([], 1, row)
for (const [service, current_user, author, status] of [
  ['github', 'demo', 'DEMO', 0], ['azure', 'A', 'B', 1], ['github', 'demo', '', 2],
  ['ntlm', 'A\\demo', 'demo@a', 0], ['ntlm', 'A\\demo', 'B\\demo', 2]
]) run(owner, service, {current_user, author}, status)
console.log('PASS setup sections, failure actions, source priorities, fetch status, owner guards')
