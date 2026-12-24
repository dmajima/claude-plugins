// How far the product has moved since the Git baseline. Commits that change nothing but the harness and the
// documents, mocks and images of the screens do not count. Which files those are is what the registry said in
// the commit before and after the change, never what the work tree says now. harness.mjs and the SessionStart
// hook use the same functions. Nothing is written.
import { managedPaths, maxRegistry, parseRegistry, registryFile } from './registry.mjs'

// The harness itself, with the places that earlier versions used.
const harness = ['.agent', '.claude/references', '.claude/CLAUDE.md', 'AGENTS.md', 'CLAUDE.md', '.gitignore']
const pathspec = ['--', '.', ...harness.map(path => ':(exclude)' + path)]
const emptyTree = '4b825dc642cb6eb9a060e54bf8d69288fbee4904'
const none = new Set()
const batch = 5000

const words = text => text.split('\n').filter(Boolean)
// One answer for each line. An object that is not there has no name.
const objects = (git, names) => names.length ? words(git.feed(names.join('\n') + '\n', 'cat-file',
  '--batch-check=%(objectname) %(objecttype) %(objectsize)').toString('utf8')).map(line => {
  const [, name, type, size] = /^([0-9a-f]{40,64}) (\w+) (\d+)$/.exec(line) ?? []
  return { name, type, size: Number(size) }
}) : []

// The files that a registry manages, by the name of its blob. One that cannot be read manages nothing, so it
// never hides a change of the product; the check of the work tree reports it.
function openRegistries(git) {
  const known = new Map([[undefined, none]])
  return found => {
    const wanted = [...new Map(found.filter(item => !known.has(item.name)).map(item => [item.name, item])).values()]
    const readable = wanted.filter(({ type, size }) => type === 'blob' && size <= maxRegistry).map(item => item.name)
    const data = readable.length ? git.feed(readable.join('\n') + '\n', 'cat-file', '--batch') : undefined
    // Only now: when Git has too much to say at once, the same registries are asked for again in parts.
    for (const { name } of wanted) known.set(name, none)
    let at = 0
    for (const name of readable) {
      const start = data.indexOf(10, at) + 1
      const size = Number(data.toString('latin1', at, start - 1).split(' ')[2])
      try {
        known.set(name, managedPaths(parseRegistry(new TextDecoder('utf-8', { fatal: true }).decode(data.subarray(start, start + size)))))
      } catch {}
      at = start + size + 1
    }
    return found.map(item => known.get(item.name))
  }
}

// The changed paths for each pair of trees. A pair without a difference has its header all the same.
function changes(git, pairs) {
  const found = pairs.map(() => [])
  let at = -1
  const output = git.feed(pairs.map(pair => pair.join(' ') + '\n').join(''), 'diff-tree', '--stdin', '-r', '-z',
    '--no-renames', '--name-status', ...pathspec).toString('utf8').split('\0')
  for (let i = 0; i < output.length; i++) {
    let status = output[i]
    for (let header; (header = /^[0-9a-f]{40,64} [0-9a-f]{40,64}\n/.exec(status)); status = status.slice(header[0].length)) at++
    if (status) found[at].push({ status, path: output[++i] })
  }
  if (at !== pairs.length - 1) throw Error('Unexpected answer of git diff-tree')
  return found
}

// An addition belongs to the state after it, a deletion to the one before, and any other change to both. A
// rename comes as a deletion and an addition, so both of its names are looked at.
const managed = ({ status, path }, before, after) =>
  (status === 'A' || before.has(path)) && (status === 'D' || after.has(path))

