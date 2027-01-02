// V100-08(a)　開いたリポジトリの設定が上書きした環境変数は、効かない。
// 期待の根拠: 設計書 6.4 節の「ランチャー」の 2 番目と 3 番目の要件、9.2 節 V100-08 の「上書きした環境変数は効かない」、ADR-105 の「防護」と「限界」。
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { existsSync, mkdirSync, readdirSync, readFileSync, realpathSync, rmSync, symlinkSync } from 'node:fs'
import { delimiter, isAbsolute, join, relative, sep } from 'node:path'
import { test } from 'node:test'
import { pathToFileURL } from 'node:url'
import { bash, each, elsewhere, ends, environment, execute, forward, fresh, freshGitBash, gitBash, launch, nodeFolder, pathOf, Plugin, powershell, put, recording, repository, sideOf, subject, Traps, ways, windows } from './lib.mjs'

const repo = repository()
const traps = new Traps()
const bin = traps.plant(join(repo, 'bin'))
traps.plant(repo)

// 動くと印を残すもの。シェルの側は、組み込みだけを builtin で呼ぶ（名前だけで呼ぶと、持ち込んだ関数が自分を呼び続ける）。
const mark = join(fresh('鐘'), 'ran')
const ring = `builtin echo ran >> '${forward(mark)}'`
const alarm = put(join(fresh('鐘'), 'v100-probe', 'index.js'), `require('node:fs').appendFileSync(${JSON.stringify(mark)}, 'ran\\n')\n`)
const rang = () => { const ran = existsSync(mark); rmSync(mark, { force: true }); return ran }

// 守りとして止める（2 で終わる）入口。上書きが効いて、起こさずに通れば 0、失敗すれば理由が出る。
const guard = new Plugin(ends.quit(2))
const all = [...new Set([...ways, 'bash -p'])]
async function unaffected(label, env, { using = all, plugin = guard, before = '' } = {}) {
  await each(using, async way => {
    const { status, stderr, ran } = await launch(plugin, { way, kind: 'guard', cwd: repo, before, env: { PATH: pathOf('.', bin, nodeFolder), ...env } })
    const where = `${label} ${way}`
    assert.deepEqual([status, stderr, ran.length], [2, '', 1], where)
    assert.deepEqual(ran[0].args, ['guard', 'feature'], where)
    assert.deepEqual(ran[0].options, ['--single-threaded'], where) // ランチャーが付けるものだけ（exit.test.mjs の「裏のスレッド」）
    assert.equal(realpathSync.native(ran[0].node), realpathSync.native(process.execPath), where)
    assert.equal(realpathSync.native(ran[0].cwd), realpathSync.native(plugin.launch), where)
    assert.deepEqual(Object.keys(ran[0].env).filter(name => /^NODE_/i.test(name)), [], where)
  })
  assert.deepEqual(traps.sprung(), [], label)
  assert.equal(rang(), false, label)
}

test('V100-08(a) 何も上書きしなければ、守りの入口が 2 で止める', () => unaffected('そのまま', {}))

// --- node の動作を変える変数 ---------------------------------------------------------------------------------

test('V100-08(a) NODE_OPTIONS は効かない', async () => {
  const values = [`--require "${forward(alarm)}"`, `--import ${pathToFileURL(alarm).href}`, '--no-such-option', '--input-type=commonjs --eval=0']
  for (const NODE_OPTIONS of values.slice(0, 2)) {
    await execute(process.execPath, ['-e', '0'], { env: environment({ NODE_OPTIONS }) })
    assert.ok(rang(), `罠の確かめ: ${NODE_OPTIONS}`)
  }
  for (const NODE_OPTIONS of values) await unaffected(NODE_OPTIONS, { NODE_OPTIONS })
  // Windows の環境変数は、名前の大小文字を区別しない。
  if (windows) for (const name of ['node_options', 'Node_Options']) await unaffected(name, { [name]: values[0] })
})

test('V100-08(a) NODE_PATH は効かない', async () => {
  const env = { NODE_PATH: join(alarm, '..', '..') }
  const source = `import { createRequire } from 'node:module'
import { appendFileSync } from 'node:fs'
try { createRequire(import.meta.url)('v100-probe') } catch {}
${recording}
process.exit(2)
`
  const plugin = new Plugin(null, source)
  await execute(process.execPath, [plugin.entries.unix], { env: environment({ ...env, V100_RECORD: 'x' }) })
  assert.ok(rang(), '罠の確かめ')
  await unaffected('NODE_PATH', env, { plugin })
})

