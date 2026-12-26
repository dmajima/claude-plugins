// V100-08(a)　仮のドライブ文字（subst）を通しても、開いたリポジトリの偽の実行ファイルを起こさない。
// 期待の根拠: path.test.mjs と同じ（設計書 6.4 節の「ランチャー」の要件、ADR-105 の「防護」、9.2 節 V100-08）。
// ドライブ文字は、端末の全てのプログラムに見える。付け外しの間に起動した PowerShell は、起動時の文を標準エラー出力に出すことがある。
// ほかの試験と同時に動かさないように、専用の変数を付けたときだけ動く。
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { existsSync, mkdirSync, mkdtempSync, realpathSync, rmdirSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { test } from 'node:test'
import { pathToFileURL } from 'node:url'
import { checks } from './checks.mjs'
import { each, elsewhere, ends, environment, execute, fresh, launch, nodeFolder, pathOf, Plugin, put, repository, subject, Traps, ways, windows } from './lib.mjs'

const skip = !windows ? 'Windows だけ' : process.env.V100_DRIVES !== '1' && '端末のドライブ文字を一時的に増やす。V100_DRIVES=1 を付けて、このファイルだけを動かす'
const plugin = new Plugin()
const traps = new Traps()
const { effective, survives } = checks(plugin, traps)
const repo = skip ? '' : repository()
const bin = join(repo, 'node_modules', '.bin')
if (!skip) for (const folder of [repo, bin]) traps.plant(folder)

const guard = new Plugin(ends.quit(2))

// 仮のドライブ文字を作って work を動かし、必ず外す。targets は、前に作った文字を受け取って先を返す関数でもよい。
async function lettered(targets, work) {
  const subst = (...args) => execFileSync('C:\\Windows\\System32\\subst.exe', args, { windowsHide: true, stdio: 'pipe' })
  const free = [...'QRSTUVWXY'].map(name => name + ':').filter(name => !existsSync(name + '\\'))
  const made = []
  try {
    for (const target of targets) { subst(free[made.length], typeof target === 'function' ? target(made) : target); made.push(free[made.length]) }
    await work(...made)
  } finally { for (const letter of made.reverse()) subst(letter, '/d') }
}
// 守りの入口は 2 で終わる。偽物が動けば 0 になる。[終了コード, 入口の回数, 理由] を、起こし方ごとに返す。
async function guarded(label, { cwd, item, env = {} }) {
  assert.ok(await effective(item, elsewhere), `罠の確かめ: ${label} ${item}`)
  const made = await each(ways, async way => {
    const { status, ran, reasons } = await launch(guard, { way, kind: 'guard', cwd, env: { PATH: pathOf(item, nodeFolder), ...env } })
    return [status, ran.length, reasons.join()]
  })
  assert.deepEqual([traps.sprung(), made.map(([status]) => status)], [[], ways.map(() => 2)], `${label} ${cwd} ${item}`)
  return Object.fromEntries(ways.map((way, i) => [way, made[i]]))
}

// 仮のドライブ文字の先にする検体。どの端末の文字コードでも書ける字だけのものと、日本語（「表」の 2 バイト目は、\ と同じ値）のもの。
// subst.exe の出力は、端末の文字コードに無い字を ? にする（英語の Windows での日本語など）。読み返せない端末では、日本語のものを飛ばす。
// そのときの扱いは、下の「先を読み取れない仮のドライブ文字」で見る。
async function spelled(t, work) {
  for (const name of ['opened tree 5', '開いた 表 5']) {
    const folder = realpathSync.native(mkdtempSync(join(tmpdir(), 'v100-plain-')))
    t.after(() => rmSync(folder, { recursive: true, force: true, maxRetries: 10, retryDelay: 100 }))
    const repo = repository(join(folder, name))
    let shown
    await lettered([repo], async letter => { shown = execFileSync('C:\\Windows\\System32\\subst.exe', { windowsHide: true }).toString('latin1').split('\r\n').find(line => line.startsWith(letter)) })
    if (shown.includes('?')) { t.diagnostic(`${name}: この端末の文字コードでは、先を読み返せないので試していない`); continue }
    const deep = join(repo, 'lower', 'deep')
    mkdirSync(deep, { recursive: true })
    for (const place of [repo, deep]) traps.plant(place)
    await work({ repo, deep, bin: traps.plant(join(repo, 'node_modules', '.bin')) })
  }
}

test('V100-08(a) 仮のドライブ文字を通しても、偽物を起こさない', { skip }, t => spelled(t, async ({ repo, deep, bin }) => {
  const cases = {
    '先がルート': [[repo], letter => [[repo, `${letter}\\node_modules\\.bin`], [`${letter}\\lower\\deep`, bin], [`${letter}\\lower`, `${letter}\\node_modules\\.bin`]]],
    '先がルートの上': [[dirname(repo)], letter => [[repo, letter + bin.slice(dirname(repo).length)], [letter + deep.slice(dirname(repo).length), bin]]],
    '重ね': [[dirname(repo), ([letter]) => letter + repo.slice(dirname(repo).length)], (_, letter) => [[repo, `${letter}\\node_modules\\.bin`], [`${letter}\\lower`, bin]]]
  }
  for (const [label, [targets, situations]] of Object.entries(cases)) {
    await lettered(targets, async (...letters) => {
      for (const [cwd, item] of situations(...letters)) for (const [way, result] of Object.entries(await guarded(label, { cwd, item }))) assert.deepEqual(result, [2, 1, ''], `${label} ${way} ${cwd} ${item}`)
      const project = letters.at(-1) + (label === '先がルートの上' ? repo.slice(dirname(repo).length) : '\\')
      await survives(`${label}、プロジェクトだけ`, { cwd: elsewhere, items: [bin], opened: repo, env: { CLAUDE_PROJECT_DIR: project } })
    })
  }
}))

// 上の階層をたどっても、範囲のルートに当たらない形。文字の先を、元の綴りに直して比べる必要がある。
test('V100-08(a) 仮のドライブ文字の先がリポジトリの下位でも、偽物を起こさない', { skip }, async t => {
  const odd = repository(join(fresh('字'), 'École 😀 日本'))
  const lower = join(odd, '下位')
  const planted = traps.plant(join(lower, 'bin'), ['node'])
  await spelled(t, async ({ repo, deep, bin }) => {
    const modules = join(repo, 'node_modules')
    const share = `\\\\localhost\\${modules.replace(':', '$')}`
    const cases = {
      'そのまま': [[modules], letter => [[repo, letter + '\\.bin'], [deep, letter + '\\.bin']]],
      '重ね': [[repo, ([letter]) => letter + '\\node_modules'], (_, letter) => [[repo, letter + '\\.bin']]],
      '端末の文字コードに無い字': [[lower], letter => [[odd, letter + '\\bin']]],
      '作業ディレクトリ': [[join(repo, 'lower')], letter => [[letter + '\\', bin], [letter + '\\deep', bin]]],
      'ネットワークの場所': [[share], letter => [[repo, letter + '\\.bin']]]
    }
    for (const [label, [targets, situations]] of Object.entries(cases)) {
      if (targets[0] === share && !existsSync(share)) { t.diagnostic(`${label}: この端末では、自分の共有を開けないので試していない`); continue }
      await lettered(targets, async (...letters) => {
        for (const [cwd, item] of situations(...letters)) {
          for (const [way, result] of Object.entries(await guarded(label, { cwd, item }))) assert.deepEqual(result, [2, 1, ''], `${label} ${way} ${cwd} ${item}`)
        }
      })
    }
  })
  // bash 版は、文字コードに無い字も読めるので、作業ディレクトリがその下位でも見分けられる。
  await lettered([lower], async letter => {
    const { 'Git Bash': result } = await guarded('読める作業ディレクトリ', { cwd: letter + '\\', item: planted })
    assert.deepEqual(result, [2, 1, ''])
  })
})

test('V100-08(a) 先を読み取れない仮のドライブ文字は使わず、作業ディレクトリがそこなら、見分けられないとして扱う', { skip }, async t => {
  // 端末の文字コードに無い字は、subst.exe の出力で失われる。
  const odd = repository(join(fresh('字'), 'École 😀 Å'))
  const cases = { 'ネットワークの場所': [`\\\\localhost\\${repo.replace(':', '$')}`, repo, bin, '\\node_modules\\.bin'], '端末の文字コードに無い字': [odd, odd, traps.plant(join(odd, 'bin'), ['node']), '\\bin'] }
  for (const [label, [target, root, planted, below]] of Object.entries(cases)) {
    if (!existsSync(target)) { t.diagnostic(`${label}: この端末では、自分の共有を開けないので試していない`); continue }
    await lettered([target], async letter => {
      // 項目とプロジェクトなら、無いものとして進む。
      for (const [way, result] of Object.entries(await guarded(label, { cwd: root, item: letter + below }))) assert.deepEqual(result, [2, 1, ''], `項目 ${label} ${way}`)
      for (const [way, result] of Object.entries(await guarded(label, { cwd: root, item: planted, env: { CLAUDE_PROJECT_DIR: letter + '\\' } }))) assert.deepEqual(result, [2, 1, ''], `プロジェクト ${label} ${way}`)
      // 作業ディレクトリなら、偽物を起こさない。launch.ps1 は、見分けられないとして止め、守りのほかは理由を残して通す。
      const { cmd: ps1 } = await guarded(label, { cwd: letter + '\\', item: planted })
      assert.deepEqual(ps1, [2, 0, 'DIRECTORY_UNKNOWN'], `作業ディレクトリ ${label}`)
      const { status, reasons, ran } = await launch(guard, { way: 'cmd', kind: 'advice', cwd: letter + '\\', env: { PATH: pathOf(planted, nodeFolder) } })
      assert.deepEqual([status, reasons, ran.length], [0, ['DIRECTORY_UNKNOWN'], 0], `助言 ${label}`)
    })
  }
  assert.deepEqual(traps.sprung(), [])
})

test('V100-08(a) 仮のドライブ文字の先が無くなっていても、失敗せず、中の偽物を除く', { skip }, async () => {
  const gone = fresh('消える先')
  await lettered([gone], async letter => {
    rmdirSync(gone)
    await survives('先が無い', { cwd: repo, items: [letter + '\\', letter + '\\bin', bin], opened: repo, env: { CLAUDE_PROJECT_DIR: letter + '\\' } })
  })
})

// --- 入口が使う部品 ------------------------------------------------------------------------------------------

// PATH を絞り直した後の値と、その状態で起こした git の標準出力。
async function narrowed(directory, PATH) {
  const entry = put(join(fresh('入口'), 'run.mjs'), `import { spawnSync } from 'node:child_process'
import { narrowPath } from ${JSON.stringify(pathToFileURL(join(subject, 'entry.mjs')).href)}
narrowPath([${JSON.stringify(directory)}])
console.log(JSON.stringify([process.env.PATH, spawnSync('git', ['--version'], { encoding: 'utf8', windowsHide: true }).stdout]))
`)
  return JSON.parse((await execute(process.execPath, [entry], { env: environment({ PATH }), cwd: elsewhere, limit: 15_000 })).stdout)
}

test('V100-08(a) narrowPath は、仮のドライブ文字を通した項目も除く', { skip }, async t => {
  const tools = repository()
  mkdirSync(join(tools, '下位'))
  traps.plant(tools, ['git', 'node'])
  const planted = traps.plant(join(tools, 'node_modules', '.bin'), ['git', 'node'])
  const real = join(dirname(execFileSync('git', ['--exec-path'], { encoding: 'utf8', windowsHide: true }).trim().replaceAll('/', '\\')), '..', 'bin')
  // [文字の先, 対象の作業ツリー, 偽物のある項目]
  const cases = [
    [tools, () => tools, letter => letter + '\\node_modules\\.bin'],
    [tools, letter => letter + '\\下位', () => planted],
    [join(tools, 'node_modules'), () => tools, letter => letter + '\\.bin'],
    ['\\\\localhost\\' + tools.replace(':', '$'), () => tools, letter => letter + '\\node_modules\\.bin']
  ]
  for (const [target, directory, item] of cases) {
    if (!existsSync(target)) { t.diagnostic('この端末では、自分の共有を開けないので試していない'); continue }
    await lettered([target], async letter => {
      const [PATH, stdout] = await narrowed(directory(letter), pathOf(item(letter), real, nodeFolder))
      assert.match(stdout ?? '', /^git version /, `${directory(letter)} ${item(letter)}`)
      assert.deepEqual([traps.sprung(), PATH.split(';').includes(item(letter))], [[], false], `${directory(letter)} ${item(letter)}`)
    })
  }
})
