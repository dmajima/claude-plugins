// Claude Code のフックの入口。配布物では hooks/run.mjs に置かれ、ランチャーが「run.mjs <種類> <機能 ID>」で起こす。
// 文脈の追加なので、どんな失敗でも 0 で終えて通し、何も足さない。理由は標準エラー出力に残す。
import { isAbsolute } from 'node:path'

const feature = process.argv[3]
const load = path => import(new URL('../scripts/' + path, import.meta.url))
// 対象は、セッションを始めたプロジェクト。途中で移った先ではない。
const project = process.env.CLAUDE_PROJECT_DIR

try {
  const { HookFailure, serve } = await load('_shared/launch/entry.mjs')
  await serve({
    kind: 'context', feature, limitMs: 12000,
    async handler({ hook_event_name: event, cwd, source }, until) {
      if (feature !== 'sync-notice' || event !== 'SessionStart') return { skip: 'NOT_TARGET' }
      if (typeof cwd !== 'string' || !isAbsolute(cwd) || typeof source !== 'string' || !source) throw new HookFailure('INPUT_INVALID')
      const { run } = await load('hooks/sync-notice.mjs')
      const result = run({ formatVersion: 1, feature, event, cwd: project && isAbsolute(project) ? project : cwd, source, until })
      if (result.status !== 'context') return { skip: result.reasons.map(({ code }) => code).join(' ') }
      return JSON.stringify({ hookSpecificOutput: { hookEventName: event, additionalContext: result.context } })
    }
  })
} catch {
  process.stderr.write(`[${feature}] not checked: ENTRY_LOAD\n`)
  process.exitCode = 0
}
