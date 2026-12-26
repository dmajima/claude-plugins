// 模擬のクライアントの試験。期待は、MCP 2026-07-28 版と 2025-11-25 版の仕様から決めた。
import assert from 'node:assert/strict'
import { join } from 'node:path'
import test from 'node:test'
import { setTimeout as delay } from 'node:timers/promises'
import { defer, windows } from '../reader/support.mjs'
import { encodeHeaderValue, eventReader, mirroredParameters, openHttp, openLegacyHttp, openLegacyStdio, openStdio } from './client.mjs'
import { startHttp } from './servers.mjs'

const script = join(import.meta.dirname, 'servers.mjs')
async function stdio(t, behaviour, { open = openStdio, values = [], ...limits } = {}) {
  const client = await open({ file: process.execPath, args: [script, behaviour, ...values] }, limits)
  defer(t, () => client.close())
  return client
}
async function remote(t, options, { open = openHttp, timeout } = {}) {
  const server = await startHttp(typeof options === 'string' ? { behaviour: options } : options)
  defer(t, server.close)
  return { server, client: await open({ url: server.url }, { timeout }) }
}
const brief = reply => [reply.kind, reply.code]
const until = async condition => { for (let attempt = 0; attempt < 100 && !await condition(); attempt++) await delay(20) }

// ---- 世代と結果の種類 ----

test('V100-17(b) 新しい世代どうしは、標準入出力で成功する', async t => {
  const client = await stdio(t, 'normal')
  const found = await client.discover()
  assert.deepEqual([...brief(found), found.result.supportedVersions, found.warnings], ['success', null, ['2026-07-28'], []])
  const list = await client.listTools()
  assert.deepEqual([...brief(list), list.result.tools.map(tool => tool.name), list.warnings], ['success', null, ['echo', 'fail', 'received', 'regional'], []])
  const reply = await client.callTool('echo', { text: '応答' })
  assert.deepEqual([...brief(reply), reply.result.content], ['success', null, [{ type: 'text', text: '応答' }]])
  const { milliseconds, ...closed } = await client.close()
  assert.deepEqual(closed, { started: true, exitCode: 0, signal: null, forced: false, violations: [], notifications: [], stderr: '' })
  assert.ok(milliseconds >= 0 && milliseconds < 5000)
})

test('V100-17(b) 新しい世代どうしは、Streamable HTTP で JSON でも SSE でも成功する', async t => {
  for (const behaviour of ['normal', 'stream']) {
    const { server, client } = await remote(t, behaviour)
    const list = await client.listTools()
    assert.deepEqual([...brief(list), list.result.tools.length, list.warnings], ['success', null, 4, []], behaviour)
    const reply = await client.callTool('echo', { text: '応答' })
    assert.deepEqual([...brief(reply), reply.result.content[0].text], ['success', null, '応答'], behaviour)
    assert.deepEqual(client.notifications.map(item => item.method), behaviour === 'stream' ? Array(2).fill('notifications/progress') : [])
    await until(async () => await server.connections() === 0)
    assert.equal(await server.connections(), 0, '最後の応答を受け取ったら、流れを閉じる')
  }
})

test('V100-17(b) 要求ごとに _meta と、本文に合うヘッダーを送る', async t => {
  const { server, client } = await remote(t, 'normal')
  await client.discover()
  await client.listTools()
  await client.callTool('echo', { text: 'x' })
  await client.request('resources/read', { uri: 'file:///設計 書.md' })
  await client.request('prompts/get', { name: 'summary' })
  const messages = server.requests.map(item => JSON.parse(item.body))
  assert.deepEqual(server.requests.map(({ headers }) => [headers['mcp-method'], headers['mcp-name'] ?? null]), [
    ['server/discover', null], ['tools/list', null], ['tools/call', 'echo'], ['resources/read', '=?base64?ZmlsZTovLy/oqK3oqIgg5pu4Lm1k?='], ['prompts/get', 'summary']
  ])
  assert.equal(new Set(messages.map(item => item.id)).size, messages.length)
  for (const [index, { jsonrpc, method, params }] of messages.entries()) {
    assert.deepEqual([jsonrpc, method], ['2.0', server.requests[index].headers['mcp-method']])
    assert.equal(server.requests[index].headers['mcp-protocol-version'], '2026-07-28')
    assert.deepEqual(params._meta, { 'io.modelcontextprotocol/protocolVersion': '2026-07-28', 'io.modelcontextprotocol/clientInfo': { name: 'v100-reference-client', version: '1.0.0' }, 'io.modelcontextprotocol/clientCapabilities': {} })
  }
})

test('V100-17(b) 成功・ツールのエラー・通信の障害・認証の失敗を区別する', async t => {
  const { client } = await remote(t, 'normal')
  const success = await client.callTool('echo', { text: 'x' })
  const toolError = await client.callTool('fail')
  const failure = await (await remote(t, 'disconnect')).client.callTool('echo', { text: 'x' })
  const denied = await (await remote(t, 'unauthorized')).client.callTool('echo', { text: 'x' })
  assert.deepEqual([success, toolError, failure, denied].map(reply => reply.kind), ['success', 'tool-error', 'connection-failure', 'authorization-failure'])
  assert.deepEqual([toolError.code, toolError.message, toolError.result.isError], ['tool-error', '試験のための失敗', true])
})

