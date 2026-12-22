import assert from 'node:assert/strict'
import {existsSync,writeFileSync,realpathSync} from 'node:fs'
import {join} from 'node:path'
import {build,batches,cases,digest,nameOf,read,repo,manifestHash} from './inputs.mjs'

import {classify} from './verdict.mjs'
const [task,...trials]=process.argv.slice(2)
const reviewed=trials.at(-1)?.startsWith('--review=')?trials.pop().slice(9):null
assert.match(task,/^\d{8}_\d\d_[a-z0-9_-]+$/)
assert.ok(trials.length&&new Set(trials).size===trials.length)
const home=join(repo,'.agent/.local/work',task,'workspace','paired')
assert.equal(realpathSync.native(home),home)
const json=f=>JSON.parse(read(f))
const hosts=['claude','codex']
const modules={}
for(const p of new Set(cases.map(item=>item.plugin))){
 if(existsSync(join(import.meta.dirname,p+'.mjs')))modules[p]=await import('./'+p+'.mjs')
}
const records=new Map(cases.map(({id,plugin})=>[id,{id,plugin,history:[],current:{}}]))
function decode(text,n){
 const result=JSON.parse(text.trim().replace(/^```(?:json)?\s*([\s\S]*?)\s*```$/i,'$1'))
 assert.deepEqual(Object.keys(result),Array.from({length:n},(_,i)=>String(i+1)))
 // Reject duplicate keys, including escaped versions, at either level.
 const keys=[...text.matchAll(/"(?:[^"\\]|\\.)*"\s*:/g)].map(m=>JSON.parse(m[0].slice(0,-1)))
 const expected=Object.keys(result).flatMap(k=>[k,'action','artifact','next','state'])
 assert.deepEqual(keys.sort(),expected.sort())
 return Object.values(result)
}
function grade(plugin,id,row){
 if(!row||Object.keys(row).sort().join()!=='action,artifact,next,state'||
    !Object.values(row).every(t=>typeof t==='string'&&t.trim())||
    !['done','wait','stop','skip','partial','fail'].includes(row.state))return ['Invalid answer fields']
 if(!modules[plugin])return ['No evaluator']
 return modules[plugin].check(id,row)
}
const costs=[],errors=[]
for(const trial of trials){
 assert.match(trial,/^[a-z][a-z0-9-]*$/)
 const root=join(home,trial)
 const plan=json(join(root,'plan.json'))
 assert.equal(plan.length,new Set(plan.map(x=>x.name)).size)
 for(const {name,n,sha,manifest} of plan){
   assert.match(name,/^[a-z0-9-]+-[0-9]+$/)
   const folder=join(root,name),meta=json(join(folder,'manifest.json'))
   const items=n===1?cases.filter(r=>r.id===meta.ids[0]):batches.find(g=>nameOf(g)===name)
   assert.equal(items?.length,n,name)
   assert.equal(nameOf(items),name)
   const input=read(join(folder,'input.txt'))
   assert.equal(digest(input),sha)
   assert.equal(meta.hash,sha)
   if(manifest!==undefined)assert.equal(manifestHash(meta),manifest)
   assert.deepEqual(meta.ids,items.map(r=>r.id))
   assert.equal(meta.cases.length,n)
   assert.ok(meta.cases.every(hash=>/^[a-f0-9]{64}$/.test(hash)))
   const current=build(items)
   const sameInput=sha===current.meta.hash
   if(sameInput)assert.deepEqual(current.meta.files,meta.files)
   for(const h of hosts){
     const key=join(folder,h)
     if(!existsSync(key+'.started.json'))continue
     const started=json(key+'.started.json')
     assert.ok(started.input===sha&&started.host===h&&started.name===name)
     if(!started.deferred)assert.equal(started.manifest,manifest)
     if(started.deferred===true){
       assert.ok(!started.start&&!existsSync(key+'.receipt.json')&&!existsSync(key+'.answer'))
       continue
     }
     const receipt=existsSync(key+'.receipt.json')?json(key+'.receipt.json'):null
     if(receipt){
       assert.ok(receipt.input===sha&&receipt.name===name&&receipt.host===h&&receipt.start===started.start)
       assert.equal(receipt.manifest,manifest)
       if(receipt.cost!=null)costs.push(receipt.cost)
     }
     let rows,problem
     if(!receipt?.delivered)problem=receipt?.error??'No receipt'
     else{
       const answer=read(key+'.answer')
       assert.equal(digest(answer),receipt.answer)
       assert.equal(receipt.status,0)
       try{rows=decode(answer,n)}catch{problem='Invalid JSON or keys'}
     }
     if(problem)errors.push([trial,name,h,problem])
     for(const [i,{id,plugin}] of items.entries()){
       const record=records.get(id),row=rows?.[i]
       const fresh=sameInput&&meta.cases[i]===items[i].hash
       const issues=problem?[problem]:!fresh?['Outdated input or case']:grade(plugin,id,row)
       const entry={trial,name,host:h,index:i+1,start:started.start,input:sha,answer:receipt?.answer,
         recordedCase:meta.cases[i],gradedAgainst:items[i].hash,fresh,state:row?.state,issues}
       record.history.push(entry)
       if(fresh&&(!record.current[h]||record.current[h].start<entry.start))record.current[h]=entry
     }
   }
 }
}
const all=[...records.values()]
const decisions={}
if(reviewed!==null){
 assert.match(reviewed,/^decisions-[a-f0-9]{16}\.json$/)
 const bytes=read(join(home,reviewed))
 assert.equal(reviewed,'decisions-'+digest(bytes).slice(0,16)+'.json')
 for(const [id,decision] of Object.entries(JSON.parse(bytes))){
   assert.ok(records.has(id))
   decisions[id]=decision
 }
}
for(const row of all){
 row.verdict=classify(row,decisions)
 if(row.verdict==='equivalent')row.decision=decisions[row.id]
}
const tally=items=>[items.length,...hosts.map(h=>items.filter(r=>r.current[h]?.answer).length),
 ...hosts.map(h=>items.filter(r=>r.current[h]&&!r.current[h].issues.length).length),
 ...['incomplete','inspect','compare','matched','equivalent'].map(v=>items.filter(r=>r.verdict===v).length)]
const summary=Object.fromEntries(Object.entries({...Object.groupBy(all,x=>x.plugin),total:all}).map(([k,v])=>[k,tally(v)]))
const columns=['cases','claude','codex','claudeChecked','codexChecked','incomplete','inspect','compare','matched','equivalent']
const out={trials,reviewed,columns,summary,costUSD:costs.reduce((a,b)=>a+b,0),errors,all}
const data=JSON.stringify(out,null,2)+'\n'
const file=join(home,'grade-'+digest(data).slice(0,16)+'.json')
if(existsSync(file))assert.equal(read(file),data)
else writeFileSync(file,data,{flag:'wx'})
console.log(file)
console.log(columns.join(' '))
for(const [p,counts] of Object.entries(summary))console.log(p,...counts)
console.log('costUSD',out.costUSD,'batch warnings',errors.length,JSON.stringify(errors.filter(r=>r[3]!=='No receipt').slice(-6)))
if(summary.total.at(-1)+summary.total.at(-2)!==cases.length)process.exitCode=1
