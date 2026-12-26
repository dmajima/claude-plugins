// Search every readable file and keep every hit. Ordinary search tools miss Shift_JIS text silently.
import { existsSync, lstatSync, readdirSync, readFileSync } from 'node:fs'
import { dirname, isAbsolute, join, relative, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import vm from 'node:vm'
import { commentsIn } from './comments.mjs'
import { anyText, CLOSED, contentOf, digest, hideValues, InputError, isAsset, isEnvFile, isOffice, isSecretFile, LIMITS, linkFinder, locate, need, readFile, unify } from './files.mjs'
import { commonIn, cutOut, spansOf, valuesIn, veilRows } from './mask.mjs'
import { fileOf, homeOf, isVeiled, scopeOf } from './outline.mjs'
import { secretsOf } from './place.mjs'
import { isWords } from './secrets.mjs'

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
const GENERATED = /(?:^|\/)(?:node_modules|bower_components|vendor|packages|bin|obj|out|dist|build|target|coverage|testresults|test-results|playwright-report|allure-results|logs?|te?mp|cache|__pycache__|[^/]+\.egg-info|\.(?!env)[\w-]+)\/|(?:^|\/)(?:\.ds_store|thumbs\.db|desktop\.ini|\.coverage|lcov\.info)$|\.(?:log|tmp|cache|pyc|user|suo|swp|bak|pid|tsbuildinfo|map|trx)$/i
// Folders where people keep keys. Nobody is to be sent there to have a look.
const CLOSET = /(?:^|\/)(?:secrets?|credentials?|certs?|private|\.ssh|\.gnupg|\.aws|\.kube)\/$/i

// The skills may be bundled with the project that they investigate, once for each host. Their own examples must not turn up among its lines. What else lies in the same folders belongs to the project.
const HOME = resolve(dirname(fileURLToPath(import.meta.url)), '../..')
// The names are written out, because the folders are not enough to tell: a bundle shares them with whatever the project keeps there. A test compares the names with the files, so nobody can forget a new one.
const NAMES = {
  references: 'confidence.md handoff.md host.md ledger.md LICENSE recheck.md report.md roles.md safety.md workflow.md',
  'references/sources': 'CLAUDE.md code.md history.md logs-and-data.md people-and-tickets.md remote.md running.md screen.md web.md',
  'references/templates': 'cause.json CLAUDE.md evidence.json impact.json review.json',
  'references/types': 'cause.md CLAUDE.md compare.md explain.md impact.md',
  agents: 'claim-refuter.md rival-analyst.md source-researcher.md',
  scripts: 'fetch.mjs ledger.mjs',
  'scripts/ledger': 'amend.mjs brief.mjs capture.mjs cells.mjs change.mjs commands.mjs comments.mjs copies.mjs diff.mjs fields.mjs files.mjs git.mjs heirs.mjs history.mjs hits.mjs kinds.mjs level.mjs links.mjs mask.mjs memory.mjs names.mjs notes.mjs outline.mjs place.mjs recheck.mjs report.mjs scan.mjs secrets.mjs spans.mjs store.mjs tables.mjs veil.mjs words.mjs'
}
const OURS = new Set(Object.entries(NAMES).flatMap(([folder, names]) => names.split(' ').map(name => `${folder}/${name}`)))
// Nobody else puts anything into these.
const OWN = /^(?:skills\/(?:orchestrator-investigation|recheck-findings)|scripts\/_shared\/work)\//
// Where the bundle of an older version was not taken away, its scripts lie one level deeper and with their index, and the hosts have a folder.
const OLD = /^references\/(?:hosts\/(?:CLAUDE|claude-code|codex)|scripts\/CLAUDE)\.md$/
const isOwn = path => OURS.has(path.replace(/^references\/(?=scripts\/)/, '')) || OWN.test(path) || OLD.test(path)
function ownIn(root) {
  const inner = relative(root, HOME).replaceAll('\\', '/'), isInner = inner && !isAbsolute(inner) && !inner.startsWith('..')
  const homes = [...new Set([...(isInner ? [inner] : []), ...['.claude', '.agents'].filter(name => ['scripts', 'references/scripts'].some(folder => existsSync(join(root, name, folder, 'ledger/commands.mjs'))))])]
  // Where only the parts were copied, these names belong to the project.
  const isWhole = isInner && ['.claude-plugin/plugin.json', 'plugin.json'].some(name => existsSync(join(HOME, name)))
  return path => homes.some(home => path.startsWith(home + '/') && (isOwn(path.slice(home.length + 1)) || (isWhole && home === inner && /^(?:references\/(?:CLAUDE|README)|scripts\/CLAUDE)\.md$/.test(path.slice(home.length + 1)))))
}


// The files do not change while one command runs.
const listings = new WeakMap()
export function listFiles(repo) {
  if (!listings.has(repo)) listings.set(repo, readListing(repo))
  return listings.get(repo)
}
function readListing(repo) {
  const files = [], skipped = []
  if (repo.git) {
    // A conflicting file is listed once per side. "S" marks files that a sparse checkout left out.
    const tracked = repo.list('ls-files', '-z', '-t', '-s')
    for (const entry of tracked.names) {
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
      // Nobody is to open an environment file, so the search looks into it, wherever Git leaves it out.
      if (isEnvFile(path)) files.push(path)
      else if (!isAsset(path) && !inner.has(path)) skipped.push([path.replace(/\/$/, ''), isSecretFile(path) || CLOSET.test(path) ? 'secret' : GENERATED.test(path) ? 'generated' : 'ignored'])
    }
    for (const line of untracked.warnings) skipped.push([/'([^']+)'/.exec(line)?.[1].replace(/\/$/, '') ?? '.', 'closed'])
    // An index that Git cannot read to its end gives a short list and no failure. Nobody knows which files are missing.
    if (tracked.warnings.some(line => line.startsWith('error:'))) skipped.push(['.', 'closed'])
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
        else if (entry.isDirectory()) { if (['node_modules', '.venv'].includes(entry.name)) skipped.push([path, 'generated']); else if (entry.name !== '.git') walk(path) }
        else if (entry.isFile()) files.push(path)
      }
    }
    walk('')
  }
  // Where upper and lower case are the same, only one of two such files can lie on the disk. Its words would be read twice, and those of the other never.
  const all = new Set(files), onDisk = path => { try { return locate(repo.root, path).path === path } catch { return true } }
  for (const rows of Map.groupBy(all, path => path.toLowerCase()).values()) if (rows.length > 1) for (const path of rows) if (!onDisk(path)) { all.delete(path); skipped.push([path, 'twin']) }
  // The folder that was copied holds these, and the copy does not.
  for (const path of repo.left ?? []) skipped.push([path, isSecretFile(path) || CLOSET.test(path + '/') ? 'secret' : 'uncommitted'])
  const own = ownIn(repo.root)
  for (const path of all) if (own(path)) { all.delete(path); skipped.push([path, 'own']) }
  const visible = path => !/^\.agent(?:\/\.local(?:\/|$)|$)/.test(path)
  return { files: [...all].filter(visible).sort(), skipped: skipped.filter(([path]) => visible(path)) }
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

