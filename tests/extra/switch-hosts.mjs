// The switch from design-bridge 0.8.0 and project-harness 3.1.22 to the merged project-harness, and back, with the
// real CLIs in disposable profiles. Both hosts work on one synthetic project. No model is called: the only network
// peer is 127.0.0.1. Run: node tests/extra/switch-hosts.mjs
import assert from 'node:assert/strict'
import { execFileSync, spawnSync } from 'node:child_process'
import { cpSync, existsSync, mkdirSync, readFileSync, readdirSync, realpathSync, renameSync, writeFileSync } from 'node:fs'
import { dirname, join, sep } from 'node:path'
import { createHash } from 'node:crypto'
import { expand, inventory, profile } from '../wave0/probe.mjs'
import { repo, sandbox } from '../wave0/sandbox.mjs'
import { selected } from '../native/selection.mjs'

const legacy = '17dcc322850dc4f901dcdf73b135fb7a6765688b'
const hosts = ['claude', 'codex']
const catalogs = { claude: '.claude-plugin/marketplace.json', codex: '.agents/plugins/marketplace.json' }
const moved = ['bridge-mock', 'local-design', 'mock-capture']
const titles = { 'bridge-mock': '# 画面設計書から HTML モックを生成する', 'local-design': '# 設計書とモックの引き継ぎ',
  'mock-capture': '# 画面モックを PNG にする' }
const root = sandbox('switch-')
const json = file => JSON.parse(readFileSync(file, 'utf8'))
const sha256 = data => createHash('sha256').update(data).digest('hex')
const current = json(join(repo, 'plugins/project-harness/.claude-plugin/plugin.json')).version

// One marketplace folder that is replaced as a whole, as an update of its repository would.
const active = join(root, 'market')
function release(name, fill) {
  const dir = join(root, name)
  mkdirSync(dir)
  fill(dir)
  for (const file of Object.values(catalogs)) {
    const catalog = json(join(dir, file))
    catalog.plugins = catalog.plugins.filter(p => existsSync(join(dir, 'plugins', p.name)))
    writeFileSync(join(dir, file), JSON.stringify(catalog, null, 2) + '\n')
  }
  return dir
}
const releases = {
  old: release('old release', dir => execFileSync('tar', ['-xf', '-'], { cwd: dir, input: execFileSync('git', ['archive', legacy,
    ...Object.values(catalogs), 'plugins/project-harness', 'plugins/design-bridge'], { cwd: repo, maxBuffer: 64 * 1024 * 1024 }) })),
  new: release('new release', dir => { for (const path of [...Object.values(catalogs), 'plugins/project-harness']) cpSync(join(repo, path), join(dir, path), { recursive: true }) })
}
let shown
function publish(name) {
  if (shown) renameSync(active, releases[shown])
  renameSync(releases[name], active)
  shown = name
}
publish('old')

