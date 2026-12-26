// V100-10(a)・V100-13(a) 差し替え・台帳・作成の操作のうち、確かめていないことを確かめたことにしてしまう形。
// 期待は、設計書 5.5 節（README と補足に書くもの）・8.1 節・8.3 節・9.2 節（証拠の段）・11.2〜11.4 節と、試験計画の 4.1 から決める。
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { describe, test } from 'node:test'
import { join } from 'node:path'
import { pathToFileURL } from 'node:url'
import { adapter, builtRepository, core, ledgerFile, output, placeShared, setVersion, targetsFile } from '../support/example.mjs'
import { claudeCatalog, evidence, importedRepository, recordTest, switchedRepository } from '../support/legacy.mjs'
import { splitSkill } from '../support/oracle.mjs'
import { assertPassed, assertRejected, assertUnchanged, check, cli, cloned, commit, editJson, editText, explain, git, has, initialize, native, placedTrees, readBytes, readJson, readText, remove, sha256, snapshot, temporary, write } from '../support/repo.mjs'

const { evidenceGaps } = await import(pathToFileURL(join(native, 'validate.mjs')))
const switched = t => cloned(t, 'switched', switchedRepository)
const built = t => cloned(t, 'built', builtRepository)
const validate = (root, ...extra) => cli(root, ['validate', '--name', 'mini', ...extra])
const change = (root, ...args) => cli(root, [args[0], '--name', 'mini', ...args.slice(1), '--apply'])
const record = (root, type, body, ...extra) => cli(root, ['record', '--name', 'mini', '--type', type, '--input', '-', ...extra, '--apply'], { input: JSON.stringify(body) })
const events = root => readJson(root, ledgerFile('mini')).events
const coded = (result, code) => result.items.filter(item => item.code === code)
async function revise(root, version, text) {
  editText(root, `${core('mini')}/skills/mini/README.md`, before => `${before}\n${text}\n`)
  setVersion(root, version, 'mini')
  assertPassed(await cli(root, ['build', '--name', 'mini', '--apply']))
  assertPassed(await change(root, 'sync-readme', '--target', 'claude-code,codex'))
  return commit(root, `${version} ${text}`)
}
async function refused(root, run, pattern, message) {
  const before = snapshot(root)
  const result = await run()
  assert.equal(result.code, 1, `${message}\n${explain(result)}`)
  assert.match(result.stdout + result.stderr, pattern, message)
  assertUnchanged(before, snapshot(root), `断ったのに書いた: ${message}`)
}
// ルートの README の、対応する版と制限の区画。
const support = root => /<!-- generated:support:begin -->[\s\S]*<!-- generated:support:end -->/.exec(readText(root, 'README.md'))[0]

