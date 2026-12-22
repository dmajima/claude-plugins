// Keep offline installation tests independent of external providers. Fail before either CLI runs.
import assert from 'node:assert/strict'
import { existsSync, readFileSync } from 'node:fs'
import { join } from 'node:path'

function noDependencies(data, location, emptyAllowed = false) {
  assert.ok(!Object.hasOwn(data, 'allowCrossMarketplaceDependenciesOn'), location)
  if (emptyAllowed && Object.hasOwn(data, 'dependencies')) assert.deepEqual(data.dependencies, [], location)
  else assert.ok(!Object.hasOwn(data, 'dependencies'), location)
}

export function checkStandalone(root, host) {
  assert.ok(host === 'claude' || host === 'codex')
  const read = file => JSON.parse(readFileSync(join(root, file), 'utf8'))
  const catalog = read(host === 'codex' ? '.agents/plugins/marketplace.json' : '.claude-plugin/marketplace.json')
  noDependencies(catalog, catalog.name)
  const seen = new Set()
  for (const entry of catalog.plugins) {
    const { name, source } = entry
    assert.match(name, /^[a-z][a-z0-9-]*$/)
    assert.ok(!seen.has(name), name)
    seen.add(name)
    noDependencies(entry, name)
    const path = './plugins/' + name
    assert.deepEqual(source, host === 'codex' ? { source:'local', path } : path, name)
    if (host === 'codex') assert.ok(!existsSync(join(root, path, 'plugin.json')), 'Conflicting root manifest: ' + name)
    const manifest = read(path + '/.' + host + '-plugin/plugin.json')
    assert.equal(manifest.name, name)
    noDependencies(manifest, name, host === 'claude')
  }
  return catalog
}
