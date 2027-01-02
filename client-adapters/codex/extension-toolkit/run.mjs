// Codex のフックの入口。配布物では com.openai/hooks/run.mjs に置かれ、ランチャーが「run.mjs <種類> <機能 ID>」で起こす。
// ホストの入力を共通処理の入力に直し、結果をホストの形式で返す。
// 3 つの通知（助言）と、始まりの確かめ（開始と終了）。どんな失敗でも 0 で終えて通す（部品を読み込めないとき、始まりと応答の終わりでは 91 で
// 終え、ランチャーが 0 に直す）。調べられなかったことは、同じ宛先に知らせる。
// 始まりの確かめは、通知を動かせることだけを見る。動かせないこと（Node.js が無い・古い、ファイルが無い）は、ランチャーか入口の部品が、始まりに
// だけ、直し方を添えて利用者に知らせる。
const feature = process.argv[3]
const events = new Map([['start-check', 'SessionStart'], ['edit-advice', 'PreToolUse'], ['commit-check', 'PreToolUse'], ['stop-check', 'Stop']])
const event = events.get(feature) ?? null
const load = path => import(new URL('../../scripts/' + path, import.meta.url))

// 応答の終わりは利用者に、編集と commit の前はモデルに知らせる。始まりの確かめと、知らない機能 ID では、何も出さない。
const notify = text => event === 'Stop' ? JSON.stringify({ systemMessage: text })
  : event === 'PreToolUse' ? JSON.stringify({ hookSpecificOutput: { hookEventName: event, additionalContext: text } }) : ''
// 入口の段階の失敗。部品を読み込めないときも知らせるので、文はここに書く。
const unchecked = code => notify(`[extension-toolkit:${feature}] 未検査（${code}）`)

// apply_patch の見出し。追加・更新・削除と、移動の先。本文の行は + か - か空白で始まるので、当たらない。
const heading = /^\*\*\* (?:(?:Add|Update|Delete) File|Move to): (.+)$/s
const edited = patch => typeof patch === 'string' ? patch.split('\n').flatMap(line => heading.exec(line)?.[1].trimEnd() || []) : [patch]

// 共通処理に渡すもの。対象でないイベントか道具なら null。形の違う入力は、そのまま渡して共通処理に断らせる。
function requested({ hook_event_name: name, cwd, tool_name: tool, tool_input: given }) {
  if (event === null || name !== event) return null
  if (event !== 'PreToolUse') return { cwd }
  // Windows の命令は、PowerShell の書き方として読む。
  if (feature === 'commit-check') return tool === 'Bash' ? { cwd, command: given?.command, powershell: process.platform === 'win32' } : null
  const paths = tool === 'apply_patch' ? edited(given?.command) : []
  return paths.length ? { cwd, paths } : null
}

// 通知の処理。ファイルが無いか、空か、途中で切れていれば（更新の中断など）、配布物が壊れているものとして断る。
async function processing(HookFailure) {
  let parts
  try { parts = { ...await load('hooks/advice.mjs'), ...await load('hooks/messages.mjs') } } catch { /* 下で断る */ }
  if (['adviseHook', 'forModel', 'forUser'].some(name => typeof parts?.[name] !== 'function')) throw new HookFailure('ENTRY_LOAD')
  return parts
}

try {
  const { HookFailure, serve } = await load('_shared/launch/entry.mjs')
  await serve({
    kind: event === 'SessionStart' ? 'lifecycle' : 'advice', feature, limitMs: 12000, failed: unchecked,
    async handler(input, until) {
      const request = requested(input)
      if (!request) return { skip: 'NOT_TARGET' }
      const { adviseHook, forModel, forUser } = await processing(HookFailure)
      if (event === 'SessionStart') return '' // 通知の処理を読み込めた
      const result = adviseHook({ feature, ...request, until })
      if (result.status === 'ok') return ''
      if (result.status === 'skipped') return { skip: result.reasons.map(({ code }) => code).join(' ') }
      return notify(event === 'Stop' ? forUser(result) : forModel(result))
    }
  })
} catch {
  // 使う部品を読み込めない。始まりでは、ランチャーが、直し方を添えて利用者に知らせる。編集と commit の前は、モデルに知らせて通す。
  if (event !== 'PreToolUse') process.exitCode = 91
  else {
    process.stderr.write(`[${process.env.LAUNCH_LABEL ?? feature}] not checked: ENTRY_LOAD\n`)
    process.stdout.write(unchecked('ENTRY_LOAD'))
  }
}
