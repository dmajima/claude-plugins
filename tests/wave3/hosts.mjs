import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { join, resolve } from 'node:path'
import { repo } from '../wave0/sandbox.mjs'
import { loadPackages } from '../native/loader.mjs'

const python = resolve(process.argv[2] || '')
assert.match(python, /[\\/]workspace[\\/]\.venv[\\/](Scripts|bin)[\\/]python(\.exe)?$/i)
const candidate = process.argv.includes('--candidate')
const packages = {
  'meeting-minutes': { skill: 'local-minutes', markers: ['ローカル議事録の作成', 'references/scripts/minutes/local_minutes.py'] },
  'deep-test': { skill: 'local-report', markers: ['ローカル実績の検証', 'local_report.py'] },
  'deep-code-review': { skill: 'local-review', markers: ['ローカル差分レビュー', 'references/scripts/local-review.mjs'] }
}

for (const host of ['codex', 'claude']) {
  const { installed, env, cwd } = await loadPackages('workflow', packages, host, candidate)
  for (const [script, name] of [['minutes', 'meeting-minutes'], ['review', 'deep-code-review'], ['report', 'deep-test']]) {
    const args = script === 'review' ? [] : [python]
    execFileSync(process.execPath, [join(repo, 'tests/wave3', script + '.mjs'), ...args, installed[name]], {
      cwd, env: { ...env, PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8', PYTHONDONTWRITEBYTECODE: '1' },
      stdio: 'inherit', windowsHide: true
    })
  }
}
console.log('PASS installed workflows without connector or external provider plugins')
