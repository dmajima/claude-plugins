import assert from 'node:assert/strict'
import { enabledPlugins, profileFiles } from '../../plugins/maintenance/references/scripts/update/enabled-plugins.mjs'
import { run } from '../../plugins/maintenance/references/scripts/update/codex-update.mjs'
import { mkdirSync, mkdtempSync, realpathSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { spawnSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'

const dir = mkdtempSync(join(realpathSync.native(tmpdir()), 'service-updater-'))
const fixture = join(dir, 'settings.json')
const source = JSON.stringify({
  description: 'quote "{ }" and \\"',
  nested: { enabledPlugins: { 'ignored@fixture': true } },
  enabledPlugins: { 'a@local': true, 'b@local': false, 'c@local': null, 'bad@@id': true },
  env: { SAMPLE: 'dummy-never-print' }, hooks: { command: 'dummy-never-print' }
})
const cli = raw => {
  writeFileSync(fixture, raw)
  const tool = fileURLToPath(new URL('../../plugins/maintenance/references/scripts/update/enabled-plugins.mjs', import.meta.url))
  const result = spawnSync(process.execPath, [tool, fixture], { encoding: 'utf8', windowsHide: true })
  assert.doesNotMatch(result.stderr + result.stdout, /dummy-never-print|command|ignored/)
  return result
}
const safe = cli(source)
assert.equal(safe.status, 0, safe.stderr)
assert.deepEqual(JSON.parse(safe.stdout), { enabled: ['a@local'], disabled: ['b@local', 'c@local'], invalidValues: [], invalid: 1 })
assert.deepEqual(enabledPlugins('{}').enabled, [])
for (const [input, code] of [
  ['{"\\u0065nabledPlugins":{}}', 'unicode-escape'],
  ['{"enabledPlugins":{"sample@t\\u0065st":true}}', 'unicode-escape'],
  ['{"enabledPlugins":{"env":"dummy-never-print"}}', 'forbidden-key'],
  ['{"enabledPlugins":{"a@b":{"command":"dummy-never-print"}}}', 'forbidden-key'],
  ['{"enabledPlugins":{' + '\n'.repeat(499), 'terminator-not-found'],
  ['{"enabledPlugins":{' + '\n'.repeat(4000) + '}}', 'max-rerange-exceeded'],
  ['{"enabledPlugins":{},"enabledPlugins":{}}', 'duplicate-key'],
  ['{"enabledPlugins":{"a@b":false,"a@b":true}}', 'duplicate-key'],
  ['{"enabledPlugins":null}', 'invalid-schema'],
  ['{"enabledPlugins":{},"dummy-never-print":}', 'invalid-json']
]) {
  const err = cli(input)
  assert.equal(err.status, 1)
  assert.equal(err.stdout, '')
  assert.equal(err.stderr.trim(), 'A-Sec/' + code)
}
assert.deepEqual(enabledPlugins('{"enabledPlugins":{' + '\n'.repeat(3999) + '"a@b":true}}').enabled, ['a@b'])
// The same installation ID may have different flags by project and scope.
for (const [project, scope, value, expected] of [
  ['A', 'settings.json', true, 'enabled'],
  ['A', 'settings.local.json', false, 'disabled'],
  ['B', 'settings.json', null, 'disabled'],
  ['B', 'settings.local.json', undefined, 'missing'],
  ['C', 'settings.json', 'dummy-never-print', 'invalidValues']
]) {
  const folder = join(dir, project, '.claude')
  mkdirSync(folder, { recursive: true })
  const path = join(folder, scope)
  writeFileSync(path, JSON.stringify({ enabledPlugins: { 'same@demo': value } }))
  const tool = fileURLToPath(new URL('../../plugins/maintenance/references/scripts/update/enabled-plugins.mjs', import.meta.url))
  const result = spawnSync(process.execPath, [tool, path], { encoding: 'utf8', windowsHide: true })
  assert.equal(result.status, 0, result.stderr)
  assert.doesNotMatch(result.stdout, /dummy-never-print/)
  const flags = JSON.parse(result.stdout)
  const matches = ['enabled', 'disabled', 'invalidValues'].filter(k => flags[k].includes('same@demo'))
  assert.deepEqual(matches, expected === 'missing' ? [] : [expected])
}

const isolated = join(dir, 'isolated')
const usual = join(dir, '.claude')
for (const root of [usual, isolated]) {
  mkdirSync(join(root, 'plugins'), { recursive: true })
  writeFileSync(join(root, 'settings.json'), JSON.stringify({ enabledPlugins: { 'same@demo': root === isolated } }))
}
const profile = config => {
  const tool = fileURLToPath(new URL('../../plugins/maintenance/references/scripts/update/enabled-plugins.mjs', import.meta.url))
  const env = { HOME: dir, USERPROFILE: dir, SystemRoot: process.env.SystemRoot }
  if (config !== undefined) env.CLAUDE_CONFIG_DIR = config
  return spawnSync(process.execPath, [tool, '--user'], { env, encoding: 'utf8', windowsHide: true })
}
assert.deepEqual(JSON.parse(profile(isolated).stdout).enabled, ['same@demo'])
assert.deepEqual(JSON.parse(profile().stdout).disabled, ['same@demo'])
assert.equal(profileFiles(isolated, dir).inventory, join(isolated, 'plugins', 'installed_plugins.json'))
for (const invalid of [join(dir, 'missing'), 'relative']) assert.equal(profile(invalid).status, 1)

const previous = process.env.CODEX_HOME
try {
  process.env.CODEX_HOME = dir
  const project = join(dir, 'fixture')
  mkdirSync(project)
  const calls = []
  const simulated = (...args) => {
    calls.push(args.join(' '))
    if (args[0] === 'marketplace') return { marketplaces: [{ name: 'fixture' }] }
    return { installed: ['a', 'b', 'c'].map(name => ({
      name, marketplaceName: 'fixture', pluginId: name + '@fixture', version: '1',
      installed: name !== 'c', enabled: name !== 'b'
    })) }
  }
  assert.throws(() => run(['--target', 'current-project', '--root', project], simulated))
  assert.equal(calls.length, 0)
  const preview = run(['--target', 'all'], simulated)
  assert.deepEqual(preview.plugins, [{ id: 'a@fixture', version: '1' }])
  assert.deepEqual(preview.skipped, ['b@fixture', 'c@fixture'])
  assert.equal(preview.dryRun, true)
  assert.deepEqual(calls, ['marketplace list', 'list'])
} finally {
  if (previous === undefined) delete process.env.CODEX_HOME
  else process.env.CODEX_HOME = previous
}
console.log('PASS service updater, local parser and simulated inventory')
