// How far the product has moved since the Git baseline. Commits that change nothing but the harness and the
// documents, mocks and images of the screens do not count. Which files those are is what the registry said in
// the commit before and after the change, never what the work tree says now. harness.mjs and the SessionStart
// hook use the same functions. Nothing is written, and Git gets nothing from elsewhere.
//
// The history can come from anybody, and a repository of a few kilobytes can stand for hundreds of millions of
// paths. So trees are compared one level at a time, only the folders that can hold managed files are opened, and
// the registries are read in parts.
import { posix } from 'node:path'
import { sha256 } from '../project-files.mjs'
import { foldersOf, managedFolders, managedPaths, maxRegistry, parseRegistry, registryFile } from './registry.mjs'

// The harness itself, with the places that earlier versions used.
const harness = ['.agent', '.claude/references', '.claude/CLAUDE.md', 'AGENTS.md', 'CLAUDE.md', '.gitignore']
const pathspec = ['--', '.', ...harness.map(path => ':(exclude)' + path)]
// The folders that hold managed files or a part of the harness. What lies in any other folder is the product's.
const opened = new Set([...foldersOf(harness), ...managedFolders])
const emptyTree = '4b825dc642cb6eb9a060e54bf8d69288fbee4904'
const none = new Set()
const batch = 5000
const maxRead = 8 * maxRegistry
const maxListed = 100000
const maxKept = 2000000

const words = text => text.toString('utf8').split('\n').filter(Boolean)
const lines = items => items.map(item => item + '\n').join('')
// One answer for each line. An object that is not there has no name.
const objects = (git, names) => names.length ? words(git.feed(lines(names), 'cat-file',
  '--batch-check=%(objectname) %(objecttype) %(objectsize)')).map(line => {
  const [, name, type, size] = /^([0-9a-f]{40}) (\w+) (\d+)$/.exec(line) ?? []
  return { name, type, size: Number(size) }
}) : []

// What differs between the two trees of each pair, a folder as one entry. A project can ask Git to leave out the
// changes of a submodule; they are the product's all the same.
function compare(git, pairs, ...paths) {
  const found = pairs.map(() => [])
  let at = -1
  const output = git.feed(lines(pairs.map(pair => pair.join(' '))), 'diff-tree', '--stdin', '-z', '--no-renames',
    '--ignore-submodules=none', '--', ...paths).toString('utf8').split('\0')
  for (let i = 0; i < output.length; i++) {
    let entry = output[i]
    // A pair without a difference has its header all the same.
    for (let header; (header = /^[0-9a-f]{40} [0-9a-f]{40}\n/.exec(entry)); entry = entry.slice(header[0].length)) at++
    if (!entry) continue
    const [from, to, old, now, status] = entry.slice(1).split(' ')
    found[at].push({ from, to, old, now, status, name: output[++i] })
  }
  if (at !== pairs.length - 1) throw Error('Unexpected answer of git diff-tree')
  return found
}
// The two trees of an entry that is a folder on one side at least. A file and a folder of one name are two entries.
const isFolder = mode => mode === '040000'
const inside = ({ from, to, old, now }) => [isFolder(from) ? old : emptyTree, isFolder(to) ? now : emptyTree]

