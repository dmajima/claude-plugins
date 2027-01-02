// V100-10(a) 取り込み（import）と取り込み直し。期待値は、設計書 1.3 節・3 章・5.5 節・8.1 節・11.1 節と、ADR 0003 から決める。
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { relativeLinks, splitSkill } from '../support/oracle.mjs'
import { adapter, core, ledgerFile, output, setVersion, targetsFile } from '../support/example.mjs'
import { changeLegacy, claudeCatalog, codexCatalog, importPlugin, importedRepository, legacyRepository, legacyRoot, logo, prepareImport } from '../support/legacy.mjs'
import { allTargets, assertPassed, assertRejected, assertUnchanged, at, cli, cloned, commit, difference, editJson, editText, explain, filesUnder, git, has, launch, readJson, readText, remove, snapshot, windows, write } from '../support/repo.mjs'

const legacy = t => cloned(t, 'legacy', legacyRepository)
const imported = t => cloned(t, 'imported', importedRepository)
const validate = (root, name) => cli(root, ['validate', '--name', name])
const build = async (root, name) => assertPassed(await cli(root, ['build', '--name', name, '--apply']), `${name} の生成`)
const skill = `${core('mini')}/skills/mini/SKILL.md`
const legacySkill = `${legacyRoot('mini')}/skills/mini/SKILL.md`
const ours = root => filesUnder(root).filter(path => /^(sources\/(?!_shared)|client-adapters\/)/.test(path))

