// MCP の試験用のクライアント。2026-07-28 版（要求ごとの _meta）と、2025-11-25 以前（initialize）の 2 世代を持つ。
//
// 要求の結果は投げずに { kind, code, message, result, error, warnings } で返す。kind は次のどれか。
//   success                成功
//   tool-error             ツールが返すエラー（isError）
//   protocol-error         サーバーが返した JSON-RPC のエラーか、仕様に合わない応答
//   connection-failure     通信の障害（起動の失敗、切断、時間切れ、標準出力への余計な出力など）
//   authorization-failure  認証の失敗（HTTP の 401 と 403）
//   version-mismatch       版か世代の不一致
// 仕様の揺れとして受け入れたものは、warnings に残す。
import { spawn, spawnSync } from 'node:child_process'
import http from 'node:http'
import https from 'node:https'
import { join } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'

export const modernVersion = '2026-07-28'
export const legacyVersions = ['2025-11-25', '2025-06-18', '2025-03-26', '2024-11-05']

const windows = process.platform === 'win32'
const clientInfo = { name: 'v100-reference-client', version: '1.0.0' }
const defaultTimeout = 10_000
const defaultGrace = 5_000
const isObject = value => value !== null && typeof value === 'object' && !Array.isArray(value)
const own = (value, key) => isObject(value) && Object.hasOwn(value, key)
const outcome = (kind, code = null, message = '', extra = {}) => ({ kind, code, message, result: null, error: null, warnings: [], ...extra })
const excerpt = text => JSON.stringify(text.length > 200 ? text.slice(0, 200) + '…' : text)

// ---- 応答の読み方 ----

// 2026-07-28 版が決めた誤りの番号。この 3 つが返れば、サーバーは新しい世代だと分かる。
const modernErrors = new Map([[-32020, 'header-mismatch'], [-32021, 'missing-client-capability'], [-32022, 'unsupported-protocol-version']])

const shapes = {
  'server/discover': result => Array.isArray(result.supportedVersions) && result.supportedVersions.every(item => typeof item === 'string') && isObject(result.capabilities),
  'tools/list': result => Array.isArray(result.tools) && result.tools.every(tool => isObject(tool) && typeof tool.name === 'string' && isObject(tool.inputSchema)) && ['undefined', 'string'].includes(typeof result.nextCursor),
  'tools/call': result => Array.isArray(result.content) && result.content.every(item => isObject(item) && typeof item.type === 'string') && ['undefined', 'boolean'].includes(typeof result.isError)
}

// JSON-RPC の応答の形か。id の照合は呼ぶ側で行う。
function isResponse(value) {
  if (!isObject(value) || value.jsonrpc !== '2.0' || own(value, 'method') || own(value, 'result') === own(value, 'error')) return false
  return own(value, 'result') ? isObject(value.result) : isObject(value.error) && Number.isInteger(value.error.code) && typeof value.error.message === 'string'
}

function finish(method, result, warnings) {
  if (shapes[method] && !shapes[method](result)) return outcome('protocol-error', 'invalid-result', `${method} の結果の形が仕様に合わない`, { result, warnings })
  if (method === 'tools/call' && result.isError) {
    const text = result.content.find(item => item.type === 'text')?.text ?? ''
    return outcome('tool-error', 'tool-error', text, { result, warnings })
  }
  return outcome('success', null, '', { result, warnings })
}

function interpretModern(method, response) {
  if (response.error) {
    const { error } = response
    const code = modernErrors.get(error.code)
    if (code === 'unsupported-protocol-version') return outcome('version-mismatch', code, error.message, { error })
    // server/discover は必須なので、ほかの誤りが返るのは古い世代のサーバーである
    if (!code && method === 'server/discover') return outcome('version-mismatch', 'legacy-server', `サーバーが ${modernVersion} 版に対応していない: ${error.message}`, { error })
    return outcome('protocol-error', code ?? 'json-rpc-error', error.message, { error })
  }
  const { result } = response
  const warnings = []
  // 無いときは complete とみなす。古い版のサーバーは付けないためである。
  if (!own(result, 'resultType')) warnings.push('result-type-missing')
  else if (result.resultType === 'input_required') return outcome('protocol-error', 'input-required', '追加の入力を求められた。このクライアントは応じる機能を宣言していない', { result })
  else if (result.resultType !== 'complete') return outcome('protocol-error', 'result-type-unknown', '知らない resultType なので、無効な応答とみなす', { result })
  if (method === 'server/discover' || method === 'tools/list') {
    if (!Number.isInteger(result.ttlMs) || result.ttlMs < 0 || !['public', 'private'].includes(result.cacheScope)) warnings.push('cache-hint-invalid')
  }
  const reply = finish(method, result, warnings)
  if (reply.kind === 'success' && method === 'server/discover' && !result.supportedVersions.includes(modernVersion)) {
    return outcome('version-mismatch', 'unsupported-protocol-version', `サーバーが対応する版は ${result.supportedVersions.join('、')}`, { result, warnings })
  }
  return reply
}

