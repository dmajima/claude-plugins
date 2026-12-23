import { checkStandalone } from '../native/standalone.mjs'
// Isolate skill dispatch from commands and hooks. The separate loader
// suites use the original manifests and check real hook and dependency selection.
import assert from 'node:assert/strict'
import { cpSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { selected } from '../native/selection.mjs'
import { expand, profile } from '../wave0/probe.mjs'
import { repo, sandbox } from '../wave0/sandbox.mjs'

const host = process.argv[2]
assert.ok(['claude', 'codex'].includes(host))
const work = sandbox('dispatch-')
const base = join(work, 'catalog')
const { run, env, cwd } = profile(work, host, 'isolated')
console.log(run('--version'))
const market = host === 'codex' ? '.agents/plugins/marketplace.json' : '.claude-plugin/marketplace.json'
const manifest = '.' + host + '-plugin/plugin.json'
const read = file => JSON.parse(readFileSync(join(repo, file)))
const put = (file, object) => {
  mkdirSync(dirname(file), { recursive: true })
  writeFileSync(file, JSON.stringify(object))
}
const catalog = checkStandalone(repo, host)
put(join(base, market), catalog)
const cases = []
for (const { name } of catalog.plugins) {
  const path = join('plugins', name)
  const m = read(join(path, manifest))
  delete m.hooks
  delete m.commands
  put(join(base, path, manifest), m)
  cpSync(join(repo, path, 'skills'), join(base, path, 'skills'), { recursive: true })
}
run('plugin', 'marketplace', 'add', base)
for (const { name } of catalog.plugins) {
  const id = name + '@' + catalog.name
  const installed = host === 'codex' ? JSON.parse(run('plugin', 'add', id, '--json')).installedPath :
    (run('plugin', 'install', id), JSON.parse(run('plugin', 'list', '--json')).find(p => p.id === id).installPath)
  const root = join('plugins', name)
  for (const skill of selected(name, read(join(root, '.codex-plugin/plugin.json')))) {
    const entry = join('skills', skill.split(':')[1], 'SKILL.md')
    const body = readFileSync(join(installed, entry), 'utf8')
    assert.equal(body, readFileSync(join(repo, root, entry), 'utf8'))
    const title = body.match(/^# .+$/m)?.[0]
    assert.ok(title, skill)
    cases.push({ skill, title })
  }
}
assert.equal(cases.length, 90)
if (['--cases','--branches'].includes(process.argv[3])) {
  const { dispatchCases } = await import('../validation/dispatch-cases.mjs')
  const subset = process.argv[3] === '--branches' ? new Map(read('tests/business/branches.json')) : null
  await dispatchCases(host, cwd, env, cases, process.argv.slice(4), subset)
} else {
  await checkSkills()
}

async function checkSkills() {
  const failed = []
  for (const { skill, title } of cases) {
    if (process.argv[3] && !skill.startsWith(process.argv[3])) continue
    try {
      await expand(host, cwd, env, [], skill, [JSON.stringify(title).slice(1, -1)])
      console.log('PASS', skill)
    } catch (err) {
      failed.push(skill)
      console.error('FAIL', skill, err.message.slice(0, 120))
    }
  }
  assert.deepEqual(failed, [])
  console.log('PASS isolated skill dispatch', host, process.argv[3] || cases.length)
}
