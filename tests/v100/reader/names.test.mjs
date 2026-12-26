import assert from 'node:assert/strict'
import { join } from 'node:path'
import test from 'node:test'
import { checkToolNames, connectStdio, loadPlugin } from './reader.mjs'
import { bundled, bundleServer, defer, manifest, mcp, temporary, temporaryPackage } from './support.mjs'

const brief = problems => problems.map(item => [item.host, item.code, item.tools])
const check = (names, plugin = 'example', server = 'local-inspector') => brief(checkToolNames(names.map(name => ({ name })), { plugin, server }))
const long = length => 'n'.repeat(length)

// サーバーを動かして tools/list を呼び、得た名前を検査する。設計書 9.1 節の (b) の手順。
test('V100-17(b) サーバーを動かして得たツール名を検査し、ホスト名つきで報告する', async t => {
  const groups = {
    good: [['inspect_tree', 'export.all', 'get-user'], []],
    long: [[long(129)], [['all', 'tool-name-invalid'], ['claude-code', 'tool-name-too-long'], ['copilot', 'tool-name-too-long'], ['codex', 'tool-name-too-long']]],
    dot: [['a.b', 'a_b'], [['claude-code', 'tool-name-collision'], ['codex', 'tool-name-collision']]],
    hyphen: [['a-b', 'a_b'], [['codex', 'tool-name-collision']]]
  }
  const root = temporaryPackage(t, { 'plugin.json': manifest({ name: 'example' }), 'mcp.json': mcp(Object.fromEntries(Object.entries(groups).map(([name, [tools]]) => [name, bundled('names', JSON.stringify(tools))]))) })
  bundleServer(root)
  const plugin = loadPlugin(root)
  for (const [server, [names, expected]] of Object.entries(groups)) {
    const client = await connectStdio(plugin, server, { dataDirectory: join(temporary(t), 'data') })
    defer(t, () => client.close())
    const list = await client.listTools()
    assert.deepEqual([list.kind, list.result.tools.map(tool => tool.name)], ['success', names])
    const problems = checkToolNames(list.result.tools, { plugin: plugin.name, server })
    assert.deepEqual(problems.map(item => [item.host, item.code]), expected, server)
    for (const problem of problems) assert.ok(problem.message && problem.tools.length)
  }
})

test('V100-17(b) 名前は 1〜128 文字の英数字と _・-・. に限る', () => {
  const invalid = name => check([name], 'p', 's').filter(([host]) => host === 'all')
  for (const name of ['a', 'getUser', 'DATA_EXPORT_v2', 'admin.tools.list', '-', '1', long(128)]) assert.deepEqual(invalid(name), [], name)
  for (const name of ['', 'a b', 'a,b', 'a/b', 'a:b', '検査', 'é', 'a\n', long(129)]) assert.deepEqual(invalid(name), [['all', 'tool-name-invalid', [name]]], JSON.stringify(name))
  assert.deepEqual(check(['same', 'other', 'same']), [['all', 'tool-name-duplicate', ['same']]])
})

test('V100-17(b) 置き換えた後の衝突は、ホストごとに違う', () => {
  assert.deepEqual(check(['a.b', 'a_b']), [['claude-code', 'tool-name-collision', ['a.b', 'a_b']], ['codex', 'tool-name-collision', ['a.b', 'a_b']]])
  assert.deepEqual(check(['a-b', 'a_b']), [['codex', 'tool-name-collision', ['a-b', 'a_b']]])
  assert.deepEqual(check(['a.b', 'a-b']), [['copilot', 'tool-name-collision', ['a.b', 'a-b']], ['codex', 'tool-name-collision', ['a.b', 'a-b']]])
  assert.deepEqual(check(['a.b', 'a-b', 'a_b']).at(-1), ['codex', 'tool-name-collision', ['a.b', 'a-b', 'a_b']])
  assert.deepEqual(check(['ab', 'AB']), [], '大小文字は区別する')
})

test('V100-17(b) 長さの上限は、ホストが付ける名前を合わせて数える', async t => {
  // 接頭辞の長さは手で数えた。
  //   Claude Code  mcp__plugin_example_local-inspector__ = 37 文字、上限 128
  //   Copilot CLI  local-inspector-                      = 16 文字、上限 64
  //   Codex        mcp__local-inspector__                = 22 文字、上限 128
  const reached = length => check([long(length)]).map(([host]) => host)
  await t.test('Copilot CLI: 合わせて 64 文字は収まり、65 文字は超える', () => {
    assert.deepEqual(reached(48), [])
    assert.deepEqual(reached(49), ['copilot'])
  })
  await t.test('Claude Code: ツール名は 128 文字以内でも、合わせて 128 文字を超える', () => {
    assert.deepEqual(reached(91), ['copilot'])
    assert.deepEqual(reached(92), ['claude-code', 'copilot'])
  })
  await t.test('Codex: 合わせて 128 文字を超えると、切り詰められる', () => {
    assert.deepEqual(reached(106), ['claude-code', 'copilot'])
    assert.deepEqual(reached(107), ['claude-code', 'copilot', 'codex'])
  })
  await t.test('プラグイン名とサーバー名の記号も置き換わるが、長さは変わらない', () => {
    // mcp__plugin_acme.tools_my server__ = 34 文字
    assert.deepEqual(check([long(94)], 'acme.tools', 'my server').map(([host]) => host), ['copilot'])
    assert.deepEqual(check([long(95)], 'acme.tools', 'my server').map(([host]) => host), ['claude-code', 'copilot'])
  })
})
