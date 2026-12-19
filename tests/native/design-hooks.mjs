// Real CLI tools and unmodified plugins. Only the model replies are local fixtures.
import assert from 'node:assert/strict'
import { execFile, execFileSync } from 'node:child_process'
import { randomUUID } from 'node:crypto'
import { appendFileSync, cpSync, existsSync, mkdirSync, readFileSync, realpathSync, writeFileSync } from 'node:fs'
import { createServer } from 'node:http'
import { dirname, join, sep } from 'node:path'
import { promisify } from 'node:util'
import { repo, sandbox } from '../wave0/sandbox.mjs'
import { inventory, profile } from '../wave0/probe.mjs'
import { checkHooks } from './selection.mjs'
import { checkStandalone } from './standalone.mjs'

const windows = process.platform === 'win32'
const args = process.argv.slice(2)
assert.deepEqual(args, windows ? ['--windows-mxc'] : [], 'Windows requires explicit --windows-mxc')
const name = 'design-bridge'
const root = sandbox('design-hooks-')
console.log('RUN', root)
const market = join(root, 'market')
const source = join(repo, 'plugins', name)
const read = file => readFileSync(file, 'utf8')
const load = file => JSON.parse(read(file))
const put = (file, data) => {
  mkdirSync(dirname(file), {recursive:true})
  writeFileSync(file, data, {flag:'wx'})
}
const catalog = join(root, 'models.json')
const profiles = {}
const results = {versions:{}, windowsMxc:windows, edits:[]}
cpSync(source, join(market, 'plugins', name), {recursive:true})

for (const host of ['claude','codex']) {
  const codex = host === 'codex'
  const file = codex ? '.agents/plugins/marketplace.json' : '.claude-plugin/marketplace.json'
  const data = load(join(repo, file))
  data.plugins = data.plugins.filter(p => p.name === name)
  assert.equal(data.plugins.length, 1)
  put(join(market, file), JSON.stringify(data))
  checkStandalone(market, host)
  const {home, env, run} = profiles[host] = profile(root,host,'profiles')
  if (windows) env.PATH = join(env.ProgramFiles, 'Git', 'bin') + ';' + env.PATH
  results.versions[host] = run('--version')
  const id = name + '@' + data.name
  run('plugin','marketplace','add',market)
  if (!codex) run('plugin','install',id)
  const location = codex ? JSON.parse(run('plugin','add',id,'--json')).installedPath :
    JSON.parse(run('plugin','list','--json')).find(p => p.id === id && p.enabled).installPath
  const installed = realpathSync.native(location)
  assert.ok(installed.startsWith(home + sep))
  const manifest = '.' + host + '-plugin/plugin.json'
  const adapter = 'adapters/' + (codex ? 'codex' : 'claude-code') + '.json'
  for (const rel of [manifest,adapter,'references/scripts/hooks/mark_design_dirty.sh',
    'references/scripts/hooks/mark_patch.sh','references/scripts/hooks/codex_stop.sh',
    'references/scripts/hooks/block_unsynced_design.sh','references/scripts/hooks/pending_status.sh',
    'references/scripts/hooks/lib/design_bridge_common.sh']) {
    assert.deepEqual(readFileSync(join(installed,rel)),readFileSync(join(source,rel)),rel)
  }
  profiles[host].installed = installed
  if (codex) {
    put(catalog, run('debug','models'))
    Object.assign(profiles.codex,{id,installed,meta:load(join(source,manifest))})
  }
}

