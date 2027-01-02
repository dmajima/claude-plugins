// V100-08(a)　入口が使う部品（entry.mjs）。serve・narrowPath・repositoryRanges・accountHome・HookFailure。
// 期待の根拠: 設計書 6.1 節の表、6.4 節の「助言の失敗」「守りの失敗」と「解析不能」、contracts.md の 5 章の理由コードの表。
import assert from 'node:assert/strict'
import { execFileSync, spawn } from 'node:child_process'
import { existsSync, mkdirSync, readFileSync, realpathSync, symlinkSync } from 'node:fs'
import { dirname, join, parse, sep } from 'node:path'
import { test } from 'node:test'
import { pathToFileURL } from 'node:url'
import { each, elsewhere, ends, environment, execute, fresh, git, home as account, launch, nodeFolder, pathOf, Plugin, powershell, put, recording, repository, shortName, subject, swapCase, Traps, ways, windows } from './lib.mjs'

const others = ['advice', 'context', 'lifecycle']
const kinds = [...others, 'guard']
const module = pathToFileURL(join(subject, 'entry.mjs')).href
const script = body => put(join(fresh('入口'), 'run.mjs'), `import { existsSync, writeFileSync, writeSync } from 'node:fs'
import { spawnSync } from 'node:child_process'
import { accountHome, HookFailure, narrowPath, repositoryRanges, serve } from ${JSON.stringify(module)}
const [kind, feature] = process.argv.slice(2)
${body}
`)
const run = (body, { kind = 'guard', limit = 15_000, ...options } = {}) => execute(process.execPath, ['--single-threaded', script(body), kind, 'feature'], { input: '{}', limit, ...options })
const serving = (handler, more = '') => `await serve({ kind, feature, limitMs: 8000, handler: ${handler}${more} })`
const said = (kind, code) => `[feature] ${kind === 'guard' ? 'blocked' : 'not checked'}: ${code}`

// 通したときの終了コード。守りの 0 は、判定せずに終わったものとみなされる（contracts.md の 5 章）。
const passed = kind => kind === 'guard' ? 90 : 0

// 失敗したときの決まり。守りは 2、ほかは 0。標準出力には何も出さず（文脈の追加なら、何も追加しない）、理由を残す。
async function refused(label, body, code, options = {}) {
  await each(options.kinds ?? kinds, async kind => {
    const { status, stdout, stderr, took } = await run(body, { ...options, kind })
    assert.deepEqual([status, stdout.toString()], [kind === 'guard' ? 2 : 0, ''], `${label} ${kind} ${stderr}`)
    assert.ok(stderr.split(/\r?\n/).some(line => line === said(kind, code) || line.startsWith(said(kind, code) + ' ')), `${label} ${kind}: ${code} を残す。実際は ${JSON.stringify(stderr.slice(0, 300))}`)
    if (options.within) assert.ok(took < options.within, `${label} ${kind} に ${took} ms`)
  })
}

// --- 結果 ----------------------------------------------------------------------------------------------------

test('V100-08(a) serve は、機能が返した文字列だけを標準出力に出して、守りは 90、ほかは 0 で終える', async () => {
  for (const text of ['調べた 😀', '改行つき\n', '{"a":"\\u3042"}\r\n', ' ', 'あ'.repeat(700_000)]) {
    await each(kinds, async kind => {
      const { status, stdout, stderr } = await run(serving(`() => ${JSON.stringify(text)}`), { kind })
      assert.ok(status === passed(kind) && stderr === '' && stdout.equals(Buffer.from(text)), `${kind} ${status} ${stderr} ${stdout.length}`)
    })
  }
  for (const kind of kinds) assert.deepEqual(Object.values(await run(serving("async () => ''"), { kind })).slice(0, 3).map(String), [String(passed(kind)), '', ''], kind)
})

test('V100-08(a) serve は、入力をそのまま機能に渡し、締め切りの時刻を知らせる', async () => {
  const input = JSON.stringify({ a: '日本語 😀\u0000', b: [1, { c: null }], 大きい: 'x'.repeat(5_000_000) })
  const { status, stdout, stderr } = await run(serving('(input, until) => JSON.stringify([input, until - Date.now()])'), { input: input + '\n' })
  assert.deepEqual([status, stderr], [90, ''])
  const [given, left] = JSON.parse(stdout)
  assert.deepEqual(given, JSON.parse(input))
  assert.ok(left > 0 && left <= 8000, String(left))
})

