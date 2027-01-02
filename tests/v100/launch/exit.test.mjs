// V100-08(a)　種類と状況ごとの、終了コード・理由コード・入口を起こしたかどうか。
// 期待は、設計書 6.4 節と ADR-105 の「終了コード」、contracts.md の 5 章から決めた。
//   0 は通す。2 は守りが止める。ほかの値では終えない。
//   守りは、理由コードのどれでも 2 で終える。ほかの種類は 0 で終え、理由を標準エラー出力に残す。
//   理由の書式は「[<プラグインの名前>:<機能 ID>] not checked: <理由コード>」。守りは blocked で、後ろに直し方の文が付く。
//   入口は、守りが通すときに 90、止めるときに 2、部品を読み込めないときに 91 で終える。守りの 0 は、判定せずに終わったものとみなす。
//   利用者への知らせ（systemMessage）は、守りのほかで、入口を起こせないときに、SessionStart でだけ出す。
import assert from 'node:assert/strict'
import { chmodSync, existsSync, mkdirSync, readFileSync, rmSync } from 'node:fs'
import { basename, dirname, join } from 'node:path'
import { test } from 'node:test'
import { pathToFileURL } from 'node:url'
import { bash, each, elsewhere, ends, environment, everyWay, execute, forward, fresh, home, launch, listOf, nowhere, Plugin, put, recording, scratch, sideOf, subject, ways, windows, wrapNode } from './lib.mjs'

const passing = ['advice', 'context', 'lifecycle']
const kinds = [...passing, 'guard']
const plugins = Object.fromEntries(Object.entries({
  echo: ends.echo, zero: ends.quit(0), one: ends.quit(1), two: ends.quit(2), three: ends.quit(3), high: ends.quit(200), throws: ends.throws, killed: "process.kill(process.pid, 'SIGKILL')", none: null
}).map(([name, body]) => [name, new Plugin(body)]))

// 状況を 4 つの種類で動かして、上の決まりを確かめる。
//   ran     入口が起こされるか。null は、文面が定めていない
//   guard   守りの終了コード。null は、文面が定めていない（0 か 2）
//   reason  残る理由コード。'' は、理由が無い。true は、どれかがあればよい。null は、文面が定めていない。[守り, ほか] で分けてもよい
//   tag     理由の標識。一覧を読めない場面では、プラグインの名前が付かない
async function rule(t, { plugin = plugins.echo, ran, guard, reason, tag, input = '{}', using = ways, make = () => ({}), ...options }) {
  const [forGuard, forOthers] = Array.isArray(reason) ? reason : [reason, reason]
  const wrong = []
  const open = []
  await each(using.flatMap(way => kinds.map(kind => [way, kind])), async ([way, kind]) => {
    const result = await launch(plugin, { way, kind, input, ...options, ...make(way, kind) })
    const label = `${way} ${kind}: 終了コード ${result.status}、理由 [${result.reasons}]、入口 ${result.ran.length} 回、標準出力 ${JSON.stringify(result.stdout.toString().slice(0, 80))}、標準エラー出力 ${JSON.stringify(result.stderr.slice(0, 200))}`
    const expect = (good, text) => { if (!good) wrong.push(`${text}　${label}`) }
    if (kind === 'guard') expect(guard === null ? [0, 2].includes(result.status) : result.status === guard, `守りは ${guard ?? '0 か 2'}`)
    else expect(result.status === 0, '守りのほかは必ず 0')
    if (ran !== null) expect(result.ran.length === (ran ? 1 : 0), ran ? '入口を 1 回だけ起こす' : '入口を起こさない')
    // 標準出力は、入口が書いたものだけ。
    expect(result.stdout.toString() === (plugin === plugins.echo && result.ran.length ? input : ''), '標準出力に余計なものを出さない')
    const wanted = kind === 'guard' ? forGuard : forOthers
    if (wanted === '') expect(result.stderr === '', '標準エラー出力に何も出さない')
    else if (wanted === true) expect(result.reasons.length > 0, '理由コードを残す')
    else if (wanted) expect(result.reasons.join() === wanted, `理由は ${wanted} の 1 行`)
    for (const [found, verdict] of result.said) expect(found === (tag ?? `v100:${options.id ?? 'feature'}`) && verdict === (kind === 'guard' ? 'blocked' : 'not checked'), '理由の書式')
    if (guard === null || wanted === null || ran === null) open.push(label.slice(0, 120))
  })
  assert.deepEqual(wrong, [])
  return open
}

