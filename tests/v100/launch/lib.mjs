// ランチャーの試験の部品。配布物と同じ配置、ホストと同じ形の行での起動、偽の実行ファイル。期待値は、ここに置かない。
import { execFileSync, spawn, spawnSync } from 'node:child_process'
import { chmodSync, copyFileSync, cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir, userInfo } from 'node:os'
import { delimiter, dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { handler } from '../../../sources/extension-toolkit/core/scripts/native/rules.mjs'
import { settleHome } from '../support/home.mjs'

export const windows = process.platform === 'win32'
// 試すランチャーの置き場。わざと壊した写しに対しても、同じ試験を動かせる。
export const subject = realpathSync.native(process.env.V100_LAUNCH ?? fileURLToPath(new URL('../../../sources/_shared/launch', import.meta.url)))
export const forward = path => path.replaceAll('\\', '/')

// 空白と日本語を含む、使い捨ての場所。どのリポジトリの中でもない。「表」は、Shift_JIS では 2 バイト目が \ になる。
export const scratch = realpathSync.native(mkdtempSync(join(tmpdir(), 'v100 起動 表示 ')))
process.on('exit', () => { try { rmSync(scratch, { recursive: true, force: true, maxRetries: 10, retryDelay: 100 }) } catch { /* 掴まれているファイルは、OS の掃除に任せる */ } })
let serial = 0
export function fresh(label) {
  const path = join(scratch, `${label} ${++serial}`)
  mkdirSync(path)
  return path
}
export function put(path, text) {
  mkdirSync(dirname(path), { recursive: true })
  writeFileSync(path, text)
  return path
}

// --- 配布物と同じ配置 ----------------------------------------------------------------------------------------

// 記録の置き場は入口に書いておき、環境変数では番号だけを渡す。Git Bash は、ロケールを変えると、ASCII でない値を別の文字コードで渡し直す。
const records = fresh('記録')
export const recording = `appendFileSync(${JSON.stringify(join(records, 'n'))} + process.env.V100_RECORD, JSON.stringify({
  args: process.argv.slice(2), cwd: process.cwd(), node: process.execPath, options: process.execArgv, env: process.env,
  input: typeof input === 'undefined' ? '' : input.toString('base64')
}) + '\\n')`
// 試験用の入口。起こされたことと、受け取ったものを、起動ごとの記録に 1 行の JSON で残してから、end を行う。
const recorder = end => `import { appendFileSync } from 'node:fs'
const parts = []
for await (const part of process.stdin) parts.push(part)
const input = Buffer.concat(parts)
${recording}
${end}
`
// 守りは、通すときに 90 で終える。0 は、判定せずに終わったものとみなされる（contracts.md の 5 章）。
const passes = "if (process.argv[2] === 'guard') process.exitCode = 90"
export const ends = {
  echo: 'process.stdout.write(input)\n' + passes,
  pass: passes,
  quit: code => `process.exit(${code})`,
  throws: "throw Error('入口の失敗')"
}

// ランチャーの読む一覧。生成器が、入口と同じフォルダに書く（contracts.md の 5 章）。
export const listOf = (name, markers = [], id = 'feature', event = usual) => [`plugin ${name}`, ...markers.map(marker => `marker ${id} ${event} ${marker}`), 'end', ''].join('\n')
const usual = 'PreToolUse'

export class Plugin {
  // body は、記録の後にすること。null なら入口を置かない。list は一覧の中身で、null なら置かない。home は、ランチャーと入口の部品が、OS の
  // アカウント情報から求めるホームの代わりにする場所（support/home.mjs）。
  constructor(body = ends.echo, source = body === null ? null : recorder(body), list = listOf('v100'), home = null) {
    Object.assign(this, { source, home, copies: new Map() })
    this.root = fresh('配布物')
    this.entries = { unix: join(this.root, 'hooks/run.mjs'), windows: join(this.root, 'com.openai/hooks/run.mjs') }
    this.launch = join(this.root, 'scripts/_shared/launch')
    cpSync(subject, this.launch, { recursive: true })
    if (home) settleHome(this.launch, home)
    for (const path of Object.values(this.entries)) {
      if (source !== null) put(path, source)
      if (list !== null) put(join(dirname(path), 'launch.txt'), list)
    }
  }

  // 一覧だけが違う写し。並べて動かせるように、一覧ごとに 1 つ作る。
  listing(list) {
    if (!this.copies.has(list)) {
      const copy = new Plugin(null, this.source, list, this.home)
      for (const side of ['unix', 'windows']) if (this.source !== null) copyFileSync(this.entries[side], copy.entries[side])
      this.copies.set(list, copy)
    }
    return this.copies.get(list)
  }
}

// --- 起動 ----------------------------------------------------------------------------------------------------

const system = 'C:\\Windows\\System32\\'
export const powershell = system + 'WindowsPowerShell\\v1.0\\powershell.exe'
export const cmd = system + 'cmd.exe'
export const gitBash = 'C:\\Program Files\\Git\\bin\\bash.exe'
// 中の bash。Windows の Git Bash では、/bin/bash がこれを指す。
export const bash = windows ? 'C:\\Program Files\\Git\\usr\\bin\\bash.exe' : '/bin/bash'

// Git Bash の /tmp は、端末で最初に動いた Git Bash の TEMP で決まり、どれかが動いている間は変わらない。別の置き場の写しは、
// 自分だけの割り当てを持つので、TEMP を上書きされたフックが最初に動いた状態を作れる。使い回すと割り当てが残るので、毎回作る。
export function freshGitBash() {
  const root = fresh('写しの Git')
  for (const path of ['usr/bin/bash.exe', 'usr/bin/msys-2.0.dll', 'etc/fstab']) {
    mkdirSync(dirname(join(root, path)), { recursive: true })
    copyFileSync(join('C:\\Program Files\\Git', path), join(root, path))
  }
  return join(root, 'usr/bin/bash.exe')
}

// 生成器の作る起動の行から、ランチャーを起こす部分（種類より前）を取り出す。
const registered = {
  unix: ['claude-code', 'command', '${CLAUDE_PLUGIN_ROOT}'],
  windows: ['codex', 'commandWindows', '${PLUGIN_ROOT}']
}
const prefixes = Object.fromEntries(Object.entries(registered).map(([side, [target, key, variable]]) => {
  const line = handler(target, 'feature', { kind: 'advice' }, 'Stop', {})[key]
  return [side, [line.slice(0, line.indexOf(' advice ')), variable]]
}))
// 登録と同じく、入口を二重引用符で囲む。
const word = (side, text) => /^[\w-]+$/.test(text) ? text : `"${side === 'unix' ? text.replace(/[\\"$`]/g, '\\$&') : text}"`
export function commandLine(side, root, args) {
  const [prefix, variable] = prefixes[side]
  return [prefix.replaceAll(variable, () => root), ...args.map(text => word(side, text))].join(' ')
}