test('V100-08(a) serve は、守りの block だけを 2 で止め、理由を標準エラー出力に出す', async () => {
  const { status, stdout, stderr } = await run(serving("() => ({ block: '[feature] blocked: 理由の文' })"))
  assert.deepEqual([status, stdout.toString(), stderr], [2, '', '[feature] blocked: 理由の文\n'])
  // 助言の結果には、許可や拒否を含めない（6.1 節）。
  await refused('守りのほかの block', serving("() => ({ block: '止める' })"), 'RESULT_INVALID', { kinds: others })
})

test('V100-08(a) serve は、対象外を理由つきで通すが、守りの対象外は認めない', async () => {
  await refused('対象外', serving("() => ({ skip: 'NOT_TARGET' })"), 'NOT_TARGET', { kinds: others })
  // 守りは skipped を返さない。判定できなければ拒否する（6.1 節）。
  await refused('守りの対象外', serving("() => ({ skip: 'NOT_TARGET' })"), 'RESULT_INVALID', { kinds: ['guard'] })
})

test('V100-08(a) serve は、決まった形でない結果を失敗として扱う', async () => {
  // 真偽値や数で許可を表したつもりの守りが、黙って通らないこと。
  const wrong = []
  for (const value of ['false', '0', 'NaN', 'true', '1', '5n', '() => 1', '[]', '{}', '{ allow: true }', "{ block: '' }", '{ block: 0 }']) {
    for (const kind of ['guard', 'advice']) await refused(value, serving(`() => (${value})`), 'RESULT_INVALID', { kinds: [kind] }).catch(error => wrong.push(error.message.split('\n')[0]))
  }
  // 値を返し忘れた守りは、通さずに止める。ほかの種類の undefined は、何も出さない（entry.mjs の serve の説明）。
  for (const value of ['undefined', 'null']) await refused(value, serving(`() => ${value}`), 'RESULT_INVALID', { kinds: ['guard'] }).catch(error => wrong.push(error.message.split('\n')[0]))
  await refused('null', serving('() => null'), 'RESULT_INVALID', { kinds: others }).catch(error => wrong.push(error.message.split('\n')[0]))
  for (const kind of others) assert.deepEqual(Object.values(await run(serving('() => {}'), { kind })).slice(0, 3).map(String), ['0', '', ''], kind)
  assert.deepEqual(wrong, [])
})

// --- 失敗と時間切れ ------------------------------------------------------------------------------------------

test('V100-08(a) serve は、機能のどんな失敗でも、守りは 2、ほかは 0 で終える', async () => {
  const failures = {
    '例外': "() => { throw Error('x') }", '拒否': "async () => { throw Error('x') }", '例外でないもの': "() => { throw 'x' }", 'null': '() => { throw null }',
    '後からの例外': "() => new Promise(() => setTimeout(() => { throw Error('x') }, 50))", '受け手のない拒否': "() => { Promise.reject(Error('x')); return new Promise(() => {}) }"
  }
  for (const [label, handler] of Object.entries(failures)) await refused(label, serving(handler), 'ENTRY_FAILED')
  await refused('理由つきの失敗', serving("() => { throw new HookFailure('GIT_FAILED') }"), 'GIT_FAILED')
  await refused('詳細つきの失敗', serving("async () => { throw new HookFailure('GIT_FAILED', '128') }"), 'GIT_FAILED')
})

test('V100-08(a) serve は、時間切れで、守りは 2、ほかは 0 で終える', async () => {
  const limited = handler => `await serve({ kind, feature, limitMs: 700, handler: ${handler} })`
  await refused('終わらない機能', limited('() => new Promise(() => {})'), 'TIME_LIMIT', { within: 5000 })
  await refused('終わらない入力', limited("() => 'x'"), 'TIME_LIMIT', { input: null, within: 5000 })
  await refused('残った仕事', limited('() => { setInterval(() => {}, 10); return new Promise(() => {}) }'), 'TIME_LIMIT', { within: 5000 })
})

