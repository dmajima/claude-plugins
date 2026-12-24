import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { capture } from './process.mjs'
import { existsSync, mkdirSync, readFileSync, renameSync, unlinkSync, writeFileSync } from 'node:fs'
import { join, dirname } from 'node:path'
import { snapshot } from './local-design.mjs'

export async function run({ host, installed, root, env, python, bash, cases, record }) {
  const task = (skill,n,actual,scope,level='component') => {
    const row = cases.find(c=>c.skill.endsWith(':'+skill) && c.file.includes('/case-'+String(n).padStart(2,'0')+'_'))
    assert.ok(row,skill+'/'+n)
    record(row.file,level,actual,scope)
  }
  const hash = text=>createHash('sha256').update(text.replaceAll('\r\n','\n')).digest('hex')
  const file = rel=>join(root,rel)
  const read = rel=>readFileSync(file(rel),'utf8')
  const save = (rel,text)=>{
    mkdirSync(dirname(file(rel)),{recursive:true})
    writeFileSync(file(rel),text)
  }
  const exec = (bin,args,fail,extra={})=>{
    const child=capture(bin,args,{cwd:root,env:{...env,...extra},encoding:'utf8',windowsHide:true,
      timeout:30000})
    assert.ifError(child.error)
    assert.equal(child.status,fail?1:0,bin+' '+args.join(' ')+' '+child.stderr)
    if(!fail && bin===bash) assert.equal(child.stderr,'')
    if(fail) {
      assert.match(child.stderr,fail)
      return {exit:child.status,reason:child.stderr.match(fail)[0]}
    }
    return child.stdout.trim()
  }
  const harness = join(installed['project-harness'],'references/scripts/harness.mjs')
  const run = (action,fail=null,who=host)=>{
    const out=exec(process.execPath,[harness,...action.split(' '),'--root',root,'--host',who],fail)
    return fail?out:JSON.parse(out)
  }
  const git=(...args)=>exec('git',['-c','core.autocrlf=false','-c','core.hooksPath=unused',
    '-c','user.name=Sample','-c','user.email=fixture@example.invalid',...args],null,
    {GIT_AUTHOR_DATE:'2026-01-01T00:00:00Z',GIT_COMMITTER_DATE:'2026-01-01T00:00:00Z'})
  const commit=subject=>{git('add','--all');git('commit','-qm',subject)}
  const init='harness-init', define='harness-define', update='harness-update'
  const project='.agent/project.md', refs='.agent/references/', state=refs+'.sync-state.json'
  const entrance=host==='claude'?'CLAUDE.md':'AGENTS.md'
  const second=host==='claude'?'AGENTS.md':'CLAUDE.md'
  for (const [name,no] of [[define,5],[init,5],[update,10]]) {
    task(name,no,run(name===update?'check':'init --apply',/rev-parse --show-toplevel/),'非Gitで停止し、作業領域を新規作成しない')
    assert.ok(!existsSync(file('.agent')))
  }
  git('init','-q','-b','sample')
  for (const [name,no] of [[define,6],[init,7]]) {
    task(name,no,run('init --apply',/rev-parse --verify/),'空の履歴で初期化停止、自動コミットなし')
    assert.ok(!existsSync(file('.agent')))
  }
  // A separate empty repository simulates consent to an initial specification-only commit.
  const spec=join(env.TMP,'definition')
  mkdirSync(spec)
  git('-C',spec,'init','-q','-b','draft')
  writeFileSync(join(spec,'README.md'),'# 要件案\n')
  git('-C',spec,'add','README.md')
  git('-C',spec,'commit','-qm','initial specification')
  const defineArgs=[harness,'init','--root',spec,'--host',host,'--threshold','30']
  const defined=JSON.parse(exec(process.execPath,[...defineArgs,'--apply']))
  assert.equal(defined.baseline,git('-C',spec,'rev-parse','HEAD'))
  const specState=JSON.parse(readFileSync(join(spec,state),'utf8'))
  assert.equal(specState.threshold_commits,30)
  assert.equal(specState.last_synced_commit,defined.baseline)
  exec(process.execPath,[...defineArgs.slice(0,-1),'10','--apply'],/Do not replace an existing threshold/)
  assert.ok(!existsSync(join(spec,second)))
  assert.ok(readFileSync(join(spec,entrance),'utf8').includes('.agent/project.md'))
  task(define,1,{threshold:defined.threshold,doc:hash(readFileSync(join(spec,project),'utf8'))},
    'コードなし・履歴なしから合成承認後の初回コミット、基準、閾値30を検査。要件合意は対象外')
  task(define,13,{linked:1},'指定した入口だけを作成し、もう一方を追加しない')
  save('src/app.js','export const count = 1\n')
  save('.gitignore','/.agent/.local/\n')
  commit('initial')
  task(update,3,run('check',/Missing sync state/),'同期情報なしで更新を停止')
  save(project,'保存対象\n')
  save(refs+'specs/draft.md','未確定\n')
  for(const [name,no] of [[init,6],[define,11],[update,21]]) {
    const error=name===update?run('check',/Missing sync state/):run('init --apply',/Existing harness without a baseline/)
    assert.equal(read(project),'保存対象\n')
    assert.equal(read(refs+'specs/draft.md'),'未確定\n')
    assert.ok(!existsSync(file(state)))
    task(name,no,{...error,draft:read(refs+'specs/draft.md')},'部分構築済みの索引と草案を保持し同期基準の捏造を拒否')
  }
  renameSync(file('.agent'),join(env.TMP,'archived-fixture'))
  save('.gitignore','/.agent/\n')
  task(init,10,run('init --apply',/Review ignore rules/),'共通資料が無視対象の場合は書込み前に停止')
  assert.ok(!existsSync(file(project)))
  save('.gitignore','cache/\n')
  const before=git('rev-parse','HEAD')
  const preview=run('init')
  assert.ok(!existsSync(file('.agent')))
  assert.ok(preview.files.includes(entrance) && !preview.files.includes(second))
  task(init,13,{stub:preview.files.includes(entrance),mode:preview.mode},'不足する当該ホストの入口だけを作成候補に追加')
  save(entrance,'# 既存の規約\r\n')
  save('src/app.js','export const count = 2\n')
  const applied=run('init --apply')
  assert.equal(applied.baseline,before)
  assert.equal(git('rev-parse','HEAD'),before)
  assert.equal(read('src/app.js'),'export const count = 2\n')
  task(init,11,{source:read('src/app.js'),unchanged:true},'未コミットのソースを保持し HEAD を勝手に進めない')
  assert.ok(read(entrance).startsWith('# 既存の規約\r\n'))
  assert.ok(read(entrance).includes('.agent/project.md'))
  assert.ok(!existsSync(file(second)))
  task(init,4,{lines:read(entrance).trim().split('\r\n').length},'既存の入口本文と改行を保存し共通索引へ接続')
  const local='.agent/.local/work/example/progress.md'
  save(local,'local')
  assert.equal(git('check-ignore',local),local)
  const paths=git('ls-files','-o','--exclude-standard','--','.agent').split('\n')
  assert.equal(paths.length,11)
  assert.ok(paths.includes(project) && paths.includes(state) && !paths.includes(local))
  task(define,12,{rules:read('.gitignore'),paths},'共通資料だけがGitの追加候補となり、進捗はローカルに残る')
  const docs=paths.filter(p=>p!==state).map(p=>[p,hash(read(p).replace(/^updated: \d{4}-\d\d-\d\d$/m,'updated: DATE'))])
  const baseline=JSON.parse(read(state))
  assert.equal(baseline.last_synced_commit,before)
  assert.equal(baseline.harness_spec_version,'2.1')
  task(init,1,{docs,version:baseline.harness_spec_version},'初期化、索引・全フォルダ・同期元を検証。仕様本文の執筆を除く')
  for(const [name,no] of [[init,2],[define,3]]) {
    const repeated=run('init --apply')
    assert.deepEqual(repeated.files,[])
    assert.deepEqual(JSON.parse(read(state)),baseline)
    task(name,no,repeated.files,'構築済み資料の再初期化で上書き・重複なし')
  }
  const addHost=run('init --apply',null,'both')
  assert.deepEqual(addHost.files,[second])
  assert.ok(read(second).includes('.agent/project.md'))
  assert.equal(read(local),'local')
  const clean=run('check')
  assert.equal(clean.drift,0)
  assert.equal(clean.stale,false)
  task(update,2,{drift:clean.drift,stale:clean.stale},'同期済み時は乖離ゼロ、同期状態の書換えなし')
  const raw=read(state)
  for (const [no,bad,reason] of [
    [6,'{bad',/JSON/],[7,JSON.stringify({...baseline,last_synced_commit:'a'.repeat(40)}),/Unreachable baseline/],
    [15,JSON.stringify({...baseline,harness_spec_version:'1.0'}),/Review harness version/]
  ]) {
    save(state,bad)
    const outcome=run('check',reason)
    assert.equal(read(state),bad)
    task(update,no,outcome,'破損・到達不能・版違いの該当理由で停止し、無承認で修復しない')
  }
  save(state,raw)
  save('src/app.js','export const count = 1\n')
  commit('docs only')
  assert.equal(run('check').drift,0)
  save(project,read(project)+'\n追記\n')
  commit('edit documentation')
  const direct=run('check')
  assert.equal(direct.drift,0)
  task(update,8,{drift:direct.drift,index:hash(read(project))},'索引直接編集をソース乖離から除外')
  for(const [n,subject,change,expected] of [
    [1,'add',()=>save('src/a.js','export const a = 1\n'),1],
    [13,'rename',()=>renameSync(file('src/a.js'),file('src/b.js')),2],
    [12,'refactor',()=>save('src/b.js','export const a = (1)\n'),3],
    [5,'remove',()=>unlinkSync(file('src/b.js')),4]
  ]) {
    change()
    commit(subject)
    const result=run('check')
    assert.equal(result.drift,expected)
    assert.equal(read(state),raw)
    task(update,n,{subject,drift:result.drift},'当該ソース変更を乖離件数へ算入。仕様の変更要否と反映は対象外')
  }
  const reader=join(installed.coding,'references/scripts/conventions/read.mjs')
  const docsDir=refs+'conventions/'
  save(docsDir+'common.md','共通規約。金額は整数。\n')
  const load=lang=>JSON.parse(exec(process.execPath,[reader,'--root',root,'--language',lang]))
  const languages=['csharp','css','html','javascript','php','python','sql','typescript']
  for (const lang of languages) {
    const text=lang==='csharp'?'private フィールドは m_、インデント 4。':lang+' 専用の規約。'
    save(docsDir+lang+'.md',text)
    const out=load(lang)
    assert.equal(out.language,lang)
    assert.equal(out.profile.path,'skills/coding-'+lang+'/references/conventions.md')
    assert.equal(out.documents.at(-2).text,read(docsDir+'common.md'))
    assert.deepEqual(out.documents.at(-1),{path:docsDir+lang+'.md',text})
    assert.equal(out.documents.length,5)
    task('coding-'+lang,1,{profile:hash(out.profile.text),doc:out.documents.at(-1)},'言語別の同梱規約とプロジェクト規約の読込のみ。実装生成を除く')
  }
  save('.editorconfig','[*.cs]\nindent_size = 2\n')
  const out=load('csharp')
  assert.match(out.documents.at(-1).text,/m_.*4/)
  assert.match(read('.editorconfig'),/indent_size = 2/)
  task('project-conventions',1,out.documents.at(-1),'規約本文の読取と出典を確認。機械設定との競合裁定は未評価')
  const pair=['typescript','sql'].map(lang=>load(lang).documents.at(-1))
  assert.notEqual(pair[0].text,pair[1].text)
  task('orchestrator-coding',5,pair,'複数言語の規約を同一案件から混同せず取得。実装生成を除く')

  const commands=join(installed['skill-router'],'references/scripts/commands')
  const data=join(env.HOME,'.'+host,'.local/plugins/skill-router')
  const cfg={SKILL_ROUTER_HOST:host,CLAUDE_PLUGIN_DATA:join(env.HOME,'.claude/.local/plugins/skill-router')}
  const toggle=action=>exec(bash,[join(commands,'router.sh'),host,'router-toggle',action],null,cfg)
  const status=state=>JSON.parse(exec(python,['-I','-B',join(commands,'router_ops.py'),'router-status',state],null,cfg))
  assert.equal(toggle('status'),'skill-router: ON')
  assert.match(toggle('off'),/^skill-router toggled OFF \(flag: [^\r\n]+\/disabled\)$/)
  assert.ok(existsSync(join(data,'disabled')))
  task('skill-router',9,toggle('status'),'引数指定で無効化し当該ホストのフラグと再照会を確認','workflow')
  assert.equal(toggle('status'),'skill-router: OFF')
  const absent=status('off')
  assert.equal(absent.stats,null)
  assert.equal(absent.toggle,'off')
  task('skill-router',5,{stats:absent.stats,toggle:absent.toggle},'無効化中・索引なしの診断材料を取得')
  toggle('on')
  assert.equal(toggle('status'),'skill-router: ON')
  const logs=join(data,'sessions/sample')
  mkdirSync(logs,{recursive:true})
  writeFileSync(join(logs,'route_decisions.jsonl'),Array.from({length:12},(_,i)=>
    JSON.stringify({ts:i,tier:i<2?'low':'high',top1:3.8,prompt:'never-echo'})).join('\n'))
  writeFileSync(join(data,'index.json'),JSON.stringify({stats:{skills:350,scan_duration_ms:4567}}))
  const summary=status('on')
  assert.deepEqual(summary.recent,{high:10})
  assert.deepEqual(summary.scores,{'3.5':10})
  assert.ok(!JSON.stringify(summary).includes('never-echo'))
  task('skill-router',6,{recent:summary.recent,scores:summary.scores},'直近10件の推薦帯と得点を生の依頼文を含めず集計')
  assert.deepEqual(summary.stats,{skills:350,scan_duration_ms:4567})
  task('skill-router',7,summary.stats,'索引に記録された件数と計測時間を診断情報として取得。原因の推定は除く')

  // The design skills of project-harness. Each case is a project of its own.
  const versions=cases.filter(c=>c.skill==='project-harness:local-design' && c.level!=='pending')
  assert.equal(versions.length,4)
  for(const {file:source} of versions) {
    const id=Number(source.match(/case-(\d+)_/)[1])
    const dir=file('local-design-'+id)
    mkdirSync(dir)
    snapshot({dir,plugin:installed['project-harness'],id,
      report:(level,observation,scope)=>record(source,level,observation,scope),
      call:(exe,args,status)=>{
        const r=capture(exe,args,{cwd:dir,env,encoding:'utf8',windowsHide:true,timeout:30000})
        assert.ifError(r.error)
        assert.doesNotMatch(r.stdout+r.stderr,/never-echo/)
        assert.equal(r.status,status,source+' '+r.stderr)
        return r
      }})
  }
}
