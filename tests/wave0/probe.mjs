import assert from 'node:assert/strict'
import { createServer } from 'node:http'
import { execFile, execFileSync, spawn } from 'node:child_process'
import { promisify } from 'node:util'
import { createInterface } from 'node:readline'

import { join } from 'node:path'
import { mkdirSync } from 'node:fs'

export function profile(root, host, mode) {
  const cwd = join(root, mode, host + '-run')
  const home = join(cwd, 'home')
  const temp = join(cwd, 'tmp')
  const config = join(home, '.' + host)
  for (const path of [config, temp]) mkdirSync(path, { recursive: true })
  const env = {
    PATH: process.env.PATH, SystemRoot: process.env.SystemRoot, ComSpec: process.env.ComSpec,
    HOME: home, USERPROFILE: home, APPDATA: home, LOCALAPPDATA: home, TMP: temp, TEMP: temp, TMPDIR: temp,
    LANG: 'C.UTF-8', GIT_CONFIG_NOSYSTEM: '1', NO_COLOR: '1',
    ...(host === 'codex' ? { CODEX_HOME: config, OPENAI_BASE_URL: 'http://127.0.0.1:1' } : {
      CLAUDE_CONFIG_DIR: config, DISABLE_AUTOUPDATER: '1', CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC: '1',
      ANTHROPIC_BASE_URL: 'http://127.0.0.1:1'
    })
  }
  // Allow Windows to resolve Git Bash and the hook shell inside the temporary profile.
  if (process.platform === 'win32') {
    for (const key of ['PATHEXT', 'WINDIR', 'SystemDrive', 'ProgramFiles', 'ProgramW6432', 'PROCESSOR_ARCHITECTURE']) {
      if (process.env[key]) env[key] = process.env[key]
    }
  }
  const options = { cwd, env, encoding: 'utf8', timeout: 30000, windowsHide: true }
  execFileSync('git', ['init', '-q'], options)
  const run = (...args) => execFileSync(host, args, options).trim()
  return { cwd, env, home, run }
}

// Query the native loader in a fresh process after installing each fixture.
export async function inventory(cwd, env) {
  const app = spawn('codex', ['app-server'], { cwd, env, windowsHide: true, stdio: ['pipe', 'pipe', 'inherit'] })
  const lines = createInterface({ input: app.stdout })
  const timeout = setTimeout(() => app.kill(), 20000)
  const send = (method, params, id) => app.stdin.write(JSON.stringify({ method, params, id }) + '\n')
  send('initialize', { clientInfo: { name: 'wave0', version: '1' }, capabilities: { experimentalApi: true } }, 1)
  const result = {}
  try {
    for await (const line of lines) {
      const m = JSON.parse(line)
      if (m.error) throw Error(JSON.stringify(m.error))
      if (m.id === 1) {
        send('initialized', {})
        send('skills/list', { cwds: [cwd], forceReload: true }, 2)
        send('hooks/list', { cwds: [cwd] }, 3)
      }
      if (m.id === 2) result.skills = m.result.data[0]
      if (m.id === 3) result.hooks = m.result.data[0]
      if (result.skills && result.hooks) return result
    }
    throw Error('Incomplete app-server response')
  } finally {
    clearTimeout(timeout)
    app.stdin.end()
    app.kill()
  }
}

// Stop at the first API boundary. Never save prompts, headers or session logs.
export async function expand(host, cwd, env, expectedHooks = [],
  skill = 'convert-doc:doc-convert-html', markers = ['作業と再開', 'doc-convert-html', 'references/procedures.md'], sample = 'sample.md') {
  let expanded = false
  let markerInPrompt = false
  const server = createServer(async (req, res) => {
    let body = ''
    req.setEncoding('utf8')
    for await (const chunk of req) body += chunk
    if (/^\/v1\/(responses|messages)/.test(req.url)) {
      markerInPrompt ||= body.includes('WAVE0_')
      expanded ||= markers.every(token => body.includes(token))
    }
    res.writeHead(400, { 'Content-Type': 'application/json' })
    res.end(JSON.stringify({ type: 'error', error: { type: 'invalid_request_error', message: 'wave0 stop' } }))
  })
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve))
  const url = 'http://127.0.0.1:' + server.address().port
  const args = host === 'codex' ? [
    'exec', '--ephemeral', '--skip-git-repo-check', '-s', 'read-only',
    '-c', 'model_provider="wave0"',
    '-c', `model_providers.wave0={name="wave0",wire_api="responses",base_url="${url}/v1",request_max_retries=0,stream_max_retries=0}`,
    '-m', 'gpt-5.4', '$' + skill + ' ' + sample
  ] : [
    '-p', '/' + skill + ' ' + sample, '--no-session-persistence',
    '--strict-mcp-config', '--tools', '', '--setting-sources', 'user', '--model', 'sonnet',
    '--output-format', 'stream-json', '--verbose', '--include-hook-events'
  ]
  const local = host === 'codex' ? { OPENAI_BASE_URL: url + '/v1' }
    : { ANTHROPIC_BASE_URL: url, ANTHROPIC_API_KEY: 'dummy' }
  try {
    const proc = promisify(execFile)(host, args, {
      cwd, env: { ...env, ...local }, windowsHide: true, timeout: 25000
    })
    proc.child.stdin.end()
    await assert.rejects(proc, e => {
      if (e.code !== 1 || !(e.stdout + e.stderr).includes('wave0 stop')) return false
      if (host === 'claude') {
        const responses = e.stdout.trim().split('\n').map(line => JSON.parse(line))
          .filter(event => event.subtype === 'hook_response' && event.hook_event === 'SessionStart')
        const markers = responses.map(event => event.stdout.trim()).sort()
        console.log('  SessionStart', markers, responses.map(e => ({ outcome: e.outcome, exit: e.exit_code })))
        for (const response of responses) {
          assert.equal(response.outcome, 'success', 'SessionStart failed')
          assert.equal(response.exit_code, 0)
        }
        assert.deepEqual(markers, expectedHooks)
      }
      return true
    })
    assert.ok(expanded, host + ' did not include the skill body')
    if (host === 'codex') assert.equal(markerInPrompt, false, 'unexpected hook context')
  } finally {
    server.close()
  }
}
