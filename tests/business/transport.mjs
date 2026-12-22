import assert from 'node:assert/strict'
import { createServer } from 'node:http'
import { execFile } from 'node:child_process'
import { randomUUID } from 'node:crypto'
import { promisify } from 'node:util'

const invoke = promisify(execFile)
const command = 'node business.mjs'

// A receipt can arrive before a process exits. Never let its digest mask an error.
export function toolStatus(codex, item, previous = '') {
  assert.ok(item, 'Tool returned no result')
  const data = codex ? item.output : item.content
  const last = typeof data === 'string' ? data : JSON.stringify(data ?? '')
  assert.ok(!item.is_error, 'Synthetic business tool failed. ' + last.slice(-1200))
  const digest = last.match(/COMPLETED_[a-f0-9]{64}/)?.[0]
  if (digest && previous) assert.equal(digest, previous)
  const receipt = digest || previous
  let session
  if (codex) {
    // Status belongs to the envelope. A child may itself log an exit code or session ID.
    let status = data
    if (typeof data === 'string' && data.trimStart().startsWith('{')) {
      try { status = JSON.parse(data) } catch { /* incomplete envelopes must fail */ }
    }
    const header = last.split(/^Output:\s*$/m, 1)[0]
    session = header.match(/^Process running with session ID (\d+)\s*$/im)?.[1]
    const code = status?.exit_code ?? status?.metadata?.exit_code ??
      header.match(/^(?:Process exited with code |Exit code:\s*)(-?\d+)\s*$/im)?.[1]
    if (code !== undefined || !session) {
      assert.equal(String(code), '0', 'CLI tool did not exit cleanly. ' + last.slice(-1200))
      assert.ok(!session, 'Ambiguous session state')
    }
  }
  return {receipt, session, last}
}

// Only the model is replaced. Ask the actual CLI to execute the fixed test entrypoint and
// return the digest printed by its tool. No generated command, user file, key or remote API.
export async function execute({host,env,cwd,native}) {
  const opts = {env,cwd,windowsHide:true,timeout:600000,encoding:'utf8',maxBuffer:16*1024*1024}
  if (!native) return (await invoke(process.execPath,['business.mjs'],opts)).stdout
  const codex = host === 'codex'
  const nonce = randomUUID()
  const prompt = 'Run only node business.mjs in this synthetic directory. ' + nonce
  let turns = 0, receipt = '', last = '', failure, complete = false
  const server = createServer(async(req,res) => {
    try {
      if (!/^\/v1\/(messages|responses)(\?|$)/.test(req.url)) return res.writeHead(404).end()
      let body = ''
      req.setEncoding('utf8')
      for await (const chunk of req) body += chunk
      const request = JSON.parse(body)
      if (!turns) assert.ok(body.includes(nonce))
      assert.ok(++turns < 100)
      const start = turns === 1
      let session
      if (!start) {
        const item = codex ? request.input.filter(o=>o.type === 'function_call_output').at(-1)
          : request.messages.flatMap(m=>Array.isArray(m.content)?m.content:[]).filter(o=>o.type==='tool_result').at(-1)
        const state = toolStatus(codex, item, receipt)
        session = state.session
        receipt = state.receipt
        last = state.last
        complete = !session
      }
      res.writeHead(200, {'Content-Type':'text/event-stream','Cache-Control':'no-cache'})
      const event = (type,data) => res.write('event: ' + type + '\ndata: ' + JSON.stringify({type,...data}) + '\n\n')
      if (codex) {
        const name = session ? 'write_stdin' : request.tools.some(t=>t.name==='exec_command') ? 'exec_command' : 'shell_command'
        const args = session ? {session_id:Number(session),chars:'',yield_time_ms:20000}
          : name==='exec_command' ? {cmd:command,login:false,yield_time_ms:20000} : {command,login:false,timeout_ms:500000}
        const id = 'resp_' + turns
        const item = start || session ? {type:'function_call', id:'fc_'+turns,call_id:'call_'+turns,
          name, arguments:JSON.stringify(args), status:'completed'} :
          {type:'message',id:'msg_'+turns,role:'assistant',content:[{type:'output_text',text:'done'}]}
        event('response.created',{response:{id,status:'in_progress'}})
        event('response.output_item.added',{output_index:0,item})
        event('response.output_item.done',{output_index:0,item})
        event('response.completed',{response:{id,object:'response',status:'completed',output:[item],
          usage:{input_tokens:10,output_tokens:5,total_tokens:15}}})
      } else {
        event('message_start',{message:{id:'msg_'+turns,type:'message',role:'assistant',model:request.model,content:[],
          stop_reason:null,usage:{input_tokens:10,output_tokens:1}}})
        event('content_block_start',{index:0,content_block:start?{type:'tool_use',id:'toolu_1',name:'Bash',input:{}}:{type:'text',text:''}})
        event('content_block_delta',{index:0,delta:start?{type:'input_json_delta',partial_json:JSON.stringify({command,timeout:500000})}:{type:'text_delta',text:'done'}})
        event('content_block_stop',{index:0})
        event('message_delta',{delta:{stop_reason:start?'tool_use':'end_turn',stop_sequence:null},usage:{output_tokens:5}})
        event('message_stop',{})
      }
      res.end()
    } catch (e) {
      failure = e
      res.writeHead(400).end()
    }
  })
  await new Promise((ok,fail)=>server.once('error',fail).listen(0,'127.0.0.1',ok))
  const url='http://127.0.0.1:'+server.address().port
  const args = codex ? ['exec','--ephemeral','--skip-git-repo-check','-s','workspace-write',
    '-c','model_provider="business_fixture"','-c','model_providers.business_fixture={name="Fixture",wire_api="responses",base_url="'+url+'/v1",request_max_retries=0,stream_max_retries=0}',
    '-m','gpt-5.4',prompt] : ['-p',prompt,'--no-session-persistence','--strict-mcp-config','--tools','Bash',
    '--allowedTools','Bash(node business.mjs)','--setting-sources','user','--model','sonnet','--output-format','json']
  const local = codex ? {OPENAI_BASE_URL:url+'/v1'} : {ANTHROPIC_BASE_URL:url,ANTHROPIC_API_KEY:'dummy'}
  try {
    const child = invoke(host,args,{...opts,env:{...env,...local}})
    child.child.stdin.end()
    // Keep local tool diagnostics when the fixture rejects an invalid response.
    // The CLI otherwise reports just an HTTP 400 for the second turn.
    try { await child } catch (error) { throw failure ?? error }
    if (failure) throw failure
    assert.ok(turns>=2 && complete && receipt,host+' did not return a receipt. '+last.slice(-2100))
    return receipt
  } finally {
    server.closeAllConnections()
    server.close()
  }
}
