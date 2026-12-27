// 生成器の試験で使う、一時のリポジトリと CLI の起動。ここには期待値を置かない。
import assert from 'node:assert/strict'
import { execFileSync, spawn } from 'node:child_process'
import { createHash } from 'node:crypto'
import { chmodSync, cpSync, existsSync, lstatSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, readlinkSync, realpathSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join, toNamespacedPath } from 'node:path'
import { fileURLToPath } from 'node:url'

export const repository = realpathSync.native(join(dirname(fileURLToPath(import.meta.url)), '../../..'))
// 試す生成器の置き場。配布物の中の生成器や、わざと壊した写しに対しても、同じ試験を動かせる。
export const native = process.env.V100_GENERATOR ? realpathSync.native(process.env.V100_GENERATOR) : join(repository, 'sources/extension-toolkit/core/scripts/native')
export const scaffold = join(native, 'scaffold.mjs')
export const windows = process.platform === 'win32'
export const allTargets = ['portable', 'codex', 'copilot', 'claude-code']
export const sha256 = data => createHash('sha256').update(data).digest('hex')
// 割り込んだ人の編集に見立てる内容。
export const foreign = 'ほかの人の編集\n'

// --- 一時ディレクトリ ----------------------------------------------------------------------------------------

const place = realpathSync.native(tmpdir())
const created = new Set()
// 予約名や末尾のピリオドを持つファイルも消せるように、Windows では \\?\ の形で渡す。
function discard(path) {
  created.delete(path)
  if (process.env.V100_KEEP) return
  try { rmSync(toNamespacedPath(path), { recursive: true, force: true, maxRetries: 10, retryDelay: 50 }) } catch { /* 掴まれているファイルは、OS の掃除に任せる */ }
}
process.on('exit', () => { for (const path of [...created]) discard(path) })

export function temporary(t, label = 'v100-') {
  const path = mkdtempSync(join(place, label))
  created.add(path)
  t?.after(() => discard(path))
  return path
}

// --- ファイル ------------------------------------------------------------------------------------------------

export const at = (root, path) => join(root, ...path.split('/'))
export const has = (root, path) => lstatSync(at(root, path), { throwIfNoEntry: false }) !== undefined
export const readBytes = (root, path) => readFileSync(at(root, path))
export const readText = (root, path) => readFileSync(at(root, path), 'utf8')
export const readJson = (root, path) => JSON.parse(readText(root, path))

export function write(root, path, content) {
  const full = at(root, path)
  mkdirSync(dirname(full), { recursive: true })
  writeFileSync(full, Buffer.isBuffer(content) || typeof content === 'string' ? content : JSON.stringify(content, null, 2) + '\n')
  if (!windows) chmodSync(full, 0o644)
}
export const remove = (root, path) => rmSync(at(root, path), { recursive: true, force: true, maxRetries: 5 })

export function editJson(root, path, change) {
  const value = readJson(root, path)
  write(root, path, change(value) ?? value)
}
export function editText(root, path, change) {
  const before = readText(root, path)
  const after = change(before)
  assert.notEqual(after, before, `試験の準備の誤り: ${path} が変わっていない`)
  write(root, path, after)
}

// ディレクトリの下の通常のファイル（/ 区切りの相対パス）。
export function filesUnder(directory) {
  const found = []
  const visit = prefix => {
    for (const name of readdirSync(join(directory, prefix))) {
      const path = prefix ? `${prefix}/${name}` : name
      const stat = lstatSync(join(directory, path))
      if (stat.isDirectory()) visit(path)
      else if (stat.isFile()) found.push(path)
    }
  }
  if (existsSync(directory)) visit('')
  return found.sort()
}

// 写す。Docker に渡した木では全てのファイルに実行属性が付くので、mode は決めた値にそろえる。
export function copyFiles(from, to, change = (path, data) => [path, data]) {
  for (const path of filesUnder(from)) {
    const [name, data] = change(path, readFileSync(join(from, path)))
    if (name !== null) write(to, name, data)
  }
}

