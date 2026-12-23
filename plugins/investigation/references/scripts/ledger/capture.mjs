// Copy a quotation from its source. The notes only say where to look.
import { cleanPath, contentOf, decode, digest, isSecretFile, LIMITS, locate, natureOf, need, parseRange, readFile, sliceLines, toLines, unify } from './files.mjs'
import { hostOf, kindOf } from './kinds.mjs'
import { mask, maskPatch } from './mask.mjs'
import { findBlock, surroundings } from './recheck.mjs'

function quoteLines(lines, [from, to], expect, first, limit) {
  const last = first + lines.length - 1
  need(to <= last, `lines ${from}-${to} are past the end (the last line is ${last})`)
  need(to - from + 1 <= limit, `quote at most ${limit} lines. Narrow the range to what the fact needs`)
  const part = lines.slice(from - first, to - first + 1)
  need(part.some(line => line.trim()), 'the range is blank')
  if (!part.join('\n').includes(expect)) {
    const near = lines.flatMap((line, i) => line.includes(expect.split('\n')[0]) ? [i + first] : []).slice(0, 5)
    need(false, `"${expect.slice(0, 60)}" is not in lines ${from}-${to}` + (near.length ? `. It is on line ${near.join(', ')}` : ' or anywhere nearby'))
  }
  // Two letters are common in code, but two Japanese characters are already a word.
  need(part.length === 1 || expect.trim().length >= (/[^\x00-\x7f]/.test(expect) ? 2 : 3), 'expect must be at least 3 characters when several lines are quoted')
}

// Reading tools report absolute paths. Accept them when they point into the expected folder.
export function inside(base, path) {
  const [root, full] = [base, String(path ?? '')].map(text => text.replaceAll('\\', '/'))
  const starts = process.platform === 'win32' ? full.toLowerCase().startsWith(root.toLowerCase() + '/') : full.startsWith(root + '/')
  const task = /^(?:\.\/)?\.agent\/\.local\/work\/[^/]+\/(.+)$/.exec(full)
  return starts ? full.slice(root.length + 1) : task && root.endsWith('/' + full.split('/work/')[1].split('/')[0]) ? task[1] : path
}

// One line of a log or a minified file can be longer than a whole quotation. Keep the part around the expected words.
function clip(text, expect) {
  if (text.length <= LIMITS.chars) return { excerpt: text }
  const at = Math.max(0, text.indexOf(expect ?? '') - 500)
  return { excerpt: (at ? '…' : '') + text.slice(at, at + LIMITS.chars / 2) + '…', cut: true }
}