// 見張りが働かなくても、20 秒で自分から終わる。終わらない繰り返しにすると、残ったプロセスが端末を使い続ける。
const busy = 'for (const end = Date.now() + 20000; Date.now() < end;);'
test('V100-08(a) 同期の処理で止まった入口も、ランチャーから見て、時間切れで守りは 2、ほかは 0 で終わる', async () => {
  const stuck = body => {
    const plugin = new Plugin(null, '')
    for (const [side, up] of [['unix', '..'], ['windows', '../..']]) {
      put(plugin.entries[side], `import { appendFileSync } from 'node:fs'
import { serve } from '${up}/scripts/_shared/launch/entry.mjs'
await serve({ kind: process.argv[2], feature: process.argv[3], limitMs: 3000, handler() { ${recording}; ${body} } })
`) // 混んだ端末では、機能に届いて記録を書き終えるまでに 1 秒かかることがある
    }
    return plugin
  }
  for (const [label, body] of [['繰り返し', busy], ['待ち', 'Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 20000)']]) {
    const plugin = stuck(body)
    await each(ways.flatMap(way => kinds.map(kind => [way, kind])), async ([way, kind]) => {
      const { status, reasons, ran, took, stdout } = await launch(plugin, { way, kind, input: '{}' })
      assert.deepEqual([status, ran.length, stdout.length], [kind === 'guard' ? 2 : 0, 1, 0], `${label} ${way} ${kind}`)
      assert.equal(reasons[0], 'TIME_LIMIT', `${label} ${way} ${kind}`)
      assert.ok(took < 15_000, `${label} ${way} ${kind} に ${took} ms`)
    })
  }
})

test('V100-08(a) serve は、終わった後に残った仕事を待たない', async () => {
  const { status, stdout, took } = await run(serving("() => { setInterval(() => {}, 10); setTimeout(() => { throw 1 }, 5000); process.exitCode = 1; return '済み' }"))
  assert.deepEqual([status, stdout.toString()], [90, '済み'])
  assert.ok(took < 4000, String(took))
})

// --- 入力 ----------------------------------------------------------------------------------------------------

test('V100-08(a) serve は、解析できない入力では機能を呼ばず、守りは 2、ほかは 0 で終える', async () => {
  const mark = join(fresh('印'), 'called')
  const body = serving(`() => { writeFileSync(${JSON.stringify(mark)}, ''); return '呼ばれた' }`)
  const inputs = ['', ' \n', '{', '{"a":1', '{"a":1}}', '{"a":1}{"a":1}', '[]', '[{}]', 'null', 'true', '1', '"x"', 'undefined', "{'a':1}", '\0', Buffer.from([0x7b, 0x22, 0x61, 0x22, 0x3a, 0x22, 0xff, 0x22, 0x7d]), Buffer.from('{"a":1}', 'utf16le')]
  for (const input of inputs) await refused(JSON.stringify(input).slice(0, 40), body, 'INPUT_INVALID', { input })
  assert.ok(!existsSync(mark))
})

test('V100-08(a) serve は、32 MiB までの入力を渡し、超えると、守りは 2、ほかは 0 で終える', async () => {
  const limit = 32 * 1024 * 1024
  const sized = size => Buffer.concat([Buffer.from('{"a":"'), Buffer.alloc(size - 8, 0x78), Buffer.from('"}')])
  const { status, stdout, stderr } = await run(serving('input => String(input.a.length)'), { input: sized(limit) })
  assert.deepEqual([status, stdout.toString(), stderr], [90, String(limit - 8), ''])
  await refused('1 バイト超える', serving("() => '呼ばれた'"), 'INPUT_TOO_LARGE', { input: sized(limit + 1), kinds: ['advice', 'guard'] })
  await refused('JSON でない 40 MiB', serving("() => '呼ばれた'"), 'INPUT_TOO_LARGE', { input: Buffer.alloc(40 * 1024 * 1024, 0x20), kinds: ['advice', 'guard'] })
})

// --- 出力 ----------------------------------------------------------------------------------------------------

