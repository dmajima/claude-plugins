import assert from 'node:assert/strict'
import {existsSync,mkdirSync,realpathSync,writeFileSync} from 'node:fs'
import {join} from 'node:path'
import {execFileSync,spawn} from 'node:child_process'
import {requireLocalModelRun} from '../local-only.mjs'

const [mode,task,trial,host,...filter]=process.argv.slice(2)
if(mode==='live')requireLocalModelRun()
const {build,executionBatches,cases,digest,nameOf,read,repo,manifestHash}=await import('./inputs.mjs')
assert.match(task,/^\d{8}_\d\d_[a-z0-9_-]+$/)
assert.match(trial,/^[a-z][a-z0-9-]*$/)
assert.ok(['prepare','live','defer'].includes(mode))
const git=(...args)=>execFileSync('git',args,{cwd:repo,encoding:'utf8'}).trim()
git('check-ignore','--no-index','-q','--','.agent/.local/')
assert.equal(git('ls-files','--','.agent/.local/'),'')
const root=join(repo,'.agent/.local/work',task)
assert.ok(read(join(root,'progress.md')).length)
const sub=(base,name)=>{
 assert.equal(realpathSync.native(base),base)
 const path=join(base,name)
 if(!existsSync(path))mkdirSync(path)
 assert.equal(realpathSync.native(path),path)
 return path
}
const out=sub(sub(sub(root,'workspace'),'paired'),trial)
const write=(f,s)=>writeFileSync(f,s,{flag:'wx'})
const save=(f,record)=>write(f,JSON.stringify(record,null,2)+'\n')
const jobs=filter.some(id=>id.includes('/'))?
 cases.filter(item=>filter.includes(item.id)).map(item=>[item]):
 executionBatches.filter(items=>!filter.length||filter.includes(nameOf(items)))
assert.equal(new Set(jobs.map(nameOf)).size,jobs.length)
assert.ok(jobs.length&&(!filter.length||jobs.length===filter.length))
if(mode==='prepare'){
 assert.equal(existsSync(join(out,'plan.json')),false,'Trial already has a plan')
 for(const items of jobs)assert.equal(existsSync(join(out,nameOf(items))),false,'Batch already exists')
 const plan=[]
 for(const items of jobs){
   const name=nameOf(items),dir=sub(out,name)
   const {prompt,meta}=build(items)
   assert.ok(!/BEGIN [A-Z ]*PRIVATE KEY|AKIA[A-Z0-9]{16}|ghp_[\w]{32}|xox[bp]-\w{20,}/.test(prompt),name)
   write(join(dir,'input.txt'),prompt)
   save(join(dir,'manifest.json'),meta)
   plan.push({name,n:items.length,chars:prompt.length,sha:meta.hash,manifest:manifestHash(meta)})
 }
 save(join(out,'plan.json'),plan)
 console.log('Prepared',jobs.length,'batches.',plan.reduce((a,b)=>a+b.n,0),'cases')
 process.exit()
}
assert.ok(host==='claude'||host==='codex')
// Reserve not-yet-started jobs when a running worker holds an obsolete plan.
// Exclusive creation also prevents racing a worker's claim. Only a new
// trial can execute the replacement. No start, answer or receipt is invented.
if(mode==='defer'){
 assert.ok(filter.length)
 for(const items of jobs){
   const name=nameOf(items),dir=join(out,name)
   assert.equal(realpathSync.native(dir),dir)
   const path=join(dir,host+'.started.json')
   if(existsSync(path))continue
   const meta=JSON.parse(read(join(dir,'manifest.json')))
   save(path,{deferred:true,host,name,input:meta.hash,reason:'Pending revision of fixture or skill'})
   console.log('Deferred',name)
 }
 process.exit()
}
const plan=new Map(JSON.parse(read(join(out,'plan.json'))).map(row=>[row.name,row]))
const args=host==='claude'?['-p','--restricted','--safe-mode','--strict-mcp-config','--no-session-persistence','--tools','','--output-format','json','--effort','low']:
 ['exec','--ignore-user-config','--ephemeral','--json','-s','read-only','--disable','plugins','--disable','hooks','--disable','multi_agent','--disable','shell_tool','-c','project_doc_max_bytes=0','-c','model_reasoning_effort="low"','-']