test('V100-08(a) 入口が通せば 0 で、入口の出力だけが返る', t => rule(t, { ran: true, guard: 0, reason: '', input: '{"a":"日本語"}\n' }))

test('V100-08(a) 守りの入口が、判定せずに 0 で終わると、通さずに止める', async t => {
  await rule(t, { plugin: plugins.zero, ran: true, guard: 2, reason: ['ENTRY_FAILED', ''] })
  // 更新の中断などで、入口が空になったか、文の切れ目で途切れた。どちらも、node は 0 で終わる。
  for (const source of ['', '\n', '// 守りの入口\n', "import { readFileSync } from 'node:fs'\nconst [kind, feature] = process.argv.slice(2)\n"]) await rule(t, { plugin: new Plugin(null, source), ran: false, guard: 2, reason: ['ENTRY_FAILED', ''] })
  // 文の途中で途切れた。
  await rule(t, { plugin: new Plugin(null, 'try {\n  const parts = await im'), ran: false, guard: 2, reason: 'ENTRY_FAILED' })
  // 本物の入口を、どの行で切っても、守りは通らない。
  const entry = readFileSync(new URL('../../../client-adapters/claude-code/anaguma/run.mjs', import.meta.url), 'utf8').split('\n')
  await each([...entry.keys()].filter(line => line % 3 === 0), async line => {
    const { status } = await launch(new Plugin(null, entry.slice(0, line).join('\n')), { way: ways[line % 2], kind: 'guard', input: '{}' })
    assert.equal(status, 2, `${line} 行目まで`)
  })
})

test('V100-08(a) 入口が部品を読み込めずに 91 で終わると、守りは 2、ほかは 0 で終え、理由を残す', t => rule(t, { plugin: new Plugin(ends.quit(91)), ran: true, guard: 2, reason: 'ENTRY_LOAD' }))

for (const [label, plugin] of [['1 で終わる', plugins.one], ['3 で終わる', plugins.three], ['200 で終わる', plugins.high], ['例外で終わる', plugins.throws], ['強制的に止められる', plugins.killed]]) {
  test(`V100-08(a) 入口が${label}と、守りは 2、ほかは 0 で終え、理由を残す`, t => rule(t, { plugin, ran: true, guard: 2, reason: 'ENTRY_FAILED' }))
}
test('V100-08(a) 入口が 2 で終わると、守りは止め、ほかは 0 で通して理由を残す', t => rule(t, { plugin: plugins.two, ran: true, guard: 2, reason: ['', 'ENTRY_FAILED'] }))
test('V100-08(a) 入口を読み込めないと、守りは 2、ほかは 0 で終え、理由を残す', t => rule(t, { plugin: new Plugin(null, 'export const = 1\n'), ran: false, guard: 2, reason: 'ENTRY_FAILED' }))
test('V100-08(a) 入口が無いと、守りは 2、ほかは 0 で終え、理由を残す', t => rule(t, { plugin: plugins.none, ran: false, guard: 2, reason: 'ENTRY_MISSING' }))
test('V100-08(a) 入口の代わりにディレクトリがあると、守りは 2、ほかは 0 で終え、理由を残す', t => rule(t, { plugin: plugins.none, entry: scratch, ran: false, guard: 2, reason: 'ENTRY_MISSING', tag: 'feature' }))

test('V100-08(a) 入口が相対パスだと、起こさずに、守りは 2、ほかは 0 で終え、理由を残す', async t => {
  // 作業ディレクトリから見れば、どれも入口に当たる。開いたリポジトリに置かれた入口を起こさないため。
  const { root } = plugins.echo
  for (const spelled of ['hooks/run.mjs', './hooks/run.mjs', `../${basename(root)}/hooks/run.mjs`, ...(windows ? ['hooks\\run.mjs', 'C:hooks/run.mjs'] : [])]) {
    await rule(t, { make: (way, kind) => ({ cwd: root, args: [kind, spelled, 'feature', 'PreToolUse'] }), ran: false, guard: 2, reason: 'ENTRY_INVALID', tag: 'feature' })
  }
})

