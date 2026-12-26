// 3 つの助言の共通の入口。ホストの入口（run.mjs）と、手動検査と CI の入口（cli.mjs）が、ここを通して同じ処理を呼ぶ。
// どちらも、どんな失敗も例外にせず、結果の形で返す。
import { posix } from 'node:path'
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
const comparisons = ['worktree', 'index', 'all', 'stop']

function attempt(feature, work) {
  const known = typeof feature === 'string' && Object.hasOwn(features, feature) ? feature : null
  try {
    if (!known) throw new HookFailure('INPUT_INVALID')
    return result(known, work(features[known]))
  } catch (error) {
    return result(known, [{ code: error instanceof HookFailure ? error.code : 'CHECK_FAILED' }])
  }
}

// ルートからの / 区切りの相対に限る。ルートそのものは '' にする。
function relative(path) {
  if (typeof path !== 'string' || /^\/|\\|^[A-Za-z]:|(?:^|\/)\.\.(?:\/|$)/.test(path)) throw new HookFailure('INPUT_INVALID')
  return posix.normalize(path).replace(/^\.$|\/$/, '')
}

// 内部の入力 { formatVersion: 1, feature, worktree, paths, compare, until } を調べる。
// until は、Date.now() と同じ数え方の締め切り。
export function advise(input) {
  return attempt(input?.feature, ({ check, compare: usual }) => {
    const { formatVersion, feature, compare = usual, until } = input
    if (formatVersion !== 1 || !Number.isSafeInteger(until) || !Array.isArray(input.paths ?? []) ||
        (usual && !comparisons.includes(compare))) throw new HookFailure('INPUT_INVALID')
    const { worktree } = findWorktree(input.worktree, [], until)
    const paths = (input.paths ?? []).map(relative)
    // 版の照合で、無い場所を指していたら、確かめたことにしない。
    if (usual && !paths.every(path => !path || isFile(worktree, path) || isFolder(worktree, path))) return [{ code: 'NOT_TARGET' }]
    return check({ feature, worktree, paths, compare, until })
  })
}

// フックの入力から取り出したものを調べる。編集なら paths、シェルなら command（PowerShell の書き方なら powershell も）を渡す。
export function adviseHook({ feature, cwd, paths = [], command, powershell = false, until }) {
  return attempt(feature, ({ check, compare }) => {
    if (feature !== 'commit-check') return check({ feature, ...findWorktree(cwd, paths, until), compare, until })
    if (typeof command !== 'string') throw new HookFailure('INPUT_INVALID')
    const commit = findCommit(command, powershell)
    if (!commit) return [{ code: 'NOT_COMMIT' }]
    return check({ feature, ...findWorktree(follow(cwd, commit.moves), commit.paths, until), compare: commit.compare, until })
  })
}
