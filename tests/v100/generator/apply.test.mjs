// V100-10(a) 適用の途中の競合、強制終了からの復元、並行実行の排他、プレビュー。期待値は、設計書 8.1 節の最後の段落から決める。
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { existsSync, mkdirSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { describe, test } from 'node:test'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { builtRepository, core, output, setVersion, sourceRepository } from '../support/example.mjs'
import { assertPassed, assertUnchanged, cli, cloned, commit, difference, editText, explain, foreign, has, launch, native, readText, remove, snapshot, temporary, write } from '../support/repo.mjs'

const tool = await import(pathToFileURL(join(native, 'apply.mjs')))
const driver = join(dirname(fileURLToPath(import.meta.url)), '../support/interrupt.mjs')
const interrupt = async (root, ...args) => {
  const result = await launch(process.execPath, [driver, root, ...args.map(String)])
  return { ...result, data: JSON.parse(result.stdout || 'null') }
}
const state = root => snapshot(root, { except: ['.agent'] })
const build = root => cli(root, ['build', '--name', 'example', '--apply'])
const recover = (root, ...extra) => cli(root, ['recover', ...extra])

// 追加・変更・削除の全てを含む適用が要る状態。
async function pendingChanges(root) {
  await builtRepository(root)
  setVersion(root, '0.2.0')
  write(root, `${core()}/references/added.md`, '# 足した資料\n')
  remove(root, `${core()}/scripts/lib/unused.mjs`)
  editText(root, `${core()}/skills/inspect/README.md`, text => `${text}\n足した説明。\n`)
  // 前の版の配布物にだけあるファイル。適用で消える。
  for (const target of ['codex', 'portable', 'claude-code']) write(root, `${output(target)}/references/old.md`, '# 前の版の資料\n')
  commit(root, '適用の前')
}
const ready = t => cloned(t, 'pending', pendingChanges)
let finished
// 割り込みが無いときの、適用した後の状態。
const expected = async t => finished ??= (async () => {
  const root = await ready(t)
  assertPassed(await build(root))
  return state(root)
})()

describe('V100-10(a) 適用の途中の編集の競合', { concurrency: 4 }, () => {
  test('V100-10(a) 計画の後、書き始める前に変わっていれば、何も書かない', async t => {
    const root = await ready(t)
    const before = state(root)
    const { code, data } = await interrupt(root, 'stale', 3)
    assert.equal(code, 1)
    assert.equal(data.edited.length, 1)
    assert.deepEqual(difference(before, state(root)), [`* ${data.edited[0]}`], '変わったのは、ほかの人の編集だけ')
    assert.equal(readText(root, data.edited[0]), foreign)
  })

  for (const position of [0, 'middle']) {
    test(`V100-10(a) 途中（${position}）で、まだ書いていないファイルが変わったら止まり、自分の変更だけを戻す`, async t => {
      const root = await ready(t)
      const before = state(root)
      const { code, data } = await interrupt(root, 'ahead', position)
      assert.equal(code, 1)
      assert.deepEqual(difference(before, state(root)), [`* ${data.edited[0]}`])
      assert.equal(readText(root, data.edited[0]), foreign, 'ほかの人の編集が残る')
      assertPassed(await recover(root), '戻し終わっている')
      assertPassed(await build(root), '続けて適用できる')
    })
  }

  test('V100-10(a) 自分が書いた後のファイルを人が直していたら、それには触れず、残りを戻して知らせる', async t => {
    const root = await ready(t)
    const before = state(root)
    const { code, data } = await interrupt(root, 'behind', 'middle')
    assert.equal(code, 1)
    assert.equal(data.edited.length, 2)
    const left = difference(before, state(root)).map(line => line.slice(2)).sort()
    assert.deepEqual(left.filter(path => !data.edited.includes(path) && !data.edited.some(item => item.startsWith(`${path}/`))), [], '自分の変更が残った')
    for (const path of data.edited) assert.equal(readText(root, path), foreign, path)
    assert.ok(data.message.includes(data.edited[0]), `戻せなかったファイルを知らせる: ${data.message}`)
    const after = state(root)
    assert.equal((await build(root)).code, 1, '片付くまで、次の適用を重ねない')
    assertUnchanged(after, state(root), '断った操作が書いた')
    const result = await recover(root, '--apply')
    assert.equal(result.code, 1, '人の編集とぶつかる分が残っていることを知らせる')
    assertUnchanged(after, state(root), '復元が、人の編集を消した')
  })
})

describe('V100-10(a) 強制終了からの復元', { concurrency: 4 }, () => {
  for (const position of [0, 1, 'middle', 'last']) {
    test(`V100-10(a) ${position} 番目を書く前に強制終了しても、保存した一覧から元に戻せる`, async t => {
      const root = await ready(t)
      const before = state(root)
      const killed = await interrupt(root, 'kill', position)
      assert.ok(killed.code !== 0 || killed.signal, '強制終了している')
      const broken = state(root)
      if (killed.data.stop > 0) assert.notDeepEqual(difference(before, broken), [], '試験の準備の誤り: 途中まで書いていない')

      const refused = await build(root)
      assert.equal(refused.code, 1, `途中の状態の上に、次の操作を重ねない\n${explain(refused)}`)
      assertUnchanged(broken, state(root), '断った操作が書いた')
      assertPassed(await recover(root), 'プレビュー')
      assertUnchanged(broken, state(root), 'プレビューが書いた')
      assertPassed(await recover(root, '--apply'))
      assertUnchanged(before, state(root), '元に戻っていない')

      assertPassed(await build(root), '復元の後は、続けて適用できる')
      assertUnchanged(await expected(t), state(root), '割り込みが無いときと同じ結果になる')
    })
  }

  // 0 回目は変更一覧そのもの、それより後は、配布物の書きかけのファイル。
  for (const count of [0, 1, 5]) {
    test(`V100-10(a) 書きかけのファイルを置く途中（${count} 回目の置き換えの直前）で強制終了しても、復元すれば何も残らない`, async t => {
      const root = await ready(t)
      const before = state(root)
      const killed = await interrupt(root, 'kill-rename', count)
      assert.ok(killed.code !== 0 || killed.signal, '強制終了している')
      assertPassed(await recover(root, '--apply'))
      assertUnchanged(before, state(root), '自分の書きかけが残った')
      assertPassed(await build(root))
      assertUnchanged(await expected(t), state(root))
    })
  }

  test('V100-10(a) 復元の途中で強制終了しても、もう一度復元できる', async t => {
    const root = await ready(t)
    const before = state(root)
    await interrupt(root, 'kill', 'last')
    for (const count of [2, 1]) {
      const again = await interrupt(root, 'kill-recover', count)
      assert.ok(again.code !== 0 || again.signal, '復元の途中で強制終了している')
    }
    assertPassed(await recover(root, '--apply'))
    assertUnchanged(before, state(root))
  })

  // 新しいファイルばかりの操作（create）は、ディレクトリだけを作って終わることがある。
  test('V100-10(a) 新しく作る途中で強制終了しても、復元すれば空のディレクトリも残らず、同じ名前で作り直せる', async t => {
    const root = await cloned(t, 'source', sourceRepository)
    const { create } = await import(pathToFileURL(join(native, 'operations.mjs')))
    const args = { name: 'fresh', author: 'Example Publisher', description: '新しい検体を作る' }
    const paths = create(root, args).list.map(({ path }) => path)
    const before = state(root)
    // 前の操作が、ディレクトリを作ったところで終わった状態。どの深さで終わっても、残りを片付ける。
    for (const path of [paths[0], paths.at(-1), 'sources/fresh']) {
      write(root, '.agent/.local/plugins/extension-toolkit/apply/journal.json', { formatVersion: 1, operation: 'create', startedAt: '2026-12-26T00:00:00Z', changes: paths.map(item => ({ path: item, before: null, after: '0'.repeat(64), backup: null })) })
      mkdirSync(join(root, ...(path.includes('.') ? dirname(path) : path).split('/')), { recursive: true })
      assert.equal((await cli(root, ['create', '--name', 'fresh', '--author', args.author, '--description', args.description, '--apply'])).code, 1, '検体の確かめ: 片付くまで作れない')
      assertPassed(await recover(root, '--apply'))
      assert.ok(!has(root, 'sources/fresh'), path)
      assert.deepEqual(difference(before, state(root)).filter(line => !/^\+ (sources|client-adapters)(\/[a-z-]+)?$/.test(line)), [], path)
    }
    assertPassed(await cli(root, ['create', '--name', 'fresh', '--author', args.author, '--description', args.description, '--apply']))
  })

  test('V100-10(a) 強制終了の後に人が直したファイルには触れず、残りを戻して知らせる', async t => {
    const root = await ready(t)
    const before = state(root)
    const killed = await interrupt(root, 'kill', 'last')
    const { paths } = killed.data
    const edited = paths.slice(0, -1).find(path => existsSync(join(root, ...path.split('/'))))
    write(root, edited, foreign)
    const result = await recover(root, '--apply')
    assert.equal(result.code, 1, explain(result))
    assert.ok(result.stdout.includes(edited), `触れなかったファイルを知らせる\n${explain(result)}`)
    assert.equal(readText(root, edited), foreign)
    const left = difference(before, state(root)).map(line => line.slice(2)).filter(path => path !== edited && !edited.startsWith(`${path}/`))
    assert.deepEqual(left, [], '自分の変更が残った')
  })
})

describe('V100-10(a) 並行実行の排他', { concurrency: 4 }, () => {
  // hold は配布物を書いている途中、hold-rename の 0 回目は、変更一覧をまだ置いていない（ロックだけがある）間。
  for (const [title, scenario, position] of [['配布物を書いている途中', 'hold', 'middle'], ['変更一覧を置く前', 'hold-rename', 0]]) test(`V100-10(a) 適用の途中（${title}）に始めたほかの操作と復元は、何も書かずに断る`, async t => {
    const root = await ready(t)
    const signal = join(temporary(t), 'signal')
    const holding = interrupt(root, scenario, position, signal)
    for (let waited = 0; !existsSync(`${signal}.ready`) && waited < 30000; waited += 20) await new Promise(resolve => setTimeout(resolve, 20))
    const during = state(root)
    try {
      for (const args of [['build', '--name', 'example', '--apply'], ['record', '--name', 'example', '--type', 'created', '--apply'], ['add-skill', '--name', 'example', '--skill', 'extra', '--description', '説明', '--apply'], ['recover', '--apply'], ['recover', '--apply', '--confirmed']]) {
        const result = await cli(root, args)
        assert.equal(result.code, 1, `${args.join(' ')}\n${explain(result)}`)
      }
      assertUnchanged(during, state(root), '断った操作が書いた')
    } finally { writeFileSync(`${signal}.go`, '') }
    const { code } = await holding
    assert.equal(code, 0, '先に始めた操作は、最後まで進む')
    assertUnchanged(await expected(t), state(root))
  })

  const attempt = work => { try { work(); return 'done' } catch (error) { return error.code ?? error.message } }
  const lock = '.agent/.local/plugins/extension-toolkit/apply/lock'
  const changesOf = root => [{ path: 'docs/maps/example.json', before: Buffer.from(readText(root, 'docs/maps/example.json')), after: Buffer.from('{}\n') }]

  test('V100-10(a) 復元を始めた後は、もう 1 つの復元も、新しい操作も始まらない', async t => {
    const root = await ready(t)
    const before = state(root)
    await interrupt(root, 'kill', 'last')
    const tried = []
    tool.recover(root, { apply: true, onStep: stage => {
      if (stage !== 'claimed') return
      for (const confirmed of [false, true]) tried.push(attempt(() => tool.recover(root, { apply: true, confirmed })))
      tried.push(attempt(() => tool.applyChanges(root, 'build', changesOf(root))))
    } })
    assert.deepEqual(tried, ['LOCKED', 'LOCKED', 'LOCKED'])
    assertUnchanged(before, state(root))
    assert.ok(!has(root, lock))
  })

  // 8.1 節: 同じリポジトリでの並行実行はロックで防ぐ。遅れた復元が、次の操作の結果とロックを消さない。
  for (const [title, next] of [['終わっている', false], ['まだ動いている', true]]) test(`V100-10(a) 確かめている間に、ほかの復元が済み、次の操作が${title}なら、遅れた復元は何もしない`, async t => {
    const root = await ready(t)
    await interrupt(root, 'kill', 'last')
    let after
    const code = attempt(() => tool.recover(root, { apply: true, onStep: stage => {
      if (stage !== 'checked') return
      tool.recover(root, { apply: true })
      // 前と同じ操作をやり直す。結果は、強制終了した操作が書いたものと同じ内容になる。
      const redo = spawnSync(process.execPath, [join(native, 'scaffold.mjs'), 'build', '--name', 'example', '--apply', '--root', root], { encoding: 'utf8' })
      assert.equal(redo.status, 0, redo.stderr)
      if (next) write(root, `${lock}/owner.json`, { operation: 'build', pid: process.pid, machine: tool.machine(), startedAt: new Date().toISOString(), begun: null })
      after = state(root)
    } }))
    assert.equal(code, 'LOCKED')
    assertUnchanged(after, state(root), '遅れた復元が、次の操作の結果を戻した')
    assertUnchanged(await expected(t), state(root))
    assert.equal(has(root, `${lock}/owner.json`), next, '次の操作のロック')
    assert.ok(!has(root, `${lock}/recover-1.json`), '自分の印を残さない')
  })

  // 計画はロックの前に作る。その間に復元が進むと、「変わらない」とみなしたものが古くなる。
  test('V100-10(a) 計画のときに変わらないとみなしたファイルが、後から変わっていたら、足りないまま成功と答えない', async t => {
    const root = await ready(t)
    assertPassed(await build(root))
    const { Plan } = await import(pathToFileURL(join(native, 'operations.mjs')))
    const stale = `${output('codex')}/README.md`
    const planned = () => {
      const plan = new Plan(root)
      plan.write(stale, readText(root, stale), { update: true })
      return plan
    }
    // ほかに書くものがあるときと、無いとき。
    for (const more of [[{ path: 'docs/maps/extra.json', before: null, after: Buffer.from('{}\n') }], []]) {
      const plan = planned()
      const kept = readText(root, stale)
      write(root, stale, foreign) // 復元か、ほかの操作が変えた
      const before = state(root)
      assert.equal(attempt(() => tool.applyChanges(root, 'build', more, { same: plan.same })), 'PLAN_CONFLICT')
      assertUnchanged(before, state(root))
      write(root, stale, kept)
      assert.equal(attempt(() => tool.applyChanges(root, 'build', more, { same: plan.same })), 'done')
    }
    // ほかの操作の途中（ロックがある間）は、書くものが無くても、「変更なし」と答えない。
    write(root, `${lock}/owner.json`, { operation: 'recover', pid: process.pid, machine: tool.machine(), startedAt: new Date().toISOString(), begun: null })
    const result = await cli(root, ['build', '--name', 'example', '--apply'])
    assert.equal(result.code, 1, explain(result))
    assert.equal(result.data.reason, 'LOCKED')
  })

  test('V100-10(a) 同時に始めた適用は、壊れた状態を残さない', async t => {
    const root = await ready(t)
    const results = await Promise.all(Array.from({ length: 6 }, () => build(root)))
    assert.ok(results.some(result => result.code === 0), results.map(explain).join('\n'))
    assert.ok(results.every(result => result.code === 0 || result.code === 1))
    assertUnchanged(await expected(t), state(root))
    assertPassed(await recover(root), '残っている変更は無い')
  })
})

describe('V100-10(a) プレビューでは何も書かない', { concurrency: 4 }, () => {
  test('V100-10(a) 書く操作の既定はプレビューで、Git の索引と作業領域も変えない', async t => {
    const root = await ready(t)
    const text = ['--description', '説明']
    const input = JSON.stringify({ catalog: 'codex', version: '0.1.0', merge: '#1' })
    const operations = [
      ['create', '--name', 'fresh', '--author', '作者', ...text], ['add-skill', '--name', 'example', '--skill', 'extra', ...text], ['add-mcp', '--name', 'example', '--server', 'extra'],
      ['add-hook', '--name', 'example', '--feature', 'extra', '--kind', 'advice', '--target', 'codex', '--event', 'Stop', ...text], ['add-agent', '--name', 'example', '--agent', 'extra', ...text],
      ['add-command', '--name', 'example', '--command', 'extra', '--skill', 'inspect', ...text], ['plan', '--name', 'example'], ['build', '--name', 'example'],
      ['record', '--name', 'example', '--type', 'created'], ['record', '--name', 'example', '--type', 'release'], ['record', '--name', 'example', '--type', 'listed', '--input', '-'],
      ['register', '--name', 'example', '--target', 'claude-code,codex,copilot', '--marketplace', 'example'], ['recover']
    ]
    const before = snapshot(root, { git: true })
    for (const args of operations) {
      const result = await cli(root, args, args.includes('-') ? { input } : {})
      assertPassed(result, args.join(' '))
      if (!['plan', 'recover'].includes(args[0])) assert.ok(result.data.files.length && result.data.applied === false, `${args[0]} の計画を示す`)
    }
    assertUnchanged(before, snapshot(root, { git: true }), 'プレビューが書いた')
  })
})