// 木の状態。ファイルの内容と実行属性、ディレクトリ、リンクを見る。
export function snapshot(root, { git = false, except = [] } = {}) {
  const state = new Map()
  const visit = prefix => {
    for (const name of readdirSync(join(root, prefix))) {
      const path = prefix ? `${prefix}/${name}` : name
      if ((path === '.git' && !git) || except.some(item => path === item || path.startsWith(item + '/'))) continue
      const full = join(root, path)
      const stat = lstatSync(full)
      if (stat.isSymbolicLink()) state.set(path, `link ${readlinkSync(full)}`)
      else if (stat.isDirectory()) { state.set(path, 'directory'); visit(path) }
      else state.set(path, `${sha256(readFileSync(full))}${!windows && stat.mode & 0o111 ? ' x' : ''}`)
    }
  }
  visit('')
  return state
}

export function difference(before, after) {
  return [
    ...[...after.keys()].filter(path => !before.has(path)).map(path => `+ ${path}`),
    ...[...before.keys()].filter(path => !after.has(path)).map(path => `- ${path}`),
    ...[...after].filter(([path, value]) => before.has(path) && before.get(path) !== value).map(([path]) => `* ${path}`)
  ].sort()
}
export const assertUnchanged = (before, after, message) => assert.deepEqual(difference(before, after), [], message)

// --- Git -----------------------------------------------------------------------------------------------------

// NoDefaultCurrentDirectoryInExePath は、Claude Code の中から動かすと付いている。残すと、作業ディレクトリに置いた偽の命令のわなが働かない。
const cleanEnvironment = () => Object.fromEntries(Object.entries(process.env).filter(([key]) => !/^(?:GIT_|NODE_TEST|NODE_OPTIONS|NoDefaultCurrentDirectoryInExePath$)/i.test(key)))

export function git(root, ...args) {
  const env = {
    ...cleanEnvironment(), GIT_CONFIG_NOSYSTEM: '1', GIT_CONFIG_GLOBAL: windows ? 'NUL' : '/dev/null', GIT_TERMINAL_PROMPT: '0',
    GIT_AUTHOR_NAME: 'tester', GIT_AUTHOR_EMAIL: 'tester@example.invalid', GIT_COMMITTER_NAME: 'tester', GIT_COMMITTER_EMAIL: 'tester@example.invalid'
  }
  return execFileSync('git', ['-C', root, ...args], { env, encoding: 'utf8', windowsHide: true, maxBuffer: 256 * 1024 * 1024, stdio: ['ignore', 'pipe', 'pipe'] }).trim()
}

// 置いてある配布物の tree SHA を、Git に求めさせる。実機で試した人が、試した内容として控える値に当たる。
export function placedTrees(root, name) {
  const index = join(temporary(null, 'v100-index-'), 'index')
  const run = (...args) => execFileSync('git', ['-C', root, ...args], { env: { ...cleanEnvironment(), GIT_CONFIG_NOSYSTEM: '1', GIT_CONFIG_GLOBAL: windows ? 'NUL' : '/dev/null', GIT_INDEX_FILE: index }, encoding: 'utf8', windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] }).trim()
  run('-c', 'core.autocrlf=false', '-c', 'core.filemode=false', 'add', '-f', '--', 'distributions')
  return Object.fromEntries(allTargets.filter(target => has(root, `distributions/${target}/${name}`)).map(target => [target, run('write-tree', `--prefix=distributions/${target}/${name}/`)]))
}

// 利用者の設定（autocrlf など）に左右されないリポジトリを作る。
export function initialize(root, branch = 'main') {
  git(root, 'init', '-q', '-b', branch, '--template=')
  for (const [key, value] of Object.entries({ 'core.autocrlf': 'false', 'core.safecrlf': 'false', 'core.quotepath': 'false', 'core.filemode': windows ? 'false' : 'true', 'commit.gpgsign': 'false',
    // コミットの後に裏で動く片付けを止める。.git/objects にロックを置いて消すので、直後に写すと、重なって失敗することがある。
    'gc.auto': '0', 'maintenance.auto': 'false' })) git(root, 'config', key, value)
  write(root, '.gitignore', '/.agent/.local/\n')
}

