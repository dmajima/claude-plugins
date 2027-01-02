// 診断の記録にある python を確かめて、guard.py を起こす。
import { spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { accessSync, constants, readFileSync, statSync } from 'node:fs'
import { constants as system } from 'node:os'
import { dirname, isAbsolute } from 'node:path'
import { fileURLToPath } from 'node:url'
import { fromBytes } from './lexical.mjs'
import { windows } from './places.mjs'
import { fields, PLUGIN } from './records.mjs'

const script = fileURLToPath(new URL('guard.py', import.meta.url))
// guard.py を起こせない理由。起こせるなら undefined。空のファイルと、文の切れ目で途切れたファイルは、何も判定せずに 0 で終わるので、終わりの行まで
// あることを確かめてから起こす。
export function scriptFlaw() {
  try { return readFileSync(script, 'latin1').trimEnd().endsWith('sys.exit(main())') ? undefined : '判定のスクリプト（guard.py）が空か、途中で切れています' } catch { return '判定のスクリプト（guard.py）が見つかりません' }
}

// 記録（text）の python が実行できるファイルで、pyvenv.cfg の SHA-256 が記録と同じなら、その絶対パス。ほかは undefined。
export function pythonOf(text) {
  const [python, config] = [fields.python(text), fields.config(text)].map(path => fromBytes(path ?? ''))
  try {
    if (!isAbsolute(python) || !statSync(python).isFile() || !statSync(config).isFile()) return undefined
    if (!windows) accessSync(python, constants.X_OK)
    return createHash('sha256').update(readFileSync(config)).digest('hex') === fields.digest(text) ? python : undefined
  } catch { return undefined }
}

// python と、python が読む部品の動作を変える変数。bb.sh が外すものと同じ集合。
const unwanted = /^(?:SSL_CERT_.*|BASH_ENV|ENV|LD_.*|DYLD_.*|GIT_.*|.*_PROXY|LAUNCH_.*)$/i
// guard.py の書く行の頭。ほかの行（python 自身の失敗の表示。端末の場所を含む）は、モデルに返さない。
const heads = [`${PLUGIN}: `, '呼び直す形（モデル向け）: ', '送信を止めたいときだけ、', '新しいセッションで作業してください']
const reserve = 3 // guard.py の予算が、締め切りの残りより短い秒数（guard.py の BUDGET_MARGIN_S）
const closing = 3 // 入口の締め切りまでに、理由を残して終えるための秒数
const longest = 19 // guard.py を待つ秒数の上限。端末の時計が戻っても、ホストの打ち切り（30 秒）より先に終える
// 入口の締め切りまでの残り（ミリ秒）から、guard.py を待つ秒数を決める。reserve 以下なら、起こさない。
export const waitFor = left => Math.min(longest, Math.floor(left / 1000) - closing)

// guard.py を起こし、{ status, lines } を返す。締め切り（入口の until より前）に届いたら、止めて { late: true } を返す。
// 作業ディレクトリは、開いたプロジェクトでなく、この部品の場所にする。
export function runGuard(python, { phase, session, flags, raw, root, home, until }) {
  for (const name of Object.keys(process.env)) if (unwanted.test(name)) delete process.env[name]
  // guard.py は、ホームとプラグインの場所を環境変数から求める。確かめた値だけを渡す。
  process.env.HOME = process.env.USERPROFILE = home
  process.env.CLAUDE_PLUGIN_ROOT = root ?? ''
  const remain = waitFor(until - Date.now())
  if (remain <= reserve) return { late: true }
  const { status, signal, error, stderr } = spawnSync(python, ['-I', '-B', script, '--phase', phase, '--sid', session, '--env-flags', flags, '--remain', String(remain)],
    { input: raw, stdio: ['pipe', 'ignore', 'pipe'], cwd: dirname(script), timeout: remain * 1000, killSignal: 'SIGKILL', windowsHide: true })
  if (error?.code === 'ETIMEDOUT') return { late: true }
  const lines = (stderr ?? '').toString().split(/\r?\n/).filter(line => heads.some(head => line.startsWith(head)))
  return { status: status ?? (signal ? 128 + system.signals[signal] : 126), lines }
}
