// 実走の結果に写す文の伏せ字。値の全体を伏せる。知っている値（環境変数、.env、ログイン状態）は形を変えたものも、知らない値は
// 書かれ方で見分ける。どちらでも分からない値は残るので、手順書は、値を expect や件名に渡さない書き方を求める。
import { typedValues } from './private-files.mjs'

const secretName = /(?:^|_)(?:PASS(?:WORD|WD|PHRASE)?|SECRET)\d*(?:_|$)|(?:^|_)PW_?\d*$|_PWD\d*(?:_|$)/i
// 種類や期限の設定と、道具の設定にも使う名前（TOKEN_TYPE・SESSION_LIFETIME・XDG_SESSION_CLASS・PW_ENV など）。英字だけの短い語と、短い
// 数は除く。
const sharedName = /(?:^|_)(?:TOKEN|AUTHORIZATION|(?:API)?KEY|CREDENTIALS?|COOKIE|SESSION)\d*(?:_|$)|^PW_/i, shortSetting = /^(?:@?[a-z]{1,12}|\d{1,8})$/i
const accountName = /(?:^|_)(?:USER(?:NAME|ID)?|LOGIN|ACCOUNT|E?MAIL)(?:_|$)/i
// 設定の値に使う語と、認証を含まない場所。COOKIE_SECURE=true や TOKEN_URL=/oauth/token のような変数で、誤りの文の true や場所まで伏せない。
const plainWord = /^(?:true|false|null|none|undefined|yes|no|on|off|enabled|disabled|default|always|never|lax|strict|password)$/i
const place = /^(?:https?:\/\/[\w.:[\]-]+|\.{0,2}(?=\/))(?:\/[a-z\d._-]*(?:[A-Z][a-z\d._-]+)*)*$/
// 環境変数やヘッダーの名前から、伏せる値かどうかを決める。
export function isSecret(name, value) {
  const words = name.replace(/([a-z\d])(?=[A-Z])/g, '$1_').replaceAll('-', '_')
  // パスワードは / で始まることもあるので、2 段より浅い場所は、場所とみなさない。
  if (plainWord.test(value) || place.test(value) && (!secretName.test(words) || /^https?:|\/[^/]+\//.test(value))) return false
  return secretName.test(words) || sharedName.test(words) && !shortSetting.test(value) || accountName.test(words) && value.includes('@')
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
// cookie の後ろに名前と値の組が並ぶ形は、下の header が扱う。
const named = '(?:pass(?:word|wd)?|(?<![a-z])pw(?![a-z])|パスワード|暗証番号|secret|シークレット|token|トークン|認証コード|api[ _-]?key|authorization|cookie(?![\\\\"\'\\s:：=]{1,9}[\\w.!#$%*+^`|~-]{1,80}=)|session(?:_?id)?|セッション ?ID)'
// 値の 1 文字。引用符と区切りと、日本語の文の前で終わる。
const mark = '[^\\s"\',;}\\\\\\u3000-\\uffef]'
// 名前の後ろにあっても、不合格の理由なので残すもの。全体が、文字だけの短い語（required・too_short・HttpOnly/Secure など）か、文字数の範囲
// になっているもの。画面の部品の始まり。部品の名前を閉じた後（getByLabel('Password:').first() など）。
const reason = `(?:(?:\\p{L}{1,12}(?:[._/|]\\p{L}{1,12}){0,8}|\\d{1,3}[-~]\\d{1,3})[.)\\]]{0,3}(?!${mark})|</?[a-z]|[)\\]])`
// 差分と JSON で、引用符の付かないもの。数・日時、型の名前（Any<String>・Object {・StringContaining "…" など）、[Function …]、正規表現。
const literal = '(?:-?\\d[\\d.eE+:TZn-]*(?![\\w-])|[\\p{L}_$][\\w$]*(?=<\\w+>| ?[{[("/])|[[/])'
// 名前と値の間。= の後（URL など）は、語も伏せる。
const between = `(?:\\\\?["']\\s*:\\s*(?:\\\\?["'](?!${reason})|(?!${reason}|${literal}))|\\s*[:：]\\s*\\\\?["']?(?!${reason})|\\\\?["']?\\s*[=＝]\\s*\\\\?["']?(?!(?:null|undefined|true|false|NaN|deleted)(?![\\w-])))`
const value = `(?!(?:Bearer|Basic)\\s|[^\\s;]{0,80}\\*{4})${mark}{4,}`
const shapes = [
  ...typedValues.map(shape => new RegExp(shape, `${shape.flags}g`)),
  /(\b(?:Bearer|Basic)\s+)(?!(?:authenticat|authoriz|credential|challenge)[a-z]*(?![\w.~+/=-]))[\w.~+/=-]{8,}/gi, /()\beyJ[\w-]{8,}\.[\w-]{8,}(?:\.[\w-]*)?/g, /(:\/\/)[^/\s:@]+:[^/\s@]+(?=@)/g,
  new RegExp(`(${named}${between})${value}`, 'giu'),
  // 画面の構造では、名前にだけ引用符が付く。
  new RegExp(`(\\b(?:textbox|searchbox|combobox|spinbutton) \\\\?"[^"\\n]{0,80}${named}[^"\\n]{0,80}"(?: \\[[^\\]\\n]*\\]){0,9}: \\\\?"?)(?!${reason})${value}`, 'giu')
]
// Set-Cookie の値。名前は決めずに、後ろに続く属性で見分ける。属性は、確かめる対象なので残す。
const attribute = '(?:Path|Domain|Expires|Max-Age|HttpOnly|Secure|SameSite|Partitioned|Priority)'
const beforeAttribute = new RegExp(`(?<![^;\\s"'])(?!${attribute}=)[^;\\s"']+(?=;\\s*${attribute}\\b)`, 'gi')
const given = text => text.replace(beforeAttribute, pair => pair.replace(/(?<![\w.!#$%&*+^`|~-])([\w.!#$%&*+^`|~-]+=)(?!\*{4}|deleted$).+/, `$1${hidden}`))
// Cookie の一覧や、保管した値の一覧では、項目の名前が value になる。
const jar = text => /"(?:httpOnly|sameSite|localStorage)"/.test(text) ? text.replace(/(\\?"value\\?": ?\\?")(?:[^"\\]|\\[^"])+/g, `$1${hidden}`) : text
// Cookie と Set-Cookie のヘッダーには、名前と値の組が並ぶ。属性（Cookie: SameSite=Lax など）と、消した印は残す。
const isAttribute = new RegExp(`^\\s*${attribute}=`, 'i'), ofPair = pair => isAttribute.test(pair) ? pair : pair.replace(/=(?!deleted\s*$).+/s, `=${hidden}`)
const header = text => text.replace(/(cookie\\?["']?\s*[:=]\s*\\?["']?)([^"'\r\n\\}]+)/gi, (_, head, list) => head + list.split(';').map(ofPair).join(';'))
// 名前の付かないトークン。英字と数字か、大文字と小文字が細かく入れ替わる長い語は、先頭と末尾の 4 文字だけを残す（evidence-policy.md 5.1
// の形）。数字が無く、大文字の後ろが必ず小文字の語は、toBeGreaterThanOrEqual のような識別子なので残す。
const count = (word, shape) => (word.match(shape) ?? []).length
const isRandom = word => count(word, /[A-Za-z](?=\d)|\d(?=[A-Za-z])/g) >= 5 || /\d|[A-Z](?![a-z])/.test(word) && count(word, /[a-z](?=[A-Z\d])|[A-Z](?=[a-z\d])|\d(?=[A-Za-z])/g) >= word.length * 0.37
const random = text => text.replace(/[\w-]{20,}/g, word => isRandom(word) ? `${word.slice(0, 4)}****${word.slice(-4)}` : word)

export function veil(text) {
  const plain = header(jar(given(known ? text.replace(known, hidden) : text)))
  return random(shapes.reduce((rest, shape) => rest.replace(shape, `$1${hidden}`), plain))
}
