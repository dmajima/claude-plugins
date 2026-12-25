// Where a table holds the values of secrets: a document, a ticket, CSV, the output of a query, a dump, a page.
// The name stands at the head of the column, or before the value in the same row. `add(place, value)` gets what is found.
import { clean, filled, inCell, isAbout, isColumn, isCommon, isData, isDescribed, isFailing, isFilled, isFormer, isJapanese, isJudged, isLabel, isPass, isPlace, isPlain, isSecretTopic, isSingle, isTelling, isTold, isWhose, levelOf, topicOf, topicsOf } from './cells.mjs'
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
const isNamed = heading => Boolean(heading?.topics.some(isSecretTopic)), isName = ([, cell]) => isCommon(cell) || isSecretTopic(topicOf(cell))
// "| ID | app | PW | … |": names and values by turns
const isPaired = cells => cells.length > 3 && cells.length % 2 === 0 && filled(cells) > 2 && cells.every((cell, k) => k % 2 ? !isName(cell) : (isName(cell) && !isData(cell[1])) || !isFilled(cell[1])) && cells.every(([, cell], k) => !k || k % 2 === 0 || !isSecretTopic(topicOf(cells[k - 1][1])) || !isJapanese(cell))
// Does this row name the columns, although no sign of the format says so? `next`: the row below it. `isFree`: nothing above it belongs to the same table, or only a title does.
function isNaming(cells, next, isFree, isResult, above) {
  const own = cells.filter(([, cell]) => isFilled(cell))
  if (!next || own.length < 2 || !own.some(([, cell]) => isTelling(cell)) || own.some(([, cell]) => isData(cell)) || isDescribed(cells) || isPaired(cells)) return false
  const topics = topicsOf(cells), secrets = topics.flatMap((topic, k) => isSecretTopic(topic) && !(topic.isPass && isResult?.(k, above?.cells[k]?.[1] ?? '')) ? [k] : [])
  if (!secrets.length) return false
  // Below the name of a secret stands a value, and no name of something else: "| password | パスワード |" above "| email | メール |" are two fields.
  const isOther = (cell, k) => isFilled(cell[1]) && isJapanese(cell[1]) === isJapanese(cells[k][1]) && isName(cell), isListed = secrets.some(k => next[k] && isOther(next[k], k))
  const isStrict = cells.every(([, cell], k) => !isFilled(cell) || isSecretTopic(topics[k]) || isCommon(cell))
  // Names are written in one language: "| login | パスワード | password |" translates a word.
  const isEven = new Set(own.filter(([, cell]) => !/^(?:.*ID|No\.?|URL|DB|IP|PW)$/i.test(clean(cell))).map(([, cell]) => isJapanese(cell))).size < 2
  // "| パスワード | … |" is rather one name and its value.
  if (cells[secrets[0]] === own[0]) return isFree && isStrict && !isListed && isEven
  return isFree ? isStrict || (!isListed && next.length === cells.length) : isStrict && !isListed && isEven
}

