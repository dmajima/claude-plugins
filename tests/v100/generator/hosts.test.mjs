// V100-06(a) ホスト拡張。期待値は、設計書 5 章の表・5.1〜5.3 節・5.5 節・1.2 節の要素の表・1.3 節の共有スクリプトの規則から決める。
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { describe, test } from 'node:test'
import { join } from 'node:path'
import { pathToFileURL } from 'node:url'
import { splitSkill } from '../support/oracle.mjs'
import { adapter, builtRepository, core, output, placeExample, sourceRepository, targetsFile } from '../support/example.mjs'
import { allTargets, assertPassed, assertRejected, at, cli, cloned, editJson, editText, explain, filesUnder, native, readJson, readText, remove, sha256, write } from '../support/repo.mjs'

const { inspectOutput } = await import(pathToFileURL(join(native, 'inspect.mjs')))
const { Report } = await import(pathToFileURL(join(native, 'reasons.mjs')))

const plan = root => cli(root, ['plan', '--name', 'example'])
const build = root => cli(root, ['build', '--name', 'example', '--apply'])
const validate = root => cli(root, ['validate', '--name', 'example'])
const source = t => cloned(t, 'source', sourceRepository)
const built = t => cloned(t, 'built', builtRepository)
const filesOf = (root, target) => filesUnder(join(root, output(target)))
const manifestOf = { portable: 'plugin.json', codex: 'plugin.json', copilot: 'plugin.json', 'claude-code': '.claude-plugin/plugin.json' }
const hooksOf = { codex: 'com.openai/hooks/hooks.json', copilot: 'com.github.copilot/hooks/hooks.json', 'claude-code': 'hooks/hooks.json' }

// 5 章の表の「置かないもの（混入は生成エラー）」
const forbidden = {
  portable: ['com.openai/hooks/hooks.json', 'com.example/data.json', '.claude-plugin/plugin.json', '.codex-plugin/plugin.json', 'hooks.json', 'hooks/hooks.json', 'commands/check.md'],
  codex: ['.codex-plugin/plugin.json', 'hooks.json', 'hooks/hooks.json', '.claude-plugin/plugin.json', 'commands/check.md'],
  copilot: ['hooks.json', 'hooks/hooks.json', '.claude-plugin/plugin.json', '.codex-plugin/plugin.json', 'commands/check.md', 'com.github.copilot/commands/check.md'],
  'claude-code': ['plugin.json', 'mcp.json', 'com.openai/hooks/hooks.json', 'com.github.copilot/hooks/hooks.json', '.codex-plugin/plugin.json']
}

describe('V100-06(a) 置かないものと、必須のファイル', { concurrency: 6 }, () => {
  for (const [target, paths] of Object.entries(forbidden)) {
    test(`V100-06(a) ${target} に置かないものの混入`, async t => {
      const root = await built(t)
      for (const path of paths) write(root, `${output(target)}/${path}`, path.endsWith('.json') ? { name: 'example' } : '# 混入\n')
      const result = await validate(root)
      for (const path of paths) assertRejected(result, ['LAYOUT_FORBIDDEN', 'OUTPUT_STALE'], { where: `${output(target)}/${path}`, message: path })
    })

    // 生成差分とは別に、配布物だけを見る検査が、5 章の表のとおりに見分けること。
    test(`V100-06(a) ${target} の配布物だけを見る検査が、混入と欠落を見分ける`, async t => {
      const root = await built(t)
      const files = new Map(filesOf(root, target).map(path => [path, readFileSync(at(root, `${output(target)}/${path}`))]))
      const inspect = change => {
        const next = new Map(files)
        change(next)
        const report = new Report()
        inspectOutput(target, 'example', next, report)
        return report.items.filter(item => item.severity === 'error')
      }
      assert.deepEqual(inspect(() => {}), [], '正しい配布物')
      for (const path of paths) assert.ok(inspect(next => next.set(path, Buffer.from('{}\n'))).some(item => item.code === 'LAYOUT_FORBIDDEN' && item.where.endsWith(path)), `混入 ${path}`)
      for (const path of [manifestOf[target], 'README.md', 'LICENSE']) assert.ok(inspect(next => next.delete(path)).some(item => item.code === 'LAYOUT_REQUIRED' && item.where.endsWith(path)), `欠落 ${path}`)
    })
  }

  test('V100-06(a) 標準版の manifest への extensions の混入', async t => {
    const root = await built(t)
    editJson(root, `${output('portable')}/plugin.json`, data => { data.extensions = { 'com.openai': {} } })
    assertRejected(await validate(root), ['LAYOUT_FORBIDDEN', 'OUTPUT_CHANGED'], { where: `${output('portable')}/plugin.json` })
  })

  test('V100-06(a) 置かないものを、正本やアダプターから混ぜようとする', async t => {
    for (const path of [
      ...['hooks.json', 'hooks/hooks.json', 'commands/check.md', '.claude-plugin/plugin.json', '.codex-plugin/plugin.json', 'com.openai/hooks/hooks.json', '.mcp.json', 'targets.json', 'scripts/_shared/launch/launch.sh', 'references/host.md', 'assets/icon.svg'].map(path => `${core()}/${path}`),
      `${adapter('portable')}/hooks.json`, `${adapter('portable')}/run.mjs`, `${adapter('portable')}/commands/check.md`, `${adapter('codex')}/commands/check.md`, `${adapter('codex')}/agents/inspector.json`,
      `${adapter('copilot')}/commands/check.md`, `${adapter('claude-code')}/notes.txt`
    ]) {
      const root = await source(t)
      write(root, path, path.endsWith('.json') ? { formatVersion: 1, features: {} } : '検体\n')
      const result = await plan(root)
      assert.equal(result.code, 1, `${path} を断ること\n${explain(result)}`)
    }
  })

  for (const target of allTargets) {
    test(`V100-06(a) ${target} の必須のファイルの欠落`, async t => {
      const root = await built(t)
      const missing = [manifestOf[target], 'README.md', 'LICENSE', 'skills/inspect/SKILL.md', target === 'claude-code' ? '.mcp.json' : 'mcp.json', ...(hooksOf[target] ? [hooksOf[target], hooksOf[target].replace('hooks.json', 'run.mjs'), 'scripts/_shared/launch/launch.sh'] : [])]
      for (const path of missing) remove(root, `${output(target)}/${path}`)
      const result = await validate(root)
      for (const path of missing) assertRejected(result, ['OUTPUT_MISSING', 'LAYOUT_REQUIRED'], { where: `${output(target)}/${path}`, message: path })
    })
  }

  test('V100-06(a) 必須のファイルが、正本とアダプターに無い', async t => {
    for (const [path, codes] of [
      [`${core()}/LICENSE`, 'LAYOUT_REQUIRED'], [`${core()}/README.md`, 'LAYOUT_REQUIRED'], [`${core()}/plugin.json`, 'LAYOUT_REQUIRED'], [`${adapter('codex')}/adapter.json`, 'LAYOUT_REQUIRED'],
      [`${adapter('codex')}/readme.md`, 'LAYOUT_REQUIRED'], [`${adapter('codex')}/run.mjs`, 'FEATURE_FILE'], [`${adapter('codex')}/hooks.json`, 'FEATURE_UNREGISTERED'], [adapter('codex'), 'ADAPTER_MISSING']
    ]) {
      const root = await source(t)
      remove(root, path)
      assertRejected(await plan(root), codes, { message: path })
    }
  })
})