test('V100-17(b) サーバーが返した JSON-RPC のエラーは、ツールのエラーとも通信の障害とも分ける', async t => {
  for (const client of [await stdio(t, 'normal'), (await remote(t, 'normal')).client]) {
    const tool = await client.callTool('nothing')
    assert.deepEqual([...brief(tool), tool.error.code], ['protocol-error', 'json-rpc-error', -32602])
    const method = await client.request('resources/list')
    assert.deepEqual([...brief(method), method.error.code], ['protocol-error', 'json-rpc-error', -32601])
  }
})

test('V100-17(b) 古い世代のサーバーと、版の合わないサーバーは、理由の分かる失敗になる', async t => {
  const old = await (await stdio(t, 'legacy')).discover()
  assert.deepEqual(brief(old), ['version-mismatch', 'legacy-server'])
  assert.match(old.message, /2026-07-28.*Server not initialized/)
  const overHttp = await (await remote(t, 'legacy')).client.listTools()
  assert.deepEqual([...brief(overHttp), overHttp.status], ['version-mismatch', 'legacy-server', 400])
  assert.match(overHttp.message, /2026-07-28.*Server not initialized/)
  for (const client of [await stdio(t, 'future'), (await remote(t, 'future')).client]) {
    const reply = await client.listTools()
    assert.deepEqual([...brief(reply), reply.error.data], ['version-mismatch', 'unsupported-protocol-version', { supported: ['2099-01-01'], requested: '2026-07-28' }])
  }
})

test('V100-17(b) 古い世代のクライアントは、古いサーバーで成功する', async t => {
  const client = await stdio(t, 'legacy', { open: openLegacyStdio })
  assert.deepEqual(brief(await client.listTools()), ['success', null])
  assert.deepEqual(brief(await client.callTool('fail')), ['tool-error', 'tool-error'])
  assert.deepEqual(brief(await client.callTool('nothing')), ['protocol-error', 'json-rpc-error'])
  const { server, client: overHttp } = await remote(t, 'legacy', { open: openLegacyHttp })
  assert.deepEqual(brief(await overHttp.listTools()), ['success', null])
  assert.deepEqual(brief(await overHttp.callTool('nothing')), ['protocol-error', 'json-rpc-error'])
  assert.deepEqual(server.requests.map(({ headers }) => [headers['mcp-protocol-version'], headers['mcp-session-id'], headers['mcp-method']]), [[undefined, undefined, undefined], ...Array(3).fill(['2025-11-25', 'v100-session', undefined])])
  const bodies = server.requests.map(item => JSON.parse(item.body))
  assert.deepEqual(bodies.slice(0, 2), [
    { jsonrpc: '2.0', id: 1, method: 'initialize', params: { protocolVersion: '2025-11-25', capabilities: {}, clientInfo: { name: 'v100-reference-client', version: '1.0.0' } } },
    { jsonrpc: '2.0', method: 'notifications/initialized' }
  ])
  assert.deepEqual(bodies.slice(2).map(item => [item.method, item.params._meta]), [['tools/list', undefined], ['tools/call', undefined]])
})

test('V100-17(b) 古い世代のクライアントは、新しいサーバーと知らない版のサーバーで、理由の分かる失敗になる', async t => {
  for (const refused of [await stdio(t, 'normal', { open: openLegacyStdio }), (await remote(t, 'normal', { open: openLegacyHttp })).client]) {
    for (const reply of [await refused.initialize(), await refused.listTools(), await refused.callTool('echo')]) {
      assert.deepEqual([...brief(reply), reply.error.data.supported], ['version-mismatch', 'initialize-rejected', ['2026-07-28']])
      assert.match(reply.message, /2026-07-28/)
    }
  }
  for (const [version, expected] of [['2025-06-18', ['success', null]], ['2025-03-26', ['success', null]], ['2024-11-05', ['success', null]], ['2099-01-01', ['version-mismatch', 'unsupported-protocol-version']]]) {
    assert.deepEqual(brief(await (await stdio(t, 'legacy', { open: openLegacyStdio, values: [version] })).listTools()), expected, version)
  }
})

test('V100-17(b) 古い世代の方式でも、通信の障害はそのまま返る', async t => {
  assert.deepEqual(brief(await (await stdio(t, 'crash', { open: openLegacyStdio })).listTools()), ['connection-failure', 'server-exited'])
  assert.deepEqual(brief(await (await remote(t, 'broken', { open: openLegacyHttp })).client.listTools()), ['connection-failure', 'http-status'])
  assert.deepEqual(brief(await (await remote(t, 'unauthorized', { open: openLegacyHttp })).client.listTools()), ['authorization-failure', 'unauthorized'])
})