export function commit(root, message = '検体') {
  git(root, 'add', '-A')
  git(root, 'commit', '-q', '--allow-empty', '-m', message)
  return git(root, 'rev-parse', 'HEAD')
}

// --- 使い回す検体 --------------------------------------------------------------------------------------------

// 同じ検体は、1 つのプロセスの中で 1 回だけ組み立て、試験ごとに写す。
const specimens = new Map()
export function specimen(key, make) {
  if (!specimens.has(key)) {
    specimens.set(key, (async () => {
      const root = temporary(null, 'v100-base-')
      await make(root)
      // 写すファイルを減らす。Windows では、写す時間がファイルの数で決まる。
      if (has(root, '.git')) git(root, 'repack', '-adq')
      return root
    })())
  }
  return specimens.get(key)
}
export async function cloned(t, key, make) {
  const from = await specimen(key, make)
  const root = temporary(t)
  cpSync(from, root, { recursive: true, verbatimSymlinks: true })
  return root
}

// --- CLI -----------------------------------------------------------------------------------------------------

export function launch(command, args, { cwd = place, env = {}, input = '' } = {}) {
  return new Promise((resolve, reject) => {
    const child = spawn(command, args, { cwd, env: { ...cleanEnvironment(), ...env }, windowsHide: true, stdio: ['pipe', 'pipe', 'pipe'] })
    const out = [], error = []
    child.stdout.on('data', data => out.push(data))
    child.stderr.on('data', data => error.push(data))
    child.on('error', reject)
    child.stdin.on('error', () => { /* 読まずに終わる子がある */ })
    child.on('close', (code, signal) => resolve({ code, signal, stdout: Buffer.concat(out).toString('utf8'), stderr: Buffer.concat(error).toString('utf8') }))
    child.stdin.end(input)
  })
}

// 生成器の CLI を子プロセスで動かす。items は、操作によらず、見つけたことを平らに並べたもの。
export const cli = (root, args, options) => execute(scaffold, args, root, options)
// リポジトリ全体の検査（カタログ、旧構成、正本の無い配布物など）。
export const check = (root, args = [], options) => execute(join(native, 'check.mjs'), args, root, options)

async function execute(script, args, root, options) {
  const result = await launch(process.execPath, [script, ...args, '--root', root, '--json'], options)
  let data = null
  try { data = JSON.parse(result.stdout) } catch { /* 下の判定で、出力をそのまま見せる */ }
  const items = data?.items ?? (Array.isArray(data?.plugins) ? data.plugins.flatMap(plugin => plugin.items) : [])
  return { ...result, data, items, errors: items.filter(item => item.severity === 'error') }
}

export function explain(result) {
  const lines = result.items.filter(item => item.severity !== 'info').slice(0, 14).map(item => `  ${item.severity} ${item.code} ${item.where}${item.detail ? `（${item.detail}）` : ''}`)
  const rest = result.data?.message ?? (result.data?.files ? `書く予定か書いたファイル ${result.data.files.length} 件` : result.data?.ok ? '見つけたことは無い' : result.stderr || result.stdout)
  return [`終了コード ${result.code}`, ...lines, ...(lines.length ? [] : [`  ${String(rest).slice(0, 1200)}`])].join('\n')
}

export function assertPassed(result, message = '') {
  assert.equal(result.code, 0, `${message} 合格を期待\n${explain(result)}`)
}

// 不合格になり、期待した理由コードのどれかが、その場所に出ていること。
export function assertRejected(result, codes, { where = '', detail = '', message = '' } = {}) {
  assert.equal(result.code, 1, `${message} 不合格を期待\n${explain(result)}`)
  if (!codes) return
  const wanted = [codes].flat()
  const hits = result.errors.filter(item => wanted.includes(item.code) && item.where.includes(where) && item.detail.includes(detail))
  assert.ok(hits.length, `${message} 理由コード ${wanted.join('・')}${where && `（場所 ${where}）`} を期待\n${explain(result)}`)
}

// 規格の違反と、ほかの区分の不合格を分けて見る。
export const categoriesOf = result => [...new Set(result.errors.map(item => item.category))].sort()
