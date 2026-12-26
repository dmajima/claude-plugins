import assert from 'node:assert/strict'
import dns from 'node:dns'
import http from 'node:http'
import https from 'node:https'
import { syncBuiltinESMExports } from 'node:module'
import net from 'node:net'
import test from 'node:test'
import { startHttp } from '../mcp/servers.mjs'
import { connectHttp, connectStdio, loadPlugin } from './reader.mjs'
import { bundled, defer, mcp, skill, temporary, temporaryPackage } from './support.mjs'

const remote = (url, headers) => ({ type: 'streamable-http', url, ...(headers && { headers }) })
const load = (t, servers) => loadPlugin(temporaryPackage(t, { 'skills/inspect/SKILL.md': skill('inspect'), 'mcp.json': mcp(servers) }))
const codes = plugin => Object.fromEntries(plugin.mcp.servers.map(item => [item.name, item.code]))

async function start(t, options) {
  const server = await startHttp(options)
  defer(t, server.close)
  return server
}

// 名前解決と接続を記録しながら動かす。通すのは、実際の関数である。
async function connections(action) {
  const patches = [[net.Socket.prototype, 'connect'], [dns, 'lookup'], [http, 'request'], [https, 'request']]
  const originals = patches.map(([target, name]) => target[name])
  const seen = []
  for (const [index, [target, name]] of patches.entries()) target[name] = function (...values) { seen.push(name); return originals[index].apply(this, values) }
  syncBuiltinESMExports()
  try { await action() } finally {
    for (const [index, [target, name]] of patches.entries()) target[name] = originals[index]
    syncBuiltinESMExports()
  }
  return seen
}

test('V100-05(b) ループバックの HTTP につなぎ、ツールを使える', async t => {
  const server = await start(t)
  const plugin = load(t, { ipv4: remote(server.url), name: remote(server.url.replace('127.0.0.1', 'localhost')) })
  for (const name of ['ipv4', 'name']) {
    const client = await connectHttp(plugin, name)
    assert.equal((await client.listTools()).kind, 'success')
    const reply = await client.callTool('echo', { text: '応答' })
    assert.deepEqual([reply.kind, reply.result.content[0].text], ['success', '応答'])
  }
})

test('V100-05(b) localhost を名前解決に出さない', async t => {
  const server = await start(t)
  const plugin = load(t, { name: remote(server.url.replace('127.0.0.1', 'localhost')) })
  const seen = await connections(async () => { assert.equal((await (await connectHttp(plugin, 'name')).discover()).kind, 'success') })
  assert.ok(seen.includes('request') && !seen.includes('lookup'), seen.join())
})

test('V100-05(b) 外部の HTTP は、名前解決も接続もせずに断る', async t => {
  const urls = ['http://mcp.example.com/mcp', 'http://192.0.2.1/mcp']
  const seen = await connections(async () => {
    const plugin = load(t, Object.fromEntries(urls.map(url => [url, remote(url)])))
    for (const url of urls) await assert.rejects(connectHttp(plugin, url), { name: 'ConnectionRefused', code: 'server-url-insecure' })
  })
  assert.deepEqual(seen, [])
})