test('V100-17(b) 要求を送ってくるサーバーを、古い世代でだけ許す', async t => {
  const client = await stdio(t, 'legacy-asks', { open: openLegacyStdio })
  assert.deepEqual(brief(await client.listTools()), ['success', null])
  const closed = await client.close()
  assert.deepEqual([closed.violations, closed.notifications.map(item => item.method)], [[], ['ping', 'ping']])
})

// ---- 応答の読み方 ----

// 任意の応答を返すサーバーを 1 つだけ起こし、応答を入れ替えながら使う。
async function answering(t, open = openHttp) {
  let next = null
  const { client } = await remote(t, { respond: message => next(message) }, { open })
  return { client, reply: (respond, call) => { next = respond; return call(client) } }
}
const calls = { 'tools/call': client => client.callTool('x'), 'tools/list': client => client.listTools(), 'server/discover': client => client.discover() }

test('V100-17(b) 結果の形と resultType を検査し、揺れは warnings に残す', async t => {
  const { reply } = await answering(t)
  const call = { resultType: 'complete', content: [{ type: 'text', text: 'x' }] }
  const list = { resultType: 'complete', tools: [{ name: 'a', inputSchema: { type: 'object' } }], ttlMs: 0, cacheScope: 'private' }
  const discover = { resultType: 'complete', supportedVersions: ['2026-07-28', '2025-11-25'], capabilities: {}, ttlMs: 1, cacheScope: 'public' }
  const ok = [['success', null], []]
  const warned = code => [['success', null], [code]]
  const invalid = [['protocol-error', 'invalid-result'], []]
  const rows = {
    'tools/call': [
      [call, ok], [{ ...call, content: [] }, ok], [{ ...call, isError: false }, ok], [{ ...call, isError: true }, [['tool-error', 'tool-error'], []]], [{ ...call, content: [], isError: true }, [['tool-error', 'tool-error'], []]],
      [{ content: [] }, warned('result-type-missing')], [{ ...call, resultType: 'partial' }, [['protocol-error', 'result-type-unknown'], []]], [{ ...call, resultType: null }, [['protocol-error', 'result-type-unknown'], []]], [{ resultType: 'input_required', inputRequests: {} }, [['protocol-error', 'input-required'], []]],
      ...[{ content: undefined }, { content: 'x' }, { content: {} }, { content: [null] }, { content: ['x'] }, { content: [{}] }, { content: [{ type: 1 }] }, { isError: 'true' }, { isError: null }].map(change => [{ ...call, ...change }, invalid])
    ],
    'tools/list': [
      [list, ok], [{ ...list, tools: [] }, ok], [{ ...list, isError: true }, ok],
      ...[{ ttlMs: undefined }, { ttlMs: -1 }, { ttlMs: 0.5 }, { ttlMs: '0' }, { cacheScope: undefined }, { cacheScope: 'shared' }].map(change => [{ ...list, ...change }, warned('cache-hint-invalid')]),
      ...[{ tools: undefined }, { tools: {} }, { tools: [null] }, { tools: ['a'] }, { tools: [{ inputSchema: {} }] }, { tools: [{ name: 1, inputSchema: {} }] }, { tools: [{ name: 'a' }] }, { tools: [{ name: 'a', inputSchema: null }] }, { tools: [{ name: 'a', inputSchema: [] }] }, { nextCursor: 1 }, { nextCursor: null }].map(change => [{ ...list, ...change }, invalid])
    ],
    'server/discover': [
      [discover, ok], [{ ...discover, ttlMs: undefined }, warned('cache-hint-invalid')], [{ ...discover, supportedVersions: ['2099-01-01'] }, [['version-mismatch', 'unsupported-protocol-version'], []]],
      ...[{ supportedVersions: undefined }, { supportedVersions: '2026-07-28' }, { supportedVersions: ['2026-07-28', 1] }, { capabilities: undefined }, { capabilities: [] }].map(change => [{ ...discover, ...change }, invalid])
    ]
  }
  for (const [method, list] of Object.entries(rows)) for (const [result, expected] of list) {
    const got = await reply(({ id }) => ({ body: { jsonrpc: '2.0', id, result } }), calls[method])
    assert.deepEqual([brief(got), got.warnings], expected, `${method} ${JSON.stringify(result)}`)
  }
})

test('V100-17(b) JSON-RPC の誤りを番号で読み分け、server/discover の知らない誤りは古い世代とみなす', async t => {
  const { reply } = await answering(t)
  const rows = [
    [-32020, 'tools/list', ['protocol-error', 'header-mismatch']], [-32021, 'tools/list', ['protocol-error', 'missing-client-capability']], [-32022, 'tools/list', ['version-mismatch', 'unsupported-protocol-version']],
    ...[-32600, -32601, -32602, -32603, -32000, 7].map(code => [code, 'tools/list', ['protocol-error', 'json-rpc-error']]),
    [-32020, 'server/discover', ['protocol-error', 'header-mismatch']], [-32021, 'server/discover', ['protocol-error', 'missing-client-capability']], [-32022, 'server/discover', ['version-mismatch', 'unsupported-protocol-version']],
    ...[-32600, -32601, -32602, -32000].map(code => [code, 'server/discover', ['version-mismatch', 'legacy-server']])
  ]
  for (const [code, method, expected] of rows) {
    const got = await reply(({ id }) => ({ body: { jsonrpc: '2.0', id, error: { code, message: '理由' } } }), calls[method])
    assert.deepEqual([brief(got), got.error, got.message.includes('理由')], [expected, { code, message: '理由' }, true], `${method} ${code}`)
  }
})

