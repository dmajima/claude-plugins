import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { linkSync, lstatSync, mkdirSync, readdirSync, readFileSync, symlinkSync, utimesSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { repo, sandbox } from '../wave0/sandbox.mjs'

const base = sandbox('cleanup-')
const root = join(base, '試験 repo')
const cli = join(repo, 'plugins/maintenance/references/scripts/cleanup/cleanup-preview.mjs')
const work = join(root, '.agent/.local/work')
function run(args = [], status = 0, directory = root) {
  const r = spawnSync(process.execPath, [cli, '--root', directory, ...args], { cwd: base, encoding: 'utf8' })
  assert.equal(r.status, status, r.stderr + r.stdout)
  if (status) return assert.equal(r.stdout, '')
  assert.ok(!r.stdout.includes('private fixture'))
  return JSON.parse(r.stdout)
}
mkdirSync(root)
assert.deepEqual(run(), { dryRun: true, candidates: [], protected: [] })
assert.deepEqual(readdirSync(root), [])
function task(name, content = '- 状態　完了', age = 60, parent = work) {
  const path = join(parent, name)
  mkdirSync(path, { recursive: true })
  if (content !== null) {
    const progress = join(path, 'progress.md')
    writeFileSync(progress, content + '\r\nprivate fixture\r\n')
    const time = new Date(Date.now() - age * 86_400_000)
    utimesSync(progress, time, time)
  }
  return path
}
const old = '20250101_01_demo'
const newer = '20250201_01_完了'
task(old)
task(newer, '- 状態　進行中\r\n- 状態　完了', 40)
task('20250230_01_invalid')
task('20250201_00_invalid')
task('other')
task(old, undefined, 45, join(root, '.claude/.local/work'))
task(old, undefined, 45, join(root, '.agent/references'))
task('20250101_02_active', '- 状態　完了\n- 状態　進行中')
task('20250101_03_paused', '- 状態　保留')
task('20250101_04_handoff', '- 状態　引き継ぎ待ち')
task('20250101_05_unknown', '## 完了\n~~~\n- 状態　完了\n~~~')
task('20250101_06_missing', null)
task('20250101_07_recent', undefined, 0)
mkdirSync(join(task('20250101_08_busy'), 'progress.md.lock'))
writeFileSync(join(task('20250101_09_conflict'), 'progress.md.abc.draft'), 'draft')
linkSync(join(work, old, 'progress.md'), join(task('20250101_10_hardlink', null), 'progress.md'))
// A hard link also protects the source. Use a separate candidate for age checks.
const oldest = '20240101_01_old'
task(oldest, undefined, 90)
const before = readdirSync(work).map(name => [name, readdirSync(join(work, name))])
const digest = () => [oldest, newer].map(name => {
  const path = join(work, name, 'progress.md')
  return [readFileSync(path, 'utf8'), lstatSync(path).mtimeMs]
})
const saved = digest()
const result = run(['--dry-run'])
assert.equal(result.dryRun, true)
assert.deepEqual(result.candidates, [newer, oldest])
assert.deepEqual(result.protected.map(p => p.reason), [
  'unsafe-progress', 'active', 'paused', 'handoff', 'unknown-status', 'missing-progress', 'recent',
  'lock-or-draft', 'lock-or-draft', 'unsafe-progress'
])
assert.deepEqual(run(['--keep-recent', '1']).candidates, [oldest])
assert.deepEqual(run(['--days', '0']).candidates, [newer, oldest])
assert.deepEqual(run(['--days', '100']).candidates, [])
for (const args of [['--yes'], ['--apply'], ['--days=-1'], ['--keep-recent', '2.5'], ['--scope', 'global']]) run(args, 1)
assert.deepEqual(readdirSync(work).map(name => [name, readdirSync(join(work, name))]), before)
assert.deepEqual(digest(), saved)
console.log('PASS cleanup dry-run, protected work, scope and refusal cases')

const outside = join(root, '.agent/references')
symlinkSync(outside, join(work, '20250101_11_link'), 'junction')
assert.deepEqual(run().protected.at(-1), { name: '20250101_11_link', reason: 'unsafe-path' })
const linked = join(base, 'linked')
mkdirSync(linked)
symlinkSync(join(root, '.agent'), join(linked, '.agent'), 'junction')
run([], 1, linked)
console.log('PASS cleanup link and junction boundary')