export function capture(spec, context) {
  const kind = spec.kind ?? 'file'
  for (const field of kindOf(spec).needs) need(spec[field] !== undefined, `${field} is required for kind ${kind}`)
  const base = { kind, fact: spec.fact }
  if (kind === 'web') {
    need(/^https?:\/\//i.test(spec.url) && hostOf(spec.url), 'url must start with http:// or https://')
    const { url, title, quote, accessed, published, version } = spec
    return { ...base, url, title, quote, accessed, ...(published && { published }), ...(version && { version }) }
  }
  if (kind === 'person') return { ...base, who: spec.who, when: spec.when, quote: mask(spec.quote, { people: true, known: context.known }) }
  if (kindOf(spec).own) return { ...base, ...fromTask(spec, kind, context) }

  const repo = context.repos.get(spec.repo ?? '')
  need(repo, 'unknown repo name: ' + spec.repo)
  need(repo.git || (kind === 'file' && !spec.at), 'this root is not a Git repository')
  return { ...base, ...(spec.repo && { repo: spec.repo }), ...(kind === 'commit' ? fromCommit(spec, repo, context) : fromFile(spec, repo, context)) }
}

function fromCommit(spec, repo, { known }) {
  const commit = repo.commitOf(spec.commit)
  const [date, subject = ''] = (decode(repo.raw('show', '-s', '--format=%cI%n%s', commit))?.text ?? '').trimEnd().split('\n')
  const record = { commit, date, subject: mask(subject, { known }) }
  if (!spec.path) return record
  const path = cleanPath(inside(repo.root, spec.path))
  need(!isSecretFile(path), 'files that hold secrets are neither quoted nor searched: ' + path)
  // A merge is shown as what it brought into the branch.
  const show = (...options) => repo.raw('show', '--format=', '-m', '--first-parent', '--no-ext-diff', '--no-textconv', '--no-color', ...options, commit, '--', path)
  // The rules for secret files look at one name, so a folder must not bring in others.
  const changed = show('--name-only', '-z')?.toString('utf8').split('\0').filter(Boolean) ?? []
  need(changed.length, `commit ${commit.slice(0, 8)} does not change ${path}`)
  need(changed.length === 1 && changed[0] === path, `"path" must be one file. Below it this commit changes ${changed.slice(0, 5).join(', ')}`)
  // Git writes the path as UTF-8 above the change, which has the encoding of the file.
  const bytes = show('-U2'), body = bytes.indexOf('\n@@') + 1
  const patch = body ? decode(bytes.subarray(body), spec.encoding) : { text: '' }
  need(patch, 'cannot decode this change. Give "encoding"')
  const text = unify(bytes.subarray(0, body || bytes.length).toString('utf8') + patch.text), lines = toLines(text)
  const hit = spec.expect ? lines.findIndex(line => line.includes(spec.expect)) : 0
  need(hit >= 0, `"${spec.expect}" is not in the change to ${path}`)
  const added = lines.filter(line => /^[+-](?![+-]{2} )/.test(line)).map(line => line.slice(1))
  return { ...record, path, nature: natureOf(path, added), ...clip(toLines(maskPatch(text, { path, known })).slice(Math.max(0, hit - 12), hit + 24).join('\n'), spec.expect) }
}

function fromTask(spec, kind, { dir, known }) {
  const wanted = parseRange(spec.lines)
  const [from, to] = wanted
  const wish = cleanPath(inside(dir, spec.path))
  need(/^(?:inputs|evidence)\//.test(wish), 'put the file under inputs/ or evidence/ of the task first')
  const file = locate(dir, wish)
  const bytes = readFile(file.full, LIMITS.taskBytes)
  const wide = bytes[0] >= 0xfe && bytes[1] >= 0xfe
  const slice = wide ? { bytes, first: 1 } : sliceLines(bytes, from, to)
  const decoded = decode(slice.bytes, spec.encoding)
  need(decoded, 'cannot decode this file. Give "encoding", e.g. utf-8 or shift_jis')
  const text = unify(decoded.text)
  quoteLines(toLines(text), wanted, spec.expect, slice.first, kind === 'run' ? LIMITS.lines : LIMITS.logLines)
  const shown = toLines(mask(text, { path: file.path, people: true, known }))
  const extra = kind === 'run' ? { command: spec.command, where: spec.where, approved: spec.approved } : { origin: spec.origin }
  return { path: file.path, lines: wanted, expect: spec.expect, ...extra, encoding: decoded.encoding, ...(decoded.lossy && { lossy: true }), digest: digest(bytes),
    ...clip(shown.slice(from - slice.first, to - slice.first + 1).join('\n'), spec.expect) }
}

function fromFile(spec, repo, { known }) {
  const wanted = parseRange(spec.lines)
  const [from, to] = wanted
  let path, content, commit = null
  if (spec.at) {
    path = cleanPath(inside(repo.root, spec.path))
    refuseTaskFiles(path)
    commit = repo.commitOf(spec.at)
    const bytes = repo.blob(commit, path)
    need(bytes, `${path} is not a file in ${spec.at}`)
    content = contentOf(path, bytes, spec.encoding)
  } else {
    const file = locate(repo.root, inside(repo.root, spec.path))
    path = file.path
    refuseTaskFiles(path)
    const bytes = readFile(file.full, LIMITS.fileBytes)
    content = contentOf(path, bytes, spec.encoding)
    if (repo.git && repo.isCommitted(path, decode(bytes, spec.encoding).text, content.encoding)) commit = repo.head
  }
  const lines = toLines(content.text)
  quoteLines(lines, wanted, spec.expect, 1, LIMITS.lines)
  const shown = toLines(mask(content.text, { path, known }))
  const part = shown.slice(from - 1, to).join('\n')
  need(from === to || part.length <= LIMITS.chars, `quote at most ${LIMITS.chars} characters. Narrow the range`)
  const quotation = clip(part, spec.expect)
  return { path, lines: wanted, expect: spec.expect, nature: natureOf(path, lines, from, to), encoding: content.encoding, ...(content.lossy && { lossy: true }), commit,
    ...(spec.at && { pinned: true, at: spec.at }), copies: findBlock(shown, quotation.excerpt.split('\n')).length, ...surroundings(shown, from, to), ...quotation }
}

// Files that the investigation saved are not part of the repository, and personal data in them must be hidden.
const refuseTaskFiles = path => need(!path.startsWith('.agent/.local/'), 'this file belongs to a task folder. Quote it with kind log, data or run')
