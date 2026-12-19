// List every entry and guard the boundary between operations and distribution.
import assert from 'node:assert/strict'
import { existsSync, readFileSync, readdirSync } from 'node:fs'
import { join } from 'node:path'
import { repo } from '../wave0/sandbox.mjs'
import { selected } from '../native/selection.mjs'

const read = p => readFileSync(join(repo, p), 'utf8')
const names = h => JSON.parse(read(h + '/marketplace.json')).plugins.map(p => p.name).sort()
const packages = names('.agents/plugins')
assert.deepEqual(packages, names('.claude-plugin'))
let total = 0
let count = 0
let hookCount = 0
let roles = 0
const mapped = [...read('.agent/references/commands.md').matchAll(/^\| `\/([\w-]+):([\w-]+)` \| `\$([\w-]+):([\w-]+)(?: [^`]+)?` \|$/gm)]
const allCommands = []
for (const name of packages) {
  const base = 'plugins/' + name
  const claude = JSON.parse(read(base + '/.claude-plugin/plugin.json'))
  const codex = JSON.parse(read(base + '/.codex-plugin/plugin.json'))
  const shared = selected(name, codex)
  const only = []
  for (const dir of readdirSync(join(repo, base, 'skills'), { withFileTypes: true })) {
    if (!dir.isDirectory()) continue
    const path = base + '/skills/' + dir.name + '/SKILL.md'
    const content = read(path)
    const header = /^---\r?\n([\s\S]+?)\r?\n---\r?\n/.exec(content)?.[1]
    assert.equal(header?.match(/^name: +(\S+)/m)?.[1], dir.name, path)
    assert.doesNotMatch(content, /\.claude[\\/]\.local[\\/]work\b/, path)
    assert.doesNotMatch(content, /source-command-|migrated-command-skills|Codex カタログの(公開)?対象は.*のみ/, path)
    if (shared.includes(name + ':' + dir.name)) count++
    else only.push(dir.name)
    total++
  }
  assert.deepEqual(only, [], name)
  const folder = join(repo, base, claude.commands || 'commands')
  const commands = existsSync(folder) ? readdirSync(folder).filter(file => file.endsWith('.md')) : []
  const agentDir = join(repo, base, 'agents')
  if (existsSync(agentDir)) roles += readdirSync(agentDir).filter(file => file.endsWith('.md')).length
  for (const cmd of commands) allCommands.push(name + ':' + cmd.slice(0, -3))
  for (const [, from, cmd, to, skill] of mapped.filter(row => row[1] === name)) {
    assert.equal(from, to, cmd)
    assert.ok(shared.includes(to + ':' + skill), cmd)
  }
  const signature = m => {
    if (!m.hooks) return []
    const { hooks } = JSON.parse(read(join(base, m.hooks)))
    return Object.entries(hooks).flatMap(([event, groups]) =>
      groups.flatMap(g => g.hooks.map(() => event))).sort()
  }
  const events = signature(codex)
  assert.deepEqual(events, signature(claude), name)
  hookCount += events.length
  console.log(JSON.stringify({ name, shared, commands: commands.sort(), events }))
  assert.ok(!existsSync(join(repo, base, 'hooks/hooks.json')), name)
}
const tool = read('plugins/extension-toolkit/references/scripts/native/scaffold.mjs')
assert.doesNotMatch(tool, /\.sync-state|\.agent\/project\.md|init-project|last_synced_commit/)
assert.doesNotMatch(read('plugins/project-harness/references/scripts/harness.mjs'), /toolkit-base|extension-toolkit/)
assert.equal(count, total)
assert.equal(total, 89)
assert.equal(roles, 30)
assert.equal(hookCount, 11)
assert.deepEqual(mapped.map(([, plugin, cmd]) => plugin + ':' + cmd).sort(), allCommands.sort())
assert.equal(allCommands.length, 57)
console.log('PASS', allCommands.length, 'command mappings,', roles, 'role documents,', hookCount, 'paired handlers')
console.log('PASS', packages.length, 'plugins,', count, 'shared and', total - count, 'Claude-only skills')
