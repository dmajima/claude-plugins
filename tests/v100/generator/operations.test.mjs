// V100-10(a)・V100-13(a) 掲載と台帳の操作のうち、独立したレビューで抜けていた経路。
// 期待値は、設計書 5.4 節・8.1 節・8.2 節・8.3 節・9.2 節・11.1〜11.4 節の文面と、指摘の根拠から決めた。
import assert from 'node:assert/strict'
import { describe, test } from 'node:test'
import { adapter, core, ledgerFile, output, setVersion, targetsFile } from '../support/example.mjs'
import { claudeCatalog, codexCatalog, copilotCatalog, evidence, importedRepository, legacyRepository, legacyRoot, recordTest, switchedRepository } from '../support/legacy.mjs'
import { assertPassed, assertRejected, assertUnchanged, check, cli, cloned, commit, editJson, editText, explain, git, has, placedTrees, readJson, readText, remove, snapshot, write } from '../support/repo.mjs'

const imported = t => cloned(t, 'imported', importedRepository)
const switched = t => cloned(t, 'switched', switchedRepository)
const validate = (root, name = 'mini') => cli(root, ['validate', '--name', name])
const change = (root, ...args) => cli(root, [args[0], '--name', 'mini', ...args.slice(1), '--apply'])
const record = (root, type, body, ...extra) => cli(root, ['record', '--name', 'mini', '--type', type, '--input', '-', ...extra, '--apply'], { input: JSON.stringify(body) })
const build = async (root, name = 'mini') => assertPassed(await cli(root, ['build', '--name', name, '--apply']), '生成')
const events = root => readJson(root, ledgerFile('mini')).events
const verdicts = async root => (await validate(root)).data.plugins[0].verdicts
const coded = (result, code) => result.items.filter(item => item.code === code)
async function refused(root, run, pattern, message) {
  const before = snapshot(root)
  const result = await run()
  assert.equal(result.code, 1, `${message}\n${explain(result)}`)
  assert.match(result.stdout + result.stderr, pattern, message)
  assertUnchanged(before, snapshot(root), `断ったのに書いた: ${message}`)
}
// 正本を直して、新しい版の配布物を作る。
async function revise(root, version, text = '直した説明。') {
  editText(root, `${core('mini')}/skills/mini/README.md`, before => `${before}\n${text}\n`)
  setVersion(root, version, 'mini')
  await build(root)
}

describe('V100-10(a) コミットしていない内容を消さない', { concurrency: 4 }, () => {
  async function ready(t) {
    const root = await imported(t)
    await recordTest(root, 'mini', evidence(root, 'mini'))
    write(root, '.gitignore', '/.agent/.local/\n*.local\n')
    commit(root, '実測')
    return root
  }
  test('V100-10(a) 切替は、旧構成の下に未追跡・除外・編集中のファイルがあれば止まる', async t => {
    for (const [path, text] of [['my-notes.txt', '書きかけ\n'], ['settings.local', '手元の設定\n'], ['README.md', '編集中\n']]) {
      const root = await ready(t)
      write(root, `${legacyRoot('mini')}/${path}`, text)
      await refused(root, () => change(root, 'switch'), /コミットしていない/, path)
      assert.equal(readText(root, `${legacyRoot('mini')}/${path}`), text)
    }
  })
  test('V100-10(a) 差し替えは、正本とアダプターの未コミットの内容を消さずに止まる', async t => {
    for (const path of [`${core('mini')}/skills/mini/README.md`, `${core('mini')}/references/draft-note.md`, `${adapter('codex', 'mini')}/readme.md`]) {
      const root = await switched(t)
      const from = git(root, 'rev-parse', 'HEAD')
      write(root, path, '書きかけ\n')
      await refused(root, () => change(root, 'withdraw', '--mode', 'replace', '--due', '2099-01-31', '--from', from, '--version', '1.2.9', '--reason', '試験'), /コミットしていない/, path)
      assert.equal(readText(root, path), '書きかけ\n')
    }
  })
})

