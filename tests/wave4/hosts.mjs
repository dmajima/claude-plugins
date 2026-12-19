import { execFileSync } from 'node:child_process'
import { join } from 'node:path'
import { loadPackages } from '../native/loader.mjs'
import { repo } from '../wave0/sandbox.mjs'

const packages = {
  connector: { skill: 'local-preflight', markers: ['サービス連携の事前確認', 'references/scripts/local-preflight.mjs'] },
  'session-usage': { skill: 'local-usage', markers: ['匿名トークン数の集計', 'references/scripts/local-usage.mjs'] },
  'skill-router': { skill: 'suggest-skill', markers: ['ローカルスキルの推薦', 'references/scripts/suggest.mjs'],
    hooks: 2, sessionStart: true }
}
const candidate = process.argv.includes('--candidate')
for (const host of ['codex', 'claude']) {
  const { cwd, env, installed } = await loadPackages('boundaries', packages, host, candidate)
  for (const [name, script] of [['connector', 'connector'], ['session-usage', 'usage'], ['skill-router', 'router']]) {
    execFileSync(process.execPath, [join(repo, 'tests/wave4', script + '.mjs'), installed[name]], {
      cwd, env, stdio: 'inherit', windowsHide: true
    })
  }
}
console.log('PASS explicit local operations, automated routing disabled')
