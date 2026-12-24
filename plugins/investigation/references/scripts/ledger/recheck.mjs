// Compare recorded evidence with what is there now. Reads only. "away" is what lies in a repository that is not here. `manual` and `taken` mark what has no present to compare with:
// a page or a statement, and a log, a result or a version that shows what was true when it was taken. `blind` marks what an older version
// of the plugin recorded without the lines around it.
import { lstatSync } from 'node:fs'
import { extname, join } from 'node:path'
import { changeOf, follow, lineOf, renamedTo, settle } from './change.mjs'
import { decode, digest, InputError, isAsset, LIMITS, locate, readFile, sliceLines, unify } from './files.mjs'
import { kindOf } from './kinds.mjs'
import { HIDDEN, hiddenIn, isPeculiar, recallPart } from './mask.mjs'
import { isComparable } from './outline.mjs'
import { compare, isAlive, kindOfChange } from './place.mjs'
import { align, isElsewhere, isInPlace, lastRead } from './hits.mjs'
import { isUntouched, listFiles, prepare, runAll, sealed, toMatcher, unread, versions } from './scan.mjs'
import { marksOf, recalled, valuesOf } from './veil.mjs'

const NO_HISTORY = 'this folder has no history any more', MOVED = 'the file was moved or renamed'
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
  if (!kind.own && !repo) return { state: 'away', note: `repository "${item.repo}" is not available here` }
  if (item.kind === 'commit') {
    if (!repo.git) return { state: 'same', taken: true, note: NO_HISTORY }
    if (repo.attempt('cat-file', '-e', item.commit + '^{commit}') === null) return { state: 'missing' }
    const inHistory = repo.attempt('merge-base', '--is-ancestor', item.commit, 'HEAD') !== null
    const note = !inHistory && { note: 'not in the current history' }
    if (!item.stands) return { state: 'same', ...note }
    const change = changeOf(repo, item.commit, item.path, item.encoding), hit = lineOf(change, item.expect)
    // The first formats did not record which rows they quoted.
    const now = item.rows ? follow(repo, change, item.rows, hit) : settle(repo, change, hit), path = now.named ?? item.path
    // The quotation shows more of the commit than the line that was asked for. When only the rest of it went away, that line still stands.
    if (!now.stands) return follow(repo, change, [hit, hit + 1], hit).stands ? { state: 'around', path, note: 'another part of the quoted change is no longer in the file' } : { state: 'changed', path, note: 'the change is no longer in the file' }
    // A branch that was merged as one commit leaves its own commits behind, and its changes are there.
    if (!inHistory) note.note = 'its commit is not in the current history, but the change is in the file'
    // The same words can do something else when a condition or an earlier way out was put around them since then.
    if (now.near && !isComparable(now.near, item.near)) {
      // An older version of the plugin read other lines. A file that is still the one of that time is the same all the same.
      const isSame = isUntouched(repo, item.seen ?? (item.repo ? null : base), item.named ?? item.path, path)
      return isSame ? { state: 'same', path, ...note } : { state: 'same', path, blind: true, note: 'an older version of the plugin recorded it, so the lines around it cannot be compared' }
    }
    if (now.near !== item.near) return { state: 'around', path, note: 'something around the change is different now' }
    // "seen" is the commit that held the file as it was when somebody quoted the change.
    const { then: was, now: is } = now.veiled ? versions(repo, item.seen, item.named ?? item.path, path) : {}
    const elsewhere = kindOfChange(item, now, { path, was, is, isVeiled: now.veiled })
    return { state: 'same', path, ...note, ...(elsewhere && { elsewhere }) }
  }
  if (kind.own) return { state: digest(readFile(locate(dir, item.path).full, LIMITS.taskBytes)) === item.digest ? 'same' : 'changed', taken: true }
  // The recorded version may be gone, for example in a fresh clone of a rewritten history.
  const old = (() => { try { return item.commit && repo.git ? repo.blob(item.commit, item.path) : null } catch (error) { if (error instanceof InputError) return null; throw error } })()
  const bytesOf = file => { if (!files.has(file.full)) files.set(file.full, readFile(file.full, LIMITS.fileBytes)); return files.get(file.full) }
  const read = path => { const file = locate(repo.root, path); return { path, ...compare(item, file.path, bytesOf(file), old) } }
  // Without its history the folder cannot tell where a version stands.
  if (item.pinned && !repo.git) return { state: 'same', taken: true, note: `pinned to ${item.commit.slice(0, 8)}, and ${NO_HISTORY}` }
  if (item.pinned) return inspectPinned(item, repo, old, read)
  try { return read(item.path) } catch (error) {
    if (!(error instanceof InputError) || !/^file not found/.test(error.message)) throw error
  }
  // The file may have a new name. The words are the same there, but a folder such as "sites-available" or "staging" can change what they do.
  const commit = item.commit ?? (item.repo ? null : base), elsewhere = result => ({ ...result, ...(isAlive(result.state) && { state: 'around', note: MOVED }) })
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
  const now = repo.find(item.at), pinned = 'pinned to ' + item.commit.slice(0, 8)
  if (!now || now === item.commit) {
    const holds = path => { try { return isAlive(read(path).state) } catch (error) { if (error instanceof InputError) return false; throw error } }
    const isHere = holds(item.path), named = isHere ? null : renamedTo(repo, item.commit, item.path)
    return { state: 'same', taken: true, note: (now ? pinned : `${pinned}, "${item.at}" is gone`) + (isHere ? '' : named && holds(named) ? `, and the file is ${named} now` : ', and the current files differ from it') }
  }
  const note = `"${item.at}" is ${now.slice(0, 8)} now`, bytes = repo.blob(now, item.path), named = bytes ? item.path : renamedTo(repo, item.commit, item.path, now), found = bytes ?? (named && repo.blob(now, named))
  if (!found) return { state: 'missing', note }
  const result = compare(item, named, found, old), isMoved = !bytes && isAlive(result.state), more = isMoved ? MOVED : result.note
  return { path: named, ...result, ...(isMoved && { state: 'around' }), note: more ? `${note}, ${more}` : note }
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
    for (const why of elsewhere ? elsewhere.split('+') : []) { const key = [why, e.repo ?? '', path].join(' '); found.set(key, { why, path: (e.repo ? e.repo + ' ' : '') + path, ids: [...(found.get(key)?.ids ?? []), e.id] }) }
  }
  return [...found.values()].map(({ why, path, ids }) => ({ why, path, ids, text: `${path} ${HINTS[why]} ${ids.join(', ')}` }))
}

