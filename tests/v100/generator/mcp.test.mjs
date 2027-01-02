// V100-06(a) Claude Code 向けの MCP の変換（設計書 5.3 節の表の全ての行）と、MCP の選択。期待する形は、表から手で書いたもの。
import assert from 'node:assert/strict'
import { describe, test } from 'node:test'
import { adapter, core, output, sourceRepository, targetsFile } from '../support/example.mjs'
import { allTargets, assertPassed, assertRejected, cli, cloned, editJson, has, readJson, readText, remove, write } from '../support/repo.mjs'

const plan = root => cli(root, ['plan', '--name', 'example'])
const build = root => cli(root, ['build', '--name', 'example', '--apply'])
const source = t => cloned(t, 'source', sourceRepository)
const mcp = `${core()}/mcp.json`
const schema = 'https://agent-plugins.org/schemas/1.0.0/mcp.schema.json'
const stdio = { type: 'stdio', command: 'node', args: ['${PLUGIN_ROOT}/scripts/serve.mjs'] }

// 定義を入れ替え、出す配布先を選ぶ。ほかの配布先では未対応にする。
function define(root, servers, chosen = allTargets) {
  write(root, mcp, { $schema: schema, mcpServers: servers })
  const ids = Object.keys(servers).map(id => `mcp:${id}`)
  editJson(root, targetsFile(), data => {
    data.mcpServers = Object.keys(servers)
    for (const [target, entry] of Object.entries(data.targets)) {
      entry.required = entry.required.filter(id => !id.startsWith('mcp:'))
      if (chosen.includes(target)) entry.required.push(...ids)
      else entry.unsupported = { ...entry.unsupported, ...Object.fromEntries(ids.map(id => [id, '試験のため'])) }
    }
  })
}
const claude = root => readJson(root, `${output('claude-code')}/.mcp.json`).mcpServers
const mapped = { PLUGIN_ROOT: '${CLAUDE_PLUGIN_ROOT}', PLUGIN_DATA: '${CLAUDE_PLUGIN_DATA}' }

