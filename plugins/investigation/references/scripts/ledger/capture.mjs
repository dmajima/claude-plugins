// Copy a quotation from its source. The notes only say where to look.
import { cleanPath, contentOf, decode, digest, hideValues, isEnvFile, isSecretFile, LIMITS, locate, need, parseRange, readFile, sliceLines, toLines, unify } from './files.mjs'
import { changeOf, lineOf, settle } from './change.mjs'
import { hostOf, isWritten, kindOf } from './kinds.mjs'
import { commonIn, cutOut, HIDDEN, isTable, veilPatch, veilRows } from './mask.mjs'
import { describe, NEAR, sealsOf } from './place.mjs'
import { keyword } from './secrets.mjs'

const HIDDEN_WORDS = 'is hidden in the quotation as a secret or a personal detail, and the ledger would keep it. Choose other words of these lines, or write them as they are shown, with ****'
// `shown` are the same lines with their secrets hidden. The ledger keeps the expected words, so they must be readable there.
function quoteLines(lines, shown, [from, to], expect, first, limit) {
  const last = first + lines.length - 1
  need(to <= last, `lines ${from}-${to} are past the end (the last line is ${last})`)
  need(to - from + 1 <= limit, `quote at most ${limit} lines. Narrow the range to what the fact needs`)
  const part = lines.slice(from - first, to - first + 1)
  need(part.some(line => line.trim()), 'the range is blank')
  const visible = shown.slice(from - first, to - first + 1)
  if (!visible.join('\n').includes(expect)) {
    need(!part.join('\n').includes(expect), `"expect" ${HIDDEN_WORDS}`)
    const start = expect.split('\n')[0], near = lines.flatMap((line, i) => line.includes(start) ? [i + first] : []).slice(0, 5)
    need(near.every(n => shown[n - first].includes(start)), `"expect" is not in lines ${from}-${to}. It is on line ${near.join(', ')}, and there it ${HIDDEN_WORDS}`)
    need(false, `"${expect.slice(0, 60)}" is not in lines ${from}-${to}` + (near.length ? `. It is on line ${near.join(', ')}` : ' or anywhere nearby'))
  }
  // Two letters are common in code, but two Japanese characters are already a word.
  need(expect.trim().length >= (/[^\x00-\x7f]/.test(expect) ? 2 : 3) || (part.length === 1 && visible[0].trim() === expect.trim()), 'expect must be at least 3 characters (2 in Japanese), or the whole line')
}

// What a quotation hides is remembered, so that it stays hidden wherever it stands from now on, and no sentence of the notes repeats it. `raw` are the lines with everything in them, `hide(true)` hides only the values that belong to a name.
function remember(memory, path, raw, hide, from = 0, to = raw.length) {
  let all, tied, common
  if (memory) for (let i = from; i < to; i++) if (isEnvFile(path)) memory.learn(path, raw[i], []); else if ((all ??= hide(false).ranges)[i]?.length) memory.learn(path, raw[i], all[i], (tied ??= hide(true).ranges)[i], () => common ??= commonIn(raw, all))
}