// What was hidden in the recorded lines, read once more from their sources. It is only used to notice the same value elsewhere: in a new sentence, in another line, and when the settings that gave it away are gone.
export function quotedSecrets(state, repos) {
  const patient = read => { try { return read() } catch (error) { if (error instanceof InputError) return []; throw error } }
  // Of a log only the part that was quoted is read.
  const own = state.ledger.evidence.filter(item => item.excerpt?.includes(HIDDEN) && item.lines && kindOf(item).own).flatMap(item => patient(() => {
    const [from, to] = item.lines, { bytes, first } = sliceLines(readFile(locate(state.dir, item.path).full, LIMITS.taskBytes), from, to, 0), lines = unify(decode(bytes, item.encoding)?.text ?? '').split('\n').slice(from - first), shown = item.excerpt.split('\n')
    return item.cut ? recalled(lines, shown.map(line => line.trim()).filter(line => line.includes(HIDDEN)), isPeculiar).map(([, i, ...range]) => lines[i].slice(...range)) : shown.flatMap((line, i) => hiddenIn(lines[i] ?? '', line))
  }))
  const files = [...marksOf(state).values()], cache = new Map(), holds = (repo, commit) => Boolean(repo?.git && repo.hasCommit(commit.slice(0, 40)))
  // One process for all files of a version
  for (const wanted of Map.groupBy(files.flatMap(({ repo, marks }) => marks.flatMap(({ versions }) => versions.map(({ commit, path }) => ({ repo, commit, path })))), ({ repo, commit }) => JSON.stringify([repo, commit])).values()) {
    const [{ repo: name, commit }] = wanted, repo = repos.get(name)
    if (holds(repo, commit)) patient(() => repo.gather(commit, wanted.map(({ path }) => path)))
  }
  // The search reads a file of an unknown encoding sign by sign, and half-width kana in two ways. So does this.
  const readings = (bytes, encoding) => { const auto = decode(bytes); return [...new Set([encoding && decode(bytes, encoding)?.text, auto?.text ?? decode(bytes, 'latin1').text, auto?.other].filter(Boolean))].map(text => unify(text).split('\n')) }
  const read = (name, { commit, path, encoding }) => {
    const key = JSON.stringify([name, commit, path, encoding])
    if (!cache.has(key)) cache.set(key, patient(() => {
      const repo = repos.get(name)
      if (!repo || (commit && !holds(repo, commit))) return []
      const bytes = commit ? repo.blob(commit, path) : readFile(locate(repo.root, path).full, LIMITS.fileBytes)
      return bytes && bytes.length <= LIMITS.fileBytes ? readings(bytes, encoding) : []
    }))
    return cache.get(key)
  }
  // Those that Git does not know yet, and those that were added since then or got another name. Files of the same kind come first, and there is an end to it.
  const newer = (name, paths, commits) => patient(() => {
    const repo = repos.get(name), kinds = new Set(paths.map(path => extname(path)))
    if (!repo) return []
    const since = [...new Set([...commits, name ? null : state.ledger.base?.commit])].filter(commit => commit && !commit.includes('^') && holds(repo, commit))
    const found = !repo.git ? listFiles(repo).files : [...repo.list('ls-files', '-z', '-o', '--exclude-standard').names, ...since.flatMap(commit => repo.attempt('diff', '--no-ext-diff', '--no-textconv', '--name-only', '-z', '--diff-filter=AR', '--end-of-options', commit, 'HEAD')?.toString('utf8').split('\0').filter(Boolean) ?? [])]
    let room = 2e7
    return [...new Set(found)].filter(path => !isAsset(path)).sort((a, b) => kinds.has(extname(b)) - kinds.has(extname(a))).slice(0, 300).filter(path => (room -= lstatSync(join(repo.root, path), { throwIfNoEntry: false })?.size ?? 0) > 0).flatMap(path => read(name, { path }))
  })
  return [...own, ...valuesOf(files, read, newer)]
}

