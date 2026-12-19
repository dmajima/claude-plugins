// Fixed, synthetic migration rehearsal. This test never accepts a project path.
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { constants, copyFileSync, existsSync, mkdirSync, readFileSync, readdirSync, statSync,
  utimesSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { repo, sandbox } from '../wave0/sandbox.mjs'

const home = sandbox('legacy-')
const cwd = join(home, '旧案件 サンプル')
mkdirSync(cwd)
const options = { cwd, encoding: 'utf8', env: { PATH: process.env.PATH, SystemRoot: process.env.SystemRoot,
  HOME: home, USERPROFILE: home, GIT_CONFIG_NOSYSTEM: '1' } }
const git = (...args) => execFileSync('git', ['-c', 'core.hooksPath=disabled', ...args], options).trim()
const tool = (script, ...args) => JSON.parse(execFileSync(process.execPath, [
  join(repo, 'plugins/project-harness/references/scripts', script + '.mjs'), ...args
], options))
const read = file => readFileSync(join(cwd, file), 'utf8')
const write = (file, text) => {
  const path = join(cwd, file)
  mkdirSync(dirname(path), { recursive: true })
  writeFileSync(path, text)
}
function commit() {
  git('add', '.')
  git('-c', 'user.name=Test', '-c', 'user.email=fixture@example.invalid', 'commit', '-qm', 'sample')
}
git('init', '-q', '-b', 'legacy')
write('.gitignore', '/.claude/.local/\n')
write('app.txt', 'baseline')
commit()
const state = 'references/.sync-state.json'
const doc = 'references/specs/sample.md'
const old = '.claude/'
const next = '.agent/'
const record = { harness_spec_version: '1.2', last_synced_commit: git('rev-parse', 'HEAD'),
  threshold_commits: 7, last_synced_at: '2026-01-01T00:00:00+09:00', initialized_at: '2025-01-01T00:00:00+09:00' }
write(old + state, JSON.stringify(record))
write(old + doc, '# サンプル\n')
write('CLAUDE.md', '既存のルール\n')
commit()
const init = (...args) => tool('harness', 'init', '--host', 'both', ...args)
function preview() {
  assert.equal(git('status', '--porcelain'), '', 'Uncommitted changes')
  return init().files
}
write('app.txt', 'dirty')
assert.throws(preview, /Uncommitted/)
write('app.txt', 'baseline')
const plan = preview()
assert.ok(!existsSync(join(cwd, next)))
assert.deepEqual(init('--apply').files, plan)
assert.match(read('CLAUDE.md'), /^既存のルール\n@\.agent\/project.md/m)
assert.match(read('AGENTS.md'), /\]\(\.agent\/project\.md\)/)
// Simulate a separately reviewed import. Never stamp the current HEAD over the old sync point.
const index = next + 'references/specs/README.md'
copyFileSync(join(cwd, old, doc), join(cwd, next, doc), constants.COPYFILE_EXCL)
write(index, read(index) + '\n[サンプル](sample.md)\n')
write(next + state, JSON.stringify({ ...JSON.parse(read(old + state)), harness_spec_version: '2.0' }))
commit()
assert.ok(git('ls-files', next + state))
assert.equal(read(next + doc), read(old + doc))
assert.deepEqual(init('--apply').files, [])
const check = tool('harness', 'check', '--host', 'both')
assert.equal(check.baseline, record.last_synced_commit)
assert.equal(check.threshold, 7)
assert.equal(read(old + state), JSON.stringify(record))
assert.deepEqual(git('status', '--porcelain'), '')

const ids = ['20251201_01_試験', '20251201_02_active', '20251201_03_conflict']
const source = old + '.local/work/'
const target = next + '.local/work/'
const files = ['progress.md', '結果.md']
const stamp = new Date('2025-12-01T09:00:00+09:00')
for (const [i, id] of ids.entries()) {
  const dir = source + id + '/'
  const status = i === 1 ? '進行中' : '引き継ぎ待ち'
  write(dir + files[0], `# 旧見出し\r\n対象　legacy / 基準コミット ${record.last_synced_commit}\r\n` +
    `- 状態　${status}\r\n[結果](結果.md)\r\n`)
  write(dir + files[1], '合成した結果')
  write(dir + 'private.log', 'not selected')
  for (const file of files) utimesSync(join(cwd, dir, file), stamp, stamp)
}
write(target + ids[2] + '/progress.md', '別の作業')
function inspect(id) {
  const from = source + id + '/'
  const to = target + id + '/'
  if (!read(from + 'progress.md').includes('- 状態　引き継ぎ待ち')) return 'hold'
  if (existsSync(join(cwd, to))) return files.every(f =>
    existsSync(join(cwd, to, f)) && read(to + f) === read(from + f)) ? 'unchanged' : 'conflict'
  return files.map(f => ({ file: f, text: read(from + f), time: statSync(join(cwd, from, f)).mtimeMs }))
}
const snapshot = ids.map(inspect)
assert.deepEqual(snapshot.slice(1), ['hold', 'conflict'])
const task = ids[0]
const src = source + task + '/'
const dest = target + task + '/'
function applySample() {
  assert.deepEqual(ids.map(inspect), snapshot, 'Source changed after preview')
  mkdirSync(join(cwd, dest))
  for (const { file, time } of snapshot[0]) {
    const out = join(cwd, dest, file)
    copyFileSync(join(cwd, src, file), out, constants.COPYFILE_EXCL)
    utimesSync(out, new Date(time), new Date(time))
    assert.equal(statSync(out).mtimeMs, time)
  }
}
write(src + '結果.md', 'changed')
assert.throws(applySample, /Source changed/)
assert.ok(!existsSync(join(cwd, dest)))
write(src + '結果.md', snapshot[0][1].text)
utimesSync(join(cwd, src, '結果.md'), stamp, stamp)
applySample()
assert.deepEqual(ids.map(inspect), ['unchanged', 'hold', 'conflict'])
assert.deepEqual(readdirSync(join(cwd, dest)).sort(), files)
assert.ok(!existsSync(join(cwd, target, ids[1])))
assert.equal(read(target + ids[2] + '/progress.md'), '別の作業')
const resume = tool('work', 'resume', '--task', task)
assert.deepEqual(resume.artifacts, ['結果.md'])
tool('work', 'update', '--task', task, '--sha', resume.sha, '--done', '照合', '--status', '保留',
  '--next', '確認', '--apply')
assert.equal(read(src + 'progress.md'), snapshot[0][0].text)
assert.ok(read(dest + 'progress.md').startsWith(resume.contents))
assert.equal(inspect(task), 'conflict')
assert.equal(git('status', '--porcelain'), '')
assert.equal(git('ls-files', next + '.local/'), '')
console.log('PASS synthetic legacy import, sync baseline, conflicts, timestamps, links and independent progress')
