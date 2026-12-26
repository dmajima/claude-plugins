// Find a quotation again, and tell whether it can still mean the same.
import { partsOf, strip } from './comments.mjs'
import { contentOf, decode, hideValues, InputError, isEnvFile, natureOf, settle, unify } from './files.mjs'
import { HIDDEN, hiddenParts, mask, recall, recallPart } from './mask.mjs'
import { bareUnit, contextOf, firstWritten, homeOf, isAlone, isComparable, isSameHome, isVeiled, letters, scopeOf, squeeze } from './outline.mjs'

// Braces and blank lines say nothing about a place.
export const isTelling = text => letters(text) >= 12

// Only where a quotation was cut, "…" at its end stands for what is missing. Otherwise it is a sign of the text.
export function findBlock(lines, block, isCut = false) {
  const tests = block.map(isCut ? recallPart : recall), found = []
  for (let i = 0; i + tests.length <= lines.length; i++) if (tests.every((is, k) => is(lines[i + k]))) found.push(i + 1)
  return found
}
export const findLoosely = (lines, block, isCut) => findBlock(lines.map(squeeze), block.map(squeeze), isCut)

// Many quotations come out of the same file. Read it once.
const texts = new WeakMap()
function once(bytes, name, read) {
  if (!texts.has(bytes)) texts.set(bytes, new Map())
  const known = texts.get(bytes)
  if (!known.has(name)) known.set(name, read())
  return known.get(name)
}
export const linesOf = (path, bytes, encoding) => once(bytes, `${encoding} ${path}`, () => { const { text, encoding: read } = contentOf(path, bytes, encoding); return { lines: text.split('\n'), encoding: read } })
// The same with every secret in it. Only for two versions of a file that are compared in memory.
const wholeOf = (bytes, encoding) => bytes ? once(bytes, 'all ' + encoding, () => { const read = decode(bytes, encoding), text = read && unify(read.text); return read && { text, lines: text.split('\n') } }) : null

const settled = (path, lines) => settle(path, ',') ? lines : lines.map(line => settle(path, line))

// A comment above a declaration stays a comment. What counts are the lines that hold the expected words, and there the part that holds them.
const kindAt = (path, lines, [from, to], expect) => {
  const { asides } = partsOf(path, lines), live = row => strip(lines[row - 1], asides.get(row - 1), ' ')
  const rows = expect && !expect.includes('\n') ? lines.slice(from - 1, to).flatMap((line, i) => line.includes(expect) ? [from + i] : []) : []
  const kinds = rows.map(row => { const nature = natureOf(path, lines, row, row); return nature === 'code' && !live(row).includes(expect) ? 'comment' : nature })
  return !kinds.length ? natureOf(path, lines, from, to) : kinds.includes('code') ? 'code' : kinds[0]
}
// So many lines above and below a quotation are recorded with it.
export const NEAR = 3
// What stands above a quotation, what its function, its section or its entry is called, and what stands around it.
const standingOf = (lines, range, path) => { const from = firstWritten(lines, range); return { scope: scopeOf(lines, from, path), home: homeOf(lines, from, path), ...contextOf(lines, range, path) } }
// All that is needed to find a quotation again. `shown` are the lines with their secrets hidden.
export const describe = (path, lines, shown, [from, to], excerpt, expect, isCut) => ({ nature: kindAt(path, lines, [from, to], expect), ...standingOf(lines, [from, to], path),
  copies: findBlock(settled(path, shown), settled(path, excerpt.split('\n')), isCut).length, before: shown.slice(Math.max(0, from - 1 - NEAR), from - 1), after: shown.slice(to, to + NEAR) })

// The arguments of a function cannot be a hundred thousand.
const greatest = numbers => numbers.reduce((a, b) => Math.max(a, b), -Infinity)

