// Compare recorded evidence with what is there now. Reads only.
import { contentOf, InputError, LIMITS, locate, readFile } from './files.mjs'
import { mask } from './mask.mjs'
import { listFiles, search } from './scan.mjs'
import { digest } from './store.mjs'

const squeeze = text => text.replace(/\s+/g, ' ').trim()

// Lines before and after tell apart several copies of the same text.
export const surroundings = (lines, from, to) => ({ before: lines.slice(Math.max(0, from - 3), from - 1), after: lines.slice(to, to + 2) })
export function findBlock(lines, block) {
  const found = []
  for (let i = 0; i + block.length <= lines.length; i++) if (block.every((line, k) => lines[i + k] === line)) found.push(i + 1)
  return found
}

export function place(lines, item) {
  const block = item.excerpt.split('\n')
  const [from, to] = item.lines
  if (block.every((line, k) => lines[from - 1 + k] === line)) return { state: 'same', lines: [from, to] }
  const score = start => {
    const near = surroundings(lines, start, start + block.length - 1)
    return [...near.before, null, ...near.after].filter(line => line !== null && line.trim() && [...item.before, ...item.after].includes(line)).length
  }
  const found = findBlock(lines, block)
  const short = block.length < 3
  if (found.length) {
    // A copy elsewhere must not hide that the original was changed.
    const best = Math.max(...found.map(score))
    const top = found.filter(start => score(start) === best)
    const sure = top.length === 1 && (best > 0 || (!short && item.copies === 1 && found.length === 1))
    return sure ? { state: 'moved', lines: [top[0], top[0] + block.length - 1] } : { state: 'ambiguous', lines: found.slice(0, 5) }
  }
  const loose = findBlock(lines.map(squeeze), block.map(squeeze))
  if (loose.length === 1 && block.some(line => line.trim())) return { state: 'spaces', lines: [loose[0], loose[0] + block.length - 1] }
  return { state: 'changed' }
}

export function inspect(item, { repos, dir, known = [], names = new Map() }) {
  if (item.kind === 'web' || item.kind === 'person') return { state: 'same', manual: true }
  if (item.kind === 'commit') {
    const repo = repos.get(item.repo ?? '')
    if (!repo?.git || repo.attempt('cat-file', '-e', item.commit + '^{commit}') === null) return { state: 'missing' }
    const inHistory = repo.attempt('merge-base', '--is-ancestor', item.commit, 'HEAD') !== null
    return { state: 'same', ...(!inHistory && { note: 'not in the current history' }) }
  }
  try {
    if (item.kind !== 'file') {
      const { full } = locate(dir, item.path)
      return { state: digest(readFile(full, LIMITS.taskBytes)) === item.digest ? 'same' : 'changed' }
    }
    if (item.pinned) return { state: 'same', note: 'pinned to ' + item.commit.slice(0, 8) }
    const repo = repos.get(item.repo ?? '')
    if (!repo) return { state: 'missing' }
    const read = path => {
      const file = locate(repo.root, path)
      const { text } = contentOf(file.path, readFile(file.full, LIMITS.fileBytes), item.encoding)
      return mask(text, { path: file.path, known }).text.split('\n')
    }
    try { return { path: item.path, ...place(read(item.path), item) } } catch (error) {
      if (!(error instanceof InputError) || !/^file not found/.test(error.message)) throw error
    }
    // The file may have been moved. Accept only one file of the same name that holds the same text.
    if (!names.has(repo)) names.set(repo, listFiles(repo).files)
    const base = '/' + item.path.split('/').at(-1)
    const candidates = names.get(repo).filter(path => ('/' + path).endsWith(base) && path !== item.path)
      .map(path => ({ path, ...place(read(path), item) })).filter(result => result.state === 'same' || result.state === 'moved')
    return candidates.length === 1 ? { ...candidates[0], state: 'moved' } : { state: 'missing' }
  } catch (error) {
    if (!(error instanceof InputError)) throw error
    return { state: 'missing', note: error.message }
  }
}

export function inspectAll(state, repos, known) {
  const names = new Map()
  return new Map(state.ledger.evidence.map(item => [item.id, inspect(item, { repos, dir: state.dir, known, names })]))
}

// Run the recorded searches again and compare by text, because line numbers shift.
export function compareScans(state, repos, known) {
  const count = rows => rows.reduce((map, row) => map.set(row, (map.get(row) ?? 0) + 1), new Map())
  return state.ledger.scans.map(scan => {
    const repo = repos.get(scan.repo ?? '')
    if (!repo) return { id: scan.id, error: 'repository is not available' }
    try {
      const now = search(repo, scan, known)
      const key = hit => hit.path + '\0' + hit.text
      const before = count(state.hits.filter(hit => hit.by.includes(scan.id)).map(key)), after = count(now.hits.map(key))
      const diff = (a, b) => [...a].flatMap(([row, n]) => Array(Math.max(0, n - (b.get(row) ?? 0))).fill(row.split('\0')))
      const lineOf = ([path, text]) => ({ path, text, line: now.hits.find(hit => hit.path === path && hit.text === text)?.line })
      return { id: scan.id, before: scan.total, now: now.total, added: diff(after, before).map(lineOf), removed: diff(before, after).map(([path, text]) => ({ path, text })) }
    } catch (error) {
      if (!(error instanceof InputError)) throw error
      return { id: scan.id, error: error.message }
    }
  })
}
