// Find a quotation again, and tell whether it can still mean the same.
import { partsOf } from './comments.mjs'
import { contentOf, decode, InputError, natureOf, unify } from './files.mjs'
import { HIDDEN, mask, recall, recallPart } from './mask.mjs'
import { bareUnit, contextOf, isComparable, isVeiled, letters, scopeOf, squeeze } from './outline.mjs'

// Braces and blank lines say nothing about a place.
export const isTelling = text => letters(text) >= 12

export function findBlock(lines, block) {
  const tests = block.map(recallPart), found = []
  for (let i = 0; i + tests.length <= lines.length; i++) if (tests.every((is, k) => is(lines[i + k]))) found.push(i + 1)
  return found
}
export const findLoosely = (lines, block) => findBlock(lines.map(squeeze), block.map(squeeze))

// Many quotations come out of the same file. Read it once.
const texts = new WeakMap()
export function linesOf(path, bytes, encoding) {
  if (!texts.has(bytes)) texts.set(bytes, new Map())
  const known = texts.get(bytes), name = `${encoding} ${path}`
  if (!known.has(name)) { const { text, encoding: read } = contentOf(path, bytes, encoding); known.set(name, { lines: text.split('\n'), encoding: read }) }
  return known.get(name)
}

const firstWritten = (lines, [from, to]) => { for (let n = from; n < to; n++) if (lines[n - 1]?.trim()) return n; return to }
// A comment above a declaration stays a comment. What counts are the lines that hold the expected words, and there the part that holds them.
const kindAt = (path, lines, [from, to], expect) => {
  const { asides } = partsOf(path, lines), live = row => { let text = lines[row - 1]; for (const [a, b] of (asides.get(row - 1) ?? []).toReversed()) text = text.slice(0, a) + ' ' + text.slice(b); return text }
  const rows = expect && !expect.includes('\n') ? lines.slice(from - 1, to).flatMap((line, i) => line.includes(expect) ? [from + i] : []) : []
  const kinds = rows.map(row => { const nature = natureOf(path, lines, row, row); return nature === 'code' && !live(row).includes(expect) ? 'comment' : nature })
  return !kinds.length ? natureOf(path, lines, from, to) : kinds.includes('code') ? 'code' : kinds[0]
}
// All that is needed to find a quotation again. `shown` are the lines with their secrets hidden.
export const describe = (path, lines, shown, [from, to], excerpt, expect) => ({ nature: kindAt(path, lines, [from, to], expect), scope: scopeOf(lines, firstWritten(lines, [from, to]), path), ...contextOf(lines, [from, to], path),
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
  // Walk away from a place and meet the old neighbours in their old order. A few lines may have been put in between.
  const company = (start, size = block.length) => [-1, 1].reduce((sum, way) => {
    let next = way < 0 ? start - 2 : start - 1 + size
    const end = next + way * 10
    for (const n of near.filter(n => n.at < 0 === way < 0).sort((a, b) => way * (a.at - b.at))) {
      let i = next
      while (i !== end && lines[i] !== undefined && !n.is(lines[i])) i += way
      if (i !== end && lines[i] !== undefined) { sum += n.weight; next = i + way }
    }
    return sum
  }, 0)
  if (found.length && found.length >= item.copies) {
    const kept = found.map(start => company(start)), most = Math.max(...kept), start = found[kept.indexOf(most)]
    // Where the old neighbours stand together without these words, they were taken away or replaced.
    const vacant = () => { for (let gap = 1; gap <= lines.length + 1; gap++) if (Math.abs(gap - start) > 10 + block.length && company(gap, 0) >= most) return true; return false }
    if (most * 2 > total && kept.filter(sum => sum === most).length === 1 && !vacant()) return at(start === from ? 'same' : 'moved', start)
  }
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
// "around": the words are still there, but what stands around them changed. Somebody has to read them again.
// "blind": an older version of the plugin recorded it, and nobody can tell whether something around it changed since.
export const isAlive = state => ['same', 'spaces', 'moved', 'around', 'blind'].includes(state)
const rows = (text, [from, to]) => text.split('\n').slice(from - 1, to).join('\n')

const indents = text => text.split('\n').map(line => line.trim() ? /^\s*/.exec(line)[0] : '').join('\n')

// Words that read the same may still mean something else: in a comment, under another condition, or behind a value that was hidden.
export function compare(item, path, bytes, old) {
  const textOf = (bytes, encoding) => { const read = bytes && decode(bytes, encoding); return read ? unify(read.text) : null }, was = textOf(old, item.encoding)
  // The file is the one that was quoted, whatever this version of the plugin makes of it.
  if (was !== null && was === textOf(bytes, item.encoding)) return { state: 'same', lines: item.lines }
  const readings = [undefined, item.encoding].flatMap(name => { try { return [linesOf(path, bytes, name)] } catch (error) { if (error instanceof InputError) return []; throw error } })
  if (!readings.length) contentOf(path, bytes)
  const placed = readings.map(({ lines, encoding }) => ({ encoding, all: lines, ...place(lines, item) }))
  const { all, encoding, beside, ...found } = placed.find(result => isAlive(result.state)) ?? placed[0]
  const silent = { state: 'changed', note: 'it is inside a comment now' }, size = item.lines[1] - item.lines[0]
  if (!isAlive(found.state)) {
    const again = item.nature === 'code' ? findBlock(all, item.excerpt.split('\n')) : []
    return again.length && again.every(from => natureOf(path, all, from, from + size) === 'comment') ? silent : found
  }
  if (found.state === 'spaces' && (layout.test(path) || isInside(all, found.lines, path)) && indents(rows(all.join('\n'), found.lines)) !== indents(item.excerpt)) return { state: 'changed', note: 'the indentation changed' }
  if (item.nature === 'code' && kindAt(path, all, found.lines, item.expect) === 'comment') return silent
  // What was hidden is not in the ledger. The version it was taken from still tells whether it changed.
  const hidden = item.excerpt.includes(HIDDEN), is = textOf(bytes, encoding)
  if (hidden && was !== null && squeeze(rows(was, item.lines)) !== squeeze(rows(is, found.lines))) return { state: 'changed', note: 'a hidden value changed' }
  const now = { scope: scopeOf(all, firstWritten(all, found.lines), path), ...contextOf(all, found.lines, path) }, differs = key => isComparable(now[key], item[key]) && now[key] !== item[key]
  if (differs('scope')) return { ...found, state: 'around', note: 'it stands under other lines now, such as a new condition or another method' }
  if (differs('unit')) return { ...found, state: 'around', note: 'something else in the same function or section changed' }
  // The rules above may miss something. So whatever they make of the file: when one sign in it is another one, that is told.
  const elsewhere = was !== null ? was !== is && kindOfChange(item, now, () => bareUnit(was.split('\n'), item.lines, path) !== bareUnit(is.split('\n'), found.lines, path)) : now.whole !== item.whole ? kindOfChange(item, now) : isVeiled(all, path) && 'veiled'
  if (elsewhere === 'around') return { ...found, state: 'around', note: 'a hidden value in the same function or section changed' }
  // Older versions of the plugin looked at other lines, or at none. Unless the whole file is the same, nobody knows what they stood for.
  if (elsewhere && !isComparable(now.unit, item.unit)) return { ...found, blind: true, note: 'an older version of the plugin recorded it, so the lines around it cannot be compared' }
  const hint = elsewhere && { elsewhere }
  if (hidden && was === null) return { ...found, ...hint, note: 'its hidden part cannot be compared' }
  return { ...found, ...hint, ...(beside && found.state !== 'spaces' && { note: 'a line next to it changed' }) }
}
// "code": something else in the program. "remarks": as far as anybody can tell, only remarks, blanks or looks. "hidden": a value that the ledger does not show.
// "veiled": there are such values, and the version that would tell whether they changed is gone.
export const kindOfChange = (item, now, isNear) => now.rest !== item.rest ? 'code' : now.whole !== item.whole ? 'remarks' : isNear?.() ? 'around' : 'hidden'
const isInside = (lines, [from, to], path) => { const { inside } = partsOf(path, lines); for (let n = from; n <= to; n++) if (inside.has(n - 1)) return true; return false }
