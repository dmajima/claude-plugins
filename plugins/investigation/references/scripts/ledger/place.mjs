// Find a quotation again, and tell whether it can still mean the same.
import { contentOf, decode, digest, InputError, natureOf, unify } from './files.mjs'
import { HIDDEN, mask, recall, recallPart } from './mask.mjs'

const squeeze = text => text.replace(/\s+/g, ' ').trim()
// Braces and blank lines say nothing about a place.
const letters = text => (text.match(/[\p{L}\p{N}]/gu) ?? []).length
export const isTelling = text => letters(text) >= 12

export function findBlock(lines, block) {
  const tests = block.map(recallPart), found = []
  for (let i = 0; i + tests.length <= lines.length; i++) if (tests.every((is, k) => is(lines[i + k]))) found.push(i + 1)
  return found
}
export const findLoosely = (lines, block) => findBlock(lines.map(squeeze), block.map(squeeze))

// What a line stands under, by indentation: the condition, the method, the parent key. In C# and C also the "#if" around it.
// The same words under another condition mean something else. Only a digest is kept, so nothing of these lines gets into the ledger.
const depth = line => line.replaceAll('\t', '    ').search(/\S/)
const aside = /^(?:#(?:region|endregion|pragma|\s|$)|\/\/|\/?\*|<!--|--|;)/
const gate = /^\s*#\s*(if|elif|else|endif)/, gated = new WeakMap()
export function scopeOf(lines, from, path) {
  if (!gated.has(lines)) gated.set(lines, /\.(?:cs|c|cc|cpp|h|hpp|m|swift)$/i.test(path) && lines.some(line => gate.test(line)))
  const above = []
  let level = depth(lines[from - 1] ?? ''), closed = 0
  for (let i = from - 2; i >= 0 && (level > 0 || gated.get(lines)); i--) {
    const [, word] = (gated.get(lines) && gate.exec(lines[i])) || []
    if (word) {
      // Blocks that were closed before this line do not hold it.
      if (word === 'endif') closed++
      else if (!closed) above.push(squeeze(lines[i]))
      else if (word === 'if') closed--
      continue
    }
    const at = depth(lines[i])
    if (at < 0 || at >= level || aside.test(lines[i].trim())) continue
    // A lone brace belongs to the line above it.
    level = letters(lines[i]) ? at : at + 1
    if (level === at) above.push(squeeze(lines[i]).replace(/[\s{(:]+$/, ''))
  }
  return above.length ? digest(mask(above.join('\n'), { path })).slice(0, 12) : ''
}
const firstWritten = (lines, [from, to]) => { for (let n = from; n < to; n++) if (lines[n - 1]?.trim()) return n; return to }

// All that is needed to find a quotation again. `shown` are the lines with their secrets hidden.
export const describe = (path, lines, shown, [from, to], excerpt) => ({ nature: natureOf(path, lines, from, to), scope: scopeOf(lines, firstWritten(lines, [from, to]), path),
  copies: findBlock(shown, excerpt.split('\n')).length, before: shown.slice(Math.max(0, from - 4), from - 1), after: shown.slice(to, to + 3) })

// Report "moved" only when the text is surely the one that was quoted. An equal line somewhere else must never hide
// that the original was changed, so every doubt ends in "changed" or "ambiguous".
export function place(lines, item) {
  const block = item.excerpt.split('\n'), last = lines.length - block.length + 1
  const [from] = item.lines
  // The next line says more about a place than the third one.
  const near = [...item.before.map((line, i) => [i - item.before.length, line, i - item.before.length + 4]), ...item.after.map((line, i) => [block.length + i, line, 3 - i])]
    .filter(([, line]) => line.trim()).map(([at, line, weight]) => ({ at, is: recall(line), weight: letters(line) >= 3 ? weight : 0 }))
  const total = near.reduce((sum, n) => sum + n.weight, 0)
  const matching = start => near.filter(n => start + n.at >= 1 && start + n.at <= lines.length && n.is(lines[start + n.at - 1]))
  const score = start => matching(start).reduce((sum, n) => sum + n.weight, 0)
  const at = (state, start) => ({ state, lines: [start, start + block.length - 1], beside: score(start) < total })

  const found = findBlock(lines, block), home = found.includes(from), mostly = start => score(start) * 2 > total
  if (home && (item.copies === 1 || mostly(from))) return at('same', from)
  const loose = findLoosely(lines, block)
  if (!found.length) return loose.length === 1 && block.some(line => line.trim()) ? at('spaces', loose[0]) : { state: 'changed' }

  // The place that looks most like the old one may hold other words now.
  const best = Math.max(...found.map(score))
  let other = 0, rival = 0
  if (total) for (let start = 1; start <= last; start++) if (!found.includes(start) && score(start) > other) { other = score(start); rival = start }
  if (other && other >= best) return loose.includes(rival) ? at('spaces', rival) : { state: 'changed' }
  if (home && found.length >= item.copies) return at('same', from)
  const doubt = { state: 'ambiguous', lines: found.slice(0, 5) }
  const top = found.filter(start => score(start) === best)
  if (top.length > 1) return doubt
  // One of several copies is gone: only an untouched neighbourhood tells which one is left.
  if (found.length < item.copies) return total && matching(top[0]).length === near.length ? at('moved', top[0]) : doubt
  return mostly(top[0]) || (item.copies === 1 && (best || !near.length)) ? at('moved', top[0]) : doubt
}

// In these files the depth of a line is part of its meaning.
const layout = /\.(?:pyi?|ya?ml|haml|slim|pug|jade|sass|styl|coffee|fsx?|hs|elm|nim|mk)$|(?:^|\/)makefile$/i
export const isAlive = state => ['same', 'spaces', 'moved'].includes(state)
const rows = (text, [from, to]) => text.split('\n').slice(from - 1, to).join('\n')

// Words that read the same may still mean something else: in a comment, under another condition, or behind a value that was hidden.
export function compare(item, path, bytes, old) {
  const readings = [undefined, item.encoding].flatMap(name => { try { return [contentOf(path, bytes, name)] } catch (error) { if (error instanceof InputError) return []; throw error } })
  if (!readings.length) contentOf(path, bytes)
  const placed = readings.map(({ text, encoding }) => { const lines = text.split('\n'); return { encoding, all: lines, ...place(lines, item) } })
  const { all, encoding, beside, ...found } = placed.find(result => isAlive(result.state)) ?? placed[0]
  const silent = { state: 'changed', note: 'it is inside a comment now' }, size = item.lines[1] - item.lines[0]
  if (!isAlive(found.state)) {
    const again = item.nature === 'code' ? findBlock(all, item.excerpt.split('\n')) : []
    return again.length && again.every(from => natureOf(path, all, from, from + size) === 'comment') ? silent : found
  }
  if (found.state === 'spaces' && layout.test(path)) return { state: 'changed', note: 'the indentation changed' }
  if (item.nature === 'code' && natureOf(path, all, ...found.lines) === 'comment') return silent
  // Ledgers of the first formats did not record what a line stands under.
  if (item.scope !== undefined && scopeOf(all, firstWritten(all, found.lines), path) !== item.scope) return { state: 'changed', note: 'it stands under other lines now, such as a new condition or another method' }
  const near = beside && found.state !== 'spaces' && { note: 'a line next to it changed' }
  if (!item.excerpt.includes(HIDDEN)) return { ...found, ...near }
  // What was hidden is not in the ledger. The version it was taken from still tells whether it changed.
  const before = old && decode(old, item.encoding), after = decode(bytes, encoding)
  if (!before) return { ...found, note: 'its hidden part cannot be compared' }
  return squeeze(rows(unify(before.text), item.lines)) === squeeze(rows(unify(after.text), found.lines)) ? { ...found, ...near } : { state: 'changed', note: 'a hidden value changed' }
}
