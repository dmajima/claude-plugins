// example が同梱する MCP サーバー local-inspector。最小のパッケージを一時ディレクトリに組み立て、読込器を通して動かす。
import assert from 'node:assert/strict'
import { spawn, spawnSync } from 'node:child_process'
import { copyFileSync, existsSync, mkdirSync, readFileSync, readdirSync } from 'node:fs'
import { basename, join } from 'node:path'
import test from 'node:test'
import { checkToolNames, connectStdio, loadPlugin } from '../reader/reader.mjs'
import { defer, link, links, manifest, mcp, place, processesWith, skill, snapshot, temporary, temporaryPackage, windows } from '../reader/support.mjs'

const scripts = join(import.meta.dirname, '../../fixtures/example/sources/example/core/scripts')
const { inspectTree } = await import(new URL('../../fixtures/example/sources/example/core/scripts/lib/checks.mjs', import.meta.url))

// 設計書 4.1 節の定義
const entry = { type: 'stdio', command: 'node', args: ['${PLUGIN_ROOT}/scripts/serve.mjs'], cwd: '${PLUGIN_ROOT}', env: { INSPECTOR_DATA: '${PLUGIN_DATA}/inspector' } }

function build(t, { changes = {}, files = {}, directory } = {}) {
  const contents = { 'plugin.json': manifest({ name: 'example', version: '0.1.0' }), 'mcp.json': mcp({ 'local-inspector': { ...entry, ...changes } }), ...files }
  const root = directory ? place(directory, contents) : temporaryPackage(t, contents)
  mkdirSync(join(root, 'scripts', 'lib'), { recursive: true })
  for (const file of ['serve.mjs', 'lib/checks.mjs']) copyFileSync(join(scripts, file), join(root, 'scripts', file))
  const plugin = loadPlugin(root)
  assert.deepEqual([plugin.ok, plugin.reports], [true, []])
  return { root, plugin, data: join(temporary(t, 'v100-data-'), 'data') }
}
async function connect(t, { plugin, data }, options) {
  const client = await connectStdio(plugin, 'local-inspector', { dataDirectory: data, ...options })
  defer(t, () => client.close())
  return client
}
const inspect = (client, worktree) => client.callTool('inspect_tree', { worktree })
const structured = reply => reply.result.structuredContent
const brief = reply => [reply.kind, reply.code]
const directoryLink = windows ? 'junction' : 'dir'
const sound = { 'plugin.json': { name: 'target', version: '1.2.3' }, 'skills/one/SKILL.md': skill('one') }

// サーバーへ行をそのまま送り、返った行を読む。
function exchange(t, lines, { data = join(temporary(t), 'data'), environment = {}, flags = [], file = join(scripts, 'serve.mjs') } = {}) {
  const result = spawnSync(process.execPath, [...flags, file], {
    input: Buffer.concat(lines.map(line => Buffer.concat([Buffer.isBuffer(line) ? line : Buffer.from(typeof line === 'string' ? line : JSON.stringify(line)), Buffer.from('\n')]))),
    env: { SystemRoot: process.env.SystemRoot, PLUGIN_ROOT: join(scripts, '..'), PLUGIN_DATA: data, INSPECTOR_DATA: join(data, 'inspector'), ...environment }, windowsHide: true, timeout: 30_000
  })
  const output = result.stdout.toString('utf8')
  return { status: result.status, stderr: result.stderr.toString('utf8'), output, replies: output.split('\n').filter(Boolean).map(line => JSON.parse(line)) }
}
const meta = { 'io.modelcontextprotocol/protocolVersion': '2026-07-28', 'io.modelcontextprotocol/clientCapabilities': {} }
const request = (id, method, params = {}) => ({ jsonrpc: '2.0', id, method, params: { ...params, _meta: meta } })