// ---- ヘッダーに写す引数（x-mcp-header）。Streamable HTTP のクライアントの義務 ----

const schemaMaps = ['properties', 'patternProperties', '$defs', 'definitions', 'dependentSchemas']
const schemaLists = ['allOf', 'anyOf', 'oneOf', 'prefixItems', 'items']
const schemaNodes = ['items', 'contains', 'not', 'if', 'then', 'else', 'additionalProperties', 'propertyNames', 'unevaluatedItems', 'unevaluatedProperties', 'contentSchema']

// 写す引数の一覧を返す。注釈の付け方が仕様に合わなければ null（そのツールを一覧から除く）。
export function mirroredParameters(inputSchema) {
  const found = []
  let valid = true
  const visit = (node, path, reachable) => {
    if (!isObject(node)) return
    if (Object.hasOwn(node, 'x-mcp-header')) {
      const name = node['x-mcp-header']
      const proper = typeof name === 'string' && /^[!#$%&'*+.^_`|~0-9A-Za-z-]+$/.test(name)
      if (!reachable || !path.length || !proper || !['string', 'integer', 'boolean'].includes(node.type)) valid = false
      else found.push({ name, path })
    }
    for (const key of schemaMaps) {
      if (isObject(node[key])) for (const [name, child] of Object.entries(node[key])) visit(child, [...path, name], reachable && key === 'properties')
    }
    for (const key of schemaLists) if (Array.isArray(node[key])) for (const child of node[key]) visit(child, path, false)
    for (const key of schemaNodes) visit(node[key], path, false)
  }
  visit(inputSchema, [], true)
  const names = found.map(item => item.name.toLowerCase())
  return valid && new Set(names).size === names.length ? found : null
}

export function encodeHeaderValue(value) {
  const text = String(value)
  const plain = /^(?:[\x21-\x7e](?:[\t\x20-\x7e]*[\x21-\x7e])?)?$/.test(text) && !/^=\?base64\?.*\?=$/.test(text)
  return plain ? text : `=?base64?${Buffer.from(text, 'utf8').toString('base64')}?=`
}

function parameterHeaders(parameters, args) {
  const headers = {}
  for (const { name, path } of parameters ?? []) {
    const value = path.reduce((node, key) => node?.[key], args)
    if (['string', 'boolean'].includes(typeof value) || Number.isSafeInteger(value)) headers['mcp-param-' + name.toLowerCase()] = encodeHeaderValue(value)
  }
  return headers
}

// ---- 新しい世代 ----

function modernClient(channel, timeout = defaultTimeout) {
  let lastId = 0
  let parameters = new Map() // ツール名 → ヘッダーに写す引数

  async function request(method, params = {}, headers = {}) {
    // 前の要求の状態に頼れないので、版と機能は毎回送る
    const _meta = {
      ...params._meta,
      'io.modelcontextprotocol/protocolVersion': modernVersion,
      'io.modelcontextprotocol/clientInfo': clientInfo,
      'io.modelcontextprotocol/clientCapabilities': {}
    }
    const message = { jsonrpc: '2.0', id: ++lastId, method, params: { ...params, _meta } }
    const { failure, response } = await channel.exchange(message, { timeout, headers })
    return failure ?? interpretModern(method, response)
  }

  async function listTools() {
    const tools = []
    const warnings = new Set()
    const cursors = new Set()
    let first = null
    for (let cursor; ;) {
      const page = await request('tools/list', { cursor })
      if (page.kind !== 'success') return page
      first ??= page
      tools.push(...page.result.tools)
      for (const warning of page.warnings) warnings.add(warning)
      cursor = page.result.nextCursor
      if (cursor === undefined) break
      if (cursors.has(cursor) || cursors.size === 100) return outcome('protocol-error', 'cursor-loop', 'tools/list の続きが終わらない')
      cursors.add(cursor)
    }
    let usable = tools
    if (channel.mirrorsHeaders) {
      parameters = new Map(tools.map(tool => [tool.name, mirroredParameters(tool.inputSchema)]))
      usable = tools.filter(tool => parameters.get(tool.name))
      for (const tool of tools) if (!usable.includes(tool)) warnings.add(`tool-header-invalid: ${tool.name}`)
    }
    const { nextCursor, ...result } = first.result
    return { ...first, result: { ...result, tools: usable }, warnings: [...warnings] }
  }

  async function callTool(name, args = {}) {
    const call = () => request('tools/call', { name, arguments: args }, parameterHeaders(parameters.get(name), args))
    const reply = await call()
    if (reply.code !== 'header-mismatch') return reply
    // ツールの定義が変わったかもしれないので、一覧を取り直して 1 回だけやり直す
    const list = await listTools()
    return list.kind === 'success' ? call() : reply
  }

  return { ...channel, request, discover: () => request('server/discover'), listTools, callTool }
}

// ---- 古い世代 ----

function legacyClient(channel, timeout = defaultTimeout) {
  let lastId = 0
  let opened = null

  async function send(method, params) {
    const { failure, response } = await channel.exchange({ jsonrpc: '2.0', id: ++lastId, method, params }, { timeout })
    if (failure) return failure
    if (response.error) return outcome('protocol-error', 'json-rpc-error', response.error.message, { error: response.error })
    return finish(method, response.result, [])
  }

  const initialize = () => opened ??= (async () => {
    const reply = await send('initialize', { protocolVersion: legacyVersions[0], capabilities: {}, clientInfo })
    // 古いクライアントには新しい版へ進む手段が無い。利用者に見せられるのは、この誤りの文だけになる。
    if (reply.error) return outcome('version-mismatch', 'initialize-rejected', reply.message, { error: reply.error })
    if (reply.kind !== 'success') return reply
    if (!legacyVersions.includes(reply.result.protocolVersion)) return outcome('version-mismatch', 'unsupported-protocol-version', `サーバーが返した版 ${reply.result.protocolVersion} に対応していない`, { result: reply.result })
    channel.agree(reply.result.protocolVersion)
    await channel.notify({ jsonrpc: '2.0', method: 'notifications/initialized' })
    return reply
  })()
  const after = async (method, params) => {
    const reply = await initialize()
    return reply.kind === 'success' ? send(method, params) : reply
  }
  return { ...channel, initialize, listTools: () => after('tools/list', {}), callTool: (name, args = {}) => after('tools/call', { name, arguments: args }) }
}

// ---- 標準入出力 ----

// promise が決まるのを、ミリ秒の上限つきで待つ。決まったかどうかを返す。
const within = (promise, milliseconds) => Promise.race([promise.then(() => true), delay(milliseconds, false, { ref: false })])

// 子孫も含めて止める。POSIX ではプロセスグループに、Windows では親子の木に送る。
async function terminate(child, exited) {
  if (windows) {
    spawnSync(join(process.env.SystemRoot, 'System32', 'taskkill.exe'), ['/PID', String(child.pid), '/T', '/F'], { windowsHide: true, stdio: 'ignore' })
    return
  }
  // 本体が SIGTERM で終わっても、無視する子孫が残り得るので、SIGKILL も必ず送る
  for (const signal of ['SIGTERM', 'SIGKILL']) {
    try { process.kill(-child.pid, signal) } catch { /* もう居ない */ }
    await within(exited, 1000)
  }
}

// launch.file が null なら、実行ファイルが見つからなかったことを表す。
async function openProcess({ file, args = [], cwd, env }, { grace = defaultGrace, legacy = false } = {}) {
  const pending = new Map()
  const abandoned = new Set() // 待つのをやめた要求。遅れて届いた応答は無視する
  const violations = []
  const notifications = []
  const decoder = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true })
  let broken = null
  let errors = ''
  let rest = Buffer.alloc(0)

  const breakWith = failure => {
    broken ??= failure
    for (const [id, settle] of pending) {
      abandoned.add(id)
      settle({ failure: broken })
    }
    pending.clear()
  }
  // 標準出力には MCP のメッセージしか出せない。混ざったら、その後の行も信用しない。
  const violate = (code, message, text) => {
    violations.push({ code, text: excerpt(text) })
    breakWith(outcome('connection-failure', code, `${message}: ${excerpt(text)}`))
  }

  let child = null
  const startError = await new Promise(resolve => {
    if (!file) return resolve(new Error('実行ファイルが見つからない'))
    try {
      child = spawn(file, args, { cwd, env, stdio: ['pipe', 'pipe', 'pipe'], windowsHide: true, detached: !windows, shell: false })
    } catch (error) { return resolve(error) }
    child.once('spawn', () => resolve(null))
    child.on('error', resolve)
  })
  if (startError) {
    breakWith(outcome('connection-failure', 'start-failed', `サーバーを起動できない: ${startError.message}`))
    return {
      pid: null, mirrorsHeaders: false, violations, notifications,
      exchange: async () => ({ failure: broken }), notify: async () => {}, agree() {},
      close: async () => ({ started: false, exitCode: null, signal: null, forced: false, milliseconds: 0, violations, notifications, stderr: '' })
    }
  }

  function receive(line) {
    let text
    let value
    try {
      text = decoder.decode(line)
      value = JSON.parse(text)
    } catch { return violate('stdout-not-mcp', '標準出力に MCP のメッセージでない行がある', text ?? line.toString('latin1')) }
    if (isObject(value) && value.jsonrpc === '2.0' && typeof value.method === 'string') {
      // 2026-07-28 版のサーバーは、要求を送れない。古い世代は送れるので、記録だけする。
      if (own(value, 'id') && !legacy) return violate('server-request', 'サーバーが要求を送ってきた', text)
      notifications.push(value)
      return
    }
    if (!isResponse(value)) return violate('stdout-not-mcp', '標準出力に MCP のメッセージでない行がある', text)
    if (!own(value, 'id') && pending.size) {
      // 要求を読めなかったという誤り。どの要求のことかは分からないので、待っている要求の全てに返す
      for (const settle of pending.values()) settle({ response: value })
      pending.clear()
    } else if (pending.has(value.id)) {
      const settle = pending.get(value.id)
      pending.delete(value.id)
      settle({ response: value })
    } else if (!abandoned.delete(value.id)) violate('unexpected-response', '送っていない要求への応答がある', text)
  }

  // 行の区切りは LF だけ。readline は U+2028 などでも区切るので使わない。
  child.stdout.on('data', chunk => {
    rest = Buffer.concat([rest, chunk])
    for (let end; (end = rest.indexOf(0x0a)) >= 0;) {
      const line = rest.subarray(0, end)
      rest = rest.subarray(end + 1)
      receive(line)
    }
  })
  child.stderr.setEncoding('utf8').on('data', chunk => { errors = (errors + chunk).slice(-65536) })
  child.stdin.on('error', () => { /* 相手が先に終わった。終了の側で扱う */ })

  let exit = null
  const exited = new Promise(resolve => { child.once('exit', (code, signal) => { exit = { exitCode: code, signal }; resolve() }) })
  const drained = new Promise(resolve => { child.once('close', resolve) })
  const ended = exited.then(async () => {
    // 孫が標準出力を握っていると close が来ない。長くは待たない。
    await within(drained, 500)
    if (rest.length) violate('stdout-truncated', '標準出力が行の途中で終わった', rest.toString('latin1'))
    breakWith(outcome('connection-failure', 'server-exited', `サーバーが終了した（終了コード ${exit.exitCode}、シグナル ${exit.signal}）。標準エラー出力: ${excerpt(errors.trim())}`))
  })

  const write = message => { child.stdin.write(JSON.stringify(message) + '\n') }
  const exchange = (message, { timeout }) => new Promise(resolve => {
    if (broken) return resolve({ failure: broken })
    const timer = setTimeout(() => {
      pending.delete(message.id)
      abandoned.add(message.id)
      write({ jsonrpc: '2.0', method: 'notifications/cancelled', params: { requestId: message.id, reason: 'timeout' } })
      resolve({ failure: outcome('connection-failure', 'timeout', `${message.method} の応答が ${timeout} ミリ秒の間に来ない`) })
    }, timeout)
    pending.set(message.id, reply => { clearTimeout(timer); resolve(reply) })
    write(message)
  })

  // 標準入力を閉じ、終わるのを待つ。grace の間に終わらなければ、強制的に止める。
  let closing = null
  const close = () => closing ??= (async () => {
    const begin = performance.now()
    child.stdin.end()
    const forced = !await within(exited, grace)
    if (forced) await terminate(child, exited)
    await within(ended, grace)
    const milliseconds = Math.round(performance.now() - begin)
    child.stdout.destroy()
    child.stderr.destroy()
    return { started: true, exitCode: null, signal: null, ...exit, forced, milliseconds, violations, notifications, stderr: errors }
  })()

  return { pid: child.pid, mirrorsHeaders: false, violations, notifications, exchange, notify: async message => write(message), agree() {}, close }
}