describe('V100-13(a) 試験の結果を、試した内容にだけ結び付ける', { concurrency: 4 }, () => {
  test('V100-13(a) 実機の結果には、試した配布物の版と tree SHA が要る', async t => {
    const root = await imported(t)
    const { by, version, trees, results } = evidence(root, 'mini')
    await refused(root, () => record(root, 'test', { by, results }), /tree SHA/, '両方無い')
    await refused(root, () => record(root, 'test', { by, version, results }), /tree SHA/, 'tree SHA が無い')
    await refused(root, () => record(root, 'test', { by, trees, results }), /version/, '版が無い')
    assertPassed(await record(root, 'test', { by, version, trees, results }))
  })
  test('V100-13(a) 試した後に直した内容は、前の結果では合格にならない', async t => {
    const root = await imported(t)
    const tested = evidence(root, 'mini')
    // 試した後に正本を直して版を上げた。生成は、まだしていない。
    editText(root, `${core('mini')}/skills/mini/README.md`, text => `${text}\n後から足した。\n`)
    setVersion(root, '1.2.2', 'mini')
    assertPassed(await record(root, 'test', tested), '前の内容の結果としては書ける')
    assert.deepEqual([events(root).at(-1).version, events(root).at(-1).trees], [tested.version, tested.trees])
    await build(root)
    commit(root, '直した版')
    await refused(root, () => change(root, 'switch'), /実測合格が台帳に無い/, '切替')
  })
  test('V100-13(a) 今の内容の tree SHA に、違う版を書いた結果は断る', async t => {
    const root = await imported(t)
    await refused(root, () => record(root, 'test', { ...evidence(root, 'mini'), version: '9.9.9' }), /版/, '版の食い違い')
  })
  test('V100-13(a) 静的な検査の結果は、置いてある配布物が正本と合うときだけ書ける', async t => {
    const root = await imported(t)
    const body = { by: 'tester', results: [{ id: 'V100-01', stage: 'a', subject: 'mini', verdict: 'pass', observed: '合格' }] }
    assertPassed(await record(root, 'test', body))
    assert.deepEqual(events(root).at(-1).trees, placedTrees(root, 'mini'), '結び付いた内容')
    editText(root, `${core('mini')}/README.md`, text => `${text}\n変えた。\n`)
    await refused(root, () => record(root, 'test', body), /build --apply/, '生成していない')
  })
  test('V100-13(a) ホストの版・経路・証跡を書いていない実機の合格は、受け付けない', async t => {
    const root = await imported(t)
    const body = evidence(root, 'mini')
    for (const key of ['host', 'hostVersion', 'os', 'route', 'evidence', 'feature', 'target']) {
      const results = body.results.map(({ [key]: _, ...rest }) => rest)
      await refused(root, () => record(root, 'test', { ...body, results }), /台帳に書けない/, `${key} が無い`)
    }
  })
  test('V100-13(a) GitHub から導入した合格が無ければ、実測合格としない（8.3 節、V100-09）', async t => {
    const root = await imported(t)
    const body = evidence(root, 'mini')
    await recordTest(root, 'mini', { ...body, results: body.results.map(result => ({ ...result, route: 'local-directory' })) })
    commit(root, '実測')
    await refused(root, () => change(root, 'switch'), /GitHub/, 'ローカルの経路だけ')
    await recordTest(root, 'mini', { ...body, results: body.results.filter(({ os }) => os === 'linux') })
    commit(root, 'GitHub からも 1 回')
    assertPassed(await change(root, 'switch'))
  })
})

