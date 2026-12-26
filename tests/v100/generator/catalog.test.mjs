// V100-16(a) カタログの取り違え。期待値は、設計書 5.4 節の決まりを、状態 × カタログ × 参照先の表にしたもの。
import assert from 'node:assert/strict'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { pathToFileURL } from 'node:url'
import { ledgerFile, targetsFile } from '../support/example.mjs'
import { claudeCatalog, codexCatalog, copilotCatalog } from '../support/legacy.mjs'
import { allTargets, native, remove, temporary, write } from '../support/repo.mjs'

const { checkCatalogSources } = await import(pathToFileURL(join(native, 'catalog.mjs')))
const { Report } = await import(pathToFileURL(join(native, 'reasons.mjs')))

const files = { 'claude-code': claudeCatalog, codex: codexCatalog, copilot: copilotCatalog }
const oid = '0'.repeat(40)
const digest = '0'.repeat(64)
const importEvent = { type: 'imported', at: '2026-12-26', source: { commit: oid, tree: oid, version: '1.0.0' }, frozen: { digest, files: 1 } }
const switchEvent = name => ({ type: 'switched', at: '2026-12-26', version: '1.0.1', trees: { 'claude-code': oid, codex: oid }, catalogs: ['claude-code', 'codex'].map(catalog => ({ catalog, source: `./distributions/${catalog}/${name}` })) })

// 状態ごとに、あるはずのものを置く。参照先の違いだけを見るため、配布物は 4 つとも置いておく。
const states = {
  旧のみ: { legacy: true },
  取り込み済み: { legacy: true, fresh: true, events: () => [importEvent] },
  切替済み: { fresh: true, events: name => [importEvent, switchEvent(name)] },
  '台帳なし（新構成だけ）': { fresh: true },
  '台帳なし（旧構成が残る）': { legacy: true, fresh: true }
}
function place(root, name, state) {
  const { legacy, fresh, events } = states[state]
  if (legacy) write(root, `plugins/${name}/.claude-plugin/plugin.json`, { name })
  if (fresh) write(root, targetsFile(name), { formatVersion: 1, name })
  for (const target of allTargets) write(root, `distributions/${target}/${name}/README.md`, `# ${name}\n`)
  if (events) write(root, ledgerFile(name), { formatVersion: 1, plugin: name, events: events(name).map((event, i) => ({ seq: i + 1, ...event })) })
}
const entry = (catalog, name, source) => catalog === 'codex' && typeof source === 'string' ? { name, source: { source: 'local', path: source }, policy: { installation: 'AVAILABLE', authentication: 'ON_INSTALL' }, category: 'Productivity' } : { name, source, description: name }
const list = (root, catalog, plugins) => write(root, files[catalog], { name: `market-${catalog}`, ...(catalog === 'codex' ? { interface: { displayName: 'Market' } } : { owner: { name: 'Example Publisher' } }), plugins: plugins.map(([name, source]) => entry(catalog, name, source)) })
function errors(root) {
  const report = new Report()
  checkCatalogSources(root, report)
  return report.items.filter(item => item.severity === 'error')
}
const legacySource = './plugins/sample'
const fresh = target => `./distributions/${target}/sample`

// 5.4 節: 切替済みは対応する生成先、切替前は従来の参照先。台帳が無ければ切替済みと同じ基準で、旧構成が残る間だけ従来の参照先も認める。
const accepted = {
  旧のみ: () => [legacySource],
  取り込み済み: () => [legacySource],
  切替済み: catalog => [fresh(catalog)],
  '台帳なし（新構成だけ）': catalog => [fresh(catalog)],
  '台帳なし（旧構成が残る）': catalog => [fresh(catalog), legacySource]
}