test('V100-17(b) local-inspector は新しい世代のクライアントに応じ、ツールの一覧と実行が成功する', async t => {
  const prepared = build(t)
  const client = await connect(t, prepared)
  const found = await client.discover()
  assert.deepEqual([...brief(found), found.warnings, found.result.supportedVersions, found.result.capabilities], ['success', null, [], ['2026-07-28'], { tools: {} }])
  assert.deepEqual(found.result._meta['io.modelcontextprotocol/serverInfo'], { name: 'local-inspector', version: '0.1.0' })
  const list = await client.listTools()
  assert.deepEqual([...brief(list), list.warnings, list.result.tools.map(tool => tool.name)], ['success', null, [], ['inspect_tree']])
  assert.deepEqual(checkToolNames(list.result.tools, { plugin: prepared.plugin.name, server: 'local-inspector' }), [])

  const good = await inspect(client, place(temporary(t), sound))
  assert.deepEqual([...brief(good), good.warnings, structured(good)], ['success', null, [], { status: 'ok', count: 0, reasons: [] }])
  const bad = await inspect(client, place(temporary(t), { 'skills/one/note.txt': '', 'skills/two/note.txt': '' }))
  assert.deepEqual([...brief(bad), structured(bad)], ['success', null, { status: 'finding', count: 3, reasons: [{ code: 'MANIFEST_MISSING', count: 1 }, { code: 'SKILL_FILE_MISSING', count: 2 }] }])
  for (const reply of [good, bad]) assert.deepEqual(reply.result.content, [{ type: 'text', text: JSON.stringify(structured(reply)) }])
})

test('V100-17(b) local-inspector のツールの失敗は isError、要求の誤りは JSON-RPC のエラーで返る', async t => {
  const client = await connect(t, build(t))
  const failed = await inspect(client, join(temporary(t), 'nothing'))
  assert.deepEqual([...brief(failed), failed.result.isError, structured(failed)], ['tool-error', 'tool-error', true, { status: 'error', count: 0, reasons: [{ code: 'TARGET_NOT_FOUND', count: 1 }] }])
  const bare = await client.request('tools/call', { name: 'inspect_tree' })
  assert.deepEqual([bare.kind, structured(bare).reasons], ['tool-error', [{ code: 'TARGET_INVALID', count: 1 }]], '引数を省いた呼出し')
  const outcomes = [[() => client.callTool('nothing'), -32602], [() => client.request('tools/call'), -32602], [() => client.request('tools/call', { name: 'inspect_tree', arguments: [] }), -32602], [() => client.request('tools/list', { cursor: 'x' }), -32602], [() => client.request('resources/list'), -32601]]
  for (const [call, code] of outcomes) {
    const reply = await call()
    assert.deepEqual([reply.kind, reply.error?.code], ['protocol-error', code], reply.message)
  }
})

// 出力の Schema に使っている語だけで照合する。知らない語があれば止まる。
function fits(schema, value) {
  const kinds = { object: value !== null && typeof value === 'object' && !Array.isArray(value), array: Array.isArray(value), string: typeof value === 'string', integer: Number.isInteger(value) }
  const words = {
    type: name => kinds[name], enum: list => list.includes(value), minimum: limit => value >= limit, items: next => value.every(item => fits(next, item)),
    required: names => names.every(name => Object.hasOwn(value, name)),
    properties: map => Object.entries(map).every(([name, next]) => !Object.hasOwn(value, name) || fits(next, value[name])),
    additionalProperties: allowed => allowed || Object.keys(value).every(name => Object.hasOwn(schema.properties, name)),
    description: () => true
  }
  return Object.entries(schema).every(([word, rule]) => words[word](rule))
}

