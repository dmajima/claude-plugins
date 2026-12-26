// Claude Code のフックの入口。ホストの入力を共通処理の入力に直し、結果をホストの形式で返す。どんな失敗でも通す。
import { appendFileSync, statSync } from 'node:fs'
import { dirname, isAbsolute, join, relative, resolve, sep } from 'node:path'

const [kind = 'advice', feature = 'edit-advice'] = process.argv.slice(2)

// 編集するパス。渡し方は道具で違う。ほかの道具の入力から対象を決めるときは、ここに足す。
function edited({ tool_name: tool, tool_input: given }) {
  if (['Edit', 'Write'].includes(tool)) return [given?.file_path]
  if (tool === 'NotebookEdit') return [given?.notebook_path]
  if (tool !== 'apply_patch') return []
  const heading = /^\*\*\* (?:(?:Add|Update|Delete) File|Move to): (.+)$/s
  return typeof given?.command === 'string' ? given.command.split('\n').flatMap(line => heading.exec(line)?.[1].trimEnd() || []) : [undefined]
}

// 助言の対象。編集するパスの場所から、無ければ cwd から、作業ツリーを 1 つに決める。決められなければ { skip: 理由 } を返す。
function targetOf(cwd, paths, { HookFailure, repositoryRanges }) {
  if (![cwd, ...paths].every(path => typeof path === 'string' && path && !path.includes('\0')) || !isAbsolute(cwd)) throw new HookFailure('INPUT_INVALID')
  const places = (paths.length ? paths : ['.']).map(path => resolve(cwd, path))
  // ネットワークの場所は、開くだけで認証の情報が相手へ渡り得る。触る前に断る。
  if (process.platform === 'win32' && !places.every(place => /^[A-Za-z]:\\/.test(place))) return { skip: 'PATH_UNSUPPORTED' }
  const found = places.map(place => {
    let folder = place // まだ無いファイルは、ある場所まで上がって見る
    while (dirname(folder) !== folder && !statSync(folder, { throwIfNoEntry: false })?.isDirectory()) folder = dirname(folder)
    const [real, root] = repositoryRanges(folder)
    return { root, path: root && relative(root, join(real, relative(folder, place))).split(sep).join('/') }
  })
  const roots = new Set(found.map(({ root }) => root))
  if (roots.has(undefined)) return { skip: roots.size > 1 ? 'PATH_OUTSIDE' : 'WORKTREE_MISSING' }
  if (roots.size > 1) return { skip: 'WORKTREE_AMBIGUOUS' }
  return { worktree: found[0].root, paths: paths.length ? [...new Set(found.map(({ path }) => path))] : [] }
}

const notify = text => JSON.stringify({ hookSpecificOutput: { hookEventName: 'PreToolUse', additionalContext: text } })

try {
  const parts = await import('../scripts/_shared/launch/entry.mjs')
  await parts.serve({
    kind, feature, limitMs: 12000,
    failed: code => notify(`[example:${feature}] 未検査（${code}）`),
    handler: async (input, until) => {
      // 試験が、イベントごとの実行回数を数えるための記録。導入単位のデータ領域に置く。
      const data = process.env.CLAUDE_PLUGIN_DATA
      if (data) appendFileSync(data + '/calls.jsonl', JSON.stringify({ event: input.hook_event_name, feature }) + '\n')
      const target = targetOf(input.cwd, edited(input), parts)
      if (target.skip) return { skip: target.skip }
      const { run, message } = await import('../scripts/hooks/edit-advice.mjs')
      const result = run({ formatVersion: 1, feature, ...target, until })
      if (result.status === 'skipped') return { skip: result.reasons.map(({ code }) => code).join(' ') }
      return result.status === 'ok' ? '' : notify(message(result))
    }
  })
} catch {
  process.stderr.write(`[${feature}] not checked: ENTRY_LOAD\n`)
  process.exit(0)
}
