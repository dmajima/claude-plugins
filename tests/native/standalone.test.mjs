import { strict as assert } from 'node:assert'
import { writeFileSync, mkdirSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { repo, sandbox } from '../wave0/sandbox.mjs'
import { checkStandalone } from './standalone.mjs'

const base = sandbox('dependency-')
const save = (relative, obj) => {
  const file = join(base, relative)
  mkdirSync(dirname(file), {recursive:true})
  writeFileSync(file, JSON.stringify(obj))
}
for (const host of ['claude','codex']) {
  checkStandalone(repo, host)
  const codex = host === 'codex'
  const path = './plugins/sample'
  const catalog = codex ? '.agents/plugins/marketplace.json' : '.claude-plugin/marketplace.json'
  const file = path + '/.' + host + '-plugin/plugin.json'
  const source = codex ? {source:'local', path} : path
  function check(root={}, entry={}, manifest={}) {
    save(catalog, {name:'fixture', plugins:[{name:'sample', source, ...entry}], ...root})
    save(file, {name:'sample', ...manifest})
    checkStandalone(base, host)
  }
  check()
  for (const key of ['dependencies', 'allowCrossMarketplaceDependenciesOn']) {
    const dependency = { [key]: ['other'] }
    assert.throws(() => check(dependency))
    assert.throws(() => check({},dependency))
    assert.throws(() => check({},{},dependency))
    assert.throws(() => check({},{},{[key]:null}))
  }
  if (codex) assert.throws(() => check({},{},{dependencies:[]}))
  else check({},{},{dependencies:[]})
  assert.throws(() => check({},{source:'../other'}))
  assert.throws(() => check({},{source:{source:'url', url:'https://example.invalid'}}))
  if (codex) {
    save(path + '/plugin.json', { name: 'sample', dependencies: ['other'] })
    assert.throws(() => check(), /Conflicting root manifest/)
  }
}
console.log('PASS offline install boundaries on both catalogs')