describe('V100-16(a) 状態ごとの、カタログの参照先', () => {
  for (const [state, expected] of Object.entries(accepted)) {
    for (const catalog of ['claude-code', 'codex']) {
      test(`V100-16(a) ${state}: ${catalog} のカタログ`, t => {
        const root = temporary(t)
        place(root, 'sample', state)
        const wanted = expected(catalog)
        for (const source of [legacySource, ...allTargets.map(fresh)]) {
          list(root, catalog, [['sample', source]])
          const found = errors(root)
          if (wanted.includes(source)) assert.deepEqual(found, [], `${source} は正しい`)
          else assert.ok(found.some(item => item.code === 'CATALOG_SOURCE' && item.where.includes(files[catalog]) && item.where.includes('sample')), `${source} は誤り`)
        }
      })
    }
  }

  test('V100-16(a) Copilot 用のカタログは、Copilot CLI 版だけを指す', t => {
    for (const state of ['切替済み', '台帳なし（新構成だけ）']) {
      const root = temporary(t)
      place(root, 'sample', state)
      for (const target of allTargets) {
        list(root, 'copilot', [['sample', fresh(target)]])
        assert.equal(errors(root).length > 0, target !== 'copilot', `${state} の ${target}`)
      }
    }
  })

  test('V100-16(a) 標準版を参照するカタログと、ほかのホストの配布物を参照するカタログは、どの状態でも不合格', t => {
    for (const state of Object.keys(states)) {
      const root = temporary(t)
      place(root, 'sample', state)
      for (const [catalog, wrong] of [['claude-code', ['portable', 'codex', 'copilot']], ['codex', ['portable', 'claude-code', 'copilot']], ['copilot', ['portable', 'claude-code', 'codex']]]) {
        for (const target of wrong) {
          for (const file of Object.values(files)) remove(root, file)
          list(root, catalog, [['sample', fresh(target)]])
          assert.ok(errors(root).some(item => item.code === 'CATALOG_SOURCE'), `${state}: ${catalog} から ${target}`)
        }
      }
    }
  })

  test('V100-16(a) 切替済みなのに旧構成が残っていても、旧構成への参照は認めない', t => {
    const root = temporary(t)
    place(root, 'sample', '切替済み')
    write(root, 'plugins/sample/.claude-plugin/plugin.json', { name: 'sample' })
    list(root, 'codex', [['sample', legacySource]])
    assert.ok(errors(root).some(item => item.code === 'CATALOG_SOURCE'))
  })

  test('V100-16(a) 新旧の構成が混在する 3 つのカタログは、それぞれの状態の基準で見る', t => {
    const root = temporary(t)
    const plugins = { 'a-old': '旧のみ', 'b-imported': '取り込み済み', 'c-switched': '切替済み', 'd-new': '台帳なし（新構成だけ）' }
    for (const [name, state] of Object.entries(plugins)) place(root, name, state)
    const right = catalog => Object.entries(plugins).filter(([name]) => catalog !== 'copilot' || /^[cd]/.test(name)).map(([name]) => [name, /^[ab]/.test(name) ? `./plugins/${name}` : `./distributions/${catalog}/${name}`])
    for (const catalog of Object.keys(files)) list(root, catalog, right(catalog))
    assert.deepEqual(errors(root), [])
    // 1 件だけ間違えたとき、その項目だけを挙げる。
    list(root, 'codex', right('codex').map(([name, source]) => [name, name === 'b-imported' ? './distributions/codex/b-imported' : source]))
    let found = errors(root)
    assert.equal(found.length, 1)
    assert.ok(found[0].where.includes(codexCatalog) && found[0].where.includes('b-imported'))
    list(root, 'codex', right('codex'))
    list(root, 'claude-code', right('claude-code').map(([name, source]) => [name, name === 'c-switched' ? './plugins/c-switched' : source]))
    found = errors(root)
    assert.equal(found.length, 1)
    assert.ok(found[0].where.includes(claudeCatalog) && found[0].where.includes('c-switched'))
  })

  test('V100-16(a) sources/<名前> があっても targets.json が無ければ、新構成とみなさない', t => {
    const root = temporary(t)
    place(root, 'sample', '旧のみ')
    write(root, 'sources/sample/core/README.md', '# 書きかけ\n')
    list(root, 'codex', [['sample', legacySource]])
    assert.deepEqual(errors(root), [])
    list(root, 'codex', [['sample', fresh('codex')]])
    assert.ok(errors(root).some(item => item.code === 'CATALOG_SOURCE'))
  })
})

describe('V100-16(a) 参照先の書き方と、カタログの形', () => {
  test('V100-16(a) 名前の取り違え、無いディレクトリ、外を指す書き方、ローカルでない参照は不合格', t => {
    const root = temporary(t)
    for (const name of ['sample', 'another']) place(root, name, '切替済み')
    const wrong = {
      'claude-code': ['./distributions/claude-code/another', 'distributions/claude-code/sample', './distributions/claude-code/../codex/sample', '../market/distributions/claude-code/sample', '/distributions/claude-code/sample', 'https://example.com/sample.git', { source: 'github', repo: 'example/sample' }, undefined],
      codex: ['./distributions/codex/another', './distributions/codex/../portable/sample', { source: 'url', url: 'https://example.com/sample.git' }, { source: 'local' }, undefined]
    }
    for (const [catalog, sources] of Object.entries(wrong)) {
      for (const source of sources) {
        for (const file of Object.values(files)) remove(root, file)
        list(root, catalog, [['sample', source]])
        assert.ok(errors(root).length, `${catalog}: ${JSON.stringify(source)}`)
      }
    }
    for (const file of Object.values(files)) remove(root, file)
    remove(root, 'distributions/codex/sample')
    list(root, 'codex', [['sample', fresh('codex')]])
    assert.ok(errors(root).length, '参照先のディレクトリが無い')
  })

  test('V100-16(a) 読めないカタログ、項目の無いカタログ、同じ名前の重なり', t => {
    const root = temporary(t)
    place(root, 'sample', '切替済み')
    write(root, codexCatalog, '{ "name": ')
    assert.ok(errors(root).some(item => item.code === 'CATALOG_FORM'))
    write(root, codexCatalog, { name: 'market-codex' })
    assert.ok(errors(root).some(item => item.code === 'CATALOG_FORM'))
    list(root, 'codex', [['sample', fresh('codex')], ['sample', fresh('codex')]])
    assert.ok(errors(root).some(item => item.code === 'CATALOG_FORM'))
  })

  test('V100-16(a) カタログが無いリポジトリは、誤りにしない', t => {
    const root = temporary(t)
    place(root, 'sample', '切替済み')
    assert.deepEqual(errors(root), [])
  })
})