// 配布物だけを見る検査に渡す欠陥。[配布先, 欠陥, 変え方, 理由コード]。変え方は、ファイルの Map を書き換える。
const rewrite = (path, change) => files => files.set(path, Buffer.from(change(files.get(path).toString('utf8'))))
const rewriteJson = (path, change) => rewrite(path, before => { const value = JSON.parse(before); return JSON.stringify(change(value) ?? value) })
const put = (path, content = '検体\n') => files => files.set(path, Buffer.from(content))
const drop = path => files => files.delete(path)
const codexHook = change => rewriteJson('com.openai/hooks/hooks.json', value => { change(value.hooks.PreToolUse[0].hooks[0], value) })
const claudeServer = change => rewriteJson('.mcp.json', value => { change(value.mcpServers['local-inspector']) })
const outputFaults = [
  ['portable', 'JSON として読めない manifest', rewrite('plugin.json', () => '{'), 'SOURCE_JSON'],
  ['portable', '標準に無い項目', rewriteJson('plugin.json', value => { value.displayName = '検査' }), 'MANIFEST_SCHEMA'],
  ['portable', 'ディレクトリと違う名前', rewriteJson('plugin.json', value => { value.name = 'other' }), 'NAME_MISMATCH'],
  ['portable', '固有の拡張', rewriteJson('plugin.json', value => { value.extensions = { 'com.openai': {} } }), 'LAYOUT_FORBIDDEN'],
  ['portable', 'フックのランチャー', put('scripts/_shared/launch/launch.sh'), 'LAYOUT_FORBIDDEN'],
  ['portable', '評価ケース', put('skills/inspect/evals/case-01.md'), 'LAYOUT_FORBIDDEN'],
  ['portable', '宣言の無い単体試験', put('scripts/lib/checks.test.mjs'), 'LAYOUT_FORBIDDEN'],
  ['portable', 'サーバー単位の拡張', rewriteJson('mcp.json', value => { value.mcpServers['local-inspector'].extensions = {} }), 'MCP_SCHEMA'],
  ['portable', 'manifest と違う版の mcp.json', rewriteJson('mcp.json', value => { value.$schema = value.$schema.replace('1.0.0', '1.1.0') }), 'MCP_SCHEMA'],
  ['portable', 'JSON として読めない mcp.json', rewrite('mcp.json', () => '{'), 'SOURCE_JSON'],
  ['portable', '解決できないリンク', rewrite('skills/inspect/SKILL.md', before => before + '\n[資料](references/absent.md)\n'), 'REFERENCE_BROKEN'],
  ['portable', '外を指すリンク', rewrite('skills/inspect/SKILL.md', before => before + '\n[資料](../../../absent.md)\n'), 'REFERENCE_FORM'],
  ['portable', 'ディレクトリと違う Skill の名前', rewrite('skills/inspect/SKILL.md', before => before.replace('name: inspect', 'name: other')), 'SKILL_NAME'],
  ['codex', 'com.openai のほかの名前空間', rewriteJson('plugin.json', value => { value.extensions['com.example'] = {} }), 'LAYOUT_FORBIDDEN'],
  ...['displayName', 'shortDescription', 'longDescription', 'developerName', 'category'].map(key => ['codex', `interface の ${key} の欠落`, rewriteJson('plugin.json', value => { delete value.extensions['com.openai'].interface[key] }), 'INTERFACE_FIELD']),
  ['codex', 'homepage があるのに websiteUrl が無い interface', rewriteJson('plugin.json', value => { value.homepage = 'https://example.com' }), 'INTERFACE_FIELD'],
  ['codex', 'manifest に無い hooks の指定', rewriteJson('plugin.json', value => { delete value.extensions['com.openai'].hooks }), 'HOOK_HANDLER'],
  ['codex', '指す先の無い hooks の指定', files => { for (const name of ['hooks.json', 'run.mjs', 'launch.txt']) files.delete('com.openai/hooks/' + name) }, 'HOOK_HANDLER'],
  ['codex', '登録の無い入口', drop('com.openai/hooks/hooks.json'), 'HOOK_HANDLER'],
  ['claude-code', '登録の無い、ランチャーの読む一覧', files => { for (const name of ['hooks.json', 'run.mjs']) files.delete('hooks/' + name) }, 'HOOK_HANDLER'],
  ['codex', 'JSON として読めない登録', rewrite('com.openai/hooks/hooks.json', () => '{'), 'SOURCE_JSON'],
  ['codex', '空の登録', rewrite('com.openai/hooks/hooks.json', () => '{ "hooks": {} }'), 'HOOK_HANDLER'],
  ['codex', 'ランチャーを通さない起動', codexHook(item => { item.command = 'node "${PLUGIN_ROOT}/com.openai/hooks/run.mjs"' }), 'HOOK_HANDLER'],
  ['codex', '絶対パスでないインタープリター', codexHook(item => { item.command = item.command.replace('/bin/bash', 'bash') }), 'HOOK_HANDLER'],
  ['codex', '助言なのに止める指定', codexHook(item => { item.onFailure = 'block' }), 'HOOK_HANDLER'],
  ['codex', 'onFailure の欠落', codexHook(item => { delete item.onFailure }), 'HOOK_HANDLER'],
  ['codex', '入口の欠落', drop('com.openai/hooks/run.mjs'), 'FEATURE_FILE'],
  ...['launch.sh', 'launch.ps1', 'entry.mjs', 'reasons.txt'].map(name => ['codex', `ランチャーの ${name} の欠落`, drop(`scripts/_shared/launch/${name}`), 'FEATURE_FILE']),
  ['codex', 'ランチャーの読む一覧の欠落', drop('com.openai/hooks/launch.txt'), 'FEATURE_FILE'],
  ...Object.entries({ '終わりの行の無い': 'plugin example\n', '別の名前の': 'plugin other\nend\n', '登録の無い機能の目印のある': 'plugin example\nmarker other PreToolUse .agent/.local/plugins/example/x.json\nend\n', 'ほかのプラグインの場所を見る': 'plugin example\nmarker edit-advice PreToolUse .agent/.local/plugins/other/x.json\nend\n' })
    .map(([label, text]) => ['codex', `${label}一覧`, put('com.openai/hooks/launch.txt', text), 'HOOK_HANDLER']),
  ['codex', '登録と違うイベントを渡す行', codexHook(item => { item.command = item.command.replace(/ PreToolUse$/, ' Stop') }), 'HOOK_HANDLER'],
  ['codex', 'イベントを渡さない行', codexHook(item => { item.command = item.command.replace(/ PreToolUse$/, '') }), 'HOOK_HANDLER'],
  ['codex', '行に書いた目印', codexHook(item => { item.command += ' ".agent/.local/plugins/example/x.json"' }), 'HOOK_HANDLER'],
  ['codex', '名前空間の中の、使わない置き場', put('com.openai/notes.md'), 'LAYOUT_FORBIDDEN'],
  ['codex', 'フックの置き場の余分なファイル', put('com.openai/hooks/extra.mjs'), 'LAYOUT_FORBIDDEN'],
  ['copilot', '固有の役割定義', put('com.github.copilot/agents/a.md'), 'LAYOUT_FORBIDDEN'],
  ['claude-code', '標準の mcp.json の形のままの sse', claudeServer(value => { value.type = 'sse' }), 'MCP_SSE'],
  ['claude-code', 'cwd の指定', claudeServer(value => { value.cwd = '${CLAUDE_PLUGIN_ROOT}' }), 'MCP_CLAUDE_CWD'],
  ['claude-code', '2 変数以外の展開', claudeServer(value => { value.args.push('${HOME}') }), 'MCP_CLAUDE_VARIABLE'],
  ['claude-code', 'JSON として読めない .mcp.json', rewrite('.mcp.json', () => '{'), 'SOURCE_JSON']
]

