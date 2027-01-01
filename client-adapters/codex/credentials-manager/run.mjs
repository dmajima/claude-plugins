// Codex のフックの入口。配布物では com.openai/hooks/run.mjs に置かれ、ランチャーが「run.mjs <種類> <機能 ID>」で起こす。
// ホストの入力を共通処理の入力に直し、結果をホストの形式で返す。判定と文面は scripts/hooks/ にある。
// 3 つとも知らせるだけで、どんな失敗でも 0 で終えて通す。道具の前の検出（助言）では、調べられなかったことも、モデルに知らせる。
import { isAbsolute } from 'node:path'

const [kind, feature] = process.argv.slice(2)
// 機能ごとの、共通処理の読み込みと、自分で終える上限（ミリ秒）。上限は、hooks.json の打ち切りの秒数より短くする。
// Windows では、起動だけで数秒かかることがあるので、その分を空けておく。打ち切られると、調べられなかったことも知らせられない。
const features = {
  'start-notice': { load: () => import('../../scripts/hooks/start-notice.mjs'), limitMs: 5000 },
  'prompt-check': { load: () => import('../../scripts/hooks/prompt-check.mjs'), limitMs: 5000 },
  'tool-check': { load: () => import('../../scripts/hooks/tool-check.mjs'), limitMs: 5000 }
}
// 機能ごとのイベントと、ホストの入力から取り出す項目。足りないか、形が違えば、取り出さない。利用者の入力は、空のことがある。
const filled = value => typeof value === 'string' && value !== ''
const events = {
  'start-notice': ['SessionStart', ({ source }) => filled(source) && { source }],
  'prompt-check': ['UserPromptSubmit', ({ prompt }) => typeof prompt === 'string' && { prompt }],
  'tool-check': ['PreToolUse', ({ tool_name: tool, tool_input: input }) => filled(tool) && input !== undefined && { tool, input }]
}
const [event, pick] = events[feature] ?? []

// どの知らせも、モデルに届ける。continue と suppressOutput は付けない。付けると、道具の前の知らせが届かない。
const notify = text => JSON.stringify({ hookSpecificOutput: { hookEventName: event, additionalContext: text } })
const failed = code => kind === 'advice' && event ? notify(`[credentials-manager:${feature}] 未検査（${code}）`) : ''

try {
  const { HookFailure, serve } = await import('../../scripts/_shared/launch/entry.mjs')
  const { load, limitMs = 7000 } = features[feature] ?? {}
  await serve({
    kind, feature, limitMs, failed,
    async handler(given, until) {
      if (!event || given.hook_event_name !== event) return { skip: 'NOT_TARGET' }
      const own = pick(given)
      if (!own || !filled(given.cwd) || !isAbsolute(given.cwd)) throw new HookFailure('INPUT_INVALID')
      const request = { formatVersion: 1, feature, event, cwd: given.cwd, ...own, until }
      const { run, message } = await load()
      const result = await run(request)
      const codes = result.reasons.map(({ code }) => code).join(' ')
      if (result.status === 'context') return notify(result.context)
      if (kind === 'advice' && ['finding', 'error'].includes(result.status)) return notify(message(result, request))
      return result.status === 'ok' || codes === 'NOT_FOUND' ? '' : { skip: codes }
    }
  })
} catch {
  // 使う部品を読み込めない。助言は自分でモデルに知らせる。ほかは、ランチャーが、理由を添えて 0 で終える。
  const text = failed('ENTRY_LOAD')
  if (text) {
    process.stderr.write(`[${process.env.LAUNCH_LABEL ?? feature}] not checked: ENTRY_LOAD\n`)
    process.stdout.write(text)
  }
  process.exitCode = text ? 0 : 91
}
