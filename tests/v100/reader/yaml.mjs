// SKILL.md の frontmatter を読むための YAML。依存を持たないので、frontmatter に現れる範囲だけを読む。
// 値の型は YAML 1.2 の core schema で決める（1.0 は数値、"1.0" は文字列）。
// 読まない形（アンカー、別名、タグ、? のキー、空のキー、[キー: 値]、複数の文書）は、黙って読み替えずに誤りにする。

// 文字列でないキー（1: や true:）を持つ対応に付ける印。中身の比較には現れない。
export const untypedKey = Symbol('文字列でないキー')

export class YamlError extends Error {
  constructor(message, line) {
    super(`${line} 行目: ${message}`)
    this.line = line
  }
}

const unprintable = /[^\t\n\r\x20-\x7e\x85\xa0-\ud7ff\ue000-\ufffd\u{10000}-\u{10ffff}]/u
const escapes = { 0: '\0', a: '\x07', b: '\b', t: '\t', '\t': '\t', n: '\n', v: '\v', f: '\f', r: '\r', e: '\x1b', ' ': ' ', '"': '"', '/': '/', '\\': '\\', N: '\x85', _: '\xa0', L: '\u2028', P: '\u2029' }
const hexadecimal = { x: 2, u: 4, U: 8 }

function scalar(text) {
  if (/^(?:|~|null|Null|NULL)$/.test(text)) return null
  if (/^(?:true|True|TRUE)$/.test(text)) return true
  if (/^(?:false|False|FALSE)$/.test(text)) return false
  if (/^0o[0-7]+$/.test(text) || /^0x[0-9a-fA-F]+$/.test(text)) return Number(text)
  if (/^[-+]?(?:\.[0-9]+|[0-9]+(?:\.[0-9]*)?)(?:[eE][-+]?[0-9]+)?$/.test(text)) return Number(text)
  if (/^[-+]?\.(?:inf|Inf|INF)$/.test(text)) return text.startsWith('-') ? -Infinity : Infinity
  if (/^\.(?:nan|NaN|NAN)$/.test(text)) return NaN
  return text
}