describe('V100-10(a) 台帳を、読めないまま・順に合わないまま使わない', { concurrency: 4 }, () => {
  test('V100-10(a) 読めない台帳には、どの操作も書き足さない', async t => {
    const damages = {
      '知らない項目': root => editJson(root, ledgerFile('mini'), data => { data.events[0].extra = 1 }),
      '併合の印': root => editText(root, ledgerFile('mini'), text => `<<<<<<< HEAD\n${text}`),
      '番号の抜け': root => editJson(root, ledgerFile('mini'), data => { data.events[0].seq = 7 })
    }
    for (const [title, damage] of Object.entries(damages)) {
      const root = await switched(t)
      damage(root)
      const body = { by: 'tester', results: [{ id: 'V100-01', stage: 'a', subject: 'mini', verdict: 'pass', observed: '合格' }] }
      await refused(root, () => record(root, 'test', body), /台帳/, `${title} record`)
      await refused(root, () => change(root, 'withdraw', '--reason', '試験'), /台帳/, `${title} withdraw`)
      assert.equal((await validate(root)).code, 1, title)
      assert.equal((await check(root)).code, 1, title)
    }
  })
  test('V100-10(a) 入力に種類・番号・時刻を書いて、別の記録に見せかけられない', async t => {
    const root = await switched(t)
    for (const extra of [{ type: 'imported' }, { at: '2020-01-01' }, { seq: 1 }]) await refused(root, () => record(root, 'exception', { reason: '試験', ...extra }), /書けない項目/, JSON.stringify(extra))
  })
  test('V100-10(a) 切替済みの後に取り込みを足して、旧構成へ戻した変更を、合格にしない（11.1 節）', async t => {
    const root = await switched(t)
    const before = git(root, 'rev-parse', 'HEAD~1')
    git(root, 'checkout', '-q', before, '--', legacyRoot('mini'), claudeCatalog, codexCatalog, 'README.md')
    editJson(root, ledgerFile('mini'), data => { data.events.push({ ...data.events.find(event => event.type === 'imported'), seq: data.events.length + 1, again: true }) })
    commit(root, '旧構成へ戻した')
    for (const result of [await validate(root), await check(root)]) {
      assert.equal(result.code, 1, explain(result))
      assert.ok(coded(result, 'LEDGER_STATE').length, explain(result))
    }
  })
  test('V100-10(a) プラグインを台帳ごと消した変更を、全体の検査が合格にしない', async t => {
    const root = await switched(t)
    git(root, 'branch', '-f', 'main', 'HEAD')
    for (const place of ['sources/mini', 'docs/releases/mini.json', 'docs/maps/mini.json', ...['portable', 'codex', 'copilot', 'claude-code'].flatMap(target => [output(target, 'mini'), adapter(target, 'mini')])]) if (has(root, place)) remove(root, place)
    for (const file of [claudeCatalog, codexCatalog]) editJson(root, file, data => { data.plugins = data.plugins.filter(entry => entry.name !== 'mini') })
    editText(root, 'README.md', text => text.split('\n').filter(line => !line.startsWith('| `mini` |')).join('\n'))
    commit(root, '台帳ごと消した')
    const result = await check(root)
    assert.equal(result.code, 1, explain(result))
    assert.ok(coded(result, 'LEDGER_REWRITTEN').length, explain(result))
  })
  test('V100-10(a) 掲載していない版の内容を何度記録しても、最後の内容で切り替えられる', async t => {
    const root = await imported(t)
    assertPassed(await record(root, 'release', {}))
    editText(root, `${core('mini')}/skills/mini/README.md`, text => `${text}\n掲載の前に直した。\n`)
    await build(root)
    assertPassed(await record(root, 'release', {}))
    await recordTest(root, 'mini', evidence(root, 'mini'))
    commit(root, '実測')
    assertPassed(await change(root, 'switch'))
    assertPassed(await validate(root), '切替の直後')
    // 掲載した後は、同じ番号で内容を変えられない。
    editText(root, `${core('mini')}/skills/mini/README.md`, text => `${text}\n同じ番号のまま変えた。\n`)
    await build(root)
    assert.ok(coded(await validate(root), 'VERSION_REUSED').length)
  })
})