const profiles = Object.fromEntries(hosts.map(host => [host, profile(root, host, 'local')]))
// The catalogue that the packages come from. The old ones come from a second one after the rollback.
let suffix = ''
const ids = Object.fromEntries(hosts.map(host => [host, name => name + '@' + json(join(active, catalogs[host])).name + suffix]))
const legacyNames = Object.fromEntries(hosts.map(host => [host, 'design-bridge@' + json(join(active, catalogs[host])).name]))
// Where the host reads the plugin from.
function installed(host, name) {
  const { run, home } = profiles[host]
  if (host === 'claude') {
    const item = JSON.parse(run('plugin', 'list', '--json')).find(p => p.id === ids.claude(name))
    return item && { path: realpathSync(item.installPath), version: item.version, enabled: item.enabled, errors: item.errors ?? [] }
  }
  const base = join(home, '.codex/plugins/cache', ids.codex(name).split('@')[1], name)
  if (!existsSync(base)) return undefined
  const versions = readdirSync(base)
  assert.equal(versions.length, 1, 'One installed version: ' + versions)
  return { path: realpathSync(join(base, versions[0])), version: versions[0], enabled: true, errors: [] }
}
function add(host, name) {
  const { run } = profiles[host]
  if (host === 'codex') return run('plugin', 'add', ids.codex(name), '--json')
  return installed(host, name) ? run('plugin', 'update', ids.claude(name)) : run('plugin', 'install', ids.claude(name))
}
function refresh(host) {
  // A local Codex marketplace is read in place. Claude Code keeps its own copy of the catalogue.
  if (host === 'claude') profiles.claude.run('plugin', 'marketplace', 'update', ids.claude('x').split('@')[1])
}
const remove = (host, name) => profiles[host].run('plugin', host === 'claude' ? 'uninstall' : 'remove', name)
const expands = async (host, plugin, skill) => {
  const { cwd, env } = profiles[host]
  try {
    await expand(host, cwd, env, host === 'claude' ? [''] : [], plugin + ':' + skill, [JSON.stringify(titles[skill]).slice(1, -1)])
    return true
  } catch (error) {
    if (!/did not include the skill body/.test(error.message)) throw error
    return false
  }
}
// The skills and SessionStart handlers that the host offers.
async function offered(host) {
  const { cwd, env, run } = profiles[host]
  if (host === 'codex') {
    const { skills, hooks } = await inventory(cwd, env)
    assert.deepEqual([skills.errors, hooks.errors], [[], []])
    return { skills: skills.skills.filter(s => s.pluginId && s.enabled).map(s => s.name).sort(),
      starts: hooks.hooks.filter(h => h.eventName === 'sessionStart').length }
  }
  const listed = JSON.parse(run('plugin', 'list', '--json')).filter(p => !p.id.endsWith('@builtin') && p.enabled && !p.errors?.length)
  const found = { skills: [], starts: 0, commands: [] }
  for (const { id } of listed) {
    const details = run('plugin', 'details', id)
    const names = /Skills \(\d+\) +([^\n]+)/.exec(details)[1].split(',').map(name => name.trim())
    const plugin = id.split('@')[0]
    const skills = readdirSync(join(installed(host, plugin).path, 'skills'))
    found.skills.push(...names.filter(name => skills.includes(name)).map(name => plugin + ':' + name))
    found.commands.push(...names.filter(name => !skills.includes(name)).map(name => plugin + ':' + name))
    found.starts += /Hooks \((\d+)\)/.exec(details)[1] - 0
  }
  found.skills.sort()
  assert.deepEqual(found.commands.sort(), ['project-harness:define', 'project-harness:init', 'project-harness:update'])
  return found
}
const all = version => version === 'old' ?
  ['harness-define', 'harness-init', 'harness-project', 'harness-update'].map(name => 'project-harness:' + name) :
  selected('project-harness', json(join(repo, 'plugins/project-harness/.codex-plugin/plugin.json'))).sort()
const old = moved.map(name => 'design-bridge:' + name)

// The synthetic project, made with the installed old packages.
const project = join(root, '利用先 画面')
mkdirSync(project)
const git = (...args) => execFileSync('git', ['-c', 'core.hooksPath=disabled', '-c', 'core.autocrlf=false', '-c', 'user.name=Sample',
  '-c', 'user.email=sample@example.invalid', ...args], { cwd: project, env: profiles.codex.env, encoding: 'utf8' }).trim()
const put = (file, text) => { mkdirSync(dirname(join(project, file)), { recursive: true }); writeFileSync(join(project, file), text) }
const read = file => readFileSync(join(project, file), 'utf8')
function script(host, plugin, file, args, fail) {
  const { cwd, env } = profiles[host]
  const tool = join(installed(host, plugin).path, 'references/scripts', file)
  const result = spawnSync(process.execPath, [tool, ...args], { cwd, env, encoding: 'utf8' })
  assert.equal(result.status, fail ? 1 : 0, file + ' ' + args.join(' ') + ': ' + result.stderr)
  if (fail) return assert.match(result.stderr, fail)
  return JSON.parse(result.stdout)
}
const task = '20261225_01_画面'
const work = '.agent/.local/work/' + task
const screen = 'S001_login'
const state = '.agent/references/.sync-state.json'
const design = (host, plugin, action, revision, ...args) =>
  script(host, plugin, 'local-design.mjs', [action, '--root', project, '--task', task, '--screen', screen, '--revision', revision, ...args])
