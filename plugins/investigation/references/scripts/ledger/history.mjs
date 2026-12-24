// What "git log" and "git show" tell, read without the programs that the settings of a repository can start. Hosts ask before every
// such command in a copy, and this one is allowed already. Secrets and the addresses of people are hidden, and nobody is named.
import { inside } from './capture.mjs'
import { changeOf, nameNow } from './change.mjs'
import { differences } from './diff.mjs'
import { cleanPath, contentOf, decode, InputError, isSecretFile, LIMITS, locate, need, parseRange, readFile, toLines } from './files.mjs'
import { kindOf } from './kinds.mjs'
import { HIDDEN, hiddenIn, hiddenParts, mask, maskPatch } from './mask.mjs'
import { fileOf, isVeiled } from './outline.mjs'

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

// What became of a file since it was quoted or searched, also when that is not committed. Nobody has to open the file for that, and what is hidden stays hidden.
export function showSince({ state: { ledger, hits, places }, repos, known }, id, { path, limit = 200 }) {
  const item = [...ledger.evidence, ...ledger.scans].find(one => one.id === id), isScan = id.startsWith('S')
  need(item, `${id} is not in this ledger`)
  need(isScan || (item.path && !kindOf(item).own), `${id} does not quote a file of a repository, so there is nothing to compare`)
  need(Boolean(path) === isScan, isScan ? `give --path with a file in which ${id} finds something` : `${id} names its file already. Leave out --path`)
  const repo = repos.get(item.repo ?? '')
  need(repo, `repository "${item.repo}" is not available here`)
  need(repo.git && repo.head, 'this folder has no history')
  const name = isScan ? cleanPath(inside(repo.root, path)) : item.named ?? item.path, seen = item.kind === 'commit' ? item.seen : item.commit, commit = seen ?? (item.repo ? null : ledger.base?.commit)
  need(commit, `${name} had changes that were not committed when ${id} was recorded, and no commit from that time is known`)
  need(repo.hasCommit(commit), `the version that ${id} saw (${commit.slice(0, 10)}) is not here any more${repo.shallow ? '. Take the copy again with --history all' : ''}`)
  const old = repo.blob(commit, name)
  need(old, `${commit.slice(0, 10)} has no ${name}. The file is new, or it had another name then`)
  need(old.length <= LIMITS.fileBytes, 'this file was too large to compare: ' + name)
  // A branch goes on after it was quoted. A fixed version does not, and then the file of today is what matters.
  const later = item.pinned && repo.find(item.at), next = later && later !== commit ? later : null, today = isScan ? nameNow(repo, commit, name) : places.get(id)?.path ?? name
  const bytes = next ? repo.blob(next, name) : readFile(locate(repo.root, today).full, LIMITS.fileBytes)
  need(bytes, `${next?.slice(0, 10)} has no ${name} any more`)
  // The search reads a file in an encoding that nobody knows as well, sign by sign.
  const encodingOf = bytes => { const read = decode(bytes); return read?.encoding === 'utf-8' ? undefined : item.encoding ?? (read ? undefined : 'latin1') }
  const rows = contentOf(name, old, encodingOf(old)).whole.split('\n'), mine = isScan ? hits.filter(hit => hit.path === name && hit.by.includes(id)) : []
  const isExact = isScan ? mine.length > 0 && mine.every(hit => hit.file === fileOf(rows, name).whole && (hit.committed || !isVeiled(rows, name))) : Boolean(seen)
  // What was a secret when it was recorded is still one, also when nothing else tells so any more.
  const quoted = isScan ? mine.map(hit => [hit.line, hit.text]) : item.lines ? item.excerpt.split('\n').map((text, i) => [item.lines[0] + i, text]) : []
  const past = isExact ? quoted.flatMap(([n, text]) => text.includes(HIDDEN) ? hiddenIn(rows[n - 1].trim(), text.trim()) : []) : []
  return [`${name}, ${commit.slice(0, 10)} -> ${next ? next.slice(0, 10) : today !== name ? today : `the ${repo.copy ? 'copy' : 'file'} as it is now`}`, ...(isExact ? [] : [`What was not committed when ${id} was recorded is shown here as well`]),
    ...showChanges({ path: name, bytes: old, encoding: encodingOf(old) }, { path: today, bytes, encoding: encodingOf(bytes) }, [...known, ...past], limit)]
}

// A line of a packed file can be longer than all others together. The part in which it differs is enough. The first line that came stands against the first one that went.
const WIDE = 400
function narrow(rows) {
  const cut = (text, other) => {
    if (text.length <= WIDE) return text
    let from = 0
    while (from < text.length && text[from] === other?.[from]) from++
    const at = Math.max(0, Math.min(from - 80, text.length - WIDE))
    return `${at ? '…' : ''}${text.slice(at, at + WIDE)}${at + WIDE < text.length ? '…' : ''}`
  }
  const out = [], runTo = (sign, from) => { let to = from; while (rows[to]?.sign === sign) to++; return to }
  for (let at = 0; at < rows.length;) {
    const middle = runTo('-', at), end = runTo('+', middle), gone = rows.slice(at, middle), came = rows.slice(middle, end)
    for (const [mine, others] of [[gone, came], [came, gone]]) mine.forEach((row, k) => out.push({ ...row, text: cut(row.text, others[k]?.text) }))
    if (end === at) out.push({ ...rows[at], text: cut(rows[at].text) })
    at = Math.max(end, at + 1)
  }
  return out
}

// Each part that is different, with two lines above and below it. When a hidden value is another one, its line says so.
function showChanges(old, now, known, limit) {
  const [a, b] = [old, now].map(({ path, bytes, encoding }) => { const { whole, text } = contentOf(path, bytes, encoding); return { rows: whole.split('\n'), shown: mask(text, { path, known }).split('\n') } })
  const secrets = ({ rows, shown }, n) => shown[n].includes(HIDDEN) ? hiddenParts(rows[n], shown[n]) : []
  const parts = differences(a.rows, b.rows), last = b.rows.length - (b.rows.at(-1) ? 0 : 1), rows = [], put = (sign, { shown }, from, to, note = () => '') => { for (let n = from; n < to; n++) rows.push({ sign, n, text: shown[n], note: note(n) }) }
  let done = -1
  parts.forEach(([i, iEnd, j, jEnd], k) => {
    const from = Math.max(j - 2, done, 0), to = Math.min(jEnd + 2, parts[k + 1]?.[2] ?? last), gone = new Set(a.shown.slice(i, iEnd).flatMap((_, n) => secrets(a, i + n)))
    if (from > done) rows.push({ sign: '@', text: `line ${from + 1}` })
    put(' ', b, from, j); put('-', a, i, iEnd); put('+', b, j, jEnd, n => gone.size && secrets(b, n).some(value => !gone.has(value)) ? ' (a hidden value in it is new or changed)' : ''); put(' ', b, jEnd, to)
    done = Math.max(to, jEnd)
  })
  const out = narrow(rows).map(({ sign, n, text, note }) => sign === '@' ? '@@ ' + text : `${sign} ${String(n + 1).padStart(5)} ${text}${note}`)
  return out.length ? most(out, limit, `${out.length - limit} more. Raise --limit`) : ['nothing in it is different']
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
