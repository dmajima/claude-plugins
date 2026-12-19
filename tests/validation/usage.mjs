// The copy transport is replaced before loading the CLI. The child process
// has no permission to spawn an executable, even if the mock is removed.
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { mkdirSync, realpathSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { pathToFileURL } from 'node:url'
import { repo, sandbox } from '../wave0/sandbox.mjs'

const home = sandbox('usage-evals-')
const id = 'abcd1234-1111-2222-3333-444444444444'
const plugin = process.argv[2] ? resolve(process.argv[2]) : join(repo, 'plugins/session-usage')
const script = join(plugin, 'references/scripts/usage-report.mjs')
assert.equal(realpathSync(script), script)
const codex = join(home, 'sessions/2026/12/14/rollout-test-' + id + '.jsonl')
const claude = join(home, 'projects/sample/' + id + '.jsonl')
const mock = `
import child from 'node:child_process'
import { syncBuiltinESMExports } from 'node:module'
import assert from 'node:assert/strict'
let writes = 0
child.spawnSync = (cmd, args, opts) => {
  const summary = opts.input.toString(process.platform === 'win32' ? 'utf16le' : 'utf8')
  assert.ok(summary.includes('${id}'))
  assert.match(summary, /Total  41/)
  assert.doesNotMatch(summary, /PRIVATE|図書室/)
  writes++
  return {status: 0}
}
syncBuiltinESMExports()
process.argv = ['node', 'fixture', '--host', 'claude', '--session-id', '${id}', '--copy']
await import(${JSON.stringify(pathToFileURL(script).href)})
assert.equal(writes, 1)
`
const loader = join(home, 'mock.mjs')
writeFileSync(loader, mock)
const env = { HOME: home, USERPROFILE: home, SystemRoot: process.env.SystemRoot, CODEX_HOME: home, CLAUDE_CONFIG_DIR: home }
const run = (host, mode = '--json', ok = true) => {
  const args = mode === '--copy' ? [loader] :
    [script, '--host', host, ...(mode === 'no-id' ? [] : ['--session-id', id, ...[mode].flat()])]
  const r = spawnSync(process.execPath, ['--permission', '--allow-fs-read=' + home, '--allow-fs-read=' + script, ...args],
    { cwd: home, env, windowsHide: true, encoding: 'utf8', timeout: 10000 })
  assert.equal(r.status, ok ? 0 : 1, r.stderr)
  assert.doesNotMatch(r.stdout + r.stderr, /PRIVATE/)
  assert.doesNotMatch(r.stderr, /図書室/)
  if (!ok || ![mode].flat().includes('--show-title')) assert.doesNotMatch(r.stdout, /図書室/)
  if (!ok) {
    assert.match(r.stderr, /Cannot report/)
    assert.equal(r.stdout, '')
    return
  }
  return mode === '--json' ? JSON.parse(r.stdout) : r.stdout.trim()
}
const save = (file, ...items) => {
  mkdirSync(dirname(file), { recursive: true })
  writeFileSync(file, items.map(row => JSON.stringify({timestamp: '2026-12-14T10:00:00Z', ...row})).join('\n'))
}
const snapshot = (input_tokens, cached_input_tokens, output_tokens, reasoning_output_tokens = 0) => ({
  type: 'event_msg', payload: {type: 'token_count', info: {total_token_usage:
    {input_tokens, cached_input_tokens, output_tokens, reasoning_output_tokens}}}
})
save(claude, {type:'custom-title', customTitle:'図書室'}, {type:'ai-title', aiTitle:'PRIVATE-AUTO'},
  {type:'assistant', sessionId:id, message:{
  content:'PRIVATE', usage:{input_tokens:20,cache_creation_input_tokens:3,cache_read_input_tokens:7,output_tokens:11}}})
const usage = run('claude')
assert.equal(usage.total, 41)
assert.ok(!Object.hasOwn(usage, 'title'))
const report = run('claude', []).split(/\r?\n/)
assert.equal(report[1], id)
assert.deepEqual(run('claude', '--show-title').split(/\r?\n/), [report[0], '図書室', ...report.slice(1)])
assert.deepEqual(JSON.parse(run('claude', ['--json', '--show-title'])), {...usage, title:'図書室'})
assert.equal(run('claude', ['--csv', '--show-title']).replaceAll('\r',''),
  'input_uncached,cache_write,cache_read,output\n20,3,7,11')
run('claude', ['--host', 'claude'], false)
run('claude', ['--session-id', id], false)
assert.equal(run('claude', '--copy'), 'Copied')
const snap = snapshot(100, 40, 20, 5)
save(codex, snap, snap)
const data = run('codex')
assert.deepEqual(JSON.parse(run('codex', ['--json', '--show-title'])), data)
assert.deepEqual([data.input_uncached, data.cache_write, data.cache_read, data.output, data.total, data.requests],
  [60, 0, 40, 20, 120, 1])
for (const host of ['claude','codex']) run(host, 'no-id', false)
save(codex, snapshot(12, 2, 4))
assert.equal(run('codex', '--csv').replaceAll('\r',''), 'input_uncached,cache_write,cache_read,output\n10,0,2,4')
save(codex, snapshot(12, 2, 5))
assert.equal(run('codex').output, 5)
save(codex, snapshot(12, 2, 5), snapshot(12, 2, 7))
assert.equal(run('codex').output, 7)
save(codex, snapshot(10, 0, 2), snapshot(9, 0, 3))
run('codex', '--json', false)
console.log('PASS synthetic usage-report 01,02,03,05,06,07,08,09 including opt-in title, anonymous CSV and memory-only clipboard')