const check = host => script(host, 'project-harness', 'harness.mjs', ['check', '--root', project, '--host', 'both'])
const screens = (host, ...args) => script(host, 'project-harness', 'screens.mjs', [...args, '--root', project])
function apply(host, ...args) {
  const plan = screens(host, ...args)
  return screens(host, ...args, '--apply', '--expect', plan.plan)
}
function save(host, plugin, revision) {
  const plan = design(host, plugin, 'snapshot', revision)
  const saved = design(host, plugin, 'snapshot', revision, '--apply', '--expect', plan.sha256, '--expect-progress', plan.progressSha256)
  // The author hands the digest over in the progress of the task.
  const { sha } = script(host, 'project-harness', 'work.mjs', ['resume', '--root', project, '--task', task])
  script(host, 'project-harness', 'work.mjs', ['update', '--root', project, '--task', task, '--sha', sha, '--done', '第' + revision + '版を保存 ' + saved.sha256,
    '--next', '照合', '--status', '引き継ぎ待ち', '--artifact', saved.handoff, '--apply'])
  return saved.sha256
}

for (const host of hosts) {
  const { run } = profiles[host]
  console.log(host, run('--version'))
  run('plugin', 'marketplace', 'add', active)
  for (const name of ['project-harness', 'design-bridge']) add(host, name)
  assert.equal(installed(host, 'project-harness').version, '3.1.22')
  assert.equal(installed(host, 'design-bridge').version, '0.8.0')
  const { skills, starts } = await offered(host)
  assert.deepEqual([skills, starts], [[...all('old'), ...old].sort(), 1])
  assert.ok(await expands(host, 'design-bridge', 'local-design'))
}
git('init', '-q', '-b', 'sample')
put('src/login.js', 'export const login = () => {}\n')
git('add', '.')
git('commit', '-qm', 'product')
script('codex', 'project-harness', 'harness.mjs', ['init', '--root', project, '--host', 'both', '--threshold', '1', '--apply'])
put('.agent/references/specs/login-screen.md', '---\ntitle: ログイン\nsources: []\nstatus: agreed\nupdated: 2026-12-25\n---\n\n# ログイン\n\n会員だけが利用する。\n')
put('.agent/references/specs/README.md', read('.agent/references/specs/README.md') + '\n- [ログイン](login-screen.md)\n')
put('specs/screens/' + screen + '.md', '# ログイン画面\n\n会員番号と「続ける」。\n')
put('mocks/_tokens.html', '<style>:root{--main:#036}</style>\n')
put('mocks/_layout.html', '<main></main>\n')
put('mocks/' + screen + '.html', '<!doctype html><title>ログイン</title><button>続ける</button>\n')
git('add', '.')
git('commit', '-qm', 'old harness and design')
put(work + '/progress.md', `# 作業進捗\n\n- 目的・完了条件　画面の確認\n- 対象ブランチ／基準コミット　sample / ${git('rev-parse', 'HEAD')}\n- 状態　進行中\n`)
const before = git('rev-parse', 'HEAD')
const synced = json(join(project, state))
assert.equal(synced.harness_spec_version, '2.0')
const first = save('claude', 'design-bridge', '1')
const kept = readdirSync(join(project, work, 'design-S001_login-1')).map(name => [name, sha256(readFileSync(join(project, work, 'design-S001_login-1', name)))])
console.log('PASS old release: both packages, one SessionStart, a project and version 1 saved under the old name')

publish('new')
for (const host of hosts) {
  refresh(host)
  add(host, 'project-harness')
  assert.equal(installed(host, 'project-harness').version, current)
  // The old package is still installed here. Claude Code no longer loads what its catalogue does not list, and
  // Codex keeps loading it until it is removed. Either way the new names work and stay apart from the old ones.
  const { skills, starts } = await offered(host)
  assert.deepEqual([skills, starts], [host === 'claude' ? all('new') : [...all('new'), ...old].sort(), 1])
  assert.equal(await expands(host, 'design-bridge', 'local-design'), host === 'codex')
  if (host === 'claude') assert.match(installed(host, 'design-bridge').errors.join(' '), /not found in marketplace/)
  assert.equal(design(host, 'project-harness', 'verify', '1', '--expect', first).verified, true)

  // Without the old package: seven skills, each once, and the old names are gone.
  remove(host, legacyNames[host])
  assert.equal(installed(host, 'design-bridge'), undefined)
  const alone = await offered(host)
  assert.deepEqual([alone.skills, alone.starts], [all('new'), 1])
  assert.equal(alone.skills.length, 7)
  for (const skill of moved) assert.ok(await expands(host, 'project-harness', skill), host + ' ' + skill)
  assert.equal(await expands(host, 'design-bridge', 'local-design'), false)
}
console.log('PASS the merged package alone: seven skills, three commands, one SessionStart on each host')