test('V100-08(a) 入口が標準エラー出力に書いたものは、そのまま残る', async () => {
  // 守りの理由は、入口が標準エラー出力に書き、ホストがモデルに見せる。
  const reason = '[feature] blocked: 理由の文 😀\n'
  const plugin = new Plugin(null, `import { appendFileSync, writeFileSync } from 'node:fs'
${recording}
writeFileSync(2, ${JSON.stringify(reason)})
process.exit(2)
`)
  await each(ways, async way => {
    const { status, stderr, ran } = await launch(plugin, { way, kind: 'guard' })
    assert.deepEqual([status, stderr, ran.length], [2, reason, 1], way)
  })
})

// --- 外側のシェル --------------------------------------------------------------------------------------------

test('V100-08(a) PowerShell から起こされても、守りは 0 で終わらず、ほかは 0 で通す', { skip: !windows && 'Windows だけ' }, async t => {
  // Codex のシェルが PowerShell のとき、起動の行は PowerShell の命令として動く。-Command は、外部の命令の終了コードを 0 か 1 に丸める。
  // 2 が 1 になるのは限界で（contracts.md の 5 章）、守りは onFailure: block でも止まる。
  for (const [plugin, options, wanted] of [[plugins.echo, {}, []], [plugins.one, {}, ['ENTRY_FAILED']], [plugins.two, {}, null], [plugins.echo, { env: { PATH: nowhere } }, ['NODE_MISSING']]]) {
    await each(kinds, async kind => {
      const { status, reasons } = await launch(plugin, { way: 'PowerShell', kind, ...options })
      if (kind === 'guard' && wanted?.length !== 0) assert.notEqual(status, 0, `${kind} ${reasons}`)
      else assert.equal(status, 0, `${kind} ${reasons}`)
      if (wanted) assert.deepEqual(reasons, wanted, kind)
      if (kind === 'guard' && wanted?.length !== 0) t.diagnostic(`守りの終了コードは、PowerShell から見ると ${status}`)
    })
  }
})

test('V100-08(a) 守りの入口が 256 の倍数で終わり、Windows の bash から 0 に見えても、止める', { skip: !windows && 'Windows だけ' }, async () => {
  for (const code of [256, 512]) {
    const plugin = new Plugin(ends.quit(code))
    await each(ways, async way => assert.deepEqual([(await launch(plugin, { way, kind: 'guard' })).status, (await launch(plugin, { way, kind: 'advice' })).status], [2, 0], `${way} ${code}`))
  }
})

test('V100-08(a) 標準エラー出力が閉じていても、守りは 2、ほかは 0 で終える', { skip: windows && 'Windows では、閉じた標準エラー出力を、ホストと同じ形の行で渡せない' }, async () => {
  for (const kind of kinds) assert.equal((await launch(plugins.echo, { way: 'sh -c', before: 'exec 2>&-; ', kind, env: { PATH: nowhere } })).status, kind === 'guard' ? 2 : 0, kind)
})

// --- 作業ディレクトリ ----------------------------------------------------------------------------------------

test('V100-08(a) 作業ディレクトリを求められないと、守りは 2、ほかは 0 で終え、理由を残す', async t => {
  for (const way of windows ? ['bash -c'] : ['sh -c', 'bash -c']) {
    for (const kind of kinds) {
      const gone = fresh('消える作業ディレクトリ')
      const { status, reasons, stderr, stdout, ran } = await launch(plugins.echo, { way, cwd: gone, before: `/usr/bin/rmdir '${forward(gone)}'; `, kind })
      assert.equal(existsSync(gone), false, '検体の確かめ')
      assert.deepEqual([status, reasons, stdout.length, ran.length], [kind === 'guard' ? 2 : 0, ['DIRECTORY_UNKNOWN'], 0, 0], `${way} ${kind} ${stderr}`)
    }
  }
  if (!windows) return
  // ネットワークの場所を作業ディレクトリにしたときの扱いは、文面が定めていない。
  const cwd = `\\\\localhost\\${elsewhere.replace(':', '$')}`
  if (!existsSync(cwd)) return t.diagnostic('この端末では、自分の共有を開けない')
  for (const way of ['bash -p', 'powershell.exe']) {
    const { status, reasons, ran } = await launch(plugins.echo, { way, cwd, kind: 'guard' })
    assert.ok([0, 2].includes(status))
    t.diagnostic(`ネットワークの作業ディレクトリ ${way}: 終了コード ${status}、入口 ${ran.length} 回 [${reasons}]`)
  }
})

// --- node ----------------------------------------------------------------------------------------------------

test('V100-08(a) node が無いと、守りは 2、ほかは 0 で終え、理由を残す', t => rule(t, { env: { PATH: nowhere }, ran: false, guard: 2, reason: 'NODE_MISSING' }))

