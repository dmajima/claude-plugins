// 試験用の MCP サーバー。配布物には入れない。待ち受けは 127.0.0.1 だけにする。
// 命令として起こすと、標準入出力のサーバーになる: node servers.mjs <動き> [値...]
// 読み込むと、startHttp() で Streamable HTTP のサーバーを起こせる。
// 試験でパッケージの中に写して使うので、ほかのファイルを読み込まない。
import { spawn } from 'node:child_process'
import { closeSync, realpathSync } from 'node:fs'
import http from 'node:http'
import { setTimeout as delay } from 'node:timers/promises'
import { fileURLToPath } from 'node:url'

const modern = '2026-07-28'
const key = name => 'io.modelcontextprotocol/' + name
const isObject = value => value !== null && typeof value === 'object' && !Array.isArray(value)

// ---- 応答の組み立て ----

const complete = (id, result) => ({ jsonrpc: '2.0', id, result: { resultType: 'complete', ...result, _meta: { [key('serverInfo')]: { name: 'v100-test-server', version: '1.0.0' } } } })
const failure = (id, code, message, data) => ({ jsonrpc: '2.0', ...(id !== undefined && { id }), error: { code, message, ...(data && { data }) } })
const text = value => ({ content: [{ type: 'text', text: value }] })

const tools = {
  echo: { description: '渡された文字列を返す', properties: { text: { type: 'string' } }, run: ({ text: value }) => text(String(value)) },
  fail: { description: '必ず失敗する', properties: {}, run: () => ({ ...text('試験のための失敗'), isError: true }) },
  received: { description: 'サーバーが受け取った引数・環境・作業ディレクトリを返す', properties: {}, run: () => {
    const value = { args: process.argv.slice(3), environment: { ...process.env }, directory: process.cwd() }
    return { ...text(JSON.stringify(value)), structuredContent: value }
  } },
  regional: { description: '引数をヘッダーにも写す', properties: { region: { type: 'string', 'x-mcp-header': 'Region' }, limit: { type: 'integer', 'x-mcp-header': 'Limit' }, strict: { type: 'boolean', 'x-mcp-header': 'Strict' } }, run: ({ region }) => text(String(region)) }
}
const listed = Object.entries(tools).map(([name, { description, properties }]) => ({ name, description, inputSchema: { type: 'object', properties } }))
const listing = (id, items, more) => complete(id, { tools: items, ttlMs: 0, cacheScope: 'private', ...more })

// 2026-07-28 版のサーバーとしての応答。要求の _meta を必ず確かめる。
function answer({ id, method, params }, { versions = [modern], items = listed } = {}) {
  const meta = params?._meta
  if (!isObject(meta) || typeof meta[key('protocolVersion')] !== 'string' || !isObject(meta[key('clientCapabilities')])) {
    return failure(id, -32602, `要求に _meta の必須の項目が無い。対応する版: ${versions.join(', ')}`, { supported: versions })
  }
  const requested = meta[key('protocolVersion')]
  if (!versions.includes(requested)) return failure(id, -32022, 'Unsupported protocol version', { supported: versions, requested })
  if (method === 'server/discover') return complete(id, { supportedVersions: versions, capabilities: { tools: {} }, ttlMs: 0, cacheScope: 'private' })
  if (method === 'tools/list') return listing(id, items)
  if (method !== 'tools/call') return failure(id, -32601, 'Method not found')
  if (!Object.hasOwn(tools, params.name)) return failure(id, -32602, `Unknown tool: ${params.name}`)
  return complete(id, tools[params.name].run(params.arguments ?? {}))
}

// 2025-11-25 版のサーバーとしての応答。initialize より前の要求は断る。state.version があれば、その版を返す。
function answerLegacy({ id, method, params }, state) {
  if (method === 'initialize') {
    state.ready = true
    return { jsonrpc: '2.0', id, result: { protocolVersion: state.version ?? params.protocolVersion, capabilities: { tools: {} }, serverInfo: { name: 'v100-legacy-server', version: '1.0.0' } } }
  }
  if (!state.ready) return failure(id, -32600, 'Server not initialized')
  if (method === 'tools/list') return { jsonrpc: '2.0', id, result: { tools: listed } }
  if (method === 'tools/call' && Object.hasOwn(tools, params.name)) return { jsonrpc: '2.0', id, result: tools[params.name].run(params.arguments ?? {}) }
  return failure(id, method === 'tools/call' ? -32602 : -32601, method === 'tools/call' ? 'Unknown tool' : 'Method not found')
}

