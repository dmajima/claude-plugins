import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { repo, sandbox } from '../wave0/sandbox.mjs'

const python = resolve(process.argv[2])
assert.match(python, /[\\/]workspace[\\/]\.venv[\\/](Scripts|bin)[\\/]python(\.exe)?$/i)
const plugin = process.argv[3] || join(repo, 'plugins/deep-test')
const script = join(plugin, 'references/scripts/report/local_report.py')
const root = join(sandbox('report-'), '試験 repo')
const task = '20261213_01_報告'
const dir = join(root, '.agent/.local/work', task)
const source = join(dir, 'inputs/demo')
mkdirSync(join(source, 'evidence'), { recursive: true })
const files = { cases: join(source, 'test-cases.yaml'), results: join(source, 'test-results.yaml'),
  log: join(source, 'evidence/trial.log'), progress: join(dir, 'progress.md') }
const meta = { schema_version: 1, target: 'demo' }
const timestamps = { created_at: '2026-12-13T09:00:00+09:00', updated_at: '2026-12-13T09:00:00+09:00' }
const cases = [1, 2, 3, 4, 5].map(n => ({ id: 'TC-UNIT-00' + n, level: 'unit', title: '確認 ' + n,
  ...timestamps, expected: '一致', requirement: 'REQ-1', steps: ['比較する'],
  revision: 1, priority: 'medium', automation: 'test-framework', review_status: n === 4 ? 'draft' : 'approved',
  destructive: n === 5 }))
const run = { run_id: 'R20261213-101100', status: 'completed', mode: 'ids', environment: 'fixture',
  executed_at: '2026-12-13T10:11:00+09:00', finished_at: '2026-12-13T10:12:00+09:00',
  scope: cases.slice(0, 3).map(c => c.id) }
const results = ['pass', 'fail', 'blocked'].map((status, i) => ({
  run_id: run.run_id, case_id: run.scope[i], case_revision: 1, executed_by: 'test-framework', status,
  actual: i ? '要確認' : '一致'
}))
const evidence = ['evidence/trial.log']
results[1].evidence = evidence
results[1].defect = { severity: 'medium', reproduction_steps: ['画面を開く'], test_data: 'サンプル', evidence }
results[2].reason = '先行ケースの失敗'
const latest = Object.fromEntries(results.map(({ case_id, status, run_id, case_revision }) =>
  [case_id, { status, run_id, case_revision }]))
const original = JSON.stringify({ meta, runs: [run], results, latest })
const save = (name, text) => writeFileSync(files[name], text)
function saveCases(rows) {
  save('cases', 'meta: ' + JSON.stringify({ ...meta, ...timestamps }) + '\ncases:\n' +
    rows.map(c => '  - ' + JSON.stringify(c)).join('\n') + '\n')
}
saveCases(cases)
save('results', original)
function invoke(args = [], success = false, id = task) {
  const env = { PATH: process.env.PATH, SystemRoot: process.env.SystemRoot, HOME: root, USERPROFILE: root,
    PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8', PYTHONDONTWRITEBYTECODE: '1' }
  const result = spawnSync(python, [script, '--root', root, '--task', id, ...args], {
    env, encoding: 'utf8', timeout: 30000, cwd: root, windowsHide: true })
  if (result.error) throw result.error
  assert.equal(result.status === 0, success, result.stderr + result.stdout)
  assert.doesNotMatch(result.stderr + result.stdout, /fixture-secret/)
  return success ? JSON.parse(result.stdout) : null
}
invoke(['--apply'])
save('progress', '# 進捗\n- 状態　進行中\n')
invoke(['--apply']) // absent evidence
save('log', 'password=fixture-secret')
invoke(['--apply'])
save('log', '表示内容の確認')
invoke(['--apply'], false, '../outside')
invoke(['--apply', '--target', '../demo'])
for (const bad of [original.replaceAll('evidence/trial.log', '../outside'),
  original.replace('completed', 'interrupted'), original.replace('"fail"', '"pass"'),
  original.replace('reproduction_steps', 'absent'), original.replace('TC-UNIT-003', 'TC-UNIT-004')]) {
  save('results', bad)
  invoke(['--apply'])
}
save('results', original)
for (const destructive of ['true', 1, null]) {
  saveCases(cases.map((c, i) => i === 4 ? { ...c, destructive } : c))
  invoke(['--apply'])
}
saveCases(cases)
const preview = invoke([], true)
const file = join(dir, preview.report)
assert.ok(preview.preview && !existsSync(file))
assert.deepEqual(preview.review, ['TC-UNIT-004', 'TC-UNIT-005'])
assert.deepEqual(preview.retest, ['TC-UNIT-002', 'TC-UNIT-003'])
saveCases([{ ...cases[0], revision: 2 }, ...cases.slice(1)])
const output = invoke(['--target', 'demo', '--apply'], true)
assert.equal(output.verdict, 'FAIL')
assert.deepEqual(output.retest, ['TC-UNIT-002', 'TC-UNIT-003'])
assert.deepEqual(output.review, ['TC-UNIT-004', 'TC-UNIT-001', 'TC-UNIT-005'])
const report = readFileSync(file, 'utf8')
assert.match(report, /事前確認が必要なケース[^\n]*TC-UNIT-001/)
for (const expected of ['サマリ', '要確認', 'evidence/trial.log', '次のテスト候補', 'TC-UNIT-005']) {
  assert.ok(report.includes(expected), expected)
}
invoke(['--apply'])
assert.equal(readFileSync(file, 'utf8'), report)
assert.equal(readFileSync(files.results, 'utf8'), original)
assert.equal(readFileSync(files.progress, 'utf8'), '# 進捗\n- 状態　進行中\n')
console.log('PASS deep-test evidence, scope and result validation, report, next cases, no overwrite')
