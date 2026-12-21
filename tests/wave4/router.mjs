import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { mkdirSync, readFileSync, readdirSync, symlinkSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { repo, sandbox } from '../wave0/sandbox.mjs'

const plugin = process.argv[2] && process.argv[2] !== '--links'
  ? resolve(process.argv[2]) : join(repo, 'plugins/skill-router')
const script = join(plugin, 'references/scripts/suggest.mjs')
const temp = sandbox('recommend-')
const read = path => JSON.parse(readFileSync(join(repo, 'plugins/skill-router', path), 'utf8'))
const manifest = read('.claude-plugin/plugin.json')
assert.equal(manifest.hooks, './adapters/claude-code.json')
assert.equal(manifest.commands, './adapters/claude-commands/')
assert.equal(readdirSync(join(repo, 'plugins/skill-router', manifest.commands)).length, 4)
assert.deepEqual(Object.keys(read(manifest.hooks).hooks), ['SessionStart', 'UserPromptSubmit'])
assert.equal(read('.codex-plugin/plugin.json').skills, './skills/')

for (const host of ['codex', 'claude']) {
  const codex = host === 'codex'
  const root = join(temp, '検索 repo ' + host)
  function put(file, data) {
    const path = join(root, file)
    mkdirSync(dirname(path), { recursive: true })
    writeFileSync(path, typeof data === 'string' ? data : JSON.stringify(data))
  }
  function run(input, ok = true, ...args) {
    const result = spawnSync(process.execPath, [script, '--root', root, '--host', host, ...args], {
      cwd: root, encoding: 'utf8', input, env: { HOME: temp, USERPROFILE: temp, SystemRoot: process.env.SystemRoot }
    })
    assert.equal(result.status, ok ? 0 : 1, result.stderr)
    assert.doesNotMatch(result.stdout + result.stderr, /fixture-secret|議事録|read this file/)
    if (ok) return JSON.parse(result.stdout).candidates
    assert.equal(result.stdout, '')
  }
  const catalog = codex ? '.agents/plugins/marketplace.json' : '.claude-plugin/marketplace.json'
  const entry = name => ({ name, source: codex ? { source: 'local', path: './plugins/' + name } : './plugins/' + name })
  const entries = ['alpha', 'beta'].map(entry)
  put(catalog, { plugins: entries })
  for (const id of ['alpha', 'beta', 'private']) {
    const base = 'plugins/' + id
    put(base + '/.' + host + '-plugin/plugin.json', { name: id, ...(codex && { skills: './skills/compose/' }) })
    const description = id === 'beta' ? '議事録' : '議事録 Markdown fixture-secret'
    put(base + '/skills/compose/SKILL.md', `---\nname: compose\ndescription: |\n  ${description}\n---\nread this file`)
    if (codex) put(base + '/skills/other/SKILL.md', 'broken and not selected')
  }
  const before = readdirSync(temp, { recursive: true }).sort()
  assert.deepEqual(run('議事録 ｍＡＲＫＤＯＷＮ markdown\n'), [
    { id: 'alpha:compose', byName: 0, byDescription: 2 },
    { id: 'beta:compose', byName: 0, byDescription: 1 }
  ])
  assert.deepEqual(run('beta'), [{ id: 'beta:compose', byName: 1, byDescription: 0 }])
  assert.deepEqual(run('未掲載'), [])
  for (const query of ['', 'fixture-secret\nx', 'a'.repeat(520), 'aaa bbb ccc ddd eee fff ggg']) run(query, false)
  run('議事録', false, '--execute')
  assert.deepEqual(readdirSync(temp, { recursive: true }).sort(), before)
  put('.agent/references/commands.md', [
    '| `/alpha:manual-select` | `$alpha:compose --sample` |',
    '| `/private:manual-select` | `$private:compose` |',
    '| `/alpha:unlisted` | `$alpha:other` |'
  ].join('\n'))
  put('plugins/alpha/skills/compose/SKILL.md',
    '---\nname: compose\ndescription: "Use when writing. SKIP if excluded."\ntrigger:\n  - "短縮操作"\n---\n')
  assert.deepEqual(run('manual-select'), [{ id: 'alpha:compose', byName: 0, byDescription: 0, byAlias: 1 }])
  assert.deepEqual(run('unlisted'), [])
  assert.deepEqual(run('excluded'), [])
  assert.deepEqual(run('短縮操作'), [{ id: 'alpha:compose', byName: 0, byDescription: 1 }])
  put('docs/commands.md', '| `/beta:manual-select` | `$beta:compose` |\n')
  assert.deepEqual(run('manual-select'), [{ id: 'beta:compose', byName: 0, byDescription: 0, byAlias: 1 }])
  put('docs/commands.md', '| `/alpha:manual-select` | `$beta:compose` |\n')
  run('manual-select', false)
  put('docs/commands.md', '')
  assert.deepEqual(run('manual-select'), [])
  for (const invalid of [[...entries, entries[0]], [entry('../other')], [{ ...entry('alpha'), source: '../other' }]]) {
    put(catalog, { plugins: invalid })
    run('議事録', false)
  }
  if (process.argv.includes('--links')) {
    put(catalog, { plugins: [entry('outside')] })
    // Keep the link outside the catalogue without a cycle in the next host's directory listing.
    const outside = join(temp, 'external-' + host)
    mkdirSync(outside)
    symlinkSync(outside, join(root, 'plugins/outside'), 'junction')
    run('議事録', false)
  }
  console.log('PASS manual suggestions, host-local inputs, scope and output limits', host)
}
