// ファイルと Git の読み取り、要約値、名前の決まり。生成器と検査器の全体で使う。
import { execFileSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { copyFileSync, lstatSync, mkdtempSync, readdirSync, readFileSync, realpathSync, rmSync, utimesSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
// Windows は、起動する側の作業ディレクトリの実行ファイルを PATH より先に探す。
process.env.NoDefaultCurrentDirectoryInExePath = '1'

export const targets = ['portable', 'codex', 'copilot', 'claude-code']
export const targetTitles = { portable: '標準版', codex: 'Codex 版', copilot: 'Copilot CLI 版', 'claude-code': 'Claude Code 版' }
export const catalogs = {
  'claude-code': '.claude-plugin/marketplace.json',
  codex: '.agents/plugins/marketplace.json',
  copilot: '.github/plugin/marketplace.json'
}
export const sharedRoot = 'sources/_shared'
export const sourceOf = name => `sources/${name}`
export const coreOf = name => `sources/${name}/core`
export const adapterOf = (target, name) => `client-adapters/${target}/${name}`
export const outputOf = (target, name) => `distributions/${target}/${name}`
export const ledgerOf = name => `docs/releases/${name}.json`
export const mapOf = name => `docs/maps/${name}.json`
export const importOf = name => `docs/imports/${name}.json`

export const byteOrder = (a, b) => Buffer.compare(Buffer.from(a), Buffer.from(b))
export const json = value => JSON.stringify(value, null, 2) + '\n'
export const sha256 = data => createHash('sha256').update(data).digest('hex')

export function identifier(value) {
  if (typeof value !== 'string' || value.length > 64 || !/^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$/.test(value) ||
      /^(con|prn|aux|nul|com\d|lpt\d)$/.test(value)) throw Error(`名前が正しくない: ${value}`)
  return value
}

export function parseVersion(value) {
  if (typeof value !== 'string' || !/^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$/.test(value)) throw Error(`版が数値 3 要素でない: ${value}`)
  return value.split('.').map(BigInt)
}

export function compareVersions(a, b) {
  const [left, right] = [parseVersion(a), parseVersion(b)]
  const at = left.findIndex((part, i) => part !== right[i])
  return at < 0 ? 0 : left[at] > right[at] ? 1 : -1
}

// --- Git -----------------------------------------------------------------------------------------------------

// 呼び出し元が環境変数で渡した Git の設定のうち、信頼するリポジトリの指定（safe.directory）だけを引き継ぐ。隔離したアカウントで
// 命令を動かすホスト（Codex の Windows など）は、所有者の違うリポジトリを、この形で使えるようにする。
function trustedRepositories(given) {
  const count = /^\d{1,3}$/.test(given.GIT_CONFIG_COUNT ?? '') ? Number(given.GIT_CONFIG_COUNT) : 0
  const values = Array.from({ length: count }, (_, i) => [given[`GIT_CONFIG_KEY_${i}`], given[`GIT_CONFIG_VALUE_${i}`]])
    .filter(([key, value]) => key?.toLowerCase() === 'safe.directory' && value !== undefined)
  return values.length ? Object.fromEntries([['GIT_CONFIG_COUNT', String(values.length)],
    ...values.flatMap(([key, value], i) => [[`GIT_CONFIG_KEY_${i}`, key], [`GIT_CONFIG_VALUE_${i}`, value]])]) : {}
}

export function gitOptions() {
  const env = Object.fromEntries(Object.entries(process.env).filter(([key]) => !/^GIT_/i.test(key)))
  Object.assign(env, trustedRepositories(process.env), { GIT_ALLOW_PROTOCOL: 'none', GIT_NO_LAZY_FETCH: '1', GIT_TERMINAL_PROMPT: '0' })
  return { cwd: here, env, windowsHide: true, timeout: 60000, maxBuffer: 512 * 1024 * 1024, stdio: ['ignore', 'pipe', 'pipe'] }
}

// 対象は -C で渡し、git は信頼できる場所から起こす。失敗は、終了コードを status に残した GIT_FAILED の例外にする。
export function runGit(root, args, input, more = {}) {
  try {
    const { env, ...options } = gitOptions()
    return execFileSync('git', ['--no-optional-locks', '-C', root, ...args], { ...options, env: { ...env, ...more }, ...(input !== undefined && { input, stdio: ['pipe', 'pipe', 'pipe'] }) })
  } catch (error) {
    const said = error.stderr?.toString('utf8').split('\n')[0].trim().slice(0, 200)
    const reason = error.code === 'ENOENT' ? 'git が見つからない' : [error.status ?? error.code ?? error.signal, said].filter(Boolean).join(' ')
    throw Object.assign(Error(`git が失敗した: ${args.find(item => /^[a-z]+(?:-[a-z]+)*$/.test(item))}（${reason}）`), { code: 'GIT_FAILED', status: error.status })
  }
}
export const gitBytes = (root, ...args) => runGit(root, ['-c', 'core.fsmonitor=false', '-c', 'core.quotepath=false', ...args])
export const readGit = (root, ...args) => gitBytes(root, ...args).toString('utf8').trim()
// 「無い」「違う」という答え（終了コード 1）と、Git の外では null。ほかの失敗では、答えが無いので止まる。
// null にすると、調べていないのに「無い」と扱い、検査が黙って合格になる。
export function tryGit(root, ...args) {
  if (!hasGit(root)) return null
  try { return readGit(root, ...args) } catch (error) {
    if (error.status === 1) return null
    throw error
  }
}

// 渡した場所の全てが、除外の設定に入っているか。フォルダ（末尾に /）と、その中のファイルの両方を渡す。フォルダだけだと、空白だけの行の
// ある .gitignore で Git が「除外」と答え、ファイルだけだと、そのファイルだけを除外した案件を見落とす。
export const isIgnored = (root, ...places) => (tryGit(root, 'check-ignore', '--no-index', '--', ...places)?.split('\n').length ?? 0) === places.length
export const commitOf = (root, name) => tryGit(root, 'rev-parse', '--verify', '--quiet', `${name}^{commit}`)

// 上へたどって .git があるか。
export function hasGit(root) {
  for (let directory = root; ; directory = dirname(directory)) {
    if (lstatSync(join(directory, '.git'), { throwIfNoEntry: false })) return true
    if (dirname(directory) === directory) return false
  }
}

// 作業中の内容を比べるとき（diff・status）、Git は、設定にある変換の命令（filter）を起こす。開いたリポジトリの設定は信頼できないので、
// 全て空で上書きする。-c は最初の = で名前を切るので、名前に = を含むものは上書きできない。そのリポジトリは調べない。
export function comparing(root) {
  const keys = (tryGit(root, 'config', '--null', '--name-only', '--get-regexp', '^filter\\.') ?? '').split('\0').filter(Boolean)
  const drivers = [...new Set(keys.map(key => key.slice(0, key.lastIndexOf('.'))))]
  if (drivers.some(driver => driver.includes('='))) throw Object.assign(Error('リポジトリの Git の設定に、打ち消せない変換の命令（filter）がある'), { code: 'GIT_CONFIG_UNSAFE' })
  return drivers.flatMap(driver => ['-c', `${driver}.clean=`, '-c', `${driver}.process=`, '-c', `${driver}.required=false`])
}
// 基準のコミットから変わったパス（消えたものを含む）。
// git diff は、時刻だけが違うファイルがあると、索引を書き直し、リポジトリに置かれたフック（post-index-change）を起こす。--no-optional-locks では
// 止まらない。索引の写しを使わせ、フックの置き場を空の所へ向けて、開いたリポジトリには何も書かず、何も起こさない。
export function changedPaths(root, commit, options = [], paths = []) {
  const folder = mkdtempSync(join(tmpdir(), 'index-'))
  try {
    const [index, copy] = [resolve(root, readGit(root, 'rev-parse', '--git-path', 'index')), join(folder, 'index')]
    const stat = lstatSync(index, { throwIfNoEntry: false })
    if (stat) {
      copyFileSync(index, copy)
      // Git は、索引より後に変わったかもしれないファイルを、時刻だけで決めずに中身で比べる。写しの時刻が新しいと、それを見落とす。
      utimesSync(copy, stat.atime, new Date(Math.floor(stat.mtimeMs)))
    }
    const settings = ['core.fsmonitor=false', 'core.quotepath=false', 'core.splitIndex=false', `core.hooksPath=${join(folder, 'none')}`].flatMap(item => ['-c', item])
    return runGit(root, [...settings, ...comparing(root), 'diff', '--no-ext-diff', '--no-textconv', '--no-renames', '--ignore-submodules=dirty', '--name-only', '-z', '--relative', ...options, commit, '--', ...paths], undefined, { GIT_INDEX_FILE: copy })
      .toString('utf8').split('\0').filter(Boolean)
  } finally { try { rmSync(folder, { recursive: true, force: true, maxRetries: 3 }) } catch { /* ほかのプロセスが掴んでいる写しが残るだけ。答えは出ている */ } }
}
// コミットしていない内容のあるパス。Git の外では null。
export function uncommitted(root, places, { ignored = false } = {}) {
  if (!hasGit(root)) return null
  // 行の先頭の空白にも意味があるので、readGit（前後の空白を落とす）では読まない。
  return gitBytes(root, ...comparing(root), 'status', '--porcelain=v1', '-z', '--no-renames', '--ignore-submodules=dirty', `--untracked-files=${ignored ? 'all' : 'no'}`, ...(ignored ? ['--ignored=matching'] : []), '--', ...places)
    .toString('utf8').split('\0').filter(Boolean).map(entry => entry.slice(3))
}

// 作業域（.agent/.local/）の中に取り出される、追跡済みのファイル。大小文字の違う名前と、Windows の短い名前（AGENT~1 など）は、
// 同じディレクトリになる。.agent そのものが索引にあれば、サブモジュールかリンクである。
const inWorkArea = /^\.agent$|^(?:\.agent|ag[^/]*~\d+)\/(?:\.local|lo[^/]*~\d+)(?:\/|$)/i
export function trackedInWorkArea(root) {
  if (!hasGit(root)) return []
  return gitBytes(root, 'ls-files', '-z', '--', ':(icase).agent', ':(icase)ag*~*').toString('utf8').split('\0').filter(name => inWorkArea.test(name))
}

// Git が無視するファイルのうち、追跡していないもの。きれいに取り出した先には無いので、正本として扱わない。
export function ignoredFiles(root, places) {
  if (!hasGit(root)) return new Set()
  const list = (tryGit(root, 'ls-files', '--others', '--ignored', '--exclude-standard', '-z', '--', ...places) ?? '').split('\0').filter(Boolean)
  // ルートそのものが、外側のリポジトリに無視されている場所（使い捨ての写しなど）では、区別できない。
  return new Set(list.length && tryGit(root, 'check-ignore', '-q', '--', '.') !== null ? [] : list)
}

export function rootPath(input) {
  const path = resolve(input ?? readGit(process.cwd(), 'rev-parse', '--show-toplevel'))
  const real = realpathSync.native(path)
  if (path !== real) throw Error(`対象のルートが、リンクか別の綴りを通っている: ${path}。実際の場所の綴りで指定する: ${real}`)
  return path
}

// コミットの中の内容を読めない。一部だけを取得した複製で起きる。「無かった」と扱うと、比べる検査が黙って合格になる。
const unreadable = what => Object.assign(Error(`コミットの中の内容を読めない（履歴や内容の一部だけを取得した複製ではないか）: ${what}`), { code: 'GIT_UNREADABLE' })

// コミットの中の 1 つのファイル。ルートがリポジトリの一部でも、ルートからの相対で読む。無ければ null。
// 有無を先に確かめる。無いために失敗したのか、git が動かなかったのかを、取り違えないため。
export function gitText(root, commit, path) {
  try {
    const found = /^\d+ blob ([0-9a-f]+)\t/.exec(gitBytes(root, 'ls-tree', '-z', commit, '--', path).toString('utf8'))
    return found && gitBytes(root, 'cat-file', 'blob', found[1]).toString('utf8')
  } catch { throw unreadable(path) }
}

// コミットの中のファイル。[{ path, mode, oid }]
export function gitTree(root, commit, directory) {
  let out
  try { out = gitBytes(root, 'ls-tree', '-r', '-z', commit, '--', directory + '/').toString('utf8') } catch { throw unreadable(directory) }
  return out.split('\0').filter(Boolean).map(line => {
    const [, mode, type, oid, path] = /^(\d+) (\w+) ([0-9a-f]+)\t([\s\S]+)$/.exec(line)
    if (type !== 'blob') throw Error(`通常のファイルでない: ${path}`)
    return { mode, oid, path: path.slice(directory.length + 1) }
  })
}

// まとめて読む。1 件ずつ git を起こすと、Windows では時間がかかりすぎる。
export function gitBlobs(root, oids) {
  const unique = [...new Set(oids)]
  if (!unique.length) return new Map()
  const data = runGit(root, ['cat-file', '--batch'], unique.join('\n') + '\n')
  const blobs = new Map()
  for (let at = 0; at < data.length;) {
    const end = data.indexOf(10, at)
    const [oid, type, size] = data.subarray(at, end).toString().split(' ')
    if (type !== 'blob') throw unreadable(oid)
    blobs.set(oid, data.subarray(end + 1, end + 1 + Number(size)))
    at = end + 1 + Number(size) + 1
  }
  return blobs
}

// --- パス ----------------------------------------------------------------------------------------------------

// 相対パスは / 区切り。リンクと、別の綴りを通る経路を拒む。
export function inside(root, relative) {
  let current = root
  for (const part of relative.split('/')) {
    if (!part || part === '.' || part === '..' || /[:\\\0]/.test(part)) throw Error(`正しくない相対パス: ${relative}`)
    current = join(current, part)
    const stat = lstatSync(current, { throwIfNoEntry: false })
    if (stat && (stat.isSymbolicLink() || realpathSync.native(current) !== current)) throw Error(`リンクか別の綴りを通っている: ${relative}`)
  }
  return current
}

export const exists = (root, relative) => lstatSync(inside(root, relative), { throwIfNoEntry: false }) !== undefined
export const isDirectory = (root, relative) => lstatSync(inside(root, relative), { throwIfNoEntry: false })?.isDirectory() ?? false

export function readBytes(root, relative) {
  const path = inside(root, relative)
  const stat = lstatSync(path, { throwIfNoEntry: false })
  if (!stat) return null
  if (!stat.isFile()) throw Error(`通常のファイルでない: ${relative}`)
  return readFileSync(path)
}

export const decode = data => new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(data)
export function read(root, relative) {
  const data = readBytes(root, relative)
  return data === null ? null : decode(data)
}
export function parse(text, label) {
  if (text === null) throw Error(`ファイルが無い: ${label}`)
  try { return JSON.parse(text.replace(/^\uFEFF/, '')) } catch { throw Error(`JSON として読めない: ${label}`) }
}

// 権限を持たない置き場（WSL から見た Windows のドライブなど）では、全てのファイルが実行できるように見える。Git は、そのことを設定に残している。
const honored = new Map()
function honorsMode(root) {
  if (!honored.has(root)) honored.set(root, tryGit(root, 'config', '--type=bool', 'core.fileMode') !== 'false')
  return honored.get(root)
}

// ディレクトリの下の全てのファイル。[{ path, executable }]。リンクと特殊なファイルは problems に入れる。
export function listFiles(root, directory, problems = []) {
  const files = []
  const base = inside(root, directory)
  if (!lstatSync(base, { throwIfNoEntry: false })) return files
  const visit = prefix => {
    for (const entry of readdirSync(join(base, prefix), { withFileTypes: true })) {
      const path = prefix ? `${prefix}/${entry.name}` : entry.name
      const full = join(base, path)
      const stat = lstatSync(full)
      if (stat.isSymbolicLink() || (stat.isDirectory() && realpathSync.native(full) !== full)) problems.push({ path, reason: 'link' })
      else if (stat.isDirectory()) visit(path)
      else if (!stat.isFile()) problems.push({ path, reason: 'special' })
      else files.push({ path, executable: process.platform !== 'win32' && (stat.mode & 0o111) !== 0 && honorsMode(root) })
    }
  }
  visit('')
  return files.sort((a, b) => byteOrder(a.path, b.path))
}

// 書き出す前に、どの OS でも同じ名前で置けるかを見る。
export function portableName(path) {
  return path.split('/').every(part => part && !/[<>:"|?*\\\x00-\x1f]|[. ]$/.test(part) && !/^(con|prn|aux|nul|com\d|lpt\d)(\.|$)/i.test(part))
}

// --- 要約値 --------------------------------------------------------------------------------------------------

const object = (type, body) => createHash('sha1').update(`${type} ${body.length}\0`).update(body).digest()

// Git の tree と同じ SHA を、索引を使わずに求める。entries は Map(パス → 内容)。mode は全て 100644。
export function treeSha(entries) {
  const root = new Map()
  for (const [path, data] of entries) {
    const parts = path.split('/')
    let node = root
    for (const part of parts.slice(0, -1)) {
      if (!node.has(part)) node.set(part, new Map())
      node = node.get(part)
    }
    node.set(parts.at(-1), data)
  }
  const hash = node => object('tree', Buffer.concat([...node].map(([name, child]) => {
    const directory = child instanceof Map
    return { key: directory ? name + '/' : name, line: Buffer.concat([Buffer.from(`${directory ? '40000' : '100644'} ${name}\0`), directory ? hash(child) : object('blob', child)]) }
  }).sort((a, b) => byteOrder(a.key, b.key)).map(entry => entry.line)))
  return hash(root).toString('hex')
}

// ファイル一覧の要約値。1 行に「SHA-256 mode パス」を、パスのバイト順に並べたものの SHA-256。
export function listDigest(entries) {
  const lines = [...entries].sort(([a], [b]) => byteOrder(a, b)).map(([path, data]) => `${sha256(data)} 100644 ${path}\n`)
  return sha256(lines.join(''))
}
