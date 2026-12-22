// Verify the real boundary between a runner's JSON and the persisted results and report.
// These probes supply observations. They do not run applications or make acceptance decisions.
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

const read = path => readFileSync(path, 'utf8')
export function checkRunnerOutputs({project, test, row, outcome, unit, second, exploration, defect}) {
  test('deep-test:test-review', 9,
    '実績が別 run にしかない場合に指定 ID で validate を実行。読取拒否とファイル不変を検査。レビュー起動制御は対象外。', () => {
      const p = project('noRun', [unit], ['pass'])
      const before = read(p.results)
      const missing = p.command('validate',['--run-id','R20260717-999999'],1)
      assert.match(missing.stderr,/run が見つかりません/)
      assert.equal(read(p.results),before)
      return {exit:missing.exit,diagnostic:missing.stderr}
    })
  test('deep-test:test-review', 3,
    '合成した機能試験10件の実績から不合格2件の ID、重大度、対象数を抽出。根拠の解釈やレビュー担当の評価は未確認。', () => {
      const items = Array.from({length:10},(_,i)=>row('TC-FUNC-'+String(i+1).padStart(3,'0'),'機能'+i))
      const p = project('defects', items, [...Array(8).fill('pass'),'fail','fail'])
      const inputs=JSON.parse(read(p.results))
      inputs.results[8].actual='他の利用者の試料データが表示された'
      inputs.results[9].defect.reproduction_steps=['詳細タブを開く']
      writeFileSync(p.results,JSON.stringify(inputs))
      const before = read(p.results)
      const info=p.command('summary')
      assert.deepEqual(info.latest_fails.map(f=>f.case_id),['TC-FUNC-009','TC-FUNC-010'])
      assert.equal(info.latest_fails[0].severity,'medium')
      assert.equal(info.levels.functional.pass,8)
      assert.equal(info.levels.functional.fail,2)
      assert.equal(read(p.results),before)
      return {level:info.levels.functional,failures:info.latest_fails}
    })
  // Use independently authored observations and verify the output field, severity and evidence checks.
  const probes = [
    ['unit',2,[unit,row('TC-UNIT-002','合計値の不一致')],'91_stack-trace.txt',
      '合計値の境界で失敗',{stack_trace:'AssertionError: 99 != 100'}, ['AssertionError','stack_trace','99 != 100']],
    ['functional',2,[second],'90_console-log.txt','必須項目なしで登録が完了',{},['必須項目なしで登録が完了','90_console-log.txt']],
    ['functional',12,[row('TC-FUNC-022','検索・一覧画面の探索',{automation:'exploratory',timeout_sec:1800})],
      'session-sheet.md','全角空白を検索するとエラー',{session_findings:['全角空白で検索失敗','備考列が折り返されない']},
      ['全角空白で検索失敗','備考列が折り返されない','session_findings']],
    ['integration',3,[row('TC-ITB-003','在庫の照合')],'93_api-response.json','在庫応答は8、画面は0',{},['在庫応答は8、画面は0','93_api-response.json']],
    ['scenario',3,[row('TC-UAT-001','受注入力エラー',{priority:'high'})],'91_snapshot.txt','受注担当者が修正方法を判断できない',{},
      ['受注担当者が修正方法を判断できない','受入判断は人間']],
    ['security',1,[row('TC-SEC-001','レスポンスの記録')],'header.txt','合成応答に指定ヘッダーがない',
      {owasp_category:'A05:2021 Security Misconfiguration'},['owasp_category','A05:2021 Security Misconfiguration']]
  ]
  for(const [skill,n,rows,name,observation,extras,markers] of probes) {
    test('deep-test:test-run-'+skill,n,
      '合成した中間結果と '+name+' を用い、不合格記録の証跡欠落拒否、補完後の確定、報告書への転記を検査。対象アプリの実行・事象の判定・自動収集は未検査。',()=>{
        const item=rows.at(-1)
        const p=project('evidence'+skill+n,rows)
        const run=p.begin(rows.map(r=>r.id))
        if(rows.length===2)p.append(run.run_id,outcome(unit.id))
        const evidence=['evidence/'+name]
        const data=outcome(item.id,'fail',{
          actual:observation,evidence,defect:{...defect,extras,evidence,reproduction_steps:[item.title,observation]},
          ...(item.automation==='exploratory'?{executed_by:'human-assisted'}:{})
        })
        const accepted=p.append(run.run_id,data)
        assert.equal(accepted.status,'fail')
        const validation=JSON.parse(p.command('validate',[],2).stdout)
        const issue=validation.violations.find(v=>v.type==='evidence_file_missing')
        assert.equal(issue.case_id,item.id)
        writeFileSync(join(p.folder,evidence[0]),name.endsWith('.json')?'{"stock":8}':observation)
        const end=p.finish(run.run_id)
        assert.equal(end.recorded,rows.length)
        assert.equal(p.validate().ok,true)
        const report=p.render()
        const text=read(join(p.dir,'report.md'))
        for(const mark of markers)assert.ok(text.includes(mark),'Missing '+mark)
        assert.ok(text.includes(name))
        const ids=p.command('summary').latest_fails.map(r=>r.case_id)
        assert.deepEqual(ids,[item.id])
        return {issue:issue.type,ids,counts:report.counts,findings:text.split('\n').filter(line=>markers.some(m=>line.includes(m)))}
      })
  }
  for (const [n,minutes,status,finding] of [[11,60,'pass','並び順の揺らぎ'],[16,30,'pass','タイムボックス満了'],[17,60,'blocked','途中で環境停止']]) {
    test('deep-test:test-run-scenario',n,'探索指示書の時間枠と記入欄、手動記録の発見事象・集計・報告書への転記を検査。終了の判断と人による探索は未実施。',()=>{
      const item={...exploration,timeout_sec:minutes*60}
      const p=project('session'+n,[item])
      const manual=p.manualSheet([item.id])
      const text=read(join(p.folder,'manual',manual.name))
      assert.ok(text.includes(minutes+' 分'))
      assert.match(text,/PROOF/)
      const run=p.begin([item.id])
      const result=outcome(item.id,status,{executed_by:'human-assisted',extras:{session_findings:[finding]}})
      if(status==='blocked')result.reason='環境停止による続行不能'
      p.append(run.run_id,result)
      p.finish(run.run_id)
      assert.equal(p.validate().ok,true)
      const info=p.command('summary')
      assert.equal(info.totals[status],1)
      assert.equal(info.latest_fails.length,0)
      const report=p.render()
      const body=read(join(p.dir,'report.md'))
      assert.ok(body.includes(finding))
      assert.ok(body.includes('human-assisted'))
      return {manual,counts:report.counts,finding:body.split('\n').find(line=>line.includes(finding))}
    })
  }
}
