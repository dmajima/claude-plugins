// Compare recorded evidence with what is there now. Reads only. `manual` and `taken` mark what has no present to compare with:
// a page or a statement, and a log, a result or a version that shows what was true when it was taken. `blind` marks what an older version
// of the plugin recorded without the lines around it.
import { changeOf, follow, lineOf, renamedTo, settle } from './change.mjs'
import { decode, digest, InputError, LIMITS, locate, readFile, sliceLines, unify } from './files.mjs'
import { kindOf } from './kinds.mjs'
import { HIDDEN, hiddenIn, recallPart } from './mask.mjs'
import { isComparable } from './outline.mjs'
import { compare, isAlive, kindOfChange } from './place.mjs'
import { isElsewhere, isLonger, isUntouched, listFiles, prepare, runAll, sealed, toMatcher, unread, versions } from './scan.mjs'

function inspect(item, context) {
  try { return look(item, context) } catch (error) {
    // One file that nobody can read any more must not close the whole ledger.
    if (!(error instanceof InputError)) throw error
    return { state: 'missing', note: error.message }
  }
}
function look(item, { repos, dir, names, files, base }) {
  const kind = kindOf(item)
  if (kind.typed) return { state: 'same', manual: true }
  const repo = repos.get(item.repo ?? '')
  if (!kind.own && !repo) return { state: 'missing', note: `repository "${item.repo}" is not available here` }
  if (item.kind === 'commit') {
    if (!repo.git || repo.attempt('cat-file', '-e', item.commit + '^{commit}') === null) return { state: 'missing' }
    const inHistory = repo.attempt('merge-base', '--is-ancestor', item.commit, 'HEAD') !== null
    const note = !inHistory && { note: 'not in the current history' }
    if (!item.stands) return { state: 'same', ...note }
    const change = changeOf(repo, item.commit, item.path, item.encoding), hit = lineOf(change, item.expect)
    // The first formats did not record which rows they quoted.
    const now = item.rows ? follow(repo, change, item.rows, hit) : settle(repo, change, hit)
    if (!now.stands) return { state: 'changed', note: 'the change is no longer in the file' }
    // The same words can do something else when a condition or an earlier way out was put around them since then.
    if (now.near && !isComparable(now.near, item.near)) return { state: 'same', blind: true, note: 'an older version of the plugin recorded it, so the lines around it cannot be compared' }
    if (now.near !== item.near) return { state: 'around', note: 'something around the change is different now' }
    // "veiled" names the commit that held the file as it was when somebody quoted the change.
    const hidden = () => { const { then, now: is } = versions(repo, typeof item.veiled === 'string' ? item.veiled : null, item.path); return then === undefined ? 'veiled' : then !== is && 'hidden' }
    const elsewhere = now.whole !== item.whole ? kindOfChange(item, now) : Boolean(now.veiled) && hidden()
    return { state: 'same', ...note, ...(elsewhere && { elsewhere, path: item.path }) }
  }
  if (kind.own) return { state: digest(readFile(locate(dir, item.path).full, LIMITS.taskBytes)) === item.digest ? 'same' : 'changed', taken: true }
  // The recorded version may be gone, for example in a fresh clone of a rewritten history.
  const old = (() => { try { return item.commit && repo.git ? repo.blob(item.commit, item.path) : null } catch (error) { if (error instanceof InputError) return null; throw error } })()
  const bytesOf = file => { if (!files.has(file.full)) files.set(file.full, readFile(file.full, LIMITS.fileBytes)); return files.get(file.full) }
  const read = path => { const file = locate(repo.root, path); return { path, ...compare(item, file.path, bytesOf(file), old) } }
  if (item.pinned) return inspectPinned(item, repo, old, read)
  try { return read(item.path) } catch (error) {
    if (!(error instanceof InputError) || !/^file not found/.test(error.message)) throw error
  }
  // The file may have a new name. The words are the same there, but a folder such as "sites-available" or "staging" can change what they do.
  const commit = item.commit ?? (item.repo ? null : base), elsewhere = result => ({ ...result, ...(isAlive(result.state) && { state: 'around', note: 'the file was moved or renamed' }) })
  const renamed = repo.git && commit ? renamedTo(repo, commit, item.path) : null
  if (renamed) return elsewhere(read(renamed))
  // A file that already stood there beside the old one is not the moved one.
  if (!names.has(repo)) names.set(repo, listFiles(repo).files)
  const name = '/' + item.path.split('/').at(-1), holds = names.get(repo).filter(path => ('/' + path).endsWith(name) && path !== item.path)
    .flatMap(path => { try { return [read(path)] } catch (error) { if (error instanceof InputError) return []; throw error } }).filter(result => isAlive(result.state))
  const fresh = holds.filter(({ path }) => repo.git && commit && repo.attempt('cat-file', '-e', `${commit}:${path}`) === null)
  if (fresh.length === 1) return elsewhere(fresh[0])
  return { state: 'missing', ...(holds.length && { note: 'the same text is in ' + holds.slice(0, 3).map(result => result.path).join(', ') }) }
}