test('V100-08(a) node の名前の、起こせないものがあっても、ほかの値では終えない', async t => {
  const folder = fresh('起こせない node')
  const name = windows ? 'node.exe' : 'node'
  mkdirSync(join(folder, 'ディレクトリ', name), { recursive: true })
  await rule(t, { env: { PATH: join(folder, 'ディレクトリ') }, ran: false, guard: 2, reason: 'NODE_MISSING' })
  if (!windows) { // 実行の権限が無い。
    put(join(folder, '権限なし', name), '#!/bin/sh\nexit 0\n')
    await rule(t, { env: { PATH: join(folder, '権限なし') }, ran: false, guard: 2, reason: 'NODE_MISSING' })
  }
  // bash は、実行ファイルでないものを、シェルの命令の並びとして読み直す。文章を置くと、最初の語を命令として起こす。
  // 「node …」と書くと自分自身を呼び続けて、端末のメモリを使い切る（2026-12-26 に起きた）。NUL を入れて、読み直されないようにする。
  put(join(folder, '壊れ', name), Buffer.from('MZ\0\0\0壊れた実行ファイル\0'))
  if (!windows) chmodSync(join(folder, '壊れ', name), 0o755)
  await rule(t, { env: { PATH: join(folder, '壊れ') }, ran: false, guard: 2, reason: 'NODE_MISSING' })
})

test('V100-08(a) node が古いと、守りは 2、ほかは 0 で終え、理由を残す', async t => {
  // 設計書 6.4 節「Node.js 24 以上が必須」。版を偽る node で、入口の部品（serve）に確かめさせる。
  const modern = new Plugin(null, '')
  for (const [side, up] of [['unix', '..'], ['windows', '../..']]) {
    put(modern.entries[side], `import { serve } from '${up}/scripts/_shared/launch/entry.mjs'
await serve({ kind: process.argv[2], feature: process.argv[3], limitMs: 20000, handler: () => '調べた' })
`)
  }
  const pretend = version => {
    const folder = fresh('版を偽る node')
    return wrapNode(folder, process.execPath, ['--import', pathToFileURL(put(join(folder, 'old.mjs'), `Object.defineProperty(process.versions, 'node', { value: '${version}' })
Object.defineProperty(process, 'version', { value: 'v${version}' })
`)).href])
  }
  for (const version of ['22.22.0', '23.11.1', '8.17.0']) await rule(t, { plugin: modern, env: { PATH: pretend(version) }, ran: null, guard: 2, reason: 'NODE_TOO_OLD' })
  // 新しければ動く。上の結果が、偽の node のせいでないこと。
  for (const version of ['24.0.0', '26.3.0', '100.0.0']) {
    const PATH = pretend(version)
    await each(everyWay, async way => {
      const { status, stdout, stderr } = await launch(modern, { way, kind: 'guard', input: '{}', env: { PATH } })
      assert.deepEqual([status, stdout.toString(), stderr], [0, '調べた', ''], `${version} ${way}`)
    })
  }
  // 今の書き方を読めないほど古い node は、入口を読み込む前に 1 で終わる。版は答えられる。
  await rule(t, { plugin: modern, env: { PATH: ancient() }, ran: null, guard: 2, reason: 'NODE_TOO_OLD' })
})
// 入口の書き方（top-level await など）を読めない版の node の代わり。包みが引数を引用符で囲むので、中に引用符を使わない。
const ancient = () => wrapNode(fresh('とても古い node'), process.execPath, ['-e', 'if (process.argv.includes(`--version`)) console.log(`v12.22.9`); else throw SyntaxError()', '--'])

