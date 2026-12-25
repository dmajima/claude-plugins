// A value can turn out to be a secret after it was recorded: a later quotation hides it, or the settings name it by now. Then it is taken out of the ledger as well.
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join } from 'node:path'
import { decode } from './files.mjs'
import { isWhole } from './hits.mjs'
import { pinOf } from './level.mjs'
import { cover, HIDDEN } from './mask.mjs'
import { isComparable, squeeze } from './outline.mjs'

// Names, versions and seals are no text, and a word that the user has declared public may be shown.
const NO_TEXT = new Set(['id', 'q', 'path', 'named', 'commit', 'seen', 'repo', 'digest', 'seals', 'seal', 'veil', 'scope', 'home', 'unit', 'near', 'rest', 'whole', 'file', 'code', 'mark', 'targets', 'public'])
// The end of a long line may cut a value in two. Four signs of it are enough to be hidden as well.
function edgesOf(text, values) {
  const found = [], head = text.startsWith('…') ? 1 : 0, tail = text.endsWith('…') ? text.length - 1 : text.length
  for (const value of values) for (let size = value.length - 1; size >= 4; size--) {
    if (head && text.startsWith(value.slice(-size), head)) found.push([head, head + size])
    if (tail < text.length && text.slice(head, tail).endsWith(value.slice(0, size))) found.push([tail - size, tail])
  }
  return found
}

// `places` tells where a text holds such a value, and `values` are the values themselves. Returns the numbers of the entries that held one.
export function amend({ ledger, hits, memory }, places, values = []) {
  const found = new Set(), inText = (text, isCut) => [...places(text), ...(isCut ? edgesOf(text, values) : [])]
  const lists = ['questions', 'claims', 'evidence', 'gaps', 'next', 'briefs', 'reviews'], holds = (value, key) => !NO_TEXT.has(key) && (typeof value === 'string' ? places(value).length > 0 : Boolean(value) && typeof value === 'object' && Object.entries(value).some(([name, item]) => holds(item, Array.isArray(value) ? key : name)))
  const isLong = hit => Boolean(hit.mark), isTouched = lists.some(list => holds(ledger[list], list)) || ['title', 'request', 'origin'].some(field => holds(ledger[field], field)) || ledger.scans.some(scan => holds(scan.find ?? scan.regex, 'find')) || hits.some(hit => [hit.text, hit.label, hit.reason].some(text => text && inText(text, isLong(hit)).length))
  if (!isTouched) return []
  // Whoever approved a claim has seen the same words. That a part of them is hidden from now on does not end the approval.
  const claimOf = key => ledger.claims.find(claim => claim.id === key), approved = ledger.briefs.flatMap(brief => Object.entries(brief.targets ?? {}).filter(([key, pin]) => claimOf(key) && pinOf(claimOf(key), ledger, hits) === pin).map(([key]) => [brief, key]))
  // What was shown in full until now gets a seal, because the words alone no longer tell whether it is the same.
  for (const e of ledger.evidence) if (e.kind === 'file' && !e.cut && !e.seals?.lines && (!e.excerpt.includes(HIDDEN) || isComparable(e.unit, e.unit)) && places(e.excerpt).length) e.seals = { ...e.seals, lines: memory.seal(squeeze(e.excerpt)), ...(e.copies === 1 && { only: true }) }
  for (const hit of hits) if (isWhole(hit) && places(hit.text).length) hit.seal = memory.seal(hit.text)
  const hide = (value, id, key, isCut) => {
    if (NO_TEXT.has(key)) return value
    if (typeof value === 'string') { const ranges = inText(value, isCut); if (ranges.length) found.add(id); return ranges.length ? cover(value, ranges) : value }
    if (value && typeof value === 'object') for (const [name, item] of Object.entries(value)) { const next = hide(item, value.id ?? id, Array.isArray(value) ? key : name, value.cut); if (next !== item) value[name] = next }
    return value
  }
  for (const list of lists) hide(ledger[list], list, list)
  for (const field of ['title', 'request', 'origin']) ledger[field] = hide(ledger[field], field, field)
  for (const hit of hits) for (const field of ['text', 'label', 'reason']) if (hit[field]) hit[field] = hide(hit[field], hit.by[0], field, isLong(hit))
  // These words are what the search looks for. Without them it cannot be run again.
  for (const scan of ledger.scans) for (const field of ['find', 'regex']) if (scan[field] && places(scan[field]).length) { scan[field] = cover(scan[field], places(scan[field])); scan.lost = true; found.add(scan.id) }
  for (const [brief, key] of approved) brief.targets[key] = pinOf(claimOf(key), ledger, hits)
  return [...found]
}

// The files of a task that were written before and still show such a value. What somebody handed over is not looked at, and neither is a copy of a repository.
export function leftIn(dir, places) {
  const aside = [join(dir, 'inputs'), join(dir, 'workspace', 'repos')], walk = folder => readdirSync(folder, { withFileTypes: true }).flatMap(entry => { const path = join(folder, entry.name); return entry.isDirectory() ? aside.includes(path) ? [] : walk(path) : entry.isFile() ? [path] : [] })
  return walk(dir).filter(path => { try { return statSync(path).size <= 2e6 && places(decode(readFileSync(path))?.text ?? '').length > 0 } catch { return false } }).map(path => path.slice(dir.length + 1).replaceAll('\\', '/'))
}
