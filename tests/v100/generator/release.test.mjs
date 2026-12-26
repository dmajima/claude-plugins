// V100-10(a) 切替・取り下げ・登録の各操作と、V100-13(a) 公開判定。
// 期待値は、設計書 5.4 節・8.1 節・8.3 節・9.2 節（判定の区分の表）・11.1〜11.4 節から決める。
import assert from 'node:assert/strict'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { pathToFileURL } from 'node:url'
import { relativeLinks } from '../support/oracle.mjs'
import { adapter, core, ledgerFile, output, placeSkill, setVersion, targetsFile } from '../support/example.mjs'
import { changeLegacy, claudeCatalog, codexCatalog, copilotCatalog, evidence, importedRepository, importPlugin, legacyRepository, legacyRoot, placeMini, prepareImport, recordTest, switchedRepository } from '../support/legacy.mjs'
import { allTargets, assertPassed, assertUnchanged, check, cli, cloned, commit, difference, editJson, editText, explain, git, has, native, readJson, readText, remove, snapshot, write } from '../support/repo.mjs'

const { checkCatalogSources } = await import(pathToFileURL(join(native, 'catalog.mjs')))
const { frozenDigest } = await import(pathToFileURL(join(native, 'ledger.mjs')))
const { Report } = await import(pathToFileURL(join(native, 'reasons.mjs')))

