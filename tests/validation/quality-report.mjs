import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { repo, sandbox } from '../wave0/sandbox.mjs'

const python = resolve(process.argv[2])
assert.match(python, /[\\/]workspace[\\/]\.venv[\\/](Scripts|bin)[\\/]python(\.exe)?$/i)
const skills = join(repo, 'plugins/deep-test/skills')
const root = sandbox('quality-report-')
const base = join(root, '.agent/.local/work/20261214_01_sample/inputs')
const target = join(base, 'demo')
mkdirSync(join(target, 'evidence'), {recursive: true})
const env = {PATH: process.env.PATH, SystemRoot: process.env.SystemRoot, HOME: root, USERPROFILE: root,
  PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8', PYTHONDONTWRITEBYTECODE: '1'}
function invoke(script, args, ok = true) {
  const r = spawnSync(python, [join(skills, script), ...args], {
    cwd: root, env, encoding: 'utf8', timeout: 30000, windowsHide: true
  })
  if (r.error) throw r.error
  assert.equal(r.status === 0, ok, r.stderr + r.stdout)
  return r.stdout + r.stderr
}
const cases = join(target, 'test-cases.yaml')
const results = join(target, 'test-results.yaml')
const meta = {schema_version: 1, target: 'demo'}
const scope = ['TC-UNIT-001', 'TC-FUNC-001']
const run_id = 'R20261214-101100'
const runs = [{run_id, scope, mode: 'full', status: 'completed', environment: 'sample',
  executed_at: '2026-12-14T10:11:00+09:00', finished_at: '2026-12-14T10:12:00+09:00'}]
const rows = scope.map((id, i) => ({id, title: '検証' + i, level: i ? 'functional' : 'unit',
  revision: 1, review_status: 'approved', priority: 'medium', expected: '一致', steps: ['比較'],
  automation: i ? 'manual-assist' : 'test-framework'}))
const entries = scope.map((case_id, i) => ({case_id, run_id, case_revision: 1, actual: '一致',
  status: 'pass', executed_by: i ? 'human-assisted' : 'test-framework'}))
const latest = Object.fromEntries(scope.map(id => [id, {status: 'pass', run_id, case_revision: 1}]))
const original = JSON.stringify({meta, runs, results: entries, latest})
writeFileSync(cases, JSON.stringify({meta, cases: rows}))
writeFileSync(results, original)
const validate = ok => invoke('orchestrator-test/references/scripts/results/results_manager.py',
  ['validate', '--base', base, '--target', 'demo'], ok)
function render(kind, name, ok) {
  return invoke('test-report/references/scripts/report/generate_' + kind + '.py',
    ['--cases', cases, '--results', results, '--output', join(root, name)], ok)
}
validate(true)
const md = render('markdown', 'draft.md', true)
assert.match(md, /総合判定: PASS/)
assert.match(md, /対象 2 \/ pass 2/)
assert.match(readFileSync(join(root, 'draft.md'), 'utf8'), /manual-assist 1 件/)
if (!process.argv.includes('--markdown-only')) {
  const xl = render('excel', 'draft.xlsx', true)
  assert.match(xl, /シート: サマリ, 推移, ユニット, 単体/)
  assert.match(xl, /総合判定: PASS/)
  assert.equal(readFileSync(join(root, 'draft.xlsx')).subarray(0, 2).toString(), 'PK')
}
assert.equal(readFileSync(results, 'utf8'), original)
const bad = JSON.parse(original)
bad.results[0].status = bad.latest[scope[0]].status = 'fail'
writeFileSync(results, JSON.stringify(bad))
assert.match(validate(false), /fail_defect_missing/)
bad.results[0].defect = {severity:'medium', reproduction_steps:['比較'], test_data:'試験', evidence:['evidence/missing.txt']}
bad.results[0].evidence = bad.results[0].defect.evidence
writeFileSync(results, JSON.stringify(bad))
assert.match(validate(false), /evidence_file_missing/)
writeFileSync(results, JSON.stringify({meta, runs: [], results: [], latest: {}}))
assert.match(render('markdown', 'absent.md', false), /run がありません/)
assert.equal(existsSync(join(root, 'absent.md')), false)
writeFileSync(results, original)
assert.match(render('markdown', 'draft.md/invalid.md', false), /Error/)

const manualScript = 'orchestrator-test/references/scripts/manual/generate_manual_sheet.py'
const sheet = join(target, 'manual', 'manual-sheet_20261214-111213.md')
const manual = () => invoke(manualScript, ['--cases', cases, '--out', sheet])
const normalized = p => p.replaceAll('\\', '/')
assert.ok(manual().split(/\r?\n/).includes(normalized(sheet)))
const before = readFileSync(sheet, 'utf8')
rows[1].title = '別の手動試料'
writeFileSync(cases, JSON.stringify({meta, cases: rows}))
const second = manual()
const suffix = sheet.replace(/\.md$/, '-2.md')
const kept = readFileSync(sheet, 'utf8') === before

const selectScript = 'orchestrator-test/references/scripts/results/results_manager.py'
const selectArgs = ['select', '--base', base, '--target', 'demo', '--mode', 'full']
const selection = JSON.parse(invoke(selectScript, selectArgs))
assert.equal(selection.details[scope[0]].destructive, false)
rows[1].destructive = true
writeFileSync(cases, JSON.stringify({meta, cases: rows}))
assert.equal(JSON.parse(invoke(selectScript, selectArgs)).details[scope[1]].destructive, true)
console.log('original manual preserved:', kept)
for (const value of ['true', 'false', 1, 0, null, [], {}]) {
  rows[1].destructive = value
  writeFileSync(cases, JSON.stringify({meta, cases: rows}))
  assert.match(invoke(selectScript, selectArgs, false), /destructive.*真偽値/)
}
assert.ok(kept)
assert.ok(second.split(/\r?\n/).includes(normalized(suffix)))
assert.match(readFileSync(suffix, 'utf8'), /別の手動試料/)
assert.equal(readFileSync(results, 'utf8'), original)
console.log('PASS destructive type, exclusive manual filenames')
delete rows[1].destructive
writeFileSync(cases, JSON.stringify({meta, cases: rows}))
const missing = JSON.parse(original)
missing.results.pop()
delete missing.latest[scope[1]]
writeFileSync(results, JSON.stringify(missing))
assert.match(validate(false), /scope_results_mismatch/)
const runArgs = ['--base', base, '--target', 'demo', '--run-id', run_id]
const payload = join(root, 'result.json')
writeFileSync(payload, JSON.stringify(entries[1]))
assert.match(invoke(selectScript, ['record', ...runArgs, '--result-json', payload], false), /確定済み/)
assert.match(invoke(selectScript, ['finish-run', ...runArgs], false), /確定済み/)
assert.equal(readFileSync(results, 'utf8'), JSON.stringify(missing))
missing.runs[0].status = 'interrupted'
writeFileSync(results, JSON.stringify(missing))
assert.match(validate(false), /scope_snapshot_mismatch/)
assert.match(invoke(selectScript, ['record', ...runArgs, '--result-json', payload], false), /scope_snapshot_mismatch/)
assert.equal(readFileSync(results, 'utf8'), JSON.stringify(missing))
missing.runs[0].scope_snapshot = Object.fromEntries(rows.map(({id, revision, review_status}) =>
  [id, {revision, review_status}]))
writeFileSync(results, JSON.stringify(missing))
assert.match(validate(false), /sha256/)
for (const row of rows) {
  const fields = {deprecated:false, destructive:false, timeout_sec:120, ...row}
  missing.runs[0].scope_snapshot[row.id].sha256 = createHash('sha256')
    .update(JSON.stringify(fields, Object.keys(fields).sort())).digest('hex')
}
writeFileSync(results, JSON.stringify(missing))
const resumed = validate(true)
assert.match(resumed, /resumable_runs/)
assert.match(resumed, /TC-FUNC-001/)
missing.results[0].case_revision = missing.latest[scope[0]].case_revision = 2
writeFileSync(results, JSON.stringify(missing))
assert.match(validate(false), /scope_snapshot_mismatch/)
assert.match(invoke(selectScript, ['record', ...runArgs, '--result-json', payload], false), /scope_snapshot_mismatch/)
assert.equal(readFileSync(results, 'utf8'), JSON.stringify(missing))
console.log('PASS missing record in completed versus interrupted run')
console.log('PASS mixed execution, two levels, invalid defect, missing evidence, empty runs, write error',
  process.argv.includes('--markdown-only') ? 'Markdown' : 'Markdown + Excel')
