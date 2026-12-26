// V100-10(a) 調べられなかったことを、「無い」「増えていない」と扱わない。git の失敗、比較の基準が無い状態、番号の使い回し。
// 期待の根拠: 設計書 8.1 節（書く操作は、途中で失敗したら何も残さない）、8.3 節（基準を取れないときは未検査。合格にしない）、12.1 節（未確認を合格にしない）。
import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { hostname } from 'node:os'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { builtRepository, core, ledgerFile } from '../support/example.mjs'
import { evidence, importedRepository } from '../support/legacy.mjs'
import { assertPassed, assertUnchanged, check, cli, cloned, commit, editJson, explain, git, has, readJson, remove, sha256, snapshot, write } from '../support/repo.mjs'

const imported = t => cloned(t, 'imported', importedRepository)
const pendingOf = root => readJson(root, ledgerFile('mini')).events.filter(event => event.type === 'pending')
const fromValidate = ['record', '--name', 'mini', '--type', 'pending', '--from-validate', '--reason', '試験', '--apply']

describe('V100-10(a) git が動かないとき', { concurrency: 4 }, () => {
  test('V100-10(a) git が失敗したら、書く操作も検査も、合格にせず、何も書かない', async t => {
    const root = await imported(t)
    // 版を上げて、書くものがある状態にする。
    editJson(root, `${core('mini')}/plugin.json`, data => { data.version = '1.3.0' })
    const input = JSON.stringify(evidence(root, 'mini'))
    // どの git の呼び出しも、答えを返さずに失敗する状態
    write(root, '.git/config', '[core\n')
    const before = snapshot(root, { git: true })
    const operations = [
      ['validate', '--name', 'mini'], ['build', '--name', 'mini', '--apply'], fromValidate, ['record', '--name', 'mini', '--type', 'test', '--input', '-', '--apply'],
      ['record', '--name', 'mini', '--type', 'release', '--apply'], ['switch', '--name', 'mini', '--candidate', '--apply'], ['import', '--name', 'mini', '--apply'],
      ['withdraw', '--name', 'mini', '--reason', '試験', '--apply'], ['add-skill', '--name', 'mini', '--skill', 'extra', '--description', '説明', '--apply'], ['recover', '--apply']
    ]
    for (const args of operations) {
      const result = await cli(root, args, args.includes('-') ? { input } : {})
      assert.notEqual(result.code, 0, `${args.join(' ')} が合格になった\n${explain(result)}`)
      assertUnchanged(before, snapshot(root, { git: true }), `${args.join(' ')} が書いた`)
    }
    const whole = await check(root)
    assert.notEqual(whole.code, 0, explain(whole))
  })

  test('V100-10(a) Git の外では、git の答えが無くても、作って生成できる', async t => {
    const root = await cloned(t, 'built', builtRepository)
    remove(root, '.git')
    assertPassed(await cli(root, ['build', '--name', 'example', '--apply']))
    const result = await cli(root, ['validate', '--name', 'example'])
    assert.equal(result.code, 2, `比較の基準が無いので、未検査\n${explain(result)}`)
  })
})

test('V100-10(a) 比較の基準が無いときは、増えた公開範囲の記録を、増えていないものとして終わらせない', async t => {
  const root = await imported(t)
  const [recorded] = pendingOf(root)
  assert.ok(recorded.items.length, '検体の確かめ: 増えた公開範囲がある')
  // 承認待ちを書く前に戻し、公開の枝が無い状態にする。
  editJson(root, ledgerFile('mini'), data => { data.events = data.events.filter(event => event.type !== 'pending').map((event, i) => ({ ...event, seq: i + 1 })) })
  commit(root, '承認待ちを書く前')
  const main = git(root, 'rev-parse', 'main')
  git(root, 'branch', '-m', 'main', 'published')
  const before = snapshot(root)
  const refused = await cli(root, fromValidate)
  assert.equal(refused.code, 1, explain(refused))
  assert.match(refused.data.message, /--base/, '次にすることが分かる')
  assertUnchanged(before, snapshot(root))
  const checked = await cli(root, ['validate', '--name', 'mini'])
  assert.equal(checked.code, 2, explain(checked))
  // 基準を渡せば、同じものが記録される。
  assertPassed(await cli(root, [...fromValidate, '--base', main]))
  assert.deepEqual(pendingOf(root).map(event => event.items), [recorded.items])
})

describe('V100-10(a) 途中で終わった操作の番号を、別のプログラムが使っているとき', { concurrency: 2 }, () => {
  const lock = '.agent/.local/plugins/extension-toolkit/apply/lock'
  const machine = sha256(hostname()).slice(0, 12)
  // 動いているプログラムを 1 つ用意し、その番号のロックを置く。offset は、プログラムが始まった時刻から見た、ロックを取った時刻。
  async function held(t, offset) {
    const root = await imported(t)
    const other = spawn(process.execPath, ['-e', "process.stdout.write('x'); setInterval(() => {}, 1000)"], { windowsHide: true, stdio: ['ignore', 'pipe', 'ignore'] })
    t.after(() => other.kill('SIGKILL'))
    const begun = Date.now()
    await new Promise(done => other.stdout.once('data', done))
    write(root, `${lock}/owner.json`, { operation: 'build', pid: other.pid, machine, startedAt: new Date(begun + offset).toISOString() })
    return root
  }

  test('V100-10(a) ロックを取った後に始まったプログラムなら、復元を妨げない', async t => {
    const root = await held(t, -60_000)
    assertPassed(await cli(root, ['recover', '--apply']))
    assert.ok(!has(root, lock), 'ロックが片付いている')
    assertPassed(await cli(root, ['build', '--name', 'mini', '--apply']), '続けて使える')
  })

  test('V100-10(a) ロックを取る前から動いているなら、動いている操作とみなして断る', async t => {
    const root = await held(t, 5_000)
    for (const args of [['recover', '--apply'], ['recover', '--apply', '--confirmed']]) {
      const result = await cli(root, args)
      assert.equal(result.code, 1, explain(result))
      assert.ok(has(root, `${lock}/owner.json`), 'ロックを残す')
    }
  })
})
