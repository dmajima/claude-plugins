import { checkStandalone } from '../native/standalone.mjs'
// The only network peer used by the model fixture is 127.0.0.1.
// Run with node tests/business/run.mjs <python> <bash> [--native] [suite ...]
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { cpSync, existsSync, mkdirSync, readFileSync, realpathSync, readdirSync, symlinkSync, unlinkSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve, sep } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { sandbox, repo } from '../wave0/sandbox.mjs'
import { profile } from '../wave0/probe.mjs'
import { scenarios } from '../validation/dispatch-cases.mjs'
import { execute } from './transport.mjs'

const groups = {
  coding: ['coding', 'project-harness', 'skill-router'],
  toolkit: ['extension-toolkit'],
  documents: ['convert-doc', 'meeting-minutes'],
  quality: ['deep-code-review', 'deep-test'],
  services: ['connector', 'credentials-manager', 'design-bridge', 'maintenance']
}
const [py, sh, ...opts] = process.argv.slice(2)
const native = opts.includes('--native')
const suites = opts.filter(x => x !== '--native')
if (!suites.length) suites.push(...Object.keys(groups))
assert.ok(suites.every(k => Object.hasOwn(groups, k)) && new Set(suites).size === suites.length)
const python = resolve(py), bash = resolve(sh)
assert.match(python, /[\\/]workspace[\\/]\.venv[\\/](Scripts|bin)[\\/]python(\.exe)?$/i)
assert.ok(existsSync(python) && existsSync(bash))
const read = path => JSON.parse(readFileSync(path, 'utf8'))
const put = (file, data) => {
  mkdirSync(dirname(file), { recursive: true })
  writeFileSync(file, JSON.stringify(data), { flag: 'wx' })
}
const entries = read(fileURLToPath(new URL('./cases.json', import.meta.url)))
const ids = entries.map(([id])=>id)
assert.equal(new Set(ids).size, ids.length)
assert.equal(ids.length, 838)
for (const [level, count] of Object.entries({ component: 252, workflow: 25, pending: 561 })) {
  assert.equal(entries.filter(row => row[1] === level).length, count, 'Reassess business scope: ' + level)
}
const cases = entries.map(([id,level,digest]) => {
  assert.ok(['pending','component','workflow'].includes(level))
  const [plugin, sub, leaf, extra] = id.split('/')
  assert.ok(!extra && /^[\w-]+\/(?:[\w-]+\/)?\d+_[\w-]+$/.test(id), id)
  const slug = leaf ? plugin + '/skills/' + sub : plugin
  assert.ok(leaf || plugin === 'meeting-minutes')
  const file = 'plugins/' + slug + '/evals/case-' + (leaf || sub) + '.md'
  const skill = plugin + ':' + (leaf ? sub : 'minutes-composer')
  const body = readFileSync(join(repo, file), 'utf8').replaceAll('\r\n', '\n')
  assert.match(body, /^## 入力/m, file)
  assert.match(body, /^## 期待/m, file)
  assert.equal(Object.values(groups).filter(g => g.includes(plugin)).length, 1)
  assert.equal(createHash('sha256').update(body).digest('hex'),digest,'Reassess changed case: '+id)
  return {file,skill,digest,level}
})

// Scan from the marketplace side too. Reclassify additions and deletions explicitly.
// These additional decision examples have their own inputs and outcomes. Keep them
// separate from the measured component/workflow suite and the original 260 examples.
const supplemental = new Map(read(fileURLToPath(new URL('./branches.json', import.meta.url))))
assert.equal(supplemental.size, 99)
// anaguma 0.1.0 stops before a diagnosis on Codex, so its examples have no two-host
// business observation. Pin their count and file list apart from the original 260.
const separate = { anaguma: [114, 'b315ff06eeada1589ed12a79f542c65072d7b2c18dd6f523ef3e4d4e9f28e3c4'] }
const owner = file => file.split('/')[1]
const inventory = scenarios()
assert.equal(inventory.length, cases.length + supplemental.size + 260 +
  Object.values(separate).reduce((sum, [count]) => sum + count, 0), 'Reconcile all non-runnable examples')
for (const [file, digest] of supplemental) {
  assert.ok(!cases.some(c=>c.file===file), file)
  assert.equal(inventory.find(c=>c.file===file)?.digest, digest, 'Reassess new branch: '+file)
  const body = readFileSync(join(repo,file), 'utf8')
  for (const label of ['入力','期待動作','期待出力','分岐の根拠','関連ケース']) {
    assert.ok(body.split(/\r?\n/).some(line=>line.startsWith('## '+label)), file+' '+label)
  }
  const index = readFileSync(join(repo,dirname(file),'README.md'), 'utf8').split(/\r?\n/)
  const leaf = file.split('/').at(-1)
  const rows = index.filter((row,i)=>row.startsWith('| ') && row.includes(leaf) && index[i-1]?.startsWith('|'))
  assert.equal(rows.length,1,'Expected one indexed row in the evaluation table: '+file)
}
const unlisted = inventory.map(r=>r.file).filter(f=>!supplemental.has(f) && !cases.some(c=>c.file===f))
for (const [name, [count, digest]] of Object.entries(separate)) {
  const files = unlisted.filter(f=>owner(f)===name)
  assert.equal(files.length,count,'Reconcile the separate evaluation inventory: '+name)
  assert.equal(createHash('sha256').update(files.join('\n')).digest('hex'),digest,'Unclassified or removed evaluation example: '+name)
}
const other = unlisted.filter(f=>!Object.hasOwn(separate,owner(f)))
assert.equal(other.length,260,'Reconcile the non-business evaluation inventory')
assert.equal(createHash('sha256').update(other.join('\n')).digest('hex'),
  '6f3a624a2c59cb3bf9efd18171c93dca467bfd10af421ccb152cd1c6a9267676','Unclassified or removed evaluation example')
const base = sandbox('biz-')
console.log('RUN', base)
const src = join(base, 'market')
const names = suites.flatMap(k => groups[k])
const drivers = join(base,'drivers')
cpSync(join(repo,'tests/business'),drivers,{recursive:true})
const fingerprint=()=>{
  const hash=createHash('sha256')
  for(const folder of [drivers,src]) {
    for (const rel of readdirSync(folder,{recursive:true,withFileTypes:true})
      .filter(e=>e.isFile()).map(e=>join(e.parentPath,e.name)).sort()) {
      const data=readFileSync(rel)
      hash.update(JSON.stringify([rel.slice(folder.length).replaceAll('\\','/'),data.length])).update(data)
    }
  }
  return hash.digest('hex')
}
let links=true
try {
  const link=join(base,'test-link')
  symlinkSync(join(drivers,'cases.json'),link,'file')
  unlinkSync(link)
} catch(error) {
  if (!['EPERM','EACCES','ENOSYS'].includes(error.code)) throw error
  links=false
}
const skipped = new Map()
const selectedCases=cases.filter(c=>suites.some(s=>groups[s].includes(c.file.split('/')[1])))
for (const c of selectedCases) {
  if (c.level==='pending') skipped.set(c.file,'pending')
  else if (!process.env.DOCUMENTS_CHROMIUM && (c.file.includes('/doc-convert-pdf/') && !c.file.includes('case-15_') ||
    c.file.endsWith('case-13_capture_partial_failure.md'))) skipped.set(c.file,'no-browser')
  else if (!links && c.file.endsWith('case-60_symlink_output_rejected.md')) skipped.set(c.file,'no-symlink')
}
for (const host of ['codex','claude']) {
  const file = host === 'codex' ? '.agents/plugins/marketplace.json' : '.claude-plugin/marketplace.json'
  const catalog = read(join(repo, file))
  catalog.plugins = catalog.plugins.filter(p => names.includes(p.name))
  assert.equal(catalog.plugins.length, names.length)
  put(join(src, file), catalog)
}
for (const name of names) {
  const dest = join(src, 'plugins', name)
  cpSync(join(repo, 'plugins', name), dest, { recursive: true })
}
for (const host of ['claude', 'codex']) checkStandalone(src, host)

const snapshot=fingerprint()
console.log('SNAPSHOT',snapshot)
const versions={}
async function testHost(host) {
  const { cwd, env, home, run } = profile(base, host, 'local')
  // The CLI fixture is itself a Git repository. Its synthetic home and the
  // per-suite homes must satisfy the same storage boundary as real projects.
  writeFileSync(join(cwd,'.gitignore'),'/home/\n/tmp/\n/*/home/\n/*/tmp/\n',{flag:'wx'})
  const codex = host === 'codex'
  const version = run('--version')
  versions[host]={version,plugins:{}}
  const market = read(join(src, codex ? '.agents/plugins/marketplace.json' : '.claude-plugin/marketplace.json'))
  const installed = {}
  run('plugin','marketplace','add',src)
  for (const name of names) {
    const id = name + '@' + market.name
    const path = codex ? JSON.parse(run('plugin','add',id,'--json')).installedPath :
      (run('plugin','install',id),JSON.parse(run('plugin','list','--json')).find(p => p.id === id && p.enabled)?.installPath)
    assert.ok(path && realpathSync(path).startsWith(home + sep), id)
    installed[name] = realpathSync(path)
    const manifest = '.' + host + '-plugin/plugin.json'
    versions[host].plugins[name]=read(join(path,manifest)).version
    assert.deepEqual(read(join(path, manifest)), read(join(src, 'plugins', name, manifest)))
  }
  console.log('INSTALLED', host, version, Object.keys(installed).length)
  const output = {}
  for (const suite of suites) {
    // Keep Chromium's SingletonSocket below the Linux socket path limit. Use a
    // short isolated project so tmp is still inside the CLI's writable directory.
    const short = process.platform === 'linux' && process.env.DOCUMENTS_CHROMIUM &&
      ['documents','services'].includes(suite)
    const path = short ? join(base, (codex ? 'x' : 'c') + suites.indexOf(suite)) : join(cwd, suite)
    mkdirSync(path)
    if (short) {
      execFileSync('git',['init','-q'],{cwd:path,env})
      writeFileSync(join(path,'.gitignore'),'/home/\n/tmp/\n',{flag:'wx'})
    }
    const work = join(path, 'work')
    const local = join(path, 'home')
    mkdirSync(work)
    mkdirSync(local)
    const tmp = join(path,'tmp')
    mkdirSync(tmp)
    // No real user home, service tokens, profile, credentials or Git config passed to the scripts.
    const childEnv = { ...env, HOME: local, USERPROFILE: local, APPDATA: local, LOCALAPPDATA: local,
      XDG_CONFIG_HOME: join(local,'config'), XDG_CACHE_HOME: join(local,'cache'),
      TMP: tmp, TEMP: tmp, TMPDIR: tmp, GIT_CONFIG_GLOBAL: join(local,'gitconfig'), GIT_CEILING_DIRECTORIES: path,
      GIT_TERMINAL_PROMPT: '0', GIT_ALLOW_PROTOCOL: 'file', PYTHONUTF8:'1', PYTHONIOENCODING:'utf-8',
      PYTHONDONTWRITEBYTECODE:'1', VIRTUAL_ENV:dirname(dirname(python)),
      ...(codex ? {CODEX_HOME:join(local,'.codex')} : {CLAUDE_CONFIG_DIR:join(local,'.claude')}) }
    if (process.env.DOCUMENTS_CHROMIUM) {
      childEnv.DOCUMENTS_CHROMIUM = realpathSync(process.env.DOCUMENTS_CHROMIUM)
    }
    const selected = cases.filter(r => groups[suite].includes(r.file.split('/')[1]))
    for (const { file,skill } of selected) {
      const [name,sub] = skill.split(':')
      const rel = file.split('/').slice(2).join('/')
      for (const source of [rel,'skills/'+sub+'/SKILL.md']) {
        assert.deepEqual(readFileSync(join(installed[name],source)),readFileSync(join(src,'plugins',name,source)))
      }
    }
    const context = { host, suite, installed, root: work, env: childEnv, python, bash, cases: selected }
    // Only this fixed, locally authored module is executable. The cases are inert data.
    const module = pathToFileURL(join(drivers,'driver.mjs')).href
    const driver = join(path,'business.mjs')
    writeFileSync(driver, 'import { drive } from ' + JSON.stringify(module) + '\nawait drive(' + JSON.stringify(context) + ')\n', {flag:'wx'})
    const receipt = await execute({host, env, cwd:path, native})
    const buf = readFileSync(join(path,'results.json'))
    const hash = createHash('sha256').update(buf).digest('hex')
    assert.ok(receipt.includes('COMPLETED_' + hash), host+' did not return the actual result digest')
    const rows = JSON.parse(buf)
    const expected=selected.filter(c=>!skipped.has(c.file)).map(c=>[c.file,c.level,c.digest])
    assert.ok(expected.length)
    assert.deepEqual(rows.map(r=>[r.file,r.level,r.source]),expected,'Unexpected or missing observations: '+suite)
    output[suite] = rows
    console.log('RESULT',host,suite,rows.length,hash)
  }
  return output
}
const results = {}
for (const host of ['claude','codex']) results[host] = await testHost(host)
for (const suite of suites) {
  assert.deepEqual(results.codex[suite], results.claude[suite], suite + ' divergent observations')
}
const rows = Object.values(results.codex).flat()
assert.equal(fingerprint(),snapshot,'Test distribution changed during execution')
assert.equal(rows.length + skipped.size,selectedCases.length)
assert.deepEqual(versions.claude.plugins,versions.codex.plugins)
put(join(base,'equivalence.json'), {native,suites,snapshot,versions,external:[],planned:selectedCases.length,
  skipped:Object.fromEntries(skipped),cases:rows})
console.log('SCOPE',selectedCases.length,'observed',rows.length,'not measured',skipped.size)
console.log('PASS', native ? 'native tools' : 'installed packages', rows.length, 'matching observations')
