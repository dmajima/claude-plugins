// フックの入力の先頭 4 KB を、綴りで読む部品。JSON として読んだ値では見えない、鍵の重なりと、まぎらわしい綴りを見分ける。
// 先頭に収まらない入力は、見えない所に何があるか分からないので、呼び手が止めるか、python の段に回す。
// 文字列は、バイトを 1 文字ずつに当てた形（latin1）で扱う。
import { fold, foldsCase, normalize, windows } from './places.mjs'

const headLimit = 4096
export const headOf = raw => raw.toString('latin1', 0, headLimit)
export const isWhole = raw => raw.length < headLimit
// 記録と入力の中の綴り（latin1 の形）と、ふつうの文字列の行き来
export const toBytes = text => Buffer.from(text).toString('latin1')
export const fromBytes = text => Buffer.from(text, 'latin1').toString()

const s = '[ \\t\\n\\v\\f\\r]*'
const quoted = '"([^"\\\\]*(?:\\\\[^][^"\\\\]*)*)"'
const times = (text, part) => text.split(part, 3).length - 1 // 2 回より多くは数えない

// 文字列の逃がしを戻す。戻すのは \\ と \/ だけ。ほかの逃がしがあれば undefined（読めない綴りとして扱う）。
export function unescaped(text) {
  const value = text.replace(/\\[\\/]/g, pair => pair === '\\/' ? '/' : '\x01')
  return value.includes('\\') ? undefined : value.replaceAll('\x01', '\\')
}

// 骨組み。鍵は @名前:、文字列の値は S、ほかの値は V にして、空白を除く。閉じていない文字列があれば undefined。
function skeleton(text) {
  const rest = text.replaceAll('\\\\', '\x01').replace(/\\[^]/g, '\x01')
  const piece = new RegExp(`"([^"]*)"(${s}:)?|[^"]+`, 'y')
  let shape = ''
  while (piece.lastIndex < rest.length) {
    const found = piece.exec(rest)
    if (!found) return undefined
    const [other, text, colon] = found
    if (text === undefined) shape += other.replace(/[ \t\n\v\f\r]+/g, '').replace(/true|false|null|[-+.eE0-9]/g, 'V')
    else shape += colon ? `@${text.replace(/[^A-Za-z0-9_]/g, '?')}:` : 'S'
  }
  return shape
}
const depthOf = shape => (shape.match(/[{[]/g) ?? []).length - (shape.match(/[}\]]/g) ?? []).length

// tool_input の値から後ろの骨組み。鍵がちょうど 1 回、入力の最上位に無ければ空。
function inputShape(head) {
  const [before, after, more] = (skeleton(head) ?? '').split('@tool_input:', 3)
  return after !== undefined && more === undefined && depthOf(before) === 1 ? after : ''
}

const sessionValue = `"session_id"${s}:${s}"([A-Za-z0-9._-]{1,128})"${s}[,}]`
const firstSession = new RegExp(`^${s}[{]${s}${sessionValue}`)
const keyedSession = new RegExp(`[{,]${s}${sessionValue}`)
const anySession = new RegExp(sessionValue)

// 呼び出しのセッション。先頭の鍵か、最上位にちょうど 1 回ある鍵から取る。取れなければ空。
export function sessionOf(head) {
  const first = firstSession.exec(head)?.[1]
  if (first || times(head, '"session_id"') !== 1) return first ?? ''
  const shape = skeleton(head.slice(0, head.indexOf('"session_id"')))
  return shape !== undefined && depthOf(shape) === 1 ? keyedSession.exec(head)?.[1] ?? '' : ''
}
// セッションの始まりと終わりでは、入れ子の中でも、ちょうど 1 回だけある鍵から取る（封印を掛け直す側）。
export const looseSessionOf = head => firstSession.exec(head)?.[1] ?? (times(head, '"session_id"') === 1 && anySession.exec(head)?.[1] || '')