const envelopes = {
  'JSON-RPC でない': id => ({ id, result: { content: [] } }), '版が違う': id => ({ jsonrpc: '1.0', id, result: { content: [] } }), '配列': id => [{ jsonrpc: '2.0', id, result: { content: [] } }],
  '結果も誤りも無い': id => ({ jsonrpc: '2.0', id }), '結果と誤りの両方': id => ({ jsonrpc: '2.0', id, result: {}, error: { code: 1, message: 'x' } }), 'method のある応答': id => ({ jsonrpc: '2.0', id, method: 1, result: { content: [] } }),
  '結果が null': id => ({ jsonrpc: '2.0', id, result: null }), '結果が配列': id => ({ jsonrpc: '2.0', id, result: [] }), '誤りが null': id => ({ jsonrpc: '2.0', id, error: null }), '誤りが文字列': id => ({ jsonrpc: '2.0', id, error: 'x' }), '誤りの番号が小数': id => ({ jsonrpc: '2.0', id, error: { code: 1.5, message: 'x' } }),
  '誤りの文が無い': id => ({ jsonrpc: '2.0', id, error: { code: 1 } }), '誤りの番号が無い': id => ({ jsonrpc: '2.0', id, error: { message: 'x' } }), 'null': () => null, '数値': () => 1
}

test('V100-17(b) HTTP の応答が JSON-RPC の応答の形でなければ、無効な応答とみなす', async t => {
  const { reply } = await answering(t)
  const others = { '別の要求の結果': id => ({ jsonrpc: '2.0', id: id + 1, result: { content: [] } }), '番号が文字列': id => ({ jsonrpc: '2.0', id: String(id), result: { content: [] } }), '番号の無い結果': () => ({ jsonrpc: '2.0', result: { content: [] } }), '別の要求の誤り': id => ({ jsonrpc: '2.0', id: id + 1, error: { code: 1, message: 'x' } }) }
  for (const [title, body] of Object.entries({ ...envelopes, ...others })) assert.deepEqual(brief(await reply(({ id }) => ({ body: JSON.stringify(body(id)) }), calls['tools/call'])), ['protocol-error', 'invalid-response'], title)
  for (const body of ['', '<p>x</p>', '{']) assert.deepEqual(brief(await reply(() => ({ body }), calls['tools/call'])), ['protocol-error', 'invalid-response'], body)
  const broken = id => Buffer.from(`{"jsonrpc":"2.0","id":${id},"result":{"resultType":"complete","content":[{"type":"text","text":"\xff"}]}}`, 'latin1')
  assert.deepEqual(brief(await reply(({ id }) => ({ body: broken(id) }), calls['tools/call'])), ['protocol-error', 'invalid-response'], 'UTF-8 でない')
  const anonymous = await reply(() => ({ body: { jsonrpc: '2.0', error: { code: -32700, message: '読めない' } } }), calls['tools/call'])
  assert.deepEqual([brief(anonymous), anonymous.message], [['protocol-error', 'json-rpc-error'], '読めない'], '番号の無い誤りは、この要求への応答とみなす')
})

test('V100-17(b) HTTP の状態と本文から、結果の種類を決める', async t => {
  const error = code => ({ id }) => ({ jsonrpc: '2.0', id, error: { code, message: '理由' } })
  const html = () => '<p>x</p>'
  const modern = await answering(t)
  const rows = [
    [400, error(-32020), ['protocol-error', 'header-mismatch']], [400, error(-32021), ['protocol-error', 'missing-client-capability']], [400, error(-32022), ['version-mismatch', 'unsupported-protocol-version']],
    [400, error(-32602), ['version-mismatch', 'legacy-server']], [400, html, ['version-mismatch', 'legacy-server']], [400, () => '', ['version-mismatch', 'legacy-server']],
    [404, error(-32601), ['protocol-error', 'json-rpc-error']], [404, error(-32001), ['protocol-error', 'json-rpc-error']], [404, html, ['connection-failure', 'http-status']],
    [500, error(-32603), ['protocol-error', 'json-rpc-error']], [500, html, ['connection-failure', 'http-status']], [202, () => '', ['connection-failure', 'http-status']], [405, () => '', ['connection-failure', 'http-status']],
    [500, ({ id }) => ({ jsonrpc: '2.0', id, result: { resultType: 'complete', content: [] } }), ['connection-failure', 'http-status']], [307, () => '', ['connection-failure', 'http-status']]
  ]
  for (const [status, body, expected] of rows) {
    const got = await modern.reply(message => ({ status, body: body(message) }), calls['tools/call'])
    assert.deepEqual(brief(got), expected, `${status} ${JSON.stringify(body({ id: 1 }))}`)
    if (got.code === 'http-status') assert.equal(got.status, status)
  }
  const old = await answering(t, openLegacyHttp)
  const rejected = await old.reply(message => ({ status: 400, body: error(-32602)(message) }), client => client.initialize())
  assert.deepEqual([brief(rejected), rejected.message], [['version-mismatch', 'initialize-rejected'], '理由'])
})