// The files that a registry manages, by the name of its blob. One that cannot be read manages nothing, so it
// never hides a change of the product; the check of the work tree reports it. The same goes for one that a
// partial clone lacks, and lacking takes its name.
function openRegistries(git, lacking) {
  const known = new Map([[undefined, none]])
  const nameIn = new Map([[undefined, undefined]])
  // Most versions have the same screens, and what they manage is kept once. When that is too much altogether, the
  // versions after it manage nothing, like one that cannot be read.
  const shared = new Map()
  let kept = 0
  function share(paths) {
    // Long texts of one length all look the same to a Map until it compares them, so it gets their digest.
    const key = sha256([...paths].join('\n'))
    if (!shared.has(key) && (kept += paths.size) <= maxKept) shared.set(key, paths)
    return shared.get(key) ?? none
  }
  function read(wanted) {
    // Asked in a way that has Git neither look elsewhere for the missing ones nor give up on them.
    const have = new Set(words(git.feed(lines(wanted), 'rev-list', '--objects', '--no-object-names', '--missing=print',
      '--ignore-missing', '--stdin')))
    for (const name of wanted) {
      known.set(name, none)
      if (!have.has(name)) lacking.add(name)
    }
    const readable = objects(git, wanted.filter(name => have.has(name))).filter(item => item.size <= maxRegistry)
    while (readable.length) {
      const part = []
      for (let sum = 0; readable.length && (sum += readable[0].size) <= maxRead;) part.push(readable.shift())
      const data = git.feed(lines(part.map(item => item.name)), 'cat-file', '--batch')
      let at = 0
      for (const { name, size } of part) {
        git.inTime()
        const start = data.indexOf(10, at) + 1
        try {
          known.set(name, share(managedPaths(parseRegistry(new TextDecoder('utf-8', { fatal: true }).decode(data.subarray(start, start + size))))))
        } catch {}
        at = start + size + 1
      }
    }
  }
  // Takes the folder of the registry in each commit.
  return folders => {
    const names = folders.map(({ name, type }) => type === 'tree' ? name : undefined)
    const fresh = [...new Set(names)].filter(name => !nameIn.has(name))
    if (fresh.length) for (const [i, [entry]] of compare(git, fresh.map(name => [emptyTree, name]), posix.basename(registryFile)).entries()) {
      nameIn.set(fresh[i], entry?.to.startsWith('100') ? entry.now : undefined)
    }
    const wanted = [...new Set(names.map(name => nameIn.get(name)))].filter(name => !known.has(name))
    if (wanted.length) read(wanted)
    return names.map(name => known.get(nameIn.get(name)))
  }
}

// The changes outside the harness for each pair of trees: the files in the opened folders, and any other folder
// as one change, whatever lies below it.
function changes(git, pairs) {
  const found = pairs.map(() => [])
  for (let level = pairs.map((trees, at) => ({ trees, at, folder: '' })); level.length;) {
    const below = []
    for (const [i, entries] of compare(git, level.map(item => item.trees)).entries()) {
      const { at, folder } = level[i]
      for (const entry of entries) {
        const path = folder + entry.name
        if (harness.includes(path)) continue
        if (opened.has(path) && [entry.from, entry.to].some(isFolder)) below.push({ trees: inside(entry), at, folder: path + '/' })
        else found[at].push({ status: entry.status, path, file: [entry.from, entry.to].every(mode => /^(?:100|000)/.test(mode)) })
      }
    }
    level = below
  }
  return found
}

// An addition belongs to the state after it, a deletion to the one before, and any other change to both. A
// rename comes as a deletion and an addition, so both of its names are looked at. A link, a submodule or a folder
// in the place of a managed file is not one.
const managed = ({ status, path, file }, before, after) => file &&
  (status === 'A' || before.has(path)) && (status === 'D' || after.has(path))

