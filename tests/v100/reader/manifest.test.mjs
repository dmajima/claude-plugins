import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import test from 'node:test'
import { loadPlugin } from './reader.mjs'
import { manifest, mcp, place, skill, temporary, temporaryPackage } from './support.mjs'

const directory = join(import.meta.dirname, '../../fixtures/specs')
const specs = JSON.parse(readFileSync(join(directory, 'cases.json'), 'utf8'))
const byText = (a, b) => JSON.stringify(a) < JSON.stringify(b) ? -1 : 1

const summarize = plugin => ({
  ok: plugin.ok,
  name: plugin.name,
  skills: plugin.skills.map(item => item.name),
  mcp: plugin.mcp.enabled,
  servers: plugin.mcp.servers.filter(item => item.ok).map(item => item.name),
  excluded: Object.fromEntries(plugin.mcp.servers.filter(item => !item.ok).map(item => [item.name, item.code])),
  reports: plugin.reports.map(({ level, code, where }) => [level, code, where]).sort(byText)
})
const expected = ({ reader }) => ({ name: null, ...reader, reports: [...reader.reports].sort(byText) })

for (const item of specs.cases) {
  test(`V100-01(b) ${item.title}（${item.id}）`, () => {
    assert.deepEqual(summarize(loadPlugin(join(directory, item.id))), expected(item))
  })
}

test('V100-01(b) 検体の一覧と置き場が一致し、設計書 9.1 節の全ての行と、9.2 節にあるこの試験の全ての入力がある', () => {
  const ids = specs.cases.map(item => item.id)
  assert.equal(new Set(ids).size, ids.length)
  assert.deepEqual(readdirSync(directory).filter(name => name !== 'cases.json').sort(), [...ids].sort())
  for (const row of Object.keys(specs.rows)) assert.ok(specs.cases.some(item => item.row === row), row)
  for (const input of Object.keys(specs.inputs)) assert.ok(specs.cases.some(item => item.input === input), input)
  for (const { id, row, input, author, basis } of specs.cases) {
    assert.ok(row === undefined || Object.hasOwn(specs.rows, row), id)
    assert.ok(input === undefined || Object.hasOwn(specs.inputs, input), id)
    assert.ok(author.conforms ? author.violation === undefined : ['standard', 'release'].includes(author.violation), id)
    assert.ok(basis, id)
  }
})

test('V100-01(b) リリース条件だけに合わない検体では、誤りを報告しない', () => {
  // sse だけは、対応しない方式として warning で報告する。誤りではない（本文 11.3 の 4）。
  for (const { id } of specs.cases.filter(item => item.author.violation === 'release')) {
    assert.deepEqual(loadPlugin(join(directory, id)).reports.filter(report => report.level === 'error'), [], id)
  }
})

test('V100-01(b) ネットワークと子プロセスを塞いでも、全ての検体を同じ結果で読める', () => {
  const { status, stdout, stderr } = spawnSync(process.execPath, [join(import.meta.dirname, 'offline.mjs'), join(import.meta.dirname, 'reader.mjs'), ...specs.cases.map(item => join(directory, item.id))], { encoding: 'utf8', maxBuffer: 64 * 1024 * 1024 })
  assert.equal(status, 0, stderr)
  const { results, attempts, control } = JSON.parse(stdout)
  assert.deepEqual(attempts, [])
  assert.deepEqual(control, ['global.fetch', 'http.request', 'dns.lookup', 'Socket.connect', 'child_process.spawn'], '塞いだ出口が記録されていない')
  assert.deepEqual(results.map(summarize), specs.cases.map(expected))
})

test('V100-01(b) 名前の境界と文字', async t => {
  const valid = ['a', '7', 'a'.repeat(64), 'my-plugin', 'acme.tools', 'lint3r', 'a.-b', 'a-.b', '3d']
  const invalid = ['', 'a'.repeat(65), 'My-Plugin', '-start', 'end-', '.start', 'end.', 'has--double', 'too..many', 'a---b', 'a_b', 'a b', 'a/b', 'é', '日本', 'a\n', 'ａ']
  for (const name of valid) await t.test(JSON.stringify(name), t => {
    assert.deepEqual(summarize(loadPlugin(temporaryPackage(t, { 'plugin.json': manifest({ name }) }))).reports, [])
  })
  for (const name of invalid) await t.test(JSON.stringify(name), t => {
    const plugin = loadPlugin(temporaryPackage(t, { 'plugin.json': manifest({ name }), 'skills/inspect/SKILL.md': skill('inspect') }))
    assert.deepEqual([plugin.ok, plugin.skills, plugin.reports.map(item => item.code)], [false, [], ['manifest-name-invalid']])
  })
})

