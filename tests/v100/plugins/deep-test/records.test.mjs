// deep-test の実績（test-results.yaml）の操作と、手動の手順書・報告書へのつながり。
// 期待値は、旧構成の業務試験（tests/business/ の quality.mjs と quality-runners.mjs）の期待と、references/ の
// retest-policy.md・yaml-schema.md・yaml-schema-results.md・report-format.md・manual-execution.md から決める。
import assert from 'node:assert/strict'
import { existsSync, mkdirSync, readFileSync, readdirSync, renameSync, truncateSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { describe, test } from 'node:test'
import { pathToFileURL } from 'node:url'
import { inTime, within, worked } from '../../support/clock.mjs'
import { project } from '../../support/packaged.mjs'
import { assertUnchanged, launch, snapshot, temporary } from '../../support/repo.mjs'
import { at, digest, home, isolated, putSamples, py, python, refused, samples, scripts, skip, slashed, succeeds, typed } from './helper.mjs'
import { reasons } from './messages.mjs'

const levels = { UNIT: 'unit', FUNC: 'functional', ITA: 'integration-internal', ITB: 'integration-external', SYS: 'system', UAT: 'uat', PERF: 'performance', SEC: 'security' }
const row = (id, title = '一覧表示', extra = {}) => ({ id, title, level: levels[id.split('-')[1]], review_status: 'approved', automation: id.startsWith('TC-UNIT') ? 'test-framework' : 'playwright', priority: 'medium', revision: 1, steps: ['一覧を開く', title], expected: '一覧に反映される', ...extra })
const unit = row('TC-UNIT-001', '集計件数'), first = row('TC-FUNC-001'), second = row('TC-FUNC-002', '次のページ'), system = row('TC-SYS-001', '注文の確定')
const manual = row('TC-FUNC-010', '目視で表示の欠けを確認', { automation: 'manual-assist' })
const exploration = row('TC-UAT-006', '注文登録からの探索', { automation: 'exploratory', timeout_sec: 3600 })
const proof = 'evidence/observed.txt'
const defect = { severity: 'medium', reproduction_steps: ['一覧を開く', '次のページ'], test_data: '明細 21 件', evidence: [proof] }
const outcome = (case_id, status = 'pass', extra = {}) => ({
  case_id, case_revision: 1, status, executed_by: case_id.startsWith('TC-UNIT') ? 'test-framework' : 'playwright-mcp',
  ...(status === 'pass' ? { actual: '一致' } : status === 'fail' ? { actual: '期待と不一致', defect, evidence: defect.evidence } : { reason: '試料の前提不足' }), ...extra
})
const ids = rows => rows.map(item => item.id)

// 前の実行の記録を持つ作業。YAML は JSON を含むので、そのまま書く。これより後の変化は、全て同梱のスクリプトで起こす。
function records(t, rows, statuses = [], { state = 'completed', target = 'order-web', name = target } = {}) {
  const { root, task, folder } = project(t)
  const base = join(folder, 'inputs'), place = join(base, target), run_id = 'R20250110-101100'
  mkdirSync(join(place, 'evidence'), { recursive: true })
  writeFileSync(join(place, proof), '末尾の 1 件が欠落\n')
  const files = { cases: join(place, 'test-cases.yaml'), results: join(place, 'test-results.yaml') }
  const meta = { schema_version: 1, target: name }
  const load = key => readFileSync(files[key], 'utf8')
  const save = (key, value) => writeFileSync(files[key], JSON.stringify(value))
  const define = (cases, more = {}) => save('cases', { meta: { ...meta, ...more }, cases })
  define(rows)
  const active = state !== 'completed'
  const runs = statuses.length ? [{
    run_id, mode: 'full', environment: 'sample', status: state, scope: ids(active ? rows : rows.slice(0, statuses.length)), executed_at: '2025-01-10T10:11:00+09:00', finished_at: active ? null : '2025-01-10T10:12:00+09:00',
    ...(active && { scope_snapshot: Object.fromEntries(rows.map(item => [item.id, { revision: item.revision, review_status: item.review_status, sha256: digest(item) }])) })
  }] : []
  const results = statuses.map((status, i) => ({ run_id, ...outcome(rows[i].id, status) }))
  save('results', { meta, runs, results, latest: Object.fromEntries(results.map(item => [item.case_id, { status: item.status, run_id, case_revision: 1 }])) })

  const command = (action, args = [], input) => py(scripts.results, [action, '--base', base, '--target', target, ...args], { cwd: root, input })
  const json = async promise => JSON.parse(await succeeds(promise))
  const start = (scope, mode = 'full', ...more) => command('start-run', ['--mode', mode, '--scope', scope.join(','), '--environment', 'sample', ...more])
  const append = (id, entry) => command('record', ['--run-id', id, '--result-json', '-'], JSON.stringify(entry))
  const finish = (id, ...more) => command('finish-run', ['--run-id', id, ...more])
  const select = (mode = 'full', list = []) => json(command('select', ['--mode', mode, ...(list.length ? ['--ids', list.join(',')] : [])]))
  const render = (kind = 'markdown', output = join(folder, `report.${kind === 'excel' ? 'xlsx' : 'md'}`)) => py(scripts[kind], ['--cases', files.cases, '--results', files.results, '--output', output], { cwd: root })
  const sheet = list => py(scripts.manual, ['--cases', files.cases, '--ids', list.join(','), '--out', join(place, 'manual/manual-sheet_20261214-123456.md')], { cwd: root })
  const local = () => py(scripts.local, ['--root', root, '--task', task, '--apply'], { cwd: root })
  // 断ったときは、実績も定義も変えず、ファイルも足さない。
  const denied = async (action, reason, exit) => { const before = snapshot(root); const result = await refused(action(), reason, exit); assertUnchanged(before, snapshot(root)); return result }
  return { root, folder, place, files, meta, run_id, load, save, define, command, json, start, append, finish, select, render, sheet, local, denied }
}

describe('deep-test 再テストの対象と、実行の記録', { concurrency: 4, skip }, () => {
  test('最新の結果とモードから、表のとおりに対象を選び、レベルの順に並べる。下書きは分け、廃止は外す。実績は変えない', async t => {
    const delay = row('TC-PERF-001', '遅延'), retired = row('TC-SEC-001', '廃止', { deprecated: true })
    const draft = row('TC-UNIT-009', '下書き', { review_status: 'draft' }), late = row('TC-SEC-009', '下書き', { review_status: 'draft' })
    const p = records(t, [first, system, unit, delay, second, retired, manual, late, draft], ['pass', 'fail', 'blocked', 'skipped', 'na', 'fail'])
    const before = snapshot(p.root)
    const full = await p.select()
    assert.deepEqual([full.cases, full.draft_cases, full.excluded_deprecated], [ids([unit, first, manual, system, delay]), ids([draft, late]), [retired.id]])
    const again = await p.select('ng-only')
    assert.deepEqual([again.cases, again.draft_cases], [ids([unit, manual, system, delay]), ids([draft, late])])
    const chosen = await p.select('ids', ids([system, second, retired]))
    assert.deepEqual([chosen.cases, chosen.excluded_deprecated], [ids([second, system]), [retired.id]])
    assert.match(chosen.warnings.join(' '), / na/)
    const { latest_fails, runs: [run] } = await p.json(p.command('summary'))
    assert.deepEqual([latest_fails.map(item => item.case_id), run.counts.fail, run.recorded, run.scope_size], [[system.id], 1, 5, 5])
    assertUnchanged(before, snapshot(p.root))
  })

  test('人の承認で示す件数は、ケースの定義から数えられる', async t => {
    const p = records(t, [unit, manual, { ...first, automation: 'manual-assist' }, exploration, { ...system, destructive: true }])
    const details = Object.values((await p.select()).details)
    assert.deepEqual(details.map(item => item.automation).sort(), ['exploratory', 'manual-assist', 'manual-assist', 'playwright', 'test-framework'])
    assert.equal(details.filter(item => item.destructive).length, 1)
  })

  test('改訂した下書きでは始められない。明示して始めたときは、下書きと分かる形で残る', async t => {
    const revised = row('TC-FUNC-003', '改訂済み', { review_status: 'draft', revision: 2 })
    const p = records(t, [first, revised], ['blocked', 'fail'])
    const chosen = await p.select('ng-only')
    assert.deepEqual(chosen.draft_cases, [revised.id])
    assert.ok(chosen.warnings.some(text => text.includes('改訂')))
    await p.denied(() => p.start([first.id, revised.id], 'ng-only'), /draft/, 2)
    const { run_id } = await p.json(p.start([revised.id], 'ids', '--allow-draft'))
    const { resumable_runs: [candidate] } = await p.json(p.command('validate'))
    assert.deepEqual([candidate.missing, candidate.draft_cases], [[revised.id], [revised.id]])
    // 途中で承認の状態が変わったら、記録しない。
    p.define([first, { ...revised, review_status: 'approved' }])
    await p.denied(() => p.append(run_id, outcome(revised.id, 'pass', { case_revision: 2 })), /review_status/, 2)
  })

  test('終わっていない実行が 1 つでもあれば、全て示して、新しく始めない', async t => {
    const p = records(t, [unit, first], ['pass'], { state: 'interrupted' })
    const data = JSON.parse(p.load('results'))
    data.runs.push({ ...data.runs[0], run_id: 'R20250110-111200', status: 'in_progress' })
    p.save('results', data)
    const { stdout } = await p.denied(() => p.start([first.id]), /未完了/, 2)
    assert.deepEqual(JSON.parse(stdout), { ok: false, run_id: null, active_runs_warning: data.runs.map(run => run.run_id) })
  })

  test('中断した実行は、開始時の定義と 1 つでも違えば、再開も記録も完了もできない。書く順番だけの違いは問わない', async t => {
    const p = records(t, [unit, first, second])
    const { run_id } = await p.json(p.start(ids([unit, first])))
    await succeeds(p.append(run_id, outcome(unit.id)))
    assert.equal((await p.json(p.finish(run_id))).status, 'interrupted')
    await p.denied(() => p.append(run_id, outcome(first.id, 'pass', { case_revision: 2 })), /case_revision/, 2)
    for (const [field, rows] of [
      ['revision', [unit, { ...first, revision: 2 }]], ['review_status', [unit, { ...first, review_status: 'draft' }]], ['deprecated', [unit, { ...first, deprecated: true }]],
      ['revision', [{ ...unit, revision: 2 }, first]], ['sha256', [unit, { ...first, expected: '別の期待値' }]], ['sha256', [unit, { ...first, steps: [...first.steps].reverse() }]],
      ['sha256', [{ ...unit, destructive: true }, first]], ['定義', [unit]]
    ]) {
      p.define(rows)
      const { ok, resumable_runs, violations: [violation] } = JSON.parse((await p.denied(() => p.command('validate', ['--run-id', run_id]), /./, 2)).stdout)
      assert.deepEqual([ok, resumable_runs, violation.type], [false, [], 'scope_snapshot_mismatch'])
      assert.ok(violation.detail.join(' ').includes(field), `${field}: ${violation.detail}`)
      await p.denied(() => p.append(run_id, outcome(first.id, 'pass', { case_revision: rows[1]?.revision ?? 1 })), /scope_snapshot_mismatch/, 2)
    }
    // 項目とケースの並びが違うだけなら、同じ定義とみなす。対象に入っていないケースの改訂も妨げない。
    p.define([Object.fromEntries(Object.entries(first).reverse()), unit, { ...second, revision: 2 }])
    assert.deepEqual((await p.json(p.command('validate'))).resumable_runs[0].missing, [first.id])
    await succeeds(p.append(run_id, outcome(first.id)))
    p.define([unit, { ...first, revision: 2 }])
    await p.denied(() => p.finish(run_id), /scope_snapshot_mismatch/, 2)
    // やめることは、いつでも記録できる。
    assert.equal((await p.json(p.finish(run_id, '--status', 'aborted'))).status, 'aborted')
  })

  test('YAML の日付と、文字で書いた同じ日付を、同じ定義とみなす', async t => {
    const p = records(t, [first])
    writeFileSync(p.files.cases, [`meta: ${JSON.stringify(p.meta)}`, 'cases:', `  - id: ${first.id}`, ...Object.entries(first).filter(([key]) => key !== 'id').map(([key, value]) => `    ${key}: ${JSON.stringify(value)}`), '    updated_at: 2026-12-19T10:11:00+09:00', '    data:', '      order: 2', '      day: 2026-12-19', ''].join('\n'))
    const { run_id } = await p.json(p.start([first.id]))
    p.define([{ ...first, data: { day: '2026-12-19', order: 2 }, updated_at: '2026-12-19T10:11:00+09:00' }])
    await succeeds(p.append(run_id, outcome(first.id)))
    assert.equal((await p.json(p.finish(run_id))).status, 'completed')
  })

  test('足りない不合格の記録は、足りない項目を示して断る。同じケースを二重に記録しない。対象に無いケースも断る', async t => {
    const p = records(t, [first, second, system], ['pass'], { state: 'in_progress' })
    const { stderr } = await p.denied(() => p.append(p.run_id, outcome(second.id, 'fail', { defect: { severity: 'medium', test_data: '明細 21 件' }, evidence: [] })), /reproduction_steps/, 2)
    assert.match(stderr, /evidence/)
    await succeeds(p.append(p.run_id, outcome(second.id, 'fail')))
    await p.denied(() => p.append(p.run_id, outcome(second.id)), /上書き不可/, 2)
    await p.denied(() => p.append(p.run_id, outcome('TC-ITA-001')), /scope/, 2)
    await succeeds(p.append(p.run_id, outcome(system.id)))
    assert.equal((await p.json(p.finish(p.run_id))).status, 'completed')
    assert.equal((await p.json(p.command('validate'))).ok, true)
    await p.denied(() => p.command('validate', ['--run-id', 'R20260717-999999']), /run が見つかりません/, 1)
  })

  test('やり直した分は新しい実行に足され、前の記録は残り、最新の結果だけが替わる', async t => {
    const p = records(t, [first, second, system], ['pass', 'fail', 'fail'])
    const { cases } = await p.select('ids', ids([system, second]))
    const { run_id } = await p.json(p.start(cases, 'ids'))
    assert.notEqual(run_id, p.run_id)
    for (const id of cases) await succeeds(p.append(run_id, outcome(id, 'fail', { defect: { ...defect, reproduction_steps: ['検証環境で実行', '確定'] } })))
    assert.equal((await p.json(p.finish(run_id))).status, 'completed')
    const { details } = await p.select()
    assert.deepEqual([first, second, system].map(item => details[item.id].latest_run_id), [p.run_id, run_id, run_id])
    assert.ok(p.load('results').includes('一覧を開く') && p.load('results').includes('検証環境で実行'))
    const { latest_fails, levels: { functional } } = await p.json(p.command('summary'))
    assert.deepEqual([latest_fails.map(item => [item.case_id, item.severity]).sort(), functional.pass, functional.fail], [[[second.id, 'medium'], [system.id, 'medium']], 1, 1])
  })
})

describe('deep-test 壊れた記録と、書き込み先', { concurrency: 4, skip }, () => {
  test('ケースの定義と実績の対象が違えば、どの書き込みも断る', async t => {
    const p = records(t, [unit, first], ['pass'], { state: 'in_progress' })
    p.save('results', { ...JSON.parse(p.load('results')), meta: { ...p.meta, target: 'separate' } })
    for (const action of [
      () => p.command('init'), () => p.start([first.id]), () => p.append(p.run_id, outcome(first.id)), () => p.finish(p.run_id, '--status', 'aborted'),
      () => p.command('annotate', ['--case-id', unit.id, '--text', '確認']), () => p.command('annotate', ['--text', '注釈'])
    ]) await p.denied(action, /meta\.target/, 1)
  })

  test('対象の違い・印の型・状態の綴りの誤りは、集計・検証・報告書のどれでも断り、合格に数えない', async t => {
    for (const [field, change, rows] of [
      [/meta\.target/, data => { data.meta = { ...data.meta, target: 'different' } }, [first]],
      [/deprecated.*真偽値/, () => {}, [{ ...first, deprecated: 'false' }]],
      [/results\[0\]\.status/, data => { data.results[0].status = data.latest[first.id].status = 'fial' }, [first]],
      [/latest\[TC-FUNC-001\]\.status/, data => { data.latest[first.id].status = 'fial' }, [first]]
    ]) {
      const p = records(t, rows, ['fail'])
      const data = JSON.parse(p.load('results'))
      change(data)
      p.save('results', data)
      for (const action of ['validate', 'summary']) await p.denied(() => p.command(action), field, 1)
      for (const kind of ['markdown', 'excel']) await p.denied(() => p.render(kind), field, 2)
      await p.denied(p.local)
    }
  })

  test('報告書の出力先に、実績やケースの定義を指定しても、上書きしない', async t => {
    const p = records(t, [first, second], ['pass', 'pass'])
    await p.denied(() => p.render('markdown', p.files.results), /出力先/, 2)
    await p.denied(() => p.render('excel', p.files.cases), /出力先/, 2)
    assert.match(await succeeds(p.render()), /総合判定: PASS/)
    // 同じ名前の報告書は、作り直せる。
    assert.match(await succeeds(p.render()), /pass 2 \//)
  })

  test('証跡が失われたら検証で見つける。伏せていない値があれば、報告せず、値も出さない', async t => {
    const p = records(t, [second], ['fail'])
    const file = join(p.place, proof)
    assert.equal((await p.json(p.command('validate'))).ok, true)
    renameSync(file, `${file}.saved`)
    const { violations: [violation] } = JSON.parse((await p.denied(() => p.command('validate'), /./, 2)).stdout)
    assert.deepEqual([violation.type, violation.case_id], ['evidence_file_missing', second.id])
    writeFileSync(file, ['Bearer', 'X'.repeat(24)].join(' '))
    const { stdout, stderr } = await p.denied(p.local, /masking/)
    assert.doesNotMatch(stdout + stderr, /XXXX/)
  })

  test('手順書と実走の入口の形で伏せた値があっても、手元の報告書を作れる', async t => {
    const p = records(t, [second], ['pass']), data = JSON.parse(p.load('results'))
    const actual = 'password=******** と password: P@ss****d!99 と token=a1b2****a7b8 と Bearer ******** と パスワード「P@ss****d!99」'
    data.results[0].actual = actual
    p.save('results', data)
    const { report } = await p.json(p.local())
    assert.ok(readFileSync(join(p.folder, report), 'utf8').includes(actual))
  })
})

describe('deep-test 証跡に置かない物', { concurrency: 4, skip }, () => {
  test('種類の見分けは、記録（Python）とアーカイブ（Node.js）で同じ。伏せた値と、値の無い画面は置いてよい', async t => {
    const folder = temporary(t), files = putSamples(folder)
    // 中身を全ては見ない大きさの物。文書と zip は確かめられないので置けない。画像は、大きくても値を含む形にならない。
    for (const [name, kind] of [['large.log', '大きすぎて確かめられない記録'], ['large.ZIP', '大きすぎて確かめられない記録'], ['large.png', null]]) {
      const file = join(folder, name)
      writeFileSync(file, '')
      truncateSync(file, 32 * 1024 * 1024 + 1)
      files.push({ name, file, kind })
    }
    const paths = files.map(({ file }) => file)
    const { privateKind } = await import(pathToFileURL(at('scripts/run/private-files.mjs')).href)
    const source = "import sys, json\nsys.stdout.reconfigure(encoding='utf-8')\nsys.path.insert(0, sys.argv[1])\nfrom private_files import private_kind\nprint(json.dumps([private_kind(path) for path in sys.argv[2:]]))"
    const told = JSON.parse(await succeeds(launch(python, ['-B', '-c', source, at('scripts/common'), ...paths], { cwd: home, env: isolated })))
    const expected = files.map(({ name, kind }) => [name, kind])
    assert.deepEqual(files.map(({ name }, i) => [name, told[i]]), expected)
    assert.deepEqual(files.map(({ name, file }) => [name, privateKind(file)]), expected)
  })

  test('記録では、種類を示して断る。値は出さず、実績を変えない', async t => {
    const p = records(t, [first, second]), { run_id } = await p.json(p.start(ids([first, second])))
    putSamples(join(p.place, 'evidence'))
    const withheld = samples.filter(([, , kind]) => kind)
    // 結果と defect のどちらに挙げても断る。まとめて挙げれば、全ての種類を 1 度に示す。
    const { stderr } = await p.denied(() => p.append(run_id, outcome(first.id, 'pass', { evidence: withheld.map(([name]) => `evidence/${name}`) })), /入り得る物は置けません/, 2)
    for (const [name, , kind] of withheld) assert.ok(stderr.includes(`evidence/${name}（${kind}）`), name)
    assert.ok(!stderr.includes(typed))
    await p.denied(() => p.append(run_id, outcome(second.id, 'fail', { defect: { ...defect, evidence: ['evidence/trace.zip'] } })), /evidence\/trace\.zip（トレース）/, 2)
    await succeeds(p.append(run_id, outcome(first.id, 'pass', { evidence: samples.filter(([, , kind]) => !kind).map(([name]) => `evidence/${name}`) })))
  })

  test('記録済みの実績にあれば、検証は通すが警告する', async t => {
    const p = records(t, [first, second], ['pass', 'fail'])
    putSamples(join(p.place, 'evidence'))
    const data = JSON.parse(p.load('results'))
    data.results[0].evidence = ['evidence/trace.zip', proof]
    data.results[1].defect.evidence = ['evidence/stdout.txt']
    p.save('results', data)
    const { ok, warnings } = await p.json(p.command('validate'))
    assert.deepEqual([ok, warnings.length], [true, 2])
    assert.match(warnings[0], /TC-FUNC-001.*trace\.zip（トレース）/)
    assert.match(warnings[1], /TC-FUNC-002.*stdout\.txt（入力した値を含む記録）/)
    assert.ok(!warnings.join('').includes(proof))
  })

  test('利用者が渡した録画は、本人が確かめたと書いてあるものだけを受け付ける。ほかの物は、同じ所に書いても受け付けない', async t => {
    const p = records(t, [first, second, system]), { run_id } = await p.json(p.start(ids([first, second, system])))
    putSamples(join(p.place, 'evidence'))
    const mine = 'evidence/screen recording.MP4', other = 'evidence/record.mov', confirmed = (...paths) => ({ extras: { confirmed_recordings: paths } })
    const { stderr } = await p.denied(() => p.append(run_id, outcome(first.id, 'pass', { evidence: [mine] })), /screen recording\.MP4（動画）/, 2)
    assert.match(stderr, /confirmed_recordings/)
    await p.denied(() => p.append(run_id, outcome(first.id, 'pass', { evidence: [mine, other], ...confirmed(mine) })), /record\.mov（動画）/, 2)
    await p.denied(() => p.append(run_id, outcome(first.id, 'pass', { evidence: ['evidence/trace.zip'], ...confirmed('evidence/trace.zip') })), /trace\.zip（トレース）/, 2)
    await succeeds(p.append(run_id, outcome(first.id, 'pass', { evidence: [mine, proof], ...confirmed(mine) })))
    await succeeds(p.append(run_id, outcome(second.id, 'fail', { evidence: [mine], defect: { ...defect, evidence: [mine], ...confirmed(mine) } })))
    await succeeds(p.append(run_id, outcome(system.id)))
    await succeeds(p.finish(run_id))
    const { ok, warnings } = await p.json(p.command('validate'))
    assert.deepEqual([ok, warnings], [true, []])
  })

  test('報告書と手動の手順書に写す文は、どの項目でも、秘密の値を、先頭と末尾の 4 文字だけを残して伏せる', async t => {
    const mask = value => `${value.slice(0, 4)}****${value.slice(-4)}`
    const bearer = 'x1'.repeat(12), texts = [
      [`password=${typed} が表示された`, `password=${mask(typed)}`], [['Bearer', bearer].join(' '), `Bearer ${mask(bearer)}`],
      [`Call log - fill("${typed}")`, mask(typed)], [`画面 textbox "パスワード": ${typed}`, mask(typed)]
    ]
    const rows = texts.map((_, i) => ({ ...manual, id: `TC-FUNC-01${i}` })), p = records(t, rows, rows.map(() => 'pass'))
    // Excel は、全てのシートのセルを改行でつないで読む。
    const cells = async file => succeeds(launch(python, ['-B', '-c', "import sys, openpyxl\nsys.stdout.reconfigure(encoding='utf-8')\nfor sheet in openpyxl.load_workbook(sys.argv[1]).worksheets:\n    for row in sheet.iter_rows(values_only=True):\n        print(*(value for value in row if value is not None), sep='\\n')", file], { cwd: home, env: isolated }))
    const inspect = (text, place, times) => {
      for (const value of [typed, bearer]) assert.ok(!text.includes(value), `${place} に秘密の値がある`)
      for (const [, shown] of texts) assert.ok(text.split(shown).length > times, `${place}: ${shown}`)
    }
    const data = JSON.parse(p.load('results')), clean = structuredClone(data)
    const both = async (place, times) => {
      const told = await succeeds(p.render())
      assert.match(told, /\[MASKED\]/)
      inspect(readFileSync(join(p.folder, 'report.md'), 'utf8'), `${place}（Markdown）`, times)
      await succeeds(p.render('excel'))
      inspect(await cells(join(p.folder, 'report.xlsx')), `${place}（Excel）`, times)
    }
    for (const [i, [text]] of texts.entries()) data.results[i].actual = text
    p.save('results', data)
    await both('実際の結果', 1)
    // 理由・再現手順・検証データ・補足・所見。検証データは、項目の名前から秘密と分かる値も伏せる。
    const lines = texts.map(([text]) => text), rest = structuredClone(clean)
    Object.assign(rest.results[0], { status: 'fail', evidence: [proof], defect: { ...defect, reproduction_steps: lines, test_data: { password: typed, 入力: lines.join(' / ') }, extras: { stack_trace: lines.join(' / ') } } })
    Object.assign(rest.results[1], { status: 'skipped', reason: lines.join(' / ') })
    rest.results[2].extras = { session_findings: lines }
    for (const i of [0, 1]) rest.latest[rows[i].id].status = rest.results[i].status
    rest.annotations = lines.map(text => ({ case_id: null, run_id: null, source: 'レビュー', text }))
    p.save('results', rest)
    await both('実績のほかの文', 4)
    // ケースの定義と、実行環境。題名は、不合格の一覧と詳細にも出る。
    clean.runs[0].environment = texts.map(([text]) => text).join(' / ')
    p.save('results', clean)
    p.define(rows.map((item, i) => ({ ...item, title: texts[i][0], steps: ['開く', texts[i][0]], expected: texts[i][0] })))
    await both('ケースの定義と実行環境', 4)
    assert.match(readFileSync(join(p.folder, 'report.md'), 'utf8'), /機微情報マスキング適用ケース[\s\S]*TC-FUNC-010[\s\S]*runs\[R20250110-101100\]/)
    const sheet = (await succeeds(p.sheet(ids(rows)))).trim()
    inspect(readFileSync(sheet, 'utf8'), '手順書', 1)
  })
})

describe('deep-test 報告書と手順書の伏せ字', { concurrency: 4, skip }, () => {
  test('名前から秘密と分かる値は、日本語の書き方でも、トークンや Cookie でも伏せる。説明の文は、そのまま残す', async t => {
    const word = ['P@ss', 'w0rd!', '99'].join(''), key = ['a1b2', 'c3d4', 'e5f6', 'a7b8'].join(''), easy = ['Test', '1234'].join(''), letters = ['open', 'sesame'].join(''), padded = ['q83v', 'EjRW', 'eJCr', 'ze8='].join('')
    const odd = [['admin', 'admin1'].join('/'), ['', 'abc12345'].join('/'), ['[abc]', '1234'].join(''), ['{abc', '12345}'].join(''), ['<secret', '12>'].join(''), ['%secret', '1%'].join(''), ['Admin', '2026.com'].join('@'), ['JWT', 'secret1'].join(''), ['TC-', '2026abc'].join(''), ['Pass', 'word1', 'md'].join('.'), ['$ecret', '2026'].join(''), ['~tilde', '1234'].join(''), ['(abc)', '1234'].join(''), ['[test-', '1234]'].join('')]
    const hide = [
      `パスワード: ${word}`, `パスワード「${word}」を入れる`, `パスワードに${word}を入れる`, `パスワード：${word}`, `パスワード欄に ${word} を入力`, `password=${word}`,
      `token=${key}`, `アクセストークン: ${key}`, `api_key: '${key}'`, `session=${key}`, `Set-Cookie: connect.sid=${key}; Path=/; HttpOnly`,
      `PW: ${word}`, `シークレット: ${key}`, `認証コード: ${key}`, `セッション ID: ${key}`, `API key: ${key}`, `パスワード（${word}）を入力`, `「パスワード」欄に「${word}」を入力する`, `パスワードを ${easy} に変更する`, `password: ${letters}`, `シークレット: '${padded}'`, `password=${padded}`, `パスワード: \`${word}\``, `{"user":"x","password":"${word}"}`, `/reset?token=${key}&next=1`,
      // 場所・置き換えの印・方式の名前・資料・ID に似ていても、全体がその形でなければ値とみる
      ...odd.map(value => `パスワード: ${value} を入れる`)
    ]
    const keep = [
      'パスワード: 8 文字以上 64 文字以下', 'パスワード：未入力', 'パスワードは8文字以上20文字以内', 'パスワードに 7 文字の値を入れると、誤りの文が出る', 'パスワード: E2E_PASS（環境変数の名前）', 'パスワードリセットURLは https://example.invalid/reset1',
      'トークンは 30 分で切れる', 'tokenの有効期限は 2026-12-31T23:59:59Z', 'Cookie に HttpOnly と Secure が付く', 'Cookie: SameSite=Lax', 'Cookieは Max-Age=3600 が付く', 'cookie に rememberMe=1 が付く', 'session_timeout_minutes=30', 'セッションの ID が、ログインの前後で変わる',
      // 伏せた後の値
      'パスワード「P@ss****d!99」', 'token=a1b2****a7b8', 'Cookie: connect.sid=********', 'API key secret=********'
    ]
    const p = records(t, [{ ...manual, steps: [...hide, ...keep] }], ['fail']), data = JSON.parse(p.load('results'))
    data.results[0].defect = { ...defect, reproduction_steps: [...hide, ...keep] }
    p.save('results', data)
    await succeeds(p.render())
    for (const file of [join(p.folder, 'report.md'), (await succeeds(p.sheet([manual.id]))).trim()]) {
      const lines = readFileSync(file, 'utf8').split('\n')
      assert.deepEqual(lines.filter(line => [word, key, easy, letters, padded, ...odd].some(value => line.includes(value))), [])
      for (const text of keep) assert.ok(lines.some(line => line.includes(text)), text)
      // 伏せた所のほかは変えない。
      for (const shown of [`パスワード「${word.slice(0, 4)}****${word.slice(-4)}」を入れる`, `connect.sid=${key.slice(0, 4)}****${key.slice(-4)}; Path=/; HttpOnly`]) assert.ok(lines.some(line => line.includes(shown)), shown)
    }
  })

  test('値の後ろに、取り方の文や、別の伏せ字が続いても、値だけを伏せる。伏せた後の文は、もう 1 度通しても変わらない', async t => {
    const long = ['Kd83jfLq02', 'mXv7Rt5YbN', '1cZ9wQ4eHs', '6pUa3GtVx8'].join(''), key = ['a1b2', 'c3d4', 'e5f6', 'a7b8'].join(''), word = ['P@ss', 'w0rd!', '99'].join(''), easy = ['Test', '1234'].join('')
    const padded = ['qLvE', 'jRWe', 'JCrz', 'ehgT', 'Qw=='].join(''), jwt = ['eyJhbGciOiJI', 'eyJzdWIiOiIx', 'c2lnbmVk'].join('.'), letters = ['open', 'sesame'].join('')
    const made = v => [
      // 値を使って取る・読む・見る
      `ログアウト前の Cookie: sid=${v(long)} で取得すると、200 が返った`, `トークンは ${v(long)} から読み取った`, `トークン: ${v(key)} で読み取る`, `セッション ID: ${v(key)} から取得した`, `パスワード: ${v(word)} を参照`, `トークンは ${v(key)} という名前`,
      // 後ろに、別の値の伏せ字が続く JSON・URL・文
      `{"refreshToken":"${v(long)}","accessToken":"${v(jwt)}"}`, `/verify?token=${v(long)}&email=********`, `パスワード:${v(word)}、トークン:a1b2****e5f6`, `パスワード=${v(word)},token=a1b2****e5f6`,
      // 末尾が = の値。英字だけでも伏せる
      `{"refreshToken":"${v(padded)}","expiresIn":3600}`, `token=${v(padded)}&page=1x`, `cookie: ${v(padded)}`, `cookie: '${v(padded)}'`,
      // Cookie の 2 つ目以降の値と、値が続く文
      `Cookie: theme=dark; sid=${v(key)}; lang=ja`, `Set-Cookie: a=1; Expires=Wed, 21 Oct 2026 07:28:00 GMT, sid=${v(key)}; Path=/; HttpOnly`, `Cookie が sid=${v(key)} から sid=${v(long)} に変わる`, `パスワードを「${v(word)}」から「${v(easy)}」に変更する`,
      // 表の中、空白や助詞で続く値、コードと JSON の中の引用符、長い値
      `| パスワード               | ${v(word)} |`, `パスワード ${v(easy)} でログインする`, `パスワードの「${v(word)}」を入れる`, `パスワード欄へ、${v(word)} を入力する`, `{\\"token\\":\\"${v(long)}\\",\\"x\\":1}`, `session["token"] = "${v(long)}"`,
      `パスワード「${v(word)} など」`, `password: '${v(['Summer', '26x!'].join("'"))}'`, `トークン（「${v(long)}」）`, `(トークン: ${v(key)})`, `"password": "${v('ab\\", cd1234x')}", "x": 1`, `password is ${v(word)}`,
      // 理由の文に混ざる値と、理由に見えるだけの文
      `Password: the value ${v(key)} was rejected, token expired`, `"password": "${v(`invalid value ${key}`)}"`, `password: "${v('open sesame is invalid')}"`, `password: "${v('the new value')}"`, `page.fill('#password', '${v(word)}')`, `page.getByLabel('パスワード').fill('${v(word)}')`, 'password: required, token: x, order-2026-A1',
      // 「を入力:」と続く名前、: の後の改行（次の行が値だけのとき）、日本語の名前
      `パスワードを入力: ${v(word)}`, `取得したトークン:\n${v(long)}`, `API キー: ${v(key)}`, `APIキー：${v(key)}`, `API キーに ${v(key)} を入れる`, `アクセスキー: ${v(key)}`, `クッキー: theme=dark; sid=${v(key)}`,
      // 数字の無い乱数と、数字の無い長い値
      `トークン: ${v(padded.slice(0, -2))}`, `token: ${v('opensesameopendoors==')}`, `token: ${v(letters.repeat(31))} の後`,
      `パスワード（変更後）: ${v(word)}`, `トークン → ${v(key)}`, `API key: Basic ${v(key)}`, `{"session":{"id":"${v(key)}","userId":"user-0001","status":"active"},"x":"order-2026-A1"}`, `パスワード: ["${v(word)}", "${v(long)}"]`,
      `"password": "${v(letters)}"`, `Authorization: Token ${v(letters)}`, `パスワード: ${v(['Summer', '26x!'].join("'"))}`, `token: ${v(long.repeat(9))} の後`
    ]
    const before = made(value => value), after = made(value => value.length <= 8 ? '********' : `${value.slice(0, 4)}****${value.slice(-4)}`)
    for (const [lines, told] of [[before, /\[MASKED\]/], [after, /^(?![\s\S]*\[MASKED\])/]]) {
      const p = records(t, [{ ...manual, steps: lines }], ['fail']), data = JSON.parse(p.load('results'))
      data.results[0].defect = { ...defect, reproduction_steps: lines }
      p.save('results', data)
      assert.match(await succeeds(p.render()), told)
      for (const file of [join(p.folder, 'report.md'), (await succeeds(p.sheet([manual.id]))).trim()]) {
        // 値の中の改行は、報告書では <br>、手順書では空白になる。
        const flat = text => text.replace(/<br>|\n/g, ' '), text = flat(readFileSync(file, 'utf8'))
        assert.deepEqual(after.filter(line => !text.includes(flat(line))), [], '値の範囲が違うか、値のほかを変えた')
      }
    }
  })

  test('入口が残した不合格の理由は、報告書と手順書でも伏せない。理由に使う語の一覧は、入口と同じ', async () => {
    const source = `import json, sys
sys.dont_write_bytecode = True
sys.path[:0] = sys.argv[1:3]
import generate_manual_sheet, report_model
texts = json.loads(sys.stdin.read())
print(json.dumps([[module.mask_secrets_in_text(text)[0] for text in texts] for module in (report_model, generate_manual_sheet)]))`
    const places = ['skills/test-report/scripts/report', 'skills/orchestrator-test/scripts/manual'].map(path => at(path))
    const answers = JSON.parse(await succeeds(launch(python, ['-B', '-c', source, ...places], { cwd: home, env: isolated, input: JSON.stringify(reasons) })))
    assert.deepEqual(answers, [reasons, reasons])
    const words = (file, shape) => [...readFileSync(at(file), 'utf8').matchAll(shape)].map(([, list]) => list.match(/[a-z_]+/g))
    const entry = words('scripts/run/named-values.mjs', /Words = new Set\(`([^`]*)`/g)
    assert.equal(entry.length, 2)
    assert.deepEqual(words('scripts/common/named_values.py', /= frozenset\(\(([^)]*)\)/g), entry)
  })

  test('値の代わりに書いた、取り方・保管先・変数・場所・ケースの ID は伏せない。手順書のとおりに手順を実行できる', async t => {
    const keep = [
      'パスワードは docs/test-accounts-v2.md を参照する', 'パスワードは accounts-2026.xlsx の 3 行目', 'パスワード: test-account-1 の保管先を参照', 'トークンは /api/v1/auth/login で取得する', 'token: /oauth2/v1/token に POST する', 'トークンは TC-SEC-001 の手順で作る', '認証コードは test01@example.invalid に届く',
      'パスワードに ${E2E_PASS1} の値を入れる', 'パスワードは `E2E_PASS1` の値を使う', 'パスワードに {{password1}} を入れる', 'password: ${E2E_PASS1}', 'password: $E2E_PASS1', 'password: process.env.E2E_PASS1',
      'パスワードは [A-Za-z0-9]{8,} に一致する', 'Cookie は __Host-session2 という名前で付く', 'Cookie が __Secure-id2 で付く', 'トークンは 2026-12-27T10:00:00Z に切れる', 'トークン（JWT/RS256）', 'password: must contain 8 characters', 'password: 必須です',
      'パスワードは vault-prod-01 から取得する', 'パスワード: <E2E_PASS1 の値>', 'トークンは R20250110-101100 の実行で得た値', 'トークンの検証は src/auth/jwt2.ts:120-140 で行う', 'Cookie は `${SESSION_DIR}/cookies2.txt` に置く', 'テーマトークンは `--color-primary-500` を使う',
      'Authorization: Bearer {accessToken}', 'Authorization: Bearer authentication required', 'apiKey=***REDACTED***', 'パスワードのハッシュは argon2id で作る', 'パスワードは .env.e2e1 に書く', 'パスワードは C:\\work\\accounts2.xlsx にある', 'トークンは v2.10.1-beta2 から短くなった', 'トークンは HS256 で署名する', '| TC-FUNC-001 | pass | playwright-1.61.0 |',
      "getByLabel('Password:').first2()", 'Password: <input name="p1"/>', '/reset?token=[object%20Object]', 'Cookieの送り先は https://example.invalid/api/v2/session?lang=ja#top1',
      // 不合格の理由。入口が残した文を、そのまま写せる
      '"password": "too_short"', '"password": "Password is required"', '"password"\x3a "PasswordExpired"', '"password": null', '"password": Any<String>', 'Password: 8〜64文字', 'Password: 10:00:00', '"session": "expired"', 'password: 8 文字以上', 'パスワード: "8 characters minimum"', 'pass evidence/TC-FUNC-001-01.png', 'pass chromium-1234', 'トークンは API2 で取る'
    ]
    // 検証データは、項目の名前と組み合わせても見る。
    const test_data = { password: '${E2E_PASS1}', ['token']: 'docs/test-accounts-v2.md' }
    const p = records(t, [{ ...manual, steps: keep, data: 'パスワード: ${E2E_PASS1}' }], ['fail']), data = JSON.parse(p.load('results'))
    data.results[0].defect = { ...defect, reproduction_steps: keep, test_data }
    p.save('results', data)
    assert.doesNotMatch(await succeeds(p.render()), /\[MASKED\]/)
    for (const [file, more] of [[join(p.folder, 'report.md'), Object.values(test_data)], [(await succeeds(p.sheet([manual.id]))).trim(), ['パスワード: ${E2E_PASS1}']]]) {
      const text = readFileSync(file, 'utf8')
      for (const line of [...keep, ...more]) assert.ok(text.includes(line), line)
      assert.ok(!text.includes('****'), '伏せた所がある')
    }
  })
})

describe('deep-test 長い文の伏せ字と見分け', { concurrency: 4, skip }, () => {
  test('報告書の伏せ字と、証跡の見分けは、同じ並びの長い繰り返しでも、長さに比例する時間で終わる', async t => {
    // 1 つでも長さの 2 乗になると、制限の時間を大きく超える。混んだ端末で待たされた時間を数えないよう、処理が動いた時間で測る。
    // Python の側は、終わらなくなったときのために、2 分たったら止める。
    const units = ['a', 'a1', ' ', 'token', 'token=', 'パスワード', 'パスワードは', 'パスワード「', 'cookie=a=', 'session=a=b;', '"token":{"a":["x",', 'password=', 'session-', 'pass ', '- fill("', 'textbox "pass ', '\\', 'A_', 'aB1/', '{a', '[a', 'a@', 'パスワード」に'], heads = ['', 'textbox "pass ', 'cookie=', 'token', 'パスワードは ']
    const source = `import faulthandler, json, sys, time
faulthandler.dump_traceback_later(120, exit=True)
sys.path[:0] = sys.argv[1:3]
import report_model, private_files
for text in json.loads(sys.stdin.read()):
    report_model.mask_secrets_in_text(text)
    private_files._kind_of(text.encode("utf-8"))
print(round(time.process_time() * 1000))`
    const texts = size => heads.flatMap(head => units.map(unit => head + unit.repeat(size / unit.length) + '****'))
    const spent = Number(await succeeds(launch(python, ['-B', '-c', source, at('skills/test-report/scripts/report'), at('scripts/common')], { cwd: home, env: isolated, input: JSON.stringify(texts(100_000)) })))
    assert.ok(spent > 0, '検体の確かめ: 動いた時間を受け取っている')
    within(spent, 40_000, 'Python の側')
    const { privateKind } = await import(pathToFileURL(at('scripts/run/private-files.mjs')).href), folder = temporary(t), began = worked()
    for (const [i, text] of texts(400_000).entries()) { const file = join(folder, `${i}.txt`); writeFileSync(file, text); privateKind(file); inTime(began, 40_000, 'Node.js の側') }
  })
})

describe('deep-test 実行の結果から、報告書まで', { concurrency: 4, skip }, () => {
  const report = async p => { const told = await succeeds(p.render()); const text = readFileSync(join(p.folder, 'report.md'), 'utf8'); assert.equal(text.match(/^## \d\. .+/gm).length, 6); return { told, text } }

  test('不合格の観察・証跡・追加の情報が、報告書にそのまま載る', async t => {
    const probes = [
      [[unit, row('TC-UNIT-002', '合計値の不一致')], '91_stack-trace.txt', '合計値の境界で失敗', { stack_trace: 'AssertionError: 99 != 100' }, ['stack_trace', 'AssertionError: 99 != 100']],
      [[second], '90_console-log.txt', '必須項目なしで登録が完了', {}, []],
      [[row('TC-FUNC-022', '検索の探索', { automation: 'exploratory', timeout_sec: 1800 })], 'session-sheet.md', '全角空白を検索するとエラー', { session_findings: ['全角空白で検索失敗', '備考列が折り返されない'] }, ['session_findings', '全角空白で検索失敗', '備考列が折り返されない']],
      [[row('TC-ITB-003', '在庫の照合')], '93_api-response.json', '在庫応答は 8、画面は 0', {}, []],
      [[row('TC-UAT-001', '受注入力エラー', { priority: 'high' })], '91_snapshot.txt', '受注担当者が修正方法を判断できない', {}, ['受入判断は人間']],
      [[row('TC-SEC-001', '応答の記録')], 'header.txt', '応答に、指定のヘッダーがない', { owasp_category: 'A05:2021 Security Misconfiguration' }, ['owasp_category', 'A05:2021 Security Misconfiguration']]
    ]
    for (const [rows, name, actual, extras, markers] of probes) {
      const item = rows.at(-1), p = records(t, rows), evidence = [`evidence/${name}`]
      const { run_id } = await p.json(p.start(ids(rows)))
      if (rows.length === 2) await succeeds(p.append(run_id, outcome(unit.id)))
      await succeeds(p.append(run_id, outcome(item.id, 'fail', { actual, evidence, defect: { ...defect, extras, evidence, reproduction_steps: [item.title, actual] }, ...(item.automation === 'exploratory' && { executed_by: 'human-assisted' }) })))
      // 記録はできても、証跡のファイルが無い間は、検証を通らない。
      assert.equal(JSON.parse((await refused(p.command('validate'), /./, 2)).stdout).violations.find(found => found.type === 'evidence_file_missing').case_id, item.id)
      writeFileSync(join(p.place, evidence[0]), name.endsWith('.json') ? '{"stock":8}' : actual)
      await succeeds(p.finish(run_id))
      assert.equal((await p.json(p.command('validate'))).ok, true)
      const { text } = await report(p)
      for (const marker of [actual, name, ...markers]) assert.ok(text.includes(marker), `${item.id}: ${marker}`)
    }
  })

  test('証跡の無い、人の確認だけの合格は、優先度が高ければ警告し、そのことを報告書に残す', async t => {
    const p = records(t, [{ ...manual, priority: 'high' }]), actual = '人間の申告に基づく（エビデンスなし）'
    const { run_id } = await p.json(p.start([manual.id]))
    await succeeds(p.append(run_id, outcome(manual.id, 'pass', { executed_by: 'human-assisted', actual })))
    await succeeds(p.finish(run_id))
    const { ok, warnings } = await p.json(p.command('validate'))
    assert.equal(ok, true)
    assert.match(warnings.join(' '), /エビデンスがありません/)
    assert.ok((await report(p)).text.includes(actual))
  })

  test('手動の手順書は、頼んだケースだけを載せる。後で試す分は、手順書の場所と一緒に残り、次の再テストの対象になる', async t => {
    const p = records(t, [manual, first])
    const path = (await succeeds(p.sheet([manual.id]))).trim()
    const text = readFileSync(path, 'utf8')
    assert.match(text, /manual-assist 1 件/)
    assert.match(text, /記入欄/)
    assert.ok(text.includes(manual.id) && !text.includes(first.id))
    const { run_id } = await p.json(p.start([manual.id], 'ids'))
    const place = slashed(path).split('/').slice(-2).join('/')
    await succeeds(p.append(run_id, outcome(manual.id, 'skipped', { executed_by: 'human-assisted', reason: `後日確認 ${place}` })))
    assert.equal((await p.json(p.finish(run_id))).status, 'completed')
    assert.ok(p.load('results').includes(place))
    const again = await p.select('ng-only')
    assert.equal(again.details[manual.id].latest_status, 'skipped')
    await refused(p.sheet([first.id]), /対象ケースなし/, 2)
    assert.deepEqual([readdirSync(dirname(path)).length, readFileSync(path, 'utf8')], [1, text])
  })

  test('探索は、目的と時間の枠を示す形にする。見つけたことは、合格でも前提不成立でも報告書に載る', async t => {
    for (const [minutes, status, finding] of [[60, 'pass', '並び順の揺らぎ'], [30, 'pass', 'タイムボックス満了'], [60, 'blocked', '途中で環境停止']]) {
      const item = { ...exploration, timeout_sec: minutes * 60 }, p = records(t, [item, manual])
      const text = readFileSync((await succeeds(p.sheet([item.id, manual.id]))).trim(), 'utf8')
      assert.match(text, /manual-assist 1 件 \/ exploratory 1 件/)
      assert.match(text, /チャーター（探索指針）/)
      assert.match(text, /PROOF/)
      assert.ok(text.includes(`${minutes} 分`))
      const { run_id } = await p.json(p.start([item.id], 'ids'))
      await succeeds(p.append(run_id, outcome(item.id, status, { executed_by: 'human-assisted', extras: { session_findings: [finding] }, ...(status === 'blocked' && { reason: '環境停止による続行不能' }) })))
      await succeeds(p.finish(run_id))
      const { totals, latest_fails } = await p.json(p.command('summary'))
      assert.deepEqual([totals[status], latest_fails], [1, []])
      const { text: written } = await report(p)
      assert.ok(written.includes(finding) && written.includes('human-assisted'))
    }
  })

  test('実績の名前が日本語でも、初期化から報告書まで通る', async t => {
    const p = records(t, [unit, first, system], [], { name: '注文管理' })
    const other = join(dirname(p.place), 'fresh')
    mkdirSync(other)
    writeFileSync(join(other, 'test-cases.yaml'), p.load('cases'))
    const run = (action, args = [], input) => p.json(p.command(action, ['--target', 'fresh', ...args], input))
    assert.equal((await run('init')).created, true)
    const { cases } = await run('select', ['--mode', 'full'])
    const { run_id } = await run('start-run', ['--mode', 'full', '--scope', cases.join(','), '--environment', 'sample'])
    for (const id of cases) await run('record', ['--run-id', run_id, '--result-json', '-'], JSON.stringify(outcome(id)))
    assert.deepEqual([(await run('finish-run', ['--run-id', run_id])).status, (await run('validate')).ok], ['completed', true])
    const output = join(p.folder, 'fresh.md')
    assert.match(await succeeds(py(scripts.markdown, ['--cases', join(other, 'test-cases.yaml'), '--results', join(other, 'test-results.yaml'), '--output', output])), /総合判定: PASS/)
    assert.ok(existsSync(output) && readFileSync(output, 'utf8').includes('注文管理'))
  })
})