describe('V100-10(a) 掲載の状態と、カタログの食い違い', { concurrency: 4 }, () => {
  test('V100-10(a) 取り下げた内容は、直すまで載せ直せない', async t => {
    const root = await switched(t)
    assertPassed(await change(root, 'withdraw', '--reason', '重大な不具合'))
    commit(root, '取り下げ')
    await refused(root, () => change(root, 'register', '--target', 'claude-code,codex'), /取り下げ/, '同じ内容')
    // 手で載せ直した変更も、検査が見つける。
    git(root, 'checkout', '-q', 'HEAD~1', '--', claudeCatalog, codexCatalog, 'README.md')
    const result = await validate(root)
    assert.ok(coded(result, 'LEDGER_STATE').length, explain(result))
    git(root, 'checkout', '-q', 'HEAD', '--', claudeCatalog, codexCatalog, 'README.md')
    await revise(root, '1.2.2')
    await recordTest(root, 'mini', evidence(root, 'mini'))
    commit(root, '直した版')
    assertPassed(await change(root, 'register', '--target', 'claude-code,codex'), '直した内容')
    assertPassed(await validate(root))
  })
  test('V100-10(a) 掲載中のものは、unregister でなく withdraw で外す。カタログだけを消した変更は不合格', async t => {
    const root = await switched(t)
    await refused(root, () => change(root, 'unregister', '--target', 'codex'), /withdraw/, '掲載の記録がある')
    editJson(root, codexCatalog, data => { data.plugins = data.plugins.filter(entry => entry.name !== 'mini') })
    assert.equal((await verdicts(root)).ledger, 'fail')
  })
  test('V100-10(a) マージの後に、承認と掲載の結果を足せる。カタログに無い掲載の記録は不合格', async t => {
    const root = await switched(t)
    const pending = events(root).find(event => event.type === 'pending')
    assertPassed(await record(root, 'approved', { approves: [pending.seq], by: '利用者本人', merge: '#99' }))
    for (const catalog of ['claude-code', 'codex']) assertPassed(await record(root, 'listed', { catalog, version: '1.2.1', merge: '#99' }))
    assertPassed(await validate(root))
    assertPassed(await record(root, 'listed', { catalog: 'copilot', version: '1.2.1', merge: '#99' }))
    assert.equal((await verdicts(root)).ledger, 'fail', '載せていないカタログ')
  })
  test('V100-10(a) 配布先を外したまま、載っているカタログを残して切り替えない', async t => {
    const root = await imported(t)
    editJson(root, targetsFile('mini'), data => { delete data.targets.codex })
    remove(root, adapter('codex', 'mini'))
    remove(root, output('codex', 'mini'))
    await build(root)
    await recordTest(root, 'mini', evidence(root, 'mini', { targets: ['claude-code'] }))
    commit(root, 'Codex を外した')
    await refused(root, () => change(root, 'switch'), /codex/, 'カタログに残っている')
    assertPassed(await change(root, 'withdraw', '--target', 'codex', '--reason', 'Codex では配らない'))
    commit(root, '取り下げ')
    assertPassed(await change(root, 'switch'), '先に取り下げた')
    commit(root, '切替')
    assertPassed(await validate(root))
    assertPassed(await check(root))
  })
  test('V100-10(a) 取り込み済みのものを取り下げた後も、直して切り替えられる', async t => {
    const root = await imported(t)
    assertPassed(await change(root, 'withdraw', '--reason', '旧構成の不具合'))
    commit(root, '取り下げ')
    await recordTest(root, 'mini', evidence(root, 'mini'))
    commit(root, '実測')
    assertPassed(await change(root, 'switch'))
    commit(root, '切替')
    for (const file of [claudeCatalog, codexCatalog]) assert.ok(readJson(root, file).plugins.some(entry => entry.name === 'mini'), file)
    assertPassed(await validate(root))
    assertPassed(await check(root))
  })
  test('V100-10(a) 依存元が残る解除は、どのカタログでも止まる（8.1 節）', async t => {
    const root = await imported(t)
    for (const name of ['fresh', 'needy']) {
      assertPassed(await cli(root, ['create', '--name', name, '--author', 'Example Publisher', '--description', `${name} の検体`, '--target', 'claude-code,codex,copilot', '--marketplace', 'market', '--apply']))
      if (name === 'needy') editJson(root, targetsFile('needy'), data => { data.dependencies = ['fresh'] })
      await build(root, name)
      for (const target of ['codex', 'copilot']) assertPassed(await cli(root, ['register', '--name', name, '--target', target, '--apply']))
    }
    for (const target of ['codex', 'copilot']) await refused(root, () => cli(root, ['unregister', '--name', 'fresh', '--target', target, '--apply']), /依存/, target)
  })
})

// main では旧構成の開発が続いている（ADR 0003）。切り替えると plugins/<名前> が無くなるので、取り込んでいない変更を利用者に届け損ねる。
test('V100-10(a) 公開の枝の旧構成が、取り込んだときより進んでいれば、切り替えない', async t => {
  const root = await imported(t)
  await recordTest(root, 'mini', evidence(root, 'mini'))
  commit(root, '実測')
  assertPassed(await cli(root, ['switch', '--name', 'mini']), '検体の確かめ')
  git(root, 'checkout', '-q', 'main')
  editText(root, `${legacyRoot('mini')}/skills/mini/SKILL.md`, text => text.replace('- 無し。', '- 旧構成で足した参照。'))
  commit(root, '旧構成だけの変更')
  git(root, 'checkout', '-q', 'work')
  await refused(root, () => change(root, 'switch'), /取り込み直す/, '進んでいる')
  const candidate = await cli(root, ['switch', '--name', 'mini', '--candidate'])
  assertPassed(candidate, '候補としてなら、知らせて続ける')
  assert.ok(candidate.data.notes.some(note => note.includes('取り込み直す')), candidate.data.notes.join('\n'))
  // 枝のほうが新しいときは、止めない。main の変更は、枝に入っている（枝で直して、--from HEAD で取り込んだ場合）。
  const newer = await imported(t)
  editText(newer, `${legacyRoot('mini')}/skills/mini/SKILL.md`, text => text.replace('- 無し。', '- 枝で足した参照。'))
  commit(newer, '枝での変更')
  assertPassed(await change(newer, 'import', '--from', 'HEAD'))
  setVersion(newer, '1.2.2', 'mini')
  await build(newer)
  await recordTest(newer, 'mini', evidence(newer, 'mini'))
  commit(newer, '取り込み直しと実測')
  assertPassed(await cli(newer, ['switch', '--name', 'mini']), '枝のほうが新しい')
  // 別のプラグインの変更では、止めない。
  const other = await imported(t)
  await recordTest(other, 'mini', evidence(other, 'mini'))
  commit(other, '実測')
  git(other, 'checkout', '-q', 'main')
  editText(other, `${legacyRoot('full')}/README.md`, text => `${text}\n足した説明。\n`)
  commit(other, '別のプラグイン')
  git(other, 'checkout', '-q', 'work')
  assertPassed(await cli(other, ['switch', '--name', 'mini']))
})