// Reading tools report absolute paths. Accept them when they point into the expected folder.
export function inside(base, path) {
  const [root, full] = [base, String(path ?? '')].map(text => text.replaceAll('\\', '/').replace(/^\.\//, '')), same = text => process.platform === 'win32' ? text.toLowerCase() : text
  // Seen from the folder where the work began, a task folder and the copies in it start with ".agent/.local/work/".
  const start = [root, root.slice(root.lastIndexOf('/.agent/.local/work/') + 1)].find(folder => same(full).startsWith(same(folder) + '/'))
  return start ? full.slice(start.length + 1) : path
}

// One line of a log or a minified file can be longer than a whole quotation. Keep the part around the expected words.
function clip(text, expect) {
  if (text.length <= LIMITS.chars) return { excerpt: text }
  const at = Math.max(0, text.indexOf(expect ?? '') - 500)
  return { excerpt: cutOut(text, at, at + LIMITS.chars / 2), cut: true }
}

// A path from the disk may lie in one of the copies. Then it is clear which repository it belongs to.
const copyOf = (path, repos) => [...repos].find(([, repo]) => inside(repo.root, path) !== path)
export function capture(given, context) {
  const kind = given.kind ?? 'file', [name, home] = given.path && !given.repo ? copyOf(given.path, context.repos) ?? [] : []
  const spec = name && ['file', 'commit'].includes(kind) ? { ...given, repo: name, path: inside(home.root, given.path) } : given
  const { needs, takes } = kindOf(spec)
  for (const field of needs) need(spec[field] !== undefined, `${field} is required for kind ${kind}`)
  // A field that would be ignored often means something else, such as a quotation from another version.
  for (const field of Object.keys(spec)) need(['id', 'kind', 'fact', ...needs, ...takes].includes(field), `kind ${kind} does not use "${field}"` + (field === 'commit' ? '. To quote a file as it was, write the version in "at"' : ''))
  const base = { kind, fact: spec.fact }
  if (kind === 'web') {
    need(/^https?:\/\//i.test(spec.url) && hostOf(spec.url), 'url must start with http:// or https://')
    const { url, title, quote, accessed, published, version } = spec
    return { ...base, url, title, quote, accessed, ...(published && { published }), ...(version && { version }) }
  }
  if (kind === 'person') {
    const hide = tied => veilRows(spec.quote, { people: true, known: context.known, tied })
    remember(context.memory, '', spec.quote.split('\n'), hide)
    return { ...base, who: spec.who, when: spec.when, quote: hide(false).shown.join('\n') }
  }
  need(!kindOf(spec).own || !home?.copy, `this file belongs to a copied repository. Leave out "kind"${name ? `, write "repo": "${name}"` : ''} and give the path inside it: ${home && inside(home.root, spec.path)}`)
  if (kindOf(spec).own) return { ...base, ...fromTask(spec, kind, context) }

  const repo = context.repos.get(spec.repo ?? '')
  need(repo, 'unknown repo name: ' + spec.repo)
  need(repo.git || (kind === 'file' && !spec.at), 'this root is not a Git repository')
  return { ...base, ...(spec.repo && { repo: spec.repo }), ...(kind === 'commit' ? fromCommit(spec, repo, context) : fromFile(spec, repo, context)) }
}

function fromCommit(spec, repo, { known, memory }) {
  const commit = repo.commitOf(spec.commit)
  const [date, subject = ''] = (decode(repo.raw('show', '-s', '--format=%cI%n%s', commit))?.text ?? '').trimEnd().split('\n')
  const named = tied => veilRows(subject, { known, people: true, subject: true, tied }), record = { commit, date, subject: named(false).shown[0] }
  remember(memory, '', [subject], named)
  if (!spec.path) {
    need(!spec.expect || subject.includes(spec.expect), `"${spec.expect}" is not in the subject of the commit. Add "path" to quote a change`)
    return record
  }
  const path = cleanPath(inside(repo.root, spec.path))
  need(!isSecretFile(path), 'files that hold secrets are neither quoted nor searched: ' + path)
  const change = changeOf(repo, commit, path, spec.encoding), hide = tied => veilPatch(change.text, { ...change, known, tied }), veiled = hide(false), shown = veiled.shown.slice(0, change.lines.length)
  // The words may be written as they are shown, with stars.
  const own = lineOf(change, spec.expect), hit = own < 0 ? lineOf({ ...change, lines: shown }, spec.expect) : own
  need(hit >= 0, `"${spec.expect}" is not in the change to ${path}`)
  need(!spec.expect || shown[hit].includes(spec.expect), `"expect" ${HIDDEN_WORDS}`)
  remember(memory, path, veiled.rows, tied => tied ? hide(true) : veiled)
  const found = settle(repo, change, hit, memory)
  return { ...record, path, hit, ...(spec.expect && { expect: spec.expect }), ...(spec.encoding && { encoding: spec.encoding }), ...found,
    ...clip(shown.slice(...found.rows).join('\n'), spec.expect) }
}

// The first lines of a table name its columns. They tell which of them hold a secret, however far down the quotation stands. In a text the table begins behind a blank line above it, or behind an earlier one if there are blank lines in it.
// Without a blank line it may also begin far below the top of a part. So every line that speaks of a secret comes along, with the one below it.
const BACK = 2 * 1024 * 1024
function topOf(bytes, end, isWhole, read) {
  const linesOf = (from, stop) => {
    let to = from
    for (let line = 0; line < 60 && to < stop; line++) { const at = bytes.indexOf(10, to); to = at < 0 || at >= stop ? stop : at + 1 }
    const top = read(bytes.subarray(from, to)), far = Math.max(to, stop - BACK), rows = to < stop ? read(bytes.subarray(far > to ? bytes.indexOf(10, far) + 1 : to, stop)).split('\n') : [], told = rows.filter((row, i) => keyword.test(row) || (i > 0 && keyword.test(rows[i - 1])))
    return top + (told.length > 200 ? [...told.slice(0, 100), ...told.slice(-100)] : told).map(row => row + '\n').join('')
  }, parts = []
  if (isWhole) return linesOf(0, end)
  for (let stop = end, n = 0; stop > 0 && n < 3; n++) {
    const [at, size] = ['\n\n', '\n\r\n'].map(gap => [stop >= gap.length ? bytes.lastIndexOf(gap, stop - gap.length) : -1, gap.length]).sort((a, b) => b[0] - a[0])[0]
    parts.unshift(linesOf(at < 0 ? 0 : at + size, stop)); stop = at + 1
  }
  return parts.join('\n')
}
function fromTask(spec, kind, { dir, known, memory }) {
  const wanted = parseRange(spec.lines)
  const [from, to] = wanted
  const wish = cleanPath(inside(dir, spec.path))
  need(/^(?:inputs|evidence)\//.test(wish), 'put the file under inputs/ or evidence/ of the task first')
  // A specification tells what was meant. As a log it would count as something that happened.
  need(!['log', 'data'].includes(kind) || !isWritten(wish), `a document says what somebody wrote, not what happened. Quote it with kind doc: ${wish}`)
  // A file that somebody handed over holds the same secrets as one in the repository.
  need(!isSecretFile(wish), 'files that hold secrets are not quoted: ' + wish)
  const file = locate(dir, wish)
  const bytes = readFile(file.full, LIMITS.taskBytes)
  const settings = isEnvFile(wish), wide = settings || (bytes[0] >= 0xfe && bytes[1] >= 0xfe)
  const slice = wide ? { bytes, first: 1 } : sliceLines(bytes, from, to)
  const decoded = decode(slice.bytes, spec.encoding)
  need(decoded, 'cannot decode this file. Give "encoding", e.g. utf-8 or shift_jis')
  const text = settings ? hideValues(unify(decoded.text)) : unify(decoded.text)
  const head = slice.first > 1 ? topOf(bytes, slice.bytes.byteOffset - bytes.byteOffset, isTable(file.path), part => unify(decode(part, spec.encoding)?.text ?? '')).replace(/\n$/, '') : undefined
  const hide = tied => veilRows(text, { path: file.path, people: true, known, head, tied }), shown = toLines(hide(false).shown.join('\n'))
  quoteLines(toLines(text), shown, wanted, spec.expect, slice.first, ['run', 'doc'].includes(kind) ? LIMITS.lines : LIMITS.logLines)
  remember(memory, file.path, toLines(unify(decoded.text)), hide, from - slice.first, to - slice.first + 1)
  const quotation = clip(shown.slice(from - slice.first, to - slice.first + 1).join('\n'), spec.expect), sum = digest(bytes)
  const extra = kind === 'run' ? { command: spec.command, where: spec.where, approved: spec.approved } : { origin: spec.origin }
  return { path: file.path, lines: wanted, expect: spec.expect, ...extra, encoding: decoded.encoding, ...(decoded.lossy && { lossy: true }),
    // Of a short log everything else may be known, and then its digest would tell what is hidden.
    digest: memory && quotation.excerpt.includes(HIDDEN) ? memory.seal(sum) : sum, ...quotation }
}

function fromFile(spec, repo, { known, memory }) {
  const wanted = parseRange(spec.lines), [from, to] = wanted, wish = inside(repo.root, spec.path)
  const file = spec.at ? null : locate(repo.root, wish), path = file?.path ?? cleanPath(wish)
  refuseTaskFiles(path)
  let commit = spec.at ? repo.commitOf(spec.at) : null
  const bytes = spec.at ? repo.blob(commit, path) : readFile(file.full, LIMITS.fileBytes)
  need(bytes, `${path} is not a file in ${spec.at}`)
  let content = contentOf(path, bytes, spec.encoding)
  // Two encodings may fit. The words that must be there tell which one is right.
  const holds = text => toLines(text).slice(from - 1, to).join('\n').includes(spec.expect)
  if (content.other && !holds(content.text) && holds(content.other)) content = contentOf(path, bytes, 'shift_jis')
  if (!spec.at && repo.git && repo.isCommitted(path, content.whole, content.encoding)) commit = repo.head
  const hide = tied => veilRows(content.text, { path, known, tied }), lines = toLines(content.text), shown = toLines(hide(false).shown.join('\n'))
  quoteLines(lines, shown, wanted, spec.expect, 1, LIMITS.lines)
  const part = shown.slice(from - 1, to).join('\n'), all = content.text.split('\n')
  need(from === to || part.length <= LIMITS.chars, `quote at most ${LIMITS.chars} characters. Narrow the range`)
  // The ledger also keeps the lines close to a quotation, to find it again.
  const whole = toLines(content.whole)
  remember(memory, path, whole, hide, Math.max(0, from - 1 - NEAR), Math.min(whole.length, to + NEAR))
  const quotation = clip(part, spec.expect), seals = memory && sealsOf(memory, path, content.whole, all, wanted, quotation)
  return { path, lines: wanted, expect: spec.expect, encoding: content.encoding, ...(content.lossy && { lossy: true }), commit, ...(spec.at && { pinned: true, at: spec.at }), ...describe(path, all, shown.concat(all.slice(shown.length)), wanted, quotation.excerpt, spec.expect, quotation.cut), ...(seals && { seals }), ...quotation }
}

// Files that the investigation saved are not part of the repository, and personal data in them must be hidden.
const refuseTaskFiles = path => need(!path.startsWith('.agent/.local/'), /\/workspace\/repos\//.test(path) ? 'this file belongs to a copy that this ledger does not know. Take it with copy, and quote it with "repo"' : 'this file belongs to a task folder. Quote it with kind doc (a specification or a memo), log, data or run')
