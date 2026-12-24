// How many commits count as changes of the product when screens are managed, and what the notices of both hosts
// make of it. One history is built, with the expected count at each commit; copies of the scripts with one rule
// removed have to miss the commit that needs it. Run: node tests/harness/drift.mjs [path of bash]
import assert from 'node:assert/strict'
import { execFileSync, spawnSync } from 'node:child_process'
import { renameSync, rmSync } from 'node:fs'
import { join } from 'node:path'
import { pathToFileURL } from 'node:url'
import { sandbox } from '../wave0/sandbox.mjs'
import { both, changedPlugin, create, files, forward, html, open, plugin, withScreens } from './lib.mjs'

const bash = process.argv[2]
const home = sandbox('drift-')
const load = async tools => ({ ...await import(pathToFileURL(join(tools, 'references/scripts/screens/drift.mjs')).href),
  ...await import(pathToFileURL(join(tools, 'references/scripts/project-files.mjs')).href) })
const S1 = 'S001_login', S2 = 'S002_reset'
const doc = id => 'specs/screens/' + id + '.md', mock = id => 'mocks/' + id + '.html', image = id => 'specs/assets/' + id + '.png'

// The commits in order, each with the product changes that it adds to the count.
function history() {
  const project = create(home, '履歴 案件')
  const { git, put } = project
  const baseline = git('rev-parse', 'HEAD~1')
  const marks = []
  let sum = 0
  const mark = (name, adds) => marks.push({ name, adds, count: sum += adds, head: git('rev-parse', 'HEAD') })
  const commit = (name, adds, change) => {
    change()
    project.commit(name)
    mark(name, adds)
  }
  const registry = ids => put(files.registry, JSON.stringify({ version: 1, screens: ids.map(id => ({ id, spec: 'specs/login-screen.md', mock: null, capture: null })) }))
  let edit = 0
  const touch = (...paths) => paths.forEach(path => put(path, html('x', 'edit ' + ++edit)))
  mark('the harness alone', 0)
  commit('documents that nobody registered yet', 1, () => withScreens(project))
  const unregistered = git('rev-parse', 'HEAD')
  commit('the registration', 0, () => registry([S1, S2]))
  commit('a registered mock alone', 0, () => touch(mock(S1)))
  commit('a mock together with the product', 1, () => { touch(mock(S1)); put('src/app.txt', 'two\n') })
  commit('files of the same name in other folders', 1, () => touch('src/' + mock(S1), 'packages/web/' + doc(S1)))
  commit('the document, the image and both templates', 0, () => touch(doc(S1), image(S1), 'mocks/_tokens.html', 'mocks/_layout.html'))
  commit('a stylesheet below mocks/', 1, () => touch('mocks/css/site.css'))
  commit('a mock that is not registered', 1, () => touch(mock('S009_other')))
  commit('a name that would be a pattern', 1, () => touch('mocks/[S001_login].html'))
  commit('names that only begin alike', 1, () => touch(mock(S1) + '.bak', 'mocks/S001_login2.html'))
  commit('a screen registered and added at once', 0, () => { registry([S1, S2, 'S003_menu']); touch(doc('S003_menu'), mock('S003_menu'), image('S003_menu')) })
  const move = (from, to) => { for (const kind of [doc, mock, image]) renameSync(project.at(kind(from)), project.at(kind(to))) }
  commit('a screen renamed with its registration', 0, () => { move('S003_menu', 'S004_top'); registry([S1, S2, 'S004_top']) })
  commit('a mock renamed to a name that is not registered', 1, () => renameSync(project.at(mock('S004_top')), project.at('mocks/moved.html')))
  commit('a file of the product moved to a registered name', 1, () => renameSync(project.at('mocks/moved.html'), project.at(mock('S004_top'))))
  commit('a registered image deleted', 0, () => project.remove(image('S004_top')))
  commit('a screen deleted with its registration', 0, () => { registry([S1, S2]); for (const kind of [doc, mock]) project.remove(kind('S004_top')) })
  commit('a registration taken back', 0, () => registry([S1]))
  commit('a mock that is no longer registered', 1, () => touch(mock(S2)))
  commit('the registration once more', 0, () => registry([S1, S2]))
  for (const [name, body] of [['a broken registry', '{'], ['a registry of another version', JSON.stringify({ version: 2, screens: [] })]]) {
    commit(name, 0, () => put(files.registry, body))
    commit('a mock under ' + name, 1, () => touch(mock(S1)))
    commit('a mock together with the repair of ' + name, 1, () => { touch(mock(S1)); registry([S1, S2]) })
    commit('a mock after the repair of ' + name, 0, () => touch(mock(S1)))
  }
  commit('a screen with a Japanese name', 0, () => { registry([S1, S2, '画面一覧']); touch(doc('画面一覧'), mock('画面一覧')) })
  commit('its mock alone', 0, () => touch(mock('画面一覧')))
  commit('another Japanese name', 1, () => touch(mock('画面一覧2')))
  commit('the entrances and the ignore file', 0, () => { put('AGENTS.md', project.load('AGENTS.md') + '\n'); put('CLAUDE.md', project.load('CLAUDE.md') + '\n'); put('.gitignore', project.load('.gitignore') + '*.tmp\n') })
  // Branches: what they bring counts where it was made, and a merge only when it adds something itself.
  git('checkout', '-q', '-b', 'side')
  put('src/side.txt', 'side\n')
  project.commit('side')
  git('checkout', '-q', 'main')
  touch(mock(S1))
  project.commit('mock on main')
  git('merge', '-q', '--no-ff', '-m', 'merge', 'side')
  mark('a branch with a product change and one with a mock', 1)
  git('checkout', '-q', '-b', 'second')
  put('src/second.txt', 'second\n')
  project.commit('second')
  git('checkout', '-q', 'main')
  put('src/first.txt', 'first\n')
  project.commit('first')
  git('merge', '-q', '--no-ff', '-m', 'merge', 'second')
  mark('two branches with product changes, and their merge', 3)
  git('checkout', '-q', '-b', 'early', unregistered)
  put('mocks/_part.html', 'part\n')
  project.commit('before the registration')
  git('checkout', '-q', 'main')
  git('merge', '-q', '--no-ff', '-m', 'merge', 'early')
  mark('a branch from before the registration', 2)
  for (const [name, contents, adds] of [['an unrelated history', { 'other.txt': 'other\n' }, 2],
    ['an unrelated history of screens alone', { [files.registry]: JSON.stringify({ version: 1, screens: [{ id: 'S050', spec: 'specs/x.md', mock: null, capture: null }] }), [mock('S050')]: html('S050') }, 0]]) {
    git('checkout', '-q', '--orphan', 'root')
    git('rm', '-rqf', '.')
    for (const [path, body] of Object.entries(contents)) put(path, body)
    project.commit(name)
    git('checkout', '-q', 'main')
    git('merge', '-q', '--no-ff', '--allow-unrelated-histories', '-s', 'ours', '--no-commit', 'root')
    if (adds) put('other.txt', 'other\n')
    project.commit('merge')
    git('branch', '-qD', 'root')
    mark(name, adds)
  }
  commit('a mock at the end', 0, () => touch(mock(S1)))
  return { project, baseline, marks }
}