test('V100-17(b) local-inspector のツールの定義は、受け取る引数と返す結果に合う', async t => {
  const client = await connect(t, build(t))
  const { inputSchema, outputSchema, annotations } = (await client.listTools()).result.tools[0]
  assert.deepEqual([{ worktree: '/x' }, {}, { worktree: 1 }, { worktree: '/x', depth: 1 }, []].map(value => fits(inputSchema, value)), [true, false, false, false, false])
  assert.deepEqual(annotations, { readOnlyHint: true, openWorldHint: false })
  for (const worktree of [place(temporary(t), sound), temporary(t), 'relative']) assert.ok(fits(outputSchema, structured(await inspect(client, worktree))), worktree)
  const reasons = [{ code: 'X', count: 1 }]
  const accepted = [{ status: 'ok', count: 0, reasons: [] }, { status: 'finding', count: 1, reasons }, { status: 'error', count: 0, reasons }]
  const refused = [[], {}, { status: 'other', count: 0, reasons }, { status: 'ok', count: -1, reasons }, { status: 'ok', count: 0.5, reasons }, { status: 'ok', count: 0 }, { status: 'ok', reasons }, { count: 0, reasons }, { status: 'ok', count: 0, reasons: 'X' }, { status: 'ok', count: 0, reasons, path: '/x' }, ...[1, {}, { code: 'X' }, { count: 1 }, { code: 1, count: 1 }, { code: 'X', count: 0 }, { code: 'X', count: '1' }, { code: 'X', count: 1, path: '/x' }].map(item => ({ status: 'ok', count: 0, reasons: [item] }))]
  assert.deepEqual([accepted.map(value => fits(outputSchema, value)), refused.map(value => fits(outputSchema, value))], [accepted.map(() => true), refused.map(() => false)])
})

test('V100-17(b) local-inspector は、版を配布物の manifest から示す', t => {
  const versions = { 'plugin.json': '1.2.3', '.claude-plugin/plugin.json': '4.5.6' }
  for (const [files, expected] of [[versions, '1.2.3'], [{ '.claude-plugin/plugin.json': '4.5.6' }, '4.5.6'], [{ 'plugin.json': 1, '.claude-plugin/plugin.json': '4.5.6' }, '4.5.6'], [{}, 'unknown']]) {
    const root = place(temporary(t), Object.fromEntries(Object.entries(files).map(([path, version]) => [path, { version }])))
    const { replies } = exchange(t, [request(1, 'server/discover')], { environment: { PLUGIN_ROOT: root } })
    assert.equal(replies[0].result._meta['io.modelcontextprotocol/serverInfo'].version, expected)
  }
})

test('V100-17(b) local-inspector は、古い世代の要求に、対応する版の分かるエラーを返す', async t => {
  const prepared = build(t)
  const old = await connect(t, prepared, { legacy: true })
  for (const reply of [await old.initialize(), await old.listTools()]) {
    assert.deepEqual([...brief(reply), reply.error.code, reply.error.data], ['version-mismatch', 'initialize-rejected', -32602, { supported: ['2026-07-28'], requested: '2025-11-25' }])
    assert.match(reply.message, /^Unsupported protocol version 2025-11-25\. This server supports only MCP 2026-07-28/)
  }
  assert.deepEqual((await old.close()).violations, [])

  // initialize をしない古い要求と、知らない版。断った後も、同じプロセスで新しい要求に応じる。
  const { replies } = exchange(t, [
    { jsonrpc: '2.0', id: 1, method: 'tools/list' }, { jsonrpc: '2.0', id: 2, method: 'ping', params: {} },
    { jsonrpc: '2.0', id: 3, method: 'tools/list', params: { _meta: { ...meta, 'io.modelcontextprotocol/protocolVersion': '2025-11-25' } } },
    { jsonrpc: '2.0', id: 4, method: 'tools/list', params: { _meta: { 'io.modelcontextprotocol/protocolVersion': '2026-07-28' } } },
    request(5, 'tools/list'), { jsonrpc: '2.0', id: 6, method: 'initialize' }, { jsonrpc: '2.0', id: 7, method: 'initialize', params: { protocolVersion: 1 } }
  ])
  assert.deepEqual(replies.map(item => [item.id, item.error?.code]), [[1, -32602], [2, -32602], [3, -32022], [4, -32602], [5, undefined], [6, -32602], [7, -32602]])
  for (const reply of replies.slice(0, 3)) assert.match(reply.error.message, /supports only MCP 2026-07-28/)
  assert.deepEqual(replies.slice(0, 4).map(item => /io\.modelcontextprotocol\/\w+/.exec(item.error.message)?.[0]), ['io.modelcontextprotocol/protocolVersion', 'io.modelcontextprotocol/protocolVersion', undefined, 'io.modelcontextprotocol/clientCapabilities'], '足りない項目の名前')
  for (const reply of replies.slice(5)) assert.deepEqual([/^Unsupported protocol version\. This server/.test(reply.error.message), reply.error.data], [true, { supported: ['2026-07-28'] }])
  assert.deepEqual(replies[2].error.data, { supported: ['2026-07-28'], requested: '2025-11-25' })
})