test('V100-17(b) SSE の応答を読む', async t => {
  const { client, reply } = await answering(t)
  const event = value => `data: ${typeof value === 'string' ? value : JSON.stringify(value)}\n\n`
  const done = id => event({ jsonrpc: '2.0', id, result: { resultType: 'complete', content: [] } })
  const notice = event({ jsonrpc: '2.0', method: 'notifications/progress', params: {} })
  const rows = {
    '応答だけ': [id => done(id), ['success', null]], '通知の後に応答': [id => notice + done(id), ['success', null]], '応答の後の余り': [id => done(id) + 'data: {', ['success', null]],
    '応答が無い': [() => notice, ['connection-failure', 'stream-ended']], '空の行で終わらない応答': [id => done(id).trimEnd(), ['connection-failure', 'stream-ended']],
    'JSON でない': [id => event('{') + done(id), ['protocol-error', 'invalid-response']], 'サーバーからの要求': [id => event({ jsonrpc: '2.0', id: 's', method: 'roots/list' }) + done(id), ['protocol-error', 'server-request']],
    '別の番号の応答': [id => done(id + 1), ['protocol-error', 'invalid-response']], 'null': [() => event('null'), ['protocol-error', 'invalid-response']], '空のイベント': [id => 'data:\n\n' + done(id), ['protocol-error', 'invalid-response']],
    'UTF-8 でない': [() => Buffer.from('data: \xff\n\n', 'latin1'), ['protocol-error', 'invalid-response']], '文字の途中で終わる': [() => Buffer.concat([Buffer.from(notice), Buffer.from([0xe3, 0x81])]), ['protocol-error', 'invalid-response']]
  }
  for (const [title, [body, expected]] of Object.entries(rows)) assert.deepEqual(brief(await reply(({ id }) => ({ headers: { 'content-type': 'Text/Event-Stream; charset=utf-8' }, body: body(id) }), calls['tools/call'])), expected, title)
  assert.equal(client.notifications.length, 3)
  const old = await answering(t, openLegacyHttp)
  const asked = await old.reply(({ id }) => ({ headers: { 'content-type': 'text/event-stream' }, body: 'id: 1\ndata:\n\n' + event({ jsonrpc: '2.0', id: 's', method: 'ping' }) + event({ jsonrpc: '2.0', id, error: { code: -32602, message: '理由' } }) }), client => client.initialize())
  assert.deepEqual([brief(asked), old.client.notifications.map(item => item.method)], [['version-mismatch', 'initialize-rejected'], ['ping']])
})

// 期待は、SSE の仕様（HTML Living Standard の event stream の解釈）から決めた。
test('V100-17(b) SSE のイベントの区切りは、どこで分かれて届いても同じに読む', () => {
  const read = chunks => {
    const events = []
    const next = eventReader(data => events.push(data))
    for (const chunk of chunks) next(chunk, false)
    next(new Uint8Array(), true)
    return events
  }
  const bodies = [
    ['\ufeff: 注釈\r\n\r\ndata: 一\r\ndata:二\r\rdata:  三\nevent: message\nid: 1\ndata\nretry: 5\ndata:四\n\n\ndata: 五\r\n\r\ndata: 残り\n', ['一\n二', ' 三\n\n四', '五']],
    ['data: 一\r\rdata\r\rdatabase: x\r\r: data: y\r\rdata:\r\r', ['一', '', '']]
  ]
  const early = []
  eventReader(data => early.push(data))(Buffer.from('data: 一\r\rdata: 二\r\r'), false)
  assert.deepEqual(early, ['一'], '続きを待つのは、最後の CR が CRLF の途中かもしれないときだけ')
  for (const [body, expected] of bodies) {
    const bytes = Buffer.from(body)
    for (let at = 0; at <= bytes.length; at++) assert.deepEqual(read([bytes.subarray(0, at), bytes.subarray(at)]), expected, `${at} バイト目で分けたとき`)
    assert.deepEqual(read(Array.from(bytes, byte => Buffer.from([byte]))), expected, '1 バイトずつ')
  }
})

