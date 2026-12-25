// What stands in the cells of a table: the name of a column or of a row, and the words that may be values.
import { aspect, isNoted, isSaidInstead, isSecret, isWhere, keyword, looksMade, plainly, secrecy } from './secrets.mjs'

// A longer cell is a text, or one value without a blank.
const LONG = 300
export const isFilled = cell => /[^\s*_`"']/.test(cell)
export const filled = cells => cells.filter(([, cell]) => isFilled(cell)).length

// The same names stand above every row, and often in every row. So what was found out about a cell is kept for the next one like it.
function kept(work) {
  const known = new Map()
  return text => {
    if (text.length > LONG) return work(text)
    if (!known.has(text)) { if (known.size > 4000) known.clear(); known.set(text, work(text)) }
    return known.get(text)
  }
}

// ---- What a column or a row is about, by its name
const tags = /<\/?(?:a|b|code|del|div|em|font|i|ins|li|ol|p|s|small|span|strong|u|ul)\b[^<>]*>/gi, breaks = /<br\s*\/?>/gi
// "**パスワード**<br>（初期）※", "【パスワード】" and "パス ワード" are names of a password.
export const clean = kept(cell => cell.length > LONG ? '' : plainly(cell.replace(/\s*<br\s*\/?>\s*(?=[（(])/gi, ' ').replace(breaks, '/').replace(tags, '').replace(/\*\*|`/g, '')).trim().replace(/^[*_`"'「『〔【<[]+/, '').replace(/[\s*_`"'」』〕>:※†]+$/, '')
  .replace(/^([^【】〔〕[\]]*)[】〕\]]$/, '$1').replace(/\s*[【〔[]([^【】〔〕[\]]*)[】〕\]]?$/, '($1)').replace(/(?<=[^\x00-\x7f])\s+(?=[^\x00-\x7f])/g, ''))