// Report "moved" only when the text is surely the one that was quoted. An equal line somewhere else must never hide
// that the original was changed, so every doubt ends in "changed" or "ambiguous". `isOriginal` tells whether the lines from there on hold what the seal of the quotation holds, when nothing else in its file did.
export function place(lines, item, isOriginal) {
  const block = item.excerpt.split('\n'), last = lines.length - block.length + 1
  const [from] = item.lines
  // The next line says more about a place than the third one.
  const near = [...item.before.map((line, i) => [i - item.before.length, line, i - item.before.length + 4]), ...item.after.map((line, i) => [block.length + i, line, 3 - i])]
    .filter(([, line]) => line.trim()).map(([at, line, weight]) => ({ at, is: recall(line), weight: letters(line) >= 3 ? weight : 0 }))
  const total = near.reduce((sum, n) => sum + n.weight, 0)
  const matching = start => near.filter(n => start + n.at >= 1 && start + n.at <= lines.length && n.is(lines[start + n.at - 1]))
  const score = start => matching(start).reduce((sum, n) => sum + n.weight, 0)
  const at = (state, start) => ({ state, lines: [start, start + block.length - 1], beside: score(start) < total })

  const found = findBlock(lines, block, item.cut), home = found.includes(from), mostly = start => score(start) * 2 > total
  // Lines look alike when their values are hidden. The seal still tells them apart. But when another value stands among the old neighbours now, that is what happened to the quotation.
  const sure = isOriginal ? found.filter(isOriginal) : []
  if (sure.length === 1 && (score(sure[0]) === total || total < 3 || !found.some(start => score(start) === total))) return at(sure[0] === from ? 'same' : 'moved', sure[0])
  if (home && (item.copies === 1 || mostly(from))) return at('same', from)
  // Walk away from a place and meet the old neighbours in their old order. A few lines may have been put in between.
  const beside = (start, size = block.length) => [-1, 1].map(way => {
    let next = way < 0 ? start - 2 : start - 1 + size, sum = 0
    const end = next + way * 10
    for (const n of near.filter(n => n.at < 0 === way < 0).sort((a, b) => way * (a.at - b.at))) {
      let i = next
      while (i !== end && lines[i] !== undefined && !n.is(lines[i])) i += way
      if (i !== end && lines[i] !== undefined) { sum += n.weight; next = i + way }
    }
    return sum
  }), company = (...where) => beside(...where).reduce((a, b) => a + b)
  // Where the old neighbours stand together without these words, they were taken away or replaced. In a list such neighbours are common, so that says nothing when all of them went along with the words.
  const both = [-1, 1].map(way => near.some(n => n.at < 0 === way < 0 && n.weight)), vacant = (start, most = company(start)) => {
    for (let gap = 1; gap <= lines.length + 1; gap++) if (Math.abs(gap - start) > 10 + block.length) { const sides = beside(gap, 0); if (sides[0] + sides[1] >= most && sides.every((sum, k) => sum || !both[k])) return true }
    return false
  }
  if (found.length && found.length >= item.copies) {
    const kept = found.map(start => company(start)), most = greatest(kept), start = found[kept.indexOf(most)]
    if (most * 2 > total && kept.filter(sum => sum === most).length === 1 && (score(start) === total || !vacant(start, most))) return at(start === from ? 'same' : 'moved', start)
    // Of the old neighbours some are gone from the file, and all others still stand beside the only place.
    if (most && found.length === 1 && most === near.filter(n => lines.some(line => n.is(line))).reduce((sum, n) => sum + n.weight, 0)) return at(start === from ? 'same' : 'moved', start)
  }
  const loose = findLoosely(lines, block, item.cut)
  if (!found.length) return loose.length === 1 && block.some(line => line.trim()) ? at('spaces', loose[0]) : { state: 'changed' }

  // The place that looks most like the old one may hold other words now.
  const best = greatest(found.map(score))
  const isFound = new Set(found)
  let other = 0, rival = 0
  if (total) for (let start = 1; start <= last; start++) if (!isFound.has(start) && score(start) > other) { other = score(start); rival = start }
  // When something new was put in right above or below the words, the neighbours of one side stayed where they were, and those of the other went along.
  const sideOf = start => { const sides = new Set(matching(start).filter(n => n.weight).map(n => n.at < 0)); return sides.size === 1 ? [...sides][0] : null }, isParted = item.copies === 1 && found.length === 1 && sideOf(rival) !== null && sideOf(found[0]) === !sideOf(rival)
  if (other && other >= best && !isParted) return loose.includes(rival) ? at('spaces', rival) : { state: 'changed' }
  if (home && found.length >= item.copies) return at('same', from)
  const doubt = { state: 'ambiguous', lines: found.toSorted((a, b) => Math.abs(a - from) - Math.abs(b - from)).slice(0, 5), many: found.length }
  const top = found.filter(start => score(start) === best)
  if (top.length > 1) return doubt
  // One of several copies is gone: only an untouched neighbourhood tells which one is left.
  if (found.length < item.copies) return total && matching(top[0]).length === near.length ? at('moved', top[0]) : doubt
  if (best && best < total && vacant(top[0])) return { state: 'changed' }
  return mostly(top[0]) || (item.copies === 1 && (best || !near.length)) ? at('moved', top[0]) : doubt
}

