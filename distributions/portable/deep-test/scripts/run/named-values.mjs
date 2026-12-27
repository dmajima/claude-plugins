// 名前の後ろにある値（password: …、"token": "…"、?session=… など）の伏せ字。値の始まりと終わりを先に読み、値の全体で決める。
// 残すのは、不合格の理由と分かる語か形に、全体が合うものだけ。迷うものは伏せる。
export const hidden = '********'
const names = 'pass(?:word|wd|code|phrase)?|(?<![a-z])p(?:w|in)(?![a-z])|パスワード|暗証番号|secret|シークレット|token|トークン|認証コード|API ?キー|アクセスキー|api[ _-]?key|authorization|session(?:_?id)?|セッション ?ID|cookie|クッキー'
// 値の前。名前（（確認）などが付いてよい）と区切り（か、かぎ括弧の前）。
const label = `(?:${names})(?:[（(][^()（）\\n]{1,20}[）)])?(?<closed>\\\\*["'\`])?(?:を[\u3040-\u30ff\u3400-\u9fff]{1,10}(?=[^\\S\\n]*[:：]))?[^\\S\\n]*(?:[:：][^\\S\\n]*\\n[^\\S\\n]*(?=[!-~]{8,}[^\\S\\n]*(?:\\n|$))|[:：=＝][^\\S\\n]*|(?=[「『]))`
// 画面の構造の入力欄（名前にだけ引用符が付く）と、操作の記録。引数が 2 つ並ぶとき（fill('#password', '…')）は、2 つ目が値。
const field = `\\b(?:textbox|searchbox|combobox|spinbutton) \\\\*"(?=[^"\\n]{0,120}(?:${names}))[^"\\n]{0,120}"(?: \\[[^\\]\\n]*\\]){0,9}:(?<input> )`
const step = `\\b(?:fill|type|pressSequentially)\\((?:(?:\\\\*'[^'\\n]{0,200}'|\\\\*"[^"\\n]{0,200}"), ?(?=\\\\*["'\`]))?(?<typed>(?=\\\\*["'\`]))`
const head = new RegExp(`${label}|${field}|${step}`, 'giu')

// --- 値の範囲 ------------------------------------------------------------------------------------------------

// 引用符は、後ろに区切りか日本語が続くときだけ、値を閉じる（Summer'26 の ' は、値の途中）。
const delimiter = '[\\s,;:)\\]}>&|./\\\\"\'`\\u3000-\\uffef]'
const closing = new RegExp(delimiter, 'u'), closes = (text, at) => at >= text.length || closing.test(text[at])
// 引用符の無い値。空白と日本語の前まで。詰めて書いた、次の項目や引数（,name: や &name= や ;name=）の前でも終わる。
const run = new RegExp(`(?:[^\\s"'\`\\\\,;&\\u3000-\\uffef]|[,;&](?!["'\`]?[\\w.-]{1,40}["'\`]?[:=])|["'\`](?!${delimiter}|$)|\\\\+(?![\\\\"'\`]))+`, 'uy')

// 日本語の語に、4 桁からの数を付けた値（日付の「年」のように、後ろに日本語が続くものは除く）。
const numbered = /[\u3040-\u30ff\u3400-\u9fff]{2,20}\d{4,}[!-~]*(?![\u3040-\u30ff\u3400-\u9fff])/uy

function readRun(text, from) {
  run.lastIndex = numbered.lastIndex = from
  return (run.exec(text) ?? numbered.exec(text))?.[0] ?? ''
}
// 閉じる引用符の位置。開いたときと同じ数の \ が付いたもの。無ければ end。
function readQuoted(text, from, opening, end) {
  const quote = { '「': '」', '『': '』', '（': '）' }[opening] ?? opening.at(-1), escaped = opening.length - 1
  for (let at = from; (at = text.indexOf(quote, at)) >= 0 && at < end; at++) {
    let slashes = 0
    while (text[at - 1 - slashes] === '\\') slashes++
    if ((escaped ? slashes === escaped : slashes % 2 === 0) && closes(text, at + 1)) return at - escaped
  }
  return end
}

