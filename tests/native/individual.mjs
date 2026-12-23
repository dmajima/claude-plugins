// Install one package per fresh profile. Do not run the other plugins first.
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { readFileSync, realpathSync } from 'node:fs'
import { join, sep } from 'node:path'
import { inventory, profile } from '../wave0/probe.mjs'
import { repo, sandbox } from '../wave0/sandbox.mjs'
import { checkStandalone } from './standalone.mjs'
import { checkHooks, selected } from './selection.mjs'

const [, , host, python, bash] = process.argv
const catalog = checkStandalone(repo, host)
assert.equal(catalog.plugins.length, 15)
const read = path => JSON.parse(readFileSync(path, 'utf8'))
for (const { name } of catalog.plugins) {
  const { cwd, env, home, run } = profile(sandbox('solo-'), host, 'one')
  const id = name + '@' + catalog.name
  const file = '.' + host + '-plugin/plugin.json'
  const original = read(join(repo, 'plugins', name, file))
  run('plugin', 'marketplace', 'add', repo)
  let path
  if (host === 'claude') {
    run('plugin', 'install', id)
    // Some Claude Code releases list built-in extensions even in a brand-new home.
    const entries = JSON.parse(run('plugin', 'list', '--json')).filter(item => !item.id.endsWith('@builtin'))
    assert.deepEqual(entries.map(item => item.id), [id])
    assert.equal(entries[0].enabled, true)
    assert.deepEqual(entries[0].errors ?? [], [])
    path = entries[0].installPath
  } else {
    path = JSON.parse(run('plugin', 'add', id, '--json')).installedPath
    const { skills, hooks } = await inventory(cwd, env)
    assert.deepEqual(skills.errors, [])
    assert.deepEqual(hooks.errors, [])
    const active = skills.skills.filter(item => item.enabled && item.pluginId?.endsWith('@' + catalog.name))
    assert.deepEqual([...new Set(active.map(item => item.pluginId))], [id])
    assert.deepEqual(active.map(item => item.name).sort(), selected(name, original))
    checkHooks(name, original, hooks.hooks.filter(item => item.pluginId === id), path)
  }
  const installed = realpathSync(path)
  assert.ok(installed.startsWith(home + sep))
  assert.deepEqual(read(join(path, file)), original)
  if (name === 'deep-test' && python && bash) {
    execFileSync(process.execPath, [join(repo, 'tests/repair/archive.mjs'), python, installed, bash], {
      cwd, env, stdio: 'inherit', windowsHide: true
    })
  }
  if (name === 'session-usage') {
    execFileSync(process.execPath, [join(repo, 'tests/validation/usage.mjs'), installed], {
      cwd, env, stdio: 'inherit', windowsHide: true
    })
  }
  console.log('PASS solo install', host, name, original.version)
}
