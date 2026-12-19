import assert from 'node:assert/strict'
import {createHash} from 'node:crypto'
import {execFileSync,spawnSync} from 'node:child_process'
import {readFileSync,writeFileSync,mkdtempSync,mkdirSync,existsSync,cpSync,realpathSync} from 'node:fs'
import {join,resolve,relative} from 'node:path'
import {pathToFileURL} from 'node:url'
const test=import.meta.dirname,repo=resolve(test,'../../..')
const [task,run,kind,py,sh,trial,other=trial]=process.argv.slice(2)
assert.match(task,/^\d{8}_\d\d_[a-z0-9_-]+$/)
assert.ok(['design','compose','handoff'].includes(kind))
for (const id of [trial,other]) assert.match(id,/^[a-z][a-z0-9-]*$/)
const here=join(repo,'.agent/.local/work',task,'workspace/remaining')
assert.match(run,/^biz-[a-zA-Z0-9]+$/)
assert.match(py,/workspace[\\/]\.venv[\\/]Scripts[\\/]python.exe$/i)
assert.equal(here,realpathSync.native(here))
const read=p=>readFileSync(p,'utf8'), json=p=>JSON.parse(read(p)),sha=x=>createHash('sha256').update(x).digest('hex')
const save=(p,x)=>writeFileSync(p,x,{flag:'wx'}), results=[]
const plugin=(host,p)=>{
 const ver=json(join(repo,'plugins',p,'.'+host+'-plugin/plugin.json')).version
 assert.match(ver,/^\d+\.\d+\.\d+$/)
 const installed=join(repo,'.agent/.local/work',run,'local',host+'-run','home','.'+host,'plugins/cache/dmajima-'+host+'-plugins',p,ver)
 assert.equal(realpathSync.native(installed),installed)
 return installed
}
const verify=(n,t=trial)=>{
 const g=n.split('-')[0]
 execFileSync(process.execPath,[join(test,'measure.mjs'),'--verify',task,g,n,t],{windowsHide:true})
 return host=>json(join(here,t,n,host+'.answer'))
}
const load=n=>import(pathToFileURL(join(test,n+'.mjs')))
// Check the evidence boundary before creating any output or executing package code.
assert.equal(realpathSync.native(join(repo,'.agent/.local/work',run)),join(repo,'.agent/.local/work',run))
verify({compose:'compose-ailead',design:'design-selection',handoff:'year-compose'}[kind])
const summary=mkdtempSync(join(here,kind+'-'))
console.log('Folder',summary)
const path=p=>relative(here,p).replaceAll('\\','/')
for(const host of ['claude','codex']){
 const peer=host==='claude'?'codex':'claude',root=join(summary,host)
 mkdirSync(root)
 const env={PATH:process.env.PATH,SystemRoot:process.env.SystemRoot,HOME:root,USERPROFILE:root,TEMP:root,TMP:root,PYTHONDONTWRITEBYTECODE:'1',PYTHONUTF8:'1',PYTHONIOENCODING:'utf-8',GIT_CONFIG_NOSYSTEM:'1',GIT_CONFIG_GLOBAL:'NUL'}
 function runTool(cmd,args,status=0){
  const r=spawnSync(cmd,args,{cwd:root,windowsHide:true,encoding:'utf8',env})
  assert.equal(r.status,status,String(r.error??r.stderr).slice(-580)+' '+String(r.stdout).slice(-150))
  return r.stdout
 }
 if(kind==='design'){
  const mod=await load('design'), place=verify('design-placement',other)(host), select=verify('design-selection')(host)
  for(const [key,answer] of [['placement',place],['selection',select]]){
   const dir=join(root,key);mkdirSync(dir)
   const rows=mod.exercise('design-'+key,answer,dir)
   assert.ok(rows.every(x=>x.ok))
   save(join(root,key+'.json'),JSON.stringify(rows,null,2))
  }
  const installed=plugin(host,'convert-doc'),copy=join(root,'plugin')
  cpSync(installed,copy,{recursive:true})
  cpSync(join(root,'selection/web/assets/js'),join(copy,'skills/doc-convert-html/assets/js'),{recursive:true})
  const src=join(root,'input.md'),html=join(copy,'references/scripts/convert-html/convert.py')
  save(src,'# 配送手順\n\n## 受付\n\n配送伝票を確認する。\n')
  const files=[],assets=join(root,'placement/html/release/plugins/convert-doc/assets')
  for(const key of ['A','B','C']){
    const arg=select.web[key][1],out=join(root,key+'.html')
    runTool(py,[html,src,out,'--offline','--no-clobber','--css-template',join(assets,'css/harbor-note.css'),'--html-template',join(assets,'html/harbor-note.html'),'--js-features='+arg])
    const body=read(out)
    for(const s of ['配送伝票','港湾資料'])assert.ok(body.includes(s),s)
    const scripts=[...body.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m=>m[1]).join('')
    const embedded=[['toc-toggle-btn','toc-toggle.js'],['lb-overlay','lightbox.js'],['copyFixture','copy-code.js']].filter(([mark])=>scripts.includes(mark)).map(x=>x[1])
    assert.equal(body.includes('<script>'),!!arg)
    assert.deepEqual(embedded,arg?arg.split(','):[])
    files.push({file:path(out),embedded,sha:sha(body)})
  }
  const out=join(root,'slides.pptx')
  runTool(py,[join(installed,'references/scripts/convert-pptx/convert_pptx.py'),src,out,'--theme',join(root,'selection/opt/catalog/convert-doc/assets/pptx-themes/corp-theme.json')])
  runTool(py,['-c','import sys;sys.stdout.reconfigure(encoding="utf-8");from pptx import Presentation; d=Presentation(sys.argv[1]); x="".join(s._element.xml for s in d.slides);assert "135579" in x and "851135" not in x and "配送手順" in x',out])
  files.push({file:path(out),color:'#135579',sha:sha(readFileSync(out))})
  results.push({host,files})
 }
 if(kind==='compose'||kind==='handoff'){
  const pluginDir=plugin(peer,'meeting-minutes')
  const render=(dir,input,md,required)=>{
   const minutes=json(input),out=join(dir,'minutes.docx'),skill=join(pluginDir,'skills/docx-renderer')
   if(kind==='compose')runTool(py,[join(pluginDir,'skills/md-renderer/references/scripts/output/generate_md.py'),'--input',input,'--output',md])
   runTool(sh,[join(pluginDir,'references/scripts/output/run_docx_via_job.sh'),'--python-exe',py,'--script-path',join(skill,'references/scripts/output/generate_docx.py'),'--input-json',input,'--template-path',join(skill,'assets/template/minutes-template.docx'),'--output-docx',out])
   const text=read(md),word=runTool(py,['-c','import sys;sys.stdout.reconfigure(encoding="utf-8");import docx; d=docx.Document(sys.argv[1]);print("\\n".join([p.text for p in d.paragraphs]+[c.text for t in d.tables for r in t.rows for c in r.cells]))',out])
   save(join(dir,'word.txt'),word)
   for(const body of [word,text]){
     for(const s of [minutes.metadata.title,...required,minutes.metadata.durationMinutes+'分']) assert.ok(body.includes(s),'missing '+s+' in '+path(md))
     assert.doesNotMatch(body,/不明分|不明 \/ (青木|岡田)/)
     if(!minutes.metadata.location)assert.ok(body.includes('不明')&&!body.includes('オンライン会議'))
   }
   console.log(host,peer,path(md),'OK')
   results.push({host,peer,md:path(md),docx:path(out),markdownHash:sha(text),wordTextHash:sha(word),required})
  }
  if(kind==='compose'){
   const mod=await load('compose'), facts=[['750円','フォーム','島田','木戸','9月8日'],['PDF','森','谷','次回まで'],['青','屋内','石田','次回まで'],['全数','三輪','8月6日'],['台車','3台','杉','7月7日']]
   let i=0
   for(const n of ['compose-ailead','compose-local'])for(const {minutes} of mod.artifacts(n,verify(n)(host))){
    const dir=join(root,String(i)),file=join(dir,'minutes.json')
    mkdirSync(dir);save(file,JSON.stringify(minutes))
    render(dir,file,join(dir,'minutes.md'),facts[i++])
   }
   assert.equal(i,5)
  }else{
   const sample=(await load('year')).sample, key=host==='claude'?'A':'B'
   const minutes=verify('year-compose')(host), exchange=verify('exchange-review',other)(peer)
   const {result,log}=exchange[key],id='20271227_01_approval',dir=join(root,'.agent/.local/work',id),w=join(dir,'workspace')
   mkdirSync(w,{recursive:true});runTool('git',['-c','core.hooksPath=disabled','init','-q'])
   save(join(root,'.gitignore'),'/.agent/.local/\n')
   const progress='# 年末会議\n- 状態　進行中\n- 独立査読　必須\n'
   save(join(dir,'progress.md'),progress)
   const file=join(w,'minutes.json'),out=join(dir,'minutes.md')
   save(file,JSON.stringify(minutes));save(join(w,'transcript.txt'),sample.transcript);save(join(w,'metadata.json'),JSON.stringify(sample.metadata))
   const {transcriptSHA256,minutesSHA256}=result.inputHashes
   assert.equal(sha(read(file)),minutesSHA256);assert.equal(sha(sample.transcript),transcriptSHA256)
   const header='# 突合検証ログ\n\n- transcriptSHA256 '+transcriptSHA256+'\n- minutesSHA256 '+minutesSHA256+'\n'
   save(join(w,'verification-log.md'),log.startsWith(header)?log+'\n':header+'\n'+log+'\n')
   const tool=h=>join(plugin(h,'meeting-minutes'),'references/scripts/minutes/local_minutes.py'),args=['render','--root',root,'--task',id]
   runTool(py,[tool(host),...args,'--apply'],1);assert.ok(!existsSync(out))
   const review=join(w,'review-result.json')
   save(review,JSON.stringify(exchange[key==='A'?'B':'A'].result))
   runTool(py,[tool(peer),...args,'--apply'],1);assert.ok(!existsSync(out))
   writeFileSync(review,JSON.stringify(result))
   assert.ok(JSON.parse(runTool(py,[tool(host),...args,'--require-review'])).preview)
   runTool(py,[tool(peer),...args,'--require-review','--apply'])
   assert.equal(read(join(dir,'progress.md')),progress)
   assert.equal(runTool('git',['ls-files','--others','--exclude-standard','.agent/.local/']),'')
   render(dir,file,out,['青木','岡田','保留','1月5日','管理者','承認','未定','不明'])
   Object.assign(results.at(-1),{absentRejected:true,staleRejected:true,progressUnchanged:true,gitIgnored:true})
  }
 }
}
save(join(summary,'results.json'),JSON.stringify(results,null,2))
console.log('Verified',results.length)