// --- 残してよいもの --------------------------------------------------------------------------------------------

// 不合格の理由に使う語。1 つも無い文と、知らない語で始まる文は、値とみなす。
const reasonWords = new Set(`required optional missing empty blank null none undefined nan true false yes no valid invalid expired active inactive idle enabled disabled
  locked unlocked revoked rejected accepted denied forbidden unauthorized unauthenticated authenticated anonymous pending closed started stopped ended terminated created
  updated deleted removed changed unchanged unset present absent found error failed failure fails success unknown mismatch mismatched match matches matched same different
  wrong incorrect bad weak http strong short long shorter longer small smaller large larger greater min max minimum maximum length least most exceeded exceeds limit format
  type string number boolean object array character characters char chars letter letters digit digits numbers uppercase lowercase symbol symbols special must should
  cannot cant not dont doesnt isnt allowed taken expected received malformed timeout logged signed refreshed issued connected disconnected online offline focus hover checked visible hidden
  enter please provide choose select confirm bearer basic digest jwt httponly secure samesite lax strict path domain expires partitioned priority
  common similar numeric alphabetic alphanumeric guessable predictable size reused recently compromised breached leaked blacklisted blocklisted blocked banned suspended dictionary strength policy rotated`.split(/\s+/))
const otherWords = new Set(`a an the this that it its your you my is are was were be been has have had do does did can could may might will would use used using try again and
  or but with without of for to from in into on at by as if only one two three too very more less than equal already other another new old current previous field value
  input user name email id login log out sign session sessions token tokens cookie cookies password passwords passwd secret key code credentials credential auth
  authentication authorization api access refresh server client request response message validation err http https contain contains include includes consist between after
  before until up grant scope signature audience issuer csrf nonce algorithm same_site max age these those our records entirely username`.split(/\s+/))
