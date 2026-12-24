// Projects made with project-harness 3.1.22 and design-bridge 0.8.0 keep working with the plugins of today.
// node tests/harness/compat.mjs [absolute path of bash] [--harness <plugin folder>] [--design <plugin folder>]
// The expected values come from those versions. Never take them from a newer one: tests/fixtures/projects/README.md.
import assert from 'node:assert/strict'
import { execFileSync, spawnSync } from 'node:child_process'
import { existsSync, mkdirSync, readFileSync, readdirSync } from 'node:fs'
import { delimiter, dirname, join, resolve } from 'node:path'
import { parseArgs } from 'node:util'
import { repo } from '../wave0/sandbox.mjs'
import { digest, list, made, projects, samples, workspace } from './fixtures.mjs'

const { values, positionals: [bash] } = parseArgs({ allowPositionals: true,
  options: { harness: { type: 'string' }, design: { type: 'string' } } })
const harness = resolve(values.harness ?? join(repo, 'plugins/project-harness'))
// The design scripts move from design-bridge to project-harness. The test is the same before and after.
const design = resolve(values.design ??
  (existsSync(join(harness, 'references/scripts/local-design.mjs')) ? harness : join(repo, 'plugins/design-bridge')))
assert.ok(bash || !process.env.CI, 'CI has to pass the path of bash')
if (!bash) console.log('SKIP validate_harness.sh and the notices of both hosts: no path of bash')

const space = workspace('compat-')
const old = { harness: space.previous('project-harness'), design: space.previous('design-bridge') }
const forward = path => path.replaceAll('\\', '/')
const hosts = ['codex', 'claude']
const state = '.agent/references/.sync-state.json'

// Runs a script of a plugin. Files may change only in a call with writes, so never in one that is refused.
function run(project, plugin, script, args, { fail, writes } = {}) {
  const before = project.files()
  const { status, stdout, stderr } = spawnSync(process.execPath, [join(plugin, 'references/scripts', script), ...args],
    { cwd: space.home, env: space.env, encoding: 'utf8', windowsHide: true })
  assert.equal(status, fail ? 1 : 0, stderr || stdout)
  if (!writes) assert.deepEqual(project.files(), before)
  if (!fail) return JSON.parse(stdout)
  assert.equal(stdout, '')
  assert.match(stderr, fail)
}
const check = (project, { host = 'both', ...options } = {}) =>
  run(project, harness, 'harness.mjs', ['check', '--root', project.root, '--host', host], options)
const init = (project, args = [], { plugin = harness, ...options } = {}) =>
  run(project, plugin, 'harness.mjs', ['init', '--root', project.root, '--host', 'both', ...args], options)
const local = (project, action, { screen, revision }, args = [], { plugin = design, ...options } = {}) =>
  run(project, plugin, 'local-design.mjs', [action, '--root', project.root, '--task', project.task,
    '--screen', screen, '--revision', String(revision), ...args], options)

function shell(project, args, expected, options) {
  const before = project.files()
  const { status, stdout, stderr } = spawnSync(bash, ['--noprofile', '--norc', ...args],
    { cwd: project.root, env: space.env, encoding: 'utf8', windowsHide: true, ...options })
  assert.equal(status, expected, stdout + stderr)
  assert.deepEqual(project.files(), before)
  return stdout
}
function validate(project, status = 0) {
  if (!bash) return
  const script = forward(join(harness, 'references/scripts/validate/validate_harness.sh'))
  const report = shell(project, [script, '--host', 'both', '.'], status)
  assert.equal(report.includes('全項目合格'), status === 0, report)
}
// What each host adds when a session starts: the output of the one command that its adapter registers.
function notices(project, threshold) {
  if (bash) for (const host of hosts) {
    const adapter = join(harness, 'adapters', host === 'codex' ? 'codex.json' : 'claude-code.json')
    const handlers = JSON.parse(readFileSync(adapter, 'utf8')).hooks.SessionStart.flatMap(group => group.hooks)
    assert.equal(handlers.length, 1)
    // Codex starts in the project. Claude Code names it.
    const [cwd, names] = host === 'codex' ? [project.root, { PLUGIN_ROOT: forward(harness) }] :
      [space.home, { CLAUDE_PLUGIN_ROOT: forward(harness), CLAUDE_PROJECT_DIR: forward(project.root) }]
    const PATH = dirname(bash) + delimiter + space.env.PATH
    const output = shell(project, ['-c', handlers[0].command], 0, { cwd, env: { ...space.env, PATH, ...names } })
    if (!threshold) assert.equal(output, '', host)
    else {
      assert.notEqual(output, '', host + ' says nothing at the threshold')
      const { hookEventName, additionalContext } = JSON.parse(output).hookSpecificOutput
      assert.equal(hookEventName, 'SessionStart')
      assert.ok(['harness-update', String(threshold)].every(word => additionalContext.includes(word)), additionalContext)
    }
  }
}

