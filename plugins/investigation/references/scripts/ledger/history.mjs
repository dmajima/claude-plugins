// What "git log" and "git show" tell, read without the programs that the settings of a repository can start. Hosts ask before every
// such command in a copy, and this one is allowed already. Secrets and the addresses of people are hidden, and nobody is named.
import { inside } from './capture.mjs'
import { changeOf, nameNow } from './change.mjs'
import { differences } from './diff.mjs'
import { cleanPath, contentOf, decode, InputError, isSecretFile, LIMITS, locate, need, parseRange, readFile, toLines } from './files.mjs'
import { kindOf } from './kinds.mjs'
import { HIDDEN, hiddenInPart, hiddenParts, isPeculiar, mask, maskPatch, recallPart } from './mask.mjs'
import { fileOf, headsOf, isVeiled, letters } from './outline.mjs'
import { linesWith } from './scan.mjs'
import { inCloud } from './store.mjs'

const EDGE = ' (the history of this copy begins here, so this commit seems to have written everything)'
const read = bytes => decode(bytes)?.text ?? bytes.toString('latin1')
const most = (rows, limit, rest) => rows.length > limit ? [...rows.slice(0, limit), `... ${rest ?? rows.length - limit + ' more'}`] : rows

export function listCommits(repo, { path, lines, find, at, limit = 30 }, known) {
  need(!lines || (path && !find), '--lines goes with --path, and without --find')
  need(find === undefined || (find.trim() && find.length <= 200 && !/[\r\n]/.test(find)), 'give --find one short word')
  const start = repo.commitOf(at ?? 'HEAD'), wish = path && cleanPath(path), range = lines && parseRange(lines), shifted = range && !at && isEdited(repo, wish)
  // Only the history of a single file goes on under its earlier name.
  const follow = wish && !range && repo.blob(start, wish) ? ['--follow'] : []
  const out = repo.raw('log', `--max-count=${limit + 1}`, '--format=%H%x09%cI%x09%s', '--no-ext-diff', '--no-textconv', ...(find ? ['-S' + find] : []), ...(range ? ['-s', `-L${range[0]},${range[1]}:${wish}`] : follow), start, ...(wish && !range ? ['--', wish] : []))
  const rows = toLines(read(out)).filter(Boolean).map(row => {
    const [id, date, ...subject] = row.split('\t')
    return `${id.slice(0, 10)} ${date.slice(0, 10)} ${mask(subject.join(' '), { known, people: true })}${repo.isEdge(id) ? EDGE : ''}`
  })
  const told = rows.length ? most(rows, limit, 'there are older ones. Raise --limit, or narrow it with --path') : ['no commit fits' + reasonFor(repo, start, wish, find)]
  return shifted ? [`${wish} has changes that are not committed. These numbers count in the last commit, where other words may stand at ${lines}`, ...told] : told
}

function isEdited(repo, path) {
  try { return !repo.isCommitted(path, decode(readFile(locate(repo.root, path).full, LIMITS.fileBytes))?.text ?? '', undefined) } catch (error) { if (error instanceof InputError) return false; throw error }
}

// Nothing found can mean that the question was put in the wrong way.
function reasonFor(repo, version, path, find) {
  const names = () => read(repo.raw('ls-tree', '-r', '-z', '--name-only', '--full-tree', version)).split('\0'), isThere = path && repo.raw('ls-tree', version, '--', path).length > 0
  if (path && !isThere) {
    const near = names().find(name => (name + '/').toLowerCase().startsWith(path.toLowerCase() + '/'))
    return near ? `. Upper and lower case matter: ${near.slice(0, path.length)}` : `. There is no ${path} in this version`
  }
  if (!/[^\x00-\x7f]/.test(find ?? '')) return ''
  const bytes = path && repo.blob(version, path), encoding = bytes && decode(bytes)?.encoding
  return encoding === 'utf-8' ? '' : `. Git looks for "${find}" in UTF-8 only, and ${encoding ? `${path} is written in ${encoding}` : 'a file in Shift_JIS or EUC-JP never matches'}. Search for a word of ASCII letters, or list the commits of the file with --path and read them`
}

