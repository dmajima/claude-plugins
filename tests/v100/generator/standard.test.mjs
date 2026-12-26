// V100-01(a) 標準形式。期待値は、設計書 2.2 節・4.1〜4.3 節・9.1 節の表の「作者側 (a)」から決める。
// 規格の違反（区分 standard）と、このマーケットプレイスのリリース条件（区分 release）を取り違えないことも見る。
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { conform, manifestProblems } from '../support/oracle.mjs'
import { adapter, builtRepository, core, output, placeExample, sourceRepository, targetsFile } from '../support/example.mjs'
import { allTargets, assertPassed, assertRejected, categoriesOf, cli, cloned, editJson, explain, filesUnder, native, readJson, remove, sha256, write } from '../support/repo.mjs'

const schemaFolder = join(native, 'schemas/agent-plugins-1.0.0')
const official = name => JSON.parse(readFileSync(join(schemaFolder, name), 'utf8'))
const pluginUri = 'https://agent-plugins.org/schemas/1.0.0/plugin.schema.json'
const mcpUri = 'https://agent-plugins.org/schemas/1.0.0/mcp.schema.json'
const manifest = `${core()}/plugin.json`
const mcp = `${core()}/mcp.json`
const plan = (root, name = 'example') => cli(root, ['plan', '--name', name])
const standards = ['portable', 'codex', 'copilot']

describe('V100-01(a) 正常例', { concurrency: 6 }, () => {
  test('V100-01(a) 固定した公式 Schema は、設計書のコミットのもので、記録した要約値と一致する', () => {
    const source = official('SOURCE.json')
    assert.equal(source.commit, '3d00b03add3144cf21697ece5b233cb2af41d886')
    for (const name of ['plugin.schema.json', 'mcp.schema.json']) assert.equal(sha256(readFileSync(join(schemaFolder, name))), source.files[name].sha256, name)
  })

  test('V100-01(a) 3 つの標準形式の配布物は、公式 Schema と 2.2 節の表に適合する', async t => {
    const root = await cloned(t, 'built', builtRepository)
    assertPassed(await cli(root, ['validate', '--name', 'example']))
    for (const target of standards) {
      const value = readJson(root, `${output(target)}/plugin.json`)
      assert.deepEqual(conform(official('plugin.schema.json'), value), [], target)
      assert.deepEqual(manifestProblems(value), [], target)
      const servers = readJson(root, `${output(target)}/mcp.json`)
      assert.deepEqual(conform(official('mcp.schema.json'), servers), [], target)
      assert.deepEqual(Object.keys(servers).sort(), ['$schema', 'mcpServers'])
    }
  })

  test('V100-01(a) 任意の 8 項目のうち拡張を除く 7 項目を全て持つ manifest も合格し、配布物に残る', async t => {
    const root = await cloned(t, 'source', sourceRepository)
    const extra = { homepage: 'https://example.com/example', repository: 'https://example.com/example.git', author: { name: 'Example Publisher', email: 'publisher@example.com', url: 'https://example.com' }, keywords: [] }
    editJson(root, manifest, data => ({ ...data, ...extra }))
    assertPassed(await cli(root, ['build', '--name', 'example', '--apply']))
    for (const target of standards) {
      const value = readJson(root, `${output(target)}/plugin.json`)
      for (const [key, wanted] of Object.entries(extra)) assert.deepEqual(value[key], wanted, `${target} の ${key}`)
      assert.deepEqual(manifestProblems(value), [])
    }
  })

  test('V100-01(a) 64 文字の名前は合格する', async t => {
    const root = await cloned(t, 'source', sourceRepository)
    const name = 'a' + '-b'.repeat(31) + 'c'
    assert.equal(name.length, 64)
    placeExample(root, name)
    assertPassed(await plan(root, name))
  })

  test('V100-01(a) skills/ と mcp.json が無い（固定位置の欠落）のは正常', async t => {
    const root = await cloned(t, 'source', sourceRepository)
    for (const path of ['skills', 'mcp.json', 'features.json', 'agents']) remove(root, `${core()}/${path}`)
    for (const target of allTargets) for (const path of ['hooks.json', 'run.mjs', 'skills', 'agents', 'commands']) remove(root, `${adapter(target)}/${path}`)
    write(root, targetsFile(), { formatVersion: 1, name: 'example', skills: [], mcpServers: [], features: [], shared: [], dependencies: [], targets: Object.fromEntries(allTargets.map(target => [target, { required: [] }])) })
    assertPassed(await cli(root, ['build', '--name', 'example', '--apply']))
    for (const target of standards) assert.ok(!filesUnder(join(root, output(target))).some(path => path === 'mcp.json' || path.startsWith('skills/')), target)
  })
})

