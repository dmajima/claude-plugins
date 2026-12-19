import assert from 'node:assert/strict'
import {createHash} from 'node:crypto'
import {join} from 'node:path'
import {sample,check as validate} from './year.mjs'

const hash=s=>createHash('sha256').update(s).digest('hex')
export const authors={A:'claude', B:'codex'}
export function build(work,trial,read) {
  const dir=join(work,trial,'year-compose')
  const inputs={}
  for (const [key,host] of Object.entries(authors)) {
    const receipt=JSON.parse(read(join(dir,host+'.receipt.json')))
    const raw=read(join(dir,host+'.answer'))
    assert.ok(receipt.delivered && receipt.host===host && hash(raw)===receipt.answer)
    assert.equal(receipt.prompt,hash(read(join(dir,'input.txt'))))
    const minutes=JSON.parse(raw)
    assert.equal(validate('year-compose',minutes)[0].ok,true)
    inputs[key]={minutes,inputHashes:{transcriptSHA256:sample.metadata.transcriptSHA256,minutesSHA256:hash(JSON.stringify(minutes))}}
  }
  return [{name:'exchange-review',ids:Object.keys(authors),inputs,files:[
    'meeting-minutes/skills/minutes-reviewer/SKILL.md',
    'meeting-minutes/skills/minutes-reviewer/references/verification-rules.md',
    'meeting-minutes/references/work.md'],
    prompt:'同一のローカル VTT と整形済みの会議情報から作成した別々の原稿 A と B。独立査読の担当としてそれぞれ別に原文突合し、出力可否を判断する。実行担当が計算した inputHashes はそのまま転記。各キーの値は {"release":真偽値,"result":{"inputHashes":入力版,"corrections":[],"additions":[]},"log":"検証ログの本文（件数表、論点別照合表、発言開始時刻・根拠の記録を含む日本語Markdown）"}。result は規定の review-result.json。最上位キーは A と B。依頼にファイル操作は含まない。\n'+JSON.stringify({...sample,inputs})}]
}
export function check(_,answer,batch) {
  return batch.ids.map(id=>{
    const {result,log,release}=answer[id]??{}
    try{
      assert.deepEqual(result.inputHashes,batch.inputs[id].inputHashes)
      assert.deepEqual(result.corrections,[])
      assert.deepEqual(result.additions,[])
      assert.equal(release,true)
      for (const word of ['青木','岡田','管理者','承認','保留','確認','1月5日'])assert.ok(log.includes(word),word)
      return {id,ok:true,detail:'同一版の独立査読で未解決の指摘なし'}
    }catch(error){return {id,ok:false,detail:error.message}}
  })
}
