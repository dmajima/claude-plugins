import { checkStandalone } from '../native/standalone.mjs'
import assert from 'node:assert/strict'
import { cpSync, existsSync, mkdirSync, readFileSync, realpathSync, writeFileSync } from 'node:fs'
import { dirname, join, relative, resolve, sep } from 'node:path'
import { repo, sandbox } from './sandbox.mjs'
import { inventory, expand, profile } from './probe.mjs'
import { convert } from './html.mjs'

// Pass a prepared workspace/.venv interpreter. All installs go to disposable profiles.
const python = resolve(process.argv[2] || '')
assert.match(python, /[\\/]workspace[\\/]\.venv[\\/](Scripts|bin)[\\/]python(\.exe)?$/i)
assert.ok(existsSync(python))
for (const host of ['claude', 'codex']) checkStandalone(repo, host)
const root = sandbox('hosts-')
const folder = 'plugins/convert-doc'
const plugin = join(repo, folder)
const json = path => JSON.parse(readFileSync(path, 'utf8'))
const catalog = { codex: '.agents/plugins/marketplace.json', claude: '.claude-plugin/marketplace.json' }
const hosts = Object.keys(catalog)
const manifest = host => `.${host}-plugin/plugin.json`
const metadata = host => json(join(plugin, manifest(host)))
const version = metadata('codex').version
const markets = Object.fromEntries(hosts.map(h => [h, json(join(repo, catalog[h]))]))
const cx = markets.codex.plugins.filter(p => p.name === 'convert-doc')
const cc = markets.claude.plugins
assert.equal(cc.length, 15)
assert.deepEqual(cx.map(p => p.name), ['convert-doc'])
assert.deepEqual(cx[0].source, { source: 'local', path: './' + folder })
assert.equal(cc.find(p => p.name === 'convert-doc').source, cx[0].source.path)
assert.equal(metadata('codex').skills, './skills/')
for (const h of hosts) {
  const m = metadata(h)
  assert.equal(m.name, 'convert-doc')
  assert.equal(m.version, version)
  assert.equal(m.license, 'MIT')
  assert.equal(m.hooks, undefined)
}
for (const file of ['plugin.json', 'hooks/hooks.json', '.mcp.json', 'mcp.json']) {
  assert.ok(!existsSync(join(plugin, file)), file)
}
const shared = ['skills/doc-convert-html/SKILL.md', 'references/scripts/convert-html/convert.py',
  'skills/doc-convert-html/references/setup.md', 'skills/doc-convert-html/references/procedures.md']
for (const file of shared) {
  const code = readFileSync(join(plugin, file), 'utf8')
  assert.doesNotMatch(code, /CLAUDE_(PLUGIN|SKILL)|\.claude\/|\.codex\/|AskUserQuestion/)
  for (const [, link] of code.matchAll(/\]\(([^)]+)\)/g)) {
    if (!file.endsWith('.md')) continue
    assert.ok(realpathSync(resolve(plugin, dirname(file), link)).startsWith(plugin + sep))
  }
}

function put(path, data) {
  mkdirSync(dirname(path), { recursive: true })
  writeFileSync(path, JSON.stringify(data))
}

// Only the disposable copies use divergent versions and inert test hooks.
const versions = { codex: '8.0.1', claude: '8.0.2', portable: '8.0.3' }
function fixture(mode, only) {
  if (mode === 'actual') return repo
  const base = join(root, mode, only || 'both')
  const dest = join(base, folder)
  const omit = { codex: ['.claude-plugin', 'commands'], claude: ['.codex-plugin'] }[only] || []
  cpSync(plugin, dest, { recursive: true, filter: src => !omit.includes(relative(plugin, src)) })
  function hook(name, path) {
    const marker = { type: 'command', command: `echo WAVE0_${name}` }
    if (process.platform === 'win32' && name !== 'codex') marker.shell = 'powershell'
    put(join(dest, path), { hooks: { SessionStart: [{ hooks: [marker] }] } })
  }
  for (const host of only ? [only] : hosts) {
    put(join(base, catalog[host]), markets[host])
    if (only) continue
    const m = { ...metadata(host), version: versions[host] }
    if (mode === 'explicit' || mode === 'separate') {
      m.hooks = `./adapters/${host}.json`
      hook(host, m.hooks)
    }
    put(join(dest, manifest(host)), m)
  }
  if (mode === 'implicit' || mode === 'explicit') hook('default', 'hooks/hooks.json')
  if (mode === 'portable') {
    put(join(dest, 'plugin.json'), { $schema: 'https://agent-plugins.org/schemas/1.0.0/plugin.schema.json',
      name: 'convert-doc', version: versions.portable, description: 'Manifest selection probe' })
  }
  return base
}