export async function openStdio(launch, { timeout, grace } = {}) {
  return modernClient(await openProcess(launch, { grace }), timeout)
}

export async function openLegacyStdio(launch, { timeout, grace } = {}) {
  return legacyClient(await openProcess(launch, { grace, legacy: true }), timeout)
}

// ---- Streamable HTTP ----

// 通信の宛先と区切りを決めるヘッダー。クライアントが管理するので、設定に書かれていても使わない。
const ownedHeaders = ['connection', 'content-encoding', 'expect', 'host', 'keep-alive', 'proxy-connection', 'te', 'trailer', 'transfer-encoding', 'upgrade']
const nameSources = { 'tools/call': 'name', 'prompts/get': 'name', 'resources/read': 'uri' }
const loopback = [{ address: '127.0.0.1', family: 4 }, { address: '::1', family: 6 }]

// SSE の読み手。届いた分を渡すと、イベントごとに data の中身を receive へ渡す。last は、流れが終わったこと。
export function eventReader(receive) {
  const decoder = new TextDecoder('utf-8', { fatal: true })
  let buffer = ''
  let data = []
  return (chunk, last) => {
    buffer += decoder.decode(chunk, { stream: !last })
    for (;;) {
      const match = /\r\n|\n|\r/.exec(buffer)
      if (!match || (match[0] === '\r' && match.index === buffer.length - 1 && !last)) return
      const line = buffer.slice(0, match.index)
      buffer = buffer.slice(match.index + match[0].length)
      if (line === 'data') data.push('')
      else if (line.startsWith('data:')) data.push(line.slice(line[5] === ' ' ? 6 : 5))
      else if (line === '' && data.length) {
        receive(data.join('\n'))
        data = []
      } // 注釈（: で始まる行）と、ほかの項目は使わない
    }
  }
}

