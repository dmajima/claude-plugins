// 共有スクリプト work の試験の土台。配布物と同じ scripts/_shared/work/ の形に写したものを、子プロセスとして呼ぶ。
import assert from 'node:assert/strict'
import { execFile, execFileSync, spawn } from 'node:child_process'
import { copyFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, realpathSync, rmSync, symlinkSync,
  writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { after } from 'node:test'
import { fileURLToPath } from 'node:url'

export const windows = process.platform === 'win32'
const source = fileURLToPath(new URL('../../../sources/_shared/work', import.meta.url))
export const readme = join(source, 'README.md')
// 前の版の work.mjs と、整理の処理。どちらも、今配っているもの。
const former = fileURLToPath(new URL('../../../plugins/project-harness/references/scripts/work.mjs', import.meta.url))
export const cleanup = fileURLToPath(new URL('../../../plugins/maintenance/references/scripts/cleanup/cleanup-preview.mjs', import.meta.url))

export const home = realpathSync.native(mkdtempSync(join(tmpdir(), 'v100 作業-')))
after(() => rmSync(home, { recursive: true, force: true, maxRetries: 20, retryDelay: 100 }))

// 利用者の設定を読ませない。HOME と USERPROFILE は、スクリプトがホームを求めるのには使われない。
mkdirSync(join(home, '利用者'))
export const environment = { PATH: process.env.PATH, SystemRoot: process.env.SystemRoot, TEMP: home, TMP: home,
  HOME: join(home, '利用者'), USERPROFILE: join(home, '利用者'), XDG_CONFIG_HOME: join(home, '利用者'), GIT_CONFIG_NOSYSTEM: '1' }
for (const [name, value] of Object.entries(environment)) if (value === undefined) delete environment[name]

// --- 写し ---------------------------------------------------------------------------------------------------

let copies = 0
// edits は [ファイル, 元の文字列, 差し替える文字列]。元の文字列が 1 か所に決まらなければ、試験が誤っている。
export function install(...edits) {
  const folder = join(home, `配布物 ${++copies}`, 'scripts/_shared/work')
  mkdirSync(folder, { recursive: true })
  for (const name of readdirSync(source)) copyFileSync(join(source, name), join(folder, name))
  for (const [name, from, to] of edits) {
    const text = readFileSync(join(folder, name), 'utf8')
    assert.equal(text.split(from).length, 2, `${name} に、差し替える箇所が 1 つだけ要る: ${from}`)
    writeFileSync(join(folder, name), text.replace(from, () => to))
  }
  return join(folder, 'work.mjs')
}
export const standard = install()

// 時計だけを差し替える。
export const clockAt = time => ['work.mjs', 'const clock = () => new Date()', `const clock = () => new Date('${time}')`]
// 排他の区間を引き延ばす。同時に動かしたプロセスが、必ずその区間で重なる。
const wait = milliseconds => `Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, ${milliseconds})\n`
export const slowCreation = milliseconds => ['tasks.mjs', '      files.folder(folder)\n', wait(milliseconds) + '      files.folder(folder)\n']
const atRename = '      patiently(() => renameSync(draft, path))\n'
export const slowReplacement = milliseconds => ['storage.mjs', atRename, wait(milliseconds) + atRename]
// anchor の所で、試験の側が進めと言うまで待つ。待っている間に、ほかのプロセスの動きを試験の側が演じる。
const meetAt = (file, anchor, store) => [file, anchor,
  `if (!${store}stat('着いた')) ${store}create('着いた', ''); while (!${store}stat('進め')) Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 5)\n${anchor}`]
export const beforeReplacement = meetAt('storage.mjs', atRename, '')
export const beforeCreation = meetAt('tasks.mjs', '      files.folder(folder)\n', 'files.')
export const beforeUnlock = meetAt('tasks.mjs', '  if (!apply) return { preview: true, lock: facts }\n', 'files.')
// 利用者のホームを、試験用のフォルダに差し替える。本番のホームに書かずに、利用者単位の領域を試すため。
export const homeAt = folder => ['settings.mjs', 'home = userInfo().homedir', `home = ${JSON.stringify(folder)}`]
export const beforeReservation = meetAt('tasks.mjs', '    const made = files.exclusive(', 'files.')
export const afterReading = [meetAt('tasks.mjs', '  const { changes, updated } = addUpdate(', 'files.'),
  meetAt('settings.mjs', '  const report = () => ({ schemaChecked', 'files.')]
export const beforeLock = [meetAt('tasks.mjs', '  const lock = `${file}.lock`\n', 'files.'),
  meetAt('settings.mjs', '  files.folder(folder)\n', 'files.')]
// 置き換えの中の、直前の照合より前。
export const beforeDraft = meetAt('storage.mjs', '      writeFileSync(draft, data,', '')
// 排他を外す。同時に動かす試験が、排他の欠けを見分けられることを確かめるため。
export const withoutLock = ['storage.mjs', 'target, clock }, action, busy) {\n', 'target, clock }, action, busy) {\n    return action()\n']

// 書き込む操作に要る所有者。確かめたいことが所有者でない試験では、付け忘れを補う。
const owned = args => (args.includes('--apply') && args[0] !== 'unlock' && !args.some(word => /^--owner(?:=|$)/.test(word)) ? [...args, '--owner', 'test:0001'] : args)

// --- 呼び出し -----------------------------------------------------------------------------------------------

const unseen = /[\p{Cc}\p{Cf}\p{Zl}\p{Zp}\p{Default_Ignorable_Code_Point}]/u

// どの呼び出しでも、標準出力は 1 行の JSON で、ok と終了コードが対応し、見えない文字が生のまま出ないこと。
// kill は、途中で強制終了する呼び出し。結果は出ない。
export function call(args, { script = standard, cwd = home, input = '', env = {}, kill = false } = {}) {
  const child = spawn(process.execPath, [script, ...args], { cwd, windowsHide: true, env: { ...environment, ...env } })
  const result = new Promise((done, fail) => {
    const output = { stdout: [], stderr: [] }
    for (const name of ['stdout', 'stderr']) child[name].on('data', data => output[name].push(data))
    child.stdin.on('error', () => {}) // 読まずに終わる操作では、書く前に閉じられる
    child.stdin.end(input)
    child.on('error', fail)
    child.on('close', status => {
      if (kill) return done(null)
      const [stdout, stderr] = [output.stdout, output.stderr].map(parts => Buffer.concat(parts).toString('utf8'))
      try {
        const shown = `${args.join(' ')}\n${stdout}\n${stderr}`
        assert.match(stdout, /^\{"ok":(?:true|false).*\}\n$/, shown)
        assert.doesNotMatch(stdout.slice(0, -1), unseen, shown)
        assert.equal(stderr, '', shown)
        const { ok, ...result } = JSON.parse(stdout)
        assert.equal(status, ok ? 0 : 1, shown)
        if (!ok) assert.match(`${result.reason} ${result.message}`, /^[A-Z_]+ .*[ぁ-んァ-ヶ一-龠]/u, shown)
        done({ ok, pid: child.pid, stdout, ...result })
      } catch (error) { fail(error) }
    })
  })
  return Object.assign(result, { child })
}

// 互いに影響しない場合分けを、4 つずつ並べて動かす。1 つが落ちても、動いているものが終わるまで待つ。
export async function each(cases, action) {
  const rest = [...cases].entries()
  const ended = await Promise.allSettled(Array.from({ length: 4 }, async () => { for (const [i, item] of rest) await action(item, i) }))
  for (const { status, reason } of ended) if (status === 'rejected') throw reason
}

// --- 案件 ---------------------------------------------------------------------------------------------------

export const rule = '/.agent/.local/'
export const work = '.agent/.local/work'

export function open(root) {
  const at = path => join(root, ...path.split('/'))
  const git = (...args) => execFileSync('git', ['-c', 'user.name=Sample', '-c', 'user.email=sample@example.invalid',
    '-c', 'core.autocrlf=false', '-c', 'protocol.file.allow=always', ...args],
  { cwd: root, env: environment, encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'], windowsHide: true }).trim()
  const run = (args, options) => call([...owned(args), '--root', root], options)
  // 成功するはずの呼び出しと、理由コードつきで拒まれるはずの呼び出し。
  const pass = async (args, options) => {
    const result = await run(args, options)
    assert.equal(result.ok, true, `${args.join(' ')}\n${result.stdout}`)
    return result
  }
  const refuse = async (reason, args, options) => {
    const result = await run(args, options)
    assert.deepEqual([result.ok, result.reason], [false, reason], `${args.join(' ')}\n${result.stdout}`)
    return result
  }
  const put = (path, data) => {
    mkdirSync(dirname(at(path)), { recursive: true })
    writeFileSync(at(path), data)
  }
  const load = path => readFileSync(at(path), 'utf8')
  const list = path => (existsSync(at(path)) ? readdirSync(at(path)).sort() : [])
  // フォルダの下の全てのファイルの名前と中身。.git は除く。
  const everything = (path = '.') => readdirSync(at(path), { recursive: true, withFileTypes: true })
    .filter(entry => entry.isFile()).map(entry => join(entry.parentPath, entry.name))
    .filter(file => !file.startsWith(join(root, '.git') + (windows ? '\\' : '/')))
    .sort().map(file => [file, readFileSync(file).toString('base64')])
  // 待ち合わせる写しを動かし、着いてから act を行い、進めてから結果を返す。
  const during = async (args, script, act, { kill = false, input } = {}) => {
    const running = run(args, { script, kill, input })
    let ended = false
    running.finally(() => { ended = true }).catch(() => {})
    while (!existsSync(at('着いた'))) {
      assert.ok(!ended, '待ち合わせの所まで進まずに終わった')
      await new Promise(done => setTimeout(done, 5))
    }
    const seen = await act()
    if (kill) running.child.kill('SIGKILL')
    else put('進め', '')
    const result = await running
    for (const name of ['着いた', '進め']) rmSync(at(name), { force: true })
    return { seen, result }
  }
  const start = (topic, ...more) => pass(['start', '--topic', topic, '--goal', '結果を保存する', '--apply', ...more])
  const update = (task, sha, ...more) =>
    ['update', '--task', task, '--sha', sha, '--status', '進行中', '--done', '測定した', '--next', '報告する', ...more]
  return { root, at, git, run, pass, refuse, put, load, list, everything, during, start, update }
}

// 前の版の work.mjs。止まったときは、標準エラー出力の文を error に入れて返す。
export function callFormer(root, args, env = {}) {
  return new Promise(done => execFile(process.execPath, [former, ...args, '--root', root],
    { env: { ...environment, ...env }, encoding: 'utf8', windowsHide: true },
    (error, stdout, stderr) => done(error ? { ok: false, error: stderr.trim() } : { ok: true, ...JSON.parse(stdout) })))
}

let projects = 0
export function project({ ignored = true, committed = true } = {}) {
  const root = join(home, `案件 ${++projects}`)
  mkdirSync(root)
  const made = open(root)
  made.git('init', '-q', '-b', 'main')
  if (ignored) made.put('.gitignore', rule + '\n')
  if (committed) {
    made.put('README.md', '見本\n')
    made.git('add', '-A')
    made.git('commit', '-qm', '最初')
  }
  return made
}

// ディレクトリへのリンク。Windows では、権限の要らないジャンクションにする。
export const linkFolder = (target, path) => symlinkSync(target, path, windows ? 'junction' : 'dir')

// --- 引き継がれた案件 ---------------------------------------------------------------------------------------

export const wide = '\u3000'
export const settings = '.agent/.local/plugins/convert-doc/settings.json'
export const place = ['--plugin', 'convert-doc', '--file', 'settings.json']
export const stored = text => JSON.stringify({ formatVersion: 1, text })
export const record = (acquiredAt, target) =>
  JSON.stringify({ owner: 'codex の作業', pid: 4321, acquiredAt, target, token: 'その回の目印' })

// 本文に text を含む進捗と設定を 1 つずつ持つ案件と、それを読み書きする全ての操作。
export async function handed(text) {
  const sample = project()
  const { task, sha, folder } = await sample.pass(['start', '--topic', '引き継ぐ作業', '--goal', text, '--apply'])
  sample.put(settings, stored(text))
  const operations = [['start', '--topic', '次', '--goal', '目的'], ['start', '--topic', '次', '--goal', '目的', '--apply'], ['resume', '--task', task],
    sample.update(task, sha), sample.update(task, sha, '--apply'), ['unlock', '--target', task, '--confirmed', '--apply'],
    ['settings', 'get', ...place], ['settings', 'put', ...place, '--apply'], ['unlock', ...place, '--confirmed', '--apply']]
  return { sample, task, sha, folder, operations }
}