test('V100-04(b) local-inspector は標準出力に MCP のメッセージだけを出し、標準入力を閉じると終わって、プロセスを残さない', async t => {
  const prepared = build(t)
  const client = await connect(t, prepared)
  const tree = place(temporary(t), sound)
  for (const call of [() => client.discover(), () => client.listTools(), () => inspect(client, tree), () => inspect(client, 'relative'), () => client.callTool('nothing')]) await call()
  const marker = basename(prepared.root)
  assert.equal(processesWith(marker).length, 1, '動いている間は、一覧に見える')
  const closed = await client.close()
  assert.deepEqual([closed.exitCode, closed.signal, closed.forced, closed.violations, closed.notifications, closed.stderr], [0, null, false, [], [], ''])
  assert.deepEqual(processesWith(marker), [])
})

test('V100-04(b) local-inspector は、作業ディレクトリ・HOME・TEMP・PATH に頼らない', async t => {
  const nowhere = join(temporary(t), 'nowhere')
  const baseEnvironment = Object.fromEntries(['HOME', 'USERPROFILE', 'HOMEDRIVE', 'HOMEPATH', 'APPDATA', 'LOCALAPPDATA', 'TEMP', 'TMP', 'TMPDIR', 'PATH'].map(name => [name, nowhere]))
  const prepared = build(t, { changes: { cwd: '${PLUGIN_DATA}' } })
  const client = await connect(t, prepared, { baseEnvironment })
  assert.deepEqual(structured(await inspect(client, place(temporary(t), sound))), { status: 'ok', count: 0, reasons: [] })
  assert.deepEqual([(await client.close()).stderr, existsSync(nowhere), existsSync(join(prepared.data, 'inspector', 'last.json'))], ['', false, true])
})

// 許した場所のほかの読み書き、子プロセス、ワーカーを禁じて動かす。
test('V100-04(b) local-inspector は、外部の命令を起こさず、配布物・データ領域・対象のほかに触れない', t => {
  const { root, data } = build(t)
  const tree = place(temporary(t), sound)
  mkdirSync(data)
  const run = readable => exchange(t, [request(1, 'server/discover'), request(2, 'tools/call', { name: 'inspect_tree', arguments: { worktree: tree } })], {
    data, file: join(root, 'scripts', 'serve.mjs'), environment: { PLUGIN_ROOT: root },
    flags: ['--permission', ...readable.map(path => `--allow-fs-read=${path}`), `--allow-fs-write=${data}`]
  })
  const { status, stderr, replies } = run([root, data, tree])
  assert.deepEqual([status, stderr, replies[1].result.structuredContent.status], [0, '', 'ok'])
  assert.deepEqual(readdirSync(join(data, 'inspector')), ['last.json'])
  // 禁じたことが効いているかを、対象を読めなくして確かめる
  assert.deepEqual(run([root, data]).replies[1].result.structuredContent.reasons, [{ code: 'TARGET_UNREADABLE', count: 1 }])
})

test('V100-04(b) local-inspector は、必要なときだけデータ領域に書き、件数のほかを残さない', async t => {
  const prepared = build(t)
  const before = snapshot(prepared.root)
  const client = await connect(t, prepared)
  await client.listTools()
  await inspect(client, 'relative')
  assert.deepEqual(readdirSync(prepared.data), [], '結果が出るまでは、何も作らない')
  const tree = place(temporary(t, 'v100-秘密の場所-'), { 'skills/秘密/note.txt': '' })
  await inspect(client, tree)
  const saved = () => readFileSync(join(prepared.data, 'inspector', 'last.json'), 'utf8')
  assert.deepEqual(JSON.parse(saved()), { formatVersion: 1, status: 'finding', count: 2, reasons: [{ code: 'MANIFEST_MISSING', count: 1 }, { code: 'SKILL_FILE_MISSING', count: 1 }] })
  assert.ok(!saved().includes('秘密'))
  await inspect(client, place(temporary(t), sound))
  assert.deepEqual(JSON.parse(saved()), { formatVersion: 1, status: 'ok', count: 0, reasons: [] })
  await client.close()
  assert.deepEqual(readdirSync(join(prepared.data, 'inspector')), ['last.json'])
  assert.deepEqual(snapshot(prepared.root), before, '配布物に書いた')
})

