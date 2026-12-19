// node tests/business/paired/hook-privacy.mjs <workspace/.venv Python> [bash]
// Synthetic input only. Commands in tool_input are never executed.
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { existsSync, mkdtempSync, readFileSync, realpathSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { basename, dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { capture } from '../process.mjs'

const python = resolve(process.argv[2])
const venv = dirname(dirname(python))
assert.equal(basename(venv), '.venv')
assert.equal(basename(dirname(venv)), 'workspace')
assert.ok(existsSync(join(venv, 'pyvenv.cfg')))
const bash = process.argv[3] || 'bash'
const plugins = fileURLToPath(new URL('../../../plugins/', import.meta.url))
const hooks = join(plugins, 'credentials-manager/references/scripts/hooks')
const route = join(plugins, 'skill-router/references/scripts/routing/route.py')
const root = mkdtempSync(join(realpathSync.native(tmpdir()), 'hook privacy-'))
const env = {
  PATH: process.env.PATH, SystemRoot: process.env.SystemRoot, HOME: root, USERPROFILE: root,
  TEMP: root, TMP: root, TMPDIR: root, PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8',
  LANG: 'C.UTF-8', CODEX_HOME: join(root, '.codex'), CLAUDE_PLUGIN_DATA: join(root, 'claude')
}
const token = 'sk-' + 'sampleonly'.repeat(2)
const file = 'fixtures/' + token + '.pem'
const key = type => '-----' + type + ' RSA ' + 'PRIVATE KEY-----'
const samples = [
  'ASIA' + 'SAMPLEONLY123456', 'github_pat_' + 'sampleonly_'.repeat(3),
  token, 'sk-' + 'proj-sampleonly_sampleonly', 'Bearer sampleonly~+/=sampleonly',
  'Bearer ' + token + '/sampleonly=', 'Basic\r\n' + 'sampleonly'.repeat(2) + '==',
  [key('BEGIN'), 'sampleonly', 'sampleonly', key('END')].join('\r\n'),
  [key('BEGIN'), 'sampleonly', 'sampleonly'].join('\n')
]

function run(bin, args, input, host) {
  const result = capture(bin, args, {
    cwd: root, env: { ...env, SKILL_ROUTER_HOST: host }, windowsHide: true,
    input: JSON.stringify(input), timeout: 15000
  })
  if (result.error) throw result.error
  assert.equal(result.status, 0)
  assert.equal(result.stderr, '')
  assert.doesNotMatch(result.stdout, /sampleonly/i)
  return result.stdout
}
function notify(event, payload) {
  const file = event === 'PreToolUse' ? 'preempt_credentials_check.sh' : 'detect_credentials_in_prompt.sh'
  const output = run(bash, ['--noprofile', '--norc', join(hooks, file).replaceAll('\\', '/')], payload)
  const notice = JSON.parse(output).hookSpecificOutput
  assert.equal(notice.hookEventName, event)
  assert.ok(notice.additionalContext)
}

try {
  for (const [tool_name, tool_input] of [
    ['Read', { file_path: file }], ['Edit', { file_path: file, new_string: token }],
    ['Glob', { pattern: '**/' + file }], ['Grep', { glob: file }],
    ['Bash', { command: 'cat ' + file }], ['mcp__demo__' + token, {}],
    ['apply_patch', { command: '*** Begin Patch\n*** Update File: ' + file + '\n*** End Patch' }]
  ]) notify('PreToolUse', { tool_name, tool_input })
  for (const prompt of samples) notify('UserPromptSubmit', { prompt })

  for (const host of ['claude', 'codex']) {
    const base = host === 'claude' ? env.CLAUDE_PLUGIN_DATA : join(env.CODEX_HOME, '.local/plugins/skill-router')
    const sid = createHash('sha256').update(token).digest('hex')
    const session = join(base, 'sessions', sid)
    run(python, ['-I', '-B', '-X', 'utf8', route], {
      session_id: token, cwd: file,
      prompt: '確認 task-management-system.md\\n' + token + ' %3D' + samples.join(' 続き ')
    }, host)
    assert.ok(!existsSync(join(session, 'prompts.jsonl')))
    const record = JSON.parse(readFileSync(join(session, 'context.jsonl'), 'utf8'))
    assert.deepEqual(record, { mentions: [] })
    const decision = readFileSync(join(session, 'route_decisions.jsonl'), 'utf8')
    assert.equal(JSON.parse(decision).session_id, sid)
    assert.doesNotMatch(decision, /sampleonly|task-management-system|fixtures/i)
    for (const prompt of ['', '/command', '$demo:command', '<system-reminder>', 'x'.repeat(65537)]) {
      run(python, ['-I', '-B', '-X', 'utf8', route], { session_id: token, prompt }, host)
    }
    assert.equal(readFileSync(join(session, 'route_decisions.jsonl'), 'utf8'), decision)
    assert.deepEqual(JSON.parse(readFileSync(join(session, 'context.jsonl'), 'utf8')), record)
    assert.ok(!existsSync(join(base, 'error.log')))
  }
  console.log('PASS credential notices and input-free router history on both hosts')
} finally {
  assert.equal(realpathSync.native(root), root)
  rmSync(root, { recursive: true })
}
