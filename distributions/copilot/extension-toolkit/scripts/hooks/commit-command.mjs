// シェルの命令の中から、git commit を探す。命令は字句として読むだけで、実行も展開もしない。
//
// 検出するのは、引用されていない git の直後に commit が続く形。引用された文字列、ヒアドキュメント、注釈の中は見ない。
// git -C <dir> commit、別名、シェルの関数を通した形は検出しない。応答終了時の照合で補う。

// --- 字句 ----------------------------------------------------------------------------------------------------

// 命令を、単純な命令の列に分ける。[{ words: [{ text, known, plain }], moves }]
//   known  変数・置換・ワイルドカードを含まず、値が text に決まる
//   plain  引用も置換も含まない
//   moves  その命令までに cd で移った先の列。読み取れない移動は null
function commandsOf(source, powershell) {
  const commands = []
  const escape = powershell ? '`' : '\\'
  let at = 0

  // 今の位置から pattern（y の付いた正規表現）に合う分を読む。合わなければ undefined。
  const take = pattern => {
    pattern.lastIndex = at
    const found = pattern.exec(source)?.[0]
    at += found?.length ?? 0
    return found
  }
  // text の次まで読み、その前までを返す。text が無ければ最後まで。
  const until = text => {
    const end = source.indexOf(text, at)
    const passed = source.slice(at, end < 0 ? source.length : end)
    at = end < 0 ? source.length : end + text.length
    return passed
  }

  // close で閉じる階層を 1 つ読む。読み終えた時点の moves を返す。
  function parse(close, moves) {
    let words = []
    let word = null
    let redirected = false // 次の語は、入出力の切り替え先
    const bodies = [] // 次の改行から始まるヒアドキュメント

    const add = (text, quoted = false) => {
      word ??= { text: '', known: true, plain: true }
      word.text += text
      if (quoted) word.plain = false
    }
    const unknown = () => { add('', true); word.known = false }
    const endWord = () => {
      if (!word) return
      if (!redirected) words.push(word)
      redirected = false
      word = null
    }
    const endCommand = () => {
      endWord()
      redirected = false
      if (!words.length) return
      commands.push({ words, moves })
      const to = destination(words)
      if (to !== undefined) moves = [...moves, to]
      words = []
    }

    // 内側の命令の並び。引用された文字列の中のものは拾わない。cd は、PowerShell の括弧からは外へ効き、bash では効かない。
    const inner = (end, quoted) => {
      const before = commands.length
      const after = parse(end, moves)
      if (quoted) commands.length = before
      else if (powershell) moves = after
    }
    // $ の後ろ
    const expand = quoted => {
      if (take(/\(/y)) { unknown(); inner(')', quoted) }
      else if (take(/\{/y)) { unknown(); until('}') }
      else if (take(/[A-Za-z_][\w:]*|[0-9@*#?$!^-]/y)) unknown()
      else if (!quoted && !powershell && take(/"/y)) doubleQuoted()
      else if (!quoted && !powershell && take(/'(?:[^'\\]|\\[^])*'?/y)) unknown() // $'…' は、\ で始まる書き方を含む
      else add('$', quoted)
    }
    const singleQuoted = () => {
      add(until("'"), true)
      while (powershell && take(/'/y)) add("'" + until("'"), true)
    }
    const doubleQuoted = () => {
      add('', true)
      while (at < source.length) {
        const c = source[at++]
        if (c === '"') {
          if (!powershell || !take(/"/y)) return
          add('"', true)
        } else if (c === escape) {
          const next = source[at++] ?? ''
          if (next !== '\n') add(powershell || '$`"\\'.includes(next) ? next : c + next, true)
        } else if (c === '`') { unknown(); inner('`', true) }
        else if (c === '$') expand(true)
        else add(c, true)
      }
    }
    // PowerShell の @' … '@ と @" … "@。閉じる印は、行の先頭にある。
    const hereString = quote => {
      at-- // 本文が空なら、始まりの行の改行の直後で閉じる
      add(until(`\n${quote}@`).slice(1), true)
      if (quote === '"') word.known = false
    }
    const redirect = () => {
      if (word?.plain && /^(?:\d+|\*)$/.test(word.text)) word = null // ファイル記述子
      endWord()
      const operator = take(/&?(?:<<<|<<-|<<|<&|<>|<\(|<|>>|>&|>\||>\(|>)/y)
      if (!powershell && operator.endsWith('(')) { unknown(); inner(')', false) }
      else if (!powershell && /^<<-?$/.test(operator)) {
        take(/[ \t]*/y)
        const end = take(/(?:\\.|'[^']*'|"[^"]*"|[^\s;&|<>()'"\\])+/y) ?? ''
        bodies.push({ end: end.replace(/\\(.)|['"]/g, '$1'), tabs: operator === '<<-' })
      } else redirected = true
    }
    const skipBody = ({ end, tabs }) => {
      for (let line; at < source.length && line !== end;) {
        line = until('\n').replace(/\r$/, '')
        if (tabs) line = line.replace(/^\t+/, '')
      }
    }

    while (at < source.length) {
      const c = source[at++]
      const next = source[at]
      if (c === close) break
      if (c === '\n') { endCommand(); bodies.splice(0).forEach(skipBody) }
      else if (' \t\r\f\v'.includes(c)) endWord()
      else if (c === escape) { if (!take(/\r?\n/y)) add(source[at++] ?? '', true) } // 改行の前なら、行の継続
      else if (c === "'") singleQuoted()
      else if (c === '"') doubleQuoted()
      else if (c === '`') { unknown(); inner('`', false) }
      else if (c === '$') expand(false)
      else if (c === '#' && !word) take(/[^\n]*/y)
      else if (powershell && c === '<' && next === '#') until('#>')
      else if (powershell && c === '@' && !word && take(/["'][ \t]*\r?\n/y)) hereString(next)
      else if (c === ';' || c === '|' || c === ')' || (powershell && c === '}')) endCommand()
      else if (c === '&' && (powershell || next !== '>')) endCommand()
      else if ('<>&'.includes(c)) { at--; redirect() }
      else if (c === '(' || (powershell && c === '{')) {
        if (powershell || word) unknown() // 式、スクリプトブロック、関数の定義、配列
        inner(c === '(' ? ')' : '}', false)
      } else {
        add(c)
        if ('*?[{'.includes(c) || (c === '~' && word.text === '~')) word.known = false
      }
    }
    endCommand()
    return moves
  }

  parse(undefined, [])
  return commands
}

// 命令の名前の前に来る、シェルの予約語
const reserved = new Set(['{', '!', 'if', 'then', 'else', 'elif', 'while', 'until', 'do', 'time'])
const mover = /^(?:cd|chdir|pushd|popd|sl|(?:set|push|pop)-location)$/i

// cd の行き先。cd でなければ undefined、読み取れなければ null。
function destination(words) {
  const [name, ...rest] = words.slice(words.findIndex(({ text }) => !reserved.has(text)))
  if (!mover.test(name.text)) return undefined
  const given = rest.filter(({ text }) => !/^-./.test(text))
  const [{ text, known } = {}] = given
  return given.length === 1 && known && text && text !== '-' ? text : null
}

// Git Bash の /c/… は、Windows の綴りに直す。それ以外の / で始まる綴りは、置き場所が分からない。
function native(move) {
  if (move === null || process.platform !== 'win32' || !move.startsWith('/')) return move
  const [, drive, rest] = /^\/([A-Za-z])(\/.*)?$/s.exec(move) ?? []
  return drive ? `${drive}:${rest ?? '/'}` : null
}

// --- git commit の引数 ---------------------------------------------------------------------------------------

// 値を次の語で取る指定。短い形は、m・F・C・c・t。
const valued = new Set(['--message', '--file', '--reuse-message', '--reedit-message', '--fixup', '--squash',
  '--author', '--date', '--template', '--trailer', '--cleanup'])

// 何を commit するかを決める。-a とパスの指定（-o）は作業中の内容を、-i は索引と、指定したパスの作業中の内容を commit する。
// paths は、全ての値が決まるときに限って返す。決まらなければ、追跡しているファイルの全体を見る。
function scope(words) {
  const given = []
  let only = false
  let include = false
  for (let i = 0; i < words.length; i++) {
    const { text, known } = words[i]
    if (text === '--') { given.push(...words.slice(i + 1)); break }
    if (text.startsWith('--')) {
      if (/^--(?:all|pathspec-from-file)(?:=|$)/.test(text)) return { compare: 'all', paths: [] }
      if (text === '--only') only = true
      if (text === '--include') include = true
      if (known && valued.has(text)) i++
    } else if (/^-./.test(text)) {
      for (let n = 1; n < text.length; n++) {
        if (text[n] === 'a') return { compare: 'all', paths: [] }
        if (text[n] === 'o') only = true
        if (text[n] === 'i') include = true
        if ('SuU'.includes(text[n])) break // 残りの文字は値
        if (!'mFCct'.includes(text[n])) continue
        if (known && n === text.length - 1) i++
        break
      }
    } else given.push(words[i])
  }
  if (!given.length && !only && !include) return { compare: 'index', paths: [] }
  // : で始まるものと、ワイルドカードを含むものは、Git がパターンとして読む。
  const literal = given.every(({ text, known }) => known && !/^:|[*?[\\]/.test(text))
  if (!literal || !given.length) return { compare: 'all', paths: [] }
  return { compare: include ? 'include' : 'all', paths: given.map(({ text }) => text) }
}

// 引用されていない git の直後に name が続く位置。無ければ -1。
const gitWith = (words, ...names) => words.findIndex(({ text, plain }, i) => plain && /(?:^|[\\/])git(?:\.exe)?$/.test(text) &&
  words[i + 1]?.plain && names.includes(words[i + 1].text))

// 最初の git commit。{ compare, paths, moves } を返す。無ければ null。powershell は、PowerShell の書き方で読むか。
// 同じ命令の中で先に git add をしていれば、索引はこれから変わるので、まだ追跡していないファイルを含めて、作業中の内容を見る。
// -i では、索引に入るものが決まらないので、paths で絞らない。
export function findCommit(command, powershell) {
  if (!/\bgit\b/.test(command) || !/\bcommit\b/.test(command)) return null
  let added = false
  for (const { words, moves } of commandsOf(command, powershell)) {
    const at = gitWith(words, 'commit')
    if (at < 0) { added ||= gitWith(words, 'add', 'stage') >= 0; continue }
    const { compare, paths } = scope(words.slice(at + 2))
    return { compare: added ? 'worktree' : compare, paths: added && compare === 'include' ? [] : paths, moves: powershell ? moves : moves.map(native) }
  }
  return null
}
