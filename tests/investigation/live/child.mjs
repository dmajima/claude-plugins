// Start Claude Code for one question. The child must not inherit this session's plugins, hooks or project.
import { spawn } from 'node:child_process'

const env = Object.fromEntries(Object.entries(process.env).filter(([key]) => !/^(CLAUDECODE|CLAUDE_CODE_(?!OAUTH|GIT_BASH)|CLAUDE_PLUGIN|CLAUDE_PROJECT|CLAUDE_EFFORT)/.test(key)))
const common = ['-p', '--setting-sources', 'project', '--strict-mcp-config', '--no-session-persistence', '--output-format', 'stream-json', '--verbose']

export function ask(root, prompt, args, extra = {}) {
  const child = spawn('claude', [...common, ...args], { cwd: root, env: { ...env, ...extra }, windowsHide: true, stdio: ['pipe', 'pipe', 'pipe'] })
  child.stdin.end(prompt)
  return child
}