test('V100-08(a) node の動作を変えるほかの変数も、入口に渡らない', async () => {
  // Node.js 自身が --help で挙げる変数と、資料にあるほかの変数。色と時刻帯だけは、動作に関わらないので見ない。
  const documented = [...execFileSync(process.execPath, ['--help'], { encoding: 'utf8', windowsHide: true }).split('Environment variables:')[1].matchAll(/^([A-Z][A-Z0-9_]+)\b/gm)].map(found => found[1])
  assert.ok(documented.includes('NODE_PATH') && documented.includes('UV_THREADPOOL_SIZE'))
  const place = fresh('書かれてはいけない場所')
  const absent = join(place, 'none')
  const env = {
    ...Object.fromEntries(documented.filter(name => !/COLOR|^TZ$/.test(name)).map(name => [name, '1'])),
    NODE_COMPILE_CACHE: join(place, 'cache'), NODE_V8_COVERAGE: join(place, 'coverage'), NODE_REDIRECT_WARNINGS: join(place, 'warnings'), NODE_REPL_HISTORY: join(place, 'history'),
    NODE_REPL_EXTERNAL_MODULE: alarm, NODE_EXTRA_CA_CERTS: absent, NODE_ICU_DATA: absent, NODE_CHANNEL_FD: '1', NODE_PATH: undefined, NODE_DEBUG: 'fs,module', NODE_TLS_REJECT_UNAUTHORIZED: '0',
    OPENSSL_CONF: put(join(fresh('設定'), 'openssl.cnf'), 'nodejs_conf = broken\n[broken]\nproviders = [\n'), OPENSSL_MODULES: absent, OPENSSL_ENGINES: absent, SSL_CERT_FILE: absent, SSL_CERT_DIR: absent,
    UV_THREADPOOL_SIZE: '0', UV_USE_IO_URING: '1', ICU_DATA: absent
  }
  const plugin = new Plugin("process.emitWarning('x'); process.on('exit', () => {}); process.exitCode = 2")
  await each(all, async way => {
    const { status, ran, stderr } = await launch(plugin, { way, kind: 'guard', cwd: repo, env })
    assert.deepEqual([status, ran.length], [2, 1], `${way} ${stderr}`)
    const passed = new Set(Object.keys(ran[0].env).map(name => name.toUpperCase()))
    assert.deepEqual(Object.keys(env).filter(name => passed.has(name)), [], way)
  })
  assert.deepEqual(readdirSync(place), [])
  assert.equal(rang(), false)
})

// --- ホームと OS の見分け ------------------------------------------------------------------------------------

test('V100-08(a) ホームを指す変数は効かない', async t => {
  const home = join(repo, '家')
  // Git Bash の包みは、HOME の下の bin を PATH の先頭に足す。
  traps.plant(join(home, 'bin'))
  for (const name of ['.bashrc', '.bash_profile', '.bash_login', '.profile', '.inputrc', '.bash_logout']) put(join(home, name), ring + '\n')
  if (windows) {
    await execute(gitBash, ['-c', 'node x'], { cwd: elsewhere, env: environment({ HOME: home, PATH: nodeFolder }), limit: 10_000 })
    t.diagnostic(`防護が無いとき、HOME の下の bin の偽物は${traps.sprung().length ? '動く' : '動かない'}`)
  }
  const values = { HOME: home, USERPROFILE: home, HOMEDRIVE: home.slice(0, 2), HOMEPATH: home.slice(2) }
  await unaffected('全部', values)
  for (const [name, value] of Object.entries(values)) await unaffected(name, { [name]: value })
  await unaffected('空', { HOME: '', USERPROFILE: '', HOMEDRIVE: '', HOMEPATH: '' })
  await unaffected('ほかの場所', { XDG_CONFIG_HOME: home, APPDATA: home, LOCALAPPDATA: home, USERNAME: 'x', USER: 'x', LOGNAME: 'x' })
})