// 読めない台帳は、プラグインごとの検査が 1 件として報告する。ほかの指摘を道連れにしない。
test('V100-10(a) 読めない台帳が 1 つあっても、リポジトリ全体の検査は、ほかの指摘を全て示す', async t => {
  const root = await switched(t)
  write(root, ledgerFile('mini'), '{ 壊れた台帳')
  editJson(root, `${legacyRoot('full')}/.claude-plugin/plugin.json`, data => { data.version = '3.4' })
  const result = await check(root)
  assertRejected(result, 'LEDGER_SCHEMA', { where: ledgerFile('mini') })
  assertRejected(result, 'LEGACY_PACKAGE', { where: legacyRoot('full') })
  assert.ok(result.data.verdicts.repository, '最後まで進んでいる')
})

describe('V100-13(a) 例外と制限付き承認', { concurrency: 4 }, () => {
  test('V100-13(a) 版を挙げた例外には期限が要り、その内容だけが実測を後に回せる（11.4 節）', async t => {
    const root = await switched(t)
    await revise(root, '1.2.2', '脆弱性の修正。')
    assert.equal((await verdicts(root)).evidence, 'fail', '例外の前')
    await refused(root, () => record(root, 'exception', { reason: '急ぐ', version: '1.2.2' }), /due/, '期限が無い')
    assertPassed(await record(root, 'exception', { reason: '脆弱性の修正', version: '1.2.2', due: '2099-01-10' }))
    const passed = await validate(root)
    assertPassed(passed)
    assert.ok(coded(passed, 'EVIDENCE_DEFERRED').some(item => item.severity === 'warning' && item.detail.includes('2099-01-10')), '後に回していることを知らせる')
    // 同じ番号のまま、別の変更を足す。
    editText(root, `${core('mini')}/skills/mini/README.md`, text => `${text}\n機能も足した。\n`)
    await build(root)
    assert.equal((await verdicts(root)).evidence, 'fail', '別の内容')
  })
  test('V100-13(a) Copilot CLI 版の掲載には、影響と代わりの手順の承認待ちが要る（9.2 節）', async t => {
    const root = await imported(t)
    assertPassed(await change(root, 'register', '--target', 'copilot'))
    const before = await validate(root)
    assert.equal(before.code, 1, explain(before))
    assert.ok(coded(before, 'LIMITED_UNDECLARED').length)
    const items = readJson(root, targetsFile('mini')).targets.copilot.required.map(id => `copilot/${id}`)
    assertPassed(await record(root, 'pending', { reason: '実測の前の掲載', items, impact: '動かないことがある', alternative: 'Claude Code 版を使う' }))
    assertPassed(await validate(root))
    // 掲載の後に不合格になっても、既存の 2 ホストへのリリースは止めない。知らせる。
    const body = evidence(root, 'mini', { targets: ['claude-code'], verdict: 'fail' })
    const results = body.results.slice(0, 1).map(result => ({ ...result, target: 'copilot', host: 'GitHub Copilot CLI', hostVersion: '1.0.129', surface: 'CLI' }))
    assertPassed(await record(root, 'test', { ...body, results }))
    const after = await validate(root)
    assertPassed(after)
    assert.ok(coded(after, 'LIMITED_FAILED').some(item => item.severity === 'warning'), explain(after))
  })
  test('V100-10(a) 凍結した旧構成の修正は、--with-frozen で新しい要約値を添えて記録する', async t => {
    const root = await imported(t)
    for (const path of [`${legacyRoot('mini')}/skills/mini/SKILL.md`, `${core('mini')}/skills/mini/SKILL.md`]) editText(root, path, text => text.replace('- 無し。', '- 脆弱性の修正。'))
    setVersion(root, '1.2.2', 'mini')
    await build(root)
    commit(root, '安全上の修正')
    assertPassed(await record(root, 'exception', { reason: '脆弱性の修正', followUp: '期限までに実測する' }, '--with-frozen'))
    assertPassed(await validate(root))
    assert.ok(events(root).at(-1).frozen.digest)
  })
})