// The originals of a screen, and the three files of a saved revision.
const originals = screen => ({ spec: `specs/screens/${screen}.md`, mock: `mocks/${screen}.html` })
const three = ['handoff.md', 'mock.html.txt', 'spec.md.txt']
const place = (project, { folder }) => `.agent/.local/work/${project.task}/${folder}`
const same = { spec: 'unchanged', mock: 'unchanged' }

function verified(project, version) {
  const result = local(project, 'verify', version, ['--expect', version.sha256])
  assert.deepEqual(result, { task: project.task, ...version, handoff: version.folder + '/handoff.md', verified: true })
  return result
}
function compared(project, version, states) {
  const { screen, revision, folder } = version
  const files = Object.fromEntries(Object.entries(originals(screen)).map(([key, path]) =>
    [key, { path, state: states[key], sha256: states[key] === 'missing' ? null : digest(project.read(path)) }]))
  const result = local(project, 'status', version)
  assert.deepEqual(result, { task: project.task, screen, revision, folder, recorded: true, files })
  return result
}
function save(project, version, plugin = design) {
  const { sha256, progressSha256 } = local(project, 'snapshot', version, [], { plugin })
  return local(project, 'snapshot', version, ['--apply', '--expect', sha256, '--expect-progress', progressSha256],
    { plugin, writes: true })
}
// Saves a revision once more from its own originals. The digest and the three files have to come out the same, so
// either version of the plugin can verify what the other one saves.
function saveAgain(project, version, plugin) {
  const folder = place(project, version)
  const { spec, mock } = originals(version.screen)
  const contents = () => three.map(file => project.read(folder + '/' + file))
  const [report, html, text] = contents()
  project.altered({ [folder]: null, [spec]: text, [mock]: html }, () => {
    assert.equal(save(project, version, plugin).sha256, version.sha256)
    assert.deepEqual(readdirSync(join(project.root, folder)).sort(), three)
    assert.deepEqual(contents(), [report, html, text])
  })
}
// A task of the old versions is picked up by its ID.
function resumed(project) {
  const { contents, ...result } = run(project, harness, 'work.mjs', ['resume', '--root', project.root, '--task', project.task])
  assert.equal(digest(contents), projects[project.name].local['progress.md'])
  assert.deepEqual(result, { task: project.task, sha: digest(contents),
    artifacts: project.saved.map(({ folder }) => folder + '/handoff.md') })
}
const everything = project => [project.git('status', '--porcelain', '--ignored'), project.files()]
const outsideGit = project => list(project.root).filter(path => !path.startsWith('.git/'))

const [plain, drawn, both, none] = ['harness-only', 'design-only', 'both', 'none'].map(name => space.project(name))
{
  // Git hands out the samples byte for byte, whatever line endings the user's settings ask for. The index and the
  // objects of this check are its own.
  const objects = join(space.home, 'objects')
  mkdirSync(objects)
  const git = (...args) => execFileSync('git', ['-c', 'core.autocrlf=true', '-c', 'core.eol=crlf', '-c', 'core.safecrlf=false',
    ...args], { cwd: repo, env: { ...space.env, GIT_INDEX_FILE: join(space.home, 'index'), GIT_OBJECT_DIRECTORY: objects } })
  git('add', '--', 'tests/fixtures/projects')
  git('checkout-index', '--all', '--prefix=' + forward(join(space.home, 'checkout')) + '/')
  const copied = join(space.home, 'checkout/tests/fixtures/projects')
  assert.deepEqual(list(copied), list(samples))
  for (const file of list(samples)) assert.ok(readFileSync(join(copied, file)).equals(readFileSync(join(samples, file))), file)

  // They are what the old versions write: the harness but for its dates, and every saved revision.
  const fresh = space.project('harness-only', { layers: 1, folder: '旧版 harness' })
  init(fresh, ['--threshold', '3', '--apply'], { plugin: old.harness, writes: true })
  const undated = project => outsideGit(project).map(path =>
    [path, project.read(path).toString('utf8').replace(/\d{4}-\d\d-\d\d(T[\d:.]+Z)?/g, 'date')])
  assert.deepEqual(undated(fresh), undated(plain))
  for (const project of [drawn, both]) for (const version of project.saved) saveAgain(project, version, old.design)
  console.log('PASS samples: kept byte for byte, and equal to the output of', JSON.stringify(made.plugins))
}