async function expectCounts({ project, baseline, marks }, tools, wanted) {
  const { countProduct, gitAt, reaches } = await load(tools)
  const git = gitAt(project.root)
  let previous = { count: 0, head: baseline }
  for (const [i, item] of marks.entries()) {
    const { name, adds, count, head } = item
    // The commit on its own first: a wrong count shows at the step that is wrong.
    if (!wanted || name === wanted) assert.equal(countProduct(git, previous.head, head), adds, name)
    if (!wanted && (i % 6 === 5 || i === marks.length - 1)) {
      assert.equal(countProduct(git, baseline, head), count, name + ', from the baseline')
      assert.deepEqual([count, count + 1].map(threshold => reaches(git, baseline, head, threshold)), [true, false], name)
    }
    previous = item
  }
}

// Lists that are too long for one answer are asked for in parts, and one that is too long alone counts.
async function expectParts({ project, baseline, marks }, tools) {
  const { countProduct, gitAt } = await load(tools)
  const git = gitAt(project.root)
  const parts = most => Object.assign((...args) => git(...args), { ask: git.ask, feed: (input, ...args) => {
    if ((args[0] === 'diff-tree' || args.includes('--batch')) && input.trim().split('\n').length > most) throw Object.assign(Error('too long'), { code: 'ENOBUFS' })
    return git.feed(input, ...args)
  } })
  const { count, head } = marks.at(-1)
  assert.equal(countProduct(parts(3), baseline, head), count)
  assert.ok(countProduct(parts(0), baseline, head) > count)
}