// 入口は process.exit() で終わる。V8 が裏のスレッドで翻訳や掃除をしていると、まれに、本体と裏のスレッドが互いを待って、終わらなくなる。ホストの時間切れまで
// 待たされ、答えも理由も届かない。たくさんの関数を温め、大きなメモリを持ってから答えると起きやすい。下の条件は、裏のスレッドを使わせると、前の 3 つが Linux で、
// 後の 3 つが Windows で、4〜7 割終わらなくなるもの（Node.js 24.24.0・24.16.0。54 通りを測って選んだ）。
test('V100-08(a) 入口は、答えた後に固まらない', async () => {
  const plugin = new Plugin(null, '')
  for (const [side, up] of [['unix', '..'], ['windows', '../..']]) put(plugin.entries[side], `import { serve } from '${up}/scripts/_shared/launch/entry.mjs'
const [count, size, held, turns] = process.env.V100_WORK.split(' ').map(Number)
await serve({ kind: process.argv[2], feature: process.argv[3], limitMs: 20000, handler() {
  const made = Array.from({ length: count }, (_, i) => new Function('a', 'let s = ' + i + ';' + 's = s * 3 + a;'.repeat(size) + 'for (let k = 0; k < 3; k++) s += a * k; return s'))
  const hold = Array.from({ length: held }, () => Buffer.allocUnsafeSlow(1048576))
  for (let i = 0; i < turns; i++) made[i % count](i)
  return { block: 'STOP ' + hold.length }
} })
`)
  const hot = [[100, 200, 33, 8], [100, 200, 33, 12], [100, 200, 60, 12], [200, 100, 33, 8], [200, 100, 33, 16], [200, 100, 60, 8]]
  await each(ways.flatMap(way => hot.flatMap(item => [0, 1, 2, 3].map(i => [way, ...item, i]))), async ([way, count, size, held, more, i]) => {
    const work = [count, size, held, count * more + i * 37 % count].join(' ')
    const { status, stderr } = await launch(plugin, { way, kind: 'guard', input: '{}', env: { V100_WORK: work } })
    assert.deepEqual([status, stderr.trim()], [2, 'STOP ' + held], `${way} ${work}`)
  }, 8)
})

test('V100-08(a) 入口の裏のスレッドは、仕事をしない', { skip: process.platform !== 'linux' && 'スレッドごとの CPU の時間を読めるのは Linux だけ' }, async () => {
  const busy = new Plugin(`const made = Array.from({ length: 1500 }, (_, i) => new Function('a', 'let s = ' + i + '; for (let k = 0; k < 3; k++) s += a * k; return s'))
for (let round = 0; round < 300; round++) for (const work of made) work(round)
const { readdirSync, readFileSync } = await import('node:fs')
const of = (id, name) => readFileSync('/proc/self/task/' + id + '/' + name, 'utf8')
process.stdout.write(JSON.stringify(readdirSync('/proc/self/task').filter(id => of(id, 'comm').startsWith('V8Worker')).map(id => Number(of(id, 'schedstat').split(' ')[0]) / 1e6)))
${ends.pass}`)
  const spent = async program => { const { stdout } = await program; return JSON.parse(stdout.toString()).reduce((sum, ms) => sum + ms, 0) }
  // ランチャーを通さなければ、裏で仕事をする。スレッドを起こすだけでも、混んだ端末では数ミリ秒かかるので、これと比べる。
  const working = await spent(execute(process.execPath, [busy.entries.unix, 'advice', 'feature'], { input: '', env: environment({ V100_RECORD: 'x' }) }))
  assert.ok(working > 20, `ランチャーを通さなくても、裏のスレッドが ${working} ミリ秒しか動かない`)
  for (const way of ways) for (const kind of kinds) {
    const ms = await spent(launch(busy, { way, kind }))
    assert.ok(ms < working / 5, `${way} ${kind}: 裏のスレッドが ${ms} ミリ秒動いた（ランチャーを通さなければ ${working} ミリ秒）`)
  }
})

test('V100-08(a) 裏のスレッドを止める引数を node が知らなければ、付けずに起こし直す', async () => {
  // V8 の引数は、Node.js の版の約束に入っていない。知らない引数では、node は、入力を読まずに 9 で終わる。
  const folder = fresh('引数を知らない node')
  const PATH = wrapNode(folder, process.execPath, [put(join(folder, 'strict.cjs'), `const given = process.argv.slice(2)
if (given[0] === '--single-threaded') { process.stderr.write('node: bad option: ' + given[0] + '\\n'); process.exit(9) }
process.exit(require('node:child_process').spawnSync(process.execPath, given, { stdio: 'inherit' }).status)
`)])
  const input = '{"a":"日本語"}'
  for (const [plugin, guard] of [[plugins.echo, 0], [plugins.two, 2]]) await each(ways.flatMap(way => kinds.map(kind => [way, kind])), async ([way, kind]) => {
    const { status, stdout, ran } = await launch(plugin, { way, kind, input, env: { PATH } })
    assert.deepEqual([status, stdout.toString(), ran.length, ran[0]?.options], [kind === 'guard' ? guard : 0, plugin === plugins.echo ? input : '', 1, []], `${way} ${kind}`)
  })
})

