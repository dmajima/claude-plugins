// node tests/business/paired/router-safety.mjs <workspace/.venv Python>
import assert from 'node:assert/strict'
import { existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync,
  symlinkSync, unlinkSync, utimesSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { basename, dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { capture } from '../process.mjs'

const python = resolve(process.argv[2])
const venv = dirname(dirname(python))
assert.equal(basename(venv), '.venv')
assert.equal(basename(dirname(venv)), 'workspace')
assert.ok(existsSync(join(venv, 'pyvenv.cfg')))
const commands = fileURLToPath(new URL(
  '../../../plugins/skill-router/references/scripts/commands/', import.meta.url))
const root = mkdtempSync(join(realpathSync.native(tmpdir()), 'router safety-'))
const data = join(root, '.codex/.local/plugins/skill-router')
const env = {
  PATH: process.env.PATH, SystemRoot: process.env.SystemRoot, HOME: root, USERPROFILE: root,
  TEMP: root, TMP: root, TMPDIR: root, PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8',
  SKILL_ROUTER_HOST: 'codex', CODEX_HOME: join(root, '.codex'), CLAUDE_PLUGIN_DATA: data
}
function invoke(status, args, overrides = {}) {
  const [script, ...rest] = args
  const result = capture(python, ['-I', '-B', '-X', 'utf8', join(commands, script), ...rest],
    { cwd: root, env: { ...env, ...overrides }, windowsHide: true, timeout: 15000 })
  if (result.error) throw result.error
  assert.equal(result.status, status, result.stderr)
  assert.doesNotMatch(result.stdout + result.stderr, /sensitive-fixture/)
  if (!status) return JSON.parse(result.stdout)
}
const clean = ['router_ops.py', 'router-status', 'on', '--clean']
const clear = ['router_ops.py', 'router-embedding-cache', 'on', '--clear']
const legacy = ['clean_old_sessions.py', data]
const apply = (args, digest) => [...args, '--apply', digest]
function age(path) {
  utimesSync(path, 1, 1)
  utimesSync(dirname(path), 1, 1)
}
function session(name) {
  const path = join(data, 'sessions', name, 'prompts.jsonl')
  mkdirSync(dirname(path), { recursive: true })
  writeFileSync(path, 'sensitive-fixture')
  return path
}
try {
  const old = session('old')
  const recent = session('recent')
  age(old)
  const first = invoke(0, clean)
  assert.deepEqual(first.expired_sessions, ['old'])
  assert.match(first.digest, /^[a-f0-9]{64}$/)
  invoke(1, [...clean, '--apply'])
  invoke(1, [...legacy, '--apply'])
  invoke(1, apply(clean, first.digest), { SKILL_ROUTER_HOST: 'claude' })
  age(recent) // Another session crosses the threshold while approval is pending.
  invoke(1, apply(clean, first.digest))
  invoke(1, apply(legacy, first.digest))
  assert.ok(existsSync(old) && existsSync(recent))
  const current = invoke(0, legacy)
  assert.deepEqual(current.expired_sessions, ['old', 'recent'])
  assert.equal(invoke(0, apply(clean, current.digest)).applied, true)
  assert.ok(!existsSync(old) && !existsSync(recent))

  const cache = join(data, 'embeddings_cache')
  mkdirSync(cache)
  const model = join(cache, 'model.onnx')
  const vector = join(cache, 'vectors.npz')
  const index = join(cache, 'manifest.json')
  writeFileSync(model, 'keep')
  writeFileSync(vector, 'abc')
  age(vector)
  const previous = invoke(0, clear)
  invoke(1, [...clear, '--apply'])
  writeFileSync(vector, 'xyz')
  age(vector) // Same name, size and mtime, different contents.
  invoke(1, apply(clear, previous.digest))
  const next = invoke(0, clear)
  writeFileSync(index, '{}')
  invoke(1, apply(clear, next.digest))
  assert.equal(readFileSync(vector, 'utf8'), 'xyz')
  assert.ok(existsSync(index))
  assert.equal(invoke(0, apply(clear, invoke(0, clear).digest)).applied, true)
  assert.ok(!existsSync(vector) && !existsSync(index) && existsSync(model))

  const alias = join(root, 'other')
  symlinkSync(data, alias, process.platform === 'win32' ? 'junction' : 'dir')
  invoke(1, clear, { SKILL_ROUTER_HOST: 'claude', CLAUDE_PLUGIN_DATA: alias })
  unlinkSync(alias)
  console.log('Router cleanup approval checks passed')
} finally {
  assert.equal(realpathSync.native(root), root)
  rmSync(root, { recursive: true })
}