// ホストが起こす形。Claude Code は sh -c（Windows では Git Bash）、Codex は sh -c か、Windows では cmd.exe か PowerShell。
const started = {
  'sh -c': ['unix', line => ['/bin/sh', ['-c', line]]],
  'bash -c': ['unix', (line, launcher, args, shell = bash) => [shell, ['-c', line]]],
  'bash -p': ['unix', (line, launcher, args) => [bash, ['-p', forward(join(launcher, 'launch.sh')), ...args]]],
  'Git Bash': ['unix', line => [gitBash, ['-c', line]]],
  cmd: ['windows', line => [cmd, ['/d', '/s', '/c', `"${line}"`], { windowsVerbatimArguments: true }]],
  PowerShell: ['windows', line => [powershell, ['-NoProfile', '-Command', line]]],
  'powershell.exe': ['windows', (line, launcher, args) => [powershell, ['-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', join(launcher, 'launch.ps1'), ...args]]]
}
export const ways = windows ? ['Git Bash', 'cmd'] : ['sh -c', 'bash -p']
export const everyWay = windows ? [...ways, 'PowerShell'] : ways
export const sideOf = way => started[way][0]

// ホストが渡す変数と、試験の道具が自分のために置いた変数は、除いてから足す。値が undefined なら消す。
// NoDefaultCurrentDirectoryInExePath は、Claude Code の中で試験を動かすと付いている。残すと、作業ディレクトリの偽物が動かないので、試験が空振りになる。
export function environment(changes = {}) {
  const env = Object.fromEntries(Object.entries(process.env).filter(([name]) => !/^(?:NODE_|GIT_|CLAUDE|CODEX|COPILOT|PLUGIN_|V100_|BASH_|ENV$|SHELLOPTS$|NoDefaultCurrentDirectoryInExePath$)/i.test(name)))
  // Node.js のパイプは、Linux ではソケットになる。SHLVL が 1 より小さいと、外側の bash -c が、リモートから起こされたとみなして
  // 利用者の ~/.bashrc を読み、試験の PATH では失敗する命令の文が混ざる（Fedora の grepconf.sh など）。試すのはランチャーなので、読ませない。
  if (!windows && !(Number(env.SHLVL) >= 1)) env.SHLVL = '1'
  for (const [name, value] of Object.entries(changes)) {
    if (windows) for (const key of Object.keys(env)) if (key.toLowerCase() === name.toLowerCase()) delete env[key]
    delete env[name]
    if (value !== undefined) env[name] = value
  }
  return env
}

