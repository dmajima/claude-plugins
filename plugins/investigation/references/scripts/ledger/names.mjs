// Words that would tell an outsider which project is being investigated. The lists cannot be complete.
const TICKET = /\b[A-Z][A-Z0-9_]+-\d+\b/g
// Machines, private addresses, shared folders and mail addresses.
const PLACE = /\b(?:[\w-]+\.)+(?:local|localdomain|internal|intranet|corp|lan)\b|\b(?:10|127)(?:\.\d{1,3}){3}\b|\b192\.168(?:\.\d{1,3}){2}\b|\b172\.(?:1[6-9]|2\d|3[01])(?:\.\d{1,3}){2}\b|\\\\[\w.-]+\\[\w$.-]+|\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b/gi
// Names such as OrderService, get_price or FREE_LIMIT, not ordinary words.
const IDENTIFIER = /\b(?:[a-z]+[A-Z]\w*|[A-Z][a-z0-9]+[A-Z]\w*|\w+_\w+)\b/g

// Certainly private: people, owners, folders, places in the repository, commits and tickets.
export function privateWords(ledger, hits, repos) {
  const words = new Set()
  for (const repo of repos.values()) for (const name of [...repo.privateNames(), ...repo.authors()]) words.add(name)
  for (const item of [...ledger.evidence, ...hits]) if (item.path?.includes('/')) words.add(item.path)
  for (const item of ledger.evidence) if (item.commit) words.add(item.commit.slice(0, 7))
  for (const [ticket] of `${ledger.origin} ${ledger.request}`.matchAll(TICKET)) words.add(ticket)
  // A name that belongs to an official place is public.
  const open = ledger.questions.flatMap(q => [...(q.official ?? []), ...(q.matrix?.options ?? []).flatMap(o => o.official ?? [])]).join(' ').toLowerCase()
  return [...words].filter(word => !open.split(/[^\w-]+/).includes(word.toLowerCase()))
}

// Perhaps private: file names and identifiers may also be names of a public library.
export function ownWords(ledger, hits) {
  const words = new Set([...ledger.evidence, ...hits].filter(item => item.path).map(item => item.path.split('/').at(-1)))
  for (const item of ledger.evidence) for (const [name] of (item.excerpt ?? '').matchAll(IDENTIFIER)) if (name.length >= 5) words.add(name)
  return [...words]
}

export function wordsIn(text, words) {
  const low = text.toLowerCase()
  const escape = word => word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  return words.filter(word => low.includes(word.toLowerCase()) && new RegExp(`(?<!\\w)${escape(word)}(?!\\w)`, 'i').test(text))
}
export const placesIn = text => [...new Set(text.match(PLACE) ?? [])]
