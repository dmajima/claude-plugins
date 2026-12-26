// V100-08(a)　種類と状況ごとの、終了コード・理由コード・入口を起こしたかどうか。
// 期待は、設計書 6.4 節と ADR-105 の「終了コード」、contracts.md の 5 章から決めた。
//   0 は通す。2 は守りが止める。ほかの値では終えない。
//   守りは、理由コードのどれでも 2 で終える。ほかの種類は 0 で終え、理由だけを標準エラー出力に残す。
//   理由の書式は「[<機能 ID>] not checked: <理由コード>」。守りは blocked。
import assert from 'node:assert/strict'
import { chmodSync, existsSync, mkdirSync } from 'node:fs'
import { basename, join } from 'node:path'
import { test } from 'node:test'
import { pathToFileURL } from 'node:url'
import { bash, each, elsewhere, ends, environment, everyWay, execute, forward, fresh, home, launch, nowhere, Plugin, put, recording, scratch, sideOf, ways, windows, wrapNode } from './lib.mjs'

const passing = ['advice', 'context', 'lifecycle']
const kinds = [...passing, 'guard']
const plugins = Object.fromEntries(Object.entries({
  echo: ends.echo, one: ends.quit(1), two: ends.quit(2), three: ends.quit(3), high: ends.quit(200), throws: ends.throws, killed: "process.kill(process.pid, 'SIGKILL')", none: null
}).map(([name, body]) => [name, new Plugin(body)]))

// 状況を 4 つの種類で動かして、上の決まりを確かめる。
//   ran     入口が起こされるか。null は、文面が定めていない
//   guard   守りの終了コード。null は、文面が定めていない（0 か 2）
//   reason  残る理由コード。'' は、理由が無い。true は、どれかがあればよい。null は、文面が定めていない。[守り, ほか] で分けてもよい
async function rule(t, { plugin = plugins.echo, ran, guard, reason, input = '{}', using = ways, make = () => ({}), ...options }) {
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
    for (const [id, verdict] of result.said) expect(id === (options.id ?? 'feature') && verdict === (kind === 'guard' ? 'blocked' : 'not checked'), '理由の書式')
    if (guard === null || wanted === null || ran === null) open.push(label.slice(0, 120))
  })
  assert.deepEqual(wrong, [])
  return open
}

test('V100-08(a) 入口が 0 で終われば 0 で、入口の出力だけが返る', t => rule(t, { ran: true, guard: 0, reason: '', input: '{"a":"日本語"}\n' }))

for (const [label, plugin] of [['1 で終わる', plugins.one], ['3 で終わる', plugins.three], ['200 で終わる', plugins.high], ['例外で終わる', plugins.throws], ['強制的に止められる', plugins.killed]]) {
  test(`V100-08(a) 入口が${label}と、守りは 2、ほかは 0 で終え、理由を残す`, t => rule(t, { plugin, ran: true, guard: 2, reason: 'ENTRY_FAILED' }))
}
test('V100-08(a) 入口が 2 で終わると、守りは止め、ほかは 0 で通して理由を残す', t => rule(t, { plugin: plugins.two, ran: true, guard: 2, reason: ['', 'ENTRY_FAILED'] }))
test('V100-08(a) 入口を読み込めないと、守りは 2、ほかは 0 で終え、理由を残す', t => rule(t, { plugin: new Plugin(null, 'export const = 1\n'), ran: false, guard: 2, reason: 'ENTRY_FAILED' }))
test('V100-08(a) 入口が無いと、守りは 2、ほかは 0 で終え、理由を残す', t => rule(t, { plugin: plugins.none, ran: false, guard: 2, reason: 'ENTRY_MISSING' }))
test('V100-08(a) 入口の代わりにディレクトリがあると、守りは 2、ほかは 0 で終え、理由を残す', t => rule(t, { plugin: plugins.none, entry: scratch, ran: false, guard: 2, reason: 'ENTRY_MISSING' }))

