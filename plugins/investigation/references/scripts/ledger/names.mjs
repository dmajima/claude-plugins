// Words that would tell an outsider which project is being investigated. No list of them is complete,
// so a text that leaves stops at the certain ones and shows the doubtful ones to a person.
import { hostOf, isOfficial } from './kinds.mjs'

const TICKET = /\b[A-Z][A-Z0-9_]+-\d+\b/g, NUMBER = /(?<![\w&/#])#\d{2,6}\b/g
// Standards and products look like tickets: UTF-8, SHA-256, ISO-8601, GPT-4.
const STANDARD = /^(?:UTF|UCS|ISO|IEC|IEEE|JIS|RFC|CVE|CWE|CVSS|SHA|MD|AES|RSA|DES|TLS|SSL|HTTP|HTML|CSS|ECMA|ES|IE|WCAG|PEP|JSR|KB|CP|EUC|IPV|FIPS|NIST|ANSI|PCI|SOC|PDF|USB|WIN|MP|GPT|COVID)-/
// Machines, private addresses, shared folders and mail addresses.
const PLACE = /\b(?:[\w-]+\.)+(?:local|localdomain|internal|intranet|corp|lan)\b|\b(?:10|127)(?:\.\d{1,3}){3}\b|\b192\.168(?:\.\d{1,3}){2}\b|\b172\.(?:1[6-9]|2\d|3[01])(?:\.\d{1,3}){2}\b|\\\\[\w.-]+\\[\w$.-]+|\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b/gi
// The same on every machine, or no address at all but a version such as 10.1.0.0.
const NOWHERE = /^127\.|\.0\.0$|^(?:host|gateway)\.docker\.internal$|^(?:kubernetes\.default\.svc\.)?cluster\.local$|@example\.(?:com|org|net)$/i
const HOST = /\b(?:[\w-]+\.)+(?:com|net|org|jp|io|dev|app|cloud|info|biz|co|ai)\b/gi
// Names such as OrderService, get_price or FREE_LIMIT, not ordinary words.
const IDENTIFIER = /\b(?:[a-z]+[A-Z]\w*|[A-Z][a-z0-9]+[A-Z]\w*|\w+_\w+)\b/g
const HASH = /(?<![\w-])[0-9a-f]{7,40}(?![\w-])/gi
const PATHS = [/[\w.@-]+(?:[\\/][\w.@-]+)+/g, /[\p{L}\p{N}_.@-]+(?:[\\/][\p{L}\p{N}_.@-]+)+/gu]
const CODE_FILE = /[\w.-]+[\\/][\w.\\/-]+\.\w{1,6}\b|\b[\w-]+\.(?:cs|vb|fs|js|mjs|cjs|ts|tsx|jsx|vue|svelte|py|rb|php|java|kt|go|rs|swift|c|cc|cpp|h|hpp|sql|cshtml|vbhtml|razor|as[cphm]x|asax|liquid|config|json|ya?ml|xml|toml|ini|env|properties|resx|csproj|vbproj|sln|sh|ps1|bat)\b/gi
const PRODUCT = /^(?:node|deno|bun|vue|next|nuxt|react|express|angular|ember|backbone|three|d3|chart|moment|day)\.js$/i
const URL_LIKE = /(?:https?:\/\/)?(?:[\w-]+\.)+[a-z]{2,}(?:\/[^\s)<>\]]*)?/gi
// A path of nothing but such words is found in many projects: config/database.yml, src/index.ts.
const USUAL = new Set(('app apps api assets bin build client config controllers database db dev docs environment index init lib libs main middleware migrations models package pages ' +
  'public routes schema scripts server settings setup spec src static styles templates test tests tsconfig views web www _app _document readme license').split(' '))
const isUsual = path => path.toLowerCase().split(/[\\/]/).every(part => USUAL.has(part.replace(/\..*$/, '')))
// Names that say nothing about a project.
const MACHINE = /\[bot\]$|^(?:git(?:hub|lab)(?:[ -]actions)?|dependabot|renovate|root|admin(?:istrator)?|developer|dev|user|test|build|jenkins|system|unknown|ci)$/i

const foreign = name => /[^\x00-\x7f]/.test(name)
const unique = list => [...new Set(list ?? [])]