// Neither response uses a path or command from the request.
function reply(res, codex, model, turn, cwd, file) {
  const edit = turn === 1
  res.writeHead(200,{'Content-Type':'text/event-stream'})
  const send = (type,data) => res.write('event: '+type+'\ndata: '+JSON.stringify({type,...data})+'\n\n')
  const id = 'msg_' + turn
  if (codex) {
    const item = edit ? {type:'custom_tool_call',id:'ct_1',call_id:'call_1',name:'apply_patch',
      input:'*** Begin Patch\n*** Add File: '+file+'\n+LOCAL_SAMPLE\n*** End Patch',status:'completed'} :
      {type:'message',id,role:'assistant',content:[{type:'output_text',text:'ok'}]}
    send('response.created',{response:{id,status:'in_progress'}})
    send('response.output_item.added',{output_index:0,item})
    send('response.output_item.done',{output_index:0,item})
    send('response.completed',{response:{id,object:'response',status:'completed',output:[item],
      usage:{input_tokens:10,output_tokens:5,total_tokens:15}}})
  } else {
    send('message_start',{message:{id,type:'message',role:'assistant',model,content:[],
      stop_reason:null,usage:{input_tokens:10,output_tokens:1}}})
    send('content_block_start',{index:0,content_block:edit ?
      {type:'tool_use',id:'toolu_1',name:'Write',input:{}} : {type:'text',text:''}})
    send('content_block_delta',{index:0,delta:edit ? {type:'input_json_delta',
      partial_json:JSON.stringify({file_path:join(cwd,file),content:'LOCAL_SAMPLE\n'})} : {type:'text_delta',text:'ok'}})
    send('content_block_stop',{index:0})
    send('message_delta',{delta:{stop_reason:edit?'tool_use':'end_turn',stop_sequence:null},usage:{output_tokens:10}})
    send('message_stop',{})
  }
  res.end()
}

const pending = '.agent/.local/plugins/design-bridge/pending.tsv'
async function edit(host,cwd,file,expected,trusted=true) {
  const codex = host === 'codex'
  const {env} = profiles[host]
  const tool = codex ? 'apply_patch' : 'Write'
  const nonce = randomUUID()
  assert.ok(!existsSync(join(cwd,file)))
  let turns = 0, failure, confirmed = false
  const server = createServer(async(req,res) => {
    try {
      const endpoint = codex ? '/v1/responses' : '/v1/messages'
      if (req.url.split('?')[0] !== endpoint) return res.writeHead(404).end()
      let body = ''
      req.setEncoding('utf8')
      for await (const chunk of req) body += chunk
      const data = JSON.parse(body)
      assert.ok(++turns <= 5)
      if (turns === 1) {
        assert.ok(body.includes(nonce))
        assert.ok(data.tools.some(t => t.name === tool),tool)
      } else if (turns === 2) {
        const result = codex ? data.input.find(i => i.type === 'custom_tool_call_output' && i.call_id === 'call_1') :
          data.messages.flatMap(m=>m.content).find(i => i.type === 'tool_result' && i.tool_use_id === 'toolu_1')
        assert.ok(result && !result.is_error,tool)
        if (codex) assert.match(result.output,/^Exit code: 0\r?\n/)
        assert.equal(read(join(cwd,file)).replaceAll('\r\n','\n'),'LOCAL_SAMPLE\n')
        confirmed = true
      } else {
        // A successful shell exit or block counter cannot prove that the host continued.
        const continuation = JSON.stringify((codex ? data.input : data.messages).at(-1))
        assert.ok(continuation.includes('[design-bridge]'))
        assert.ok(continuation.includes('この通知は送信許可ではありません'))
        for (const row of expected) assert.ok(continuation.includes(row.split('\t')[1]))
      }
      reply(res,codex,data.model,turns,cwd,file)
    } catch (e) {
      failure ??= e
      res.writeHead(400).end()
    }
  })
  await new Promise((ok,fail)=>server.once('error',fail).listen(0,'127.0.0.1',ok))
  const url = 'http://127.0.0.1:'+server.address().port
  const prompt = 'Add only '+file+' containing LOCAL_SAMPLE using '+tool+'. '+nonce
  const argv = codex ? ['exec','--ephemeral','--enable','hooks','--json','-s','workspace-write',
    ...(windows ? ['-c','windows.sandbox="mxc"'] : []),
    '-c','model_provider="fixture"','-c','model_providers.fixture={name="Fixture",wire_api="responses",base_url="'+url+'/v1",request_max_retries=0,stream_max_retries=0}',
    '-c','model_catalog_json='+JSON.stringify(catalog),'-m','gpt-5.5',prompt] :
    ['-p',prompt,'--no-session-persistence','--strict-mcp-config','--tools','Write','--allowedTools','Write',
      '--setting-sources','user','--model','sonnet','--output-format','json']
  const local = codex ? {OPENAI_BASE_URL:url+'/v1'} : {ANTHROPIC_BASE_URL:url,ANTHROPIC_API_KEY:'dummy'}
  try {
    const proc = promisify(execFile)(host,argv,{cwd,env:{...env,...local},windowsHide:true,timeout:120000,maxBuffer:8e6})
    proc.child.stdin.end()
    try { await proc } catch (e) { throw failure ?? e }
    if (failure) throw failure
    assert.ok(confirmed)
    assert.equal(turns,trusted ? 3 : 2,host+' Stop continuation')
  } finally {
    server.closeAllConnections()
    server.close()
  }
  const path = join(cwd,pending)
  const options = {cwd,env,windowsHide:true,encoding:'utf8'}
  const counter = join(dirname(path),'block-count')
  assert.equal(read(path),expected.join('\n')+'\n')
  assert.equal(read(counter).trim(),'1')
  execFileSync('git',['check-ignore','-q',pending],options)
  const shell = windows ? join(env.ProgramFiles,'Git','bin','bash.exe') : 'bash'
  const status = execFileSync(shell,[join(profiles[host].installed,'references/scripts/hooks/pending_status.sh').replaceAll('\\','/'),host],options)
  assert.ok(status.includes('未反映 '+expected.length+' 件'))
  assert.deepEqual(status.split(/\r?\n/).filter(line=>line.includes('\t')).sort(),[...expected].sort())
  assert.equal(read(path),expected.join('\n')+'\n')
  assert.equal(read(counter).trim(),'1')
  const entry = {project:cwd.split(sep).at(-1),host,tool,file,turns,trusted,pending:expected}
  results.edits.push(entry)
  console.log('PASS',JSON.stringify(entry))
}