describe('V100-13(a) 差し替え', { concurrency: 4 }, () => {
  const replace = (root, from, version, ...extra) => change(root, 'withdraw', '--mode', 'replace', '--from', from, '--version', version, '--reason', '悪い内容の除去', ...extra)

  test('V100-13(a) 差し替えには、後から行う実測の期限が要る（11.4 節）', async t => {
    const root = await switched(t)
    const good = git(root, 'rev-parse', 'HEAD')
    await revise(root, '1.2.2', '悪い内容。')
    await refused(root, () => replace(root, good, '1.2.3'), /--due/, '期限なし')
    for (const due of ['2099-13-40', 'あした', '2099/01/31']) await refused(root, () => replace(root, good, '1.2.3', '--due', due), /due|日付/, due)
    assertPassed(await replace(root, good, '1.2.3', '--due', '2099-01-31'))
    const deferred = await validate(root)
    assertPassed(deferred, '期限つきで、実測を後に回す')
    assert.ok(coded(deferred, 'EVIDENCE_DEFERRED').some(item => item.detail.includes('2099-01-31')), explain(deferred))
  })

  test('V100-13(a) 実測合格の記録が無い内容へは、例外と明示しない限り戻さない。例外は台帳に残る', async t => {
    const root = await switched(t)
    const untested = await revise(root, '1.2.2', '実測していない版。')
    await revise(root, '1.2.3', '悪い内容。')
    await refused(root, () => replace(root, untested, '1.2.4', '--due', '2099-01-31'), /--exception/, '実測の無い戻し先')
    assertPassed(await replace(root, untested, '1.2.4', '--due', '2099-01-31', '--exception'))
    const [replaced, exception] = events(root).slice(-2)
    assert.deepEqual([replaced.type, replaced.mode, exception.type, exception.version, exception.due], ['withdrawn', 'replaced', 'exception', '1.2.4', '2099-01-31'])
    assert.ok(exception.reason && exception.followUp)
    assertPassed(await validate(root), '例外の期限まで')
    commit(root, '差し替え')
    // 例外で通るのは、差し替えた内容だけ。
    await revise(root, '1.2.5', '次の変更。')
    assertRejected(await validate(root), 'EVIDENCE_REQUIRED')
  })

  test('V100-13(a) 作り直すと、実測したときと違う内容になる戻し先は、例外と明示しない限り使わない（11.2・11.4 節）', async t => {
    const root = await switched(t)
    // 正本だけを変えて、配布物を作り直さずにコミットした所。置いてある配布物は、実測した 1.2.1 のまま。
    editText(root, `${core('mini')}/skills/mini/README.md`, text => `${text}\n実測していない行。\n`)
    const half = commit(root, '作り直していない正本')
    await refused(root, () => replace(root, half, '1.3.0', '--due', '2099-01-31'), /skills\/mini\/README\.md[\s\S]*--exception/, '正本と配布物が合わない戻し先')
    assertPassed(await replace(root, half, '1.3.0', '--due', '2099-01-31', '--exception'))
    const [replaced, exception] = events(root).slice(-2)
    assert.ok(!replaced.basis?.['claude-code'] && !replaced.basis?.codex, '実測した内容だと書かない')
    assert.match(exception.followUp, /skills\/mini\/README\.md/)
    assertPassed(await validate(root), '例外の期限まで')
  })

  test('V100-13(a) 共有の正本だけが実測のときと違う差し替えも、例外か --with-shared が要る', async t => {
    const root = await switched(t)
    assertPassed(await cli(root, ['add-hook', '--name', 'mini', '--feature', 'tell', '--kind', 'advice', '--target', 'claude-code,codex', '--event', 'Stop', '--description', '知らせる', '--apply']))
    setVersion(root, '1.2.2', 'mini')
    assertPassed(await cli(root, ['build', '--name', 'mini', '--apply']))
    assertPassed(await change(root, 'record', '--type', 'pending', '--from-validate', '--reason', '試験'))
    await recordTest(root, 'mini', evidence(root, 'mini'))
    assertPassed(await change(root, 'sync-readme', '--target', 'claude-code,codex'))
    const good = commit(root, 'フックを足して、実測した')
    assertPassed(await validate(root), '検体の確かめ')
    editText(root, 'sources/_shared/launch/launch.sh', text => `${text}# 実測していない行\n`)
    commit(root, '共有の正本だけを変えた')
    await refused(root, () => replace(root, good, '1.2.3', '--due', '2099-01-31'), /launch\.sh[\s\S]*--with-shared/, '共有の正本が違う')
    assertPassed(await replace(root, good, '1.2.3', '--due', '2099-01-31', '--with-shared'), '実測したときと同じ内容に戻る')
    assert.deepEqual(Object.keys(events(root).at(-1).basis).sort(), ['claude-code', 'codex', 'copilot', 'portable'].filter(target => has(root, output(target, 'mini'))).sort())
    assertPassed(await validate(root))
  })

  test('V100-13(a) 例外で実測を後に回せるのは、掲載中の配布物だけ（11.4 節の対象）', async t => {
    const exception = { reason: '急ぎ', version: '1.2.1', due: '2099-01-31' }
    const root = await cloned(t, 'imported', importedRepository)
    await refused(root, () => record(root, 'exception', exception), /掲載中/, '取り込んだだけ')
    // 台帳に直接書かれていても、公開の枝のカタログに載っていなければ数えない。
    const append = () => editJson(root, ledgerFile('mini'), data => { data.events.push({ seq: data.events.length + 1, type: 'exception', at: '2026-12-26T00:00:00Z', ...exception, trees: placedTrees(root, 'mini') }) })
    append()
    commit(root, '例外を直接書いた')
    await refused(root, () => change(root, 'switch'), /実測合格が台帳に無い/, '最初の切替')
    assertPassed(await change(root, 'switch', '--candidate'))
    assertRejected(await validate(root), 'EVIDENCE_REQUIRED', { message: '最初の掲載' })
    // 順を逆にしても同じ。切り替えた後の記録も、まだ公開していなければ使えない。
    commit(root, '候補としての切替')
    await refused(root, () => record(root, 'exception', exception), /掲載中/, '切り替えた後')
    append()
    assertRejected(await validate(root), 'EVIDENCE_REQUIRED', { message: '切り替えた後の例外' })
    assertRejected(await check(root), 'EVIDENCE_REQUIRED', { message: '切り替えた後の例外（全体の検査）' })
    // 比べる基準に、切り替えた後の枝のコミットを渡しても同じ。公開の枝のカタログで決める（構造変更ブランチ向けの PR では、CI が枝の先頭を渡す）。
    const ahead = commit(root, '例外を書いた枝')
    await refused(root, () => record(root, 'exception', exception, '--base', ahead), /掲載中/, '枝の先頭を基準に渡す')
    assertRejected(await validate(root, '--base', ahead), 'EVIDENCE_REQUIRED', { message: '枝の先頭を基準に渡す' })
    // 取り下げを公開したものを載せ直すときも、実測が先。
    const stopped = await switched(t)
    assertPassed(await change(stopped, 'withdraw', '--reason', '止める'))
    commit(stopped, '取り下げ')
    git(stopped, 'branch', '-f', 'main', 'HEAD')
    await refused(stopped, () => record(stopped, 'exception', exception), /掲載中/, '取り下げた')
  })

  test('V100-13(a) 新しく作って載せたものも、公開するまでは、掲載の結果を書いてあっても例外を使えない', async t => {
    const root = await cloned(t, 'imported', importedRepository)
    const only = (operation, ...extra) => cli(root, [operation, '--name', 'fresh', ...extra, '--apply'])
    const say = (type, body) => cli(root, ['record', '--name', 'fresh', '--type', type, '--input', '-', '--apply'], { input: JSON.stringify(body) })
    assertPassed(await only('create', '--author', 'Example Publisher', '--description', '新しい検体', '--target', 'claude-code,codex', '--marketplace', 'market'))
    assertPassed(await only('build'))
    assertPassed(await only('record', '--type', 'created'))
    assertPassed(await only('record', '--type', 'pending', '--from-validate', '--reason', '試験'))
    assertPassed(await only('register', '--target', 'claude-code,codex'))
    for (const catalog of ['claude-code', 'codex']) assertPassed(await say('listed', { catalog, version: '0.1.0', merge: '#1' }))
    commit(root, '載せた')
    const exception = { reason: '急ぎ', version: '0.1.0', due: '2099-01-31' }
    await refused(root, () => say('exception', exception), /掲載中/, '公開の前')
    assertRejected(await cli(root, ['validate', '--name', 'fresh']), 'EVIDENCE_REQUIRED')
    // 公開した後なら、実測の記録が無くても、直した版を例外にできる。
    git(root, 'branch', '-f', 'main', 'HEAD')
    assertPassed(await say('exception', exception))
    assertPassed(await cli(root, ['validate', '--name', 'fresh']))
  })

  test('V100-13(a) 期限は、記録する日より前にできない。過ぎた期限は、過ぎていることを示す', async t => {
    const root = await switched(t)
    const good = git(root, 'rev-parse', 'HEAD')
    await revise(root, '1.2.2', '直した内容。')
    const past = { reason: '急ぎ', version: '1.2.2', due: '2020-01-01' }
    await refused(root, () => record(root, 'exception', past), /より前/, '過去の期限')
    await refused(root, () => replace(root, good, '1.2.3', '--due', '2020-01-01'), /より前/, '差し替えの過去の期限')
    assertPassed(await record(root, 'exception', past, '--at', '2019-12-01'))
    const late = await validate(root)
    assert.ok(coded(late, 'EVIDENCE_DEFERRED').length && coded(late, 'EVIDENCE_DEFERRED').every(item => item.detail.includes('2020-01-01 を過ぎている')), explain(late))
  })

  test('V100-10(a) 共有の正本も戻す差し替えでは、同じように直すほかのプラグインの名前を示す', async t => {
    const root = await switched(t)
    // 共有の正本を使う、ほかのプラグイン。
    assertPassed(await cli(root, ['create', '--name', 'sharing', '--author', 'Example Publisher', '--description', '共有の正本を使う検体', '--apply']))
    assertPassed(await cli(root, ['add-hook', '--name', 'sharing', '--feature', 'tell', '--kind', 'advice', '--target', 'claude-code', '--event', 'Stop', '--description', '知らせる', '--apply']))
    const good = commit(root, 'ほかのプラグイン')
    await revise(root, '1.2.2', '悪い内容。')
    const alone = await cli(root, ['withdraw', '--name', 'mini', '--mode', 'replace', '--from', good, '--version', '1.2.3', '--due', '2099-01-31', '--reason', '試験'])
    assertPassed(alone)
    assert.ok(!alone.data.notes.some(note => note.includes('sharing')), alone.data.notes.join('\n'))
    const both = await cli(root, ['withdraw', '--name', 'mini', '--mode', 'replace', '--from', good, '--version', '1.2.3', '--due', '2099-01-31', '--reason', '試験', '--with-shared'])
    assertPassed(both)
    assert.ok(both.data.notes.some(note => note.includes('共有の正本') && note.includes('sharing')), both.data.notes.join('\n'))
  })

  test('V100-13(a) 差し替えた直後の README は、新しい版を「未実測」と示し、前の版の実測を引き継がない', async t => {
    const root = await switched(t)
    const good = git(root, 'rev-parse', 'HEAD')
    assert.match(support(root), /2\.1\.358/, '検体の確かめ: 実測した版が出ている')
    await revise(root, '1.2.2', '悪い内容。')
    assertPassed(await replace(root, good, '1.2.3', '--due', '2099-01-31'))
    const text = support(root)
    assert.match(text, /未実測/)
    assert.doesNotMatch(text, /2\.1\.358|0\.180\.0/)
    commit(root, '差し替え')
    const whole = await check(root)
    assertPassed(whole, 'リポジトリ全体の検査')
  })
})

