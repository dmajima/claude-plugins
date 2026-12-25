// Start Claude Code for one question. The child must not inherit this session's plugins, hooks or project.
import { spawn } from 'node:child_process'
import { dirname, resolve } from 'node:path'

const env = Object.fromEntries(Object.entries(process.env).filter(([key]) => !/^(CLAUDECODE|CLAUDE_CODE_(?!OAUTH|GIT_BASH)|CLAUDE_PLUGIN|CLAUDE_PROJECT|CLAUDE_EFFORT)/.test(key)))
const common = ['-p', '--setting-sources', 'project', '--strict-mcp-config', '--no-session-persistence', '--output-format', 'stream-json', '--verbose']

// The host reads the instructions of every folder above the project. On Windows the temporary folder lies below the home of the user, so without this their own rules would be measured as well.
export function instructionsAbove(root) {
  const found = []
  for (let dir = dirname(resolve(root)), last; dir !== last; last = dir, dir = dirname(dir)) for (const name of ['CLAUDE.md', 'CLAUDE.local.md', 'AGENTS.md', '.claude/CLAUDE.md', '.claude/rules/**']) found.push(dir.replaceAll('\\', '/').replace(/\/$/, '') + '/' + name)
  return found
}

export function ask(root, prompt, args, extra = {}) {
  const child = spawn('claude', [...common, '--settings', JSON.stringify({ claudeMdExcludes: instructionsAbove(root) }), ...args], { cwd: root, env: { ...env, ...extra }, windowsHide: true, stdio: ['pipe', 'pipe', 'pipe'] })
  child.stdin.end(prompt)
  return child
}