test('V100-01(b) 既知の項目の型が違えば、値が null でも拒否し、違反を全て報告する', t => {
  const wrong = { version: null, description: 1, author: 'Example', homepage: {}, repository: [], license: true, keywords: 'a', extensions: { 'com.example/x': 1, 'com.example.y': {} } }
  const plugin = loadPlugin(temporaryPackage(t, { 'plugin.json': manifest(wrong), 'skills/inspect/SKILL.md': skill('inspect'), 'mcp.json': mcp({}) }))
  assert.equal(plugin.ok, false)
  assert.deepEqual([plugin.manifest, plugin.skills, plugin.mcp], [null, [], { enabled: false, servers: [] }])
  assert.deepEqual(plugin.reports.map(item => [item.code, item.where]).sort(byText), Object.keys(wrong).map(field => ['manifest-field-invalid', 'plugin.json#/' + field + (field === 'extensions' ? '/com.example~1x' : '')]).sort(byText))
  const author = loadPlugin(temporaryPackage(t, { 'plugin.json': manifest({ author: { name: 1, email: null, url: 'x', 'a/b': 'x' } }) }))
  assert.deepEqual(author.reports.map(item => item.where), ['plugin.json#/author/name', 'plugin.json#/author/email', 'plugin.json#/author/a~1b'])
})

test('V100-01(b) $schema は完全な一致だけを認める', async t => {
  const canonical = manifest().$schema
  const unsupported = ['https://agent-plugins.org/schemas/1.0/plugin.schema.json', canonical.replace('https:', 'http:'), canonical + '#', canonical.toUpperCase(), canonical.replace('plugin.schema', 'mcp.schema')]
  for (const [value, code] of [...unsupported.map(item => [item, 'manifest-unsupported-version']), ['', 'manifest-required-field'], [1, 'manifest-required-field'], [null, 'manifest-required-field']]) {
    await t.test(JSON.stringify(value), t => {
      const plugin = loadPlugin(temporaryPackage(t, { 'plugin.json': manifest({ $schema: value }) }))
      assert.deepEqual([plugin.ok, plugin.reports.map(item => item.code)], [false, [code]])
    })
  }
})

test('V100-01(b) 知らない項目の名前が特別でも、報告して無視するだけにする', t => {
  const root = temporary(t)
  writeFileSync(join(root, 'plugin.json'), JSON.stringify(manifest()).replace('{', '{"__proto__":{"name":"other"},"a/b~c":1,"constructor":2,'))
  const plugin = loadPlugin(root)
  assert.deepEqual([plugin.ok, plugin.name], [true, 'specimen'])
  assert.deepEqual(plugin.reports.map(item => [item.level, item.code, item.where]), [['warning', 'manifest-unknown-field', 'plugin.json#/__proto__'], ['warning', 'manifest-unknown-field', 'plugin.json#/a~1b~0c'], ['warning', 'manifest-unknown-field', 'plugin.json#/constructor']])
  assert.deepEqual(Object.keys(plugin.manifest), ['$schema', 'name'])
})