const withoutNote = name => name.replace(/\s*\([^()]*\)$/, ''), headed = (...patterns) => kept(cell => { const name = withoutNote(clean(cell)); return patterns.some(pattern => pattern.test(name)) })
// 「パスワードの値」 and "password value" are the password.
const valued = /(?<=.)(?:の?(?:設定|初期|現在の?)?(?:値|文字列)|\s(?:value|string))$/i
export const levelOf = given => { const name = given.replace(valued, ''); return /^(?:PWD|pass)$/i.test(withoutNote(name)) ? 3 : name === 'パス' ? 1 : /\b(?:to|must|should|will|can|cannot|not) pass$/i.test(name) ? 0 : secrecy(name) }
// Whoever logs in, and where: such a word is no secret.
const identity = /(?:^|[^A-Za-z])(?:id|uid|user|login|account|e?-?mail|url|host)$|(?:user|login)_?(?:name|id)$|(?:ユーザー?|ログイン|アカウント|メール|アドレス|名)$/i
const between = /\s*(?:[/・&+:,、|]|\bor\b|\band\b|と)\s*/, together = /(?:ログイン|サインイン|アカウント|認証|接続)情報$|(?:basic|digest|ベーシック)\s?認証$|^(?:login|account|access|auth)\s?info(?:rmation)?$|^credentials?$/i
export const isWhose = cell => identity.test(clean(cell))
// Without such a word nothing in a row speaks of a secret.
export const isTelling = text => keyword.test(text) || /情報|認証|パス|info/i.test(text)
// `levels`: one of each thing that the name speaks of. The cell of "ID/PW" holds them in the same order. `isLogin`: "ログイン情報" does not tell which. `isLoose`: "ID PW" may be one name as well. `isPass`: numbers and results of tests may stand there.
export const topicOf = kept(cell => {
  if (!isTelling(cell)) return { levels: [0] }
  const name = clean(cell), [, outer, inner] = /^(.*?)\s*\(([^()]+)\)$/.exec(name) ?? [, name]
  for (const words of [inner, outer]) {
    const parts = words?.split(between) ?? [], levels = parts.map(levelOf), most = Math.max(...levels)
    // 「旧/新パスワード」
    if (parts.length > 1 && most > 0) return { levels: parts.map((part, k) => /^(?:旧|新|現|old|new)$/i.test(part) ? most : levels[k]) }
  }
  if (inner && identity.test(outer)) return { levels: [0, levelOf(inner)] }
  const [first, second] = outer.split(/[\s-]+/)
  if (second && /ID$|名$|メール/i.test(first)) return { levels: [0, levelOf(second)], isLoose: true }
  return { levels: [levelOf(name)], isLogin: together.test(outer), isPass: isPass(cell) }
})
export const isSecretTopic = ({ levels, isLogin }) => isLogin || levels.some(Boolean)
// "PASS" is a password, or the result of a test. Then others say "FAIL".
export const isPass = headed(/^pass(?:ed)?$/i), isFailing = headed(/^(?:fail(?:ed|ures?)?|ng|skip(?:ped)?|warn(?:ings?)?|pending|blocked|失敗|不合格|保留|reject(?:ed)?|approved?|conditional.*|needs .*)$/i), isJudged = headed(/^(?:results?|status|verdict|outcome|結果|判定|評価|合否)$/i)
const isCounted = headed(/^(?:total|tests?|cases?|count|duration|coverage|rate|合計|総数|件数|実行数|所要時間|カバレッジ)$/i)
// Who gets in. The ID of a screen and the name of a table log in nowhere.
const isVisitor = headed(/^(?:(?:ログイン|ユーザー?|利用者|会議|ミーティング|meeting|login|user|account|zoom|teams|guest)?[ _-]?(?:ID|名)|uid|user(?:[_ ]?(?:id|name))?|login(?:[_ ]?(?:id|name))?|account(?:[_ ]?(?:id|name))?|ログイン|ユーザー?|アカウント|利用者|メール(?:アドレス)?|e?-?mail(?: address)?|SSID|ネットワーク名)$/i)
// 「未設定」 and 「別途メール」 stand where a value would stand, and name nothing.
export const isAbsent = headed(/^(?:未|別途|別紙|同上|同左|非公開|なし$|無し$|要確認|変更済|初期値の|後日)/)
// Beside "ID" it is a password, and short numbers below it count. So is 「パス」, which means the path of a file elsewhere.
// A list of secrets begins with them and tells where each one lies. Then their names stand below "Secret": "| Secret | Stored in | Rotation |"
const isKept = cell => /^(?:secrets?|tokens?|keys?|api keys?|credentials?|シークレット|トークン|(?:API)?\s?キー|秘密情報|認証情報)$/i.test(clean(cell)), isPlaceOf = cell => /\b(?:stored|location|where|place)\b|場所|保管|置き場/i.test(clean(cell))
export const topicsOf = cells => {
  if (isKept(cells.find(([, cell]) => isFilled(cell))?.[1] ?? '') && cells.some(([, cell]) => isPlaceOf(cell))) return cells.map(([, cell]) => isKept(cell) ? { levels: [1] } : topicOf(cell))
  const isCount = cells.some(([, cell]) => isFailing(cell)), isSomebody = cells.some(([, cell]) => isVisitor(cell)), isResult = !isSomebody || cells.some(([, cell]) => isCounted(cell))
  return cells.map(([, cell]) => isSomebody && clean(cell) === 'パス' ? { levels: [3] } : !isPass(cell) ? topicOf(cell) : isCount ? { levels: [0] } : { ...topicOf(cell), isPass: isResult })
}
// Whatever stands below such a name, or beside it in the same row, is the name of something as well: "login_password" in the column 「物理名」
export const isNamer = headed(/^(?:(?:物理|論理|列|カラム|項目|変数|属性|キー|パラメータ|引数|フィールド)名?|(?:db|テーブル)?\s?(?:カラム|列)名?|環境変数|セレクター?|プロパティ|(?:[a-z]+[_ ])?(?:name|key|id|field|column|variable|var|param(?:eter)?|property|attribute|selector)s?)$/i)