test('V100-05(b) URL の形', async t => {
  const forms = {
    'server-url-invalid': ['mcp.example.com/mcp', '/mcp', '//mcp.example.com/mcp', 'ftp://mcp.example.com', 'file:///mcp', 'http:', 'https://', 'https:///mcp', 'http:/localhost/mcp', 'http:localhost', ' https://mcp.example.com', 'https://mcp.example.com\n', 'https://mcp.example.com\\mcp', 'http:\\\\localhost', 'https://[::1', 'https://mcp.example.com:99999', '${PLUGIN_ROOT}/mcp'],
    'server-url-userinfo': ['https://user@mcp.example.com', 'https://user:x@mcp.example.com', 'https://@mcp.example.com', 'http://@localhost', 'http://localhost@mcp.example.com'],
    'server-url-fragment': ['https://mcp.example.com/mcp#part', 'https://mcp.example.com/mcp#'],
    'server-url-insecure': ['http://localhost.example.com', 'http://mcp.example.com/localhost', 'http://sub.localhost', 'http://localhost.', 'http://127.0.0.1.example.com', 'http://127.1', 'http://2130706433', 'http://0x7f.0.0.1', 'http://0.0.0.0', 'http://10.0.0.1', 'http://192.168.0.1', 'http://128.0.0.1', 'http://[::]', 'http://[fe80::1]', 'http://[::ffff:127.0.0.1]', 'http://%6cocalhost'],
    'server-required-field': ['']
  }
  const valid = ['https://mcp.example.com', 'HTTPS://MCP.example.com:8443/mcp?x=1', 'http://localhost', 'http://LOCALHOST:3000/mcp', 'http://127.0.0.1', 'http://127.255.255.254/mcp', 'http://[::1]:3000', 'http://[0:0:0:0:0:0:0:1]/mcp']
  const expected = Object.fromEntries([...Object.entries(forms).flatMap(([code, urls]) => urls.map(url => [url, code])), ...valid.map(url => [url, null])])
  assert.deepEqual(codes(load(t, Object.fromEntries(Object.keys(expected).map(url => [url, remote(url)])))), expected)
})

test('V100-05(b) ヘッダーの重なりと、書式に合わないヘッダーは、そのサーバーを除く', t => {
  const url = 'https://mcp.example.com/mcp'
  const plugin = load(t, {
    duplicate: remote(url, { 'X-Tenant': 'a', 'X-TENANT': 'a' }),
    'empty name': remote(url, { '': 'a' }), 'spaced name': remote(url, { 'X Tenant': 'a' }), 'colon name': remote(url, { 'X:': 'a' }), 'wide name': remote(url, { 'X-é': 'a' }),
    'line value': remote(url, { 'X-A': 'a\r\nX-B: b' }), 'padded value': remote(url, { 'X-A': ' a' }), 'wide value': remote(url, { 'X-A': '日本' }), 'null value': remote(url, { 'X-A': null }), 'number value': remote(url, { 'X-A': 1 }),
    'headers list': remote(url, ['X-A']),
    good: remote(url, { 'X-A': '', 'x-b': 'a b\tc', '!#$%&\'*+-.^_`|~': 'ok' })
  })
  assert.deepEqual(codes(plugin), {
    duplicate: 'server-header-duplicate', 'empty name': 'server-header-invalid', 'spaced name': 'server-header-invalid', 'colon name': 'server-header-invalid', 'wide name': 'server-header-invalid',
    'line value': 'server-header-invalid', 'padded value': 'server-header-invalid', 'wide value': 'server-header-invalid', 'null value': 'server-field-invalid', 'number value': 'server-field-invalid',
    'headers list': 'server-field-invalid', good: null
  })
})

test('V100-05(b) 設定のヘッダーを文字のまま送り、クライアントが作るヘッダーを優先する', async t => {
  const server = await start(t)
  const headers = {
    'X-Tenant': 'public-tenant', 'X-Literal': '${PLUGIN_ROOT} $HOME %PATH%',
    Accept: 'text/plain', 'Accept-Encoding': 'gzip', 'CONTENT-TYPE': 'text/plain', 'Content-Length': '1', 'Transfer-Encoding': 'chunked', Host: 'elsewhere.example.com', Connection: 'upgrade',
    'Content-Encoding': 'gzip', Expect: '100-continue', 'Keep-Alive': 'timeout=5', 'Proxy-Connection': 'keep-alive', TE: 'trailers', Trailer: 'X-A', Upgrade: 'websocket',
    'mcp-protocol-version': '1999-01-01', 'MCP-Method': 'elsewhere', 'Mcp-Name': 'elsewhere', 'Mcp-Session-Id': 'elsewhere'
  }
  const client = await connectHttp(load(t, { server: remote(server.url, headers) }), 'server')
  assert.equal((await client.callTool('echo', { text: 'x' })).kind, 'success')
  const [{ headers: sent, rawHeaders, body }] = server.requests
  assert.deepEqual([sent['x-tenant'], sent['x-literal']], ['public-tenant', '${PLUGIN_ROOT} $HOME %PATH%'])
  assert.deepEqual([sent.accept, sent['content-type'], sent.host, sent['mcp-protocol-version'], sent['mcp-method'], sent['mcp-name']], ['application/json, text/event-stream', 'application/json', `127.0.0.1:${server.port}`, '2026-07-28', 'tools/call', 'echo'])
  assert.deepEqual([sent['content-length'], sent.connection, sent['accept-encoding']], [String(Buffer.byteLength(body)), 'close', 'identity'])
  for (const name of ['transfer-encoding', 'content-encoding', 'expect', 'keep-alive', 'proxy-connection', 'te', 'trailer', 'upgrade', 'mcp-session-id']) assert.equal(sent[name], undefined, name)
  const names = rawHeaders.filter((_, index) => index % 2 === 0).map(name => name.toLowerCase())
  assert.equal(new Set(names).size, names.length, '同じヘッダーを 2 回送った')
})

