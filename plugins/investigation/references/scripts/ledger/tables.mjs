// Where a table holds the values of secrets: a document, a ticket, CSV, the output of a query, a dump, a page.
// The name stands at the head of the column, or before the value in the same row. `add(place, value)` gets what is found.
import { isEnded, isSecret, keyword, looksMade, plainly, secrecy } from './secrets.mjs'

// A longer cell is a text, or one value without a blank.
const LONG = 300

// ---- What a column or a row is about, by its name
const tags = /<\/?(?:a|b|code|del|div|em|font|i|ins|li|ol|p|s|small|span|strong|u|ul)\b[^<>]*>/gi, breaks = /<br\s*\/?>/gi
// "**パスワード**<br>（初期）※", "【パスワード】" and "パス ワード" are names of a password.
const clean = cell => cell.length > LONG ? '' : plainly(cell.replace(/\s*<br\s*\/?>\s*(?=[（(])/gi, ' ').replace(breaks, '/').replace(tags, '').replace(/\*\*|`/g, '')).trim().replace(/^[*_`"'「『〔【<[]+/, '').replace(/[\s*_`"'」』〕>:※†]+$/, '')
  .replace(/^([^【】〔〕[\]]*)[】〕\]]$/, '$1').replace(/\s*[【〔[]([^【】〔〕[\]]*)[】〕\]]?$/, '($1)').replace(/(?<=[^\x00-\x7f])\s+(?=[^\x00-\x7f])/g, '')
const withoutNote = name => name.replace(/\s*\([^()]*\)$/, '')
const levelOf = name => /^(?:PWD|pass)$/i.test(withoutNote(name)) ? 3 : name === 'パス' ? 1 : /\b(?:to|must|should|will|can|cannot|not) pass$/i.test(name) ? 0 : secrecy(name)
// Whoever logs in, and where: such a word is no secret.
const identity = /(?:^|[^A-Za-z])(?:id|uid|user|login|account|e?-?mail|url|host)$|(?:user|login)_?(?:name|id)$|(?:ユーザー?|ログイン|アカウント|メール|アドレス|名)$/i
const between = /\s*(?:[/・&+:,、|]|\bor\b|\band\b|と)\s*/, together = /(?:ログイン|サインイン|アカウント|認証|接続)情報$|(?:basic|digest|ベーシック)\s?認証$|^(?:login|account|access|auth)\s?info(?:rmation)?$|^credentials?$/i
// `levels`: one of each thing that the name speaks of. The cell of "ID/PW" holds them in the same order. `isLogin`: "ログイン情報" does not tell which. `isLoose`: "ID PW" may be one name as well.
function topicOf(cell) {
  const name = clean(cell), [, outer, inner] = /^(.*?)\s*\(([^()]+)\)$/.exec(name) ?? [, name]
  for (const words of [inner, outer]) {
    const parts = words?.split(between) ?? [], levels = parts.map(levelOf), most = Math.max(...levels)
    // 「旧/新パスワード」
    if (parts.length > 1 && most > 0) return { levels: parts.map((part, k) => /^(?:旧|新|現|old|new)$/i.test(part) ? most : levels[k]) }
  }
  if (inner && identity.test(outer) && levelOf(inner)) return { levels: [0, levelOf(inner)] }
  const [first, second, ...more] = outer.split(/[\s-]+/)
  if (second && !more.length && /ID$|名$|メール/i.test(first) && levelOf(second)) return { levels: [0, levelOf(second)], isLoose: true }
  return { levels: [levelOf(name)], isLogin: together.test(outer) }
}
const isSecretTopic = ({ levels, isLogin }) => isLogin || levels.some(Boolean)
// Beside "FAIL" a column "PASS" counts tests.
const tally = /^(?:fail(?:ed|ures?)?|ng|ok|skip(?:ped)?|errors?|warn(?:ings?)?|total|tests?|pending|blocked|件数|合計|失敗|成功|結果|保留)$/i
const topicsOf = cells => { const isCount = cells.some(([, cell]) => tally.test(clean(cell))); return cells.map(([, cell]) => isCount && /^pass(?:ed)?$/i.test(clean(cell)) ? { levels: [0] } : topicOf(cell)) }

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
      const inner = text.slice(from + open.length, to - close.length); return !inner.includes(open) && !inner.includes(close)
    })
    if (!pair) return [from, to]
    from += pair[0].length; to -= pair[1].length
  }
}
// "旧: …<br>新: …", "`…` / `…`", "… → …", "… または …", "ID: … PW: …"
const parting = /<br\s*\/?>|\s+[/／|]\s+|\s*(?:→|⇒|->|、|，|または|もしくは|および|及び)\s*|\s*と\s*(?=[!-~])|\s+(?=(?:id|pwd?|pass(?:word)?|user(?:name)?|login|mail)\s*[:：=])/gi
const told = /^(?:(?<name>[^\s:：]{1,20}?)\s*(?:：\s*|:\s+|(?<=[^\x00-\x7f]):\s*)|(?<known>id|pwd?|pass(?:word)?|user(?:name)?|login|mail)(?:\s*[:=]\s*|\s+))(?=\S)/i, bullet = /^\s*(?:(?:[-*・･•]|\d{1,2}[.)]|[①-⑳]|(?:ex|例)[)）.])\s*(?=[^\s*]))?/i
// Tags and the address of a link become blanks, so every word keeps its place. The text of the link stands in brackets, as a remark would.
const bared = text => /[<\]]/.test(text) ? text.replace(tags, tag => ' '.repeat(tag.length)).replace(/\[([^[\]]+)\]\([^()]*\)/g, (link, inner) => `(${inner})`.padEnd(link.length)) : text
const isDate = value => /^\d{1,4}[-/.]\d{1,2}(?:[-/.]\d{1,4})?$|^\d{1,2}:\d{2}(?::\d{2})?$/.test(value)
function* wordsIn(given, isBeside) {
  const text = bared(given), cuts = [...text.matchAll(parting)].map(({ 0: { length }, index }) => [index, index + length]), ends = [...cuts.map(([start]) => start), text.length]
  for (const [k, start] of [0, ...cuts.map(([, end]) => end)].entries()) {
    const begin = start + bullet.exec(text.slice(start, ends[k]))[0].length, found = told.exec(text.slice(begin, ends[k])), label = found && /[A-Za-z\d]/.test(text.slice(begin + found[0].length, ends[k])) && !looksMade(found.groups.name ?? '') ? found : null, at = begin + (label?.[0].length ?? 0), rest = text.slice(at, ends[k]), name = label && clean(label.groups.name ?? label.groups.known)
    if (/^[\x00-\x7f]*$/.test(rest)) {
      // One value, which may hold blanks: "blue horse battery (temporary)". Beside a name several words are rather a sentence.
      const bare = rest.replace(/(?<=\S)(?:\s+\([^()]*\)|\([a-z][a-z ]{2,30}\))\s*$/i, ''), [from, to] = peeled(bare), value = bare.slice(from, to)
      if (!isBeside || !/\s/.test(value)) { yield { at: at + from, value, name, after: rest.slice(bare.length).trim() }; continue }
    }
    // In a note a value is a run of other signs: "… 変更済み", "旧 … 新 …", "（…）"
    let isTaken = false
    for (const { 0: run, index } of rest.matchAll(/[!-~]+/g)) {
      const lead = /^[)\]}>,.;:]*/.exec(run)[0].length, bare = run.slice(lead).replace(/[([{<,;:]+$/, ''), [from, to] = peeled(bare), value = bare.slice(from, to)
      if (!/[A-Za-z\d]/.test(value) || isDate(value) || (/^[\x00-\x7f]*$/.test(rest) && !looksMade(value))) continue
      // What stands in brackets behind it is a remark.
      const isRemark = isTaken && /[（(【[]/.test(rest.slice(0, index).replace(/（[^（）]*）|\([^()]*\)|【[^【】]*】|\[[^[\]]*\]/g, ''))
      yield { at: at + index + lead + from, value, name, after: rest.slice(index + run.length), isRemark }
      isTaken = true
    }
  }
}
// Beside a name a sentence, a call or a pattern may stand as well, and names of other things.
const isTold = value => /\s/.test(value) || (!looksMade(value) && /[()|]|\\[bBdDsSwWnrt.+*?()[\]{}\/]|\[.*\]/.test(value)), isIdentifier = value => /^[A-Z]{2,8}$|[a-z][A-Z]|^\w+(?:[._]\w+)+$/.test(value)
// `isBeside`: the name stands before the value in the same row, and not above it.
function isValue({ value, name, after, isRemark }, level, loose, isBeside, isList) {
  const own = name ? levelOf(name) : 0
  // "ID: app01" beside the password. In a column about something else only "PW: …" with one word is a value.
  if ((name && !own && identity.test(name)) || (!level && (!own || /\s/.test(value)))) return false
  const isUnsure = isRemark || !isEnded(after) || (isBeside && (isList || after) && isIdentifier(value)), most = isUnsure ? Math.min(own || level, 1) : own || level
  // "login_password" is the name of a column, and a number below "token" counts them.
  if ((most === 3 && /[_-]/.test(value) && secrecy(value) === 3 && !looksMade(value)) || (most === 2 && /^\d+$/.test(value)) || (isBeside && isTold(value))) return false
  return isSecret(most, value, loose)
}
// The parts of a cell that speaks of several things: "app / …", "app:…", "app …"
const signs = [/\s*<br\s*\/?>\s*/gi, /\s+[/／|]\s+/g, /\s*[/／・]\s*/g, /\s*[、，,]\s*/g, /\s*[:：]\s*/g, /\s+/g]
function partsOf(text, size, isLoose) {
  const lead = text.length - text.trimStart().length, inner = text.trim()
  if (!/:\/\/\S+$/.test(inner)) for (const [k, sign] of signs.entries()) {
    const cuts = [...inner.matchAll(sign)].slice(0, size - 1)
    // "ID PW" may be one name. Then a blank and a comma may stand inside of the value.
    if (!cuts.length || (k > 2 && isLoose) || (k === signs.length - 1 && (inner.split(/\s+/).length > size || /[^\x00-\x7f]/.test(inner)))) continue
    const starts = [0, ...cuts.map(cut => cut.index + cut[0].length)], ends = [...cuts.map(cut => cut.index), inner.length]
    return starts.map((at, n) => [lead + at, inner.slice(at, ends[n])])
  }
  return [[0, text]]
}
// The secrets of one cell below such a name or beside it
function inCell({ levels, isLogin, isLoose }, text, offset, add, loose, isBeside = false) {
  const most = Math.max(...levels)
  if (text.length > LONG) { const value = text.trim(); if (!/\s/.test(value) && isSecret(most, value, loose)) add(offset + text.indexOf(value), value); return }
  const take = (part, at, level) => { const words = [...wordsIn(part, isBeside)]; for (const word of words) if (isValue(word, level, loose, isBeside, words.length > 1)) add(offset + at + word.at, word.value) }
  if (levels.length < 2 && !isLogin) return take(text, 0, most)
  const parts = partsOf(text, Math.max(levels.length, 2), isLoose)
  // One word alone may be any of them.
  if (parts.length < 2) return take(text, 0, isLogin ? 1 : most)
  // Of "URL/ID/PW" the first ones may be left out, of "ID/PW/権限" the last ones. The two may also stand the other way round, so a generated word counts in every part.
  const shift = levels.at(-1) ? levels.length - parts.length : 0
  parts.forEach(([at, part], k) => take(part, at, (isLogin ? (k === parts.length - 1 && !/\s/.test(part.trim()) ? 3 : 0) : levels[k + shift]) || 1))
}

// ---- Rows
// The place of each cell. In CSV a comma may stand inside quotation marks, and "\|" is a sign of the value.
function cellsOf(row, mark) {
  if (mark === ',' || mark === ';') return [...row.matchAll(mark === ',' ? /(?<=^|,)(?:"(?:[^"]|"")*"|[^,])*/g : /(?<=^|;)(?:"(?:[^"]|"")*"|[^;])*/g)].map(({ 0: cell, index }) => [index, cell])
  let at = 0
  return row.split(mark === '|' ? /(?<!\\)\|/ : mark).map(cell => { const found = [at, cell]; at += cell.length + mark.length; return found })
}
// sqlite prints "id|name". With blanks around it the sign belongs to another kind of table.
const markOf = given => { const row = given.replace(/&#?\w{2,8};/g, ''); return [',', '\t', ';', ...(/^\||\|$|\s\||\|\s/.test(row) ? [] : ['|'])].toSorted((a, b) => row.split(b).length - row.split(a).length)[0] }
// One row below the names. Where it has more cells than there are names, a sign inside of a value has moved the others: look from both ends, and at whatever nobody writes by hand. Of a shorter row the last cells were left out.
function inRow(cells, topics, offset, add, loose) {
  if (cells.length <= topics.length) return cells.forEach(([at, cell], k) => inCell(isSecretTopic(topics[k]) ? topics[k] : { levels: [cells.length < topics.length ? 1 : 0] }, cell, offset + at, add, loose))
  const levels = topics.map(topic => Math.max(...topic.levels)), shift = topics.length - cells.length
  cells.forEach(([at, cell], k) => inCell({ levels: [Math.max(levels[k] ?? 0, levels[k + shift] ?? 0) || 1] }, cell, offset + at, add, loose))
}
// Names hold no dates, addresses and generated words. "b2b_flg" and "md5sum" are names, although letters and digits are mixed in them. Many capitals among small letters belong to no name.
const isData = cell => { if (cell.length > LONG) return true; const text = withoutNote(clean(cell)); return /^\d[\dA-F]*$|^[\d.,:/\s-]*\d[\d.,:/\s-]*$/.test(text) || /@|:\/\//.test(text) || (text.length > 60 && /\W/.test(text)) || /(?:\S+\s+){4}/.test(text) || text.split(/\s+/).some(word => looksMade(word) && !(/^[A-Za-z]+(?:\d{1,3}[A-Za-z]*){0,2}(?:[_-][A-Za-z]*\d{0,3}[A-Za-z]*)*$/.test(word) && word.replace(/\D/g, '').length < 5 && (!/[a-z]/.test(word) || word.replace(/[^A-Z]/g, '').length < 4))) }
// Names that columns have, and nobody takes for a password
const isColumn = cell => /[^\x00-\x7f]|^(?:id|no\.?|name|user(?:_?name)?|login|e?-?mail|tel\.?|host|port|url|role|type|notes?|status|region|server|env|amount|bucket|schema|\w+_(?:id|no|at|on|by|name|date|time|type|flg|flag|count))$/i.test(clean(cell))
// A comma may stand in any sentence and in any program. The cells of a list are plain words, with a note at most.
const isPlain = cell => !/[:=()[\]{}<>'";*&]|[_.]$/.test(plainly(cell.trim().replace(/^"(.*)"$/, '$1').replace(/[*※]$/, '')).replace(/(?:\s+\([^()"'`=]*|(?<=[^\x00-\x7f])\([^()"'`=]*|\([^()\x00-\x7f][^()"'`=]*)\)$/, ''))
// "PASSWORD  NOT NULL" and "password | varchar(255) | …" describe one column. Such a row names no others, even where nothing is left of the rows above it.
const isTrait = cell => /^(?:(?:not )?null|nullable|(?:n?var)?char(?:acter)?2?(?: varying)?(?:\(.*\))?|(?:big|small|tiny)?int(?:eger)?(?:\(\d+\))?|bool(?:ean)?|timestamp\b.*|(?:number|numeric|decimal)\(.*\)|primary key|unique|pk|fk|必須|任意|不可)$/i.test(clean(cell)), isType = cell => /^(?:text|string|number|float|double|date(?:time2?)?|time|uuid|json|bytes?|[bc]lob)$/i.test(clean(cell))
const isDescribed = cells => cells.some(([, cell]) => isTrait(cell)) || (isSecretTopic(topicOf(cells[0]?.[1] ?? '')) && cells.slice(1).some(([, cell]) => isType(cell)))
const filled = cells => cells.filter(([, cell]) => /[^\s*_`"']/.test(cell)).length
const isRuled = row => /^[\s|:+=-]+$/.test(row) && /[-=]/.test(row)
// Lines that are drawn with signs of their own: ├────┼────┤
const drawn = row => row.replace(/[│┃║]/g, '|').replace(/[─━═]/g, '-').replace(/[\u2500-\u257f]/g, '+')
// A column may tell the type of a field, or what it is for. Others hold the value, or name the place that it belongs to.
const headed = pattern => cell => pattern.test(withoutNote(clean(cell)))
const isAbout = headed(/^(?:(?:データ)?型|種類|形式|書式|説明|備考|用途|規則|必須|文字数|画面|(?:列|変数|項目|物理|論理)名|(?:data ?)?type|format|description|notes?|remarks?|required|nullable|null\??|rules?|length|桁数?)$/i)
const isPlace = headed(/(?:値|例)$|^(?:入力|内容|設定内容|サンプル|デフォルト|values?|default(?: value)?|current|examples?|sample|本番|検証|開発|ステージング|テスト|ローカル|共通|旧|新|現行?|変更前|変更後|prod(?:uction)?|staging|stg|dev(?:elopment)?|test|local|qa|uat|old|new|before|after|\d{1,3}|[a-z]{2,8}\d{1,3}|.+(?:環境|店|社|用|系|号機|拠点|サーバー?|server|env))$/i)

// | DB_PASSWORD | … |  The heading may tell which column holds the value. Elsewhere in such a row only a generated word counts, unless every cell of it is one plain word. A row may have thousands of cells, but no value stands far behind its name.
const FAR = 40
function alongRow(cells, heading, offset, add, loose, isCount = false) {
  const isKnown = heading?.some(([, cell]) => isPlace(cell)), isNarrow = filled(cells) <= 2
  for (const [n, [, name]] of cells.entries()) {
    const topic = topicOf(name)
    if (!isSecretTopic(topic) || isData(name) || (!loose && !isPlain(name))) continue
    const others = cells.slice(n + 1, n + 1 + FAR).map(([at, cell], i) => ({ at, cell, k: n + 1 + i })).filter(({ k }) => !(heading && isAbout(heading[k]?.[1] ?? ''))), unsure = { levels: [Math.min(1, Math.max(...topic.levels, topic.isLogin ? 1 : 0))] }
    // "PASS" may be the result of a test. Then a sentence follows, or other results stand in the rows around it.
    if (/^pass(?:ed)?$/i.test(clean(name)) && (isCount || others.some(({ cell }) => /[^\x00-\x7f]|\S\s+\S/.test(cell.trim())))) { for (const { at, cell } of others) inCell({ levels: [isCount ? 0 : 1] }, cell, offset + at, add, loose, true); continue }
    const isAll = heading && !isKnown && !n && others.length > 1 && others.every(({ cell }) => { const words = [...wordsIn(cell, true)]; return words.length === 1 && isValue(words[0], 3, 'code', true, true) })
    for (const { at, cell, k } of others) inCell(isAll || (isKnown ? isPlace(heading[k]?.[1] ?? '') : isNarrow && k === n + 1) ? topic : unsure, cell, offset + at, add, loose, true)
  }
}

// ---- Rows between "|", as in Markdown, Backlog ("|h" ends the heading), Jira ("||" stands between the names) and the output of a query. A quotation mark of a mail may stand before them.
function* pipes(rows) {
  const lead = /^[\s>]*(?=\|)/, isRow = i => i < rows.length && (lead.test(rows[i]) || isRuled(rows[i].replace(/^[\s>]+/, '')) || (rows[i].includes('|') && (isRuled(rows[i + 1] ?? '') || isRuled(rows[i - 1] ?? '') || /[^|]\|[^|]/.test(rows[i - 1] ?? ''))))
  for (let i = 0; i < rows.length; i++) {
    const block = []
    for (; isRow(i); i++) block.push(i)
    // Without a sign before the first cell only a line below the names makes a table of it.
    if (block.some(k => lead.test(rows[k]) || isRuled(rows[k]))) yield block
  }
}
// The cells of a row. A sign before the first one and behind the last one may be there or not, in every row by itself.
function barred(body, size = 0, isOpen = true, mark = '|') {
  const cells = cellsOf(body, mark)
  if (cells.length > 1 && /\|\s*$/.test(body)) cells.pop()
  if (cells.length > 1 && /^\s*\|/.test(body) && (isOpen || cells.length > size)) cells.shift()
  return cells
}
function inPipes(given, starts, add, isCoded, titles, read) {
  const rows = given.map(drawn)
  let earlier = null
  for (const block of pipes(rows)) {
    const isNext = earlier && block[0] - earlier.end <= 2
    if (!isNext && !block.some(i => keyword.test(rows[i]) || /ログイン|アカウント|認証|接続|login|account/i.test(rows[i]))) continue
    const bodyOf = i => rows[i].replace(/^[\s>]+/, gap => gap.replaceAll('>', ' ')), written = block.filter(i => !isRuled(bodyOf(i))), first = written[0]
    if (first === undefined) continue
    const next = block[block.indexOf(first) + 1], isSure = next !== undefined && isRuled(bodyOf(next)), isMarked = /\|\s*h\s*$/.test(rows[first]), isDouble = /^\s*\|\|.*\|\|\s*$/.test(bodyOf(first)), names = barred(bodyOf(first), 0, true, isDouble ? '||' : '|').slice(0, isMarked ? -1 : undefined)
    // In a program "|" stands between types: only a line below the names makes a table of it.
    if (isCoded(first) && !isSure) continue
    let heading = null, isOpen = /^\s*\|/.test(bodyOf(first)), isAbove = false
    const secondly = written.length > 1 ? barred(bodyOf(written[1])) : []
    if (isSure || isMarked || isDouble) heading = names
    // A blank line inside of the table
    else if (isNext && names.length === earlier.heading.length) { ({ heading, isOpen } = earlier); isAbove = true }
    // Nothing shows that the first row holds names, and "pass" alone is the result of a test as well.
    else if (names.length > 2 && names.length === secondly.length && !names.some(([, cell]) => isData(cell)) && !isDescribed(names) && names.some(([, cell]) => !/^\W*pass\W*$/i.test(cell) && isSecretTopic(topicOf(cell)))) heading = names
    // Below "| 環境 | 接続 | |" a second row may name the columns: "| | ID | パスワード |"
    let below = -1
    if (heading === names && !topicsOf(names).some(isSecretTopic) && secondly.length === names.length && /^\s*$/.test(secondly[0]?.[1]) && filled(secondly) > 1 && topicsOf(secondly).some(isSecretTopic) && !isDescribed(secondly.slice(1)) && !secondly.some(([, cell]) => isData(cell))) { heading = secondly; below = written[1]; titles.add(below) }
    const topics = heading ? topicsOf(heading) : [], isNamed = topics.some(isSecretTopic), isCount = written.some(i => barred(bodyOf(i)).some(([, cell]) => tally.test(clean(cell)) || /^(?:reject|approve|conditional|needs )/i.test(clean(cell))))
    for (const i of written) {
      read.add(i)
      if (i === below) continue
      // People leave the names out, and write the first pair where they belong.
      if (heading && i === first && !isAbove) { titles.add(i); if (names.some(([, cell]) => isData(cell))) alongRow(names, null, starts[i], (at, value) => { if (looksMade(value)) add(at, value) }, 'code'); continue }
      const cells = barred(bodyOf(i), heading?.length, isOpen)
      if (isNamed) inRow(cells, topics, starts[i], add, 'code'); else alongRow(cells, heading, starts[i], add, 'code', isCount)
    }
    earlier = heading && { heading, isOpen, end: block.at(-1) }
  }
}

// A cell in quotation marks may go on over several lines: they are one row then, if the row has as many cells as there are names.
function joined(rows, i, mark, size) {
  // Once the cells that end here are taken away, one that begins with "\"" is left. An inch mark opens none: 5" screen
  if (rows[i].split('"').length % 2 || !/(?:^|[,;])\s{0,3}"/.test(rows[i].replace(/(?<=^|[,;])\s{0,3}"(?:[^"]|"")*"(?=\s{0,3}(?:[,;]|$))/g, ''))) return null
  for (let k = i + 1, text = rows[i]; k < rows.length && k < i + 50; k++) {
    text += '\n' + rows[k]
    if (!rows[k].includes('"') || text.split('"').length % 2 === 0) continue
    const cells = cellsOf(text, mark ?? markOf(text)); return cells.length > 1 && cells.length === (size ?? cells.length) ? { text, cells, end: k } : null
  }
  return null
}
// ---- CSV, and columns between tabs. A title may stand above the names.
function inLists(rows, starts, add, { isFile, isRead, titles, read }) {
  let heading = null, topics = [], isBegun = false, isPaused = false, done = -1
  const isNames = (row, next, isSure) => {
    const mark = markOf(row), cells = cellsOf(row, mark).map(([at, cell]) => [at, cell.trim().replace(/^"([^]*)"$/, '$1').split('\n').map(part => part.trim()).join(' ')]), below = cellsOf(next ?? '', mark), topics = topicsOf(cells), hasSecret = topics.some(isSecretTopic)
    // One column alone
    if (cells.length < 2) return isSure && hasSecret && next?.trim() && !next.includes(mark) ? { mark, cells } : null
    // The name of a secret among them settles it, as long as the row holds nothing generated, and begins with a number only before two names at least. A date may stand beside them, or in the title above them.
    const isSettled = hasSecret && (!isData(cells[0][1]) || (cells.length > 2 && isSecretTopic(topics.at(-1)) && /^\d{1,3}$/.test(clean(cells[0][1])))), isNumber = cell => /^[\d.,:/\s-]*$/.test(clean(cell))
    if (filled(cells) < 2 || (!isSure && isDescribed(cells)) || cells.some(([, cell]) => isData(cell) && !(isSettled && (isSure ? !looksMade(clean(cell)) : isNumber(cell))))) return null
    // "smtp_password,…" above "smtp_host,…" is the first pair of a list, and names no column.
    const isPair = cells.length === 2 && isSecretTopic(topics[0]) && !isColumn(cells[1][1])
    if (isSure && isPair && (isData(cells[1][1]) || !next?.trim() || /^\W*[A-Za-z][\w-]*[_.][\w.-]*\W*$/.test(below[0][1]))) return null
    if (!isSure && !(cells.every(([, cell]) => isPlain(cell) && !cell.includes('/')) || (below.length === cells.length && (mark === '\t' || mark === '|' || (cells.length > 2 && /^[\s"']*(?:[A-Za-z]{0,6}-?\d+|[\d.,:/-]+)["'\s]*$/.test(below[0][1]))) && cells.every(([, cell], k) => isPlain(cell) || !isSecretTopic(topics[k]))))) return null
    return { mark, cells, isPair }
  }
  const isAlike = (cells, size) => cells.length === size && filled(cells) > 1
  const take = found => { if (!found) return; isBegun = true; isPaused = false; heading = found; topics = topicsOf(found.cells) }
  const isTelling = row => keyword.test(row) || /値|本番|検証|変更後|\bvalue|\bprod|\bstaging/i.test(row)
  rows.forEach((row, i) => {
    if (i <= done) return
    // Behind a blank line another list may begin.
    if (!isRead(i, row) || (isFile && i && !rows[i - 1].trim() && keyword.test(row) && isNames(row, rows[i + 1], true))) heading = null
    if (!isRead(i, row)) return
    // In a text a list may go on behind a blank line. Whether it does nobody can tell, so only a generated word counts there.
    if (heading && !isFile && !row.trim()) { isPaused = true; return }
    if (heading && isPaused) {
      const cells = cellsOf(row, heading.mark)
      if (cells.length === topics.length && !(isTelling(row) && isNames(row, rows[i + 1], false))) return cells.forEach(([at, cell], k) => { if (isSecretTopic(topics[k])) inCell({ levels: [1] }, cell, starts[i] + at, add) })
      heading = null
    }
    if (heading) {
      const more = isFile ? joined(rows, i, heading.mark, topics.length) : null, cells = more?.cells ?? cellsOf(row, heading.mark)
      if (more) done = more.end
      if (isFile || cells.length === topics.length) {
        read.add(i)
        if (topics.some(isSecretTopic)) inRow(cells, topics, starts[i], add)
        else if (keyword.test(row)) alongRow(cells, heading.cells, starts[i], add)
        return
      }
      if (isRuled(row)) return
      // A comma inside of a value makes one cell more.
      if (cells.length > 2 && Math.abs(cells.length - topics.length) < 3 && topics.some(isSecretTopic)) return cells.forEach(([at, cell]) => inCell({ levels: [1] }, cell, starts[i] + at, add))
      heading = null
    }
    // In a text a list begins behind a line of another kind. "password,varchar,not null" in the middle of one names no columns.
    const mark = markOf(row), size = cellsOf(row, mark).length, isStart = isFile ? !isBegun || (i > 0 && !rows[i - 1].trim() && keyword.test(row)) : isTelling(row) && !(size > 1 && i > 0 && isRead(i - 1, rows[i - 1]) && !keyword.test(rows[i - 1]) && isAlike(cellsOf(rows[i - 1], mark), size))
    if (isStart) {
      const more = isFile ? joined(rows, i) : null
      take(isNames(more?.text ?? row, rows[(more?.end ?? i) + 1], isFile))
      if (heading && more) done = more.end
      // A file that begins with a row of data has no names.
      if (isFile && !heading && size > 1 && isData(cellsOf(row, mark)[0][1])) isBegun = true
      // Two words alone may be a name and its value as well.
      if (heading && !heading.isPair && topics.some(isSecretTopic)) for (let k = i; k <= (more?.end ?? i); k++) titles.add(k)
    }
    // The first row holds data already.
    if (isFile && !heading && keyword.test(row)) alongRow(cellsOf(row, mark), null, starts[i], add)
    // password,…
    if (!isFile && !heading && size === 2 && keyword.test(row)) { const [[, name], [at, cell]] = cellsOf(row, mark); if (isPlain(name) && isSecretTopic(topicOf(name))) inCell({ levels: [1] }, cell, starts[i] + at, add) }
    // In the middle of a list the name may stand before the value. The first line of the list tells what the others are.
    if (!isFile && !heading && !isStart && size > 2 && keyword.test(row)) { let top = i; while (top > 0 && i - top < 200 && isRead(top - 1, rows[top - 1]) && cellsOf(rows[top - 1], mark).length === size) top--; const names = cellsOf(rows[top], mark); alongRow(cellsOf(row, mark), names.some(([, cell]) => isData(cell)) ? null : names, starts[i], add) }
  })
}

// ---- Columns that are printed one below the other
// With a line of dashes below the names. A wide character counts as one or as two, whichever makes the columns fit.
const dashes = /^\s*(?:-{2,}(?:\s+-{2,})+|={2,}(?:\s+={2,})+)\s*$/, isWide = c => /[\u1100-\u115f\u2e80-\ua4cf\uac00-\ud7a3\uf900-\ufaff\ufe30-\ufe6f\uff00-\uff60\uffe0-\uffe6]/.test(c)
function printed(row, columns) {
  const placeOf = column => { let width = 0, i = 0; while (i < row.length && width < column) width += isWide(row[i++]) ? 2 : 1; return i }, fits = places => places.filter(at => at && at < row.length && /\s/.test(row[at - 1]) && /\S/.test(row[at])).length
  const narrow = columns, wide = columns.map(placeOf), places = fits(wide) > fits(narrow) ? wide : narrow
  return places.map((from, k) => [...row.matchAll(/\S+/g)].filter(({ 0: word, index }) => index < (places[k + 1] ?? Infinity) && index + word.length > from).map(({ 0: word, index }) => [index, word]))
}
// Of one column alone, its name and every value are one word. Otherwise it is a title with a line below it, and a text follows.
const isPrinted = (row, next) => dashes.test(next) || (/^\s*\S+\s*$/.test(row) && /^\s*-{4,}\s*$/.test(next))
// `rows` begin with the first line below the dashes.
function inPrinted([names, line], rows, starts, add) {
  const columns = [...line.matchAll(/[-=]+/g)].map(({ index }) => index), levels = printed(names, columns).map(words => levelOf(clean(words.map(([, word]) => word).join(' '))))
  if (levels.some(Boolean)) for (let row = 0; row < rows.length && rows[row].trim() && (columns.length > 1 || !/\S\s+\S/.test(rows[row])); row++) printed(rows[row], columns).forEach((words, k) => { for (const [at, word] of words) if (levels[k]) inCell({ levels: [levels[k]] }, word, starts[row] + at, add) })
}
// NAME   PASSWORD: names with a wide gap between them, and the values below them. The first row has as many cells, or begins where the names do.
const gap = /(?:\s{2,}|\u3000+)/
function inColumns(rows, starts, add, isRead, titles) {
  rows.forEach((row, i) => {
    if (!keyword.test(row) || !isRead(i, row) || row.includes('|') || (rows[i - 1]?.trim() && isRead(i - 1, rows[i - 1])) || !gap.test(row.trim())) return
    const cells = row.trim().split(gap), next = rows[i + 1] ?? ''
    if (cells.length < 2 || cells.some(cell => isData(cell) || /[:=,;。、]/.test(plainly(cell))) || !cells.some(cell => levelOf(clean(cell))) || next.trim().split(gap).length !== cells.length || isPrinted(row, next) || isDescribed(cells.map(cell => [0, cell]))) return
    titles.add(i)
    const levels = topicsOf(cells.map(cell => [0, cell])).map(({ levels }) => Math.max(...levels))
    for (let k = i + 1; k < rows.length && rows[k].trim(); k++) {
      const own = [...rows[k].matchAll(/\S+(?:[ ]\S+)*/g)]
      own.forEach(({ 0: cell, index }, n) => inCell({ levels: [own.length === cells.length ? levels[n] : 1] }, cell, starts[k] + index, add))
    }
  })
}
// psql \x: "-[ RECORD 1 ]----" and below it one name and one value in each line. Somebody may quote only a part of it. mysql \G: "*** 1. row ***" and lines with ":"
function inRecords(rows, starts, add, isRead, titles, read) {
  let isInside = false
  rows.forEach((row, i) => {
    if (/^-\[ RECORD \d+ \]|^\*{3,} \d+\. row \*{3,}/.test(row)) { isInside = row[0]; return }
    const isPair = isInside || (isRead(i, row) && !titles.has(i) && !read.has(i)), found = isPair && (isInside === '*' ? /^\s*(?<name>[^\s:]{1,100}):\s?(?<value>.*)$/d : /^\s*(?<name>[^\s|]{1,100})\s*\|\s?(?<value>.*)$/d).exec(row)
    if (!found || !/^[\w\x80-\uffff]+(?:[.-][\w\x80-\uffff]+)*$/.test(found.groups.name) || isData(found.groups.name) || /\|\||\|$|\s\|\s/.test(found.groups.value)) { isInside = false; return }
    const value = found.groups.value.trimEnd()
    if (isSecret(levelOf(clean(found.groups.name)), value)) add(starts[i] + found.indices.groups.value[0], value)
  })
}

// `head`: the lines at the top of a table of which only a part is read here. `isRead` tells which lines may hold such lists: in a document the ones between "```". `isCoded` tells of the lines of a program in it. The answer holds the lines with the names.
export function inTables(own, places, head, give, options) {
  const above = head?.split('\n') ?? [], size = above.length, rows = [...above, ...own], starts = [...above.map(() => -Infinity), ...places], add = (at, value) => { if (at >= 0) give(at, value) }
  const { isFile } = options, isRead = (i, row) => options.isRead(Math.max(-1, i - size), row), isCoded = i => options.isCoded(Math.max(-1, i - size)), titles = new Set(), read = new Set()
  inPipes(rows, starts, add, isCoded, titles, read)
  inLists(rows, starts, add, { isFile, isRead, titles, read })
  inRecords(rows, starts, add, isRead, titles, read)
  inColumns(rows, starts, add, isRead, titles)
  // Lines of "=" stand around the tables of reStructuredText, and around nothing else.
  rows.forEach((row, i) => { if (keyword.test(row) && (isRead(i, row) || /^\s*={2,}(?:\s+={2,})+\s*$/.test(rows[i + 1] ?? '')) && isPrinted(row, rows[i + 1] ?? '')) { titles.add(i); inPrinted([row, rows[i + 1]], rows.slice(i + 2), starts.slice(i + 2), add) } })
  return new Set([...titles].filter(i => i >= size).map(i => i - size))
}

// <tr><th>ID</th><th>Password</th></tr> and the rows below it. The answer tells where the names stand.
export function inPages(text, add) {
  const titles = [], blank = tag => /^<br/i.test(tag) ? ' / '.padEnd(tag.length) : ' '.repeat(tag.length)
  let heading = null, topics = [], isFirst = false
  for (const { 0: row, index } of text.matchAll(/<table\b[^>]*>|<tr\b[^>]*>(?:(?!<\/tr>|<tr\b|<table\b)[\s\S]){0,20000}/gi)) {
    if (/^<table/i.test(row)) { heading = null; topics = []; isFirst = true; continue }
    // The tags inside of a cell become blanks, so every word keeps its place.
    const kinds = [], cells = [...row.matchAll(/<t(?<kind>[hd])\b[^>]*>(?<text>(?:(?!<\/?t[hdr]\b)[\s\S])*)/dgi)].map(({ groups, indices }) => { kinds.push(groups.kind.toLowerCase()); return [index + indices.groups.text[0], groups.text.replace(/<[^<>]*>/g, blank)] })
    if (!cells.length) continue
    const own = topicsOf(cells), isPlain = !cells.some(([, cell]) => isData(cell)), isHeading = isPlain && (kinds.every(kind => kind === 'h') || (isFirst && cells.length > 1 && own.some(isSecretTopic) && !isSecretTopic(own[0])))
    isFirst = false
    if (isHeading) { heading = cells; topics = own; titles.push([index, index + row.length]); continue }
    if (topics.some(isSecretTopic)) inRow(cells, topics, 0, add, 'code'); else if (own.some(isSecretTopic)) alongRow(cells, heading, 0, add, 'code')
  }
  return titles
}

// ---- Dumps
const nameOf = column => levelOf(clean(column.trim().replace(/^["'`[]+|["'`\]]+$/g, '')))
// insert into users (name, password) values ('a', '…'), ('b', '…')  The answer tells which parts of the text have such columns.
export function inInserts(text, add) {
  const found = []
  for (const { 1: columns, 0: whole, index } of text.matchAll(/\binsert\s+(?:(?:\w+\s+){0,2}?[\w.$"`[\]\x80-\uffff]+\s*)?\(([^()]{1,4000})\)\s*(?:output\s[^()]*?)?values?\s*/gi)) {
    const levels = columns.split(',').map(nameOf)
    if (!levels.some(Boolean)) continue
    const cell = /\s*(?:N?'(?<value>(?:[^'\\]|\\.|'')*)'|\w{1,40}\s*\((?<call>(?:[^()]|\([^()]*\))*)\)|(?:[^,()']|\((?:[^()]|\([^()]*\))*\))*)\s*(?<end>[,)])/dy
    let at = index + whole.length
    for (let open, item; (open = /^\s*,?\s*\(/.exec(text.slice(at, at + 200)));) {
      cell.lastIndex = at + open[0].length
      for (let k = 0; (item = cell.exec(text)); k++) {
        if (item.groups.value && isSecret(levels[k] ?? 0, item.groups.value)) add(item.indices.groups.value[0], item.groups.value)
        // MD5('…'), HASHBYTES('SHA2_256', '…')
        if (item.groups.call && levels[k]) for (const { 1: value, indices } of item.groups.call.matchAll(/'((?:[^'\\]|\\.|'')*)'/dg)) if (isSecret(levels[k], value, 'code')) add(item.indices.groups.call[0] + indices[1][0], value)
        if (item.groups.end === ')') break
      }
      if (!item) break
      at = cell.lastIndex
    }
    found.push([index, at])
  }
  return found
}
// COPY users (id, name, password) FROM stdin; and one row for each line, up to "\."
export function inCopies(text, add) {
  for (const { 1: columns, 0: whole, index } of text.matchAll(/^COPY\s+[\w."]+\s*\(([^()]{1,4000})\)\s+FROM\s+stdin[^\n]*\n/gim)) {
    const levels = columns.split(',').map(nameOf)
    if (levels.some(Boolean)) for (let at = index + whole.length, end; at < text.length && !text.startsWith('\\.', at); at = end + 1) {
      end = text.indexOf('\n', at); if (end < 0) end = text.length
      let from = at; for (const [k, cell] of text.slice(at, end).split('\t').entries()) { if (isSecret(levels[k] ?? 0, cell)) add(from, cell); from += cell.length + 1 }
    }
  }
}
