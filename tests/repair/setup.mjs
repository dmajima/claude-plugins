import { mkdirSync, writeFileSync, readFileSync, existsSync } from 'node:fs'
import { resolve, join } from 'node:path'
import { spawnSync } from 'node:child_process'
import assert from 'node:assert/strict'
import { sandbox } from '../wave0/sandbox.mjs'

const cwd = sandbox('venv-')
assert.equal(spawnSync('git', ['init','-q'],{cwd}).status,0)
writeFileSync(join(cwd,'.gitignore'),'/.agent/.local/\n')
const bash = process.argv[2] || 'bash'
// project-harness builds only the capture environment from --project-root; tests/extra/design-setup.mjs covers it.
for (const plugin of 'extension-toolkit connector credentials-manager meeting-minutes convert-doc skill-router deep-test'.split(' ')) {
  const ws = join(cwd, '.agent/.local/work/20261214_01_test_'+plugin+'/workspace')
  const path = ws.replaceAll('\\','/')
  const venv = join(ws,'.venv')
  const cfg = join(venv,'pyvenv.cfg')
  mkdirSync(venv,{recursive:true})
  writeFileSync(join(ws,'../progress.md'),'test')
  writeFileSync(cfg,'sample')
  const call = (mode, expected, ...args) => {
    const script = resolve('plugins',plugin,'references/scripts/setup',mode+'_venv.sh').replaceAll('\\','/')
    const r = spawnSync(bash, [script, ...args], {cwd, encoding:'utf8'})
    assert.equal(r.status, expected, plugin+': '+r.stderr)
    return expected ? r.stderr : r.stdout
  }
  const invalid = path.replace('_01_test_', '_00_test_')
  mkdirSync(invalid, {recursive: true})
  writeFileSync(join(invalid, '../progress.md'), 'sample')
  call('teardown', 1, invalid)
  const marker = join(venv,'.agent-venv-owner')
  for (const value of [null, [plugin,join(ws,'other')], ['a-different-owner',venv]]) {
    if (value) writeFileSync(marker,JSON.stringify(value))
    for (const flags of [[],['--install-existing']]) {
      assert.match(call('setup',1,'-WorkDir',path,...flags),/Preserved unowned environment/)
      assert.match(call('teardown',1,path,'--apply'),/Refusing to remove an unowned environment/)
      assert.equal(readFileSync(cfg,'utf8'),'sample')
      assert.equal(existsSync(marker) ? readFileSync(marker,'utf8') : null,value && JSON.stringify(value))
    }
  }
  // A resumed standalone fetch may still own workspace/.venv. Both
  // renderers must use a separate environment and leave the input intact.
  if (plugin === 'meeting-minutes') {
    const acquired = ['metadata.json', 'transcript.txt', 'summary.md', 'response.json']
    const owner = JSON.stringify(['connector',venv])
    writeFileSync(marker,owner)
    for (const file of acquired) writeFileSync(join(ws,file), 'fixture-' + file)
    assert.match(call('setup',1,path),/Preserved unowned environment/)
    assert.match(call('teardown',1,path,'--apply'),/Refusing to remove/)
    for (const renderer of ['md-renderer','docx-renderer']) {
      const docs = readFileSync(resolve('plugins',plugin,'skills',renderer,'references/setup.md'),'utf8')
      assert.match(docs,/meeting-minutes\/workspace/,renderer)
    }
    assert.equal(readFileSync(marker,'utf8'),owner)
  }
  const local = join(ws,plugin,'workspace')
  const ownVenv = join(local,'.venv')
  mkdirSync(ownVenv,{recursive:true})
  writeFileSync(join(ownVenv,'pyvenv.cfg'),'scoped')
  writeFileSync(join(ownVenv,'.agent-venv-owner'),JSON.stringify([plugin,ownVenv]))
  assert.match(call('setup',0,local.replaceAll('\\','/')),/Preserved/)
  call('setup',1,join(ws,'wrong','workspace').replaceAll('\\','/'))
  call('teardown',0,local.replaceAll('\\','/'),'--apply')
  assert.equal(existsSync(ownVenv),false)
  assert.equal(readFileSync(join(ws,'../progress.md'),'utf8'),'test')
  const preserved = plugin === 'meeting-minutes' ? 'connector' : 'a-different-owner'
  assert.equal(readFileSync(marker,'utf8'),JSON.stringify([preserved,venv]))
  if (plugin === 'meeting-minutes') {
    for (const file of ['metadata.json', 'transcript.txt', 'summary.md', 'response.json'])
      assert.equal(readFileSync(join(ws,file),'utf8'),'fixture-' + file)
  }
  assert.match(call('teardown',0,path),/Preview/)
  call('teardown',1,'-WorkDir',path,'--apply')
  call('setup',2,'-WorkDir')
  assert.equal(readFileSync(cfg,'utf8'),'sample')
  assert.ok(!existsSync(join(cwd,'-WorkDir')))
  writeFileSync(marker,JSON.stringify([plugin,venv]))
  assert.match(call('setup',0,path),/Preserved existing environment. Verify dependencies/)
  assert.match(call('setup',1,path,'--install-existing','-RequirementsPath','nonexistent'),/ENOENT|Invalid requirements/)
  assert.equal(readFileSync(cfg,'utf8'),'sample')
  assert.match(call('teardown',0,path,'--apply'),/Removed/)
  assert.ok(!existsSync(venv))
}
console.log('PASS 7 setup adapters, preserved existing environments, ownership, flags and teardown')