// One row below the names. Where it has more cells than there are names, a sign inside of a value has moved the others: look from both ends, and at whatever nobody writes by hand. Of a shorter row the last cells were left out.
function inRow(cells, topics, offset, add, loose) {
  if (cells.length <= topics.length) return cells.forEach(([at, cell], k) => inCell(isSecretTopic(topics[k]) ? topics[k] : { levels: [cells.length < topics.length ? 1 : 0] }, cell, offset + at, add, loose))
  const levels = topics.map(topic => Math.max(...topic.levels)), shift = topics.length - cells.length
  cells.forEach(([at, cell], k) => inCell({ levels: [Math.max(levels[k] ?? 0, levels[k + shift] ?? 0) || 1] }, cell, offset + at, add, loose))
}
// | DB_PASSWORD | … |  The heading may tell which column holds the value. Elsewhere in such a row only a generated word counts. A row may have thousands of cells, but no value stands far behind its name.
// `isResult`: whether "PASS" in this column is the result of a test. `kinds`: in a page "h" is a name and "d" a value.
const FAR = 40
function alongRow(cells, heading, offset, add, loose, { isResult, kinds } = {}) {
  const own = cells.flatMap(([, cell], k) => isFilled(cell) ? [k] : []), nameOf = k => heading?.cells[k]?.[1] ?? '', isEven = isPaired(cells) || isPaired(own.map(k => cells[k]))
  for (const [turn, n] of own.entries()) {
    const name = cells[n][1]
    if (!isTelling(name)) continue
    const topic = topicOf(name)
    if (!isSecretTopic(topic) || isData(name) || (!loose && !isPlain(name))) continue
    if (topic.isPass && isResult?.(n, nameOf(n))) continue
    let others = own.slice(turn + 1, turn + 1 + FAR).filter(k => k <= n + FAR)
    if (isEven) others = others.slice(0, 1)
    else if (kinds?.[n] === 'h' && kinds.includes('d')) others = others.slice(0, others.findIndex(k => kinds[k] === 'h') >>> 0)
    // Behind the result of a test a sentence follows.
    const isCount = topic.isPass && others.some(k => /[^\x00-\x7f]|\S\s+\S/.test(cells[k][1].trim()))
    // What stands below another name of a secret belongs to that one.
    const open = others.filter(k => !isTold(nameOf(k)) && !heading?.topics[k]?.levels.some(Boolean)), rare = open.filter(k => !isAbout(nameOf(k))), isKnown = open.some(k => isPlace(nameOf(k))), isFirst = isEven || n === own[0] || (heading ? isLabel(nameOf(n)) : Math.max(...topic.levels) > 2)
    const isAll = !isKnown && isFirst && (open.length < 2 || (heading && (loose || own.length === cells.length) && open.every(k => isSingle(cells[k][1]))))
    // A column with a name of its own that nothing else explains holds the value: "| 項目 | 東京 | 担当 |"
    const isLone = !isKnown && isFirst && rare.length === 1
    // A column of remarks holds the value where the other cells hold none: "| パスワード | 変更済み | 旧: … |"
    const isGiven = open.some(k => /[!-~]/.test(cells[k][1]))
    for (const k of others) {
      const [at, cell] = cells[k], isValue = open.includes(k) ? isAll || (isKnown && isPlace(nameOf(k))) || (isLone && k === rare[0]) : isFormer(cell)
      if (isValue || !isGiven || !isTold(nameOf(k))) inCell(isValue && !isCount ? topic : { levels: [1] }, cell, offset + at, add, loose, true)
    }
  }
}
// By the names above, and by a name in the row itself: "| 接続情報 | 値 |" and below it "| パスワード | … |"
function inBody(cells, heading, offset, add, loose, more) {
  if (isNamed(heading)) {
    // "| APIキー | 値 |": each row below tells of one, unless it names something else.
    const [first] = heading.topics, places = isSecretTopic(first) ? heading.cells.flatMap(([, cell], k) => k && isPlace(cell) && !isSecretTopic(heading.topics[k]) ? [k] : []) : [], isOther = places.length > 0 && (isName(cells[0]) || isWhose(cells[0][1])), isOwn = !first.isLogin && !isOther && isFilled(cells[0][1]) && !isData(cells[0][1])
    inRow(cells, heading.topics.map((topic, k) => isOther && !k ? { levels: [0] } : isOwn && places.includes(k) ? first : topic), offset, add, loose)
  }
  if (cells.some(([, cell]) => isTelling(cell))) alongRow(cells, heading, offset, add, loose, more)
}
// A column with "PASS" in it holds results where another cell says "FAIL", or where it stands again and again and no other name does.
function resultsOf(rows) {
  const known = new Map(), look = n => { const column = rows.map(cells => cells[n]?.[1] ?? ''); return column.some(isFailing) || (column.filter(isPass).length > 1 && !column.some(cell => isFilled(cell) && !isPass(cell) && isCommon(cell))) }
  return (n, name) => { if (isJudged(name)) return true; if (!known.has(n)) known.set(n, look(n)); return known.get(n) }
}
// The rows of one table from the first to the last. `isSure`: a sign of the format makes names of the row. `isApart`: a line is drawn below the row. `above`: the names of a table that goes on here. `give(n)` hears which rows hold names.
function inRows(lines, above, add, loose, give, following) {
  let heading = above, isFull = false
  const isThin = lines.length > 1 && lines.every(({ cells }) => cells.length === 1)
  const isResult = resultsOf(lines.map(({ cells }) => cells))
  lines.forEach(({ cells, offset, isSure, isApart, kinds }, n) => {
    const isFree = isApart || (!isFull && (!n || !heading || heading.hasGap)), next = lines[n + 1]?.cells ?? following
    // One column alone
    const isOne = isThin && (!n || isApart) && isSecretTopic(topicOf(cells[0][1])) && next && !isJapanese(next[0][1]) && !isName(next[0])
    if ((isSure && !(isPaired(cells) && (!next || isPaired(next)))) || isOne || isNaming(cells, next, isFree, isResult, heading) || (!heading && !n && filled(cells) > 2 && cells.every(([, cell]) => isCommon(cell)))) {
      give(n)
      // People leave the names out, and write the first pair where they belong.
      const isPair = cells.some(([, cell]) => isData(cell))
      if (isPair) alongRow(cells, null, offset, (at, value) => { if (looksMade(value)) add(at, value) }, loose)
      heading = isPair && isSecretTopic(topicOf(cells[0][1])) ? null : headingOf(cells, heading); isFull = false
      return
    }
    isFull ||= filled(cells) === cells.length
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
// "_. name" and "~name" are names, ">. 12" stands at the right side.
const style = /^\s*(?:(?:_|[<>=^~]|[\\/]\d{1,2}|\([^()]{0,40}\)|\{[^{}]{0,80}\}){1,6}\.(?=\s)|~(?=[^\s/~]))/
function inPipes(given, starts, add, isCoded, titles, read) {
  const rows = given.map(drawn)
  let earlier = null
  const blocks = [...pipes(rows)]
  for (const [b, block] of blocks.entries()) {
    const isNext = earlier && block[0] - earlier.end <= 2
    if (!isNext && !block.some(i => keyword.test(rows[i]) || /ログイン|アカウント|認証|接続|login|account/i.test(rows[i]))) continue
    const bodies = new Map(block.map(i => [i, rows[i].replace(/^[\s>]+/, gap => gap.replaceAll('>', ' '))])), isLine = i => bodies.has(i) && isRuled(bodies.get(i)), isLed = i => /^\s*\|/.test(bodies.get(i))
    let written = block.filter(i => !isLine(i))
    // A command above its result holds "|" as well.
    const ruled = block.filter(isLine), led = written.findIndex(isLed)
    if (led > 0 && (!ruled.length || ruled.some(i => /^\s*[|]?\+/.test(bodies.get(i))))) written = written.slice(led)
    if (!written.length) continue
    const isOpen = isLed(written[0]), size = barred(bodies.get(written[0]), 0, isOpen).length
    const lines = written.map(i => {
      const body = bodies.get(i), isDouble = /^\s*\|\|(?:[^|]*\|\|)+\s*$/.test(body), isMarked = /\|\s*h\s*$/.test(body), cells = barred(body, size, isOpen, isDouble ? '||' : '|').slice(0, isMarked ? -1 : undefined).map(([at, cell]) => { const found = style.exec(cell); return found ? [at + found[0].length, cell.slice(found[0].length), found[0]] : [at, cell] })
      return { i, offset: starts[i], cells, isDouble, isMarked: isMarked || cells.every(([, cell, sign]) => !isFilled(cell) || /[_]|~$/.test(sign ?? '')) }
    })
    // The names stand above the first line that has as many parts as there are names. A title above them has fewer.
    let isFound = false
    lines.forEach((line, n) => {
      const { i, cells, isDouble } = line, next = lines[n + 1]?.cells, below = isLine(i + 1) ? bodies.get(i + 1) : null, isFit = Boolean(next) && (cells.length > 1 ? !below || cells.length === below.split(/[|+]/).filter(part => /[-=]/.test(part)).length || cells.length === next.length : lines.every(({ cells }) => cells.length === 1))
      line.isApart = below !== null
      // Markdown may put a second table right below the first one.
      line.isSure = line.isMarked || (isDouble && isFit) || (below !== null && isFit && (!isFound || (!below.includes('+') && !isLine(i - 1) && !cells.some(([, cell]) => isData(cell)))))
      isFound ||= line.isSure && line.isApart
    })
    // In a program "|" stands between types: only a line below the names makes a table of it.
    if (isCoded(written[0]) && !isFound) continue
    const top = lines.findIndex(line => line.isSure && line.isApart), table = top > 0 && !isOpen ? lines.slice(top) : lines
    for (const { i } of table) read.add(i)
    // A blank line may stand inside of the table, even below the names.
    const [after] = blocks[b + 1] ?? [], following = lines.length < 2 && after - block.at(-1) <= 2 ? barred(rows[after], size, isOpen) : undefined
    const heading = inRows(table, isNext && table[0].cells.length === earlier.cells.length ? earlier : null, add, 'code', n => titles.add(table[n].i), following)
    earlier = heading && { ...heading, end: block.at(-1) }
  }
}

// A cell in quotation marks may go on over several lines: they are one row then, if the row has as many cells as there are names.
function joined(rows, i, mark, size) {
  // Once the cells that end here are taken away, one that begins with "\"" is left. An inch mark opens none: 5" screen
  if (!/(?:^|[,;])\s{0,3}"/.test(rows[i].replace(/(?<=^|[,;])\s{0,3}"(?:[^"]|"")*"(?=\s{0,3}(?:[,;]|$))/g, ''))) return null
  for (let k = i + 1, text = rows[i]; k < rows.length && k < i + 50; k++) {
    text += '\n' + rows[k]
    if (text.split('"').length % 2 === 0) continue
    const cells = cellsOf(text, mark ?? markOf(text)); return cells.length > 1 && cells.length === (size ?? cells.length) ? { text, cells, end: k } : null
  }
  return null
}
// ---- CSV, and columns between tabs. A title may stand above the names.
function inLists(rows, starts, add, { isFile, isRead, titles, read }) {
  let heading = null, isFull = false, isBegun = false, isPaused = false, done = -1
  const bare = (row, mark) => cellsOf(row, mark).map(([at, cell]) => [at, cell.trim().replace(/^"([^]*)"$/, '$1').split('\n').map(part => part.trim()).join(' ')])
  const isNames = (row, next, isSure) => {
    const mark = markOf(row), cells = bare(row, mark), below = cellsOf(next ?? '', mark), topics = topicsOf(cells), hasSecret = topics.some(isSecretTopic)
    if (isPaired(cells)) return null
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
  const take = found => { if (!found) return; isBegun = true; isPaused = false; isFull = false; heading = { ...headingOf(found.cells, heading?.mark === found.mark ? heading : null), mark: found.mark, isPair: found.isPair } }
  const isPointing = row => keyword.test(row) || /値|本番|検証|変更後|\bvalue|\bprod|\bstaging/i.test(row)
  // Another table may begin right below the first one, or below a title that has as many cells.
  const renames = (i, mark, isFree) => { if (!isTelling(rows[i])) return null; const cells = bare(rows[i], mark); return (mark !== ',' || isFile || cells.every(([, cell]) => isPlain(cell))) && isNaming(cells, bare(rows[i + 1] ?? '', mark), isFree) ? { mark, cells } : null }
  const nearby = (i, mark, size) => { const found = []; for (const step of [-1, 1]) for (let k = i; rows[k] !== undefined && Math.abs(k - i) < 50 && isRead(k, rows[k]); k += step) { const cells = cellsOf(rows[k], mark); if (cells.length !== size) break; if (k !== i || step < 0) found.push(cells) } return found }
  const more = (i, cells, mark) => { let results; return { isResult: (n, name) => (results ??= resultsOf(nearby(i, mark, cells.length)))(n, name) } }
  rows.forEach((row, i) => {
    if (i <= done) return
    // Behind a blank line another list may begin.
    if (!isRead(i, row) || (isFile && i && !rows[i - 1].trim() && keyword.test(row) && isNames(row, rows[i + 1], true))) heading = null
    if (!isRead(i, row)) return
    // In a text a list may go on behind a blank line. Whether it does nobody can tell, so only a generated word counts there.
    if (heading && !isFile && !row.trim()) { isPaused = true; return }
    if (heading && isPaused) {
      const cells = cellsOf(row, heading.mark)
      if (cells.length === heading.cells.length && !(isPointing(row) && isNames(row, rows[i + 1], false))) return cells.forEach(([at, cell], k) => { if (isSecretTopic(heading.topics[k])) inCell({ levels: [1] }, cell, starts[i] + at, add) })
      heading = null
    }
    if (heading) {
      const whole = joined(rows, i, heading.mark, heading.cells.length), cells = whole?.cells ?? cellsOf(row, heading.mark)
      if (whole) done = whole.end
      // Behind the last tab nothing may be left.
      if (isFile || cells.length === heading.cells.length || (heading.mark === '\t' && cells.length > 1 && cells.length < heading.cells.length)) {
        const found = whole ? null : renames(i, heading.mark, heading.hasGap && !isFull)
        if (found) { take(found); titles.add(i); return }
        isFull ||= filled(cells) === cells.length
        read.add(i); inBody(cells, heading, starts[i], add, undefined, more(i, cells, heading.mark))
        return
      }
      if (isRuled(row)) return
      // A comma inside of a value makes one cell more.
      if (cells.length > 2 && Math.abs(cells.length - heading.cells.length) < 3 && isNamed(heading)) return cells.forEach(([at, cell]) => inCell({ levels: [1] }, cell, starts[i] + at, add))
      heading = null
    }
    // In a text a list begins behind a line of another kind. "password,varchar,not null" in the middle of one names no columns.
    const mark = markOf(row), size = cellsOf(row, mark).length, isInside = size > 1 && i > 0 && isRead(i - 1, rows[i - 1]) && !keyword.test(rows[i - 1]) && isAlike(cellsOf(rows[i - 1], mark), size)
    const isStart = isFile ? !isBegun || (i > 0 && !rows[i - 1].trim() && keyword.test(row)) : isPointing(row) && !isInside
    let found = null
    if (isStart) {
      const whole = joined(rows, i)
      found = isNames(whole?.text ?? row, rows[(whole?.end ?? i) + 1], isFile)
      if (found && whole) done = whole.end
      // A file that begins with a row of data has no names.
      if (isFile && !found && size > 1 && isData(cellsOf(row, mark)[0][1])) isBegun = true
    } else if (size > 1) {
      let isTitled = true
      for (let k = i - 1; isTitled && k >= 0 && i - k < 20 && isRead(k, rows[k]); k--) { const cells = cellsOf(rows[k], mark); if (cells.length !== size) break; isTitled = filled(cells) < size }
      found = renames(i, mark, isTitled)
    }
    if (found) {
      take(found)
      // Two words alone may be a name and its value as well.
      if (!heading.isPair && isNamed(heading)) for (let k = i; k <= Math.max(done, i); k++) titles.add(k)
      return
    }
    if (!keyword.test(row)) return
    const cells = cellsOf(row, mark)
    // The first row holds data already.
    if (isFile) return alongRow(cells, null, starts[i], add, undefined, more(i, cells, mark))
    // password,…
    if (size === 2) { const [[, name], [at, cell]] = cells; if (isPlain(name) && isSecretTopic(topicOf(name))) inCell({ levels: [1] }, cell, starts[i] + at, add) }
    // In the middle of a list the name may stand before the value. The first line of the list tells what the others are.
    if (size > 2 && (!isStart || isPaired(cells))) { let top = i; while (top > 0 && i - top < 200 && isRead(top - 1, rows[top - 1]) && cellsOf(rows[top - 1], mark).length === size) top--; const names = cellsOf(rows[top], mark); alongRow(cells, names.some(([, cell]) => isData(cell)) ? null : headingOf(names), starts[i], add, undefined, more(i, cells, mark)) }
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
    const cells = split(row), next = rows[i + 1] ?? '', below = split(next), isFree = !rows[i - 1]?.trim() || !isRead(i - 1, rows[i - 1])
    if (cells.some(([, cell]) => /[:=,;。、]/.test(plainly(cell))) || below.length !== cells.length || isPrinted(row, next) || !isNaming(cells, below, isFree)) return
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
  rows.forEach((row, i) => { if (row.trim() && isPrinted(row, rows[i + 1] ?? '') && (isRead(i, row) || /^\s*={2,}(?:\s+={2,})+\s*$/.test(rows[i + 1])) && inPrinted([row, rows[i + 1]], rows.slice(i + 2), starts.slice(i + 2), add)) titles.add(i) })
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
      if (cells.length) skip()
      return { cells, kinds, offset: 0, end: index + row.length, index, isSure: kinds.includes('h') && !kinds.includes('d') && !cells.some(([, cell]) => isData(cell)) }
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
