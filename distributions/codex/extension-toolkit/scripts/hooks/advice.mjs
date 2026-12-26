// 3 つの助言の共通の入口。ホストの入口（run.mjs）と、手動検査と CI の入口（cli.mjs）が、ここを通して同じ処理を呼ぶ。
// どちらも、どんな失敗も例外にせず、結果の形で返す。
//
// 処理へ渡す入力は { formatVersion: 1, feature, worktree, paths, compare, base, until }。compare と base は、無くてもよい。
// 入力と結果の形は、native/schemas/toolkit/ の hook-input と hook-result の advice。
import { realpathSync } from 'node:fs'
import { join, posix } from 'node:path'
import { HookFailure } from '../_shared/launch/entry.mjs'
import { findCommit } from './commit-command.mjs'
import { editAdvice } from './edit-advice.mjs'
import { isFile, isFolder } from './paths.mjs'
import { result } from './result.mjs'
import { versionCheck } from './version-check.mjs'
import { findWorktree, follow } from './worktree.mjs'

// 機能 ID ごとの処理と、比べ方の既定。
const features = {
  'edit-advice': { check: editAdvice },
  'commit-check': { check: versionCheck, compare: 'index' },
  'stop-check': { check: versionCheck, compare: 'stop' }
}
const comparisons = ['worktree', 'index', 'include', 'all', 'stop']

function attempt(feature, work) {
  const known = typeof feature === 'string' && Object.hasOwn(features, feature) ? feature : null
  try {
    if (!known) throw new HookFailure('INPUT_INVALID')
    return result(known, work(features[known]))
  } catch (error) {
    return result(known, [{ code: error instanceof HookFailure ? error.code : 'CHECK_FAILED' }])
  }
}

// ルートからの / 区切りの相対に限る。
const isRelative = path => typeof path === 'string' && !/^\/|[\\\0]|^[A-Za-z]:|(?:^|\/)\.\.(?:\/|$)/.test(path)

// Schema と同じ条件。Schema は読まずに、ここで直接見る。worktree は、作業ツリーを決めるところで見る。
const isSound = ({ formatVersion, feature, worktree, paths, compare, base, until, ...rest }) => formatVersion === 1 &&
  Array.isArray(paths) && paths.every(isRelative) && (compare === undefined || comparisons.includes(compare)) &&
  (base === undefined || (typeof base === 'string' && /^[0-9a-f]{40}$/.test(base))) &&
  Number.isSafeInteger(until) && until >= 0 && !Object.keys(rest).length

// その綴りのとおりの場所があるか。Windows では、大小文字の違う綴りでも開けるが、変更の一覧には当たらない。
const exists = (root, path) => !path || ((isFile(root, path) || isFolder(root, path)) && realpathSync.native(join(root, path)) === join(root, path))

// 内部の入力の形のものを調べる。until は、Date.now() と同じ数え方の締め切り。
export function advise(input) {
  return attempt(input?.feature, ({ check, compare }) => {
    if (!isSound(input)) throw new HookFailure('INPUT_INVALID')
    const { worktree } = findWorktree(input.worktree, [], input.until)
    // ルートそのものは '' にする。
    const paths = input.paths.map(path => posix.normalize(path).replace(/^\.$|\/$/, ''))
    // 版の照合で、無い場所を指していたら、確かめたことにしない。
    if (compare && !paths.every(path => exists(worktree, path))) return [{ code: 'NOT_TARGET' }]
    return check({ ...input, worktree, paths, compare: input.compare ?? compare })
  })
}

// フックの入力から取り出したものを、内部の入力に直す。編集なら paths、シェルなら command（PowerShell の書き方なら powershell も）を渡す。
// commit でない命令なら null。
export function toInput({ feature, cwd, paths = [], command, powershell = false, until }) {
  const { compare } = features[feature]
  const common = { formatVersion: 1, feature, until }
  if (feature !== 'commit-check') return { ...common, ...(compare && { compare }), ...findWorktree(cwd, paths, until) }
  if (typeof command !== 'string') throw new HookFailure('INPUT_INVALID')
  const commit = findCommit(command, powershell)
  return commit && { ...common, compare: commit.compare, ...findWorktree(follow(cwd, commit.moves), commit.paths, until) }
}

export function adviseHook(given) {
  return attempt(given.feature, ({ check }) => {
    const input = toInput(given)
    return input ? check(input) : [{ code: 'NOT_COMMIT' }]
  })
}
