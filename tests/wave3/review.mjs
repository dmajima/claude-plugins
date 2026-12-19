import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { existsSync, mkdirSync, readFileSync, readdirSync, symlinkSync, writeFileSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { repo, sandbox } from '../wave0/sandbox.mjs'

const plugin = process.argv[2] ? resolve(process.argv[2]) : join(repo, 'plugins/deep-code-review')
const script = join(plugin, 'references/scripts/local-review.mjs')
const root = join(sandbox('review-'), '日本語 repo')
const task = '20261213_01_差分'
const dir = join(root, '.agent/.local/work', task)
const save = (name, data) => writeFileSync(join(dir, name), data)
const read = name => readFileSync(join(dir, name), 'utf8')
function run(mode, failure, ...args) {
  const r = spawnSync(process.execPath, [script, mode, '--root', root, '--task', task, ...args],
    { cwd: root, encoding: 'utf8' })
  assert.equal(r.status, failure ? 1 : 0, r.stderr)
  if (failure) { assert.match(r.stderr, failure); return }
  return JSON.parse(r.stdout)
}

mkdirSync(join(dir, 'inputs'), { recursive: true })
const raw = 'inputs/changes.diff'
const patch = [
  'diff --git a/料金.js b/料金.js', '--- a/料金.js', '+++ b/料金.js',
  '@@ -3,2 +3,2 @@', ' function total(n) {', '- return n * 5', '+ return n * 6', ''
].join('\n')
save(raw, patch)
run('prepare', /progress.md/, '--apply')
save('progress.md', '# 既存の作業\n')
run('prepare', /Expected/, '--task', '../escape')
save(raw, patch.replace('b/料金.js\n@@', 'b/../outside\n@@'))
run('prepare', /Invalid patch path/, '--apply')
save(raw, patch.replace('+3,2', '+3,3'))
run('prepare', /Incomplete/, '--apply')
// The diff stays below 256 KiB. Repeating the UTF-8 path in every change expands the index.
const longName = 'あ'.repeat(72) + '.js'
function additions(count, tail = '') {
  return `--- /dev/null\r\n+++ b/${longName}\r\n@@ -0,0 +1,${count} @@\r\n` + '+\r\n'.repeat(count) + tail
}
save(raw, additions(50_000))
assert.equal(run('prepare').changedLines, 50_000)
// Only the fully formatted JSON exceeds the limit at 60,000 rows.
save(raw, additions(60_000))
run('prepare', /Review index exceeds 16 MiB/)
run('prepare', /Review index exceeds 16 MiB/, '--apply')
// At 70,000 rows even compact records exceed the limit before reaching the invalid tail.
save(raw, additions(70_000, 'invalid tail'))
run('prepare', /Review index exceeds 16 MiB/, '--apply')
assert.ok(!existsSync(join(dir, 'workspace')))
assert.equal(read('progress.md'), '# 既存の作業\n')
save(raw, patch)
assert.equal(run('prepare').preview, true)
assert.deepEqual(readdirSync(dir).sort(), ['inputs', 'progress.md'])
const prepared = run('prepare', null, '--apply')
const index = JSON.parse(read('workspace/review-input.json'))
assert.equal(index.sha256, prepared.sha256)
assert.deepEqual(index.changes.map(c => c.line), [4, 4])
run('prepare', /already exists/, '--apply')
run('report', /review-results/, '--apply')
const reviews = index.views.map(view => ({ view, status: 'SKIPPED', basis: '範囲外', findings: [] }))
const row = { severity: 'High', path: '料金.js', side: 'new', line: 4, confidence: 91,
  issue: '意図しない料金変更', evidence: '仕様書記載の単価は 5', fix: '単価を戻す' }
reviews[0] = { view: 'implementation', basis: '料金表', status: 'EXECUTED', findings: [
  row, { ...row, confidence: 50, issue: '未確定' },
  { ...row, confidence: 40, severity: 'Critical', issue: '要確認' }
] }
const data = { sha256: prepared.sha256, reviews, nextTests: ['数量 1 の合計は 5'] }
const submit = payload => save('workspace/review-results.json', JSON.stringify(payload))
submit({ ...data, sha256: 'different' })
run('report', /different patch/, '--apply')
submit(data)
save(raw, patch.replace('* 6', '* 9'))
run('report', /changed/, '--apply')
save(raw, patch)
for (const [key, value, error] of [['line', 3, /outside/], ['evidence', '', /nonempty/],
  ['confidence', 101, /severity/]]) {
  const bad = structuredClone(data)
  bad.reviews[0].findings[0][key] = value
  submit(bad)
  run('report', error, '--apply')
}
submit(data)
assert.equal(run('report').preview, true)
assert.ok(!existsSync(join(dir, 'review-summary.md')))
run('report', null, '--apply')
const summary = read('review-summary.md')
assert.match(summary, /CR-001　High/)
assert.match(summary, /要人間確認（低信頼）/)
assert.match(summary, /SKIPPED/)
assert.doesNotMatch(summary, /Ready to Merge|未確定/)
assert.match(read('next-tests.md'), /数量 1 の合計は 5/)
run('report', /already exists/, '--apply')
assert.equal(summary, read('review-summary.md'))
assert.equal(read(raw), patch)
assert.equal(read('progress.md'), '# 既存の作業\n')
console.log('PASS local review: diff binding, evidence, coverage, confidence and output conflicts')

if (process.argv.includes('--links')) {
  const id = '20261213_02_link'
  const path = join(root, '.agent/.local/work', id)
  mkdirSync(path)
  writeFileSync(join(path, 'progress.md'), 'sample')
  symlinkSync(join(dir, 'inputs'), join(path, 'inputs'), 'junction')
  run('prepare', /Unexpected link/, '--task', id, '--apply')
  console.log('PASS linked input refusal')
}
