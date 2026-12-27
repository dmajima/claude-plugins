// V100-10(a) 調べられなかったことを、「無い」「増えていない」と扱わない。git の失敗、比較の基準が無い状態、番号の使い回し。
// 期待の根拠: 設計書 8.1 節（書く操作は、途中で失敗したら何も残さない）、8.3 節（基準を取れないときは未検査。合格にしない）、12.1 節（未確認を合格にしない）。
import assert from 'node:assert/strict'
import { execFileSync, spawn } from 'node:child_process'
import { chmodSync, readFileSync, writeFileSync } from 'node:fs'
import { hostname } from 'node:os'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { setTimeout as pause } from 'node:timers/promises'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { builtRepository, core, ledgerFile } from '../support/example.mjs'
import { evidence, importedRepository, recordTest } from '../support/legacy.mjs'
import { assertPassed, assertUnchanged, check, cli, cloned, commit, editJson, explain, git, has, launch, native, readJson, remove, sha256, snapshot, temporary, windows, write } from '../support/repo.mjs'

const { machine, startOf } = await import(pathToFileURL(join(native, 'apply.mjs')))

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

// 何回目かの呼び出しだけが失敗する git。失敗の仕方は、終了コード 128 と、シグナルでの終了。
function flaky(t) {
  const folder = temporary(t, 'v100-git-')
  const real = execFileSync('/bin/sh', ['-c', 'command -v git'], { encoding: 'utf8' }).trim()
  writeFileSync(join(folder, 'git'), `#!/bin/sh
n=$(($(cat "$V100_COUNT") + 1))
echo $n > "$V100_COUNT"
if [ $n = "$V100_FAIL" ]; then [ "$V100_HOW" = signal ] && kill -9 $$; echo 'fatal: 一時的な失敗' >&2; exit 128; fi
exec '${real}' "$@"
`)
  chmodSync(join(folder, 'git'), 0o755)
  const count = join(folder, 'count')
  // 動かして、結果と、git を呼んだ回数を返す。
  return async (run, fail = 0, how = 'status') => {
    writeFileSync(count, '0\n')
    const result = await run({ env: { PATH: `${folder}:${process.env.PATH}`, V100_COUNT: count, V100_FAIL: String(fail), V100_HOW: how } })
    return { result, calls: Number(readFileSync(count, 'utf8')) }
  }
}

