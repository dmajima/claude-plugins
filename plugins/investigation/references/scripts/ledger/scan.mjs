// Search every readable file and keep every hit. Ordinary search tools miss Shift_JIS text silently.
import { lstatSync, readdirSync, readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import vm from 'node:vm'
import { contentOf, InputError, isAsset, isSecretFile, LIMITS, need, unify } from './files.mjs'
import { mask } from './mask.mjs'

export const MAX_HITS = 2000
const BUDGET = 60000
const PER_FILE = 2000

export function toMatcher(glob) {
  need(typeof glob === 'string' && glob.trim() && glob.length <= 300 && !/[\x00-\x1f\\]/.test(glob), 'invalid path pattern (use "/" as the separator)')
  const pattern = glob.replace(/^(?:\.\/)+/, '').replace(/^\//, '')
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
  return path => regex.test(path)
}

export function listFiles(repo) {
  const files = [], skipped = []
  if (repo.git) {
    for (const entry of repo.raw('ls-files', '-z', '-s').toString('utf8').split('\0')) {
      const match = /^(\d{6}) \S+ (\d)\t([\s\S]+)$/.exec(entry)
      if (!match || Number(match[2]) > 1) continue
      if (match[1] === '160000') skipped.push([match[3], 'submodule'])
      else if (match[1] === '120000') skipped.push([match[3], 'link'])
      else files.push(match[3])
    }
    files.push(...repo.raw('ls-files', '-z', '-o', '--exclude-standard').toString('utf8').split('\0').filter(Boolean))
  } else {
    const walk = folder => {
      for (const entry of readdirSync(join(repo.root, folder), { withFileTypes: true })) {
        const path = folder ? folder + '/' + entry.name : entry.name
        if (entry.isSymbolicLink()) skipped.push([path, 'link'])
        else if (entry.isDirectory()) { if (!['.git', 'node_modules', '.venv'].includes(entry.name)) walk(path) }
        else if (entry.isFile()) files.push(path)
      }
    }
    walk('')
  }
  const visible = path => !path.startsWith('.agent/.local/')
  return { files: [...new Set(files)].filter(visible).sort(), skipped: skipped.filter(([path]) => visible(path)) }
}

const escape = text => text.replace(/[.*+?^${}()|[\]\\/-]/g, '\\$&')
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
function matchLines(lines, spec, regex) {
  if (!spec.regex && !spec.word && !spec.ignoreCase) return lines.flatMap((line, i) => line.includes(spec.find) ? [i] : [])
  Object.assign(context, { lines, source: regex.source, flags: regex.flags })
  return [...script.runInContext(context, { timeout: PER_FILE })]
}

function shorten(line, spec, regex) {
  const text = line.trim()
  if (text.length <= 300) return text
  let at = spec.find ? text.indexOf(spec.find) : -1
  if (at < 0) at = 0
  return (at > 100 ? '…' : '') + text.slice(Math.max(0, at - 100), at + 200) + '…'
}

export function search(repo, spec, known = []) {
  need((spec.find === undefined) !== (spec.regex === undefined), 'give either "find" or "regex"')
  const regex = buildRegex(spec)
  need(!regex.test(''), 'the pattern matches an empty line')
  const listing = listFiles(repo)
  const include = (spec.in ?? []).map(toMatcher), exclude = (spec.not ?? []).map(toMatcher)
  include.forEach((matches, i) => {
    if (listing.files.some(matches)) return
    const wanted = spec.in[i].toLowerCase()
    const near = listing.files.find(path => path.toLowerCase().startsWith(wanted.replace(/[*?{].*$/, '')) && wanted.replace(/[*?{].*$/, ''))
    need(false, `in[${i}] matches no file: ${spec.in[i]}` + (near ? `. Upper and lower case matter, e.g. ${near}` : ''))
  })
  const chosen = path => (!include.length || include.some(m => m(path))) && !exclude.some(m => m(path))
  const skipped = {}
  const skip = (path, reason) => { (skipped[reason] ??= []).push(path) }
  for (const [path, reason] of listing.skipped) if (chosen(path)) skip(path, reason)

  const ascii = /^[\x20-\x7e]*$/.test(spec.find ?? spec.regex)
  const quick = spec.find && ascii && !spec.ignoreCase ? Buffer.from(spec.find) : null
  const linked = new Map()
  const behindLink = dir => {
    if (dir === '.') return false
    if (!linked.has(dir)) linked.set(dir, lstatSync(join(repo.root, dir)).isSymbolicLink() || behindLink(dirname(dir)))
    return linked.get(dir)
  }
  const hits = []
  const started = Date.now()
  let files = 0, assets = 0, total = 0
  for (const path of listing.files) {
    if (!chosen(path)) continue
    if (isAsset(path)) { assets++; continue }
    if (isSecretFile(path)) { skip(path, 'secret'); continue }
    const full = join(repo.root, path)
    const info = lstatSync(full, { throwIfNoEntry: false })
    if (!info) continue
    if (!info.isFile() || behindLink(dirname(path))) { skip(path, 'link'); continue }
    if (info.size > LIMITS.fileBytes) { skip(path, 'too-large'); continue }
    if (Date.now() - started > BUDGET) { skip(path, 'timeout'); continue }
    const bytes = readFileSync(full)
    const wide = (bytes[0] === 0xff && bytes[1] === 0xfe) || (bytes[0] === 0xfe && bytes[1] === 0xff)
    if (quick && !wide && !bytes.includes(quick)) {
      if (bytes.subarray(0, 8192).includes(0)) skip(path, 'binary')
      else files++
      continue
    }
    let content
    try { content = contentOf(path, bytes) } catch (error) {
      if (!(error instanceof InputError)) throw error
      // ASCII words can still be found in an unknown single-byte encoding.
      if (bytes.subarray(0, 8192).includes(0)) { skip(path, 'binary'); continue }
      if (!ascii) { skip(path, 'unreadable'); continue }
      content = { text: unify(bytes.toString('latin1')) }
    }
    const lines = content.text.split('\n')
    let found
    try { found = matchLines(lines, spec, regex) } catch (error) {
      if (error.code !== 'ERR_SCRIPT_EXECUTION_TIMEOUT') throw error
      skip(path, 'timeout')
      continue
    }
    files++
    if (!found.length) continue
    total += found.length
    if (total > MAX_HITS) continue
    const shown = mask(content.text, { path, known }).text.split('\n')
    const seen = new Map()
    const wanted = new Set(found)
    lines.forEach((line, i) => {
      const key = line.trim()
      const nth = seen.get(key) ?? 0
      seen.set(key, nth + 1)
      if (wanted.has(i)) hits.push({ path, line: i + 1, nth, text: shorten(shown[i], spec) })
    })
  }
  return { files, assets, total, hits: total > MAX_HITS ? [] : hits, skipped }
}

// Excluding a path with "not" is the way to accept that it stays unread.
export const unread = scan => Object.entries(scan.skipped ?? {}).filter(([reason]) => reason !== 'secret').flatMap(([, paths]) => paths)

const keyOf = hit => [hit.repo ?? '', hit.path, hit.nth, hit.text].join('\0')

// A line that moved keeps its verdict. A new line starts unsorted.
export function mergeHits(all, q, id, repoName, found) {
  const previous = new Map()
  for (const hit of all) {
    if (hit.q !== q) continue
    hit.by = hit.by.filter(name => name !== id)
    if ((hit.repo ?? '') === (repoName ?? '')) previous.set(keyOf(hit), hit)
  }
  let added = 0
  for (const item of found) {
    const hit = { q, ...(repoName && { repo: repoName }), ...item, by: [id], as: null }
    const old = previous.get(keyOf(hit))
    if (old) { old.line = item.line; old.by.push(id) } else { all.push(hit); added++ }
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
