// V100-14　作業 ID。採番、名前の検査、日付、前提の確認。期待値は、設計書の 7.1 節・7.2 節と、9.2 節の V100-14 の行による。
import assert from 'node:assert/strict'
import { linkSync, mkdirSync, readFileSync, rmSync, symlinkSync } from 'node:fs'
import { join } from 'node:path'
import { test } from 'node:test'
import { beforeReservation, call, callFormer, clockAt, each, home, install, linkFolder, open, project, rule, slowCreation,
  standard, wide, windows, withoutLock, work } from './bench.mjs'

const numbers = tasks => tasks.map(task => task.slice(0, 11))
const two = number => String(number).padStart(2, '0')
// 日本時間の今日。実際の時計で動かす試験で使う。
const today = (zone = 'Asia/Tokyo') => new Date().toLocaleDateString('sv-SE', { timeZone: zone }).replaceAll('-', '')

test('V100-14 新しい作業は yyyyMMdd_nn_作業内容 のフォルダになり、progress.md の行は前の版と同じ', async () => {
  const sample = project()
  const head = sample.git('rev-parse', 'HEAD')
  const undated = path => sample.load(path).replace(/(?<=\n- 更新日時\u3000)\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z(?=\n)/, '<時刻>')
  const made = await sample.pass(['start', '--topic', 'プラグイン構造設計', '--goal', '規約を確認し、結果を保存する', '--apply'])
  assert.match(made.task, /^\d{8}_01_プラグイン構造設計$/)
  assert.equal(made.folder, `${work}/${made.task}`)
  assert.deepEqual(sample.list(work), [made.task])
  assert.deepEqual(sample.list(made.folder), ['progress.md'])
  assert.deepEqual(undated(`${made.folder}/progress.md`).split('\n'), ['# 作業進捗', '',
    `- 目的・完了条件${wide}規約を確認し、結果を保存する`, `- 対象ブランチ／基準コミット${wide}main / ${head}`,
    `- 状態${wide}進行中`, `- 完了${wide}なし`, `- 未完了${wide}規約を確認し、結果を保存する`,
    `- 決定・制約${wide}指定の作業範囲を守る`, `- 成果物${wide}なし`, `- 次の作業${wide}入力と規約を確認`, `- 更新日時${wide}<時刻>`, ''])
  const before = await callFormer(sample.root, ['start', '--topic', '前の版', '--goal', '規約を確認し、結果を保存する', '--apply'])
  assert.equal(undated(`${made.folder}/progress.md`), undated(`${work}/${before.task}/progress.md`))
})