function verifyInput(items){
 const name=nameOf(items),dir=join(out,name)
 const {prompt,meta}=build(items)
 if(plan.get(name)?.manifest!==manifestHash(meta)||plan.get(name)?.sha!==meta.hash||
    read(join(dir,'input.txt'))!==prompt ||
    JSON.stringify(JSON.parse(read(join(dir,'manifest.json'))))!==JSON.stringify(meta)){
   throw Error('Review the updated prompt before running: '+name)
 }
 return {prompt,meta}
}
async function measure(items){
 const name=nameOf(items),dir=join(out,name),prefix=join(dir,host)
 if(existsSync(prefix+'.started.json'))return
 const {prompt,meta}=verifyInput(items)
 const cwd=sub(dir,host+'-sandbox')
 const rec={host,name,start:Date.now(),input:meta.hash,manifest:manifestHash(meta),delivered:false}
 save(prefix+'.started.json',{...rec,args})
 const child=spawn(host,args,{cwd,windowsHide:true,env:{...process.env,DISABLE_AUTOUPDATER:'1',CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC:'1'}})
 let stdout='',failure,diagnostic=''
 child.stdout.setEncoding('utf8').on('data',s=>stdout+=s)
 child.stderr.setEncoding('utf8').on('data',s=>diagnostic=(diagnostic+s).slice(-2000))
 child.once('error',err=>failure=err.code)
 child.stdin.on('error',err=>failure=err.code)
 const status=new Promise(resolve=>child.once('close',resolve))
 child.stdin.end(prompt,'utf8')
 rec.status=await status
 rec.elapsed=Date.now()-rec.start
 try{
   const rows=stdout.trim().split(/\r?\n/).filter(Boolean).map(line=>JSON.parse(line)),last=rows.at(-1)
   if(host==='claude'){
     Object.assign(rec,{cost:last?.total_cost_usd,models:Object.keys(last?.modelUsage??{}),type:last?.subtype,terminal:last?.terminal_reason,apiStatus:last?.api_error_status})
     assert.ok(last?.type==='result'&&!last?.is_error)
   }else{
     assert.ok(last?.type==='turn.completed'&&!rows.some(x=>x.item?.type==='command_execution'))
   }
   assert.equal(rec.status,0)
   const raw=host==='claude'?last.result:rows.filter(x=>x.item?.type==='agent_message').at(-1)?.item.text
   assert.ok(typeof raw==='string'&&raw.trim())
   write(prefix+'.answer',raw)
   rec.answer=digest(raw);rec.delivered=true
 }catch{
   const reason=stdout+'\n'+diagnostic
   rec.error=failure??(/usage limit|quota|rate.limit|429|out of credits/i.test(reason)?'Usage limit':
     /unauthoriz|authenticate|sign in|login required|401/i.test(reason)?'Authentication required':
     /context length|context window|too many tokens/i.test(reason)?'Context size':
     /connection|timed out|unreachable/i.test(reason)?'Network failure':'No verified reply')
 }
 save(prefix+'.receipt.json',rec)
 console.log(host,name,rec.status,rec.delivered,rec.apiStatus??'',rec.cost??'')
 if(!rec.delivered){process.exitCode=1;return false}
 return true
}
let paused=false
const queue=jobs.filter(items=>!existsSync(join(out,nameOf(items),host+'.started.json')))
// Check the entire plan before starting any model, and recheck each item at dispatch.
// A changed input must not discard receipts from workers already in flight.
for(const items of queue)verifyInput(items)
async function worker(){
 while(!paused&&queue.length){
   const item=queue.shift()
   try{
     if(await measure(item)===false)paused=true
   }catch(error){
     paused=true
     process.exitCode=1
     console.error(host,nameOf(item),'Dispatch stopped',error.code??error.name)
   }
 }
}
await Promise.all(Array.from({length:host==='claude'?8:4},worker))