test('V100-02(b) local-inspector は、保存先がデータ領域の外なら書かず、結果は返す', async t => {
  const outside = temporary(t, 'v100-outside-')
  const tree = place(temporary(t), sound)
  const linked = build(t)
  mkdirSync(linked.data)
  link(linked.data, 'inspector', outside, directoryLink)
  const lexical = build(t, { changes: { env: { INSPECTOR_DATA: '${PLUGIN_DATA}/../elsewhere' } } })
  const missing = build(t, { changes: { env: {} } })
  for (const [prepared, reason] of [[linked, /データ領域の外/], [lexical, /データ領域の外/], [missing, /INSPECTOR_DATA か PLUGIN_DATA が無い/]]) {
    const client = await connect(t, prepared)
    assert.deepEqual(structured(await inspect(client, tree)), { status: 'ok', count: 0, reasons: [] })
    assert.match((await client.close()).stderr, reason)
  }
  assert.deepEqual([readdirSync(outside), readdirSync(join(lexical.data, '..')), readdirSync(missing.data)], [[], ['data'], []])
})

test('V100-04(b) local-inspector は、保存できない理由を標準エラー出力に出す', t => {
  const data = place(temporary(t), { inspector: 'ディレクトリではない' })
  const call = request(1, 'tools/call', { name: 'inspect_tree', arguments: { worktree: place(temporary(t), sound) } })
  for (const [environment, reason] of [[{}, /: EEXIST\n$/], [{ INSPECTOR_DATA: 'inspector' }, /INSPECTOR_DATA か PLUGIN_DATA が無い\n$/], [{ PLUGIN_DATA: '' }, /INSPECTOR_DATA か PLUGIN_DATA が無い\n$/]]) {
    const { status, stderr, replies } = exchange(t, [call], { data, environment })
    assert.deepEqual([status, replies[0].result.structuredContent.status], [0, 'ok'])
    assert.match(stderr, reason)
  }
})

test('V100-02(b) local-inspector は、空白・日本語・記号を含むパスで動く', async t => {
  const base = temporary(t)
  const directory = join(base, "配布 物 & 'x' ${PLUGIN_DATA}")
  mkdirSync(directory)
  const prepared = build(t, { directory })
  const client = await connect(t, { ...prepared, data: join(base, 'データ 領域') })
  assert.equal(structured(await inspect(client, place(join(base, '対象 の木'), sound))).status, 'ok')
  assert.ok(existsSync(join(base, 'データ 領域', 'inspector', 'last.json')))
})

test('V100-02(b) local-inspector は、対象の中のリンクをたどらない', async t => {
  const outside = place(temporary(t, 'v100-outside-'), sound)
  const before = snapshot(outside)
  const client = await connect(t, build(t))
  const trees = {
    'skills がリンク': [{ 'plugin.json': sound['plugin.json'] }, 'skills', 'skills'],
    'Skill がリンク': [sound, 'skills/two', 'skills/one']
  }
  for (const [title, [files, path, target]] of Object.entries(trees)) {
    const tree = place(temporary(t), files)
    link(tree, path, join(outside, target), directoryLink)
    assert.deepEqual(structured(await inspect(client, tree)), { status: 'finding', count: 1, reasons: [{ code: 'SKILL_FILE_MISSING', count: 1 }] }, title)
  }
  assert.deepEqual(snapshot(outside), before)
})

test('V100-02(b) local-inspector は、ファイルへのシンボリックリンクもたどらない', { skip: links.file }, t => {
  const outside = place(temporary(t, 'v100-outside-'), sound)
  const tree = temporary(t)
  link(tree, 'plugin.json', join(outside, 'plugin.json'), 'file')
  link(tree, 'skills/one/SKILL.md', join(outside, 'skills/one/SKILL.md'), 'file')
  assert.deepEqual(inspectTree(tree).findings, [{ code: 'MANIFEST_INVALID', path: 'plugin.json' }, { code: 'SKILL_FILE_MISSING', path: 'skills/one' }])
})