// The file as somebody saw it, as far as a commit holds it.
function earlier(repo, commit, name, id) {
  if (!repo.head) return { why: 'this folder has no history' }
  if (!commit) return { why: `it had changes that were not committed when ${id} was recorded, and no commit from that time is known` }
  if (!repo.hasCommit(commit)) return { why: `the version that ${id} saw (${commit.slice(0, 10)}) is not here${!repo.shallow ? ' any more' : repo.copy ? ' any more. Take the copy again with --history all to compare with it' : `. This repository holds only a part of its history. ${inCloud ? '"git fetch --unshallow" brings the rest' : 'The rest comes with "git fetch --unshallow", which only the user may run'}`}` }
  const old = repo.blob(commit, name)
  if (old?.length > LIMITS.fileBytes) return { why: 'the earlier version is too large to compare' }
  return old ? { old } : { why: `${commit.slice(0, 10)} does not hold it. It was not committed then, or it had another name` }
}

// What became of a file since it was quoted or searched, also when that is not committed. Nobody has to open the file for that, and what is hidden stays hidden.
export function showSince({ state: { ledger, hits, places }, repos, known }, id, { path, limit = 200 }) {
  const item = [...ledger.evidence, ...ledger.scans].find(one => one.id === id), isScan = id.startsWith('S')
  need(item, `${id} is not in this ledger`)
  need(isScan || (item.path && !kindOf(item).own), `${id} does not quote a file of a repository, so there is nothing to compare`)
  need(Boolean(path) === isScan, isScan ? `give --path with a file that ${id} searched` : `${id} names its file already. Leave out --path`)
  const repo = repos.get(item.repo ?? '')
  need(repo, `repository "${item.repo}" is not available here`)
  const name = isScan ? cleanPath(inside(repo.root, path)) : item.named ?? item.path, seen = item.kind === 'commit' ? item.seen : item.commit, commit = seen ?? (item.repo ? null : ledger.base?.commit), place = places.get(id)
  const { old, why } = earlier(repo, commit, name, id), mine = isScan ? hits.filter(hit => hit.path === name && hit.by.includes(id)) : []
  // A branch goes on after it was quoted. A fixed version does not, and then the file of today is what matters.
  const later = item.pinned && repo.find(item.at), next = later !== commit ? later : null, today = isScan ? (old ? nameNow(repo, commit, name) : name) : place.path ?? name
  const recorded = isScan ? mine.map(hit => ({ n: hit.line, text: hit.text })) : (item.excerpt ?? '').split('\n').map((text, i) => ({ n: item.lines && item.lines[0] + i, text })), quoted = rows => recorded.length ? [`recorded in ${id}:`, ...show(recorded, 40, { others: rows })] : []
  // A quoted change shows each line with its sign, below the names of the file and the first "@@".
  const words = item.kind === 'commit' ? recorded.slice(recorded.findIndex(({ text }) => text.startsWith('@@')) + 1).flatMap(({ text }) => text.startsWith('+') ? { text: text.slice(1) } : []) : recorded
  let bytes
  try {
    const file = next ? null : locate(repo.root, today)
    need(!file?.info.isDirectory(), 'this is a folder. Give --path with one of the files in it')
    bytes = next ? repo.blob(next, name) : readFile(file.full, LIMITS.fileBytes)
    need(bytes, `${next?.slice(0, 10)} has no ${name} any more`)
  } catch (error) {
    if (!(error instanceof InputError)) throw error
    return [`${name}: ${error.message}`, ...quoted()]
  }
  // The encoding may be another one by now. Of several readings, the one that has more of the earlier lines is the right one. Where nobody knows any, the search reads sign by sign, and so does this.
  const read = (path, bytes, lines) => {
    const auto = decode(bytes), files = [...new Set([auto ? undefined : 'latin1', ...(item.encoding && item.encoding !== auto?.encoding ? [item.encoding] : [])])].flatMap(encoding => { try { return [openFile(path, bytes, encoding, known)] } catch (error) { if (error instanceof InputError) return []; throw error } })
    if (files.length < 2) return files[0] ?? openFile(path, bytes, undefined, known)
    const wanted = new Set(lines.map(line => line.trim()).filter(Boolean)), fit = file => file.shown.filter(line => wanted.has(line.trim())).length
    return files.reduce((best, file) => fit(file) > fit(best) ? file : best)
  }
  const target = next ? next.slice(0, 10) : today !== name ? today : `the ${repo.copy ? 'copy' : 'file'} as it is now`
  if (!old) {
    const now = read(today, bytes, words.map(row => row.text)), found = isScan ? linesWith(item, now.rows) : [], isPart = isScan && (now.lossy || !decode(bytes)), pairs = pairUp(now, words, place)
    return [`${name}: ${why}`, ...quoted([...pairs.keys()].map(n => now.shown[n - 1])), ...(isScan && !found.length ? [`${id} finds nothing in ${target}${isPart ? ', as far as it can be read' : ''}`] : []),
      ...(found.length + pairs.size ? [`${target}:`, ...showPlaces(now, [...found, ...(isScan ? pairs.keys() : [...pairs.keys()].slice(0, 1))], pairs, limit)] : []),
      ...(now.secrets().length ? ['It holds hidden values, and nobody can tell here whether one of them changed'] : [])]
  }
  const before = read(name, old, words.map(row => row.text)), now = read(today, bytes, before.shown)
  const isExact = isScan ? mine.length > 0 && mine.every(hit => hit.file === fileOf(before.rows, name).whole && (hit.committed || !isVeiled(before.rows, name))) : Boolean(seen)
  // What was a secret when it was recorded, or is one in one of the two versions, is one in both, also when nothing else tells so any more.
  const past = recorded.filter(({ text }) => text.includes(HIDDEN)).flatMap(({ text }) => { const line = text.trim(), is = recallPart(line); return before.rows.filter(row => is(row.trim())).flatMap(row => hiddenInPart(row.trim(), line)) })
  veil([before, now], [...past, ...before.secrets(), ...now.secrets()])
  return [`${name}, ${commit.slice(0, 10)} -> ${target}`, ...(isExact ? [] : [`Whatever was not committed when ${id} was recorded is shown here as well`, ...quoted([...pairUp(now, words, place).keys()].map(n => now.shown[n - 1]))]),
    ...showChanges(before, now, limit) ?? [`nothing in it is different${isExact ? '' : ` from ${commit.slice(0, 10)}. Whatever was not committed then is gone`}`]]
}

