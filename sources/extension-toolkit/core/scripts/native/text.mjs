// Markdown と frontmatter の読み取り。
import { posix } from 'node:path'

const textFile = /\.(md|json|mjs|js|cjs|ts|py|sh|ps1|txt|ya?ml|toml|html|css|csv|tsv|xml|svg|tmpl|sample|cfg|ini)$|(^|\/)(LICENSE|NOTICE|Dockerfile|\.gitignore|\.gitattributes)$/
export const isText = path => textFile.test(path)

// 見えない文字。双方向の制御、ゼロ幅、書式の制御、タグ文字。
const invisible = /[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b-\u200f\u202a-\u202e\u2060-\u206f\u3164\ufeff\uffa0\ufff9-\ufffb\u{e0000}-\u{e0fff}]/u
export function findInvisible(text) {
  const lines = text.split('\n')
  for (const [i, line] of lines.entries()) {
    const hit = invisible.exec(line)
    if (hit) return { line: i + 1, code: 'U+' + hit[0].codePointAt(0).toString(16).toUpperCase().padStart(4, '0') }
  }
  return null
}

// Claude Code が、Skill の本文に対して置換・実行する形。
// 複数行の実行は、```! で始まるコードブロックで書かれる。names は、アダプターの arguments が宣言した引数の名前。
const expansion = /\$ARGUMENTS\b|\$\d|\$\{CLAUDE_|!`|^\s*(?:`{3,}|~{3,})\s*!/
export function findExpansion(text, names = []) {
  const named = names.length ? new RegExp(`\\$(?:${names.join('|')})\\b`) : null
  for (const [i, line] of text.split('\n').entries()) {
    const hit = expansion.exec(line) ?? named?.exec(line)
    if (hit) return { line: i + 1, form: hit[0] }
  }
  return null
}

