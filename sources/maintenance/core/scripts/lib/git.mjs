// 案件と、取得した複製の Git への問い合わせ（読むだけ）。どちらも信頼できないものとして扱う。
import { execFileSync } from 'node:child_process'
import { lstatSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { gitEnvironment } from '../_shared/work/repository.mjs'

// Windows は、場所を書かない命令を、作業ディレクトリから先に探す。開いた案件に置かれた git.exe を動かさないよう、それを止め、
// 作業ディレクトリもこのファイルの場所にして、対象は -C で渡す。
process.env.NoDefaultCurrentDirectoryInExePath = '1'
const here = dirname(fileURLToPath(import.meta.url))

// 環境は、作業 ID の手順と同じものを使う。別の作業ツリーや索引を指せる GIT_ の変数を外し、信頼するリポジトリの指定だけを残す。
// 足りないものを、対象の設定が決める取得先へ取りに行かせない。
export const git = (directory, ...args) => execFileSync('git', ['--no-optional-locks', '-C', directory, '-c', 'core.fsmonitor=false', ...args],
  { cwd: here, env: gitEnvironment(), encoding: 'utf8', timeout: 30_000, windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'], maxBuffer: 16 * 1024 * 1024 }).trim()

// path か、その上位で、.git のある最も近い場所。無ければ undefined（Git の管理下にない）。git を起こさずに決めるので、git が無い・
// 所有者が違うなどで git が答えられないことを、Git の外と取り違えない。
export function repositoryAbove(path) {
  for (let dir = path; ; dir = dirname(dir)) {
    if (lstatSync(join(dir, '.git'), { throwIfNoEntry: false })) return dir
    if (dirname(dir) === dir) return undefined
  }
}
