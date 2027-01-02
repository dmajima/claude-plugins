// 版の照合の細部（V100-07・V100-08 のうち、実機を使わない部分）。入口を通さずに、共通処理だけを呼ぶ。
// 期待値は、設計書 6.2 節と 11.2 節、利用者の決定（2026-12-26 の D6）、版の決まり（versioning.md の 6）から書いたもの。
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { ask, failed, former, mixed, module, Repository, targets, version } from './lib.mjs'

const manifest = name => `sources/${name}/core/plugin.json`
const skill = 'sources/demo/core/skills/inspect/SKILL.md'
const stop = repository => ask('stop-check', repository.root)
const commit = (repository, command = 'git commit -m x') => ask('commit-check', repository.root, { command })
const branch = repository => { repository.git('checkout', '-q', '-b', 'work'); return repository }
// 知らせる理由と、利用者に見せる行。
const seen = ({ codes, detail }) => [codes, detail]
const stale = (...lines) => [['VERSION_NOT_RAISED'], lines]
const nothing = [[], []]
const source = (name, before, now = before) => `${name}: 版 ${now} は、main の ${before} から上がっていない（${manifest(name)}）`

test('V100-07 版は数値として、桁が大きくても正しく比べる', () => {
  const cases = [
    ['1.9.0', '1.10.0', true], ['1.10.0', '1.9.0', false], ['0.9.9', '1.0.0', true], ['2.0.0', '1.99.99', false], ['1.2.3', '1.2.3', false],
    ['1.0.9007199254740993', '1.0.9007199254740992', false], ['1.0.9007199254740992', '1.0.9007199254740993', true], ['1.0.99999999999999999999', '1.0.100000000000000000000', true]
  ]
  const repository = new Repository(undefined, mixed)
  for (const [before, now, raised] of cases) {
    repository.write({ 'sources/other/core/README.md': 'other\n', [manifest('other')]: version(before) }).commit(before)
    repository.write({ 'sources/other/core/README.md': '直した\n', [manifest('other')]: version(now) })
    assert.deepEqual(seen(stop(repository)), raised ? nothing : stale(source('other', before, now)), `${before} → ${now}`)
  }
})

test('V100-07 生成器と配布物を別の commit に入れても、出力が変わったプラグインの版を見る', () => {
  const emit = 'sources/extension-toolkit/core/scripts/native/emit.mjs', built = 'distributions/claude-code/other/README.md'
  const files = { ...mixed, 'sources/extension-toolkit/targets.json': targets('extension-toolkit'), [manifest('extension-toolkit')]: version('3.0.0'), [emit]: 'x\n' }
  const other = stale(source('other', '0.4.0'))
  const raised = { [emit]: 'y\n', [manifest('extension-toolkit')]: version('3.0.1') }

  // 生成器を先に commit する。
  const repository = branch(new Repository(undefined, files)).write(raised).commit().write({ [built]: '変わった\n' })
  assert.deepEqual(seen(stop(repository)), other)
  assert.deepEqual(seen(commit(repository.stage())), other)
  assert.deepEqual(seen(stop(repository.commit())), other)

  // 配布物を先に commit する。生成器は作業中のまま。
  const reversed = new Repository(undefined, files).write({ ...raised, [built]: '変わった\n' }).stage(built)
  assert.deepEqual(seen(commit(reversed)), other)

  // 生成器が変わっていなければ、配布物の変更は版の対象でない。生成器の試験だけを変えた場合も同じ。
  const alone = new Repository(undefined, files).write({ [built]: '変わった\n' })
  assert.deepEqual(seen(stop(alone)), nothing)
  assert.deepEqual(seen(stop(alone.write({ 'sources/extension-toolkit/core/scripts/native/tests/emit.mjs': 'x\n' }))), nothing)
})