describe('V100-06(a) Claude Code 向けの MCP の変換', { concurrency: 6 }, () => {
  test('V100-06(a) stdio はそのまま、2 変数は置き換え、実装が読む環境変数を足し、既定の cwd は省く', async t => {
    const root = await source(t)
    define(root, {
      full: { ...stdio, args: ['${PLUGIN_ROOT}/scripts/serve.mjs', '--paths=${PLUGIN_ROOT}/a:${PLUGIN_DATA}/b:${PLUGIN_ROOT}/c', '$PLUGIN_ROOT', 'PLUGIN_DATA'], cwd: '${PLUGIN_ROOT}', env: { INSPECTOR_DATA: '${PLUGIN_DATA}/inspector' } },
      bare: { type: 'stdio', command: 'node' }
    })
    assertPassed(await build(root))
    assert.deepEqual(claude(root), {
      full: {
        type: 'stdio', command: 'node',
        args: ['${CLAUDE_PLUGIN_ROOT}/scripts/serve.mjs', '--paths=${CLAUDE_PLUGIN_ROOT}/a:${CLAUDE_PLUGIN_DATA}/b:${CLAUDE_PLUGIN_ROOT}/c', '$PLUGIN_ROOT', 'PLUGIN_DATA'],
        env: { INSPECTOR_DATA: '${CLAUDE_PLUGIN_DATA}/inspector', ...mapped }
      },
      bare: { type: 'stdio', command: 'node', env: mapped }
    })
    for (const target of ['portable', 'codex', 'copilot']) assert.deepEqual(readJson(root, `${output(target)}/mcp.json`), readJson(root, mcp), `${target} は標準の定義のまま`)
  })

  test('V100-06(a) streamable-http は http と書く', async t => {
    const root = await source(t)
    define(root, { remote: { type: 'streamable-http', url: 'https://example.com/mcp', headers: { 'X-Team': 'inspection' } }, plain: { type: 'streamable-http', url: 'https://example.com/plain' } })
    assertPassed(await build(root))
    assert.deepEqual(claude(root), { remote: { type: 'http', url: 'https://example.com/mcp', headers: { 'X-Team': 'inspection' } }, plain: { type: 'http', url: 'https://example.com/plain' } })
    assert.equal(readJson(root, `${output('codex')}/mcp.json`).mcpServers.remote.type, 'streamable-http')
  })

  for (const [title, definition, code] of [
    ['./ で始まる command', { type: 'stdio', command: './scripts/serve' }, 'MCP_COMMAND'],
    ['sse', { type: 'sse', url: 'https://example.com/sse' }, 'MCP_SSE']
  ]) {
    test(`V100-06(a) ${title} は、全ての対象で生成エラー`, async t => {
      for (const target of allTargets) {
        const root = await source(t)
        define(root, { probe: definition }, [target])
        assertRejected(await plan(root), code, { where: 'mcp.json', message: `${target} だけに出す` })
      }
    })
  }

  for (const cwd of ['./', './scripts', '${PLUGIN_ROOT}/scripts', '${PLUGIN_DATA}', '${PLUGIN_DATA}/work']) {
    test(`V100-06(a) 既定と違う cwd（${cwd}）は、Claude Code 版では生成エラー`, async t => {
      const root = await source(t)
      define(root, { probe: { ...stdio, cwd } })
      assertRejected(await plan(root), 'MCP_CLAUDE_CWD', { where: 'mcp.json' })
      define(root, { probe: { ...stdio, cwd } }, ['portable', 'codex', 'copilot'])
      assertPassed(await build(root), '標準の配布先だけなら使える')
      assert.equal(readJson(root, `${output('portable')}/mcp.json`).mcpServers.probe.cwd, cwd)
    })
  }

  for (const [title, definition] of [
    ['引数', { ...stdio, args: ['${HOME}/work'] }], ['既定値つきの引数', { ...stdio, args: ['${LEVEL:-info}'] }], ['2 変数と並んだ値', { ...stdio, args: ['${PLUGIN_ROOT}/${NAME}'] }],
    ['環境変数の値', { ...stdio, env: { TOKEN: '${API_TOKEN}' } }], ['ヘッダーの値', { type: 'streamable-http', url: 'https://example.com/mcp', headers: { 'X-Team': '${TEAM}' } }], ['URL', { type: 'streamable-http', url: 'https://example.com/${TEAM}/mcp' }]
  ]) {
    test(`V100-06(a) 2 変数以外の \${…} を含む${title}は、Claude Code 版では生成エラー、標準では文字列のまま`, async t => {
      const root = await source(t)
      define(root, { probe: definition })
      assertRejected(await plan(root), 'MCP_CLAUDE_VARIABLE', { where: 'mcp.json' })
      define(root, { probe: definition }, ['portable', 'codex'])
      assertPassed(await build(root), '標準の配布先だけなら使える')
      assert.deepEqual(readJson(root, `${output('codex')}/mcp.json`).mcpServers.probe, definition)
    })
  }

  test('V100-06(a) MCP を出さない対象に mcp.json を作らず、選んだサーバーだけを出す', async t => {
    const root = await source(t)
    define(root, { first: stdio, second: { type: 'stdio', command: 'node', args: ['${PLUGIN_ROOT}/scripts/lib/checks.mjs'] } }, ['portable', 'claude-code'])
    editJson(root, targetsFile(), data => {
      data.targets['claude-code'].required = data.targets['claude-code'].required.filter(id => id !== 'mcp:second')
      data.targets['claude-code'].unsupported = { 'mcp:second': '試験のため' }
    })
    assertPassed(await build(root))
    assert.deepEqual(Object.keys(claude(root)), ['first'])
    assert.deepEqual(Object.keys(readJson(root, `${output('portable')}/mcp.json`).mcpServers), ['first', 'second'])
    for (const target of ['codex', 'copilot']) assert.ok(!has(root, `${output(target)}/mcp.json`), target)
  })

  test('V100-06(a) 必須の MCP サーバーの実装（同梱のスクリプト）が、全ての配布物から欠けている', async t => {
    // 必須機能に必要なファイルの欠落は生成エラー（1.3 節）。全配布版で同じ実装が欠落した場合も検出する（8.2 節）。
    const root = await source(t)
    remove(root, `${core()}/scripts/serve.mjs`)
    const result = await plan(root)
    assertRejected(result, null, { message: 'mcp.json が ${PLUGIN_ROOT}/scripts/serve.mjs を指しているのに、ファイルが無い' })
  })
})

