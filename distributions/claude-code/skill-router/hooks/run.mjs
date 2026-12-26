// Claude Code のフックの入口。配布物では hooks/run.mjs に置かれ、ランチャーが「run.mjs <種類> <機能 ID>」で起こす。
// ホストの入力を共通処理の入力に直し、結果をホストの形式で返す。どんな失敗でも 0 で終えて通し、何も足さない。
// 理由は標準エラー出力に残す。
import { isAbsolute } from 'node:path'

const feature = process.argv[3]
const load = path => import(new URL('../scripts/' + path, import.meta.url))
// limitMs は、登録した打ち切りの秒数より短くする。索引作りの初回は、依存の導入（最大 4 分）を待つことがある。
const features = {
  'build-index': { load: () => load('hooks/build-index.mjs'), kind: 'lifecycle', event: 'SessionStart', limitMs: 355000 },
  'recommend': { load: () => load('hooks/recommend.mjs'), kind: 'context', event: 'UserPromptSubmit', limitMs: 27000 }
}

// 共通処理に渡すもの。形の違う入力は null。
function requested({ hook_event_name: event, cwd, source, prompt, session_id: session }) {
  const given = event === 'SessionStart' ? typeof source === 'string' && source && { source } : typeof prompt === 'string' && { prompt }
  return typeof cwd === 'string' && isAbsolute(cwd) && given ? { event, cwd, ...given, ...(typeof session === 'string' && session && { session }) } : null
}

try {
  const { HookFailure, serve } = await load('_shared/launch/entry.mjs')
  const { load: part, kind = 'context', event, limitMs = 1000 } = features[feature] ?? {}
  await serve({
    kind, feature, limitMs,
    async handler(input, until) {
      if (!part || input.hook_event_name !== event) return { skip: 'NOT_TARGET' }
      const request = requested(input)
      if (!request) throw new HookFailure('INPUT_INVALID')
      // 保存先は、このプラグインに割り当てられたデータ領域、開いたプロジェクト、設定フォルダの順に決まる（lib/places.mjs）。
      const { CLAUDE_PLUGIN_DATA: data, CLAUDE_CONFIG_DIR: config, CLAUDE_PROJECT_DIR: project } = process.env
      const { run } = await part()
      const result = run({ formatVersion: 1, feature, ...request, until }, { host: 'claude', data, config, project: project && isAbsolute(project) ? project : request.cwd })
      if (result.status === 'ok') return ''
      if (result.status !== 'context') return { skip: result.reasons.map(({ code }) => code).join(' ') }
      return JSON.stringify({ hookSpecificOutput: { hookEventName: event, additionalContext: result.context } })
    }
  })
} catch {
  process.stderr.write(`[${feature}] not checked: ENTRY_LOAD\n`)
  process.exitCode = 0
}