test('V100-05(b) URL の中の変数の形を展開しない', async t => {
  const server = await start(t)
  await (await connectHttp(load(t, { server: remote(server.url + '?root=${PLUGIN_ROOT}') }), 'server')).discover()
  assert.equal(decodeURI(server.requests[0].url), '/mcp?root=${PLUGIN_ROOT}')
})

test('V100-05(b) 別の origin への転送に従わず、設定のヘッダーも要求も渡さない', async t => {
  const other = await start(t)
  for (const status of [301, 302, 303, 307, 308]) await t.test(String(status), async t => {
    const server = await start(t, { behaviour: 'redirect', location: other.url, status })
    const reply = await (await connectHttp(load(t, { server: remote(server.url, { 'X-Tenant': 'public-tenant' }) }), 'server')).discover()
    assert.deepEqual([reply.kind, reply.code, server.requests.length], ['connection-failure', 'redirect-cross-origin', 1])
  })
  await t.test('ホスト名だけが違う', async t => {
    const server = await start(t, { behaviour: 'redirect', location: `http://localhost:${other.port}/mcp` })
    assert.equal((await (await connectHttp(load(t, { server: remote(server.url) }), 'server')).discover()).code, 'redirect-cross-origin')
  })
  assert.deepEqual(other.requests, [])
})

test('V100-05(b) 同じ origin への転送には、設定のヘッダーを付けて従う', async t => {
  for (const status of [307, 308]) {
    const server = await start(t, { behaviour: 'redirect', location: '/moved#part', status })
    const reply = await (await connectHttp(load(t, { server: remote(server.url, { 'X-Tenant': 'public-tenant' }) }), 'server')).callTool('echo', { text: 'x' })
    assert.equal(reply.kind, 'success')
    assert.deepEqual(server.requests.map(item => [item.method, item.url, item.headers['x-tenant'], item.body === server.requests[0].body]), [['POST', '/mcp', 'public-tenant', true], ['POST', '/moved', 'public-tenant', true]])
  }
})

test('V100-05(b) 従えない転送と、終わらない転送を断る', async t => {
  const method = await start(t, { behaviour: 'redirect', location: '/moved', status: 303 })
  const refused = await (await connectHttp(load(t, { server: remote(method.url) }), 'server')).discover()
  assert.deepEqual([refused.kind, refused.code], ['connection-failure', 'redirect-refused'])
  // 絶対の URL で自分を指すので、いつまでも転送が続く
  const loop = await start(t, { behaviour: 'redirect', status: 307, location: '' })
  loop.redirectTo(loop.url)
  assert.equal((await (await connectHttp(load(t, { server: remote(loop.url) }), 'server')).discover()).code, 'redirect-refused')
  assert.equal(loop.requests.length, 6, '従うのは 5 回まで')
  // 同じ origin でも、ユーザー情報を足した転送と、読めない転送には従わない
  for (const [location, code] of [['http://user@', 'redirect-cross-origin'], ['http://:x@', 'redirect-cross-origin'], ['http://[', 'redirect-invalid']]) {
    const server = await start(t, { behaviour: 'redirect', location: '' })
    server.redirectTo(location === 'http://[' ? location : location + server.url.slice('http://'.length))
    const reply = await (await connectHttp(load(t, { server: remote(server.url) }), 'server')).discover()
    assert.deepEqual([reply.kind, reply.code, server.requests.length], ['connection-failure', code, 1])
  }
})

