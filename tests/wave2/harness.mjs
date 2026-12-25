import assert from 'node:assert/strict'
import { execFileSync, spawnSync } from 'node:child_process'
import { existsSync, mkdirSync, readFileSync, symlinkSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { repo, sandbox } from '../wave0/sandbox.mjs'

const home = sandbox('harness-')
const scripts = join(repo, 'plugins/project-harness/references/scripts')
const state = '.agent/references/.sync-state.json'
const env = { PATH: process.env.PATH, SystemRoot: process.env.SystemRoot, HOME: home, USERPROFILE: home,
  GIT_CONFIG_NOSYSTEM: '1', LANG: 'C.UTF-8' }
const bash = process.argv[2] // Optional explicit Git Bash path on Windows.

for (const host of ['both', 'codex', 'claude']) {
  const cwd = join(home, '検証 repo ' + host)
  mkdirSync(cwd)
  const options = { cwd, env: host === 'codex' ? { ...env, PLUGIN_ROOT: join(scripts, '../..'), CLAUDE_PROJECT_DIR: home } : env, encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'], windowsHide: true }
  const git = (...args) => execFileSync('git', ['-c', 'core.hooksPath=disabled', ...args], options).trim()
  const commit = msg => {
    git('add', '.')
    git('-c', 'user.name=Sample', '-c', 'user.email=sample@example.invalid', 'commit', '-qm', msg)
  }
  const load = path => readFileSync(join(cwd, path), 'utf8')
  const save = (path, content) => writeFileSync(join(cwd, path), content)
  const exists = path => existsSync(join(cwd, path))
  function run(args, failure) {
    const child = spawnSync(process.execPath, [join(scripts, 'harness.mjs'), ...args], options)
    assert.equal(child.status, failure ? 1 : 0, child.stderr)
    if (failure) return assert.match(child.stderr, failure)
    return JSON.parse(child.stdout)
  }
  const init = ['init', '--host', host, '--root', cwd]
  const apply = [...init, '--apply']
  const check = ['check', '--host', host]
  const shell = (name, ...args) => execFileSync(bash, ['--noprofile', '--norc',
    join(scripts, name).replaceAll('\\', '/'), ...args, '.'], options).trim()
  const freshness = (runtime = host, extraEnv = {}) => {
    const entry = runtime === 'codex' ? 'codex_freshness.sh' : 'freshness_check.sh'
    return execFileSync(bash, ['--noprofile', '--norc', join(scripts, 'hooks', entry).replaceAll('\\', '/')],
      { ...options, env: { ...options.env, ...extraEnv } }).trim()
  }
  git('init', '-q', '-b', 'example')
  save('source.txt', 'initial')
  const entry = host === 'claude' ? 'CLAUDE.md' : 'AGENTS.md'
  save(entry, '既存の指示\r\n')
  save('.gitignore', '*.tmp\r\n')
  commit('starting point')
  const baseline = git('rev-parse', 'HEAD')
  run(['init', '--apply'], /Specify --host/)
  const link = join(home, 'alias-' + host)
  symlinkSync(cwd, link, process.platform === 'win32' ? 'junction' : 'dir')
  run(['init', '--host', host, '--root', link, '--apply'], /root link/)
  save('.gitignore', '/.agent/.local/\n!/.agent/.local/\nprogress.md\n')
  run(apply, /Review ignore rules: \.agent\/\.local\/\s*$/)
  save('.gitignore', '/.agent/\n')
  run(apply, /Review ignore rules: \.agent\/[^,]+, \.agent\//)
  assert.ok(!exists('.agent'))
  save('.gitignore', '*.tmp\r\n')
  const preview = run(init)
  assert.equal(preview.mode, 'preview')
  assert.equal(git('status', '--porcelain'), '')
  assert.deepEqual(run(apply).files, preview.files)
  assert.deepEqual(run(apply).files, [])
  assert.ok(load(entry).startsWith('既存の指示\r\n'))
  assert.equal(load('.gitignore'), '*.tmp\r\n/.agent/.local/\r\n')
  assert.equal(exists('AGENTS.md'), host !== 'claude')
  assert.equal(exists('CLAUDE.md'), host !== 'codex')
  assert.ok(!exists('.claude') && !exists('.codex') && !exists('.agent/.local'))
  if (bash) {
    const validator = 'validate/validate_harness.sh'
    assert.match(shell(validator, '--host', host), /全項目合格/)
    if (host === 'claude') assert.match(shell(validator), /全項目合格/)
    if (host !== 'both') assert.throws(() => shell(validator, '--host', 'both'), { status: 1 })
    assert.throws(() => shell(validator, '--host', 'invalid'), { status: 2 })
    if (host === 'codex') {
      const good = load(state)
      save(state, '{"last_synced_commit": "unterminated')
      assert.throws(() => shell(validator, '--host', host), { status: 1 })
      save(state, good)
    }
  }
  const record = { ...JSON.parse(load(state)), threshold_commits: 1 }
  assert.equal(record.last_synced_commit, baseline)
  save(state, JSON.stringify(record) + '\n')
  commit('harness only')
  assert.ok(git('ls-files', state))
  assert.equal(run(check).drift, 0)
  if (bash) assert.equal(freshness(), '')
  save('source.txt', 'updated')
  commit('product change')
  assert.equal(run(check).stale, true)
  if (bash) assert.equal(JSON.parse(freshness()).hookSpecificOutput.hookEventName, 'SessionStart')
  if (bash && host === 'both') {
    // The cwd has drift. Claude's project directory does not exist.
    const root = join(scripts, '../..')
    const mixed = { PLUGIN_ROOT: root, CLAUDE_PLUGIN_ROOT: root, CLAUDE_PROJECT_DIR: join(home, 'absent') }
    assert.equal(freshness('claude', mixed), '')
    assert.equal(JSON.parse(freshness('codex', mixed)).hookSpecificOutput.hookEventName, 'SessionStart')
  }
  assert.deepEqual(run(apply).files, [])
  assert.deepEqual(JSON.parse(load(state)), record)
  save(state, JSON.stringify({ ...record, last_synced_commit: '0'.repeat(40) }))
  run(apply, /Unreachable baseline/)
  assert.equal(JSON.parse(load(state)).last_synced_commit, '0'.repeat(40))
  if (bash) assert.equal(freshness(), '')
  save(state, JSON.stringify(record))
  save('.agent/references/conventions/new.md', 'missing from index')
  run(check, /Unindexed/)
  mkdirSync(join(cwd, '.agent/.local'))
  save('.agent/.local/progress.md', 'mock')
  git('add', '--force', '--', '.agent/.local/progress.md')
  run(apply, /Tracked local data/)
  console.log('PASS project harness, baseline and Git boundaries', host)
}
