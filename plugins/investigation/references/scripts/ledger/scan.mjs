// Search every readable file and keep every hit. Ordinary search tools miss Shift_JIS text silently.
import { lstatSync, readdirSync, readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import vm from 'node:vm'
import { contentOf, digest, hideValues, InputError, isAsset, isEnvFile, isOffice, isSecretFile, LIMITS, need, unify } from './files.mjs'
import { mask } from './mask.mjs'

export const MAX_HITS = 2000
const BUDGET = 60000
const PER_FILE = 2000

export function toMatcher(glob) {
  need(typeof glob === 'string' && glob.trim() && glob.length <= 300 && !/[\x00-\x1f\\]/.test(glob), 'invalid path pattern (use "/" as the separator)')
  const pattern = glob.replace(/^(?:\.\/)+/, '').replace(/^\//, '')
  // "*.cs" means every folder, as in .gitignore. "/*.cs" is the way to say the top folder only.
  const anywhere = !pattern.includes('/') && !/^\.?\//.test(glob)
  need(!pattern.split('/').includes('..'), 'path patterns must stay inside the root')
  if (!/[*?{]/.test(pattern)) {
    const exact = pattern.replace(/\/$/, '')
    return path => path === exact || path.startsWith(exact + '/')
  }
  let source = '', depth = 0
  for (let i = 0; i < pattern.length; i++) {
    const c = pattern[i]
    if (pattern.startsWith('**/', i)) { source += '(?:[^/]+/)*'; i += 2 }
    else if (pattern.startsWith('**', i)) { source += '.*'; i++ }
    else if (c === '*') source += '[^/]*'
    else if (c === '?') source += '[^/]'
    else if (c === '{') { source += '(?:'; depth++ }
    else if (c === '}' && depth) { source += ')'; depth-- }
    else if (c === ',' && depth) source += '|'
    else source += c.replace(/[.+^$()|[\]{}]/, '\\$&')
  }
  need(depth === 0, 'unbalanced { } in the path pattern')
  const regex = new RegExp('^' + source + '$')
  return path => regex.test(anywhere ? path.split('/').at(-1) : path)
}

// Build output, downloaded packages, caches and the folders of tools. Everything else that Git ignores may hold a setting that matters here.
const GENERATED = /(?:^|\/)(?:node_modules|bower_components|vendor|packages|bin|obj|out|dist|build|target|coverage|logs?|te?mp|cache|__pycache__|[^/]+\.egg-info|\.(?!env)[\w-]+)\/|(?:^|\/)(?:\.ds_store|thumbs\.db|desktop\.ini)$|\.(?:log|tmp|cache|pyc|user|suo|swp|bak|pid|tsbuildinfo|map)$/i

// Another program holds the file, or this user may not read it. Say so instead of giving up on the rest.
const CLOSED = new Set(['EBUSY', 'EPERM', 'EACCES', 'ENAMETOOLONG', 'EIO'])

export function listFiles(repo) {
  const files = [], skipped = []
  if (repo.git) {
    // A conflicting file is listed once per side. "S" marks files that a sparse checkout left out.
    for (const entry of repo.list('ls-files', '-z', '-t', '-s').names) {
      const [, tag, mode, path] = /^(\S) (\d{6}) \S+ \d\t([\s\S]+)$/.exec(entry)
      if (mode === '160000') skipped.push([path, 'submodule'])
      else if (mode === '120000') skipped.push([path, 'link'])
      else if (tag === 'S') skipped.push([path, 'sparse'])
      else files.push(path)
    }
    const untracked = repo.list('ls-files', '-z', '-o', '--exclude-standard')
    files.push(...untracked.names)
    const ignored = repo.list('ls-files', '-z', '-o', '-i', '--exclude-standard', '--directory').names
    // A folder that holds nothing but ignored files is listed together with them.
    const inner = new Set(ignored.flatMap(path => path.replace(/\/$/, '').split('/').slice(0, -1).map((_, i, parts) => parts.slice(0, i + 1).join('/') + '/')))
    for (const path of ignored) {
      if (!isAsset(path) && !inner.has(path)) skipped.push([path.replace(/\/$/, ''), GENERATED.test(path) ? 'generated' : 'ignored'])
    }
    for (const line of untracked.warnings) skipped.push([/'([^']+)'/.exec(line)?.[1].replace(/\/$/, '') ?? '.', 'closed'])
  } else {
    const walk = folder => {
      let entries
      try { entries = readdirSync(join(repo.root, folder), { withFileTypes: true }) } catch (error) {
        if (!CLOSED.has(error.code) || !folder) throw error
        return skipped.push([folder, 'closed'])
      }
      for (const entry of entries) {
        const path = folder ? folder + '/' + entry.name : entry.name
        if (entry.isSymbolicLink()) skipped.push([path, 'link'])
        else if (entry.isDirectory()) { if (!['.git', 'node_modules', '.venv'].includes(entry.name)) walk(path) }
        else if (entry.isFile()) files.push(path)
      }
    }
    walk('')
  }
  const visible = path => !/^\.agent(?:\/\.local(?:\/|$)|$)/.test(path)
  return { files: [...new Set(files)].filter(visible).sort(), skipped: skipped.filter(([path]) => visible(path)) }
}

const escape = text => text.replace(/[.*+?^${}()|[\]\\/]/g, '\\$&')
function buildRegex(spec) {
  let source = spec.regex ?? escape(spec.find)
  if (spec.word) source = `(?<![\\p{L}\\p{N}_])(?:${source})(?![\\p{L}\\p{N}_])`
  try { return new RegExp(source, spec.ignoreCase ? 'iu' : 'u') } catch (error) { need(false, 'invalid regular expression: ' + error.message) }
}

// Run user patterns in a separate context, where a runaway expression can be stopped.
const context = vm.createContext({})
const script = new vm.Script(`(() => {
  const regex = new RegExp(source, flags), found = []
  for (let i = 0; i < lines.length; i++) if (regex.test(lines[i])) found.push(i)
  return found
})()`)
function matchLines(lines, { spec, regex }) {
  if (!spec.regex && !spec.word && !spec.ignoreCase) return lines.flatMap((line, i) => line.includes(spec.find) ? [i] : [])
  Object.assign(context, { lines, source: regex.source, flags: regex.flags })
  return [...script.runInContext(context, { timeout: PER_FILE })]
}

function shorten(line, spec) {
  const text = line.trim()
  if (text.length <= 300) return text
  let at = spec.find ? text.indexOf(spec.find) : -1
  if (at < 0) at = 0
  return (at > 100 ? '…' : '') + text.slice(Math.max(0, at - 100), at + 200) + '…'
}

// Check one request before any file is read.
export function prepare(spec, listing) {
  need((spec.find === undefined) !== (spec.regex === undefined), 'give either "find" or "regex"')
  need(!/[\r\n]/.test(spec.find ?? spec.regex), 'the search looks at one line at a time, so the words must not contain a line break')
  need(!spec.word || !spec.find || /^[\x20-\x7e]*$/.test(spec.find), '"word" needs spaces or signs around a name. Leave it out for Japanese words')
  const regex = buildRegex(spec)
  need(!regex.test(''), 'the pattern matches an empty line')
  const include = (spec.in ?? []).map(toMatcher), exclude = (spec.not ?? []).map(toMatcher)
  include.forEach((matches, i) => {
    if (listing.files.some(matches)) return
    const wanted = spec.in[i].toLowerCase()
    const near = listing.files.find(path => path.toLowerCase().startsWith(wanted.replace(/[*?{].*$/, '')) && wanted.replace(/[*?{].*$/, ''))
    need(false, `in[${i}] matches no file: ${spec.in[i]}` + (near ? `. Upper and lower case matter, e.g. ${near}` : ''))
  })
  const ascii = /^[\x20-\x7e]*$/.test(spec.find ?? spec.regex)
  return { spec, regex, ascii, quick: spec.find && ascii && !spec.ignoreCase ? Buffer.from(spec.find) : null,
    // "data/**" speaks of the folder "data" as well.
    chosen: (path, names = [path]) => (!include.length || names.some(name => include.some(m => m(name)))) && !names.some(name => exclude.some(m => m(name))) }
}

// One pass over the files answers all requests, because reading a large repository is the slow part.
// `raw` adds the untouched line for comparison in memory. It must never be stored or printed.
export function runAll(repo, jobs, listing, known = [], { raw = false } = {}) {
  const results = jobs.map(() => ({ files: 0, assets: 0, office: 0, total: 0, hits: [], skipped: {} }))
  const skip = (list, path, reason) => { for (const i of list) (results[i].skipped[reason] ??= []).push(path) }
  const asking = (path, names) => jobs.flatMap((job, i) => job.chosen(path, names) ? [i] : [])
  for (const [path, reason] of listing.skipped) skip(asking(path, [path, path + '/']), path, reason)

  const linked = new Map()
  const behindLink = dir => {
    if (dir === '.') return false
    if (!linked.has(dir)) linked.set(dir, lstatSync(join(repo.root, dir)).isSymbolicLink() || behindLink(dirname(dir)))
    return linked.get(dir)
  }
  const started = Date.now()
  for (const path of listing.files) {
    let left = asking(path)
    if (!left.length) continue
    if (isAsset(path) || isOffice(path)) { for (const i of left) results[i][isOffice(path) ? 'office' : 'assets']++; continue }
    if (isSecretFile(path)) { skip(left, path, 'secret'); continue }
    const full = join(repo.root, path)
    let bytes
    try {
      const info = lstatSync(full, { throwIfNoEntry: false })
      if (!info) continue
      if (!info.isFile() || behindLink(dirname(path))) { skip(left, path, 'link'); continue }
      if (info.size > LIMITS.fileBytes) { skip(left, path, 'too-large'); continue }
      if (Date.now() - started > BUDGET) { skip(left, path, 'timeout'); continue }
      bytes = readFileSync(full)
    } catch (error) {
      if (!CLOSED.has(error.code)) throw error
      skip(left, path, 'closed')
      continue
    }
    const wide = (bytes[0] === 0xff && bytes[1] === 0xfe) || (bytes[0] === 0xfe && bytes[1] === 0xff)
    const binary = !wide && bytes.subarray(0, 8192).includes(0)
    // Most files do not hold the word. Rule them out without decoding.
    left = left.filter(i => {
      if (!jobs[i].quick || wide || bytes.includes(jobs[i].quick)) return true
      if (binary) skip([i], path, 'binary')
      else results[i].files++
      return false
    })
    if (!left.length) continue
    let text
    try {
      const content = contentOf(path, bytes)
      text = content.text
      // Search what can be read, and say that a word may hide in the damaged part.
      if (content.lossy) skip(left, path, 'damaged')
    } catch (error) {
      if (!(error instanceof InputError)) throw error
      if (binary) { skip(left, path, 'binary'); continue }
      // ASCII words can still be found in an unknown single-byte encoding.
      skip(left.filter(i => !jobs[i].ascii), path, 'unreadable')
      left = left.filter(i => jobs[i].ascii)
      text = unify(bytes.toString('latin1'))
      if (isEnvFile(path)) text = hideValues(text)
    }
    const lines = text.split('\n')
    let shown, copies
    for (const i of left) {
      const result = results[i]
      let found
      try { found = matchLines(lines, jobs[i]) } catch (error) {
        if (error.code !== 'ERR_SCRIPT_EXECUTION_TIMEOUT') throw error
        skip([i], path, 'timeout')
        continue
      }
      result.files++
      result.total += found.length
      if (!found.length || result.total > MAX_HITS) continue
      shown ??= mask(text, { path, known }).split('\n')
      copies ??= countCopies(lines)
      for (const n of found) {
        const text = shorten(shown[n], jobs[i].spec)
        // Two searches cut a long line differently. The mark says that it is the same line.
        result.hits.push({ path, line: n + 1, nth: copies[n], text, ...(text !== shown[n].trim() && { mark: digest(shown[n].trim()).slice(0, 12) }), ...(raw && { raw: lines[n].trim() }) })
      }
    }
  }
  return results.map(result => result.total > MAX_HITS ? { ...result, hits: [] } : result)
}

// Tell equal lines of one file apart by their order.
function countCopies(lines) {
  const seen = new Map()
  return lines.map(line => {
    const nth = seen.get(line.trim()) ?? 0
    seen.set(line.trim(), nth + 1)
    return nth
  })
}

export function search(repo, spec, known = []) {
  const listing = listFiles(repo)
  return runAll(repo, [prepare(spec, listing)], listing, known)[0]
}

// Excluding a path with "not" is the way to accept that it stays unread.
export const unread = scan => Object.entries(scan.skipped ?? {}).filter(([reason]) => !['secret', 'generated'].includes(reason)).flatMap(([, paths]) => paths)

const keyOf = hit => [hit.repo ?? '', hit.path, hit.nth, hit.mark ?? hit.text].join('\0')

// A line that moved keeps its verdict. A new line starts unsorted.
export function mergeHits(all, q, id, repoName, found) {
  // Equal lines are told apart by their order. Once their number changes, nobody can say which one is new.
  const group = hit => [hit.path, hit.mark ?? hit.text].join('\0'), before = Map.groupBy(all.filter(hit => hit.q === q && hit.by.includes(id) && (hit.repo ?? '') === (repoName ?? '')), group)
  const now = Map.groupBy(found, group), unclear = new Set()
  for (const [key, rows] of before) if (now.has(key) && now.get(key).length !== rows.length && (now.get(key).length > rows.length || new Set(rows.map(row => row.as)).size > 1)) unclear.add(key)
  // Different lines can look the same once they are shortened or masked, so each one is matched on its own.
  const previous = new Map()
  for (const hit of all) {
    if (hit.q !== q) continue
    hit.by = hit.by.filter(name => name !== id)
    if ((hit.repo ?? '') === (repoName ?? '')) previous.set(keyOf(hit), [...(previous.get(keyOf(hit)) ?? []), hit])
  }
  let added = 0
  for (const item of found) {
    const hit = { q, ...(repoName && { repo: repoName }), ...item, by: [id], as: null }
    const rows = previous.get(keyOf(hit)) ?? []
    const [old] = rows.splice(Math.max(0, rows.findIndex(row => row.line === item.line)), 1)
    if (old) { old.line = item.line; old.by.push(id) } else { all.push(hit); added++ }
    if (old?.as && unclear.has(group(hit))) { delete old.label; delete old.reason; old.as = null; added++ }
  }
  const kept = all.filter(hit => hit.by.length)
  kept.sort((a, b) => a.q.localeCompare(b.q) || (a.repo ?? '').localeCompare(b.repo ?? '') || a.path.localeCompare(b.path) || a.line - b.line)
  return { hits: kept, added }
}

export function sortHits(all, rule) {
  const range = /^(.+?):(\d+)(?:-(\d+))?$/.exec(rule.match)
  const matches = toMatcher(range ? range[1] : rule.match)
  const from = range ? Number(range[2]) : 1, to = range ? Number(range[3] ?? range[2]) : Infinity
  let count = 0
  for (const hit of all) {
    if (hit.q !== rule.q || (rule.repo ?? '') !== (hit.repo ?? '') || !matches(hit.path) || hit.line < from || hit.line > to) continue
    if (rule.text && !hit.text.includes(rule.text)) continue
    if (rule.unsorted && hit.as) continue
    Object.assign(hit, { as: rule.as, label: rule.label, reason: rule.reason })
    count++
  }
  return count
}
