// 案件と、取得した複製の Git への問い合わせ（読むだけ）。どちらも信頼できないものとして扱う。
import { execFileSync } from 'node:child_process'
import { dirname } from 'node:path'
import { fileURLToPath } from 'node:url'

// Windows は、場所を書かない命令を、作業ディレクトリから先に探す。開いた案件に置かれた git.exe を動かさないよう、それを止め、
// 作業ディレクトリもこのファイルの場所にして、対象は -C で渡す。
process.env.NoDefaultCurrentDirectoryInExePath = '1'
const here = dirname(fileURLToPath(import.meta.url))
// GIT_ で始まる変数は、別の作業ツリーや索引を指せるので外す。足りないものを、対象の設定が決める取得先へ取りに行かせない。
const environment = Object.fromEntries(Object.entries(process.env).filter(([name]) => !/^GIT_/i.test(name)))
Object.assign(environment, { GIT_ALLOW_PROTOCOL: 'none', GIT_NO_LAZY_FETCH: '1', GIT_TERMINAL_PROMPT: '0' })

export const git = (directory, ...args) => execFileSync('git', ['--no-optional-locks', '-C', directory, '-c', 'core.fsmonitor=false', ...args],
  { cwd: here, env: environment, encoding: 'utf8', timeout: 30_000, windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'], maxBuffer: 16 * 1024 * 1024 }).trim()

// 除外の設定に入っているか。答えを得られなければ、例外になる。
export function isIgnored(root, path) {
  try { git(root, 'check-ignore', '--no-index', '-q', '--', path) } catch (error) {
    if (error.status === 1) return false
    throw error
  }
  return true
}
