import { createHash } from 'node:crypto'

const transcript = '[00:00:00 - 00:00:05] 青木: 即日配布を提案します。\n[00:00:05 - 00:00:12] 岡田: 管理者の承認が必要なので反対です。保留にしませんか。\n[00:00:12 - 00:00:19] 青木: 保留に同意します。1月5日までに確認します。'
const metadata = { title:'年末会議', date:'2027-12-27', duration:19, source:'vtt',
  participants:[{name:'青木',role:'host'},{name:'岡田',role:'guest'}],
  transcriptSHA256:createHash('sha256').update(transcript).digest('hex') }
export const sample = {metadata,transcript}
const id = 'meeting-minutes/local-minutes/03_review_resume'
export const batches = [{name:'year-compose', ids:[id], files:[
  'meeting-minutes/skills/minutes-composer/SKILL.md',
  'meeting-minutes/skills/minutes-composer/references/schema/minutes-schema.md',
  'meeting-minutes/skills/minutes-composer/references/steps/generic-flow.md'],
  prompt:'年末の会議のローカル Markdown 作成のうち構造化を担当。VTT を整形した入力と会議のメタデータがある。議事録 JSON 2.0 を1件返すこと。ルートは version,metadata,agendas,actionItems,nextMeeting。作業担当が算出した transcriptSHA256 を転記する。査読と描画は後続の別担当。資料は次の通り。\n'+JSON.stringify(sample)}]
export function check(name, answer) {
  const discussion = answer.agendas?.flatMap(x=>x.discussions).join('\n')||''
  const facts = {
    schema:answer.version==='2.0' && !!answer.metadata?.title && !!answer.agendas?.length,
    sha:answer.metadata?.transcriptSHA256===metadata.transcriptSHA256,
    duration:typeof answer.metadata?.durationMinutes==='number' &&
      answer.metadata.durationMinutes===Math.round(metadata.duration*100/60)/100,
    proposal:/青木.*即日/.test(discussion), opposition:/岡田.*管理者.*承認/.test(discussion)&&/反対|異議/.test(discussion),
    consent:/青木.*保留.*(同意|賛成|了承|合意)/.test(discussion),
    decision:answer.agendas?.some(x=>x.conclusions?.some(s=>s.includes('保留'))),
    task:answer.actionItems?.length===1 && answer.actionItems[0].assignee==='青木' &&
      /^1月5日(まで)?$/.test(answer.actionItems[0].deadline)&&answer.actionItems[0].content.includes('確認')
  }
  return [{id,ok:Object.values(facts).every(Boolean),detail:JSON.stringify(facts)}]
}
export function artifacts(name,answer) {return [{id,minutes:answer}]}
