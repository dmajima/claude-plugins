// 実走の結果に写す文の伏せ字。値の全体を伏せる。知っている値（環境変数、.env、ログイン状態）は形を変えたものも、知らない値は
// 書かれ方で見分ける。どちらでも分からない値は残るので、手順書は、値を expect や件名に渡さない書き方を求める。
import { typedValues } from './private-files.mjs'

const secretName = /(?:^|_)(?:PASS(?:WORD|WD|PHRASE)?|PW|SECRET|TOKEN|AUTHORIZATION|(?:API)?KEY|CREDENTIALS?)(?:_|$)|_PWD(?:_|$)/i
// 画面の環境や表示の設定が使う名前でもある（XDG_SESSION_CLASS=user など）ので、英字だけの短い語は除く。
const sessionName = /(?:^|_)(?:COOKIE|SESSION)(?:_|$)/i, shortWord = /^[a-z]{1,12}$/i
const accountName = /(?:^|_)(?:USER(?:NAME|ID)?|LOGIN|ACCOUNT|E?MAIL)(?:_|$)/i
// 設定の値に使う語。COOKIE_SECURE=true のような変数で、誤りの文の true まで伏せない。
const plainWord = /^(?:true|false|null|none|undefined|yes|no|on|off|enabled|disabled|default|always|never|lax|strict)$/i
// 環境変数やヘッダーの名前から、伏せる値かどうかを決める。
export function isSecret(name, value) {
  const words = name.replace(/([a-z\d])(?=[A-Z])/g, '$1_').replaceAll('-', '_')
  return !plainWord.test(value) && (secretName.test(words) || sessionName.test(words) && !shortWord.test(value) || accountName.test(words) && value.includes('@'))
}

// 同じ値の、URL・JSON・HTML・JavaScript の中での形。
function forms(given) {
  const value = given.toWellFormed(), code = mark => mark.codePointAt(0).toString(16)
  const json = text => JSON.stringify(text).slice(1, -1)
  const html = quote => value.replace(/[&<>"']/g, mark => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[mark] ?? quote)
  const url = [encodeURIComponent(value), encodeURI(value), String(new URLSearchParams([['', value]])).slice(1), ...(value.includes('#') ? [] : [new URL(`http://x/?${value}`).search.slice(1)])]
  const list = [value, ...url, ...url.map(text => text.replace(/%[0-9A-F]{2}/g, hex => hex.toLowerCase())), html("'"), html('&#39;'), html('&#x27;'),
    value.replace(/['\\]/g, '\\$&'), value.replace(/[&+<>"'`]/g, mark => `\\u${code(mark).toUpperCase().padStart(4, '0')}`)]
  // JSON の中に書かれた文は、もう 1 度 JSON の形になっていることがある。
  return list.flatMap(text => [text, json(text), json(json(text))])
}

function pattern(entries) {
  const values = [...new Set(entries.filter(([name, value]) => value.length >= 4 && isSecret(name, value)).flatMap(([, value]) => forms(value)))]
  // 長い形から先に当てる。短い値は、ほかの語の一部まで伏せないように、単独で現れたものだけを伏せる。
  const parts = values.filter(Boolean).sort((a, b) => b.length - a.length).map(value => value.length < 8 ? `(?<!\\w)${RegExp.escape(value)}(?!\\w)` : RegExp.escape(value))
  return parts.length ? new RegExp(parts.join('|'), 'g') : null
}
const environment = Object.entries(process.env)
let known = pattern(environment)
// ランナーの中で分かった値を足す。[名前, 値] の並び。
export const learn = entries => { known = pattern([...environment, ...entries]) }

const hidden = '********'
const shapes = [
  ...typedValues.map(shape => new RegExp(shape, `${shape.flags}g`)),
  /(\b(?:Bearer|Basic)\s+)[\w.~+/=-]{8,}/gi, /()\beyJ[\w-]{8,}\.[\w-]{8,}(?:\.[\w-]*)?/g, /(:\/\/)[^/\s:@]+:[^/\s@]+(?=@)/g,
  /((?:pass(?:word|wd)?|パスワード|secret|token|トークン|api[_-]?key|authorization|cookie|session(?:_?id)?)\\?["']?\s*[:=]\s*\\?["']?)(?!(?:Bearer|Basic)\s|[^\s;]{0,80}\*{4})[^\s"',;}\\]{4,}/gi
]
// Set-Cookie の値。名前は決めずに、後ろに続く属性で見分ける。属性は、確かめる対象なので残す。
const attribute = '(?:Path|Domain|Expires|Max-Age|HttpOnly|Secure|SameSite|Partitioned|Priority)'
const beforeAttribute = new RegExp(`(?<![^;\\s"'])(?!${attribute}=)[^;\\s"']+(?=;\\s*${attribute}\\b)`, 'gi')
const given = text => text.replace(beforeAttribute, pair => pair.replace(/(?<![\w.!#$%&*+^`|~-])([\w.!#$%&*+^`|~-]+=)(?!\*{4}).+/, `$1${hidden}`))
// Cookie の一覧や、保管した値の一覧では、項目の名前が value になる。
const jar = text => /"(?:httpOnly|sameSite|localStorage)"/.test(text) ? text.replace(/(\\?"value\\?": ?\\?")(?:[^"\\]|\\[^"])+/g, `$1${hidden}`) : text
// 要求の Cookie ヘッダーは、いくつもの値が並ぶ。
const header = text => text.replace(/((?<![\w-])cookie\\?["']?\s*[:=]\s*\\?["']?)([^"'\r\n\\}]+)/gi, (_, head, list) => head + list.replace(/=[^;]*/g, `=${hidden}`))
// 名前の付かないトークン。英字と数字が細かく入れ替わる長い語は、先頭と末尾の 4 文字だけを残す（evidence-policy.md 5.1 の形）。
const random = text => text.replace(/[\w-]{20,}/g, word => (word.match(/[A-Za-z](?=\d)|\d(?=[A-Za-z])/g) ?? []).length < 5 ? word : `${word.slice(0, 4)}****${word.slice(-4)}`)

export function veil(text) {
  const plain = header(jar(given(known ? text.replace(known, hidden) : text)))
  return random(shapes.reduce((rest, shape) => rest.replace(shape, `$1${hidden}`), plain))
}