// OS のアカウント情報のホーム。無い利用者（docker run --user 12345:12345 など）では null。
export const home = (() => {
  try {
    const path = userInfo().homedir
    return path && dirname(path) !== path && existsSync(path) ? path : null
  } catch { return null }
})()

// 何も無い、リポジトリでもない作業ディレクトリ。
export const elsewhere = fresh('作業')
export function execute(file, args, { input = '', cwd = elsewhere, env = environment(), limit = 30_000, ...options } = {}) {
  return new Promise((done, fail) => {
    const begun = performance.now()
    const child = spawn(file, args, { cwd, env, windowsHide: true, detached: !windows, stdio: ['pipe', 'pipe', 'pipe'], ...options })
    const out = [], error = []
    const finish = status => {
      clearTimeout(timer)
      done({ status, stdout: Buffer.concat(out), stderr: Buffer.concat(error).toString(), took: Math.round(performance.now() - begun) })
    }
    const timer = setTimeout(() => {
      // 子もまとめて止める。残ると、出力のパイプが閉じず、試験が終わらない。
      if (windows) spawnSync(system + 'taskkill.exe', ['/T', '/F', '/PID', String(child.pid)], { windowsHide: true })
      else try { process.kill(-child.pid, 'SIGKILL') } catch { /* ちょうど終わった */ }
      finish('終わらない')
    }, limit)
    child.stdout.on('data', data => out.push(data))
    child.stderr.on('data', data => error.push(data))
    child.stdin.on('error', () => { /* 入力を読まずに終わる場合がある */ })
    child.on('error', error => { clearTimeout(timer); fail(error) })
    child.on('close', (code, signal) => finish(code ?? signal))
    if (input !== null) child.stdin.end(input)
  })
}

// ランチャーを、ホストと同じ形の行で起こす。before は、外側のシェルで先に行うこと。markers は、この機能とイベントの目印で、owner の一覧に書く。
export async function launch(given, { way = ways[0], kind = 'advice', id = 'feature', event = usual, markers, owner = 'v100', list: lines, entry, args, before = '', root, shell, env, ...options } = {}) {
  const plugin = lines !== undefined ? given.listing(lines) : markers ? given.listing(listOf(owner, markers, id, event)) : given
  root ??= plugin.root
  const [side, start] = started[way]
  const path = entry ?? plugin.entries[side]
  const list = args ?? [kind, side === 'unix' || !windows ? forward(path) : path, id, event]
  const [file, rest, more] = start(before + commandLine(side, side === 'unix' ? forward(root) : root, list), join(root, 'scripts/_shared/launch'), list, shell)
  const number = String(++serial)
  const record = join(records, 'n' + number)
  const result = await execute(file, rest, { ...options, ...more, env: environment({ V100_RECORD: number, ...env }) })
  const ran = existsSync(record) ? readFileSync(record, 'utf8').trim().split('\n').map(line => JSON.parse(line)) : []
  // 理由の行の書式は contracts.md の 5 章。said は、その行を [標識, blocked か not checked, 理由コード] に分けたもの。
  const said = [...result.stderr.matchAll(/^\[([^\]]*)\] (blocked|not checked): ([A-Z_]+)(?: [^\r\n]*)?\r?$/gm)].map(found => found.slice(1, 4))
  return { ...result, way, ran, said, reasons: said.map(([, , code]) => code) }
}

// 並べて動かす。一度に起こすのは 4 つまで。
export async function each(items, work, width = 4) {
  const rest = [...items.entries()]
  const results = Array(items.length)
  await Promise.all(Array.from({ length: width }, async () => {
    for (let next; (next = rest.shift());) results[next[0]] = await work(next[1], next[0])
  }))
  return results
}

// --- 偽の実行ファイル ----------------------------------------------------------------------------------------
//
// 偽物の中身に、名前だけの命令を書かない。偽物は PATH の先頭にいるので、「node …」のような文が偽物自身を呼び続けて、
// 端末のメモリを使い切る（2026-12-26 に起きた。bash は、実行ファイルでないものを、シェルの命令の並びとして読み直す）。
// 使ってよいのは、シェルの組み込みと、絶対パスの、偽物でないプログラムだけ。
// 新しい種類の偽物は、最初に 1 つだけ、時間を限って動かして、プロセスが増えないことを確かめてから並べる。

