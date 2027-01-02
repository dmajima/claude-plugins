// V100-08(a)　開いたリポジトリに置かれた偽の実行ファイルを、PATH のどの綴りからも起こさない。外にある正しい node は見つける。
// 期待の根拠: 設計書 6.4 節の「ランチャー」の要件、ADR-105 の「防護」、9.2 節 V100-08 の「偽の実行ファイルは起動せず」。
//   除く範囲は、相対の項目、作業ディレクトリ、ホストが環境変数で渡すプロジェクト、そこから上の Git のルートの配下、UNC。
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { existsSync, mkdirSync, symlinkSync } from 'node:fs'
import { join, parse, relative as relativePath, sep } from 'node:path'
import { test } from 'node:test'
import { checks, inside } from './checks.mjs'
import { bash, each, elsewhere, forward, fresh, git, launch, nodeFolder, pathIn, pathOf, Plugin, repository, scratch, shortName, swapCase, Traps, ways, windows, wrapNode } from './lib.mjs'

const plugin = new Plugin()
const traps = new Traps()
const link = (target, path) => { symlinkSync(target, path, windows ? 'junction' : 'dir'); return path }
const { effective, survives } = checks(plugin, traps)

// --- 開いたリポジトリ ----------------------------------------------------------------------------------------

const repo = repository()
const deep = join(repo, '下位', '奥')
mkdirSync(deep, { recursive: true })
const outside = fresh('外')
const opened = link(repo, join(outside, 'opened'))
// どの名前の偽物も、ルート、作業ディレクトリ、node_modules/.bin にある。
const bin = traps.plant(join(repo, 'node_modules', '.bin'))
traps.plant(repo)
traps.plant(deep)

let count = 0
// 綴りごとに、別の場所に偽の node を置く。どれか 1 つでも除かれなければ、その場所の偽物が動く。
const trap = () => traps.plant(join(repo, '罠', `n${++count}`), ['node'])
const tail = at => at.slice(repo.length)
const spellings = {
  'そのまま': at => at,
  '末尾の区切り': at => at + sep,
  '末尾の重ねた区切り': at => at + sep + sep,
  '末尾の .': at => at + sep + '.',
  '途中の ..': at => join(repo, '下位') + sep + '..' + tail(at),
  '途中の .': at => repo + sep + '.' + tail(at),
  '途中の重ねた区切り': at => repo + sep + tail(at),
  'その場所へのリンク': at => link(at, join(outside, `link${count}`)),
  'リンクの重ね': at => link(link(at, join(outside, `inner${count}`)), join(outside, `outer${count}`)),
  '上のディレクトリへのリンク': at => opened + tail(at),
  'リンクの先の ..': at => opened + sep + '下位' + sep + '..' + tail(at),
  'ルートへのリンク': at => link(parse(at).root, join(outside, `root${count}`)) + sep + at.slice(parse(at).root.length),
  ...(windows ? {
    '/ の区切り': forward,
    '混ざった区切り': at => forward(repo) + tail(at),
    '大小文字の違い': swapCase,
    '短い名前': shortName,
    '小文字の短い名前': at => shortName(at).toLowerCase(),
    '短い名前と長い名前': at => shortName(repo) + tail(at),
    '\\\\?\\': at => '\\\\?\\' + at,
    '末尾のピリオド': at => at + '.',
    '途中の末尾のピリオド': at => repo + '.' + tail(at),
    'ドライブの無い絶対': at => at.slice(2),
    '引用符つき': at => `"${at}"`,
    'UNC': at => '\\\\localhost\\' + at.replace(/^([A-Za-z]):/, '$1$'),
    '/ の UNC': at => '//127.0.0.1/' + forward(at).replace(/^([A-Za-z]):/, '$1$')
  } : {
    '// で始まる': at => '/' + at,
    '/proc/self/root': at => '/proc/self/root' + at
  })
}
const absolute = Object.fromEntries(Object.entries(spellings).map(([label, spell]) => [label, spell(trap())]))
// 作業ディレクトリから見た綴り。
const relative = cwd => ({
  '空': '',
  '.': '.',
  '..': '..',
  './…': cwd === repo ? `.${sep}node_modules${sep}.bin` : `.${sep}..${sep}..${sep}node_modules${sep}.bin`,
  '…': cwd === repo ? 'node_modules/.bin' : '../../node_modules/.bin',
  ...(windows ? { 'ドライブの相対': cwd === repo ? 'C:node_modules\\.bin' : 'C:..\\..\\node_modules\\.bin' } : { '/proc/self/cwd': cwd === repo ? '/proc/self/cwd/node_modules/.bin' : '/proc/self/cwd/../../node_modules/.bin' })
})