test('V100-04(b) local-inspector は、読めない要求に誤りを返し、通知と応答には何も返さない', t => {
  const { status, replies } = exchange(t, [
    '{ broken', '', Buffer.from(JSON.stringify(request(1, 'tools/list\xff')), 'latin1'), [request(1, 'tools/list')], 'null', { id: 1, method: 'tools/list' }, { ...request(null, 'tools/list') }, { ...request(1.5, 'tools/list') }, { jsonrpc: '2.0', id: 1 },
    { jsonrpc: '2.0', method: 'notifications/cancelled', params: { requestId: 1 } }, { jsonrpc: '2.0', method: 'tools/list' }, { jsonrpc: '2.0', id: 9, result: {} }, { jsonrpc: '2.0', id: 9, error: { code: 1, message: 'x' } },
    request('文字列の ID \u2028', 'tools/list')
  ])
  assert.equal(status, 0)
  assert.deepEqual(replies.map(item => [Object.hasOwn(item, 'id') ? item.id : '無し', item.error?.code]), [
    ...Array(3).fill(['無し', -32700]), ...Array(6).fill(['無し', -32600]), ['文字列の ID \u2028', undefined]
  ])
  for (const reply of replies.slice(0, 9)) assert.deepEqual([reply.jsonrpc, typeof reply.error.message, Object.keys(reply)], ['2.0', 'string', ['jsonrpc', 'error']])
})

test('V100-04(b) local-inspector は、標準出力を先に閉じられたら、黙って終わる', async () => {
  const child = spawn(process.execPath, [join(scripts, 'serve.mjs')], { stdio: ['pipe', 'pipe', 'pipe'], windowsHide: true })
  let stderr = ''
  child.stderr.setEncoding('utf8').on('data', chunk => { stderr += chunk })
  child.stdin.on('error', () => { /* 相手が先に終わった */ })
  child.stdout.destroy()
  const timer = setInterval(() => child.stdin.write(JSON.stringify(request(1, 'tools/list')) + '\n'), 50)
  const code = await new Promise(resolve => { child.once('close', resolve) })
  clearInterval(timer)
  assert.deepEqual([code, stderr], [0, ''])
})

test('V100-04(b) local-inspector は、改行の無い長すぎる入力で、理由を出して終わる', t => {
  const long = exchange(t, ['x'.repeat(1_000_000), request(1, 'tools/list')])
  assert.deepEqual([long.status, long.replies.map(item => item.error?.code)], [0, [-32700, undefined]], '上限までなら、読めない要求として断って続ける')
  const endless = spawnSync(process.execPath, [join(scripts, 'serve.mjs')], { input: Buffer.alloc(1024 * 1024 + 1, 'x'), encoding: 'utf8', windowsHide: true })
  assert.deepEqual([endless.status, endless.stdout], [1, ''])
  assert.match(endless.stderr, /1048576 バイトを超えた/)
})

test('V100-04(b) local-inspector は、Node.js が 24 より古ければ、部品を読む前に理由を出して終わる', t => {
  const directory = temporary(t)
  copyFileSync(join(scripts, 'serve.mjs'), join(directory, 'serve.mjs')) // lib/ は置かない
  const older = version => ['--import', `data:text/javascript,Object.defineProperty(process,'versions',{value:{...process.versions,node:'${version}'}})`]
  for (const version of ['22.21.0', '18.20.8']) {
    const { status, output, stderr } = exchange(t, [request(1, 'tools/list')], { file: join(directory, 'serve.mjs'), flags: older(version) })
    assert.deepEqual([status, output], [1, ''])
    assert.match(stderr, new RegExp(`^local-inspector: Node\\.js 24 以上が必要（今の版は ${version.replaceAll('.', '\\.')}）`))
  }
  assert.equal(exchange(t, [request(1, 'tools/list')], { flags: older('24.0.0') }).replies[0].result.tools.length, 1)
})

