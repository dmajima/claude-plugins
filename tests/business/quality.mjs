// Integration probes. Run only through the installed-package harness with an isolated profile.
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { readFileSync, writeFileSync, mkdirSync, existsSync, readdirSync, renameSync, openSync, closeSync } from 'node:fs'
import { join, basename } from 'node:path'
import { createHash } from 'node:crypto'
import { runInNewContext } from 'node:vm'
import { reviewCases } from './quality-review.mjs'
import { checkRunnerOutputs } from './quality-runners.mjs'

const read = file => readFileSync(file, 'utf8')
const json = (file, data) => writeFileSync(file, JSON.stringify(data))
const digest = data => createHash('sha256').update(data).digest('hex')
const types = {UNIT:'unit', FUNC:'functional', ITA:'integration-internal', ITB:'integration-external',
  SYS:'system', UAT:'uat', PERF:'performance', SEC:'security'}
const taskDir = (root, task) => join(root, '.agent/.local/work', task)

export async function run({host, installed, root, env, python, bash, cases, record}) {
  const selected = new Map(cases.map(({file, skill}) => [skill + '/' + Number(basename(file).match(/^case-(\d+)/)?.[1]), file]))
  const test = (skill, number, note, check, kind = 'component') => {
    const file = selected.get(skill + '/' + number)
    if (!file) return
    try {
      const result = check()
      if (result instanceof Promise)
        return result.then(value => record(file, kind, value, note))
      assert.ok(result != null)
      record(file, kind, result, note)
    } catch (error) {
      throw Error(host + ' ' + file + ' ' + error.message, {cause: error})
    }
  }
  let invocation = 0
  function invoke(exe, args, status = 0, input) {
    // Regular files avoid depending on socket shutdown for EOF and diagnostic delivery.
    const base = join(root,'synthetic-'+(++invocation))
    const fds = []
    let result
    try {
      writeFileSync(base+'.in',input ?? '',{flag:'wx',mode:0o600})
      fds.push(openSync(base+'.in','r'))
      fds.push(openSync(base+'.out','wx',0o600))
      fds.push(openSync(base+'.err','wx',0o600))
      result = spawnSync(exe, args, {cwd:root, env:{...env, PYTHONDONTWRITEBYTECODE:'1',
        PYTHONUTF8:'1', PYTHONIOENCODING:'utf-8'}, stdio:fds,
        windowsHide:true, timeout:30000, encoding:'utf8'})
    } finally {
      for(const fd of fds) closeSync(fd)
    }
    if (result.error) throw result.error
    const stderr = read(base+'.err').trim()
    assert.equal(result.status, status, basename(args[0]) + ' ' + stderr.slice(0, 800))
    return {stdout:read(base+'.out').trim(), stderr, exit:result.status}
  }
  reviewCases({test, root, invoke, bash, plugin:installed['deep-code-review']})
  const plugin = installed['deep-test']
  if (!plugin || !python) return
  const orch = 'deep-test:orchestrator-test'
  const scripts = join(plugin, 'skills/orchestrator-test/references/scripts')
  const manager = join(scripts, 'results/results_manager.py')
  const report = join(plugin, 'skills/test-report/references/scripts/report/generate_markdown.py')
  const excel = join(plugin, 'skills/test-report/references/scripts/report/generate_excel.py')
  const sheet = join(scripts, 'manual/generate_manual_sheet.py')
  const local = join(plugin, 'references/scripts/report/local_report.py')
  const manualName = 'manual-sheet_20261214-123456.md'
  const row = (id, title, extra = {}) => ({id, title, level:types[id.split('-')[1]], review_status:'approved',
    automation:id.startsWith('TC-UNIT')?'test-framework':'playwright', priority:'medium',
    revision:1, steps:['一覧を開く', title], expected:'一覧に反映される', ...extra})
  const unit = row('TC-UNIT-001', '集計件数')
  const first = row('TC-FUNC-001', '一覧表示')
  const second = row('TC-FUNC-002', '次のページ')
  const system = row('TC-SYS-001', '注文の確定')
  const manual = row('TC-FUNC-010', '目視で表示の欠けを確認', {automation:'manual-assist'})
  const exploration = row('TC-UAT-006', '注文登録からの探索', {automation:'exploratory', timeout_sec:3600})
  const defect = {severity:'medium', reproduction_steps:['一覧を開く','次のページ'], test_data:'明細21件', evidence:['evidence/observed.txt']}
  const outcome = (case_id, status = 'pass', extra = {}) => ({case_id, case_revision:1, status,
    executed_by:case_id.startsWith('TC-UNIT')?'test-framework':'playwright-mcp',
    ...(status === 'pass'?{actual:'一致'}:status === 'fail'?{actual:'期待と不一致', defect, evidence:defect.evidence}:{reason:'試料の前提不足'}), ...extra})

  // Seed a previous run as a JSON subset of YAML. All state transitions below use the shipped manager.
  function project(key, rows, statuses = [], state = 'completed', target = 'order-management-web') {
    const task = '20261214_01_' + key
    const dir = taskDir(root, task)
    const base = join(dir, 'inputs'), folder = join(base, target)
    mkdirSync(key === 'swapped' ? folder : join(folder, 'evidence'), {recursive:true})
    writeFileSync(join(dir, 'progress.md'), '# 合成案件\n')
    if (key !== 'swapped') writeFileSync(join(folder, 'evidence/observed.txt'), '合成試料の末尾1件が欠落\n')
    const definitions = join(folder, 'test-cases.yaml')
    const results = join(folder, 'test-results.yaml')
    const meta = {schema_version:1, target}
    json(definitions, {meta, cases:rows})
    const run_id = 'R20250110-101100'
    const runs = statuses.length ? [{run_id, mode:'full', environment:'sample',
      scope:rows.slice(0, state === 'completed' ? statuses.length : rows.length).map(r=>r.id),
      status:state, executed_at:'2025-01-10T10:11:00+09:00', finished_at:state==='completed'?'2025-01-10T10:12:00+09:00':null}] : []
    if (runs.length && state !== 'completed') {
      runs[0].scope_snapshot = Object.fromEntries(rows.map(item => {
        const fields = {destructive:false, deprecated:false, timeout_sec:120, ...item}
        const sha256 = digest(JSON.stringify(fields, Object.keys(fields).sort()))
        return [item.id, {revision:item.revision, review_status:item.review_status, sha256}]
      }))
    }
    const prior = statuses.map((s,i) => ({run_id, ...outcome(rows[i].id,s)}))
    const latest = Object.fromEntries(prior.map(r=>[r.case_id, {status:r.status, run_id, case_revision:1}]))
    if (key !== 'fresh') json(results, {meta, runs, results:prior, latest})
    const command = (cmd, args = [], exit = 0) => {
      const r = invoke(python, [manager,cmd,'--base',base,'--target',target,...args], exit)
      return exit ? r : JSON.parse(r.stdout)
    }
    const select = (mode='full', ids=[]) => command('select', ['--mode',mode,...(ids.length?['--ids',ids.join(',')]:[])])
    const begin = (scope, mode='full', status=0) => command('start-run', ['--mode',mode,'--scope',scope.join(','),'--environment','sample'], status)
    const append = (id, entry, exit=0) => {
      const path = join(dir,'result.json')
      json(path,entry)
      return command('record',['--run-id',id,'--result-json',path],exit)
    }
    const finish = id => command('finish-run',['--run-id',id])
    const validate = () => command('validate')
    const render = (exit=0) => {
      const file = join(dir,'report.md')
      const r = invoke(python,[report,'--cases',definitions,'--results',results,'--output',file],exit)
      if (exit) { assert.equal(existsSync(file),false); return r }
      const headings = read(file).match(/^## \d\. .+/gm)
      assert.equal(headings.length,6)
      const counts = r.stdout.match(/対象 \d+ \/ pass \d+ \/ fail \d+ \/ blocked \d+ \/ skipped \d+ \/ na \d+/)[0]
      return {headings, counts, verdict:r.stdout.match(/総合判定: (\S+)/)[1]}
    }
    const manualSheet = (ids,exit=0) => {
      const file = join(folder,'manual',manualName)
      const r = invoke(python,[sheet,'--cases',definitions,'--ids',ids.join(','),'--out',file],exit)
      if (exit) return r
      assert.equal(r.stdout, file.replaceAll('\\','/'))
      const body = read(file)
      for (const id of ids) assert.ok(body.includes(id))
      assert.match(body,/記入欄/)
      return {name:basename(r.stdout), sha256:digest(body.replace(/^.*生成日時.*$/m,''))}
    }
    return {task, dir, folder, definitions, results, run_id, select, begin, append, finish, validate, render, manualSheet, command}
  }
  for (const n of [2,3]) test('deep-test:local-report',n,n===2?
    '導入済みの報告処理で保存・再保存拒否・既存内容保持を確認。対話と引継ぎ先の進捗追記は対象外。':
    '実行中の試料から保存を要求し、報告なし・入力と進捗不変・証跡の非転載を確認。',()=>{
    const p = project('local'+n,[first, second, {...manual, review_status:'draft'}],['pass','fail'],n===2?'completed':'in_progress')
    const initial = readdirSync(p.dir)
    const files = [p.results,p.definitions,join(p.dir,'progress.md'),join(p.folder,'evidence/observed.txt')]
    const original = files.map(read)
    const args = [local,'--root',root,'--task',p.task,'--apply']
    if(n===3){
      const refused = invoke(python,args,1)
      assert.match(refused.stderr,/Incomplete or invalid run/)
      assert.equal(refused.stdout,'')
      assert.deepEqual(readdirSync(p.dir),initial)
      assert.deepEqual(files.map(read),original)
      return {exit:refused.exit,reason:refused.stderr,files:initial.sort()}
    }
    const output = JSON.parse(invoke(python,args).stdout)
    const saved = join(p.dir, output.report)
    const before = read(saved)
    assert.deepEqual(output.review,[manual.id])
    assert.deepEqual(output.retest,[second.id])
    assert.match(before,/次のテスト候補/)
    const rejected = invoke(python,args,1)
    assert.match(rejected.stderr,/Report already exists/)
    assert.equal(read(saved),before)
    assert.deepEqual(files.map(read),original)
    return {verdict:output.verdict,retest:output.retest,review:output.review,duplicate:rejected.stderr}
  },n===3?'workflow':'component')
  test(orch,1,'実績の初期化、対象抽出、全件記録、完了、検証、Markdown 出力を連続実行。設計委譲と画面操作は未実施。',()=>{
    const p = project('fresh',[unit,first,system])
    const named=JSON.parse(read(p.definitions))
    named.meta.target='注文管理'
    json(p.definitions,named)
    const args = ['init','--base',join(p.dir,'inputs'),'--target',basename(p.folder)]
    const init = JSON.parse(invoke(python,[manager,...args]).stdout)
    assert.equal(init.created,true)
    assert.equal(JSON.parse(invoke(python,[manager,...args]).stdout).created,false)
    const ids = p.select().cases
    assert.deepEqual(ids,[unit.id,first.id,system.id])
    const run = p.begin(ids)
    for(const id of ids) assert.equal(p.append(run.run_id,outcome(id)).status,'pass')
    const end = p.finish(run.run_id)
    assert.equal(end.status,'completed')
    assert.equal(p.validate().ok,true)
    const result = p.render()
    assert.equal(result.verdict,'PASS')
    return {ids,recorded:end.recorded,...result}
  })
  test(orch,2,'不合格2件・保留2件・合格5件・未実行と下書き各1件を ng-only に投入。合格と下書きの分離を検査。再実行の承認は未実施。',()=>{
    const rows=Array.from({length:11},(_,i)=>row('TC-UNIT-'+String(i+1).padStart(3,'0'),'再試験'+i))
    rows[10].review_status='draft'
    const r=project('ng',rows,['fail','fail','blocked','skipped',...Array(5).fill('pass')]).select('ng-only')
    assert.deepEqual(r.cases,[...rows.slice(0,4),rows[9]].map(v=>v.id))
    assert.deepEqual(r.draft_cases,[rows[10].id])
    return {scope:r.cases,draft:r.draft_cases}
  })
  test(orch,3,'中断 run の継続と複数 run の新規開始拒否、設計改訂・承認変更・廃止時の再開と記録拒否を確認。MCP の登録や再起動は対象外。',()=>{
    const p=project('resume',[unit,row('TC-UNIT-002','再読込'),first,system],['pass','pass'],'interrupted')
    const before = read(p.results)
    const refused = JSON.parse(p.begin([first.id], 'full', 2).stdout)
    assert.deepEqual(refused, {ok:false, run_id:null, active_runs_warning:[p.run_id]})
    assert.equal(read(p.results), before)
    const other=project('several',[unit, first],['pass'],'interrupted')
    const data=JSON.parse(read(other.results))
    data.runs.push({...data.runs[0], run_id:'R20250110-111200',status:'in_progress'})
    json(other.results,data)
    const snapshot=read(other.results)
    assert.deepEqual(JSON.parse(other.begin([first.id],'full',2).stdout).active_runs_warning,
      data.runs.map(r=>r.run_id))
    assert.equal(read(other.results),snapshot)
    const [resume] = p.validate().resumable_runs
    assert.deepEqual(resume.missing,[first.id,system.id])
    for (const id of resume.missing) p.append(resume.run_id,outcome(id))
    const end=p.finish(resume.run_id)
    assert.equal(end.recorded,4)
    assert.deepEqual(p.validate().resumable_runs,[])

    const drift=project('drift',[unit,first,second])
    const {run_id}=drift.begin([unit.id,first.id])
    drift.append(run_id,outcome(unit.id))
    assert.equal(drift.finish(run_id).status,'interrupted')
    const original=read(drift.results)
    const definitions=JSON.parse(read(drift.definitions))
    assert.match(drift.append(run_id,outcome(first.id,'pass',{case_revision:2}),2).stderr,/case_revision/)
    assert.equal(read(drift.results),original)
    const blocked=[]
    for (const [field,rows] of [
      ['revision',[unit,{...first,revision:2}]],
      ['review_status',[unit,{...first,review_status:'draft'}]],
      ['deprecated',[unit,{...first,deprecated:true}]],
      ['revision',[{...unit,revision:2},first]],
      ['sha256',[unit,{...first,expected:'変更された期待値'}]],
      ['sha256',[unit,{...first,steps:[...first.steps].reverse()}]],
      ['sha256',[{...unit,destructive:true},first]],
      ['定義',[unit]]
    ]) {
      json(drift.definitions,{...definitions,cases:rows})
      const denied=JSON.parse(drift.command('validate',['--run-id',run_id],2).stdout)
      assert.equal(denied.ok,false)
      assert.deepEqual(denied.resumable_runs,[])
      assert.equal(denied.violations[0].type,'scope_snapshot_mismatch')
      assert.ok(denied.violations[0].detail.join(' ').includes(field))
      const entry=outcome(first.id,'pass',{case_revision:rows[1]?.revision ?? 1})
      assert.match(drift.append(run_id,entry,2).stderr,/scope_snapshot_mismatch/)
      assert.equal(read(drift.results),original)
      blocked.push(field)
    }
    const reordered=Object.fromEntries(Object.entries(first).reverse())
    json(drift.definitions,{...definitions,cases:[reordered,unit,{...second,revision:2}]})
    assert.deepEqual(drift.validate().resumable_runs[0].missing,[first.id])
    drift.append(run_id,outcome(first.id))
    json(drift.definitions,{...definitions,cases:[unit,{...first,revision:2}]})
    const pending=read(drift.results)
    assert.match(drift.command('finish-run',['--run-id',run_id],2).stderr,/scope_snapshot_mismatch/)
    assert.equal(read(drift.results),pending)
    assert.equal(drift.command('finish-run',['--run-id',run_id,'--status','aborted']).status,'aborted')

    const dated=project('dated',[first])
    const {meta}=JSON.parse(read(dated.definitions))
    writeFileSync(dated.definitions,[
      'meta: '+JSON.stringify(meta),'cases:','  - id: '+first.id,
      ...Object.entries(first).filter(([key])=>key!=='id').map(([key,value])=>'    '+key+': '+JSON.stringify(value)),
      '    updated_at: 2026-12-19T10:11:00+09:00','    data:','      order: 2','      day: 2026-12-19',''
    ].join('\n'))
    const datedRun=dated.begin([first.id])
    json(dated.definitions,{meta,cases:[{...first,data:{day:'2026-12-19',order:2},updated_at:'2026-12-19T10:11:00+09:00'}]})
    assert.deepEqual(dated.validate().resumable_runs[0].missing,[first.id])
    dated.append(datedRun.run_id,outcome(first.id))
    assert.equal(dated.finish(datedRun.run_id).status,'completed')
    return {resume,end,blocked}
  })
  test(orch,6,'不完全な不合格記録と重複の拒否、原本不変、根拠の補完後の確定を実測。実アプリからの再取得は未実施。',()=>{
    const p=project('incomplete',[first,second],['pass'],'in_progress')
    const before=read(p.results)
    const errors=p.append(p.run_id,outcome(second.id,'fail',{defect:{severity:'medium',test_data:'明細21件'},evidence:[]}),2)
    assert.match(errors.stderr,/reproduction_steps/)
    assert.match(errors.stderr,/evidence/)
    assert.equal(read(p.results),before)
    const recorded=p.append(p.run_id,outcome(second.id,'fail'))
    const duplicate=p.append(p.run_id,outcome(second.id),2)
    assert.match(duplicate.stderr,/上書き不可/)
    const end=p.finish(p.run_id)
    assert.equal(end.status,'completed')
    assert.equal(p.validate().ok,true)
    return {invalid:errors.exit,duplicate:duplicate.exit,recorded,end}
  })
  for(const n of [10,21]) test(orch,n,'既存の5状態、廃止、未実行を含む YAML から対象を抽出。除外・警告と順序を検査し、選択後の実アプリ試験は行わない。',()=>{
    const rows=[first,system,unit,row('TC-PERF-001','遅延'),second,row('TC-SEC-001','廃止',{deprecated:true}),manual]
    const p=project('select'+n,rows,['pass','fail','blocked','skipped','na','fail'])
    const original=read(p.results)
    const r=n===10?p.select():p.select('ids',[second.id,'TC-SEC-001'])
    assert.deepEqual(r.cases,n===10?[unit.id,first.id,manual.id,system.id,'TC-PERF-001']:[second.id])
    assert.deepEqual(r.excluded_deprecated,['TC-SEC-001'])
    if(n===21) assert.match(r.warnings.join(' '),/ na/)
    const summary=p.command('summary')
    assert.deepEqual(summary.latest_fails.map(f=>f.case_id),[system.id])
    assert.equal(summary.runs[0].counts.fail,1)
    assert.equal(summary.runs[0].recorded,5)
    assert.equal(summary.runs[0].scope_size,5)
    assert.equal(read(p.results),original)
    return {scope:r.cases,excluded:r.excluded_deprecated,warnings:r.warnings,
      failures:summary.latest_fails, counts:summary.runs[0].counts}
  })
  test(orch,14,'全 run 完了時の再開候補と承認済み一覧を検査。モード選択の対話は未実施。',()=>{
    const p=project('finished',[unit,system],['pass','pass'])
    const runs=p.validate().resumable_runs
    assert.deepEqual(runs,[])
    const ids=p.select().cases
    assert.deepEqual(ids,[unit.id,system.id])
    return {runs,ids}
  })
  test(orch,18,'改訂した下書きの混在を検出し、開始拒否と実績不変を検査。再承認の対話は未実施。',()=>{
    const revised=row('TC-FUNC-003','改訂済み',{review_status:'draft',revision:2})
    const p=project('draft',[first,revised],['blocked','fail'])
    const before=read(p.results)
    const r=p.select('ng-only')
    assert.deepEqual(r.draft_cases,[revised.id])
    assert.ok(r.warnings.some(w=>w.includes('改訂')))
    const refused=p.begin([first.id,revised.id],'ng-only',2)
    assert.match(refused.stderr,/draft/)
    assert.equal(read(p.results),before)
    const {run_id}=p.command('start-run',['--mode','ids','--scope',revised.id,'--environment','sample','--allow-draft'])
    const [candidate]=p.validate().resumable_runs
    assert.deepEqual(candidate.missing,[revised.id])
    assert.deepEqual(candidate.draft_cases,[revised.id])
    const definitions=JSON.parse(read(p.definitions))
    const snapshot=read(p.results)
    json(p.definitions,{...definitions,cases:[first,{...revised,review_status:'approved'}]})
    const entry=outcome(revised.id,'pass',{case_revision:2})
    assert.match(p.append(run_id,entry,2).stderr,/review_status/)
    assert.equal(read(p.results),snapshot)
    json(p.definitions,definitions)
    p.append(run_id,entry)
    assert.equal(p.finish(run_id).status,'completed')
    return {approved:r.cases,draft:r.draft_cases,exit:refused.exit}
  })
  test(orch,20,'実績ゼロの既存ファイルから報告を要求し、理由を表示して新規ファイルなしを確認。',()=>{
    const p=project('empty',[first])
    const r=p.render(2)
    assert.match(r.stderr,/run がありません/)
    return {exit:r.exit,created:existsSync(join(p.dir,'report.md'))}
  })
  test(orch,28,'手動2件、探索1件、自動9件の select 詳細を個別に照合。所要時間の見積もりと承認対話は未実施。',()=>{
    const auto=Array.from({length:9},(_,i)=>row('TC-UNIT-00'+(i+1),'試験'+i))
    const p=project('manualcount',[...auto,manual,{...first,automation:'manual-assist'},exploration])
    const details=Object.values(p.select().details)
    const observed=details.map(r=>r.automation)
    assert.deepEqual(observed,[...Array(9).fill('test-framework'),'manual-assist','manual-assist','exploratory'])
    assert.ok(details.every(d=>d.destructive===false))
    return observed
  })

  for (const [skill,n,rows] of [
    [orch,9,[first,second]], ['deep-test:test-report',4,[unit,{...first,deprecated:false},system]]
  ]) test(skill,n,'既存 YAML の整合性を検査後、六章の Markdown を生成し、件数・判定・実績不変を照合。形式選択の対話と委譲は未実施。',()=>{
    const p=project('report'+n,rows,rows.map(()=> 'pass'))
    const original=read(p.results)
    assert.equal(p.validate().ok,true)
    const rendered=p.render()
    assert.equal(rendered.verdict,'PASS')
    assert.ok(rendered.counts.includes('pass '+rows.length+' /'))
    assert.equal(read(p.results),original)
    // Misrouting report-only regeneration to either source must leave the source bytes intact.
    if (n===9) {
      rendered.sourceProtection=[]
      for (const [writer,output] of [[report,p.results],[excel,p.definitions]]) {
        const saved=readFileSync(output)
        const denied=invoke(python,[writer,'--cases',p.definitions,'--results',p.results,'--output',output],2)
        assert.match(denied.stderr,/出力先/)
        assert.deepEqual(readFileSync(output),saved)
        rendered.sourceProtection.push(denied.exit)
      }
      assert.deepEqual(p.render().counts, rendered.counts)
    } else {
      // A failure must not disappear when a flag is quoted or both status copies share a typo.
      // A file swap between start and record must not modify another target's run.
      const swapped=project('swapped',[unit,first],['pass'],'in_progress')
      const foreign=JSON.parse(read(swapped.results))
      foreign.meta.target='separate'
      json(swapped.results,foreign)
      const pair=()=>[swapped.definitions,swapped.results].map(f=>readFileSync(f))
      const originalPair=pair()
      const originalFiles=readdirSync(swapped.folder).sort()
      assert.deepEqual(originalFiles,['test-cases.yaml','test-results.yaml'])
      rendered.writeRefusals=[]
      for(const attempt of [
        ()=>swapped.command('init',[],1),
        ()=>swapped.begin([first.id],'full',1),
        ()=>swapped.append(swapped.run_id,outcome(first.id),1),
        ()=>swapped.command('finish-run',['--run-id',swapped.run_id,'--status','aborted'],1),
        ()=>swapped.command('annotate',['--case-id',unit.id,'--text','確認'],1),
        ()=>swapped.command('annotate',['--text','注釈'],1)
      ]) {
        const refusal=attempt()
        assert.match(refusal.stderr,/meta\.target/)
        assert.deepEqual(pair(),originalPair)
        assert.deepEqual(readdirSync(swapped.folder).sort(),originalFiles)
        rendered.writeRefusals.push(refusal.exit)
      }
      rendered.rejected=[]
      for (const [key,field] of [['target',/meta\.target/],['flag',/deprecated.*真偽値/],['typo',/results\[0\]\.status/],['index',/latest\[TC-FUNC-001\]\.status/]]) {
        const sample=project('schema'+key,[{...first,deprecated:key==='flag'?'false':false}],['fail'])
        const data=JSON.parse(read(sample.results))
        if (key==='typo') data.results[0].status='fial'
        if (key==='target') data.meta.target='different'
        if (key==='typo'||key==='index') data.latest[first.id].status='fial'
        json(sample.results,data)
        const sources=[sample.definitions,sample.results]
        const before=sources.map(read)
        for (const cmd of ['validate','summary']) assert.match(sample.command(cmd,[],1).stderr,field)
        assert.match(sample.render(2).stderr,field)
        const output=join(sample.dir,'report.xlsx')
        const rejected=invoke(python,[excel,'--cases',sample.definitions,'--results',sample.results,'--output',output],2)
        assert.match(rejected.stderr,field)
        assert.equal(existsSync(output),false)
        const denied=invoke(python,[local,'--root',root,'--task',sample.task,'--apply'],1)
        assert.match(denied.stderr,key==='target'?/Mismatched targets/:/YAML schema/)
        assert.equal(readdirSync(sample.dir).some(name=>name.startsWith('test-report')),false)
        assert.deepEqual(sources.map(read),before)
        rendered.rejected.push(key)
      }
    }
    return rendered
  })
  for(const [skill,n,definition] of [
    ['functional',8,manual], ['integration',9,row('TC-ITB-005','外部連携の目視確認')],
    ['performance',9,row('TC-PERF-012','監視画面の読み取り')], ['security',10,row('TC-SEC-030','端末による確認')],
    ['unit',8,row('TC-UNIT-010','計算結果を人手で確認')], ['scenario',8,row('TC-UAT-005','印刷イメージ確認')],
    ['scenario',12,exploration],['scenario',13,row('TC-UAT-005','後日レイアウト確認')]
  ]) test('deep-test:test-run-'+skill,n,'対象 ID の手動指示書または探索シートを生成し、実ファイルの記入欄・対象と未実施記録のパスを検査。実行スキルの判断や人の操作は未確認。',()=>{
    const item={...definition, automation:definition===exploration?'exploratory':'manual-assist'}
    const p=project(skill+n,[item,first])
    const ids=[item.id]
    const out=p.manualSheet(ids)
    const body=read(join(p.folder,'manual',out.name))
    assert.ok(!body.includes(first.id))
    if(definition===exploration)assert.match(body,/チャーター（探索指針）/)
    else assert.match(body,/manual-assist 1 件/)
    const run=p.begin(ids,'ids')
    p.append(run.run_id,outcome(item.id,'skipped',{executed_by:'human-assisted',reason:'後日確認 manual/'+out.name}))
    assert.equal(p.finish(run.run_id).status,'completed')
    assert.ok(read(p.results).includes('manual/'+out.name))
    const r=p.select('ng-only')
    assert.equal(r.details[item.id].latest_status,'skipped')
    return {...out, status:r.details[item.id].latest_status}
  })
  test(orch,29,'非対話で許可済みの経路を対象に一括生成し、手動と探索の各1件を確認。対象なしの非成功も確認。許可判断と委譲は対象外。',()=>{
    const p=project('sheet',[manual,exploration,first])
    const generated=p.manualSheet([manual.id,exploration.id])
    const path=join(p.folder,'manual',generated.name)
    const content=read(path)
    assert.match(content,/manual-assist 1 件 \/ exploratory 1 件/)
    assert.match(content,/チャーター/)
    const noMatch=p.manualSheet([first.id],2)
    assert.equal(read(path),content)
    return {...generated,noMatch:noMatch.exit}
  })
  test(orch,8,'複数レベルの select を読み、指定した機能ケースだけの run を完了。未指定の結合試験に実績がつかないことを確認。レベル指定の解釈と画面操作は対象外。',()=>{
    const p=project('single',[first,row('TC-ITA-001','内部連携')])
    const selection=p.select()
    assert.equal(selection.details[first.id].level,'functional')
    assert.equal(selection.details['TC-ITA-001'].level,'integration-internal')
    const run=p.begin([first.id])
    const denied=p.append(run.run_id,outcome('TC-ITA-001'),2)
    assert.match(denied.stderr,/scope/)
    p.append(run.run_id,outcome(first.id))
    const end=p.finish(run.run_id)
    assert.equal(end.recorded,1)
    const remaining=p.select('ng-only').cases
    assert.deepEqual(remaining,['TC-ITA-001'])
    return {recorded:end.recorded,offScope:denied.exit,remaining}
  })
  test(orch,12,'本番とみなす合成ケースで destructive を select から取得。危険候補を含むか、型違反が停止するかを検査。URL 判定・除外判断・実操作は未実施。',()=>{
    const risk=row('TC-SYS-005','全件削除の手順例',{destructive:true})
    const p=project('prod',[first,risk])
    const original=read(p.results)
    const details=p.select().details
    assert.equal(details[risk.id].destructive,true)
    assert.equal(details[first.id].destructive,false)
    const bad=JSON.parse(read(p.definitions))
    bad.cases[1].destructive='true'
    json(p.definitions,bad)
    const invalid=p.command('select',['--mode','full'],1)
    assert.match(invalid.stderr,/destructive/)
    assert.equal(read(p.results),original)
    return {danger:details[risk.id].destructive,safe:details[first.id].destructive,invalid:invalid.exit}
  })
  test(orch,13,'結果指摘の2件を ids で再抽出。新規 run を確定し、旧実績保持と最新結果の切替を検査。承認とレビュー判断は対象外。',()=>{
    const p=project('revision',[first,second,system],['pass','fail','fail'])
    const selected=p.select('ids',[system.id,second.id])
    assert.deepEqual(selected.cases,[second.id,system.id])
    const run=p.begin(selected.cases,'ids')
    assert.notEqual(run.run_id,p.run_id)
    for(const id of selected.cases)p.append(run.run_id,outcome(id,'fail',{defect:{...defect,reproduction_steps:['検証環境で実行','確定']}}))
    const end=p.finish(run.run_id)
    assert.equal(end.status,'completed')
    const next=p.select()
    assert.equal(next.details[first.id].latest_run_id,p.run_id)
    assert.equal(next.details[second.id].latest_run_id,run.run_id)
    assert.equal(next.details[system.id].latest_run_id,run.run_id)
    assert.equal(p.validate().ok,true)
    const body=read(p.results)
    assert.ok(body.includes('一覧を開く') && body.includes('検証環境で実行'))
    return {ids:selected.cases,recorded:end.recorded,verdict:p.render().verdict}
  })
  test('deep-test:test-report',8,'実体のある証跡で validate 通過後、証跡が失われた時の再検証と合成未マスク値の出力拒否を検査。後者は local-report の補助検査であり監査担当者の起動は未実施。',()=>{
    const p=project('audit',[second],['fail'])
    const file=join(p.folder,defect.evidence[0])
    const renamed=file+'.saved'
    const original=read(p.results)
    assert.equal(p.validate().ok,true)
    renameSync(file,renamed)
    const invalid=JSON.parse(p.command('validate',[],2).stdout)
    assert.equal(invalid.violations[0].type,'evidence_file_missing')
    writeFileSync(file,'Bearer '+'X'.repeat(24))
    assert.equal(p.validate().ok,true)
    const blocked=invoke(python,[local,'--root',root,'--task',p.task,'--apply'],1)
    assert.match(blocked.stderr,/masking/)
    assert.doesNotMatch(blocked.stderr,/XXXX/)
    assert.equal(read(p.results),original)
    assert.equal(readdirSync(p.dir).some(s=>s.startsWith('test-report')),false)
    return {violation:invalid.violations[0].type,reason:blocked.stderr}
  })
  test('deep-test:test-run-functional',14,'証跡なしの手動 pass を記録し、高優先度で警告が出ることと報告書の注記を照合。実際の結果聴取は未実施。',()=>{
    const p=project('human',[{...manual,priority:'high'}])
    const run=p.begin([manual.id])
    const actual='人間の申告に基づく（エビデンスなし）'
    p.append(run.run_id,outcome(manual.id,'pass',{executed_by:'human-assisted',actual}))
    p.finish(run.run_id)
    const verified=p.validate()
    assert.equal(verified.ok,true)
    assert.match(verified.warnings.join(' '),/エビデンスがありません/)
    const report=p.render()
    assert.ok(read(join(p.dir,'report.md')).includes(actual))
    return {warnings:verified.warnings,verdict:report.verdict}
  })
  checkRunnerOutputs({project,test,row,outcome,unit,second,exploration,defect})
  const metricFile=join(plugin,'skills/test-run-performance/references/scripts/metrics/navigation.js')
  for(const [n,samples,limit,expected] of [[1,[1560,1920,1800],3,1.8],[2,[5600,4700,4800],2,4.8]]) {
    await test('deep-test:test-run-performance',n,'同梱の計測関数に合成した Performance API の3標本を渡し、応答時間と描画値を確認。実ブラウザ計測や合否判定は未実施。',()=>{
      const observed=samples.map(ms=>{
        const timing={navigation:[{requestStart:45,responseEnd:45+ms,responseStart:95,domContentLoadedEventEnd:ms+100,loadEventEnd:ms+200,transferSize:2048}],
          paint:[{name:'first-contentful-paint',startTime:130}]}
        return runInNewContext(read(metricFile),{performance:{getEntriesByType:type=>timing[type]}})()
      })
      return Promise.all(observed).then(records=>{
        const responses=records.map(m=>m.response_time_ms)
        assert.deepEqual(responses,samples)
        assert.equal([...responses].sort((a,b)=>a-b)[1]/1000,expected)
        assert.ok(records.every(m=>m.first_contentful_paint_ms===130&&m.largest_contentful_paint_ms===null))
        return {records,thresholdSeconds:limit}
      })
    })
  }
}