// 引用符の無い値のうち、YAML が文字列と読まないもの（数・真偽・null・日付）。
const otherType = /^(?:~|null|true|false|yes|no|on|off|[-+]?(?:\d[\d_]*(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?|0[xo][\da-f]+|[-+]?\.(?:inf|nan)|\d{4}-\d{1,2}-\d{1,2}(?:[Tt ].*)?)$/i

function scalar(source) {
  const text = source.trim()
  if (text.startsWith('"')) {
    const end = /^"(?:[^"\\]|\\.)*"/.exec(text)?.[0]
    if (!end || !/^\s*(#.*)?$/.test(text.slice(end.length))) throw Error('二重引用符の書き方')
    // JSON と同じ書き方だけを読む。YAML だけのエスケープ（\\x、\\e など）は、読む側によって結果が変わり得る。
    if (/\\(?!["\\/bfnrt]|u[0-9a-fA-F]{4})/.test(end.replaceAll('\\\\', ''))) throw Error('二重引用符の中のエスケープ')
    return JSON.parse(end)
  }
  if (text.startsWith("'")) {
    const end = /^'(?:[^']|'')*'/.exec(text)?.[0]
    if (!end || !/^\s*(#.*)?$/.test(text.slice(end.length))) throw Error('一重引用符の書き方')
    return end.slice(1, -1).replaceAll("''", "'")
  }
  const plain = text.replace(/\s+#.*$/, '')
  if (/^[[{&*!|>%@`]/.test(plain) || /:(\s|$)/.test(plain)) throw Error('引用符の要る値')
  return plain
}

// frontmatter のうち、この設計が使う形だけを読む（スカラー、ブロック、1 段の対応、文字列の並び）。
// { fields, others, body, bodyLine, raw } を返す。others は、値が文字列でない項目の名前。読めない書き方は例外にする。
export function parseFrontmatter(text) {
  const match = /^---\n([\s\S]*?)\n---(?:\n|$)/.exec(text)
  if (!match) throw Error('frontmatter が無い')
  const fields = {}
  const others = []
  const typed = (name, source) => { if (otherType.test(source.replace(/\s+#.*$/, '').trim())) others.push(name) }
  const lines = match[1].split('\n')
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i]
    if (!line.trim() || line.startsWith('#')) continue
    const entry = /^([A-Za-z][\w-]*):(?:[ \t]+(.*))?$/.exec(line)
    if (!entry) throw Error(`${i + 2} 行目を読めない`)
    const [, key, rest = ''] = entry
    if (Object.hasOwn(fields, key)) throw Error(`項目の重複: ${key}`)
    const block = []
    while (i + 1 < lines.length && (/^[ \t]/.test(lines[i + 1]) || /^- /.test(lines[i + 1]) || (!lines[i + 1].trim() && block.length))) block.push(lines[++i])
    const value = rest.trim()
    if (/^[|>][-+]?$/.test(value)) {
      const indent = Math.min(...block.filter(l => l.trim()).map(l => /^ */.exec(l)[0].length))
      const parts = block.map(l => l.slice(indent))
      fields[key] = (value[0] === '|' ? parts.join('\n') : parts.join('\n').replace(/([^\n])\n(?=[^\n])/g, '$1 ')).replace(/\n+$/, '')
    } else if (value.startsWith('[')) {
      if (block.length || !value.endsWith(']')) throw Error(`${key} の並びを読めない`)
      fields[key] = value.slice(1, -1).split(',').filter(part => part.trim()).map(scalar)
    } else if (value && !value.startsWith('#')) {
      if (block.some(l => l.trim())) throw Error(`${key} の値が続きの行を持つ`)
      fields[key] = scalar(value)
      typed(key, value)
    } else {
      const items = block.filter(l => l.trim() && !/^\s*#/.test(l))
      if (items.length && items.every(l => /^\s*- /.test(l))) fields[key] = items.map(l => scalar(l.replace(/^\s*- /, '')))
      else {
        fields[key] = {}
        for (const item of items) {
          const pair = /^\s+([^\s:][^:]*):[ \t]+(.+)$/.exec(item)
          if (!pair) throw Error(`${key} の下を読めない`)
          fields[key][pair[1]] = scalar(pair[2])
          typed(`${key}.${pair[1]}`, pair[2])
        }
      }
    }
  }
  const body = text.slice(match[0].length)
  return { fields, others, body, bodyLine: match[0].split('\n').length, raw: match[1] }
}

const safeWord = /^[A-Za-z][A-Za-z0-9 ,._()/-]*$/
const yaml = value => typeof value !== 'string' ? String(value)
  : safeWord.test(value) && !/^(true|false|null|yes|no|on|off)$/i.test(value) && !value.endsWith(' ') ? value : JSON.stringify(value)

// 元の frontmatter の行を保ったまま、末尾に項目を足す。
export function overlayFrontmatter(text, extra) {
  const { raw, body } = parseFrontmatter(text)
  const lines = Object.entries(extra).map(([key, value]) =>
    Array.isArray(value) ? `${key}:\n${value.map(item => `  - ${yaml(item)}`).join('\n')}` : `${key}: ${yaml(value)}`)
  return `---\n${raw}\n${lines.join('\n')}\n---\n${body}`
}

// コードの中を除いた、相対リンクの一覧。[{ line, raw }]
export function links(text) {
  const found = []
  let fence = null
  for (const [i, line] of text.split('\n').entries()) {
    const mark = /^\s*(`{3,}|~{3,})/.exec(line)?.[1]
    if (fence) {
      if (mark && mark[0] === fence[0] && mark.length >= fence.length && !line.trim().slice(mark.length).trim()) fence = null
      continue
    }
    if (mark) {
      fence = mark
      continue
    }
    const plain = line.replace(/(`+)[^`]*?\1/g, '')
    for (const [, raw] of plain.matchAll(/\]\(\s*<?([^)\s>]+)>?(?:\s+"[^"]*")?\s*\)/g)) found.push({ line: i + 1, raw })
    const definition = /^\s{0,3}\[[^\]]+\]:\s*<?([^\s>]+)>?/.exec(plain)
    if (definition) found.push({ line: i + 1, raw: definition[1] })
  }
  return found
}

export const isExternal = raw => /^(https?:|mailto:|#)/i.test(raw)

// リンク先を、パッケージのルートからの相対にする。範囲外と、相対でない書き方は null。
export function resolveLink(from, raw) {
  let path
  try { path = decodeURIComponent(raw.split('#')[0]) } catch { return null }
  if (!path || /^[/~]|[:\\]/.test(path)) return null
  const target = posix.normalize(posix.join(posix.dirname(from), path))
  return target === '..' || target.startsWith('../') ? null : target
}