test('V100-05(b) 古い世代の方式でも、設定のヘッダーを付けてつなげる', async t => {
  const server = await start(t, { behaviour: 'legacy' })
  const client = await connectHttp(load(t, { server: remote(server.url, { 'X-Tenant': 'public-tenant' }) }), 'server', { legacy: true })
  assert.equal((await client.listTools()).kind, 'success')
  assert.deepEqual(server.requests.map(item => [JSON.parse(item.body).method, item.headers['x-tenant']]), [['initialize', 'public-tenant'], ['notifications/initialized', 'public-tenant'], ['tools/list', 'public-tenant']])
})

test('V100-05(b) 認証の失敗を、通信の障害と分ける', async t => {
  for (const [behaviour, code, status, scheme] of [['unauthorized', 'unauthorized', 401, 'Bearer'], ['forbidden', 'forbidden', 403, null]]) {
    const server = await start(t, { behaviour })
    const reply = await (await connectHttp(load(t, { server: remote(server.url) }), 'server')).discover()
    assert.deepEqual([reply.kind, reply.code, reply.status, reply.scheme], ['authorization-failure', code, status, scheme])
  }
})

test('V100-05(b) 1 つのサーバーが失敗しても、ほかのサーバーと Skill は使える', async t => {
  const [good, denied, broken, gone] = await Promise.all([start(t), start(t, { behaviour: 'unauthorized' }), start(t, { behaviour: 'broken' }), startHttp()])
  await gone.close()
  const plugin = load(t, {
    gone: remote(gone.url), denied: remote(denied.url), broken: remote(broken.url), good: remote(good.url),
    invalid: remote('http://mcp.example.com'), missing: { type: 'stdio', command: 'v100-no-such-command' }, legacy: { type: 'sse', url: 'https://mcp.example.com/sse' }
  })
  assert.deepEqual(plugin.skills.map(item => item.name), ['inspect'])
  assert.deepEqual(codes(plugin), { gone: null, denied: null, broken: null, good: null, invalid: 'server-url-insecure', missing: null, legacy: 'server-transport-unsupported' })
  const replies = await Promise.all(['gone', 'denied', 'broken', 'good'].map(async name => [name, (await (await connectHttp(plugin, name)).discover())]))
  assert.deepEqual(replies.map(([name, reply]) => [name, reply.kind, reply.code]), [
    ['gone', 'connection-failure', 'connection-refused'], ['denied', 'authorization-failure', 'unauthorized'], ['broken', 'connection-failure', 'http-status'], ['good', 'success', null]
  ])
  const missing = await connectStdio(plugin, 'missing', { dataDirectory: temporary(t) })
  defer(t, () => missing.close())
  assert.equal((await missing.discover()).code, 'start-failed')
})

test('V100-05(b) 旧 HTTP+SSE は、定義が正しければ対応しない方式として、正しくなければ誤りとして除く', t => {
  const plugin = load(t, { valid: { type: 'sse', url: 'https://mcp.example.com/sse', headers: { 'X-A': 'a' } }, insecure: { type: 'sse', url: 'http://mcp.example.com/sse' } })
  assert.deepEqual(plugin.reports.map(item => [item.level, item.code]), [['warning', 'server-transport-unsupported'], ['error', 'server-url-insecure']])
})

test('V100-05(b) 除いたサーバー、無いサーバー、方式の違うサーバーには、つながずに断る', async t => {
  const plugin = load(t, { sse: { type: 'sse', url: 'https://mcp.example.com/sse' }, http: remote('https://mcp.example.com/mcp'), stdio: bundled('normal') })
  await assert.rejects(connectHttp(plugin, 'sse'), { code: 'server-transport-unsupported' })
  await assert.rejects(connectHttp(plugin, 'nothing'), { code: 'server-unknown' })
  await assert.rejects(connectHttp(plugin, 'stdio'), { code: 'server-transport-mismatch' })
  await assert.rejects(connectStdio(plugin, 'http', { dataDirectory: temporary(t) }), { code: 'server-transport-mismatch' })
})