// 道具の名前。鍵がちょうど 1 回、tool_input より前に無ければ空。
export function toolOf(head) {
  const at = head.indexOf('"tool_input"')
  if (times(head, '"tool_name"') !== 1 || (at >= 0 && at < head.indexOf('"tool_name"'))) return ''
  return new RegExp(`"tool_name"${s}:${s}"([A-Za-z0-9_]{1,64})"`).exec(head)?.[1] ?? ''
}
// 値が英小文字と _ だけの鍵（reason・source）。ちょうど 1 回で、この形でなければ空。
export const wordOf = (head, name) => times(head, `"${name}"`) === 1 && new RegExp(`"${name}"${s}:${s}"([a-z_]{1,32})"`).exec(head)?.[1] || ''

// サブエージェントの呼び出しの印。入れ子の鍵でも、あるとみなす。
export const hasAgent = head => new RegExp(`"agent_id"${s}:`).test(head)

// --- /clear の持ち越しで突き合わせる鍵。決められないときの ? は、どれとも結ぶ（止める側・封印する側）-----------------

function placeOf(head, name) {
  if (times(head, `"${name}"`) !== 1) return undefined
  const found = new RegExp(`[{,]${s}"${name}"${s}:${s}${quoted}`).exec(head)
  return found ? unescaped(found[1])?.replaceAll('\\', '/') : undefined
}
const usable = text => text && !/["\0-\x1f\x7f]/.test(text) ? text : '?'

// 作業フォルダの綴り。リンクは解かない（同じプロジェクトの鍵で結ぶ）。
export function folderKey(head) {
  const path = placeOf(head, 'cwd') ?? ''
  if (!/^(?:[A-Za-z]:)?\//.test(path)) return '?'
  const spelled = path.replace(/^\/([A-Za-z])(?:\/|$)/, '$1:/')
  return usable(spelled.length > 3 ? spelled.replace(/\/$/, '') : spelled)
}
// 会話の記録のフォルダの名前。cd の後の /clear でも、前と後のセッションで同じになる。
export function projectKey(head) {
  const path = placeOf(head, 'transcript_path') ?? ''
  const at = path.lastIndexOf('/projects/')
  const [name, more] = at < 0 ? [] : path.slice(at + '/projects/'.length).split('/', 2)
  return usable(more === undefined ? '' : name)
}
export const sameKey = (a, b) => a === '?' || b === '?' || (foldsCase ? fold(a) === fold(b) : a === b)

// --- 許可名（window-allowlist.json）の照合。迷う綴りは通さない。診断区間の中では python の段が判定する ---------------

// 欄の値。鍵が無ければ undefined、ちょうど 1 回の文字列で、逃がしが \\ だけなら { value }、ほかは null。値の中の \ は \x01 にする。
function fieldOf(head, name) {
  const count = times(head, `"${name}"`)
  if (!count) return undefined
  const value = count === 1 ? new RegExp(`"${name}"${s}:${s}${quoted}`).exec(head)?.[1].replaceAll('\\\\', '\x01') : undefined
  return value === undefined || value.includes('\\') ? null : { value }
}
const unprinted = /[^!-~]/ // 空白・全角空白・BOM など、道具が前後から除き得る文字

// パスの欄の値が、ネットワークや装置の場所を指す綴りでないか。anywhere でなければ、先頭の綴りだけを見る。
function pathOk(head, name, anywhere) {
  const field = fieldOf(head, name)
  if (!field) return field === undefined
  const { value } = field
  if (!windows) {
    // 自動マウントの場所（/net）と、python の段が解いてから見る綴り（. と ..・ホームの ~・前後から除かれ得る文字）
    if (/^\/net(?:\/|$)/i.test(value) || /^~/.test(value) || unprinted.test(value.slice(0, 1)) || /(?:^|[/\x01])\.{1,2}(?:[/\x01]|$)/.test(value)) return false
  }
  if (anywhere) return !/[/\x01](?:\?\?)?[/\x01]/.test(value)
  return !/^[/\x01](?:\?\?)?[/\x01]/.test(value) && /^(?:[A-Za-z]|[/\x01][^/\x01])/.test(value)
}

// Glob の path と pattern を、つないだときの綴り
function globOk(head) {
  const [path, pattern] = ['path', 'pattern'].map(name => fieldOf(head, name))
  if (path === null) return false
  if (!pattern) return pattern === undefined
  const { value } = pattern
  if (!windows) {
    // 根の直下で名前を展開する形と、波括弧の選択肢で上がる形・根から始まる形
    if (path || /^\/[^/]*[\][*?{}()\x01]/.test(value)) return false
    return !value.includes('{') || !/\.\.|[{,]\//.test(value)
  }
  if (!path?.value) return true
  if (unprinted.test(path.value.at(-1)) || unprinted.test(value.slice(0, 1))) return false
  const joined = path.value + (/[/\x01]$/.test(path.value) || /^[/\x01]/.test(value) ? '' : '/') + value
  return !/[/\x01](?:\?\?)?[/\x01]/.test(joined)
}

// 高速許可の道具を、その場で通してよいか。読み取りの道具は、全体が先頭に収まり、サブエージェントの印が無く、パスの欄が上の検査に合うときだけ。
export function quickOk(allow, { tool, head, whole, agent }) {
  if (!allow.fast_path.includes(tool)) return false
  const paths = allow.file_tools[tool]?.paths
  return !paths || (whole && !agent && paths.every(({ key, scope }) => pathOk(head, key, scope === 'any')) && (tool !== 'Glob' || globOk(head)))
}

const entryLimit = 1024
// 命令の bb.sh が、このプラグインの bb.sh と同じ綴りか（区切りとドライブの綴りだけをそろえる）
function entryOk(entry, root, relative) {
  if (!root || entry.length > entryLimit || root.length > entryLimit || /[$`\0-\x1f\x7f]|^~|\/\.{1,2}\//.test(entry)) return false
  const [given, own] = [entry, `${root}/${relative}`].map(normalize)
  if (!/^(?:[A-Za-z]:)?\//.test(own)) return false
  return [given, own].some(path => /^[A-Za-z]:\//.test(path)) ? fold(given) === fold(own) : given === own
}

// tool_input の直下の鍵が、許す鍵の中だけで、重ならないか。入れ子の中は見ない。
function keysOk(shape, allowed) {
  if (shape[0] !== '{') return false
  const seen = []
  let depth = 0
  for (const [part, name] of shape.slice(1).matchAll(/@([^:]*):|[{}[\]]/g)) {
    if (name === undefined) {
      if ('{['.includes(part)) depth++
      else if (depth-- === 0) return part === '}'
    } else if (depth === 0) {
      if (!allowed.includes(name) || seen.includes(name)) return false
      seen.push(name)
    }
  }
  return false
}

// シェルの道具の命令が、このプラグインの bb.sh を form の形で、実行の ID を run にして起こすものか
export function commandOk(allow, { tool, head, whole }, { form, run, root }) {
  const keys = allow.command_tools[tool]?.input_keys
  if (!run || !keys || !whole || times(head, '"tool_input"') !== 1 || times(head, '"command"') !== 1) return false
  const shells = Object.keys(allow.command_tools).join('|')
  const found = new RegExp(`"tool_name"${s}:${s}"(?:${shells})"${s},${s}"tool_input"${s}:${s}[{]${s}"command"${s}:${s}"bash \\\\"([^"\\\\]+)\\\\" ${form}"${s}[,}]`).exec(head)
  return found?.[2] === run && entryOk(found[1], root, allow.entry_relative) && keysOk(inputShape(head), keys)
}

const option = '[{]@label:S(?:,@description:S)?[}]'
const question = `[{]@question:S,@header:S,@options:\\[(?:${option}(?:,${option})*)?\\](?:,@multiSelect:V)?[}]`
const asked = new RegExp(`^[{]@questions:\\[(?:${question}(?:,${question})*)?\\][}][,}]`)
// 封印したセッションの AskUserQuestion。回答の欄と、鍵を隠せる \u の逃がしが無く、問が決まった欄と並びだけのとき。python の段より狭い。
export const askOk = ({ head, whole }) => whole && !/"(?:answers|annotations)"/.test(head) && !head.replaceAll('\\\\', 'X').includes('\\u') && asked.test(inputShape(head))
