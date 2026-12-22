import assert from 'node:assert/strict'
import { mkdirSync, readdirSync } from 'node:fs'
import { join } from 'node:path'

export function reviewCases({test, root, invoke, bash, plugin}) {
  if (!plugin) return
  const path = part => join(plugin, 'references/scripts', part)
  const pr = 'deep-code-review:pr-review'
  const run = (part,args,input,status=0)=>invoke(process.execPath,[path(part),...args],status,input)
  const checks = 'validation/validate-output.mjs'
  const escaped = 'comments/escape-references.mjs'
  if(bash) test('deep-code-review:code-review-security',3,'差分からの引用に含まれる合成認証値を3種類伏字化し、原文の検出と変換後の検査通過を確認。脅威判断と人によるレビューは対象外。',()=>{
    const raw='Bearer '+'x'.repeat(30)+' ghp_'+'x'.repeat(36)+' AKIA'+'A'.repeat(16)
    const safe=invoke(bash,[path('comments/redact.sh').replaceAll('\\','/')],0,raw+'\n').stdout
    assert.equal(safe,'Bearer *** gh*_*** AKIA***')
    const payload=text=>JSON.stringify({expected_behavior_summary:text,requirements:[],acceptance_criteria:[],conflicts:[],sources_used:[]})
    const refused=run(checks,['spec'],payload(raw),1)
    assert.equal(refused.stderr,'Potential credentials in report')
    return {safe,refused:refused.exit,masked:run(checks,['spec'],payload(safe)).exit}
  })
  test(pr,7,'コメントの課題番号と宛先を検出し、変換後の再検査とコード引用の保持を確認。投稿・パス検査は未実施。',()=>{
    const body='参照 #456 @tester\n' + String.fromCharCode(96) + '#100' + String.fromCharCode(96)
    const invalid=run(escaped,['--check'],body,1)
    const safe=run(escaped,[],body).stdout
    assert.equal(safe,'参照 \\#456 \\@tester\n'+String.fromCharCode(96)+'#100'+String.fromCharCode(96))
    return {invalid:invalid.exit,safe,checked:run(escaped,['--check'],safe).exit}
  })
  if(bash) test(pr,25,'外部画像の除去、合成値の伏字化、参照のエスケープを順に実行し結果を比較。HTML 表示と投稿は未実施。',()=>{
    const raw='![image](https://example.invalid/img) <img src=x> Bearer '+'demo'+'1234567890123456 #123 @user !important'
    const masked=invoke(bash,[path('comments/redact.sh').replaceAll('\\','/')],0,raw+'\n').stdout
    const body=run(escaped,[],masked).stdout
    assert.equal(body,'Bearer *** \\#123 \\@user !important')
    return {body,check:run(escaped,['--check'],body).exit}
  })
  for (const [n,authors] of [[3,['review','REVIEW','third']],[29,['review','other']],[37,['third']]]) {
    test(pr,n,'起票者照合を合成 ID ごとに実行し、自著と他者の終了値を比較。コメントの探索・返信・状態変更は未実施。',()=>{
      const owners=authors.map(author=>run('comments/check-author.mjs',['github'],JSON.stringify({author,current_user:'review'}),author.toLowerCase()==='review'?0:1).exit)
      assert.deepEqual(owners,n===3?[0,0,1]:n===29?[0,1]:[1])
      return owners
    })
  }
  test(pr,23,'レビュー開始処理が数値以外の PR 番号を拒否し、状態ファイルを作らないことを検査。URL 解析とホスト許可の確認は未実施。',()=>{
    const dir=join(root,'.agent/.local/work/20261214_01_identifier')
    mkdirSync(dir,{recursive:true})
    const script=join(plugin,'skills/pr-review/references/scripts/state/start-review.mjs')
    const exits=['1;2','１２３','1..2'].map(value=>invoke(process.execPath,[script,dir,value,'b'.repeat(40)],1).exit)
    assert.deepEqual(readdirSync(dir),[])
    return exits
  })
  const summary = {expected_behavior_summary:'受注一覧の表示',requirements:['全件表示'],acceptance_criteria:['登録順に表示'],conflicts:[]}
  const desc={type:'description-section',priority:2,heading:'## 期待挙動'}
  const spec={type:'spec',priority:1,path:'docs/specs/order.md'}
  const external=fetch_status=>({type:'external-link',priority:3,url:'https://example.invalid/'+fetch_status,fetch_status})
  const comment={type:'comment',priority:5}
  for(const [n,sources_used,bad] of [
    [1,[spec,desc],[desc,spec]], [2,[desc,external('success'),external('skipped')],[desc,external('ignored')]],
    [3,[desc,comment],[desc,{...comment,priority:1}]], [4,[desc],[{...desc,type:'description'}]],
    [5,[desc,external('success')],[desc,external(undefined)]],
    [6,[desc,external('skipped')],[desc,external('denied')]], [7,[desc,external('failure')],[desc,external('404')]]
  ]) test('deep-code-review:code-review-spec-inference',n,'推論結果の出力検査を正例と不正例で実行。情報源の優先度・形式・該当する取得状態を検査。推論そのものと外部取得は未実施。',()=>{
    const data={...summary,sources_used,...(n===3?{conflicts:['本文は全件、コメントは10件']}: {})}
    const accepted=run(checks,['spec'],JSON.stringify(data))
    const refused=run(checks,['spec'],JSON.stringify({...data,sources_used:bad}),1)
    assert.match(refused.stderr,/source|fetch status/)
    return {accepted:accepted.exit,refused:refused.stderr}
  })
  for(const [n,body] of [[1,'### 既にインストール済み\n- gh 2.0\n### 未インストール\n- jq'],
    [2,'### インストール実行\n- gh と jq'],[8,'### 未インストール\n- gh（承認なし）'],
    [10,'### 未インストール\n- azure-devops 拡張'], [11,'### インストール失敗・要対応\n- gh 導入失敗\n### 推奨アクション\n- エラーの確認']]) {
    test('deep-code-review:env-setup',n,'環境報告の見出しと本文を検査し、欠落した報告を拒否することを比較。ツールの探索・実導入・会話は未実施。',()=>{
      const title='## env-setup 結果\n'
      const invalid=n===11?body.split('### 推奨')[0]:body.split('\n')[0]
      const accepted=run(checks,['env'],title+body)
      const refused=run(checks,['env'],title+invalid,1)
      assert.match(refused.stderr,/Missing/)
      return {accepted:accepted.exit,refused:refused.stderr}
    })
  }
}
