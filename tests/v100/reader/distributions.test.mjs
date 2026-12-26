// 生成した配布物を、規格の本文どおりの読込器で読む（設計書 9.1 節の段 (b)、9.2 節の V100-01・03・04・17）。
// 対象はディレクトリから集めるので、プラグインを取り込めば、そのまま対象に入る。生成器のコードは読み込まない。
import assert from 'node:assert/strict'
import { cpSync, existsSync, readFileSync, readdirSync } from 'node:fs'
import { join } from 'node:path'
import test from 'node:test'
import { checkToolNames, connectStdio, loadPlugin } from './reader.mjs'
import { defer, snapshot, temporary } from './support.mjs'

const repository = join(import.meta.dirname, '../../..')
const places = [['', repository], ['検体の ', join(repository, 'tests/fixtures/example')]]
// 標準 manifest を持つ配布先。Claude Code 版は、独自の形式なので読まない（設計書 5 章）。
const standard = ['portable', 'codex', 'copilot']
// 成功するはずの引数。ここに無いツールは引数なしで呼び、サーバーが規約どおりに応じることだけを見る。
const calls = { 'example/local-inspector/inspect_tree': root => ({ worktree: root }) }

const json = (...path) => JSON.parse(readFileSync(join(...path), 'utf8'))
const folders = path => existsSync(path) ? readdirSync(path, { withFileTypes: true }).filter(entry => entry.isDirectory()).map(entry => entry.name) : []
const packages = places.flatMap(([label, root]) => standard.flatMap(target => folders(join(root, 'distributions', target)).map(name => ({ title: `${label}${name} の ${target}`, root, target, name }))))
// 正本が宣言した内容。宣言が無ければ undefined。
const declared = ({ root, target, name }) => existsSync(join(root, 'sources', name, 'targets.json')) ? json(root, 'sources', name, 'targets.json').targets[target] : undefined
const enabled = (item, kind) => {
  const { required, optional = [] } = declared(item)
  return [...required, ...optional].filter(id => id.startsWith(`${kind}:`)).map(id => id.slice(kind.length + 1)).sort()
}
// 配布ルートだけを、空白と日本語を含む使い捨ての場所へ写す。リポジトリのほかの場所に頼っていれば、ここで分かる。
function copied(t, { root, target, name }) {
  const place = join(temporary(t), '写した 配布物', name)
  cpSync(join(root, 'distributions', target, name), place, { recursive: true })
  return place
}

test('V100-01(b) 読む対象は、正本が宣言した標準形式の配布物の全て', () => {
  for (const [label, root] of places) {
    const wanted = folders(join(root, 'sources')).flatMap(name => standard.filter(target => declared({ root, target, name })).map(target => `${target}/${name}`))
    assert.ok(wanted.length, `${label}正本が無い`)
    assert.deepEqual(packages.filter(item => item.root === root).map(({ target, name }) => `${target}/${name}`).sort(), wanted.sort())
  }
})

for (const item of packages.filter(declared)) {
  test(`V100-01(b)・V100-03(b) ${item.title} を読むと、誤りが無く、有効にした Skill と MCP サーバーがちょうど見つかる`, t => {
    const plugin = loadPlugin(copied(t, item))
    assert.deepEqual(plugin.reports.filter(report => report.level === 'error'), [])
    assert.equal(plugin.ok, true)
    const source = json(item.root, 'sources', item.name, 'core/plugin.json')
    assert.deepEqual([plugin.name, plugin.manifest.version], [item.name, source.version])
    assert.deepEqual(plugin.skills.map(skill => skill.name).sort(), enabled(item, 'skill'))
    assert.deepEqual(plugin.mcp.servers.map(({ name, ok }) => [name, ok]).sort(), enabled(item, 'mcp').map(name => [name, true]))
    // 標準の配布先には、ホスト固有の項目を重ねない。知らない項目の報告も出ないはず。Copilot CLI 版だけは、固有の項目を重ねてよい（3 章の表）。
    const foreign = item.target === 'copilot' ? ['skill-unknown-field', 'skill-allowed-tools-form'] : []
    assert.deepEqual(plugin.reports.filter(report => !foreign.includes(report.code)), [])
  })

  for (const server of enabled(item, 'mcp')) {
    test(`V100-04(b)・V100-17(b) ${item.title} の MCP サーバー ${server} が、写した先で起動し、一覧・実行・終了まで進む`, async t => {
      const root = copied(t, item)
      const plugin = loadPlugin(root)
      const { config } = plugin.mcp.servers.find(entry => entry.name === server)
      // リモートのサーバーは配布物の中に無いので、ここでは動かさない。
      if (config.type !== 'stdio') return t.skip(`方式が ${config.type}`)
      const before = snapshot(root)
      const client = await connectStdio(plugin, server, { dataDirectory: join(temporary(t), 'データ領域') })
      defer(t, () => client.close())
      const list = await client.listTools()
      assert.equal(list.kind, 'success', list.message)
      const { tools } = list.result
      assert.ok(tools.length, 'ツールが無い')
      assert.deepEqual(checkToolNames(tools, { plugin: plugin.name, server }), [])
      for (const { name } of tools) {
        const args = calls[`${plugin.name}/${server}/${name}`]?.(root)
        const reply = await client.callTool(name, args)
        if (args) assert.equal(reply.kind, 'success', `${name}: ${reply.message}`)
        else assert.ok(['success', 'tool-error', 'protocol-error'].includes(reply.kind), `${name}: ${reply.kind} ${reply.message}`)
      }
      const { exitCode, forced, violations } = await client.close()
      assert.deepEqual({ exitCode, forced, violations }, { exitCode: 0, forced: false, violations: [] })
      assert.deepEqual(snapshot(root), before, 'サーバーが、配布物の中に書いた')
    })
  }
}