const print = row => typeof row === 'string' ? row : row.sign === '@' ? `@@ line ${row.n}${row.above()}` : `${row.sign ?? ' '} ${String(row.n ?? '').padStart(5)} ${row.text}${row.note ?? ''}`
// A few lines more than are shown, because the counterpart of the last one may stand behind it.
const show = (rows, limit, { others, advice = '' } = {}) => most(narrow(rows.slice(0, limit + 200), others), limit, `${rows.length - limit} more${advice}`).map(print), raise = { advice: '. Raise --limit' }
function openFile(path, bytes, encoding, known) {
  const { whole, text, lossy } = contentOf(path, bytes, encoding), rows = whole.split('\n'), shown = mask(text, { path, known }).split('\n'), size = rows.length - (rows.at(-1) ? 0 : 1)
  const hidden = n => hiddenParts(rows[n], shown[n])
  return {
    path, rows, shown, size, lossy, hidden,
    secrets: () => [...new Set(rows.flatMap((_, n) => hidden(n)))],
    // What stands above a part and is not shown with it: a key, a function, a heading. The line in question counts, because the lines before it may belong to something else.
    above(at, from) {
      const heads = headsOf(rows, at, path).filter(n => n < from).slice(0, 3).reverse().map(n => shown[n - 1].trim()).filter(Boolean)
      return heads.length ? `, under ${heads.map(text => text.length > 80 ? text.slice(0, 80) + '…' : text).join(' > ')}` : ''
    },
    // Where a recorded line stands now. Without it, the place where it stood has to do, if that is known.
    nearest({ n, text }) {
      const same = shown.flatMap((line, i) => line.trim() && line.trim() === text.trim() ? [i + 1] : [])
      return same.sort((x, y) => Math.abs(x - n) - Math.abs(y - n))[0] ?? (n && Math.min(n, size))
    }
  }
}
// Hide these values wherever they stand in the two versions. A plain word may also be a part of the program, so it is hidden only where it is all that stands between two quotation marks.
function veil(files, values) {
  const all = [...new Set(values)].filter(value => value.trim()).sort((a, b) => b.length - a.length).flatMap(value => isPeculiar(value) ? [[value, HIDDEN]] : ['"', "'", '`'].map(mark => [mark + value + mark, mark + HIDDEN + mark]))
  if (all.length) for (const file of files) file.shown.forEach((line, n) => { for (const [value, blind] of all) if (line.includes(value)) line = line.replaceAll(value, blind); file.shown[n] = line })
}

// The number of each recorded line in the file of today, with its words
const pairUp = (now, rows, place) => new Map(rows.slice(0, 200).flatMap((row, k) => { const at = place?.lines ? place.lines[0] + k : now.nearest(row); return at ? [[at, row.text]] : [] }))