test('V100-04(b) local-inspector は、絶対パスでない worktree と、知らない引数を断る', async t => {
  const client = await connect(t, build(t))
  const refused = [undefined, null, 1, [temporary(t)], '', '.', 'relative/path', './x', 'file:///tmp', ...(windows ? ['/tmp', '\\tmp', 'C:tmp', '\\\\127.0.0.1\\share', '//127.0.0.1/share', '\\\\?\\C:\\', '\\\\.\\C:'] : ['C:\\tmp', '~/x', '/tmp\0x'])]
  for (const worktree of refused) assert.deepEqual(structured(await inspect(client, worktree)).reasons, [{ code: 'TARGET_INVALID', count: 1 }], JSON.stringify(worktree))
  const extra = await client.callTool('inspect_tree', { worktree: temporary(t), depth: 1 })
  assert.deepEqual([extra.kind, structured(extra)], ['tool-error', { status: 'error', count: 0, reasons: [{ code: 'ARGUMENT_UNKNOWN', count: 1 }] }])
  const file = join(place(temporary(t), { 'note.txt': '' }), 'note.txt')
  assert.deepEqual(structured(await inspect(client, file)).reasons, [{ code: 'TARGET_NOT_FOUND', count: 1 }])
})

// Skill のスクリプトも使う検査の本体。理由コードの意味は skills/inspect/references/checks.md のとおり。
test('V100-04(b) inspectTree は、版の書式と SKILL.md の有無を調べ、相対パスと理由コードを返す', async t => {
  const versioned = version => ({ 'plugin.json': { version } })
  const outcomes = {
    '問題なし': [sound, []],
    'skills/ なし': [versioned('0.0.0'), []],
    'plugin.json なし': [{ 'note.txt': '' }, [['MANIFEST_MISSING', 'plugin.json']]],
    'plugin.json の大小文字違い': [{ 'Plugin.json': '{}' }, [['MANIFEST_MISSING', 'plugin.json']]],
    'plugin.json がディレクトリ': [{ 'plugin.json/note.txt': '' }, [['MANIFEST_INVALID', 'plugin.json']]],
    'JSON でない': [{ 'plugin.json': '{' }, [['MANIFEST_INVALID', 'plugin.json']]],
    ...Object.fromEntries(['[]', 'null', '"text"', '1'].map(text => ['オブジェクトでない ' + text, [{ 'plugin.json': text }, [['MANIFEST_INVALID', 'plugin.json']]]])),
    '1 MiB ちょうど': [{ 'plugin.json': JSON.stringify({ version: '1.0.0' }).padEnd(1024 * 1024) }, []],
    '1 MiB を超える': [{ 'plugin.json': JSON.stringify({ version: '1.0.0' }).padEnd(1024 * 1024 + 1) }, [['MANIFEST_INVALID', 'plugin.json']]],
    '版なし': [{ 'plugin.json': '{}' }, [['VERSION_INVALID', 'plugin.json']]],
    ...Object.fromEntries(['1.2', '1.2.3.4', 'v1.2.3', '1.2.3-beta', '01.2.3', '1.2.3\n', 1.2, ['1.2.3']].map(version => ['版 ' + JSON.stringify(version), [versioned(version), [['VERSION_INVALID', 'plugin.json']]]])),
    'SKILL.md なし': [{ ...sound, 'skills/two/README.md': '', 'skills/three/skill.md': '', 'skills/four/SKILL.md/note.txt': '', 'skills/README.md': '' }, [['SKILL_FILE_MISSING', 'skills/four'], ['SKILL_FILE_MISSING', 'skills/three'], ['SKILL_FILE_MISSING', 'skills/two']]],
    'skills がファイル': [{ ...versioned('1.0.0'), skills: '' }, [['SKILL_FILE_MISSING', 'skills']]]
  }
  for (const [title, [files, expected]] of Object.entries(outcomes)) await t.test(title, t => {
    const tree = place(temporary(t), files)
    const before = snapshot(tree)
    assert.deepEqual(inspectTree(tree), { status: expected.length ? 'finding' : 'ok', count: expected.length, findings: expected.map(([code, path]) => ({ code, path })) })
    assert.deepEqual(snapshot(tree), before)
  })
  assert.deepEqual(inspectTree(join(temporary(t), 'nothing')), { status: 'error', count: 0, findings: [], reason: 'TARGET_NOT_FOUND' })
})
