// フックの入口（run.mjs）が使う部品。ホストの入出力の形式は知らない。
import { existsSync, lstatSync, readFileSync, realpathSync, writeSync } from 'node:fs'
import { userInfo } from 'node:os'
import { delimiter, dirname, isAbsolute, sep } from 'node:path'
import { fileURLToPath } from 'node:url'
import { Worker } from 'node:worker_threads'

const windows = process.platform === 'win32'
const minimumNode = 24
const inputLimit = 32 * 1024 * 1024
// 守りが通すときの終了コード。0 にすると、判定せずに終わった入口（空のファイルなど）と、ランチャーが見分けられない。
const allowed = 90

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

// 理由コードごとの直し方。ランチャーと同じ文を使う。決まった文の無いコードでは空。
function remedyOf(code) {
  try { return readFileSync(new URL('reasons.txt', import.meta.url), 'utf8').split(/\r?\n/).find(line => line.startsWith(code + ' '))?.slice(code.length + 1) ?? '' } catch { return '' }
}

const watchdog = `const { workerData, parentPort } = require('node:worker_threads')
const { writeSync } = require('node:fs')
let notice = ''
parentPort.on('message', text => { notice = text })
setTimeout(() => {
  try { if (notice) writeSync(1, notice); writeSync(2, workerData.text) } finally { process.kill(process.pid, 'SIGKILL') }
}, workerData.wait)`