// Run the recorded searches again and compare by text, because line numbers shift.
// A search that found too many lines kept none of them. It has nothing to compare, and no claim may rest on it.
export function compareScans(state, repos, known) {
  const results = new Map(state.ledger.scans.filter(s => s.total > s.limit).map(s => [s.id, { id: s.id, before: s.total, now: s.total, added: [], removed: [], shifted: [], lost: [], closed: [] }]))
  for (const [name, repo] of [['', repos.get('')], ...[...repos].filter(([key]) => key)]) {
    const listing = listFiles(repo), jobs = [], mine = []
    for (const scan of state.ledger.scans.filter(s => (s.repo ?? '') === name && !results.has(s.id))) {
      try { jobs.push(prepare(scan, listing, { again: true })); mine.push(scan) } catch (error) {
        if (!(error instanceof InputError)) throw error
        results.set(scan.id, { id: scan.id, error: error.message })
      }
    }
    runAll(repo, jobs, listing, known, { again: true }).forEach((now, i) => results.set(mine[i].id, { ...difference(mine[i], state.hits.filter(hit => hit.by.includes(mine[i].id)), now, state.ledger.rules, repo), ...shrunk(mine[i], now, listing) }))
  }
  return state.ledger.scans.map(scan => results.get(scan.id) ?? { id: scan.id, away: scan.repo })
}

// Nothing found is no answer any more, once the folder has another name or most of the files went somewhere else.
function shrunk(scan, now, { files }) {
  const gone = (scan.in ?? []).filter(glob => !files.some(toMatcher(glob)))
  return { gone, ...(!gone.length && scan.files > 2 && now.files * 2 < scan.files && { fewer: [scan.files, now.files] }) }
}