// 守り（guard）を足す。Claude Code と Codex に出し、標準版と Copilot CLI では未対応にする。
function guard(root, markers = 'always') {
  write(root, `${core()}/scripts/hooks/edit-guard.mjs`, "export const run = () => ({ status: 'allow' })\n")
  editJson(root, `${core()}/features.json`, data => { data.features['edit-guard'] = { kind: 'guard', summary: '決めた場所の外への編集を止める', module: 'scripts/hooks/edit-guard.mjs', shared: ['launch'], ...(markers && { markers }) } })
  for (const [target, matcher] of [['claude-code', 'Edit|Write'], ['codex', 'apply_patch']]) editJson(root, `${adapter(target)}/hooks.json`, data => { data.features['edit-guard'] = { PreToolUse: [{ matcher, hooks: [{ type: 'command', timeout: 15 }] }] } })
  editJson(root, targetsFile(), data => {
    data.features.push('edit-guard')
    for (const target of ['claude-code', 'codex']) data.targets[target].required.push('hook:edit-guard')
    for (const target of ['portable', 'copilot']) data.targets[target].unsupported = { ...data.targets[target].unsupported, 'hook:edit-guard': '拒否を保証できない' }
  })
}
const tell = (root, target) => write(root, `${adapter(target)}/host.md`, '# ホスト別の補足\n\n守りの `edit-guard` は、この配布先では動かない。保護が無いので、決めた場所の外への編集は止まらない。\n')

describe('V100-08(a) 守りを出さない配布先の補足', { concurrency: 6 }, () => {
  test('V100-08(a) 保護が無いことを references/host.md に書いていなければ不合格、書いてあれば合格', async t => {
    const root = await source(t)
    guard(root)
    const silent = await plan(root)
    for (const target of ['portable', 'copilot']) assertRejected(silent, 'HOST_NOTES', { where: `${target}/example/references/host.md` })
    assert.ok(!silent.errors.some(item => item.code === 'HOST_NOTES' && /codex|claude-code/.test(item.where)), '守りを出す配布先には求めない')
    tell(root, 'portable')
    const half = await plan(root)
    assertRejected(half, 'HOST_NOTES', { where: 'copilot/example/references/host.md' })
    assert.ok(!half.errors.some(item => item.where.includes('portable')))
    tell(root, 'copilot')
    assertPassed(await build(root))
    // 使えない機能は、配布先ごとの README にも出る（5.2 節）。
    for (const target of ['portable', 'copilot']) assert.match(readText(root, `${output(target)}/README.md`), /edit-guard.*拒否を保証できない/, target)
    for (const target of ['codex', 'claude-code']) assert.doesNotMatch(readText(root, `${output(target)}/README.md`), /edit-guard/, target)
  })

  test('V100-08(a) 補足のファイルそのものが無い場合も不合格', async t => {
    const root = await source(t)
    guard(root)
    tell(root, 'portable')
    tell(root, 'copilot')
    remove(root, `${adapter('copilot')}/host.md`)
    assertRejected(await plan(root), 'HOST_NOTES', { where: 'copilot/example/references/host.md' })
  })

  test('V100-08(a) 守りの登録は、失敗のときに止める指定を持ち、目印は、登録の行でなく、ランチャーの読む一覧に書く', async t => {
    const root = await source(t)
    guard(root, { PreToolUse: ['sessions/active-*.json'] })
    tell(root, 'portable')
    tell(root, 'copilot')
    assertPassed(await build(root))
    for (const [target, path] of [['claude-code', 'hooks/hooks.json'], ['codex', 'com.openai/hooks/hooks.json']]) {
      const items = readJson(root, `${output(target)}/${path}`).hooks.PreToolUse.flatMap(group => group.hooks)
      const found = items.filter(item => / edit-guard\b/.test(item.command))
      assert.equal(found.length, 1, target)
      assert.equal(found[0].onFailure, 'block', target)
      assert.match(found[0].command, /launch\.sh" guard "[^"]+run\.mjs" edit-guard PreToolUse$/, target)
      assert.doesNotMatch(readText(root, `${output(target)}/${path}`), /sessions|\.local/, '止めた文と一緒にモデルへ届く行に、記録の置き場所を書かない')
      assert.equal(readText(root, `${output(target)}/${path.replace('hooks.json', 'launch.txt')}`), 'plugin example\nmarker edit-guard PreToolUse .agent/.local/plugins/example/sessions/active-*.json\nend\n', target)
      assert.equal(items.find(item => / edit-advice\b/.test(item.command)).onFailure, 'continue', target)
    }
  })

  test('V100-08(a) 守りに目印の宣言が無い、Copilot CLI と標準版に守りを出す、は生成エラー', async t => {
    const bare = await source(t)
    guard(bare, null)
    assertRejected(await plan(bare), 'FEATURES_SCHEMA')
    for (const target of ['copilot', 'portable']) {
      const root = await source(t)
      guard(root)
      for (const item of ['portable', 'copilot']) tell(root, item)
      editJson(root, targetsFile(), data => {
        delete data.targets[target].unsupported['hook:edit-guard']
        data.targets[target].required.push('hook:edit-guard')
      })
      const result = await plan(root)
      assert.equal(result.code, 1, target)
    }
  })
})
