// Exercise the actual Bash hooks with synthetic installations and no credentials.
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { chmodSync, existsSync, mkdirSync, mkdtempSync, readFileSync, utimesSync, writeFileSync } from 'node:fs'
import { delimiter, dirname, join, resolve } from 'node:path'
import { repo, sandbox } from '../wave0/sandbox.mjs'

const python = resolve(process.argv[2])
const venv = dirname(dirname(python))
assert.ok(existsSync(join(venv, 'pyvenv.cfg')) && existsSync(python))
const root = process.argv[3] ? mkdtempSync(join(resolve(process.argv[3]), 'fixture-')) : sandbox('router-')
const plugin = join(repo, 'plugins/skill-router')
const bash = process.platform === 'win32' ? 'C:/Program Files/Git/bin/bash.exe' : 'bash'
const put = (path, payload) => {
  mkdirSync(dirname(path), { recursive: true })
  writeFileSync(path, typeof payload === 'string' ? payload : JSON.stringify(payload))
}
const read = path => JSON.parse(readFileSync(path, 'utf8'))
const prompt = 'invoice export 日本語 見積書 作成'
const totals = []
for (const host of ['codex', 'claude']) {
  const codex = host === 'codex'
  const home = join(root, host + ' 日本語')
  const config = join(home, '.' + host)
  const data = join(config, '.local/plugins/skill-router')
  const cache = join(config, 'plugins/cache/market/finance/1.0.0')
  const common = join(cache, 'skills/estimate/SKILL.md')
  const id = 'finance@market'
  put(common, '---\nname: estimate\ndescription: 「' + prompt + '」を作成する。\n---\n')
  const enabled = '[plugins."finance@market"]\nenabled = true\n'
  if (codex) {
    put(join(config, 'config.toml'), enabled)
    put(join(cache, '.codex-plugin/plugin.json'), { name: 'finance', skills: './skills/estimate/' })
    put(join(cache, 'skills/unlisted/SKILL.md'), '---\nname: unlisted\ndescription: hidden\n---\n')
  } else {
    put(join(config, 'settings.json'), { enabledPlugins: { [id]: true } })
    put(join(config, 'plugins/installed_plugins.json'), { plugins: { [id]: [{ installPath: cache }] } })
  }
  const options = {
    cwd: home, windowsHide: true, encoding: 'utf8', timeout: 15000,
    env: {
      PATH: dirname(python) + delimiter + process.env.PATH, VIRTUAL_ENV: venv,
      PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8', PYTHONDONTWRITEBYTECODE: '1',
      HOME: home, USERPROFILE: home, TMPDIR: root, TMP: root, TEMP: root,
      APPDATA: home, LOCALAPPDATA: home, SystemRoot: process.env.SystemRoot, LANG: 'C.UTF-8',
      CODEX_HOME: join(home, '.codex'), CLAUDE_PLUGIN_DATA: join(home, '.claude/.local/plugins/skill-router')
    }
  }
  const adapter = read(join(plugin, 'adapters', codex ? 'codex.json' : 'claude-code.json'))
  const hook = (event, payload = {}) => {
    const cmd = adapter.hooks[event][0].hooks[0].command
    // Both command forms of check.mjs. "$BASH" is only for Claude Code (ADR-035).
    const file = cmd.match(/^(?:bash "\$\{(?:CLAUDE_)?PLUGIN_ROOT|"\$BASH" "\$\{CLAUDE_PLUGIN_ROOT)\}\/([^"]+)"$/)[1]
    return execFileSync(bash, [join(plugin, file)], { ...options, input: JSON.stringify(payload) }).trim()
  }
  const op = (...args) => execFileSync(bash,
    [join(plugin, 'references/scripts/commands/router.sh'), host, ...args], options).trim()
  const route = (value = prompt) => hook('UserPromptSubmit', { session_id: 'local', prompt: value })
  const runtime = join(data, 'runtime/workspace/.venv')
  assert.equal(route(), '', 'prompt must not create a venv')
  assert.ok(!existsSync(runtime))
  assert.throws(() => op('router-rebuild', 'unexpected'), error => error.status === 2)
  hook('SessionStart')
  assert.ok(existsSync(join(runtime, 'pyvenv.cfg')))
  assert.ok(!existsSync(join(data, '.venv')), 'embedding remains opt-in')
  const trap = join(home, 'unexpected-python')
  for (const name of ['python', 'python3']) {
    const shim = join(home, 'shim', name)
    put(shim, '#!/bin/sh\ntouch "$HOME/unexpected-python"\nexit 91\n')
    chmodSync(shim, 0o755)
  }
  options.env.PATH = join(home, 'shim') + delimiter + options.env.PATH
  const index = join(data, JSON.parse(op('router-status')).snapshot)
  assert.match(index, /index-[0-9a-f]{32}\.json$/)
  assert.deepEqual(read(index).inverted.index.invoice, ['finance:estimate'])
  assert.deepEqual(read(index).skills.map(s => s.qualified_name), ['finance:estimate'])
  const message = JSON.parse(route()).hookSpecificOutput
  assert.equal(message.hookEventName, 'UserPromptSubmit')
  assert.ok(message.additionalContext.includes((codex ? '$' : '/') + 'finance:estimate'))
  assert.equal(route((codex ? '$' : '/') + 'finance:estimate ' + prompt), '')
  const status = JSON.parse(op('router-status'))
  totals.push([status.recent, status.scores])
  assert.equal(status.toggle, 'on')
  assert.equal(Object.values(status.recent).reduce((a, b) => a + b, 0), 1)
  assert.match(op('router-toggle', 'off'), /OFF/)
  assert.equal(route(), '')
  const before = readFileSync(index, 'utf8')
  hook('SessionStart')
  assert.equal(readFileSync(index, 'utf8'), before)
  assert.match(op('router-toggle', 'on'), /ON/)
  const cacheRoot = join(data, 'embeddings_cache')
  put(join(cacheRoot, 'manifest.json'), { entries: { 'finance:estimate': { model: 'sample', idx: 0 } } })
  put(join(cacheRoot, 'models/keep.txt'), 'sample')
  assert.equal(JSON.parse(op('router-embedding-cache', '--show', 'finance:estimate')).entry.idx, 0)
  const clear = JSON.parse(op('router-embedding-cache', '--clear'))
  assert.equal(clear.applied, false)
  assert.equal(JSON.parse(op('router-embedding-cache')).entries, 1)
  assert.equal(JSON.parse(op('router-embedding-cache', '--clear', '--apply', clear.digest)).applied, true)
  assert.equal(JSON.parse(op('router-embedding-cache')).entries, 0)
  assert.ok(existsSync(join(cacheRoot, 'models/keep.txt')))
  const expired = join(data, 'sessions/expired')
  const old = join(expired, 'prompts.jsonl')
  put(old, '{}')
  for (const path of [old, expired]) utimesSync(path, 1, 1)
  const clean = JSON.parse(op('router-status', '--clean'))
  assert.deepEqual(clean.expired_sessions, ['expired'])
  assert.ok(existsSync(old))
  op('router-status', '--clean', '--apply', clean.digest)
  assert.ok(!existsSync(old) && existsSync(join(data, 'sessions/local/context.jsonl')))
  assert.ok(!existsSync(join(data, 'sessions/local/prompts.jsonl')))
  if (codex) {
    put(join(config, 'config.toml'), enabled + '\n[[skills.config]]\npath = ' + JSON.stringify(common) + '\nenabled = false\n')
    assert.equal(route(), '', 'a stale index must not reactivate a disabled skill')
    put(join(config, 'config.toml'), enabled.replace('true', 'false'))
    assert.equal(route(), '')
  } else {
    const registrations = join(config, 'plugins/installed_plugins.json')
    const other = join(home, 'different')
    const another = join(config, 'plugins/cache/market/finance/2.0.0')
    put(join(another, 'skills/other/SKILL.md'), '---\nname: other\ndescription: Wrong project\n---\n')
    put(join(config, 'settings.json'), { enabledPlugins: { [id]: true } })
    const scoped = { installPath: cache, scope: 'project', projectPath: home, installedAt: '2025-01-01T00:00:00Z' }
    const remote = { ...scoped, installPath: another, projectPath: other, installedAt: '2026-01-01T00:00:00Z' }
    put(registrations, { plugins: { [id]: [scoped, remote] } })
    op('router-rebuild')
    assert.deepEqual(read(index).skills.map(s => s.qualified_name), ['finance:estimate'])
    put(registrations, { plugins: { [id]: [{ ...scoped, projectPath: other }] } })
    assert.equal(route(), '', 'a different project cannot authorize the cached path')
    put(registrations, { plugins: { [id]: [scoped] } })
    put(join(config, 'settings.local.json'), { enabledPlugins: { [id]: false } })
    assert.equal(route(), '', 'local disable must invalidate an existing index')
    op('router-rebuild')
    assert.deepEqual(read(index).skills, [])
    put(join(config, 'settings.local.json'), { enabledPlugins: { [id]: null } })
    op('router-rebuild')
    assert.deepEqual(read(index).skills, [])
    put(join(config, 'settings.local.json'), {})
    op('router-rebuild')
    assert.deepEqual(read(index).skills.map(s => s.qualified_name), ['finance:estimate'])
    put(join(config, 'settings.local.json'), { enabledPlugins: { [id]: null } })
    assert.equal(route(), '', 'a null local flag cannot restore a cached suggestion')
    put(join(config, 'settings.local.json'), {})
    put(join(config, 'settings.json'), { enabledPlugins: { [id]: false } })
    assert.equal(route(), '', 'a stale index must not reactivate a disabled plugin')
    put(join(config, 'plugins/installed_plugins.json'), { plugins: {} })
  }
  op('router-rebuild')
  assert.deepEqual(read(index).skills, [])
  assert.ok(!existsSync(trap), 'runtime execution must not fall back to PATH')
  assert.ok(!existsSync(join(home, codex ? '.claude' : '.codex')))
  // Simulate a stopped creator without modifying a previously working runtime.
  options.env.PATH = dirname(python) + delimiter + process.env.PATH
  const alternate = join(home, 'separate profile')
  if (codex) options.env.CODEX_HOME = alternate
  else {
    delete options.env.CLAUDE_PLUGIN_DATA
    options.env.CLAUDE_CONFIG_DIR = alternate
  }
  const fallback = join(alternate, '.local/plugins/skill-router/runtime')
  const interrupted = join(fallback, 'workspace/.venv')
  const keep = join(interrupted, 'keep')
  put(keep, 'preserve')
  if (codex) put(join(interrupted, '.skill-router-runtime'), 'skill-router-runtime-2\n')
  assert.equal(route(), '')
  const ready = join(fallback, 'recovery-1/workspace/.venv-ready')
  assert.ok(!existsSync(ready))
  hook('SessionStart')
  assert.equal(readFileSync(ready, 'utf8').trim(), 'skill-router-runtime-2')
  assert.equal(readFileSync(keep, 'utf8'), 'preserve')
  assert.ok(!existsSync(join(interrupted, 'pyvenv.cfg')))
  assert.equal(JSON.parse(op('router-status')).toggle, 'on')
  assert.ok(!existsSync(join(fallback, 'recovery-2')))
}
assert.deepEqual(totals[0], totals[1])
console.log('PASS router hooks and operations on both hosts', JSON.stringify(totals[0]))