// ---- 標準入出力 ----

const write = message => { process.stdout.write(JSON.stringify(message) + '\n') }

function listen(respond, notify = () => {}) {
  let rest = Buffer.alloc(0)
  process.stdin.on('data', chunk => {
    rest = Buffer.concat([rest, chunk])
    for (let end; (end = rest.indexOf(0x0a)) >= 0;) {
      const message = JSON.parse(rest.subarray(0, end).toString('utf8'))
      rest = rest.subarray(end + 1)
      if (message.id === undefined) notify(message)
      else respond(message)
    }
  })
}

// 目印を引数に持つ子プロセス。止め忘れても、1 分で終わる。
const leave = (marker, options) => spawn(process.execPath, ['-e', 'setTimeout(() => {}, 60000)', marker], { stdio: 'ignore', windowsHide: true, ...options })

const behaviours = {
  normal: () => listen(message => write(answer(message))),
  // 一覧に出すツールを JSON の配列で渡す。文字列なら名前だけ。
  names: list => listen(message => write(answer(message, { items: JSON.parse(list).map(item => typeof item === 'string' ? { name: item, inputSchema: { type: 'object' } } : item) }))),
  // 要求のたびに、渡された行を 1 回の書込みでそのまま出す。$ID は要求の番号になる。
  raw: (...rows) => listen(message => process.stdout.write(rows.map(row => row.replaceAll('$ID', message.id) + '\n').join(''))),
  // UTF-8 でない行を出す
  'raw-bytes': () => listen(message => process.stdout.write(Buffer.from(`{"jsonrpc":"2.0","id":${message.id},"result":{"a":"\xff"}}\n`, 'latin1'))),
  // 普通に応じ、届いた通知を標準エラー出力に写す
  watchful: () => listen(message => write(answer(message)), message => { process.stderr.write(JSON.stringify(message) + '\n') }),
  'noise-before': () => { process.stdout.write('起動しました\n'); behaviours.normal() },
  'noise-unfinished': () => { listen(message => write(answer(message))); process.stdin.on('end', () => process.stdout.write('途中')) },
  'noise-stderr': () => { process.stderr.write('起動しました\n'); behaviours.normal() },
  crash: () => { process.stderr.write('試験のための起動の失敗\n'); process.exitCode = 3 },
  'exit-on-request': () => listen(() => process.exit(4)),
  // 応答しない。届いた通知だけを標準エラー出力に写す。
  silent: () => listen(() => {}, message => { process.stderr.write(JSON.stringify(message) + '\n') }),
  // 最初の要求には、取り消しが届いてから応答する
  late: () => {
    let held = null
    listen(message => { if (held) write(answer(message)); else held = message }, () => write(answer(held)))
  },
  // 標準入力が閉じても終わらない。子も 1 つ残そうとする。
  stubborn: marker => {
    behaviours.normal()
    process.on('SIGTERM', () => {})
    setInterval(() => {}, 1000)
    // Windows では、Node.js の子は親と一緒に消える。残る子を作るには、切り離す必要がある。
    if (marker) leave(marker, { detached: process.platform === 'win32' })
  },
  // 標準入力が閉じても終わらないが、SIGTERM には応じる
  terminable: () => {
    behaviours.normal()
    process.on('SIGTERM', () => process.exit(7))
    setInterval(() => {}, 1000)
  },
  // 標準入力を読まずに閉じ、しばらくして終わる
  deaf: () => { closeSync(0); setTimeout(() => {}, 1500) },
  // 大きな応答を 1 つ書いて、すぐ終わる
  'answer-and-exit': () => listen(message => { write(complete(message.id, text('大'.repeat(400_000)))); process.stdin.destroy() }),
  // 自分は終わるが、子を残す
  'leaves-child': marker => { behaviours.normal(); leave(marker, { detached: true }).unref() },
  legacy: version => { const state = { version }; listen(message => write(answerLegacy(message, state))) },
  // 古い世代のサーバーは、要求を送ってよい
  'legacy-asks': () => { const state = {}; listen(message => { write({ jsonrpc: '2.0', id: 'server-1', method: 'ping' }); write(answerLegacy(message, state)) }) },
  future: () => listen(message => write(answer(message, { versions: ['2099-01-01'] }))),
  paged: () => listen(message => {
    const { cursor } = message.params
    if (message.method !== 'tools/list') return write(answer(message))
    write(cursor === undefined ? listing(message.id, listed.slice(0, 1), { nextCursor: '2' }) : listing(message.id, listed.slice(1)))
  }),
  // 続きがいつまでも終わらない。repeat なら同じ印を、そうでなければ毎回違う印を返す。
  endless: repeat => { let count = 0; listen(message => write(listing(message.id, [], { nextCursor: repeat ? 'same' : String(++count) }))) },
  // 多バイト文字の途中で分けて送る。U+2028 は行の区切りではない。
  fragments: () => listen(async message => {
    const bytes = Buffer.from(JSON.stringify(complete(message.id, text('分割\u2028された応答'))) + '\n')
    for (let index = 0; index < bytes.length; index += 7) { process.stdout.write(bytes.subarray(index, index + 7)); await delay(1) }
  })
}