// 規格に合わない manifest。どれも、作者側では不適合（区分 standard）になる。
const excluded = { displayName: '検査', privacyPolicyUrl: 'https://example.com/p', termsOfServiceUrl: 'https://example.com/t', interface: {}, hooks: './hooks.json', skills: './skills/', mcpServers: {}, dependencies: [] }
const nonconforming = {
  ...Object.fromEntries(Object.entries(excluded).map(([key, value]) => [`標準に無い項目 ${key} の直書き`, data => ({ ...data, [key]: value })])),
  '$schema が v1.1.0': data => ({ ...data, $schema: 'https://agent-plugins.org/schemas/1.1.0/plugin.schema.json' }),
  '$schema の欠落': ({ $schema, ...data }) => data,
  'name の欠落': ({ name, ...data }) => data,
  'version が数値': data => ({ ...data, version: 1 }),
  'description が数値': data => ({ ...data, description: 1 }),
  'author が文字列': data => ({ ...data, author: 'Example Publisher' }),
  'author に許さない項目': data => ({ ...data, author: { name: 'Example Publisher', role: '作者' } }),
  'author.email が数値': data => ({ ...data, author: { name: 'Example Publisher', email: 1 } }),
  'keywords が文字列': data => ({ ...data, keywords: 'inspection' }),
  'keywords に数値が混ざる': data => ({ ...data, keywords: ['inspection', 1] }),
  'extensions が配列': data => ({ ...data, extensions: [] }),
  'extensions の値が object でない': data => ({ ...data, extensions: { 'com.example': 'text' } }),
  'extensions の名前空間が逆ドメイン名でない': data => ({ ...data, extensions: { 'not a namespace': {} } }),
  '65 文字の名前': data => ({ ...data, name: 'a'.repeat(65) }),
  '空の名前': data => ({ ...data, name: '' }),
  ...Object.fromEntries(['a--b', 'a..b', '-a', 'a-', '.a', 'a.', 'Example', 'ex_ample', 'ex ample', '例'].map(name => [`名前 ${name}`, data => ({ ...data, name })]))
}

describe('V100-01(a) 規格に合わない manifest は不適合', { concurrency: 6 }, () => {
  for (const [title, change] of Object.entries(nonconforming)) {
    test(`V100-01(a) ${title}`, async t => {
      const root = await cloned(t, 'source', sourceRepository)
      editJson(root, manifest, change)
      const result = await plan(root)
      assertRejected(result, 'MANIFEST_SCHEMA', { where: manifest })
      assert.ok(categoriesOf(result).includes('standard'), explain(result))
    })
  }
})

// 規格には合うが、このマーケットプレイスの条件に合わないもの。標準違反として報告しない（2.2 節）。
const unreleasable = {
  'version の欠落': ({ version, ...data }) => data,
  'description の欠落': ({ description, ...data }) => data,
  'author の欠落': ({ author, ...data }) => data,
  'author.name の欠落': data => ({ ...data, author: { email: 'publisher@example.com' } }),
  'license の欠落': ({ license, ...data }) => data,
  'version が数値 3 要素でない': data => ({ ...data, version: '1.0' }),
  'license が MIT でない': data => ({ ...data, license: 'Apache-2.0' })
}

