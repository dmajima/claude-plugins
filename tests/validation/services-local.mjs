import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, realpathSync, symlinkSync, utimesSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
const base = mkdtempSync(join(realpathSync.native(tmpdir()), 'service-local-'))
const root = join(base, 'project')
const work = join(root, '.agent/.local/work')
const script = name => fileURLToPath(new URL('../../plugins/' + name, import.meta.url))
const put = (file, data) => { mkdirSync(join(file, '..'), { recursive: true }); writeFileSync(file, data) }
const run = (args, status) => {
  const r = spawnSync(process.execPath, args, { encoding: 'utf8', cwd: base, windowsHide: true })
  assert.equal(r.status, status, r.stderr || 'Unexpected exit')
  assert.doesNotMatch(r.stdout + r.stderr, /never-echo/)
  if (status === 0) return JSON.parse(r.stdout)
  assert.equal(r.stdout, '')
  return r.stderr
}
const preview = (args = [], status = 0, project = root) =>
  run([script('maintenance/references/scripts/cleanup/cleanup-preview.mjs'), '--root', project, ...args], status)
mkdirSync(root)
assert.deepEqual(preview(), { dryRun: true, candidates: [], protected: [] })
assert.ok(!existsSync(work))
const names = {}
function task(id, days, data = '- 状態　完了\nnever-echo') {
  const name = '20250301_' + String(id).padStart(2, '0') + '_検証'
  names[id] = name
  const dir = join(work, name)
  mkdirSync(dir, { recursive: true })
  if (data !== null) {
    const file = join(dir, 'progress.md')
    put(file, data)
    const t = new Date(Date.now() - days * 86400000)
    utimesSync(file, t, t)
  }
  return dir
}
const first = task(1, 60)
assert.deepEqual(preview(['--days', '30', '--dry-run']).candidates, [names[1]])
assert.deepEqual(preview(['--days', '90']).candidates, [])
assert.deepEqual(preview().candidates, [names[1]])
for (const denied of [
  '--yes', '--apply', '--non-interactive', '--scope global', '--include-tmp', '--dry-run --yes',
  '--yes --dry-run', '--show', '--set-days 90', '--scope both', '--days=-1', '--keep-recent 0.5'
]) preview(denied.split(' '), 1)
put(join(first, 'workspace/tmp/keep.txt'), 'never-echo')
task(2, 35)
task(3, 45)
assert.deepEqual(preview(['--keep-recent', '2']).candidates, [names[1]])
task(4, 2 / 1440)
task(5, 100, '- 状態　進行中')
task(6, 100, null)
task(7, 100, '## 完了')
task(8, 100, '~~~\n- 状態　完了\n~~~')
task(9, 100, Buffer.from([255]))
for (const n of ['20250230_01_invalid', '20250101_00_invalid', '20250101_01_tail.']) {
  if (n.endsWith('.') && process.platform === 'win32') continue
  mkdirSync(join(work, n))
}
const after = preview(['--days', '0'])
assert.deepEqual(after.candidates, [names[2], names[3], names[1]])
assert.deepEqual(after.protected.map(p => p.reason),
  ['recent', 'active', 'missing-progress', 'unknown-status', 'unknown-status', 'unreadable'])
const other = join(base, 'other')
put(join(other, '.agent/.local/work/20250101_04_other/progress.md'), '- 状態　完了')
assert.equal(preview([], 0, other).protected.length, 1)
assert.deepEqual(preview(['--keep-recent', '1']).candidates, [names[3], names[1]])
for (const age of [110, 115, 120, 125]) task(age - 100, age)
assert.deepEqual(preview(['--days', '90', '--keep-recent', '3', '--dry-run']).candidates, [names[25]])
assert.equal(readFileSync(join(first, 'workspace/tmp/keep.txt'), 'utf8'), 'never-echo')
if (process.argv.includes('--links')) {
  symlinkSync(other, join(first, 'child'), 'junction')
  assert.equal(preview().protected[0].reason, 'unsafe-path')
  const linked = join(base, 'linked')
  mkdirSync(linked)
  symlinkSync(join(root, '.agent'), join(linked, '.agent'), 'junction')
  preview([], 1, linked)
}
console.log('PASS cleanup preview and rejection branches')

// Replace only the read-only VCS probes. No child process or external connection is permitted.
const guard = join(base, 'fixture.cjs')
put(guard, `
  const cp = require('node:child_process')
  const settings = '-c core.fsmonitor=false -c core.sparseCheckout=false -c core.protectNTFS=true -c core.excludesFile=/dev/null '
  // git lists all of .agent in any spelling, and is asked whether .agent/.local/ is ignored with and without case.
  const questions = ['ls-files -z -- :(icase).agent', ...['true', 'false'].map(value =>
    '-c core.ignorecase=' + value + ' check-ignore -q --no-index -- .agent/.local/')]
  cp.spawnSync = (exe, args, opts) => {
    // git answers about the project of -C with a Git directory of the plugin, outside that project.
    const [option, root, gitDir, workTree, ...rest] = args
    if (exe !== 'git' || option !== '-C' || !gitDir.startsWith('--git-dir=') || gitDir.startsWith('--git-dir=' + root) ||
        workTree !== '--work-tree=' + root || !questions.some(question => rest.join(' ') === settings + question)) {
      throw Error('Unexpected process')
    }
    if (!opts.cwd || opts.cwd === root) throw Error('The project must not be the working directory')
    return { status: 0, stdout: '', stderr: '' }
  }
  cp.execFileSync = () => { throw Error('Unexpected process') }
  require('node:module').syncBuiltinESMExports()
`)
const id = '20250301_27_設計'
const dir = join(work, id)
const progress = join(dir, 'progress.md')
const mock = join(root, 'mocks/S001.html')
const spec = join(root, 'specs/screens/S001.md')
// A real .git folder, as Git would recognize it; Git itself does not run.
put(join(root, '.git/HEAD'), 'ref: refs/heads/main\n')
put(join(root, '.git/config'), '[core]\n\trepositoryformatversion = 0\n')
for (const name of ['objects', 'refs']) mkdirSync(join(root, '.git', name))
put(progress, '- 状態　進行中')
put(spec, 'never-echo')
put(mock, '<p>never-echo</p>')
const design = (action, args = [], status = 0) =>
  run(['--require', guard, script('project-harness/references/scripts/local-design.mjs'),
    action, '--root', root, '--task', id, '--screen', 'S001', ...args], status)
const plan = design('snapshot')
assert.equal(plan.preview, true)
assert.deepEqual(readdirSync(dir), ['progress.md'])
const apply = ['--apply', '--expect', plan.sha256, '--expect-progress', plan.progressSha256]
put(mock, 'changed')
assert.match(design('snapshot', apply, 1), /changed/)
put(mock, '<p>never-echo</p>')
const stored = design('snapshot', apply)
assert.match(design('snapshot', apply, 1), /already exists/)
put(mock, 'now changed')
assert.equal(design('verify', ['--expect', plan.sha256]).verified, true)
assert.equal(design('status').files.mock.state, 'changed')
assert.equal(design('status').files.spec.state, 'unchanged')
put(join(dir, stored.folder, 'mock.html.txt'), 'altered')
assert.match(design('verify', ['--revision', '1'], 1), /changed/)
assert.equal(readFileSync(progress, 'utf8'), '- 状態　進行中')
console.log('PASS local design snapshots with simulated VCS boundary')