function difference(scan, before, now, rules, repo) {
  const past = lastRead(repo, scan.commit)
  past.gather(before.filter(hit => hit.committed))
  const { pairs: same } = align(before, now.hits, past), pairs = [...same].map(([row, hit]) => [hit, row]), shifted = [], removed = []
  const tell = (row, note) => shifted.push(Object.assign(row, { note })), found = new Set(pairs.map(([hit]) => hit)), left = Map.groupBy(now.hits.filter(row => !same.has(row)), row => row.path)
  for (const [hit, row] of pairs) {
    const isSame = past.isSame(hit, row)
    if (Boolean(hit.comment) !== Boolean(row.comment)) tell(row, row.comment ? 'in a comment now' : 'no longer in a comment')
    else if (isSame === false) tell(row, 'a hidden value in it changed')
    else if (isElsewhere(hit, row)) tell(row, 'under other lines now, such as another method')
  }
  // A line that reads the same around what is hidden or cut off here is the old one with something new in it.
  for (const hit of before) if (!found.has(hit)) {
    const reads = recallPart(hit.text), rows = (left.get(hit.path) ?? []).filter(row => row.text === hit.text || reads(row.raw)), near = rows.filter(row => isInPlace(hit, row))
    const [row] = (near.length ? near : rows).toSorted((a, b) => Math.abs(a.line - hit.line) - Math.abs(b.line - hit.line))
    if (!row) { removed.push(hit); continue }
    left.set(hit.path, left.get(hit.path).filter(other => other !== row))
    pairs.push([hit, row])
    tell(row, hit.mark && row.mark && hit.mark !== row.mark ? 'the line is long, and a part that is not shown changed' : past.isSame(hit, row) === false && hit.committed ? 'a hidden value in it changed' : 'its hidden part cannot be compared')
  }
  for (const [hit, row] of pairs) hit.now = row.line
  // The same lines, but something else in their files is different, in the program or only in its remarks. Whether a verdict rests on that is for a reader to say.
  const around = new Set(), remarks = new Set(), veiled = new Set(), old = new Set(), told = { code: around, hidden: around, remarks, veiled, old }
  const isVeil = (hit, row) => row.veiled || hit.text.includes(HIDDEN), isOlder = (hit, row) => !isComparable(hit.file, row.file)
  past.gather(pairs.filter(([hit, row]) => isVeil(hit, row) || isOlder(hit, row) || !isComparable(hit.scope, row.scope)).map(([hit]) => hit))
  for (const mine of Map.groupBy(pairs, ([hit]) => [past.commitOf(hit), hit.path].join(' ')).values()) {
    // The digests know nothing of hidden values. The version in which the line was read last does, unless the file held something else at that time.
    const [[first]] = mine, { path } = first, isVeiled = mine.some(pair => isVeil(...pair)), isOld = mine.some(pair => isOlder(...pair)), { then: was, now: is } = isVeiled || isOld ? past.of(first) : {}, isSure = was !== undefined && mine.every(([hit]) => hit.committed)
    for (const [hit, row] of mine) {
      // Older versions of the plugin recorded no digests, or others. Only a file that is the one of the commit is surely the same.
      const kind = isComparable(hit.file, row.file) ? kindOfChange({ rest: hit.code, whole: hit.file }, { rest: row.code, whole: row.file }, { path, was: isSure ? was : null, is, isVeiled }) : (was === undefined || was !== is) && 'old'
      if (kind) for (const part of kind.split('+')) told[part].add(path)
    }
  }
  // An older version of the plugin looked at other lines, or at none. Then a line that was ruled out because of its place has to be read again, unless its file is the same.
  const doubtful = new Set(pairs.filter(([hit, row]) => hit.as !== 'in' && !isComparable(hit.scope, row.scope)).map(([hit]) => hit.path)), blind = doubtful.size ? [...doubtful].filter(path => !isUntouched(repo, scan.commit, path)) : []
  // A file that could not be read this time may hold the word.
  // Ledgers under the first rules did not list what Git ignores.
  const known = new Set([...unread(scan), ...(rules < 2 ? now.skipped.ignored ?? [] : [])]), shut = new Set(sealed(scan)), lost = Object.entries(now.skipped).flatMap(([reason, paths]) => { const missed = new Set(unread({ skipped: { [reason]: paths } })); return paths.filter(path => missed.has(path) && !known.has(path)).map(path => ({ path, reason })) }), closed = sealed(now).filter(path => !shut.has(path))
  const result = { id: scan.id, before: scan.total, now: now.total, added: [...left.values()].flat(), removed, shifted, lost, closed, around: [...around], remarks: [...remarks].filter(path => !around.has(path)), veiled: [...veiled], old: [...old].filter(path => !blind.includes(path)), blind }
  return now.total > scan.limit ? { ...result, added: [], removed: [], shifted: [], error: `finds too many lines now (${now.total})` } : result
}