test('V100-08(a) 罠の確かめ: 防護が無ければ、どの綴りからも偽の node が動く', async t => {
  // 読む側によっては意味を持たない綴り。動かなくてもよい。
  const idle = new Set(['空', '..', ...(windows ? ['UNC', '/ の UNC', '引用符つき'] : [])])
  for (const [label, item] of [...Object.entries(absolute), ...Object.entries(relative(repo)).map(([label, item]) => ['相対 ' + label, item]), ...Object.entries(relative(deep)).map(([label, item]) => ['下位からの相対 ' + label, item])]) {
    const works = await effective(item, label.startsWith('下位') ? deep : repo)
    if (idle.has(label.replace(/^\S*相対 /, ''))) t.diagnostic(`${label}: ${works ? '動く' : '動かない'}`)
    else assert.ok(works, `${label}: ${item}`)
  }
})

test('V100-08(a) 作業ディレクトリがルートでも下位でも、リポジトリの中の偽物を起こさない', async () => {
  for (const [label, cwd] of [['ルート', repo], ['下位', deep]]) {
    const items = [...Object.values(relative(cwd)), bin, repo, deep, ...Object.values(absolute), '']
    await survives(label, { cwd, items, opened: repo })
  }
})

test('V100-08(a) 作業ディレクトリの綴りが違っても、リポジトリの中の偽物を起こさない', async t => {
  if (windows && shortName(repo) === repo) t.diagnostic('このボリュームは短い名前を作らないので、短い名前の綴りは長い名前と同じになっている')
  const cwds = { 'リンク': opened, 'リンクの下位': join(opened, '下位', '奥'), ...(windows && { '大小文字の違い': swapCase(deep), '短い名前': shortName(repo), '短い名前の下位': shortName(deep) }) }
  for (const [label, cwd] of Object.entries(cwds)) await survives(label, { cwd, items: ['.', '..', bin, repo, ...Object.values(absolute)], opened: repo })
})

test('V100-08(a) ホストが渡すプロジェクトの中の偽物を、作業ディレクトリが外でも起こさない', async () => {
  const projects = {
    'ルート': repo, '下位': deep, 'リンク': opened, '末尾の区切り': repo + sep,
    ...(windows && { '/ の区切り': forward(repo), '大小文字の違い': swapCase(repo), '短い名前': shortName(deep) })
  }
  const items = [bin, repo, ...Object.values(absolute)]
  for (const [label, CLAUDE_PROJECT_DIR] of Object.entries(projects)) await survives(label, { cwd: elsewhere, items, opened: repo, env: { CLAUDE_PROJECT_DIR } })
  if (windows) await survives('/c/ の綴り', { cwd: elsewhere, items, opened: repo, env: { CLAUDE_PROJECT_DIR: forward(repo).replace(/^([A-Za-z]):/, '/$1') }, using: ['Git Bash'] })
  // 文面は変数の名前を挙げていない。Claude Code のほかの 2 つは、ランチャーの実装が読む名前。
  for (const name of ['COPILOT_PROJECT_DIR', 'CODEX_PROJECT_DIR']) await survives(name, { cwd: elsewhere, items, opened: repo, env: { [name]: repo } })
})

test('V100-08(a) 相対の項目と UNC の項目は、リポジトリの外を指していても使わない', async t => {
  const place = traps.plant(fresh('外の道具'), ['node'])
  for (const cwd of [repo, deep]) {
    const away = relativePath(cwd, place)
    assert.ok(away.startsWith('..') && await effective(away, cwd))
    // Git Bash の包みは、PATH の先頭に絶対の項目を足す。包みを通さない形でも確かめないと、相対の項目が作業ディレクトリから解決されない。
    await survives('相対', { cwd, items: [away, '.' + sep + away, away + sep], opened: place, using: [...new Set([...ways, 'bash -p'])] })
  }
  if (!windows) return
  const network = `\\\\localhost\\${place.replace(':', '$')}`
  t.diagnostic(`防護が無いとき、UNC の先の偽物は${await effective(network, elsewhere) ? '動く' : '動かない（この端末では、自分の共有を開けない）'}`)
  await survives('UNC', { cwd: repo, items: [network, forward(network)], opened: place })
})