// Without the earlier version nothing can be told apart, so the lines around the places are shown as they are. `pairs` tells what was recorded of a line.
function showPlaces(file, places, pairs, limit) {
  const parts = [], rows = []
  for (const at of file.size <= 60 ? [1] : places.sort((a, b) => a - b)) {
    const from = Math.max(1, at - 15), to = file.size <= 60 ? file.size : Math.min(file.size, at + 15)
    if (parts.length && from <= parts.at(-1).to + 1) parts.at(-1).to = to
    else parts.push({ at, from, to })
  }
  for (const { at, from, to } of parts) { rows.push({ sign: '@', n: from, text: '', above: () => file.above(at, from) }); for (let n = from; n <= to; n++) rows.push({ n, text: file.shown[n - 1], was: pairs.get(n) }) }
  return show(rows, limit, raise)
}

// A line of a packed file, or a paragraph, can be longer than all others together. Then the parts in which it differs from its counterpart are enough, and what is left out is counted.
const WIDE = 400, MARGIN = 80, SPAN = 200, HUGE = 200000
const wordsOf = text => text.match(/[A-Za-z_$]+|\d+|\s+|[^\sA-Za-z\d_$]/gu) ?? []
function partsOf(text, spans) {
  const parts = [], add = (from, to, gap = 0) => { if (parts.length && from <= parts.at(-1).to) parts.at(-1).to = Math.max(to, parts.at(-1).to); else parts.push({ from, to, gap }) }
  for (const [from, to] of spans) {
    const start = Math.max(0, from - MARGIN), end = Math.min(text.length, to + MARGIN)
    // A long part that is new shows its two ends.
    if (to - from > 2 * SPAN) { add(start, from + SPAN); add(to - SPAN, end, to - from - 2 * SPAN) } else add(start, end)
  }
  const shown = parts.slice(0, 12).map(({ from, to, gap }) => (gap ? `…[${gap} more signs]…` : from ? '…' : '') + text.slice(from, to)).join('')
  return shown + (parts.length > 12 ? `… (${parts.length - 12} more parts of this line differ)` : parts.at(-1)?.to < text.length ? '…' : '')
}
function spansOf(text, other) {
  const least = Math.min(text.length, other.length)
  let head = 0, tail = 0
  while (head < least && text[head] === other[head]) head++
  while (tail < least - head && text.at(-1 - tail) === other.at(-1 - tail)) tail++
  const [mine, its] = [text, other].map(line => line.slice(head, line.length - tail))
  if (Math.max(mine.length, its.length) > HUGE) return [[head, text.length - tail]]
  const words = wordsOf(mine), starts = [head]
  for (const word of words) starts.push(starts.at(-1) + word.length)
  return differences(wordsOf(its), words).map(([, , from, to]) => [starts[from], starts[to]])
}
// The lines that went away stand against those that came. Any other line has its counterpart in `others`, or in `was`.
function narrow(rows, others) {
  const sets = new Map(), setOf = text => { if (!sets.has(text)) sets.set(text, new Set(wordsOf(text.slice(0, HUGE)).map((word, i, all) => word + all[i + 1]))); return sets.get(text) }
  const alike = (a, b) => { const [mine, its] = [setOf(a), setOf(b)]; let same = 0; for (const pair of its) if (mine.has(pair)) same++; return same / Math.max(mine.size, its.size, 1) }
  const fit = (text, others) => {
    if (text.length <= WIDE) return text
    // With the same line on the other side nothing in it matters.
    if (!others || others.includes(text)) return `${text.slice(0, WIDE)}…[${text.length - WIDE} more signs]`
    const other = others.length < 2 ? others[0] : others.map(line => [alike(text, line), line]).reduce((best, next) => next[0] > best[0] ? next : best, [0.2])[1]
    // Without a counterpart the whole line is new.
    return partsOf(text, other === undefined ? [[0, text.length]] : spansOf(text, other))
  }
  const out = [], runTo = (sign, from) => { let to = from; while (rows[to]?.sign === sign) to++; return to }
  for (let at = 0; at < rows.length;) {
    const middle = runTo('-', at), end = runTo('+', middle), gone = rows.slice(at, middle), came = rows.slice(middle, end), texts = list => list.map(row => row.text)
    out.push(...gone.map(row => ({ ...row, text: fit(row.text, texts(came)) })), ...came.map(row => ({ ...row, text: fit(row.text, texts(gone)) })))
    if (end === at) out.push({ ...rows[at], text: fit(rows[at].text, rows[at].was === undefined ? others : [rows[at].was]) })
    at = Math.max(end, at + 1)
  }
  return out
}