function expectSplit({ project, baseline, marks }, tools = plugin) {
  // The whole difference, sorted: a rename leaves the product only when both of its names are managed.
  const at = name => marks.find(item => item.name === name).head
  const before = name => marks[marks.findIndex(item => item.name === name) - 1].head
  return load(tools).then(({ gitAt, splitChanges }) => {
    const git = gitAt(project.root)
    const one = name => splitChanges(git, before(name), at(name))
    assert.deepEqual(one('a mock together with the product'), { product: [{ status: 'M', path: 'src/app.txt' }], design: [{ status: 'M', path: mock(S1) }], harness: [] })
    assert.deepEqual(one('a registered mock alone'), { product: [], design: [{ status: 'M', path: mock(S1) }], harness: [] })
    assert.deepEqual(one('files of the same name in other folders').product.map(item => item.path), ['packages/web/' + doc(S1), 'src/' + mock(S1)])
    const renamed = one('a screen renamed with its registration')
    assert.deepEqual([renamed.product, renamed.design.map(item => [item.status, item.from, item.path]).sort(), renamed.harness.map(item => item.path)],
      [[], [doc, image, mock].map(kind => ['R', kind('S003_menu'), kind('S004_top')]).sort(), [files.registry]])
    assert.deepEqual(one('a mock renamed to a name that is not registered').product, [{ status: 'R', from: mock('S004_top'), path: 'mocks/moved.html' }])
    assert.deepEqual(one('a file of the product moved to a registered name').product, [{ status: 'R', from: 'mocks/moved.html', path: mock('S004_top') }])
    assert.deepEqual(one('a screen deleted with its registration').design, [{ status: 'D', path: mock('S004_top') }, { status: 'D', path: doc('S004_top') }])
    assert.deepEqual(one('a mock under a broken registry').product, [{ status: 'M', path: mock(S1) }])
    assert.deepEqual(one('its mock alone').design, [{ status: 'M', path: mock('画面一覧') }])
    // The command says the same, and refuses to write.
    project.git('checkout', '-q', 'main')
    const { product, design, harness, ...rest } = project.harness(['changes'])
    assert.deepEqual([rest, { product, design, harness }], [{ baseline, head: marks.at(-1).head }, splitChanges(git, baseline, marks.at(-1).head)])
    for (const list of [product, design, harness]) assert.ok(list.length)
    // Sorted like the count: a file that changed before its screen was registered is among the product's changes,
    // and one that was registered from the start is not.
    assert.ok([doc, mock].every(kind => product.some(item => item.path === kind(S1))))
    assert.ok([doc, mock].every(kind => design.some(item => item.path === kind('画面一覧')) && !product.some(item => item.path === kind('画面一覧'))))
    assert.deepEqual(splitChanges(git, at('the registration'), at('the document, the image and both templates')).design.map(item => item.path).sort(),
      [doc(S1), image(S1), mock(S1), 'mocks/_layout.html', 'mocks/_tokens.html'].sort())
    // The registration may lie between the baseline and the change.
    const [first, last] = [at('documents that nobody registered yet'), at('a registered mock alone')]
    assert.deepEqual([splitChanges(git, first, last).product, splitChanges(git, first, last).design.map(item => item.path)], [[], [mock(S1)]])
    project.harness(['changes', '--apply'], /read only/)
  })
}

