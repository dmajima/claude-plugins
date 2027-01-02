// V100-10(a) 生成の再現性と、配布物・対応表・targets.json の検査。期待値は、設計書 1.3 節・5.5 節・8.1 節・8.2 節から決める。
import assert from 'node:assert/strict'
import { chmodSync, utimesSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { adapter, builtRepository, core, mapFile, output, placeExample, release, sourceRepository, targetsFile } from '../support/example.mjs'
import { evidence, recordTest } from '../support/legacy.mjs'
import { allTargets, assertPassed, assertRejected, at, check, cli, cloned, commit, copyFiles, difference, editJson, editText, explain, filesUnder, git, initialize, launch, readJson, readText, remove, repository, scaffold, sha256, snapshot, temporary, windows, write } from '../support/repo.mjs'

const plan = (root, name = 'example') => cli(root, ['plan', '--name', name])
const build = (root, options) => cli(root, ['build', '--name', 'example', '--apply'], options)
const validate = (root, ...extra) => cli(root, ['validate', '--name', 'example', ...extra])
const source = t => cloned(t, 'source', sourceRepository)
const built = t => cloned(t, 'built', builtRepository)
const generated = root => new Map([...snapshot(root)].filter(([path]) => /^(distributions|docs\/maps)\//.test(path)))

describe('V100-10(a) 同じ入力からは、同じ出力', { concurrency: 6 }, () => {
  test('V100-10(a) 2 回目の生成、別のルート・作業ディレクトリ・ロケール・タイムゾーン・更新時刻・置いた順で、バイト列が同じ', async t => {
    const base = await built(t)
    const wanted = generated(base)
    assert.ok(wanted.size > 60, '比べる配布物がある')

    const again = await build(base)
    assertPassed(again)
    assert.deepEqual(again.data.files, [], '2 回目の生成に、変更が無い')

    const root = join(temporary(t), '別の 場所', '深い', 'ルート')
    write(root, 'README.md', '# 検体\n')
    initialize(root)
    // 置く順を逆にし、更新時刻を散らす。
    const files = filesUnder(base).filter(path => /^(sources|client-adapters)\//.test(path)).reverse()
    for (const [i, path] of files.entries()) {
      write(root, path, readText(base, path))
      utimesSync(at(root, path), new Date(2001, 0, 1 + i), new Date(2001, 0, 1 + i))
    }
    commit(root)
    for (const [cwd, env] of [
      [tmpdir(), { TZ: 'Pacific/Kiritimati', LANG: 'tr_TR.UTF-8', LC_ALL: 'tr_TR.UTF-8', LANGUAGE: 'tr' }],
      [root, { TZ: 'America/Los_Angeles', LANG: 'C', LC_ALL: 'C' }],
      [at(root, 'sources/example'), { TZ: 'UTC', LANG: 'ja_JP.UTF-8', LC_ALL: 'ja_JP.UTF-8' }]
    ]) {
      remove(root, 'distributions')
      remove(root, 'docs')
      assertPassed(await build(root, { cwd, env }))
      assert.deepEqual(difference(wanted, generated(root)), [], JSON.stringify(env))
    }
  })

  test('V100-10(a) 共有の正本を別のルートから渡しても、同じ配布物になる', async t => {
    // tests/fixtures/example を、--root と --shared-root で使うときの形。
    const base = await built(t)
    const root = temporary(t)
    copyFiles(at(base, 'sources/example'), at(root, 'sources/example'))
    copyFiles(at(base, 'client-adapters'), at(root, 'client-adapters'))
    assert.equal((await build(root)).code, 1, '共有の正本が無ければ生成エラー')
    assertPassed(await cli(root, ['build', '--name', 'example', '--shared-root', base, '--apply']))
    assert.deepEqual(difference(generated(base), generated(root)), [])
  })

  test('V100-10(a) 報告する tree SHA は、Git が求める配布ルートの tree SHA と同じ', async t => {
    const root = await built(t)
    // Git は、ディレクトリの名前の後ろに / があるものとして並べる。並びが変わる名前を混ぜる。
    for (const path of ['guide/a.md', 'guide-more.md', 'guide.md', 'guide0.md', 'Guide_2.md', '日本語.md']) write(root, `${core()}/references/${path}`, `# ${path}\n`)
    assertPassed(await build(root))
    commit(root, '並びが変わる名前')
    const { outputs } = (await validate(root)).data.plugins[0]
    for (const target of allTargets) assert.equal(outputs[target].tree, git(root, 'rev-parse', `HEAD:${output(target)}`), target)
  })

  test('V100-10(a) UTF-8・LF・BOM なしで、端末の絶対パス・日時・生成器の版を入れない', async t => {
    const root = await built(t)
    const generator = readJson(repository, `${core('extension-toolkit')}/plugin.json`).version
    for (const target of allTargets) {
      for (const path of filesUnder(at(root, output(target)))) {
        const text = readText(root, `${output(target)}/${path}`)
        const where = `${target}/${path}`
        assert.ok(!text.startsWith('\ufeff') && !text.includes('\r') && !text.includes('\ufffd'), where)
        for (const place of [root, root.replaceAll('\\', '/'), repository, repository.replaceAll('\\', '/')]) assert.ok(!text.includes(place), `${where} に絶対パス`)
        assert.doesNotMatch(text, /\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/, `${where} に日時`)
        if (/^(README\.md|.*plugin\.json|.*hooks\.json)$/.test(path)) assert.ok(!text.includes(generator), `${where} に生成器の版`)
      }
    }
  })

  test('V100-10(a) 正本を変えずに、対応表へ、正本・派生先・生成方法・要約値・mode・依存・対象機能・除外理由を書く', async t => {
    const root = await source(t)
    const before = snapshot(root)
    assertPassed(await build(root))
    const changed = difference(before, snapshot(root)).filter(line => !/^\+ (distributions|docs)(\/|$)/.test(line))
    assert.deepEqual(changed, [], '生成が正本を変えた')
    const map = readJson(root, mapFile())
    assert.deepEqual(map.dependencies, [])
    for (const target of allTargets) {
      const listed = map.files.filter(item => item.targets.includes(target))
      assert.deepEqual(listed.map(item => item.path).sort(), filesUnder(at(root, output(target))), `${target} の全てのファイルが載る`)
      for (const item of listed) {
        assert.equal(item.sha256, sha256(readText(root, `${output(target)}/${item.path}`)), item.path)
        assert.equal(item.mode, '100644')
        assert.ok(item.from && item.how, `${item.path} の正本と生成方法`)
      }
    }
    const launcher = map.files.find(item => item.path === 'scripts/_shared/launch/launch.sh')
    assert.equal(launcher.from, 'sources/_shared/launch/launch.sh')
    assert.ok(!launcher.targets.includes('portable'))
    assert.ok(JSON.stringify(launcher).includes('edit-advice'), '対象機能')
    assert.ok(JSON.stringify(map.outputs.portable).includes('標準版は固有機能を持たない'), '除外理由')
  })
})

// 再生成しても出ないファイルは、プラグインごとの検査か、リポジトリ全体の検査のどちらかで不合格になること。
async function assertSomeRefuse(root, where) {
  const results = [await cli(root, ['validate', '--all']), await check(root)]
  assert.ok(results.some(result => result.code === 1 && result.errors.some(item => item.where.includes(where))), `再生成しても出ない ${where} を、どちらの検査も合格にした\n${results.map(explain).join('\n')}`)
}

describe('V100-10(a) 配布物と対応表の、手編集・残存・欠落', { concurrency: 6 }, () => {
  test('V100-10(a) 何も変えていなければ合格し、違いは種類ごとに見分ける', async t => {
    const root = await built(t)
    assertPassed(await validate(root))
    assertPassed(await check(root), 'リポジトリ全体の検査')
    const wanted = generated(root)
    editText(root, `${output('codex')}/README.md`, text => text + '\n手で足した行。\n')
    write(root, `${output('portable')}/references/old.md`, '# 前の版の資料\n')
    remove(root, `${output('claude-code')}/skills/inspect/references/checks.md`)
    const result = await validate(root)
    assertRejected(result, 'OUTPUT_CHANGED', { where: `${output('codex')}/README.md` })
    assertRejected(result, 'OUTPUT_STALE', { where: `${output('portable')}/references/old.md` })
    assertRejected(result, 'OUTPUT_MISSING', { where: `${output('claude-code')}/skills/inspect/references/checks.md` })
    assert.equal(result.data.plugins[0].verdicts.generated, 'fail')
    // 計画には、追加・変更・削除の予定を対象別に出す（8.1 節）。
    const { files } = (await plan(root)).data
    assert.deepEqual(files.map(({ path, action }) => `${action} ${path}`).sort(), [`add ${output('claude-code')}/skills/inspect/references/checks.md`, `change ${output('codex')}/README.md`, `delete ${output('portable')}/references/old.md`].sort())
    assertPassed(await build(root), '生成し直す')
    assert.deepEqual(difference(wanted, generated(root)), [], '生成し直すと元に戻る')
    assertPassed(await validate(root))
  })

  test('V100-10(a) 正本に誤りがあれば、適用しても、置いてある配布物を変えない', async t => {
    const root = await built(t)
    const wanted = generated(root)
    editJson(root, targetsFile(), data => { data.note = 'メモ' })
    assertRejected(await build(root), 'TARGETS_SCHEMA')
    assert.deepEqual(difference(wanted, generated(root)), [])
  })

  test('V100-10(a) 人が読む表示でも、終了コードと理由コードは JSON と同じ', async t => {
    const root = await built(t)
    const shown = async () => {
      const result = await launch(process.execPath, [scaffold, 'validate', '--name', 'example', '--root', root])
      assert.throws(() => JSON.parse(result.stdout), '人が読む表示')
      return result
    }
    const passed = await shown()
    assert.equal(passed.code, 0)
    assert.match(passed.stdout, /合格/)
    write(root, `${output('portable')}/references/old.md`, '# 前の版の資料\n')
    const failed = await shown()
    assert.equal(failed.code, 1)
    assert.match(failed.stdout, /OUTPUT_STALE .*references\/old\.md/)
    remove(root, `${output('portable')}/references/old.md`)
    git(root, 'branch', '-D', 'main')
    assert.equal((await shown()).code, 2)
  })

  test('V100-10(a) 配布物がまるごと無い、対応表の改変と欠落', async t => {
    const absent = await built(t)
    remove(absent, output('copilot'))
    assertRejected(await validate(absent), ['OUTPUT_ABSENT', 'OUTPUT_MISSING'], { where: output('copilot') })
    const root = await built(t)
    editJson(root, mapFile(), data => { data.files[0].sha256 = '0'.repeat(64) })
    assertRejected(await validate(root), 'MAP_CHANGED', { where: mapFile() })
    remove(root, mapFile())
    assertRejected(await validate(root), 'MAP_CHANGED', { where: mapFile() })
  })

  test('V100-10(a) targets.json に無い配布先の配布物が残っている', async t => {
    const root = await built(t)
    editJson(root, targetsFile(), data => { delete data.targets.copilot })
    assertRejected(await validate(root), 'OUTPUT_STALE', { where: output('copilot') })
    assertPassed(await build(root))
    assert.deepEqual(filesUnder(at(root, output('copilot'))), [], '生成し直すと、指定していない配布先が消える')
  })

  test('V100-10(a) 4 つの配布先に無いディレクトリの下に、配布物がある', async t => {
    const root = await built(t)
    write(root, 'distributions/other-host/example/plugin.json', { name: 'example' })
    await assertSomeRefuse(root, 'distributions/other-host')
  })

  test('V100-10(a) 正本の無いプラグインの配布物が残っている', async t => {
    const root = await built(t)
    copyFiles(at(root, output('codex')), at(root, output('codex', 'removed')))
    await assertSomeRefuse(root, output('codex', 'removed'))
  })

  // 実行属性は、Git の索引の mode を正とする（8.2 節の表）。索引だけなら、Windows でも確かめられる。
  test('V100-10(a) 配布物の実行属性（Git の索引）', async t => {
    const root = await built(t)
    git(root, 'update-index', '--chmod=+x', `${output('codex')}/scripts/serve.mjs`)
    assertRejected(await validate(root), ['OUTPUT_MODE', 'MODE_EXECUTABLE'], { where: `${output('codex')}/scripts/serve.mjs` })
  })
  test('V100-10(a) 正本の実行属性（Git の索引）', async t => {
    const root = await built(t)
    git(root, 'update-index', '--chmod=+x', `${core()}/scripts/serve.mjs`)
    assertRejected(await validate(root), ['OUTPUT_MODE', 'MODE_EXECUTABLE'], { where: `${core()}/scripts/serve.mjs` })
  })
  test('V100-10(a) 正本と配布物の実行属性（ファイル）', { skip: windows && 'Windows のファイルに実行属性は無い' }, async t => {
    const root = await built(t)
    chmodSync(at(root, `${output('codex')}/scripts/serve.mjs`), 0o755)
    assertRejected(await validate(root), ['OUTPUT_MODE', 'MODE_EXECUTABLE'], { where: `${output('codex')}/scripts/serve.mjs` })
    chmodSync(at(root, `${core()}/scripts/serve.mjs`), 0o755)
    assertRejected(await plan(root), 'MODE_EXECUTABLE', { where: `${core()}/scripts/serve.mjs` })
  })

  test('V100-10(a) 正本の BOM・CRLF・UTF-8 でない内容・ASCII でない .ps1', async t => {
    const root = await source(t)
    write(root, `${core()}/references/bom.md`, '\ufeff# 資料\n')
    write(root, `${core()}/references/crlf.md`, '# 資料\r\n')
    write(root, `${core()}/references/sjis.md`, Buffer.from([0x23, 0x20, 0x8e, 0x91, 0x97, 0xbf, 0x0a]))
    write(root, `${core()}/scripts/setup/run.ps1`, '# 準備\n')
    const result = await plan(root)
    for (const [code, name] of [['TEXT_BOM', 'bom.md'], ['TEXT_NEWLINE', 'crlf.md'], ['TEXT_ENCODING', 'sjis.md'], ['TEXT_ASCII', 'run.ps1']]) assertRejected(result, code, { where: name })
  })

  test('V100-10(a) 同じ出力への二重定義', async t => {
    const root = await source(t)
    write(root, `${core()}/references/common.md`, '# 共通の資料\n')
    editJson(root, targetsFile(), data => { data.bundle = { references: [{ from: 'references/common.md', to: 'skills/inspect/references/checks.md' }] } })
    assertRejected(await plan(root), ['BUNDLE_INVALID', 'PATH_DUPLICATE'])
  })
})

const required = (data, target) => data.targets[target].required
const targetFaults = {
  '未知のキー': ['TARGETS_SCHEMA', data => { data.note = 'メモ' }],
  '配布先の中の未知のキー': ['TARGETS_SCHEMA', data => { data.targets.codex.note = 'メモ' }],
  '未知の配布先': ['TARGETS_SCHEMA', data => { data.targets['other-host'] = { required: [] } }],
  '未知の formatVersion': ['TARGETS_SCHEMA', data => { data.formatVersion = 2 }],
  'formatVersion の欠落': ['TARGETS_SCHEMA', data => { delete data.formatVersion }],
  '理由の無い unsupported': ['TARGETS_SCHEMA', data => { data.targets.portable.unsupported['hook:edit-advice'] = '' }],
  '分類の漏れ（Skill）': ['ID_UNCLASSIFIED', data => { data.targets.codex.required = required(data, 'codex').filter(id => id !== 'skill:inspect') }],
  '分類の漏れ（MCP サーバー）': ['ID_UNCLASSIFIED', data => { data.targets.portable.required = ['skill:inspect'] }],
  '分類の漏れ（固有機能）': ['ID_UNCLASSIFIED', data => { delete data.targets.portable.unsupported }],
  '必須と任意の重複': ['ID_DUPLICATED', data => { data.targets.codex.optional = ['hook:edit-advice'] }],
  '必須と未対応の重複': ['ID_DUPLICATED', data => { data.targets.codex.unsupported = { 'hook:edit-advice': '試験' } }],
  '許可一覧に無い項目の分類': ['ID_UNKNOWN', data => { required(data, 'codex').push('skill:ghost') }],
  '未定義の機能': ['FEATURE_UNDEFINED', data => { data.features.push('ghost'); for (const entry of Object.values(data.targets)) entry.unsupported = { ...entry.unsupported, 'hook:ghost': '試験' } }],
  '定義の無い MCP サーバー': ['MCP_MISSING', data => { data.mcpServers.push('ghost'); for (const entry of Object.values(data.targets)) entry.required.push('mcp:ghost') }],
  '実体の無い Skill': ['SKILL_MISSING', data => { data.skills.push('ghost'); for (const entry of Object.values(data.targets)) entry.required.push('skill:ghost') }],
  '正本の無い共有スクリプト': ['SHARED_MISSING', data => { data.shared.push('ghost') }],
  '機能が使う共有スクリプトの指定漏れ': ['SHARED_MISSING', data => { data.shared = [] }],
  '名前の不一致': ['NAME_MISMATCH', data => { data.name = 'other' }],
  '無い Skill の制限の宣言': ['ID_UNKNOWN', data => { data.restrictions = { ghost: ['internal'] } }],
  '知らない種類の制限': ['TARGETS_SCHEMA', data => { data.restrictions = { inspect: ['secret'] } }],
  '試験でないファイルを、試験として同梱する宣言': ['BUNDLE_INVALID', data => { data.bundle = { tests: ['scripts/lib/checks.mjs'] } }],
  '無い試験を同梱する宣言': ['BUNDLE_INVALID', data => { data.bundle = { tests: ['scripts/lib/absent.test.mjs'] } }],
  '試験でないファイルを含むフォルダを、試験として同梱する宣言': ['BUNDLE_INVALID', data => { data.bundle = { tests: ['scripts/lib'] } }],
  '無い試験のフォルダを同梱する宣言': ['BUNDLE_INVALID', data => { data.bundle = { tests: ['scripts/lib/tests'] } }],
  '無い資料を複製する宣言': ['BUNDLE_INVALID', data => { data.bundle = { references: [{ from: 'references/absent.md', to: 'skills/inspect/references/absent.md' }] } }],
  'Skill の資料のほかへ複製する宣言': ['BUNDLE_INVALID', data => { data.bundle = { references: [{ from: 'README.md', to: 'references/copy.md' }] } }]
}

describe('V100-10(a) targets.json と、ほかの設定との食い違い', { concurrency: 6 }, () => {
  for (const [title, [code, change]] of Object.entries(targetFaults)) {
    test(`V100-10(a) ${title}`, async t => {
      const root = await source(t)
      editJson(root, targetsFile(), change)
      assertRejected(await plan(root), code)
    })
  }

  test('V100-10(a) plugin.json の名前の不一致と、読めない targets.json', async t => {
    const root = await source(t)
    editJson(root, `${core()}/plugin.json`, data => { data.name = 'other' })
    assertRejected(await plan(root), 'NAME_MISMATCH', { where: 'plugin.json' })
    write(root, targetsFile(), '{ "formatVersion": 1,')
    assertRejected(await plan(root), 'SOURCE_JSON', { where: 'targets.json' })
  })

  test('V100-10(a) 登録の無い必須機能、定義の無い機能の登録', async t => {
    const missing = await source(t)
    editJson(missing, `${adapter('codex')}/hooks.json`, data => { data.features = {} })
    assertRejected(await plan(missing), 'FEATURE_UNREGISTERED', { where: 'codex' })
    const extra = await source(t)
    editJson(extra, `${adapter('codex')}/hooks.json`, data => { data.features.ghost = data.features['edit-advice'] })
    assertRejected(await plan(extra), 'FEATURE_UNEXPECTED', { where: 'codex', detail: 'ghost' })
  })

  test('V100-10(a) 機能に要るファイルの欠落（共通処理、requires、入口）と、共通ファイルの全版での欠落', async t => {
    for (const path of [`${core()}/scripts/hooks/edit-advice.mjs`, `${core()}/scripts/lib/checks.mjs`, `${adapter('claude-code')}/run.mjs`]) {
      const root = await source(t)
      remove(root, path)
      assertRejected(await plan(root), 'FEATURE_FILE', { where: path.split('/').at(-1), message: path })
      // 生成済みの配布物からも同じファイルが無くなり、再生成と一致しても、入力の側で気付くこと（8.2 節）。
      const all = await built(t)
      remove(all, path)
      for (const target of allTargets) remove(all, `${output(target)}/${path.replace(`${core()}/`, '')}`)
      assertRejected(await validate(all), 'FEATURE_FILE', { where: path.split('/').at(-1), message: path })
    }
  })

  test('V100-10(a) アダプターの対象と掲載先の取り違え、置けないファイル', async t => {
    const target = await source(t)
    editJson(target, `${adapter('codex')}/adapter.json`, data => { data.target = 'copilot' })
    assertRejected(await plan(target), 'ADAPTER_MISSING', { where: 'client-adapters/codex' })
    const catalog = await source(t)
    editJson(catalog, `${adapter('codex')}/adapter.json`, data => { data.catalog.file = '.claude-plugin/marketplace.json' })
    assertRejected(await plan(catalog), 'ADAPTER_SCHEMA', { where: 'client-adapters/codex' })
    const overlay = await source(t)
    write(overlay, `${adapter('claude-code')}/skills/notes.txt`, 'メモ\n')
    assertRejected(await plan(overlay), 'LAYOUT_ENTRY', { where: 'skills/notes.txt' })
  })

  test('V100-10(a) adapter.json の未知のキーと、標準版の掲載先', async t => {
    const unknown = await source(t)
    editJson(unknown, `${adapter('codex')}/adapter.json`, data => { data.note = 'メモ' })
    assertRejected(await plan(unknown), 'ADAPTER_SCHEMA', { where: 'codex' })
    const portable = await source(t)
    editJson(portable, `${adapter('portable')}/adapter.json`, data => { data.catalog = { file: '.agents/plugins/marketplace.json', id: 'example-codex-plugins' } })
    assertRejected(await plan(portable), 'ADAPTER_SCHEMA', { where: 'portable' })
  })

  test('V100-10(a) 同じホストの最低対応版が、プラグインの間でそろっていない', async t => {
    const root = await built(t)
    placeExample(root, 'helper')
    await release(root, 'helper')
    assertPassed(await cli(root, ['validate', '--all']))
    editJson(root, `${adapter('codex', 'helper')}/adapter.json`, data => { data.host.minimumVersion = '0.176.0' })
    // 5.5 節では生成エラー。検査だけでなく、生成でも止まること。
    assertRejected(await cli(root, ['validate', '--all']), 'HOST_VERSION')
    assertRejected(await cli(root, ['build', '--all']), 'HOST_VERSION')
  })
})

describe('V100-10(a) 「動作を確認した版」は、配布物に入れない', { concurrency: 6 }, () => {
  const line = '- 動作を確認した版: Claude Code 2.1.358（Windows）\n'
  const table = '\n| ホスト | 動作を確認した版 |\n|---|---|\n| Claude Code | 2.1.358 |\n'
  for (const [title, path, text] of [
    ['正本の README（1 行）', `${core()}/README.md`, line], ['正本の README（表）', `${core()}/README.md`, table], ['アダプターの readme.md', `${adapter('claude-code')}/readme.md`, line],
    ['正本の README（見出しと箇条書き）', `${core()}/README.md`, '\n## 動作を確認した版\n\n- Claude Code 2.1.358\n'], ['補足', `${adapter('claude-code')}/host.md`, line], ['Skill の README', `${core()}/skills/inspect/README.md`, line]
  ]) {
    test(`V100-10(a) ${title}に混ざった状態は不合格`, async t => {
      const root = await source(t)
      editText(root, path, before => `${before.trimEnd()}\n${text}`)
      assertRejected(await plan(root), 'VERIFIED_VERSION')
    })
  }

  test('V100-10(a) 実測を記録しても、変わるのは台帳とルートの README だけで、配布物は変わらない', async t => {
    const root = await built(t)
    const before = generated(root)
    await recordTest(root, 'example', evidence(root, 'example', { targets: ['claude-code'] }))
    write(root, '.claude-plugin/marketplace.json', { name: 'example-claude-plugins', owner: { name: 'Example Publisher' }, plugins: [{ name: 'example', source: './distributions/claude-code/example', description: '検体' }] })
    assertPassed(await cli(root, ['sync-readme', '--name', 'example', '--target', 'claude-code', '--apply']))
    assert.ok(readText(root, 'README.md').includes('2.1.358'), 'ルートの README には、動作を確認した版を出す')
    assertPassed(await build(root))
    assert.deepEqual(difference(before, generated(root)), [])
    assertPassed(await validate(root))
  })
})