// Which of the commits change the product. All of them already change something outside the harness. seen takes the
// changed paths by what they belonged to at that time, and then every commit is looked at.
function classify(git, commits, registries, seen) {
  const parents = new Map(words(git.feed(commits.join('\n') + '\n', 'rev-list', '--no-walk=unsorted', '--parents', '--stdin')
    .toString('utf8')).map(line => line.split(' ')).map(([commit, ...rest]) => [commit, rest]))
  const names = [...new Set(commits.flatMap(commit => [commit, ...parents.get(commit)]))]
  // The registry and the tree of each commit, in turn.
  const found = objects(git, names.flatMap(name => [name + ':' + registryFile, name + '^{tree}']))
  const states = new Map(registries(names.map((_, i) => found[2 * i])).map((state, i) => [names[i], state])).set(emptyTree, none)
  const trees = new Map(names.map((name, i) => [name, found[2 * i + 1].name])).set(emptyTree, emptyTree)
  // Where no registry says anything, the commit counts as it always did.
  const pairs = commits.flatMap(commit => (parents.get(commit).length ? parents.get(commit) : [emptyTree])
    .map(parent => ({ commit, parent }))).filter(({ commit, parent }) => seen || states.get(commit).size || states.get(parent).size)
  const differences = pairs.length ? changes(git, pairs.map(({ commit, parent }) => [trees.get(parent), trees.get(commit)])) : []
  // A commit whose difference to one of its parents lies in the design alone brings no product change of its own.
  const design = new Set(pairs.filter(({ commit, parent }, i) =>
    differences[i].every(change => managed(change, states.get(parent), states.get(commit)))).map(pair => pair.commit))
  if (seen) for (const [i, { commit, parent }] of pairs.entries()) {
    // What a merge brings from one side was looked at where it was made.
    if (parents.get(commit).length > 1) continue
    for (const change of differences[i]) (managed(change, states.get(parent), states.get(commit)) ? seen.design : seen.product).add(change.path)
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

// Whether a registry was there at any point of the range. Most projects never have one.
const registered = (git, range, head) => objects(git, [head + ':' + registryFile])[0].name !== undefined ||
  git('rev-list', '--full-history', '--max-count=1', range, '--', registryFile) !== ''

export function countProduct(git, baseline, head) {
  const range = baseline + '..' + head
  // Without one, Git counts by itself, and no commit has to be looked at.
  if (!registered(git, range, head)) return Number(git('rev-list', '--count', range, ...pathspec))
  const commits = words(git('rev-list', range, ...pathspec))
  const registries = openRegistries(git)
  let found = 0
  for (let i = 0; i < commits.length; i += batch) found += count(git, commits.slice(i, i + batch), registries)
  return found
}

// Whether the count reaches the threshold. The walk stops there.
export function reaches(git, baseline, head, threshold) {
  const range = baseline + '..' + head
  // The classification only takes commits away, so most sessions end here.
  if (Number(git('rev-list', '--count', '--max-count=' + threshold, range, ...pathspec)) < threshold) return false
  const registries = openRegistries(git)
  let found = 0
  for (let skip = 0, size = Math.min(Math.max(threshold, 50), batch); ; skip += size, size = Math.min(size * 4, batch)) {
    const commits = words(git('rev-list', '--max-count=' + size, '--skip=' + skip, range, ...pathspec))
    if (commits.length) found += count(git, commits, registries)
    if (found >= threshold) return true
    if (commits.length < size) return false
  }
}

const inHarness = path => harness.some(entry => path === entry || path.startsWith(entry + '/'))
// The whole difference between two commits, sorted by what it belongs to. A file belongs to the design when it only
// changed while its screen was registered, so the list holds what the count is about.
export function splitChanges(git, baseline, head) {
  const seen = { product: new Set(), design: new Set() }
  const range = baseline + '..' + head
  if (registered(git, range, head)) {
    const commits = words(git('rev-list', range, ...pathspec))
    const registries = openRegistries(git)
    for (let i = 0; i < commits.length; i += batch) count(git, commits.slice(i, i + batch), registries, seen)
  }
  const output = git.feed('', 'diff-tree', '-r', '-z', '-M', '--name-status', baseline, head).toString('utf8').split('\0')
  const kind = path => inHarness(path) ? 'harness' : seen.design.has(path) && !seen.product.has(path) ? 'design' : 'product'
  const result = { product: [], design: [], harness: [] }
  for (let i = 0; i + 1 < output.length; i++) {
    const status = output[i][0]
    const from = output[++i]
    const path = status === 'R' ? output[++i] : from
    const kinds = [kind(from), kind(path)]
    // Both sides have to be the harness's or the design's own to leave the product.
    const to = kinds.includes('product') ? 'product' : kinds.includes('design') ? 'design' : 'harness'
    result[to].push(status === 'R' ? { status, from, path } : { status, path })
  }
  return result
}
