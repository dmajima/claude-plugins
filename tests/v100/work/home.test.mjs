// V100-12・V100-15　利用者単位の領域（~/.agent/.local/plugins/）。ホームだけを試験用のフォルダに差し替えた写しで確かめる。
// 差し替えない写しは、本番のホームに書くので、捨ててよい環境でだけ動かす。
import assert from 'node:assert/strict'
import { mkdirSync, rmSync, unlinkSync } from 'node:fs'
import { userInfo } from 'node:os'
import { join } from 'node:path'
import { test } from 'node:test'
import { call, home as temporary, homeAt, install, linkFolder, open, project, slowReplacement, standard } from './bench.mjs'

const skip = process.env.V100_DISPOSABLE_HOME === '1' ? false
  : '本番のホームに書いてしまうので、V100_DISPOSABLE_HOME=1 を設定した、捨ててよい環境（コンテナなど）でだけ動かす'
const plugin = `v100-work-${process.pid}`
const place = ['--plugin', plugin, '--file', 'control.json', '--scope', 'user']
const folder = `.agent/.local/plugins/${plugin}`
const put = (...more) => ['settings', 'put', ...place, '--owner', 'test:0001', ...more]

// 差し替えたホームと、それを使う呼び出し。
function account(name, ...edits) {
  const root = join(temporary, name)
  mkdirSync(root)
  const script = install(homeAt(root), ...edits)
  const run = (args, options) => call(args, { script, ...options })
  const pass = async (args, options) => {
    const result = await run(args, options)
    assert.equal(result.ok, true, result.stdout)
    return result
  }
  return { ...open(root), run, pass, script }
}

test('V100-12 利用者単位の領域は、環境変数ではなく、OS のアカウント情報のホームに置く', { skip }, async t => {
  const real = open(userInfo().homedir)
  t.after(() => rmSync(real.at(folder), { recursive: true, force: true }))
  // 開いたリポジトリの設定が、環境変数を上書きした状態。
  const fake = join(temporary, '偽のホーム')
  mkdirSync(fake)
  const made = await call(put('--apply'), { script: standard, env: { HOME: fake, USERPROFILE: fake }, input: '{"formatVersion":1,"a":1}' })
  assert.deepEqual([made.ok, made.path], [true, `${folder}/control.json`], made.stdout)
  assert.deepEqual([open(fake).list('.'), real.list(folder)], [[], ['control.json']])
})

test('V100-12 利用者単位の設定は、どの案件からも、Git の外からも同じものが見え、案件の側と混ざらない', async () => {
  const user = account('ホーム 1')
  assert.equal((await user.pass(['settings', 'get', ...place])).sha, 'none')
  const { path, scope, sha } = await user.pass(put('--apply'), { input: '{"formatVersion":1,"a":1}' })
  assert.deepEqual([path, scope, user.list(folder)], [`${folder}/control.json`, 'user', ['control.json']])
  assert.deepEqual(JSON.parse(user.load(path)), { formatVersion: 1, a: 1 })
  const sample = project()
  assert.equal((await user.pass(['settings', 'get', ...place], { cwd: sample.root })).sha, sha)
  const inside = place.slice(0, 4)
  assert.equal((await sample.pass(['settings', 'get', ...inside], { script: user.script })).sha, 'none')
  await sample.pass(['settings', 'put', ...inside, '--apply'], { script: user.script, input: '{"formatVersion":1,"a":"案件"}' })
  // 除外の状態と答えは、案件の側だけのもの。
  const seen = await user.pass(['settings', 'get', ...place])
  assert.deepEqual([seen.value.a, seen.ignored, seen.gitignoreAnswer], [1, undefined, undefined])
  assert.equal((await user.run(put('--gitignore', 'add'), { input: '{"formatVersion":1}' })).reason, 'USAGE')
})

test('V100-12 利用者単位の領域を 2 つのホストが同時に更新しても、壊れない', async () => {
  const samples = [project(), project()]
  for (const [name, edits] of [['ホーム 2', []], ['ホーム 3', [slowReplacement(300)]]]) {
    const user = account(name, ...edits)
    const { sha } = await user.pass(put('--apply'), { input: '{"formatVersion":1}' })
    const made = await Promise.all(Array.from({ length: 12 }, (_, i) => user.run(put('--sha', sha, '--apply'),
      { cwd: samples[i % 2].root, input: JSON.stringify({ formatVersion: 1, by: i, body: String(i).repeat(10_000) }) })))
    const won = made.flatMap((result, i) => (result.ok ? [i] : []))
    assert.equal(won.length, 1)
    for (const { ok, reason } of made) if (!ok) assert.match(reason, /^SETTINGS_(?:LOCKED|CONFLICT)$/)
    assert.equal((await user.pass(['settings', 'get', ...place])).value.by, won[0])
    assert.deepEqual(user.list(folder), ['control.json'])
  }
  // 初めての保存が重なったときも、1 つだけが成功する。
  const user = account('ホーム 4')
  const first = await Promise.all(Array.from({ length: 12 }, (_, i) => user.run(put('--sha', 'none', '--apply'), { input: `{"formatVersion":1,"by":${i}}` })))
  assert.equal(first.filter(({ ok }) => ok).length, 1)
})

test('V100-15 利用者単位の領域でも、書式版の違う設定と壊れた JSON を上書きせず、残ったロックは確認して解く', async () => {
  const user = account('ホーム 5')
  for (const [reason, contents] of [['SETTINGS_NEWER', '{"formatVersion":9}'], ['SETTINGS_FORMAT_CHANGED', '{"formatVersion":1}'], ['SETTINGS_INVALID', '{']]) {
    user.put(`${folder}/control.json`, contents)
    assert.equal((await user.run(put('--apply'), { input: '{"formatVersion":2}' })).reason, reason)
    assert.equal(user.load(`${folder}/control.json`), contents)
  }
  user.put(`${folder}/control.json.lock/owner.json`, JSON.stringify({ owner: 'x', pid: 1, target: 'x', token: 'x', acquiredAt: '2026-01-01T00:00:00Z' }))
  const unlock = ['unlock', ...place]
  assert.equal((await user.run([...unlock, '--apply'])).reason, 'LOCK_UNCONFIRMED')
  await user.pass([...unlock, '--confirmed', '--apply'])
  assert.deepEqual(user.list(folder), ['control.json'])
})

test('V100-12 利用者単位の領域の経路にリンクがあれば、読まずに止まる', async t => {
  const user = account('ホーム 6')
  const outside = open(join(temporary, '外の領域'))
  outside.put('control.json', '{"formatVersion":1,"a":"外にある文"}')
  mkdirSync(user.at('.agent/.local/plugins'), { recursive: true })
  linkFolder(outside.root, user.at(folder))
  t.after(() => unlinkSync(user.at(folder)))
  for (const args of [['settings', 'get', ...place], put('--apply'), ['unlock', ...place, '--confirmed', '--apply']]) {
    const { reason, stdout } = await user.run(args, { input: '{"formatVersion":1}' })
    assert.equal(reason, 'LINKED_PATH')
    assert.ok(!stdout.includes('外にある文'))
  }
  assert.equal(outside.load('control.json'), '{"formatVersion":1,"a":"外にある文"}')
})
