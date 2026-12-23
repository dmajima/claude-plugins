// Replay native payloads through the commands selected by the actual adapters.
import assert from 'node:assert/strict'
import { execFileSync, spawnSync } from 'node:child_process'
import { mkdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { repo, sandbox } from '../wave0/sandbox.mjs'

const shell = process.argv[2] || 'bash'
const home = sandbox('native-events-')
const cwd = join(home, '案件 A')
const env = { HOME: home, USERPROFILE: home, PATH: process.env.PATH, SystemRoot: process.env.SystemRoot,
  TMP: home, TEMP: home, TMPDIR: home, LANG: 'C.UTF-8', GIT_CONFIG_NOSYSTEM: '1' }
mkdirSync(join(cwd, '.agent'), { recursive: true })
const git = (...args) => execFileSync('git', ['-c', 'core.hooksPath=disabled', ...args], { cwd, env })
git('init', '-q', '-b', 'main')
const read = path => JSON.parse(readFileSync(path, 'utf8'))
function trigger(name, host, event, payload = {}, expected = 0) {
  const root = join(repo, 'plugins', name)
  const json = read(join(root, '.' + host + '-plugin/plugin.json'))
  const groups = read(join(root, json.hooks)).hooks[event]
  const match = groups.filter(g => !g.matcher || new RegExp(g.matcher).test(payload.tool_name))
  assert.equal(match.length, 1)
  const command = match[0].hooks[0].command
  const file = command.match(/\/(references\/scripts\/hooks\/\w+\.sh)"/)[1]
  const result = spawnSync(shell, [join(root, file).replaceAll('\\', '/')], { cwd, encoding: 'utf8',
    env: { ...env, [host === 'codex' ? 'PLUGIN_ROOT' : 'CLAUDE_PLUGIN_ROOT']: root },
    timeout: 25000, input: JSON.stringify({ cwd, hook_event_name: event, ...payload }) })
  assert.equal(result.status, expected, result.stderr || String(result.error))
  assert.doesNotMatch(result.stdout + result.stderr, /SAMPLEONLY/)
  return result.stdout.trim()
}
const patch = command => ({ tool_name: 'apply_patch', tool_input: { command }, tool_response: { success: true } })
const start = trigger('credentials-manager', 'codex', 'SessionStart')
assert.match(JSON.parse(start).hookSpecificOutput.additionalContext, /credentials-reader/)
const prompt = trigger('credentials-manager', 'codex', 'UserPromptSubmit', { prompt: 'Bearer ' + 'SAMPLEONLY'.repeat(3) })
assert.equal(JSON.parse(prompt).hookSpecificOutput.hookEventName, 'UserPromptSubmit')
const routing = trigger('extension-toolkit', 'codex', 'PreToolUse',
  patch('*** Begin Patch\n*** Update File: plugins/demo/skills/play/SKILL.md\n+SAMPLEONLY\n*** End Patch'))
assert.match(JSON.parse(routing).hookSpecificOutput.additionalContext, /skill-toolkit/)
const resources = trigger('extension-toolkit', 'codex', 'PreToolUse',
  patch('*** Begin Patch\n*** Update File: plugins/convert-doc/assets/css/template.css\n*** Update File: plugins/meeting-minutes/evals/case-03_command_no_args.md\n*** End Patch'))
for (const skill of ['plugin-toolkit', 'skill-toolkit']) {
  assert.ok(JSON.parse(resources).hookSpecificOutput.additionalContext.includes(skill))
}
console.log('PASS native credential notice and toolkit routing')
