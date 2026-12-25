// Manual offline CLI regression. No user profiles or remote marketplace access.
import { checkStandalone } from './standalone.mjs'
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { cpSync, existsSync, mkdirSync, readFileSync, realpathSync, renameSync } from 'node:fs'
import { join, sep } from 'node:path'
import { expand, inventory, profile } from '../wave0/probe.mjs'
import { repo, sandbox } from '../wave0/sandbox.mjs'

for (const host of ['claude', 'codex']) checkStandalone(repo, host)
const root = sandbox('release-')
const active = join(root, 'source')
const old = join(root, 'old')
const folder = 'plugins/convert-doc'
const market = '.claude-plugin/marketplace.json'
const skill = 'skills/doc-convert-html/SKILL.md'
const legacy = '5c05d9afcf2f8a257787acb389a05ba2884a30d0'
const cc = profile(root, 'claude', 'upgrade')
const cx = profile(root, 'codex', 'independent')
const json = file => JSON.parse(readFileSync(file, 'utf8'))
const name = json(join(repo, market)).name
const id = 'convert-doc@' + name
const cxId = 'convert-doc@' + json(join(repo, '.agents/plugins/marketplace.json')).name
const current = json(join(repo, folder, '.claude-plugin/plugin.json')).version
mkdirSync(active)
const archive = execFileSync('git', ['archive', legacy, market, folder], {
  cwd: repo, env: cc.env, maxBuffer: 64 * 1024 * 1024
})
execFileSync('tar', ['-xf', '-'], { cwd: active, env: cc.env, input: archive })
// Plugins first listed after the legacy release must be absent from its catalogue.
// Name them here explicitly. Every other entry is still compared in full.
const added = ['anaguma', 'investigation']
// Plugins whose skills joined another one since. Their entry is gone, and only the legacy catalogue lists them.
const joined = { 'design-bridge': 'project-harness' }
// Check the retired external allowlist separately, preserving all other registration fields.
function registration(source) {
  const { plugins, allowCrossMarketplaceDependenciesOn, ...catalog } = json(join(source, market))
  assert.deepEqual(allowCrossMarketplaceDependenciesOn,
    source === active ? ['anthropic-agent-skills', 'claude-plugins-official'] : undefined)
  assert.deepEqual(plugins.map(p => p.name).filter(n => added.includes(n)), source === active ? [] : added)
  assert.deepEqual(plugins.map(p => p.name).filter(n => Object.hasOwn(joined, n)), source === active ? Object.keys(joined) : [])
  for (const into of Object.values(joined)) assert.ok(plugins.some(p => p.name === into), into)
  return { ...catalog, plugins: plugins.filter(p => !added.includes(p.name) && !Object.hasOwn(joined, p.name)).map(({ description, ...entry }) => {
    assert.ok(typeof description === 'string' && description.trim())
    if (entry.name === 'credentials-manager') {
      const keyword = source === active ? 'auto-apply' : 'explicit-confirmation'
      assert.equal(entry.keywords.filter(k=>k === keyword).length,1)
      // The catalog no longer advertises automatically applying credentials.
      entry.keywords = entry.keywords.map(k=>k===keyword ? 'explicit-confirmation' : k)
    }
    if (entry.name === 'project-harness') {
      // The screen design skills joined this plugin, and their keywords with them.
      const design = ['design', 'design-bridge', 'screen-design', 'screen-spec', 'mockup', 'screenshot', 'ui']
      assert.ok(design.every(k => entry.keywords.includes(k) === (source !== active)))
      entry.keywords = entry.keywords.filter(k => !design.includes(k))
    }
    return entry
  }) }
}
assert.deepEqual(registration(active), registration(repo))
assert.equal(json(join(repo, market)).plugins.find(p => p.name === 'convert-doc').description,
  json(join(repo, folder, '.claude-plugin/plugin.json')).description)
assert.equal(json(join(active, folder, '.claude-plugin/plugin.json')).version, '5.0.0')
function park(from, to) {
  assert.equal(realpathSync.native(from), from)
  assert.ok(from.startsWith(root + sep) && to.startsWith(root + sep) && !existsSync(to))
  renameSync(from, to)
}
function update() {
  cc.run('plugin', 'marketplace', 'update', name)
  cc.run('plugin', 'update', id)
}
async function check(version) {
  const entries = JSON.parse(cc.run('plugin', 'list', '--json')).filter(p => p.id === id)
  assert.equal(entries.length, 1)
  const [item] = entries
  assert.ok(item.enabled && !item.errors?.length)
  assert.equal(item.version, version)
  assert.ok(realpathSync.native(item.installPath).startsWith(cc.home + sep))
  for (const path of ['.claude-plugin/plugin.json', skill]) {
    assert.deepEqual(readFileSync(join(item.installPath, path)), readFileSync(join(active, folder, path)))
  }
  const markers = version === current ? undefined : ['右スティッキーサイドバー', 'doc-convert-html']
  await expand('claude', cc.cwd, cc.env, [], 'convert-doc:doc-convert-html', markers)
  console.log('PASS installed and expanded', id, version)
}
console.log(cc.run('--version'), cx.run('--version'))
cc.run('plugin', 'marketplace', 'add', active)
cc.run('plugin', 'install', id)
await check('5.0.0')
park(active, old)
for (const path of [market, '.agents/plugins/marketplace.json', folder]) {
  cpSync(join(repo, path), join(active, path), { recursive: true })
}
update()
await check(current)
cx.run('plugin', 'marketplace', 'add', active)
const installed = JSON.parse(cx.run('plugin', 'add', cxId, '--json')).installedPath
assert.ok(realpathSync.native(installed).startsWith(cx.home + sep))
park(active, join(root, 'new'))
park(old, active)
update()
await check('5.0.0')
const { skills, hooks } = await inventory(cx.cwd, cx.env)
assert.equal(skills.skills.filter(s => s.pluginId === cxId && s.enabled).length, 6)
assert.deepEqual(hooks.hooks.filter(h => h.pluginId === cxId), [])
assert.equal(json(join(installed, '.codex-plugin/plugin.json')).version, current)
await expand('codex', cx.cwd, cx.env)
assert.ok(!existsSync(join(cc.home, '.codex')) && !existsSync(join(cx.home, '.claude')))
console.log('PASS Claude local rollback and independent installed Codex copy')
