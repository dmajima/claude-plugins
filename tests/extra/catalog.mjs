import { checkStandalone } from '../native/standalone.mjs'
// Manual CLI smoke test: fresh local profiles with both original catalogues.
import assert from 'node:assert/strict'
import { existsSync, readFileSync, realpathSync } from 'node:fs'
import { join, sep, resolve } from 'node:path'
import { expand, inventory, profile } from '../wave0/probe.mjs'
import { repo, sandbox } from '../wave0/sandbox.mjs'
import { selected, checkHooks } from '../native/selection.mjs'

const { cwd, env, home, run } = profile(sandbox('native-catalog-'), 'codex', 'all')
const read = file => JSON.parse(readFileSync(resolve(repo, file), 'utf8'))
const catalog = checkStandalone(repo, 'codex')
const expected = new Map()
const locations = new Map()
console.log(run('--version'))
run('plugin', 'marketplace', 'add', repo)
for (const { name, source } of catalog.plugins) {
  assert.deepEqual(source, { source: 'local', path: './plugins/' + name })
  const id = name + '@' + catalog.name
  const manifest = read('plugins/' + name + '/.codex-plugin/plugin.json')
  const path = JSON.parse(run('plugin', 'add', id, '--json')).installedPath
  assert.ok(realpathSync(path).startsWith(home + sep))
  locations.set(id, path)
  expected.set(id, selected(name, manifest))
}
const { skills, hooks } = await inventory(cwd, env)
assert.deepEqual(skills.errors, [])
assert.deepEqual(hooks.errors, [])
assert.equal(expected.size, 13)
for (const [id, names] of expected) {
  assert.deepEqual(skills.skills.filter(s => s.pluginId === id && s.enabled).map(s => s.name).sort(), names)
  const name = id.split('@')[0]
  checkHooks(name, read('plugins/' + name + '/.codex-plugin/plugin.json'), hooks.hooks.filter(h => h.pluginId === id), locations.get(id))
}
await expand('codex', cwd, env, [], 'credentials-manager:local-vault',
  ['OS 保管先の明示操作', 'references/scripts/local_vault.py'])
await expand('codex', cwd, env, [], 'project-harness:local-design',
  ['設計書とモックの引き継ぎ', 'references/scripts/local-design.mjs'])
for (const [id, marker] of [
  ['coding:orchestrator-design', '# Orchestrator Design'],
  ['project-harness:harness-update', '# Harness Update'],
  ['meeting-minutes:docx-renderer', '# Docx Renderer'],
  ['credentials-manager:credentials-reader', '# 認証情報の有無を確認する手順'],
  ['project-harness:bridge-mock', '# 画面設計書から HTML モックを生成する'],
  ['project-harness:mock-capture', '# 画面モックを PNG にする']
]) {
  await expand('codex', cwd, env, [], id, [marker])
  console.log('PASS expanded', id)
}
for (const path of [cwd, home]) assert.ok(!existsSync(join(path, '.claude')))
console.log('PASS 13 native plugins,', [...expected.values()].flat().length, 'skills,', hooks.hooks.filter(h => expected.has(h.pluginId)).length, 'native hooks')

// The full Claude catalogue must also work without removing commands or hooks.
const claude = profile(sandbox('native-catalog-'), 'claude', 'all')
const market = checkStandalone(repo, 'claude')
claude.run('plugin', 'marketplace', 'add', repo)
const ids = market.plugins.map(({ name }) => name + '@' + market.name)
for (const id of ids) claude.run('plugin', 'install', id)
const entries = JSON.parse(claude.run('plugin', 'list', '--json')).filter(p => !p.id.endsWith('@builtin'))
assert.deepEqual(entries.map(p => p.id).sort(), ids.sort())
assert.equal(entries.length, 13)
for (const entry of entries) {
  const name = entry.id.split('@')[0]
  assert.ok(entry.enabled)
  assert.deepEqual(entry.errors ?? [], [])
  assert.ok(realpathSync(entry.installPath).startsWith(claude.home + sep))
  const manifest = '.claude-plugin/plugin.json'
  assert.deepEqual(read(join(entry.installPath, manifest)), read(join('plugins', name, manifest)))
}
console.log('PASS 13 original Claude plugins installed together', claude.run('--version'))