// --- 利用者への知らせと、直し方 ------------------------------------------------------------------------------

const remedies = Object.fromEntries(readFileSync(join(subject, 'reasons.txt'), 'utf8').trimEnd().split('\n').map(line => [line.slice(0, line.indexOf(' ')), line.slice(line.indexOf(' ') + 1)]))
const notice = code => ({ systemMessage: `[v100:feature] フックが動いていません（${code}）。${remedies[code]}` })
// JSON の綴り（\u の使い方）は、2 つのランチャーで違ってよい。1 行で、ほかに何も出さないこと。
const shown = stdout => { const text = stdout.toString(); return text && (text.indexOf('\n') === text.length - 1 ? JSON.parse(text) : text) }

test('V100-08(a) 入口を起こせないことを、セッションの始まりでだけ、利用者に知らせる', async () => {
  const loading = new Plugin(ends.quit(91)), broken = put(join(fresh('起こせない node'), windows ? 'node.exe' : 'node'), Buffer.from('MZ\0\0\0壊れた実行ファイル\0'))
  chmodSync(broken, 0o755)
  const cases = [
    [plugins.echo, { env: { PATH: nowhere } }, 'NODE_MISSING'], [plugins.none, {}, 'ENTRY_MISSING'], [loading, {}, 'ENTRY_LOAD'],
    // 入口を起こしても、読み込む前に終わる場合。入口は、まだ何も書いていない。
    [plugins.echo, { env: { PATH: dirname(broken) } }, 'NODE_MISSING'], [plugins.echo, { env: { PATH: ancient() } }, 'NODE_TOO_OLD']
  ]
  // Copilot CLI の綴り（sessionStart）では知らせない。届く経路を、まだ実測していない。
  for (const event of ['SessionStart', 'Stop', 'PreToolUse', 'UserPromptSubmit', 'PostToolUse', 'SessionEnd', 'sessionStart', '']) {
    await each(cases.flatMap(item => ways.flatMap(way => kinds.map(kind => [...item, way, kind]))), async ([plugin, options, code, way, kind]) => {
      const { status, stdout, reasons } = await launch(plugin, { way, kind, event, ...options })
      const told = kind !== 'guard' && event === 'SessionStart'
      assert.deepEqual([status, reasons, shown(stdout)], [kind === 'guard' ? 2 : 0, [code], told ? notice(code) : ''], `${event} ${way} ${kind} ${code}`)
    })
  }
})

test('V100-08(a) 入口が起きた後の失敗では、入口の出力に、知らせを混ぜない', async () => {
  const plugin = new Plugin(`${ends.echo}\nprocess.exitCode = 1`)
  await each(ways.flatMap(way => kinds.map(kind => [way, kind])), async ([way, kind]) => {
    const { status, stdout, reasons } = await launch(plugin, { way, kind, event: 'SessionStart', input: '{"a":1}' })
    assert.deepEqual([status, stdout.toString(), reasons], [kind === 'guard' ? 2 : 0, '{"a":1}', ['ENTRY_FAILED']], `${way} ${kind}`)
  })
})

test('V100-08(a) 知らせは、機能 ID の書式が違っても、壊れた JSON にならない', async () => {
  for (const id of ['Bad_ID', '日本語', 'a b']) {
    for (const { stdout, status } of await each(ways, way => launch(plugins.echo, { way, id, event: 'SessionStart', env: { PATH: nowhere } }))) assert.deepEqual([status, stdout.toString()], [0, ''], id)
  }
})

test('V100-08(a) 守りが判定できずに止めた文に、プラグインの名前と直し方がある', async () => {
  const cases = [[plugins.echo, { env: { PATH: nowhere } }, 'NODE_MISSING'], [plugins.none, {}, 'ENTRY_MISSING'], [plugins.three, {}, 'ENTRY_FAILED 3'], [new Plugin(ends.quit(91)), {}, 'ENTRY_LOAD']]
  for (const [plugin, options, code] of cases) {
    await each(ways, async way => {
      const { stderr } = await launch(plugin, { way, kind: 'guard', ...options })
      assert.equal(stderr, `[v100:feature] blocked: ${code} ${remedies[code.split(' ')[0]]}\n`, `${way} ${code}`)
    })
  }
  // Node.js が無いときの直し方は、要る版と、使わない場所を言う。
  for (const word of ['Node.js 24 以上', '開いたフォルダの中にある Node.js は使いません']) assert.ok(remedies.NODE_MISSING.includes(word), word)
  // 直し方の一覧が無くても、止める。
  const bare = new Plugin()
  rmSync(join(bare.launch, 'reasons.txt'))
  await each(ways, async way => {
    const { status, stderr } = await launch(bare, { way, kind: 'guard', env: { PATH: nowhere } })
    assert.deepEqual([status, stderr], [2, '[v100:feature] blocked: NODE_MISSING\n'], way)
  })
})

