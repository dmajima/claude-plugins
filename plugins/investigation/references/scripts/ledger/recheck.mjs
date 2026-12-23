// Compare recorded evidence with what is there now. Reads only.
import { changeOf, follow, lineOf } from './change.mjs'
import { contentOf, decode, digest, InputError, LIMITS, locate, natureOf, readFile, unify } from './files.mjs'
import { kindOf } from './kinds.mjs'
import { HIDDEN, recall, recallPart } from './mask.mjs'
import { listFiles, prepare, runAll, unread } from './scan.mjs'

const squeeze = text => text.replace(/\s+/g, ' ').trim()

// Lines before and after tell apart several copies of the same text.
export const surroundings = (lines, from, to) => ({ before: lines.slice(Math.max(0, from - 4), from - 1), after: lines.slice(to, to + 3) })
export function findBlock(lines, block) {
  const tests = block.map(recallPart)
  const found = []
  for (let i = 0; i + tests.length <= lines.length; i++) if (tests.every((is, k) => is(lines[i + k]))) found.push(i + 1)
  return found
}
// Braces and blank lines say nothing about a place.
const letters = text => (text.match(/[\p{L}\p{N}]/gu) ?? []).length

// Report "moved" only when the text is surely the one that was quoted. An equal line somewhere else must never hide
// that the original was changed, so every doubt ends in "changed" or "ambiguous".
export function place(lines, item) {
  const block = item.excerpt.split('\n')
  const [from] = item.lines
  // The next line says more about a place than the third one.
  const near = [...item.before.map((line, i) => [i - item.before.length, line, i - item.before.length + 4]), ...item.after.map((line, i) => [block.length + i, line, 3 - i])]
    .filter(([, line]) => line.trim()).map(([at, line, weight]) => ({ at, is: recall(line), weight: letters(line) >= 3 ? weight : 0 }))
  const total = near.reduce((sum, n) => sum + n.weight, 0)
  const matching = start => near.filter(n => start + n.at >= 1 && start + n.at <= lines.length && n.is(lines[start + n.at - 1]))
  const score = start => matching(start).reduce((sum, n) => sum + n.weight, 0)
  const untouched = start => total > 0 && matching(start).length === near.length
  const mostly = start => score(start) * 2 > total
  const at = (state, start) => ({ state, lines: [start, start + block.length - 1] })

  const found = findBlock(lines, block)
  const home = found.includes(from)
  if (home && (item.copies === 1 || mostly(from))) return at('same', from)
  const loose = findBlock(lines.map(squeeze), block.map(squeeze))
  if (!found.length) return loose.length === 1 && block.some(line => line.trim()) ? at('spaces', loose[0]) : { state: 'changed' }

  // The old neighbours still stand together, with something else between them.
  if (total) for (let start = 1; start + block.length - 1 <= lines.length; start++) {
    if (!found.includes(start) && untouched(start)) return loose.includes(start) ? at('spaces', start) : { state: 'changed' }
  }
  if (home && found.length >= item.copies) return at('same', from)
  const doubt = { state: 'ambiguous', lines: found.slice(0, 5) }
  const best = Math.max(...found.map(score))
  const top = found.filter(start => score(start) === best)
  if (top.length > 1) return doubt
  // One of several copies is gone: only an untouched neighbourhood tells which one is left.
  if (found.length < item.copies) return untouched(top[0]) ? at('moved', top[0]) : doubt
  if (mostly(top[0])) return at('moved', top[0])
  return item.copies === 1 && found.length === 1 && (best > 0 || letters(item.excerpt) >= 40) ? at('moved', top[0]) : doubt
}

// In these files the depth of a line is part of its meaning.
const layout = /\.(?:pyi?|ya?ml|haml|slim|pug|jade|sass|styl|coffee|fsx?|hs|elm|nim|mk)$|(?:^|\/)makefile$/i
const alive = state => ['same', 'spaces', 'moved'].includes(state)
const rows = (text, [from, to]) => text.split('\n').slice(from - 1, to).join('\n')

// Text that reads the same may still mean something else: put into a comment, indented differently, or hidden when it was recorded.
function compare(item, path, bytes, old) {
  const readings = [undefined, item.encoding].flatMap(name => { try { return [contentOf(path, bytes, name)] } catch (error) { if (error instanceof InputError) return []; throw error } })
  if (!readings.length) contentOf(path, bytes)
  const placed = readings.map(({ text, encoding }) => ({ encoding, text, ...place(text.split('\n'), item) }))
  const { text, encoding, ...found } = placed.find(result => alive(result.state)) ?? placed[0]
  if (!alive(found.state)) return found
  if (found.state === 'spaces' && layout.test(path)) return { state: 'changed', note: 'the indentation changed' }
  if (item.nature === 'code' && natureOf(path, text.split('\n'), ...found.lines) === 'comment') return { state: 'changed', note: 'it is inside a comment now' }
  if (!item.excerpt.includes(HIDDEN)) return found
  // What was hidden is not in the ledger. The version it was taken from still tells whether it changed.
  const before = old && decode(old, item.encoding), after = decode(bytes, encoding)
  if (!before) return { ...found, note: 'its hidden part cannot be compared' }
  return squeeze(rows(unify(before.text), item.lines)) === squeeze(rows(unify(after.text), found.lines)) ? found : { state: 'changed', note: 'a hidden value changed' }
}

