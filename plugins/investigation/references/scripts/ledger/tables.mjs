// Where a table holds the values of secrets: a document, a ticket, CSV, the output of a query, a dump, a page.
// The name stands at the head of the column, or before the value in the same row. `add(place, value)` gets what is found.
import { isSecret, keyword, looksMade, secrecy } from './secrets.mjs'

// ---- Cells
// The place of each cell. In CSV a comma may stand inside quotation marks.
function cellsOf(row, mark) {
  if (mark === ',' || mark === ';') return [...row.matchAll(mark === ',' ? /(?<=^|,)(?:"(?:[^"]|"")*"|[^,])*/g : /(?<=^|;)(?:"(?:[^"]|"")*"|[^;])*/g)].map(({ 0: cell, index }) => [index, cell])
  let at = 0
  return row.split(mark).map(cell => { const found = [at, cell]; at += cell.length + mark.length; return found })
}
// sqlite prints "id|name". With blanks around it the sign belongs to another kind of table.
const markOf = row => [',', '\t', ';', ...(/^\||\|$|\s\||\|\s/.test(row) ? [] : ['|'])].toSorted((a, b) => row.split(b).length - row.split(a).length)[0]
// "**パスワード**<br>（初期）※" is the name of a password.
const clean = cell => cell.replace(/<br\s*\/?>/gi, ' ').replace(/^[\s*_`"'「『【]+|[\s*_`"'」』】※＊†]+$/g, '').replace(/[【\[]([^【】[\]]*)$/, '（$1）')

// What a column or a row is about, by its name. "ID/PW" speaks of two things, and the cell holds them in the same order.
const together = /^(?:ログイン|アカウント|認証|接続)\s?情報$|^(?:login|account)\s?info(?:rmation)?$/i
const LONG = 300, nothing = { levels: [0] }
function topicOf(cell) {
  if (cell.length > LONG) return nothing
  const name = clean(cell), parts = name.split(/\s*(?:[/／・＆&]|\bor\b|と)\s*/), levelOf = part => part === 'PASS' ? 3 : /\b(?:to|must|should|will|can|cannot|not) pass$/i.test(part) ? 0 : secrecy(part)
  return parts.length > 1 && parts.some(levelOf) ? { levels: parts.map(levelOf) } : { levels: [levelOf(name)], isLogin: together.test(name) }
}
const isSecretTopic = ({ levels, isLogin }) => isLogin || levels.some(Boolean)

// The words of a cell that may be values: "旧: …<br>新: …", "`…` / `…`", "… → …", "…（初回変更）"
const parting = /<br\s*\/?>|\s+[/／|]\s+|\s*(?:→|⇒|->|、)\s*/gi, told = /^\s*(?<name>[^\s:：/]{1,20}?)(?:\s*：\s*|:\s+|(?<=[^\x00-\x7f]):\s*)(?=\S)/, note = /\s*(?:（[^（）]*）|\s\([^()]*\)|\([^()]*[^\x00-\x7f()][^()]*\)|※.*)\s*$/
function* wordsIn(text) {
  const cuts = [...text.matchAll(parting)].map(({ 0: { length }, index }) => [index, index + length]), ends = [...cuts.map(([start]) => start), text.length]
  for (const [k, at] of [0, ...cuts.map(([, end]) => end)].entries()) {
    const piece = text.slice(at, ends[k]), label = told.exec(piece), lead = label?.[0].length ?? 0, rest = piece.slice(lead).replace(note, ''), inner = rest.replace(/^[\s*`"'「『]+/, ''), value = inner.replace(/[\s*`"'」』]+$/, '')
    yield { at: at + lead + rest.length - inner.length, value, name: label?.groups.name }
  }
}
// Beside a name a sentence, a call or a pattern may stand as well.
const isTold = value => /\s/.test(value) || (/[()[\]\\]/.test(value) && !looksMade(value))
// The secrets of one cell below or beside such a name
function inCell({ levels, isLogin }, text, offset, add, loose, isWord = false) {
  if (text.length > LONG) { const value = text.trim(); if (!/\s/.test(value) && isSecret(Math.max(...levels), value, loose)) add(offset + text.indexOf(value), value); return }
  if (levels.length === 2) {
    // A password may hold the sign that parts the two.
    const cut = /^(?<first>[^/／・]*?)\s*[/／・]\s*(?<second>.+)$/d.exec(text.replace(/<br\s*\/?>/gi, gap => ' / '.padEnd(gap.length).slice(0, gap.length)))
    if (cut) { for (const [k, key] of ['first', 'second'].entries()) for (const { at, value } of wordsIn(cut.groups[key])) if (isSecret(levels[k], value, loose)) add(offset + cut.indices.groups[key][0] + at, value); return }
  }
  // Beside a name, several words are rather a list of names than several secrets: "`id_rsa` / `id_ed25519`"
  const words = [...wordsIn(text)], level = isLogin || levels.length > 1 || (isWord && words.length > 1) ? 1 : levels[0]
  for (const { at, value, name = '' } of words) if (isSecret(secrecy(name) || level, value, loose) && !(isWord && isTold(value))) add(offset + at, value)
}

// ---- Rows
// One row below the names. Where it has more cells than there are names, or fewer, a sign inside of a value has moved the others. So look from both ends, and at whatever nobody writes by hand.
function inRow(cells, topics, offset, add, loose) {
  if (cells.length === topics.length) return cells.forEach(([at, cell], k) => { if (isSecretTopic(topics[k])) inCell(topics[k], cell, offset + at, add, loose) })
  const levels = topics.map(topic => Math.max(...topic.levels)), shift = topics.length - cells.length
  cells.forEach(([at, cell], k) => { const text = cell.trim().replace(/^["'`*]+|["'`*]+$/g, ''), level = shift > 0 ? 0 : Math.max(levels[k] ?? 0, levels[k + shift] ?? 0); if (isSecret(level || 1, text, loose)) add(offset + at + cell.indexOf(text), text) })
}
// Names hold no dates, addresses and generated words. "b2b_flg" and "md5sum" are names, although letters and digits are mixed in them.
const isData = cell => { if (cell.length > LONG) return true; const text = clean(cell).replace(/[（(][^（）()]*[）)]/g, ''); return /^\d[\dA-F]*$|^[\d.,:/\s-]*\d[\d.,:/\s-]*$/.test(text) || /@|:\/\//.test(text) || (text.length > 60 && /\W/.test(text)) || /(?:\S+\s+){4}/.test(text) || text.split(/\s+/).some(word => looksMade(word) && !(/^[A-Za-z]+(?:\d{1,3}[A-Za-z]*){0,2}(?:[_-][A-Za-z]*\d{0,3}[A-Za-z]*)*$/.test(word) && word.replace(/\D/g, '').length < 5)) }
// Names that columns have, and nobody takes for a password
const isColumn = cell => /[^\x00-\x7f]|^(?:id|no\.?|name|user(?:_?name)?|login|e?-?mail|tel\.?|host|port|url|role|type|notes?|status|region|server|env|amount|bucket|schema|\w+_(?:id|no|at|on|by|name|date|time|type|flg|flag|count))$/i.test(clean(cell))
const filled = cells => cells.filter(([, cell]) => /[^\s*_`"']/.test(cell)).length
const isRuled = row => /^[\s|:+-]*-[\s|:+-]*$/.test(row)
// Lines that are drawn with signs of their own: ├────┼────┤
const drawn = row => row.replace(/[│┃║]/g, '|').replace(/[─━═]/g, '-').replace(/[\u2500-\u257f]/g, '+')
// A column may tell the type of a field, or what it is for.
const isAbout = cell => /^(?:(?:データ)?型|種類|形式|書式|説明|備考|用途|規則|必須|(?:data ?)?type|format|description|notes?|remarks?|required|rules?|length|桁数?)$/i.test(clean(cell)), isValued = cell => /^(?:値|設定値|設定内容|内容|初期値|既定値|現在値|例|values?|default|current|example)$/i.test(clean(cell)), isPlace = cell => /^(?:本番|検証|開発|ステージング|テスト|ローカル|prod(?:uction)?|staging|stg|dev(?:elopment)?|test|local|qa|uat)\s?(?:環境|の値|用)?$/i.test(clean(cell))

// | DB_PASSWORD | … |  The heading may tell which column holds the value. Elsewhere in such a row only a generated word counts.
function alongRow(cells, heading, offset, add, loose) {
  const valued = heading?.findIndex(([, cell]) => isValued(cell)), isNarrow = filled(cells) <= 2
  for (const [n, [, name]] of cells.entries()) {
    const topic = topicOf(name)
    if (isSecretTopic(topic) && !isData(name)) for (const [k, [at, cell]] of cells.entries()) if (k > n && !(heading && isAbout(heading[k]?.[1] ?? ''))) {
      if (k === (valued > n ? valued : isNarrow ? n + 1 : -1) || (heading && isPlace(heading[k]?.[1] ?? ''))) inCell(topic, cell, offset + at, add, loose, true); else if (cell.length <= LONG && looksMade(clean(cell))) add(offset + at + cell.indexOf(clean(cell)), clean(cell))
    }
  }
}

// Rows between "|", as in Markdown, Backlog ("|h" ends the heading), Jira ("||" stands between the names) and the output of a query. A quotation mark of a mail may stand before them.
function* pipes(rows, isRead) {
  const lead = /^[\s>]*(?=\|)/, isRow = i => i < rows.length && isRead(i) && (lead.test(rows[i]) || isRuled(rows[i].replace(/^[\s>]+/, '')) || (rows[i].includes('|') && (isRuled(rows[i + 1] ?? '') || isRuled(rows[i - 1] ?? '') || /[^|]\|[^|]/.test(rows[i - 1] ?? ''))))
  for (let i = 0; i < rows.length; i++) {
    const block = []
    for (; isRow(i); i++) block.push(i)
    // Without a sign before the first cell only a line below the names makes a table of it.
    if (block.some(k => lead.test(rows[k]) || isRuled(rows[k]))) yield block
  }
}
function inPipes(given, starts, head, add, isRead, titles) {
  const rows = given.map(drawn)
  const above = head?.split('\n') ?? [], last = above.findLastIndex((row, i) => row.includes('|') && !isRuled(row) && isRuled(above[i + 1] ?? ''))
  for (const block of pipes(rows, isRead)) {
    if (!(block[0] === 0 && last >= 0) && !block.some(i => keyword.test(rows[i]) || /ログイン|アカウント|認証|接続|login|account/i.test(rows[i]))) continue
    const bodyOf = i => rows[i].replace(/^[\s>]+/, gap => gap.replaceAll('>', ' ')), split = (i, mark = '|') => cellsOf(bodyOf(i), mark), written = block.filter(i => !isRuled(bodyOf(i))), first = written[0]
    if (first === undefined) continue
    const next = block[block.indexOf(first) + 1], isSure = next !== undefined && isRuled(bodyOf(next)), isMarked = /\|\s*h\s*$/.test(rows[first]), isDouble = /^\s*\|\|.*\|\|\s*$/.test(bodyOf(first))
    let heading = null, isAbove = false
    if (isSure || isMarked || isDouble) heading = split(first, isDouble ? '||' : '|')
    else if (first === 0 && last >= 0) { heading = cellsOf(above[last], '|'); isAbove = true }
    // Nothing shows that the first row holds names, and "pass" alone is the result of a test as well.
    else if (written.length > 1 && split(first).length > 4 && split(first).length === split(written[1]).length && !split(first).some(([, cell]) => isData(cell)) && split(first).some(([, cell]) => !/^\W*pass\W*$/i.test(cell) && isSecretTopic(topicOf(cell)))) heading = split(first)
    const topics = heading?.map(([, cell]) => topicOf(cell)) ?? [], isNamed = topics.some(isSecretTopic)
    for (const i of written) {
      // People leave the names out, and write the first pair where they belong.
      if (heading && i === first && !isAbove) { titles.add(i); if (split(i).some(([, cell]) => isData(cell))) alongRow(split(i), null, starts[i], (at, value) => { if (looksMade(value)) add(at, value) }, 'code'); continue }
      const cells = split(i)
      if (isNamed) inRow(cells, topics, starts[i], add, 'code'); else alongRow(cells, heading, starts[i], add, 'code')
    }
  }
}

// CSV, and columns between tabs. A title may stand above the names, and `head` holds the first lines of a long file of which only a part is read here.
function inLists(rows, starts, head, add, { isFile, isRead, titles }) {
  let heading = null, topics = [], isBegun = false
  const isNames = (row, next, isSure) => {
    const mark = markOf(row), cells = cellsOf(row, mark), below = cellsOf(next ?? '', mark)
    // In a file of such rows the name of a secret among them settles it, as long as the row does not begin with a number and holds nothing generated. A date may stand in the title above them.
    const isSettled = isSure && !isData(cells[0][1]) && cells.some(([, cell]) => isSecretTopic(topicOf(cell)))
    if (filled(cells) < 2 || cells.some(([, cell]) => isData(cell) && !(isSettled && !looksMade(clean(cell))))) return null
    // "smtp_password,…" above "smtp_host,…" is the first pair of a list, and names no column.
    const isPair = cells.length === 2 && isSecretTopic(topicOf(cells[0][1])) && !isColumn(cells[1][1])
    if (isSure && isPair && (isData(cells[1][1]) || !next?.trim() || /^\W*[A-Za-z][\w-]*[_.][\w.-]*\W*$/.test(below[0][1]))) return null
    // Outside of a file of its own kind a comma may stand in any sentence.
    const isPlain = cell => !/[:=()[\]{}<>'";*]|[_.]$/.test(cell.trim().replace(/[（(][^（）()]*[）)]$/, ''))
    if (!isSure && !(cells.every(([, cell]) => isPlain(cell) && !cell.includes('/')) || (below.length === cells.length && (mark === '\t' || mark === '|' || (cells.length > 2 && isData(below[0][1]))) && cells.every(([, cell]) => isPlain(cell) || !isSecretTopic(topicOf(cell)))))) return null
    return { mark, cells, isPair }
  }
  const take = found => { if (!found) return; isBegun = true; heading = found; topics = found.cells.map(([, cell]) => topicOf(cell)) }
  const above = head?.split('\n') ?? []
  above.forEach((row, i) => { if (isFile ? !isBegun : !heading && keyword.test(row)) take(isNames(row, above[i + 1], isFile)) })
  if (head) isBegun = true
  rows.forEach((row, i) => {
    if (!isRead(i)) { heading = null; return }
    if (heading) {
      const cells = cellsOf(row, heading.mark)
      if (isFile || cells.length === topics.length) {
        if (topics.some(isSecretTopic)) inRow(cells, topics, starts[i], add)
        else if (keyword.test(row)) alongRow(cells, heading.cells, starts[i], add)
        return
      }
      if (isRuled(row)) return
      heading = null
    }
    if (isFile ? !isBegun : keyword.test(row)) {
      take(isNames(row, rows[i + 1], isFile))
      // Two words alone may be a name and its value as well.
      if (heading && !heading.isPair && topics.some(isSecretTopic)) titles.add(i)
    }
    // The first row holds data already.
    if (isFile && !heading && keyword.test(row)) alongRow(cellsOf(row, markOf(row)), null, starts[i], add)
  })
}

// A result that is printed in columns, with a line of dashes below the names. A wide character counts as one or as two, whichever makes the columns fit.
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
  const columns = [...line.matchAll(/[-=]+/g)].map(({ index }) => index), levels = printed(names, columns).map(words => secrecy(words.map(([, word]) => word).join(' ')))
  if (levels.some(Boolean)) for (let row = 0; row < rows.length && rows[row].trim() && (columns.length > 1 || !/\S\s+\S/.test(rows[row])); row++) printed(rows[row], columns).forEach((words, k) => { for (const [at, word] of words) if (isSecret(levels[k], word)) add(starts[row] + at, word) })
}
// NAME   PASSWORD: names in capitals, and the values below them begin where they do
function inCapitals(rows, starts, add, titles) {
  rows.forEach((row, i) => {
    if (!keyword.test(row) || !/^\s*[A-Z][A-Z\d_()-]*(?: [A-Z][A-Z\d_()-]*)*(?:\s{2,}[A-Z][A-Z\d_()-]*(?: [A-Z][A-Z\d_()-]*)*)+\s*$/.test(row)) return
    titles.add(i)
    inPrinted([row, row.replace(/[^\s](?:[^\s]| (?=\S))*/g, name => '-'.repeat(name.length))], rows.slice(i + 1), starts.slice(i + 1), add)
  })
}
// psql \x: "-[ RECORD 1 ]----" and below it one name and one value in each line. Somebody may quote only a part of it.
function inRecords(rows, starts, add, isRead, titles) {
  let isInside = false
  rows.forEach((row, i) => {
    if (/^-\[ RECORD \d+ \]/.test(row)) { isInside = true; return }
    const found = (isInside || (isRead(i) && !titles.has(i))) && /^\s*(?<name>[\w\x80-\uffff]+(?:[.-][\w\x80-\uffff]+)*)\s*\|\s?(?<value>[^|]*(?:\|[^|]+)*)$/d.exec(row)
    if (!found) { isInside = false; return }
    const value = found.groups.value.trimEnd()
    if (isSecret(secrecy(found.groups.name), value)) add(starts[i] + found.indices.groups.value[0], value)
  })
}

// The answer holds the lines with the names. `isRead` tells which lines may hold such lists. In a document these are the ones between "```", and "|" counts everywhere outside of programs.
export function inTables(rows, starts, head, add, { isFile, isRead, isPiped }) {
  const titles = new Set()
  inPipes(rows, starts, head, add, isPiped, titles)
  inLists(rows, starts, head, add, { isFile, isRead, titles })
  inRecords(rows, starts, add, isRead, titles)
  inCapitals(rows, starts, add, titles)
  const above = head?.split('\n') ?? [], last = above.findIndex((row, i) => keyword.test(row) && isPrinted(row, above[i + 1] ?? ''))
  if (last >= 0) inPrinted([above[last], above[last + 1]], rows, starts, add)
  // Lines of "=" stand around the tables of reStructuredText, and around nothing else.
  rows.forEach((row, i) => { if ((isRead(i) || /^\s*={2,}(?:\s+={2,})+\s*$/.test(rows[i + 1] ?? '')) && keyword.test(row) && isPrinted(row, rows[i + 1] ?? '')) { titles.add(i); inPrinted([row, rows[i + 1]], rows.slice(i + 2), starts.slice(i + 2), add) } })
  return titles
}

// <tr><th>ID</th><th>Password</th></tr> and the rows below it. The answer tells where the names stand.
export function inPages(text, add) {
  const titles = []
  let topics = null
  for (const { 0: row, index } of text.matchAll(/<table\b[^>]*>|<tr\b[^>]*>(?:(?!<\/tr>|<tr\b)[\s\S]){0,20000}/gi)) {
    if (/^<table/i.test(row)) { topics = null; continue }
    const cells = [...row.matchAll(/<t(?<kind>[hd])\b[^>]*>(?<text>(?:(?!<\/?t[hdr]\b)[\s\S])*)/dgi)].map(({ groups, indices }) => ({ ...groups, at: index + indices.groups.text[0] }))
    if (cells.length && cells.every(cell => /h/i.test(cell.kind))) { topics = cells.map(cell => topicOf(cell.text.replace(/<[^>]*>/g, ''))); titles.push([index, index + row.length]); continue }
    if (topics?.length === cells.length) cells.forEach((cell, k) => { if (isSecretTopic(topics[k])) { const inner = /^(?:\s|<(?!br)[^>]*>)*/i.exec(cell.text)[0].length, value = cell.text.slice(inner).replace(/(?:\s|<\/[^>]*>)+$/, ''); inCell(topics[k], value, cell.at + inner, add, 'code') } })
  }
  return titles
}

// ---- Dumps
// insert into users (name, password) values ('a', '…'), ('b', '…')  The answer tells which parts of the text have such columns.
export function inInserts(text, add) {
  const found = []
  for (const { 1: columns, 0: whole, index } of text.matchAll(/\binsert\s+(?:(?:\w+\s+){0,2}?[\w.$"`[\]\x80-\uffff]+\s*)?\(([^()]{1,4000})\)\s*(?:output\s[^()]*?)?values?\s*/gi)) {
    const levels = columns.split(',').map(name => secrecy(name.trim().replace(/^["'`[]+|["'`\]]+$/g, '')))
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
    const levels = columns.split(',').map(name => secrecy(name.trim().replace(/^"|"$/g, '')))
    if (levels.some(Boolean)) for (let at = index + whole.length, end; at < text.length && !text.startsWith('\\.', at); at = end + 1) {
      end = text.indexOf('\n', at); if (end < 0) end = text.length
      let from = at; for (const [k, cell] of text.slice(at, end).split('\t').entries()) { if (isSecret(levels[k] ?? 0, cell)) add(from, cell); from += cell.length + 1 }
    }
  }
}