test('V100-07 配布物に入らない試験だけを変えたときは、知らせない', () => {
  const self = 'sources/demo/core/scripts/checks/self.test.mjs', selection = 'sources/demo/targets.json'
  const files = { [self]: 'x\n', 'sources/demo/core/skills/test/SKILL.md': 'x\n', 'sources/demo/core/skills/inspect/scripts/__tests__/a.js': 'x\n', 'sources/_shared/launch/tests/a.mjs': 'x\n' }
  const repository = new Repository(undefined, { ...mixed, ...files })
  const change = path => { const found = seen(stop(repository.write({ [path]: 'y\n' }))); repository.write({ [path]: files[path] }); return found }
  for (const path of [self, 'sources/demo/core/skills/inspect/scripts/__tests__/a.js', 'sources/_shared/launch/tests/a.mjs']) assert.deepEqual(change(path), nothing, path)
  // test という名前の Skill は、試験ではない。
  const demo = stale(source('demo', '1.2.0'))
  assert.deepEqual(change('sources/demo/core/skills/test/SKILL.md'), demo)

  // 導入先の自己診断に使う試験は、配布物に入る。targets.json を読めなければ、入るものとみなす。
  const bundled = tests => JSON.stringify({ formatVersion: 1, name: 'demo', shared: [], bundle: { tests } })
  for (const [text, expected] of [[bundled(['scripts/checks/self.test.mjs']), demo], [bundled(['scripts/checks/other.test.mjs']), nothing],
    // フォルダで宣言した試験も同じ。名前の頭が同じだけの、隣のフォルダは別のもの。
    [bundled(['scripts/checks']), demo], [bundled(['scripts/check']), nothing], [bundled(['scripts/checks/self']), nothing], ['{', demo]]) {
    repository.write({ [selection]: text }).commit(text)
    assert.deepEqual(change(self), expected, text)
  }
})

test('V100-07 取り込んだプラグインは、commit の前も後も、旧構成で公開した版より上かを見る', () => {
  const repository = branch(new Repository(undefined, former)).write({ 'sources/solo/targets.json': targets('solo'), [manifest('solo')]: version('1.0.0') })
  assert.deepEqual(seen(stop(repository)), stale(source('solo', '1.0.0')))
  assert.deepEqual(seen(commit(repository, 'git add -A && git commit -m x')), stale(source('solo', '1.0.0')))
  assert.deepEqual(seen(stop(repository.commit())), stale(source('solo', '1.0.0')))
  assert.deepEqual(seen(stop(repository.write({ [manifest('solo')]: version('0.9.0') }))), stale(source('solo', '1.0.0', '0.9.0')))
  assert.deepEqual(seen(stop(repository.write({ [manifest('solo')]: version('1.0.1') }))), nothing)
  // 新旧の両方を公開していれば、上のほうの版と比べる。
  const both = new Repository(undefined, { ...mixed, 'plugins/demo/.codex-plugin/plugin.json': version('1.10.0') }).write({ [skill]: 'x\n', [manifest('demo')]: version('1.9.0') })
  assert.deepEqual(seen(stop(both)), stale(source('demo', '1.10.0', '1.9.0')))
})

// 11.2 節: 公開中の内容から変わったら、版を上げる。commit した後のプラグインの全体を、公開の枝と比べて決める。
test('V100-07 main を取り込む途中では、この枝で変えたプラグインの版だけを知らせる', () => {
  const shared = 'sources/_shared/launch/launch.sh'
  const repository = new Repository(undefined, { ...mixed, 'README.md': '一覧\n' })
  repository.git('checkout', '-q', '-b', 'work')
  repository.write({ [skill]: 'この枝で直した\n', 'README.md': '一覧 この枝\n' }).commit('この枝の変更')
  // main では、ほかのプラグインと共有の正本が変わり、版も上がっている。
  repository.git('checkout', '-q', 'main')
  repository.write({ 'sources/other/core/README.md': 'main で直した\n', [manifest('other')]: version('0.5.0'), [shared]: 'main で直した\n', [manifest('demo')]: version('1.3.0'), 'README.md': '一覧 main\n' }).commit('main の変更')
  repository.git('checkout', '-q', 'work')
  assert.throws(() => repository.git('merge', '-q', '--no-edit', 'main'), '検体の確かめ: README が衝突する')
  repository.write({ 'README.md': '一覧 両方\n' })
  const command = 'git add README.md && git commit --no-edit'
  // この枝で変えた demo だけは、公開中の 1.3.0 より上にする必要がある。other と、共有の正本を使うプラグインは、main のまま。
  const demo = stale(source('demo', '1.3.0'))
  for (const line of [command, 'git commit -a --no-edit']) assert.deepEqual(seen(commit(repository, line)), demo, line)
  assert.deepEqual(seen(stop(repository)), demo)
  repository.stage('README.md')
  assert.deepEqual(seen(commit(repository, 'git commit --no-edit')), demo)
  // 取り込みと一緒に demo を直しても、同じ。
  repository.write({ [skill]: '取り込みと一緒に直した\n' }).stage(skill)
  assert.deepEqual(seen(commit(repository, 'git commit --no-edit')), demo)
  repository.write({ [manifest('demo')]: version('1.3.1') }).stage(manifest('demo'))
  assert.deepEqual(seen(commit(repository, 'git commit --no-edit')), nothing)
  assert.deepEqual(seen(stop(repository)), nothing)
  repository.commit('取り込んだ')
  assert.deepEqual(seen(stop(repository)), nothing)
})