test('V100-01(b) manifest の置き方と文字コード', async t => {
  const text = JSON.stringify(manifest())
  const cases = {
    'BOM 付き': [{ 'plugin.json': '\ufeff' + text }, 'manifest-not-json'],
    'UTF-8 でない': [{ 'plugin.json': Buffer.from(text.replace('specimen', 'sp\xe9cimen'), 'latin1') }, 'manifest-not-json'],
    '空のファイル': [{ 'plugin.json': '' }, 'manifest-not-json'],
    '最上位が null': [{ 'plugin.json': 'null' }, 'manifest-not-object'],
    '別の置き場だけにある': [{ '.claude-plugin/plugin.json': text, '.codex-plugin/plugin.json': text }, 'manifest-missing'],
    '大小文字の違う名前': [{ 'Plugin.json': text }, 'manifest-missing'],
    'ディレクトリ': [{ 'plugin.json/note.txt': '' }, 'manifest-not-file']
  }
  for (const [title, [files, code]] of Object.entries(cases)) await t.test(title, t => {
    const plugin = loadPlugin(place(temporary(t), { ...files, 'skills/inspect/SKILL.md': skill('inspect') }))
    assert.deepEqual([plugin.ok, plugin.skills, plugin.reports.map(item => [item.level, item.code, item.where])], [false, [], [['error', code, 'plugin.json']]])
  })
  await t.test('指定した場所がディレクトリでない', t => {
    const root = temporaryPackage(t, {})
    for (const path of [join(root, 'plugin.json'), join(root, 'nothing')]) assert.deepEqual(loadPlugin(path).reports.map(item => [item.level, item.code, item.where]), [['error', 'plugin-not-directory', '.']])
  })
})

test('V100-01(b) 実装していない名前空間は、値の中身を見ずに無視する', t => {
  const extensions = { 'com.example.client': { $schema: 1, name: null, nested: [[]] }, 'not a domain': {}, '': {} }
  const plugin = loadPlugin(temporaryPackage(t, { 'plugin.json': manifest({ extensions }), 'skills/inspect/SKILL.md': skill('inspect') }))
  assert.deepEqual([plugin.ok, plugin.reports, plugin.skills.length], [true, [], 1])
})

test('V100-01(b) mcp.json の外枠の違反は、MCP だけを無効にする', async t => {
  const canonical = mcp({}).$schema
  const cases = {
    'BOM 付き': ['\ufeff' + JSON.stringify(mcp({})), [['mcp-not-json', 'mcp.json']]],
    '配列': [[], [['mcp-not-object', 'mcp.json']]],
    '文字列': ['"mcpServers"', [['mcp-not-object', 'mcp.json']]],
    '$schema が無い': [{ mcpServers: {} }, [['mcp-required-field', 'mcp.json#/$schema']]],
    '$schema が空': [mcp({}, { $schema: '' }), [['mcp-required-field', 'mcp.json#/$schema']]],
    '$schema が manifest 用': [mcp({}, { $schema: manifest().$schema }), [['mcp-unsupported-version', 'mcp.json#/$schema']]],
    '$schema の版が違う': [mcp({}, { $schema: canonical.replace('1.0.0', '2.0.0') }), [['mcp-version-mismatch', 'mcp.json#/$schema']]],
    'mcpServers が配列': [mcp([]), [['mcp-required-field', 'mcp.json#/mcpServers']]],
    'mcpServers が null': [mcp(null), [['mcp-required-field', 'mcp.json#/mcpServers']]],
    '違反が 2 つ': [{ $schema: canonical, servers: {} }, [['mcp-required-field', 'mcp.json#/mcpServers'], ['mcp-unknown-field', 'mcp.json#/servers']]]
  }
  for (const [title, [content, reports]] of Object.entries(cases)) await t.test(title, t => {
    const plugin = loadPlugin(temporaryPackage(t, { 'skills/inspect/SKILL.md': skill('inspect'), 'mcp.json': content }))
    assert.deepEqual([plugin.ok, plugin.skills.length, plugin.mcp], [true, 1, { enabled: false, servers: [] }])
    assert.deepEqual(plugin.reports.map(item => [item.level, item.code, item.where]), reports.map(item => ['error', ...item]))
  })
  await t.test('別の置き場の設定は読まない', t => {
    const plugin = loadPlugin(temporaryPackage(t, { '.mcp.json': mcp({ good: { type: 'stdio', command: 'node' } }), 'config/mcp.json': mcp({}) }))
    assert.deepEqual([plugin.mcp, plugin.reports], [{ enabled: false, servers: [] }, []])
  })
})