const imported = t => cloned(t, 'imported', importedRepository)
const switched = t => cloned(t, 'switched', switchedRepository)
const validate = (root, name = 'mini') => cli(root, ['validate', '--name', name])
const change = (root, ...args) => cli(root, [args[0], '--name', 'mini', ...args.slice(1), '--apply'])
const build = async (root, name = 'mini') => assertPassed(await cli(root, ['build', '--name', name, '--apply']), '生成')
const entries = (root, file) => Object.fromEntries(readJson(root, file).plugins.map(entry => [entry.name, entry]))
// 「プラグイン一覧」の節の表の行。対応する版と制限の表は含めない。
const rows = root => Object.fromEntries(/^## プラグイン一覧\n([\s\S]*?)^## /m.exec(readText(root, 'README.md'))[1].split('\n').filter(line => /^\| `[a-z-]+` \|/.test(line)).map(line => [/`([a-z-]+)`/.exec(line)[1], line]))
const sources = root => { const report = new Report(); checkCatalogSources(root, report); return report.items.filter(item => item.severity === 'error') }
// 変わった場所を、上の階層の名前でまとめる。
const touched = (before, after) => [...new Set(difference(before, after).map(line => line.slice(2)))]

// カタログと README のうち、対象でないところが変わっていないこと。
function assertOthersKept(before, after, name = 'mini') {
  for (const file of [claudeCatalog, codexCatalog]) {
    const [old, now] = [before.catalogs[file], after.catalogs[file]]
    assert.deepEqual({ ...now, plugins: null }, { ...old, plugins: null }, `${file} の見出し`)
    assert.deepEqual(now.plugins.filter(entry => entry.name !== name), old.plugins.filter(entry => entry.name !== name), `${file} の対象外の項目と並び`)
  }
  for (const other of ['full', 'other']) assert.equal(after.rows[other], before.rows[other], `README の ${other} の行`)
  assert.ok(after.readme.includes('変えない文章。'))
}
const view = root => ({ catalogs: Object.fromEntries([claudeCatalog, codexCatalog].map(file => [file, readJson(root, file)])), rows: rows(root), readme: readText(root, 'README.md'), tree: snapshot(root) })

describe('V100-10(a) 切替（switch）', { concurrency: 6 }, () => {
  test('V100-10(a) 既存の 2 ホストのカタログを同時に新しい配布物へ向け、旧構成を撤去し、台帳と README を合わせる', async t => {
    const root = await imported(t)
    await recordTest(root, 'mini', evidence(root, 'mini'))
    commit(root, '実測')
    const before = view(root)
    const events = readJson(root, ledgerFile('mini')).events
    const preview = await cli(root, ['switch', '--name', 'mini'])
    assertPassed(preview)
    assertUnchanged(before.tree, snapshot(root), 'プレビューが書いた')
    assertPassed(await change(root, 'switch'))

    const after = view(root)
    assert.equal(entries(root, claudeCatalog).mini.source, './distributions/claude-code/mini')
    assert.deepEqual(entries(root, codexCatalog).mini.source, { source: 'local', path: './distributions/codex/mini' })
    assert.deepEqual(entries(root, codexCatalog).mini.policy, { installation: 'AVAILABLE', authentication: 'ON_INSTALL' })
    // 5.5 節の表: 掲載文は上書きした説明、分類は adapter.json、作者とキーワードは manifest と同じ値。
    const { description, category, author, keywords } = entries(root, claudeCatalog).mini
    assert.deepEqual({ description, category, author, keywords }, { description: 'mini の Claude Code 向けの説明', category: 'documentation', author: { name: 'Example Publisher' }, keywords: ['mini'] })
    assert.equal(entries(root, codexCatalog).mini.category, 'Productivity')
    assertOthersKept(before, after)
    for (const file of [claudeCatalog, codexCatalog]) assert.deepEqual(after.catalogs[file].plugins.map(entry => entry.name), before.catalogs[file].plugins.map(entry => entry.name), `${file} の並び`)
    assert.ok(!has(root, legacyRoot('mini')), '旧構成の撤去')
    // README の行は、版だけが変わる。説明と導入コマンドは同じで、備考のリンクは撤去した場所を指さない。
    const cells = row => row.split(' | ')
    assert.deepEqual(cells(after.rows.mini).slice(0, 5), cells(before.rows.mini).slice(0, 5).map(cell => cell === '1.2.0' ? '1.2.1' : cell))
    for (const { link, target } of relativeLinks('README.md', after.readme)) assert.ok(has(root, target), `README のリンク ${link}`)
    const next = readJson(root, ledgerFile('mini')).events
    assert.deepEqual(next.slice(0, -1), events)
    assert.equal(next.at(-1).type, 'switched')
    assert.equal(next.at(-1).version, '1.2.1')
    assert.deepEqual(next.at(-1).catalogs.map(item => item.catalog).sort(), ['claude-code', 'codex'])
    const outside = touched(before.tree, after.tree).filter(path => !/^(plugins\/mini(\/|$)|\.claude-plugin\/marketplace\.json$|\.agents\/plugins\/marketplace\.json$|README\.md$|docs\/(releases|imports)(\/mini\.json)?$)/.test(path))
    assert.deepEqual(outside, [], '対象の外を変えた')

    assertPassed(await validate(root), '同じ内容の実測合格がある')
    assert.deepEqual(sources(root), [])
    commit(root, '切替')
    assertPassed(await check(root), 'リポジトリ全体の検査')
  })

  test('V100-10(a) 条件を満たさない切替は、何も書かずに断る', async t => {
    const cases = {
      '取り込んでいないプラグイン': async root => ['switch', '--name', 'other', '--apply'],
      '凍結した旧構成が変わっている': async root => {
        await recordTest(root, 'mini', evidence(root, 'mini'))
        commit(root, '実測')
        changeLegacy(root, () => editText(root, `${legacyRoot('mini')}/README.md`, text => `${text}\n変えた。\n`))
      },
      '配布物が正本と一致しない': async root => {
        await recordTest(root, 'mini', evidence(root, 'mini'))
        editText(root, `${output('codex', 'mini')}/README.md`, text => `${text}\n手で足した行。\n`)
      },
      // 配布元の切替だけでも、最低パッチを上げる（11.2 節）。
      '版が旧構成から上がっていない': async root => {
        setVersion(root, '1.2.0', 'mini')
        await build(root)
        await recordTest(root, 'mini', evidence(root, 'mini'))
      }
    }
    for (const [title, prepare] of Object.entries(cases)) {
      const root = await imported(t)
      const args = await prepare(root) ?? ['switch', '--name', 'mini', '--apply']
      const before = snapshot(root)
      const result = await cli(root, args)
      assert.equal(result.code, 1, `${title}\n${explain(result)}`)
      assertUnchanged(before, snapshot(root), title)
    }
  })

  test('V100-10(a) 切替済みのプラグインを、もう一度切り替えない。旧構成へも戻さない（11.1 節）', async t => {
    const root = await switched(t)
    const before = snapshot(root)
    assert.equal((await change(root, 'switch')).code, 1)
    assertUnchanged(before, snapshot(root))
    // main には、まだ旧構成が残っている。取り込み直すと、状態が「取り込み済み」に戻ってしまう。
    for (const extra of [[], ['--keep-existing']]) {
      const again = await importPlugin(root, 'mini', ...extra)
      assert.equal(again.code, 1, `切替済みのプラグインの取り込みを断る ${extra.join(' ')}\n${explain(again)}`)
      assertUnchanged(before, snapshot(root), '切替済みの状態を変えた')
    }
  })
})

describe('V100-10(a) 台帳の状態と、実際の配置の食い違い', { concurrency: 6 }, () => {
  test('V100-10(a) 取り込み済みなのに旧構成が無い、切替済みなのに旧構成が残っている', async t => {
    const gone = await imported(t)
    remove(gone, legacyRoot('mini'))
    commit(gone, '旧構成を消した')
    const missing = await validate(gone)
    assert.equal(missing.code, 1, explain(missing))
    assert.equal(missing.data.plugins[0].verdicts.ledger, 'fail')
    const back = await switched(t)
    placeMini(back)
    commit(back, '旧構成が戻った')
    const remained = await validate(back)
    assert.equal(remained.code, 1, explain(remained))
    assert.equal(remained.data.plugins[0].verdicts.ledger, 'fail')
  })
})

// 9.2 節の表のうち、既存の 2 ホストの必須機能で「掲載できる」のは実測合格だけ。
const evidences = {
  '記録が無い': async () => {},
  '別の版の証跡（tree SHA が違う）': async root => {
    await recordTest(root, 'mini', evidence(root, 'mini'))
    editText(root, `${core('mini')}/skills/mini/README.md`, text => `${text}\n実測の後に足した説明。\n`)
    setVersion(root, '1.2.2', 'mini')
    await build(root)
  },
  '未実施の試験': root => recordTest(root, 'mini', evidence(root, 'mini', { verdict: 'not-run' })),
  '制限付き承認': root => recordTest(root, 'mini', evidence(root, 'mini', { verdict: 'limited' })),
  '未対応': root => recordTest(root, 'mini', evidence(root, 'mini', { verdict: 'unsupported' })),
  '不合格': root => recordTest(root, 'mini', evidence(root, 'mini', { verdict: 'fail' })),
  '実機を使わない段 (a) だけの合格': root => recordTest(root, 'mini', evidence(root, 'mini', { stage: 'a' })),
  // 面の名前を両方のホストの分だけ書いても、片方のホストの記録は、もう片方の証跡にならない。
  '片方のホストだけの合格': root => recordTest(root, 'mini', evidence(root, 'mini', { targets: ['claude-code'], surfaces: { 'claude-code': ['端末', 'デスクトップアプリ', 'CLI', 'desktop（手動導入）'] } })),
  // record は、有効にしていない機能の結果を断る。台帳に直接書かれていても、合格に数えないことを見る。
  '別の機能だけの合格': root => editJson(root, ledgerFile('mini'), data => { data.events.push({ seq: data.events.length + 1, type: 'test', at: '2026-12-26T00:00:00Z', ...evidence(root, 'mini', { features: ['skill:another'] }) }) }),
  // 対応と表記した OS とホストの面の全てで合格していること（8.3 節）。
  '対応と表記した OS の片方だけの合格': root => recordTest(root, 'mini', evidence(root, 'mini', { os: ['windows'] })),
  'ホストの面の片方だけの合格': root => recordTest(root, 'mini', evidence(root, 'mini', { surfaces: { 'claude-code': ['端末'], codex: ['CLI'] } })),
  '一部の OS での不合格': async root => {
    await recordTest(root, 'mini', evidence(root, 'mini', { os: ['windows'] }))
    await recordTest(root, 'mini', evidence(root, 'mini', { os: ['linux'], verdict: 'fail' }))
  }
}

async function candidateRepository(root) {
  await importedRepository(root)
  assertPassed(await cli(root, ['switch', '--name', 'mini', '--candidate', '--apply']), '候補としての切替')
  commit(root, '候補')
}

describe('V100-13(a) 実測合格の無い配布物へ、カタログを向けない', { concurrency: 6 }, () => {
  for (const [title, prepare] of Object.entries(evidences)) {
    test(`V100-13(a) ${title}だけでは、切替も、切り替えた状態の検査も合格にしない`, async t => {
      const root = await imported(t)
      await prepare(root)
      const before = snapshot(root)
      const refused = await change(root, 'switch')
      assert.equal(refused.code, 1, `切替を断る\n${explain(refused)}`)
      assertUnchanged(before, snapshot(root), '断った切替が書いた')

      const live = await cloned(t, 'candidate', candidateRepository)
      await prepare(live)
      const result = await validate(live)
      assert.equal(result.code, 1, `検査で不合格にする\n${explain(result)}`)
      assert.equal(result.data.plugins[0].verdicts.evidence, 'fail', explain(result))
    })
  }

  test('V100-13(a) 同じ内容の実測合格が全てそろえば、合格にする', async t => {
    const root = await cloned(t, 'candidate', candidateRepository)
    await recordTest(root, 'mini', evidence(root, 'mini'))
    assertPassed(await validate(root))
  })

  // 任意機能: 未実施と不合格は、機能を外すか掲載を待つ。制限付き承認は、影響と代替手順を承認待ちに書けば掲載できる（9.2 節の表）。
  async function optionalRepository(root) {
    await legacyRepository(root)
    assertPassed(await importPlugin(root, 'mini'))
    placeSkill(root, 'extra', {}, Object.fromEntries(allTargets.map(target => [target, 'optional'])), 'mini')
    setVersion(root, '1.2.1', 'mini')
    await build(root)
    assertPassed(await cli(root, ['record', '--name', 'mini', '--type', 'pending', '--from-validate', '--reason', '試験', '--apply']))
    await recordTest(root, 'mini', evidence(root, 'mini'))
    commit(root, '任意の機能を持つ mini')
    assertPassed(await cli(root, ['switch', '--name', 'mini', '--candidate', '--apply']))
    commit(root, '候補')
  }
  for (const [title, verdict] of [['不合格', 'fail'], ['未実施', 'not-run'], ['記録なし', null], ['承認待ちに書いていない制限付き承認', 'limited']]) {
    test(`V100-13(a) 掲載する配布物に、${title}の任意機能が入ったまま、合格にしない`, async t => {
      const root = await cloned(t, 'optional', optionalRepository)
      if (verdict) await recordTest(root, 'mini', evidence(root, 'mini', { features: ['skill:extra'], verdict }))
      const result = await validate(root)
      assert.equal(result.code, 1, explain(result))
      assert.equal(result.data.plugins[0].verdicts.evidence, 'fail', explain(result))
    })
  }
  test('V100-13(a) 任意機能の制限付き承認は、影響と代替手順を承認待ちに書けば掲載できる', async t => {
    const root = await cloned(t, 'optional', optionalRepository)
    await recordTest(root, 'mini', evidence(root, 'mini', { features: ['skill:extra'], verdict: 'limited' }))
    const input = JSON.stringify({ reason: '任意機能の制限付き承認での掲載', items: ['claude-code/skill:extra', 'codex/skill:extra'], impact: '一部の環境で動かない', alternative: '手動で進める' })
    assertPassed(await cli(root, ['record', '--name', 'mini', '--type', 'pending', '--input', '-', '--apply'], { input }))
    assertPassed(await validate(root))
  })

  test('V100-13(a) 新しく作ったプラグインを、実測なしで既存の 2 ホストのカタログに載せた変更を、合格にしない', async t => {
    const root = await cloned(t, 'imported', importedRepository)
    assertPassed(await cli(root, ['create', '--name', 'fresh', '--author', 'Example Publisher', '--description', '新しい検体', '--marketplace', 'market', '--apply']))
    await build(root, 'fresh')
    assertPassed(await cli(root, ['record', '--name', 'fresh', '--type', 'pending', '--from-validate', '--reason', '試験', '--apply']))
    assertPassed(await validate(root, 'fresh'), '載せる前')
    const registered = await cli(root, ['register', '--name', 'fresh', '--target', 'claude-code,codex', '--apply'])
    if (registered.code === 1) return
    const results = [await validate(root, 'fresh'), await check(root)]
    assert.ok(results.some(result => result.code === 1 && result.errors.some(item => item.category === 'evidence')), `登録も検査も通った\n${results.map(explain).join('\n')}`)
    await recordTest(root, 'fresh', evidence(root, 'fresh'))
    assertPassed(await validate(root, 'fresh'), '実測合格がそろった後')
  })
})

describe('V100-10(a) 取り下げ（withdraw）', { concurrency: 6 }, () => {
  test('V100-10(a) remove: 全てのカタログと README から外し、台帳に書く。正本・配布物・ほかのプラグインは変えない', async t => {
    const root = await switched(t)
    const before = view(root)
    const events = readJson(root, ledgerFile('mini')).events
    assertPassed(await cli(root, ['withdraw', '--name', 'mini', '--reason', '不具合の確認']))
    assertUnchanged(before.tree, snapshot(root), 'プレビューが書いた')
    assertPassed(await change(root, 'withdraw', '--reason', '不具合の確認'))
    const after = view(root)
    for (const file of [claudeCatalog, codexCatalog]) assert.ok(!('mini' in entries(root, file)), file)
    assertOthersKept(before, after)
    assert.ok(!('mini' in after.rows) || !/market-(codex|claude)-plugins/.test(after.rows.mini), 'README の導入コマンド')
    const next = readJson(root, ledgerFile('mini')).events
    assert.deepEqual(next.slice(0, -1), events)
    const { type, mode, catalogs, reason } = next.at(-1)
    assert.deepEqual({ type, mode, catalogs: [...catalogs].sort(), reason }, { type: 'withdrawn', mode: 'removed', catalogs: ['claude-code', 'codex'], reason: '不具合の確認' })
    assert.deepEqual(touched(before.tree, after.tree).filter(path => !['README.md', claudeCatalog, codexCatalog, ledgerFile('mini')].includes(path)), [], '対象の外を変えた')
    assertPassed(await validate(root))
    assert.deepEqual(sources(root), [])
  })

  test('V100-10(a) remove: 指定したカタログだけから外す。理由が無ければ断る', async t => {
    const root = await switched(t)
    const before = view(root)
    assert.equal((await change(root, 'withdraw')).code, 1)
    assertUnchanged(before.tree, snapshot(root))
    assertPassed(await change(root, 'withdraw', '--target', 'codex', '--reason', 'Codex だけの不具合'))
    assert.ok(!('mini' in entries(root, codexCatalog)))
    assert.deepEqual(readJson(root, claudeCatalog), before.catalogs[claudeCatalog])
    const row = rows(root).mini
    assert.ok(row.includes('/plugin install mini@market-claude-plugins') && !row.includes('codex plugin add mini'), row)
    assert.deepEqual(readJson(root, ledgerFile('mini')).events.at(-1).catalogs, ['codex'])
  })

  // 正常だった版の後に、悪い内容を配布した状態。
  async function damagedRepository(root) {
    await switchedRepository(root)
    editText(root, `${core('mini')}/skills/mini/SKILL.md`, text => text.replace('2. 結果を書く。', '2. 悪い手順。'))
    write(root, `${core('mini')}/references/bad.md`, '# 悪い資料\n')
    editText(root, `${adapter('codex', 'mini')}/readme.md`, text => `${text}\n悪い説明。\n`)
    setVersion(root, '1.2.2', 'mini')
    await build(root)
    await recordTest(root, 'mini', evidence(root, 'mini'))
    assertPassed(await cli(root, ['sync-readme', '--name', 'mini', '--target', 'claude-code,codex', '--apply']))
    commit(root, '悪い内容の版')
  }
  const good = root => git(root, 'rev-parse', 'HEAD~1')

  test('V100-10(a) replace: 正常だった正本に新しい版番号を付けて、全ての配布物・カタログ・README・台帳を差し替える', async t => {
    const root = await cloned(t, 'damaged', damagedRepository)
    const before = view(root)
    const from = good(root)
    const wanted = Object.fromEntries(git(root, 'ls-tree', '-r', '--name-only', from, '--', 'sources/mini', ...allTargets.map(target => adapter(target, 'mini'))).split('\n').map(path => [path, git(root, 'show', `${from}:${path}`)]))
    assertPassed(await change(root, 'withdraw', '--mode', 'replace', '--due', '2027-01-31', '--from', from, '--version', '1.2.3', '--reason', '悪い内容の除去'))
    const after = view(root)
    for (const [path, text] of Object.entries(wanted)) if (path !== `${core('mini')}/plugin.json`) assert.equal(readText(root, path).trim(), text, path)
    assert.ok(!has(root, `${core('mini')}/references/bad.md`))
    assert.equal(readJson(root, `${core('mini')}/plugin.json`).version, '1.2.3')
    for (const target of allTargets) {
      assert.equal(readJson(root, `${output(target, 'mini')}/${target === 'claude-code' ? '.claude-plugin/' : ''}plugin.json`).version, '1.2.3', target)
      assert.ok(!/悪い/.test(readText(root, `${output(target, 'mini')}/skills/mini/SKILL.md`) + readText(root, `${output(target, 'mini')}/README.md`)) && !has(root, `${output(target, 'mini')}/references/bad.md`), target)
    }
    assert.equal(entries(root, claudeCatalog).mini.source, './distributions/claude-code/mini')
    assertOthersKept(before, after)
    assert.match(after.rows.mini, /\| 1\.2\.3 \|/)
    const event = readJson(root, ledgerFile('mini')).events.at(-1)
    assert.deepEqual([event.type, event.mode, event.version, event.restored, event.reason], ['withdrawn', 'replaced', '1.2.3', from, '悪い内容の除去'])
    const result = await validate(root)
    for (const [category, verdict] of Object.entries(result.data.plugins[0].verdicts)) if (category !== 'evidence') assert.equal(verdict, 'pass', `${category}\n${explain(result)}`)
  })

  test('V100-13(a) 緊急の差し替えには、実測合格を求めない（11.3 節、11.4 節）', async t => {
    const root = await cloned(t, 'damaged', damagedRepository)
    assertPassed(await change(root, 'withdraw', '--mode', 'replace', '--due', '2027-01-31', '--from', good(root), '--version', '1.2.3', '--reason', '悪い内容の除去'))
    assertPassed(await validate(root), '差し替えた直後の検査')
  })

  test('V100-13(a) 緊急の差し替えの後の、通常の変更には、実測合格を求める', async t => {
    const root = await cloned(t, 'damaged', damagedRepository)
    assertPassed(await change(root, 'withdraw', '--mode', 'replace', '--due', '2027-01-31', '--from', good(root), '--version', '1.2.3', '--reason', '悪い内容の除去'))
    commit(root, '差し替え')
    editText(root, `${core('mini')}/skills/mini/README.md`, text => `${text}\n次の変更。\n`)
    setVersion(root, '1.2.4', 'mini')
    await build(root)
    const result = await validate(root)
    assert.equal(result.code, 1, explain(result))
    assert.equal(result.data.plugins[0].verdicts.evidence, 'fail')
  })

  test('V100-13(a) 取り下げた後に、違う内容を実測なしで載せ直した状態を、合格にしない', async t => {
    const root = await switched(t)
    assertPassed(await change(root, 'withdraw', '--reason', '不具合の確認'))
    editText(root, `${core('mini')}/skills/mini/README.md`, text => `${text}\n直した説明。\n`)
    setVersion(root, '1.2.2', 'mini')
    await build(root)
    assertPassed(await validate(root), '載せる前')
    const listed = await change(root, 'register', '--target', 'claude-code,codex')
    if (listed.code === 0) assert.equal((await validate(root)).code, 1, '載せ直した後')
  })

  // 11.4 節: 凍結した旧構成への安全上の修正は、例外と新しいダイジェストを台帳に書く。
  test('V100-10(a) 凍結した旧構成への安全上の修正は、例外の記録に新しい要約値があるときだけ通る', async t => {
    const root = await imported(t)
    for (const path of [`${legacyRoot('mini')}/skills/mini/SKILL.md`, `${core('mini')}/skills/mini/SKILL.md`]) editText(root, path, text => text.replace('- 無し。', '- 脆弱性の修正。'))
    setVersion(root, '1.2.2', 'mini')
    await build(root)
    commit(root, '安全上の修正')
    const record = body => cli(root, ['record', '--name', 'mini', '--type', 'exception', '--input', '-', '--apply'], { input: JSON.stringify(body) })
    const ledger = async () => (await validate(root)).data.plugins[0].verdicts.ledger
    assert.equal(await ledger(), 'fail', '記録が無い')
    assertPassed(await record({ reason: '要約値の無い記録', followUp: '期限までに実測する' }))
    assert.equal(await ledger(), 'fail', '要約値の無い記録')
    assertPassed(await record({ reason: '脆弱性の修正', frozen: frozenDigest(root, 'HEAD', 'mini'), followUp: '期限までに実測する' }))
    assertPassed(await validate(root), '新しい要約値の記録')
  })

  test('V100-10(a) replace: 使った番号・下がる番号・無いコミットは、何も書かずに断る', async t => {
    const root = await cloned(t, 'damaged', damagedRepository)
    const before = snapshot(root)
    for (const [from, version] of [[good(root), '1.2.2'], [good(root), '1.2.1'], [good(root), '1.0.0'], [good(root), 'latest'], ['0'.repeat(40), '1.2.3'], [null, '1.2.3']]) {
      const result = await change(root, 'withdraw', '--mode', 'replace', '--due', '2027-01-31', ...(from ? ['--from', from] : []), '--version', version, '--reason', '試験')
      assert.equal(result.code, 1, `${from} ${version}\n${explain(result)}`)
    }
    assertUnchanged(before, snapshot(root))
  })
})

describe('V100-10(a) 登録・README の同期・登録の解除', { concurrency: 6 }, () => {
  async function freshRepository(root) {
    await importedRepository(root)
    for (const name of ['fresh', 'needy']) {
      assertPassed(await cli(root, ['create', '--name', name, '--author', 'Example Publisher', '--description', `${name} の検体`, '--target', 'claude-code,codex,copilot', '--marketplace', 'market', '--apply']))
      if (name === 'needy') editJson(root, targetsFile('needy'), data => { data.dependencies = ['fresh'] })
      await build(root, name)
    }
    commit(root, '新しいプラグイン')
  }
  const fresh = t => cloned(t, 'fresh', freshRepository)
  const register = (root, name, target) => cli(root, ['register', '--name', name, '--target', target, '--apply'])
  const unregister = (root, name, target) => cli(root, ['unregister', '--name', name, '--target', target, '--apply'])

  test('V100-10(a) 指定したカタログと README の対応箇所だけを変える', async t => {
    const root = await fresh(t)
    const before = view(root)
    assertPassed(await register(root, 'fresh', 'codex'))
    let after = view(root)
    assert.deepEqual(after.catalogs[claudeCatalog], before.catalogs[claudeCatalog], '指定していないカタログ')
    assertOthersKept(before, after, 'fresh')
    const entry = entries(root, codexCatalog).fresh
    assert.deepEqual(entry, { name: 'fresh', source: { source: 'local', path: './distributions/codex/fresh' }, policy: { installation: 'AVAILABLE', authentication: 'ON_INSTALL' }, category: 'Productivity' })
    assert.ok(after.readme.includes('`codex plugin add fresh@market-codex-plugins`') && !after.readme.includes('fresh@market-claude-plugins'))
    assert.deepEqual(touched(before.tree, after.tree).sort(), [codexCatalog, 'README.md'].sort())

    assertPassed(await cli(root, ['register', '--name', 'fresh', '--host', 'claude', '--apply']), '旧構成の引数')
    after = view(root)
    assertOthersKept(before, after, 'fresh')
    assert.equal(entries(root, claudeCatalog).fresh.source, './distributions/claude-code/fresh')
    assertPassed(await register(root, 'fresh', 'copilot'))
    assert.equal(entries(root, copilotCatalog).fresh.source, './distributions/copilot/fresh')
    assert.deepEqual(sources(root), [])

    assertPassed(await unregister(root, 'fresh', 'codex'))
    assert.ok(!('fresh' in entries(root, codexCatalog)) && 'fresh' in entries(root, claudeCatalog) && 'fresh' in entries(root, copilotCatalog))
    assert.ok(!readText(root, 'README.md').includes('codex plugin add fresh'))
  })

  test('V100-10(a) 登録・同期・解除も、既定はプレビュー', async t => {
    const root = await fresh(t)
    assertPassed(await register(root, 'fresh', 'claude-code'))
    setVersion(root, '0.1.9', 'fresh')
    await build(root, 'fresh')
    const before = snapshot(root, { git: true })
    for (const args of [['register', '--target', 'codex'], ['sync-readme', '--target', 'claude-code'], ['unregister', '--target', 'claude-code']]) {
      const result = await cli(root, [args[0], '--name', 'fresh', ...args.slice(1)])
      assertPassed(result, args.join(' '))
      assert.ok(result.data.files.length, args.join(' '))
    }
    assertUnchanged(before, snapshot(root, { git: true }))
  })

  test('V100-10(a) 標準版は、どのカタログにも載せない。旧構成が残るプラグインは register で切り替えない', async t => {
    const root = await fresh(t)
    const before = snapshot(root)
    for (const [name, target] of [['fresh', 'portable'], ['mini', 'claude-code'], ['mini', 'codex'], ['other', 'codex'], ['fresh', 'other-host']]) assert.equal((await register(root, name, target)).code, 1, `${name} ${target}`)
    assertUnchanged(before, snapshot(root))
  })

  test('V100-10(a) 依存元が残る掲載の解除は止まる', async t => {
    const root = await fresh(t)
    for (const name of ['fresh', 'needy']) assertPassed(await register(root, name, 'claude-code'))
    const before = snapshot(root)
    assert.equal((await unregister(root, 'fresh', 'claude-code')).code, 1)
    assertUnchanged(before, snapshot(root))
    assertPassed(await unregister(root, 'needy', 'claude-code'))
    assertPassed(await unregister(root, 'fresh', 'claude-code'), '依存元を外した後')
  })

  test('V100-10(a) sync-readme は、版と導入コマンドだけを合わせ、説明と備考とほかの行を残す', async t => {
    const root = await switched(t)
    const before = view(root)
    setVersion(root, '1.2.9', 'mini')
    await build(root)
    assertPassed(await cli(root, ['sync-readme', '--name', 'mini', '--target', 'claude-code,codex', '--apply']))
    const after = view(root)
    assertOthersKept(before, after)
    assert.deepEqual(after.catalogs, before.catalogs)
    assert.equal(after.rows.mini, before.rows.mini.replace('1.2.1', '1.2.9'))
  })

  test('V100-10(a) 2 つを続けて取り込み、片方だけを切り替えても、もう片方の状態と掲載は変わらない', async t => {
    const root = await imported(t)
    await prepareImport(root, 'other', '0.5.1')
    await recordTest(root, 'mini', evidence(root, 'mini'))
    commit(root, '実測')
    const kept = path => /^(sources\/other|plugins\/(other|full)|client-adapters\/[^/]+\/other|distributions\/[^/]+\/other|docs\/[a-z]+\/other)/.test(path)
    const before = new Map([...snapshot(root)].filter(([path]) => kept(path)))
    assertPassed(await change(root, 'switch'))
    assertUnchanged(before, new Map([...snapshot(root)].filter(([path]) => kept(path))))
    assert.equal(entries(root, claudeCatalog).other.source, './plugins/other')
    assert.deepEqual(sources(root), [], '新旧が混在するカタログ')
    assertPassed(await validate(root, 'other'))
  })
})