// A branch goes on after it was quoted. A version number stays where it is, and says nothing about the files of today.
function inspectPinned(item, repo, old, read) {
  const now = repo.find(item.at)
  const pinned = 'pinned to ' + item.commit.slice(0, 8)
  if (!now || now === item.commit) {
    const today = (() => { try { return isAlive(read(item.path).state) } catch (error) { if (error instanceof InputError) return false; throw error } })()
    return { state: 'same', taken: true, note: (now ? pinned : `${pinned}, "${item.at}" is gone`) + (today ? '' : ', and the current files differ from it') }
  }
  const note = `"${item.at}" is ${now.slice(0, 8)} now`, bytes = repo.blob(now, item.path)
  if (!bytes) return { state: 'missing', note }
  const result = compare(item, item.path, bytes, old)
  return { path: item.path, ...result, note: result.note ? `${note}, ${result.note}` : note }
}

export function inspectAll(state, repos) {
  const names = new Map(), files = new Map()
  return new Map(state.ledger.evidence.map(item => [item.id, inspect(item, { repos, dir: state.dir, names, files, base: state.ledger.base?.commit })]))
}

// Changes in a quoted file that no rule could connect with the quotation. Somebody has to look at them, so each of them is named.
const HINTS = { code: 'changed outside the function or section around', remarks: 'has other remarks, blanks or looks than before, as far as anybody can tell, outside', hidden: 'holds another hidden value than before, outside', veiled: 'holds hidden values, and nobody can tell here whether one of them changed, outside' }
export function hintsOf({ ledger, places }) {
  const found = new Map()
  for (const e of ledger.evidence) {
    const { elsewhere, path = e.path } = places.get(e.id)
    if (elsewhere) found.set(elsewhere + ' ' + (e.repo ?? '') + ' ' + path, { why: elsewhere, path: (e.repo ? e.repo + ' ' : '') + path, ids: [...(found.get(elsewhere + ' ' + (e.repo ?? '') + ' ' + path)?.ids ?? []), e.id] })
  }
  return [...found.values()].map(({ why, path, ids }) => ({ why, path, ids, text: `${path} ${HINTS[why]} ${ids.join(', ')}` }))
}

// What was hidden in the recorded quotations, read once more from their sources. It is only used to notice the same value in a new sentence.
export function quotedSecrets(state, repos) {
  return state.ledger.evidence.filter(item => item.excerpt?.includes(HIDDEN) && item.lines && !item.cut).flatMap(item => {
    const place = state.places.get(item.id), [from] = place.lines ?? item.lines, repo = repos.get(item.repo ?? '')
    if (!isAlive(place.state) || (!kindOf(item).own && !repo)) return []
    try {
      const bytes = kindOf(item).own ? readFile(locate(state.dir, item.path).full, LIMITS.taskBytes) : item.pinned ? repo.blob(item.commit, item.path) : readFile(locate(repo.root, place.path ?? item.path).full, LIMITS.fileBytes)
      const { bytes: part, first } = sliceLines(bytes, from, from + item.lines[1] - item.lines[0], 0), lines = unify(decode(part, item.encoding)?.text ?? '').split('\n')
      return item.excerpt.split('\n').flatMap((shown, i) => hiddenIn(lines[from - first + i] ?? '', shown))
    } catch (error) { if (error instanceof InputError) return []; throw error }
  })
}

// Run the recorded searches again and compare by text, because line numbers shift.
// A search that found too many lines kept none of them. It has nothing to compare, and no claim may rest on it.
export function compareScans(state, repos, known) {
  const results = new Map(state.ledger.scans.filter(s => s.total > s.limit).map(s => [s.id, { id: s.id, before: s.total, now: s.total, added: [], removed: [], shifted: [], lost: [] }]))
  for (const [name, repo] of [['', repos.get('')], ...[...repos].filter(([key]) => key)]) {
    const listing = listFiles(repo), jobs = [], mine = []
    for (const scan of state.ledger.scans.filter(s => (s.repo ?? '') === name && !results.has(s.id))) {
      try { jobs.push(prepare(scan, listing, { again: true })); mine.push(scan) } catch (error) {
        if (!(error instanceof InputError)) throw error
        results.set(scan.id, { id: scan.id, error: error.message })
      }
    }
    runAll(repo, jobs, listing, known, { raw: true }).forEach((now, i) => results.set(mine[i].id, { ...difference(mine[i], state.hits.filter(hit => hit.by.includes(mine[i].id)), now, state.ledger.rules, repo), ...shrunk(mine[i], now, listing) }))
  }
  return state.ledger.scans.map(scan => results.get(scan.id) ?? { id: scan.id, error: `repository "${scan.repo}" is not available here` })
}