// 掲載の条件に数える試験は、機能の種類ごとに決まっている（試験計画の 4.1）。
test('V100-13(a) 機能の種類ごとに決めた実機の試験の合格だけを、対応と表記した全ての組で数える', () => {
  const tree = 'a'.repeat(40)
  const model = { features: { stop: { kind: 'guard' }, tell: { kind: 'advice' } }, adapters: { codex: { settings: { os: ['windows', 'linux'], host: { surfaces: ['CLI', 'desktop'] } } } } }
  const gapsOf = (ids, results, required = ids) => evidenceGaps({ ...model, classes: { codex: { enabled: ids, required } } }, 'codex', tree, { pending: [], results: results.map(result => ({ stage: 'c', target: 'codex', trees: { codex: tree }, verdict: 'pass', route: 'github', ...result })) }).map(item => item.id)
  const everywhere = (feature, id, more = {}) => ['windows', 'linux'].flatMap(os => ['CLI', 'desktop'].map(surface => ({ feature, id, os, surface, ...more })))
  const accepted = { 'skill:look': ['V100-03', 'V100-09'], 'mcp:local': ['V100-04', 'V100-05', 'V100-09', 'V100-17'], 'hook:stop': ['V100-08'], 'hook:tell': ['V100-06', 'V100-07', 'V100-08', 'V100-09'] }
  for (const [feature, ids] of Object.entries(accepted)) {
    for (let number = 1; number <= 17; number++) {
      const id = `V100-${String(number).padStart(2, '0')}`
      assert.deepEqual(gapsOf([feature], everywhere(feature, id, { proof: 'model' })), ids.includes(id) ? [] : [feature], `${feature} の ${id}`)
    }
  }
  const [skill, all] = ['skill:look', everywhere('skill:look', 'V100-03')]
  assert.deepEqual(gapsOf([skill], all), ['代表の Skill'], '実際のモデルでの通しが 1 件も無い')
  assert.deepEqual(gapsOf([skill], [{ ...all[0], proof: 'model' }, ...all.slice(1)]), [])
  assert.deepEqual(gapsOf([skill], [{ ...all[0], proof: 'model' }, ...all.slice(1, 3)]), [skill], '1 つの OS と面の組が欠けている')
  assert.deepEqual(gapsOf([skill], all.map(item => ({ ...item, proof: 'model', route: 'local-directory' }))), [skill], 'GitHub からの導入で確かめていない')
  assert.deepEqual(gapsOf([skill], all.map(item => ({ ...item, proof: 'model', stage: 'b' }))), [skill, '代表の Skill'], '実機でない段')
  assert.deepEqual(gapsOf([skill], all.map(item => ({ ...item, proof: 'model', trees: { codex: 'b'.repeat(40) } }))), [skill, '代表の Skill'], '違う内容')
  assert.deepEqual(gapsOf([skill], [...all.map(item => ({ ...item, proof: 'model' })), { ...all[0], proof: 'model', verdict: 'fail' }]), [skill], '後から不合格になった')
})