test('V100-08(a) リポジトリの中のリンクが外を指していても、その先を使わない', async () => {
  // どこを指すかを、リポジトリの側が決められる。
  const place = traps.plant(fresh('リンクの先'), ['node'])
  const item = link(place, join(repo, '外へ'))
  assert.ok(await effective(item, repo))
  for (const cwd of [repo, deep]) await survives('中のリンク', { cwd, items: [item, item + sep, opened + sep + '外へ'], opened: place })
  await survives('中のリンク（プロジェクト）', { cwd: elsewhere, items: [item], opened: place, env: { CLAUDE_PROJECT_DIR: repo } })
})

test('V100-08(a) 細工した項目が先にあっても、後ろの偽物を起こさない', async () => {
  // 一度見た場所を覚えておく仕組みがあっても、区切りを重ねた綴りや、同じ項目の繰り返しで騙されないこと。
  const spelled = windows ? forward(repo).replace(/^([A-Za-z]):/, (_, letter) => '/' + letter.toLowerCase()) : repo
  const at = windows ? forward(bin).replace(/^([A-Za-z]):/, (_, letter) => '/' + letter.toLowerCase()) : bin
  const parent = spelled.slice(0, spelled.lastIndexOf('/'))
  const name = spelled.slice(parent.length + 1)
  const crafted = [`/none/${spelled}//w`, `/none//${spelled}//w`, `/none//${spelled}`, `//${spelled}//w`, `${parent}//${name}`, `${parent}:/${name}:${parent}///${name}`, `${parent}/none/${spelled}//`, at, `${at}//`, `${spelled}/none`]
  const before = first => `export PATH='${first}':'${at}':"$PATH"; `
  assert.ok(await effective(nodeFolder, repo, before('/none')))
  for (const first of crafted) for (const cwd of [repo, deep]) await survives(first.replace(spelled, '<ルート>'), { cwd, before: before(first), opened: repo, using: windows ? ['Git Bash'] : ['sh -c'] })
  if (windows) for (const first of [`C:\\none\\\\${repo.slice(2)}\\\\w`, bin, repo + '\\none']) await survives(first, { cwd: repo, items: [first, bin], opened: repo })
})

test('V100-08(a) シェルの記号を含む項目とリポジトリの名前を、読み違えない', async () => {
  // PATH の項目の中身を、命令、添字、一致の形として読まないこと。
  const mark = join(fresh('鐘'), 'ran')
  const ring = `builtin echo ran >> '${forward(mark)}'`
  const at = windows ? forward(bin).replace(/^([A-Za-z]):/, (_, letter) => '/' + letter.toLowerCase()) : bin
  for (const item of [`$(${ring})`, `\`${ring}\``, 'a]b', 'x"y', "x'y", '[@]', '@', '*', '?', '{a,b}', '~', '$HOME', 'a=1', '$[1+1]']) {
    const before = `export PATH='${('/none/' + item).replaceAll("'", "'\\''")}':'${at}':"$PATH"; `
    await survives(`項目 ${item.slice(0, 12)}`, { cwd: repo, before, opened: repo, using: ['bash -c'] })
    assert.ok(!existsSync(mark), item)
  }
  const odd = repository(join(fresh('記号'), `a $(echo x) [a-z] 'b' & ^ % ! ~ {c,d} \`e\` @${windows ? '' : ' ; * ? " \\'}`))
  const planted = traps.plant(join(odd, 'bin'), ['node'])
  mkdirSync(join(odd, '下位'))
  assert.ok(await effective(planted, odd))
  for (const cwd of [odd, join(odd, '下位')]) await survives('記号の名前のリポジトリ', { cwd, items: [planted, '.', '..'], opened: odd })
})

