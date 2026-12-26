// The shape of the notes. Report every mistake with its place, before anything is applied.
import { decode, InputError, need } from './files.mjs'
import { KIND_NAMES } from './kinds.mjs'
import { readAddress } from './links.mjs'
import { hasSecret, HIDDEN, mask } from './mask.mjs'

const str = max => v => typeof v === 'string' && v.trim() && v.length <= max ? null : `must be text of 1 to ${max} characters`
const id = letters => v => typeof v === 'string' && new RegExp(`^[${letters}][1-9]\\d{0,3}$`).test(v) ? null : `must be an ID such as ${letters[0]}1`
const one = (...names) => v => names.includes(v) ? null : 'must be one of: ' + names.join(', ')
const flag = v => typeof v === 'boolean' ? null : 'must be true or false'
const day = v => typeof v === 'string' && /^\d{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])$/.test(v) ? null : 'must be a date such as 2026-01-31'
const range = v => typeof v === 'string' || Number.isInteger(v) || (Array.isArray(v) && v.length === 2 && v.every(Number.isInteger)) ? null : 'must look like "120-145"'
const host = v => typeof v === 'string' && /^(?:https?:\/\/)?[a-z0-9.-]+\.[a-z]{2,}(?:\/[\w./-]*)?$/i.test(v) ? null : 'must be a host such as example.com or github.com/owner'

const page = v => typeof v === 'string' && v.length <= 500 && readAddress(v)?.server && !readAddress(v).rest ? null : 'must be the address of the repository on its server, such as https://github.com/owner/name'

const source = {
  kind: one(...KIND_NAMES), fact: str(600), path: str(500), lines: range, expect: str(200), at: str(200),
  repo: str(20), encoding: str(20), commit: str(200), command: str(1000), where: str(500), approved: str(300), origin: str(300),
  url: str(1000), title: str(300), quote: str(1000), accessed: day, published: day, version: str(100), who: str(100), when: str(50)
}
export const CHOICES = { types: ['explain', 'cause', 'impact', 'compare'], roles: ['fact', 'cause', 'absent', 'complete', 'choice', 'documented'] }
const rules = {
  title: str(120), request: str(8000), origin: str(300), depth: one('standard', 'deep'), page,
  repos: [{ name: v => typeof v === 'string' && /^[a-z][a-z0-9-]{0,19}$/.test(v) ? null : 'must be a short lower-case name', root: str(500), page }],
  questions: [{ id: id('Q'), type: one(...CHOICES.types), text: str(500), checks: [{ id: id('K'), text: str(300), by: [id('CG')] }],
    answer: id('C'), assumed: [str(300)], plain: str(6000), diagram: str(6000), terms: [{ term: str(80), meaning: str(300) }], official: [host], public: [str(80)],
    matrix: { criteria: [{ id: id('X'), text: str(300), must: flag }], options: [{ id: id('O'), text: str(200), version: str(100), official: [host] }],
      cells: [{ c: id('X'), o: id('O'), text: str(500), by: [id('EC')], unknown: str(300) }], pick: id('O'), flips: [str(300)] } }],
  evidence: [{ id: id('E'), ...source }],
  scans: [{ id: id('S'), q: id('Q'), find: str(300), regex: str(500), ignoreCase: flag, word: flag, in: [str(300)], not: [str(300)], repo: str(20), replaces: id('S') }],
  sort: [{ q: id('Q'), match: str(300), text: str(300), as: one('in', 'out', 'unsure'), label: str(120), reason: str(300), repo: str(20), unsorted: flag }],
  claims: [{ id: id('C'), q: id('Q'), role: one(...CHOICES.roles), text: str(1500), supports: [id('ESC')],
    against: [id('E')], settled: [{ against: id('E'), by: [id('E')], why: str(500) }], rivals: [id('C')], depends: [str(300)],
    lower: { to: one('likely', 'guess'), why: str(300) }, check: str(500), replaces: id('C'), dropped: [str(500)] }],
  reviews: [{ brief: id('B'), target: id('C'), verdict: one('upheld', 'weakened', 'refuted', 'undecided'), tried: [str(500)], opened: [str(500)], counter: [{ evidence: id('E'), ...source }], note: str(2000) }],
  gaps: [{ id: id('G'), q: id('Q'), text: str(500), needs: str(500), effect: str(500), by: [id('C')] }],
  next: [{ text: str(500), to: str(60) }]
}
export const REQUIRED = { questions: ['type', 'text'], claims: ['q', 'text'], evidence: ['fact'], scans: ['q'], sort: ['q', 'match', 'as'], reviews: ['brief', 'target', 'verdict'],
  gaps: ['q', 'text', 'needs'], next: ['text'], repos: ['name'] }

