import assert from 'node:assert/strict'
import { execFileSync, spawnSync } from 'node:child_process'
import { existsSync, mkdirSync, readFileSync, readdirSync, unlinkSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { sandbox, repo } from '../wave0/sandbox.mjs'
import { selected } from '../native/selection.mjs'

const root = sandbox('checks-')
const readRepo = path => JSON.parse(readFileSync(join(repo, path), 'utf8'))
const expected = {
  'convert-doc': 'doc-convert-html', 'extension-toolkit': 'native-toolkit',
  coding: 'project-conventions', maintenance: 'cleanup-workspace', 'project-harness': 'harness-project',
  'meeting-minutes': 'local-minutes', 'deep-test': 'local-report', 'deep-code-review': 'local-review',
  connector: 'local-preflight', 'session-usage': 'local-usage', 'skill-router': 'suggest-skill',
  'credentials-manager': 'local-vault', 'design-bridge': 'local-design', anaguma: 'orchestrator-audit'
}
const review = path => readFileSync(join(repo, 'plugins/extension-toolkit/skills/extension-review', path), 'utf8')
const checklist = review('references/checklists/hook.md')
assert.ok(checklist.includes('references/hosts/claude-code.md'))
const hostsDoc = readFileSync(join(repo, 'plugins/extension-toolkit/references/hosts/claude-code.md'), 'utf8')
for (const variable of ['CLAUDE_PLUGIN_ROOT', 'PLUGIN_ROOT']) assert.ok(hostsDoc.includes('${' + variable + '}'))
assert.ok(!checklist.includes('${PLUGIN_DIR}'))
assert.match(checklist, /H-7-1.*Bash.*PowerShell.*codex_advice/)
assert.match(review('references/checklist-selection.md'), /項目数 \| OK \| NG \| NA \| 未確認/)
assert.match(review('references/review-perspectives.md'), /APPROVE.*High 以上の未確認 0/)
assert.match(review('evals/case-29_missing_evidence.md'), /P-10-4.*未確認 1 件.*CONDITIONAL_APPROVE/)
assert.match(review('evals/case-30_not_applicable.md'), /P-10-4.*NA 1 件.*APPROVE/)
const entries = readRepo('.claude-plugin/marketplace.json').plugins
const claude = entries.map(p => p.name)
const marketDoc = readFileSync(join(repo, 'README.md'), 'utf8')
assert.deepEqual(marketDoc.match(/^## .*プラグイン一覧$/gm), ['## プラグイン一覧'])
const table = marketDoc.split('## プラグイン一覧')[1].split('\n## ')[0]
const records = table.split(/\r?\n/).filter(line => line.startsWith('| `')).map(line => line.split('|').slice(1, -1).map(cell => cell.trim()))
assert.equal(records.length, claude.length)
for (const id of claude) {
  const record = records.find(cells => cells[0] === '`' + id + '`')
  assert.equal(record?.length, 6, id)
  assert.ok(record[1] && record[5].includes('(plugins/' + id + '/README.md)'))
  assert.equal(record[2], readRepo('plugins/' + id + '/.codex-plugin/plugin.json').version)
  assert.equal(record[3], '`codex plugin add ' + id + '@' + readRepo('.agents/plugins/marketplace.json').name + '`')
  assert.equal(record[4], '`/plugin install ' + id + '@' + readRepo('.claude-plugin/marketplace.json').name + '`')
}
assert.deepEqual(readRepo('.agents/plugins/marketplace.json').plugins.map(p => p.name).sort(), Object.keys(expected).sort())
for (const [name, skill] of Object.entries(expected)) {
  assert.ok(claude.includes(name))
  const cx = readRepo(`plugins/${name}/.codex-plugin/plugin.json`)
  assert.ok(selected(name, cx).includes(name + ':' + skill))
  const cc = readRepo('plugins/' + name + '/.claude-plugin/plugin.json')
  assert.equal(entries.find(p => p.name === name).description, cc.description, 'Stale catalog description: ' + name)
  assert.equal(cx.hooks, cc.hooks ? './adapters/codex.json' : undefined)
}
assert.equal(readRepo('plugins/extension-toolkit/.claude-plugin/plugin.json').hooks, './adapters/claude-code.json')
assert.equal(readRepo('plugins/project-harness/.claude-plugin/plugin.json').hooks, './adapters/claude-code.json')
assert.equal(readRepo('plugins/skill-router/.claude-plugin/plugin.json').hooks, './adapters/claude-code.json')
for (const name of ['maintenance', 'skill-router', 'credentials-manager', 'design-bridge']) {
  assert.equal(readRepo(`plugins/${name}/.claude-plugin/plugin.json`).commands, './adapters/claude-commands/')
  const commands = join(repo, 'plugins', name, 'commands')
  assert.ok(!existsSync(commands) || !readdirSync(commands).length)
}
for (const name of ['credentials-manager', 'design-bridge']) {
  assert.equal(readRepo(`plugins/${name}/.claude-plugin/plugin.json`).hooks, './adapters/claude-code.json')
  assert.ok(!existsSync(join(repo, 'plugins', name, 'hooks/hooks.json')))
}
const scripts = join(repo, 'plugins/extension-toolkit/references/scripts/native')
const env = { PATH: process.env.PATH, SystemRoot: process.env.SystemRoot, HOME: root, GIT_CONFIG_NOSYSTEM: '1' }
const options = { cwd: root, encoding: 'utf8', env }
const git = (...args) => execFileSync('git', ['-c', 'core.hooksPath=disabled', ...args], options).trim()
const load = file => readFileSync(join(root, file), 'utf8')
function save(file, text) {
  mkdirSync(dirname(join(root, file)), { recursive: true })
  writeFileSync(join(root, file), text)
}
function generate(...args) {
  return execFileSync(process.execPath, [join(scripts, 'scaffold.mjs'), ...args, '--apply'], options)
}
function check(pattern, ...args) {
  const run = spawnSync(process.execPath, [join(scripts, 'check.mjs'), ...args], options)
  assert.equal(run.status, pattern ? 1 : 0, run.stdout + run.stderr)
  if (pattern) assert.match(run.stderr, pattern)
}
git('init', '--quiet')
const partial = '/.agent/.local/\n!/.agent/.local/\nprogress.md'
for (const rule of ['/.agent/', '/.agent/.local/\n!/.agent/.local/', partial]) {
  save('.gitignore', rule + '\n')
  assert.throws(() => generate('init-project'), /Expected create/)
  assert.ok(!existsSync(join(root, '.agent')))
  assert.equal(load('.gitignore'), rule + '\n')
}
save('.gitignore', '')
generate('create', '--name', 'demo', '--author', 'Example', '--description', 'デモ')
generate('register', '--name', 'demo', '--host', 'both', '--marketplace', 'example')
assert.ok(!existsSync(join(root, '.agent')))
// A marketplace may itself have a project. Its files are independent fixtures.
save('.gitignore', '/.agent/.local/\n')
save('.agent/project.md', 'existing project\n')
save('.agent/references/README.md', 'existing documents\n')
save('.gitignore', '/.agent/\n')
check(null)
save('.gitignore', '/.agent/.local/\n')
const sync = '.agent/references/.sync-state.json'
save(sync, 'project-owned baseline\n')
generate('sync-readme', '--name', 'demo', '--host', 'both')
assert.equal(load(sync), 'project-owned baseline\n')
assert.equal(load('.agent/references/README.md'), 'existing documents\n')
assert.ok(!existsSync(join(root, '.agent/references/progress-template.md')))
git('add', '.')
git('-c', 'user.name=Example', '-c', 'user.email=example@example.invalid', 'commit', '-qm', 'baseline')
const base = git('rev-parse', 'HEAD')
check(null)
save('.gitignore', '/.agent/\n')
unlinkSync(join(root, '.agent/project.md'))
check(/Tracked files in ignored/)
save('.agent/project.md', 'existing project\n')
save('.gitignore', '/.agent/.local/\n')
const dir = 'plugins/demo/'
env.GIT_DIR = join(root, 'unrelated')
env.GIT_INDEX_FILE = join(root, 'unrelated-index')
check(null, '--base', base)
delete env.GIT_DIR
delete env.GIT_INDEX_FILE
save(dir + 'untracked.md', 'new')
check(/Version did not increase/, '--base', base)
unlinkSync(join(root, dir + 'untracked.md'))
const cx = dir + '.codex-plugin/plugin.json'
const cc = dir + '.claude-plugin/plugin.json'
const skill = dir + 'skills/demo/SKILL.md'
const catalog = '.agents/plugins/marketplace.json'
const mutations = [
  ...['dependencies', 'allowCrossMarketplaceDependenciesOn'].flatMap(key => [
    ...[cx, catalog].map(file => [file, s => JSON.stringify({ ...JSON.parse(s), [key]: ['extra'] }), /Claude dependency field in Codex/]),
    [catalog, s => { const m = JSON.parse(s); m.plugins[0][key] = []; return JSON.stringify(m) }, /Claude dependency field in Codex/]
  ]),
  [catalog, s => JSON.stringify({ ...JSON.parse(s), version: '1.0.0' }), /Catalog version/],
  ['.claude-plugin/marketplace.json', s => { const m = JSON.parse(s); delete m.plugins[0].description; return JSON.stringify(m) }, /Missing catalog description/],
  ...[true, false].map(root => ['.claude-plugin/marketplace.json', s => {
    const m = JSON.parse(s)
    const target = root ? m : m.plugins[0]
    target.dependencies = ['unknown']
    return JSON.stringify(m)
  }, /Declare dependencies in plugin.json/]),
  [cx, s => s.replace('0.1.0', '0.1.1'), /Version mismatch/],
  [cc, s => JSON.stringify({ ...JSON.parse(s), skills: './missing/' }), /Unexpected Claude skills path/],
  [cc, s => JSON.stringify({ ...JSON.parse(s), skills: ['./skills/demo', './skills/missing'] }), /missing|Missing|ENOENT/],
  [cc, s => JSON.stringify({ ...JSON.parse(s), skills: [] }), /Empty Claude skills/],
  [cc, s => JSON.stringify({ ...JSON.parse(s), allowCrossMarketplaceDependenciesOn: ['extra'] }), /Set dependency permissions/],
  [cc, s => JSON.stringify({ ...JSON.parse(s), dependencies: [{ name: 'demo', marketplace: 'extra' }] }), /Missing allowed marketplace/],
  ...[null, 'tool', {}, true].map(dependencies =>
    [cc, s => JSON.stringify({ ...JSON.parse(s), dependencies }), /Invalid dependencies/]),
  ...[null, '', ' ', 12, [], { marketplace: 'other' }, { name: ' ', marketplace: 'other' },
    { name: 'sample', marketplace: null }, { name: 'sample', marketplace: ' ' }, { name: 'sample', version: 1 }]
    .map(dep => [cc, s => JSON.stringify({ ...JSON.parse(s), dependencies: [dep] }), /Invalid dependency entry/]),
  ...['other', { name: 'other' }, { name: 'other', marketplace: 'example-claude-plugins' }, 'demo']
    .map(dep => [cc, s => JSON.stringify({ ...JSON.parse(s), dependencies: [dep] }), /Unresolved local dependency/]),
  [cc, s => s.replace('MIT', 'other'), /license mismatch/],
  [cx, s => s.replace('"demo"', '"other"'), /Name/],
  [catalog, s => s.replace('plugins/demo', 'plugins/other'), /Invalid source/],
  [catalog, s => s.replace('"local"', '"url"'), /Invalid source/],
  [catalog, s => s.replace('"AVAILABLE"', '"INSTALLED_BY_DEFAULT"'), /Invalid source/],
  [catalog, s => { const m = JSON.parse(s); m.plugins.push(m.plugins[0]); return JSON.stringify(m) }, /Duplicate/],
  [skill, s => s + '\nCLAUDE_PLUGIN_ROOT', /Host-specific/],
  ...['$CODEX_HOME', '${PLUGIN_ROOT}', '.codex/settings', 'CLAUDE_CONFIG_DIR'].map(dep =>
    [dir + 'references/procedures.md', s => s + '\n' + dep, /Host-specific/]),
  [skill, s => s + '\n[escape](../../../other.md)', /Invalid path/],
  [skill, s => s + '\n[missing](missing.md)', /ENOENT/],
  [cc, s => JSON.stringify({ ...JSON.parse(s), hooks: './adapters/codex.json' }), /Unexpected hook/],
  ['README.md', s => s.replace('0.1.0', '9.1.0'), /README mismatch/],
  ['.gitignore', () => '', /Missing/],
  ['.gitignore', () => '/.agent/\n', /Tracked files in ignored/],
  ['.gitignore', () => partial + '\n', /check-ignore/],
  ['.gitignore', s => s + '/.agent/references/README.md\n', /Ignored harness/]
]
for (const [file, change, pattern] of mutations) {
  const prior = load(file)
  save(file, change(prior))
  check(pattern)
  save(file, prior)
}
save(skill, load(skill) + '\nExample: `![image](placeholder)`\n')
check(null)
save(skill, load(skill) + '\nUpdated\n')
check(/Version did not increase/, '--base', base)
for (const next of ['0.0.9', '0.2.0']) {
  for (const file of [cx, cc]) {
    const m = JSON.parse(load(file))
    save(file, JSON.stringify({ ...m, version: next }))
  }
  generate('register', '--name', 'demo', '--host', 'both')
  check(next === '0.0.9' ? /Version did not increase/ : null, '--base', base)
}
for (const folder of ['commands', 'adapters/claude-commands']) {
  const file = dir + folder + '/demo.md'
  const original = load(cc)
  save(cc, JSON.stringify({ ...JSON.parse(original), commands: './' + folder + '/' }))
  save(file, 'example')
  assert.throws(() => generate('add-skill', '--name', 'demo', '--skill', 'demo', '--description', '例'), /collide/)
  check(/collide/)
  unlinkSync(join(root, file))
  save(cc, original)
}
const shared = load(skill)
for (const host of ['claude-code', 'codex']) {
  const companion = 'references/hosts/' + host + '.md'
  save(skill, shared + '\n[host](../../' + companion + ')\n')
  check(/ENOENT|Missing/)
  save(dir + companion, host === 'codex' ? 'CODEX_HOME' : 'CLAUDE_PLUGIN_ROOT')
  check(null)
  save(skill, shared)
}
const hooks = { hooks: { Stop: [{ hooks: [{ type: 'command', command: 'bash "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/example.sh"' }] }] } }
const adapter = dir + 'adapters/claude-code.json'
save(adapter, JSON.stringify(hooks))
check(/Unexpected hook/)
save(cc, JSON.stringify({ ...JSON.parse(load(cc)), hooks: './adapters/claude-code.json' }))
check(/Invalid claude hook/)
hooks.hooks.Stop[0].hooks[0].shell = 'bash'
save(adapter, JSON.stringify(hooks))
check(/Invalid hook timeout/)
hooks.hooks.Stop[0].hooks[0].timeout = 10
save(adapter, JSON.stringify(hooks))
check(/Missing script/)
save(dir + 'references/scripts/hooks/example.sh', 'exit 0\n')
check(null)
// ADR-035: only a Claude Code bash hook may start its script with "$BASH" or "$BASH" -p. Exactly these spellings.
const entry = hooks.hooks.Stop[0].hooks[0]
const tail = ' "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/example.sh"'
const own = '"$BASH"' + tail
const privileged = '"$BASH" -p' + tail
for (const [command, shell, pattern] of [
  [own, 'bash', null],
  [privileged, 'bash', null],
  ...['"${BASH}"', '$BASH', "'$BASH'", '"$BASH" -x', '"$BASH" ', '"${BASH}" -p', '$BASH -p', '"$BASH" -p -p',
    '"$BASH" -p ', '"$BASH"  -p', '"$BASH" -x -p', '"$BASH" -p -x', '"$BASH" -P'].map(head => [head + tail, 'bash', /Invalid claude hook/]),
  ...[own, privileged].map(command => [command + ' extra', 'bash', /Invalid claude hook/]),
  ...['"$BASH"', '"$BASH" -p'].map(head => [head + ' "${PLUGIN_ROOT}/references/scripts/hooks/example.sh"', 'bash', /Invalid claude hook/]),
  ...[own, privileged].flatMap(command => [[command, undefined, /Invalid claude hook/], [command, 'powershell', /Invalid claude hook/]]),
  ['"$BASH" -p "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/missing.sh"', 'bash', /Missing script/]
]) {
  save(adapter, JSON.stringify({ hooks: { Stop: [{ hooks: [{ ...entry, command, shell }] }] } }))
  check(pattern)
}
save(adapter, JSON.stringify(hooks))
const codexHooks = dir + 'adapters/codex.json'
const codexManifest = load(cx)
save(cx, JSON.stringify({ ...JSON.parse(codexManifest), hooks: './adapters/codex.json' }))
for (const head of ['"$BASH"', '"$BASH" -p']) {
  save(codexHooks, JSON.stringify({ hooks: { Stop: [{ hooks: [{ type: 'command', timeout: 10,
    command: head + ' "${PLUGIN_ROOT}/references/scripts/hooks/example.sh"' }] }] } }))
  check(/Invalid codex hook/)
}
unlinkSync(join(root, codexHooks))
save(cx, codexManifest)
check(null)
save(adapter, JSON.stringify({ hooks: { SessionStrat: hooks.hooks.Stop } }))
check(/Unverified claude hook event: SessionStrat/)
save(adapter, JSON.stringify(hooks))
const local = '.agent/.local/work/sample/progress.md'
save(local, 'local sample')
git('add', '-f', '--', local)
check(/Tracked/)
git('rm', '--cached', '-q', '--', local)
save(dir + 'hooks/hooks.json', JSON.stringify(hooks))
check(/Ambiguous implicit/)
save(dir + 'plugin.json', '{}')
check(/Conflicting root/)
console.log('PASS static checks, negative cases and Git version comparison')