{
  const before = everything(plain)
  const [baseline, head] = plain.commits
  const result = { files: [], baseline, head, drift: 0, threshold: 3, stale: false }
  for (const host of ['both', ...hosts]) assert.deepEqual(check(plain, { host }), { mode: 'check', ...result })
  assert.deepEqual(init(plain), { mode: 'preview', ...result })
  assert.deepEqual(init(plain, ['--apply']), { mode: 'apply', ...result })
  init(plain, ['--apply', '--threshold', '5'], { fail: /threshold|閾値/ })
  validate(plain)
  assert.deepEqual(everything(plain), before)

  // A commit of the harness alone does not count. The third change of the product reaches the threshold.
  const record = plain.read(state)
  const paths = outsideGit(plain)
  const append = (path, text) => plain.write(path, plain.read(path) + text)
  append('.agent/references/glossary.md', '\n倉庫　在庫を置く場所\n')
  append('AGENTS.md', '\n用語集を先に読む。\n')
  for (let drift = 0; drift <= 3; drift++) {
    if (drift) append('src/summary.js', '// ' + drift + '\n')
    Object.assign(result, { head: plain.commit('change ' + drift), drift, stale: drift === 3 })
    assert.deepEqual(check(plain), { mode: 'check', ...result })
    notices(plain, drift === 3 && 3)
  }
  assert.deepEqual(init(plain, ['--apply']), { mode: 'apply', ...result })

  // init adds the missing link of an entry file, so it has something to write whenever it does not stop. The
  // threshold is reached, so the notices would speak if they could use the baseline.
  const unlinked = { 'AGENTS.md': '# 開発の約束\n' }
  plain.altered(unlinked, () => assert.deepEqual(init(plain, ['--apply'], { writes: true }).files, ['AGENTS.md']))
  function refused(content, fail, { silent, invalid } = {}) {
    plain.altered({ [state]: content }, () => {
      check(plain, { fail })
      if (silent) notices(plain)
      if (invalid) validate(plain, 1)
    })
    plain.altered({ [state]: content, ...unlinked }, () => init(plain, ['--apply'], { fail }))
  }
  const changed = change => JSON.stringify({ ...JSON.parse(record), ...change })
  for (const harness_spec_version of ['1.2', '2.2', '2.10', '3.0', '9.9', 2, undefined]) {
    refused(changed({ harness_spec_version }), /version|版/i)
  }
  const apart = plain.git('-c', 'user.name=Sample', '-c', 'user.email=sample@example.invalid',
    'commit-tree', '-m', 'apart', 'HEAD^{tree}')
  const reason = /SHA|baseline|基準/i
  refused(changed({ last_synced_commit: baseline.slice(0, 12) }), reason)
  refused(changed({ last_synced_commit: 'z'.repeat(40) }), reason, { silent: true, invalid: true })
  refused(changed({ last_synced_commit: '0'.repeat(40) }), reason, { silent: true })
  refused(changed({ last_synced_commit: apart }), reason, { silent: true })
  refused('{"last_synced_commit": "unterminated', /JSON/i, { silent: true })
  assert.deepEqual(plain.read(state), record)
  assert.deepEqual(outsideGit(plain), paths)
  console.log('PASS harness-only: check, init again, notices at the threshold, stops for unknown versions and broken baselines')
}