// 9.2 節の判定の区分: 不合格は、そのプラグインのリリース全体を止める。どの機能の結果かを書いていない記録も、実機より前の段の記録も同じ。
test('V100-13(a) 機能の書かれていない不合格と、実機より前の段の不合格を、数え落とさない', async t => {
  const root = await cloned(t, 'imported', importedRepository)
  await recordTest(root, 'mini', evidence(root, 'mini'))
  commit(root, '実測')
  const { version, trees } = evidence(root, 'mini')
  const say = results => record(root, 'test', { by: 'tester', version, trees, results })
  const preview = () => cli(root, ['switch', '--name', 'mini'])
  assertPassed(await preview(), '検体の確かめ')
  const broken = { id: 'V100-11', stage: 'c', subject: 'mini', target: 'claude-code', os: 'windows', verdict: 'fail', reason: '更新で壊れた' }
  for (const result of [broken, { id: 'V100-10', stage: 'b', subject: 'mini', verdict: 'fail', reason: '再生成で変わった' }]) {
    assertPassed(await say([result]))
    const { seq } = events(root).at(-1)
    assertRejected(await validate(root), 'EVIDENCE_FAILED', { detail: result.id, message: result.id })
    assert.equal((await preview()).code, 1, result.id)
    // 試していない・制限がある・対応していないという記録では、取り消せない。
    for (const verdict of ['not-run', 'not-applicable', 'limited', 'unsupported']) {
      assertPassed(await say([{ ...result, verdict, reason: '試していない' }]))
      assertRejected(await validate(root), 'EVIDENCE_FAILED', { detail: result.id, message: `${result.id} の後の ${verdict}` })
    }
    assertPassed(await record(root, 'correction', { corrects: seq, reason: '違う環境の結果だった' }))
    assertPassed(await preview(), `${result.id} の訂正の後`)
  }
  // 標準版と Copilot CLI 版は、実機を使わない検査の合格で出すので、その不合格も全体を止める（9.2・11.2 節）。
  for (const target of ['portable', 'copilot']) {
    assertPassed(await say([{ id: 'V100-03', stage: 'b', subject: 'mini', target, verdict: 'fail', reason: '読込器が Skill を見つけない' }]))
    const { seq } = events(root).at(-1)
    assertRejected(await validate(root), 'EVIDENCE_FAILED', { detail: target, message: target })
    assertPassed(await record(root, 'correction', { corrects: seq, reason: '違う環境の結果だった' }))
  }
  // 数えられない書き方は、実機より前の段でも受け付けない。
  const early = { id: 'V100-03', stage: 'a', subject: 'mini', verdict: 'fail', reason: '切れたリンク' }
  await refused(root, () => say([{ ...early, target: 'codex', feature: 'skill:minimum' }]), /skill:minimum/, '綴りの違う機能')
  await refused(root, () => say([{ ...early, feature: 'skill:minimum' }]), /skill:minimum/, '配布先の無い、綴りの違う機能')
  await refused(root, () => record(root, 'test', { by: 'tester', version, trees: { codex: trees.codex }, results: [{ ...early, target: 'claude-code' }] }), /claude-code/, 'tree SHA の無い配布先')

  // 試し直して、同じ組み合わせの合格を機能ごとに書けば、取り消される。組み合わせが違えば、取り消されない。
  const { reason, ...rest } = { ...broken, surface: '端末', route: 'github' }
  const passed = { ...rest, feature: 'skill:mini', host: 'Claude Code', hostVersion: '2.1.358', verdict: 'pass', observed: '更新の後も動いた', evidence: { retention: 'undecided' } }
  assertPassed(await say([{ ...rest, reason }]))
  assertPassed(await say([{ ...passed, route: 'local-directory' }]))
  assertRejected(await validate(root), 'EVIDENCE_FAILED', { detail: 'V100-11', message: '違う経路の合格の後' })
  assertPassed(await say([passed]))
  assertPassed(await preview(), '同じ組み合わせの合格の後')
})

