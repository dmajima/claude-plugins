// No storage backend, host home, authentication or network. Invoke only the two advisory hooks.
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { existsSync, readFileSync, readdirSync } from 'node:fs'
import { join } from 'node:path'
import { repo, sandbox } from '../wave0/sandbox.mjs'

const cwd = sandbox('auth-check-')
const base = join(repo, 'plugins/credentials-manager')
const catalog = JSON.parse(readFileSync(join(repo, '.agents/plugins/marketplace.json'), 'utf8'))
assert.equal(catalog.plugins.filter(p => p.name === 'credentials-manager').length, 1)
const manifest = host => JSON.parse(readFileSync(join(base, '.' + host + '-plugin/plugin.json'), 'utf8'))
assert.equal(manifest('codex').skills, './skills/')
assert.equal(manifest('codex').hooks, './adapters/codex.json')
assert.equal(manifest('claude').hooks, './adapters/claude-code.json')
assert.ok(!existsSync(join(base, 'hooks/hooks.json')) && !existsSync(join(base, 'commands/manage.md')))
const shell = process.argv[2] || 'bash'
const placeholder = 'SAMPLEONLY'.repeat(3)
function run(name, event, payload, expected) {
  const file = join(base, 'references/scripts/hooks', name + '.sh').replaceAll('\\', '/')
  const result = spawnSync(shell, ['--noprofile', '--norc', file], {
    cwd, env: { PATH: process.env.PATH, SystemRoot: process.env.SystemRoot, HOME: cwd, USERPROFILE: cwd,
      TMPDIR: cwd, TMP: cwd, TEMP: cwd, LANG: 'C.UTF-8', CLAUDE_CONFIG_DIR: cwd, CLAUDE_PROJECT_DIR: cwd },
    encoding: 'utf8', input: JSON.stringify({ hook_event_name: event, ...payload }), timeout: 10000
  })
  assert.equal(result.status, 0)
  assert.ok(!result.stdout.includes(placeholder) && !result.stderr.includes(placeholder))
  if (!expected) return assert.equal(result.stdout.trim(), '')
  const response = JSON.parse(result.stdout)
  assert.equal(response.suppressOutput, true)
  assert.equal(response.hookSpecificOutput.hookEventName, event)
  assert.match(response.hookSpecificOutput.additionalContext, /credentials-reader/)
  assert.match(response.hookSpecificOutput.additionalContext, /通知だけで保存・適用しない/)
  assert.ok(!Object.hasOwn(response.hookSpecificOutput, 'permissionDecision'))
  return response.hookSpecificOutput.additionalContext
}
for (const path of ['.env', 'docs/file.txt']) {
  const command = '*** Begin Patch\n*** Add File: ' + path + '\n+data\n*** End Patch'
  run('preempt_credentials_check', 'PreToolUse', { tool_name: 'apply_patch', tool_input: { command } }, path === '.env')
}
run('preempt_credentials_check', 'PreToolUse', { tool_name: 'apply_patch',
  tool_input: { command: '*** Update File: docs/notes.md\n+Bearer ' + placeholder } }, true)
const ask = prompt => run('detect_credentials_in_prompt', 'UserPromptSubmit', { prompt }, prompt.includes(placeholder))
ask('サンプル議事録を確認')
assert.match(ask('Bearer ' + placeholder), /再入力を求めない.*処理を停止/)
run('preempt_credentials_check', 'PreToolUse', { tool_name: 'Read', tool_input: { file_path: 'sample.md' } }, false)
run('preempt_credentials_check', 'PreToolUse', {
  tool_name: 'Write', tool_input: { file_path: 'sample.md', content: 'Bearer ' + placeholder }
}, true)
run('preempt_credentials_check', 'PreToolUse', {
  tool_name: 'WebFetch', tool_input: { url: 'https://fixture.invalid/mock' }
}, true)
assert.deepEqual(readdirSync(cwd), [])
console.log('PASS advisory responses only, no fixture values echoed or files created, no Codex fallback')
