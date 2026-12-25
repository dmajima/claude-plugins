// The value that took the place of a hidden one. A recorded line says "The door opens with ****", and by now another word stands there: it is the next secret, although no name says so.
import { HIDDEN, hiddenRanges } from './mask.mjs'
import { isSecret, looksMade } from './secrets.mjs'

// These words, numbers and signs stand before many values, and tell nothing about one of them: "ParameterValue": "…", <td>…
const empty = /(?<![A-Za-z])(?:[A-Za-z]{0,40}-?value|default|data|text|content|string|key|name|id|x)(?![A-Za-z])|値|名前|項目|内容/gi, tag = /<[^<>]{0,300}>/g
// One Japanese sign says as much as a short word: 「本番: …」
const weigh = text => { const left = text.replace(empty, ''); return (left.match(/[A-Za-z]/g)?.length ?? 0) + (left.match(/[\u3041-\u30fa\u3400-\u9fff]/g)?.length ?? 0) * 4 }
const ENOUGH = 6, REACH = 60
// The last words before a value, as many as it takes to know the place again. From the beginning of the line fewer of them will do. Other quotation marks and more blanks make no difference.
function leadOf(given) {
  const text = given.slice(-500).replace(tag, tag => '\0'.repeat(tag.length)).replace(/["'`]/g, '"').replace(/\s*([^\w\s\x80-\uffff])\s*|\s+/g, (gap, sign) => sign ?? ' '), near = text.slice(-REACH)
  for (let from = near.length - ENOUGH; from >= 0; from--) if ((!from || !/[A-Za-z]/.test(near[from - 1]) || !/[A-Za-z]/.test(near[from])) && weigh(near.slice(from)) >= ENOUGH) return near.slice(from)
  return text.length <= REACH && given.length <= 500 && weigh(text) >= 4 ? text : null
}

// What stands before each of these places in its line, unless that is very long
const before = (text, places) => new Set(places.map(([from]) => { const near = text.slice(Math.max(0, from - 500), from), start = near.lastIndexOf('\n') + 1; return start || from <= 500 ? near.slice(start).trimStart() : null }))

// `lines`: what the ledger holds of one file. The answer finds such values in another text of this file, as places in it. `sure`: the places of all that is known in this text.
export function heirsOf(lines) {
  // A line that the ledger shows holds no such value.
  const leads = new Set(), wholes = new Map(), plain = new Set(lines.map(line => line.trim()).filter(line => !line.includes(HIDDEN)))
  for (const line of new Set(lines.map(line => line.trim()))) {
    const parts = line.split(HIDDEN)
    for (const part of parts.slice(0, -1)) { const lead = part.includes('…') ? null : leadOf(part); if (lead) leads.add(lead) }
    // The rest of the line is the same, so whatever stands there took its place.
    if (parts.length > 1 && !line.includes('…') && weigh(parts.join(' ').replace(tag, '')) >= 4) wholes.set(parts[0], [...(wholes.get(parts[0]) ?? []), line])
  }
  const sizes = [...new Set([...wholes.keys()].map(start => start.length))]
  return (text, sure = []) => {
    const found = []
    let held, start = 0
    for (const row of text.split('\n')) {
      const line = row.trim(), at = start + row.indexOf(line), add = (from, to) => found.push([at + from, at + to])
      start += row.length + 1
      if (plain.has(line)) continue
      // As long as the earlier value stands behind the same words, this line is another one beside it, and an ordinary word is no secret: login("bob", "wrong").
      for (const size of sizes) for (const one of wholes.get(line.slice(0, size)) ?? []) for (const [from, to] of hiddenRanges(line, one) ?? []) if (isSecret((held ??= before(text, sure)).has(one.slice(0, size)) ? 1 : 3, line.slice(from, to))) add(from, to)
      if (leads.size) for (const { 0: word, index } of line.matchAll(/(?<![A-Za-z0-9])[^\s"'`()<>,;|&\x80-\uffff]{6,200}/g)) if (looksMade(word) && leads.has(leadOf(line.slice(0, index)))) add(index, index + word.length)
    }
    return found
  }
}