// 一部だけを取得した複製では、公開の枝のカタログの中身が手元に無いことがある。
test('V100-13(a) 公開の枝のカタログを読めない複製でも、検査は途中で終わらず、確かめられない分だけを未検査にする', async t => {
  const root = await switched(t)
  const partialOf = () => {
    git(root, 'config', 'uploadpack.allowFilter', 'true')
    const partial = temporary(t)
    execFileSync('git', ['clone', '-q', '--filter=blob:none', '--branch', 'work', pathToFileURL(root).href, partial], { windowsHide: true, stdio: 'pipe', env: { ...process.env, GIT_CONFIG_NOSYSTEM: '1', GIT_CONFIG_GLOBAL: process.platform === 'win32' ? 'NUL' : '/dev/null' } })
    return partial
  }
  // カタログだけが、公開の枝と違う。例外の記録が無ければ、見なくてよい。
  editJson(root, claudeCatalog, data => { data.plugins.find(entry => entry.name === 'other').description = '書き直した説明' })
  commit(root, 'カタログだけを変えた')
  assertPassed(await validate(partialOf()), '例外の記録が無い')
  await revise(root, '1.2.2', '直した内容。')
  assertPassed(await record(root, 'exception', { reason: '急ぎ', version: '1.2.2', due: '2099-01-31' }))
  commit(root, '例外')
  const result = await validate(partialOf())
  assert.equal(result.code, 2, explain(result))
  assert.equal(result.data.plugins[0].verdicts.evidence, 'not-checked')
  assert.ok(coded(result, 'EVIDENCE_DEFERRED').length, explain(result))
})