test('V100-14 プレビューは ID と本文を返すだけで、何も作らない', async () => {
  const sample = project()
  const before = sample.everything()
  const shown = await sample.pass(['start', '--topic', '確認', '--goal', '目的'])
  assert.equal(shown.preview, true)
  assert.match(shown.task, /^\d{8}_01_確認$/)
  assert.match(shown.contents, /^# 作業進捗\n/)
  assert.deepEqual(sample.everything(), before)
  assert.deepEqual(sample.list('.agent'), [])
})

// --- 番号 ---------------------------------------------------------------------------------------------------

// 同じ日に、違う AI が同時に作る。日付をまたいでも成り立つよう、日付ごとに見る。
async function createTogether(sample, count, script) {
  const made = await Promise.all(Array.from({ length: count }, (_, i) =>
    sample.run(['start', '--topic', ['設計', '試験', '設計'][i % 3], '--goal', `目的 ${i}`, '--owner', `${i % 2 ? 'claude' : 'codex'}-${i}`,
      '--apply'], { script })))
  return made
}
function assertSeparate(sample, made) {
  for (const result of made) assert.equal(result.ok, true, result.stdout)
  const tasks = made.map(result => result.task)
  assert.equal(new Set(tasks).size, tasks.length, 'ID が重なった')
  assert.equal(new Set(numbers(tasks)).size, tasks.length, '番号が重なった')
  // 未使用の最小を使うので、日付ごとに 01 からの続き番号になる。
  for (const day of new Set(tasks.map(task => task.slice(0, 8)))) {
    const used = tasks.filter(task => task.startsWith(day)).map(task => task.slice(9, 11)).sort()
    assert.deepEqual(used, used.map((_, i) => two(i + 1)))
  }
  // 予約が残らず、どのフォルダにも、作った本人の目的が書かれている。
  assert.deepEqual(sample.list(work), [...tasks].sort())
  made.forEach(({ folder }, i) => assert.ok(sample.load(`${folder}/progress.md`).includes(`- 目的・完了条件${wide}目的 ${i}\n`)))
}

test('V100-14 同じ日に同時に作っても、番号と ID が重ならず、全てが成功する', async () => {
  const sample = project()
  assertSeparate(sample, await createTogether(sample, 24, standard))
})

test('V100-14 番号を確かめてから作るまでが長引いても、番号が重ならない', async () => {
  const sample = project()
  assertSeparate(sample, await createTogether(sample, 12, install(slowCreation(400))))
  // 試験が空振りしていないこと。排他を外した写しでは、同じ番号が 2 つ以上できる。
  const control = project()
  const made = (await createTogether(control, 12, install(slowCreation(1500), withoutLock))).filter(result => result.ok)
  assert.ok(new Set(numbers(made.map(result => result.task))).size < made.length)
})

test('V100-14 番号は、その日付で未使用の最小。予約だけの番号も使用中とみなす', async () => {
  const sample = project()
  const script = install(clockAt('2026-12-25T03:00:00Z'))
  const next = async topic => (await sample.pass(['start', '--topic', topic, '--goal', '目的', '--apply'], { script })).task
  for (const name of ['20261225_01_先の作業', '20261225_02_.lock', '20261225_04_別の作業', '20261224_03_前の日']) {
    mkdirSync(sample.at(`${work}/${name}`), { recursive: true })
  }
  assert.equal(await next('三番'), '20261225_03_三番')
  assert.equal(await next('五番'), '20261225_05_五番')
  // 削除した作業の番号は、同じ日に再び使う。
  rmSync(sample.at(`${work}/20261225_01_先の作業`), { recursive: true })
  assert.equal(await next('一番'), '20261225_01_一番')
  // 他人の予約は解かない。
  assert.ok(sample.list(work).includes('20261225_02_.lock'))
})

test('V100-14 予約を取った後に、番号が未使用であることをもう一度確かめる', async () => {
  const sample = project()
  const start = ['start', '--topic', '作業', '--goal', '目的', '--apply']
  const { seen, result } = await sample.during(start, install(clockAt('2026-12-25T03:00:00Z'), beforeReservation), () => {
    // 空いていると見てから予約するまでの間に、ほかの AI が作り終えた。
    mkdirSync(sample.at(`${work}/20261225_01_先に作った作業`))
    return sample.list(work)
  })
  assert.deepEqual([seen, result.task], [['20261225_01_先に作った作業'], '20261225_02_作業'])
  assert.deepEqual(sample.list(work), ['20261225_01_先に作った作業', '20261225_02_作業'])
})

test('V100-14 99 まで埋まっていれば、採番せずに報告する', async () => {
  const sample = project()
  const script = install(clockAt('2026-12-25T03:00:00Z'))
  for (let i = 1; i <= 98; i++) mkdirSync(sample.at(`${work}/20261225_${two(i)}_使用中`), { recursive: true })
  const last = await sample.pass(['start', '--topic', '最後', '--goal', '目的', '--apply'], { script })
  assert.equal(last.task, '20261225_99_最後')
  const before = sample.list(work)
  for (const more of [[], ['--apply'], ['--apply', '--gitignore', 'add']]) {
    await sample.refuse('NUMBERS_EXHAUSTED', ['start', '--topic', '次', '--goal', '目的', ...more], { script })
  }
  assert.deepEqual(sample.list(work), before)
})

// --- 作業内容の名前 -----------------------------------------------------------------------------------------

test('V100-14 作業内容は、1〜80 文字で、文字か数字で始まる名前だけを受け付ける', async () => {
  const sample = project()
  const kanji = '\u{20bb7}' // UTF-16 では 2 単位、UTF-8 では 4 バイトになる 1 文字
  for (const topic of ['a', '1', 'MCP接続試験', 'v1.0-rc_2', 'a'.repeat(80), '設'.repeat(80), kanji.repeat(30) + 'a'.repeat(50), 'console', 'com10']) {
    const { folder, task } = await sample.start(topic)
    assert.equal(task.slice(12), topic)
    assert.deepEqual(sample.list(folder), ['progress.md'])
  }
  const before = sample.list(work)
  const refused = ['a'.repeat(81), '設'.repeat(81), kanji.repeat(81), ' a', 'a ', 'a b', `a${wide}b`, 'a\tb', 'a\nb', 'a/b', 'a\\b', '../a', '..',
    '.a', '_a', '-a', 'a.', 'a:b', 'a*', 'a?', 'a"b', 'a(1)', 'con', 'CON', 'nul.txt', 'com1', 'LPT9.log', 'com\u00b9', 'a\u200bb', 'a\u202eb', '\u3164']
  await each(refused, topic => sample.refuse('TOPIC_INVALID', ['start', `--topic=${topic}`, '--goal', '目的', '--apply']))
  assert.deepEqual(sample.list(work), before)
})

test('V100-14 NFC でない名前は、NFC にしてから検査し、フォルダの名前も NFC になる', async () => {
  const sample = project()
  const [split, joined] = ['プラグイン', 'ガ'.repeat(80)].map(text => text.normalize('NFD'))
  assert.notEqual(split, 'プラグイン')
  assert.equal([...joined].length, 160)
  const made = await sample.start(split)
  assert.equal(made.task.slice(12), 'プラグイン')
  assert.deepEqual(sample.list(work), [made.task])
  assert.equal((await sample.start(joined)).task.slice(12), 'ガ'.repeat(80))
  // 再開のときに NFD で渡しても、同じ作業になる。
  assert.equal((await sample.pass(['resume', '--task', made.task.normalize('NFD')])).task, made.task)
})

test('V100-14 暦に無い日付と番号 00 を、再開・更新・解除のどれでも拒む', async () => {
  const sample = project()
  const { folder } = await sample.start('見本')
  const contents = sample.load(`${folder}/progress.md`)
  const invalid = ['20260230', '20260229', '20261301', '20260001', '20260100', '20260132'].map(day => `${day}_01`)
  await each([...invalid, '20260101_00'], async number => {
    const task = `${number}_見本`
    sample.put(`${work}/${task}/progress.md`, contents)
    mkdirSync(sample.at(`${work}/${number}_.lock`))
    await Promise.all([['resume', '--task', task], sample.update(task, '0'.repeat(64), '--apply'),
      ['unlock', '--target', task, '--confirmed', '--apply'], ['unlock', '--target', number, '--confirmed', '--apply']]
      .map(args => sample.refuse('TASK_INVALID', args)))
    assert.equal(sample.load(`${work}/${task}/progress.md`), contents)
    assert.ok(sample.list(work).includes(`${number}_.lock`))
  })
  // 閏日は暦にある。
  sample.put(`${work}/20240229_99_見本/progress.md`, contents)
  await sample.pass(['resume', '--task', '20240229_99_見本'])
  await each(['見本', '20260101_1_見本', '20260101_01', '20260101_01_', '20260101_01_a b', '2026010_01_見本', '20260101_001_見本', '../20260101_01_見本'],
    task => sample.refuse('TASK_INVALID', ['resume', '--task', task]))
  await sample.refuse('TASK_NOT_FOUND', ['resume', '--task', '20260101_01_無い作業'])
})

// --- 日付 ---------------------------------------------------------------------------------------------------

// 日本時間では 2027-01-01 00:30、協定世界時では 2026-12-31 15:30。
const turn = '2026-12-31T15:30:00Z'

test('V100-14 日付は、案件のタイムゾーンの行に従い、指定が無ければ日本時間になる。使った地域を返す', async () => {
  const script = install(clockAt(turn))
  const cases = [
    [null, '20270101', 'Asia/Tokyo'], ['# 案件\n', '20270101', 'Asia/Tokyo'],
    [`- タイムゾーン${wide}UTC\n`, '20261231', 'UTC'], ['- タイムゾーン America/New_York\n', '20261231', 'America/New_York'],
    [`# 案件\r\n- タイムゾーン${wide}${wide}Europe/London${wide}\r\n`, '20261231', 'Europe/London'],
    [`\ufeff- タイムゾーン${wide}Etc/GMT+12\n`, '20261231', 'Etc/GMT+12'],
    [`- タイムゾーン${wide}Pacific/Kiritimati\n`, '20270101', 'Pacific/Kiritimati'], [`- タイムゾーン${wide}Japan\n`, '20270101', 'Japan'],
    // コードフェンスの中、見出し、別のことを述べた文は、指定ではない。
    ['```\n- タイムゾーン UTC\n```\n', '20270101', 'Asia/Tokyo'], ['~~~~text\n- タイムゾーン: UTC\n~~~~\n本文\n', '20270101', 'Asia/Tokyo'],
    [`- タイムゾーンの扱い${wide}UTC\n`, '20270101', 'Asia/Tokyo'], ['日時のタイムゾーン: UTC で書く\nタイムゾーンは変えない\n', '20270101', 'Asia/Tokyo'],
    [`## タイムゾーン\n\n- タイムゾーン${wide}UTC\n`, '20261231', 'UTC'],
    ['```\n- タイムゾーン UTC\n```\n- タイムゾーン America/New_York\n', '20261231', 'America/New_York']
  ]
  await each(cases, async ([contents, day, zone]) => {
    const sample = project()
    if (contents !== null) sample.put('.agent/project.md', contents)
    // 端末のタイムゾーンには従わない。
    for (const TZ of ['America/Los_Angeles', 'Pacific/Kiritimati']) {
      const { task, timezone } = await sample.pass(['start', '--topic', '確認', '--goal', '目的', '--apply'], { script, env: { TZ } })
      assert.deepEqual([task.slice(0, 8), timezone], [day, zone], `${JSON.stringify(contents)} ${TZ}`)
    }
  })
})

test('V100-14 実際の時計でも、日本と日付の違う地域では、その地域の日付になる', async () => {
  // 日本時間の 21 時より前なら UTC-12 が前の日、19 時以降なら UTC+14 が次の日になる。
  const sample = project()
  for (;;) {
    const zone = ['Etc/GMT+12', 'Pacific/Kiritimati'].find(name => today(name) !== today())
    const day = today(zone)
    sample.put('.agent/project.md', `- タイムゾーン${wide}${zone}\n`)
    const { task } = await sample.pass(['start', '--topic', '確認', '--goal', '目的'])
    if (today(zone) !== day) continue // 呼び出しの間に日付が変わった
    assert.equal(task.slice(0, 8), day)
    assert.notEqual(task.slice(0, 8), today())
    return
  }
})

test('V100-14 案件の資料に長い空白の行があっても、行の長さに見合う時間で終わる', async () => {
  const sample = project()
  // 前の書き方では、時間が長さの 2 乗で伸び、この長さで 2 分を超えていた。
  const blank = ' '.repeat(400_000)
  sample.put('.agent/project.md', `# 案件\n${blank}あ\n${'| '.repeat(200_000)}あ\n- タイムゾーン UTC\n`)
  const started = Date.now()
  assert.equal((await sample.pass(['start', '--topic', '確認', '--goal', '目的'])).timezone, 'UTC')
  assert.ok(Date.now() - started < 20_000, `${Date.now() - started} ミリ秒`)
})

test('V100-14 タイムゾーンの行が決まった書き方でないか、IANA の名前でなければ、採番せずに止まる', async () => {
  const names = ['Asia/Tokio', '日本時間', '+09:00', 'UTC+9', 'JST', 'pst', 'Asia/Tokyo（日本）', 'Asia/Tokyo UTC', '../UTC']
  // 読み飛ばすと、案件の指定に気付かずに日本時間を使うことになる。
  const shapes = ['- タイムゾーン: America/New_York', '- タイムゾーン：America/New_York', '- タイムゾーン=UTC', '  - タイムゾーン UTC', '* タイムゾーン UTC',
    '1. タイムゾーン UTC', 'タイムゾーン UTC', 'タイムゾーン: UTC', `- **タイムゾーン**${wide}UTC`, '| タイムゾーン | UTC |', '- タイムゾーン（既定） UTC', '- タイムゾーン',
    `- タイムゾーン${wide}UTC\n- タイムゾーン: UTC`]
  const contents = [...shapes.map(shape => shape + '\n'), ...names.map(name => `- タイムゾーン${wide}${name}\n`), '- タイムゾーン UTC\n- タイムゾーン Asia/Tokyo\n',
    Buffer.concat([Buffer.from('- タイムゾーン UTC\n'), Buffer.from([0x8c, 0x8e, 0xff])])]
  await each(contents, async text => {
    const sample = project()
    sample.put('.agent/project.md', text)
    await sample.refuse('TIMEZONE_INVALID', ['start', '--topic', '確認', '--goal', '目的', '--apply'])
    assert.deepEqual(sample.list('.agent'), ['project.md'])
  })
})

test('V100-14 翌日に再開しても、元の ID と progress.md を使う', async () => {
  const sample = project()
  const [first, second] = ['2026-12-25T10:00:00Z', '2026-12-26T10:00:00Z'].map(time => install(clockAt(time)))
  const { task, folder } = await sample.pass(['start', '--topic', '継続', '--goal', '目的', '--apply'], { script: first })
  assert.equal(task, '20261225_01_継続')
  const read = await sample.pass(['resume', '--task', task], { script: second })
  assert.deepEqual([read.task, read.folder], [task, folder])
  const updated = await sample.pass(sample.update(task, read.sha, '--apply'), { script: second })
  assert.deepEqual([updated.task, sample.list(work)], [task, [task]])
  assert.match(sample.load(`${folder}/progress.md`), /更新日時\u30002026-12-25T10:00[^]*更新日時\u30002026-12-26T10:00/)
  // 新しい作業なら、その日の 01 から。
  assert.equal((await sample.pass(['start', '--topic', '別件', '--goal', '目的', '--apply'], { script: second })).task, '20261226_01_別件')
})

// --- 前提 ---------------------------------------------------------------------------------------------------

test('V100-14 Git 管理外、コミットなし、detached HEAD では、採番も更新もせずに止まる', async () => {
  const outside = open(join(home, 'Git の外'))
  mkdirSync(outside.root)
  await outside.refuse('NOT_GIT_ROOT', ['start', '--topic', '確認', '--goal', '目的', '--apply'])
  assert.deepEqual(outside.list('.'), [])
  const missing = await call(['start', '--topic', '確認', '--goal', '目的', '--root', join(home, '無い場所')])
  assert.equal(missing.reason, 'NOT_GIT_ROOT')

  const unborn = project({ committed: false })
  await unborn.refuse('NO_COMMIT', ['start', '--topic', '確認', '--goal', '目的', '--apply'])
  assert.deepEqual(unborn.list('.agent'), [])

  const detached = project()
  const { task, sha, folder } = await detached.start('先の作業')
  const contents = detached.load(`${folder}/progress.md`)
  detached.git('switch', '-q', '--detach')
  for (const args of [['start', '--topic', '確認', '--goal', '目的', '--apply'], ['resume', '--task', task], detached.update(task, sha, '--apply')]) {
    await detached.refuse('DETACHED_HEAD', args)
  }
  assert.deepEqual([detached.list(work), detached.load(`${folder}/progress.md`)], [[task], contents])
})

test('V100-14 あとで読めない記録になるブランチの名前では、作らずに止まる', async () => {
  const sample = project()
  const start = ['start', '--topic', '確認', '--goal', '目的', '--apply']
  sample.git('switch', '-q', '-c', `空白${wide}入り`)
  assert.match((await sample.refuse('PROGRESS_INVALID', start)).message, /ブランチの名前/)
  assert.deepEqual(sample.list('.agent'), [])
  sample.git('switch', '-q', '-c', '機能/日本語-#1')
  const { task, branch } = await sample.pass(start)
  assert.equal(branch, '機能/日本語-#1')
  assert.equal((await sample.pass(['resume', '--task', task])).branch, branch)
})

test('V100-14 --root は、Git のルートの実際のパスだけを受け付ける。省けば、作業ディレクトリのルートになる', async () => {
  const sample = project()
  mkdirSync(sample.at('src/深い 場所'), { recursive: true })
  const start = ['start', '--topic', '確認', '--goal', '目的', '--owner', 'test:0001', '--apply']
  assert.equal((await call([...start, '--root', sample.at('src')])).reason, 'NOT_GIT_ROOT')
  const link = join(home, '別名')
  linkFolder(sample.root, link)
  assert.equal((await call([...start, '--root', link])).reason, 'LINKED_PATH')
  assert.deepEqual([sample.list('.agent'), sample.list('src')], [[], ['深い 場所']])
  const { ok } = await call(start, { cwd: sample.at('src/深い 場所') })
  assert.deepEqual([ok, sample.list(work).length, sample.list('src/深い 場所')], [true, 1, []])
  // Windows では、ドライブ文字などの大文字と小文字は区別しない。
  if (windows) assert.equal((await call([...start, '--root', sample.root.toLowerCase()])).ok, true)
})

// --- 未除外 -------------------------------------------------------------------------------------------------

test('V100-14 除外の設定に入っていない場所でも、止めずに作り、未除外を状態として返す', async () => {
  const sample = project({ ignored: false })
  for (const more of [[], ['--apply']]) {
    const result = await sample.pass(['start', '--topic', '確認', '--goal', '目的', ...more])
    assert.deepEqual([result.ignored, result.gitignoreAnswer], [false, null])
  }
  assert.deepEqual([sample.list(work).length, sample.list('.').includes('.gitignore')], [1, false])
  // 除外されていれば true。除外の行が、別の形でも、共通の設定でもよい。
  for (const line of ['.agent/', '.local', '/.agent/.local/*']) {
    sample.put('.git/info/exclude', line + '\n')
    assert.equal((await sample.pass(['start', '--topic', '確認', '--goal', '目的'])).ignored, true, line)
  }
  // 一部だけの除外と、後の行での取り消しは、除外ではない。CRLF の空行と空白だけの行は、何も除外しない（Git は空の規則として読み、
  // 末尾が / の場所だけを尋ねると「除外」と答える）。
  for (const line of ['progress.md', '/.agent/.local/plugins/', `${rule}\n!${rule}`, 'a/\r\n\r\nb/\r', 'a/\n  \nb/', '/.agent/.local/*\n!/.agent/.local/work/', '/.agent/.local/work/*/workspace/',
    ...['progress.md', 'inputs/', 'workspace/'].map(part => `/.agent/.local/work/*/*\n!/.agent/.local/work/*/${part}`)]) {
    sample.put('.git/info/exclude', line + '\n')
    assert.equal((await sample.pass(['start', '--topic', '確認', '--goal', '目的'])).ignored, false, line)
  }
})

test('V100-14 --gitignore の 2 つの答えは、.gitignore と progress.md に残る', async () => {
  const [added, skipped] = [project({ ignored: false }), project({ ignored: false })]
  const shown = await added.pass(['start', '--topic', '確認', '--goal', '目的', '--gitignore', 'add'])
  assert.deepEqual([shown.ignored, shown.gitignoreAppend, added.list('.').includes('.gitignore')], [false, rule, false])
  assert.match(shown.contents, new RegExp(`\n- 未除外の扱い${wide}追記した\n$`))

  const yes = await added.start('確認', '--gitignore', 'add')
  assert.deepEqual([yes.ignored, yes.gitignoreAnswer, added.load('.gitignore')], [true, 'add', rule + '\n'])
  assert.equal(added.git('status', '--porcelain'), '?? .gitignore')
  assert.match(added.load(`${yes.folder}/progress.md`), new RegExp(`\n- 未除外の扱い${wide}追記した\n$`))

  const no = await skipped.start('確認', '--gitignore', 'skip')
  assert.deepEqual([no.ignored, no.gitignoreAnswer, skipped.list('.').includes('.gitignore')], [false, 'skip', false])
  assert.match(skipped.load(`${no.folder}/progress.md`), new RegExp(`\n- 未除外の扱い${wide}追記しない\n$`))

  // 同時に答えても、行は 1 つだけになる。
  const busy = project({ ignored: false })
  busy.put('.gitignore', '*.log\n')
  await Promise.all(Array.from({ length: 12 }, () => busy.start('確認', '--gitignore', 'add')))
  assert.equal(busy.load('.gitignore'), `*.log\n${rule}\n`)
  assert.deepEqual(busy.list('.'), ['.agent', '.git', '.gitignore', 'README.md'])
})

test('V100-14 .gitignore への追記は、改行コード・BOM・末尾の改行の有無を保ち、同じ行があれば足さない', async () => {
  const bom = '\xef\xbb\xbf'
  const cases = [
    ['', `${rule}\n`], ['*.log\n', `*.log\n${rule}\n`], ['*.log', `*.log\n${rule}`], ['*.log\r\n', `*.log\r\n${rule}\r\n`],
    ['*.log\r\n*.tmp', `*.log\r\n*.tmp\r\n${rule}`], [`${bom}*.log\r\n`, `${bom}*.log\r\n${rule}\r\n`], [bom, `${bom}${rule}\n`],
    [`# ${rule}\n`, `# ${rule}\n${rule}\n`], [`${rule}work/\n`, `${rule}work/\n${rule}\n`],
    ['# \x83\x5c\x81\x5b\x83\x58\n', `# \x83\x5c\x81\x5b\x83\x58\n${rule}\n`], // Shift-JIS の注釈
    ...[`*.log\n${rule}\n`, `${rule}`, `${rule}\r\n*.log\r\n`, `${bom}${rule}  \n`].map(text => [text, text])
  ]
  await each(cases, async ([before, after]) => {
    const sample = project({ ignored: false })
    sample.put('.gitignore', Buffer.from(before, 'latin1'))
    const { ignored } = await sample.start('確認', '--gitignore', 'add')
    assert.deepEqual([readFileSync(sample.at('.gitignore')).toString('latin1'), ignored], [after, true])
    sample.git('check-ignore', '-q', '.agent/.local/work/x') // git 自身も、除外と判断する
  })
  // 空白の長い行でも、固まらない。混んだ端末では、どの開始も遅くなるので、短い行のときの時間とも比べる。
  const timed = async text => {
    const sample = project({ ignored: false })
    sample.put('.gitignore', text)
    const from = performance.now()
    await sample.start('確認', '--gitignore', 'add')
    return Math.round(performance.now() - from)
  }
  const usual = await timed(`${rule}x\n`), took = await timed(`${rule}${' '.repeat(500_000)}x\n`)
  assert.ok(took < Math.max(10_000, usual * 10), `${took} ms かかった。短い行では ${usual} ms`)
})

test('V100-14 .gitignore がリンクなら止まり、リンクの先を変えず、作業も作らない', async t => {
  const outside = open(join(home, '別の設定'))
  outside.put('ignore', '*.log\n')
  for (const [name, link] of [['ハードリンク', linkSync], ['シンボリックリンク', symlinkSync]]) {
    await t.test(name, async t => {
      const sample = project({ ignored: false })
      try { link(outside.at('ignore'), sample.at('.gitignore')) } catch (error) {
        if (error.code !== 'EPERM') throw error
        return t.skip('この端末では、ファイルのシンボリックリンクを作る権限が無い')
      }
      for (const more of [[], ['--apply']]) {
        await sample.refuse('LINKED_PATH', ['start', '--topic', '確認', '--goal', '目的', '--gitignore', 'add', ...more])
      }
      assert.deepEqual([outside.load('ignore'), sample.list(work)], ['*.log\n', []])
    })
  }
  const wide = project({ ignored: false })
  const unreadable = Buffer.from('\ufeff*.log\r\n', 'utf16le')
  wide.put('.gitignore', unreadable)
  await wide.refuse('GITIGNORE_FAILED', ['start', '--topic', '確認', '--goal', '目的', '--gitignore', 'add', '--apply'])
  assert.deepEqual([readFileSync(wide.at('.gitignore')), wide.list(work)], [unreadable, []])
})

// --- 前の版と同時に動かす -----------------------------------------------------------------------------------

test('V100-14 前の版と新しい版が同時に作っても、番号が重ならない', async () => {
  const sample = project()
  const script = install(slowCreation(200))
  // 前の版は、端末の日付を使う。Windows では、消えかけの予約に当たって失敗することがある（EPERM）。
  const old = Array.from({ length: 6 }, () =>
    callFormer(sample.root, ['start', '--topic', '前の版', '--goal', '目的', '--apply'], { TZ: 'Asia/Tokyo' }).then(({ task, error }) => task ?? `失敗 ${error}`))
  const recent = Array.from({ length: 6 }, () => sample.start('新しい版').then(({ task }) => task))
  const slow = Array.from({ length: 6 }, () => sample.pass(['start', '--topic', '長引く', '--goal', '目的', '--apply'], { script }).then(({ task }) => task))
  const made = await Promise.all([...old, ...recent, ...slow])
  const tasks = made.filter(task => !task.startsWith('失敗'))
  for (const failed of made.filter(task => task.startsWith('失敗'))) assert.match(failed, /EPERM/)
  assert.ok(tasks.length > 12, '前の版が 1 つも作れていない')
  assert.equal(new Set(numbers(tasks)).size, tasks.length)
  assert.deepEqual(sample.list(work), tasks.sort())
})