// Each part that is different, with two lines above and below it, or null. When a hidden value is another one, its line says so.
function showChanges(a, b, limit) {
  const parts = differences(a.rows, b.rows), rows = [], put = (sign, { shown }, from, to, note = () => '') => { for (let i = from; i < to; i++) rows.push({ sign, n: i + 1, text: shown[i], note: note(i) }) }
  // The same words with other values behind them, in the order of the file. Words that are new may still bring an old value along.
  const byWords = file => Map.groupBy(file.shown.keys().filter(n => file.shown[n].includes(HIDDEN)), n => file.shown[n].trim()), [was, is] = [byWords(a), byWords(b)], values = new Set(a.secrets()), valuesOf = (file, n) => file.hidden(n).join('\n')
  const note = n => {
    const mine = b.shown[n].includes(HIDDEN) && valuesOf(b, n), before = was.get(b.shown[n].trim()), after = is.get(b.shown[n].trim())
    if (!mine) return ''
    const isSame = !before ? b.hidden(n).every(value => values.has(value)) : before.length === after.length ? valuesOf(a, before[after.indexOf(n)]) === mine : before.some(k => valuesOf(a, k) === mine)
    return isSame ? '' : ' (a hidden value in it is new or changed)'
  }
  // Where one side of a change hides a value, the other side holds one as well, between the same words.
  const beside = (line, others) => others.filter(other => other.includes(HIDDEN)).reduce((text, other) => other.split(HIDDEN).slice(0, -1).reduce((now, part, k, all) => {
    const left = part.slice(-20).trimStart(), at = letters(left) < 2 ? -1 : now.indexOf(left), from = at + left.length, right = other.split(HIDDEN)[k + 1][0], end = right ? now.indexOf(right, from) : now.length
    return at < 0 || end <= from || now.startsWith(HIDDEN, from) ? now : now.slice(0, from) + HIDDEN + now.slice(end)
  }, text), line)
  for (const [i, iEnd, j, jEnd] of parts) if (Math.max(iEnd - i, jEnd - j) <= 200) {
    const gone = a.shown.slice(i, iEnd), came = b.shown.slice(j, jEnd)
    gone.forEach((line, n) => { a.shown[i + n] = beside(line, came) }); came.forEach((line, n) => { b.shown[j + n] = beside(line, gone) })
  }
  let done = -1
  parts.forEach(([i, iEnd, j, jEnd], k) => {
    const from = Math.max(j - 2, done, 0), to = Math.min(jEnd + 2, parts[k + 1]?.[2] ?? b.size)
    // Lines that only went away stood in the earlier version.
    if (from > done) rows.push({ sign: '@', n: from + 1, text: '', above: () => jEnd > j ? b.above(j + 1, from + 1) : a.above(i + 1, i - j + from + 1) })
    put(' ', b, from, j); put('-', a, i, iEnd); put('+', b, j, jEnd, note); put(' ', b, jEnd, to)
    done = Math.max(to, jEnd)
  })
  return rows.length ? show(rows, limit, raise) : null
}

export function showCommit(repo, name, path, known) {
  const commit = repo.commitOf(name), [date, ...message] = toLines(read(repo.raw('show', '-s', '--format=%cI%n%B', commit)))
  const head = `${commit.slice(0, 10)} ${date.slice(0, 10)}`
  if (path) {
    const wish = cleanPath(path)
    need(!isSecretFile(wish), 'files that hold secrets are not shown: ' + wish)
    const change = changeOf(repo, commit, wish), rows = toLines(maskPatch(change.text, { ...change, known })).map((line, i) => { const sign = change.signs[i]; return { sign, text: line.slice(sign.length) } })
    return [head, ...most(narrow(rows).map(({ sign, text }) => sign + text), 200)]
  }
  const words = most(toLines(mask(message.join('\n').trim(), { known, people: true })), 60)
  if (repo.isEdge(commit)) return [head + EDGE, ...words]
  const files = read(repo.raw('show', '--format=', '--name-status', '-M', '-m', '--first-parent', '--no-ext-diff', '--no-textconv', commit)).split('\n').filter(Boolean).map(row => '  ' + row.replaceAll('\t', ' '))
  return [head, ...words, 'changed:', ...most(files, 60)]
}