// 9.2 節: 機能を含まない対象では、その理由と確認方法を記録する。確かめるものが無いことを、合格と取り違えない。
test('V100-13(a) 使える機能が 1 つも無い配布物は、理由と確かめ方の記録が無ければ、掲載したまま合格にしない', async t => {
  const root = await switched(t)
  editJson(root, targetsFile('mini'), data => { data.targets.codex = { required: [], unsupported: { 'skill:mini': '試験のため' } } })
  await revise(root, '1.2.2', 'Codex では何も使えない。')
  const body = evidence(root, 'mini', { targets: ['claude-code'] })
  await recordTest(root, 'mini', body)
  assertRejected(await validate(root), 'EVIDENCE_REQUIRED', { detail: 'codex' })
  assertPassed(await record(root, 'test', { by: 'tester', version: body.version, trees: body.trees, results: [{ id: 'V100-09', stage: 'c', subject: 'mini', target: 'codex', verdict: 'not-applicable', reason: '名前だけを予約する版。導入の一覧に名前が出ることを見る' }] }))
  assertPassed(await validate(root), '理由と確かめ方を書いた後')
})

// --- 台帳の記録 ----------------------------------------------------------------------------------------------

describe('V100-10(a) 台帳に、確かめようの無い記録を書かない', { concurrency: 4 }, () => {
  test('V100-10(a) 無い機能・無い番号・無い日付・知らない OS を断る', async t => {
    const root = await switched(t)
    const base = evidence(root, 'mini')
    const altered = more => ({ ...base, results: [{ ...base.results[0], ...more }] })
    await refused(root, () => record(root, 'test', altered({ feature: 'skill:minimum' })), /skill:minimum/, '有効にしていない機能')
    for (const os of ['Windows', 'win32', 'macos', '']) await refused(root, () => record(root, 'test', altered({ os })), /os/, `OS ${os}`)
    await refused(root, () => record(root, 'approved', { approves: [99], by: 'tester', merge: '#1' }), /99/, '無い番号の承認')
    await refused(root, () => record(root, 'approved', { approves: [1], by: 'tester', merge: '#1' }), /1/, '承認待ちでない番号の承認')
    await refused(root, () => record(root, 'correction', { corrects: 99, reason: '誤り' }), /99/, '無い番号の訂正')
    await refused(root, () => record(root, 'correction', { corrects: 1, reason: '誤り' }), /訂正できる記録/, '取り込みの訂正')
    await refused(root, () => record(root, 'exception', { reason: '急ぎ', version: '1.2.1', due: '2099-02-30' }), /日付/, '暦に無い期限')
    await refused(root, () => record(root, 'release', {}, '--at', '2026-13-01'), /at|日付/, '無い時刻')
  })

  test('V100-10(a) 訂正した実測は、合格に数えない', async t => {
    const root = await switched(t)
    assertPassed(await validate(root))
    const { seq } = events(root).find(event => event.type === 'test')
    assertPassed(await record(root, 'correction', { corrects: seq, reason: '違う配布物の結果だった' }))
    assertRejected(await validate(root), 'EVIDENCE_REQUIRED')
    await recordTest(root, 'mini', evidence(root, 'mini'))
    assertPassed(await validate(root), '記録し直した後')
  })

  test('V100-10(a) 表を崩す文字を、理由と版に書かせない', async t => {
    const root = await switched(t)
    for (const reason of ['a | b', 'a\nb', '<b>', '']) await refused(root, () => change(root, 'withdraw', '--reason', reason), /reason/, JSON.stringify(reason))
    const base = evidence(root, 'mini')
    for (const hostVersion of ['2.1 | x', '2.1\n3']) await refused(root, () => record(root, 'test', { ...base, results: [{ ...base.results[0], hostVersion }] }), /hostVersion/, hostVersion)
  })

  test('V100-01(a) 依存の版の書き方に縦線があっても、README の表の列は崩れない', async t => {
    const root = await built(t)
    editJson(root, 'sources/example/targets.json', data => { data.dependencies = [{ name: 'other', version: '^1.0.0 || ^2.0.0' }] })
    assertPassed(await cli(root, ['build', '--name', 'example', '--apply']))
    const row = readText(root, `${output('claude-code')}/README.md`).split('\n').find(line => line.startsWith('| 依存するプラグイン'))
    assert.equal(row.split(/(?<!\\)\|/).length, 4, row) // GFM では、コードの中の縦線も、逆斜線を付けないと列の区切りになる
    assert.ok(row.replaceAll('\\|', '|').includes('^1.0.0 || ^2.0.0'), row)
  })

  test('V100-10(a) release の記録に、依存と、変更が無いときの正本のコミットが入る', async t => {
    const root = await switched(t)
    assertPassed(await record(root, 'release', {}))
    assert.equal(events(root).at(-1).sourceCommit, git(root, 'rev-parse', 'HEAD'))
    editText(root, `${core('mini')}/skills/mini/README.md`, text => text + '\n作業中。\n')
    const dirty = await record(root, 'release', {})
    assertPassed(dirty)
    assert.ok(!('sourceCommit' in events(root).at(-1)), '作業中の内容を、コミットの内容と書かない')
    assert.ok(dirty.data.notes.some(note => note.includes('sourceCommit')), dirty.data.notes.join('\n'))
    const targets = `sources/mini/targets.json`
    write(root, targets, { ...readJson(root, targets), dependencies: ['full'] })
    assertPassed(await record(root, 'release', {}))
    assert.deepEqual(events(root).at(-1).dependencies, ['full'])
  })

  test('V100-10(a) 掲載したことのある一番上の版より低い版を、合格にしない', async t => {
    const root = await switched(t)
    const base = git(root, 'rev-parse', 'HEAD')
    assertPassed(await record(root, 'listed', { catalog: 'claude-code', version: '1.3.0', merge: '#1' }))
    await revise(root, '1.2.9', '下がった版。')
    const result = await validate(root, '--base', base)
    assert.ok(coded(result, 'VERSION_NOT_RAISED').some(item => item.detail.includes('1.3.0')), explain(result))
  })

  test('V100-10(a) 標準版をカタログの操作に渡したら、分かる文で断る', async t => {
    const root = await switched(t)
    for (const args of [['register'], ['unregister'], ['withdraw', '--reason', '試験']]) await refused(root, () => change(root, ...args, '--target', 'portable'), /標準版は、どのカタログにも載せない/, args[0])
  })
})