// Every field name a user may write. The instructions must explain each of them.
const names = rule => typeof rule === 'function' ? [] : Array.isArray(rule) ? names(rule[0]) : Object.entries(rule).flatMap(([key, item]) => [key, ...names(item)])
export const FIELDS = [...new Set(names(rules))]

// Accept slips that cannot be misread: one value where a list belongs, and a list of one where a value belongs.
function tidy(rule, value) {
  if (typeof rule === 'function') return Array.isArray(value) && value.length === 1 ? value[0] : value
  if (Array.isArray(rule)) return value === undefined || value === null ? value : [value].flat().map(item => tidy(rule[0], item))
  if (!value || typeof value !== 'object' || Array.isArray(value)) return value
  return Object.fromEntries(Object.entries(value).map(([key, item]) => [key, Object.hasOwn(rule, key) ? tidy(rule[key], item) : item]))
}

function validate(rule, value, at, errors) {
  if (typeof rule === 'function') {
    const message = rule(value)
    if (message) errors.push(`${at}: ${message}`)
  } else if (Array.isArray(rule)) {
    if (!Array.isArray(value)) errors.push(`${at}: must be a list`)
    else value.forEach((item, i) => validate(rule[0], item, `${at}[${i}]`, errors))
  } else if (value === null || typeof value !== 'object' || Array.isArray(value)) errors.push(`${at}: must be an object`)
  else {
    for (const [key, item] of Object.entries(value)) {
      const name = at ? `${at}.${key}` : key
      if (Object.hasOwn(rule, key)) validate(rule[key], item, name, errors)
      else errors.push(`${name}: unknown field. Allowed: ${Object.keys(rule).join(', ')}`)
    }
  }
}

// Two items under one ID would overwrite each other without a word.
function findRepeats(notes, errors) {
  for (const [list, items] of Object.entries(notes)) {
    if (!Array.isArray(items)) continue
    const seen = new Set()
    items.forEach((item, i) => {
      if (!item?.id) return
      if (seen.has(item.id)) errors.push(`${list}[${i}].id: ${item.id} appears twice in these notes`)
      seen.add(item.id)
    })
  }
}

// A telephone number or an address that a log has hidden may still be the one that the user gives to everybody.
export const isContact = text => typeof text === 'string' && /^(?:[+(]?\d[\d ()-]{7,}|[^\s@]+@[\w-]+(?:\.[\w-]+)+)$/.test(text.trim())
// The places of what is known, without those of the words that these questions declare public
export const openTo = (questions, spans) => { const words = new Set((questions ?? []).flatMap(q => q?.public ?? []).filter(isContact)); return words.size ? text => spans(text).filter(range => !words.has(text.slice(...range))) : spans }
// The words of a request are kept as they came, with what is known hidden in them. Only what speaks of a secret by itself is refused there.
const isRequest = at => ['title', 'request', 'origin'].includes(at)
const cutAround = text => { const at = text.indexOf(HIDDEN); return `${at > 60 ? '…' : ''}${text.slice(Math.max(0, at - 60), at + 80)}…` }
export function findSecrets(value, at, known, errors) {
  if (typeof value === 'string') {
    if (hasSecret(value, isRequest(at) ? [] : known)) { const shown = mask(value, { notes: true, known }); errors.push(`${at}: looks like a secret value. Describe it without the value${shown === value || !shown.replace(/[*\s]/g, '') ? '' : `. It is what the stars stand for here: ${shown.length > 160 ? cutAround(shown) : shown}`}`) }
  } else if (value && typeof value === 'object') {
    for (const [key, item] of Object.entries(value)) findSecrets(item, Array.isArray(value) ? `${at}[${key}]` : at ? `${at}.${key}` : key, known, errors)
  }
}

export function parseNotes(bytes, known) {
  let notes
  // Windows shells may save the file as UTF-16 or Shift_JIS. The parser repeats a piece of its input, which may be a secret.
  const text = decode(bytes)?.text
  need(text !== undefined, 'notes are not valid JSON: the encoding is unknown. Save them as UTF-8')
  try { notes = JSON.parse(text) } catch (error) { throw new InputError('notes are not valid JSON: ' + error.message.replace(/, (?:\.\.\.)?"[\s\S]*"(?:\.\.\.)? is not/, ' is not')) }
  need(notes && typeof notes === 'object' && !Array.isArray(notes), 'notes must be one JSON object, such as { "evidence": [] }')
  const errors = []
  notes = tidy(rules, notes)
  validate(rules, notes, '', errors)
  if (!errors.length) findRepeats(notes, errors)
  findSecrets(notes, '', known.spans ? { spans: openTo(notes.questions, known.spans) } : known, errors)
  need(!errors.length, errors.join('\n'))
  return notes
}