test('V100-17(b) 続きのある一覧をつなぎ、終わらない一覧で止まる', async t => {
  const paged = await (await stdio(t, 'paged')).listTools()
  assert.deepEqual([paged.result.tools.map(tool => tool.name), Object.hasOwn(paged.result, 'nextCursor')], [['echo', 'fail', 'received', 'regional'], false])
  assert.deepEqual(brief(await (await stdio(t, 'endless', { values: ['repeat'] })).listTools()), ['protocol-error', 'cursor-loop'])
  assert.deepEqual(brief(await (await stdio(t, 'endless')).listTools()), ['protocol-error', 'cursor-loop'])
  const { reply } = await answering(t)
  const failing = await reply(({ id, params }) => params.cursor ? { status: 500, body: 'x' } : { body: { jsonrpc: '2.0', id, result: { resultType: 'complete', tools: [], nextCursor: '2', ttlMs: 0, cacheScope: 'public' } } }, calls['tools/list'])
  assert.deepEqual(brief(failing), ['connection-failure', 'http-status'], '途中の失敗')
})

// ---- 時間切れと通信の障害 ----

test('V100-17(b) 応答が来なければ時間切れにし、取り消しを知らせる', async t => {
  const client = await stdio(t, 'silent', { timeout: 200 })
  assert.deepEqual(brief(await client.callTool('echo')), ['connection-failure', 'timeout'])
  assert.deepEqual(JSON.parse((await client.close()).stderr), { jsonrpc: '2.0', method: 'notifications/cancelled', params: { requestId: 1, reason: 'timeout' } })
  const { server, client: overHttp } = await remote(t, 'silent', { timeout: 200 })
  assert.deepEqual(brief(await overHttp.discover()), ['connection-failure', 'timeout'])
  await until(async () => await server.connections() === 0)
  assert.equal(await server.connections(), 0, 'HTTP では、応答の流れを閉じることが取り消しになる')
})

// 時間切れには、サーバーの Node.js の起動も含まれる。負荷の高い端末でも足りる長さにする。
test('V100-17(b) 応答を受け取った要求を、後から取り消さない', async t => {
  const client = await stdio(t, 'watchful', { timeout: 4000 })
  assert.equal((await client.callTool('echo', { text: 'x' })).kind, 'success')
  await delay(4200)
  assert.equal((await client.close()).stderr, '')
})

test('V100-17(b) 時間切れの後に届いた応答は無視し、次の要求に使わない', async t => {
  const client = await stdio(t, 'late', { timeout: 4000 })
  assert.equal((await client.callTool('echo', { text: '1 回目' })).code, 'timeout')
  assert.equal((await client.callTool('echo', { text: '2 回目' })).result.content[0].text, '2 回目')
  assert.deepEqual((await client.close()).violations, [])
})

test('V100-17(b) HTTP の通信の障害の種類', async t => {
  const outcomes = { disconnect: 'connection-lost', truncate: 'connection-lost', 'stream-cut': 'stream-ended', broken: 'http-status' }
  for (const [behaviour, code] of Object.entries(outcomes)) assert.deepEqual(brief(await (await remote(t, behaviour)).client.callTool('echo', { text: 'x' })), ['connection-failure', code], behaviour)
})

test('V100-05(b) 送れない形のヘッダーは、例外にせず通信の障害とする', async t => {
  const { server } = await remote(t, 'normal')
  const client = await openHttp({ url: server.url, headers: { 'X-A': 'a\nb' } })
  assert.deepEqual([...brief(await client.discover()), server.requests.length], ['connection-failure', 'connection-failed', 0])
})

test('V100-05(b) https の宛先には、暗号化せずに送らない', async t => {
  const { server } = await remote(t, 'normal')
  const client = await openHttp({ url: server.url.replace('http:', 'https:') }, { timeout: 5000 })
  assert.deepEqual([(await client.discover()).kind, server.requests.length], ['connection-failure', 0])
})

// ---- 標準入出力 ----

test('V100-04(b) 標準出力に混ざった、MCP でないものを見つける', async t => {
  const answer = '{"jsonrpc":"2.0","id":$ID,"result":{"resultType":"complete","content":[]}}'
  const anonymous = '{"jsonrpc":"2.0","error":{"code":-32700,"message":"Parse error"}}'
  const rows = [
    ['起動しました', 'stdout-not-mcp'], ['', 'stdout-not-mcp'], ['null', 'stdout-not-mcp'], ['1', 'stdout-not-mcp'], ['{"method":"x"}', 'stdout-not-mcp'], ['\ufeff' + answer, 'stdout-not-mcp'], [`[${answer}]`, 'stdout-not-mcp'],
    ['{"jsonrpc":"2.0","id":"s","method":"roots/list"}', 'server-request'], [answer.replace('$ID', '999'), 'unexpected-response'], [answer.replace('$ID', '"$ID"'), 'unexpected-response']
  ]
  for (const [line, code] of rows) {
    const client = await stdio(t, 'raw', { values: [line, answer] })
    assert.deepEqual(brief(await client.callTool('echo')), ['connection-failure', code], line)
    assert.deepEqual((await client.close()).violations, [{ code, text: JSON.stringify(line.replace('$ID', '1')) }], line)
  }
  assert.deepEqual(brief(await (await stdio(t, 'raw-bytes')).callTool('echo')), ['connection-failure', 'stdout-not-mcp'], 'UTF-8 でない行')
  // 正しい応答の後に混ざったものは、閉じたときの記録に残る
  for (const [line, code] of [['処理しました', 'stdout-not-mcp'], [answer, 'unexpected-response'], [anonymous, 'unexpected-response']]) {
    const client = await stdio(t, 'raw', { values: [answer, line] })
    assert.equal((await client.callTool('echo')).kind, 'success', line)
    assert.deepEqual((await client.close()).violations.map(item => item.code), [code], line)
    assert.deepEqual(brief(await client.callTool('echo')), ['connection-failure', code], '混ざった後の要求')
  }
})

