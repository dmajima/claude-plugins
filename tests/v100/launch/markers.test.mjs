// V100-08(a)　守る対象があるかどうかの目印。
// 期待の根拠: 設計書 6.4 節の「守りの失敗」と、contracts.md の 5 章の「目印」。
//   ホームからの相対で、.agent/.local/plugins/<名前>/ か .claude/.local/plugins/<名前>/ の下だけ。階層の中の * だけを展開する。
//   1 つも無ければ、node が無くても 0。有無だけを見て、中身は読まない。
//   書式違反・見られない・ホームを求められない、のどれも、守りは 2、ほかは 0 で、理由を残す。
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { chmodSync, existsSync, lstatSync, mkdirSync, readdirSync, rmdirSync, rmSync, symlinkSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { test } from 'node:test'
import { handler } from '../../../sources/extension-toolkit/core/scripts/native/rules.mjs'
import { each, elsewhere, environment, execute, forward, fresh, gitBash, home, launch, nowhere, Plugin, put, repository, ways, windows } from './lib.mjs'

const kinds = ['advice', 'context', 'lifecycle', 'guard']
const bases = ['.agent/.local/plugins/', '.claude/.local/plugins/']
const plugin = new Plugin()
const name = `v100-launch-${process.pid}`
const absent = bases.flatMap(base => [`${base}${name}/none.json`, `${base}${name}/control/*/window.json`])

const homeless = !home

// 種類と起こし方の組み合わせで動かして、[終了コード, 入口の回数, 理由] を確かめる。
async function expect(label, { markers, using = ways, only = kinds, ...options }, { ran, reason = null }) {
  await each(using.flatMap(way => only.map(kind => [way, kind])), async ([way, kind]) => {
    const result = await launch(plugin, { way, kind, markers, ...options })
    const guard = kind === 'guard'
    const wanted = [reason && guard ? 2 : 0, ran, reason ? [['feature', guard ? 'blocked' : 'not checked', reason]] : [], '']
    assert.deepEqual([result.status, result.ran.length, result.said, result.stdout.toString()], wanted, `${label} ${way} ${kind}: ${result.stderr}`)
    if (!reason) assert.equal(result.stderr, '', `${label} ${way} ${kind}`)
  })
}

// --- 無い側 --------------------------------------------------------------------------------------------------

test('V100-08(a) 目印が 1 つも無ければ、node が無くても、どの種類も何も出さずに 0 で終える', { skip: homeless && 'ホームの無い利用者' }, async () => {
  for (const markers of [...absent.map(marker => [marker]), absent]) {
    await expect('node あり', { markers }, { ran: 0 })
    await expect('node なし', { markers, env: { PATH: nowhere } }, { ran: 0 })
  }
})

test('V100-08(a) 目印を渡さなければ、入口を起こす', async () => {
  for (const kind of kinds) for (const way of ways) assert.equal((await launch(plugin, { way, kind })).ran.length, 1, `${way} ${kind}`)
})

test('V100-08(a) ほかの場所にある同じ名前のものを、目印と取り違えない', { skip: homeless && 'ホームの無い利用者' }, async () => {
  // 上書きされた HOME と、開いたリポジトリの中。
  const decoy = repository(fresh('偽のホーム'))
  for (const base of bases) for (const path of ['none.json', 'control/a/window.json']) put(join(decoy, base, name, path), '{}')
  const env = { HOME: decoy, USERPROFILE: decoy, HOMEDRIVE: decoy.slice(0, 2), HOMEPATH: decoy.slice(2) }
  for (const marker of absent) await expect('偽のホーム', { markers: [marker], cwd: decoy, env }, { ran: 0 })
  for (const variable of Object.keys(env)) await expect(variable, { markers: absent, cwd: decoy, env: { [variable]: env[variable] } }, { ran: 0 })
})

// --- 書式 ----------------------------------------------------------------------------------------------------

test('V100-08(a) 書式の違う目印では、入口を起こさず、守りは 2、ほかは 0 で終え、理由を残す', async () => {
  const good = `${bases[0]}${name}/`
  const wrong = {
    '上へ戻る': [`${good}../x.json`, `${good}a/../../x.json`, `../${good}x.json`, `${good}..`, '..'],
    '. の段': [`${good}./x.json`, `./${good}x.json`, `${good}.`],
    '絶対パス': [`/${good}x.json`, `C:/${good}x.json`, `C:\\${good}x.json`, `~/${good}x.json`, `//server/${good}x.json`],
    '許していない場所': [`.codex/.local/plugins/${name}/x.json`, `.agent/.local/work/${name}/x.json`, `.agent/${name}/x.json`, '.agent/.local/plugins/x.json', `plugins/${name}/x.json`, `x/${good}x.json`, `.AGENT/.local/plugins/${name}/x.json`, '.ssh/id_rsa', 'x.json', ''],
    '名前の *': ['.agent/.local/plugins/*/x.json', `.agent/.local/plugins/${name}*/x.json`, `.claude/.local/plugins/v100*/x.json`],
    '末尾と重ねた区切り': [`${good}`, `${good}a/`, `${good}a//b`, `${good}/a`],
    '使えない字': ['"', "'", '$HOME', '$(id)', '`id`', ';', '|', '&', ' ', '?', '[ab]', '{a,b}', '\\', '%PATH%', '!', '日本語', '\n', '\t'].map(text => `${good}a${text}b`).concat(`${good}ab\n`)
  }
  // 引用符や改行は、cmd.exe の行では渡せないので、powershell.exe を直接起こす。
  const using = windows ? ['Git Bash', 'powershell.exe'] : ways
  for (const [label, markers] of Object.entries(wrong)) {
    for (const [i, marker] of markers.entries()) await expect(`${label} ${JSON.stringify(marker)}`, { markers: [marker], using, only: i ? ['guard', 'advice'] : kinds }, { ran: 0, reason: 'MARKER_INVALID' })
  }
  // 正しい目印と混ざっていても、どの順でも。
  for (const markers of [[absent[0], `${good}../x`], [`${good}../x`, absent[0]]]) await expect('混ざる', { markers, env: { PATH: nowhere } }, { ran: 0, reason: 'MARKER_INVALID' })
})

// --- 登録の行 ------------------------------------------------------------------------------------------------

test('V100-08(a) 現行の anaguma の記録を、登録の行の目印で表せる', { skip: homeless && 'ホームの無い利用者' }, async () => {
  // 現行の入口（claude-pre.sh と claude-start.sh）が見る記録。旧配置にある。
  const markers = { PreToolUse: ['control/*/window.json', 'control/*/seal.json', 'pending/*.json', 'clear-handoff/ended/*.json'], SessionStart: ['sealed-ended/*.json', 'control/*/seal.json', 'control/*/window.json', 'clear-handoff/ended/*.json'] }
  const feature = { kind: 'guard', markerBase: 'legacy-claude', markers }
  // 外側のシェルが * を展開すると、作業ディレクトリにある同じ名前のものに置き換わる。
  const cwd = repository(fresh('同じ名前のものがある木'))
  for (const path of Object.values(markers).flat()) put(join(cwd, '.claude/.local/plugins', name, path.replaceAll('*', 'a')), '{}')
  for (const [event, list] of Object.entries(markers)) {
    const line = handler('claude-code', name, 'guard', feature, event, {}).command
    assert.deepEqual(line.split(' ').slice(-list.length), list.map(path => `".claude/.local/plugins/${name}/${path}"`))
    const [file, args] = windows ? [gitBash, ['-c']] : ['/bin/sh', ['-c']]
    const { status, stderr } = await execute(file, [...args, line.replaceAll('${CLAUDE_PLUGIN_ROOT}', forward(plugin.root))], { cwd, env: environment({ PATH: nowhere }) })
    assert.deepEqual([status, stderr], [0, ''], event)
  }
})

// --- 既にある場所（読むだけ） --------------------------------------------------------------------------------

// ホームに書けない環境でも、有る側を確かめる。プラグインの領域に今あるものを 1 つ選ぶ。名前は出力しない。
function existing() {
  if (homeless) return null
  const usable = /^[A-Za-z0-9_-][A-Za-z0-9._-]*$/
  for (const base of bases) {
    let names = []
    try { names = readdirSync(join(home, base)).filter(name => /^[a-z0-9][A-Za-z0-9._-]*$/.test(name) && !name.startsWith('v100-')) } catch { continue }
    for (const owner of names) {
      let children = []
      try { children = readdirSync(join(home, base, owner)).filter(child => usable.test(child)) } catch { continue }
      for (const child of children) {
        const below = lstatSync(join(home, base, owner, child)).isDirectory() ? readdirSync(join(home, base, owner, child)).find(item => usable.test(item)) : null
        if (below) return { marker: `${base}${owner}/${child}/${below}`, any: `${base}${owner}/*/${below}`, last: `${base}${owner}/${child}/*` }
      }
    }
  }
  return null
}
const present = existing()

test('V100-08(a) アカウントのホームに目印があれば、ホームの変数を上書きされても入口を起こし、node が無ければ守りは止める', { skip: !present && 'アカウントのホームに、読むだけで使える場所が無い' }, async () => {
  for (const [label, marker] of Object.entries(present)) {
    for (const env of [{}, { HOME: elsewhere, USERPROFILE: elsewhere, HOMEDRIVE: 'X:', HOMEPATH: '\\x' }, { HOME: undefined }, { HOME: '', USERPROFILE: '' }]) {
      // 目印の名前を、失敗の文に出さない。
      await each(ways.flatMap(way => ['guard', 'lifecycle'].map(kind => [way, kind])), async ([way, kind]) =>
        assert.equal((await launch(plugin, { way, kind, markers: [absent[0], marker], env })).ran.length, 1, `${label} ${way} ${kind} ${Object.keys(env)}`))
    }
    await expect(label, { markers: [marker, absent[0]], env: { PATH: nowhere } }, { ran: 0, reason: 'NODE_MISSING' })
  }
})

// --- 捨ててよいホーム ----------------------------------------------------------------------------------------

const skip = homeless ? 'ホームの無い利用者'
  : process.env.V100_DISPOSABLE_HOME !== '1' ? '本番のホームに書いてしまうので、V100_DISPOSABLE_HOME=1 を設定した、捨ててよい環境（コンテナなど）でだけ動かす'
    : false
const skipLinks = skip || (windows && 'Windows では、権限とリンクの検体を作れない')
const skipRights = skipLinks || (!windows && process.getuid() === 0 && '管理者には、権限の無い場所を作れない')

// 自分の名前の領域。.agent の側は、ほかの試験も同時に使うので、親を消さず、権限も変えない。
const place = base => join(home, base, name)
function populate(base, paths) {
  clear()
  for (const path of [paths].flat()) put(join(place(base), path), '{}')
}
function clear() {
  if (!windows) for (const path of [join(home, '.claude'), place(bases[1]), place(bases[0])]) try { execFileSync('/bin/chmod', ['-R', 'u+rwx', path], { stdio: 'ignore' }) } catch { /* 無い */ }
  for (const base of bases) rmSync(place(base), { recursive: true, force: true })
  for (const path of ['.claude/.local/plugins', '.claude/.local', '.claude']) try { rmdirSync(join(home, path)) } catch { return /* 無いか、ほかのものがある */ }
}
const yes = { ran: 1 }
const no = { ran: 0 }
// 有れば入口が起こされて、入力をそのまま返す（入力は空）。種類による違いは、守りとほかの 1 つで見る。
const found = (label, markers, wanted, options = {}) => expect(label, { markers: [markers].flat(), only: ['guard', 'lifecycle'], ...options }, wanted)

test('V100-08(a) 目印が 1 つでもあれば入口を起こし、node が無ければ守りは止める', { skip }, async t => {
  t.after(clear)
  for (const base of bases) {
    populate(base, ['none.json', 'control/a/window.json'])
    for (const marker of [`${base}${name}/none.json`, `${base}${name}/control/*/window.json`, `${base}${name}/control/a/window.json`, `${base}${name}/control`]) {
      await found('有る', marker, yes, { only: kinds })
      await found('最後だけ有る', [`${base}${name}/x`, `${base}${name}/y/*`, marker], yes)
    }
    const marker = `${base}${name}/control/*/window.json`
    await found('ホームを上書き', marker, yes, { env: { HOME: elsewhere, USERPROFILE: elsewhere } })
    await found('node なし', marker, { ran: 0, reason: 'NODE_MISSING' }, { env: { PATH: nowhere }, only: kinds })
    await found('書式違反が混ざる', [`${base}${name}/none.json`, `${base}${name}/../x`], { ran: 0, reason: 'MARKER_INVALID' })
    // もう一方の配置には無い。
    await found('ほかの配置', `${bases.find(other => other !== base)}${name}/none.json`, no)
  }
})

test('V100-08(a) * は、階層の中だけで展開する', { skip }, async t => {
  t.after(clear)
  const base = bases[0]
  const table = [
    ['control/*/window.json', 'control/a/window.json', yes], ['control/*/window.json', 'control/window.json', no], ['control/*/window.json', 'control/a/b/window.json', no], ['control/*/window.json', 'control/a/other.json', no],
    ['control/*/window.json', 'control/日本 語/window.json', yes], ['control/*/window.json', 'control/[a]/window.json', yes],
    ['*.json', 'x.json', yes], ['*.json', 'x.json.bak', no], ['*.json', 'd/x.json', no], ['x*', 'x', yes],
    ['a*c/x', 'abc/x', yes], ['a*c/x', 'ac/x', yes], ['a*c/x', 'ab/x', no], ['a*c/x', 'a/c/x', no],
    ['*/*/x', 'a/b/x', yes], ['*/*/x', 'a/x', no], ['**/x', 'a/x', yes], ['**/x', 'a/b/x', no], ['**', 'a', yes]
  ]
  for (const [marker, path, wanted] of table) {
    populate(base, path)
    await found(`${marker} と ${path}`, `${base}${name}/${marker}`, wanted, { only: ['guard'] })
  }
  // 点で始まる名前を * に含めるかどうかは、文面が定めていない。
  populate(base, 'control/.a/window.json')
  for (const way of ways) t.diagnostic(`点で始まる名前 ${way}: 入口 ${(await launch(plugin, { way, kind: 'guard', markers: [`${base}${name}/control/*/window.json`] })).ran.length} 回`)
})

test('V100-08(a) 目印の中身を読まない', { skip }, async t => {
  t.after(clear)
  const base = bases[0]
  const marker = [`${base}${name}/control/*/window.json`, `${base}${name}/control/a/window.json`]
  const at = join(place(base), 'control/a/window.json')
  const states = {
    '壊れた JSON': () => put(at, '{'), '空': () => put(at, ''), 'NUL を含む': () => put(at, '\0\0'), 'ディレクトリ': () => mkdirSync(at, { recursive: true }),
    ...(!skipLinks && {
      '読めないファイル': () => { put(at, '{}'); chmodSync(at, 0) },
      // 読もうとすると、書き手が来るまで止まる。
      '名前つきパイプ': () => { mkdirSync(dirname(at), { recursive: true }); execFileSync('/usr/bin/mkfifo', [at]) },
      // 現行の anaguma は、切れたリンクも記録として数える。
      '切れたリンク': () => { mkdirSync(dirname(at), { recursive: true }); symlinkSync('/nonexistent/x', at) },
      'リンク': () => { mkdirSync(dirname(at), { recursive: true }); symlinkSync(put(join(fresh('外'), 'x'), ''), at) }
    })
  }
  for (const [label, make] of Object.entries(states)) {
    clear()
    make()
    for (const path of marker) await found(label, path, yes, { limit: 10_000, only: ['guard'] })
  }
  if (skipLinks) return
  clear()
  const outside = fresh('外')
  put(join(outside, 'a/window.json'), '{}')
  mkdirSync(place(base), { recursive: true })
  symlinkSync(outside, join(place(base), 'control'))
  for (const path of marker) await found('途中がリンク', path, yes)
})

test('V100-08(a) 目印のある場所を見られないと、守りは 2、ほかは 0 で終え、理由を残す', { skip: skipRights }, async t => {
  t.after(clear)
  const unreadable = { ran: 0, reason: 'MARKER_UNREADABLE' }
  const base = bases[1] // ほかの試験が使わない側。上の階層の権限も変える。
  const any = `${base}${name}/control/*/window.json`
  const exact = `${base}${name}/control/a/window.json`
  const at = path => join(place(base), path)
  const states = [
    ['中のディレクトリに入れない', () => chmodSync(at('control/a'), 0), [any, exact]],
    ['一覧を取れない', () => chmodSync(at('control'), 0o111), [any]],
    ['一覧だけ取れる', () => chmodSync(at('control'), 0o444), [any, exact]],
    ['プラグインの領域に入れない', () => chmodSync(at('.'), 0), [any, exact]],
    ['いちばん上に入れない', () => chmodSync(join(home, '.claude'), 0), [any, exact]]
  ]
  for (const [label, change, markers] of states) {
    populate(base, 'control/a/window.json')
    change()
    for (const marker of markers) {
      await found(label, marker, unreadable)
      await found(`${label}（ほかに無いものがある）`, [`${bases[0]}${name}/x`, marker, `${bases[0]}${name}/y`], unreadable)
      await found(`${label}（node なし）`, marker, unreadable, { env: { PATH: nowhere } })
    }
  }
  // リンクの先が、入れない場所の中。
  clear()
  const closed = fresh('閉じた場所')
  put(join(closed, 'in/control/a/window.json'), '{}')
  mkdirSync(dirname(place(base)), { recursive: true })
  symlinkSync(join(closed, 'in'), place(base))
  chmodSync(closed, 0)
  try { for (const marker of [any, exact]) await found('リンクの先に入れない', marker, unreadable) } finally { chmodSync(closed, 0o755) }

  // 見られない場所があっても、有ると分かれば起こす。無いと言い切れれば通す。
  populate(base, ['control/a/window.json', 'control/b/window.json'])
  chmodSync(at('control/a'), 0)
  await found('見える側に有る', any, yes)
  populate(base, 'control/a/window.json')
  chmodSync(at('control'), 0o111)
  await found('一覧は取れないが、名指しで有る', exact, yes)
  await found('一覧は取れないが、名指しで無い', `${base}${name}/control/b.json`, no)
  clear()
  if (existsSync(join(home, '.claude'))) return
  put(join(home, '.claude'), '')
  try { await found('途中がファイル', any, no) } finally { rmSync(join(home, '.claude')) }
})

// --- ホームの無い利用者 --------------------------------------------------------------------------------------

test('V100-08(a) ホームを求められないと、守りは 2、ほかは 0 で終え、理由を残す', { skip: !homeless && 'OS のアカウント情報にホームがある利用者。例えば docker run --user 12345:12345 で動かす' }, async () => {
  const decoy = fresh('偽のホーム')
  put(join(decoy, absent[0]), '{}')
  for (const env of [{}, { HOME: decoy, USERPROFILE: decoy }, { PATH: nowhere }]) await expect(`ホームなし ${Object.keys(env)}`, { markers: [absent[0]], env }, { ran: 0, reason: 'HOME_UNKNOWN' })
})