function inspect(item, { repos, dir, names, base }) {
  const kind = kindOf(item)
  if (kind.typed) return { state: 'same', manual: true }
  const repo = repos.get(item.repo ?? '')
  if (!kind.own && !repo) return { state: 'missing', note: `repository "${item.repo}" is not available here` }
  if (item.kind === 'commit') {
    if (!repo.git || repo.attempt('cat-file', '-e', item.commit + '^{commit}') === null) return { state: 'missing' }
    const inHistory = repo.attempt('merge-base', '--is-ancestor', item.commit, 'HEAD') !== null
    const note = !inHistory && { note: 'not in the current history' }
    if (item.places === undefined) return { state: 'same', ...note }
    const change = changeOf(repo, item.commit, item.path, item.encoding), now = follow(repo, item.path, change, lineOf(change, item.expect), item.encoding)
    return (now.added ? now.places < item.places : now.places > item.places) ? { state: 'changed', note: 'the change is no longer in the file' } : { state: 'same', ...note }
  }
  try {
    if (kind.own) return { state: digest(readFile(locate(dir, item.path).full, LIMITS.taskBytes)) === item.digest ? 'same' : 'changed' }
    // The recorded version may be gone, for example in a fresh clone of a rewritten history.
    const old = (() => { try { return item.commit && repo.git ? repo.blob(item.commit, item.path) : null } catch (error) { if (error instanceof InputError) return null; throw error } })()
    if (item.pinned) return inspectPinned(item, repo, old)
    const read = path => { const file = locate(repo.root, path); return compare(item, file.path, readFile(file.full, LIMITS.fileBytes), old) }
    try { return { path: item.path, ...read(item.path) } } catch (error) {
      if (!(error instanceof InputError) || !/^file not found/.test(error.message)) throw error
    }
    // The file may have been moved. A file that already stood there beside the old one is not the moved one.
    if (!names.has(repo)) names.set(repo, listFiles(repo).files)
    const name = '/' + item.path.split('/').at(-1), commit = item.commit ?? (item.repo ? null : base)
    const holds = names.get(repo).filter(path => ('/' + path).endsWith(name) && path !== item.path)
      .map(path => ({ path, ...read(path) })).filter(result => result.state === 'same' || result.state === 'moved')
    const fresh = holds.filter(({ path }) => repo.git && commit && repo.attempt('cat-file', '-e', `${commit}:${path}`) === null)
    if (fresh.length === 1) return { ...fresh[0], state: 'moved' }
    return { state: 'missing', ...(holds.length && { note: 'the same text is in ' + holds.slice(0, 3).map(result => result.path).join(', ') }) }
  } catch (error) {
    if (!(error instanceof InputError)) throw error
    return { state: 'missing', note: error.message }
  }
}

// A branch goes on after it was quoted. A version number stays where it is.
function inspectPinned(item, repo, old) {
  const now = repo.attempt('rev-parse', '--verify', '--quiet', '--end-of-options', item.at + '^{commit}')?.toString('utf8').trim()
  const pinned = 'pinned to ' + item.commit.slice(0, 8)
  if (!now || now === item.commit) return { state: 'same', note: now ? pinned : `${pinned}, "${item.at}" is gone` }
  const note = `"${item.at}" is ${now.slice(0, 8)} now`, bytes = repo.blob(now, item.path)
  if (!bytes) return { state: 'missing', note }
  const result = compare(item, item.path, bytes, old)
  return { path: item.path, ...result, note: result.note ? `${note}, ${result.note}` : note }
}

export function inspectAll(state, repos) {
  const names = new Map()
  return new Map(state.ledger.evidence.map(item => [item.id, inspect(item, { repos, dir: state.dir, names, base: state.ledger.base?.commit })]))
}

// Run the recorded searches again and compare by text, because line numbers shift.
// A search that found too many lines kept none of them. It has nothing to compare, and no claim may rest on it.
export function compareScans(state, repos, known) {
  const results = new Map(state.ledger.scans.filter(s => s.total > s.limit).map(s => [s.id, { id: s.id, before: s.total, now: s.total, added: [], removed: [], lost: [] }]))
  for (const [name, repo] of [['', repos.get('')], ...[...repos].filter(([key]) => key)]) {
    const listing = listFiles(repo), jobs = [], mine = []
    for (const scan of state.ledger.scans.filter(s => (s.repo ?? '') === name && !results.has(s.id))) {
      try { jobs.push(prepare(scan, listing)); mine.push(scan) } catch (error) {
        if (!(error instanceof InputError)) throw error
        results.set(scan.id, { id: scan.id, error: error.message })
      }
    }
    runAll(repo, jobs, listing, known, { raw: true }).forEach((now, i) => results.set(mine[i].id, difference(mine[i], state.hits.filter(hit => hit.by.includes(mine[i].id)), now, state.ledger.rules)))
  }
  return state.ledger.scans.map(scan => results.get(scan.id) ?? { id: scan.id, error: `repository "${scan.repo}" is not available here` })
}

function difference(scan, before, now, rules) {
  const left = new Map()
  for (const hit of now.hits) left.set(hit.path, [...(left.get(hit.path) ?? []), hit])
  const take = (hit, test) => {
    const rows = left.get(hit.path) ?? []
    const at = rows.findIndex(test)
    if (at >= 0) rows.splice(at, 1)
    return at >= 0
  }
  const unmatched = before.filter(hit => !take(hit, row => row.text === hit.text))
  const removed = unmatched.filter(hit => { const is = recallPart(hit.text); return !take(hit, row => is(row.raw)) })
  const show = ({ path, line, text }) => ({ path, line, text })
  // A file that could not be read this time may hold the word.
  // Ledgers under the first rules did not list what Git ignores.
  const known = new Set([...unread(scan), ...(rules < 2 ? now.skipped.ignored ?? [] : [])]), lost = unread(now).filter(path => !known.has(path))
  return { id: scan.id, before: scan.total, now: now.total, added: now.total > scan.limit ? [] : [...left.values()].flat().map(show), removed: now.total > scan.limit ? [] : removed.map(show), lost,
    ...(now.total > scan.limit && { error: `finds too many lines now (${now.total})` }) }
}