test('V100-07 どのプラグインも変えていない枝へ main を取り込むだけなら、知らせない', () => {
  const repository = new Repository(undefined, { ...mixed, 'README.md': '一覧\n' })
  repository.git('checkout', '-q', '-b', 'work')
  repository.write({ 'README.md': '一覧 この枝\n' }).commit('この枝の変更')
  repository.git('checkout', '-q', 'main')
  repository.write({ [skill]: 'main で直した\n', [manifest('demo')]: version('1.3.0'), 'sources/_shared/launch/launch.sh': 'main で直した\n', 'README.md': '一覧 main\n' }).commit('main の変更')
  repository.git('checkout', '-q', 'work')
  assert.throws(() => repository.git('merge', '-q', '--no-edit', 'main'), '検体の確かめ: README が衝突する')
  repository.write({ 'README.md': '一覧 両方\n' })
  for (const line of ['git add README.md && git commit --no-edit', 'git commit -a --no-edit']) assert.deepEqual(seen(commit(repository, line)), nothing, line)
  assert.deepEqual(seen(stop(repository)), nothing)
})

// main の版を採ると、版の行は公開の枝と同じになり、残っている自分の変更は HEAD との差に現れない。パスごとに見ると、どちらも見落とす。
test('V100-07 版の行の競合を、main の版で解いた取り込みでは、残っている自分の変更の分を知らせる', () => {
  const repository = branch(new Repository(undefined, mixed))
  repository.write({ [skill]: 'この枝で直した\n', [manifest('demo')]: version('1.2.1') }).commit('この枝の変更')
  assert.deepEqual(seen(stop(repository)), nothing, '検体の確かめ: 版は上げてある')
  repository.git('checkout', '-q', 'main')
  repository.write({ 'sources/demo/core/README.md': 'main で直した\n', [manifest('demo')]: version('1.3.0') }).commit('main の変更')
  repository.git('checkout', '-q', 'work')
  assert.throws(() => repository.git('merge', '-q', '--no-edit', 'main'), '検体の確かめ: 版の行が衝突する')
  repository.write({ [manifest('demo')]: version('1.3.0') }).stage(manifest('demo'))
  const demo = stale(source('demo', '1.3.0'))
  for (const line of ['git commit --no-edit', 'git commit -a --no-edit', 'git add -A && git commit --no-edit']) assert.deepEqual(seen(commit(repository, line)), demo, line)
  repository.write({ [manifest('demo')]: version('1.3.1') }).stage(manifest('demo'))
  assert.deepEqual(seen(commit(repository, 'git commit --no-edit')), nothing)
})

test('V100-07 公開の内容へ戻しただけなら、知らせない。まだ追跡していないファイルを足せば知らせる', () => {
  const repository = branch(new Repository(undefined, mixed)).write({ [skill]: '直した\n' }).commit()
  const demo = stale(source('demo', '1.2.0'))
  assert.deepEqual(seen(stop(repository)), demo)
  repository.git('checkout', '-q', 'main', '--', skill)
  assert.deepEqual(seen(commit(repository)), nothing)
  assert.deepEqual(seen(stop(repository)), nothing)
  repository.write({ 'sources/demo/core/references/new.md': '足した\n' })
  assert.deepEqual(seen(stop(repository)), demo)
  assert.deepEqual(seen(commit(repository)), nothing, '索引には入っていない')
  assert.deepEqual(seen(commit(repository, 'git add -A && git commit -m x')), demo)
})

