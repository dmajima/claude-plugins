import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

const plugin = new URL('../../plugins/project-harness/', import.meta.url)
const reader = fileURLToPath(new URL('references/scripts/hooks/read-state.mjs', plugin))
for (const [host, adapterName, root, entry] of [
  ['claude', 'claude-code', '${CLAUDE_PLUGIN_ROOT}', 'freshness_check.sh'],
  ['codex', 'codex', '${PLUGIN_ROOT}', 'codex_freshness.sh']
]) {
  const manifest = JSON.parse(readFileSync(new URL('.' + host + '-plugin/plugin.json', plugin), 'utf8'))
  assert.equal(manifest.hooks, './adapters/' + adapterName + '.json')
  const adapter = JSON.parse(readFileSync(new URL(manifest.hooks, plugin), 'utf8'))
  assert.equal(adapter.hooks.SessionStart.length, 1)
  const [start] = adapter.hooks.SessionStart
  assert.equal(start.matcher, 'startup|resume')
  assert.equal(start.hooks.length, 1)
  assert.equal(start.hooks[0].command, `bash "${root}/references/scripts/hooks/${entry}"`)
  assert.equal(start.hooks[0].shell, host === 'claude' ? 'bash' : undefined)
  assert.equal(start.hooks[0].timeout, 15)
}
const sha = 'a'.repeat(40)
const state = value => JSON.stringify({last_synced_commit: sha, threshold_commits: value})
function check(input, expected) {
  const r = spawnSync(process.execPath, [reader], {input, encoding: 'utf8', windowsHide: true})
  assert.equal(r.status, expected ? 0 : 1, r.stderr)
  assert.equal(r.stdout, expected ?? '')
  assert.equal(r.stderr, '')
}
for (const n of [1, 30, 999999999]) check('\uFEFF' + state(n), sha + ' ' + n)
for (const n of ['1', -1, 1.5, undefined, 0, null, 1e9, true, [1]]) check(state(n), sha + ' 10')
check(state(1).slice(0, -1))
check('not-json')
check(Buffer.from([255, 0]))
check('{"last_synced_commit":1234567}')
check(JSON.stringify({nested: {last_synced_commit: sha}}))
for (const length of [6, 41]) check(JSON.stringify({last_synced_commit: 'a'.repeat(length)}))
console.log('PASS both adapters, valid state, fallback threshold, invalid JSON and baseline refusal')
