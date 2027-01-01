// Codex のフックの入口。配布物では com.openai/hooks/run.mjs に置かれ、ランチャーが「run.mjs <種類> <機能 ID>」で起こす。
// ホストの入力を共通処理の入力に直し、結果をホストの形式で返す。
// 3 つとも助言なので、どんな失敗でも 0 で終えて通す（部品を読み込めない応答の終わりだけは 91 で終え、ランチャーが 0 に直す）。調べられなかった
// ことは、同じ宛先に知らせる。
const feature = process.argv[3]
const event = feature === 'stop-check' ? 'Stop' : ['edit-advice', 'commit-check'].includes(feature) ? 'PreToolUse' : null
const load = path => import(new URL('../../scripts/' + path, import.meta.url))

// 応答の終わりは利用者に、ほかはモデルに知らせる。知らない機能 ID では、何も出さない。
const notify = text => event === null ? '' : JSON.stringify(event === 'Stop' ? { systemMessage: text }
  : { hookSpecificOutput: { hookEventName: event, additionalContext: text } })
// 入口の段階の失敗。部品を読み込めないときも知らせるので、文はここに書く。
const unchecked = code => notify(`[extension-toolkit:${feature}] 未検査（${code}）`)

// apply_patch の見出し。追加・更新・削除と、移動の先。本文の行は + か - か空白で始まるので、当たらない。
const heading = /^\*\*\* (?:(?:Add|Update|Delete) File|Move to): (.+)$/s
const edited = patch => typeof patch === 'string' ? patch.split('\n').flatMap(line => heading.exec(line)?.[1].trimEnd() || []) : [patch]

// 共通処理に渡すもの。対象でないイベントか道具なら null。形の違う入力は、そのまま渡して共通処理に断らせる。
function requested({ hook_event_name: name, cwd, tool_name: tool, tool_input: given }) {
  if (event === null || name !== event) return null
  if (event === 'Stop') return { cwd }
  // Windows の命令は、PowerShell の書き方として読む。
  if (feature === 'commit-check') return tool === 'Bash' ? { cwd, command: given?.command, powershell: process.platform === 'win32' } : null
  const paths = tool === 'apply_patch' ? edited(given?.command) : []
  return paths.length ? { cwd, paths } : null
}

try {
  const { serve } = await load('_shared/launch/entry.mjs')
  await serve({
    kind: 'advice', feature, limitMs: 12000, failed: unchecked,
    async handler(input, until) {
      const request = requested(input)
      if (!request) return { skip: 'NOT_TARGET' }
      const { adviseHook } = await load('hooks/advice.mjs')
      const { forModel, forUser } = await load('hooks/messages.mjs')
      const result = adviseHook({ feature, ...request, until })
      if (result.status === 'ok') return ''
      if (result.status === 'skipped') return { skip: result.reasons.map(({ code }) => code).join(' ') }
      return notify(event === 'Stop' ? forUser(result) : forModel(result))
    }
  })
} catch {
  // 使う部品を読み込めない。応答の終わりでは、ランチャーが、直し方を添えて利用者に知らせる。ほかは、モデルに知らせて通す。
  if (event !== 'PreToolUse') process.exitCode = 91
  else {
    process.stderr.write(`[${process.env.LAUNCH_LABEL ?? feature}] not checked: ENTRY_LOAD\n`)
    process.stdout.write(unchecked('ENTRY_LOAD'))
  }
}