test('V100-04(b) 標準出力の行の形が、JSON-RPC の応答でも通知でもなければ見つける', async t => {
  await Promise.all(Object.entries(envelopes).map(async ([title, body]) => {
    const client = await stdio(t, 'raw', { values: [JSON.stringify(body('$ID')).replaceAll('"$ID"', '$ID')] })
    assert.deepEqual(brief(await client.callTool('echo')), ['connection-failure', 'stdout-not-mcp'], title)
  }))
})

test('V100-04(b) 行の途中で終わった標準出力を見つける', async t => {
  const client = await stdio(t, 'noise-unfinished')
  assert.equal((await client.callTool('echo', { text: 'x' })).kind, 'success')
  assert.deepEqual((await client.close()).violations.map(item => item.code), ['stdout-truncated'])
})

test('V100-17(b) 番号の無い誤りは、待っている要求の全てに返す', async t => {
  const client = await stdio(t, 'raw', { values: ['{"jsonrpc":"2.0","error":{"code":-32700,"message":"Parse error"}}'] })
  // 1 つ目の誤りで 2 つとも決まり、2 つ目の誤りは宛先の無い応答になる
  const replies = await Promise.all([client.callTool('echo'), client.callTool('echo')])
  assert.deepEqual(replies.map(reply => [...brief(reply), reply.error.code]), Array(2).fill(['protocol-error', 'json-rpc-error', -32700]))
})

test('V100-04(b) 通知と応答が 1 度に届いても、分けて届いても読む', async t => {
  const notice = '{"jsonrpc":"2.0","method":"notifications/progress","params":{}}'
  const client = await stdio(t, 'raw', { values: [notice, notice, '{"jsonrpc":"2.0","id":$ID,"result":{"resultType":"complete","content":[]}}'] })
  assert.equal((await client.callTool('echo')).kind, 'success')
  const closed = await client.close()
  assert.deepEqual([closed.violations, closed.notifications.map(item => item.method)], [[], Array(2).fill('notifications/progress')])
  const fragments = await (await stdio(t, 'fragments')).callTool('echo')
  assert.deepEqual([...brief(fragments), fragments.result.content[0].text], ['success', null, '分割\u2028された応答'])
})

test('V100-04(b) 応答の途中で終わったサーバーは、理由つきの通信の障害になる', async t => {
  const client = await stdio(t, 'exit-on-request')
  const reply = await client.callTool('echo')
  assert.deepEqual(brief(reply), ['connection-failure', 'server-exited'])
  assert.match(reply.message, /終了コード 4/)
  assert.deepEqual(brief(await client.callTool('echo')), ['connection-failure', 'server-exited'], '終わった後の要求')
  assert.equal((await client.close()).exitCode, 4)
})

test('V100-04(b) 大きな応答を書いてすぐ終わるサーバーの応答を、最後まで読む', async t => {
  const reply = await (await stdio(t, 'answer-and-exit')).callTool('echo')
  assert.deepEqual([...brief(reply), reply.result?.content[0].text.length], ['success', null, 400_000])
})

test('V100-04(b) 標準入力を読まないサーバーへの書込みで、例外を出さない', async t => {
  const client = await stdio(t, 'deaf', { timeout: 500 })
  const reply = await client.callTool('echo', { text: 'x'.repeat(1_000_000) })
  assert.equal(reply.kind, 'connection-failure')
  assert.equal((await client.close()).forced, false)
})

test('V100-04(b) 終わらないサーバーには、強制終了の前に、終わる機会を与える', { skip: windows && 'Windows には、処理できる終了の合図が無い' }, async t => {
  const client = await stdio(t, 'terminable', { grace: 300 })
  assert.equal((await client.discover()).kind, 'success')
  const closed = await client.close()
  assert.deepEqual([closed.forced, closed.exitCode, closed.signal], [true, 7, null])
})

test('V100-04(b) 起動できない命令は、通信の障害になる', async () => {
  for (const file of [null, join(import.meta.dirname, 'nothing')]) {
    const client = await openStdio({ file })
    assert.deepEqual(brief(await client.discover()), ['connection-failure', 'start-failed'])
    assert.deepEqual(await client.close(), { started: false, exitCode: null, signal: null, forced: false, milliseconds: 0, violations: [], notifications: [], stderr: '' })
  }
})

