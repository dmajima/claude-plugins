import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { existsSync, mkdirSync, mkdtempSync, readFileSync, unlinkSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { repo } from '../wave0/sandbox.mjs'

const work = join(repo, '.agent/.local/work')
mkdirSync(work, { recursive: true })
const base = mkdtempSync(join(work, 'operations-'))
const id = '12345678-1234-1234-1234-1234567890ab'
const env = { HOME: base, USERPROFILE: base, CLAUDE_CONFIG_DIR: join(base, 'claude'),
  CODEX_HOME: join(base, 'codex'), CLAUDE_CODE_SESSION_ID: id, CODEX_THREAD_ID: id,
  SystemRoot: process.env.SystemRoot, PATH: process.env.PATH }
function test(plugin, script) {
  return (args, fail = false) => {
    const r = spawnSync(process.execPath, [join(repo, 'plugins', plugin, 'references/scripts', script + '.mjs'), ...args],
      { cwd: base, env, timeout: 10000, encoding: 'utf8' })
    assert.equal(r.status, fail ? 1 : 0, r.stderr + r.stdout)
    assert.doesNotMatch(r.stdout + r.stderr, /sensitive-fixture/)
    if (fail) return assert.equal(r.stdout, '')
    return r.stdout.startsWith('{') ? JSON.parse(r.stdout) : r.stdout
  }
}
const usage = test('session-usage', 'usage-report')
const cx = join(env.CODEX_HOME, 'sessions/2026/12/14')
const cc = join(env.CLAUDE_CONFIG_DIR, 'projects/test')
for (const path of [cx, cc]) mkdirSync(path, { recursive: true })
const rows = (...items) => items.map(item => JSON.stringify({ timestamp: '2026-12-14T00:00:00Z', ...item })).join('\n')
const snapshot = (i, c, o) => ({ type: 'event_msg', payload: { type: 'token_count', info: {
  total_token_usage: { input_tokens: i, cached_input_tokens: c, output_tokens: o, reasoning_output_tokens: 1 }
} } })
const rollout = join(cx, 'rollout-test-' + id + '.jsonl')
writeFileSync(rollout, rows({ type: 'session_meta', payload: { id } },
  { type: 'turn_context', payload: { model: 'model-a' } },
  { type: 'event_msg', payload: { type: 'user_message', message: 'sensitive-fixture' } },
  snapshot(12, 5, 4), snapshot(12, 5, 4),
  { type: 'turn_context', payload: { model: 'model-b' } }, snapshot(18, 9, 5)))
writeFileSync(join(cc, id + '.jsonl'), rows({ type: 'custom-title', customTitle: 'sensitive-fixture' },
  { type: 'assistant', sessionId: id, message: { model: 'model-a', content: 'sensitive-fixture',
    usage: { input_tokens: 9, cache_read_input_tokens: 9, output_tokens: 5, server_tool_use: { web_search_requests: 1 } } } }))
for (const host of ['claude', 'codex']) {
  const args = ['--host', host]
  const r = usage([...args, '--json'])
  assert.equal(r.total, 23)
  assert.equal(r.requests, host === 'codex' ? 2 : 1)
  assert.equal(r.search, host === 'claude' ? 1 : 0)
  assert.equal(Object.keys(r.models).length, host === 'codex' ? 2 : 1)
  assert.match(usage([...args, '--session-id', id, '--csv']), /\n9,0,9,5\r?\n$/)
  assert.match(usage(args), /Total  23/)
  usage([...args, '--session-id', '../bad'], true)
  usage([...args, '--copy', '--csv'], true)
}
writeFileSync(rollout, rows(snapshot(9, 4, 2), snapshot(5, 1, 1)))
usage(['--host', 'codex'], true)
console.log('PASS isolated usage, duplicate snapshots, metrics, redaction and malformed IDs')

import { run } from '../../plugins/maintenance/references/scripts/update/codex-update.mjs'
import { sync } from '../../plugins/maintenance/references/scripts/sync/sync-settings.mjs'

const scope = ['--target', 'all', '--marketplace', 'test']
const calls = []
const mock = (...argv) => {
  calls.push(argv.join(' '))
  if (argv[0] === 'marketplace') return { marketplaces: [{ name: 'test' }] }
  const active = { pluginId: 'ok@test', name: 'ok', marketplaceName: 'test', installed: true, enabled: true,
    version: '1.0.0', marketplaceSource: { sourceType: 'local' } }
  if (argv[0] === 'add') return active
  return { installed: [active, { ...active, name: 'off', pluginId: 'off@test', enabled: false }] }
}
const plan = run(scope, mock)
assert.deepEqual(plan.skipped, ['off@test'])
assert.throws(() => run(['--target', 'all', '--marketplace', ''], mock))
assert.throws(() => run([...scope, '--plugin', ''], mock))
assert.ok(calls.every(s => s.includes('list')))
assert.throws(() => run([...scope, '--apply', 'stale'], mock))
assert.deepEqual(run([...scope, '--apply', plan.digest], mock).result.map(r => r.status), ['Local', 'Verified'])
assert.deepEqual(calls.filter(c => c.startsWith('add')), ['add ok@test'])
assert.throws(() => run(['--target', 'current-project', '--root', base], mock))
console.log('PASS Codex native plugin updates, disabled state and scope guards')

const project = join(base, '案件')
const checkout = join(base, 'checkout')
for (const p of [project, checkout]) mkdirSync(p)
for (const host of ['claude', 'codex']) {
  const home = host === 'codex' ? 'CODEX_HOME' : 'CLAUDE_CONFIG_DIR'
  const prior = process.env[home]
  process.env[home] = env[home]
  try {
    const common = ['--host', host, '--scope', 'project', '--project-path', project]
    const mapping = ['sync-map-set', ...common, '--repo', 'https://example.invalid/team/project', '--targets', 'skills']
    const list = () => sync(['sync-map-list', '--host', host]).mappings
    const apply = (args, verify) => sync([...args, '--apply', sync(args, verify).digest], verify)
    assert.equal(sync(mapping).dryRun, true)
    assert.deepEqual(list(), [])
    apply(mapping)
    assert.equal(list().length, 1)
    assert.throws(() => sync(mapping.map(t => t === 'skills' ? 'credentials.json' : t)))
    assert.throws(() => sync(mapping.map(t => t.startsWith('https:') ? 'https://example.invalid/../settings' : t)))
    const remote = join(checkout, host, 'project/skills')
    const local = join(project, host === 'codex' ? '.agents' : '.claude', 'skills')
    mkdirSync(remote, { recursive: true })
    mkdirSync(local, { recursive: true })
    const read = dir => readFileSync(join(dir, 'notes.md'), 'utf8')
    const put = (dir, value) => writeFileSync(join(dir, 'notes.md'), value)
    put(remote, 'new\n')
    put(local, 'old\r\n')
    writeFileSync(join(remote, '.env'), 'sensitive-fixture')
    const verify = (path, m) => {
      assert.equal(path, checkout)
      assert.equal(m.branch, 'main')
    }
    const pull = ['sync-pull', ...common, '--checkout', checkout]
    const before = sync(pull, verify)
    assert.equal(before.changes.length, 1)
    assert.equal(read(local), 'old\r\n')
    put(local, 'edited\r\n')
    assert.throws(() => sync([...pull, '--apply', before.digest], verify))
    const done = apply(pull, verify)
    assert.equal(read(local), 'new\r\n')
    assert.equal(readFileSync(join(env[home], done.backup, done.changes[0].rel), 'utf8'), 'edited\r\n')
    put(local, 'later')
    apply(['sync-push', ...common, '--checkout', checkout], verify)
    assert.equal(read(remote), 'later')
    put(local, 'api_key = "sensitive-' + 'fixture"')
    assert.throws(() => sync(pull, verify))
    if (host === 'codex') {
      apply(mapping.map(t => t === 'skills' ? 'config.toml' : t))
      mkdirSync(join(project, '.codex'))
      writeFileSync(join(project, '.codex/config.toml'), 'trust_level = "trusted"')
      assert.throws(() => sync(pull, verify))
    } else {
      apply(mapping.map(t => t === 'skills' ? 'settings.json' : t))
      const settings = [join(checkout, host, 'project/settings.json'), join(project, '.claude/settings.json')]
      const protectedFields = {
        env: { SAMPLE: 'private-fixture' }, permissions: { allow: [] }, hooks: {},
        mcpServers: {}, extraKnownMarketplaces: {}, customApiKeyResponses: {},
        awsAuthRefresh: 'private-fixture', awsCredentialExport: 'private-fixture',
        enabledPlugins: {}, disabledPlugins: {}, 'h\u043eoks': {}, '\u0435nv': {},
        'h\u03bfoks': {}, 'ｍｃｐＳｅｒｖｅｒｓ': {}, 'permi\u200bssions': {}
      }
      for (const [src, dest, cmd] of [settings.concat('sync-pull'), [...settings].reverse().concat('sync-push')]) {
        const args = [cmd, ...common, '--checkout', checkout, '--strategy', 'merge']
        for (const invalid of ['null', '[]', '"text"', '{}{']) {
          writeFileSync(src, invalid)
          assert.throws(() => sync(args, verify))
        }
        writeFileSync(src, JSON.stringify(protectedFields))
        const empty = apply(args, verify)
        assert.equal(empty.changes.length, 0)
        assert.ok(!existsSync(dest))
        const source = { ...protectedFields, theme: 'dark', 表示名: '例', hooks表示: true, display: { compact: true, ...protectedFields } }
        writeFileSync(src, JSON.stringify(source))
        const preview = sync(args, verify)
        assert.equal(preview.settingsProtection, true)
        assert.equal(preview.changes[0].action, 'add')
        assert.doesNotMatch(JSON.stringify(preview), /private-fixture/)
        assert.ok(!existsSync(dest))
        assert.throws(() => sync([...args, '--apply', 'stale'], verify))
        apply(args, verify)
        const expected = { theme: 'dark', 表示名: '例', hooks表示: true, display: { compact: true } }
        assert.deepEqual(JSON.parse(readFileSync(dest, 'utf8')), expected)
        writeFileSync(dest, '[]')
        assert.throws(() => sync(args, verify))
        const existing = { env: { OLD: 'keep' }, permissions: { deny: [] }, hooks: { Stop: [] }, mcpServers: { local: {} }, 'h\u043eoks': { keep: true }, display: { width: 4 } }
        writeFileSync(dest, '\ufeff' + JSON.stringify(existing))
        const applied = apply(args, verify)
        assert.ok(applied.backup)
        assert.deepEqual(JSON.parse(readFileSync(dest, 'utf8').slice(1)), { ...existing, ...expected, display: { width: 4, compact: true } })
        assert.deepEqual(sync(args, verify).changes, [])
        assert.deepEqual(JSON.parse(readFileSync(src, 'utf8')), source)
        unlinkSync(src)
        unlinkSync(dest)
      }
      assert.throws(() => sync(['sync-map-delete', ...common, '--force']))
      console.log('PASS bidirectional merge protects new and existing settings, rejects invalid JSON and stale approvals')
    }
    apply(['sync-map-delete', ...common])
    assert.deepEqual(list(), [])
  } finally {
    if (prior === undefined) delete process.env[home]
    else process.env[home] = prior
  }
}
console.log('PASS isolated mapping setup/list/delete, bidirectional staging, backup, stale edits and secret refusal')

import { configure } from '../../plugins/maintenance/references/scripts/cleanup/cleanup-config.mjs'
const checkRoot = path => assert.equal(path, project)
const args = ['--root', project]
const change = [...args, '--set-days', '90', '--set-keep-recent', '3']
mkdirSync(join(project, '.agent/.local'), { recursive: true })
const initial = configure([...args, '--show'], checkRoot).policy
const request = configure(change, checkRoot)
assert.deepEqual(initial, configure([...args, '--show'], checkRoot).policy)
assert.equal(configure([...change, '--apply', request.digest], checkRoot).policy.days, 90)
assert.throws(() => configure([...change, '--apply', request.digest], checkRoot))
assert.throws(() => configure([...args, '--set-active-session-minutes', '1'], checkRoot))
const reset = configure([...args, '--reset'], checkRoot)
assert.deepEqual(configure([...args, '--reset', '--apply', reset.digest], checkRoot).policy, initial)
console.log('PASS shared cleanup thresholds, minimum protection, stale previews and reset')