test('V100-08(a) serve は、読むのが遅い相手にも、出力を全部渡してから終える', async () => {
  const text = 'あいう\n'.repeat(400_000)
  const child = spawn(process.execPath, [script(serving(`() => 'あいう\\n'.repeat(400000)`)), 'advice', 'feature'], { env: environment(), cwd: elsewhere, windowsHide: true, stdio: ['pipe', 'pipe', 'pipe'] })
  child.stdin.end('{}')
  await new Promise(wake => setTimeout(wake, 1500))
  const parts = []
  for await (const part of child.stdout) { parts.push(part); if (parts.length % 40 === 0) await new Promise(wake => setTimeout(wake, 5)) }
  assert.ok(Buffer.concat(parts).equals(Buffer.from(text)))
  assert.equal(child.exitCode ?? await new Promise(done => child.on('exit', done)), 0)
})

test('V100-08(a) serve は、出力の読み手がいなくなっても、終了コードを変えない', async () => {
  const cases = [["() => 'x'.repeat(3000000)", 'stdout', 0, 'advice'], ["() => ({ block: 'x'.repeat(3000000) })", 'stderr', 2, 'guard'], ["() => { throw Error('x') }", 'stderr', 0, 'advice'], ["() => { throw Error('x') }", 'stderr', 2, 'guard']]
  for (const [handler, stream, wanted, kind] of cases) {
    const child = spawn(process.execPath, [script(serving(handler)), kind, 'feature'], { env: environment(), cwd: elsewhere, windowsHide: true, stdio: ['pipe', 'pipe', 'pipe'] })
    child[stream].destroy()
    child[stream === 'stdout' ? 'stderr' : 'stdout'].resume()
    child.stdin.end('{}')
    const status = await new Promise(done => child.on('exit', (code, signal) => done(code ?? signal)))
    assert.equal(status, wanted, `${kind} ${stream}`)
  }
})

test('V100-08(a) 助言の入口の失敗は、宛先の経路でも、理由コードつきで知らせる', async () => {
  const failed = ", failed: code => '未検査（' + code + '）'"
  const cases = {
    ENTRY_FAILED: [serving("() => { throw Error('x') }", failed)], GIT_FAILED: [serving("() => { throw new HookFailure('GIT_FAILED', '128') }", failed)], RESULT_INVALID: [serving('() => ({})', failed)],
    INPUT_INVALID: [serving("() => 'x'", failed), { input: '{' }], TIME_LIMIT: [`await serve({ kind, feature, limitMs: 700, handler: () => new Promise(() => {})${failed} })`]
  }
  for (const [code, [body, options]] of Object.entries(cases)) {
    const { status, stdout, stderr } = await run(body, { ...options, kind: 'advice' })
    assert.deepEqual([status, stdout.toString()], [0, `未検査（${code}）`], code)
    assert.ok(stderr.startsWith(said('advice', code)), stderr)
    // 守りの知らせは、標準エラー出力の理由だけ。標準出力には出さない。
    const blocked = await run(body, { ...options, kind: 'guard' })
    assert.deepEqual([blocked.status, blocked.stdout.toString()], [2, ''], code)
  }
  // 知らせる文を作れなくても通す。
  const broken = await run(serving("() => { throw Error('x') }", ", failed() { throw Error('y') }"), { kind: 'advice' })
  assert.deepEqual([broken.status, broken.stdout.toString()], [0, ''])
})

test('V100-08(a) 助言の入口が同期の処理で止まったときも、宛先の経路で知らせる', async () => {
  // contracts.md の 5 章「入口の失敗は、助言では、宛先の経路でも『未検査』と理由コードを知らせる」。TIME_LIMIT は入口の失敗に含まれる。
  const { stdout } = await run(`await serve({ kind, feature, limitMs: 700, handler: () => { ${busy} }, failed: code => '未検査（' + code + '）' })`, { kind: 'advice' })
  assert.equal(stdout.toString(), '未検査（TIME_LIMIT）')
})

// 理由コードごとの、決まった直し方。
const remedy = code => readFileSync(join(subject, 'reasons.txt'), 'utf8').split('\n').find(line => line.startsWith(code + ' ')).slice(code.length + 1)