test('V100-08(a) 入口が相対パスだと、起こさずに、守りは 2、ほかは 0 で終え、理由を残す', async t => {
  // 作業ディレクトリから見れば、どれも入口に当たる。開いたリポジトリに置かれた入口を起こさないため。
  const { root } = plugins.echo
  for (const spelled of ['hooks/run.mjs', './hooks/run.mjs', `../${basename(root)}/hooks/run.mjs`, ...(windows ? ['hooks\\run.mjs', 'C:hooks/run.mjs'] : [])]) {
    await rule(t, { make: (way, kind) => ({ cwd: root, args: [kind, spelled, 'feature'] }), ran: false, guard: 2, reason: 'ENTRY_INVALID' })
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

test('V100-08(a) 限界: 守りの入口が 256 の倍数で終わると、Windows の bash には 0 に見える', { skip: !windows && 'Windows だけ', todo: '塞げない限界。serve を使う入口は、0 と 2 のほかで終わらない（contracts.md の 5 章）' }, async t => {
  for (const code of [256, 512]) {
    const plugin = new Plugin(ends.quit(code))
    const [sh, ps1] = await each(ways, async way => (await launch(plugin, { way, kind: 'guard' })).status)
    t.diagnostic(`入口が ${code} で終わる: launch.sh は ${sh}、launch.ps1 は ${ps1}`)
    // 限界の記録なので、todo にして、合格とは数えない。落ちたら、限界が変わったので、文書を見直す。
    assert.deepEqual([sh, ps1], [0, 2])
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
  await rule(t, { env: { PATH: join(folder, '壊れ') }, ran: false, guard: 2, reason: true })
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
  // 今の書き方を読めないほど古い node は、入口を読み込む前に 1 で終わる。
  const ancient = wrapNode(fresh('とても古い node'), process.execPath, ['-e', 'throw SyntaxError()', '--'])
  await rule(t, { plugin: modern, env: { PATH: ancient }, ran: null, guard: 2, reason: 'ENTRY_FAILED' })
})

// --- 引数 ----------------------------------------------------------------------------------------------------

test('V100-08(a) 知らない種類では、入口を起こさず、2 で終え、理由を残す', async () => {
  // 守りの打ち間違いかもしれないので、止める側に倒す（contracts.md の 5 章）。
  for (const kind of ['observe', 'Guard', 'GUARD', 'Advice', 'guards', 'guard-', 'guard advice', '']) {
    await each(ways, async way => {
      const { status, ran, said, stdout } = await launch(plugins.echo, { way, args: [kind, forward(plugins.echo.entries[sideOf(way)]), 'feature'] })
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
  await rule(t, { make: (way, kind) => ({ args: [kind] }), id: 'hook', ran: false, guard: 2, reason: 'ENTRY_INVALID' })
  // 機能 ID が無いときの扱いは、文面が定めていない。
  for (const line of await rule(t, { make: (way, kind) => ({ args: list(way)(kind) }), id: 'hook', ran: null, guard: null, reason: null })) t.diagnostic(`機能 ID なし ${line}`)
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
  for (const line of await rule(t, { make: (way, kind) => ({ args: [kind, forward(other.entries[sideOf(way)]), 'feature'] }), ran: null, guard: null, reason: null })) t.diagnostic(line)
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
    const { status, stderr } = await execute(bash, ['-p', '-x', forward(join(plugins.echo.launch, 'launch.sh')), 'guard', forward(plugins.echo.entries.unix), 'feature', '.agent/.local/plugins/v100-none/x.json'], { cwd, env })
    assert.equal(status, 0, stderr.slice(-400)) // 目印が無いので通る
    const advice = await execute(bash, ['-p', '-x', forward(join(plugins.echo.launch, 'launch.sh')), 'advice', forward(plugins.echo.entries.unix), 'feature'], { cwd, env })
    assert.equal(advice.status, 0)
    const lines = (stderr + advice.stderr).split('\n')
    assert.ok(lines.length > 50, '記録が取れている')
    assert.deepEqual(lines.filter(line => touching.test(line)), [])
  }
})