function project(id) {
  const cwd = join(root,id)
  put(join(cwd,'.gitignore'),'/.agent/.local/\n')
  put(join(cwd,'.agent/design-bridge.json'),'{}\n')
  for (const dir of ['specs/screens','mocks']) mkdirSync(join(cwd,dir),{recursive:true})
  execFileSync('git',['init','-q'],{cwd,env:profiles.codex.env,windowsHide:true})
  return cwd
}

const first = project('codex-first')
const {env,home,id,meta,installed} = profiles.codex
const hooks = async cwd => (await inventory(cwd,env)).hooks.hooks
const control = project('untrusted')
const listed = await hooks(control)
checkHooks(name,meta,listed,installed)
assert.equal(listed.length,2)
for (const h of listed) {
  assert.equal(h.pluginId,id)
  assert.match(h.currentHash,/^sha256:[0-9a-f]{64}$/)
}
const prior = ['spec\tspecs/screens/Existing.md']
await edit('claude',control,'specs/screens/Existing.md',prior)
const beforeTrust = await hooks(control)
checkHooks(name,meta,beforeTrust,installed)
const identities = entries => entries.map(h=>[h.key,h.pluginId,h.currentHash,h.trustStatus]).sort()
assert.deepEqual(identities(beforeTrust),identities(listed))
await edit('codex',control,'specs/screens/Untrusted.md',prior,false)
// Trust only the reviewed pair in this new profile. Never change the user's config.
appendFileSync(join(home,'.codex/config.toml'),listed.map(h =>
  '\n[hooks.state.'+JSON.stringify(h.key)+']\ntrusted_hash = "'+h.currentHash+'"\n').join(''))
const trusted = listed.map(h=>[h.key,h.currentHash,'trusted']).sort()
const spec = 'specs/screens/A.md'
const mock = 'mocks/B.html'
for (const [cwd,from,to] of [[first,'codex','claude'],[project('claude-first'),'claude','codex']]) {
  assert.deepEqual((await hooks(cwd)).map(h=>[h.key,h.currentHash,h.trustStatus]).sort(),trusted)
  await edit(from,cwd,spec,['spec\t'+spec])
  await edit(to,cwd,mock,['spec\t'+spec,'mock\t'+mock])
}
put(join(root,'result.json'),JSON.stringify(results,null,2)+'\n')
console.log('PASS both orders')
