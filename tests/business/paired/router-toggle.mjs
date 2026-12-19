// node tests/business/paired/router-toggle.mjs <absolute Bash path>
import assert from 'node:assert/strict'
import { existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs'
import { isAbsolute, join } from 'node:path'
import { tmpdir } from 'node:os'
import { fileURLToPath } from 'node:url'
import { capture } from '../process.mjs'

const bash = process.argv[2]
assert.ok(bash && isAbsolute(bash), 'Pass an absolute Bash path')
const router = fileURLToPath(new URL(
  '../../../plugins/skill-router/references/scripts/commands/router.sh', import.meta.url)).replaceAll('\\', '/')
const root = mkdtempSync(join(realpathSync.native(tmpdir()), 'router toggle-'))
const env = { PATH: process.env.PATH, SystemRoot: process.env.SystemRoot, HOME: root, USERPROFILE: root,
  TMP: root, TEMP: root, TMPDIR: root, LANG: 'C.UTF-8', GIT_CONFIG_NOSYSTEM: '1' }
function run(cwd, bin, args, overrides = {}, status = 0) {
  const p = capture(bin, args, { cwd, env: { ...env, ...overrides }, windowsHide: true, timeout: 15000 })
  if (p.error) throw p.error
  assert.equal(p.status, status, p.stderr || p.stdout)
  if (status) {
    assert.doesNotMatch(p.stdout, /toggled/)
    assert.match(p.stderr, /toggle failed/)
  }
  return p.stdout.trim()
}
try {
  for (const host of ['claude', 'codex']) {
    const cwd = join(root, host + ' project')
    const home = join(cwd, '.' + host)
    const base = join(home, '.local/plugins/skill-router')
    const flag = join(base, 'disabled')
    const privateData = join(root, host + ' data')
    const overrides = { CODEX_HOME: home, CLAUDE_PROJECT_DIR: cwd }
    const toggle = (action, status, extra) => run(cwd, bash,
      ['--noprofile', '--norc', router, host, 'router-toggle', action], { ...overrides, ...extra }, status)
    const git = (...args) => run(cwd, 'git', ['-c', 'core.hooksPath=disabled', ...args])
    mkdirSync(cwd)
    git('init', '-q')
    toggle('off', 1)
    assert.ok(!existsSync(flag))
    mkdirSync(base, { recursive: true })
    writeFileSync(flag, 'keep')
    toggle('on', 1)
    assert.equal(readFileSync(flag, 'utf8'), 'keep')

    writeFileSync(join(cwd, '.gitignore'), '/.' + host + '/.local/\n')
    toggle('on')
    assert.ok(!existsSync(flag))
    toggle('off')
    assert.equal(toggle('status'), 'skill-router: OFF')
    git('add', '--force', '--', '.' + host + '/.local/plugins/skill-router/disabled')
    const alternate = { GIT_DIR: join(root, 'unrelated'), GIT_WORK_TREE: root }
    toggle('on', 1, alternate)
    toggle('off', 1)
    assert.ok(existsSync(flag))
    if (host === 'claude') {
      // A tracked flag in a later layer must prevent clearing an earlier flag.
      const data = { CLAUDE_PLUGIN_DATA: privateData }
      toggle('off', 0, data)
      toggle('on', 1, data)
      assert.ok(existsSync(join(privateData, 'disabled')))
    }
    const outside = { CLAUDE_PLUGIN_DATA: privateData, CODEX_HOME: privateData, CLAUDE_PROJECT_DIR: root }
    toggle('off', 0, outside)
    toggle('on', 0, outside)
    assert.equal(toggle('status', 0, outside), 'skill-router: ON')
    assert.ok(existsSync(flag))
  }
  console.log('PASS both router toggles, ignored, tracked, mixed layers and non-repository storage')
} finally {
  assert.equal(realpathSync.native(root), root)
  rmSync(root, { recursive: true })
}