test('V100-06(a) 配布物だけを見る検査が、固有形式の欠陥を 1 つずつ見分ける', async t => {
  const root = await built(t)
  const original = Object.fromEntries(allTargets.map(target => [target, new Map(filesOf(root, target).map(path => [path, readFileSync(at(root, `${output(target)}/${path}`))]))]))
  for (const [target, title, change, code] of outputFaults) {
    const files = new Map(original[target])
    change(files)
    const report = new Report()
    inspectOutput(target, 'example', files, report)
    const found = report.items.filter(item => item.severity === 'error').map(item => item.code)
    assert.ok(found.includes(code), `${target}: ${title} を ${code} で不合格にする（実際: ${found.join('、') || '合格'}）`)
  }
})

describe('V100-06(a) 配布先ごとの構成', { concurrency: 6 }, () => {
  test('V100-06(a) 標準版に、固有の登録・項目・ランチャーが無い', async t => {
    const root = await built(t)
    const files = filesOf(root, 'portable')
    assert.deepEqual(files.filter(path => /^(com\.|hooks|commands|\.)/.test(path) || path.startsWith('scripts/_shared/launch/')), [])
    assert.deepEqual(Object.keys(readJson(root, `${output('portable')}/plugin.json`)).sort(), ['$schema', 'author', 'description', 'keywords', 'license', 'name', 'version'])
    assert.deepEqual(splitSkill(readText(root, `${output('portable')}/skills/inspect/SKILL.md`)).keys, ['name', 'description', 'compatibility'])
    assert.deepEqual(splitSkill(readText(root, `${output('portable')}/agents/inspector.md`)).keys, ['name', 'description'])
  })

  test('V100-06(a) SKILL.md の本文・同梱資料・スクリプトは全ての配布物で同じで、1.2 節の要素がそろう', async t => {
    const root = await built(t)
    const common = ['LICENSE', 'README.md', 'references/host.md', 'agents/inspector.md', 'skills/inspect/SKILL.md', 'skills/inspect/README.md', 'skills/inspect/references/checks.md', 'skills/inspect/assets/report-template.md', 'skills/inspect/scripts/inspect.mjs', 'scripts/serve.mjs', 'scripts/lib/checks.mjs']
    for (const target of allTargets) {
      const files = filesOf(root, target)
      for (const path of common) assert.ok(files.includes(path), `${target} の ${path}`)
      assert.ok(!files.some(path => /(^|\/)evals\//.test(path)), `${target} に評価ケースがある`)
      assert.equal(readText(root, `${output(target)}/references/host.md`), readText(root, `${adapter(target)}/host.md`), `${target} の補足`)
    }
    const same = path => new Set(allTargets.map(target => sha256(readText(root, `${output(target)}/${path}`))))
    for (const path of common.filter(item => !['README.md', 'references/host.md', 'agents/inspector.md', 'skills/inspect/SKILL.md'].includes(item))) assert.equal(same(path).size, 1, path)
    for (const path of ['skills/inspect/SKILL.md', 'agents/inspector.md']) assert.equal(new Set(allTargets.map(target => splitSkill(readText(root, `${output(target)}/${path}`)).body)).size, 1, `${path} の本文`)
  })

  test('V100-06(a) 役割定義の付与情報・コマンド・ホスト固有の項目は、Claude Code 版にだけ出る', async t => {
    const root = await built(t)
    const agent = splitSkill(readText(root, `${output('claude-code')}/agents/inspector.md`))
    assert.ok(agent.keys.includes('model') && agent.keys.includes('tools'))
    assert.ok(filesOf(root, 'claude-code').includes('commands/check.md'))
    for (const target of ['portable', 'codex', 'copilot']) {
      assert.deepEqual(splitSkill(readText(root, `${output(target)}/agents/inspector.md`)).keys, ['name', 'description'], target)
      assert.ok(!filesOf(root, target).some(path => path.includes('commands/')), target)
      assert.ok(!splitSkill(readText(root, `${output(target)}/skills/inspect/SKILL.md`)).keys.includes('argument-hint'), target)
    }
  })

  test('V100-06(a) 固有機能を出さない Copilot CLI 版は、補足・frontmatter・README を除いて標準版と同じ（5.2 節）', async t => {
    const root = await source(t)
    editJson(root, targetsFile(), data => { data.targets.copilot = structuredClone(data.targets.portable) })
    assertPassed(await build(root))
    assert.deepEqual(filesOf(root, 'copilot'), filesOf(root, 'portable'))
    const differ = filesOf(root, 'portable').filter(path => sha256(readText(root, `${output('portable')}/${path}`)) !== sha256(readText(root, `${output('copilot')}/${path}`)))
    assert.deepEqual(differ.filter(path => !['README.md', 'references/host.md'].includes(path) && !/SKILL\.md$/.test(path)), [])
  })

  test('V100-06(a) 役割定義の正本に、name と description のほかの項目や、ファイル名と違う名前を書けない', async t => {
    for (const change of [text => text.replace('\n---\n\n', '\nmodel: sonnet\n---\n\n'), text => text.replace('name: inspector', 'name: checker'), text => text.replace(/^description:.*$/m, 'description: ""')]) {
      const root = await source(t)
      editText(root, `${core()}/agents/inspector.md`, change)
      const result = await plan(root)
      assert.ok(result.code === 1 && result.errors.some(item => item.where.includes('agents/inspector.md')), explain(result))
    }
  })

  test('V100-06(a) README の差し込み位置の欠落と重複、アダプターに無い対象の付与情報は生成エラー', async t => {
    const root = await source(t)
    editText(root, `${core()}/README.md`, text => text.replace('<!-- generated:host -->', '').replace('<!-- generated:requirements -->', '<!-- generated:requirements -->\n\n<!-- generated:requirements -->'))
    assert.equal((await plan(root)).errors.filter(item => item.code === 'README_MARKER').length > 0, true)
    const ghost = await source(t)
    write(ghost, `${adapter('claude-code')}/skills/ghost.json`, { formatVersion: 1, frontmatter: { 'argument-hint': '対象' } })
    write(ghost, `${adapter('claude-code')}/agents/ghost.json`, { formatVersion: 1, frontmatter: { model: 'sonnet' } })
    const result = await plan(ghost)
    for (const path of ['skills/ghost.json', 'agents/ghost.json']) assertRejected(result, 'ID_UNKNOWN', { where: path })
  })

  test('V100-06(a) そのホストが持たない frontmatter の項目と、書式に合わない重ね方は生成エラー', async t => {
    const root = await source(t)
    write(root, `${adapter('claude-code')}/skills/inspect.json`, { formatVersion: 1, frontmatter: { 'no-such-field': 'x' } })
    write(root, `${adapter('claude-code')}/agents/inspector.json`, { formatVersion: 1, frontmatter: { permissionMode: 'bypassPermissions' } })
    write(root, `${adapter('codex')}/skills/inspect.json`, { formatVersion: 1, frontmatter: { 'allowed-tools': ['Read'] } })
    write(root, `${adapter('copilot')}/skills/inspect.json`, { frontmatter: {} })
    const result = await plan(root)
    assertRejected(result, 'OVERLAY_FIELD', { where: 'claude-code/example/skills/inspect.json' })
    assertRejected(result, 'OVERLAY_FIELD', { where: 'claude-code/example/agents/inspector.json' })
    assertRejected(result, 'OVERLAY_FIELD', { where: 'codex/example/skills/inspect.json' })
    assertRejected(result, 'OVERLAY_SCHEMA', { where: 'copilot/example/skills/inspect.json' })
  })

  // 構造規約の 3 節・4 節・6 節
  test('V100-06(a) 決まりに無い置き場（正本の直下、Skill の直下、スクリプトの置き場）は生成エラー', async t => {
    const root = await source(t)
    const layout = ['teams/team.md', 'templates/a.md', 'docs/a.md', 'shared/a.md', 'notes.txt', 'skills/inspect/notes.txt', 'skills/inspect/docs/a.md', 'skills/note.md', 'agents/notes.txt']
    const scripts = ['references/scripts/run.mjs', 'skills/inspect/references/scripts/run.mjs', 'scripts/knowledge/a.md', 'scripts/bin/run.sh', 'scripts/py/run.py', 'skills/inspect/scripts/setup/setup.sh', 'skills/inspect/scripts/requirements.txt']
    for (const path of [...layout, ...scripts]) write(root, `${core()}/${path}`, '検体\n')
    write(root, 'sources/example/notes.txt', '検体\n')
    write(root, `${adapter('claude-code')}/commands/Bad_Name.md`, '---\ndescription: 検体\n---\n\n本文。\n')
    const result = await plan(root)
    for (const path of ['teams', 'templates', 'docs', 'shared', 'notes.txt', 'skills/inspect/notes.txt', 'skills/inspect/docs', 'skills/note.md', 'agents/notes.txt']) assertRejected(result, 'LAYOUT_ENTRY', { where: `${core()}/${path}`, message: path })
    for (const path of scripts) assertRejected(result, 'LAYOUT_SCRIPTS', { where: `${core()}/${path}`, message: path })
    assertRejected(result, 'LAYOUT_ENTRY', { where: 'sources/example/notes.txt' })
    assertRejected(result, 'LAYOUT_ENTRY', { where: 'commands/Bad_Name.md' })
  })

  test('V100-06(a) 同梱の単体試験は、宣言したものだけが入る', async t => {
    const root = await source(t)
    write(root, `${core()}/scripts/lib/checks.test.mjs`, '// 試験\n')
    write(root, `${core()}/scripts/lib/doctor.test.mjs`, '// 自己診断\n')
    editJson(root, targetsFile(), data => { data.bundle = { tests: ['scripts/lib/doctor.test.mjs'] } })
    assertPassed(await build(root))
    for (const target of allTargets) assert.deepEqual(filesOf(root, target).filter(path => path.endsWith('.test.mjs')), ['scripts/lib/doctor.test.mjs'], target)
  })

  test('V100-06(a) 試験のフォルダを宣言すると、その下の全部が入り、ほかの試験は入らない', async t => {
    const root = await source(t)
    // 名前の頭が同じだけの、隣のフォルダ（tests と tests-old）は別のもの。
    const doctor = ['scripts/doctor/tests/README.md', 'scripts/doctor/tests/fixtures/a.json', 'scripts/doctor/tests/run.mjs']
    for (const path of doctor) write(root, `${core()}/${path}`, path.endsWith('.json') ? '{}\n' : '自己診断\n')
    for (const path of ['scripts/lib/tests/other.mjs', 'scripts/doctor/check.test.mjs', 'scripts/doctor/tests-old/a.test.mjs']) write(root, `${core()}/${path}`, '// 試験\n')
    editJson(root, targetsFile(), data => { data.bundle = { tests: ['scripts/doctor/tests'] } })
    assertPassed(await build(root))
    for (const target of allTargets) {
      assert.deepEqual(filesOf(root, target).filter(path => path.startsWith('scripts/doctor/')).sort(), doctor, target)
      assert.ok(!filesOf(root, target).includes('scripts/lib/tests/other.mjs'), target)
    }
  })

  test('V100-06(a) 複数の Skill をまたぐ評価（core/evals/）も、配布物に入れない', async t => {
    const root = await source(t)
    write(root, `${core()}/evals/case-01_all.md`, '# 評価\n')
    assertPassed(await build(root))
    for (const target of allTargets) assert.deepEqual(filesOf(root, target).filter(path => /(^|\/)evals\//.test(path)), [], target)
  })

  test('V100-06(a) README の動作要件に、最低対応版・ランタイム・依存・使えない機能が出る', async t => {
    const root = await source(t)
    placeExample(root, 'helper')
    editJson(root, targetsFile(), data => { data.dependencies = ['helper'] })
    assertPassed(await build(root))
    const text = target => readText(root, `${output(target)}/README.md`)
    for (const [target, version] of [['codex', '0.175.0'], ['copilot', '1.0.129'], ['claude-code', '2.1.295']]) assert.ok(text(target).includes(version), target)
    for (const target of allTargets) {
      assert.match(text(target), /Node\.js/, target)
      assert.match(text(target), /macOS/, target)
      assert.ok(!/<!-- generated:/.test(text(target)), `${target} に差し込み位置が残った`)
    }
    // 依存の宣言は、Claude Code 版では manifest へ、ほかのホストでは README の動作要件へ出す。
    for (const target of ['portable', 'codex', 'copilot']) {
      assert.ok(text(target).includes('helper'), target)
      assert.ok(!('dependencies' in readJson(root, `${output(target)}/plugin.json`)), target)
    }
    assert.deepEqual(readJson(root, `${output('claude-code')}/.claude-plugin/plugin.json`).dependencies, ['helper'])
    assert.ok(text('portable').includes('edit-advice'), '標準版で使えない機能')
  })

  test('V100-06(a) Claude Code の manifest は、専用の形式で、分類とフックの登録を持たない', async t => {
    const root = await built(t)
    const manifest = readJson(root, `${output('claude-code')}/.claude-plugin/plugin.json`)
    assert.equal(manifest.name, 'example')
    assert.equal(manifest.version, '0.1.0')
    assert.equal(manifest.license, 'MIT')
    assert.deepEqual(manifest.author, { name: 'Example Publisher' })
    assert.equal(manifest.description, readJson(root, `${adapter('claude-code')}/adapter.json`).display.description, '説明の上書き')
    for (const key of ['$schema', 'category', 'hooks', 'extensions', 'mcpServers', 'displayName']) assert.ok(!(key in manifest), key)
  })
})

describe('V100-06(a) Codex の interface', { concurrency: 6 }, () => {
  const codex = root => readJson(root, `${output('codex')}/plugin.json`)

  test('V100-06(a) 導出される全ての項目を出す（homepage なし）', async t => {
    const root = await built(t)
    const manifest = codex(root)
    assert.deepEqual(manifest.extensions, {
      'com.openai': {
        interface: {
          displayName: '変更検査', shortDescription: manifest.description, longDescription: manifest.description, developerName: 'Example Publisher', category: 'Productivity',
          defaultPrompt: ['このプラグインを配布前に検査してください。']
        },
        hooks: './com.openai/hooks/hooks.json'
      }
    })
    assert.equal(manifest.description, readJson(root, `${core()}/plugin.json`).description)
  })

  test('V100-06(a) homepage があれば websiteUrl を出し、表示名の既定は名前、説明の上書きは全ての説明に効く', async t => {
    const root = await source(t)
    editJson(root, `${core()}/plugin.json`, data => { data.homepage = 'https://example.com/example' })
    editJson(root, `${adapter('codex')}/adapter.json`, data => {
      delete data.display.displayName
      data.display.description = 'Codex だけの説明'
    })
    assertPassed(await build(root))
    const manifest = codex(root)
    const { interface: shown } = manifest.extensions['com.openai']
    assert.equal(shown.websiteUrl, 'https://example.com/example')
    assert.equal(shown.displayName, 'example')
    assert.deepEqual([manifest.description, shown.shortDescription, shown.longDescription], Array(3).fill('Codex だけの説明'))
    assert.equal(readJson(root, `${output('portable')}/plugin.json`).description, readJson(root, `${core()}/plugin.json`).description, '標準版は共通の既定のまま')
    assert.ok(!JSON.stringify(readJson(root, `${output('portable')}/plugin.json`)).includes('変更検査'), '標準版に表示名は出さない')
  })

  test('V100-06(a) フックを出さない Codex 版でも interface はそろい、hooks の指定は無い', async t => {
    const root = await source(t)
    editJson(root, targetsFile(), data => { data.targets.codex = { required: ['skill:inspect', 'mcp:local-inspector'], unsupported: { 'hook:edit-advice': '試験のため' } } })
    assertPassed(await build(root))
    const extension = codex(root).extensions['com.openai']
    for (const key of ['displayName', 'shortDescription', 'longDescription', 'developerName', 'category']) assert.ok(extension.interface[key], key)
    assert.ok(!('hooks' in extension))
    assert.ok(!filesOf(root, 'codex').some(path => path.startsWith('com.openai/')))
  })

  // 5.5 節の表: 開発者名と Web サイトは上書き不可。
  for (const [key, value] of [['developerName', '別の作者'], ['websiteUrl', 'https://example.org/other']]) {
    test(`V100-06(a) ${key} は、アダプターから上書きできない`, async t => {
      const root = await source(t)
      editJson(root, `${core()}/plugin.json`, data => { data.homepage = 'https://example.com/example' })
      editJson(root, `${adapter('codex')}/adapter.json`, data => { data.display.interface[key] = value })
      const result = await build(root)
      if (result.code === 0) assert.notEqual(codex(root).extensions['com.openai'].interface[key], value, `上書きした値が、断られずに出た\n${explain(result)}`)
    })
  }

  test('V100-06(a) 分類（category）の欠落と、導出される項目の欠落は不合格', async t => {
    for (const target of ['codex', 'claude-code']) {
      const root = await source(t)
      editJson(root, `${adapter(target)}/adapter.json`, data => { delete data.display.category })
      assertRejected(await plan(root), 'ADAPTER_SCHEMA', { where: target })
    }
    const root = await built(t)
    editJson(root, `${output('codex')}/plugin.json`, data => { delete data.extensions['com.openai'].interface.developerName })
    assert.equal((await validate(root)).code, 1)
  })

  test('V100-06(a) 版・名前・作者・ライセンス・キーワードは、アダプターから上書きできない', async t => {
    for (const target of ['codex', 'claude-code']) {
      for (const [key, value] of [['version', '9.9.9'], ['name', 'other'], ['license', 'Apache-2.0'], ['author', { name: '別の作者' }], ['keywords', ['other']]]) {
        const root = await source(t)
        editJson(root, `${adapter(target)}/adapter.json`, data => { data.manifest = { [key]: value } })
        assert.equal((await plan(root)).code, 1, `${target} の ${key}`)
      }
    }
  })
})

describe('V100-06(a) フックの登録', { concurrency: 6 }, () => {
  // 各ホストの登録を { event, matcher, item } の並びにする。
  const handlers = (root, target) => {
    const value = readJson(root, `${output(target)}/${hooksOf[target]}`)
    return Object.entries(value.hooks).flatMap(([event, groups]) => groups.flatMap(group => target === 'copilot' ? [{ event, matcher: group.matcher, item: group }] : group.hooks.map(item => ({ event, matcher: group.matcher, item }))))
  }
  const powershell = 'C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe '

  test('V100-06(a) 決めた場所に 1 回だけ登録し、絶対パスのインタープリターからランチャーを起こす', async t => {
    const root = await built(t)
    for (const [target, event, matcher] of [['claude-code', 'PreToolUse', 'Edit|Write|NotebookEdit'], ['codex', 'PreToolUse', 'apply_patch'], ['copilot', 'preToolUse', undefined]]) {
      const found = handlers(root, target)
      assert.equal(found.length, 1, target)
      assert.equal(found[0].event, event)
      assert.equal(found[0].matcher, matcher)
      const { item } = found[0]
      const line = target === 'copilot' ? item.bash : item.command
      assert.ok(line.startsWith('/bin/bash -p "'), `${target}: ${line}`)
      assert.match(line, new RegExp(`/scripts/_shared/launch/launch\\.sh" advice "[^"]+/run\\.mjs" edit-advice ${event}$`), target)
      // ランチャーは、入口と同じフォルダの一覧から、プラグインの名前と目印を読む（contracts.md の 5 章）。
      assert.equal(readText(root, `${output(target)}/${hooksOf[target].replace('hooks.json', 'launch.txt')}`), 'plugin example\nend\n', target)
      if (target !== 'claude-code') assert.ok((target === 'copilot' ? item.powershell : item.commandWindows).startsWith(powershell), target)
      // 助言は、どのホストでも通す側に倒す。打ち切りは、3 機能と同じ 15 秒を明示する（6.4 節）。
      if (target !== 'copilot') assert.equal(item.onFailure, 'continue', target)
      assert.equal(target === 'copilot' ? item.timeoutSec : item.timeout, 15, target)
      assert.deepEqual(filesOf(root, target).filter(path => /hooks\.json$/.test(path)), [hooksOf[target]], target)
      assert.deepEqual(filesOf(root, target).filter(path => /run\.mjs$/.test(path)), [hooksOf[target].replace('hooks.json', 'run.mjs')], target)
    }
    const copilot = readJson(root, `${output('copilot')}/${hooksOf.copilot}`)
    assert.equal(copilot.version, 1)
    for (const key of ['exec', 'args', 'command']) assert.ok(!(key in handlers(root, 'copilot')[0].item), key)
    assert.ok(!('extensions' in readJson(root, `${output('copilot')}/plugin.json`)))
  })

  for (const [title, groups] of [
    ['同じ matcher の組が 2 つ', [{ matcher: 'Edit', hooks: [{ type: 'command', timeout: 15 }] }, { matcher: 'Edit', hooks: [{ type: 'command', timeout: 15 }] }]],
    ['1 つの組に同じ処理が 2 つ', [{ matcher: 'Edit', hooks: [{ type: 'command', timeout: 15 }, { type: 'command', timeout: 15 }] }]],
    ['matcher が重なる組（Write で 2 回動く）', [{ matcher: 'Edit|Write', hooks: [{ type: 'command', timeout: 15 }] }, { matcher: 'Write|NotebookEdit', hooks: [{ type: 'command', timeout: 15 }] }]]
  ]) {
    test(`V100-06(a) 同じ機能が 1 回のイベントで 2 回出る登録を断る（${title}）`, async t => {
      const root = await source(t)
      editJson(root, `${adapter('claude-code')}/hooks.json`, data => { data.features['edit-advice'] = { PreToolUse: groups } })
      assertRejected(await plan(root), 'HOOK_HANDLER')
    })
  }

  test('V100-06(a) manifest から、既定の hooks/hooks.json を重ねて登録しない', async t => {
    const root = await source(t)
    editJson(root, `${adapter('claude-code')}/adapter.json`, data => { data.manifest = { hooks: './hooks/hooks.json' } })
    assertRejected(await plan(root), 'MANIFEST_FIELD')
  })

  test('V100-06(a) 未対応にした機能は、アダプターに登録が残っていても出さず、専用の共有スクリプトも出さない', async t => {
    const root = await source(t)
    editJson(root, targetsFile(), data => { data.targets.copilot = { required: ['skill:inspect', 'mcp:local-inspector'], unsupported: { 'hook:edit-advice': '未実測' } } })
    // どの対象で有効にするかは targets.json だけで決め、生成器は、必須・任意とした機能の登録だけを出す（1.3 節、5.5 節）。
    assertPassed(await build(root))
    assert.deepEqual(filesOf(root, 'copilot').filter(path => path.startsWith('com.') || path.startsWith('scripts/_shared/')), [])
    for (const target of ['codex', 'claude-code']) assert.ok(filesOf(root, target).includes('scripts/_shared/launch/launch.sh'), target)
  })

  test('V100-06(a) 出す機能と出さない機能があるとき、出す機能の登録だけを合成する', async t => {
    const root = await source(t)
    editJson(root, `${core()}/features.json`, data => { data.features['stop-advice'] = { ...data.features['edit-advice'], summary: '応答の終わりに知らせる' } })
    editJson(root, `${adapter('claude-code')}/hooks.json`, data => { data.features['stop-advice'] = { Stop: [{ hooks: [{ type: 'command', timeout: 15 }] }] } })
    editJson(root, `${adapter('codex')}/hooks.json`, data => { data.features['stop-advice'] = { Stop: [{ hooks: [{ type: 'command', timeout: 15 }] }] } })
    editJson(root, targetsFile(), data => {
      data.features.push('stop-advice')
      data.targets['claude-code'].required.push('hook:stop-advice')
      for (const target of ['portable', 'codex', 'copilot']) data.targets[target].unsupported = { ...data.targets[target].unsupported, 'hook:stop-advice': '試験のため' }
    })
    assertPassed(await build(root))
    assert.deepEqual(handlers(root, 'claude-code').map(item => item.event).sort(), ['PreToolUse', 'Stop'])
    assert.deepEqual(handlers(root, 'codex').map(item => item.event), ['PreToolUse'])
  })

  test('V100-06(a) Skill の手順からも呼ぶ共有スクリプトは、全ての対象に複製する', async t => {
    const root = await source(t)
    write(root, 'sources/_shared/number/number.mjs', '// 採番\n')
    editJson(root, targetsFile(), data => { data.shared.push('number') })
    assertPassed(await build(root))
    for (const target of allTargets) assert.ok(filesOf(root, target).includes('scripts/_shared/number/number.mjs'), target)
    assert.ok(!filesOf(root, 'portable').some(path => path.startsWith('scripts/_shared/launch/')), '標準版のランチャー')
  })

  test('V100-06(a) 機能を出さない対象に、専用の共有スクリプトが混ざった状態', async t => {
    const root = await built(t)
    for (const name of ['launch.sh', 'launch.ps1', 'entry.mjs']) write(root, `${output('portable')}/scripts/_shared/launch/${name}`, readText(root, `sources/_shared/launch/${name}`))
    assertRejected(await validate(root), ['LAYOUT_FORBIDDEN', 'OUTPUT_STALE'], { where: `${output('portable')}/scripts/_shared/launch/` })
  })

  // 起動の行と失敗のときの扱いは、種類から生成器が決める（6.4 節、ADR-105）。打ち切りの秒数は、必ず書く。
  test('V100-06(a) アダプターの登録の形の誤りは生成エラー', async t => {
    const group = (item, extra = {}) => ({ PreToolUse: [{ matcher: 'Edit', hooks: [{ type: 'command', timeout: 15, ...item }], ...extra }] })
    const cases = {
      '手で書いた command': group({ command: 'node run.mjs' }), '手で書いた onFailure': group({ onFailure: 'block' }), 'command でない種類': group({ type: 'prompt' }), '打ち切りの秒数の欠落': group({ timeout: undefined }),
      '0 秒の打ち切り': group({ timeout: 0 }), '組の知らない項目': group({}, { note: 'メモ' }), '空の組': { PreToolUse: [{ matcher: 'Edit', hooks: [] }] }, '正規表現として読めない matcher': { PreToolUse: [{ matcher: '(', hooks: [{ type: 'command', timeout: 15 }] }] }
    }
    for (const [title, events] of Object.entries(cases)) {
      const root = await source(t)
      editJson(root, `${adapter('claude-code')}/hooks.json`, value => { value.features['edit-advice'] = events })
      assertRejected(await plan(root), 'HOOK_HANDLER', { where: 'client-adapters/claude-code', message: title })
    }
    const root = await source(t)
    editJson(root, `${adapter('copilot')}/hooks.json`, value => { value.features['edit-advice'] = { preToolUse: [{ type: 'command' }] } })
    assertRejected(await plan(root), 'HOOK_HANDLER', { where: 'client-adapters/copilot', message: 'Copilot CLI の打ち切りの秒数の欠落' })
  })

  test('V100-06(a) 標準版への登録、そのホストに無いイベント、Copilot CLI の守りは生成エラー', async t => {
    const portable = await source(t)
    editJson(portable, targetsFile(), data => { data.targets.portable = { required: ['skill:inspect', 'mcp:local-inspector', 'hook:edit-advice'] } })
    assert.equal((await plan(portable)).code, 1, '標準版はフックを持たない')
    const event = await source(t)
    editJson(event, `${adapter('codex')}/hooks.json`, data => { data.features['edit-advice'] = { NotificationShown: [{ hooks: [{ type: 'command', timeout: 15 }] }] } })
    assertRejected(await plan(event), 'HOOK_EVENT')
    const guard = await source(t)
    editJson(guard, `${core()}/features.json`, data => { data.features['edit-advice'] = { ...data.features['edit-advice'], kind: 'guard', markers: 'always' } })
    assertRejected(await plan(guard), 'GUARD_UNSUPPORTED', { where: 'copilot' })
  })
})