// Acceptance 03: the steps 0, 1, 1 from the same baseline, and the same answer from the check and both notices.
function notices() {
  const project = withScreens(create(home, '通知 案件'))
  project.apply(['register', ...both])
  const head = project.commit('screens')
  const state = project.load(files.state)
  project.put(files.state, state.replace(/"last_synced_commit": "[^"]+"/, '"last_synced_commit": "' + head + '"'))
  project.commit('synchronised')
  const hook = (host, target = project) => execFileSync(bash, ['--noprofile', '--norc', forward(join(plugin, 'references/scripts/hooks', host === 'codex' ? 'codex_freshness.sh' : 'freshness_check.sh'))],
    { ...target.options, cwd: target.root, env: { ...target.env, ...(host === 'claude' && { CLAUDE_PROJECT_DIR: target.root }) } }).trim()
  const expected = drift => {
    const found = project.harness(['check', '--host', 'both'])
    assert.deepEqual([found.drift, found.stale], [drift, drift >= 1])
    if (!bash) return
    const before = project.tree()
    for (const host of ['claude', 'codex']) {
      const said = hook(host)
      assert.equal(said ? JSON.parse(said).hookSpecificOutput.hookEventName : '', drift >= 1 ? 'SessionStart' : '', host)
    }
    assert.deepEqual(project.tree(), before, 'a notice wrote something')
  }
  expected(0)
  project.put(mock(S1), html(S1, 'one'))
  project.commit('a registered mock')
  expected(0)
  // What the work tree says about the registry does not change the past, staged or not.
  const good = project.load(files.registry)
  const registered = good
  for (const body of ['{', JSON.stringify({ version: 1, screens: [] })]) {
    project.put(files.registry, body)
    const { gitAt, countProduct } = modules
    assert.equal(countProduct(gitAt(project.root), head, 'HEAD'), 0)
    if (bash) assert.deepEqual([hook('claude'), hook('codex')], ['', ''])
    project.git('add', '-A')
    assert.equal(countProduct(gitAt(project.root), head, 'HEAD'), 0)
  }
  // An unusable registry is named by the check, and the count of the product stays visible.
  project.put(files.registry, '{')
  project.put('src/app.txt', 'two\n')
  project.git('reset', '-q')
  project.git('add', 'src/app.txt')
  project.git('commit', '-qm', 'the product alone')
  const broken = project.node('harness.mjs', ['check', '--host', 'both', '--root', project.root])
  assert.equal(broken.status, 1)
  assert.deepEqual([JSON.parse(broken.stdout).drift, JSON.parse(broken.stdout).stale], [1, true])
  assert.match(broken.stderr, /台帳を読めない/)
  if (bash) for (const host of ['claude', 'codex']) assert.ok(hook(host), host)
  project.put(files.registry, registered)
  project.git('reset', '-q', '--hard', 'HEAD~1')
  expected(0)
  project.put(mock(S1), html(S1, 'two'))
  project.put('src/app.txt', 'two\n')
  project.commit('the product and a mock')
  expected(1)
  project.put('src/' + mock(S1), html(S1))
  project.commit('the same name elsewhere')
  expected(2)
  if (!bash) return
  // Whatever goes wrong, the session starts without a word.
  const quiet = (change, undo) => {
    change()
    for (const host of ['claude', 'codex']) assert.equal(hook(host), '', String(change))
    undo()
  }
  const now = project.load(files.state)
  for (const body of ['{', '{}', now.replace(head, 'x; touch y'), now.replace(head, '0'.repeat(40))]) quiet(() => project.put(files.state, body), () => project.put(files.state, now))
  const bare = create(home, '構築前', {}, { init: false })
  for (const host of ['claude', 'codex']) assert.equal(hook(host, bare), '')
  assert.ok(!project.exists('y'))
}

// A notice comes without being asked for, so it never lets Git fetch what a partial clone lacks. The same count
// without the settings of the hook does, which shows that something was missing.
function partialClone() {
  const origin = withScreens(create(home, '元の 案件'))
  origin.git('config', 'uploadpack.allowFilter', 'true')
  for (const [args, name] of [[['register', ...both], 'both screens'], [['unregister', '--screen', S2], 'one screen'], [['register', ...both], 'both again']]) {
    origin.apply(args)
    origin.put('src/app.txt', name)
    origin.commit(name)
  }
  const copy = open(join(home, '部分 複製'), home)
  execFileSync('git', ['clone', '-q', '--no-local', '--filter=blob:none', pathToFileURL(origin.root).href, copy.root], { ...origin.options, stdio: 'pipe' })
  const missing = () => copy.git('rev-list', '--objects', '--all', '--missing=print').split('\n').filter(line => line.startsWith('?')).length
  const before = missing()
  assert.ok(before > 0)
  const hook = execFileSync(bash, ['--noprofile', '--norc', forward(join(plugin, 'references/scripts/hooks/codex_freshness.sh'))], { ...copy.options, cwd: copy.root }).trim()
  assert.deepEqual([hook, missing()], ['', before])
  const asked = copy.node('hooks/count-drift.mjs', [copy.root, copy.state().last_synced_commit, '1'])
  assert.deepEqual([asked.stdout, missing() < before], ['reached', true])
}

// Without a registry anywhere, the count is the one that Git gives and always gave, merges included.
function withoutScreens() {
  const project = create(home, '画面なし')
  for (const name of ['a', 'b']) {
    project.git('checkout', '-q', '-b', name, 'main')
    project.put(name + '.txt', name)
    project.put('mocks/' + name + '.html', name)
    project.commit(name)
  }
  project.git('checkout', '-q', 'main')
  project.put('c.txt', 'c')
  project.commit('c')
  for (const name of ['a', 'b']) project.git('merge', '-q', '--no-ff', '-m', 'merge', name)
  const base = project.git('rev-list', '--max-parents=0', 'HEAD')
  const standard = Number(project.git('rev-list', '--count', base + '..HEAD', '--', '.', ...['.agent', '.claude/references', '.claude/CLAUDE.md',
    'AGENTS.md', 'CLAUDE.md', '.gitignore'].map(path => ':(exclude)' + path)))
  assert.equal(standard, 5)
  assert.equal(modules.countProduct(modules.gitAt(project.root), base, 'HEAD'), standard)
  assert.equal(project.harness(['check', '--host', 'both']).drift, standard)
}

// A registry that is gone at the end still speaks for the commits that had it.
async function cameAndWent(tools = plugin) {
  const project = open(join(home, '台帳の消えた履歴'), home)
  if (!project.exists('src')) {
    create(home, '台帳の消えた履歴')
    project.put(files.registry, JSON.stringify({ version: 1, screens: [{ id: S1, spec: 'specs/x.md', mock: null, capture: null }] }))
    project.put(mock(S1), html(S1))
    project.commit('a screen')
    project.put(mock(S1), html(S1, 'two'))
    project.commit('its mock alone')
    project.remove(files.registry)
    project.put('src/app.txt', 'two\n')
    project.commit('no registry any more, and a change of the product')
  }
  const { countProduct, gitAt } = await load(tools)
  assert.equal(countProduct(gitAt(project.root), 'HEAD~3', 'HEAD'), 1)
}

// A long history of mocks: exact, and the notice stops as soon as it knows. Made with fast-import.
async function longHistory(commits = 6000) {
  const project = withScreens(create(home, '長い履歴'))
  project.apply(['register', ...both])
  const base = project.commit('screens')
  const stream = []
  const data = text => 'data ' + Buffer.byteLength(text) + '\n' + text + '\n'
  // The product changes in the first 40 commits after the baseline, and once in the middle.
  for (let i = 0; i < commits; i++) {
    const path = i < 40 || i === commits / 2 ? 'src/app.txt' : mock(S1)
    stream.push('commit refs/heads/main\ncommitter Sample <sample@example.invalid> ' + (1800000000 + i) + ' +0000\n' + data('c' + i) +
      (i ? '' : 'from ' + base + '\n') + 'M 100644 inline ' + path + '\n' + data('edit ' + i))
  }
  const made = spawnSync('git', ['-C', project.root, 'fast-import', '--quiet', '--force'], { ...project.options, input: stream.join('') })
  assert.equal(made.status, 0, made.stderr)
  project.git('reset', '-q', '--hard')
  const { countProduct, gitAt, reaches } = modules
  const git = gitAt(project.root)
  let looked = 0
  const spy = Object.assign((...args) => {
    const answer = git(...args)
    if (args[0] === 'rev-list' && !args.includes('--count')) {
      assert.ok(args.some(arg => /^--max-count=\d+$/.test(arg)), 'the notice walks without a limit')
      looked += answer ? answer.split('\n').length : 0
    }
    return answer
  }, { feed: git.feed, ask: git.ask })
  const timed = run => {
    const at = performance.now()
    const value = run()
    return [value, Math.round(performance.now() - at)]
  }
  const [count, exact] = timed(() => countProduct(git, base, 'HEAD'))
  assert.equal(count, 41)
  // Two changes of the product lie at the start and in the middle, so the walk has to go on past many mocks.
  const [found, far] = timed(() => reaches(spy, base, 'HEAD', 2))
  assert.deepEqual([found, looked > commits / 2], [true, true])
  assert.equal(reaches(git, base, 'HEAD', 42), false)
  // With the product at the end a few commits are enough.
  for (let i = 0; i < 3; i++) {
    project.put('src/app.txt', 'last ' + i)
    project.commit('product ' + i)
  }
  looked = 0
  assert.equal(reaches(spy, base, 'HEAD', 3), true)
  assert.ok(looked <= 100, looked + ' commits were looked at')
  // The same history without any registry takes the way that it always took.
  const [, whole] = timed(() => project.harness(['check', '--host', 'both']))
  let notice = 'not measured'
  if (bash) [, notice] = timed(() => execFileSync(bash, ['--noprofile', '--norc', forward(join(plugin, 'references/scripts/hooks/codex_freshness.sh'))], { ...project.options, cwd: project.root }))
  console.log(`     ${commits} commits: exact count ${exact} ms, the notice at the far end ${far} ms, harness.mjs check ${whole} ms, SessionStart ${notice} ms`)
}

const weakened = [
  ['a registered mock alone', 'screens/drift.mjs', '.filter(({ commit, parent }) => seen || states.get(commit).size || states.get(parent).size)', '.filter(() => false)'],
  ['the list of changes', 'screens/drift.mjs', 'seen.design.has(path) && !seen.product.has(path)', 'seen.design.has(path)'],
  ['the list of changes', 'screens/drift.mjs', '({ commit, parent }) => seen || states', '({ commit, parent }) => states'],
  ['a mock together with the product', 'screens/drift.mjs', 'differences[i].every(', 'differences[i].some('],
  ['a mock that is not registered', 'screens/registry.mjs', 'for (const path of Object.values(pathsOf(id))) paths.add(path)\n  return paths', "for (const path of Object.values(pathsOf(id))) paths.add(path)\n  return { size: paths.size, has: path => paths.has(path) || path.startsWith('mocks/') }"],
  ['a screen registered and added at once', 'screens/drift.mjs', "(status === 'A' || before.has(path))", 'before.has(path)'],
  ['a screen deleted with its registration', 'screens/drift.mjs', "(status === 'D' || after.has(path))", 'after.has(path)'],
  ['a mock renamed to a name that is not registered', 'screens/drift.mjs', "(status === 'D' || after.has(path))", 'true'],
  ['a mock together with the repair of a broken registry', 'screens/drift.mjs', "(status === 'A' || before.has(path))", 'true'],
  ['a stylesheet below mocks/', 'screens/registry.mjs', "html: `mocks/${id}.html`,", "html: `mocks/${id}.html`, css: 'mocks/css/site.css',"],
  ['the document, the image and both templates', 'screens/registry.mjs', 'screens.length ? Object.values(templates) : []', '[]'],
  ['a branch with a product change and one with a mock', 'screens/drift.mjs', 'commits.filter(commit => !design.has(commit)).length', 'commits.filter(commit => !design.has(commit) || parents.get(commit).length > 1).length'],
  ['the entrances and the ignore file', 'screens/drift.mjs', "'AGENTS.md', 'CLAUDE.md', '.gitignore']", "'AGENTS.md', 'CLAUDE.md']"],
  ['a mock under a broken registry', 'screens/drift.mjs', '      } catch {}', "      } catch { known.set(name, new Set(['mocks/S001_login.html'])) }"],
  ['a registered mock alone', 'screens/drift.mjs', "objects(git, [head + ':' + registryFile])[0].name !== undefined ||\n  ", ''],
  ['came and went', 'screens/drift.mjs', " ||\n  git('rev-list', '--full-history', '--max-count=1', range, '--', registryFile) !== ''", ''],
  ['in parts', 'screens/drift.mjs', 'const data = readable.length ?', 'for (const { name } of wanted) known.set(name, none)\n    const data = readable.length ?'],
  ['in parts', 'screens/drift.mjs', "if (error.code !== 'ENOBUFS') throw error", 'return commits.length']
]

const started = performance.now()
const timed = async (name, run) => {
  const at = performance.now()
  const result = await run()
  console.log('PASS', name, Math.round((performance.now() - at) / 1000) + 's')
  return result
}
const modules = await load(plugin)
try {
  const built = await timed('a history of screens and product', history)
  await timed('the count at each of ' + built.marks.length + ' steps', () => expectCounts(built, plugin))
  await timed('more than Git answers at once', () => expectParts(built, plugin))
  await timed('a project without screens: the count of Git itself', withoutScreens)
  await timed('a registry that came and went', () => cameAndWent())
  await timed('the whole difference by what it belongs to', () => expectSplit(built))
  await timed('acceptance 03: the check and both notices agree' + (bash ? '' : ' (notices skipped: pass the path of bash)'), notices)
  if (bash) await timed('a notice fetches nothing for a partial clone', partialClone)
  await timed('a long history of mocks', () => longHistory())
  await timed('weakened copies are noticed', async () => {
    const apart = { 'in parts': tools => expectParts(built, tools), 'came and went': cameAndWent, 'the list of changes': tools => expectSplit(built, tools) }
    for (const [i, [step, file, from, to]] of weakened.entries()) {
      assert.ok(Object.hasOwn(apart, step) || built.marks.some(item => item.name === step), step)
      const tools = changedPlugin(home, 'weak-' + i, [[file, from, to]])
      const run = () => Object.hasOwn(apart, step) ? apart[step](tools) : expectCounts(built, tools, step)
      await assert.rejects(run, assert.AssertionError, 'went unnoticed: ' + step + ' / ' + to)
    }
  })
  console.log('PASS product drift with managed screens:', built.marks.length, 'steps,', weakened.length, 'weakened copies rejected in', Math.round((performance.now() - started) / 1000) + 's')
} finally {
  rmSync(home, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 })
}
