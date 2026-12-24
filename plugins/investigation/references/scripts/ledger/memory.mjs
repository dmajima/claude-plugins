// What was hidden once is known again wherever it stands, also when nothing beside it tells any more that it is a secret.
// No value is kept. A file beside the task folders holds fingerprints of the values, and of the lines that held them, which only the key in the same file can make.
// Whoever has that file can try out easy values. So it lies outside of the task folder, which people hand on, and without it the seals in a ledger tell nothing.
import { createHmac, randomBytes } from 'node:crypto'
import { isEnvFile } from './files.mjs'
import { HIDDEN, hiddenRanges, isPeculiar, spansOf, valuesIn } from './mask.mjs'
import { isSecret } from './secrets.mjs'

// Laid over each other, so that every part is hidden once
export function join(ranges) {
  const found = []
  for (const [from, to] of ranges.toSorted((a, b) => a[0] - b[0])) if (found.length && from <= found.at(-1)[1]) found.at(-1)[1] = Math.max(found.at(-1)[1], to); else found.push([from, to])
  return found
}
export function cover(text, ranges) {
  let at = 0, result = ''
  for (const [from, to] of join(ranges)) { result += text.slice(at, from) + HIDDEN; at = to }
  return result + text.slice(at)
}

export function openMemory(saved = null) {
  const key = Buffer.from(saved?.key ?? randomBytes(32).toString('hex'), 'hex'), mac = text => createHmac('sha256', key).update(text).digest('base64url').slice(0, 22)
  // The sums of all stretches of one length follow from each other. Only where a sum is met, the fingerprint is worked out.
  const base = key.readUInt32LE(0) | 1, name = mac('name').slice(0, 4) + ':', add = (sum, sign) => (Math.imul(sum, base) + sign + 1) | 0, sumOf = text => { let sum = 0; for (let i = 0; i < text.length; i++) sum = add(sum, text.charCodeAt(i)); return sum }
  const sizes = new Map(), lines = new Map(), fresh = new Set()
  const put = (size, sum, seal) => { if (!sizes.has(size)) sizes.set(size, { sums: new Map(), heads: new Uint8Array(65536) }); const { sums, heads } = sizes.get(size); heads[sum >>> 16] = 1; sums.set(sum, (sums.get(sum) ?? new Set()).add(seal)) }
  for (const [size, sum, seal] of saved?.values ?? []) put(size, sum, seal)
  for (const [size, seal, ranges] of saved?.lines ?? []) lines.set(size, (lines.get(size) ?? new Map()).set(seal, ranges))
  const holds = (size, sum, text) => { const seals = sizes.get(size)?.sums.get(sum); return Boolean(seals?.has(mac(text))) }
  // A command that only looks makes seals as well, to compare them. They are worth keeping once they go into the ledger.
  let isDirty = false, isUsed = false

  // The fingerprint of a text that the ledger does not show in full, to see whether it is still the same.
  const made = new Map(), seal = text => { isUsed = true; if (!made.has(text)) made.set(text, name + mac('seal\0' + text).slice(0, 16)); return made.get(text) }
  const isMine = given => String(given).startsWith(name)
  // A value may be followed by the sign that ends it, or by more words. Plain words say too little to be hidden everywhere.
  const keep = text => {
    for (const value of new Set([text, text.trim(), text.trim().split(/\s/)[0], text.trim().replace(/[;,.]+$/, ''), ...spansOf(text, { path: 'a.txt' })])) {
      if (!isPeculiar(value) || !isSecret(3, value) || holds(value.length, sumOf(value), value)) continue
      put(value.length, sumOf(value), mac(value))
      fresh.add(value)
      isDirty = true
    }
  }
  return {
    name, seal, isMine, isSame: (given, text) => isMine(given) ? given === seal(text) : undefined, fresh, keep, hold: () => { isDirty ||= isUsed },
    get isDirty() { return isDirty }, get isEmpty() { return !saved && !isDirty },
    // Remember what one line hides, wherever its words stand from now on. `tied` is the same line with only those values hidden that a name belongs to, because a word that merely stands beside one may be anything.
    learn(path, raw, shown, tied = shown) {
      for (const value of valuesIn(path, raw, shown, tied)) keep(value)
      // An environment file is hidden as a whole, and most of its lines are no secret.
      const row = raw.trim(), ranges = raw === shown || isEnvFile(path) ? [] : hiddenRanges(row, shown.trim()) ?? [], known = lines.get(row.length) ?? new Map(), mark = ranges.length && mac('line\0' + row)
      if (mark && !known.has(mark)) { lines.set(row.length, known.set(mark, ranges)); isDirty = true }
    },
    // Where a text holds something that was hidden before, as [from, to]
    spans(text) {
      const found = []
      for (const [size, { sums, heads }] of sizes) if (text.length >= size) {
        let top = 1, sum = 0
        for (let i = 0; i < size; i++) { if (i) top = Math.imul(top, base); sum = add(sum, text.charCodeAt(i)) }
        for (let at = 0; ; at++) {
          if (heads[sum >>> 16] && sums.has(sum) && holds(size, sum, text.slice(at, at + size))) found.push([at, at + size])
          if (at + size >= text.length) break
          sum = add(sum - Math.imul(text.charCodeAt(at) + 1, top), text.charCodeAt(at + size))
        }
      }
      if (lines.size) {
        let start = 0
        for (const line of text.split('\n')) {
          const row = line.trim(), known = row && lines.get(row.length), ranges = known && known.get(mac('line\0' + row)), indent = start + line.indexOf(row)
          if (ranges) found.push(...ranges.map(([from, to]) => [indent + from, indent + to]))
          start += line.length + 1
        }
      }
      return found
    },
    toJSON: () => ({ format: 1, about: 'Keyed fingerprints of what an investigation has hidden. No value can be read from this file, but easy ones can be tried out with it. Do not hand it on.', key: key.toString('hex'),
      values: [...sizes].flatMap(([size, { sums }]) => [...sums].flatMap(([sum, seals]) => [...seals].map(seal => [size, sum, seal]))), lines: [...lines].flatMap(([size, known]) => [...known].map(([seal, ranges]) => [size, seal, ranges])) })
  }
}