// The operations of chapter 2 with the merged package only, passed between the hosts.
const drift = check('codex').drift
assert.equal(check('claude').drift, drift)
assert.equal(design('codex', 'project-harness', 'status', '1').files.mock.state, 'unchanged')
const registered = apply('claude', 'register', '--screen', screen + '=specs/login-screen.md', '--link')
assert.ok(registered.files.length)
assert.deepEqual(screens('codex', 'register', '--screen', screen + '=specs/login-screen.md', '--link').files, [])
assert.deepEqual({ ...json(join(project, state)), harness_spec_version: '2.0' }, synced)
assert.equal(json(join(project, state)).harness_spec_version, '2.1')
const { inputs } = screens('codex', 'check', '--screen', screen).screens[0]
apply('codex', 'record', '--screen', screen, '--mock', '--inputs', inputs)
assert.equal(screens('claude', 'check').screens[0].state, '記録時から変更なし')
git('add', '.')
git('commit', '-qm', 'register the screen')
// The document was not managed before this commit, so the links put into it count once.
for (const host of hosts) assert.equal(check(host).drift, drift + 1, host + ': the commit of the registration')
put('mocks/' + screen + '.html', read('mocks/' + screen + '.html').replace('続ける', '次へ'))
assert.ok(screens('codex', 'check').screens[0].findings.some(f => f.code === 'html-edited'))
git('commit', '-qam', 'mock only')
for (const host of hosts) assert.equal(check(host).drift, drift + 1, host + ': a design change counted as product drift')
const second = save('codex', 'project-harness', '2')
assert.notEqual(second, first)
for (const [revision, digest] of [['1', first], ['2', second]]) {
  assert.equal(design('claude', 'project-harness', 'verify', revision, '--expect', digest).verified, true)
}
assert.deepEqual(readdirSync(join(project, work, 'design-S001_login-1')).map(name =>
  [name, sha256(readFileSync(join(project, work, 'design-S001_login-1', name)))]), kept)
assert.match(read('.agent/references/specs/login-screen.md'), /^status: agreed$/m)
console.log('PASS registration, records, drift and versions between the hosts without the old package')

// Back to the old release. It refuses the new harness version, and works again once the registration is undone.
// The steps are those of README.md: the new package goes, and the old ones come from a catalogue of another name.
// Taking the marketplace away instead would uninstall every other plugin that Claude Code has from it.
const previous = join(root, 'old catalogue')
cpSync(releases.old, previous, { recursive: true })
for (const file of Object.values(catalogs)) {
  const catalog = json(join(previous, file))
  writeFileSync(join(previous, file), JSON.stringify({ ...catalog, name: catalog.name + '-old' }, null, 2) + '\n')
}
for (const host of hosts) remove(host, ids[host]('project-harness'))
suffix = '-old'
for (const host of hosts) {
  profiles[host].run('plugin', 'marketplace', 'add', previous)
  for (const name of ['project-harness', 'design-bridge']) add(host, name)
  assert.deepEqual([installed(host, 'project-harness').version, installed(host, 'design-bridge').version], ['3.1.22', '0.8.0'])
  script(host, 'project-harness', 'harness.mjs', ['check', '--root', project, '--host', 'both'], /Review harness version/)
}
git('checkout', '-q', before, '--', '.agent/references')
git('rm', '-q', '-r', '--', '.agent/references/design')
for (const host of hosts) {
  const { drift, threshold } = check(host)
  assert.equal(threshold, 1)
  // The old release counts every commit of the design files.
  assert.ok(drift >= 1)
  assert.equal(design(host, 'design-bridge', 'verify', '1', '--expect', first).verified, true)
  assert.equal(design(host, 'design-bridge', 'verify', '2', '--expect', second).verified, true)
  const { skills, starts } = await offered(host)
  assert.deepEqual([skills, starts], [[...all('old'), ...old].sort(), 1])
}
assert.deepEqual(json(join(project, state)), synced)
assert.equal(git('ls-files', '--', '.agent/.local/'), '')
for (const host of hosts) assert.ok(realpathSync(installed(host, 'design-bridge').path).startsWith(realpathSync(root) + sep))
console.log('PASS rollback: the old release, the harness of version 2.0 and both saved versions on each host', root)