// The lines of one file, known by its text alone, in which a search finds its words.
export function linesWith(spec, lines) {
  try { return matchLines(lines, { spec, regex: buildRegex(spec) }).map(i => i + 1) } catch (error) {
    if (error.code !== 'ERR_SCRIPT_EXECUTION_TIMEOUT') throw error
    throw new InputError('the expression takes too long in this file')
  }
}

function shorten(line, spec) {
  const text = line.trim()
  if (text.length <= 300) return text
  const at = Math.max(0, spec.find ? text.indexOf(spec.find) : 0)
  return cutOut(text, Math.max(0, at - 100), at + 200)
}

// Check one request before any file is read. A search that is run `again` may find that its folder is gone.
export function prepare(spec, listing, { again = false } = {}) {
  need(!spec.lost, 'its words held a value that is hidden by now, so they are gone. Search for the name of its key under a new ID')
  need((spec.find === undefined) !== (spec.regex === undefined), 'give either "find" or "regex"')
  need(!/[\r\n]/.test(spec.find ?? spec.regex), 'the search looks at one line at a time, so the words must not contain a line break')
  need(!spec.word || !spec.find || /^[\x20-\x7e]*$/.test(spec.find), '"word" needs spaces or signs around a name. Leave it out for Japanese words')
  const regex = buildRegex(spec)
  need(!regex.test(''), 'the pattern matches an empty line')
  const include = (spec.in ?? []).map(toMatcher), exclude = (spec.not ?? []).map(toMatcher)
  include.forEach((matches, i) => {
    if (again || listing.files.some(matches)) return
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
// Words are looked for in the untouched text, and only the masked line is kept. A name that stands in no file but the settings must not seem unused.
// Each hit also carries the untouched line, for comparison in memory only.
export function runAll(repo, jobs, listing, known = []) {
  const results = jobs.map(() => ({ files: 0, assets: 0, office: 0, total: 0, hits: [], skipped: {} }))
  const skip = (list, path, reason) => { for (const i of list) (results[i].skipped[reason] ??= []).push(path) }
  const asking = (path, names) => jobs.flatMap((job, i) => job.chosen(path, names) ? [i] : [])
  for (const [path, reason] of listing.skipped) skip(asking(path, [path, path + '/']), path, reason)

  const behindLink = linkFinder(repo.root), started = Date.now()
  for (const path of listing.files) {
    let left = asking(path)
    if (!left.length) continue
    if (isAsset(path) || isOffice(path)) { for (const i of left) results[i][isOffice(path) ? 'office' : 'assets']++; continue }
    if (isSecretFile(path)) { skip(left, path, 'secret'); continue }
    const full = join(repo.root, path)
    let bytes
    try {
      const info = lstatSync(full, { throwIfNoEntry: false })
      if (!info || info.isDirectory()) continue
      if (!info.isFile() || behindLink(dirname(path))) { skip(left, path, 'link'); continue }
      if (info.size > LIMITS.fileBytes) { skip(left, path, 'too-large'); continue }
      if (Date.now() - started > BUDGET) { skip(left, path, 'timeout'); continue }
      bytes = readFileSync(full)
    } catch (error) {
      // It went away after it was listed.
      if (error.code === 'ENOENT') continue
      if (!CLOSED.has(error.code)) throw error
      skip(left, path, 'closed')
      continue
    }
    // The content is on another server, and only a note about it lies here.
    if (bytes.length < 1024 && bytes.subarray(0, 43).toString('latin1') === 'version https://git-lfs.github.com/spec/v1\n') { skip(left, path, 'pointer'); continue }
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
    let texts
    try {
      const content = contentOf(path, bytes)
      texts = [content.whole, content.other].filter(text => text !== undefined)
      // Search what can be read, and say that a word may hide in the damaged part.
      if (content.lossy) skip(left, path, 'damaged')
    } catch (error) {
      if (!(error instanceof InputError)) throw error
      if (binary) { skip(left, path, 'binary'); continue }
      // ASCII words can still be found in an unknown single-byte encoding.
      skip(left.filter(i => !jobs[i].ascii), path, 'unreadable')
      left = left.filter(i => jobs[i].ascii)
      texts = [unify(anyText(bytes))]
    }
    const pages = texts.map(text => pageOf(path, text, known))
    for (const i of left) {
      const result = results[i]
      let found, page
      // Two encodings may fit. The one in which the words turn up is the right one.
      try { for (page of pages) { found = matchLines(page.lines, jobs[i]); if (found.length) break } } catch (error) {
        if (error.code !== 'ERR_SCRIPT_EXECUTION_TIMEOUT') throw error
        skip([i], path, 'timeout')
        continue
      }
      result.files++
      result.total += found.length
      if (!found.length || result.total > MAX_HITS) continue
      const { lines, shown, ranges, copies, silent, whole, rest, veil } = page.details()
      for (const n of found) {
        const text = shorten(shown[n], jobs[i].spec)
        // The search words must not say what is hidden beside them. An ordinary word may be searched for, although it may be somebody's password as well.
        const behind = () => (isEnvFile(path) ? spansOf(lines[n], { path: 'a.txt', tied: true }) : page.tied()[n].map(range => lines[n].slice(...range))).filter(value => !isWords(value, 1))
        if (shown[n] !== lines[n] && [...valuesIn(path, lines[n], ranges[n], page.tied()[n]).keys(), ...behind()].some(value => !page.common().has(value) && spells(jobs[i].spec, value, page.common()))) result.secret ??= `${path}:${n + 1}`
        // Two searches cut a long line differently. The mark says that it is the same line.
        const hit = { path, line: n + 1, nth: copies[n], text, ...(text !== shown[n].trim() && { mark: digest(shown[n].trim()).slice(0, 12) }), scope: scopeOf(lines, n + 1, path), home: homeOf(lines, n + 1, path), file: whole, code: rest, ...(silent.has(n) && { comment: true }), ...(text !== lines[n].trim() && known.memory && { seal: known.memory.seal(lines[n].trim()) }), ...(veil && { veil }) }
        // No copy of the hit and no file gets these: the line with everything in it, and what has to be remembered of it.
        Object.defineProperties(hit, { raw: { value: lines[n].trim() }, learn: { value: () => { if (shown[n] !== lines[n]) known.memory?.learn(path, lines[n], ranges[n], page.tied()[n], () => page.common()) } } })
        result.hits.push(hit)
      }
    }
  }
  return results.map(result => result.total > MAX_HITS ? { ...result, hits: [] } : result)
}

// A file as it was in a commit, and as it is now. The ledger holds no secret, so only this tells whether one of them changed.
export function versions(repo, commit, path, today = path) {
  if (!repo.git || !commit || !repo.hasCommit(commit)) return {}
  const read = bytes => bytes ? unify(anyText(bytes)) : undefined
  try { return { then: read(repo.blob(commit, path)), now: read(readFile(locate(repo.root, today).full, LIMITS.fileBytes)) } } catch (error) { if (error instanceof InputError) return {}; throw error }
}
export const isUntouched = (repo, commit, path, today) => { const { then, now } = versions(repo, commit, path, today); return then !== undefined && then === now }

// What a hit needs beside its line is worked out once per file, and only for files with a hit.
function pageOf(path, text, known) {
  const lines = text.split('\n')
  const hide = tied => { const { shown, ranges } = veilRows(isEnvFile(path) ? hideValues(text) : text, { path, known, tied }); return { shown, ranges } }
  let details, tied, common
  return {
    lines,
    details: () => details ??= { lines, ...hide(false), copies: countCopies(lines), silent: commentsIn(path, lines), ...fileOf(lines, path), veil: known.memory && isVeiled(lines, path) ? known.memory.seal(secretsOf(path, text)) : undefined },
    tied: () => tied ??= hide(true).ranges, common() { return common ??= commonIn(lines, this.details().ranges) }
  }
}

// Words that hold most of a hidden value give it away. The ledger must not keep them as a search. One ordinary word gives little away, and people look for it: "admin" in "admin1234".
function spells({ find, regex }, value, common) {
  const hidden = value.toLowerCase(), words = find !== undefined ? [find.trim()] : regex.replace(/\\([^\w\s])/g, '$1').split(/[\\^$.*+?()[\]{}|\s]+/)
  return words.filter(word => !common.has(word)).map(word => word.toLowerCase()).some(word => word.includes(hidden) || (word.length >= 4 && word.length * 2 >= hidden.length && hidden.includes(word) && !(/^[a-z]+$/.test(word) && isWords(word))))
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
export const unread = scan => Object.entries(scan.skipped ?? {}).filter(([reason]) => !['secret', 'generated', 'own'].includes(reason)).flatMap(([, paths]) => paths)
// Settings with secrets may still use the name that is looked for. A bare key cannot.
export const sealed = scan => (scan.skipped?.secret ?? []).filter(path => !/\.(?:pem|key|p12|pfx|jks|keystore|ppk|kdbx)$|(?:^|\/)id_\w+$/i.test(path))
