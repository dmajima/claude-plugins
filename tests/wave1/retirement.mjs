// ADR-036: the distribution check accepts one reviewed retirement, and only when the whole move is there.
// Each refusal names the condition behind it. A copy of the check without that condition must accept the same
// state, or the case would prove nothing.
import assert from 'node:assert/strict'
import { execFileSync, spawnSync } from 'node:child_process'
import { copyFileSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { repo, sandbox } from '../wave0/sandbox.mjs'

const home = sandbox('retirement-')
const root = join(home, 'market')
mkdirSync(root)
const native = join(repo, 'plugins/extension-toolkit/references/scripts/native')
const checker = join(native, 'check.mjs')
const source = readFileSync(checker, 'utf8')
const env = { PATH: process.env.PATH, SystemRoot: process.env.SystemRoot, HOME: home, GIT_CONFIG_NOSYSTEM: '1' }
const options = { cwd: root, encoding: 'utf8', env }
const git = (...args) => execFileSync('git', ['-c', 'core.hooksPath=disabled', '-c', 'user.name=Example',
  '-c', 'user.email=example@example.invalid', ...args], options).trim()

// A small marketplace with the names of the reviewed retirement. Links reach guide.md but neither script, and
// only local-design has evals, so that each case below breaks a single condition.
const both = ['claude', 'codex']
const catalogs = { claude: '.claude-plugin/marketplace.json', codex: '.agents/plugins/marketplace.json' }
const skill = (name, body = 'Example') => `---\nname: ${name}\ndescription: Example\n---\n\n${body}\n`
const common = { LICENSE: 'MIT License\n', 'README.md': '[MIT License](LICENSE)\n' }
const moved = {
  'references/guide.md': '# Guide\n',
  'references/scripts/setup/requirements.txt': 'example==1.0.0\n',
  'skills/bridge-mock/SKILL.md': skill('bridge-mock', '[Guide](../../references/guide.md)'),
  'skills/local-design/SKILL.md': skill('local-design'),
  'skills/local-design/evals/README.md': '# Evals\n',
  'skills/local-design/evals/case-01_status.md': '# Status\n',
  'skills/mock-capture/SKILL.md': skill('mock-capture'),
  'skills/mock-capture/references/scripts/capture/capture.py': 'pass\n'
}
// The guide may use the plain names or the spelling of either host.
const guide = [['', 'bridge-mock'], ['/', 'local-design'], ['$', 'mock-capture']]
  .map(([sign, name]) => `| \`${sign}design-bridge:${name}\` | \`${sign}project-harness:${name}\` |\n`)
const readme = rows => common['README.md'] + '\n| Before | Now |\n|---|---|\n' + rows.join('')
const before = {
  'design-bridge': { version: '0.8.0', files: { ...common, ...moved } },
  other: { version: '1.0.0', files: { ...common, 'skills/other/SKILL.md': skill('other') } },
  'project-harness': { version: '3.3.0', files: { ...common, 'skills/harness-project/SKILL.md': skill('harness-project') } }
}
const after = {
  other: before.other,
  'project-harness': { version: '4.0.0', files: { ...before['project-harness'].files, ...moved, 'README.md': readme(guide) } }
}

// Turn packages into files: manifests, bodies, both catalogues and the shared README table.
function render(packages) {
  const files = {}
  const entries = { claude: [], codex: [] }
  let table = '## プラグイン一覧\n\n| プラグイン | 説明 | バージョン | Codex CLI での導入 | Claude Code での導入 | 備考 |\n' +
    '|---|---|---|---|---|---|\n'
  for (const [name, { version, hosts = both, listed = both, meta = {}, files: body }] of Object.entries(packages)) {
    const path = 'plugins/' + name
    for (const host of hosts) {
      files[`${path}/.${host}-plugin/plugin.json`] = JSON.stringify({ name, version, license: 'MIT',
        ...(host === 'codex' ? { skills: './skills/' } : {}), ...meta[host] })
    }
    for (const [file, text] of Object.entries(body)) files[path + '/' + file] = text
    if (listed.includes('claude')) entries.claude.push({ name, source: './' + path, description: 'Example' })
    if (listed.includes('codex')) {
      entries.codex.push({ name, source: { source: 'local', path: './' + path }, category: 'Productivity',
        policy: { installation: 'AVAILABLE', authentication: 'ON_INSTALL' } })
    }
    const cell = (host, command) => listed.includes(host) ? `\`${command} ${name}@example-${host}-plugins\`` : '—'
    const commands = cell('codex', 'codex plugin add') + ' | ' + cell('claude', '/plugin install')
    if (listed.length) table += `| \`${name}\` | Example | ${version} | ${commands} | — |\n`
  }
  for (const host of both) files[catalogs[host]] = JSON.stringify({ name: `example-${host}-plugins`, plugins: entries[host] })
  return { ...files, 'README.md': table }
}
function save(files) {
  for (const path of ['plugins', '.claude-plugin', '.agents', 'README.md']) {
    rmSync(join(root, path), { recursive: true, force: true, maxRetries: 5 })
  }
  for (const [path, text] of Object.entries(files)) {
    mkdirSync(dirname(join(root, path)), { recursive: true })
    writeFileSync(join(root, path), text)
  }
}
let last
function commit(files) {
  const key = JSON.stringify(files)
  if (last?.key !== key) {
    save(files)
    git('add', '-A')
    git('commit', '-q', '--allow-empty', '-m', 'fixture')
    last = { key, sha: git('rev-parse', 'HEAD') }
  }
  return last.sha
}
// Commit the old state, then put the complete move in the working tree. Each function edits a copy first.
function prepare({ base = () => {}, now = () => {}, raw = () => {} } = {}) {
  const [old, current] = [structuredClone(before), structuredClone(after)]
  base(old)
  now(current)
  const sha = commit(render(old))
  const files = render(current)
  raw(files)
  save(files)
  return sha
}

const claim = 'Accepted retirement: design-bridge -> project-harness (ADR-036)'
const lines = text => text.split(/\r?\n/)
// One at a time: git diff may rewrite the index, and on Windows a second process then cannot read it.
const run = (tool, args) => spawnSync(process.execPath, [tool, '--root', root, ...args], options)
const counts = { accepted: 0, refused: 0 }
function accept(label, args, claims = [claim]) {
  const { status, stdout, stderr } = run(checker, args)
  assert.equal(status, 0, label + '\n' + stdout + stderr)
  assert.deepEqual(lines(stdout).filter(line => line.startsWith('Accepted')), claims, label)
  counts.accepted++
}
// The condition is a text in its only line of check.mjs, or a pair for one replacement. A refusal without one
// is stopped by more than one check, or by Git itself.
function refuse(label, args, message, condition) {
  const { status, stdout, stderr } = run(checker, args)
  assert.equal(status, 1, label + '\n' + stdout + stderr)
  if (message instanceof RegExp) assert.match(stderr, message, label)
  else assert.ok(lines(stderr).includes(message), `${label}\nexpected ${message}\n${stderr}`)
  assert.doesNotMatch(stdout, /^(Accepted|PASS)/m, label)
  counts.refused++
  if (!condition) return
  const copy = run(without(condition), args)
  assert.equal(copy.status, 0, `Another condition also stops: ${label}\n${copy.stdout}${copy.stderr}`)
  assert.match(copy.stdout, /^PASS/m, label)
}
const copies = new Map()
function without(condition) {
  const key = String(condition)
  if (!copies.has(key)) {
    const [from, to] = Array.isArray(condition) ? condition :
      [source.split('\n').filter(line => line.includes(condition)).join('\n'), '']
    assert.equal(source.split(from).length, 2, 'Expected one place in check.mjs: ' + key)
    const folder = join(home, 'copy-' + copies.size)
    mkdirSync(folder)
    for (const file of ['files.mjs', 'hook-events.json']) copyFileSync(join(native, file), join(folder, file))
    writeFileSync(join(folder, 'check.mjs'), source.replace(from, () => to))
    copies.set(key, join(folder, 'check.mjs'))
  }
  return copies.get(key)
}

// Another retirement needs its own review, ADR and cases here.
assert.deepEqual([...source.matchAll(/^  \['([^']+)', \{ into: '([^']+)'/gm)].map(match => match.slice(1)),
  [['design-bridge', 'project-harness']])
git('init', '--quiet')

let base = prepare()
accept('complete move', ['--base', base])
accept('abbreviated base', ['--base', base.slice(0, 7)])
accept('no base, so nothing to claim', [], [])
git('add', '-A')
git('commit', '-qm', 'retire')
accept('committed move', ['--base', base])
accept('no deletion after the retirement', ['--base', git('rev-parse', 'HEAD')], [])
last = undefined
base = prepare({ now({ 'project-harness': { files } }) {
  // The text of a file may change. References and evals may also get another name, and evals may be added.
  for (const path of Object.keys(files)) if (!/README|LICENSE/.test(path)) files[path] += '\nUpdated\n'
  const rename = (from, to) => { files[to] = files[from]; delete files[from] }
  rename('references/guide.md', 'references/local-guide.md')
  files['skills/bridge-mock/SKILL.md'] = files['skills/bridge-mock/SKILL.md'].replace('guide.md', 'local-guide.md')
  rename('skills/local-design/evals/case-01_status.md', 'skills/local-design/evals/case-02_status.md')
  files['skills/local-design/evals/case-03_register.md'] = '# Register\n'
} })
accept('renamed references and evals', ['--base', base])
base = prepare({
  base: all => { all['project-harness'] = structuredClone(after['project-harness']) },
  now: all => { all['project-harness'].version = '4.0.1' }
})
accept('skills copied before the base', ['--base', base])

const stop = reason => `Review deletion: design-bridge (${reason})`
const manifest = (name, host) => `plugins/${name}/.${host}-plugin/plugin.json`
const other = host => both.find(item => item !== host)
const lose = path => ({ now: all => { delete all['project-harness'].files[path] } })
const explain = rows => ({ now: all => { all['project-harness'].files['README.md'] = readme(rows) } })
const unexplained = names => stop('no old and new name on one line of plugins/project-harness/README.md: ' + names)
// The places in check.mjs that need more than the removal of one line.
const reviewed = ['requireThat(into, `Review deletion: ${name}`)', 'if (!into) return name']
const manifests = '[manifest(name, host), manifest(into, host)]'
const compared = 'for (const host of hosts) {\n      const file = manifest(name, host)'
const cases = [
  // Every other deletion
  ['another package goes too', { now: all => { delete all.other } }, 'Review deletion: other', reviewed],
  ['only another package goes', { now: all => { Object.assign(all, structuredClone(before)); delete all.other } },
    'Review deletion: other', reviewed],
  ...both.map(host => ['the old package goes from one host: ' + host, {
    now: all => { all['design-bridge'] = { ...before['design-bridge'], version: '0.8.1', hosts: [other(host)], listed: [other(host)] } }
  }, 'Removed manifest: ' + manifest('design-bridge', host),
  ['requireThat(current[host], `Removed manifest: ${file}`)', 'if (!current[host]) continue']]),

  // Files of the old package
  ...['skills/bridge-mock/SKILL.md', 'references/scripts/setup/requirements.txt', 'skills/mock-capture/references/scripts/capture/capture.py']
    .map(path => ['not moved: ' + path, lose(path), stop('not moved to project-harness: ' + path), 'not moved to']),
  ['a command is not moved', { base: all => { all['design-bridge'].files['commands/run.md'] = 'Run\n' } },
    stop('not moved to project-harness: commands/run.md'), 'not moved to'],
  ['a linked reference is not moved', lose('references/guide.md'), /ENOENT.*guide\.md/],
  ['an eval is not moved', lose('skills/local-design/evals/case-01_status.md'),
    stop('fewer evals in project-harness: local-design'), 'fewer evals in'],
  ['no eval of a skill is moved', { now: ({ 'project-harness': { files } }) => {
    for (const path of Object.keys(files)) if (path.includes('/evals/')) delete files[path]
  } }, stop('fewer evals in project-harness: local-design'), 'fewer evals in'],

  // Versions of the new package
  ['the version stays', { now: all => { all['project-harness'].version = '3.3.0' } },
    'Version did not increase: ' + manifest('project-harness', 'claude'), 'Version did not increase'],
  ['the version stays, and the skills were there before', {
    base: all => { all['project-harness'] = structuredClone(after['project-harness']) }
  }, 'Version did not increase: ' + manifest('project-harness', 'claude'), 'changed.add(into)'],
  ...both.flatMap(host => [
    ['the version stays on one host: ' + host, { base: all => { all['project-harness'].meta = { [host]: { version: '4.0.0' } } } },
      'Version did not increase: ' + manifest('project-harness', host), [compared, compared.replace('hosts', `['${other(host)}']`)]],
    ['the versions differ: ' + host, { now: all => { all['project-harness'].meta = { [host]: { version: '3.3.0' } } } },
      'Version mismatch: project-harness']
  ]),

  // Catalogues, README and folder as they are now
  ...both.flatMap(host => [
    ['the old entry stays: ' + host, { now: all => { all['design-bridge'] = { version: '0.8.0', hosts: [], listed: [host], files: {} } } },
      `Missing ${host} manifest: design-bridge`, ['requireThat(meta, `Missing ${host} manifest: ${name}`)', 'if (!meta) continue']],
    ['the new entry is missing: ' + host, { now: all => { all['project-harness'].listed = [other(host)] } },
      stop('project-harness not registered: ' + catalogs[host]), '${into} not registered'],
    ['the new package hides the skills: ' + host, {
      now: all => { all['project-harness'].meta = { [host]: { skills: './skills/harness-project' } } }
    }, stop('project-harness limits its skills: ' + manifest('project-harness', host)), 'limits its skills']
  ]),
  ['the old README row stays', { raw: files => {
    files['README.md'] += '| `design-bridge` | Example | 0.8.0 | `codex plugin add design-bridge@example-codex-plugins` | ' +
      '`/plugin install design-bridge@example-claude-plugins` | — |\n'
  } }, 'Stale README rows: claude', 'Stale README rows'],
  ['a file stays in the old folder', { now: all => { all['design-bridge'] = { hosts: [], listed: [], files: { 'notes.md': 'Old\n' } } } },
    'Missing manifest: design-bridge'],
  ['a plain file takes the place of the old folder', { raw: files => { files['plugins/design-bridge'] = 'project-harness' } },
    stop('still in plugins/'), 'still in plugins/'],

  // Migration guide of the new package
  ['no guide', explain([]), unexplained('bridge-mock, local-design, mock-capture'), 'no old and new name'],
  ['no guide for one skill', explain(guide.slice(0, 2)), unexplained('mock-capture'), 'no old and new name'],
  ['the names are on two lines', explain([guide[0], guide[1].replace(' | `', ' |\n| `'), guide[2]]),
    unexplained('local-design'), 'no old and new name'],
  ['only a longer name', explain([guide[0].replace('design-bridge:bridge-mock', 'design-bridge:bridge-mock-old'), ...guide.slice(1)]),
    unexplained('bridge-mock'), 'no old and new name'],

  // State of the base
  ...both.flatMap(host => [
    ['the base has no old manifest: ' + host, { base: all => { all['design-bridge'].hosts = [other(host)] } },
      stop('not in base: ' + manifest('design-bridge', host)), [manifests, '[manifest(into, host)]']],
    ['the base has no old entry: ' + host, { base: all => { all['design-bridge'].listed = [other(host)] } },
      stop('not registered in base: ' + catalogs[host]), 'not registered in base'],
    ['the base has no new manifest: ' + host, { base: all => { all['project-harness'].hosts = [other(host)] } },
      stop('not in base: ' + manifest('project-harness', host)), [manifests, '[manifest(name, host)]']]
  ]),
  ['the base has no new package', { base: all => { delete all['project-harness'] } },
    stop('not in base: ' + manifest('project-harness', 'claude')), [manifests, '[manifest(name, host)]']],
  ['the base has a skill that nobody reviewed', {
    base: all => { all['design-bridge'].files['skills/extra/SKILL.md'] = skill('extra') },
    now: all => { all['project-harness'].files['skills/extra/SKILL.md'] = skill('extra') }
  }, stop('skills in base differ from the review: bridge-mock, extra, local-design, mock-capture'), 'skills in base differ'],
  ['the base lacks a reviewed skill', { base: all => { delete all['design-bridge'].files['skills/bridge-mock/SKILL.md'] } },
    stop('skills in base differ from the review: local-design, mock-capture'), 'skills in base differ']
]
for (const [label, change, message, condition] of cases) refuse(label, ['--base', prepare(change)], message, condition)
// No condition of the retirement may lack a case.
const tried = cases.flatMap(([, , , condition]) => condition ? [condition].flat()[0] : [])
for (const line of lines(source).filter(line => line.includes(' need('))) {
  assert.ok(tried.some(text => line.includes(text)), 'No case for: ' + line)
}

// The base itself
base = prepare()
refuse('base HEAD', ['--base', 'HEAD'], 'Expected a base commit SHA', 'Expected a base commit SHA')
for (const value of ['', 'main', 'HEAD~1', base.slice(0, 6), base + '0', base + '^']) {
  refuse('base ' + (value || '(empty)'), ['--base', value], 'Expected a base commit SHA')
}
refuse('unknown base', ['--base', '0'.repeat(40)], /Command failed: git .*rev-parse --verify 0{40}/)
refuse('base that is not a commit', ['--base', git('rev-parse', 'HEAD^{tree}')], /Command failed: git .*rev-parse --verify/)
accept('complete move again', ['--base', base])
console.log(`PASS reviewed retirement: ${counts.accepted} accepted, ${counts.refused} refused, ` +
  `${copies.size} copies without one condition accept their cases`)