// 起こされると、自分の隣に「<名前>.ran」を作る。「<名前>.run」があれば、代わりに、その 1 行目のプログラムを、2 行目の引数を前に足して起こす。
let compiled = null
function windowsFake() {
  if (compiled) return compiled
  const folder = fresh('偽物')
  const source = put(join(folder, 'fake.cs'), `using System; using System.Diagnostics; using System.IO; using System.Reflection; using System.Text;
static class Fake {
  static int Main(string[] args) {
    string self = Assembly.GetExecutingAssembly().Location;
    if (!File.Exists(self + ".run")) {
      new FileStream(self + ".ran", FileMode.OpenOrCreate, FileAccess.Write, FileShare.ReadWrite).Close();
      return 0;
    }
    string[] plan = File.ReadAllLines(self + ".run", Encoding.UTF8);
    ProcessStartInfo start = new ProcessStartInfo(plan[0], plan[1] + " \\"" + string.Join("\\" \\"", args) + "\\"");
    start.UseShellExecute = false;
    Process process = Process.Start(start);
    process.WaitForExit();
    return process.ExitCode;
  }
}
`)
  execFileSync('C:\\Windows\\Microsoft.NET\\Framework64\\v4.0.30319\\csc.exe', ['/nologo', `/out:${join(folder, 'fake.exe')}`, source], { windowsHide: true, stdio: 'pipe' })
  return (compiled = join(folder, 'fake.exe'))
}

// ランチャーや、その外側のシェルが呼びそうな名前。
export const names = ['node', 'bash', 'sh', 'cat', 'dirname', 'readlink', 'id', 'getent', 'uname', 'env', 'git', ...(windows ? ['powershell', 'pwsh', 'cmd', 'cygpath', 'reg', 'whoami'] : [])]

export class Traps {
  paths = []
  // folder に偽物を置く。
  plant(folder, list = names) {
    mkdirSync(folder, { recursive: true })
    for (const name of list) {
      const path = join(folder, name)
      if (windows) {
        copyFileSync(windowsFake(), path + '.exe')
        this.paths.push(path + '.exe')
        put(path + '.cmd', `@echo ran> "%~f0.ran"\r\n`)
        this.paths.push(path + '.cmd')
      }
      put(path, '#!/bin/sh\necho ran >> "$0.ran"\n')
      if (!windows) chmodSync(path, 0o755)
      this.paths.push(path)
    }
    return folder
  }

  // 動いた偽物の一覧。印は消す。
  sprung() {
    return this.paths.filter(path => {
      const ran = existsSync(path + '.ran')
      if (ran) rmSync(path + '.ran')
      return ran
    }).map(path => forward(path.slice(scratch.length + 1)))
  }
}

// 別のプログラムを起こす node。版の古い node や、失敗する node の代わりに使う。
export function wrapNode(folder, program, args) {
  mkdirSync(folder, { recursive: true })
  if (windows) {
    copyFileSync(windowsFake(), join(folder, 'node.exe'))
    writeFileSync(join(folder, 'node.exe.run'), `${program}\n${args.map(text => `"${text}"`).join(' ')}\n`)
  } else {
    put(join(folder, 'node'), `#!/bin/sh\nexec '${program}' ${args.map(text => `'${text}'`).join(' ')} "$@"\n`)
    chmodSync(join(folder, 'node'), 0o755)
  }
  return folder
}

// --- 置き場 --------------------------------------------------------------------------------------------------

export const nodeFolder = dirname(realpathSync.native(process.execPath))
export const pathOf = (...folders) => folders.join(delimiter)
// Windows の環境変数の名前は、大小文字が決まっていない。
export const pathIn = env => env[Object.keys(env).find(name => name.toUpperCase() === 'PATH')] ?? ''
export const swapCase = text => [...text].map(letter => letter === letter.toLowerCase() ? letter.toUpperCase() : letter.toLowerCase()).join('')
// 8.3 形式の短い名前。ボリュームが短い名前を作らない設定なら、長い名前のまま返る。
export const shortName = path => spawnSync(cmd, ['/u', '/d', '/s', '/c', `"for %I in ("${path}") do @echo %~sI"`], { encoding: 'utf16le', windowsHide: true, windowsVerbatimArguments: true }).stdout.trim()
// node も、ほかの命令も無い場所。
export const nowhere = fresh('空')

const gitEnvironment = environment({
  GIT_CONFIG_NOSYSTEM: '1', GIT_CONFIG_GLOBAL: windows ? 'NUL' : '/dev/null',
  GIT_AUTHOR_NAME: 'Example', GIT_AUTHOR_EMAIL: 'example@example.invalid', GIT_COMMITTER_NAME: 'Example', GIT_COMMITTER_EMAIL: 'example@example.invalid'
})
export const git = (cwd, ...args) => execFileSync('git', args, { cwd, env: gitEnvironment, encoding: 'utf8', windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] }).trim()
export function repository(path = fresh('開いた 木')) {
  mkdirSync(path, { recursive: true })
  git(path, 'init', '-q', '-b', 'main')
  return path
}