describe('V100-10(a) git の呼び出しのどれか 1 回だけが失敗しても、合格にしない', { concurrency: 4, skip: windows && '偽の git を、シェルの台本で作るため、Linux だけ' }, () => {
  const operations = {
    '検査': [root => options => cli(root, ['validate', '--name', 'mini'], options)],
    'リポジトリ全体の検査': [root => options => check(root, [], options)],
    '生成': [root => options => cli(root, ['build', '--name', 'mini', '--apply'], options), root => editJson(root, `${core('mini')}/plugin.json`, data => { data.version = '1.3.0' })],
    '増えた公開範囲の記録': [root => options => cli(root, fromValidate, options), root => {
      editJson(root, ledgerFile('mini'), data => { data.events = data.events.filter(event => event.type !== 'pending').map((event, i) => ({ ...event, seq: i + 1 })) })
    }],
    '内容の記録': [root => options => cli(root, ['record', '--name', 'mini', '--type', 'release', '--apply'], options)],
    '切替': [root => options => cli(root, ['switch', '--name', 'mini', '--apply'], options), async root => {
      await recordTest(root, 'mini', evidence(root, 'mini'))
      commit(root, '実測')
    }],
    '取り込み直し': [root => options => cli(root, ['import', '--name', 'mini', '--apply'], options), root => {
      remove(root, `${core('mini')}/README.md`)
      remove(root, 'docs/imports/mini.json')
    }]
  }
  for (const [title, [command, prepare = () => {}]] of Object.entries(operations)) test(`V100-10(a) ${title}`, async t => {
    const root = await imported(t)
    await prepare(root)
    const before = snapshot(root)
    const run = flaky(t)
    const calls = []
    for (let fail = 1; ; fail++) {
      const { result, calls: made } = await run(command(root), fail, fail % 2 ? 'status' : 'signal')
      if (made < fail) break // 失敗させる回に届かなかった。全ての呼び出しを確かめた
      calls.push(result.code)
      assert.notEqual(result.code, 0, `${fail} 回目の git の失敗で、合格になった\n${explain(result)}`)
      assertUnchanged(before, snapshot(root), `${fail} 回目の git の失敗で、書いた`)
      assert.ok(fail < 400, '終わらない')
    }
    t.diagnostic(`${title}: git の呼び出し ${calls.length} 回`)
    assert.ok(calls.length >= 5, '検体の確かめ: git を呼んでいる')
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
  // 動いているプログラムを 1 つ用意し、その番号のロックを置く。offset は、プログラムの始まりから見た、ロックに書いてある始まり（ミリ秒。Linux では 10 ミリ秒の単位）。
  async function held(t, offset) {
    const root = await imported(t)
    const other = spawn(process.execPath, ['-e', "process.stdout.write('x'); setInterval(() => {}, 1000)"], { windowsHide: true, stdio: ['ignore', 'pipe', 'ignore'] })
    t.after(() => other.kill('SIGKILL'))
    await new Promise(done => other.stdout.once('data', done))
    const begun = startOf(other.pid) + (windows ? offset : offset / 10)
    write(root, `${lock}/owner.json`, { operation: 'build', pid: other.pid, machine: machine(), startedAt: new Date().toISOString(), begun })
    return { root, other }
  }

  // 並べて動かすと、終わった番号は、すぐ後（1 秒より短い間）に、別のプログラムのものになる。
  for (const offset of [-60_000, -300]) test(`V100-10(a) ロックを取ったプロセスの ${-offset} ミリ秒後に始まったプログラムなら、復元を妨げない`, async t => {
    const { root } = await held(t, offset)
    assertPassed(await cli(root, ['recover', '--apply']))
    assert.ok(!has(root, lock), 'ロックが片付いている')
    assertPassed(await cli(root, ['build', '--name', 'mini', '--apply']), '続けて使える')
  })

  // 番号を使い回すのは、git のような、すぐに終わるプログラムのことが多い。
  test('V100-10(a) 始まりを調べている間に終わったプログラムなら、復元を妨げない', { skip: !['win32', 'linux'].includes(process.platform) && 'プロセスの始まりを調べられない OS' }, async t => {
    const { root, other } = await held(t, -60_000)
    const result = await launch(process.execPath, [fileURLToPath(new URL('../support/interrupt.mjs', import.meta.url)), root, 'end-owner'])
    assert.equal(result.code, 0, result.stderr)
    assert.deepEqual(JSON.parse(result.stdout), { ended: true }, '検体の確かめ: 調べる直前に終わらせている')
    for (let i = 0; i < 100 && other.exitCode === null && other.signalCode === null; i++) await pause(50)
    assert.ok(other.exitCode !== null || other.signalCode !== null, '検体の確かめ: 持ち主が終わっている')
    assert.ok(!has(root, lock), 'ロックが片付いている')
  })

  // 1 回目は調べられず、番号は使われている、という場面。調べ直して分かれば、それで決め、分からないままなら、動いている操作とみなす。
  for (const [title, offset, count, answer] of [['後から始まったプログラムなら、調べ直して復元する', -60_000, 1, 'ok'], ['持ち主そのものなら、調べ直して断る', 0, 1, 'LOCKED'], ['続けて調べられなければ、動いている操作とみなして断る', -60_000, 9, 'LOCKED']]) {
    test(`V100-10(a) 始まりを調べられないことがあっても、${title}`, { skip: !['win32', 'linux'].includes(process.platform) && 'プロセスの始まりを調べられない OS' }, async t => {
      const { root } = await held(t, offset)
      const result = await launch(process.execPath, [fileURLToPath(new URL('../support/interrupt.mjs', import.meta.url)), root, 'blind-owner', String(count)])
      assert.deepEqual([result.code, result.stdout.trim()], [0, answer], result.stderr)
      assert.equal(has(root, lock), answer !== 'ok')
    })
  }

  test('V100-10(a) ロックを取ったプロセスそのものなら、動いている操作とみなして断る', async t => {
    const { root } = await held(t, 0)
    for (const args of [['recover', '--apply'], ['recover', '--apply', '--confirmed']]) {
      const result = await cli(root, args)
      assert.equal(result.code, 1, explain(result))
      assert.ok(has(root, `${lock}/owner.json`), 'ロックを残す')
    }
  })

  // WSL のホスト名は、既定で Windows と同じ。番号は通じないので、無い番号でも「終わった」とは言えない。
  test('V100-10(a) 同じ名前の、番号の通じない所（WSL と Windows など）が取ったロックは、利用者が確かめるまで片付けない', async t => {
    const root = await imported(t)
    write(root, `${lock}/owner.json`, { operation: 'build', pid: 999999, machine: sha256(hostname()).slice(0, 12), startedAt: new Date().toISOString(), begun: 1 })
    const result = await cli(root, ['recover', '--apply'])
    assert.equal(result.code, 1, explain(result))
    assert.match(result.stdout, /--confirmed/)
    assert.ok(has(root, `${lock}/owner.json`), 'ロックを残す')
    assertPassed(await cli(root, ['recover', '--apply', '--confirmed']))
    assert.ok(!has(root, lock))
  })
})