// 入口を 1 回だけ動かして終わる。handler(input, until) は、次のどれかを返す。ほかの値は RESULT_INVALID とする。
//   守り      標準出力に出す文字列（空なら、何も出さずに通す）か、{ block: 理由 }。値を返し忘れた守りは、通さずに止める
//   ほか      標準出力に出す文字列か undefined（何も出さない）、対象外の { skip: 理由 }
// 助言・文脈の追加・開始と終了は、どんな失敗でも 0 で終える。守りは、通すときに 90、止めるときと判定できないときに 2 で終える。
// failed(理由コード, 入力) は、守りのほかで失敗したときに標準出力へ出す文字列を返す。未検査であることを、ホストの形式で知らせるのに使う。
// 入力を読む前の失敗では、入力は undefined になる。SessionStart と Stop で、Node.js が古いか、配布物のファイルが無いときは、使わない（fail）。
// limitMs は、ホストが打ち切るより前に自分で終えるための上限。同期の処理で止まるとタイマーは動かないので、別のスレッドの見張りが、
// 上限を少し過ぎたところでプロセスごと終える（ランチャーが、守りなら 2、ほかなら 0 に直す）。
export async function serve({ kind, feature, limitMs, handler, failed = () => '' }) {
  const open = ['advice', 'context', 'lifecycle'].includes(kind)
  const guard = !open // 知らない種類は、守りかもしれないので止める。ランチャーと同じ
  const { LAUNCH_LABEL: label = feature, LAUNCH_EVENT: event } = process.env // ランチャーが、プラグインの名前を付けて渡す
  // 守りの文は、利用者とモデルに見える。ほかの種類の文は、誰にも見えないので、直し方を付けない。
  const reason = (code, said = code) => guard ? `[${label}] blocked: ${said} ${remedyOf(code)}`.trimEnd() : `[${label}] not checked: ${said}`
  const finish = (code, out = '', error = '') => {
    if (error) put(2, error + '\n')
    if (out) put(1, out)
    process.exit(code)
  }
  let input
  const noticeOf = code => { try { return guard ? '' : String(failed(code, input) ?? '') } catch { return '' /* 知らせる文を作れなくても、通す */ } }
  const fail = error => {
    const [code, said] = error instanceof HookFailure ? [error.code, error.message] : Array(2).fill(error?.code === 'ERR_MODULE_NOT_FOUND' ? 'ENTRY_LOAD' : 'ENTRY_FAILED')
    // Node.js が古いことと、配布物のファイルが無いことは、ランチャーが Node.js の無いことを知らせるのと同じく、セッションの始まりに、直し方を添えて
    // 利用者に知らせる。機能が自分で知らせる場合も、こちらを使う。応答の終わりには、応答のたびに繰り返すことになるので、何も知らせない。
    const broken = open && ['NODE_TOO_OLD', 'ENTRY_LOAD'].includes(code)
    const notice = broken && event === 'SessionStart' ? JSON.stringify({ systemMessage: `[${label}] フックが動いていません（${code}）。${remedyOf(code)}` })
      : broken && event === 'Stop' ? '' : noticeOf(code)
    finish(guard ? 2 : 0, notice, reason(code, said))
  }
  process.on('uncaughtException', fail)
  process.on('unhandledRejection', fail)
  try {
    if (!open && kind !== 'guard') throw new HookFailure('KIND_UNKNOWN')
    if (Number(process.versions.node.split('.')[0]) < minimumNode) throw new HookFailure('NODE_TOO_OLD', process.versions.node)
    setTimeout(() => fail(new HookFailure('TIME_LIMIT')), limitMs)
    const watcher = new Worker(watchdog, { eval: true, workerData: { wait: limitMs + 300, text: reason('TIME_LIMIT') + '\n' } })
    watcher.unref()
    const until = Date.now() + limitMs
    input = await readInput()
    watcher.postMessage(noticeOf('TIME_LIMIT')) // 機能が同期の処理で止まると、ここでは知らせられない
    const result = await handler(input, until)
    if (typeof result === 'string') finish(guard ? allowed : 0, result)
    if (guard && result?.block && typeof result.block === 'string') finish(2, '', result.block)
    if (open && result === undefined) finish(0)
    if (open && result?.skip) finish(0, '', `[${label}] not checked: ${result.skip}`)
    throw new HookFailure('RESULT_INVALID')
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

// ランチャーが絞る前の PATH の項目。除いた項目と空の項目も、元の並びで返す。綴りはシェルのまま（Git Bash では /c/… の形）で、
// Windows では区切りを / にそろえる。ランチャーを通さずに動かすと分からないので、空の項目 1 つになる。
export const originalPath = () => (process.env.LAUNCH_ORIGINAL_PATH ?? '').split('\n').map(item => windows ? item.replaceAll('\\', '/') : item)

// ツールの入力から決まる作業ツリーに合わせて、PATH を絞り直す。外部の命令を呼ぶ前に使う。
// 利用者のホームそのものは、ランチャーと同じく、除く範囲に入れない。
export function narrowPath(directories) {
  const spell = path => (windows ? path.toLowerCase() : path) + (path.endsWith(sep) ? '' : sep)
  let home
  try { home = spell(accountHome()) } catch { /* ホームの無い利用者 */ }
  const ranges = directories.flatMap(repositoryRanges).map(spell).filter(range => range !== home)
  // 開けない場所は、途中の階層なら、範囲の外とみなす。範囲のルートは開けているので、その中なら、もう止まっている。
  const judge = (path, last) => {
    let real
    try { real = realpathSync.native(path) } catch (error) { return !last && ['EPERM', 'EACCES'].includes(error.code) }
    // Windows でドライブから始まらないのは、リンクの先がネットワークの場所の場合
    return !(windows && !/^[A-Za-z]:\\/.test(real)) && !ranges.some(range => spell(real).startsWith(range))
  }
  const known = new Map()
  const outside = (path, last) => {
    const key = `${last} ${path}`
    if (!known.has(key)) known.set(key, judge(path, last))
    return known.get(key)
  }
  const kept = (process.env.PATH ?? '').split(delimiter).filter(item => {
    if (!isAbsolute(item) || (windows && !/^[A-Za-z]:[\\/]/.test(item))) return false
    // 上の階層から順に見て、範囲に入ったところで止まる。範囲の中のリンクがどこを指すかは、リポジトリの側が決められるので、先は使わない。
    const ends = [...item.matchAll(windows ? /[\\/]+/g : /\/+/g)].slice(1).map(found => found.index)
    return ends.every(end => outside(item.slice(0, end), false)) && outside(item, true)
  })
  // 空の PATH は、Linux では作業ディレクトリを探す。残る項目が無ければ、外部の命令の無い、この部品の場所にする。
  process.env.PATH = kept.join(delimiter) || dirname(fileURLToPath(import.meta.url))
  process.env.NoDefaultCurrentDirectoryInExePath = '1'
}