test('V100-08(a) 守りの失敗の文には、ランチャーの渡した標識と、決まった直し方が付く', async () => {
  const env = environment({ LAUNCH_LABEL: 'demo:feature' })
  const cases = { INPUT_INVALID: [serving("() => 'x'"), { input: '{' }], RESULT_INVALID: [serving('() => ({})')], ENTRY_FAILED: [serving("() => { throw Error('x') }")], TIME_LIMIT: [`await serve({ kind, feature, limitMs: 700, handler: () => { ${busy} } })`] }
  for (const [code, [body, options]] of Object.entries(cases)) {
    assert.equal((await run(body, { ...options, env })).stderr, `[demo:feature] blocked: ${code} ${remedy(code)}\n`, code)
    // 守りのほかの文は、誰にも見えないので、理由コードだけ。
    assert.equal((await run(body, { ...options, env, kind: 'context' })).stderr, `[demo:feature] not checked: ${code}\n`, code)
  }
  // 決まった文の無い、機能ごとのコード。
  assert.equal((await run(serving("() => { throw new HookFailure('OWN_CODE', '7') }"), { env })).stderr, '[demo:feature] blocked: OWN_CODE 7\n')
})

test('V100-08(a) Node.js が古いことと、部品が無いことを、セッションの始まりでだけ、利用者に知らせる', async () => {
  const cases = {
    NODE_TOO_OLD: ['NODE_TOO_OLD 22.1.0', more => `Object.defineProperty(process.versions, 'node', { value: '22.1.0' })\n${serving("() => '調べた'", more)}`],
    // 機能の処理を読み込もうとして、ファイルが無かった。
    ENTRY_LOAD: ['ENTRY_LOAD', more => serving("async () => (await import('./無い部品.mjs')).run()", more)]
  }
  for (const [code, [said, body]] of Object.entries(cases)) {
    for (const event of ['SessionStart', 'Stop', 'PreToolUse', 'UserPromptSubmit', undefined]) {
      await each(kinds, async kind => {
        const env = environment({ LAUNCH_LABEL: 'demo:feature', LAUNCH_EVENT: event }), guard = kind === 'guard'
        const { status, stdout, stderr } = await run(body(''), { kind, env })
        const shown = !guard && event === 'SessionStart', notice = `[demo:feature] フックが動いていません（${code}）。${remedy(code)}`
        assert.deepEqual([status, stdout.toString() && JSON.parse(stdout)], [guard ? 2 : 0, shown ? { systemMessage: notice } : ''], `${code} ${event} ${kind}`)
        assert.equal(stderr, guard ? `[demo:feature] blocked: ${said} ${remedy(code)}\n` : `[demo:feature] not checked: ${said}\n`, `${code} ${event} ${kind}`)
        // 自分で知らせる助言も、始まりでは、直し方の付いた共通の文にする。応答の終わりでは、応答のたびに繰り返さないよう、自分の文も出さない。
        // ほかのイベントでは、自分の文だけを出す。
        if (kind !== 'advice') return
        const own = await run(body(", failed: code => '未検査（' + code + '）'"), { kind, env })
        assert.equal(own.stdout.toString(), shown ? JSON.stringify({ systemMessage: notice }) : event === 'Stop' ? '' : `未検査（${code}）`, `${code} ${event}`)
      })
    }
  }
})

test('V100-08(a) 要る Node.js の版は、2 つのランチャーと入口の部品で同じ', () => {
  const found = ['launch.sh', 'launch.ps1', 'entry.mjs'].map(name => /minimum(?:_node|Node) = ?(\d+)|minimum_node=(\d+)/.exec(readFileSync(join(subject, name), 'utf8'))?.slice(1).find(Boolean))
  assert.deepEqual(found, ['24', '24', '24'])
})

// --- PATH の絞り直し -----------------------------------------------------------------------------------------