test('V100-08(a) 直し方の一覧は、ランチャーと入口の理由コードの全部にあり、場所・値・JSON を壊す字を含まない', () => {
  // 契約の表（contracts.md の 5 章）と、2 つのランチャーと入口の部品が使うコード。
  const table = [...readFileSync(new URL('../../../docs/restructure/contracts.md', import.meta.url), 'utf8').split('\n## 5')[1].split('\n## 6')[0].matchAll(/^\| (`[A-Z_]+`(?:・`[A-Z_]+`)*) \|/gm)].flatMap(([, cell]) => cell.replaceAll('`', '').split('・'))
  const read = name => readFileSync(join(subject, name), 'utf8')
  const used = [...read('launch.sh').matchAll(/\bfinish ([A-Z_]+)/g), ...read('launch.ps1').matchAll(/Stop-Launch '([A-Z_]+)'/g), ...read('entry.mjs').matchAll(/HookFailure\('([A-Z_]+)'/g)].map(([, code]) => code)
  assert.ok(table.length > 10 && used.length > 20)
  assert.deepEqual([...new Set([...table, ...used])].sort(), Object.keys(remedies))
  for (const [code, text] of Object.entries(remedies)) {
    assert.match(text, /^[^"\\\x00-\x1f/~]+。$/, code)
    // 守りの文は、モデルにも届く。命令の形にせず、直す人を書く（plugin-hooks.md の 6 章）。
    assert.doesNotMatch(text, /ください/, code)
    if (!['INPUT_TOO_LARGE', 'TIME_LIMIT'].includes(code)) assert.match(text, /利用者が/, code)
  }
})

test('V100-08(a) 直し方の文は、どのロケールでも欠けない', async t => {
  const locales = windows ? ['ja_JP.SJIS', 'ja_JP.CP932', 'ja_JP.EUC-JP', 'zh_CN.GBK', 'zh_TW.Big5', 'C', 'C.UTF-8'] : ['C', 'POSIX', 'C.UTF-8', 'ja_JP.SJIS', 'ja_JP.EUC-JP']
  const bashWays = ways.filter(way => !way.startsWith('powershell'))
  for (const locale of locales) for (const name of ['LC_ALL', 'LANG']) {
    await each(bashWays, async way => {
      const { stderr } = await launch(plugins.echo, { way, kind: 'guard', env: { PATH: nowhere, LC_ALL: undefined, [name]: locale } })
      // 無いロケールでは、bash が注意を書き足すことがある。
      assert.ok(stderr.endsWith(`[v100:feature] blocked: NODE_MISSING ${remedies.NODE_MISSING}\n`), `${name}=${locale} ${way}: ${stderr.slice(-200)}`)
    })
  }
})

// --- 引数 ----------------------------------------------------------------------------------------------------

test('V100-08(a) 知らない種類では、入口を起こさず、2 で終え、理由を残す', async () => {
  // 守りの打ち間違いかもしれないので、止める側に倒す（contracts.md の 5 章）。
  for (const kind of ['observe', 'Guard', 'GUARD', 'Advice', 'guards', 'guard-', 'guard advice', '']) {
    await each(ways, async way => {
      const { status, ran, said, stdout } = await launch(plugins.echo, { way, args: [kind, forward(plugins.echo.entries[sideOf(way)]), 'feature', 'SessionStart'] })
      assert.deepEqual([status, ran.length, said, stdout.length], [2, 0, [['feature', 'blocked', 'KIND_UNKNOWN']], 0], `${way} 「${kind}」`)
    })
  }
})

test('V100-08(a) 引数が足りなくても、守りのほかは 0、守りは 0 か 2 で終える', async t => {
  const list = way => kind => [kind, forward(plugins.echo.entries[sideOf(way)])]
  await each(ways, async way => {
    const { status, reasons, ran } = await launch(plugins.echo, { way, args: [] })
    assert.deepEqual([status, reasons, ran.length], [2, ['KIND_UNKNOWN'], 0], `${way} 引数なし`)
  })
  await rule(t, { make: (way, kind) => ({ args: [kind] }), tag: 'hook', ran: false, guard: 2, reason: 'ENTRY_INVALID' })
  // 機能 ID かイベントが無いときの扱いは、文面が定めていない。
  for (const line of await rule(t, { make: (way, kind) => ({ args: list(way)(kind) }), tag: 'v100:hook', ran: null, guard: null, reason: null })) t.diagnostic(`機能 ID なし ${line}`)
  for (const line of await rule(t, { make: (way, kind) => ({ args: [...list(way)(kind), 'feature'] }), ran: null, guard: null, reason: null })) t.diagnostic(`イベントなし ${line}`)
})

test('V100-08(a) 機能 ID の書式が違っても、守りのほかは 0、守りは 0 か 2 で終える', async t => {
  // 書式（features の Schema の kebab-case）に合わない ID を拒むかどうかは、文面が定めていない。
  const seen = new Set()
  for (const id of ['Bad_ID', '../x', 'a b', '日本語', 'x'.repeat(200)]) for (const line of await rule(t, { id, ran: null, guard: null, reason: null })) seen.add(line)
  for (const line of seen) t.diagnostic(line)
})

test('V100-08(a) 入口が、ランチャーの配布物の外にあっても、守りのほかは 0、守りは 0 か 2 で終える', async t => {
  // 外の入口を拒むかどうかは、文面が定めていない。
  const other = new Plugin()
  for (const line of await rule(t, { make: (way, kind) => ({ args: [kind, forward(other.entries[sideOf(way)]), 'feature', 'PreToolUse'] }), ran: null, guard: null, reason: null })) t.diagnostic(line)
})

// --- 記録 ----------------------------------------------------------------------------------------------------

test('V100-08(a) ランチャーは、ネットワークの場所に触らない', { skip: !home && 'ホームの無い利用者。目印を確かめられない' }, async () => {
  // // で始まるパスは、Windows ではネットワークの相手を探しに行く。ルートの .git を「//.git」と綴ると、.git という名前のサーバーを探して固まる。
  // 動いた命令の記録（-x）に、// で始まる場所を確かめる・移る命令が出ないことを見る。文字列どうしの比較は数えない。
  const touching = /(?:\s-(?:[a-hkprstuwxLNOGS]|ef|nt|ot)\s+['"]?\/\/[^/\s])|(?:\s['"]?\/\/[^/\s]\S*\s+-(?:ef|nt|ot)\s)|(?:^\++ (?:cd|pushd|\.|source)\s.*\s['"]?\/\/[^/\s])/
  assert.match("+ [[ -e //.git ]]", touching)
  assert.match("++ [[ -L '//a b/c' ]]", touching)
  assert.match('+ [[ /c -ef //server/c ]]', touching)
  assert.match('+ [[ //server/c -ef /c ]]', touching)
  assert.match("+ cd -P -- '//server/x'", touching)
  assert.doesNotMatch('+ [[ //server/x == /* ]]', touching)
  // Linux では、// で始まるパスもふつうの場所なので、PATH には足さない。
  const PATH = windows ? `\\\\192.0.2.1\\share\\bin;${process.env.PATH}` : process.env.PATH
  for (const cwd of [elsewhere, windows ? 'C:\\' : '/']) {
    const env = environment({ PATH, V100_RECORD: 'x', ...(windows && { CLAUDE_PROJECT_DIR: '\\\\192.0.2.1\\share\\repo' }) })
    const marked = plugins.echo.listing(listOf('v100-none', ['.agent/.local/plugins/v100-none/x.json']))
    const { status, stderr } = await execute(bash, ['-p', '-x', forward(join(marked.launch, 'launch.sh')), 'guard', forward(marked.entries.unix), 'feature', 'PreToolUse'], { cwd, env })
    assert.equal(status, 0, stderr.slice(-400)) // 目印が無いので通る
    const advice = await execute(bash, ['-p', '-x', forward(join(plugins.echo.launch, 'launch.sh')), 'advice', forward(plugins.echo.entries.unix), 'feature', 'PreToolUse'], { cwd, env })
    assert.equal(advice.status, 0)
    const lines = (stderr + advice.stderr).split('\n')
    assert.ok(lines.length > 50, '記録が取れている')
    assert.deepEqual(lines.filter(line => touching.test(line)), [])
  }
})
