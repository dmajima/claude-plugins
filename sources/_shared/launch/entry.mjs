// フックの入口（run.mjs）が使う部品。ホストの入出力の形式は知らない。
import { existsSync, lstatSync, realpathSync, writeSync } from 'node:fs'
import { userInfo } from 'node:os'
import { delimiter, dirname, isAbsolute, sep } from 'node:path'

const windows = process.platform === 'win32'
const minimumNode = 24
const inputLimit = 32 * 1024 * 1024

export class HookFailure extends Error {
  constructor(code, detail = '') {
    super(detail ? `${code} ${detail}` : code)
    this.code = code
  }
}

function put(descriptor, text) {
  const data = Buffer.from(text)
  for (let done = 0; done < data.length;) {
    try { done += writeSync(descriptor, data, done) } catch (error) {
      if (error.code === 'EPIPE' || error.code === 'EOF') return
      if (error.code !== 'EAGAIN') throw error
    }
  }
}

async function readInput() {
  const parts = []
  let size = 0
  for await (const part of process.stdin) {
    size += part.length
    if (size > inputLimit) throw new HookFailure('INPUT_TOO_LARGE')
    parts.push(part)
  }
  let value
  try { value = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(Buffer.concat(parts))) } catch {
    throw new HookFailure('INPUT_INVALID')
  }
  if (value === null || typeof value !== 'object' || Array.isArray(value)) throw new HookFailure('INPUT_INVALID')
  return value
}

// 入口を 1 回だけ動かして終わる。handler(input, until) は、標準出力に出す文字列か、{ block: 理由 } を返す。
// 助言・文脈の追加・開始と終了は、どんな失敗でも 0 で終える。守りは、判定できなければ 2 で終える。
// limitMs は、ホストが打ち切るより前に自分で終えるための上限。
export async function serve({ kind, feature, limitMs, handler }) {
  const guard = kind === 'guard'
  const finish = (code, out = '', error = '') => {
    if (error) put(2, error + '\n')
    if (out) put(1, out)
    process.exit(code)
  }
  const fail = error => {
    const reason = error instanceof HookFailure ? error.message : 'ENTRY_FAILED'
    finish(guard ? 2 : 0, '', `[${feature}] ${guard ? 'blocked' : 'not checked'}: ${reason}`)
  }
  process.on('uncaughtException', fail)
  process.on('unhandledRejection', fail)
  try {
    if (Number(process.versions.node.split('.')[0]) < minimumNode) throw new HookFailure('NODE_TOO_OLD', process.versions.node)
    setTimeout(() => fail(new HookFailure('TIME_LIMIT')), limitMs)
    const until = Date.now() + limitMs
    const result = await handler(await readInput(), until)
    if (result && typeof result === 'object') {
      if (guard && result.block) finish(2, '', result.block)
      throw new HookFailure('RESULT_INVALID')
    }
    finish(0, result ?? '')
  } catch (error) { fail(error) }
}

// ホームは OS のアカウント情報から求める。os.homedir() は HOME と USERPROFILE に従うので使わない。
export function accountHome() {
  let home = ''
  try { home = userInfo().homedir } catch { /* 下で拒む */ }
  if (!home || !isAbsolute(home) || !existsSync(home) || dirname(home) === home) throw new HookFailure('HOME_UNKNOWN')
  return realpathSync.native(home)
}

// ディレクトリと、そこから上の Git のルート。Git は呼ばない。.git がファイルなら、外側のリポジトリも含める。
export function repositoryRanges(directory) {
  let current
  try { current = realpathSync.native(directory) } catch { return [] }
  const ranges = [current]
  for (;;) {
    const git = lstatSync(current + (current.endsWith(sep) ? '' : sep) + '.git', { throwIfNoEntry: false })
    if (git) ranges.push(current)
    if (git?.isDirectory() || dirname(current) === current) return ranges
    current = dirname(current)
  }
}

// ツールの入力から決まる作業ツリーに合わせて、PATH を絞り直す。外部の命令を呼ぶ前に使う。
export function narrowPath(directories) {
  const spell = path => (windows ? path.toLowerCase() : path)
  const ranges = directories.flatMap(repositoryRanges).map(path => spell(path.endsWith(sep) ? path : path + sep))
  const kept = (process.env.PATH ?? '').split(delimiter).filter(item => {
    if (!isAbsolute(item) || (windows && !/^[A-Za-z]:[\\/]/.test(item))) return false
    let real
    try { real = realpathSync.native(item) } catch { return false }
    return !ranges.some(range => spell(real + sep).startsWith(range))
  })
  process.env.PATH = kept.join(delimiter)
  process.env.NoDefaultCurrentDirectoryInExePath = '1'
}
