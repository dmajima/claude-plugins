// Always use separate disposable profiles. Never pass --apply to the real vault.
import assert from 'node:assert/strict'
import { execFileSync, spawnSync } from 'node:child_process'
import { join, resolve } from 'node:path'
import { loadPackages } from '../native/loader.mjs'
import { repo } from '../wave0/sandbox.mjs'

const candidate = process.argv.includes('--candidate')
const python = resolve(process.argv[2] || '')
assert.match(python, /[\\/]workspace[\\/]\.venv[\\/](Scripts|bin)[\\/]python(\.exe)?$/i)
const packages = {
  'credentials-manager': {
    skill: 'local-vault', markers: ['OS 保管先の明示操作', 'references/scripts/local_vault.py'],
    hooks: 3, sessionStart: true
  }
}
for (const host of ['codex', 'claude']) {
  const { cwd, env, installed } = await loadPackages('vault', packages, host, candidate)
  const path = installed['credentials-manager']
  const cli = join(path, 'references/scripts/local_vault.py')
  const options = { cwd, env: { ...env, PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8' },
    encoding: 'utf8', windowsHide: true, timeout: 20000 }
  const args = ['-I', '-B', cli, 'save', '--host', host, '--alias', 'sample-dev']
  assert.deepEqual(JSON.parse(execFileSync(python, args, options)), { action: 'save', host, preview: true })
  const pipe = spawnSync(python, [...args, '--apply'], { ...options, input: 'yes\n' })
  assert.equal(pipe.status, 1)
  assert.match(pipe.stderr, /private interactive terminal/)
  execFileSync(python, ['-I', '-B', join(repo, 'tests/extra/vault.py'), path], { ...options, stdio: 'inherit' })
}
console.log('PASS installed local vault, mock only')