describe('V100-01(a) リリース条件の不合格を、標準違反として報告しない', { concurrency: 6 }, () => {
  for (const [title, change] of Object.entries(unreleasable)) {
    test(`V100-01(a) ${title}`, async t => {
      const root = await cloned(t, 'source', sourceRepository)
      editJson(root, manifest, change)
      const result = await plan(root)
      assertRejected(result, ['RELEASE_FIELD', 'RELEASE_LICENSE'], { where: manifest })
      assert.ok(!categoriesOf(result).includes('standard'), explain(result))
    })
  }

  for (const name of ['acme.tools', '1st-plugin', 'con', 'com1']) {
    test(`V100-01(a) 規格では有効な名前 ${name} は、標準違反でなくリリース条件の不合格`, async t => {
      const root = await cloned(t, 'source', sourceRepository)
      editJson(root, manifest, data => ({ ...data, name }))
      const result = await plan(root)
      assertRejected(result, 'RELEASE_NAME', { where: manifest })
      assert.ok(!categoriesOf(result).includes('standard'), explain(result))
    })
  }

  test('V100-01(a) validate の判定でも、規格とリリース条件が別の区分になる', async t => {
    const root = await cloned(t, 'built', builtRepository)
    editJson(root, manifest, ({ license, ...data }) => data)
    const missing = await cli(root, ['validate', '--name', 'example'])
    assert.equal(missing.code, 1)
    assert.equal(missing.data.plugins[0].verdicts.standard, 'pass')
    assert.equal(missing.data.plugins[0].verdicts.release, 'fail')
    editJson(root, manifest, data => ({ ...data, license: 'MIT', displayName: '検査' }))
    const extra = await cli(root, ['validate', '--name', 'example'])
    assert.equal(extra.code, 1)
    assert.equal(extra.data.plugins[0].verdicts.standard, 'fail')
    assert.equal(extra.data.plugins[0].verdicts.release, 'pass')
  })

  test('V100-01(a) LICENSE の本文が MIT でない、出典台帳とライセンス本文の片方だけ、はリリース条件の不合格', async t => {
    const root = await cloned(t, 'source', sourceRepository)
    write(root, `${core()}/LICENSE`, 'All rights reserved.\n')
    write(root, `${core()}/THIRD_PARTY_NOTICES.md`, '# 出典台帳\n')
    const result = await plan(root)
    assertRejected(result, 'RELEASE_LICENSE')
    assertRejected(result, 'RELEASE_NOTICES')
    assert.deepEqual(categoriesOf(result), ['release'], explain(result))
  })

  test('V100-01(a) 第三者資料の出典台帳とライセンス本文は、全ての配布版に入る', async t => {
    const root = await cloned(t, 'source', sourceRepository)
    write(root, `${core()}/THIRD_PARTY_NOTICES.md`, '# 出典台帳\n\n- [本文](licenses/other.txt)\n')
    write(root, `${core()}/licenses/other.txt`, 'Other License\n')
    assertPassed(await cli(root, ['build', '--name', 'example', '--apply']))
    for (const target of allTargets) {
      const files = filesUnder(join(root, output(target)))
      for (const path of ['THIRD_PARTY_NOTICES.md', 'licenses/other.txt', 'LICENSE']) assert.ok(files.includes(path), `${target} の ${path}`)
    }
  })
})

const server = change => data => { data.mcpServers['local-inspector'] = change(data.mcpServers['local-inspector']) }
const remote = (url, headers) => server(() => ({ type: 'streamable-http', url, ...(headers && { headers }) }))
// Claude Code 版の変換（5.3 節）の規則と混ざらないように、Claude Code 版では、このサーバーを未対応にして見る。
const withoutClaude = root => editJson(root, targetsFile(), data => {
  data.targets['claude-code'] = { required: data.targets['claude-code'].required.filter(id => !id.startsWith('mcp:')), unsupported: { 'mcp:local-inspector': '試験のため' } }
})

const brokenServers = {
  'サーバー単位の拡張': ['MCP_SCHEMA', server(value => ({ ...value, extensions: { 'com.example': {} } }))],
  '他方式の項目の混在': ['MCP_SCHEMA', server(value => ({ ...value, url: 'https://example.com/mcp' }))],
  '必須の command の欠落': ['MCP_SCHEMA', server(({ command, ...value }) => value)],
  'type の欠落': ['MCP_SCHEMA', server(({ type, ...value }) => value)],
  '未知の type': ['MCP_SCHEMA', server(value => ({ ...value, type: 'websocket' }))],
  '予約名 PLUGIN_ROOT の定義': ['MCP_SCHEMA', server(value => ({ ...value, env: { PLUGIN_ROOT: '/tmp' } }))],
  '予約名 PLUGIN_DATA の定義': ['MCP_SCHEMA', server(value => ({ ...value, env: { PLUGIN_DATA: '/tmp' } }))],
  'トップレベルの余分な項目': ['MCP_SCHEMA', data => { data.inputs = [] }],
  '$schema が v1.1.0（manifest と版が違う）': ['MCP_SCHEMA', data => { data.$schema = 'https://agent-plugins.org/schemas/1.1.0/mcp.schema.json' }],
  '$schema の欠落': ['MCP_SCHEMA', data => { delete data.$schema }],
  'mcpServers の欠落': ['MCP_SCHEMA', data => { delete data.mcpServers }],
  '引数をつないだ command': ['MCP_SCHEMA', server(value => ({ ...value, command: 'node serve.mjs' }))],
  '変数を含む command': ['MCP_SCHEMA', server(value => ({ ...value, command: '${PLUGIN_ROOT}/serve' }))],
  '絶対パスの command': ['MCP_SCHEMA', server(value => ({ ...value, command: '/usr/bin/node' }))],
  '基準の外の cwd': ['MCP_SCHEMA', server(value => ({ ...value, cwd: '/tmp' }))],
  '親へたどる cwd': [null, server(value => ({ ...value, cwd: '${PLUGIN_ROOT}/../other' }))],
  'ループバックでない HTTP': ['MCP_URL', remote('http://example.com/mcp')],
  'localhost で始まるだけのホスト': ['MCP_URL', remote('http://localhost.example.com/mcp')],
  'ユーザー情報つきの URL': ['MCP_URL', remote('https://user:pass@example.com/mcp')],
  'フラグメントつきの URL': ['MCP_URL', remote('https://example.com/mcp#part')],
  '相対の URL': ['MCP_URL', remote('/mcp')],
  'HTTP でない URL': ['MCP_URL', remote('ftp://example.com/mcp')],
  '大小文字だけ違うヘッダーの重複': ['MCP_HEADERS', remote('https://example.com/mcp', { 'X-Team': 'a', 'x-team': 'b' })]
}

