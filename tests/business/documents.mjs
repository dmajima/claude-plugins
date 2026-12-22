import { spawnSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

// The driver lives in the test tree. All product programs and assets come from the installed packages.
export async function run({ installed, root, env, python, cases, record }) {
  const script = fileURLToPath(new URL('./documents-cases.py', import.meta.url))
  const inputs = join(root, 'documents-input.json')
  writeFileSync(inputs, JSON.stringify({ installed, cases }), {flag: 'wx'})
  const child = spawnSync(python, ['-I', '-B', script], {
    cwd: root, encoding: 'utf8', timeout: 240000, maxBuffer: 4 * 1024 * 1024,
    env: { ...env, PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8', PYTHONDONTWRITEBYTECODE: '1' },
    stdio: ['ignore', 'pipe', 'pipe']
  })
  assert.ifError(child.error)
  assert.equal(child.status, 0, child.stderr + child.stdout)
  const recorded = new Set()
  for (const row of JSON.parse(readFileSync(join(root, 'observations.json'), 'utf8'))) {
    assert.ok(cases.some(c => c.file === row.file) && !recorded.has(row.file), row.file)
    recorded.add(row.file)
    record(row.file, row.level, row.data, row.note)
  }
}