// Nothing found is no answer any more, once the folder has another name or most of the files went somewhere else.
function shrunk(scan, now, { files }) {
  const gone = (scan.in ?? []).filter(glob => !files.some(toMatcher(glob)))
  return { gone, ...(!gone.length && scan.files > 2 && now.files * 2 < scan.files && { fewer: [scan.files, now.files] }) }
}

function difference(scan, before, now, rules, repo) {
  const left = Map.groupBy(now.hits, hit => hit.path), pairs = []
  // Take the first line that passes the test out of what is left of the same file.
  const take = (hit, test) => { const rows = left.get(hit.path) ?? [], at = rows.findIndex(test), row = at < 0 ? null : rows.splice(at, 1)[0]; if (row) { pairs.push([hit, row]); hit.now = row.line } return row }
  const reads = hit => { const is = recallPart(hit.text); return row => row.text === hit.text || is(row.raw) }
  // Lines in their old place come first. The rest may be the same words in another place.
  let rest = before.filter(hit => !take(hit, row => row.text === hit.text && !isElsewhere(hit, row) && !isLonger(hit, row)))
  rest = rest.filter(hit => { const same = reads(hit); return !take(hit, row => same(row) && !isElsewhere(hit, row) && !isLonger(hit, row)) })
  const shifted = [], removed = []
  for (const hit of rest) {
    const row = take(hit, reads(hit))
    if (!row) removed.push(hit)
    else shifted.push(Object.assign(row, { note: hit.comment && !row.comment ? 'no longer in a comment' : row.comment && !hit.comment ? 'in a comment now' : isLonger(hit, row) ? 'the line is long, and a part that is not shown changed' : 'under other lines now, such as another method' }))
  }
  // The same lines, but something else in their files is different, in the program or only in its remarks. Whether a verdict rests on that is for a reader to say.
  const around = new Set(), remarks = new Set()
  for (const [hit, row] of pairs) if (isComparable(hit.file, row.file) && hit.file !== row.file) (hit.code === row.code ? remarks : around).add(hit.path)
  // The digests know nothing of hidden values. The version that was searched does, unless the file held something else at that time.
  const veiled = []
  for (const [path, mine] of Map.groupBy(pairs.filter(([, row]) => row.veiled), ([hit]) => hit.path)) {
    const { then, now } = versions(repo, scan.commit, path)
    if (then !== undefined && then === now) continue
    if (then === undefined || !mine.every(([hit]) => hit.committed)) { if (!around.has(path)) veiled.push(path); continue }
    around.add(path)
    const lines = then.split('\n')
    for (const [hit, row] of mine) if (!row.note && hit.text.includes(HIDDEN) && lines[hit.line - 1]?.trim() !== row.raw) shifted.push(Object.assign(row, { note: 'a hidden value in it changed' }))
  }
  // An older version of the plugin looked at other lines, or at none. Then a line that was ruled out because of its place has to be read again, unless its file is the same.
  const doubtful = new Set(pairs.filter(([hit, row]) => hit.as !== 'in' && !isComparable(hit.scope, row.scope)).map(([hit]) => hit.path)), blind = doubtful.size ? [...doubtful].filter(path => !isUntouched(repo, scan.commit, path)) : []
  // A file that could not be read this time may hold the word.
  // Ledgers under the first rules did not list what Git ignores.
  const known = new Set([...unread(scan), ...(rules < 2 ? now.skipped.ignored ?? [] : [])]), closed = new Set(sealed(scan)), lost = [...unread(now).filter(path => !known.has(path)), ...sealed(now).filter(path => !closed.has(path))]
  const result = { id: scan.id, before: scan.total, now: now.total, added: [...left.values()].flat(), removed, shifted, lost, around: [...around], remarks: [...remarks].filter(path => !around.has(path)), veiled, blind }
  return now.total > scan.limit ? { ...result, added: [], removed: [], shifted: [], error: `finds too many lines now (${now.total})` } : result
}