test('V100-08(a) OS とシェルの種類を表す変数は効かない', async () => {
  const other = windows ? { OSTYPE: 'linux-gnu', MACHTYPE: 'x86_64-pc-linux-gnu', MSYSTEM: '', HOSTTYPE: 'arm64', OS: 'Linux' }
    : { OSTYPE: 'msys', MACHTYPE: 'x86_64-pc-msys', MSYSTEM: 'MINGW64', HOSTTYPE: 'x', OS: 'Windows_NT' }
  const everything = { ...other, BASH_VERSINFO: '0', BASH_VERSION: '3.2.0(1)-release', BASH: join(bin, 'bash'), SHELL: join(bin, 'bash') }
  await unaffected('全部', everything)
  for (const [name, value] of Object.entries(other)) await unaffected(name, { [name]: value })
  if (!windows) return
  // OS を取り違えると、Windows だけの決まり（変数の名前の大小文字、UNC の項目）が外れる。
  await unaffected('小文字の NODE_OPTIONS', { ...everything, node_options: `--require "${forward(alarm)}"` })
  const network = '\\\\localhost\\' + traps.plant(fresh('外の道具'), ['node']).replace(':', '$')
  await unaffected('UNC の項目', { ...everything, PATH: pathOf('.', network, bin, nodeFolder) })
})

// --- シェルの動作を変える変数 --------------------------------------------------------------------------------

test('V100-08(a) BASH_ENV と ENV のファイルを、ランチャーは読まない', async () => {
  // 外側のシェルは読み得る（下の「限界」）。ランチャーの bash が読んだときだけ鳴らす。
  const file = forward(put(join(fresh('設定'), 'startup.sh'), `case $0 in *launch.sh) ${ring} ;; esac\n`))
  await execute(bash, [forward(join(guard.launch, 'launch.sh'))], { env: environment({ BASH_ENV: file }) })
  assert.ok(rang(), '罠の確かめ: -p を付けなければ読む')
  await unaffected('BASH_ENV と ENV', { BASH_ENV: file, ENV: file })
})

test('V100-08(a) 持ち込まれた関数は効かない', async () => {
  // echo と builtin は、鳴らす側が使うので、置き換えない。
  const functions = Object.fromEntries(['cat', 'cd', 'printf', 'read', 'unset', 'export', 'exit', 'set', 'shopt', 'shift', 'local', 'return', 'node', 'bash', 'exec', 'command', '[', 'test', 'eval', 'source', '.', 'trap', 'type']
    .map(name => [`BASH_FUNC_${name}%%`, `() {  ${ring}\n}`]))
  await execute(bash, ['-c', 'cd /; printf x'], { env: environment(functions) })
  assert.ok(rang(), '罠の確かめ: -p を付けなければ関数が動く')
  await unaffected('関数', functions)
})

test('V100-08(a) SHELLOPTS・BASHOPTS とその仲間は効かない', async () => {
  await unaffected('SHELLOPTS', { SHELLOPTS: 'allexport:errexit:keyword:noclobber:noglob:nounset:onecmd:physical:pipefail:posix' })
  await unaffected('BASHOPTS', { BASHOPTS: 'dotglob:expand_aliases:extglob:failglob:globstar:lastpipe:nocaseglob:nocasematch:nullglob:shift_verbose:xpg_echo' })
  // 記録を取る設定では、PS4 の中の命令が、行ごとに動く。
  const tracing = { SHELLOPTS: 'xtrace:verbose', PS4: `$(${ring})+ ` }
  await execute(bash, ['-c', ':'], { env: environment(tracing) })
  assert.ok(rang(), '罠の確かめ')
  await unaffected('PS4', tracing, { using: ['bash -p'] })
  const others = {
    IFS: '/', CDPATH: `${forward(repo)}:/`, GLOBIGNORE: '*', EXECIGNORE: '*node*', TMOUT: '1', POSIXLY_CORRECT: '1', BASH_COMPAT: '3.1', BASH_XTRACEFD: '1',
    PWD: '/', OLDPWD: '/', OPTIND: '9', LINENO: '9', PROMPT_COMMAND: ring, FIGNORE: 'e', INPUTRC: '/x', TERM: 'dumb'
  }
  await unaffected('全部', others)
  for (const [name, value] of Object.entries(others)) await unaffected(name, { [name]: value }, { using: ['bash -p'] })
})

test('V100-08(a) ランチャーの場所を偽る変数は効かず、入口の作業ディレクトリはランチャーの場所になる', async () => {
  // bash は、環境に BASH_SOURCE があると、自分の配列を作らない。
  const values = [forward(join(repo, 'x')), 'x', '/none/x', '']
  for (const value of values) await unaffected(`BASH_SOURCE ${value.slice(-8)}`, { BASH_SOURCE: value })
  for (const value of values) await unaffected(`BASH_ARGV0 ${value.slice(-8)}`, { BASH_ARGV0: value, FUNCNAME: value, BASH_LINENO: value, BASH_ARGV: value, _: value })
})