// Which of the commits change the product. All of them already change something outside the harness. seen takes the
// changed paths by what they belonged to at that time: those of the design, and where it asks for them those of the
// product too, for which every commit is looked at.
function classify(git, commits, registries, seen) {
  const parents = new Map(words(git.feed(lines(commits), 'rev-list', '--no-walk=unsorted', '--parents', '--stdin'))
    .map(line => line.split(' ')).map(([commit, ...rest]) => [commit, rest]))
  const names = [...new Set(commits.flatMap(commit => [commit, ...parents.get(commit)]))]
  // The tree of each commit and the folder of its registry, in turn.
  const found = objects(git, names.flatMap(name => [name + '^{tree}', name + ':' + posix.dirname(registryFile)]))
  const trees = new Map(names.map((name, i) => [name, found[2 * i].name])).set(emptyTree, emptyTree)
  const states = new Map(registries(names.map((_, i) => found[2 * i + 1])).map((state, i) => [names[i], state])).set(emptyTree, none)
  // Where no registry says anything, the commit counts as it always did.
  const pairs = commits.flatMap(commit => (parents.get(commit).length ? parents.get(commit) : [emptyTree])
    .map(parent => ({ commit, parent }))).filter(({ commit, parent }) => seen.product || states.get(commit).size || states.get(parent).size)
  const differences = changes(git, pairs.map(({ commit, parent }) => [trees.get(parent), trees.get(commit)]))
  // A commit whose difference to one of its parents lies in the design alone brings no product change of its own. For a
  // merge that can be no difference at all. Any other commit without one is not understood, and counts.
  const design = new Set(pairs.filter(({ commit, parent }, i) => (differences[i].length || parents.get(commit).length > 1) &&
    differences[i].every(change => managed(change, states.get(parent), states.get(commit)))).map(pair => pair.commit))
  for (const [commit, sides] of Map.groupBy(pairs.keys(), i => pairs[i].commit)) {
    const paths = wanted => sides.map(i => new Set(differences[i]
      .filter(change => managed(change, states.get(pairs[i].parent), states.get(pairs[i].commit)) === wanted).map(change => change.path)))
    // What a merge took from one side was looked at where it was made. What differs from every side came with the merge.
    if (parents.get(commit).length < 2) for (const path of paths(true)[0]) seen.design.add(path)
    if (!seen.product) continue
    const [first, ...others] = paths(false)
    for (const path of first) if (others.every(side => side.has(path))) seen.product.add(path)
  }
  return commits.filter(commit => !design.has(commit)).length
}

// Commits whose lists of paths are too long together are taken in smaller parts. One that is too long alone
// changes far more than the screens.
function count(git, commits, registries, seen) {
  try { return classify(git, commits, registries, seen) } catch (error) {
    if (error.code !== 'ENOBUFS') throw error
    const half = commits.length >> 1
    return half ? count(git, commits.slice(0, half), registries, seen) + count(git, commits.slice(half), registries, seen) : 1
  }
}

// What differs outside the harness between the two ends, by what it belongs to. A merge can take the files of a side that
// is older than the baseline, and Git leaves such a merge out of its walk. So a file that no commit of the walk changed
// is design where a registry at one of the ends manages it.
function between(git, baseline, head, registries, seen) {
  const ends = registries(objects(git, [baseline, head].map(commit => commit + ':' + posix.dirname(registryFile))))
  const [found] = changes(git, [[baseline, head].map(commit => git('rev-parse', '--verify', commit + '^{tree}'))])
  return found.map(({ path, file }) => ({ path, design: file && !seen.product?.has(path) && (seen.design.has(path) || ends.some(paths => paths.has(path))) }))
}

// Where no commit counts, the product can still have been taken back by a merge.
function turnedBack(git, baseline, head, registries, seen) {
  if (git('rev-list', '--merges', '--max-count=1', baseline + '..' + head) === '') return false
  try { return between(git, baseline, head, registries, seen).some(({ design }) => !design) } catch (error) {
    if (error.code !== 'ENOBUFS') throw error
    return true
  }
}

// Whether a registry was there at any point of the range. Most projects never have one.
const registered = (git, range, head) => git('ls-tree', head, '--', registryFile) !== '' ||
  git('rev-list', '--full-history', '--max-count=1', range, '--', registryFile) !== ''

export function countProduct(git, baseline, head, lacking = new Set()) {
  const range = baseline + '..' + head
  // Without one, Git counts by itself, and no commit has to be looked at.
  if (!registered(git, range, head)) return Number(git('rev-list', '--count', range, ...pathspec))
  const commits = words(git('rev-list', range, ...pathspec))
  const registries = openRegistries(git, lacking), seen = { design: new Set() }
  let found = 0
  for (let i = 0; i < commits.length; i += batch) found += count(git, commits.slice(i, i + batch), registries, seen)
  return found || Number(turnedBack(git, baseline, head, registries, seen))
}