// In these files the depth of a line is part of its meaning.
const layout = /\.(?:pyi?|ya?ml|haml|slim|pug|jade|sass|styl|coffee|fsx?|hs|elm|nim|mk)$|(?:^|\/)makefile$/i
// "around": the words are still there, but what stands around them changed. Somebody has to read them again.
// "blind": an older version of the plugin recorded it, and nobody can tell whether something around it changed since. "away": its repository is not here, and nobody can tell anything.
export const isAlive = state => ['same', 'spaces', 'moved', 'around', 'blind', 'away'].includes(state)
const rows = (lines, [from, to]) => lines.slice(from - 1, to).join('\n')

const indents = text => text.split('\n').map(line => line.trim() ? /^\s*/.exec(line)[0] : '').join('\n')

// Words that read the same may still mean something else: in a comment, under another condition, or behind a value that was hidden.
export function compare(item, path, bytes, old, memory) {
  const was = wholeOf(old, item.encoding)
  // The file is the one that was quoted, whatever this version of the plugin makes of it.
  if (was && was.text === wholeOf(bytes, item.encoding)?.text) return { state: 'same', lines: item.lines }
  // An older version of the plugin read what stands around a quotation in another way. The version it was taken from can be read once more.
  if (was && !isComparable(item.unit, item.unit)) { const { lines } = linesOf(path, old, item.encoding); item = { ...item, ...standingOf(lines, item.lines, path) } }
  const readings = [undefined, item.encoding].flatMap(name => { try { return [linesOf(path, bytes, name)] } catch (error) { if (error instanceof InputError) return []; throw error } })
  if (!readings.length) contentOf(path, bytes)
  const sealed = (lines, start) => memory.seal(squeeze(rows(lines, [start, start + item.lines[1] - item.lines[0]])))
  const plainItem = { ...item, excerpt: settled(path, item.excerpt.split('\n')).join('\n'), before: settled(path, item.before), after: settled(path, item.after) }
  const placed = readings.map(({ lines, encoding }) => ({ encoding, all: lines, ...place(settled(path, lines), plainItem, item.seals?.only && memory?.isMine(item.seals.lines) ? start => sealed(wholeOf(bytes, encoding).lines, start) === item.seals.lines : undefined) }))
  const { all, encoding, beside, ...first } = placed.find(result => isAlive(result.state)) ?? placed[0]
  const silent = { state: 'changed', note: 'it is inside a comment now' }, size = item.lines[1] - item.lines[0], found = follow(first, item, path, all, was?.lines) ?? first
  if (!isAlive(found.state)) {
    const again = item.nature === 'code' ? findBlock(all, item.excerpt.split('\n'), item.cut) : []
    return again.length && again.every(from => natureOf(path, all, from, from + size) === 'comment') ? silent : found
  }
  // Where every line around it stands as deep as before, only the width of a step is another one.
  const now = standingOf(all, found.lines, path), differs = key => isComparable(now[key], item[key]) && now[key] !== item[key], isStanding = isComparable(now.unit, item.unit) && !differs('scope') && !differs('unit')
  if (found.state === 'spaces' && (isInside(all, found.lines, path) || (layout.test(path) && !isStanding)) && indents(rows(all, found.lines)) !== indents(item.excerpt)) return { state: 'changed', note: 'the indentation changed' }
  // A blank behind the last "\" ends the line there, and in a table every tab begins a column.
  const cut = text => text.split('\n').map(line => /\\[ \t]+$/.test(line)).join()
  if (found.state === 'spaces' && (/\.(?:tsv|tab)$/i.test(path) || cut(rows(all, found.lines)) !== cut(item.excerpt))) return { state: 'changed', note: 'a blank that means something changed' }
  if (item.nature === 'code' && kindAt(path, all, found.lines, item.expect) === 'comment') return silent
  // What is not in the ledger is sealed there. On another machine the version it was taken from still tells whether it changed.
  const hidden = item.excerpt.includes(HIDDEN), is = wholeOf(bytes, encoding), isAsBefore = (key, now, then) => memory?.isSame(item.seals?.[key], now()) ?? (was ? then() === now() : undefined)
  const isSame = hidden || item.cut ? isAsBefore('lines', () => squeeze(rows(is.lines, found.lines)), () => squeeze(rows(was.lines, item.lines))) : true
  // What is shown of a long line still stands. The rest of it is a part of its surroundings.
  if (isSame === false) return item.cut ? { ...found, state: 'around', note: 'the line is long, and a part that is not shown changed' } : { state: 'changed', note: 'a hidden value changed' }
  if (differs('scope')) return { ...found, state: 'around', note: 'it stands under other lines now, such as a new condition or another method' }
  if (differs('unit')) return { ...found, state: 'around', note: 'something else in the same function or section changed' }
  if (differs('home') && !isSameHome(now.home, item.home)) return { ...found, state: 'around', note: 'it stands under another heading or in another entry now' }
  // Without that seal the file held no hidden value when it was quoted, unless an older version of the plugin did that.
  const isVeil = isVeiled(all, path), isKept = isAsBefore('file', () => secretsOf(path, is.text), () => secretsOf(path, was.text)) ?? (item.seals?.file ? undefined : !isVeil || (isComparable(item.unit, item.unit) ? false : undefined))
  if (isKept === false && isComparable(now.unit, item.unit) && isAsBefore('unit', () => bareUnit(is.lines, found.lines, path), () => bareUnit(was.lines, item.lines, path)) === false) return { ...found, state: 'around', note: 'a hidden value in the same function or section changed' }
  // The rules above may miss something. So whatever they make of the file: when one sign in it is another one, that is told.
  const elsewhere = kindOfChange(item, now, isKept)
  // Without that version nobody knows what the older record stood for, unless the whole file is the same.
  if (elsewhere && !isComparable(now.unit, item.unit)) return { ...found, blind: true, note: 'an older version of the plugin recorded it, so the lines around it cannot be compared' }
  const hint = elsewhere && { elsewhere }
  if (isSame === undefined) return { ...found, ...hint, note: 'its hidden part cannot be compared' }
  return { ...found, ...hint, ...(beside && found.state !== 'spaces' && { note: 'a line next to it changed' }) }
}
// The same line may stand in every entry of a list. When one more entry comes in front, another one has the old number. If the old surroundings stand somewhere else now, and stood there just once in both versions, the line went along with them.
// Of a line that stood in its file only once, the ledger itself tells that. But where a line stands under nothing, as in a list of settings without heads, its surroundings are the same everywhere and tell nothing. A whole function speaks for itself.
function follow(found, item, path, now, then) {
  const isOnly = item.copies === 1
  if (!(then || isOnly) || !isComparable(item.scope, item.unit)) return null
  const block = item.excerpt.split('\n'), second = block.findIndex((line, i) => i > firstWritten(block, [1, block.length]) - 1 && line.trim()), isHeld = from => /:./.test(item.scope) || (second > 0 && scopeOf(now, from + second, path) !== item.scope) || !isAlone(now, [from, from + block.length - 1], path), isThere = (lines, from) => { const { scope, unit, home } = standingOf(lines, [from, from + block.length - 1], path); return scope === item.scope && unit === item.unit && isSameHome(home, item.home) }
  // Somebody may have copied the whole function. The one that stayed is still the quoted one.
  if (isAlive(found.state) && (isThere(now, found.lines[0]) || (isOnly && found.lines[0] === item.lines[0]))) return null
  const [here, before] = [now, isOnly ? null : then].map(lines => { if (!lines) return [0]; const all = findBlock(lines, block, item.cut); return all.length > 200 ? [] : all.filter(from => isThere(lines, from)) })
  return here.length === 1 && before.length === 1 && (!isOnly || isHeld(here[0])) ? { state: 'moved', lines: [here[0], here[0] + block.length - 1] } : null
}

