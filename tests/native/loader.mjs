import { checkStandalone } from './standalone.mjs'
// Each profile installs one marketplace. Candidate copies physically omit the other host.
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { cpSync, existsSync, mkdirSync, readFileSync, realpathSync, writeFileSync } from 'node:fs'
import { dirname, join, relative, sep } from 'node:path'
import { expand, inventory, profile } from '../wave0/probe.mjs'
import { repo, sandbox } from '../wave0/sandbox.mjs'
import { selected, checkHooks } from './selection.mjs'

const read = file => JSON.parse(readFileSync(file, 'utf8'))
const manifests = host => '.' + host + '-plugin/plugin.json'
const generator = 'plugins/extension-toolkit/references/scripts/native/scaffold.mjs'

export async function loadPackages(label, packages, host, candidate) {
  const root = sandbox(label + '-')
  const { cwd, env, home, run } = profile(root, host, 'local')
  const isCodex = host === 'codex'
  const base = candidate ? join(root, 'fixture') : repo
  const names = Object.keys(packages)
  // Exercise the existing-rule case in disposable homes only. No user rule should be replaced.
  const rulePaths = [cwd, home].map(dir => join(dir, '.claude/rules/security/credentials-management.md'))
  const rule = '# Local fixture' + '\n'
  if (!isCodex && names.includes('credentials-manager')) {
    for (const file of rulePaths) {
      mkdirSync(dirname(file), { recursive: true })
      writeFileSync(file, rule, { flag: 'wx' })
    }
  }
  if (!isCodex && names.includes('skill-router')) {
    // Disable automatic index builds and hidden runtime downloads in the disposable profile.
    for (const dir of [cwd, home]) {
      const folder = join(dir, '.claude/.local/plugins/skill-router')
      mkdirSync(folder, { recursive: true })
      writeFileSync(join(folder, 'disabled'), '', { flag: 'wx' })
    }
  }
  console.log(run('--version'), candidate ? 'single' : 'coexisting')
  if (candidate) {
    for (const name of names) {
      const src = join(repo, 'plugins', name)
      const omit = isCodex ? ['.claude-plugin', 'commands', join('adapters', 'claude-code.json'), join('adapters', 'claude-commands')] : ['.codex-plugin', join('adapters', 'codex.json')]
      cpSync(src, join(base, 'plugins', name), { recursive: true, filter: file =>
        !omit.includes(relative(src, file)) })
      execFileSync(process.execPath, [join(repo, generator), 'register', '--root', base,
        '--host', host, '--name', name, '--marketplace', 'dmajima', '--apply'], { cwd, env })
    }
  }
  const market = checkStandalone(base, host)
  run('plugin', 'marketplace', 'add', base)
  const installed = {}
  for (const [name, { skill, markers, hooks = 0, sessionStart = false }] of Object.entries(packages)) {
    const id = name + '@' + market.name
    const qualified = name + ':' + skill
    const meta = read(join(repo, 'plugins', name, manifests(host)))
    let path
    if (isCodex) {
      path = JSON.parse(run('plugin', 'add', id, '--json')).installedPath
      const { skills, hooks } = await inventory(cwd, env)
      assert.deepEqual(skills.errors, [])
      assert.deepEqual(hooks.errors, [])
      assert.deepEqual(skills.skills.filter(i => i.enabled && i.pluginId === id).map(i => i.name).sort(), selected(name, meta))
      checkHooks(name, meta, hooks.hooks.filter(i => i.pluginId === id), path)
    } else {
      run('plugin', 'install', id)
      const item = JSON.parse(run('plugin', 'list', '--json')).find(p => p.id === id)
      assert.ok(item?.enabled)
      assert.deepEqual(item.errors ?? [], [])
      path = item.installPath
      const details = run('plugin', 'details', id)
      assert.ok(details.includes(skill) && details.includes(`Hooks (${hooks})`), details.slice(0, 650))
      if (name === 'maintenance') {
        // Claude CLI counts the eight commands with the three skills.
        assert.match(details, /Skills \(11\).*sync-map-list.*update-all/)
      }
      if (name === 'credentials-manager') {
        assert.match(details, /Skills \(4\)/)
        for (const item of ['credentials-reader', 'manage', 'SessionStart', 'PreToolUse', 'UserPromptSubmit']) {
          assert.ok(details.includes(item), item)
        }
      }
      if (name === 'project-harness') {
        // Seven skills and three commands. The hook count is checked above.
        assert.match(details, /Skills \(10\)/)
        assert.doesNotMatch(details, /design-(?:init|mock|pull|push|status)\b|bridge-(?:init|pull|push|status)\b/)
      }
    }
    assert.ok(realpathSync(path).startsWith(home + sep))
    assert.deepEqual(read(join(path, manifests(host))), meta)
    const entry = join('skills', skill, 'SKILL.md')
    assert.deepEqual(readFileSync(join(path, entry)), readFileSync(join(repo, 'plugins', name, entry)))
    const expected = !isCodex && sessionStart ? [''] : []
    if (!isCodex && name === 'credentials-manager') {
      expected[0] = JSON.stringify({ continue: true, suppressOutput: false, hookSpecificOutput: {
        hookEventName: 'SessionStart',
        additionalContext: '[credentials-manager] 認証情報を自動適用しません。ルールは同梱資料を参照し、初回配置は利用者が対象を明示して承認した場合だけ案内してください。'
      } })
    }
    await expand(host, cwd, env, expected, qualified, markers)
    console.log('PASS loaded and expanded', qualified, meta.version)
    installed[name] = path
  }
  assert.ok(!existsSync(join(home, isCodex ? '.claude' : '.codex')))
  if (isCodex) assert.ok(!existsSync(join(cwd, '.claude')))
  if (!isCodex && names.includes('credentials-manager')) {
    for (const file of rulePaths) assert.equal(readFileSync(file, 'utf8'), rule)
  }
  return { cwd, env, installed }
}
