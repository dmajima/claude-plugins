// The recommendation index of skill-router across the switch from design-bridge to project-harness, on both hosts.
// The old package comes from the last release that had it, the new one from this tree. No CLI, no network and no
// credentials take part. Run: node tests/harness/router-switch.mjs <python of a workspace/.venv>
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { cpSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { delimiter, dirname, join, resolve } from 'node:path'
import { repo, sandbox } from '../wave0/sandbox.mjs'

assert.ok(process.argv[2], 'Give the python of a virtual environment')
const python = resolve(process.argv[2])
assert.ok(existsSync(join(dirname(dirname(python)), 'pyvenv.cfg')))
const legacy = '17dcc322850dc4f901dcdf73b135fb7a6765688b'
const router = join(repo, 'plugins/skill-router')
const bash = process.platform === 'win32' ? 'C:/Program Files/Git/bin/bash.exe' : 'bash'
const root = sandbox('router-switch-')
const put = (path, data) => {
  mkdirSync(dirname(path), { recursive: true })
  writeFileSync(path, typeof data === 'string' ? data : JSON.stringify(data))
}
const read = path => JSON.parse(readFileSync(path, 'utf8'))
const old = join(root, 'old')
mkdirSync(old)
execFileSync('tar', ['-xf', '-'], { cwd: old, input: execFileSync('git', ['archive', legacy, 'plugins/design-bridge'],
  { cwd: repo, maxBuffer: 64 * 1024 * 1024 }) })
const packages = { 'design-bridge': join(old, 'plugins/design-bridge'), 'project-harness': join(repo, 'plugins/project-harness') }
const moved = ['bridge-mock', 'local-design', 'mock-capture']
// Phrases that the descriptions of the moved skills quote.
const prompts = { 'bridge-mock': '設計書からモック生成 画面モックを作成', 'local-design': '画面設計の版を保存 モックの差分を見せて',
  'mock-capture': 'モックを撮影して 撮影環境を削除して' }

for (const host of ['codex', 'claude']) {
  const codex = host === 'codex'
  const home = join(root, host + ' 日本語')
  const config = join(home, '.' + host)
  const env = { PATH: dirname(python) + delimiter + process.env.PATH, VIRTUAL_ENV: dirname(dirname(python)),
    PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8', PYTHONDONTWRITEBYTECODE: '1', HOME: home, USERPROFILE: home,
    TMPDIR: root, TMP: root, TEMP: root, APPDATA: home, LOCALAPPDATA: home, SystemRoot: process.env.SystemRoot, LANG: 'C.UTF-8',
    CODEX_HOME: join(home, '.codex'), CLAUDE_PLUGIN_DATA: join(home, '.claude/.local/plugins/skill-router') }
  mkdirSync(home, { recursive: true })
  const options = { cwd: home, env, encoding: 'utf8', windowsHide: true, timeout: 30000 }
  // What the host records about its installed plugins.
  function install(names) {
    const paths = Object.fromEntries(names.map(name => {
      const version = read(join(packages[name], '.' + host + '-plugin/plugin.json')).version
      const path = join(config, 'plugins/cache/market', name, version)
      if (!existsSync(path)) cpSync(packages[name], path, { recursive: true })
      return [name + '@market', path]
    }))
    if (codex) put(join(config, 'config.toml'), Object.keys(paths).map(id => '[plugins."' + id + '"]\nenabled = true\n').join('\n'))
    else {
      put(join(config, 'settings.json'), { enabledPlugins: Object.fromEntries(Object.keys(paths).map(id => [id, true])) })
      put(join(config, 'plugins/installed_plugins.json'), { plugins: Object.fromEntries(Object.entries(paths).map(([id, path]) => [id, [{ installPath: path }]])) })
    }
    for (const name of Object.keys(packages)) if (!names.includes(name)) rmSync(join(config, 'plugins/cache/market', name), { recursive: true, force: true })
  }
  const adapter = read(join(router, 'adapters', codex ? 'codex.json' : 'claude-code.json'))
  function hook(event, payload = {}) {
    const script = /PLUGIN_ROOT\}\/([^"]+)"$/.exec(adapter.hooks[event][0].hooks[0].command)[1]
    return execFileSync(bash, [join(router, script)], { ...options, input: JSON.stringify(payload) }).trim()
  }
  const recommended = skill => {
    const answer = hook('UserPromptSubmit', { session_id: 'switch', prompt: prompts[skill] })
    return answer && JSON.parse(answer).hookSpecificOutput.additionalContext
  }
  const operation = (...args) => execFileSync(bash, [join(router, 'references/scripts/commands/router.sh'), host, ...args], options).trim()
  const indexed = () => read(join(config, '.local/plugins/skill-router', JSON.parse(operation('router-status')).snapshot)).skills
    .map(skill => skill.qualified_name).sort()
  const names = plugin => moved.map(skill => plugin + ':' + skill)

  // Only the old package: the cached index holds the old names alone, and they are recommended.
  install(['design-bridge'])
  hook('SessionStart')
  assert.deepEqual(indexed(), names('design-bridge'))
  for (const skill of moved) assert.ok(recommended(skill).includes('design-bridge:' + skill), host + ' ' + skill)

  // The packages are switched, and the index is still the old one: the old names are not recommended any more.
  install(['project-harness'])
  assert.deepEqual(indexed(), names('design-bridge'))
  for (const skill of moved) assert.equal(recommended(skill), '', host + ': a removed skill was recommended')

  // The next session rebuilds the index, without a command of the user.
  hook('SessionStart')
  const now = indexed()
  assert.equal(now.length, 7)
  assert.ok(names('project-harness').every(name => now.includes(name)) && !now.some(name => name.startsWith('design-bridge:')))
  for (const skill of moved) {
    const text = recommended(skill)
    assert.ok(text.includes('project-harness:' + skill) && !text.includes('design-bridge:'), host + ' ' + skill + ': ' + text)
  }

  // Both packages side by side: each name stays distinct, and removing the old one leaves the new one alone.
  install(['design-bridge', 'project-harness'])
  operation('router-rebuild')
  assert.equal(indexed().length, 10)
  install(['project-harness'])
  operation('router-rebuild')
  assert.deepEqual(indexed(), now)
  console.log('PASS recommendations across the switch', host)
}
rmSync(root, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 })