// ---- ヘッダーに写す引数 ----

test('V100-17(b) x-mcp-header の引数をヘッダーにも写す', async t => {
  const { server, client } = await remote(t, 'normal')
  await client.listTools()
  const sent = () => { const { headers } = server.requests.at(-1); return ['region', 'limit', 'strict'].map(name => headers['mcp-param-' + name]) }
  assert.equal((await client.callTool('regional', { region: 'us-west1', limit: 42, strict: false })).kind, 'success')
  assert.deepEqual(sent(), ['us-west1', '42', 'false'])
  assert.equal((await client.callTool('regional', { region: '東京' })).kind, 'success')
  assert.deepEqual(sent(), ['=?base64?5p2x5Lqs?=', undefined, undefined])
})

test('V100-17(b) ツールの一覧を取らずに呼んで断られたら、一覧を取り直して 1 回だけやり直す', async t => {
  const { server, client } = await remote(t, 'normal')
  assert.equal((await client.callTool('regional', { region: 'us-west1' })).kind, 'success')
  assert.deepEqual(server.requests.map(item => JSON.parse(item.body).method), ['tools/call', 'tools/list', 'tools/call'])
  const { reply } = await answering(t)
  const seen = []
  const refused = await reply(({ id, method }) => { seen.push(method); return method === 'tools/call' ? { status: 400, body: { jsonrpc: '2.0', id, error: { code: -32020, message: '理由' } } } : { status: 500, body: 'x' } }, calls['tools/call'])
  assert.deepEqual([brief(refused), seen], [['protocol-error', 'header-mismatch'], ['tools/call', 'tools/list']], '一覧も取れなければ、元の誤りを返す')
})

test('V100-17(b) x-mcp-header の付け方が正しくないツールだけを、HTTP の一覧から除く', async t => {
  const items = [{ name: 'good', inputSchema: { type: 'object' } }, { name: 'bad', inputSchema: { type: 'object', properties: { a: { type: 'number', 'x-mcp-header': 'A' } } } }]
  const list = await (await remote(t, { items })).client.listTools()
  assert.deepEqual([list.result.tools.map(tool => tool.name), list.warnings], [['good'], ['tool-header-invalid: bad']])
  const local = await (await stdio(t, 'names', { values: [JSON.stringify(items)] })).listTools()
  assert.deepEqual([local.result.tools.map(tool => tool.name), local.warnings], [['good', 'bad'], []], '標準入出力では、ヘッダーが無いので除かない')
})

test('V100-17(b) x-mcp-header の制約と、値の符号化', () => {
  const header = name => ({ 'x-mcp-header': name })
  const annotated = { type: 'string', ...header('A') }
  const property = (extra, type = 'string') => ({ type: 'object', properties: { a: { type, ...extra } } })
  assert.deepEqual(mirroredParameters({ type: 'object', properties: { a: { type: 'object', properties: { b: { type: 'boolean', ...header('Deep') } } }, 'x-mcp-header': { type: 'string' } } }), [{ name: 'Deep', path: ['a', 'b'] }])
  assert.deepEqual([mirroredParameters({ type: 'object' }), mirroredParameters({ type: 'object', properties: { a: { type: 'string', default: header('A'), enum: [header('A')] } } })], [[], []])
  const nested = [
    ...['patternProperties', '$defs', 'definitions', 'dependentSchemas'].map(word => ({ [word]: { a: annotated } })),
    ...['allOf', 'anyOf', 'oneOf', 'prefixItems', 'items'].map(word => ({ [word]: [annotated] })),
    ...['items', 'contains', 'not', 'if', 'then', 'else', 'additionalProperties', 'propertyNames', 'unevaluatedItems', 'unevaluatedProperties', 'contentSchema'].map(word => ({ [word]: annotated }))
  ]
  const invalid = [
    ...['', 'a b', 'a\n', 'é', 1, null].map(name => property(header(name))), property(header('A'), 'number'), property(header('A'), 'object'), property(header('A'), ['string']),
    annotated, { type: 'object', properties: { a: { type: 'string', ...header('Same') }, b: { type: 'string', ...header('same') } } },
    ...nested, ...nested.map(node => ({ type: 'object', properties: { a: node } })), { oneOf: [property(header('A'))] }
  ]
  for (const schema of invalid) assert.equal(mirroredParameters(schema), null, JSON.stringify(schema))
  const encoded = [['us-west1', 'us-west1'], ['Hello, 世界', '=?base64?SGVsbG8sIOS4lueVjA==?='], [' padded ', '=?base64?IHBhZGRlZCA=?='], ['line1\nline2', '=?base64?bGluZTEKbGluZTI=?='], ['=?base64?literal?=', '=?base64?PT9iYXNlNjQ/bGl0ZXJhbD89?='], ['a b\tc', 'a b\tc'], ['', ''], [42, '42'], [-7, '-7'], [true, 'true']]
  for (const [value, expected] of encoded) assert.equal(encodeHeaderValue(value), expected)
})