export function parseYaml(text) {
  const lines = text.replace(/(?:\r\n|\n|\r)$/, '').split(/\r\n|\n|\r/)
  let row = 0
  const fail = (message, at = row) => { throw new YamlError(message, at + 1) }
  for (const [index, line] of lines.entries()) if (unprintable.test(line)) fail('使えない文字がある', index)

  const indentOf = line => /^ */.exec(line)[0].length
  const empty = line => /^[ \t]*$/.test(line)
  const blank = line => /^[ \t]*(?:#.*)?$/.test(line) // 空行か、注釈だけの行
  const ignorable = rest => /^(?:[ \t]*|[ \t]+#.*)$/.test(rest)

  // 中身のある行まで進む。残りが無ければ false。
  function advance() {
    while (row < lines.length && blank(lines[row])) row++
    if (row >= lines.length) return false
    if (/^ *\t/.test(lines[row])) fail('字下げにタブがある')
    if (/^(?:---|\.\.\.)(?:[ \t]|$)/.test(lines[row])) fail('複数の文書は読まない')
    return true
  }

  // 引用符の中を読む。閉じた後の残りの文字列も返す。値は複数の行にまたがれる。
  function quoted(source, parent) {
    const quote = source[0]
    let value = ''
    let kept = 0 // 折り返しで削ってはいけない所まで
    let rest = source.slice(1)
    for (;;) {
      let index = 0
      let joined = false
      for (; index < rest.length; index++) {
        const character = rest[index]
        if (character === quote) {
          if (quote === "'" && rest[index + 1] === "'") { value += "'"; index++; continue }
          return { value, rest: rest.slice(index + 1) }
        }
        if (character === '\\' && quote === '"') {
          const kind = rest[++index]
          if (kind === undefined) { joined = true; break }
          if (hexadecimal[kind]) {
            const digits = rest.slice(index + 1, index + 1 + hexadecimal[kind])
            const code = Number.parseInt(digits, 16)
            if (digits.length !== hexadecimal[kind] || !/^[0-9a-fA-F]+$/.test(digits) || code > 0x10ffff) fail('エスケープが正しくない')
            value += String.fromCodePoint(code)
            index += digits.length
          } else if (Object.hasOwn(escapes, kind)) value += escapes[kind]
          else fail('エスケープが正しくない')
          kept = value.length
          continue
        }
        value += character
      }
      if (!joined) value = value.slice(0, kept) + value.slice(kept).replace(/[ \t]+$/, '')
      let breaks = 0
      for (row++; row < lines.length && empty(lines[row]); row++) breaks++
      if (row >= lines.length) fail('引用符が閉じていない', row - 1)
      if (indentOf(lines[row]) <= parent) fail('引用符の中の行の字下げが足りない')
      if (/^(?:---|\.\.\.)(?:[ \t]|$)/.test(lines[row])) fail('引用符の中に文書の区切りがある')
      value += breaks ? '\n'.repeat(breaks) : joined ? '' : ' '
      kept = value.length
      rest = lines[row].replace(/^[ \t]+/, '')
    }
  }

  function plainLine(source) {
    const commented = /[ \t]#/.exec(source)
    const content = (commented ? source.slice(0, commented.index) : source).replace(/[ \t]+$/, '')
    if (/:(?:[ \t]|$)/.test(content)) fail('値の中に「: 」がある。引用符で囲む')
    return { content, commented: Boolean(commented) }
  }

  function plain(source, parent) {
    if (/^[,[\]{}#&*!|>'"%@`]/.test(source) || /^[-?:](?:[ \t]|$)/.test(source)) fail('この文字では始められない。引用符で囲む（アンカー、別名、タグは読まない）')
    let { content, commented } = plainLine(source)
    row++
    for (let breaks = 0; !commented && row < lines.length; row++) {
      const line = lines[row]
      if (empty(line)) { breaks++; continue }
      if (indentOf(line) <= parent || /^[ \t]*#/.test(line)) break
      const next = plainLine(line.replace(/^[ \t]+/, ''))
      content += (breaks ? '\n'.repeat(breaks) : ' ') + next.content
      commented = next.commented
      breaks = 0
    }
    return scalar(content)
  }

  function block(header, parent) {
    const match = /^([|>])(?:([-+])([1-9])?|([1-9])([-+])?)?(?:[ \t]+#.*|[ \t]*)$/.exec(header)
    if (!match) fail('| か > の書き方が正しくない')
    const folded = match[1] === '>'
    const chomp = match[2] ?? match[5]
    const explicit = match[3] ?? match[4]
    let width = explicit ? Math.max(parent, 0) + Number(explicit) : 0
    row++
    if (!explicit) {
      let first = row
      while (first < lines.length && /^ *$/.test(lines[first])) first++
      width = first < lines.length ? indentOf(lines[first]) : 0
      // 中身の行が無ければ、一番長い空行に合わせる
      if (width <= parent) width = Math.max(parent + 1, ...lines.slice(row, first).map(line => line.length))
      else for (let index = row; index < first; index++) if (lines[index].length > width) fail('先頭の空行の字下げが、本文より深い', index)
    }
    let value = ''
    let breaks = 0
    let started = false
    let deeper = false
    for (; row < lines.length; row++) {
      const line = lines[row]
      if (/^ *$/.test(line) && line.length <= width) { breaks++; continue }
      if (indentOf(line) < width) break
      const content = line.slice(width)
      if (folded && /^[ \t]/.test(content)) {
        deeper = true
        value += '\n'.repeat(started ? breaks + 1 : breaks)
      } else if (folded && deeper) {
        deeper = false
        value += '\n'.repeat(breaks + 1)
      } else if (folded && started && !breaks) value += ' '
      else value += '\n'.repeat(folded || !started ? breaks : breaks + 1)
      started = true
      breaks = 0
      value += content
    }
    if (chomp === '+') value += '\n'.repeat(started ? breaks + 1 : breaks)
    else if (chomp !== '-' && started) value += '\n'
    return value
  }

  // 引用符とかっこ。複数の行にまたがれば、この関数の中で row を進める。閉じた後の残りの文字列も返す。
  function flow(source, parent) {
    let rest = source
    const skip = () => {
      for (;;) {
        const trimmed = rest.replace(/^[ \t]+/, '')
        if (trimmed && !(trimmed.startsWith('#') && (trimmed !== rest || rest === lines[row]))) { rest = trimmed; return }
        if (++row >= lines.length) fail('かっこが閉じていない', row - 1)
        if (!blank(lines[row]) && indentOf(lines[row]) <= parent) fail('かっこの中の行の字下げが足りない')
        rest = lines[row]
      }
    }
    const node = () => {
      skip()
      if (rest[0] === '[') {
        const items = []
        rest = rest.slice(1)
        for (;;) {
          skip()
          if (rest[0] === ']') { rest = rest.slice(1); return items }
          items.push(node())
          skip()
          if (rest[0] === ',') rest = rest.slice(1)
          else if (rest[0] !== ']') fail('[ ] の中の書き方が正しくない。「キー: 値」は { } で囲む')
        }
      }
      if (rest[0] === '{') {
        const result = {}
        rest = rest.slice(1)
        for (;;) {
          skip()
          if (rest[0] === '}') { rest = rest.slice(1); return result }
          const adjacent = /^["']/.test(rest) // 引用符で囲んだキーだけは、コロンの後ろの空白を省ける
          const key = node()
          if (Object(key) === key) fail('キーが文字列でない')
          let value = null
          skip()
          if (adjacent ? rest[0] === ':' : /^:(?:[ \t,[\]{}]|$)/.test(rest)) {
            rest = rest.slice(1)
            skip()
            if (rest[0] !== ',' && rest[0] !== '}') value = node()
            skip()
          }
          define(result, key, value)
          if (rest[0] === ',') rest = rest.slice(1)
          else if (rest[0] !== '}') fail('{ } の中の書き方が正しくない')
        }
      }
      if (rest[0] === '"' || rest[0] === "'") {
        const result = quoted(rest, parent)
        rest = result.rest
        return result.value
      }
      const match = /^(?:[^\s,[\]{}#&*!|>'"%@`:?-]|[:?-](?=[^\s,[\]{}]))(?:[^\s,[\]{}:#]|:(?=[^\s,[\]{}])|(?<=[^\s])#|[ \t]+(?=[^\s,[\]{}:#]|:(?=[^\s,[\]{}])))*/.exec(rest)
      if (!match) fail('かっこの中の値の書き方が正しくない')
      rest = rest.slice(match[0].length)
      return scalar(match[0])
    }
    const value = node()
    return { value, rest }
  }

  function define(target, key, value) {
    if (Object.hasOwn(target, String(key))) fail(`キーが重なっている: ${key}`)
    if (typeof key !== 'string') Object.defineProperty(target, untypedKey, { value: true, configurable: true })
    Object.defineProperty(target, String(key), { value, enumerable: true, configurable: true, writable: true })
  }

  // 「キー: 残り」に分ける。キーの形でなければ null。
  function keyOf(content) {
    // 引用符で囲んだキーは、1 行に収まるものだけ
    const token = /^(?:"(?:[^"\\]|\\.)*"|'(?:[^']|'')*')[ \t]*:(?=[ \t]|$)/.exec(content)
    if (token) return { key: quoted(content, 0).value, rest: content.slice(token[0].length) }
    if (/^\?(?:[ \t]|$)/.test(content)) fail('? で始まるキーは読まない')
    const match = /^((?:[^#:]|(?<=[^ \t])#|:(?=[^ \t]))*?)[ \t]*:(?=[ \t]|$)/.exec(content)
    if (!match) return null
    if (/^[&*!]/.test(content)) fail('アンカー、別名、タグは読まない')
    if (/^[,[\]{}|>%@`"']/.test(content) || match[1] === '') return null
    return { key: scalar(match[1]), rest: content.slice(match[0].length) }
  }

  // 1 行の残りから値を読む。続きの行があれば、row を値の次の行まで進める。
  function inline(source, parent) {
    if (/^[|>]/.test(source)) return block(source, parent)
    if (!/^["'[{]/.test(source)) return plain(source, parent)
    const { value, rest } = flow(source, parent)
    if (!ignorable(rest)) fail('値の後ろに余計な文字がある')
    row++
    return value
  }

  function node(parent) {
    if (!advance()) return null
    const indent = indentOf(lines[row])
    if (indent <= parent) return null
    const content = lines[row].slice(indent)
    if (/^-(?:[ \t]|$)/.test(content)) return sequence(indent)
    return keyOf(content) ? mapping(indent) : inline(content, parent)
  }

  function sequence(indent) {
    const items = []
    while (advance()) {
      const depth = indentOf(lines[row])
      if (depth < indent) break
      const content = lines[row].slice(depth)
      if (depth > indent) fail('字下げが合わない')
      if (!/^-(?:[ \t]|$)/.test(content)) break
      lines[row] = ' '.repeat(indent + 1) + content.slice(1) // 「- 」を空白に替え、残りを一段深い節として読む
      items.push(node(indent))
    }
    return items
  }

  function mapping(indent) {
    const result = {}
    while (advance()) {
      const depth = indentOf(lines[row])
      if (depth < indent) break
      if (depth > indent) fail('字下げが合わない')
      const content = lines[row].slice(depth)
      const entry = /^-(?:[ \t]|$)/.test(content) ? null : keyOf(content)
      if (!entry) fail('「キー: 値」の形でない')
      const at = row
      let value
      if (ignorable(entry.rest)) {
        row++
        // 列は、親のキーと同じ字下げでも書ける
        const same = advance() && indentOf(lines[row]) === indent && /^ *-(?:[ \t]|$)/.test(lines[row])
        value = same ? sequence(indent) : node(indent)
      } else value = inline(entry.rest.replace(/^[ \t]+/, ''), indent)
      if (Object.hasOwn(result, String(entry.key))) fail(`キーが重なっている: ${entry.key}`, at)
      define(result, entry.key, value)
    }
    return result
  }

  const value = node(-1)
  if (advance()) fail('読み終えられない行がある')
  return value
}