test('V100-01(b) サーバー定義の違反を、場所つきで全て報告し、そのサーバーだけを除く', async t => {
  const stdio = { type: 'stdio', command: 'node' }
  const remote = { type: 'streamable-http', url: 'https://mcp.example.com' }
  const definitions = {
    'null': [null, [['server-not-object', '']]],
    '配列': [[stdio], [['server-not-object', '']]],
    '文字列': ['node', [['server-not-object', '']]],
    'type が無い': [{ command: 'node' }, [['server-type-invalid', '/type']]],
    'type が配列': [{ ...stdio, type: ['stdio'] }, [['server-type-invalid', '/type']]],
    'type がオブジェクトの既定の名前': [{ ...stdio, type: 'constructor' }, [['server-type-invalid', '/type']]],
    'command が無い': [{ type: 'stdio' }, [['server-required-field', '/command']]],
    'command が配列': [{ ...stdio, command: ['node'] }, [['server-required-field', '/command']]],
    'command が範囲外': [{ ...stdio, command: './../node' }, [['server-command-outside-root', '/command']]],
    'url が無い': [{ type: 'sse' }, [['server-required-field', '/url']]],
    'url が null': [{ ...remote, url: null }, [['server-required-field', '/url']]],
    'args が文字列': [{ ...stdio, args: '--version' }, [['server-field-invalid', '/args']]],
    'args に文字列でない要素': [{ ...stdio, args: ['a', 1, null] }, [['server-field-invalid', '/args/1'], ['server-field-invalid', '/args/2']]],
    'env が配列': [{ ...stdio, env: ['A=1'] }, [['server-field-invalid', '/env']]],
    'env が null': [{ ...stdio, env: null }, [['server-field-invalid', '/env']]],
    'env の値が数値と null': [{ ...stdio, env: { A: 1, B: null, 'C/D~': true } }, [['server-field-invalid', '/env/A'], ['server-field-invalid', '/env/B'], ['server-field-invalid', '/env/C~1D~0']]],
    'cwd が null': [{ ...stdio, cwd: null }, [['server-field-invalid', '/cwd']]],
    'headers が配列': [{ ...remote, headers: ['X-A'] }, [['server-field-invalid', '/headers']]],
    'headers が null': [{ ...remote, headers: null }, [['server-field-invalid', '/headers']]],
    'ヘッダーの値が数値': [{ ...remote, headers: { 'X-A': 1 } }, [['server-field-invalid', '/headers/X-A']]],
    'stdio に headers': [{ ...stdio, headers: 1 }, [['server-unknown-field', '/headers']]],
    'HTTP に stdio の項目': [{ ...remote, args: ['a'], env: 1, cwd: '..' }, [['server-unknown-field', '/args'], ['server-unknown-field', '/env'], ['server-unknown-field', '/cwd']]],
    '違反が 3 つ': [{ ...stdio, command: '', timeout: 1, cwd: 'x' }, [['server-unknown-field', '/timeout'], ['server-required-field', '/command'], ['server-cwd-invalid', '/cwd']]]
  }
  for (const [title, [definition, problems]] of Object.entries(definitions)) await t.test(title, t => {
    const plugin = loadPlugin(temporaryPackage(t, { 'mcp.json': mcp({ 'a/b~c': definition, good: stdio }) }))
    assert.deepEqual(plugin.reports.map(item => [item.level, item.code, item.where]), problems.map(([code, pointer]) => ['error', code, 'mcp.json#/mcpServers/a~1b~0c' + pointer]))
    assert.deepEqual(plugin.mcp.servers, [{ name: 'a/b~c', ok: false, config: null, code: problems[0][0] }, { name: 'good', ok: true, config: stdio, code: null }])
    assert.ok(plugin.reports.every(item => item.message))
  })
})

test('V100-01(b) 読んだ manifest には、規格の項目だけが元の値のまま残る', () => {
  const source = id => JSON.parse(readFileSync(join(directory, id, 'plugin.json'), 'utf8'))
  for (const id of ['valid-full', 'valid-extension']) assert.deepEqual(loadPlugin(join(directory, id)).manifest, source(id), id)
  for (const [id, field] of [['manifest-display-name', 'displayName'], ['manifest-extensions-array', 'extensions']]) {
    const { [field]: _, ...rest } = source(id)
    assert.deepEqual(loadPlugin(join(directory, id)).manifest, rest, id)
  }
})

test('V100-01(b) 空の skills/ は誤りでない', t => {
  const root = temporaryPackage(t, {})
  mkdirSync(join(root, 'skills'))
  const plugin = loadPlugin(root)
  assert.deepEqual([plugin.ok, plugin.skills, plugin.reports], [true, [], []])
})