// 取り込んで生成した直後は、追跡していないファイルが数百件ある。その commit の上げ忘れを、時間切れで見落とさない。
test('V100-07 追跡していないファイルが多くても、打ち切りまでに答える', () => {
  const repository = branch(new Repository(undefined, mixed))
  repository.write(Object.fromEntries(Array.from({ length: 800 }, (_, i) => [`sources/demo/core/references/many/${i}.md`, `${i}\n`])))
  const demo = stale(source('demo', '1.2.0'))
  assert.deepEqual(seen(stop(repository)), demo)
  assert.deepEqual(seen(commit(repository, 'git add -A && git commit -m x')), demo)
})

test('V100-07 公開の枝の版を読めなければ、HEAD から上がっていても未検査と知らせる', () => {
  const old = 'plugins/demo/.claude-plugin/plugin.json'
  for (const [path, text] of [[manifest('demo'), '{'], [manifest('demo'), version('1.2')], [old, '{'], [old, '{}']]) {
    // HEAD の版は読める。
    const repository = branch(new Repository(undefined, { ...mixed, [path]: text })).write({ [manifest('demo')]: version('1.2.0'), [old]: version('1.1.0') }).commit()
    repository.write({ [skill]: 'x\n', [manifest('demo')]: version('1.2.1') }).stage()
    const line = `demo: main の版を読めない（${path}）`
    assert.equal(stop(repository).said, failed('stop-check', 'BASE_UNREADABLE', line), path)
    assert.deepEqual(seen(commit(repository)), [['BASE_UNREADABLE'], [line]], path)
  }
})

test('V100-07 プラグインにできない名前のフォルダは、照合しない', () => {
  // 改行を含む名前は、Git への問い合わせの行を増やし、ほかのプラグインの答えとずれさせる。
  const names = ['日本語', 'a b', '-x', ...(process.platform === 'win32' ? [] : ['改\n行'])]
  const files = Object.fromEntries(names.map(name => [`plugins/${name}/.claude-plugin/plugin.json`, version('1.0.0')]))
  const repository = new Repository(undefined, { ...former, ...files }).write(Object.fromEntries(names.map(name => [`plugins/${name}/a.md`, 'x\n'])))
  assert.deepEqual(seen(stop(repository)), nothing)
  repository.write({ 'plugins/solo/a.md': 'x\n' })
  assert.deepEqual(seen(stop(repository)), stale('solo: 版 1.0.0 は、HEAD の 1.0.0 から上がっていない（plugins/solo/.codex-plugin/plugin.json）'))
})

test('V100-07 1 MiB を超えるマニフェストは読まず、targets.json の BOM は読み飛ばす', () => {
  const sized = size => version('1.2.1').trimEnd().padEnd(size)
  const limit = 1024 * 1024
  const repository = new Repository(undefined, mixed)
  assert.deepEqual(seen(stop(repository.write({ [skill]: 'x\n', [manifest('demo')]: sized(limit) }))), nothing)
  assert.equal(stop(repository.write({ [manifest('demo')]: sized(limit + 1) })).said, failed('stop-check', 'VERSION_UNREADABLE', `demo: マニフェストを読めない（${manifest('demo')}）`))

  const marked = Object.fromEntries(['demo', 'other'].map(name => [`sources/${name}/targets.json`, '\ufeff' + mixed[`sources/${name}/targets.json`]]))
  assert.deepEqual(seen(stop(new Repository(undefined, { ...mixed, ...marked }).write({ 'sources/_shared/launch/launch.sh': 'x\n' }))), stale(source('demo', '1.2.0'), source('other', '0.4.0')))
})

test('V100-08 マニフェストを読む間に締め切りを過ぎれば、途中でやめる', async t => {
  const { versionCheck } = await module('version-check.mjs')
  const { root: worktree } = new Repository(undefined, mixed).write({ [skill]: 'x\n' })
  const given = { worktree, paths: [], compare: 'stop', until: 1000 }
  // git の呼び出しは間に合い、その後で時間が過ぎた状態を作る。
  let late = 0
  t.mock.method(Date, 'now', () => (Error().stack.includes('git.mjs') ? 0 : late))
  assert.deepEqual(versionCheck(given).map(({ code }) => code), ['VERSION_NOT_RAISED'])
  late = 1000
  assert.throws(() => versionCheck(given), { code: 'TIME_LIMIT' })
})