const repo = repository()
const deep = join(repo, '下位', '奥')
mkdirSync(deep, { recursive: true })
const traps = new Traps()
const planted = ['git', 'node', 'v100tool']
const bin = traps.plant(join(repo, 'node_modules', '.bin'), planted)
traps.plant(repo, planted)
const outside = fresh('外')
// リポジトリの中のリンクが指す、外の場所。どこを指すかを、リポジトリの側が決められる。
symlinkSync(traps.plant(fresh('リンクの先'), planted), join(repo, '外へ'), windows ? 'junction' : 'dir')
const link = (target, name) => { symlinkSync(target, join(outside, name), windows ? 'junction' : 'dir'); return join(outside, name) }
const inside = [bin, repo, '.', '..', '', `.${sep}node_modules${sep}.bin`, 'node_modules/.bin', bin + sep, join(repo, '下位') + `${sep}..${sep}node_modules${sep}.bin`, link(bin, 'bin'), link(repo, 'repo') + `${sep}node_modules${sep}.bin`, join(repo, '外へ'),
  ...(windows ? [swapCase(bin), shortName(bin), bin.replaceAll('\\', '/'), '\\\\?\\' + bin, bin.slice(2), 'C:node_modules\\.bin', `\\\\localhost\\${bin.replace(':', '$')}`, bin + '.'] : [`/proc/self/root${bin}`])]
const real = windows ? join(dirname(execFileSync('git', ['--exec-path'], { encoding: 'utf8', windowsHide: true }).trim().replaceAll('/', '\\')), '..', 'bin') : dirname(execFileSync('/bin/sh', ['-c', 'command -v git'], { encoding: 'utf8' }).trim())

// PATH を絞り直した後の値と、その状態で起こした命令の結果。
const narrowed = async (directories, PATH, { cwd = repo, command = 'git' } = {}) => JSON.parse((await run(`narrowPath(${JSON.stringify(directories)})
const made = spawnSync(${JSON.stringify(command)}, ['--version'], { encoding: 'utf8', cwd: ${JSON.stringify(cwd)}, windowsHide: true })
console.log(JSON.stringify([process.env.PATH, made.stdout ?? null, made.error?.code ?? null]))`, { env: environment({ PATH }), cwd })).stdout)

test('V100-08(a) narrowPath は、ツールの対象の中の項目を、どの綴りでも除き、外の項目を残す', async () => {
  for (const directories of [[repo], [deep], [elsewhere, deep], [link(repo, 'opened')], ...(windows ? [[swapCase(repo)], [shortName(deep)]] : [])]) {
    const [PATH, stdout] = await narrowed(directories, pathOf(...inside, real, nodeFolder))
    assert.match(stdout ?? '', /^git version /, directories.join())
    const left = PATH.split(windows ? ';' : ':')
    assert.deepEqual(left.map(item => realpathSync.native(item)), [real, nodeFolder].map(item => realpathSync.native(item)), directories.join())
  }
  assert.deepEqual(traps.sprung(), [])
})

test('V100-08(a) narrowPath の後は、作業ディレクトリの偽物を起こさない', async () => {
  // PATH が空だと、Linux では作業ディレクトリを探す。Windows は、PATH より先に作業ディレクトリを探す。
  for (const PATH of [pathOf(...inside), '', undefined, pathOf(real, nodeFolder)]) {
    if (windows && PATH === undefined) continue // Node.js が、無い PATH を親の値で補う。
    for (const command of ['v100tool', 'git']) {
      const [, stdout] = await narrowed([repo], PATH, { command })
      if (command === 'v100tool') assert.equal(stdout || null, null)
    }
    assert.deepEqual(traps.sprung(), [], JSON.stringify(PATH?.slice(0, 40)))
  }
})

test('V100-08(a) narrowPath は、利用者のホームそのものを範囲に入れず、その中の開いたリポジトリは範囲に入れる', async () => {
  // contracts.md の 5 章の「除く範囲」。ホームは、開いた場所であっても、Git で管理していても、範囲に入れない。
  const account = fresh('利用者のホーム')
  const own = join(account, '道具', 'bin'), cloned = repository(join(account, '受け取った 木')), plain = join(account, '下位')
  for (const path of [own, join(cloned, 'bin'), join(plain, 'bin')]) mkdirSync(path, { recursive: true })
  const entry = new Plugin(ends.echo, undefined, undefined, account).launch
  const left = async directories => {
    const body = `import { narrowPath } from ${JSON.stringify(pathToFileURL(join(entry, 'entry.mjs')).href)}\nnarrowPath(${JSON.stringify(directories)})\nprocess.stdout.write(process.env.PATH)`
    const { stdout } = await execute(process.execPath, [put(join(fresh('絞り直し'), 'run.mjs'), body)], { env: environment({ PATH: pathOf('.', own, join(cloned, 'bin'), join(plain, 'bin'), nodeFolder) }) })
    return stdout.toString().split(windows ? ';' : ':')
  }
  const everything = [own, join(cloned, 'bin'), join(plain, 'bin'), nodeFolder]
  const check = async () => {
    assert.deepEqual(await left([account]), everything)
    assert.deepEqual(await left([cloned]), everything.filter(path => !path.startsWith(cloned)))
    assert.deepEqual(await left([plain]), everything.filter(path => !path.startsWith(plain)))
  }
  await check()
  git(account, 'init', '-q')
  await check()
  // ホームの上は、ホームではない。
  assert.deepEqual(await left([dirname(account)]), parse(dirname(account)).root === parse(nodeFolder).root && nodeFolder.startsWith(dirname(account)) ? [] : [nodeFolder])
})

