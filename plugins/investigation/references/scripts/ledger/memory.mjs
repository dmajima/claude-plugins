// What was hidden once is known again wherever it stands, also when nothing beside it tells any more that it is a secret.
// No value is kept. A file beside the task folders holds fingerprints of the values, and of the lines that held them, which only the key in the same file can make.
// Whoever has that file can try out easy values. So it lies outside of the task folder, which people hand on, and without it the seals in a ledger tell nothing.
import { createHmac, randomBytes } from 'node:crypto'
import { isEnvFile } from './files.mjs'
import { valuesIn } from './mask.mjs'
import { isApart, placesOf } from './spans.mjs'

export function openMemory(saved = null) {
  const key = Buffer.from(saved?.key ?? randomBytes(32).toString('hex'), 'hex'), mac = text => createHmac('sha256', key).update(text).digest('base64url').slice(0, 22)
  // The sums of all stretches of one length follow from each other. Only where a sum is met, the fingerprint is worked out.
  const base = key.readUInt32LE(0) | 1, name = mac('name').slice(0, 4) + ':', add = (sum, sign) => (Math.imul(sum, base) + sign + 1) | 0, sumOf = text => { let sum = 0; for (let i = 0; i < text.length; i++) sum = add(sum, text.charCodeAt(i)); return sum }
  // By length and sum: the fingerprints, each marked as weak when the value counts only as a word of its own. By length: the lines, each with the places that are hidden in it.
  const sizes = new Map(), lines = new Map(), fresh = new Map()
  const put = (size, sum, seal, isWeak) => { if (!sizes.has(size)) sizes.set(size, { sums: new Map(), heads: new Uint8Array(65536) }); const { sums, heads } = sizes.get(size), seals = sums.get(sum) ?? new Map(); heads[sum >>> 16] = 1; sums.set(sum, seals.set(seal, isWeak)) }
  for (const [size, sum, seal, weak] of saved?.values ?? []) put(size, sum, seal, Boolean(weak))
  for (const [size, seal, ranges] of saved?.lines ?? []) lines.set(size, (lines.get(size) ?? new Map()).set(seal, ranges))
  const find = (size, sum, text) => { const seals = sizes.get(size)?.sums.get(sum); return seals?.get(mac(text)) }
  // A command that only looks makes seals as well, to compare them. They are worth keeping once they go into the ledger.
  let isDirty = false, isUsed = false, copy = new Map()

  // The fingerprint of a text that the ledger does not show in full, to see whether it is still the same. The same words are sealed once in each command.
  const made = new Map(), seal = text => { isUsed = true; if (!made.has(text)) made.set(text, name + mac('seal\0' + text).slice(0, 16)); return made.get(text) }
  const isMine = given => String(given).startsWith(name)
  const keep = (value, isWeak = false) => {
    const sum = sumOf(value), old = find(value.length, sum, value)
    if (old === false || old === isWeak) return
    put(value.length, sum, mac(value), isWeak)
    fresh.set(value, isWeak)
    isDirty = true
  }
  const memory = {
    // Whoever opens a task may say which words are the names of folders and files. They stay readable.
    isName: () => false,
    name, seal, isMine, isSame: (given, text) => isMine(given) ? given === seal(text) : undefined, keep, hold: () => { isDirty ||= isUsed },
    get isDirty() { return isDirty }, get isEmpty() { return !saved && !isDirty },
    // What was learned by this command, and where a text holds something of it
    fresh, recent(text) { if (copy.size !== fresh.size) copy = new Map(fresh); return placesOf(copy, text, memory.isName) },
    // Remember what one line hides, wherever its words stand from now on. `ranges` tell where, and `tied` where only what belongs to a name is hidden, because a word that merely stands beside one may be anything.
    // `common`: the words that the same file uses for something else as well.
    learn(path, raw, ranges, tied = ranges, common = () => null) {
      if (!ranges.length && !isEnvFile(path)) return
      for (const [value, isWeak] of valuesIn(path, raw, ranges, tied)) if (!common()?.has(value)) keep(value, isWeak)
      // An environment file is hidden as a whole, and most of its lines are no secret.
      if (isEnvFile(path)) return
      const row = raw.trim(), indent = raw.indexOf(row), known = lines.get(row.length) ?? new Map(), mark = mac('line\0' + row)
      if (!known.has(mark)) { lines.set(row.length, known.set(mark, ranges.map(([from, to]) => [Math.max(from - indent, 0), Math.min(to - indent, row.length)]))); isDirty = true }
    },
    // Where a text holds something that was hidden before, as [from, to]
    spans(text) {
      const found = []
      for (const [size, { sums, heads }] of sizes) if (text.length >= size) {
        let top = 1, sum = 0
        for (let i = 0; i < size; i++) { if (i) top = Math.imul(top, base); sum = add(sum, text.charCodeAt(i)) }
        for (let at = 0; ; at++) {
          const isWeak = heads[sum >>> 16] && sums.has(sum) ? find(size, sum, text.slice(at, at + size)) : undefined
          if ((isWeak === false || (isWeak && isApart(text, at, at + size))) && !memory.isName(text.slice(at, at + size))) found.push([at, at + size])
          if (at + size >= text.length) break
          sum = add(sum - Math.imul(text.charCodeAt(at) + 1, top), text.charCodeAt(at + size))
        }
      }
      if (lines.size) {
        let start = 0
        for (const line of text.split('\n')) {
          const row = line.trim(), known = row && lines.get(row.length), ranges = known && known.get(mac('line\0' + row)), indent = start + line.indexOf(row)
          if (ranges) for (const [from, to] of ranges) found.push([indent + from, indent + to])
          start += line.length + 1
        }
      }
      return found
    },
    toJSON: () => ({ format: 1, about: 'Keyed fingerprints of what an investigation has hidden. No value can be read from this file, but easy ones can be tried out with it. Do not hand it on.', key: key.toString('hex'),
      values: [...sizes].flatMap(([size, { sums }]) => [...sums].flatMap(([sum, seals]) => [...seals].map(([seal, isWeak]) => isWeak ? [size, sum, seal, 1] : [size, sum, seal]))), lines: [...lines].flatMap(([size, known]) => [...known].map(([seal, ranges]) => [size, seal, ranges])) })
  }
  return memory
}