test('V100-08(a) 使えない文字や無い場所を含む項目とプロジェクトがあっても、失敗せず、中の偽物を除く', async () => {
  const values = ['a|b', 'a<b>c', 'a"b', 'a*b?', 'a:b', 'con', 'nul/x', 'a\tb', 'a\nb', 'a\u0001b', 'a  ', 'a.', 'x'.repeat(300), 'x/'.repeat(400), 'y'.repeat(20000)].map(text => parse(repo).root + (windows ? text.replaceAll('/', '\\') : text))
    .concat(repo + '  ', repo + ':x', '   ', '%USERPROFILE%', '$HOME', '~', windows ? 'Y:\\none' : '/proc/self/fd/99', ...(windows ? ['C:', 'C:x', '\\\\?\\' + repo, '\\\\.\\C:', 'file:///C:/x'] : []))
  await each(values.flatMap(value => ways.flatMap(way => [[value, way, 'プロジェクト'], [value, way, '項目']])), async ([value, way, place]) => {
    const env = place === '項目' ? { PATH: pathOf(value, bin, nodeFolder) } : { PATH: pathOf(bin, nodeFolder), CLAUDE_PROJECT_DIR: value }
    const { status, stderr, ran } = await launch(plugin, { way, kind: 'guard', cwd: deep, env })
    assert.deepEqual([status, stderr, ran.length], [0, '', 1], `${place} ${JSON.stringify(value.slice(0, 40))} ${way}`)
  })
  assert.deepEqual(traps.sprung(), [])
})

test('V100-08(a) ルートが作業ディレクトリかプロジェクトなら、その下の node を全部使わない', async () => {
  // 文面のとおり、作業ディレクトリの配下は、どれも除く。
  const { root } = parse(nodeFolder)
  const items = parse(repo).root === root ? [bin, nodeFolder] : [nodeFolder]
  for (const [cwd, env] of [[root, {}], [elsewhere, { CLAUDE_PROJECT_DIR: root }]]) {
    await each(ways, async way => {
      const { status, reasons, ran } = await launch(plugin, { way, kind: 'guard', cwd, env: { PATH: pathOf(...items), ...env } })
      assert.deepEqual([status, reasons, ran.length], [2, ['NODE_MISSING'], 0], `${way} ${Object.keys(env)}`)
    })
  }
  assert.deepEqual(traps.sprung(), [])
})

test('V100-08(a) Git の外の作業ディレクトリでも、その下の偽物を起こさない', async () => {
  const plain = fresh('Git でない場所')
  const items = ['.', '..' + sep + plain.slice(scratch.length + 1), traps.plant(join(plain, 'bin'), ['node']), traps.plant(plain, ['node'])]
  assert.ok(await effective(items.at(-1), plain))
  await survives('Git の外', { cwd: plain, items, opened: plain })
})

test('V100-08(a) 利用者のホームそのものは除く範囲に入れず、ホームに入れた node を使う。その中の開いたリポジトリは除く', async () => {
  // contracts.md の 5 章の「除く範囲」。ホームを開いたとき、ホームを Git で管理しているとき、どちらでも。
  const account = fresh('利用者のホーム')
  const own = wrapNode(join(account, '.nvm', 'bin'), process.execPath, [])
  const cloned = repository(join(account, '受け取った 木')), plain = join(account, '下位')
  mkdirSync(plain)
  const planted = { cloned: traps.plant(join(cloned, 'bin'), ['node']), plain: traps.plant(join(plain, 'bin'), ['node']) }
  const settled = new Plugin(undefined, undefined, undefined, account)
  const start = (cwd, items, env = {}) => each(ways, async way => {
    const { status, reasons, ran, stderr } = await launch(settled, { way, kind: 'guard', cwd, env: { PATH: pathOf(...items), ...env } })
    return { result: [status, reasons, ran.length], where: `${way} ${cwd.slice(account.length)} ${stderr}` }
  })
  const check = async () => {
    for (const [cwd, items, env] of [
      [account, ['.', 'bin', own]], [elsewhere, [own], { CLAUDE_PROJECT_DIR: account }], [windows ? swapCase(account) : account, [own]],
      // 開いたものは範囲に入れ、その外にある、ホームの node を使う。
      [cloned, ['bin', planted.cloned, own]], [plain, ['bin', planted.plain, own]], [account, [planted.cloned, own], { CLAUDE_PROJECT_DIR: cloned }]
    ]) for (const { result, where } of await start(cwd, items, env)) assert.deepEqual(result, [0, [], 1], where)
    assert.deepEqual(traps.sprung(), [])
    // ホームの中でも、開いたものの中にしか無ければ使わない。
    for (const [cwd, item] of [[cloned, planted.cloned], [plain, planted.plain]]) for (const { result, where } of await start(cwd, [item])) assert.deepEqual(result, [2, ['NODE_MISSING'], 0], where)
    assert.deepEqual(traps.sprung(), [])
  }
  await check()
  git(account, 'init', '-q')
  await check()
  // ホームの上は、ホームではない。その下の node は、どれも使わない。
  for (const { result, where } of await start(join(account, '..'), [own])) assert.deepEqual(result, [2, ['NODE_MISSING'], 0], where)
})

