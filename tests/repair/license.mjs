import { execFileSync } from 'node:child_process'
import { mkdirSync, readFileSync, writeFileSync, existsSync } from 'node:fs'
import { join, resolve } from 'node:path'
import assert from 'node:assert/strict'
import { sandbox, repo } from '../wave0/sandbox.mjs'

const root = sandbox('license-')
const py = resolve(process.argv[2])
assert.match(py, /[\\/]workspace[\\/]\.venv[\\/]/)
const base = join(repo, 'plugins/extension-toolkit/skills/mit-license-toolkit/references/scripts/license')
for (const hosts of [['codex'], ['claude'], ['claude','codex']]) {
  const dir = join(root, hosts.join('-'))
  const license = join(dir, 'LICENSE')
  const invoke = (script, args = []) => execFileSync(py, ['-I','-B',join(base,script+'_license.py'),dir,...args], { encoding:'utf8', stdio:'pipe' })
  const plan = (...args) => JSON.parse(invoke('apply',['--year','2026','--holder','確認用',...args]))
  const save = (p, v) => writeFileSync(p, JSON.stringify({ name:'example', license:v }) + '\r\n')
  const files = hosts.map(h => {
    const sub = join(dir,'.'+h+'-plugin')
    mkdirSync(sub,{recursive:true})
    const file = join(sub,'plugin.json')
    save(file,'sample')
    return file
  })
  writeFileSync(license,'old')
  const a = plan()
  assert.equal(readFileSync(license,'utf8'),'old')
  save(files.at(-1),'changed')
  assert.throws(() => plan('--apply',a.digest))
  assert.equal(readFileSync(license,'utf8'),'old')
  const b = plan()
  assert.equal(b.changes.length,1+files.length)
  plan('--apply',b.digest)
  assert.deepEqual(plan().changes,[])
  assert.match(invoke('verify'), /PASS/)
  assert.ok(files.every(f=>readFileSync(f,'utf8').includes('\r\n')))
  save(files.at(-1),'other')
  assert.throws(() => invoke('verify'))
  assert.equal(existsSync(join(dir,'.license.lock')),false)
}
console.log('PASS preview, stale approval, single and both manifests, verification')
