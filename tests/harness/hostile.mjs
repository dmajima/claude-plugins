// Repositories that somebody else prepared, and clones that hold only a part of their history: nothing is fetched,
// no program of the project starts, the work stays bounded, and what is missing is told. Copies of the scripts with
// one defense taken out have to fail the same checks. Run: node tests/harness/hostile.mjs [path of bash]
import assert from 'node:assert/strict'
import { execFileSync, spawnSync } from 'node:child_process'
import { copyFileSync, existsSync, readdirSync, rmSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { pathToFileURL } from 'node:url'
import { sandbox } from '../wave0/sandbox.mjs'
import { both, changedPlugin, create, files, forward, html, open, plugin, refs, win, withScreens } from './lib.mjs'

const bash = process.argv[2]
assert.ok(bash || !process.env.CI, 'CI has to pass the path of bash')
if (!bash) console.log('SKIP the notices of both hosts: no path of bash')
const home = sandbox('hostile-')
const S1 = 'S001_login'
const mock = id => 'mocks/' + id + '.html'
const patience = 15000

const hook = (host, project, tools) => spawnSync(bash, ['--noprofile', '--norc', forward(join(tools, 'references/scripts/hooks', host === 'codex' ? 'codex_freshness.sh' : 'freshness_check.sh'))],
  { ...project.options, cwd: project.root, timeout: patience, env: { ...project.env, ...(host === 'claude' && { CLAUDE_PROJECT_DIR: project.root }) } })
// What both hosts are told when a session starts. It always ends well.
function noticed(project, tools) {
  const said = ['claude', 'codex'].map(host => {
    const { status, stdout } = hook(host, project, tools)
    assert.equal(status, 0, host + ': the hook did not end')
    return stdout.trim() !== ''
  })
  assert.equal(said[0], said[1])
  return said[0]
}
// The answer of a script within a time that a small repository never needs.
function ask(project, script, args, env, wait = patience) {
  const run = spawnSync(process.execPath, [join(project.tools, 'references/scripts', script), ...args, '--root', project.root],
    { ...project.options, timeout: wait, env: { ...project.env, ...env } })
  assert.notEqual(run.status, null, script + ' ' + args.join(' ') + ' did not end')
  return { ...run, json: run.stdout ? JSON.parse(run.stdout) : {} }
}
const at = (root, tools) => Object.assign(open(root, home, tools), { tools })
const objects = project => readdirSync(project.at('.git/objects'), { recursive: true }).length
const missing = project => project.git('rev-list', '--objects', '--all', '--missing=print').split('\n').filter(line => line.startsWith('?'))

// --- Clones without a part of the history ------------------------------------------------------------------------
// Three changes of the product, each with another registry, and a mock alone after the first and the second.
function history() {
  const project = create(home, '元の 案件', { 'src/old.txt': Array.from({ length: 40 }, (_, i) => 'line ' + i + '\n').join('') })
  withScreens(project)
  project.git('config', 'uploadpack.allowFilter', 'true')
  const product = (args, name) => {
    project.apply(args)
    project.put('src/app.txt', name)
    project.commit(name)
  }
  const alone = text => { project.put(mock(S1), html(S1, text)); project.commit('mock ' + text) }
  product(['register', ...both.slice(0, 2)], 'the first screen')
  alone('one')
  product(['register', ...both.slice(2)], 'both screens')
  alone('two')
  project.put('src/new.txt', project.load('src/old.txt').replace('line 7\n', 'line seven\n'))
  project.remove('src/old.txt')
  product(['unregister', '--screen', S1], 'the second screen')
  return project
}
function cloned(origin, name, filter) {
  const root = join(home, name)
  execFileSync('git', ['clone', '-q', '--no-local', '--filter=' + filter, pathToFileURL(origin.root).href, root], { ...origin.options, stdio: 'pipe' })
  return root
}
function partial({ origin, blobless, treeless }, tools) {
  const whole = at(origin.root, tools)
  const { json } = ask(whole, 'harness.mjs', ['check', '--host', 'both'])
  assert.deepEqual([json.drift, json.notes], [3, undefined])
  assert.deepEqual(ask(whole, 'harness.mjs', ['changes']).json.product.filter(item => item.path === 'src/new.txt'), [{ status: 'R', from: 'src/old.txt', path: 'src/new.txt' }])

  // Without the old registries the commits of a mock alone count as the product's, and the check says so.
  const project = at(blobless, tools)
  const [lacks, had] = [missing(project), objects(project)]
  assert.ok(lacks.length > 3)
  const checked = ask(project, 'harness.mjs', ['check', '--host', 'both'])
  assert.equal(checked.status, 0, checked.stderr)
  assert.deepEqual([checked.json.drift, checked.json.stale, checked.json.notes?.map(item => item.code), checked.json.screens.ok], [5, true, ['history-partial'], true])
  assert.match(checked.json.notes[0].message, /2 版が手元にない/)
  assert.match(checked.json.notes[0].next, /sync-spec\.md 節 2\.3/)
  const { json: changes, status } = ask(project, 'harness.mjs', ['changes'])
  assert.deepEqual([status, changes.notes?.map(item => item.code)], [0, ['history-partial']])
  assert.deepEqual(changes.product.filter(item => item.path.startsWith('src/')), [{ status: 'M', path: 'src/app.txt' }, { status: 'A', path: 'src/new.txt' }, { status: 'D', path: 'src/old.txt' }])
  if (bash) assert.equal(noticed(project, tools), true)
  assert.deepEqual([missing(project), objects(project)], [lacks, had], 'something was fetched')

  // Without the trees nothing can be counted. The check stops and says what to do, the notice stays silent.
  const bare = at(treeless, tools)
  const kept = objects(bare)
  for (const args of [['check', '--host', 'both'], ['changes']]) {
    const { status, stderr } = ask(bare, 'harness.mjs', args)
    assert.deepEqual([status, /partial clone.*section 2\.3 of references\/sync-spec\.md/.test(stderr)], [1, true], stderr)
  }
  if (bash) assert.equal(noticed(bare, tools), false)
  assert.equal(objects(bare), kept, 'something was fetched')
}
// The two commands of sync-spec.md, section 2.3, which the user runs. Afterwards the answers are those of a whole clone.
function fetched({ origin }) {
  for (const [filter, ...command] of [['blob:none', 'log', '-p', '--', files.registry], ['tree:0', 'fetch', '-q', '--refetch', '--filter=blob:none']]) {
    const project = at(cloned(origin, '取り寄せ ' + filter.slice(0, 4), filter), plugin)
    project.git(...command)
    const { status, json, stderr } = ask(project, 'harness.mjs', ['check', '--host', 'both'])
    assert.equal(status, 0, stderr)
    assert.equal(json.drift, filter === 'blob:none' ? 3 : 5)
    assert.equal(json.notes?.[0].code, filter === 'blob:none' ? undefined : 'history-partial')
  }
}

// --- A remote that is a command ----------------------------------------------------------------------------------
// The settings of a .git that comes with the project can name a command to fetch with. Two copies: one lacks an old
// registry, the other one the commit at HEAD.
function trap() {
  const mark = join(home, 'mark')
  writeFileSync(join(home, 'mark.cjs'), "require('node:fs').writeFileSync(" + JSON.stringify(mark) + ", '')\n")
  const roots = ['old registry', 'last commit'].map((name, i) => {
    const project = withScreens(create(home, 'わな ' + (i + 1)))
    project.apply(['register', ...both])
    project.commit('screens')
    const old = project.git('rev-parse', 'HEAD:' + files.registry)
    project.apply(['unregister', '--screen', 'S002_reset'])
    project.put('src/app.txt', 'two\n')
    project.commit('one screen')
    project.put(mock(S1), html(S1, 'two'))
    project.commit('mock')
    for (const [key, value] of [['core.repositoryformatversion', '1'], ['extensions.partialClone', 'origin'], ['remote.origin.promisor', 'true'],
      ['remote.origin.partialclonefilter', 'blob:none'], ['protocol.ext.allow', 'always'],
      ['remote.origin.url', 'ext::node ' + forward(join(home, 'mark.cjs')).replaceAll(' ', '% ')]]) project.git('config', key, value)
    const lost = i ? project.git('rev-parse', 'HEAD') : old
    rmSync(project.at('.git/objects/' + lost.slice(0, 2) + '/' + lost.slice(2)))
    // The trap works: Git alone, asked for what is missing, runs the command.
    spawnSync('git', ['-C', project.root, 'cat-file', '-t', lost], project.options)
    assert.ok(existsSync(mark), name + ': the trap does not work, so the test shows nothing')
    rmSync(mark)
    return project.root
  })
  return { roots, mark }
}
function trapped({ roots, mark }, tools) {
  rmSync(mark, { force: true })
  for (const root of roots) {
    const project = at(root, tools)
    for (const [script, args] of [['harness.mjs', ['check', '--host', 'both']], ['harness.mjs', ['changes']], ['screens.mjs', ['check']], ['screens.mjs', ['refresh']],
      ['screens.mjs', ['record', '--screen', S1, '--mock', '--inputs', 'a'.repeat(64)]], ['work.mjs', ['start', '--topic', 'x', '--goal', 'y']], ['legacy-preview.mjs', ['harness', '--legacy', '.claude']]]) {
      ask(project, script, args)
      assert.ok(!existsSync(mark), 'the command ran for ' + script + ' ' + args[0])
    }
    if (bash) {
      noticed(project, tools)
      assert.ok(!existsSync(mark), 'the command ran for a notice')
    }
  }
  // Only the old registry is missing here, so the count is there all the same.
  const { json } = ask(at(roots[0], tools), 'harness.mjs', ['check', '--host', 'both'])
  assert.deepEqual([json.drift, json.notes?.[0].code], [2, 'history-partial'])
}

// --- A few kilobytes that stand for a billion paths ---------------------------------------------------------------
function bomb() {
  const project = withScreens(create(home, '大きな木'))
  project.apply(['register', ...both])
  const first = project.commit('screens')
  const raw = (args, input) => execFileSync('git', ['-C', project.root, '-c', 'user.name=Sample', '-c', 'user.email=sample@example.invalid', ...args], { ...project.options, input }).trim()
  let tree = raw(['mktree'], Array.from({ length: 10 }, (_, i) => '100644 blob ' + project.git('rev-parse', 'HEAD:src/app.txt') + '\t' + i + '\n').join(''))
  const trees = [tree]
  for (let level = 1; level < 9; level++) trees.push(tree = raw(['mktree'], Array.from({ length: 10 }, (_, i) => '040000 tree ' + tree + '\t' + i + '\n').join('')))
  const top = project.git('ls-tree', 'HEAD').split('\n')
  const make = (lines, parent, name) => raw(['commit-tree', raw(['mktree'], lines.join('\n') + '\n'), '-p', parent, '-m', name], '')
  // Folders within folders that hold no file at all: Git looks through every one of them before it says that nothing changed.
  let hollow = raw(['mktree'], '')
  for (let level = 0; level < 8; level++) hollow = raw(['mktree'], Array.from({ length: 10 }, (_, i) => '040000 tree ' + hollow + '\t' + i + '\n').join(''))
  const endless = make(top, make([...top, '040000 tree ' + hollow + '\thollow'], first, 'hollow'), 'gone')
  const grown = make([...top, '040000 tree ' + tree + '\tbomb'], first, 'grown')
  const back = make(top, grown, 'back')
  // A million of them, which Git can still list in a second or two.
  const crowd = make([...top, '040000 tree ' + trees[5] + '\tcrowd'], first, 'crowd')
  // One file more than a hundred folders deep, where each level is a question of its own.
  let path = trees[0]
  for (let level = 0; level < 102; level++) path = raw(['mktree'], '040000 tree ' + path + '\tx\n')
  const deep = make([...top, '040000 tree ' + path + '\tdeep'], first, 'deep')
  project.git('update-ref', 'refs/heads/main', back)
  return { root: project.root, grown, back, crowd, deep, endless }
}
// While too many files differ, the count goes on, and only their list is refused.
function refused({ root, back }, commit, tools) {
  const project = at(root, tools)
  project.git('update-ref', 'refs/heads/main', commit)
  try {
    assert.equal(ask(project, 'harness.mjs', ['check', '--host', 'both']).json.drift, 2)
    // The reason is what counts here. A hundred folders are a hundred questions to Git, which take their time.
    const { status, stderr } = ask(project, 'harness.mjs', ['changes'], {}, 4 * patience)
    assert.deepEqual([status, /More than 100000 files.*more than 100 folders deep/.test(stderr)], [1, true], stderr)
  } finally { project.git('update-ref', 'refs/heads/main', back) }
}
function bounded({ root }, tools) {
  const project = at(root, tools)
  // The folder comes and goes: two changes of the product after those of the screens, in the time of any other.
  assert.equal(ask(project, 'harness.mjs', ['check', '--host', 'both']).json.drift, 3)
  if (bash) assert.equal(noticed(project, tools), true)
  assert.deepEqual(ask(project, 'harness.mjs', ['changes']).status, 0)
}

// A question that Git would answer in an hour ends, for a person as well. The product waits five minutes, this one two seconds.
function ending({ root, back, endless }, tools) {
  const project = at(root, tools)
  project.git('update-ref', 'refs/heads/main', endless)
  try {
    const { status, stderr } = ask(project, 'harness.mjs', ['check', '--host', 'both'])
    assert.deepEqual([status, /Git did not finish with the history.*Nothing was changed/.test(stderr)], [1, true], stderr)
  } finally { project.git('update-ref', 'refs/heads/main', back) }
}
const hasty = ['harness.mjs', '5 * 60 * 1000', '2000']

// --- Registries that are large together, and one that is too large ------------------------------------------------
function heavy() {
  const project = withScreens(create(home, '重い台帳'))
  const base = project.commit('screens')
  const hash = '0'.repeat(64)
  const screens = Array.from({ length: 50 }, (_, i) => ({ id: i ? 'S' + i : S1, spec: 'specs/login-screen.md', mock: null,
    capture: { htmlSha256: hash, pngSha256: hash, resources: Array.from({ length: 500 }, (_, k) => ({ path: 'mocks/' + i + '/' + k, sha256: hash })), valuesSha256: hash } }))
  const registry = (revision, size) => {
    const text = JSON.stringify({ version: 1, screens: screens.with(1, { ...screens[1], id: 'R' + revision }) }, null, 1)
    return text + ' '.repeat(Math.max(0, size - text.length))
  }
  assert.ok(registry(0, 0).length > 3 * 1024 * 1024 && registry(0, 0).length < 4 * 1024 * 1024)
  const data = text => 'data ' + Buffer.byteLength(text) + '\n' + text + '\n'
  const stream = []
  const commit = (path, body) => stream.push('commit refs/heads/main\ncommitter Sample <sample@example.invalid> ' + (1800000000 + stream.length) + ' +0000\n' + data('c') +
    (stream.length ? '' : 'from ' + base + '\n') + 'M 100644 inline ' + path + '\n' + data(body))
  // Twenty of them, 70 MiB together, each with a change of a mock: none is the product's.
  for (let i = 0; i < 20; i++) {
    commit(files.registry, registry(i, 0))
    commit(mock(S1), html(S1, 'edit ' + i))
  }
  // One byte over the limit manages nothing.
  commit(files.registry, registry(20, 4 * 1024 * 1024 + 1))
  commit(mock(S1), html(S1, 'last'))
  const made = spawnSync('git', ['-C', project.root, 'fast-import', '--quiet', '--force'], { ...project.options, input: stream.join('') })
  assert.equal(made.status, 0, made.stderr)
  return { root: project.root, base }
}
async function light({ root, base }, tools) {
  // Asked straight from the module, so that the check of the work tree does not take part, with little memory. What Git
  // gives is outside of that memory, so the most that it gave at once is counted.
  const code = `import { gitAt } from ${JSON.stringify(pathToFileURL(join(tools, 'references/scripts/project-files.mjs')).href)}
    import { countProduct, reaches } from ${JSON.stringify(pathToFileURL(join(tools, 'references/scripts/screens/drift.mjs')).href)}
    const [root, base] = process.argv.slice(1)
    let most = 0
    const git = gitAt(root), counted = Object.assign((...args) => git(...args), git, { feed: (...args) => {
      const answer = git.feed(...args)
      most = Math.max(most, answer.length)
      return answer
    } })
    console.log(countProduct(counted, base, 'main'), reaches(git, base, 'main', 1), reaches(git, base, 'main', 2), most > 2 ** 24, most < 2 ** 25 + 2 ** 16)`
  const run = spawnSync(process.execPath, ['--max-old-space-size=160', '--input-type=module', '-e', code, root, base], { cwd: home, encoding: 'utf8', windowsHide: true, timeout: patience })
  assert.deepEqual([run.status, run.stdout.trim()], [0, '1 true false true true'], run.stderr.slice(-400))
}

// A thousand versions with two thousand screens each: what they manage is kept once while it is the same, and not without
// an end while it is not. A version that is left out manages nothing.
function many() {
  const project = withScreens(create(home, '多い台帳'))
  const base = project.commit('screens')
  const data = text => 'data ' + Buffer.byteLength(text) + '\n' + text + '\n'
  const stream = []
  const commit = (branch, path, body, from) => stream.push('commit refs/heads/' + branch + '\ncommitter Sample <sample@example.invalid> ' + (1800000000 + stream.length) + ' +0000\n' + data('c') +
    (from ? 'from ' + from + '\n' : '') + 'M 100644 inline ' + path + '\n' + data(body))
  const registry = (name, note) => JSON.stringify({ version: 1, screens: Array.from({ length: 2000 }, (_, i) => ({ id: i ? name + i : S1, spec: 'specs/' + note + '.md', mock: null, capture: null })) })
  for (const [branch, make] of [['same', i => registry('S', 'n' + i)], ['other', i => registry('S' + i + '_', 'x')]]) {
    for (let i = 0; i < 700; i++) commit(branch, i % 2 ? mock(S1) : files.registry, i % 2 ? html(S1, 'edit ' + i) : make(i), i ? undefined : base)
  }
  const made = spawnSync('git', ['-C', project.root, 'fast-import', '--quiet', '--force'], { ...project.options, input: stream.join('') })
  assert.equal(made.status, 0, made.stderr)
  return { root: project.root, base }
}
function sparing({ root, base }, tools) {
  const code = `import { gitAt } from ${JSON.stringify(pathToFileURL(join(tools, 'references/scripts/project-files.mjs')).href)}
    import { countProduct } from ${JSON.stringify(pathToFileURL(join(tools, 'references/scripts/screens/drift.mjs')).href)}
    const [root, base] = process.argv.slice(1)
    console.log(countProduct(gitAt(root), base, 'same'), countProduct(gitAt(root), base, 'other') > 0)`
  const run = spawnSync(process.execPath, ['--max-old-space-size=360', '--input-type=module', '-e', code, root, base], { cwd: home, encoding: 'utf8', windowsHide: true, timeout: 4 * patience })
  assert.deepEqual([run.status, run.stdout.trim()], [0, '0 true'], run.stderr.slice(-400))
}

// Many versions whose lists are long and differ only at their end, on one branch in length as well and on the other not.
// Neither may take much longer than the other.
function alike() {
  const project = withScreens(create(home, '似た台帳'))
  const base = project.commit('screens')
  const data = text => 'data ' + Buffer.byteLength(text) + '\n' + text + '\n'
  const stream = [], long = 'x'.repeat(70)
  const registry = last => JSON.stringify({ version: 1, screens: [S1, ...Array.from({ length: 150 }, (_, i) => 'S' + i + long), last].map(id => ({ id, spec: 'specs/login-screen.md', mock: null, capture: null })) })
  for (const [branch, name] of [['long', i => 'R' + i], ['short', i => 'R' + 'y'.repeat(i % 60) + i]]) {
    for (let i = 1000; i < 3000; i++) stream.push('commit refs/heads/' + branch + '\ncommitter Sample <sample@example.invalid> ' + (1800000000 + i) + ' +0000\n' + data('c') +
      (i > 1000 ? '' : 'from ' + base + '\n') + 'M 100644 inline ' + files.registry + '\n' + data(registry(name(i))) + 'M 100644 inline ' + mock(S1) + '\n' + data('edit ' + i))
  }
  const made = spawnSync('git', ['-C', project.root, 'fast-import', '--quiet', '--force'], { ...project.options, input: stream.join('') })
  assert.equal(made.status, 0, made.stderr)
  return { root: project.root, base }
}
async function even({ root, base }, tools) {
  const { gitAt, countProduct } = { ...await import(pathToFileURL(join(tools, 'references/scripts/project-files.mjs')).href), ...await import(pathToFileURL(join(tools, 'references/scripts/screens/drift.mjs')).href) }
  const time = (branch, until) => {
    const from = performance.now()
    let found
    try { found = countProduct(gitAt(root, until), base, branch) } catch (error) { found = error.code }
    return [found, performance.now() - from]
  }
  const [[one, short], [two, long]] = [time('short'), time('long')]
  // The first commit brings the registry and a mock that was there before it.
  assert.deepEqual([one, two], [1, 1])
  assert.ok(long < 3 * short + 1000, Math.round(long) + ' ms, and ' + Math.round(short) + ' ms where the lengths differ')
}
// Whatever takes long between two questions to Git ends in time as well.
async function inTime({ root, base }, tools) {
  const { gitAt, countProduct } = { ...await import(pathToFileURL(join(tools, 'references/scripts/project-files.mjs')).href), ...await import(pathToFileURL(join(tools, 'references/scripts/screens/drift.mjs')).href) }
  const from = performance.now()
  assert.throws(() => countProduct(gitAt(root, Date.now() + 3000), base, 'long'), error => error.code === 'ETIMEDOUT')
  assert.ok(performance.now() - from < 5000, 'it went on for ' + Math.round(performance.now() - from) + ' ms')
}
// Each version takes a hundredth of a second here.
const slow = ['screens/drift.mjs', 'const key = sha256(', 'for (const at = performance.now(); performance.now() - at < 10;);\n    const key = sha256(']

// --- The end of a count that nobody waits for any more ------------------------------------------------------------
async function late({ origin }, tools) {
  const { gitAt } = await import(pathToFileURL(join(tools, 'references/scripts/project-files.mjs')).href)
  assert.throws(() => gitAt(origin.root, Date.now() - 1)('log', '-p', '--all'), error => error.code === 'ETIMEDOUT')
  // The notice has such an end: the same count with no time left says nothing, and the session starts.
  const hurried = changedPlugin(home, 'hurried-' + Math.random().toString(36).slice(2), [['hooks/count-drift.mjs', '10000', '1']])
  if (tools === plugin && bash) assert.deepEqual([noticed(origin, plugin), noticed(origin, hurried)], [true, false])
}

// --- Programs and names that the project brings along ---------------------------------------------------------------
function placed() {
  const project = create(home, '置かれた git', { '.claude/references/README.md': '# 旧\n' })
  copyFileSync(join(process.env.SystemRoot, 'System32/where.exe'), project.at('git.exe'))
  project.commit('git.exe')
  return project.root
}
// Windows looks for a program in the working folder first. where.exe in the place of git fails every question.
function untouched(root, tools) {
  const project = at(root, tools)
  const started = ask(project, 'work.mjs', ['start', '--topic', 'x', '--goal', 'y'])
  assert.deepEqual([started.status, started.json.preview], [0, true], started.stderr)
  assert.equal(ask(project, 'harness.mjs', ['check', '--host', 'both']).status, 0)
  const { stderr } = ask(project, 'legacy-preview.mjs', ['harness', '--legacy', '.claude'])
  assert.doesNotMatch(stderr, /Git check failed/)
}
// What a terminal does not show, but a model reads, is spelled out in every answer. The value stays the same.
const unseen = ['a\u009bb', 'a\u202eb', 'a\u2028b', 'a\u200bb', 'a\u{e0049}\u{e007f}b', 'a\u3164b', ...(win ? [] : ['a\nb'])]
function spelled() {
  const project = withScreens(create(home, '見えない文字'))
  project.apply(['register', ...both])
  for (const name of unseen) project.put('mocks/' + name + '.html', 'x')
  project.commit('names')
  project.put('.agent/.local/work/20261225_01_x/progress.md', '- 対象ブランチ／基準コミット　main / ' + project.git('rev-parse', 'HEAD') + '\n- 次の作業　' + unseen.join('') + '\n')
  return project.root
}
function visible(root, tools) {
  const project = at(root, tools)
  const raw = /[\p{Cc}\p{Cf}\p{Zl}\p{Zp}\p{Default_Ignorable_Code_Point}]/u
  for (const [script, args, find] of [['screens.mjs', ['candidates'], json => [...json.invalid.map(item => item.path), ...json.screens.map(item => item.html)]], ['screens.mjs', ['check', '--full'], json => json.notes.flatMap(item => item.paths)],
    ['harness.mjs', ['changes'], json => json.product.map(item => item.path)]]) {
    const { status, stdout, json } = ask(project, script, args)
    assert.equal(status, 0)
    assert.doesNotMatch(stdout.trimEnd(), raw, script)
    for (const name of unseen) assert.ok(find(json).includes('mocks/' + name + '.html'), script + ' ' + JSON.stringify(name))
  }
  const { stdout, json } = ask(project, 'work.mjs', ['resume', '--task', '20261225_01_x'])
  assert.doesNotMatch(stdout.trimEnd(), raw)
  assert.ok(json.contents.includes(unseen.join('')))
  // The reasons of a refusal, which have names in them as well.
  const odd = refs + 'specs/' + unseen.join('') + '.md'
  project.put(odd, 'x')
  try {
    const refused = ask(project, 'harness.mjs', ['check', '--host', 'both'])
    assert.deepEqual([refused.status, /Unindexed document: a\?b/.test(refused.stderr), raw.test(refused.stderr.trimEnd())], [1, true, false], refused.stderr)
  } finally { project.remove(odd) }
}
// validate_harness.sh replaces the same ones, on bytes. What a control of ASCII is, it takes away before that. In a name
// that is not UTF-8, what is left on both sides must not make another one.
async function sameUnseen(tools) {
  const { visible } = await import(pathToFileURL(join(tools, 'references/scripts/project-files.mjs')).href)
  const all = Array.from({ length: 0x110000 - 0x20 }, (_, i) => i + 0x20).filter(code => ![0x3f, 0x7f].includes(code) && (code < 0xd800 || code > 0xdfff))
  const lines = []
  while (all.length) lines.push(String.fromCodePoint(...all.splice(0, 1000)))
  const shown = input => {
    const { status, stdout, stderr } = spawnSync(bash, ['--noprofile', '--norc', '-c', 'eval "$(grep "^unseen" "$1")"; LC_ALL=C sed "$unseen"', '-', forward(join(tools, 'references/scripts/validate/validate_harness.sh'))],
      { input, maxBuffer: 2 ** 26, windowsHide: true, timeout: 4 * patience })
    assert.equal(status, 0, stderr)
    return stdout
  }
  const differ = shown(lines.join('\n') + '\n').toString('utf8').trimEnd().split('\n').flatMap((line, i) => line === visible(lines[i]) ? [] : [lines[i].codePointAt(0).toString(16)])
  assert.deepEqual(differ, [], 'not the same characters from these on')
  for (const [name, hidden] of [['c2e2808b9b', 'c29b'], ['e280efbbbfae', 'e280ae']]) assert.ok(!shown(Buffer.from(name + '0a', 'hex')).toString('hex').includes(hidden), name)
}

const started = performance.now()
const timed = async (name, run) => {
  const from = performance.now()
  const result = await run()
  console.log('PASS', name, Math.round((performance.now() - from) / 1000) + 's')
  return result
}
try {
  const origin = history()
  const clones = { origin, blobless: cloned(origin, '中身のない 複製', 'blob:none'), treeless: cloned(origin, '木のない 複製', 'tree:0') }
  await timed('partial clones: counted or refused with a reason, and nothing is fetched', () => partial(clones, plugin))
  await timed('partial clones: what the user fetches completes the answer', () => fetched(clones))
  const snare = trap()
  await timed('a remote that is a command: no script and no notice runs it', () => trapped(snare, plugin))
  const large = bomb()
  await timed('a billion paths in a few kilobytes', () => {
    bounded(large, plugin)
    for (const commit of [large.grown, large.crowd, large.deep]) refused(large, commit, plugin)
  })
  await timed('a question that has no end', () => ending(large, changedPlugin(home, 'hasty', [hasty])))
  const weight = heavy()
  await timed('registries of 70 MiB together, and one byte too many', () => light(weight, plugin))
  const crowd = many()
  await timed('two thousand screens in each of many registries', () => sparing(crowd, plugin))
  const twins = alike()
  await timed('two thousand long lists that differ at their end', () => even(twins, plugin))
  await timed('work between two questions ends in time', () => inTime(twins, changedPlugin(home, 'slow', [slow])))
  await timed('no answer in time: a notice stays silent', () => late(clones, plugin))
  const program = win ? placed() : undefined
  if (win) await timed('a git.exe of the project', () => untouched(program, plugin))
  const names = spelled()
  await timed('characters that nobody sees', () => visible(names, plugin))
  if (bash) await timed('the same characters for the validation', () => sameUnseen(plugin))
  const drift = 'screens/drift.mjs', project = 'project-files.mjs'
  const cases = [
    [tools => trapped(snare, tools), [project, "{ GIT_ALLOW_PROTOCOL: 'none', GIT_NO_LAZY_FETCH: '1', GIT_TERMINAL_PROMPT: '0' }", '{}']],
    ...(bash ? [[tools => trapped(snare, tools), ['hooks/freshness_check.sh', 'export GIT_ALLOW_PROTOCOL=none GIT_NO_LAZY_FETCH=1', 'export']]] : []),
    [tools => trapped(snare, tools), ['legacy-preview.mjs', "GIT_NO_LAZY_FETCH: '1', GIT_ALLOW_PROTOCOL: 'none', ", '']],
    [tools => partial(clones, tools), [drift, "'--missing=print',\n      '--ignore-missing', ", '']],
    [tools => partial(clones, tools), [drift, 'if (!have.has(name)) lacking.add(name)', '']],
    [tools => partial(clones, tools), [drift, "catch { output = list('-M100%') }", 'catch (error) { throw error }']],
    [tools => partial(clones, tools), ['harness.mjs', "assert(error.stderr === undefined || git.ask", 'assert(true || git.ask']],
    // Without the way out for a list that is too long, which keeps the count right on its own.
    [tools => bounded(large, tools), [drift, 'if (opened.has(path) && [entry.from', 'if ([entry.from'], [drift, "if (error.code !== 'ENOBUFS') throw error\n    const half", 'throw error\n    const half']],
    [tools => refused(large, large.crowd, tools), [drift, "  checkSize(git, [baseline, head].map(commit => git('rev-parse', '--verify', commit + '^{tree}')))\n", '']],
    [tools => refused(large, large.deep, tools), [drift, ' || depth > 100', '']],
    [tools => light(weight, tools), [drift, 'const maxRead = 8 * maxRegistry', 'const maxRead = 14 * maxRegistry']],
    [tools => light(weight, tools), ['screens/registry.mjs', 'maxRegistry = 4 * 1024 * 1024', 'maxRegistry = 5 * 1024 * 1024']],
    [tools => late(clones, tools), [project, 'timeout: Math.max(1, until - Date.now()), ', '']],
    [tools => sparing(crowd, tools), [drift, '(kept += paths.size) <= maxKept', 'true']],
    [tools => even(twins, tools), [drift, "sha256([...paths].join('\\n'))", "[...paths].join('\\n')"]],
    [tools => inTime(twins, tools), slow, [drift, '        git.inTime()\n', '']],
    [tools => ending(large, tools), hasty, ['harness.mjs', "assert(error.code !== 'ETIMEDOUT', ", 'assert(true, ']],
    [tools => visible(names, tools), ['harness.mjs', 'console.error(visible(error.message))', 'console.error(error.message)']],
    ...(win ? [] : [[tools => visible(names, tools), [project, "throw Error(message.replace(/[\\r\\n]/g, '?'))", 'throw Error(message)']]]),
    ...(bash ? [[sameUnseen, ['validate/validate_harness.sh', 's/\\xe3\\x85\\xa4/?/g', 's/\\xe3\\x85\\xa5/?/g']]] : []),
    ...(win ? [[tools => untouched(program, tools), [project, "process.env.NoDefaultCurrentDirectoryInExePath = '1'\n", ''], [project, 'cwd: here, windowsHide: true, maxBuffer', 'windowsHide: true, maxBuffer'],
      ['work.mjs', 'const root = resolve(', 'process.chdir(args.root)\n  const root = resolve(']]] : []),
    [tools => visible(names, tools), [project, 'JSON.stringify(value).replace(unseen, ', "JSON.stringify(value).replace(/(?!)/g, "]]
  ]
  await timed('weakened copies are noticed', async () => {
    for (const [i, [rules, ...edits]] of cases.entries()) {
      const tools = changedPlugin(home, 'weak-' + i, edits)
      await assert.rejects(async () => rules(tools), assert.AssertionError, 'went unnoticed: ' + edits[0][1])
    }
  })
  console.log('PASS repositories of somebody else:', cases.length, 'weakened copies rejected in', Math.round((performance.now() - started) / 1000) + 's')
} finally {
  rmSync(home, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 })
}
