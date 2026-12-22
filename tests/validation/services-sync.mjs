// No Git commands or user settings. Inject a checkout verifier for synthetic trees.
import assert from 'node:assert/strict'
import { sync } from '../../plugins/maintenance/references/scripts/sync/sync-settings.mjs'
import { existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, symlinkSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { tmpdir } from 'node:os'

const root = mkdtempSync(join(realpathSync.native(tmpdir()), 'service-sync-'))
const read = p => readFileSync(p, 'utf8')
function put(p, content) {
  mkdirSync(join(p, '..'), { recursive: true })
  writeFileSync(p, content)
}
const repo = 'https://example.invalid/sample/settings'
const prior = { CODEX_HOME: process.env.CODEX_HOME, CLAUDE_CONFIG_DIR: process.env.CLAUDE_CONFIG_DIR }
try {
  for (const host of ['claude', 'codex']) {
    const home = join(root, host)
    const project = join(root, host + '-project')
    const checkout = join(root, host + '-stage')
    for (const p of [home, project, checkout]) mkdirSync(p)
    process.env[host === 'codex' ? 'CODEX_HOME' : 'CLAUDE_CONFIG_DIR'] = home
    const prefix = host === 'claude' ? '.claude/' : '.agents/'
    const remote = join(checkout, host, 'project')
    const config = host === 'claude' ? 'settings.json' : 'config.toml'
    const state = join(home, '.local/plugins/maintenance/portable-mappings.json')
    const file = join(project, prefix, 'skills/sample/SKILL.md')
    const source = join(remote, 'skills/sample/SKILL.md')
    const opts = ['--host', host]
    const scope = [...opts, '--scope', 'project', '--project-path', project]
    const map = ['sync-map-set', ...scope, '--repo', repo, '--targets', 'skills,' + config]
    const pull = ['sync-pull', ...scope, '--checkout', checkout]
    const push = ['sync-push', ...pull.slice(1)]
    const verify = (path, m) => { assert.equal(path, checkout); assert.equal(m.repo, repo) }
    const run = args => sync(args, verify)
    const apply = args => run([...args, '--apply', run(args).digest])
    assert.throws(() => run(pull))
    for (const value of ['https://name@example.invalid/sample/settings', '--help']) {
      assert.throws(() => run(map.map(x => x === repo ? value : x)))
    }
    assert.throws(() => run([...map, '--branch', 'topic..next']))
    assert.equal(run(map).branch, 'main')
    assert.ok(!existsSync(state))
    apply(map)
    apply(['sync-map-set', ...opts, '--scope', 'global', '--repo', repo])
    assert.equal(run(['sync-map-list', ...opts]).mappings.length, 2)
    assert.equal(run(['sync-map-list', ...scope]).branch, 'main')
    const saved = read(state)
    put(state, saved.replace('main', 'topic..next'))
    let verified = false
    assert.throws(() => sync(pull, () => { verified = true }))
    assert.equal(verified, false)
    put(state, saved)
    put(source, 'new')
    put(join(remote, 'skills/credentials.json'), 'dummy-never-print')
    const preview = run([...pull, '--dry-run'])
    assert.equal(preview.dryRun, true)
    assert.deepEqual(preview.changes, [{ rel: prefix + 'skills/sample/SKILL.md', action: 'add' }])
    assert.doesNotMatch(JSON.stringify(preview), /dummy-never-print/)
    assert.equal(existsSync(file), false)
    for (const flag of ['--yes', '--no-backup']) assert.throws(() => run([...pull, flag]))
    put(file, 'old\r\n')
    put(join(remote, 'skills/more.md'), 'extra')
    const selected = [...pull, '--select', preview.changes[0].rel]
    assert.notEqual(run(selected).digest, run(pull).digest)
    assert.equal(run(selected).changes.length, 1)
    assert.deepEqual(apply([...pull, '--strategy', 'skip']).changes.map(c => c.action), ['add'])
    assert.equal(read(file), 'old\r\n')
    const stale = run(pull)
    put(file, 'concurrent')
    assert.throws(() => run([...pull, '--apply', stale.digest]))
    assert.equal(read(file), 'concurrent')
    const result = apply([...pull, '--strategy', 'overwrite'])
    assert.equal(result.dryRun, false)
    assert.equal(read(join(home, result.backup, result.changes[0].rel)), 'concurrent')
    assert.equal(read(file), 'new')
    const extra = join(project, prefix, 'skills/to-remove.md')
    put(extra, 'to-remove')
    const pruned = apply([...pull, '--prune'])
    assert.deepEqual(pruned.changes.map(c => c.action), ['delete'])
    assert.equal(read(join(home, pruned.backup, pruned.changes[0].rel)), 'to-remove')
    assert.ok(!existsSync(extra))
    put(file, 'outgoing')
    assert.equal(run(push).changes.length, 1)
    assert.equal(read(source), 'new')
    apply(push)
    assert.equal(read(source), 'outgoing')
    const src = join(remote, config), dst = join(project, '.' + host, config)
    const merge = [...pull, '--strategy', 'merge']
    put(dst, host === 'codex' ? 'mode = "local"' : '{"hooks":["before"],"ui":{"x":1}}')
    assert.throws(() => run([...pull, '--prune']))
    if (host === 'codex') {
      put(src, 'mode = "remote"')
      assert.throws(() => run(merge))
      assert.equal(read(dst), 'mode = "local"')
    } else {
      put(src, JSON.stringify({ hooks: ['blocked'], hоoks: 'blocked', mcpServers: 'blocked',
        permissions: 'blocked', extraKnownMarketplaces: 'blocked', env: 'blocked',
        theme: 'day', ui: { y: 2 }, hooks表示: '表示' }))
      assert.doesNotMatch(JSON.stringify(run(merge)), /blocked/)
      assert.equal(apply(merge).settingsProtection, true)
      assert.deepEqual(JSON.parse(read(dst)), { hooks: ['before'], ui: { x: 1, y: 2 }, theme: 'day', hooks表示: '表示' })
      put(join(checkout, host, 'global', config), '{"hooks":["blocked"]}')
      const empty = run(['sync-pull', ...opts, '--scope', 'global', '--checkout', checkout, '--strategy', 'merge'])
      assert.equal(empty.settingsProtection, true)
      assert.deepEqual(empty.changes, [])
      assert.equal(existsSync(join(home, config)), false)
    }
    const output = join(root, host + '-outside')
    mkdirSync(output)
    const link = host === 'codex' ? join(remote, 'skills/link') : join(project, prefix, 'skills/link')
    symlinkSync(output, link, 'junction')
    for (const action of [pull, push]) assert.throws(() => run(action))
    apply(['sync-map-delete', ...scope])
    assert.deepEqual(run(['sync-map-list', ...opts]).mappings.map(m => m.scope), ['global'])
    assert.equal(read(file), 'outgoing')
    const global = ['sync-pull', ...opts, '--scope', 'global', '--checkout', checkout]
    put(join(checkout, host, 'global', 'rules/rule.md'), 'rule')
    put(join(home, 'rules/rule.md'), 'before')
    const before = run(global)
    const backup = join(home, '.local/plugins/maintenance/backup')
    // Simulate a blocked backup by using an independent synthetic host root.
    const isolated = join(root, host + '-failure')
    put(join(isolated, '.local/plugins/maintenance/portable-mappings.json'), read(state))
    process.env[host === 'codex' ? 'CODEX_HOME' : 'CLAUDE_CONFIG_DIR'] = isolated
    put(join(isolated, 'rules/rule.md'), 'before')
    const isolatedPreview = run(global)
    assert.notEqual(before.digest, isolatedPreview.digest)
    assert.ok(existsSync(backup))
    symlinkSync(output, join(isolated, '.local/plugins/maintenance/backup'), 'junction')
    assert.throws(() => run([...global, '--apply', isolatedPreview.digest]))
    assert.equal(read(join(isolated, 'rules/rule.md')), 'before')
    assert.equal(existsSync(join(output, 'rules/rule.md')), false)
  }
} finally {
  for (const [key, value] of Object.entries(prior)) {
    if (value === undefined) delete process.env[key]
    else process.env[key] = value
  }
}
console.log('PASS service sync, both host mappings, previews, backup, merge, filter, stale state and links')