// ---- Streamable HTTP ----

const headerValue = value => {
  const match = /^=\?base64\?(.*)\?=$/.exec(value ?? '')
  return match ? Buffer.from(match[1], 'base64').toString('utf8') : value
}

// 2026-07-28 版のサーバーが行う検査。問題があれば [状態, 応答]。
function refuse(request, message) {
  const { headers } = request
  if (headers.origin) return [403, failure(undefined, -32600, 'Origin を受け付けない')]
  const accept = headers.accept ?? ''
  if (!accept.includes('application/json') || !accept.includes('text/event-stream') || !/^application\/json\b/.test(headers['content-type'] ?? '')) return [400, failure(undefined, -32600, 'Accept か Content-Type が正しくない')]
  if (!isObject(message) || message.jsonrpc !== '2.0' || typeof message.method !== 'string') return [400, failure(undefined, -32700, 'Parse error')]
  const mismatch = detail => [400, failure(message.id, -32020, `Header mismatch: ${detail}。対応する版: ${modern}`, { supported: [modern] })]
  const version = headers['mcp-protocol-version']
  if (!version || version !== message.params?._meta?.[key('protocolVersion')]) return mismatch('MCP-Protocol-Version')
  if (headers['mcp-method'] !== message.method) return mismatch('Mcp-Method')
  if (message.method !== 'tools/call') return null
  if (headerValue(headers['mcp-name']) !== message.params.name) return mismatch('Mcp-Name')
  for (const [name, { 'x-mcp-header': header }] of Object.entries(tools[message.params.name]?.properties ?? {})) {
    if (!header) continue
    const expected = message.params.arguments?.[name]
    if (headerValue(headers['mcp-param-' + header.toLowerCase()]) !== (expected === undefined ? undefined : String(expected))) return mismatch('Mcp-Param-' + header)
  }
  return null
}