describe('V100-01(a) 規格に合わない MCP の定義は不適合', { concurrency: 6 }, () => {
  for (const [title, [code, change]] of Object.entries(brokenServers)) {
    test(`V100-01(a) ${title}`, async t => {
      const root = await cloned(t, 'source', sourceRepository)
      withoutClaude(root)
      editJson(root, mcp, change)
      const result = await plan(root)
      assertRejected(result, code, { where: 'mcp.json' })
      assert.ok(categoriesOf(result).includes('standard'), `規格の区分で報告する\n${explain(result)}`)
    })
  }

  test('V100-01(a) JSON として読めない mcp.json と plugin.json', async t => {
    const root = await cloned(t, 'source', sourceRepository)
    write(root, mcp, '{ "mcpServers": ')
    assertRejected(await plan(root), ['SOURCE_JSON', 'MCP_SCHEMA'], { where: 'mcp.json' })
    write(root, manifest, '{ "name": ')
    assertRejected(await plan(root), ['SOURCE_JSON', 'MANIFEST_SCHEMA'], { where: 'plugin.json' })
  })

  test('V100-01(a) 認めるリモートの URL は合格し、標準の形のまま出る', async t => {
    const root = await cloned(t, 'source', sourceRepository)
    const urls = ['https://example.com/mcp', 'http://localhost:3000/mcp', 'http://127.0.0.1:8080/mcp', 'http://[::1]:8080/mcp']
    write(root, mcp, { $schema: mcpUri, mcpServers: Object.fromEntries(urls.map((url, i) => [`remote-${i}`, { type: 'streamable-http', url, headers: { 'X-Team': 'inspection' } }])) })
    const ids = urls.map((_, i) => `remote-${i}`)
    editJson(root, targetsFile(), data => {
      data.mcpServers = ids
      for (const entry of Object.values(data.targets)) entry.required = [...entry.required.filter(id => !id.startsWith('mcp:')), ...ids.map(id => `mcp:${id}`)]
    })
    assertPassed(await cli(root, ['build', '--name', 'example', '--apply']))
    for (const target of standards) {
      const servers = readJson(root, `${output(target)}/mcp.json`)
      assert.deepEqual(servers.mcpServers['remote-1'], { type: 'streamable-http', url: urls[1], headers: { 'X-Team': 'inspection' } })
      assert.deepEqual(conform(official('mcp.schema.json'), servers), [])
    }
  })

  test('V100-01(a) skills が通常のファイル（固定位置の種類の不一致）は不適合', async t => {
    const root = await cloned(t, 'source', sourceRepository)
    remove(root, `${core()}/skills`)
    write(root, `${core()}/skills`, 'Skill の一覧\n')
    assertRejected(await plan(root), ['LAYOUT_ENTRY', 'SKILL_MISSING'], { where: 'skills' })
  })

  test('V100-01(a) 標準版に、拡張つきの正本から extensions が出ない', async t => {
    const root = await cloned(t, 'source', sourceRepository)
    editJson(root, manifest, data => ({ ...data, extensions: { 'com.example': { note: '未実装の名前空間' } } }))
    const result = await cli(root, ['build', '--name', 'example', '--apply'])
    // 名前空間と値の形は正しいので、規格の違反ではない。標準版に出すのは、混入として認めない（5 章の表）。
    assert.ok(!categoriesOf(result).includes('standard'), explain(result))
    if (result.code === 0) assert.equal(readJson(root, `${output('portable')}/plugin.json`).extensions, undefined)
  })
})

assert.equal(pluginUri, official('plugin.schema.json').$id)