// What stands behind each "****" of a file, only to compare two versions of it. It is sealed before it goes anywhere.
// Stars that somebody wrote count as well, because a real value may take their place, and then the file looks the same.
const secrets = new Map()
export function secretsOf(path, text) {
  const name = path + '\n' + text
  if (!secrets.has(name)) { const shown = mask(isEnvFile(path) ? hideValues(text) : text, { path }).split('\n'); secrets.set(name, text.split('\n').flatMap((line, i) => shown[i].includes(HIDDEN) ? hiddenParts(line, shown[i]) : []).join('\n')) }
  return secrets.get(name)
}
// What is different in a file. "code": something else in the program. "hidden": a value that the ledger does not show. "remarks": as far as anybody can tell, only remarks, blanks or looks.
// "veiled": the file holds hidden values, and nothing here tells whether one of them changed. Whatever else changed does not cover that up: "code+veiled", "remarks+veiled".
// `isKept` says whether the hidden values are still the same, and is undefined where nobody can tell.
export function kindOfChange(old, now, isKept) {
  const kind = now.rest !== old.rest ? 'code' : isKept === false ? 'hidden' : now.whole !== old.whole && 'remarks'
  return isKept !== undefined ? kind : kind ? kind + '+veiled' : 'veiled'
}
// Seals of what the ledger does not show, for a quotation: the lines themselves, what belongs to the same function or section, and all hidden values of the file. `text` holds everything, `shown` is what the rules make of it.
export function sealsOf(memory, path, text, shown, range, { excerpt, cut }) {
  const lines = text.split('\n'), isPart = cut || excerpt.includes(HIDDEN), isVeil = isVeiled(shown, path), quoted = squeeze(rows(lines, range)), size = range[1] - range[0], first = squeeze(lines[range[0] - 1])
  // "only": no other lines of the file read the same, with everything in them.
  const isOnly = () => { let count = 0; for (let from = 1; from + size <= lines.length; from++) if (squeeze(lines[from - 1]) === first && squeeze(rows(lines, [from, from + size])) === quoted) count++; return count === 1 }
  return isPart || isVeil ? { ...(isPart && { lines: memory.seal(quoted), ...(isOnly() && { only: true }) }), ...(isVeil && { unit: memory.seal(bareUnit(lines, range, path)), file: memory.seal(secretsOf(path, text)) }) } : undefined
}
const isInside = (lines, [from, to], path) => { const { inside } = partsOf(path, lines); for (let n = from; n <= to; n++) if (inside.has(n - 1)) return true; return false }