// behaviour（省けば、JSON で普通に応じる）:
//   stream（SSE で返す）
//   unauthorized（401）/ forbidden（403）/ redirect（location へ status で転送。location が / で始まれば、転送先では普通に応じる）
//   disconnect（応答せずに切る）/ truncate（本文の途中で切る）/ stream-cut（SSE を最後の応答の前に終える）
//   silent（応答しない）/ broken（500 と HTML）/ legacy / future
// items を渡すと、ツールの一覧をその内容にする。
// respond を渡すと、検査をせずに、respond(要求) が返す { status, headers, body } をそのまま返す。
// requests には、受け取った要求を届いた順に残す。
export async function startHttp({ behaviour = 'normal', items, location, status = 307, challenge = 'Bearer realm="v100"', respond } = {}) {
  const requests = []
  const state = {}
  const server = http.createServer(async (request, response) => {
    const chunks = []
    for await (const chunk of request) chunks.push(chunk)
    const body = Buffer.concat(chunks).toString('utf8')
    requests.push({ method: request.method, url: request.url, headers: request.headers, rawHeaders: request.rawHeaders, body })
    const json = (code, value, headers = {}) => { response.writeHead(code, { 'content-type': 'application/json', ...headers }); response.end(value === null ? '' : JSON.stringify(value)) }

    if (respond) {
      const reply = respond(JSON.parse(body))
      response.writeHead(reply.status ?? 200, reply.headers ?? { 'content-type': 'application/json' })
      return response.end(typeof reply.body === 'object' && !Buffer.isBuffer(reply.body) ? JSON.stringify(reply.body) : reply.body)
    }
    if (behaviour === 'silent') return
    if (behaviour === 'disconnect') return request.socket.destroy()
    if (behaviour === 'unauthorized') return json(401, null, { 'www-authenticate': challenge })
    if (behaviour === 'forbidden') return json(403, null)
    if (behaviour === 'broken') { response.writeHead(500, { 'content-type': 'text/html' }); return response.end('<p>error</p>') }
    if (behaviour === 'redirect' && request.url !== location.split('#')[0]) { response.writeHead(status, { location }); return response.end() }
    if (request.method !== 'POST') return json(405, null, { allow: 'POST' })
    let message = null
    try { message = JSON.parse(body) } catch { /* refuse が扱う */ }
    if (behaviour === 'legacy') {
      if (message.id === undefined) return json(202, null)
      const reply = answerLegacy(message, state)
      return json(reply.error ? 400 : 200, reply, message.method === 'initialize' ? { 'mcp-session-id': 'v100-session' } : {})
    }
    const problem = refuse(request, message)
    if (problem) return json(...problem)
    const reply = answer(message, { versions: behaviour === 'future' ? ['2099-01-01'] : [modern], ...(items && { items }) })
    if (reply.error) return json({ [-32022]: 400, [-32602]: 200, [-32601]: 404 }[reply.error.code] ?? 400, reply)
    if (behaviour === 'truncate') {
      const whole = JSON.stringify(reply)
      response.writeHead(200, { 'content-type': 'application/json', 'content-length': Buffer.byteLength(whole) })
      response.write(whole.slice(0, 20))
      return setTimeout(() => request.socket.destroy(), 20)
    }
    if (behaviour === 'stream' || behaviour === 'stream-cut') {
      response.writeHead(200, { 'content-type': 'text/event-stream' })
      response.write(': 接続の維持\r\n\r\n')
      response.write(`event: message\ndata: ${JSON.stringify({ jsonrpc: '2.0', method: 'notifications/progress', params: { progressToken: 1, progress: 1 } })}\n\n`)
      if (behaviour === 'stream-cut') return response.end()
      // 応答を 2 つの data 行に分ける。流れは閉じずに残す（最後の応答で終わるとは限らない）。
      const [head, ...tail] = JSON.stringify(reply, null, 1).split('\n')
      return response.write(`data: ${head}\ndata: ${tail.join('')}\n\n`)
    }
    json(200, reply)
  })
  await new Promise(resolve => { server.listen(0, '127.0.0.1', resolve) })
  const { port } = server.address()
  return {
    port, requests, url: `http://127.0.0.1:${port}/mcp`,
    redirectTo(next) { location = next },
    connections: () => new Promise((resolve, reject) => { server.getConnections((error, count) => error ? reject(error) : resolve(count)) }),
    close: () => new Promise(resolve => { server.close(resolve); server.closeAllConnections() })
  }
}

if (process.argv[1] && realpathSync(process.argv[1]) === realpathSync(fileURLToPath(import.meta.url))) {
  const [, , behaviour, ...values] = process.argv
  if (!Object.hasOwn(behaviours, behaviour)) throw new Error('知らない動き: ' + behaviour)
  behaviours[behaviour](...values)
}