// --- 検査の表示 ----------------------------------------------------------------------------------------------

test('V100-13(a) 調べていない区分と、足りない実測を、「合格」と示さない', async t => {
  const root = await built(t)
  const { data } = await cli(root, ['validate', '--name', 'example'])
  const { verdicts } = data.plugins[0]
  assert.equal(verdicts.evidence, 'pending')
  assert.ok(!('catalog' in verdicts), 'validate は、カタログを見ない')
  const plain = await cli(root, ['validate', '--name', 'example', '--verbose'])
  assert.equal(coded(plain, 'EVIDENCE_PENDING').length > 0, true)
  // 基準が無いと見られない区分
  const imported = await cloned(t, 'imported', importedRepository)
  git(imported, 'branch', '-m', 'main', 'published')
  const whole = await check(imported)
  assert.equal(whole.code, 2, explain(whole))
  for (const category of ['safety', 'legacy']) assert.equal(whole.data.verdicts[category], 'not-checked', category)
})

// --- 作った直後 ----------------------------------------------------------------------------------------------

async function emptyRepository(root) {
  initialize(root)
  write(root, 'README.md', '# 検体\n')
  write(root, '.gitattributes', '* text=auto eol=lf\n')
  placeShared(root)
  commit(root)
  git(root, 'checkout', '-q', '-b', 'work')
}
const empty = t => cloned(t, 'empty-lf', emptyRepository)
const create = root => cli(root, ['create', '--name', 'fresh', '--author', 'Example Publisher', '--description', '新しい検体を作る', '--apply'])
const add = (root, operation, ...extra) => cli(root, [operation, '--name', 'fresh', ...extra, '--apply'])