let expectedHash
for (const mode of ['actual', 'solo', 'implicit', 'explicit', 'separate', 'portable']) {
  const both = mode !== 'solo' && fixture(mode)
  for (const host of hosts) {
    const base = both || fixture(mode, host)
    const { cwd, env, home, run } = profile(root, host, mode)
    if (mode === 'actual') console.log(run('--version'))
    const id = 'convert-doc@' + markets[host].name
    const codex = host === 'codex'
    const expected = ['actual', 'solo'].includes(mode) ? version :
      mode === 'portable' && codex ? versions.portable : versions[host]
    run('plugin', 'marketplace', 'add', base)
    let installed
    if (codex) {
      installed = JSON.parse(run('plugin', 'add', id, '--json')).installedPath
      const list = JSON.parse(run('plugin', 'list', '--marketplace', markets[host].name, '--json'))
      assert.deepEqual(list.installed.filter(p => p.enabled).map(p => p.pluginId), [id])
    } else {
      run('plugin', 'install', id)
      const item = JSON.parse(run('plugin', 'list', '--json')).find(p => p.id === id)
      assert.ok(item.enabled)
      installed = item.installPath
    }
    assert.ok(realpathSync(installed).startsWith(home + sep))
    const got = installed.split(sep).at(-1)
    console.log(mode, host, got)
    assert.equal(got, expected)
    if (mode === 'solo') {
      const other = codex ? 'claude' : 'codex'
      assert.ok(!existsSync(join(base, catalog[other])))
      assert.ok(!existsSync(join(installed, manifest(other))))
      if (codex) assert.ok(!existsSync(join(installed, 'commands')))
    }
    if (codex) {
      const { skills, hooks } = await inventory(cwd, env)
      assert.deepEqual(skills.errors, [])
      assert.deepEqual(hooks.errors, [])
      const selected = skills.skills.filter(s => s.enabled && s.pluginId === id)
      const names = selected.map(s => s.name)
      const found = hooks.hooks.filter(h => h.pluginId === id)
      console.log('  skills', names.length, 'hooks', found.map(h => [h.command, h.trustStatus]))
      assert.equal(names.length, 6)
      assert.ok(names.includes('convert-doc:doc-convert-html'))
      const labels = { implicit: ['default'], explicit: ['codex'], separate: ['codex'] }
      assert.deepEqual(found.map(h => h.command), (labels[mode] || []).map(s => 'echo WAVE0_' + s))
      for (const h of found) {
        assert.equal(h.eventName, 'sessionStart')
        assert.equal(h.trustStatus, 'untrusted')
      }
      if (found.length) await expand(host, cwd, env)
    } else {
      const details = run('plugin', 'details', id)
      const count = Number(details.match(/Hooks \((\d+)\)/)?.[1])
      console.log('  hooks', count, details.split('\n').filter(s => s.includes('SessionStart')))
      assert.match(details, /doc-convert-html/)
      if (mode !== 'solo') assert.match(details, /Skills \(13\)/)
      const labels = { implicit: ['WAVE0_default'], explicit: ['WAVE0_claude', 'WAVE0_default'],
        separate: ['WAVE0_claude'] }
      assert.equal(count, labels[mode] ? 1 : 0)
      if (labels[mode]) await expand(host, cwd, env, labels[mode])
    }
    if (mode === 'actual' || mode === 'solo') {
      for (const file of shared) {
        assert.deepEqual(readFileSync(join(installed, file)), readFileSync(join(plugin, file)))
      }
      await expand(host, cwd, env)
      writeFileSync(join(cwd, '.gitignore'), '/.agent/.local/\n', { flag: 'wx' })
      const hash = convert(installed, join(cwd, '.agent/.local/work/20261213_01_convert_html'), python)
      expectedHash ??= hash
      assert.equal(hash, expectedHash)
    }
    assert.ok(!existsSync(join(home, codex ? '.claude' : '.codex')))
  }
}
console.log('PASS host matrix', root)