// Names that stand above columns everywhere
const common = /^(?:(?:id|no\.?|#|name|user|login|account|e?-?mail|tel\.?|phone|fax|host|server|port|ur[il]|ip|address|role|type|kind|category|notes?|memo|remarks?|comments?|status|state|region|env(?:ironment)?|stage|db|database|schema|service|site|system|app(?:lication)?|project|group|team|dep(?:artmen)?t|owner|description|purpose|permissions?|scope|use|usage|date|age|amount|bucket)|(?:(?:user|login|account|first|last|full|host|server|db|site|service|system|project|group)[_ ]?)?(?:id|name)|(?:e?-?mail|ip) address|\w+_(?:id|no|at|on|by|name|date|time|type|flg|flag|count))$/i
const nouns = /(?:番号|氏名|名前?|名称|ユーザー?|ログイン|アカウント|メール|アドレス|電話|環境|ホスト|サーバー?|接続先|ポート|権限|ロール|役割|部署|所属|担当者?|用途|備考|メモ|説明|種別|種類|区分|分類|状態|ステータス|日付?|期限|システム|サイト|サービス|管理者|利用者|拠点|店舗|会社|画面|項目|値|内容|設定|コード)$/
// "shopDB", "user_id" and "会員ID". A generated word may end with such letters by chance.
const short = /(?:^|[^A-Za-z\d]|[a-z\d](?=[A-Z]))(?:I[Dd]|id|N[Oo]\.?|no\.?|DB|Db|db|URL|Url|url)$|^[A-Z_]+(?:ID|NO|DB|URL)$/
export const isCommon = headed(common, nouns, short), isJapanese = cell => /[^\x00-\x7f]/.test(clean(cell))
// Names hold no dates, addresses and generated words. "b2b_flg" and "md5sum" are names, although letters and digits are mixed in them. Many capitals among small letters belong to no name.
export const isData = kept(cell => { if (cell.length > LONG) return true; const text = withoutNote(clean(cell)); return /^\d[\dA-F]*$|^[\d.,:/\s-]*\d[\d.,:/\s-]*$/.test(text) || /@|:\/\/|(?:\S+\s+){4}/.test(text) || text.split(/\s+/).some(word => looksMade(word) && !(/^[A-Za-z]+(?:\d{1,3}[A-Za-z]*){0,2}(?:[._-][A-Za-z]*\d{0,3}[A-Za-z]*)*$/.test(word) && word.replace(/\D/g, '').length < 5 && (!/[a-z]/.test(word) || word.replace(/[^A-Z]/g, '').length < 4))) })
// A comma may stand in any sentence and in any program. The cells of a list are plain words, with a note at most.
export const isPlain = cell => !/[:=()[\]{}<>'";*&]|(?<!^no)\.$|_$/i.test(plainly(cell.trim().replace(/^"(.*)"$/, '$1').replace(/[*※]$/, '')).replace(/(?:\s+\([^()"'`=]*|(?<=[^\x00-\x7f])\([^()"'`=]*|\([^()\x00-\x7f][^()"'`=]*)\)$|(?:\s+|(?<=[^\x00-\x7f]))[[【〔][^[\]【】〔〕"'`=]*[\]】〕]$/, ''))
// "PASSWORD  NOT NULL" and "password | varchar(255) | …" describe one column. Such a row names no others, even where nothing is left of the rows above it.
const isTrait = cell => /^(?:(?:not )?null|nullable|(?:n?var)?char(?:acter)?2?(?: varying)?(?:\(.*\))?|(?:big|small|tiny)?int(?:eger)?(?:\(\d+\))?|bool(?:ean)?|string|object|array|timestamp\b.*|(?:number|numeric|decimal)\(.*\)|primary key|unique|pk|fk|text(?:box|area)?|input|checkbox|radio|select|dropdown|必須|任意|不可)$/i.test(clean(cell))
export const isDescribed = cells => cells.some(([, cell]) => isTrait(cell))
// Beside the name of a field one column may hold the value, or name the place that it belongs to. Others tell the type, what it is for, or who changed it when.
export const isPlace = headed(/(?:値|例|設定)$|^(?:(?:設定|登録|入力|記載)?内容|入力|サンプル|デフォルト|バリュー|values?|default(?: value)?|current|examples?|sample|本番|検証|開発|ステージング|プロダクション|テスト|ローカル|共通|旧|新|次期|現[行在状]?|(?:変更|修正|移行|更新)[前後]|prod(?:uction)?|prd|stag(?:e|ing)|stg|dev(?:elopment)?|test|local|qa|uat|old|new|before|after|\d{1,3}|[a-z]{2,8}\d{1,3}|.+(?:環境|店|社|用|系|号機|拠点|サーバー?|server|env))$/i)
export const isTold = headed(aspect, /^(?:(?:データ)?型|種類|形式|書式|説明|備考|用途|規則|必須|文字数|画面|(?:列|変数|項目|物理|論理)名|メモ|コメント|担当者?|注意|補足|コミット|チケット|メソッド|テーブル|ファイル|クラス|関数|ポート|commit|revision|ticket|issue|method|table|file|class|function|port|in|(?:data ?)?type|format|description|notes?|memo|comments?|remarks?|required|nullable|null\??|rules?|length|桁数?)$/i)

// "旧: …" in a column of remarks
export const isFormer = cell => /(?:旧|新|元|前回|以前|変更[前後]|初期|仮|\b(?:old|new|previous|former|initial))\s*[:：]\s*[!-~]/i.test(cell)
export const isLabel = headed(/(?:項目|名称?|キー|変数|設定|パラメータ|種別|種類|区分|分類|属性|対象|情報)$|(?:^|[\s_])(?:key|name|param(?:eter)?|setting|variable|field|property|option|item|type|kind)s?$/i)

// ---- The words of a cell that may be values
const pairs = [['`', '`'], ['"', '"'], ["'", "'"], ['~~', '~~'], ['**', '**'], ['__', '__'], ['*', '*'], ['「', '」'], ['『', '』'], ['【', '】'], ['（', '）'], ['(', ')'], ['[', ']'], ['{{', '}}'], ['<', '>']]
// Where a value begins and ends, without the blanks and the marks around it
function peeled(text) {
  let from = 0, to = text.length
  for (;;) {
    while (from < to && /\s/.test(text[from])) from++
    while (to > from && /\s/.test(text[to - 1])) to--
    const pair = pairs.find(([open, close]) => {
      if (to - from <= open.length + close.length || !text.startsWith(open, from) || !text.endsWith(close, to)) return false
      return !text.slice(from + open.length, to - close.length).includes(close)
    })
    if (!pair) return [from, to]
    from += pair[0].length; to -= pair[1].length
  }
}
// "旧: …<br>新: …", "`…` / `…`", "… → …", "… または …", "ID: … PW: …"
const parting = /<br\s*\/?>|\s+[/／|]\s+|\s*(?:→|⇒|->|、|，|または|もしくは|および|及び)\s*|\s*と\s*(?=[!-~])|\s+(?=(?:id|pwd?|pass(?:word)?|user(?:name)?|login|mail)\s*[:：=])/gi
const told = /^(?:(?<name>[^\s:：（(【〔［[※／]{1,20}?)\s*(?:：\s*|:\s+|(?<=[^\x00-\x7f]):\s*)|(?<known>id|pwd?|pass(?:word)?|user(?:name)?|login|mail)(?:\s*[:=]\s*|\s+))(?=\S)/i, bullet = /^\s*(?:(?:[-*・･•]|\d{1,2}[.)]|[①-⑳]|(?:ex|例)[)）.])\s*(?=[^\s*]))?/i
// Tags and the address of a link become blanks, so every word keeps its place. The text of the link stands in brackets, as a remark would.
const bared = given => { const text = given.replace(/^(\s*)"([^"]*)"(\s*)$/, '$1 $2 $3'); return /[<\]]/.test(text) ? text.replace(tags, tag => ' '.repeat(tag.length)).replace(/\[([^[\]]+)\]\([^()]*\)/g, (link, inner) => `(${inner})`.padEnd(link.length)) : text }
// "… (admin)", "… [1]", "…\*": a remark or a footnote behind the value
const remark = /(?<=\S)(?:\s+(?:\([^()]*\)|\[[^[\]]*\])|\([a-z][a-z ]{2,30}\)|\[\d{1,2}\]|\\\*+\d*)\s*$/i
const isDate = value => /^\d{1,4}[-/.]\d{1,2}(?:[-/.]\d{1,4})?$|^\d{1,2}:\d{2}(?::\d{2})?$/.test(value)
export function* wordsIn(given, isBeside) {
  const text = bared(given), cuts = [...text.matchAll(parting)].map(({ 0: { length }, index }) => [index, index + length]), ends = [...cuts.map(([start]) => start), text.length]
  for (const [k, start] of [0, ...cuts.map(([, end]) => end)].entries()) {
    const begin = start + bullet.exec(text.slice(start, ends[k]))[0].length, found = told.exec(text.slice(begin, ends[k])), label = found && /[A-Za-z\d]/.test(text.slice(begin + found[0].length, ends[k])) && !looksMade(found.groups.name ?? '') ? found : null, at = begin + (label?.[0].length ?? 0), rest = text.slice(at, ends[k]), name = label && clean(label.groups.name ?? label.groups.known)
    if (/^[\x00-\x7f]*$/.test(rest)) {
      // One value, which may hold blanks: "blue horse battery (temporary)". Beside a name several words are rather a sentence.
      const bare = rest.replace(remark, ''), [from, to] = peeled(bare), value = bare.slice(from, to)
      if (!isBeside || !/\s/.test(value)) { yield { at: at + from, value, name, after: rest.slice(bare.length).trim() }; continue }
    }
    // In a note a value is a run of other signs: "… 変更済み", "旧 … 新 …", "（…）"
    let isTaken = false
    for (const { 0: run, index } of rest.matchAll(/[!-~]+/g)) {
      const lead = /^[)\]}>,.;:]*/.exec(run)[0].length, bare = run.slice(lead).replace(/[([{<,;:]+$/, '').replace(remark, ''), [from, to] = peeled(bare), value = bare.slice(from, to)
      if (!value || (/^[\x00-\x7f]*$/.test(rest) && !looksMade(value))) continue
      // What stands in brackets behind it is a remark, unless it is an older value: 「…（旧: …）」
      const lately = rest.slice(0, index).replace(/（[^（）]*）|\([^()]*\)|【[^【】]*】|\[[^[\]]*\]/g, ''), isInside = /[（(【[]/.test(lately), isRemark = isTaken && isInside && !/(?:旧|以前|前回?|変更[前後]|元|新|\b(?:old|new|previous|former|was))\s*[:：は]?\s*$/i.test(lately)
      yield { at: at + index + lead + from, value, name, after: rest.slice(index + run.length), isRemark, isInside }
      isTaken = true
    }
  }
}

// Beside a name a sentence, a call or a pattern may stand as well, and names of other things.
// userPassword, btnLogin: every part is a word, or one of the usual short forms.
const abbreviated = /^(?:id|db|pw|pwd|no|my|is|to|in|on|or|by|of|btn|txt|tbx?|hdn|lbl|cbx?|ddl|str|cfg|ctrl|https?|s?ftp|smtp|ssl|tls|ssh|sso|jwt|css|sql|gcp|flg|cnt|nm|kbn|cd|dt|msg|src|dst|len)$/i
const isSaid = value => !looksMade(value) && /[()|]|\\[bBdDsSwWnrt.+*?()[\]{}\/]|\[.*\]/.test(value), isIdentifier = value => /^[A-Z]{2,8}$|^\w+(?:[._]\w+)+$/.test(value) || (/^[A-Za-z]*[a-z][A-Z][A-Za-z]*\d{0,2}$/.test(value) && (!/\d$/.test(value) || keyword.test(value)) && value.match(/[A-Z]+(?![a-z])|[A-Z]?[a-z]+/g).every(part => (part.length > 2 && /[aeiouy]/i.test(part) && !/^[A-Z]{5,}$/.test(part)) || abbreviated.test(part)))
// `isBeside`: the name stands before the value in the same row, and not above it.
function isValue({ value, name, after, isRemark }, { level, isPass }, loose, { isBeside, isList, isNames }) {
  // "ID: app01" or a date beside the password
  if (!level || isSaidInstead(value) || identity.test(name ?? '') || isDate(value) || (isPass && /^(?:\d{1,5}|ok|clean|done|ng|pass(?:ed)?|success|fail(?:ed)?|skipped|blocked|n\/a)$/i.test(value))) return false
  // "userPassword (camel case)" names something. A note in Japanese, a footnote and "(temporary)" say something about a value.
  const isTelling = /^[!-~ ]+$/.test(after) && !/^(?:\[\d{1,2}\]|[\\*]+\d*|\((?:temp(?:orary)?|tmp|initial|default|old|new|exp(?:ires?|iry)?|until|shared|common|current|test|prod(?:uction)?|staging|dev)\b.*\))$/i.test(after)
  const isUnsure = isRemark || !isNoted(after) || (isBeside && (isList || isTelling) && isIdentifier(value)), most = isUnsure ? 1 : level
  // A number below "token" counts them.
  if (isWhere(value) || (isNames && secrecy(value) === 3) || (most === 2 && /^\d{1,7}$/.test(value)) || (isBeside && isSaid(value))) return false
  return isSecret(most, value, loose)
}
// One plain word, as passwords in a row for several places are
// What stands below these looks generated, and is no secret.
export const isNumbered = headed(/(?:コミット|ハッシュ値?|チケット|型番|シリアル(?:番号)?|MACアドレス|インスタンス(?:ID)?|commit|revision|hash|sha|ticket|issue|uuid|serial|mac(?: address)?|instance(?: id)?)$/i)
export const isSingle = cell => { const all = [...wordsIn(cell, true)], own = all.filter(({ isInside }) => !isInside), words = own.length ? own : all; return words.length === 1 && isValue(words[0], { level: 3 }, 'code', { isBeside: true, isList: true }) }
// The parts of a cell that speaks of several things: "app / …", "app:…", "app …"
const signs = [/\s*<br\s*\/?>\s*/gi, /\s+[/／|]\s+/g, /\s*[/／・]\s*/g, /\s*[、，]\s*|,\s+/g, /,/g, /\s*[:：]\s*/g, /\s+/g]
function partsOf(text, size, isLoose) {
  const lead = text.length - text.trimStart().length, inner = text.trim()
  if (!/:\/\/\S+$/.test(inner)) for (const [k, sign] of signs.entries()) {
    const cuts = [...inner.matchAll(sign)].slice(0, size - 1)
    // "ID PW" may be one name. Then a comma, a colon and a blank may stand inside of the value.
    // "Apache 認証ファイル" is no pair either.
    if (!cuts.length || (k > 3 && isLoose) || (k === signs.length - 1 && !/^[!-~]/.test(inner.slice(cuts[0].index).trimStart()))) continue
    const starts = [0, ...cuts.map(cut => cut.index + cut[0].length)], ends = [...cuts.map(cut => cut.index), inner.length]
    return starts.map((at, n) => [lead + at, inner.slice(at, ends[n])])
  }
  return [[0, text]]
}
// The secrets of one cell below such a name or beside it
export function inCell({ levels, isLogin, isLoose, isPass }, text, offset, add, loose, { isBeside = false, isNames = false } = {}) {
  const most = Math.max(...levels)
  if (text.length > LONG) { const value = text.trim(); if (!/\s/.test(value) && isSecret(most, value, loose)) add(offset + text.indexOf(value), value); return }
  const take = (part, at, level) => { const words = [...wordsIn(part, isBeside)]; for (const word of words) if (isValue(word, { level, isPass }, loose, { isBeside, isNames, isList: words.filter(({ isInside }) => !isInside).length > 1 })) add(offset + at + word.at, word.value) }
  if (levels.length < 2 && !isLogin) return take(text, 0, most)
  const parts = partsOf(text, Math.max(levels.length, 2), isLoose)
  // One word alone may be any of them.
  if (parts.length < 2) return take(text, 0, isLogin ? 1 : most)
  // Of "URL/ID/PW" the first ones may be left out, of "ID/PW/権限" the last ones. The two may also stand the other way round, so a generated word counts in every part.
  const shift = levels.at(-1) ? levels.length - parts.length : 0
  parts.forEach(([at, part], k) => take(part, at, (isLogin ? (k === parts.length - 1 && !/\s/.test(part.trim()) ? 3 : 0) : levels[k + shift]) || 1))
}