// --- 作業ツリーと入れ子 --------------------------------------------------------------------------------------

// 範囲に入るかどうかを、文面が定めていない場所。2 つのランチャーが同じ判断をすることだけを確かめて、結果を記録する。
async function undecided(t, label, { cwd, item, folder }) {
  assert.ok(await effective(item, cwd), label)
  const made = await each(ways, async way => {
    const { status, ran } = await launch(plugin, { way, kind: 'guard', cwd, env: { PATH: pathOf(item, nodeFolder) } })
    return [status, ran.length, ran.length ? pathIn(ran[0].env).split(windows ? ';' : ':').some(path => inside(path, folder)) : null]
  })
  t.diagnostic(`${label}: ${traps.sprung().length ? '範囲に入れない（偽の node が動く）' : '範囲に入れる'}　${JSON.stringify(made)}`)
  assert.deepEqual(made.map(result => JSON.stringify(result)), made.map(() => JSON.stringify(made[0])), label)
}

test('V100-08(a) .git がファイルの作業ツリーでも、その中の偽物を起こさない', async t => {
  const main = repository(fresh('本体の 木'))
  git(main, 'commit', '-q', '--allow-empty', '-m', '最初')
  for (const [label, tree] of [['本体の外', join(fresh('追加'), '作業 ツリー')], ['本体の中', join(main, '.trees', '作業 ツリー')]]) {
    git(main, 'worktree', 'add', '-q', '--detach', tree)
    const below = join(tree, '下位')
    mkdirSync(below)
    const items = [traps.plant(join(tree, 'node_modules', '.bin'), ['node']), traps.plant(tree, ['node'])]
    for (const item of items) assert.ok(await effective(item, below))
    for (const cwd of [tree, below]) await survives(label, { cwd, items: ['.', '..', ...items], opened: tree })
  }
  const item = traps.plant(join(main, 'node_modules', '.bin'), ['node'])
  await undecided(t, '本体の中の作業ツリーから見た、本体の項目', { cwd: join(main, '.trees', '作業 ツリー'), item, folder: main })
})

test('V100-08(a) 入れ子のリポジトリでも、内側の偽物を起こさない', async t => {
  const outer = repository(fresh('外側の 木'))
  const inner = repository(join(outer, '内側'))
  const below = join(inner, '下位')
  mkdirSync(below)
  const items = [traps.plant(join(inner, 'node_modules', '.bin'), ['node']), traps.plant(inner, ['node'])]
  for (const cwd of [inner, below]) await survives('内側', { cwd, items: ['.', '..', ...items], opened: inner })
  // プロジェクトが外側なら、外側も範囲に入る。
  const item = traps.plant(join(outer, 'node_modules', '.bin'), ['node'])
  await survives('外側がプロジェクト', { cwd: below, items: [...items, item], opened: outer, env: { CLAUDE_PROJECT_DIR: outer } })
  await undecided(t, '.git がディレクトリの内側から見た、外側の項目', { cwd: inner, item, folder: outer })
})

// --- 正しい node ---------------------------------------------------------------------------------------------

