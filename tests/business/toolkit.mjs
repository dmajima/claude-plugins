import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { mkdirSync, readFileSync, existsSync, writeFileSync, readdirSync, unlinkSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { pathToFileURL } from 'node:url'
import { capture } from './process.mjs'

export async function run({installed,root,env,python,bash,cases,record}) {
  const plugin=installed['extension-toolkit']
  const scripts=join(plugin,'references/scripts')
  const task=(skill,n,actual,scope,level='component')=>{
    const row=cases.find(c=>c.skill==='extension-toolkit:'+skill && c.file.includes('/case-'+String(n).padStart(2,'0')+'_'))
    assert.ok(row,skill+'/'+n)
    record(row.file,level,actual,scope)
  }
  const call=(bin,args,code=0,cwd=root)=>{
    const res=capture(bin,args,{env,cwd,windowsHide:true,timeout:60000})
    assert.ifError(res.error)
    assert.equal(res.status,code,args.join(' ')+'\n'+res.stderr+res.stdout)
    return (code?res.stderr:res.stdout).trim()
  }
  const path=f=>join(root,f)
  const put=(f,data)=>{
    mkdirSync(dirname(path(f)),{recursive:true})
    writeFileSync(path(f),typeof data==='string'?data:JSON.stringify(data))
  }
  const read=f=>readFileSync(path(f),'utf8').replaceAll('\r\n','\n')
  const hash=f=>createHash('sha256').update(read(f)).digest('hex')
  const json=f=>JSON.parse(read(f))
  const native=(name,args,status)=>call(process.execPath,[join(scripts,'native',name+'.mjs'),'--root',root,...args],status)
  const scaffold=(args,status)=>native('scaffold',args,status)
  const apply=args=>{
    const preview=scaffold(args)
    assert.match(preview,/^preview /)
    const out=scaffold([...args,'--apply'])
    assert.match(out,/^write /)
    assert.equal(scaffold([...args,'--apply']),'No changes')
    return out
  }
  const pt='plugin-toolkit',st='skill-toolkit',rt='readme-toolkit',mt='marketplace-toolkit'
  const nt='native-toolkit',er='extension-review',pub='marketplace-publish'
  const alpha='plugins/alpha/'
  const meta=['--name','alpha','--author','Example','--description','請求内容を検証する']
  const create=['create',...meta,'--skill','audit','--host','both','--year','2026']
  const preview=scaffold(create)
  assert.deepEqual(readdirSync(root),[])
  task(pt,5,preview,'非対話の引数で生成対象を提示し、明示適用前は書込みなし')
  const generated=apply(create)
  const manifest=h=>alpha+'.'+h+'-plugin/plugin.json'
  for(const h of ['claude','codex']) assert.equal(json(manifest(h)).name,'alpha')
  assert.ok(!existsSync(path('.agents')) && !existsSync(path('.claude-plugin')))
  task(pt,1,generated,'両マニフェストと共通スキルを新規生成。未登録のまま再適用しても差分なし')
  const main=alpha+'skills/audit/SKILL.md'
  assert.match(read(main),/^---\nname: audit\n/)
  assert.ok(read(main).includes('references/procedures.md'))
  task(st,1,hash(main),'新規 SKILL.md と参照先を検査。ヒアリングを除く')
  const doc=alpha+'README.md'
  assert.match(read(doc),/## 使い方[\s\S]+## 利用例/)
  assert.ok(read(doc).includes('/alpha:audit') && read(doc).includes('$alpha:audit'))
  task(rt,1,hash(doc),'生成された README の必須見出しと両ホストの起動例')
  assert.match(read(alpha+'LICENSE'),/2026 Example/)
  assert.ok(read(doc).includes('[MIT License](LICENSE)'))
  const add=['add-skill',...meta,'--skill','second']
  const before=hash(main)
  const added=apply(add)
  assert.equal(hash(main),before)
  task(pt,3,added,'既存パッケージに機能追加。元のスキル本文を維持')
  const second=alpha+'skills/second/'
  assert.ok(read(second+'SKILL.md').includes('(references/procedures.md)'))
  assert.ok(read(second+'references/procedures.md').length>0)
  task(st,2,[hash(second+'SKILL.md'),hash(second+'references/procedures.md')],'非対話による追加と個別参照先の実在')
  assert.match(read(second+'README.md'),/人間向け.*実行時.*参照しません/)
  assert.ok(read(second+'README.md').includes('$alpha:second'))
  const conflict=alpha+'commands/taken.md'
  put(conflict,'---\ndescription: 予約済み\n---\n実行例\n')
  const blocked=scaffold(['add-skill',...meta,'--skill','taken','--apply'],1)
  assert.match(blocked,/Command and skill collide/)
  assert.ok(!existsSync(path(alpha+'skills/taken')))
  task(st,7,blocked,'既存コマンド名と一致する追加を作成前に拒否')
  unlinkSync(path(conflict))
  const catalog='.claude-plugin/marketplace.json',other='.agents/plugins/marketplace.json'
  const register=(host,name='alpha')=>['register','--name',name,'--host',host,'--marketplace','example']
  const sync=h=>['sync-readme','--name','alpha','--host',h]
  // A late failure must not strand a new catalog without its README.
  put('README.md','# Plugins\n')
  const fault=join(env.TMP,'fault.mjs')
  writeFileSync(fault,[
    "import fs from 'node:fs'",
    "import {syncBuiltinESMExports} from 'node:module'",
    "const rename=fs.renameSync",
    "fs.renameSync=(from,to)=>{if(to.endsWith('README.md')) throw Error('fixture write failure'); return rename(from,to)}",
    "syncBuiltinESMExports()"
  ].join('\n'))
  const failure=call(process.execPath,['--import',pathToFileURL(fault).href,join(scripts,'native/scaffold.mjs'),
    '--root',root,...register('claude'),'--apply'],1)
  assert.match(failure,/fixture write failure/)
  assert.equal(read('README.md'),'# Plugins\n')
  assert.ok(!existsSync(path(catalog)))
  put('README.md','# Plugins\n\n他市場の extraKnownMarketplaces と登録例。別の場所で \x60/plugin marketplace add .\x60 と \x60codex plugin marketplace add .\x60 を実行。\n\n\x60/plugin marketplace add ../dep\x60\n\n\x60codex plugin marketplace add ./vendor\x60\n')
  const first=apply(register('claude'))
  assert.equal(json(catalog).plugins.length,1)
  assert.ok(!existsSync(path(other)))
  task(mt,1,first,'新しいカタログと README を明示ホスト限定で作成')
  const stamp=hash(catalog)
  const claude=manifest('claude')
  const listing=read('README.md')
  assert.ok(listing.includes('Claude Code の \x60example-claude-plugins\x60 は、このリポジトリのルートで \x60/plugin marketplace add .\x60'))
  assert.ok(listing.includes('"example-claude-plugins": {'))
  assert.ok(listing.includes('/plugin marketplace add <リポジトリのURL>'))
  assert.ok(listing.includes('## 自動更新の有効化'))
  assert.ok(listing.includes('"autoUpdate": true'))
  assert.ok(!listing.includes('Codex CLI の \x60example-codex-plugins\x60'))
  put('README.md',listing.replace('0.1.0','0.0.9'))
  assert.match(native('check',[],1),/README/)
  apply(sync('claude'))
  assert.equal(read('README.md'),listing)
  assert.equal(hash(catalog),stamp)
  task(mt,4,{catalog:stamp,doc:hash('README.md')},'掲載版だけを再同期し、カタログ不変を検査')
  const refused=scaffold([...sync('codex'),'--apply'],1)
  assert.match(refused,/Not registered|Missing/)
  assert.ok(!existsSync(path(other)))
  apply(register('codex'))
  assert.ok(read('README.md').includes('Codex CLI の \x60example-codex-plugins\x60 は、このリポジトリのルートで \x60codex plugin marketplace add .\x60'))
  assert.equal(hash(catalog),stamp)
  assert.equal(json(other).plugins[0].name,'alpha')
  task(nt,2,{refused,catalog:stamp,doc:hash('README.md')},'片方だけの版同期、未登録側の拒否、明示登録と説明の保持','workflow')
  assert.equal(scaffold([...register('both'),'--apply']),'No changes')
  for (const file of [catalog,other]) assert.equal(json(file).plugins.length,1)
  task(mt,5,hash(other),'既存名の再登録で重複を生じない。選択の会話は対象外')
  const createBeta=create.map(arg=>arg==='alpha'?'beta':arg)
  apply(createBeta)
  const listed=hash('README.md')
  const codexBeta='plugins/beta/.codex-plugin/plugin.json'
  const source=read(codexBeta)
  put(codexBeta,{...json(codexBeta),version:'0.2.0'})
  for (const target of ['both','claude','codex']) {
    assert.match(scaffold([...register(target,'beta'),'--apply'],1),/Manifest version mismatch/)
  }
  assert.equal(hash('README.md'),listed)
  assert.equal(hash(catalog),stamp)
  put(codexBeta,source)
  const claudeBeta='plugins/beta/.claude-plugin/plugin.json'
  const originalClaude=read(claudeBeta)
  const publications=()=>[catalog,other,'README.md'].map(hash)
  const beforeInvalid=publications()
  for (const invalid of ['01.2.3','1a2b3',['1.2.3']]) {
    for (const f of [claudeBeta,codexBeta]) put(f,{...json(f),version:invalid})
    assert.match(scaffold([...register('both','beta'),'--apply'],1),/Invalid version/)
    assert.deepEqual(publications(),beforeInvalid)
  }
  put(claudeBeta,originalClaude)
  put(codexBeta,source)
  const secondReg=apply(register('both','beta'))
  for(const f of [catalog,other]) assert.deepEqual(json(f).plugins.map(p=>p.name).sort(),['alpha','beta'])
  task(mt,2,secondReg,'登録済みの項目を保持して両カタログと掲載一覧に追加')
  const current=hash('README.md')
  put(codexBeta,{...json(codexBeta),version:'0.2.0'})
  for (const target of ['both','claude','codex']) {
    assert.match(scaffold(['sync-readme','--name','beta','--host',target,'--apply'],1),/Manifest version mismatch/)
  }
  assert.equal(hash('README.md'),current)
  put(codexBeta,source)
  const checked=native('check',[])
  assert.match(checked,/PASS 2 packages/)
  task(mt,6,{first,checked},'非対話で新規登録し、失敗時の巻戻しと再実行後の掲載を確認')
  const changed=read('README.md').replace('バージョン','壊れた列')
  put('README.md',changed)
  assert.match(native('check',[],1),/README/)
  const stopped=scaffold([...sync('both'),'--apply'],1)
  assert.equal(read('README.md'),changed)
  put('README.md',changed.replace('壊れた列','バージョン'))
  const beta='plugins/beta/'
  const license=join(plugin,'skills/mit-license-toolkit/references/scripts/license')
  const invokeLicense=(op,options=[],rc=0)=>call(python,['-I','-B',join(license,op+'_license.py'),path(beta),...options],rc)
  unlinkSync(path(beta+'LICENSE'))
  for(const h of ['claude','codex']) {
    const f=beta+'.'+h+'-plugin/plugin.json'
    const meta=json(f)
    delete meta.license
    put(f,meta)
  }
  const missing=invokeLicense('apply',['--year','2026'],2)
  assert.match(missing,/--holder/)
  assert.ok(!existsSync(path(beta+'LICENSE')))
  task('mit-license-toolkit',5,2,'著作権者なしで生成を拒否し原状を維持')
  const args=['--holder','Acme Corp','--author','Acme Corp','--year','2026']
  const plan=JSON.parse(invokeLicense('apply',args))
  assert.equal(plan.changes.length,3)
  invokeLicense('apply',[...args,'--apply',plan.digest])
  assert.match(invokeLicense('verify'),/PASS/)
  assert.match(read(beta+'LICENSE'),/2026 Acme Corp/)
  assert.deepEqual(JSON.parse(invokeLicense('apply',args)).changes,[])
  task('mit-license-toolkit',4,hash(beta+'LICENSE'),'明示した著作権者で LICENSE と両マニフェストへ適用、再検証と冪等性')
  const git=(...args)=>call('git',args)
  git('init','-q','-b','main')
  const gate=join(plugin,'skills/marketplace-publish/references/scripts/git/check-branch.sh')
  const denied=call(bash,[gate],1)
  assert.match(denied,/Protected branch or upstream: main/)
  git('branch','-m','work')
  call(bash,[gate])
  task(pub,6,denied,'main での停止と作業ブランチでの通過。送信や公開はしない')

  // Run the actual installed extension-review checker against generated and defective inputs.
  const checker=join(plugin,'skills/extension-review/references/scripts/checks/run_checks.py')
  let seq=0
  const scan=(target='',scope='')=>{
    const output=join(env.TMP,'checks-'+(seq++)+'.json')
    call(python,['-I','-B',checker,'--target',path(target),'--scope-root',path(scope),'--output',output])
    const result=JSON.parse(readFileSync(output,'utf8'))
    assert.ok(result.checks.length && result.checks.every(c=>c.status!=='error'))
    assert.equal(result.issue_count,result.issues.length)
    return result
  }
  const clean=scan()
  assert.deepEqual(clean.issues,[])
  assert.equal(clean.counts.skills,3)
  task(er,14,clean.counts,'合成した両カタログとルート README に対する機械検査のみ')
  const one=scan(beta,beta)
  assert.deepEqual(one.issues,[])
  assert.equal(one.counts.skills,1)
  assert.equal(one.counts.claude_hooks??0,0)
  assert.equal(one.counts.codex_hooks??0,0)
  task(er,13,one.counts,'1スキル、フックなしのプラグインで機械検査')
  const healthy=scan(main,alpha)
  assert.deepEqual(healthy.issues,[])
  assert.equal(healthy.counts.skills,1)
  task(er,10,healthy.issue_count,'正常なスキルで機械指摘ゼロ。専門家の合否判断は対象外')
  const good=read(main)
  put(main,good+'\n本文\n'.repeat(105))
  const oversized=scan(main,alpha).issues.map(i=>i.item)
  assert.ok(oversized.includes('SKILL.md 200 行超過'))
  task(st,8,oversized,'行数制限超過の検出まで。分割内容は対象外')
  task(er,1,oversized,'スキル単体の検査、過大本文を検出')
  put(main,good)
  const command=alpha+'commands/audit.md'
  put(command,'---\ndescription: 監査\n---\n$ARGUMENTS\n')
  const collision=scan(alpha,alpha).issues.map(i=>i.item)
  assert.ok(collision.some(i=>i.startsWith('P-1-7')))
  assert.ok(collision.includes('argument-hint 欠落（ADR-023）'))
  const items=scan(command,alpha).issues.map(i=>i.item)
  assert.ok(items.some(i=>i.includes('argument-hint')))
  task(er,7,items,'単一コマンドへの必須項目検査')
  unlinkSync(path(command))
  const agent=alpha+'agents/demo.toml'
  put(agent,'name="demo"\ndescription="検証"\ndeveloper_instructions="確認する"\n')
  assert.equal(scan(agent,alpha).issue_count,0)
  put(agent,'name="demo"\ndescription=""\n')
  const invalid=scan(agent,alpha).issues
  assert.equal(invalid[0].detail,'description, developer_instructions')
  task(er,8,invalid[0].detail,'単一エージェント定義の不備を検出')
  unlinkSync(path(agent))
  const metaFile=json(claude)
  put(claude,{...metaFile,hooks:'./adapters/test.json'})
  const hook=alpha+'adapters/test.json'
  put(hook,{hooks:{SessionStart:[{hooks:[{type:'command',command:'pwsh invalid.ps1',timeout:10}]}]}})
  const hooks=scan(alpha,alpha)
  assert.equal(hooks.counts.claude_hooks,1)
  const issues=hooks.issues.filter(i=>i.file.endsWith('test.json')).map(i=>i.item)
  assert.ok(issues.includes('PowerShell ベタ起動の hook 検出'))
  task(er,2,hooks.counts,'明示指定フックを含むプラグイン全体を検査')
  task(er,3,issues,'フックの禁止シェルを検出、対象コマンド自体は実行しない')
  put(claude,'{')
  put(main,good+'\nC:\\Users\\sample\\demo\n')
  const errors=scan(alpha,alpha).issues
  assert.ok(errors.some(i=>i.file.endsWith('plugin.json') && i.item==='JSON 不正' && i.severity==='Critical'),JSON.stringify(errors))
  assert.ok(errors.some(i=>i.file.endsWith('SKILL.md') && i.item.includes('Windows ドライブレター') && i.severity==='High'),JSON.stringify(errors))
  task(er,5,errors.map(i=>[i.severity,i.item]),'壊れた JSON と絶対パスを同時検出。拒否判定の生成は除く')
  const token='gh'+'p_'+'a'.repeat(36)
  put(beta+'example.env','dummy')
  put(beta+'sample.txt',token)
  const flagged=scan(beta,beta)
  const names=flagged.issues.filter(i=>i.severity==='Critical').map(i=>i.item)
  assert.ok(names.some(s=>s.includes('ファイル名')) && names.some(s=>s.includes('内容パターン')))
  assert.ok(!JSON.stringify(flagged).includes(token))
  task(pub,7,names,'同梱チェッカーで合成値・ファイル名を検出し、生の値は出力しない。公開操作は除く')
}