function httpChannel({ url, headers: configured = {} }, legacy) {
  const notifications = []
  let agreed = null // 古い世代で、initialize の後に決まる版
  let session = null

  function compose(message, body, extra) {
    const generated = { 'content-type': 'application/json', 'content-length': String(body.length), accept: 'application/json, text/event-stream', 'accept-encoding': 'identity' }
    if (legacy) {
      if (agreed) generated['mcp-protocol-version'] = agreed
      if (session) generated['mcp-session-id'] = session
    } else {
      Object.assign(generated, extra, { 'mcp-protocol-version': modernVersion, 'mcp-method': message.method })
      const source = message.params?.[nameSources[message.method]]
      if (typeof source === 'string') generated['mcp-name'] = encodeHeaderValue(source)
    }
    const headers = Object.create(null)
    for (const [name, value] of Object.entries(configured)) {
      const lower = name.toLowerCase()
      if (!Object.hasOwn(generated, lower) && !ownedHeaders.includes(lower) && !lower.startsWith('mcp-')) headers[name] = value
    }
    return Object.assign(headers, generated)
  }

  // 応答を 1 つ受け取るまで。設定のヘッダーは、宣言した origin にだけ送る。
  function exchange(message, { timeout, headers: extra = {} }) {
    return new Promise(resolve => {
      const active = [] // 転送に従うと、2 つ以上になる
      const settle = reply => { // 2 回目からは何も起きない
        clearTimeout(timer)
        resolve(reply)
        for (const request of active) request.destroy() // 応答の流れを閉じることが、取り消しの合図にもなる
      }
      const fail = (kind, code, text, more) => settle({ failure: outcome(kind, code, text, more) })
      const timer = setTimeout(() => fail('connection-failure', 'timeout', `${message.method} の応答が ${timeout} ミリ秒の間に来ない`), timeout)
      const lost = error => {
        const code = { ECONNREFUSED: 'connection-refused', ECONNRESET: 'connection-lost', EPIPE: 'connection-lost' }[error.code] ?? 'connection-failed'
        fail('connection-failure', code, `サーバーと通信できない: ${error.code ?? error.message}`)
      }
      const body = Buffer.from(JSON.stringify(message))

      // status は、応答の本文が JSON-RPC として読めたかどうかと合わせて判断する
      const conclude = (status, value) => {
        const matched = isResponse(value) && (value.id === message.id || (own(value, 'error') && !own(value, 'id')))
        if (status === 200) return matched ? settle({ response: value }) : fail('protocol-error', 'invalid-response', '要求に対応する JSON-RPC の応答でない')
        const error = matched && value.error ? value.error : null
        // 新しい世代のサーバーの 400 には、その世代が決めた誤りが付く。付かないのは古い世代である。
        if (!legacy && status === 400 && !modernErrors.has(error?.code)) return fail('version-mismatch', 'legacy-server', `サーバーが ${modernVersion} 版に対応していない: ${error?.message ?? 'HTTP 400'}`, { status, error })
        return error ? settle({ response: value }) : fail('connection-failure', 'http-status', `HTTP の状態が ${status}`, { status })
      }

      const receive = (response, target, hops) => {
        const { statusCode: status, headers } = response
        response.on('error', lost)
        if ([301, 302, 303, 307, 308].includes(status) && headers.location) {
          if (!URL.canParse(headers.location, target)) return fail('connection-failure', 'redirect-invalid', '転送先の URL を読めない')
          const next = new URL(headers.location, target)
          if (next.origin !== target.origin || next.username || next.password) return fail('connection-failure', 'redirect-cross-origin', '別の origin への転送には従わない')
          if (status === 303 || hops >= 5) return fail('connection-failure', 'redirect-refused', '従えない転送')
          return send(next, hops + 1)
        }
        if (status === 401 || status === 403) {
          const scheme = /^[!#$%&'*+.^_`|~0-9A-Za-z-]+/.exec(headers['www-authenticate'] ?? '')?.[0] ?? null
          return fail('authorization-failure', status === 401 ? 'unauthorized' : 'forbidden', `認証に失敗した（HTTP ${status}）`, { status, scheme })
        }
        session = headers['mcp-session-id'] ?? session

        if (/^text\/event-stream\b/i.test(headers['content-type'] ?? '')) {
          const read = eventReader(text => {
            if (legacy && text === '') return // 2025-11-25 版のサーバーは、再接続のための空のイベントを最初に送る
            let value
            try { value = JSON.parse(text) } catch { return fail('protocol-error', 'invalid-response', 'イベントの中身が JSON でない') }
            if (isObject(value) && typeof value.method === 'string') {
              if (own(value, 'id') && !legacy) return fail('protocol-error', 'server-request', 'サーバーが要求を送ってきた')
              notifications.push(value)
            } else conclude(status, value)
          })
          const step = (chunk, last) => { try { read(chunk, last) } catch { fail('protocol-error', 'invalid-response', '応答が UTF-8 でない') } }
          response.on('data', chunk => step(chunk, false))
          response.on('end', () => {
            step(new Uint8Array(), true)
            fail('connection-failure', 'stream-ended', '最後の応答が来る前に、流れが終わった')
          })
          return
        }
        const chunks = []
        response.on('data', chunk => { chunks.push(chunk) })
        response.on('end', () => {
          let value = null
          try { value = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(Buffer.concat(chunks))) } catch { /* JSON でない本文は、状態だけで判断する */ }
          conclude(status, value)
        })
      }

      const send = (target, hops) => {
        let request
        try {
          request = (target.protocol === 'https:' ? https : http).request(target, {
            method: 'POST',
            headers: compose(message, body, extra),
            agent: false, // 接続を使い回さず、環境変数の代理サーバーも使わない
            // localhost は名前解決に出さない
            ...(target.hostname === 'localhost' && { lookup: (_, options, done) => done(null, options.all ? loopback : loopback[0].address, 4) })
          })
        } catch (error) { return lost(error) } // 送れない形のヘッダーなど
        active.push(request)
        request.on('error', lost)
        request.on('response', response => receive(response, target, hops))
        request.end(body)
      }
      send(new URL(url), 0)
    })
  }

  return {
    mirrorsHeaders: !legacy, notifications, violations: [], exchange,
    notify: message => exchange(message, { timeout: defaultTimeout }),
    agree(version) { agreed = version },
    close: async () => ({ started: true, notifications, violations: [] })
  }
}

export async function openHttp(endpoint, { timeout } = {}) {
  return modernClient(httpChannel(endpoint, false), timeout)
}

export async function openLegacyHttp(endpoint, { timeout } = {}) {
  return legacyClient(httpChannel(endpoint, true), timeout)
}
