import assert from 'node:assert/strict'
import { execFileSync, spawnSync } from 'node:child_process'
import { mkdirSync, readFileSync, symlinkSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { repo, sandbox } from '../wave0/sandbox.mjs'

const home = sandbox('workspace-')
const cwd = join(home, '日本語 sample')
const options = { cwd, encoding: 'utf8', env: { PATH: process.env.PATH, SystemRoot: process.env.SystemRoot,
  HOME: home, USERPROFILE: home, LANG: 'C.UTF-8', GIT_CONFIG_NOSYSTEM: '1' } }
const setup = join(repo, 'plugins/extension-toolkit/references/scripts/setup')
const legacy = join(repo, 'plugins/maintenance/skills/cleanup-workspace/references/scripts/cleanup')
const task = join(cwd, '.agent/.local/work/20261214_01_確認')
const workspace = join(task, 'workspace')
const config = join(workspace, '.venv/pyvenv.cfg')
const bash = process.argv[2] ?? 'bash'
const guard = (dir, ok) => {
  const r = spawnSync(process.execPath, [join(setup, 'check-workspace.mjs'), dir], options)
  assert.equal(r.status, ok ? 0 : 1, r.stderr)
}
const shell = (dir, script, ...args) => spawnSync(bash, ['--noprofile', '--norc',
  join(dir, script).replaceAll('\\', '/'), ...args], options)
mkdirSync(task, { recursive: true })
execFileSync('git', ['init', '-q'], options)
guard(workspace, false)
writeFileSync(join(task, 'progress.md'), '作業')
guard(workspace, false)
writeFileSync(join(cwd, '.gitignore'), '/.agent/.local/\n')
guard(workspace, true)
mkdirSync(join(workspace, '.venv'), { recursive: true })
guard(workspace, false)
writeFileSync(config, 'fixture')
guard(workspace, true)
const another = join(cwd, '.agent/.local/work/20261214_02_link')
symlinkSync(task, another, process.platform === 'win32' ? 'junction' : 'dir')
guard(join(another, 'workspace'), false)
for (const name of ['setup_venv.sh', 'teardown_venv.sh']) {
  const r = shell(setup, name, '-WorkDir', join(another, 'workspace').replaceAll('\\', '/'))
  assert.equal(r.status, 1, r.stderr)
  assert.match(r.stderr, /verified task/)
}
assert.equal(readFileSync(config, 'utf8'), 'fixture')
execFileSync('git', ['add', '--force', '--', '.agent/.local/work/20261214_01_確認/progress.md'], options)
guard(workspace, false)
for (const [name, args] of [['cleanup.sh', ['--yes']], ['cleanup-config.sh', ['--reset', '--yes']],
  ['cleanup.sh', ['--legacy-claude', '--yes']]]) {
  const r = shell(legacy, name, ...args)
  assert.equal(r.status, 2, r.stderr)
}
console.log('PASS workspace, ignore, link, virtual environment and legacy opt-in guards')