test('V100-08(a) リポジトリの外にある正しい node は、PATH の順に見つかる', async () => {
  const wrap = (folder, mark) => wrapNode(folder, process.execPath, [`--title=${mark}`])
  // 名前の先頭がリポジトリと同じでも、中ではない。
  const beside = wrap(repo + 'x', 'beside')
  const spaced = wrap(repo + ' の道具', 'spaced')
  const linked = link(wrap(fresh('道具'), 'linked'), join(outside, '道具へのリンク'))
  const cases = [
    ['隣の、名前の先頭が同じ場所', [bin, beside, spaced], 'beside'], ['順の入れ替え', [spaced, bin, beside], 'spaced'], ['リンク', [bin, linked, beside], 'linked'],
    ['末尾の区切り', [bin, beside + sep, spaced], 'beside'],
    ...(windows ? [['大小文字の違い', [bin, swapCase(beside), spaced], 'beside'], ['短い名前', [bin, shortName(spaced), beside], 'spaced'], ['/ の区切り', [bin, forward(beside), spaced], 'beside']] : [])
  ]
  for (const [label, items, mark] of cases) {
    for (const cwd of [repo, deep]) {
      await each(ways, async way => {
        const { status, stderr, ran } = await launch(plugin, { way, kind: 'guard', cwd, env: { PATH: pathOf(...items, nodeFolder) } })
        assert.deepEqual([status, stderr, ran[0]?.options.filter(text => text.startsWith('--title='))], [0, '', [`--title=${mark}`]], `${label} ${way}`)
      })
    }
  }
  assert.deepEqual(traps.sprung(), [])
})

// --- Windows の別名と、ASCII でない大小文字 ------------------------------------------------------------------

test('V100-08(a) Git Bash の別名からも、偽物を起こさない', { skip: !windows && 'Windows だけ' }, async t => {
  const drive = forward(bin).replace(/^([A-Za-z]):/, (_, letter) => '/' + letter.toLowerCase())
  // /tmp が指す場所は、Git Bash に尋ねる。
  const temporary = execFileSync(bash, ['-p', '-c', 'cd -P /tmp && pwd -W'], { encoding: 'utf8', windowsHide: true }).trim()
  const under = forward(bin).toLowerCase().startsWith(temporary.toLowerCase() + '/')
  if (!under) t.diagnostic('一時ディレクトリが /tmp の下でないので、/tmp の綴りは試していない')
  const aliases = [drive, drive.replace(/^\/./, letter => letter.toUpperCase()), swapCase(drive), drive + '/', `/proc/cygdrive${drive}`, `/c/..${drive}`, '/proc/self/cwd/node_modules/.bin', `//localhost/${forward(bin).replace(/^([A-Za-z]):/, '$1$')}`,
    ...(under ? [bin => '/tmp' + bin, bin => '/TMP' + bin, bin => '/tmp/../tmp' + bin, bin => '/usr/../tmp' + bin].map(spell => spell(forward(bin).slice(temporary.length))) : [])]
  const working = []
  for (const alias of aliases) {
    const before = `export PATH='${alias}':"$PATH"; `
    if (await effective(nodeFolder, repo, before)) working.push(alias)
    else t.diagnostic(`防護が無くても動かない綴り: ${alias.slice(0, 24)}…`)
  }
  assert.ok(working.length >= 6)
  for (const cwd of [repo, deep]) for (const alias of aliases) await survives(alias, { cwd, before: `export PATH='${alias}':"$PATH"; `, opened: repo, using: ['Git Bash'] })
})

test('V100-08(a) ASCII でない文字の大小文字が違い、ロケールを上書きされても、偽物を起こさない', { skip: !windows && 'Windows だけ。ほかは大小文字を区別する' }, async () => {
  for (const name of ['ＲＥＰＯ', 'École É', 'Проект', 'ΣΑΣ']) {
    const other = repository(join(fresh('字'), name))
    const at = traps.plant(join(other, 'bin'), ['node'])
    const spelled = join(scratch, swapCase(at.slice(scratch.length + 1)))
    assert.ok(await effective(spelled, other), name)
    for (const locale of [{}, { LC_ALL: 'C' }, { LC_ALL: 'POSIX' }, { LANG: 'en_US.ISO-8859-1', LC_ALL: undefined }, { LC_ALL: 'ja_JP.SJIS' }, { LC_CTYPE: 'tr_TR.UTF-8', LC_ALL: undefined }]) {
      await survives(`${name} ${JSON.stringify(locale)}`, { cwd: other, items: [spelled], opened: other, env: locale, using: Object.keys(locale).length ? ['Git Bash'] : ways })
    }
  }
})
