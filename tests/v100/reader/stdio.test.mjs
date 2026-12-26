import assert from 'node:assert/strict'
import { randomUUID } from 'node:crypto'
import { chmodSync, existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { delimiter, join } from 'node:path'
import test from 'node:test'
import { connectStdio, loadPlugin } from './reader.mjs'
import { bundled, bundleServer, defer, manifest, mcp, place, processesWith, temporary, temporaryPackage, windows } from './support.mjs'

const wait = milliseconds => new Promise(resolve => { setTimeout(resolve, milliseconds) })

function prepare(t, servers, files = {}) {
  const root = temporaryPackage(t, { ...files, 'mcp.json': mcp(servers) })
  bundleServer(root)
  return { root, data: join(temporary(t, 'v100-data-'), 'data'), plugin: loadPlugin(root) }
}
async function connect(t, { plugin, data }, name, options = {}) {
  const client = await connectStdio(plugin, name, { dataDirectory: data, ...options })
  defer(t, () => client.close())
  return client
}
// サーバーが受け取った引数・環境・作業ディレクトリ。
async function received(t, prepared, name, options) {
  const client = await connect(t, prepared, name, options)
  const reply = await client.callTool('received')
  assert.equal(reply.kind, 'success', reply.message)
  return reply.result.structuredContent
}

test('V100-04(b) command は 1 つの実行名とみなし、分けず、展開しない', async t => {
  const commands = {
    'node --version': 'server-command-invalid',
    'node ${PLUGIN_ROOT}/scripts/servers.mjs normal': 'server-command-invalid',
    '"node"/x': 'server-command-invalid',
    '/usr/bin/node': 'server-command-invalid',
    'C:\\node.exe': 'server-command-invalid',
    'C:node': 'server-command-invalid',
    'bin/node': 'server-command-invalid',
    '..': 'server-command-invalid',
    './../node': 'server-command-outside-root',
    './scripts/../../node': 'server-command-outside-root',
    '': 'server-required-field',
    '${PLUGIN_ROOT}': null,
    './scripts/../missing': null
  }
  const prepared = prepare(t, Object.fromEntries(Object.keys(commands).map(command => [command, { type: 'stdio', command }])))
  assert.deepEqual(Object.fromEntries(prepared.plugin.mcp.servers.map(item => [item.name, item.code])), commands)
  // 展開すれば、ルートのディレクトリを起動しようとして別の失敗になる
  const literal = await (await connect(t, prepared, '${PLUGIN_ROOT}')).discover()
  assert.deepEqual([literal.kind, literal.code], ['connection-failure', 'start-failed'])
  assert.match(literal.message, /見つからない/)
  const missing = await (await connect(t, prepared, './scripts/../missing')).discover()
  assert.deepEqual([missing.kind, missing.code], ['connection-failure', 'start-failed'])
})

test('V100-04(b) 実行名の探索は、設定の PATH とパッケージの中のファイルに頼らない', async t => {
  const name = 'v100-decoy'
  const prepared = prepare(t, { decoy: { type: 'stdio', command: name, env: { PATH: '${PLUGIN_ROOT}' } } }, { [name]: '#!/bin/sh\nexit 0\n', [name + '.cmd']: '@exit /b 0\r\n' })
  chmodSync(join(prepared.root, name), 0o755)
  const reply = await (await connect(t, prepared, 'decoy')).discover()
  assert.equal(reply.code, 'start-failed')
  assert.match(reply.message, /見つからない/)
})

test('V100-04(b) 実行名は、PATH の絶対パスを順に見て、実行できるファイルだけを拾う', async t => {
  const { PATH, PATHEXT } = process.env
  const directory = process.cwd()
  defer(t, () => {
    process.env.PATH = PATH
    if (windows) process.env.PATHEXT = PATHEXT
    process.chdir(directory)
  })
  const prepared = prepare(t, { node: bundled('normal'), 'node.exe': { ...bundled('normal'), command: 'node.exe' }, decoy: { type: 'stdio', command: 'v100-decoy' } })
  const base = temporary(t)
  const file = windows ? 'node.exe' : 'node'
  mkdirSync(join(base, 'directory', file), { recursive: true })
  if (!windows) place(base, { [`plain/${file}`]: '' }) // 実行属性の無いファイル
  process.env.PATH = [join(base, 'directory'), join(base, 'plain'), PATH].join(delimiter)
  assert.equal((await (await connect(t, prepared, 'node')).discover()).kind, 'success')

  // 相対の PATH と、今のディレクトリは見ない
  for (const path of ['v100-decoy', 'v100-decoy.cmd', 'relative/v100-decoy', 'relative/v100-decoy.cmd']) {
    place(base, { [path]: '#!/bin/sh\n' })
    chmodSync(join(base, path), 0o755)
  }
  process.chdir(base)
  process.env.PATH = ['', '.', 'relative', './relative'].join(delimiter)
  assert.match((await (await connect(t, prepared, 'decoy')).discover()).message, /見つからない/)
  process.chdir(directory)
  process.env.PATH = PATH
  if (!windows) return
  assert.equal((await (await connect(t, prepared, 'node.exe')).discover()).kind, 'success', '拡張子まで書いた名前')
  process.env.PATHEXT = '.V100'
  assert.match((await (await connect(t, prepared, 'node')).discover()).message, /見つからない/, 'PATHEXT に無い拡張子')
})

test('V100-04(b) args は 1 つずつ、記号も空の文字列もそのまま届く', async t => {
  const args = ['', ' ', 'a b', '"', '""', "'", '\\', '\\"', 'C:\\dir\\', '"C:\\dir\\"', '%PATH%', '$HOME', '`id`', '&& echo x', ';', '|', '>', '*', '^', '!x!', '日本語 の値', '--flag=値', '\t', 'a\nb', '../outside', '/absolute']
  const prepared = prepare(t, { server: bundled('normal', ...args) })
  assert.deepEqual((await received(t, prepared, 'server')).args, args)
})

test('V100-04(b) cwd の省略時はルート、明示時は展開した場所になる', async t => {
  const forms = { omitted: undefined, dot: './', relative: './work', parent: './work/../work', root: '${PLUGIN_ROOT}', 'root-child': '${PLUGIN_ROOT}/work', data: '${PLUGIN_DATA}', 'data-child': '${PLUGIN_DATA}/cache' }
  const prepared = prepare(t, Object.fromEntries(Object.entries(forms).map(([name, cwd]) => [name, { ...bundled('normal'), ...(cwd && { cwd }) }])), { 'work/note.txt': '' })
  mkdirSync(join(prepared.data, 'cache'), { recursive: true })
  const expected = { omitted: '', dot: '', relative: 'work', parent: 'work', root: '', 'root-child': 'work' }
  for (const name of Object.keys(forms)) {
    const base = name.startsWith('data') ? join(prepared.data, name === 'data' ? '' : 'cache') : join(prepared.root, expected[name])
    assert.equal((await received(t, prepared, name)).directory, join(base), name)
  }
})

test('V100-04(b) cwd の許されない形は、そのサーバーを除く', t => {
  const forms = {
    '.': 'server-cwd-invalid', 'work': 'server-cwd-invalid', '../work': 'server-cwd-invalid', '/tmp': 'server-cwd-invalid', 'C:\\work': 'server-cwd-invalid', '.\\work': 'server-cwd-invalid',
    '': 'server-cwd-invalid', '${HOME}': 'server-cwd-invalid', '${PLUGIN_ROOT}x': 'server-cwd-invalid', '${PLUGIN_DATA}-other': 'server-cwd-invalid', ' ${PLUGIN_ROOT}': 'server-cwd-invalid',
    './..': 'server-cwd-outside', '${PLUGIN_ROOT}/..': 'server-cwd-outside', '${PLUGIN_ROOT}/work/../../x': 'server-cwd-outside', '${PLUGIN_DATA}/..': 'server-cwd-outside'
  }
  const { plugin } = prepare(t, Object.fromEntries(Object.keys(forms).map(cwd => [cwd, { ...bundled('normal'), cwd }])))
  assert.deepEqual(Object.fromEntries(plugin.mcp.servers.map(item => [item.name, item.code])), forms)
})

test('V100-04(b) まだ無い cwd は、作らずに起動の失敗とする', async t => {
  const prepared = prepare(t, { server: { ...bundled('normal'), cwd: '${PLUGIN_DATA}/later' } })
  const reply = await (await connect(t, prepared, 'server')).discover()
  assert.deepEqual([reply.kind, reply.code], ['connection-failure', 'start-failed'])
  assert.ok(existsSync(prepared.data))
  assert.ok(!existsSync(join(prepared.data, 'later')))
})

test('V100-04(b) データ領域を起動の前に作り、中にあるものを残す', async t => {
  const prepared = prepare(t, { server: bundled('normal') })
  assert.ok(!existsSync(prepared.data))
  await received(t, prepared, 'server')
  writeFileSync(join(prepared.data, 'kept.txt'), '前の版の状態')
  await received(t, prepared, 'server')
  assert.equal(readFileSync(join(prepared.data, 'kept.txt'), 'utf8'), '前の版の状態')
})

test('V100-04(b) 1 つの値に 2 回現れる変数を、全て置き換える', async t => {
  const prepared = prepare(t, { server: { ...bundled('normal', '${PLUGIN_ROOT}|${PLUGIN_DATA}|${PLUGIN_ROOT}'), env: { PAIR: '${PLUGIN_DATA}${PLUGIN_DATA}' } } })
  const { args, environment } = await received(t, prepared, 'server')
  const { root, data } = prepared
  assert.deepEqual([args, environment.PAIR], [[`${root}|${data}|${root}`], data + data])
})

test('V100-04(b) 置き換えた後に変数の形になる文字列を、もう一度は置き換えない', async t => {
  // ルートとデータ領域の名前に、互いの変数と、置換の関数が特別に扱う文字を入れる
  const base = temporary(t)
  const root = join(base, "root ${PLUGIN_DATA} $& $1 $$ $'")
  const data = join(base, 'data ${PLUGIN_ROOT}')
  mkdirSync(root)
  place(root, { 'plugin.json': manifest(), 'mcp.json': mcp({ server: { ...bundled('normal', '${PLUGIN_ROOT}', '${PLUGIN_DATA}', '${PLUGIN_${PLUGIN_ROOT}}'), env: { BOTH: '${PLUGIN_ROOT}/${PLUGIN_DATA}' } } }) })
  bundleServer(root)
  const { args, environment, directory } = await received(t, { plugin: loadPlugin(root), data }, 'server')
  assert.deepEqual(args, [root, data, '${PLUGIN_' + root + '}'])
  assert.deepEqual([environment.BOTH, environment.PLUGIN_ROOT, environment.PLUGIN_DATA, directory], [`${root}/${data}`, root, data, root])
})

test('V100-04(b) 知らない ${…} と似た形は、文字のまま届く。env のキーも置き換えない', async t => {
  const literal = ['${HOME}', '${PATH}', '$PLUGIN_ROOT', '${plugin_root}', '${PLUGIN_ROOT', '${ PLUGIN_ROOT}', '${PLUGIN_ROOTS}', '${PLUGIN_ROOT:-x}', '%PLUGIN_ROOT%', '${CLAUDE_PLUGIN_ROOT}', '\\${HOME}']
  const prepared = prepare(t, { server: { ...bundled('normal', ...literal), env: { TEXT: literal.join(' '), '${PLUGIN_ROOT}': 'キー' } } })
  const { args, environment } = await received(t, prepared, 'server')
  assert.deepEqual([args, environment.TEXT, environment['${PLUGIN_ROOT}']], [literal, literal.join(' '), 'キー'])
})

test('V100-04(b) 環境は、基底、設定の env、予約の 2 変数の順に重ねる', async t => {
  const prepared = prepare(t, { server: { ...bundled('normal'), env: { SHARED: '設定 ${PLUGIN_DATA}', CONFIGURED: '設定' } } })
  const baseEnvironment = { BASE: '基底', SHARED: '基底', PLUGIN_ROOT: '/elsewhere', PLUGIN_DATA: '/elsewhere', ABSENT: undefined }
  const { environment } = await received(t, prepared, 'server', { baseEnvironment })
  assert.ok(!Object.hasOwn(environment, 'ABSENT'))
  const { BASE, SHARED, CONFIGURED, PLUGIN_ROOT, PLUGIN_DATA } = environment
  assert.deepEqual({ BASE, SHARED, CONFIGURED, PLUGIN_ROOT, PLUGIN_DATA }, { BASE: '基底', SHARED: `設定 ${prepared.data}`, CONFIGURED: '設定', PLUGIN_ROOT: prepared.root, PLUGIN_DATA: prepared.data })
})

test('V100-04(b) 変数名の比べ方は OS に従う。別の綴りの PLUGIN_ROOT でも、予約の値を変えられない', async t => {
  const prepared = prepare(t, { server: { ...bundled('normal'), env: { SETTING: '設定', option: '設定', Plugin_Root: '/elsewhere' } } })
  assert.equal(prepared.plugin.mcp.servers[0].ok, true)
  const { environment } = await received(t, prepared, 'server', { baseEnvironment: { Setting: '基底', OPTION: '基底', plugin_data: '/elsewhere' } })
  const named = name => Object.entries(environment).filter(([key]) => key.toUpperCase() === name).sort()
  const { root, data } = prepared
  assert.deepEqual([named('SETTING'), named('OPTION'), named('PLUGIN_ROOT'), named('PLUGIN_DATA')], windows
    ? [[['SETTING', '設定']], [['option', '設定']], [['PLUGIN_ROOT', root]], [['PLUGIN_DATA', data]]]
    : [[['SETTING', '設定'], ['Setting', '基底']], [['OPTION', '基底'], ['option', '設定']], [['PLUGIN_ROOT', root], ['Plugin_Root', '/elsewhere']], [['PLUGIN_DATA', data], ['plugin_data', '/elsewhere']]])
})

test('V100-04(b) 予約の 2 変数を env で定義したサーバーを除く', t => {
  const { plugin } = prepare(t, { root: { ...bundled('normal'), env: { PLUGIN_ROOT: 'x' } }, data: { ...bundled('normal'), env: { PLUGIN_DATA: 'x' } }, good: bundled('normal') })
  assert.deepEqual(plugin.mcp.servers.map(item => item.code), ['server-env-reserved', 'server-env-reserved', null])
})

test('V100-04(b) 読込器の環境は、指定しなければ渡らない', async t => {
  process.env.V100_AMBIENT = '周りの環境'
  defer(t, () => { delete process.env.V100_AMBIENT })
  const { environment } = await received(t, prepare(t, { server: bundled('normal') }), 'server')
  assert.equal(environment.V100_AMBIENT, undefined)
  // Windows では、起動に要る変数を Node.js が補う
  if (!windows) assert.deepEqual(Object.keys(environment).sort(), ['PLUGIN_DATA', 'PLUGIN_ROOT'])
})

test('V100-04(b) 標準出力の余計な出力を見つけ、標準エラー出力は見逃す', async t => {
  const prepared = prepare(t, { before: bundled('noise-before'), stderr: bundled('noise-stderr') })
  const noisy = await connect(t, prepared, 'before')
  const reply = await noisy.callTool('echo', { text: 'x' })
  assert.deepEqual([reply.kind, reply.code], ['connection-failure', 'stdout-not-mcp'])
  assert.deepEqual((await noisy.close()).violations, [{ code: 'stdout-not-mcp', text: '"起動しました"' }])
  const quiet = await connect(t, prepared, 'stderr')
  assert.equal((await quiet.callTool('echo', { text: 'x' })).kind, 'success')
  const closed = await quiet.close()
  assert.deepEqual([closed.violations, closed.stderr], [[], '起動しました\n'])
})

test('V100-04(b) 標準入力を閉じると終わり、プロセスが残らない', async t => {
  const marker = randomUUID()
  const prepared = prepare(t, { server: bundled('normal', marker) })
  const client = await connect(t, prepared, 'server')
  assert.equal((await client.discover()).kind, 'success')
  assert.equal(processesWith(marker).length, 1, '動いている間は、一覧に見える')
  const closed = await client.close()
  assert.deepEqual([closed.exitCode, closed.signal, closed.forced], [0, null, false])
  assert.deepEqual(processesWith(marker), [])
})

test('V100-04(b) 標準入力を閉じても終わらないサーバーを、子も含めて強制的に止める', async t => {
  const marker = randomUUID()
  const prepared = prepare(t, { server: bundled('stubborn', marker) })
  const client = await connect(t, prepared, 'server', { grace: 500 })
  assert.equal((await client.discover()).kind, 'success')
  assert.equal(processesWith(marker).length, 2, 'サーバーと、その子')
  const closed = await client.close()
  assert.equal(closed.forced, true)
  assert.ok(closed.milliseconds >= 500 && closed.milliseconds < 30_000)
  for (let attempt = 0; attempt < 20 && processesWith(marker).length; attempt++) await wait(100)
  assert.deepEqual(processesWith(marker), [])
})

test('V100-04(b) 子を残して終わるサーバーは、プロセスの一覧で見つけられる', async t => {
  const marker = randomUUID()
  const prepared = prepare(t, { server: bundled('leaves-child', marker) })
  const client = await connect(t, prepared, 'server')
  assert.equal((await client.discover()).kind, 'success')
  const closed = await client.close()
  const left = processesWith(marker)
  for (const pid of left) process.kill(pid, 'SIGKILL')
  assert.deepEqual([closed.forced, left.length], [false, 1])
})

test('V100-04(b) 起動してすぐ終わるサーバーは、理由つきの通信の障害になる', async t => {
  const prepared = prepare(t, { broken: bundled('crash'), good: bundled('normal') })
  const reply = await (await connect(t, prepared, 'broken')).discover()
  assert.deepEqual([reply.kind, reply.code], ['connection-failure', 'server-exited'])
  assert.match(reply.message, /終了コード 3.*試験のための起動の失敗/)
  assert.equal((await (await connect(t, prepared, 'good')).discover()).kind, 'success')
})
