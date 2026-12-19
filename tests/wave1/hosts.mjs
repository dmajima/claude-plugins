import { checkStandalone } from '../native/standalone.mjs'
// Offline model boundary, real host loaders and real installed generator.
import { selected, checkHooks } from '../native/selection.mjs'
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { cpSync, existsSync, mkdirSync, readFileSync, realpathSync } from 'node:fs'
import { join, sep } from 'node:path'
import { expand, inventory, profile } from '../wave0/probe.mjs'
import { repo, sandbox } from '../wave0/sandbox.mjs'

const root = sandbox('toolkit-')
const plugin = 'plugins/extension-toolkit'
const source = join(repo, plugin)
const native = 'references/scripts/native'
const candidate = process.argv.includes('--candidate')
function build(path, target, env, ...args) {
  const options = { cwd: target, env, encoding: 'utf8' }
  return execFileSync(process.execPath, [join(path, native, 'scaffold.mjs'), ...args,
    '--root', target, '--apply'], options)
}
for (const host of ['codex', 'claude']) {
  const codex = host === 'codex'
  const { cwd, env, home, run } = profile(root, host, 'test')
  console.log(run('--version'))
  let base = repo
  if (candidate) {
    base = join(root, host, 'candidate')
    const omit = codex ? ['.claude-plugin', 'commands', join('adapters', 'claude-code.json'), join('adapters', 'claude-commands')] : ['.codex-plugin', join('adapters', 'codex.json')]
    cpSync(source, join(base, plugin), { recursive: true, filter: file =>
      !omit.some(name => join(source, name) === file) })
    build(source, base, env, 'register', '--name', 'extension-toolkit', '--marketplace', 'dmajima', '--host', host)
  }
  async function install(dir, market, name, skill, markers, hooks) {
    const id = `${name}@${market}-${host}-plugins`
    const sourceManifest = JSON.parse(readFileSync(join(dir, 'plugins', name, '.' + host + '-plugin/plugin.json')))
    checkStandalone(dir, host)
    run('plugin', 'marketplace', 'add', dir)
    let path
    if (codex) {
      path = JSON.parse(run('plugin', 'add', id, '--json')).installedPath
      const { skills, hooks } = await inventory(cwd, env)
      assert.deepEqual(skills.errors, [])
      assert.deepEqual(hooks.errors, [])
      const meta = JSON.parse(readFileSync(join(path, '.codex-plugin/plugin.json')))
      const active = skills.skills.filter(s => s.enabled && s.pluginId === id).map(s => s.name).sort()
      assert.deepEqual(active, name === 'extension-toolkit' ? selected(name, meta) : [skill])
      checkHooks(name, meta, hooks.hooks.filter(h => h.pluginId === id), path)
    } else {
      run('plugin', 'install', id)
      const item = JSON.parse(run('plugin', 'list', '--json')).find(p => p.id === id)
      assert.ok(item?.enabled)
      assert.deepEqual(item.errors ?? [], [])
      path = item.installPath
      const details = run('plugin', 'details', id)
      assert.ok(details.includes(skill.split(':')[1]))
      assert.ok(details.includes(`Hooks (${hooks})`), details.slice(0, 550))
      if (name === 'extension-toolkit') assert.match(details, /PreToolUse.*Stop/s)
    }
    assert.ok(realpathSync(path).startsWith(home + sep))
    assert.deepEqual(JSON.parse(readFileSync(join(path, '.' + host + '-plugin/plugin.json'))), sourceManifest)
    await expand(host, cwd, env, [], skill, markers)
    if (name === 'extension-toolkit') {
      await expand(host, cwd, env, [], 'extension-toolkit:skill-toolkit', ['references/authoring.md', 'add-skill', 'references/external-dependencies.md'])
    }
    console.log('PASS install, inventory and explicit invocation', skill)
    return path
  }
  const toolkit = await install(base, 'dmajima', 'extension-toolkit', 'extension-toolkit:native-toolkit',
    ['共通の生成手順', 'scaffold.mjs', 'references/native.md'], 2)
  for (const file of ['skills/native-toolkit/SKILL.md', 'references/native.md', native + '/scaffold.mjs']) {
    assert.deepEqual(readFileSync(join(toolkit, file)), readFileSync(join(source, file)))
  }

  const sample = join(cwd, '試験 repo')
  mkdirSync(sample)
  const args = ['create', '--name', 'demo', '--skill', 'inspect', '--author', 'Example', '--description', '仕様を確認する']
  build(toolkit, sample, env, ...args)
  assert.match(build(toolkit, sample, env, ...args), /No changes/)
  build(toolkit, sample, env, 'register', '--name', 'demo', '--host', 'both', '--marketplace', 'example')
  execFileSync(process.execPath, [join(toolkit, native, 'check.mjs'), '--root', sample], { cwd, env })
  await install(sample, 'example', 'demo', 'demo:inspect', ['共通手順', '完了条件に照らして'], 0)
  assert.ok(!existsSync(join(home, codex ? '.claude' : '.codex')))
}
console.log('PASS toolkit', candidate ? 'one host at a time' : 'both catalogues', '(no dependency fixtures)')