describe('V100-10(a) 取り込み', { concurrency: 6 }, () => {
  test('V100-10(a) 最小の検体: 正本とアダプターと台帳だけを書き、旧構成・カタログ・README を変えない', async t => {
    const root = await legacy(t)
    const before = snapshot(root)
    const preview = await cli(root, ['import', '--name', 'mini'])
    assertPassed(preview)
    assertUnchanged(before, snapshot(root), 'プレビューが書いた')
    assertPassed(await importPlugin(root, 'mini'))
    assert.deepEqual(difference(before, snapshot(root)).filter(line => !/^\+ (sources|client-adapters|docs)(\/|$)/.test(line)), [], '対象の外を変えた')

    const manifest = readJson(root, `${core('mini')}/plugin.json`)
    assert.equal(manifest.$schema, 'https://agent-plugins.org/schemas/1.0.0/plugin.schema.json')
    assert.deepEqual([manifest.name, manifest.version, manifest.license, manifest.author], ['mini', '1.2.0', 'MIT', { name: 'Example Publisher' }])
    // 説明の共通の既定は Codex 用の文面。Claude Code 用は上書きに置く。分類は manifest から外す。
    assert.equal(manifest.description, 'mini の Codex 向けの説明')
    assert.ok(!('category' in manifest))
    const claude = readJson(root, `${adapter('claude-code', 'mini')}/adapter.json`)
    assert.equal(claude.display.description, 'mini の Claude Code 向けの説明')
    assert.equal(claude.display.category, 'documentation')
    const codex = readJson(root, `${adapter('codex', 'mini')}/adapter.json`)
    assert.equal(codex.display.displayName, '検体 mini')
    assert.equal(codex.display.category, 'Productivity')
    assert.deepEqual(codex.display.interface.defaultPrompt, ['mini を使ってください。'])

    const { plugin, events } = readJson(root, ledgerFile('mini'))
    assert.equal(plugin, 'mini')
    assert.equal(events.length, 1)
    assert.equal(events[0].type, 'imported')
    assert.deepEqual(events[0].source, { commit: git(root, 'rev-parse', 'main'), tree: git(root, 'rev-parse', 'main:plugins/mini'), version: '1.2.0' })
    assert.equal(events[0].frozen.files, filesUnder(at(root, legacyRoot('mini'))).length)
    assert.match(events[0].frozen.digest, /^[0-9a-f]{64}$/)
  })

  test('V100-10(a) 取り込んだ後は、版を上げて承認待ちを書けば合格する。実測は求めない（11.3 節）', async t => {
    const root = await imported(t)
    assertPassed(await validate(root, 'mini'))
  })

  test('V100-10(a) 取り込みだけでは、既存の 2 ホストの公開範囲を広げない（1.3 節）', async t => {
    const root = await legacy(t)
    for (const name of ['mini', 'full']) {
      assertPassed(await importPlugin(root, name))
      const grown = (await validate(root, name)).items.filter(item => item.code === 'SCOPE_UNDECLARED').map(item => item.detail)
      assert.deepEqual(grown.filter(item => /^(claude-code|codex)\//.test(item)), [], name)
    }
    const { targets } = readJson(root, targetsFile('full'))
    assert.ok(targets.codex.required.includes('skill:compose'))
    for (const skill of ['skill:helper', 'skill:keeper']) assert.ok(skill in targets.codex.unsupported && targets['claude-code'].required.includes(skill), `Codex に公開していなかった ${skill}`)
  })

  test('V100-10(a) BOM・CRLF を除き、スクリプトを移し、バイナリは変えない', async t => {
    const root = await legacy(t)
    assertPassed(await importPlugin(root, 'full'))
    for (const path of ours(root).filter(item => !item.endsWith('.png'))) {
      const data = readFileSync(at(root, path))
      assert.ok(!data.includes(Buffer.from([0xef, 0xbb, 0xbf])) && !data.includes(13), path)
    }
    assert.deepEqual(readFileSync(at(root, `${core('full')}/skills/compose/assets/logo.png`)), logo)
    const files = filesUnder(at(root, core('full')))
    assert.deepEqual(files.filter(path => /(^|\/)references\/(scripts|hosts)\//.test(path)), [], '旧い置き場が残った')
    for (const path of ['scripts/lib/part.mjs', 'scripts/report/summary.mjs', 'scripts/report/count.py', 'scripts/setup/requirements.txt', 'skills/compose/scripts/output/render.mjs', 'skills/compose/evals/case-01_basic.md']) assert.ok(files.includes(path), path)
  })

  test('V100-10(a) リポジトリのルートからの綴りは、実在するものを正本の場所へ直し、決められないものは人に知らせる', async t => {
    const root = await legacy(t)
    const result = await importPlugin(root, 'full')
    assertPassed(result)
    assert.deepEqual(readText(root, `${core('full')}/skills/compose/evals/case-02_paths.md`).trim().split('\n').slice(2), [
      '- node sources/full/core/scripts/report/summary.mjs', '- sources/full/core/skills/compose/ を見る', '- client-adapters/claude-code/full/commands/run-full.md。',
      '- client-adapters/claude-code/full/host.md', '- sources/full/core/README.md.', '- plugins/full/references/new.md を足す', '- .agent/.local/plugins/full/settings.json', '- plugins/mini/skills/mini/SKILL.md',
      "- import './sources/full/core/scripts/lib/part.mjs'", '- node plugins/mini/references/scripts/x.mjs', '- plugins/full/references/scripts/none.mjs',
      '- <リポジトリ>/plugins/full/README.md', '- https://example.com/tree/main/plugins/full', '- plugins/full-extra/README.md'
    ])
    // 旧構成の置き場（references/scripts/ など）が残る行は、人が確かめる（docs/restructure/migration.md の 2 章）。ほかのプラグインの分も、切り替えると無くなる。前に何か付いた綴りと URL は、書き換えずに知らせる。
    assert.deepEqual(result.data.review.filter(item => item.path.endsWith('case-02_paths.md')).map(item => item.line), [8, 12, 13, 14, 15])
  })

  test('V100-10(a) ホスト固有の項目をアダプターへ移し、制限を宣言し、表せない配布先から外す', async t => {
    const root = await legacy(t)
    assertPassed(await importPlugin(root, 'full'))
    const standard = ['name', 'description', 'license', 'compatibility', 'metadata']
    for (const name of ['compose', 'keeper']) assert.ok(splitSkill(readText(root, `${core('full')}/skills/${name}/SKILL.md`)).keys.every(key => standard.includes(key)), name)
    const overlay = name => readJson(root, `${adapter('claude-code', 'full')}/skills/${name}.json`).frontmatter
    assert.deepEqual(overlay('compose'), { trigger: ['構成の依頼'], 'allowed-tools': ['Read', 'Bash(node:*)'] })
    assert.equal(overlay('keeper')['user-invocable'], false)
    assert.match(String(overlay('keeper')['disallowed-tools']), /Write.*Edit/)
    const { restrictions, targets } = readJson(root, targetsFile('full'))
    assert.deepEqual([...restrictions.keeper].sort(), ['deny-tools', 'internal'])
    assert.deepEqual(Object.keys(restrictions), ['keeper'])
    assert.ok(targets['claude-code'].required.includes('skill:keeper'))
    for (const target of ['portable', 'codex']) assert.ok('skill:keeper' in targets[target].unsupported, target)

    assert.deepEqual(splitSkill(readText(root, `${core('full')}/agents/reader.md`)).keys, ['name', 'description'])
    const role = readJson(root, `${adapter('claude-code', 'full')}/agents/reader.json`).frontmatter
    assert.equal(role.model, 'sonnet')
    assert.match(String(role.tools), /Read.*Grep/)
    assert.ok(has(root, `${adapter('claude-code', 'full')}/commands/run-full.md`))
    assert.ok(!filesUnder(at(root, core('full'))).some(path => path.startsWith('commands/')))
  })

  test('V100-10(a) 取り込んだものは生成でき、全ての相対リンクが、どの配布物でも解決する', async t => {
    const root = await legacy(t)
    assertPassed(await importPlugin(root, 'full'))
    await build(root, 'full')
    for (const target of allTargets) {
      const base = at(root, output(target, 'full'))
      const files = filesUnder(base)
      for (const path of files.filter(item => item.endsWith('.md'))) {
        for (const { link, target: to } of relativeLinks(path, readFileSync(join(base, path), 'utf8'))) assert.ok(files.includes(to) || files.some(item => item.startsWith(`${to}/`)), `${target} の ${path} のリンク ${link}`)
      }
      assert.ok(!files.some(path => /(^|\/)evals\//.test(path)), target)
    }
    // 補足の実体は、配布先ごとに旧構成のホスト別の資料から当てる。
    assert.match(readText(root, `${output('claude-code', 'full')}/references/host.md`), /質問は選択画面で行う/)
    assert.match(readText(root, `${output('codex', 'full')}/references/host.md`), /Codex の補足/)
    assert.ok(readText(root, `${output('codex', 'full')}/skills/compose/SKILL.md`).includes('](../../references/host.md)'))
    assert.deepEqual(readJson(root, `${output('codex', 'full')}/plugin.json`).extensions['com.openai'].interface.defaultPrompt, ['full を使ってください。'])
  })

  // 置き場の変わるスクリプトは、同じ結果を出すか、人が確かめる箇所として知らせること。黙って壊れたままにしない。
  for (const [title, command, from, to] of [
    ['プラグインの Node.js スクリプト', process.execPath, 'references/scripts/report/summary.mjs', 'scripts/report/summary.mjs'],
    ['Skill の Node.js スクリプト', process.execPath, 'skills/compose/references/scripts/output/render.mjs', 'skills/compose/scripts/output/render.mjs'],
    // Windows の PowerShell から動かすと、名前だけの bash は WSL のものに当たる。
    ['Bash スクリプト', windows ? 'C:\\Program Files\\Git\\bin\\bash.exe' : '/bin/bash', 'references/scripts/report/first-line.sh', 'scripts/report/first-line.sh']
  ]) {
    test(`V100-10(a) 相対パスを持つ${title}は、配布物でも同じ結果になるか、確かめる箇所として知らせる`, async t => {
      const root = await legacy(t)
      const result = await importPlugin(root, 'full')
      assertPassed(result)
      await build(root, 'full')
      const shell = from.endsWith('.sh')
      const run = path => launch(command, [shell ? at(root, path).replaceAll('\\', '/') : at(root, path)])
      const before = await run(`${legacyRoot('full')}/${from}`)
      assert.equal(before.code, 0, `検体の誤り: ${before.stderr}`)
      const after = await run(`${output('claude-code', 'full')}/${to}`)
      const told = result.data.review.filter(item => item.path === from)
      if (after.code !== 0 || after.stdout !== before.stdout) assert.ok(told.length, `動かなくなったのに、知らせていない: ${after.stderr.slice(0, 400)}`)
      else if (!shell) assert.equal(after.stdout, before.stdout)
    })
  }

  test('V100-10(a) 取り込んで作る Copilot CLI 版の README に、未実測であることを書かない（5.2 節）', async t => {
    const root = await legacy(t)
    assertPassed(await importPlugin(root, 'mini'))
    await build(root, 'mini')
    const lines = readText(root, `${output('copilot', 'mini')}/README.md`).split('\n')
    assert.deepEqual(lines.filter(line => /未実測|実機/.test(line) && !/macOS/.test(line)), [])
  })

  test('V100-10(a) 自分の位置からルートを数える Python と、変換しないフックを、人が確かめる箇所として知らせる', async t => {
    const root = await legacy(t)
    const { data } = await importPlugin(root, 'full')
    for (const path of ['references/scripts/report/count.py', 'adapters/claude-code.json', 'adapters/codex.json']) assert.ok(data.review.some(item => item.path === path), path)
  })

  test('V100-10(a) 片方のホストだけに出していた旧構成は、もう片方の既存のホストへ広げない（1.3 節）', async t => {
    for (const [gone, kept] of [['.codex-plugin', 'claude-code'], ['.claude-plugin', 'codex']]) {
      const root = await legacy(t)
      git(root, 'checkout', '-q', 'main')
      remove(root, `${legacyRoot('mini')}/${gone}`)
      const file = gone === '.codex-plugin' ? codexCatalog : claudeCatalog
      editJson(root, file, data => { data.plugins = data.plugins.filter(entry => entry.name !== 'mini') })
      commit(root, '片方だけに出す')
      git(root, 'checkout', '-q', 'work')
      git(root, 'merge', '-q', '--no-edit', 'main')
      assertPassed(await importPlugin(root, 'mini'))
      const { targets } = readJson(root, targetsFile('mini'))
      assert.ok(kept in targets && !((kept === 'codex' ? 'claude-code' : 'codex') in targets), Object.keys(targets).join('、'))
      await build(root, 'mini')
    }
  })

  test('V100-10(a) 旧構成にリンクか実行属性のファイルがあれば、取り込まない', async t => {
    for (const [mode, name] of [['120000', 'link.md'], ['100755', 'run.sh']]) {
      const root = await legacy(t)
      git(root, 'checkout', '-q', 'main')
      write(root, 'blob.txt', '../../../outside.md')
      const oid = git(root, 'hash-object', '-w', 'blob.txt')
      remove(root, 'blob.txt')
      git(root, 'update-index', '--add', '--cacheinfo', `${mode},${oid},${legacyRoot('mini')}/references/${name}`)
      git(root, 'commit', '-q', '-m', name)
      git(root, 'reset', '-q', '--hard')
      git(root, 'checkout', '-q', 'work')
      git(root, 'merge', '-q', '--no-edit', 'main')
      const result = await importPlugin(root, 'mini')
      assert.equal(result.code, 1, `${mode}\n${explain(result)}`)
      assert.ok(!has(root, 'sources/mini'), '断った取り込みが書いた')
    }
  })

  test('V100-10(a) 旧構成に無いプラグインと、既に別の正本がある場合は、何も書かずに断る', async t => {
    const root = await legacy(t)
    const before = snapshot(root)
    assert.equal((await importPlugin(root, 'absent')).code, 1)
    assertUnchanged(before, snapshot(root))
    write(root, skill, '別に書いてあった内容\n')
    const mixed = snapshot(root)
    assert.equal((await importPlugin(root, 'mini')).code, 1)
    assertUnchanged(mixed, snapshot(root), '衝突したのに書いた')
  })
})

describe('V100-10(a) 取り込み直し', { concurrency: 6 }, () => {
  test('V100-10(a) 旧構成が変わっていなければ、何度実行しても変わらない', async t => {
    const root = await imported(t)
    const before = snapshot(root)
    const result = await importPlugin(root, 'mini')
    assertPassed(result)
    assert.deepEqual(result.data.files, [])
    assertUnchanged(before, snapshot(root))
  })

  test('V100-10(a) 凍結した旧構成が変わったら不合格になり、取り込み直すと、手を入れた内容を残して変更が入る', async t => {
    const root = await imported(t)
    // 新構成で書き足したもの。
    editText(root, skill, text => text.replace('1. 対象を確かめる。', '1. 対象を確かめる。手で直した手順。'))
    write(root, `${core('mini')}/references/by-hand.md`, '# 手で足した資料\n')
    write(root, `${core('mini')}/features.json`, { formatVersion: 1, features: {} })
    write(root, 'sources/_shared/number/number.mjs', '// 採番\n')
    editJson(root, targetsFile('mini'), data => { data.shared = ['number'] })
    await build(root, 'mini')
    commit(root, '手を入れた')
    const main = changeLegacy(root, () => {
      editText(root, legacySkill, text => text.replace('- 無し。', '- 旧構成で足した参照。'))
      editText(root, `${legacyRoot('mini')}/skills/mini/README.md`, text => `${text}\n旧構成で足した説明。\n`)
      write(root, `${legacyRoot('mini')}/references/fresh.md`, '# 旧構成で足した資料\n')
    })
    assertRejected(await validate(root, 'mini'), 'FROZEN_CHANGED', { where: legacyRoot('mini') })

    const events = readJson(root, ledgerFile('mini')).events
    assertPassed(await importPlugin(root, 'mini'))
    const text = readText(root, skill)
    assert.ok(text.includes('手で直した手順') && text.includes('旧構成で足した参照'), '同じファイルの別の箇所は併合する')
    assert.match(readText(root, `${core('mini')}/skills/mini/README.md`), /旧構成で足した説明/)
    assert.equal(readText(root, `${core('mini')}/references/fresh.md`), '# 旧構成で足した資料\n')
    assert.equal(readText(root, `${core('mini')}/references/by-hand.md`), '# 手で足した資料\n')
    assert.deepEqual(readJson(root, `${core('mini')}/features.json`), { formatVersion: 1, features: {} })
    assert.deepEqual(readJson(root, targetsFile('mini')).shared, ['number'])
    assert.equal(readJson(root, `${core('mini')}/plugin.json`).version, '1.2.1', '上げた版を戻さない')

    const next = readJson(root, ledgerFile('mini')).events
    assert.deepEqual(next.slice(0, events.length), events, '既存の記録')
    assert.equal(next.length, events.length + 1)
    assert.equal(next.at(-1).type, 'imported')
    assert.equal(next.at(-1).source.commit, main)
    assert.notEqual(next.at(-1).frozen.digest, events[0].frozen.digest)
    assert.ok(!(await validate(root, 'mini')).items.some(item => item.code === 'FROZEN_CHANGED'))
  })

  test('V100-10(a) 同じ箇所が両方で変わっていたら、衝突しないファイルも含めて、何も書かずに止まる', async t => {
    const root = await imported(t)
    editText(root, skill, text => text.replace('2. 結果を書く。', '2. 手で直した手順。'))
    commit(root, '手を入れた')
    changeLegacy(root, () => {
      editText(root, legacySkill, text => text.replace('2. 結果を書く。', '2. 旧構成で直した手順。'))
      editText(root, `${legacyRoot('mini')}/skills/mini/README.md`, text => `${text}\n旧構成で足した説明。\n`)
      write(root, `${legacyRoot('mini')}/references/fresh.md`, '# 旧構成で足した資料\n')
    })
    const before = snapshot(root)
    const result = await importPlugin(root, 'mini')
    assert.equal(result.code, 1, explain(result))
    assert.ok(result.stdout.includes(skill), '衝突した箇所を知らせる')
    assertUnchanged(before, snapshot(root), '衝突したのに書いた')
  })

  test('V100-10(a) JSON の別々の項目は併合し、同じ項目が両方で変わっていたら止まる', async t => {
    const root = await imported(t)
    editJson(root, `${core('mini')}/plugin.json`, data => { data.keywords = ['mini', '手で足した語'] })
    commit(root, '手を入れた')
    changeLegacy(root, () => { for (const host of ['.claude-plugin', '.codex-plugin']) editJson(root, `${legacyRoot('mini')}/${host}/plugin.json`, data => { data.homepage = 'https://example.com/mini' }) })
    assertPassed(await importPlugin(root, 'mini'))
    const manifest = readJson(root, `${core('mini')}/plugin.json`)
    assert.equal(manifest.homepage, 'https://example.com/mini')
    assert.ok(manifest.keywords.includes('手で足した語'))

    editJson(root, `${core('mini')}/plugin.json`, data => { data.homepage = 'https://example.com/by-hand' })
    commit(root, '手を入れた')
    changeLegacy(root, () => { for (const host of ['.claude-plugin', '.codex-plugin']) editJson(root, `${legacyRoot('mini')}/${host}/plugin.json`, data => { data.homepage = 'https://example.com/legacy' }) })
    const before = snapshot(root)
    assert.equal((await importPlugin(root, 'mini')).code, 1)
    assertUnchanged(before, snapshot(root))
  })

  test('V100-10(a) 旧構成の版が上がっていても、手で上げた版より下げない', async t => {
    for (const [legacyVersion, byHand] of [['1.2.5', '1.3.0'], ['1.4.0', '1.3.0']]) {
      const root = await imported(t)
      setVersion(root, byHand, 'mini')
      commit(root, '版を上げた')
      changeLegacy(root, () => {
        for (const host of ['.claude-plugin', '.codex-plugin']) editJson(root, `${legacyRoot('mini')}/${host}/plugin.json`, data => { data.version = legacyVersion })
        editText(root, `${legacyRoot('mini')}/skills/mini/README.md`, text => `${text}\n旧構成で足した説明。\n`)
      })
      const before = snapshot(root)
      const result = await importPlugin(root, 'mini')
      if (result.code === 1) assertUnchanged(before, snapshot(root), '止まったのに書いた')
      else assert.equal(readJson(root, `${core('mini')}/plugin.json`).version, byHand)
    }
  })

  test('V100-10(a) 旧構成で消えたファイルは、手を入れていなければ消し、手を入れていれば止まる', async t => {
    const setup = async change => {
      const root = await legacy(t)
      git(root, 'checkout', '-q', 'main')
      write(root, `${legacyRoot('mini')}/references/old.md`, '# 前からある資料\n')
      commit(root, '資料を足した')
      git(root, 'checkout', '-q', 'work')
      git(root, 'merge', '-q', '--no-edit', 'main')
      await prepareImport(root, 'mini', '1.2.1')
      change?.(root)
      commit(root, '手を入れた')
      changeLegacy(root, () => remove(root, `${legacyRoot('mini')}/references/old.md`))
      return root
    }
    const clean = await setup()
    assertPassed(await importPlugin(clean, 'mini'))
    assert.ok(!has(clean, `${core('mini')}/references/old.md`))
    const edited = await setup(root => editText(root, `${core('mini')}/references/old.md`, text => `${text}\n手で足した行。\n`))
    const before = snapshot(edited)
    assert.equal((await importPlugin(edited, 'mini')).code, 1)
    assertUnchanged(before, snapshot(edited))
  })

  test('V100-10(a) 新構成で外したファイルは、旧構成が変わっていなければ外したまま、変わっていれば止まる', async t => {
    const root = await imported(t)
    const note = `${legacyRoot('mini')}/references/note.md`
    changeLegacy(root, () => write(root, note, '# 資料\n'))
    assertPassed(await importPlugin(root, 'mini'))
    remove(root, `${core('mini')}/references/note.md`)
    commit(root, '取り込み直し、資料を手で外した')
    changeLegacy(root, () => editText(root, `${legacyRoot('mini')}/skills/mini/README.md`, text => `${text}\n旧構成で足した説明。\n`))
    assertPassed(await importPlugin(root, 'mini'))
    assert.ok(!has(root, `${core('mini')}/references/note.md`), '外したファイルが戻った')
    assert.match(readText(root, `${core('mini')}/skills/mini/README.md`), /旧構成で足した説明/)
    commit(root, '取り込み直し')
    changeLegacy(root, () => editText(root, note, text => `${text}\n変えた。\n`))
    const before = snapshot(root)
    assert.equal((await importPlugin(root, 'mini')).code, 1)
    assertUnchanged(before, snapshot(root))
  })

  test('V100-10(a) コミットしていない旧構成の変更も、凍結の検査で見つける', async t => {
    const root = await imported(t)
    editText(root, legacySkill, text => `${text}\n直した。\n`)
    assertRejected(await validate(root, 'mini'), 'FROZEN_CHANGED', { where: legacyRoot('mini') })
  })
})