{
  const before = everything(both)
  const [baseline, , head] = both.commits
  // The screens are not registered, so the commit with the design documents counts as a change of the product.
  const result = { files: [], baseline, head, drift: 1, threshold: 10, stale: false }
  assert.deepEqual(check(both), { mode: 'check', ...result })
  assert.deepEqual(init(both), { mode: 'preview', ...result })
  assert.deepEqual(init(both, ['--apply']), { mode: 'apply', ...result })
  validate(both)
  notices(both)
  resumed(both)
  for (const version of both.saved) {
    verified(both, version)
    compared(both, version, same)
    saveAgain(both, version, design)
  }

  const [version, other] = both.saved
  const folder = place(both, version)
  const { spec, mock } = originals(version.screen)
  const text = both.read(spec).toString('utf8')
  assert.ok(text.startsWith('\uFEFF') && text.includes('\r\n') && !/[^\r]\n/.test(text))
  const refuse = (changes, sha256 = version.sha256) => both.altered(changes, () =>
    local(both, 'verify', version, ['--expect', sha256], { fail: /snapshot|handoff|digest/i }))
  refuse({}, other.sha256)
  for (const file of three) {
    const path = folder + '/' + file
    const bytes = both.read(path)
    const edited = Buffer.from(bytes)
    edited[bytes.indexOf('S')]++
    const longer = Buffer.concat([bytes, Buffer.from('\n')])
    for (const content of [edited, bytes.subarray(0, -1), longer, null]) refuse({ [path]: content })
  }
  refuse({ [folder + '/spec.md.txt']: text.slice(1) })
  refuse({ [folder + '/spec.md.txt']: text.replaceAll('\r\n', '\n') })
  refuse({ [folder + '/note.txt']: '追加\n' })
  refuse({ [folder]: null })
  both.altered({ [folder + '/mock.html.txt']: '変更\n' }, () => local(both, 'status', version, [], { fail: /snapshot|handoff/i }))
  both.altered({ [folder]: null, [spec]: text + '追記\r\n' }, () => {
    // A set saved from other originals agrees with itself. Only the digest of the sender tells it apart.
    const { sha256 } = save(both, version)
    assert.notEqual(sha256, version.sha256)
    assert.equal(local(both, 'verify', version).sha256, sha256)
    refuse({})
  })

  both.altered({ specs: null, mocks: null }, () => {
    for (const version of both.saved) {
      verified(both, version)
      compared(both, version, { spec: 'missing', mock: 'missing' })
    }
  })
  const again = ['--apply', '--expect', version.sha256, '--expect-progress', projects.both.local['progress.md']]
  for (const [content, states] of [[text, same], [text.replaceAll('\r\n', '\n'), { ...same, spec: 'changed' }]]) {
    both.altered({ [spec]: content }, () => {
      compared(both, version, states)
      for (const args of [[], again]) local(both, 'snapshot', version, args, { fail: /already exists/i })
    })
  }
  both.altered({ [mock]: both.read(mock) + '<!-- 追記 -->\n' }, () => compared(both, version, { ...same, mock: 'changed' }))
  both.altered({ 'mocks/_tokens.html': '<style>:root { --accent: #0f766e; }</style>\n', 'mocks/_layout.html': null,
    'specs/assets/S001_login.png': null }, () => { for (const version of both.saved) compared(both, version, same) })
  assert.deepEqual(everything(both), before)
  console.log('PASS both: harness checks, revisions of the old version, damaged sets, missing and changed originals')
}

{
  const before = everything(drawn)
  const [first, second] = drawn.saved
  for (const version of drawn.saved) saveAgain(drawn, version, design)
  resumed(drawn)
  // The mock was changed after the first revision.
  const results = () => [verified(drawn, first), verified(drawn, second), compared(drawn, first, { ...same, mock: 'changed' }),
    compared(drawn, second, same), local(drawn, 'snapshot', { ...second, revision: 3 })]
  const expected = results()
  // The settings that versions before 0.8.0 left behind make no difference, whatever they hold.
  const settings = JSON.stringify({ projectId: '00000000-0000-0000-0000-000000000000', projectName: '架空の見本',
    specsDir: 'docs/screens', assetsDir: 'docs/assets', mocksDir: 'docs/mocks', viewport: { width: 640, height: 480 } })
  for (const [shared, former] of [[settings, '{'], ['{', settings]]) {
    drawn.altered({ '.agent/design-bridge.json': shared, '.claude/design-bridge.json': former },
      () => assert.deepEqual(results(), expected))
  }
  check(drawn, { fail: /sync state|同期/i })
  validate(drawn, 2)
  notices(drawn)
  assert.deepEqual(everything(drawn), before)
  console.log('PASS design-only: verify and status without a harness, with and without the old settings')
}

{
  const before = everything(none)
  const project = { ...none, task: both.task }
  const stop = () => {
    for (const action of ['status', 'verify', 'snapshot']) local(project, action, both.saved[0], [], { fail: /progress|進捗/i })
    validate(none, 2)
    notices(none)
  }
  check(none, { fail: /\.agent\/\.local\/|sync state|同期/i })
  stop()
  none.altered({ '.gitignore': '/.agent/.local/\n' }, () => {
    check(none, { fail: /sync state|同期/i })
    stop()
  })
  assert.deepEqual(everything(none), before)
  console.log('PASS none: stops without a sync state and without a progress file, and no notice')
}

// Nothing outside the projects: no capture environment, no settings and no temporary files left behind.
assert.deepEqual(readdirSync(space.home).sort(), ['checkout', 'index', 'objects', 'previous', 'temp', '旧版 harness',
  ...Object.keys(projects).map(name => '検証 ' + name)].sort())
assert.deepEqual(readdirSync(join(space.home, 'temp')), [])