// Whether the count reaches the threshold. The walk stops there.
export function reaches(git, baseline, head, threshold) {
  const range = baseline + '..' + head
  const registries = openRegistries(git, new Set()), seen = { design: new Set() }
  // Where nothing was found, the check still finds one change in a merge that took the product back.
  const last = () => threshold === 1 && registered(git, range, head) && turnedBack(git, baseline, head, registries, seen)
  // The classification only takes commits away, so most sessions end here.
  if (Number(git('rev-list', '--count', '--max-count=' + threshold, range, ...pathspec)) < threshold) return last()
  let found = 0
  for (let skip = 0, size = Math.min(Math.max(threshold, 50), batch); ; skip += size, size = Math.min(size * 4, batch)) {
    const commits = words(git('rev-list', '--max-count=' + size, '--skip=' + skip, range, ...pathspec))
    if (commits.length) found += count(git, commits, registries, seen)
    if (found >= threshold) return true
    if (commits.length < size) return last()
  }
}

// Git keeps the whole list of a comparison in memory before it says a word, so the size is found out first.
function checkSize(git, trees) {
  let found = 0
  for (let level = [trees], depth = 0; level.length; depth++) {
    let entries
    try { entries = compare(git, level).flat() } catch (error) { if (error.code !== 'ENOBUFS') throw error }
    found += entries?.length ?? Infinity
    if (found > maxListed || depth > 100) {
      throw Error('More than ' + maxListed + ' files and folders differ from the baseline, or they lie more than 100 folders deep. That is ' +
        'too much to list. Compare the folders one by one')
    }
    level = entries.filter(({ from, to }) => [from, to].some(isFolder)).map(inside)
  }
}

const inHarness = path => harness.some(entry => path === entry || path.startsWith(entry + '/'))
// The whole difference between two commits, sorted by what it belongs to. A file belongs to the design when it only
// changed while its screen was registered, so the list holds what the count is about. The count and the list decide alike.
export function splitChanges(git, baseline, head, lacking = new Set()) {
  const seen = { product: new Set(), design: new Set() }
  const range = baseline + '..' + head
  let latest = none, design = none
  checkSize(git, [baseline, head].map(commit => git('rev-parse', '--verify', commit + '^{tree}')))
  if (registered(git, range, head)) {
    const commits = words(git('rev-list', range, ...pathspec))
    const registries = openRegistries(git, lacking)
    for (let i = 0; i < commits.length; i += batch) count(git, commits.slice(i, i + batch), registries, seen)
    design = new Set(between(git, baseline, head, registries, seen).filter(item => item.design).map(item => item.path));
    [latest] = registries(objects(git, [head + ':' + posix.dirname(registryFile)]))
  }
  const list = renames => git.feed('', 'diff-tree', '-r', '-z', renames, '--ignore-submodules=none', '--name-status', baseline, head)
  let output
  // A renamed file that was edited as well is only known by its contents, which a partial clone may lack.
  try { output = list('-M') } catch { output = list('-M100%') }
  output = output.toString('utf8').split('\0')
  const kind = path => inHarness(path) ? 'harness' : design.has(path) ? 'design' : 'product'
  const result = { product: [], design: [], harness: [] }
  for (let i = 0; i + 1 < output.length; i++) {
    const status = output[i][0]
    const from = output[++i]
    const path = status === 'R' ? output[++i] : from
    const kinds = [kind(from), kind(path)]
    // Both sides have to be the harness's or the design's own to leave the product.
    const to = kinds.includes('product') ? 'product' : kinds.includes('design') ? 'design' : 'harness'
    // What a screen brought along from before its registration counts as it always did, but no document of the product
    // has anything to take over from it.
    const early = to === 'product' && [from, path].every(name => latest.has(name))
    result[to].push({ status, ...(status === 'R' && { from }), path, ...(early && { registered: true }) })
  }
  return result
}
