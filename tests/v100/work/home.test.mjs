// V100-12・V100-15　利用者単位の領域（~/.agent/.local/plugins/）。本番のホームに書くので、捨ててよい環境でだけ動かす。
import assert from 'node:assert/strict'
import { mkdirSync, rmSync, unlinkSync } from 'node:fs'
import { userInfo } from 'node:os'
import { join } from 'node:path'
import { test } from 'node:test'
import { call, home as temporary, install, linkFolder, open, project, slowReplacement, standard } from './bench.mjs'

const skip = process.env.V100_DISPOSABLE_HOME === '1' ? false
  : '本番のホームに書いてしまうので、V100_DISPOSABLE_HOME=1 を設定した、捨ててよい環境（コンテナなど）でだけ動かす'
const plugin = `v100-work-${process.pid}`
const place = ['--plugin', plugin, '--file', 'control.json', '--scope', 'user']
const folder = `.agent/.local/plugins/${plugin}`
const account = open(userInfo().homedir)
const pass = async (args, options) => {
  const result = await call(args, options)
  assert.equal(result.ok, true, result.stdout)
  return result
}
const clean = () => rmSync(account.at(folder), { recursive: true, force: true })

test('V100-12 利用者単位の領域は、環境変数ではなく、OS のアカウント情報のホームに置く', { skip }, async t => {
  t.after(clean)
  // 開いたリポジトリの設定が、環境変数を上書きした状態。Git の外でも使える。
  const fake = join(temporary, '偽のホーム')
  mkdirSync(fake)
  const env = { HOME: fake, USERPROFILE: fake }
  assert.equal((await pass(['settings', 'get', ...place], { env })).sha, 'none')
  const { path, scope, sha } = await pass(['settings', 'put', ...place, '--apply'], { env, input: '{"formatVersion":1,"a":1}' })
  assert.deepEqual([path, scope], [`${folder}/control.json`, 'user'])
  assert.deepEqual([open(fake).list('.'), account.list(folder)], [[], ['control.json']])
  assert.deepEqual(JSON.parse(account.load(path)), { formatVersion: 1, a: 1 })
  // どの案件からも、同じものが見える。
  const sample = project()
  assert.equal((await sample.pass(['settings', 'get', ...place])).sha, sha)
  // 案件の側とは混ざらない。
  const inside = ['settings', 'get', ...place.slice(0, 4)]
  assert.equal((await sample.pass(inside)).sha, 'none')
  await sample.pass(['settings', 'put', ...place.slice(0, 4), '--apply'], { input: '{"formatVersion":1,"a":"案件"}' })
  assert.equal((await sample.pass(['settings', 'get', ...place])).value.a, 1)
  // 除外の答えは、案件の側だけのもの。
  assert.equal((await call(['settings', 'put', ...place, '--gitignore', 'add'], { input: '{"formatVersion":1}' })).reason, 'USAGE')
})

test('V100-12 利用者単位の領域を 2 つのホストが同時に更新しても、壊れない', { skip }, async t => {
  t.after(clean)
  const samples = [project(), project()]
  for (const script of [standard, install(slowReplacement(300))]) {
    clean()
    const { sha } = await pass(['settings', 'put', ...place, '--apply'], { input: '{"formatVersion":1}' })
    const made = await Promise.all(Array.from({ length: 12 }, (_, i) => call(['settings', 'put', ...place, '--sha', sha, '--owner', i % 2 ? 'claude' : 'codex', '--apply'],
      { script, cwd: samples[i % 2].root, input: JSON.stringify({ formatVersion: 1, by: i, body: String(i).repeat(10_000) }) })))
    const won = made.flatMap((result, i) => (result.ok ? [i] : []))
    assert.equal(won.length, 1)
    for (const { ok, reason } of made) if (!ok) assert.match(reason, /^SETTINGS_(?:LOCKED|CONFLICT)$/)
    assert.equal((await pass(['settings', 'get', ...place])).value.by, won[0])
    assert.deepEqual(account.list(folder), ['control.json'])
  }
  // 初めての保存が重なったときも、1 つだけが成功する。
  clean()
  const first = await Promise.all(Array.from({ length: 12 }, (_, i) =>
    call(['settings', 'put', ...place, '--sha', 'none', '--apply'], { input: `{"formatVersion":1,"by":${i}}` })))
  assert.equal(first.filter(({ ok }) => ok).length, 1)
})

test('V100-15 利用者単位の領域でも、新しい書式版と壊れた JSON を上書きせず、残ったロックは確認して解く', { skip }, async t => {
  t.after(clean)
  for (const [reason, contents] of [['SETTINGS_NEWER', '{"formatVersion":9}'], ['SETTINGS_INVALID', '{']]) {
    account.put(`${folder}/control.json`, contents)
    assert.equal((await call(['settings', 'put', ...place, '--apply'], { input: '{"formatVersion":1}' })).reason, reason)
    assert.equal(account.load(`${folder}/control.json`), contents)
  }
  account.put(`${folder}/control.json.lock/owner.json`, JSON.stringify({ owner: 'x', pid: 1, target: 'x', token: 'x', acquiredAt: '2026-01-01T00:00:00Z' }))
  const unlock = ['unlock', ...place]
  assert.equal((await call([...unlock, '--apply'])).reason, 'LOCK_UNCONFIRMED')
  await pass([...unlock, '--confirmed', '--apply'])
  assert.deepEqual(account.list(folder), ['control.json'])
})

test('V100-12 利用者単位の領域の経路にリンクがあれば、読まずに止まる', { skip }, async t => {
  const outside = open(join(temporary, '外の領域'))
  outside.put('control.json', '{"formatVersion":1,"a":"外にある文"}')
  mkdirSync(account.at('.agent/.local/plugins'), { recursive: true })
  linkFolder(outside.root, account.at(folder))
  t.after(() => unlinkSync(account.at(folder)))
  for (const args of [['settings', 'get', ...place], ['settings', 'put', ...place, '--apply']]) {
    const { reason, stdout } = await call(args, { input: '{"formatVersion":1}' })
    assert.equal(reason, 'LINKED_PATH')
    assert.ok(!stdout.includes('外にある文'))
  }
  assert.equal(outside.load('control.json'), '{"formatVersion":1,"a":"外にある文"}')
})