describe('V100-10(a) 作った直後', { concurrency: 4 }, () => {
  test('V100-10(a) 作って生成しただけで、リポジトリ全体の検査が落ちない。改行の設定が無ければ知らせる', async t => {
    const root = await empty(t)
    const made = await create(root)
    assertPassed(made)
    assert.ok(!made.data.notes.some(note => note.includes('.gitattributes')), '設定がある')
    assertPassed(await cli(root, ['build', '--name', 'fresh', '--apply']))
    assertPassed(await cli(root, ['record', '--name', 'fresh', '--type', 'pending', '--from-validate', '--reason', '試験', '--apply']))
    commit(root, '作った')
    assertPassed(await check(root))
    const bare = await empty(t)
    remove(bare, '.gitattributes')
    commit(bare, '設定を無くした')
    assert.ok((await create(bare)).data.notes.some(note => note.includes('.gitattributes')), '設定が無い')
  })

  test('V100-10(a) 前にあったプラグインの台帳が残っている名前では、作れない', async t => {
    const root = await empty(t)
    write(root, ledgerFile('fresh'), { formatVersion: 1, plugin: 'fresh', events: [] })
    const before = snapshot(root)
    const result = await create(root)
    assert.equal(result.code, 1)
    assert.match(result.data.message, /台帳が残っている/)
    assertUnchanged(before, snapshot(root))
  })

  test('V100-10(a) コマンドの説明に、YAML で意味を持つ文字があっても、そのままの文字で入る', async t => {
    const root = await empty(t)
    assertPassed(await create(root))
    const texts = { one: '確認: 対象を調べる', two: '[対象] を調べる', three: '調べる #1', four: '"引用" と \\ を含む', five: '- 並び', six: '{a: b}', seven: 'yes', eight: "it's" }
    for (const [command, text] of Object.entries(texts)) assertPassed(await add(root, 'add-command', '--command', command, '--skill', 'fresh', `--description=${text}`, '--hint', '[対象: 名前] #1'), text)
    assertPassed(await cli(root, ['build', '--name', 'fresh', '--apply']))
    for (const [command, text] of Object.entries(texts)) {
      const lines = splitSkill(readText(root, `${output('claude-code', 'fresh')}/commands/${command}.md`)).lines
      assert.equal(JSON.parse(lines.find(line => line.startsWith('description: ')).slice('description: '.length)), text)
      assert.equal(JSON.parse(lines.find(line => line.startsWith('argument-hint: ')).slice('argument-hint: '.length)), '[対象: 名前] #1')
    }
  })

  test('V100-10(a) 2 つ目のフックを足すと、雛形の入口が両方を読み込む。書き方を変えた入口は変えずに、足す行を知らせる', async t => {
    const root = await empty(t)
    assertPassed(await create(root))
    const hook = (feature, event) => add(root, 'add-hook', '--feature', feature, '--kind', 'advice', '--target', 'claude-code,codex', '--event', event, '--description', '知らせる')
    assertPassed(await hook('first-advice', 'Stop'))
    assertPassed(await hook('second-advice', 'SessionStart'))
    for (const target of ['claude-code', 'codex']) {
      const text = readText(root, `${adapter(target, 'fresh')}/run.mjs`)
      for (const feature of ['first-advice', 'second-advice']) assert.match(text, new RegExp(`'${feature}': \\{ load: \\(\\) => import\\('[./]+/scripts/hooks/${feature}\\.mjs'\\)`), `${target} の ${feature}`)
    }
    const generated = await cli(root, ['build', '--name', 'fresh', '--apply'])
    assertPassed(generated)
    assert.ok(!generated.data.notes.some(note => note.includes('HOOK_LIMIT')), generated.data.notes.join('\n'))
    // 登録の秒数だけを短くすると、自分で終える前に、ホストに打ち切られる。
    editText(root, `${adapter('codex', 'fresh')}/hooks.json`, text => text.replace('"timeout": 15', '"timeout": 10'))
    const shortened = await cli(root, ['plan', '--name', 'fresh'])
    assert.deepEqual(shortened.data.notes.filter(note => note.includes('HOOK_LIMIT')).length, 1, shortened.data.notes.join('\n'))
    const path = `${adapter('codex', 'fresh')}/run.mjs`
    editText(root, path, text => text.replace('const features = {', 'const features = { // 手を入れた'))
    const before = readBytes(root, path)
    const third = await hook('third-advice', 'Stop')
    assertPassed(third)
    assert.deepEqual(readBytes(root, path), before, '手を入れた入口')
    assert.ok(third.data.notes.some(note => note.includes(path) && note.includes('third-advice')), third.data.notes.join('\n'))
  })
})

// --- 片付けの失敗 --------------------------------------------------------------------------------------------

describe('V100-10(a) 書き終えた後の片付け', { concurrency: 2 }, () => {
  const area = '.agent/.local/plugins/extension-toolkit/apply'
  test('V100-10(a) 全て書き終えた操作の跡が残っていても、済んだ変更を戻さない', async t => {
    const root = await built(t)
    const file = `${core()}/README.md`
    const [old, now] = [readBytes(root, file), Buffer.from(readText(root, file) + '\n済んだ変更。\n')]
    // 全て書いて、片付けの前に終わった状態。
    write(root, file, now)
    const journal = JSON.stringify({ formatVersion: 1, operation: 'build', startedAt: '2026-12-26T00:00:00.000Z', changes: [{ path: file, before: sha256(old), after: sha256(now), backup: 'before/000001' }] }, null, 2) + '\n'
    write(root, `${area}/journal.json`, journal)
    write(root, `${area}/before/000001`, old)
    write(root, `${area}/finished`, sha256(journal) + '\n')
    const preview = await cli(root, ['recover'])
    assertPassed(preview)
    assert.deepEqual(preview.data.plan, [], '戻すものは無い')
    assertPassed(await cli(root, ['recover', '--apply']))
    assert.deepEqual(readBytes(root, file), now)
    assert.ok(!has(root, `${area}/journal.json`))
    // 書き終えた印が無ければ、途中で終わった変更として戻す。
    write(root, `${area}/journal.json`, journal)
    write(root, `${area}/before/000001`, old)
    assertPassed(await cli(root, ['recover', '--apply']))
    assert.deepEqual(readBytes(root, file), old)
  })

  test('V100-10(a) 変更一覧が無く、控えだけが残っていても、次の操作が動く', async t => {
    const root = await built(t)
    write(root, `${area}/before/000001`, '前の控え\n')
    setVersion(root, '0.2.0')
    assertPassed(await cli(root, ['build', '--name', 'example', '--apply']))
    assert.ok(!has(root, area), '作業域が片付いている')
  })
})
