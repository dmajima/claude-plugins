// 応答終了時の版漏れの警告（V100-07 のうち、実機を使わない部分）。期待値は、設計書 6.2 節と 11.2 節から書いたもの。
// 公開中の版より上なら知らせないことは、利用者の決定（2026-12-26）で、設計書 6.2 節の文面から変えた。
import assert from 'node:assert/strict'
import { readdirSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { test } from 'node:test'
import { each, failed, former, fresh, hook, hosts, mixed, module, Repository, stopping, targets, version, ways } from './lib.mjs'

const facts = {
  VERSION_NOT_RAISED: '変更のあるプラグインの版が、比較の基準から上がっていない',
  VERSION_INVALID: '変更のあるプラグインの版が、数値 3 要素の形でない',
  VERSION_MISMATCH: '変更のあるプラグインの版が、ホストごとのマニフェストで食い違っている'
}
// 利用者に見える文の全体。lines は、プラグインごとの詳細。
const warning = (counts, lines) => '[extension-toolkit:stop-check] ' + counts.map(([code, count]) => `${facts[code]}（${code} ${count} 件）。`).join('') +
  '対応するスキルは plugin-toolkit。' + lines.map(line => `\n- ${line}`).join('')
const stale = (...lines) => warning([['VERSION_NOT_RAISED', lines.length]], lines)
const source = (name, before, label = 'HEAD', now = before) => `${name}: 版 ${now} は、${label} の ${before} から上がっていない（sources/${name}/core/plugin.json）`
const stop = (repository, options = {}) => hook(options.host ?? 'claude', 'stop-check', stopping(options.cwd ?? repository.root, options.active), options)
const manifest = name => `sources/${name}/core/plugin.json`
const skill = 'sources/demo/core/skills/inspect/SKILL.md'
const branched = () => { const repository = new Repository(undefined, mixed); repository.git('checkout', '-q', '-b', 'work'); return repository }

test('V100-07 版を上げずに sources/ を編集して応答を終えると、両ホストの利用者に届く', async () => {
  const repository = new Repository(undefined, mixed).write({ [skill]: '直した\n' })
  await each(hosts.flatMap(host => ways.flatMap(way => [false, true].map(active => ({ host, way, active })))), async options => {
    assert.equal((await stop(repository, options)).said, stale(source('demo', '1.2.0')), JSON.stringify(options))
  })
  assert.equal((await stop(repository, { cwd: repository.at('sources/demo') })).said, stale(source('demo', '1.2.0')))
  repository.write({ [manifest('demo')]: version('1.2.1') })
  for (const host of hosts) assert.equal((await stop(repository, { host })).said, null)
})

test('V100-07 変更のある場所ごとに、版の要るプラグインだけが対象になる', async () => {
  const demo = source('demo', '1.2.0')
  const cases = [
    [{ 'sources/demo/targets.json': targets('demo', []) }, [demo]],
    [{ 'client-adapters/codex/demo/run.mjs': 'x\n' }, [demo]],
    [{ 'sources/demo/core/references/まだ 追跡していない.md': 'x\n' }, [demo]],
    [{ [skill]: 'x\n', 'sources/apart/core/README.md': 'x\n' }, [source('apart', '2.0.0'), demo]],
    // 共有の正本は、使っている全てのプラグインに効く。
    [{ 'sources/_shared/launch/launch.sh': 'x\n' }, [demo, source('other', '0.4.0')]],
    [{ 'sources/_shared/work/tasks.mjs': 'x\n' }, [demo]],
    [{ 'sources/_shared/launch/launch.sh': 'x\n', [manifest('demo')]: version('1.3.0') }, [source('other', '0.4.0')]],
    // 評価は配布物に含めない。生成物・凍結中の旧構成・カタログは、版の対象でない。
    [{ 'sources/demo/core/skills/inspect/evals/case.md': 'x\n', 'sources/demo/core/evals/all.md': 'x\n' }, []],
    [{ 'distributions/codex/demo/plugin.json': 'x\n', 'plugins/demo/.codex-plugin/plugin.json': 'x\n', '.agents/plugins/marketplace.json': 'x\n' }, []],
    [{ 'README.md': 'x\n', 'docs/a.md': 'x\n' }, []]
  ]
  await each(cases, async ([files, lines]) => {
    const run = await stop(new Repository(undefined, mixed).write(files))
    assert.equal(run.said, lines.length ? stale(...lines) : null, JSON.stringify(files) + run.stderr)
    assert.equal(run.stderr, '')
  })
})

test('V100-07 生成器を変えたときは、出力が変わった全てのプラグインの版も見る', async () => {
  const files = { ...mixed, 'sources/extension-toolkit/targets.json': targets('extension-toolkit'), [manifest('extension-toolkit')]: version('3.0.0'), 'sources/extension-toolkit/core/scripts/native/emit.mjs': 'x\n' }
  const repository = new Repository(undefined, files).write({ 'sources/extension-toolkit/core/scripts/native/emit.mjs': 'y\n', 'distributions/claude-code/other/README.md': '変わった\n' })
  assert.equal((await stop(repository)).said, stale(source('other', '0.4.0'), source('extension-toolkit', '3.0.0')))
  repository.write({ [manifest('other')]: version('0.4.1'), [manifest('extension-toolkit')]: version('3.0.1') })
  assert.equal((await stop(repository)).said, null)
})

test('V100-07 commit 済みで版を上げていない変更は、origin/main（無ければ main）と比べる', async () => {
  const repository = branched().write({ [skill]: '直した\n' }).commit()
  assert.equal((await stop(repository)).said, stale(source('demo', '1.2.0', 'main')))

  // origin/main があれば、手元の main より先に使う。
  repository.write({ [manifest('demo')]: version('1.2.1') }).commit()
  assert.equal((await stop(repository)).said, null)
  repository.git('update-ref', 'refs/remotes/origin/main', 'main')
  assert.equal((await stop(repository)).said, null)
  repository.git('checkout', '-q', 'main')
  repository.write({ [manifest('demo')]: version('1.2.1') }).commit('ほかの変更が先に 1.2.1 を使った')
  repository.git('update-ref', 'refs/remotes/origin/main', 'main')
  repository.git('reset', '-q', '--hard', 'HEAD~1')
  repository.git('checkout', '-q', 'work')
  assert.equal((await stop(repository)).said, stale(source('demo', '1.2.1', 'origin/main')))
})

test('V100-07 公開の枝の版より上なら、未コミットの変更があっても知らせない', async () => {
  const repository = branched().write({ [skill]: '直した\n', [manifest('demo')]: version('1.3.0'), 'sources/apart/core/README.md': '直した\n' }).commit()
  assert.equal((await stop(repository)).said, stale(source('apart', '2.0.0', 'main')))
  repository.write({ [skill]: 'また直した\n', 'sources/apart/core/skills/a/evals/case.md': 'x\n' })
  assert.equal((await stop(repository)).said, stale(source('apart', '2.0.0', 'main')))
  // 公開の枝が、先に同じ版まで進んだ。未コミットの変更があるプラグインは、HEAD との比較として知らせる。
  const manifestText = version('1.3.0')
  repository.git('checkout', '-q', '-f', 'main')
  repository.write({ [manifest('demo')]: manifestText }).commit()
  repository.git('checkout', '-q', 'work')
  repository.write({ [skill]: 'また直した\n' })
  assert.equal((await stop(repository)).said, stale(source('apart', '2.0.0', 'main'), source('demo', '1.3.0')))
})

test('V100-07 版は数値として、桁が大きくても正しく比べる', async () => {
  const cases = [
    ['1.9.0', '1.10.0', true], ['1.10.0', '1.9.0', false], ['0.9.9', '1.0.0', true], ['2.0.0', '1.99.99', false], ['1.2.3', '1.2.3', false],
    ['1.0.9007199254740993', '1.0.9007199254740992', false], ['1.0.9007199254740992', '1.0.9007199254740993', true], ['1.0.99999999999999999999', '1.0.100000000000000000000', true]
  ]
  await each(cases, async ([before, now, raised]) => {
    const repository = new Repository(undefined, { ...mixed, [manifest('demo')]: version(before) }).write({ [skill]: 'x\n', [manifest('demo')]: version(now) })
    assert.equal((await stop(repository)).said, raised ? null : stale(source('demo', before, 'HEAD', now)), `${before} → ${now}`)
  })
})

test('V100-07 版の形が違えば知らせ、読めなければ未検査と知らせる', async () => {
  const invalid = warning([['VERSION_INVALID', 1]], ['demo: 版が数値 3 要素でない（sources/demo/core/plugin.json）'])
  await each(['1.2', 'v1.2.4', '01.2.4', '1.2.4-beta', '1.2.4\n', 124, null], async value => {
    assert.equal((await stop(new Repository(undefined, mixed).write({ [manifest('demo')]: version(value) }))).said, invalid, JSON.stringify(value))
  })
  const unreadable = failed('stop-check', 'VERSION_UNREADABLE', 'demo: マニフェストを読めない（sources/demo/core/plugin.json）')
  const broken = new Repository(undefined, mixed).write({ [manifest('demo')]: '{"version":' })
  for (const host of hosts) for (const way of ways) assert.equal((await stop(broken, { host, way })).said, unreadable)
  assert.equal((await stop(new Repository(undefined, mixed).remove(manifest('demo')))).said, unreadable)
  assert.equal((await stop(new Repository(undefined, { ...mixed, [manifest('demo')]: 'x' }).write({ [manifest('demo')]: version('1.2.1') }))).said,
    failed('stop-check', 'BASE_UNREADABLE', 'demo: HEAD の版を読めない（sources/demo/core/plugin.json）'))
  assert.equal((await stop(new Repository(undefined, mixed).write({ 'sources/other/targets.json': '{', 'sources/_shared/launch/launch.sh': 'x\n' }))).said, failed('stop-check', 'TARGETS_UNREADABLE'))
  // 読めないものがあっても、分かったことは知らせる。
  broken.write({ 'sources/apart/core/README.md': 'x\n' })
  assert.equal((await stop(broken)).said, '[extension-toolkit:stop-check] 変更のあるプラグインの版が、比較の基準から上がっていない（VERSION_NOT_RAISED 1 件）。' +
    '確かめられなかったものもある（VERSION_UNREADABLE 1 件）。対応するスキルは plugin-toolkit。' +
    `\n- ${source('apart', '2.0.0')}\n- demo: マニフェストを読めない（sources/demo/core/plugin.json）`)
  // リンクの先は読まない。
  const linked = new Repository(undefined, mixed).remove('sources/demo/core')
  const elsewhere = fresh('外')
  writeFileSync(join(elsewhere, 'plugin.json'), version('9.9.9'))
  symlinkSync(elsewhere, linked.at('sources/demo/core'), 'junction')
  assert.equal((await stop(linked)).said, unreadable)
  // BOM は読み飛ばす。
  assert.equal((await stop(new Repository(undefined, mixed).write({ [skill]: 'x\n', [manifest('demo')]: '\ufeff' + version('1.2.1') }))).said, null)
})

test('V100-07 比較の基準が無ければ、何も出さずに理由を残し、読めなければ未検査と知らせる', async () => {
  const reason = async repository => { const run = await stop(repository); return [run.said, run.stderr.trim()] }
  const unborn = new Repository().write(mixed)
  assert.deepEqual(await reason(unborn), [null, '[stop-check] not checked: BASE_UNAVAILABLE'])
  const other = new Repository(undefined, mixed)
  other.git('branch', '-m', 'trunk')
  assert.deepEqual(await reason(other), [null, '[stop-check] not checked: BASE_UNAVAILABLE'])
  const orphan = new Repository(undefined, mixed)
  orphan.git('checkout', '-q', '--orphan', 'orphan')
  orphan.commit()
  assert.deepEqual(await reason(orphan), [null, '[stop-check] not checked: BASE_UNAVAILABLE'])
  // 基準が無くても、未コミットの変更は HEAD と比べる。
  other.write({ [skill]: 'x\n' })
  assert.equal((await stop(other)).said, stale(source('demo', '1.2.0')).replace('対応するスキル', '確かめられなかったものもある（BASE_UNAVAILABLE 1 件）。対応するスキル')
    .replace('\n- ', '\n- origin/main も main も無い\n- '))

  // 部分的な clone では、名前はあるのに中身が手元に無いことがある。新しいプラグインとは扱わない。
  const partial = branched().write({ [skill]: 'x\n', [manifest('demo')]: version('1.2.1') }).commit()
  const blob = partial.git('rev-parse', `main:${manifest('demo')}`)
  rmSync(partial.at(`.git/objects/${blob.slice(0, 2)}/${blob.slice(2)}`))
  assert.equal((await stop(partial)).said, failed('stop-check', 'GIT_FAILED'))
})

test('V100-07 旧構成のリポジトリでは、従来の対象で知らせる', async () => {
  const codex = 'plugins/solo/.codex-plugin/plugin.json'
  const both = ['plugins/both/.claude-plugin/plugin.json', 'plugins/both/.codex-plugin/plugin.json']
  const repository = new Repository(undefined, former).write({ 'plugins/solo/試験 仕様.md': 'x\n', [both[0]]: version('3.0.1') })
  const expected = warning([['VERSION_NOT_RAISED', 2], ['VERSION_MISMATCH', 1]], [
    `both: 版が 3.0.1 と 3.0.0 に分かれている（${both.join('、')}）`,
    `both: 版 3.0.0 は、HEAD の 3.0.0 から上がっていない（${both[1]}）`,
    `solo: 版 1.0.0 は、HEAD の 1.0.0 から上がっていない（${codex}）`
  ])
  for (const host of hosts) assert.equal((await stop(repository, { host })).said, expected)
  repository.write({ [codex]: version('1.0.1'), [both[1]]: version('3.0.1') })
  for (const host of hosts) assert.equal((await stop(repository, { host })).said, null)
  repository.write({ [both[0]]: version('0.9.9'), [both[1]]: version('0.9.9') })
  assert.equal((await stop(repository)).said, stale(`both: 版 0.9.9 は、HEAD の 3.0.0 から上がっていない（${both.join('、')}）`))
  // 評価の変更も、旧構成では従来どおり対象になる。
  assert.equal((await stop(new Repository(undefined, former).write({ 'plugins/both/evals/case.md': 'x\n' }))).said,
    stale(`both: 版 3.0.0 は、HEAD の 3.0.0 から上がっていない（${both.join('、')}）`))
})

test('V100-07 新旧が混ざるリポジトリでは、プラグインごとの構成で見る', async () => {
  const repository = new Repository(undefined, mixed).write({ [skill]: 'x\n', 'plugins/demo/README.md': '凍結中\n', 'plugins/solo/skills/doc/SKILL.md': 'x\n' })
  assert.equal((await stop(repository)).said, stale('solo: 版 1.0.0 は、HEAD の 1.0.0 から上がっていない（plugins/solo/.codex-plugin/plugin.json）', source('demo', '1.2.0')))
})

test('V100-07 新しく作ったプラグインと、無くしたプラグインでは知らせない', async () => {
  const added = new Repository(undefined, mixed).write({ 'sources/added/targets.json': targets('added'), [manifest('added')]: version('0.1.0'), 'plugins/new/.claude-plugin/plugin.json': version('0.1.0') })
  const removed = new Repository(undefined, mixed).remove('sources/apart', 'plugins/solo')
  const half = new Repository(undefined, mixed).remove('plugins/both/.codex-plugin').write({ 'plugins/both/.claude-plugin/plugin.json': version('3.1.0') })
  for (const repository of [added, removed, half]) {
    const run = await stop(repository)
    assert.deepEqual([run.said, run.stderr], [null, ''])
  }
})

test('V100-07 無関係なリポジトリと Git 管理外では、何も届かない', async () => {
  const unrelated = new Repository(undefined, { 'plugins/shop/shop.php': 'x\n', 'sources/app/core/App.java': 'x\n' }).write({ 'plugins/shop/shop.php': 'y\n', 'sources/app/core/App.java': 'y\n' })
  for (const host of hosts) {
    const quiet = async cwd => { const run = await hook(host, 'stop-check', stopping(cwd)); return [run.said, run.stderr.trim()] }
    assert.deepEqual(await quiet(unrelated.root), [null, '[stop-check] not checked: NOT_TARGET'])
    assert.deepEqual(await quiet(fresh('管理外')), [null, '[stop-check] not checked: WORKTREE_MISSING'])
    assert.deepEqual(await quiet(unrelated.at('.git')), [null, '[stop-check] not checked: NOT_TARGET'])
  }
})

test('V100-07 詳細は 10 件までに抑え、秘密らしい名前と画面に出ない文字を伏せる', async () => {
  const names = Array.from({ length: 13 }, (_, i) => `many-${String(i).padStart(2, '0')}`)
  const many = Object.fromEntries(names.flatMap(name => [[`sources/${name}/targets.json`, targets(name, ['launch'])], [manifest(name), version('1.0.0')]]))
  const repository = new Repository(undefined, { ...many, 'sources/_shared/launch/a.sh': 'x\n' }).write({ 'sources/_shared/launch/a.sh': 'y\n' })
  assert.equal((await stop(repository)).said, warning([['VERSION_NOT_RAISED', 13]], [...names.slice(0, 10).map(name => source(name, '1.0.0')), 'ほか 3 件']))

  const secret = ['ghp', 'a1'.repeat(18)].join('_') // 形だけの値
  const hidden = new Repository(undefined, { [`plugins/${secret}/.claude-plugin/plugin.json`]: version('1.0.0') }).write({ [`plugins/${secret}/a.md`]: 'x\n' })
  assert.equal((await stop(hidden)).said, stale('[非表示]: 版 1.0.0 は、HEAD の 1.0.0 から上がっていない（plugins/[非表示]/.claude-plugin/plugin.json）'))

  const { result, shown } = await module('result.mjs')
  assert.equal(shown('sources/a\u001b[2J\u202e\u200b\n/x'), 'sources/a?[2J???/x')
  for (const name of ['task-list', 'risk-check', 'disk-tool']) assert.equal(shown(name), name)
  for (const text of ['x', '絵🚨', '🚨']) {
    const { detail, count } = result('stop-check', Array.from({ length: 12 }, () => ({ code: 'VERSION_NOT_RAISED', detail: text.repeat(300) })))
    assert.deepEqual([count, detail.length, ...new Set(detail.map(line => Array.from(line).length))], [12, 10, 200], text)
  }
  assert.equal(result('stop-check', [{ code: 'VERSION_NOT_RAISED', detail: '🚨'.repeat(200) }]).detail[0], '🚨'.repeat(200))
})

test('V100-07 リポジトリの状態を変えない', async () => {
  const repository = new Repository(undefined, mixed).write({ [skill]: 'x\n' })
  const state = () => [repository.git('status', '--porcelain'), readdirSync(join(repository.root, '.git'), { recursive: true }).sort().join()]
  const before = state()
  for (const host of hosts) await stop(repository, { host })
  assert.deepEqual(state(), before)
})
