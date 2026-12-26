// Claude Code のフックの入口。どんな失敗でも通す。
const [kind = 'advice', feature = 'edit-advice'] = process.argv.slice(2)

try {
  const { appendFileSync } = await import('node:fs')
  const { serve } = await import('../scripts/_shared/launch/entry.mjs')
  const { advise, message } = await import('../scripts/hooks/edit-advice.mjs')
  await serve({
    kind, feature, limitMs: 12000,
    handler: input => {
      // 試験が、イベントごとの実行回数を数えるための記録。導入単位のデータ領域に置く。
      const data = process.env.CLAUDE_PLUGIN_DATA
      if (data) appendFileSync(data + '/calls.jsonl', JSON.stringify({ event: input.hook_event_name, feature }) + '\n')
      const result = advise({ paths: [input.tool_input?.file_path ?? input.tool_input?.notebook_path].filter(Boolean) })
      if (result.status !== 'finding') return ''
      return JSON.stringify({ hookSpecificOutput: { hookEventName: 'PreToolUse', additionalContext: message(result) } })
    }
  })
} catch (error) {
  process.stderr.write(`[${feature}] not checked: ENTRY_LOAD\n`)
  process.exit(0)
}
