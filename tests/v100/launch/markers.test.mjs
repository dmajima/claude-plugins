// V100-08(a)　守る対象があるかどうかの目印。
// 期待の根拠: 設計書 6.4 節の「守りの失敗」と、contracts.md の 5 章の「一覧」と「目印」。
//   入口の隣の一覧に、機能とイベントごとに書く。ホームからの相対で、自分のプラグインの .agent/.local/plugins/<名前>/ か
//   .claude/.local/plugins/<名前>/ の下だけ。階層の中の * だけを展開する。
//   1 つも無ければ、node が無くても 0。有無だけを見て、中身は読まない。見られない・ホームを求められないときは、守りは 2、ほかは 0 で、理由を残す。
//   一覧が無いか、途中で切れているか、形が違えば使わない。目印が無いものとして、いつも入口を起こす。
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { chmodSync, existsSync, lstatSync, mkdirSync, readdirSync, rmdirSync, rmSync, symlinkSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { test } from 'node:test'
import { handler, launchLines } from '../../../sources/extension-toolkit/core/scripts/native/rules.mjs'
import { bash, each, elsewhere, environment, execute, forward, fresh, gitBash, home, launch, listOf, nowhere, Plugin, put, repository, ways, windows } from './lib.mjs'

const kinds = ['advice', 'context', 'lifecycle', 'guard']
const bases = ['.agent/.local/plugins/', '.claude/.local/plugins/']
const plugin = new Plugin()
const name = `v100-launch-${process.pid}`
const absent = bases.flatMap(base => [`${base}${name}/none.json`, `${base}${name}/control/*/window.json`])

const homeless = !home

// 種類と起こし方の組み合わせで動かして、[終了コード, 入口の回数, 理由] を確かめる。tag は理由の標識。
async function expect(label, { markers, using = ways, only = kinds, from = plugin, owner = name, tag = `${owner}:feature`, ...options }, { ran, reason = null }) {
  await each(using.flatMap(way => only.map(kind => [way, kind])), async ([way, kind]) => {
    const result = await launch(from, { way, kind, markers, owner, ...options })
    const guard = kind === 'guard'
    const wanted = [reason && guard ? 2 : 0, ran, reason ? [[tag, guard ? 'blocked' : 'not checked', reason]] : [], '']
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

test('V100-08(a) この機能とイベントの目印が一覧に無ければ、入口を起こす', async () => {
  for (const kind of kinds) for (const way of ways) assert.equal((await launch(plugin, { way, kind })).ran.length, 1, `${way} ${kind}`)
  // ほかの機能か、ほかのイベントの目印だけがある一覧。
  for (const list of [listOf(name, [absent[0]], 'feature', 'Stop'), listOf(name, [absent[0]], 'other'), listOf(name, [absent[0]], 'feature-x'), listOf(name, [absent[0]], 'feature', 'PreToolUseX')]) {
    await expect(JSON.stringify(list), { list }, { ran: 1 })
    await expect(`${JSON.stringify(list)} node なし`, { list, env: { PATH: nowhere } }, { ran: 0, reason: 'NODE_MISSING' })
  }
})

test('V100-08(a) ほかの場所にある同じ名前のものを、目印と取り違えない', { skip: homeless && 'ホームの無い利用者' }, async () => {
  // 上書きされた HOME と、開いたリポジトリの中。
  const decoy = repository(fresh('偽のホーム'))
  for (const base of bases) for (const path of ['none.json', 'control/a/window.json']) put(join(decoy, base, name, path), '{}')
  const env = { HOME: decoy, USERPROFILE: decoy, HOMEDRIVE: decoy.slice(0, 2), HOMEPATH: decoy.slice(2) }
  for (const marker of absent) await expect('偽のホーム', { markers: [marker], cwd: decoy, env }, { ran: 0 })
  for (const variable of Object.keys(env)) await expect(variable, { markers: absent, cwd: decoy, env: { [variable]: env[variable] } }, { ran: 0 })
})

// --- 一覧の形 ------------------------------------------------------------------------------------------------

// 使わない一覧では、目印が無いものとして、いつも入口を起こす。node が無ければ、守りは止まる。標識に、名前は付かない。
// 無いと言い切れない守りを、黙って通さないため。正しい一覧なら、この目印はどれも無いので、入口を起こさずに通る。
async function unusable(label, { start = false, ...options }) {
  await expect(`${label} node なし`, { ...options, tag: 'feature', only: ['guard'], env: { PATH: nowhere } }, { ran: 0, reason: 'NODE_MISSING' })
  if (start) await expect(label, { ...options, tag: 'feature', only: ['guard', 'advice'] }, { ran: 1 })
}

test('V100-08(a) 無い一覧、途中で切れた一覧、形の違う一覧は使わず、いつも入口を起こす', async () => {
  const list = listOf(name, absent)
  // どこで切れても、終わりの行が無い。改行の前で切れたもの（最後の字まである）だけは、そろっている。
  const cut = [0, 1, 7, 20, list.indexOf('marker'), list.indexOf('marker') + 30, list.lastIndexOf('marker'), list.lastIndexOf('end'), list.length - 2].map(length => list.slice(0, length))
  const wrong = {
    '無い': null, ...Object.fromEntries(cut.map((text, i) => [`切れた ${i}`, text])), '終わりの後に続く': list + 'x\n', '終わりの後の目印': `${list}marker feature PreToolUse ${absent[0]}\n`, '終わりが 2 つ': list + 'end\n', '終わりの後の空行': list + '\n', '空行': list.replace('marker', '\nmarker'), '知らない行': list.replace('marker', 'x\nmarker'),
    '名前の行が無い': list.slice(list.indexOf('\n') + 1), '名前が空': list.replace(name, ''), '大文字の名前': list.replaceAll(name, 'V100'), '名前が 2 つ': `plugin ${name}\n${list}`, 'CRLF': list.replaceAll('\n', '\r\n'), 'BOM': '\ufeff' + list,
    'ほかのプラグインの目印': list.replace(`plugins/${name}/none`, 'plugins/other/none'), '欄が足りない': list.replace('marker feature', 'marker'), '欄が多い': list.replace('marker feature', 'marker feature x'), '字下げ': list.replace('marker', ' marker')
  }
  for (const [label, text] of Object.entries(wrong)) await unusable(label, { list: text, start: ['無い', '切れた 4', '名前が空'].includes(label) })
  // 対照。そろった一覧なら、目印はどれも無いので通る。ホームの無い利用者でも確かめられるように、ホームを差し替える。
  const from = new Plugin(undefined, undefined, undefined, fresh('利用者のホーム'))
  for (const whole of [list, list.slice(0, -1)]) await expect('そろった一覧', { from, list: whole, env: { PATH: nowhere } }, { ran: 0 })
})

test('V100-08(a) 書式の違う目印のある一覧は使わない', async () => {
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
  for (const [label, markers] of Object.entries(wrong)) for (const [i, marker] of markers.entries()) await unusable(`${label} ${JSON.stringify(marker)}`, { markers: [marker], start: !i })
  // 正しい目印と混ざっていても、どの順でも。ほかの機能の目印でも。
  for (const markers of [[absent[0], `${good}../x`], [`${good}../x`, absent[0]]]) await unusable('混ざる', { markers })
  await unusable('ほかの機能の目印', { list: listOf(name, [absent[0]]).replace('end\n', `marker other Stop ${good}../x\nend\n`) })
})

// --- 登録の行 ------------------------------------------------------------------------------------------------

test('V100-08(a) 現行の anaguma の記録を、一覧の目印で表せて、登録の行には出ない', { skip: homeless && 'ホームの無い利用者' }, async () => {
  // 現行の入口（claude-pre.sh と claude-start.sh）が見る記録。旧配置にある。
  const markers = { PreToolUse: ['control/*/window.json', 'control/*/seal.json', 'pending/*.json', 'clear-handoff/ended/*.json'], SessionStart: ['sealed-ended/*.json', 'control/*/seal.json', 'control/*/window.json', 'clear-handoff/ended/*.json'] }
  const feature = { kind: 'guard', markerBase: 'legacy-claude', markers }
  // 外側のシェルが * を展開すると、作業ディレクトリにある同じ名前のものに置き換わる。
  const cwd = repository(fresh('同じ名前のものがある木'))
  for (const path of Object.values(markers).flat()) put(join(cwd, '.claude/.local/plugins', name, path.replaceAll('*', 'a')), '{}')
  const list = launchLines(name, { guard: feature }, { guard: Object.keys(markers) })
  assert.equal(list, [`plugin ${name}`, ...Object.entries(markers).flatMap(([event, paths]) => paths.map(path => `marker guard ${event} .claude/.local/plugins/${name}/${path}`)), 'end', ''].join('\n'))
  const { root } = plugin.listing(list)
  for (const event of Object.keys(markers)) {
    const line = handler('claude-code', 'guard', feature, event, {}).command
    assert.doesNotMatch(line, /\.local|control|seal|window\.json|pending|handoff/)
    const [file, args] = windows ? [gitBash, ['-c']] : ['/bin/sh', ['-c']]
    const { status, stderr } = await execute(file, [...args, line.replaceAll('${CLAUDE_PLUGIN_ROOT}', forward(root))], { cwd, env: environment({ PATH: nowhere }) })
    assert.deepEqual([status, stderr], [0, ''], event)
  }
})

// --- たくさんのフォルダ --------------------------------------------------------------------------------------

test('V100-08(a) 「*/<名前>」の目印は、下のフォルダがいくつあっても 1 つずつ尋ねず、どの形でも正しく見分ける', async () => {
  const base = '.claude/.local/plugins/demo/'
  const usual = ['control/*/window.json', 'control/*/seal.json', 'pending/*.json'].map(path => base + path)
  const markers = [...usual, `${base}control/*/.mark`, `${base}ended/*/note.json`]
  // 使い終えたフォルダ。中にあるのは、判定の記録だけ。
  const settle = (count, make = () => {}) => {
    const account = fresh('利用者のホーム')
    const at = path => join(account, base, path)
    for (let i = 0; i < count; i++) put(at(`control/終わった ${i}/hook.jsonl`), '')
    make(at)
    return new Plugin(undefined, undefined, undefined, account)
  }
  const ask = (from, wanted, label) => expect(label, { from, owner: 'demo', markers, only: ['guard', 'lifecycle'], env: wanted.ran ? {} : { PATH: nowhere } }, wanted)
  const quiet = { ran: 0 }, found = { ran: 1 }
  const link = (target, path) => symlinkSync(target, path, windows ? 'junction' : 'dir')
  const cases = {
    '記録が無い': [quiet], '1 つのフォルダに有る': [found, at => put(at('control/終わった 7/seal.json'), '')], '最後の目印だけ有る': [found, at => put(at('pending/x.json'), '')],
    '判定の記録の無いフォルダに有る': [found, at => put(at('control/別/window.json'), '')], '空のフォルダ': [quiet, at => mkdirSync(at('control/空'))], '点で始まる名前だけのフォルダ': [quiet, at => put(at('control/空/.window.json.tidy.1'), '')],
    '点で始まる名前と並んで有る': [found, at => { put(at('control/別/.window.json.tidy.1'), ''); put(at('control/別/window.json'), '') }], '似た名前': [quiet, at => { for (const name of ['window.json.bak', 'xwindow.json', 'seal.jso', 'window.json.tmp.1']) put(at(`control/別/${name}`), '') }],
    '点で始まる目印': [found, at => { put(at('control/別/x'), ''); put(at('control/別/.mark'), '') }], '2 つ目の場所に有る': [found, at => put(at('ended/a/note.json'), '')],
    '2 つ目の場所の目印と同じ名前が、1 つ目の場所に有る': [quiet, at => { put(at('control/別/note.json'), ''); mkdirSync(at('ended/a'), { recursive: true }) }],
    '記録の名前のフォルダ': [found, at => mkdirSync(at('control/別/window.json'), { recursive: true })], '1 つ下': [quiet, at => put(at('control/別/中/window.json'), '')], 'フォルダでないもの': [quiet, at => { put(at('control/window.json'), ''); put(at('control/x'), '') }],
    '記号の名前のフォルダ': [found, at => put(at("control/[a] 'b' $(c) {d,e}/window.json"), '')], 'リンクのフォルダに有る': [found, at => link(dirname(put(join(fresh('外'), 'window.json'), '')), at('control/リンク'))], 'リンクのフォルダに無い': [quiet, at => link(fresh('外'), at('control/リンク'))],
    '先の無いリンク': [{ ran: 0, reason: 'MARKER_UNREADABLE' }, at => { const gone = fresh('消える'); link(gone, at('control/リンク')); rmdirSync(gone) }],
    ...(windows && { '大小文字の違う名前': [found, at => put(at('control/別/WINDOW.JSON'), '')] }),
    ...(!windows && process.getuid() !== 0 && { '入れないフォルダ': [{ ran: 0, reason: 'MARKER_UNREADABLE' }, at => { put(at('control/閉/hook.jsonl'), ''); chmodSync(at('control/閉'), 0) }], '一覧は取れないが入れるフォルダに有る': [found, at => { put(at('control/閉/seal.json'), ''); chmodSync(at('control/閉'), 0o111) }], '一覧は取れないが入れるフォルダに無い': [quiet, at => { put(at('control/閉/hook.jsonl'), ''); chmodSync(at('control/閉'), 0o111) }] })
  }
  for (const [label, [wanted, make]] of Object.entries(cases)) await ask(settle(12, make), wanted, label)
  // Windows では、無いファイルを尋ねるのが遅い。動いた命令の記録（-x）で、フォルダの数に合わせて増える問い合わせが無いことを見る。
  const asked = async count => {
    const { launch: folder, entries } = settle(count).listing(listOf('demo', usual))
    const { status, stderr } = await execute(bash, ['-p', '-x', forward(join(folder, 'launch.sh')), 'guard', forward(entries.unix), 'feature', 'PreToolUse'])
    assert.equal(status, 0, stderr.slice(-300))
    return stderr.split('\n').filter(line => /\[\[ .*-[dexLrf] /.test(line)).length
  }
  const [few, many] = [await asked(5), await asked(60)]
  assert.ok(few > 5, '記録が取れている')
  assert.equal(many, few)
})

// --- 既にある場所（読むだけ） --------------------------------------------------------------------------------

// ホームに書けない環境でも、有る側を確かめる。プラグインの領域に今あるものを 1 つ選ぶ。名前は出力しない。
function existing() {
  if (homeless) return null
  const usable = /^[A-Za-z0-9_-][A-Za-z0-9._-]*$/
  for (const base of bases) {
    let names = []
    try { names = readdirSync(join(home, base)).filter(name => /^[a-z0-9-]+$/.test(name) && !name.startsWith('v100-')) } catch { continue }
    for (const owner of names) {
      let children = []
      try { children = readdirSync(join(home, base, owner)).filter(child => usable.test(child)) } catch { continue }
      for (const child of children) {
        const below = lstatSync(join(home, base, owner, child)).isDirectory() ? readdirSync(join(home, base, owner, child)).find(item => usable.test(item)) : null
        if (below) return { owner, none: `${base}${owner}/v100-none.json`, markers: { marker: `${base}${owner}/${child}/${below}`, any: `${base}${owner}/*/${below}`, last: `${base}${owner}/${child}/*` } }
      }
    }
  }
  return null
}
const present = existing()

test('V100-08(a) アカウントのホームに目印があれば、ホームの変数を上書きされても入口を起こし、node が無ければ守りは止める', { skip: !present && 'アカウントのホームに、読むだけで使える場所が無い' }, async () => {
  const { owner, none } = present
  for (const [label, marker] of Object.entries(present.markers)) {
    for (const env of [{}, { HOME: elsewhere, USERPROFILE: elsewhere, HOMEDRIVE: 'X:', HOMEPATH: '\\x' }, { HOME: undefined }, { HOME: '', USERPROFILE: '' }]) {
      // 目印の名前を、失敗の文に出さない。
      await each(ways.flatMap(way => ['guard', 'lifecycle'].map(kind => [way, kind])), async ([way, kind]) =>
        assert.equal((await launch(plugin, { way, kind, owner, markers: [none, marker], env })).ran.length, 1, `${label} ${way} ${kind} ${Object.keys(env)}`))
    }
    // プラグインの名前を、失敗の文に出さない。
    await each(ways.flatMap(way => ['guard', 'lifecycle'].map(kind => [way, kind])), async ([way, kind]) => {
      const { status, reasons } = await launch(plugin, { way, kind, owner, markers: [marker, none], env: { PATH: nowhere } })
      assert.deepEqual([status, reasons], [kind === 'guard' ? 2 : 0, ['NODE_MISSING']], `${label} ${way} ${kind}`)
    })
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
    await found('使わない一覧でも、有るので起こす', [`${base}${name}/none.json`, `${base}${name}/../x`], yes)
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
  for (const way of ways) t.diagnostic(`点で始まる名前 ${way}: 入口 ${(await launch(plugin, { way, kind: 'guard', owner: name, markers: [`${base}${name}/control/*/window.json`] })).ran.length} 回`)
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