test('V100-08(a) repositoryRanges は、その場所と、上へたどって見つかる Git のルートを含む', async t => {
  const main = repository(fresh('本体の 木'))
  git(main, 'commit', '-q', '--allow-empty', '-m', '最初')
  const tree = join(fresh('追加'), '作業 ツリー')
  git(main, 'worktree', 'add', '-q', '--detach', tree)
  mkdirSync(join(tree, '下位'))
  const inner = repository(join(main, '内側'))
  const plain = fresh('Git でない場所')
  const ask = async directory => JSON.parse((await run(`console.log(JSON.stringify(repositoryRanges(${JSON.stringify(directory)})))`)).stdout).map(path => path.toLowerCase())
  for (const [directory, wanted] of [[repo, [repo]], [deep, [deep, repo]], [join(tree, '下位'), [join(tree, '下位'), tree]], [inner, [inner]], [plain, [plain]], [join(outside, 'opened'), [repo]]]) {
    const ranges = await ask(directory)
    for (const path of wanted) assert.ok(ranges.includes(realpathSync.native(path).toLowerCase()), `${directory}: ${ranges}`)
  }
  // 範囲に入れるかどうかを、文面が定めていない場所。ランチャーと同じ判断か（path.test.mjs の記録と比べる）。
  t.diagnostic(`.git がディレクトリの内側から見た、外側のリポジトリ: ${(await ask(inner)).includes(realpathSync.native(main).toLowerCase()) ? '範囲に入れる' : '範囲に入れない'}`)
  assert.deepEqual(await ask(join(repo, 'none')), [])
})

// --- ホーム --------------------------------------------------------------------------------------------------

const homeless = !account
const home = async env => (await run(`try { console.log(accountHome()) } catch (error) { console.log(error instanceof HookFailure, error.code) }`, { env: environment(env) })).stdout.toString().trim()

test('V100-08(a) accountHome は、環境変数ではなく、OS のアカウント情報のホームを返す', { skip: homeless && 'ホームの無い利用者' }, async () => {
  // 別の手段で求めた値と比べる。
  const wanted = windows ? execFileSync(powershell, ['-NoProfile', '-Command', "[Console]::OutputEncoding = [Text.Encoding]::UTF8; [Environment]::GetFolderPath('UserProfile')"], { encoding: 'utf8', windowsHide: true }).trim()
    : execFileSync('getent', ['passwd', String(process.getuid())], { encoding: 'utf8' }).trim().split(':')[5]
  const decoy = fresh('偽のホーム')
  for (const env of [{}, { HOME: decoy }, { USERPROFILE: decoy, HOMEDRIVE: decoy.slice(0, 2), HOMEPATH: decoy.slice(2), HOME: decoy }, { HOME: '', USERPROFILE: '' }, { HOME: undefined }, { HOME: '/none', USERPROFILE: 'C:\\none' }]) {
    assert.equal(realpathSync.native(await home(env)), realpathSync.native(wanted), JSON.stringify(env))
  }
})

test('V100-08(a) accountHome は、ホームを求められなければ、環境変数で補わずに HOME_UNKNOWN で失敗する', { skip: !homeless && 'OS のアカウント情報にホームがある利用者。例えば docker run --user 12345:12345 で動かす' }, async () => {
  for (const env of [{}, { HOME: elsewhere }]) assert.equal(await home(env), 'true HOME_UNKNOWN')
})