function privateWords(ledger, hits, repos) {
  const sure = new Set(), short = new Set()
  for (const repo of repos.values()) {
    // A short Latin name such as "csv" is also an ordinary word. Two Japanese characters are already a name.
    for (const name of repo.privateNames()) (name.length >= (foreign(name) ? 2 : 4) ? sure : short).add(name)
    for (const name of repo.authors().filter(name => !MACHINE.test(name))) {
      const parts = name.split(/\s+/)
      // "Will" is also a word, and a family name alone may belong to somebody else.
      if (foreign(name) || parts.length > 1 || name.length >= 5) sure.add(name)
      for (const part of parts) if (part.length >= (foreign(part) ? 2 : 4)) (foreign(part) ? sure : short).add(part)
      if (/^\p{Script=Han}{3,5}$/u.test(name)) short.add(name.slice(0, 2))
    }
  }
  for (const item of [...ledger.evidence, ...hits]) if (item.path?.includes('/')) sure.add(item.path)
  for (const [ticket] of `${ledger.origin} ${ledger.request}`.matchAll(TICKET)) if (!STANDARD.test(ticket)) sure.add(ticket)
  // A name that belongs to an official place is public.
  const open = new Set(ledger.questions.flatMap(q => [...(q.official ?? []), ...(q.matrix?.options ?? []).flatMap(o => o.official ?? [])]).join(' ').toLowerCase().split(/[^\w-]+/))
  return [sure, short].map(words => [...words].filter(word => !open.has(word.toLowerCase())))
}

// File names and identifiers of the project. They may also be names of a public library. A class is mostly called like its file.
function ownWords(ledger, hits, repos) {
  const words = new Set([...ledger.evidence, ...hits].filter(item => item.path).map(item => item.path.split('/').at(-1)))
  for (const repo of repos) for (const path of repo.paths()) { const name = path.split('/').at(-1).replace(/\..*$/, ''); if (name.length >= 6 && name.match(IDENTIFIER)?.[0] === name) words.add(name) }
  for (const item of ledger.evidence) for (const [name] of (item.excerpt ?? '').matchAll(IDENTIFIER)) if (name.length >= 5) words.add(name)
  return [...words]
}

function wordsIn(text, words) {
  const low = text.toLowerCase()
  const escape = word => word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  return words.filter(word => low.includes(word.toLowerCase()) && new RegExp(`(?<!\\w)${escape(word)}(?!\\w)`, 'i').test(text))
}

// stop: must not leave. look: a person decides. `strict` is for readers outside the team, who need no name of the code.
export function namesIn(full, { ledger, hits }, repos, { strict = false } = {}) {
  // Only the declared place is public. Another owner on the same host is not.
  const text = full.replace(URL_LIKE, url => ledger.questions.some(q => isOfficial(/^https?:/i.test(url) ? url : 'https://' + url, q)) ? '' : url)
  const [sure, short] = privateWords(ledger, hits, repos), all = [...repos.values()]
  const own = wordsIn(text, ownWords(ledger, hits, all))
  // Pages that the ledger cites are public. Any other host may be one of ours.
  const cited = new Set(ledger.evidence.filter(e => e.url).map(e => hostOf(e.url))), hosts = unique(text.match(HOST)).filter(host => !cited.has(host.toLowerCase().replace(/^www\./, '')) && !/^example\.(?:com|org|net)$/i.test(host))
  const tickets = unique(text.match(TICKET)).filter(ticket => !STANDARD.test(ticket))
  const hashes = unique(text.match(HASH)).slice(0, 50).filter(hash => (strict && /\d/.test(hash) && /[a-f]/i.test(hash)) || all.some(repo => repo.hasCommit(hash)))
  // The address of a page may end in a path of the project. Two parts such as "docs/api" can be chance.
  const endings = path => [path, ...path.split(/[\\/]/).map((_, i, parts) => parts.slice(i + 1)).filter(rest => rest.length >= 3).map(rest => rest.join('/'))]
  const paths = unique(PATHS.flatMap(rule => text.match(rule) ?? [])).flatMap(path => endings(path).find(end => all.some(repo => repo.holds(end))) ?? [])
  const stop = [...wordsIn(text, sure), ...(text.match(PLACE) ?? []).filter(place => !NOWHERE.test(place)), ...hashes, ...paths.filter(path => !isUsual(path))]
  const look = [...wordsIn(text, short), ...tickets, ...(text.match(NUMBER) ?? []), ...own, ...hosts, ...paths.filter(isUsual)]
  if (strict) {
    stop.push(...own, ...tickets, ...(text.match(CODE_FILE) ?? []).filter(word => !PRODUCT.test(word)))
    look.push(...(text.match(IDENTIFIER) ?? []))
  }
  return { stop: unique(stop), look: unique(look).filter(word => !stop.includes(word)) }
}
