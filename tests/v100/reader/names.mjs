// ツール名の検査（設計書 4.3 節）。名前はサーバーを動かして初めて分かるので、生成器ではなく読込器が見る。
const hosts = [
  { host: 'claude-code', refused: /[^A-Za-z0-9_-]/g, substitute: '_', limit: 128, full: (plugin, server, tool) => `mcp__plugin_${plugin}_${server}__${tool}` },
  { host: 'copilot', refused: /[^A-Za-z0-9_-]/g, substitute: '-', limit: 64, full: (plugin, server, tool) => `${server}-${tool}` },
  { host: 'codex', refused: /[^A-Za-z0-9_]/g, substitute: '_', limit: 128, full: (plugin, server, tool) => `mcp__${server}__${tool}` }
]

// tools は tools/list の結果。問題を { code, host, tools, message } の配列で返す。空なら合格。
// host が all の問題は、MCP の仕様が勧める規則に合わないもの。
export function checkToolNames(tools, { plugin, server }) {
  const problems = []
  const names = tools.map(tool => tool.name)
  for (const name of new Set(names)) {
    if (!/^[A-Za-z0-9_.-]{1,128}$/.test(name)) {
      problems.push({ code: 'tool-name-invalid', host: 'all', tools: [name], message: 'ツール名は 1〜128 文字の英数字と _・-・. にする' })
    }
    if (names.filter(other => other === name).length > 1) {
      problems.push({ code: 'tool-name-duplicate', host: 'all', tools: [name], message: '同じツール名が 2 回以上ある' })
    }
  }
  for (const { host, refused, substitute, limit, full } of hosts) {
    const shown = new Map()
    for (const name of new Set(names)) {
      const visible = full(plugin, server, name).replace(refused, substitute)
      shown.set(visible, [...(shown.get(visible) ?? []), name])
      if (visible.length > limit) {
        problems.push({ code: 'tool-name-too-long', host, tools: [name], message: `${host} での名前が ${visible.length} 文字になり、上限の ${limit} 文字を超える` })
      }
    }
    for (const [visible, sources] of shown) {
      if (sources.length > 1) problems.push({ code: 'tool-name-collision', host, tools: sources, message: `${host} では、どれも ${visible} になる` })
    }
  }
  return problems
}
