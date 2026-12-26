// 対象の作業ツリーを 1 つに決める。根拠は、フックの入力の作業ディレクトリと、ツールの入力のパスだけ。
// 決められないときは推測せず、理由コードつきで失敗する。
import { realpathSync, statSync } from 'node:fs'
import { basename, dirname, isAbsolute, join, relative, resolve, sep } from 'node:path'
import { HookFailure, narrowPath, repositoryRanges } from '../_shared/launch/entry.mjs'
import { gitAt } from './git.mjs'

const windows = process.platform === 'win32'
const pathLimit = 4096

// 絶対の綴りに直す。相対は base を基準にする。Windows では、区切りの / と \ を同じに扱う。
// ネットワークの場所（\\server\share など）は、開くだけで認証の情報が相手へ渡り得るので、触る前に断る。
function absolute(path, base) {
  if (typeof path !== 'string' || !path || path.includes('\0')) throw new HookFailure('INPUT_INVALID')
  const full = isAbsolute(path) ? path : base && join(base, path)
  if (!full) throw new HookFailure('INPUT_INVALID')
  if (path.length > pathLimit || (windows && !/^[A-Za-z]:[\\/]/.test(full))) throw new HookFailure('PATH_UNSUPPORTED')
  return resolve(full)
}

// 存在する一番近い親までたどり、リンクと別名を実際の綴りに直す。まだ無いファイルは、その親の下にあるものとする。
function locate(path) {
  const rest = []
  for (let current = path; ; current = dirname(current)) {
    let real
    try { real = realpathSync.native(current) } catch {
      if (dirname(current) === current) throw new HookFailure('WORKTREE_MISSING')
      rest.unshift(basename(current))
      continue
    }
    if (windows && !/^[A-Za-z]:\\/.test(real)) throw new HookFailure('PATH_UNSUPPORTED')
    return { path: join(real, ...rest), folder: statSync(real).isDirectory() ? real : dirname(real) }
  }
}

// 編集するパスがあればその場所から、無ければ作業ディレクトリから決める。返す paths は、ルートからの / 区切りの相対。
export function findWorktree(cwd, paths, until) {
  const base = absolute(cwd)
  const places = (paths.length ? [...new Set(paths)] : [base]).map(path => {
    if (Date.now() >= until) throw new HookFailure('TIME_LIMIT')
    return locate(absolute(path, base))
  })
  const folders = [...new Set(places.map(({ folder }) => folder))]
  // .git を持つ一番近い親。Git の外なら、git を起こさずに終わる。
  const holders = new Set(folders.map(folder => repositoryRanges(folder)[1]))
  if (holders.has(undefined)) throw new HookFailure(holders.size > 1 ? 'PATH_OUTSIDE' : 'WORKTREE_MISSING')

  // 最初の git より前に、全ての場所のリポジトリを PATH から除く。
  narrowPath([base, ...folders])
  const roots = new Set([...holders].map(holder => gitAt(holder, until).top()))
  if (roots.has(null)) throw new HookFailure(roots.size > 1 ? 'PATH_OUTSIDE' : 'WORKTREE_MISSING')
  if (roots.size > 1) throw new HookFailure('WORKTREE_AMBIGUOUS')

  const worktree = realpathSync.native([...roots][0])
  const inner = places.map(({ path }) => relative(worktree, path))
  if (inner.some(path => path === '..' || path.startsWith('..' + sep) || isAbsolute(path))) throw new HookFailure('PATH_OUTSIDE')
  return { worktree, paths: paths.length ? [...new Set(inner.map(path => path.split(sep).join('/')))] : [] }
}

// cd で移った先のディレクトリ。moves の null は、行き先を読み取れない移動。
export function follow(cwd, moves) {
  let directory = absolute(cwd)
  for (const move of moves) {
    if (move === null) throw new HookFailure('DIRECTORY_UNKNOWN')
    directory = absolute(move, directory)
    if (!statSync(directory, { throwIfNoEntry: false })?.isDirectory()) throw new HookFailure('DIRECTORY_UNKNOWN')
  }
  return directory
}