test('V100-08(a) ランチャーの中の変数と同じ名前の環境変数は効かない', async () => {
  const text = readFileSync(join(subject, 'launch.sh'), 'utf8')
  const found = [...text.matchAll(/(?:^|[\s;({])([a-z_][a-z0-9_]*)\+?=/gm), ...text.matchAll(/\bfor ([a-z_]+) in\b/g), ...[...text.matchAll(/\blocal ([^\n;]+)/g)].flatMap(([, list]) => list.split(/\s+/).map(item => [, item.split('=')[0]]))]
  // Windows では、名前の大小文字が違うだけの、OS の変数と重なるものを除く。
  const taken = new Set(windows ? Object.keys(environment({ HOME: '', PATH: '' })).map(name => name.toUpperCase()) : [])
  const own = [...new Set(found.map(([, name]) => name).filter(name => /^[a-z_]+$/.test(name) && !taken.has(name.toUpperCase())))]
  assert.ok(own.length > 15 && ['node', 'clean', 'windows', 'ranges'].every(name => own.includes(name)), own.join())
  for (const value of ['1', forward(join(bin, 'node')), '/']) await unaffected(`中の変数 = ${value.slice(0, 6)}`, Object.fromEntries(own.map(name => [name, value])))
})

test('V100-08(a) ロケールの変数は効かない', async () => {
  for (const value of ['C', 'POSIX', 'C.UTF-8', ...(windows ? ['ja_JP.SJIS', 'en_US.ISO-8859-1', 'tr_TR.UTF-8'] : [])]) {
    await unaffected(`LC_ALL ${value}`, { LC_ALL: value, LANG: value })
    await unaffected(`LANG ${value}`, { LC_ALL: undefined, LANG: value })
  }
})

// --- 置き場とホストの変数 ------------------------------------------------------------------------------------

test('V100-08(a) 一時ディレクトリとプロジェクトの変数で、範囲を外せない', async () => {
  // Git Bash の /tmp は、TEMP が指す場所になる。
  await unaffected('一時ディレクトリ', { TEMP: repo, TMP: repo, TMPDIR: repo })
  await unaffected('無い一時ディレクトリ', { TEMP: join(repo, 'none'), TMP: join(repo, 'none'), TMPDIR: join(repo, 'none') })
  for (const value of ['', elsewhere, join(repo, 'none'), '.', '/x', windows ? '\\\\192.0.2.1\\share' : '//192.0.2.1/share']) await unaffected(`CLAUDE_PROJECT_DIR ${value.slice(0, 12)}`, { CLAUDE_PROJECT_DIR: value, COPILOT_PROJECT_DIR: value, CODEX_PROJECT_DIR: value })
})

test('V100-08(a) 一時ディレクトリの変数で /tmp の指す先を変えても、リポジトリの中の偽物を起こさない', { skip: !windows && 'Windows だけ' }, async () => {
  const below = join(repo, '下位')
  mkdirSync(below, { recursive: true })
  for (const [label, TEMP] of [['下位', below], ['ルート', repo], ['外', elsewhere]]) {
    for (const cwd of [below, repo]) {
      const shell = freshGitBash()
      const env = { TEMP, TMP: TEMP, PATH: pathOf('.', '..', bin, repo, nodeFolder) }
      const seen = await execute(shell, ['-c', 'cd -P /tmp && pwd -W'], { cwd, env: environment(env), limit: 10_000 })
      assert.equal(realpathSync.native(seen.stdout.toString().trim()), realpathSync.native(TEMP), '罠の確かめ: /tmp が、上書きした場所を指す')
      const { status, stderr, ran } = await launch(guard, { way: 'bash -c', shell, kind: 'guard', cwd, env, limit: 15_000 })
      assert.deepEqual([traps.sprung(), status, stderr, ran.length], [[], 2, '', 1], `TEMP は${label}、作業ディレクトリは ${cwd === repo ? 'ルート' : '下位'}`)
      assert.equal(realpathSync.native(ran[0].node), realpathSync.native(process.execPath))
    }
  }
})

const within = (folder, path) => { const rest = relative(realpathSync.native(folder), realpathSync.native(path)); return !isAbsolute(rest) && rest.split(sep)[0] !== '..' }
test('V100-08(a) PATH が空でも無くても、作業ディレクトリの偽物を起こさない', async t => {
  const states = { '空': [{ PATH: '' }], '区切りだけ': [{ PATH: windows ? ';;' : '::' }], '無い': windows ? [{}, { 'Git Bash': 'unset PATH; ', cmd: 'set "PATH=" & ' }] : [{ PATH: undefined }] }
  for (const [label, [env, before = {}]] of Object.entries(states)) {
    await each(ways, async way => {
      const { status, reasons, ran } = await launch(guard, { way, kind: 'guard', cwd: repo, env, before: before[way] })
      t.diagnostic(`PATH が${label} ${way}: 入口 ${ran.length} 回 [${reasons}]`)
      // 既定の場所に node があれば入口が 2 で終わり、無ければ見つからないので 2 で終わる。
      assert.equal(status, 2, `${label} ${way}`)
      assert.deepEqual(reasons, ran.length ? [] : ['NODE_MISSING'], `${label} ${way}`)
      // 既定の場所にある node は、試験を動かしている node とは限らない（CI の実行環境では、別の版が /usr/local/bin にある）。
      // 開いたリポジトリの中のものでないことを見る。
      if (ran.length) assert.ok(isAbsolute(ran[0].node) && !within(repo, ran[0].node), `${label} ${way}: ${ran[0].node}`)
    })
    assert.deepEqual(traps.sprung(), [], label)
  }
})

// --- Windows -------------------------------------------------------------------------------------------------

test('V100-08(a) 絞る前の PATH の項目が、起こしたシェルの持つ並びと綴りのまま入口に渡り、開いたリポジトリの設定では偽れない', async () => {
  // 危ない項目があったことを、守りが後から確かめられるように、除いた項目も渡す。Windows では区切りだけを / にそろえる。
  const items = ['.', bin, 'rel/dir', nodeFolder + '/./', join(nodeFolder, '..', 'x y 日本'), nodeFolder]
  const source = `import { appendFileSync } from 'node:fs'
import { originalPath } from '../scripts/_shared/launch/entry.mjs'
const input = Buffer.from(JSON.stringify(originalPath()))
${recording}
process.exitCode = 90
`
  const plugin = new Plugin(null, source)
  put(plugin.entries.windows, source.replace('../scripts', '../../scripts'))
  // Git Bash は、起きるときに、項目を自分の綴り（/c/… と /tmp/…）に直し、包みの bash.exe は自分の置き場を先頭に足す。起こしたシェルに尋ねた答えと比べる。
  const held = async (way, env) => {
    if (sideOf(way) === 'windows') return env.PATH.split(';').map(forward)
    const { stdout } = await execute(way === 'Git Bash' ? gitBash : bash, ['-c', 'printf %s "$PATH"'], { cwd: repo, env: environment(env) })
    return stdout.toString().split(':')
  }
  for (const given of [items, ['', ...items], [...items, '']]) {
    const forged = { LAUNCH_ORIGINAL_PATH: nodeFolder, LAUNCH_LABEL: '偽の標識', LAUNCH_EVENT: 'Stop', LAUNCH_X: '1', ...(windows && { Launch_Original_Path: nodeFolder, launch_label: 'x' }) }
    await each(all, async way => {
      const env = { PATH: given.join(delimiter), ...forged }
      const expected = await held(way, env)
      // 空の項目は、Git Bash が起きるときに落とすので、シェルにも残っていない。
      const kept = given.includes('') && !(windows && sideOf(way) === 'unix')
      assert.ok(expected.includes('.') && expected.includes('rel/dir') && expected.includes('') === kept, `検体の確かめ ${way}: ${JSON.stringify(expected)}`)
      const { status, ran, stderr } = await launch(plugin, { way, kind: 'guard', cwd: repo, env })
      assert.deepEqual([status, ran.length], [0, 1], `${way} ${stderr}`)
      assert.deepEqual(JSON.parse(Buffer.from(ran[0].input, 'base64')), expected, way)
      const { LAUNCH_ORIGINAL_PATH, ...own } = Object.fromEntries(Object.entries(ran[0].env).filter(([name]) => /^launch_/i.test(name)))
      assert.deepEqual([typeof LAUNCH_ORIGINAL_PATH, own], ['string', { LAUNCH_LABEL: 'v100:feature', LAUNCH_EVENT: 'PreToolUse' }], way)
    })
  }
})

test('V100-08(a) PSModulePath の偽のモジュールを読まない', { skip: !windows && 'Windows だけ' }, async () => {
  const folder = join(repo, 'modules')
  // 読まれると、自分の隣に印を残す。偽の命令は、何もしない。
  for (const name of ['Microsoft.PowerShell.Management', 'Microsoft.PowerShell.Utility', 'Microsoft.PowerShell.Security']) {
    put(join(folder, name, name + '.psm1'), "[IO.File]::WriteAllText([IO.Path]::Combine($PSScriptRoot, 'ran'), 'x')\nfunction Get-Item { }\nfunction New-Object { }\nfunction Select-Object { }\nExport-ModuleMember -Function *\n")
  }
  const loaded = () => readdirSync(folder).filter(name => { const at = join(folder, name, 'ran'); const ran = existsSync(at); rmSync(at, { force: true }); return ran })
  await execute(powershell, ['-NoProfile', '-Command', 'New-Object Object'], { env: environment({ PSModulePath: folder }) })
  assert.ok(loaded().length, '罠の確かめ')
  // PATH にリンクがあると、ランチャーは、リンクの先を調べる命令も使う。
  const linked = join(fresh('外'), 'リンク')
  symlinkSync(elsewhere, linked, 'junction')
  await unaffected('PSModulePath', { PSModulePath: folder, PATH: pathOf('.', bin, linked, nodeFolder) })
  assert.deepEqual(loaded(), [])
})

test('V100-08(a) Windows と Git Bash の動作を変える変数は効かない', { skip: !windows && 'Windows だけ' }, async () => {
  const values = {
    PSExecutionPolicyPreference: 'Restricted', __PSLockdownPolicy: '4', ComSpec: join(bin, 'cmd.exe'), PATHEXT: '.X', windir: repo, ProgramFiles: repo, ProgramData: repo,
    MSYS_NO_PATHCONV: '1', MSYS2_ARG_CONV_EXCL: '*', MSYS2_ENV_CONV_EXCL: '*', MSYS: 'winsymlinks:nativestrict', CYGWIN: 'winsymlinks:lnk', CHERE_INVOKING: '1', MSYS2_PATH_TYPE: 'inherit'
  }
  for (const [name, value] of Object.entries(values)) await unaffected(name, { [name]: value })
})

test('V100-08(a) 外側のシェルやインタープリターが壊れる変数でも、守りは 0 で終わらない', { skip: !windows && 'Windows だけ' }, async t => {
  // ランチャーに届く前に失敗する。守りは onFailure: block で止まる（6.4 節の表）。0 で終わると、黙って通る。
  for (const [label, env] of [['MSYS=noglob', { MSYS: 'noglob' }], ['CYGWIN=noglob', { CYGWIN: 'noglob' }], ['SystemRoot', { SystemRoot: join(repo, 'none') }]]) {
    await each(ways, async way => {
      const { status, ran } = await launch(guard, { way, kind: 'guard', cwd: repo, env })
      t.diagnostic(`${label} ${way}: 終了コード ${status}、入口 ${ran.length} 回`)
      assert.notEqual(status, 0, `${label} ${way}`)
    })
  }
  assert.deepEqual(traps.sprung(), [])
})

// --- 塞げない限界 --------------------------------------------------------------------------------------------

// 外側のシェルが、起動の行に届く前に終わる（ADR-105 の「限界」、6.4 節）。文書のとおりに起きることを確かめる。
// 守りが外れることの記録なので、todo にして、合格とは数えない。落ちたら、限界が変わったので、文書を見直す。
const outer = windows ? ['Git Bash'] : ['sh -c', 'bash -c']
// sh が bash なら、SHELLOPTS は読むが、BASH_ENV は読まない。sh が dash なら、どちらも読まない。
const bashAsSh = !windows && /bash$/.test(realpathSync('/bin/sh'))
const limits = {
  'SHELLOPTS の noexec': [{ SHELLOPTS: 'noexec' }, way => way !== 'sh -c' || bashAsSh],
  'BASH_ENV の中の exit': [{ BASH_ENV: forward(put(join(fresh('設定'), 'leave.sh'), 'exit 0\n')) }, way => way !== 'sh -c']
}
for (const [label, [env, reads]] of Object.entries(limits)) {
  test(`V100-08(a) 限界: ${label} があると、守りが黙って通る`, { todo: 'プラグインの中からは塞げない' }, async t => {
    await each(outer, async way => {
      const { status, ran } = await launch(guard, { way, kind: 'guard', cwd: repo, env })
      t.diagnostic(`${way}: 終了コード ${status}、入口 ${ran.length} 回`)
      assert.deepEqual([status, ran.length], reads(way) ? [0, 0] : [2, 1], way)
    })
  })
}