const isKnown = word => [reasonWords, otherWords].some(set => set.has(word.toLowerCase()))
// つないだ語（too_short・validation.required・HttpOnly/Secure・TokenExpired）を分ける。
const parts = token => token.split(/[._/|,:+-]/).flatMap(part => isKnown(part) ? [part] : part.split(/(?<=\p{Ll})(?=\p{Lu})/u))
const isNumber = text => /^[<>=≥≤~]*\d{1,3}(?:[-~/]\d{1,3})?\+?$/.test(text), japanese = /[\u3040-\u30ff\u3400-\u9fff]/
const tokens = text => text.replace(/\(s\)/g, 's').split(/[\s\u3000-\uffef]+/).map(token => token.replace(/^[("'`[{<]+|[)"'`\]}>.,:;!?]+$/g, '').replace(/['’]/g, '')).filter(Boolean)
const isPlain = token => isNumber(token) || /^(?:\p{L}+|\d{1,3})(?:[._/|,:+-](?:\p{L}+|\d{1,3}))*$/u.test(token)
// 理由の文か。whole なら、文の全ての語が、英字だけの語か短い数であることも見る。
function isReason(text, whole) {
  const list = tokens(text)
  if (!list.length) return true
  if (whole && !list.every(isPlain) || !isNumber(list[0]) && !(isPlain(list[0]) && parts(list[0]).every(part => /^\d*$/.test(part) || isKnown(part)))) return false
  return japanese.test(text) || list.flatMap(parts).some(part => reasonWords.has(part.toLowerCase()))
}
// 値の代わりに出る不具合の現れ方（[object Object]、置き換えられなかった {{token}}）。
const symptom = /^(?:(?:\[|%5B)object(?:(?: |%20|\+)\w+(?:\]|%5D))?|\$?(?:\{|%7B){1,2} ?[a-z_.]+ ?(?:\}|%7D){1,2})$/i
// 値にならない形。日時・割合・版・伏せた表示・Cookie の属性・HTML の部品。
const shape = new RegExp(`^(?:${[
  /\d{4}[-/]\d{1,2}[-/]\d{1,2}(?:T[\d:.]+Z?)?/,
  /\d{1,2}:\d{2}(?::\d{2})?/,
  /\d{1,3}%/,
  /v?\d+(?:\.\d+){2,3}(?:-[a-z]+)?/,
  /[●•＊・]+/,
  /(?:Path|Domain|Max-Age|Expires|SameSite|Priority)=\S*/,
  /<\/?(?:input|button|label|select|textarea|form|div|span|br)(?:[/>].*)?/
].map(part => part.source).join('|')})$`, 'i')
// 引用符の付いた名前の後ろで、引用符の付かないもの（差分と JSON の、文字列でない値）。型の名前には、中身が続く。
const literal = /^(?:null|undefined|true|false|NaN|-?Infinity|-?\d{1,7}(?:\.\d+)?|-?\d+n|\d{4}-\d\d-\d\dT[\d:.]+Z|Any<\w+>|Anything|Symbol\(.*|\[(?:Function|\w*Error|Circular|Getter|Setter)\b.*|\/.*\/[a-z]*|[{[](?:["'\\{[\d].*)?)$/s
// 数でも値になる名前。
const numeric = /^(?:p(?:ass|in|w)|パスワード|暗証番号|認証コード)/i
// 値にならない形か。literally は、引用符の付いた名前の後ろで、値に引用符が付かないときの、名前。
function isShape(value, rest, literally) {
  if (shape.test(value) || /^\d{1,5}[^\S\n]?(?:文字|桁|字|分|秒|時間|日|回|円|件|個|名|人)/.test(rest)) return true
  if (!literally) return false
  return literal.test(value) && !(numeric.test(literally) && /^\d{4,}$/.test(value)) || /^[A-Z][A-Za-z]+$/.test(value) && /^ ?[{[("/]/.test(rest.slice(value.length, value.length + 2))
}
// 理由の文に混ざる、値らしい語（無効な値です（…）など）。
const isValue = word => word.length >= 8 && /[A-Za-z]/.test(word) && /[\d!$%^&*?]/.test(word) && !isPlain(word) && !shape.test(word) && !/^[A-Z]{2,10}[-_]\d{1,6}$/.test(word)
const again = new RegExp(`(?:${names})\\\\*["'\`]?[^\\S\\n]*[:：=＝「『]`, 'iu')
const isMasked = value => /^.{0,4}\*{4,8}.{0,4}$/su.test(value)

// --- 伏せる --------------------------------------------------------------------------------------------------

// JSON の入れ物（{…} と […]）の中の、括弧・項目の名前・文字列。
const box = /^(?:[{[] ?){1,3}\\*"/, item = /[{}[\]]|\\*"(?:(?<key>(?:[^"\\\n]|\\+[^"\\])*)\\*" ?:|(?<word>(?:[^"\\\n]|\\+[^"\\])*)(?:\\*"|$))/dg
// 中身が値になる項目と、値にならない項目。ほかの項目は、値らしい語だけを伏せる。
const valued = /^(?:id|value|data|raw|access|refresh|hash|hex|sid|jwt|current|previous|old|new)$/i
const open = /^(?:(?:user|account|member|customer|tenant|org)[\w-]*|name|e?mail|role|scope|plan|locale|lang|theme|path|domain|url|type|status|message|expires\w*|\w*_?at)$/i

const attribute = /^(?:Path|Domain|Expires|Max-Age|HttpOnly|Secure|SameSite|Partitioned|Priority)$/i
// Cookie と Set-Cookie のヘッダー。名前と値の組が並ぶ。属性と、消した印（空と deleted）は残す。値の末尾の = は、組の = とみない。
const emptied = /^[a-z]{1,12}(?:[._-][a-z]{1,12}){0,3}=(?=;|$)/i
const pair = /(?<![^\s=;,"'\u3000-\uffef])([^\s=;,"'\u3000-\uffef]+)=(?!=*(?:[\s;,&"'`\\)\]}>|…\u3000-\uffef]|\*{1,3}(?!\*)|\.+(?:\s|$)|$))("[^"]*"|[^\s;"\u3000-\uffef]+)/u, pairs = new RegExp(pair, 'gu')
const hidePairs = text => text.replace(pairs, (all, name, value) => attribute.test(name) || /^deleted,?$/.test(value) || isMasked(value) ? all : `${name}=${hidden}`)

export function hideNamed(text) {
  let out = '', done = 0, line = -1, seen = 0
  const hide = (from, to, by = hidden) => { out += text.slice(done, from) + by; done = head.lastIndex = to }
  head.lastIndex = 0
  for (let found; (found = head.exec(text));) {
    let from = head.lastIndex
    if (line < from) line = text.indexOf('\n', from) < 0 ? text.length : text.indexOf('\n', from)
    const { closed, input, typed } = found.groups, equals = /[=＝]\s*$/.test(found[0]), opening = /^\\*["'`「『（]/.exec(text.slice(from, from + 8))?.[0], bare = !opening && !input
    // 名前が : で終わる部品（getByLabel('Password:').first() など）。引用符は、名前を閉じるもの。
    if (opening && !closed && /[:：]$/.test(found[0]) && /^[\s,;)\]}]?$/.test(text.slice(from + opening.length, from + opening.length + 1))) continue
    if (bare && box.test(text.slice(from, from + 12))) {
      let depth = 0, key = ''
      item.lastIndex = Math.max(from, seen)
      for (let part; (part = item.exec(text)) && part.index < Math.min(line, from + 4000);) {
        const { word } = part.groups
        seen = item.lastIndex
        depth += { '{': 1, '[': 1, '}': -1, ']': -1 }[part[0]] ?? 0
        key = part.groups.key ?? key
        if (word?.length >= 4 && !isMasked(word) && (!key || valued.test(key) ? !shape.test(word) && !isReason(word, true) : isValue(word) && !open.test(key))) hide(...part.indices.groups.word)
        if (depth <= 0) break
      }
      continue
    }
    const begin = from + (opening?.length ?? 0)
    // 入力欄の値は、行の終わりまで。\n と書かれた改行も、行の終わりとみる。
    let [rest] = text.slice(begin, input ? line : Math.min(line, begin + 200)).split(/\\n/)
    let value = opening ? text.slice(begin, readQuoted(text, begin, opening, line)) : input ? rest.replace(/(?<!\\)\\*"$/, '') : readRun(text, from)
    if (/^(?:cookie|クッキー)/i.test(found[0]) && (pair.test(value) || emptied.test(value))) {
      const list = opening ? value : /^[^\n"`]*/.exec(text.slice(from, line))[0]
      hide(begin, begin + list.length, hidePairs(list))
      continue
    }
    if (bare && !symptom.test(value)) value = value.replace(/[,;|)\]}]+$/, '')
    // 認可の方式の名前（Bearer など）が先にあれば、その後ろを見る。
    const scheme = (/^authorization/i.test(found[0]) ? /^(?:Bearer|Basic|Digest|Token)\s+/i : /^(?:Bearer|Basic|Digest)\s+/i).exec(opening ? value : rest)?.[0]
    from = begin + (scheme ? scheme.length : 0)
    if (scheme) [value, rest] = [opening ? value.slice(scheme.length) : readRun(text, from), rest.slice(scheme.length)]
    // 操作の記録と、パスワードの入力欄には、入れた値がそのまま出る。= の後ろも、変数の中身が出る所なので、理由の文とはみない。
    const always = typed !== undefined || input && /pass|パスワード|暗証番号|認証コード/i.test(found[0])
    if (isMasked(value) || symptom.test(value) || !always && (equals ? /^(?:null|undefined|true|false|NaN|deleted)$/.test(value) : isShape(value, rest, bare && closed && found[0]))) continue
    const told = !always && !equals, sentence = bare ? rest.split(/["`]/)[0] : value
    if (value.length < (always ? 1 : 4) || told && value.length <= 300 && isReason(sentence, !bare)) {
      // 理由の文に混ざる値。次の名前の前まで
      for (const { 0: word, index } of told && bare ? sentence.split(again)[0].matchAll(/[!-'*-~]+/g) : []) {
        if (isValue(word.replace(/[.,:;!?\])}>]+$/, ''))) hide(from + index, from + index + word.length)
      }
      continue
    }
    hide(from, from + value.length)
  }
  return out + text.slice(done)
}
