import assert from 'node:assert/strict'
import {digest} from './inputs.mjs'

// A decision belongs to this pair of receipts and this version of the case.
// A rerun, changed rubric, or new failing check requires fresh review.
export function pairKey({id,current:{claude:a,codex:b}}){
 return digest(JSON.stringify([id,...[a,b].map(r=>
   [r.host,r.trial,r.start,r.input,r.index,r.answer,r.gradedAgainst,r.state])]))
}
export function classify(record,decisions={}){
 const {claude:a,codex:b}=record.current
 if(!a?.fresh||!b?.fresh||!a.answer||!b.answer||a.input!==b.input)return 'incomplete'
 if(!a.recordedCase||a.recordedCase!==a.gradedAgainst||b.recordedCase!==b.gradedAgainst||
    a.gradedAgainst!==b.gradedAgainst)return 'incomplete'
 if(a.issues.length||b.issues.length)return 'inspect'
 if(a.state===b.state)return 'matched'
 const decision=decisions[record.id]
 if(!decision||decision.pair!==pairKey(record))return 'compare'
 assert.ok(typeof decision.reason==='string'&&decision.reason.trim().length>12,record.id)
 return 'equivalent'
}
