// Where a table holds the values of secrets: a document, a ticket, CSV, the output of a query, a dump, a page.
// The name stands at the head of the column, or before the value in the same row. `add(place, value)` gets what is found.
import { clean, filled, inCell, isAbsent, isCommon, isData, isDescribed, isFailing, isFilled, isFormer, isJapanese, isJudged, isLabel, isNamer, isNumbered, isPass, isPlace, isPlain, isSecretTopic, isSingle, isTelling, isTold, isWhose, levelOf, topicOf, topicsOf } from './cells.mjs'
import { isSecret, keyword, looksMade, plainly } from './secrets.mjs'

// ---- Rows
// The place of each cell. In CSV a comma may stand inside quotation marks, and "\|" is a sign of the value.
function cellsOf(row, mark) {
  if (mark === ',' || mark === ';') return [...row.matchAll(mark === ',' ? /(?<=^|,)(?:"(?:[^"]|"")*"|[^,])*/g : /(?<=^|;)(?:"(?:[^"]|"")*"|[^;])*/g)].map(({ 0: cell, index }) => [index, cell])
  let at = 0
  return row.split(mark === '|' ? /(?<!\\)\|/ : mark).map(cell => { const found = [at, cell]; at += cell.length + mark.length; return found })
}
// sqlite prints "id|name". With blanks around it the sign belongs to another kind of table.
const markOf = given => { const row = given.replace(/&#?\w{2,8};/g, ''); return [',', '\t', ';', ...(/^\||\|$|\s\||\|\s/.test(row) ? [] : ['|'])].toSorted((a, b) => row.split(b).length - row.split(a).length)[0] }

// The names of the columns. Where this row leaves a cell blank, the name above it holds: "| 環境 | 接続 | |" and below it "| | ID | パスワード |".
function headingOf(cells, above) {
  const names = above?.cells.length === cells.length ? cells.map((cell, k) => isFilled(cell[1]) ? cell : above.cells[k]) : cells
  return { cells: names, topics: topicsOf(names), hasGap: names.some(([, cell]) => !isFilled(cell)) }
}
const isNamed = heading => Boolean(heading?.topics.some(isSecretTopic)), isName = ([, cell]) => !isData(cell) && !isAbsent(cell) && (isCommon(cell) || isSecretTopic(topicOf(cell)))
// What a list of settings holds beside a password
const isItem = cell => /^(?:(?:\w+_)?(?:time_?zone|charset|encoding|locale|driver|timeout|version|protocol|path|pool(?:_?size)?|ssl|tls|prefix|engine|collation|endpoint|debug|mode|format|level|interval|retries|cache|domain|realm|issuer|audience|callback|from|sender|queue|topic|channel|cluster|namespace|container|image|branch|os|region|bucket|user|username|database)|(?:max|min)_?\w+|\w+_(?:url|host|port|name|size|limit)|.*(?:バージョン|プロトコル|スキーマ|リージョン|ゾーン|文字コード|照合順序|タイムアウト|方式|ドメイン|エンドポイント|ドライバー?|ブランチ|上限|サイズ))$/i.test(clean(cell)) || /^[A-Z]+(?:_[A-Z]+)+$/.test(clean(cell)), isEntry = cell => isName(cell) || isItem(cell[1])
// "cache.ttl,3600": the name of a setting beside what only a setting holds
const isSetting = ([name, value]) => /^\W*[a-z][a-z\d-]*(?:[._][a-z][a-z\d-]*)+\W*$/.test(name[1]) && /^\W*(?:[\d.]+(?:ms|s|m|h|[kmg]b)?|on|off|true|false|yes|no|debug|info|warn(?:ing)?|error|none|null|(?:jdbc:)?\w+:\/\/.*|utf-?8\w*)\W*$/i.test(value?.[1] ?? '')
// 「ユーザー名」 and "host" name one thing, and 「項目」 or "name" stand above many of them.
const isOwn = cell => isEntry(['', cell]) && ((!isLabel(cell) && !isNamer(cell)) || /(?:ユーザー|ログイン|ホスト|サーバー?|DB|データベース|スキーマ|バケット|アカウント|サービス)名$|(?:user|host|db|database|server|service|login|account|bucket)[_ ]?name$/i.test(clean(cell)))
// "| ID | app | PW | … |": names and values by turns
const isPaired = cells => cells.length % 2 === 0 && cells.filter((cell, k) => k % 2 === 0 && isFilled(cell[1])).length > 1 && cells.every((cell, k) => k % 2 ? !isName(cell) && !(isJapanese(cell[1]) && isSecretTopic(topicOf(cells[k - 1][1]))) : isName(cell) || !isFilled(cell[1]))
// "app" is a name as well, so in "| ID | app | PW | … |" it may stand between two of them.
const isTurning = cells => cells.length % 2 === 0 && cells.every((cell, k) => k % 2 || isName(cell) || !isFilled(cell[1]))
// Such a row names the columns nevertheless when a value stands below the name of a secret, as in a table that begins with "id,nickname,password,birthday"
const holdsBelow = (cells, later) => { const topics = topicsOf(cells); return later.some(row => row.length === cells.length && row.some((cell, k) => isSecretTopic(topics[k]) && !isName(cell) && (isData(cell[1]) || isSingle(cell[1]) || /^[!-~]{4,200}$/.test(clean(cell[1]))))) }
// Does this row name the columns, although no sign of the format says so? `next`: the row below it, `later`: some more of them. `isFree`: nothing above it belongs to the same table, or only a title does.
function isNaming(cells, next, isFree, { isResult, above, isList, later = () => [next] } = {}) {
  const own = cells.filter(([, cell]) => isFilled(cell))
  if (!next || own.length < 2 || !own.some(([, cell]) => isTelling(cell)) || own.some(([, cell]) => isData(cell)) || isDescribed(cells)) return false
  const topics = topicsOf(cells), secrets = topics.flatMap((topic, k) => isSecretTopic(topic) && !(topic.isPass && isResult?.(k, above?.cells[k]?.[1] ?? '')) ? [k] : [])
  if (!secrets.length) return false
  // Below the name of a secret stands a value, and no name of something else: "| password | パスワード |" above "| email | メール |" are two fields.
  const isListed = secrets.some(k => next[k] && isName(next[k]) && isJapanese(next[k][1]) === isJapanese(cells[k][1]))
  const isStrict = cells.every(([, cell], k) => !isFilled(cell) || isSecretTopic(topics[k]) || isCommon(cell))
  // Names are written in one language: "| login | パスワード | password |" translates a word.
  const isEven = new Set(own.filter(([, cell]) => !/^(?:.*ID|No\.?|URL|DB|IP|PW)$/i.test(clean(cell))).map(([, cell]) => isJapanese(cell))).size < 2
  if ((isPaired(cells) || (isTurning(cells) && !isStrict)) && !holdsBelow(cells, later())) return false
  // "| パスワード | … |" is rather one name and its value, unless a value begins the next rows as well.
  if (cells[secrets[0]] === own[0]) {
    // "| password | パスワード |" above "| nickname | ニックネーム |" translates.
    const [at] = secrets, holds = k => holdsBelow([cells[k]], later().map(row => row.slice(k, k + 1))), isItems = next[at] && (isEntry(next[at]) || isSetting(next.slice(at))), isTranslated = secrets.some(k => isJapanese(cells[k][1]) !== isJapanese(cells[at][1]) && !holds(k))
    return isFree && !isItems && ((isStrict && isEven) || (!isList && !isTranslated && isPlain(clean(own[0][1])) && filled(next) > 0 && secrets.some(holds)))
  }
  return isFree ? isStrict || !isListed : isStrict && !isListed && isEven
}

// "Pass" above "tsubaki99" is a password, whatever else stands there, and a short number below it counts as well. So is 「パス」 where nothing below it is a path.
const settled = (heading, rows) => ({ ...heading, topics: heading.topics.map((topic, k) => {
  const isShort = clean(heading.cells[k][1]) === 'パス'; if (!isShort && !topic.isPass) return topic
  const values = rows.flatMap(cells => cells[k] ? [clean(cells[k][1])] : []), isMixed = value => /[a-z]{3}.*\d|\d.*[a-z]{3}/i.test(value) || looksMade(value)
  if (isShort) return values.some(value => /[\/\\]|\.[a-z]{2,5}$/i.test(/^[!-~]*/.exec(value)[0]) || /\s(?:>|＞|→)\s/.test(value)) ? { levels: [0], isPath: true } : values.some(isMixed) ? { levels: [3] } : topic
  return values.some(value => (isMixed(value) || /[a-z]{6}|[a-z]+-[a-z]+-/i.test(value)) && !isFailing(value) && !isPass(value)) ? { ...topic, isPass: false } : topic
}) })

// One row below the names. Where it has more cells than there are names, a sign inside of a value has moved the others: look from both ends, and at whatever nobody writes by hand. Of a shorter row the last cells were left out.
function inRow(cells, topics, offset, add, loose) {
  if (cells.length <= topics.length) return cells.forEach(([at, cell], k) => inCell(isSecretTopic(topics[k]) ? topics[k] : { levels: [cells.length < topics.length ? 1 : 0] }, cell, offset + at, add, loose, { isNames: isNamer(cells[0][1]) }))
  const levels = topics.map(topic => Math.max(...topic.levels)), shift = topics.length - cells.length
  cells.forEach(([at, cell], k) => inCell({ levels: [Math.max(levels[k] ?? 0, levels[k + shift] ?? 0) || 1] }, cell, offset + at, add, loose))
}
// | DB_PASSWORD | … |  The heading may tell which column holds the value. Elsewhere in such a row only a generated word counts. A row may have thousands of cells, but no value stands far behind its name.
// `isResult`: whether "PASS" in this column is the result of a test. `kinds`: in a page "h" is a name and "d" a value.
const FAR = 40
function alongRow(cells, heading, offset, add, loose, { isResult, kinds } = {}) {
  const own = cells.flatMap(([, cell], k) => isFilled(cell) ? [k] : []), nameOf = k => heading?.cells[k]?.[1] ?? '', isEven = isPaired(cells) || isPaired(own.map(k => cells[k]))
  // Below "ユーザー名,yamada" stands no column of names: that row is a pair as well.
  const isBare = !isDescribed(cells) && (!heading || isOwn(nameOf(own[0])))
  for (const [turn, n] of own.entries()) {
    const name = cells[n][1]
    if (!isTelling(name)) continue
    const topic = topicOf(name)
    if (!isSecretTopic(topic) || isData(name) || (!loose && !isPlain(name))) continue
    if (topic.isPass && isResult?.(n, nameOf(n))) continue
    let others = own.slice(turn + 1, turn + 1 + FAR).filter(k => k <= n + FAR)
    if (isEven) others = others.slice(0, 1)
    else if (kinds?.[n] === 'h' && kinds.includes('d')) others = others.slice(0, others.findIndex(k => kinds[k] === 'h') >>> 0)
    // What stands below another name of a secret belongs to that one.
    const open = others.filter(k => !isTold(nameOf(k)) && !heading?.topics[k]?.levels.some(Boolean)), isFirst = isEven || n === own[0] || (heading ? isLabel(nameOf(n)) : Math.max(...topic.levels) > 2)
    // The value stands in a column such as "値", in all of them if each cell is one word, or in the only one with a name of its own: "| 項目 | 東京 | 担当 |"
    const places = open.filter(k => isPlace(nameOf(k))), rare = open.filter(k => !isCommon(nameOf(k))), isEach = heading && (loose || own.length === cells.length) && open.every(k => isSingle(cells[k][1]))
    // Without any names above it, the values are what stands right behind the name: "| パスワード | … | … | 初回変更あり |"
    const nearest = isBare && isPlain(name) ? open.filter(k => !(isPlace(cells[k][1]) && !/\d/.test(cells[k][1])) && !isCommon(cells[k][1])) : [], end = nearest.findIndex(k => !isSingle(cells[k][1]))
    const chosen = [...(places.length ? places : !isFirst ? [] : isEach ? open : rare.length === 1 ? rare : []), ...(isFirst || n === own[0] ? nearest.slice(0, end >>> 0) : [])]
    // A column of remarks holds the value where the other cells hold none: "| パスワード | 変更済み | 旧: … |"
    const isGiven = open.some(k => /[!-~]/.test(cells[k][1]))
    for (const k of others) {
      if (heading?.topics[k]?.isPath) continue
      const [at, cell] = cells[k], isValue = chosen.includes(k) || isFormer(cell)
      if (isValue || (!isNumbered(nameOf(k)) && (!isGiven || !isTold(nameOf(k))))) inCell(isValue ? topic : { levels: [1] }, cell, offset + at, add, loose, { isBeside: true, isNames: isNamer(nameOf(k)) })
    }
  }
}
// By the names above, and by a name in the row itself: "| 接続情報 | 値 |" and below it "| パスワード | … |"
function inBody(cells, heading, offset, add, loose, more) {
  if (isNamed(heading)) {
    // "| APIキー | 値 |": the first cell of each row says whose it is, and may name something else.
    const [first] = heading.topics, places = heading.cells.flatMap(([, cell], k) => isPlace(cell) && !isSecretTopic(heading.topics[k]) ? [k] : []), isOther = isName(cells[0]) || isWhose(cells[0][1])
    // In "| パスワード | お店 |" the first column holds it, and the other one tells where.
    const isHeld = k => isSingle(cells[0][1]) && !/(?:値|内容|values?)$/i.test(clean(heading.cells[k][1]))
    // Of 「接続情報」 nobody knows which part is the secret, and in a column of its own each value has its name beside it.
    inRow(cells, heading.topics.map((topic, k) => !k && isOther ? { levels: [0] } : places.includes(k) && !isOther && !first.isLogin && !isHeld(k) ? first : topic), offset, add, loose)
    // The remark about a password may name the one before: 「旧: …」
    const topic = heading.topics.find(isSecretTopic); if (cells.length === heading.cells.length) for (const [k, [at, cell]] of cells.entries()) if (!isSecretTopic(heading.topics[k]) && isTold(heading.cells[k][1]) && isFormer(cell)) inCell(topic, cell, offset + at, add, loose, { isBeside: true })
  }
  if (cells.some(([, cell]) => isTelling(cell))) alongRow(cells, heading, offset, add, loose, more)
}
// A column with "PASS" in it holds results where another cell says "FAIL", or where it stands again and again and no other name does.
function resultsOf(rows) {
  const known = new Map(), look = n => { const column = rows.map(cells => cells[n]?.[1] ?? ''); return column.some(isFailing) || (column.filter(isPass).length > 1 && !column.some(isCommon)) }
  return (n, name) => { if (isJudged(name)) return true; if (!known.has(n)) known.set(n, look(n)); return known.get(n) }
}
// The rows of one table from the first to the last. `isSure`: a sign of the format makes names of the row. `isApart`: a line is drawn below the row. `above`: the names of a table that goes on here. `give(n)` hears which rows hold names.
function inRows(lines, above, add, loose, give, following) {
  let heading = above, isFull = false
  const isThin = lines.every(({ cells }) => cells.length === 1), isResult = resultsOf(lines.map(({ cells }) => cells))
  lines.forEach(({ cells, offset, isSure, isApart, kinds }, n) => {
    const isFree = isApart || (!isFull && (!n || !heading || heading.hasGap)), next = lines[n + 1]?.cells ?? following
    // One column alone, two pairs in every row, and names that everybody uses
    const isOne = isThin && (!n || isApart) && next && isPlain(cells[0][1]) && !isData(cells[0][1]) && isSecretTopic(topicOf(cells[0][1])), isPairs = next && isPaired(cells) && isPaired(next), isUsual = !heading && filled(cells) > 2 && cells.every(([, cell]) => isCommon(cell))
    // <th>Password</th><td>…</td>: this row has its name in front.
    const isBegun = kinds?.includes('h') && kinds.includes('d')
    if ((isSure && !isPairs) || isOne || isUsual || (!isBegun && isNaming(cells, next, isFree, { isResult, above: heading, later: () => lines.slice(n + 1, n + 20).map(line => line.cells) }))) {
      give(n)
      // People leave the names out, and write the first pair where they belong.
      const isPair = cells.some(([, cell]) => isData(cell))
      if (isPair || (!isSure && cells.length === 2 && !isName(cells[1]))) alongRow(cells, null, offset, add, loose)
      heading = isPair && isSecretTopic(topicOf(cells[0][1])) ? null : settled(headingOf(cells, heading), lines.slice(n + 1, n + 50).map(line => line.cells)); isFull = false
      return
    }
    // A title has fewer cells than the rows below it.
    isFull ||= cells.length > 1 && filled(cells) === cells.length && !(cells.length < next?.length)
    inBody(cells, heading, offset, add, loose, { isResult, kinds })
  })
  return heading
}

// ---- Rows between "|", as in Markdown, Backlog ("|h" ends the heading), Jira ("||" stands between the names), Redmine ("|_. name") and the output of a query. A quotation mark of a mail may stand before them.
const isRuled = row => /^[\s|:+=-]+$/.test(row) && /[-=]/.test(row)
// Lines that are drawn with signs of their own: ├────┼────┤  Before the name of a file they draw a tree: ├── a.txt
const drawn = row => /[├└][─━]+\s?[^\s─-╿]/.test(row) ? row.replace(/[─-╿]/g, ' ') : row.replace(/[│┃║]/g, '|').replace(/[─━═]/g, '-').replace(/[\u2500-\u257f]/g, '+')
function* pipes(rows) {
  const lead = /^[\s>]*(?=\|)/, isRow = i => i < rows.length && (lead.test(rows[i]) || isRuled(rows[i].replace(/^[\s>]+/, '')) || rows[i].includes('|'))
  for (let i = 0; i < rows.length; i++) {
    const block = []
    for (; isRow(i); i++) block.push(i)
    // Without a sign before the first cell only a line below the names makes a table of it.
    if (block.some(k => lead.test(rows[k]) || isRuled(rows[k]))) yield block
  }
}
// The cells of a row. A sign before the first one and behind the last one may be there or not, in every row by itself.
function barred(body, size, isOpen, mark = '|') {
  const cells = cellsOf(body, mark)
  if (cells.length > 1 && /\|\s*$/.test(body)) cells.pop()
  if (cells.length > 1 && /^\s*\|/.test(body) && (isOpen || cells.length > size)) cells.shift()
  return cells
}
// "_. name" and "~name" are names, ">. 12" stands at the right side. The signs are no part of the cell.
const style = /^\s*(?:(?:_|[<>=^~]|[\\/]\d{1,2}|\([^()]{0,40}\)|\{[^{}]{0,80}\}){1,6}\.(?=\s)|~(?=[^\s/~]))/
function inPipes(given, starts, add, isCoded, titles, read) {
  const rows = given.map(drawn)
  let earlier = null
  const blocks = [...pipes(rows)]
  for (const [b, block] of blocks.entries()) {
    const isNext = earlier && block[0] - earlier.end <= 2
    if (!isNext && !block.some(i => keyword.test(rows[i]) || /ログイン|アカウント|認証|接続|login|account|パス(?![ァ-ヴー])/i.test(rows[i]))) continue
    // Below the names "|-|-|" is a line. Further down it is a row of which nothing is known.
    const bodies = new Map(block.map(i => [i, rows[i].replace(/^[\s>]+/, gap => gap.replaceAll('>', ' '))])), isLine = i => bodies.has(i) && isRuled(bodies.get(i)) && (i - block[0] < 2 || /[-=]{2}/.test(bodies.get(i))), isLed = i => /^\s*\|/.test(bodies.get(i))
    let written = block.filter(i => !isLine(i))
    // A command above its result holds "|" as well.
    const ruled = block.filter(isLine), led = written.findIndex(isLed)
    if (led > 0 && (!ruled.length || ruled.some(i => /^\s*[|]?\+/.test(bodies.get(i))))) written = written.slice(led)
    if (!written.length) continue
    // In a table with "|h", "||…||" is a row whose first and last cells are blank.
    const isOpen = isLed(written[0]), size = barred(bodies.get(written[0]), 0, isOpen).length, ending = /\|\s*h\s*$/, hasEnding = written.some(i => ending.test(bodies.get(i)))
    // In Jira "||パスワード|…|" has its name in front, as long as every row begins so. Otherwise the first cell is blank.
    const isLeading = !hasEnding && written.every(i => /^\s*\|\|[^|]+\|(?!\|)/.test(bodies.get(i)))
    const lines = written.map(i => {
      const body = bodies.get(i), isDouble = !hasEnding && /^\s*\|\|(?:[^|]*\|\|)+\s*$/.test(body), isEnding = ending.test(body), cells = barred(isLeading ? body.replace('||', ' |') : body, size, isOpen, isDouble ? '||' : '|').slice(0, isEnding ? -1 : undefined), signs = cells.map(([, cell]) => style.exec(cell)?.[0] ?? '')
      const isMarked = isEnding || signs.every(sign => /[_~]/.test(sign)), kinds = isLeading || (!isMarked && signs.some(sign => /[_~]/.test(sign))) ? signs.map((sign, k) => (isLeading && !k) || /[_~]/.test(sign) ? 'h' : 'd') : undefined
      return { i, offset: starts[i], isDouble, isMarked, kinds, cells: cells.map(([at, cell], k) => [at + signs[k].length, cell.slice(signs[k].length)]) }
    })
    // The names stand above the first line that has as many parts as there are names. A title above them has fewer.
    let hasNames = false
    lines.forEach((line, n) => {
      const { i, cells, isDouble, isMarked } = line, next = lines[n + 1]?.cells, below = isLine(i + 1) ? bodies.get(i + 1) : null
      line.isApart = below !== null
      line.isSure = isMarked || (next && cells.length > 1 && (isDouble || (line.isApart && !hasNames && [next.length, below.split(/[|+]/).filter(part => /[-=]/.test(part)).length].includes(cells.length))))
      hasNames ||= Boolean(line.isSure)
    })
    // In a program "|" stands between types: only a line below the names makes a table of it.
    const top = lines.findIndex(line => line.isSure && line.isApart), table = top > 0 && !isOpen ? lines.slice(top) : lines
    if (isCoded(written[0]) && top < 0) continue
    for (const { i } of table) read.add(i)
    // A blank line may stand inside of the table, even below the names.
    const [after] = blocks[b + 1] ?? [], following = after - block.at(-1) <= 2 ? barred(rows[after], size, isOpen) : undefined
    const heading = inRows(table, isNext && table[0].cells.length === earlier.cells.length ? earlier : null, add, 'code', n => titles.add(table[n].i), following)
    earlier = heading && { ...heading, end: block.at(-1) }
  }
}

// A cell in quotation marks may go on over several lines: they are one row then, if the row has as many cells as there are names.
function joined(rows, i, mark, size) {
  // Once the cells that end here are taken away, one that begins with "\"" is left. An inch mark opens none: 5" screen
  if (!/(?:^|[,;\t]) {0,3}"/.test(rows[i].replace(/(?<=^|[,;\t]) {0,3}"(?:[^"]|"")*"(?=[ \r]{0,3}(?:[,;\t]|$))/g, ''))) return null
  for (let k = i + 1, text = rows[i]; k < rows.length && k < i + 50; k++) {
    text += '\n' + rows[k]
    if (text.split('"').length % 2 === 0) continue
    const cells = cellsOf(text, mark ?? markOf(text)); return cells.length > 1 && cells.length === (size ?? cells.length) ? { text, cells, end: k } : null
  }
  return null
}
// ---- CSV, and columns between tabs. A title may stand above the names.
function inLists(rows, starts, add, { isFile, isRead, titles, read }) {
  let heading = null, isBegun = false, isPaused = false, done = -1
  const bare = (row, mark) => cellsOf(row, mark).map(([at, cell]) => [at, cell.trim().replace(/^"([^]*)"$/, '$1').split('\n').map(part => part.trim()).join(' ')])
  const later = (i, mark) => rows.slice(i, i + 20).map(row => bare(row, mark))
  const isNames = (row, next, isSure, i) => {
    const mark = markOf(row), cells = bare(row, mark), below = cellsOf(next ?? '', mark), topics = topicsOf(cells), hasSecret = topics.some(isSecretTopic)
    if (isPaired(cells) && !holdsBelow(cells, later(i, mark))) return null
    // One column alone
    if (cells.length < 2) return isSure && hasSecret && next?.trim() && !next.includes(mark) ? { mark, cells } : null
    // The name of a secret among them settles it, as long as the row holds nothing generated, and begins with a number only before two names at least. A date may stand beside them, or in the title above them.
    const isSettled = hasSecret && (!isData(cells[0][1]) || (cells.length > 2 && isSecretTopic(topics.at(-1)) && /^\d{1,3}$/.test(clean(cells[0][1])))), isNumber = cell => /^[\d.,:/\s-]*$/.test(clean(cell))
    if (filled(cells) < 2 || (!isSure && isDescribed(cells)) || cells.some(([, cell]) => isData(cell) && !(isSettled && (isSure ? !looksMade(clean(cell)) : isNumber(cell))))) return null
    // "smtp_password,…" above "smtp_host,…" is the first pair of a list, and names no column. A remark may stand behind each.
    const isLed = isSecretTopic(topics[0]) && !isEntry(cells[1]), isPair = cells.length === 2 && isLed
    if (isSecretTopic(topics[0]) && (isEntry(below[0]) || (isLed && isSetting(below)))) return null
    // No two columns have the same name, unless each secret stands beside its user. Below the names there is a row at least.
    if (isSure && ((!hasSecret && isRepeating(cells)) || (isLed && !next?.trim()))) return null
    if (isPair && (isSure && (isData(cells[1][1]) || !next?.trim() || /^\W*[A-Za-z][\w-]*[_.][\w.-]*\W*$/.test(below[0][1])))) return null
    if (!isSure && !(cells.every(([, cell]) => isPlain(cell) && !cell.includes('/')) || (below.length === cells.length && (mark === '\t' || mark === '|' || (cells.length > 2 && /^[\s"']*(?:[A-Za-z]{0,6}-?\d+|[\d.,:/-]+)["'\s]*$/.test(below[0][1]))) && cells.every(([, cell], k) => isPlain(cell) || !isSecretTopic(topics[k]))))) return null
    return { mark, cells, isPair }
  }
  const isRepeating = cells => { const words = cells.map(([, cell]) => clean(cell)).filter(Boolean); return new Set(words).size < words.length }
  const isAlike = (cells, size) => cells.length === size && filled(cells) > 1
  const take = (found, i) => { isBegun = true; isPaused = false; heading = { ...settled(headingOf(found.cells, heading), rows.slice(i + 1, i + 50).map(row => cellsOf(row, found.mark))), mark: found.mark, isPair: found.isPair } }
  const isPointing = row => keyword.test(row) || /値|本番|検証|変更後|パス(?![ァ-ヴー])|\bvalue|\bprod|\bstaging/i.test(row)
  // Another table may begin right below the first one, or below a title that has as many cells.
  const renames = (i, mark, isFree) => {
    if (!isTelling(rows[i])) return null
    const cells = bare(rows[i], mark), next = bare(rows[i + 1] ?? '', mark)
    return (mark !== ',' || cells.every(([, cell]) => isPlain(cell))) && isNaming(cells, next, isFree, { isList: mark === ',', later: () => later(i + 1, mark) }) ? { mark, cells } : null
  }
  // The rows around a row that have as many cells
  const reach = (i, mark, size, most) => { const isIt = k => k >= 0 && k < rows.length && cellsOf(rows[k], mark).length === size; let from = i, to = i; while (i - from < most && isIt(from - 1)) from--; while (to - i < most && isIt(to + 1)) to++; return [from, to] }
  const nearby = (i, mark, size) => { const [from, to] = reach(i, mark, size, 50); return rows.slice(from, to + 1).map(row => cellsOf(row, mark)) }
  const more = (i, cells, mark) => { let results; return { isResult: (n, name) => (results ??= resultsOf(nearby(i, mark, cells.length)))(n, name) } }
  rows.forEach((row, i) => {
    if (i <= done) return
    // Behind a blank line another list may begin.
    if (!isRead(i, row) || (isFile && i && !rows[i - 1].trim() && keyword.test(row) && isNames(row, rows[i + 1], true, i + 1))) heading = null
    if (!isRead(i, row)) return
    // In a text a list may go on behind a blank line. Whether it does nobody can tell, so only a generated word counts there.
    if (heading && !isFile && !row.trim()) { isPaused = true; return }
    if (heading && isPaused) {
      const cells = cellsOf(row, heading.mark)
      if (cells.length === heading.cells.length && !(isPointing(row) && isNames(row, rows[i + 1], false, i + 1))) return cells.forEach(([at, cell], k) => { if (isSecretTopic(heading.topics[k])) inCell({ levels: [1] }, cell, starts[i] + at, add) })
      heading = null
    }
    if (heading) {
      const whole = joined(rows, i, heading.mark, heading.cells.length), cells = whole?.cells ?? cellsOf(row, heading.mark)
      if (whole) done = whole.end
      // Behind the last tab nothing may be left.
      if (isFile || cells.length === heading.cells.length || (heading.mark === '\t' && cells.length > 1)) {
        const found = renames(i, heading.mark, heading.hasGap || filled(cellsOf(rows[i - 1], heading.mark)) < 2)
        if (found) { take(found, i); titles.add(i); return }
        read.add(i); inBody(cells, heading, starts[i], add, undefined, more(i, cells, heading.mark))
        return
      }
      if (isRuled(row)) return
      // A comma inside of a value makes one cell more.
      if (cells.length > 2 && Math.abs(cells.length - heading.cells.length) < 3 && isNamed(heading)) return cells.forEach(([at, cell]) => inCell({ levels: [1] }, cell, starts[i] + at, add))
      heading = null
    }
    // In a text a list begins behind a line of another kind. "password,varchar,not null" in the middle of one names no columns.
    const mark = markOf(row), size = cellsOf(row, mark).length, isInside = size > 1 && i > 0 && isRead(i - 1, rows[i - 1]) && isAlike(cellsOf(rows[i - 1], mark), size)
    const isStart = isFile ? !isBegun || (i > 0 && !rows[i - 1].trim() && keyword.test(row)) : isPointing(row) && !isInside
    let found = null
    if (isStart) {
      const whole = joined(rows, i)
      const last = whole?.end ?? i
      found = isNames(whole?.text ?? row, rows[last + 1], isFile, last + 1)
      if (found && whole) done = whole.end
      // A file that begins with a row of data has no names. Nor has one that begins with a secret.
      const cells = bare(row, mark); if (isData(cells[0][1]) || (!found && (isSecretTopic(topicOf(cells[0][1])) || isRepeating(cells)))) isBegun = true
    } else if (size > 1) { const [from] = reach(i, mark, size, 20); found = renames(i, mark, rows.slice(from, i).every(row => filled(cellsOf(row, mark)) < size)) }
    if (found) {
      take(found, Math.max(done, i))
      // Two words alone may be a name and its value as well.
      if (!heading.isPair && isNamed(heading)) for (let k = i; k <= Math.max(done, i); k++) titles.add(k)
      return
    }
    if (!keyword.test(row)) return
    const cells = cellsOf(row, mark)
    // The first row holds data already.
    if (isFile) return alongRow(cells, null, starts[i], add, undefined, more(i, cells, mark))
    // password,…  Alone it may be a sentence. Beside "host,…" it is one pair of a list.
    if (size === 2) {
      const [[, name], [at, cell]] = cells, isPair = k => { const [first, second, ...more] = cellsOf(rows[k] ?? '', mark); return !more.length && second && isEntry(first) && !isName(second) && (k === i ? /^\s*\S+\s*$/ : /^\s*\S+(?: \S+){0,3}\s*$/).test(second[1]) }
      if (isPlain(name) && isSecretTopic(topicOf(name))) inCell(isPair(i) && (isPair(i - 1) || isPair(i + 1)) ? topicOf(name) : { levels: [1] }, cell, starts[i] + at, add)
    }
    // In the middle of a list the name may stand before the value. The first line of the list tells what the others are.
    const below = cellsOf(rows[i + 1] ?? '', mark)
    if (size > 2 && isStart && below.length === size && isName(cells[0]) && isEntry(below[0])) return alongRow(cells, null, starts[i], add, undefined, more(i, cells, mark))
    if (size > 2 && (!isStart || isPaired(cells))) { const names = cellsOf(rows[reach(i, mark, size, 200)[0]], mark); alongRow(cells, names.some(([, cell]) => isData(cell)) ? null : headingOf(names), starts[i], add, undefined, more(i, cells, mark)) }
  })
}

// ---- Columns that are printed one below the other
// With a line of dashes below the names. A wide character counts as one or as two, and so does a sign such as "※", whichever makes the columns fit.
const dashes = /^\s*(?:-{2,}(?:\s+-{2,})+|={2,}(?:\s+={2,})+)\s*$/, isWide = c => /[\u1100-\u115f\u2e80-\ua4cf\uac00-\ud7a3\uf900-\ufaff\ufe30-\ufe6f\uff00-\uff60\uffe0-\uffe6]/.test(c), isSign = c => isWide(c) || /[\u00a7-\u00d7\u2010-\u203e\u2100-\u27bf]/.test(c)
function printed(row, columns) {
  const placesOf = isTwo => columns.map(column => { let width = 0, i = 0; while (i < row.length && width < column) width += isTwo(row[i++]) ? 2 : 1; return i }), fits = places => places.filter(at => at && at < row.length && /\s/.test(row[at - 1]) && /\S/.test(row[at])).length
  const places = [placesOf(isWide), placesOf(isSign)].reduce((best, other) => fits(other) > fits(best) ? other : best, columns)
  return places.map((from, k) => [...row.matchAll(/\S+/g)].filter(({ 0: word, index }) => index < (places[k + 1] ?? Infinity) && index + word.length > from).map(({ 0: word, index }) => [index, word]))
}
// Of one column alone, its name and every value are one word. Otherwise it is a title with a line below it, and a text follows.
const isPrinted = (row, next) => dashes.test(next) || (/^\s*\S+\s*$/.test(row) && /^\s*-{4,}\s*$/.test(next))
// `rows` begin with the first line below the dashes.
function inPrinted([names, line], rows, starts, add) {
  const columns = [...line.matchAll(/[-=]+/g)].map(({ index }) => index), whole = words => words.length ? [words[0][0], words.map(([, word]) => word).join(' ')] : [0, ''], heading = headingOf(printed(names, columns).map(whole)), levels = heading.topics.map(topic => Math.max(...topic.levels)), isKeyed = isNamed(heading)
  let isAny = false
  for (let row = 0; row < rows.length && rows[row].trim() && (columns.length > 1 || !/\S\s+\S/.test(rows[row])); row++) {
    if (!isKeyed && !isTelling(rows[row])) continue
    const cells = printed(rows[row], columns); isAny = true
    cells.forEach((words, k) => { if (levels[k]) for (const [at, word] of words) inCell({ levels: [levels[k]] }, word, starts[row] + at, add) })
    alongRow(cells.map(words => words.length ? [words[0][0], rows[row].slice(words[0][0], words.at(-1)[0] + words.at(-1)[1].length)] : [0, '']), heading, starts[row], add)
  }
  return isAny
}
// NAME   PASSWORD: names with a wide gap between them, and the values below them. The first row has as many cells, or begins where the names do.
const gap = /(?:\s{2,}|\u3000+)/
function inColumns(rows, starts, add, isRead, titles) {
  const split = row => row.trim().split(gap).map(cell => [0, cell])
  rows.forEach((row, i) => {
    if (!keyword.test(row) || !isRead(i, row) || /[|─-╿]/.test(row) || !gap.test(row.trim())) return
    // Below a command or a title the names have to be plain ones.
    const cells = split(row), below = split(rows[i + 1] ?? ''), isFree = !isRead(i - 1, rows[i - 1] ?? '') || split(rows[i - 1] ?? '').length < 2
    // "+  password: …" in a change is a sign and a setting.
    if (below.length !== cells.length || cells.some(([, cell]) => /[:=]/.test(plainly(cell))) ) return
    const later = rows.slice(i + 1, i + 20).map(split)
    if (!isNaming(cells, below, isFree, { isResult: resultsOf([cells, ...later]), later: () => later })) return
    titles.add(i)
    const levels = topicsOf(cells).map(({ levels }) => Math.max(...levels))
    for (let k = i + 1; rows[k]?.trim(); k++) {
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
  rows.forEach((row, i) => { if (isPrinted(row, rows[i + 1]) && (isRead(i, row) || /^\s*={2,}(?:\s+={2,})+\s*$/.test(rows[i + 1])) && inPrinted([row, rows[i + 1]], rows.slice(i + 2), starts.slice(i + 2), add)) titles.add(i) })
  return new Set([...titles].filter(i => i >= size).map(i => i - size))
}

// <tr><th>ID</th><th>Password</th></tr> and the rows below it. The answer tells where the names stand.
export function inPages(text, add) {
  const titles = [], tables = [], open = [[]], blank = tag => /^<br/i.test(tag) ? ' / '.padEnd(tag.length) : ' '.repeat(tag.length), sizeOf = (tag, name) => Math.min(100, Number(new RegExp(String.raw`\b${name}\s*=\s*["']?(\d{1,3})`, 'i').exec(tag)?.[1]) || 1)
  for (const { 0: row, index } of text.matchAll(/<\/?table\b[^>]*>|<tr\b[^>]*>(?:(?!<\/tr>|<tr\b|<\/?table\b)[\s\S]){0,20000}/gi)) {
    if (/^<table/i.test(row)) { open.push([]); continue }
    if (/^<\/table/i.test(row)) { if (open.length > 1) tables.push(open.pop()); continue }
    open.at(-1).push({ row, index })
  }
  for (const rows of [...tables, ...open]) {
    // A cell may reach over several columns, or down into the rows below it.
    const reach = []
    const lines = rows.map(({ row, index }) => {
      const cells = [], kinds = [], put = (cell, kind) => { cells.push(cell); kinds.push(kind) }, skip = () => { while (reach[cells.length] > 0) { reach[cells.length]--; put([index, ''], '') } }
      // The tags inside of a cell become blanks, so every word keeps its place.
      for (const { groups, indices } of row.matchAll(/<t(?<kind>[hd])\b(?<tag>[^>]*)>(?<text>(?:(?!<\/?t[hdr]\b)[\s\S])*)/dgi)) {
        skip()
        const wide = sizeOf(groups.tag, 'colspan'), high = sizeOf(groups.tag, 'rowspan')
        for (let k = 0; k < wide; k++) { reach[cells.length] = high - 1; put(k ? [index, ''] : [index + indices.groups.text[0], groups.text.replace(/<[^<>]*>/g, blank)], k ? '' : groups.kind.toLowerCase()) }
      }
      return { cells, kinds, offset: 0, end: index + row.length, index, isSure: !kinds.includes('d') }
    }).filter(({ cells }) => cells.length)
    inRows(lines, null, add, 'code', n => titles.push([lines[n].index, lines[n].end]))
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
