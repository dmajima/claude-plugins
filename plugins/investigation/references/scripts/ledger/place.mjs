// Find a quotation again, and tell whether it can still mean the same.
import { commentsIn, kindName } from './comments.mjs'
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
  const above = [], silent = commentsIn(path, lines)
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
    if (at < 0 || at >= level || silent.has(i) || aside.test(lines[i].trim())) continue
    // A lone brace belongs to the line above it.
    level = letters(lines[i]) ? at : at + 1
    if (level === at) above.push(squeeze(lines[i]).replace(/[\s{(:]+$/, ''))
  }
  return above.length ? digest(mask(above.join('\n'), { path })).slice(0, 12) : ''
}
const firstWritten = (lines, [from, to]) => { for (let n = from; n < to; n++) if (lines[n - 1]?.trim()) return n; return to }

// What else decides the meaning of a line: the rest of its function, an "else" belongs to an "if", a setting to the head of its section and to a condition beside it.
const words = text => new Set(text.split(' '))
const settings = words('json json5 jsonc yaml yml toml ini conf cnf cfg properties xml config csproj vbproj props targets plist resx service editorconfig')
const pages = words('html htm vue svelte astro cshtml vbhtml razor aspx ascx master jsp erb ejs phtml liquid twig j2 jinja njk hbs handlebars mustache')
const scripts = words('sh bash zsh ksh bat cmd ps1 py rb pl php js mjs cjs ts groovy')
// Headings divide a document, and names in brackets a file of settings. In SQL a routine reaches to the next one.
const divided = [[words('md markdown mdx adoc asciidoc org'), /^(?:#{1,6}|=+|\*+)\s/], [words('ini toml conf cnf cfg service editorconfig'), /^\s*\[.+\]/],
  [words('sql psql pls plsql prc'), /^\s*(?:create|alter)\s+(?:or\s+\w+\s+)?(?:\w+\s+)?(?:proc(?:edure)?|function|trigger|view|package|event)\b/i]]
// These only hold others: a class, a page, the wrapper of a module, the list of all jobs.
const holder = new RegExp([String.raw`^(?:(?:export|default|public|private|protected|internal|static|abstract|sealed|partial|final|open|data|declare|companion|pub(?:\([^)]*\))?)\s+)*(?:namespace|package|class|interface|struct|enum|trait|impl|module|mod|object|record|extension|mixin|protocol)\s+[\w<]`,
  String.raw`^(?:export\s+default|module\.exports\s*=|(?:const|var|import|type)\s*\(|type\s+\w+\s+(?:struct|interface)|extern\s+"|describe\s*[(.]|context\s*\(|define\(|\$\(|(?:window|document)\.addEventListener\(|[;!(]*\(?(?:async\s+)?(?:function\s*\(|\(\)\s*=>))`,
  String.raw`^@(?:media|supports|layer|container)\b|^(?:methods|computed|watch)\s*:\s*\{?$`].join('|'), 'i')
const onward = /^\}?\s*(?:else|elif|elsif|elseif|catch|except|finally|rescue|ensure|case|default|when)\b|\bv-else(?:-if)?\b|^\{%-?\s*(?:else|elif|elsif|elseif|when)\b|^@(?:else|elseif)\b|^\{(?:\{\s*|:)else\b/i
const badge = /^(?:\[.*\]|@[\w.]+(?:\(.*\))?|#\[.*\])$/
const condition = /^-?\s*(?:<|["']?)(?:if|when|unless|only|except|rules|conditions?|enabled?|disabled?|active|state|profiles?|on|needs|environment)["']?\s*[:=>]/i
const leave = /^@?(?:if|unless|exit|return|goto|throw|raise|die|abort|(?:sys|os|process|Environment)\.\w*exit)\b/i, fork = /^\}?\s*(?:if|else|for|foreach|while|until|switch|try|with|do|case)\b/i

function surroundings(lines, at, path, silent) {
  const kind = path.toLowerCase().endsWith('.blade.php') ? 'phtml' : kindName(path), found = new Set(), says = i => letters(lines[i]) > 0 && !silent.has(i)
  const [, head] = divided.find(([kinds]) => kinds.has(kind)) ?? []
  if (head) {
    const rank = i => settings.has(kind) ? 1 : /^(?:#+|=+|\*+)/.exec(lines[i])?.[0].length ?? 1
    let top = at
    while (top >= 0 && !head.test(lines[top])) top--
    if (top >= 0) {
      found.add(top)
      if (!settings.has(kind)) for (let i = top + 1; i < lines.length && !(head.test(lines[i]) && rank(i) <= rank(top)); i++) found.add(i)
      for (let i = top - 1, level = rank(top); i >= 0 && level > 1; i--) if (head.test(lines[i]) && rank(i) < level) { found.add(i); level = rank(i) }
      if (!settings.has(kind)) return found
    } else if (!settings.has(kind)) return found
  }
  // The lines that this one stands under, from the nearest to the outermost.
  const chain = []
  for (let i = at - 1, level = depth(lines[at] ?? ''); i >= 0 && level > 0; i--) {
    const here = depth(lines[i])
    if (here < 0 || here >= level || silent.has(i) || aside.test(lines[i].trim())) continue
    level = letters(lines[i]) ? here : here + 1
    if (level === here) chain.push(i)
  }
  const beside = (i, way) => { const level = depth(lines[i]); let k = i + way; while (k >= 0 && k < lines.length && (depth(lines[k]) > level || !says(k))) k += way; return lines[k] !== undefined && depth(lines[k]) === level ? k : -1 }
  if (settings.has(kind)) {
    for (const node of [at, ...chain]) for (const way of [-1, 1]) for (let k = beside(node, way); k >= 0; k = beside(k, way)) if (condition.test(lines[k].trim())) found.add(k)
    // What follows "- name:" in a list belongs to the same item.
    if (/^\s*-\s/.test(lines[at] ?? '')) for (let k = at + 1; k < lines.length && (depth(lines[k]) > depth(lines[at]) || !says(k)); k++) if (depth(lines[k]) === depth(lines[at]) + 2 && condition.test(lines[k].trim())) found.add(k)
    return found
  }
  // An "else" says nothing without what stands before it.
  const branches = i => { while (onward.test(lines[i].trim())) { let k = beside(i, -1); while (k >= 0 && /^<\//.test(lines[k].trim())) k = beside(k, -1); if (k < 0) break; found.add(k); i = k } return i }
  if (pages.has(kind)) {
    let open = at
    while (open >= 0 && !/<\/?script\b/i.test(lines[open])) open--
    if (!(open >= 0 && /<script\b/i.test(lines[open]))) { for (const node of [at, ...chain]) branches(node); return found }
  }
  const badges = i => { for (let k = beside(i, -1); k >= 0 && badge.test(lines[k].trim()); k = beside(k, -1)) found.add(k) }
  const outer = chain.findLast(i => !holder.test(lines[i].trim()))
  for (const node of outer === undefined ? [at, ...chain] : chain) if (node !== outer) badges(node)
  if (outer !== undefined) {
    const start = branches(outer), level = depth(lines[outer])
    badges(start)
    found.add(start)
    for (let i = start + 1; i < lines.length && !(i > at && says(i) && depth(lines[i]) <= level && !onward.test(lines[i].trim())); i++) found.add(i)
  }
  // At the top of a script, an earlier way out decides whether this line runs at all.
  if (scripts.has(kind) && (outer === undefined ? !chain.length : fork.test(lines[outer].trim()))) for (let i = 0; i < at; i++) if (depth(lines[i]) === 0 && leave.test(lines[i])) found.add(i)
  return found
}
// Many quotations come out of the same file. Read and mask it once.
const once = (cache, key, name, work) => { if (!cache.has(key)) cache.set(key, new Map()); const known = cache.get(key); if (!known.has(name)) known.set(name, work()); return known.get(name) }
const veils = new WeakMap(), texts = new WeakMap()
const veiled = (lines, path) => once(veils, lines, path, () => mask(lines.join('\n'), { path }).split('\n'))
export const linesOf = (path, bytes, encoding) => once(texts, bytes, `${encoding} ${path}`, () => { const { text, encoding: read } = contentOf(path, bytes, encoding); return { lines: text.split('\n'), encoding: read } })

const seal = (shown, picked) => { const text = picked.map(i => squeeze(shown[i] ?? '')).join('\n'); return text ? digest(text).slice(0, 12) : '' }
// Digests only, and of the masked lines, so nothing of them gets into the ledger. `rest` tells that anything else in the file changed.
function contextOf(lines, [from, to], path) {
  const shown = veiled(lines, path), silent = commentsIn(path, lines), says = i => letters(lines[i] ?? '') > 0 && !silent.has(i), near = new Set([from - 1, to - 1].flatMap(at => [...surroundings(lines, at, path, silent)]))
  return { unit: seal(shown, [...near].filter(says).sort((a, b) => a - b)), rest: seal(shown, lines.flatMap((_, i) => says(i) ? [i] : [])) }
}

// All that is needed to find a quotation again. `shown` are the lines with their secrets hidden.
export const describe = (path, lines, shown, [from, to], excerpt) => ({ nature: natureOf(path, lines, from, to), scope: scopeOf(lines, firstWritten(lines, [from, to]), path), ...contextOf(lines, [from, to], path),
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
export const isAlive = state => ['same', 'spaces', 'moved', 'around'].includes(state)
const rows = (text, [from, to]) => text.split('\n').slice(from - 1, to).join('\n')

const indents = text => text.split('\n').map(line => line.trim() ? /^\s*/.exec(line)[0] : '').join('\n')

// Words that read the same may still mean something else: in a comment, under another condition, or behind a value that was hidden.
export function compare(item, path, bytes, old) {
  const readings = [undefined, item.encoding].flatMap(name => { try { return [linesOf(path, bytes, name)] } catch (error) { if (error instanceof InputError) return []; throw error } })
  if (!readings.length) contentOf(path, bytes)
  const placed = readings.map(({ lines, encoding }) => ({ encoding, all: lines, ...place(lines, item) }))
  const { all, encoding, beside, ...found } = placed.find(result => isAlive(result.state)) ?? placed[0]
  const silent = { state: 'changed', note: 'it is inside a comment now' }, size = item.lines[1] - item.lines[0]
  if (!isAlive(found.state)) {
    const again = item.nature === 'code' ? findBlock(all, item.excerpt.split('\n')) : []
    return again.length && again.every(from => natureOf(path, all, from, from + size) === 'comment') ? silent : found
  }
  if (found.state === 'spaces' && layout.test(path) && indents(rows(all.join('\n'), found.lines)) !== indents(item.excerpt)) return { state: 'changed', note: 'the indentation changed' }
  if (item.nature === 'code' && natureOf(path, all, ...found.lines) === 'comment') return silent
  // What was hidden is not in the ledger. The version it was taken from still tells whether it changed.
  const hidden = item.excerpt.includes(HIDDEN), before = hidden && old && decode(old, item.encoding)
  if (before && squeeze(rows(unify(before.text), item.lines)) !== squeeze(rows(unify(decode(bytes, encoding).text), found.lines))) return { state: 'changed', note: 'a hidden value changed' }
  // Ledgers of the first formats did not record what stands around a line.
  if (item.scope !== undefined && scopeOf(all, firstWritten(all, found.lines), path) !== item.scope) return { ...found, state: 'around', note: 'it stands under other lines now, such as a new condition or another method' }
  const now = item.unit !== undefined && contextOf(all, found.lines, path)
  if (now && now.unit !== item.unit) return { ...found, state: 'around', note: 'something else in the same function or section changed' }
  const elsewhere = now && now.rest !== item.rest && { elsewhere: true }
  if (hidden && !before) return { ...found, ...elsewhere, note: 'its hidden part cannot be compared' }
  return { ...found, ...elsewhere, ...(beside && found.state !== 'spaces' && { note: 'a line next to it changed' }) }
}
