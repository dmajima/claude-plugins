// Fixed sample only. The CLI under test never accepts an apply option.
import assert from 'node:assert/strict'
import { execFileSync, spawnSync } from 'node:child_process'
import { existsSync, linkSync, mkdirSync, readFileSync, symlinkSync, utimesSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { repo, sandbox } from '../wave0/sandbox.mjs'

const home = sandbox('explicit-legacy-')
const cwd = join(home, '旧案件 例')
mkdirSync(cwd)
const options = { cwd, encoding: 'utf8', env: { PATH: process.env.PATH, SystemRoot: process.env.SystemRoot,
  HOME: home, USERPROFILE: home, GIT_CONFIG_NOSYSTEM: '1' } }
const script = join(repo, 'plugins/project-harness/references/scripts/legacy-preview.mjs')
const git = (...args) => execFileSync('git', ['-c', 'core.hooksPath=disabled', '-c', 'user.name=Test',
  '-c', 'user.email=test@example.invalid', ...args], options).trim()
const put = (file, content) => {
  mkdirSync(dirname(join(cwd, file)), { recursive: true })
  writeFileSync(join(cwd, file), content)
}
function commit() {
  git('add', '.')
  git('commit', '-qm', 'fixture')
}
function run(status, ...args) {
  const before = readFileSync(join(cwd, '.git/index'))
  const out = spawnSync(process.execPath, [script, ...args], options)
  assert.deepEqual(readFileSync(join(cwd, '.git/index')), before)
  assert.doesNotMatch(out.stdout + out.stderr, /SAMPLE_PRIVATE_TEXT/)
  assert.equal(out.status, status, out.stdout + out.stderr)
  return out.stdout ? JSON.parse(out.stdout) : out.stderr
}
const blocked = (...args) => run(1, ...args)
const harness = ['harness', '--root', cwd, '--legacy', '.claude']
const id = '20251201_01_例'
const work = ['work', '--root', cwd, '--legacy', '.claude/.local/work', '--task', id]
const selected = [...work, '--artifact', '結果.md']
const source = '.claude/.local/work/' + id + '/'
const target = '.agent/.local/work/' + id + '/'
const state = '.claude/references/.sync-state.json'
const ignore = '/.claude/.local/\n/.agent/.local/\n'
git('init', '-q', '-b', 'sample')
put('.gitignore', '/.claude/.local/\n')
put('app.txt', 'baseline')
commit()
const baseline = git('rev-parse', 'HEAD')
const sync = { last_synced_commit: baseline, threshold_commits: 7, harness_spec_version: '1.2' }
put(state, JSON.stringify(sync))
put('.claude/CLAUDE.md', '# プロジェクト\n')
put('.claude/references/specs/CLAUDE.md', 'SAMPLE_PRIVATE_TEXT')
put('CLAUDE.md', '既存の入口')
commit()
assert.match(blocked(...harness).holds[0], /Missing/)
put('.gitignore', ignore)
assert.match(blocked(...harness), /Uncommitted/)
commit()
const plan = run(0, ...harness)
assert.equal(plan.baseline, baseline)
assert.equal(plan.threshold, 7)
assert.deepEqual(plan.entries, ['CLAUDE.md'])
assert.deepEqual(plan.files.map(f => f.to).sort(), [
  '.agent/project.md', '.agent/references/.sync-state.json', '.agent/references/specs/README.md'
])
assert.ok(!existsSync(join(cwd, '.agent')))
blocked('harness', '--legacy', '.claude')
blocked('harness', '--root', cwd)
blocked('harness', '--root', join(cwd, '.claude'), '--legacy', '.claude')
blocked(...harness, '--apply')
blocked(...harness, '--root', cwd)
blocked(...work.slice(0, -2))
blocked(...work.slice(0, -1), '../outside')
const progress = '対象　sample / 基準コミット ' + baseline + '\r\n- 状態　引き継ぎ待ち\r\n[結果](結果.md)\r\n'
put(source + '結果.md', 'SAMPLE_PRIVATE_TEXT')
put(source + 'private.log', 'SAMPLE_PRIVATE_TEXT')
put(source + 'progress.md', progress + '- 状態　進行中\n')
assert.match(blocked(...selected), /Active/)
put(source + 'progress.md', progress)
assert.match(blocked(...work), /link/)
blocked(...selected, '--artifact', '../escape.md')
assert.equal(run(0, ...selected).files.length, 2)
assert.ok(!existsSync(join(cwd, target)))
put(target + 'progress.md', 'different')
assert.ok(blocked(...selected).holds.includes(target + 'progress.md'))
put(target + 'progress.md', progress)
put(target + '結果.md', 'SAMPLE_PRIVATE_TEXT')
const stamp = new Date('2025-12-01T00:00:00Z')
for (const dir of [source, target]) {
  for (const file of ['progress.md', '結果.md']) utimesSync(join(cwd, dir, file), stamp, stamp)
}
assert.ok(run(0, ...selected).files.every(f => f.status === 'same'))
const sibling = join(home, 'sibling')
mkdirSync(sibling)
symlinkSync(sibling, join(cwd, source, 'alias'), process.platform === 'win32' ? 'junction' : 'dir')
blocked(...selected, '--artifact', 'alias/file.md')
linkSync(join(cwd, source, 'private.log'), join(cwd, source, 'alias.md'))
assert.match(blocked(...selected, '--artifact', 'alias.md'), /hard link/)
put(source + 'progress.md.lock', '')
assert.match(blocked(...selected), /Lock/)
put('.agent/project.md', 'conflict')
commit()
assert.ok(blocked(...harness).holds.includes('.agent/project.md'))
put(state, JSON.stringify({ ...sync, last_synced_commit: git('commit-tree', 'HEAD^{tree}', '-m', 'orphan') }))
commit()
assert.match(blocked(...harness), /merge-base/)
put(state, JSON.stringify({ ...sync, last_synced_commit: 'x'.repeat(40) }))
commit()
assert.match(blocked(...harness), /baseline/)
git('add', '-f', target + 'progress.md')
assert.match(blocked(...harness), /Tracked/)
console.log('PASS explicit legacy harness and task preview, Git boundary, ancestry, conflicts, links and locks')
