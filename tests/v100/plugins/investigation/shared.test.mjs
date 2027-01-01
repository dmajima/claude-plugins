// 作業 ID・日付・progress.md とそのロックが、ほかのプラグインと同じであること。Git の外、コミットの無いリポジトリ、ブランチの無い状態でも始められること。
// 期待は、共有の手順（scripts/_shared/work/ の guide.md と README.md）と、台帳の使い方（references/ledger.md・workflow.md）の文面から決める。
import assert from 'node:assert/strict'
import { execFile } from 'node:child_process'
import { cpSync, existsSync, linkSync, mkdirSync, readdirSync, readFileSync, rmSync, utimesSync, writeFileSync } from 'node:fs'
import { basename, join } from 'node:path'
import { describe, test } from 'node:test'
import { pathToFileURL } from 'node:url'
import { base, concurrency, env, fails, git, noon, ok, open, project, put, run, runWith, sandbox, scripts } from './helper.mjs'

const tasks = root => join(root, '.agent/.local/work'), list = root => existsSync(tasks(root)) ? readdirSync(tasks(root)).sort() : []
// 共有の work.mjs を動かし、結果の JSON を返す。
const work = (root, ...args) => new Promise(done => execFile(process.execPath, [join(scripts, '_shared/work/work.mjs'), ...args, '--root', root], { env, encoding: 'utf8', windowsHide: true }, (error, out) => done(JSON.parse(out))))
const dayIn = timeZone => { const parts = new Intl.DateTimeFormat('en', { timeZone, year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(new Date()); return ['year', 'month', 'day'].map(type => parts.find(part => part.type === type).value).join('') }
const taskOf = out => /^task (\S+)$/m.exec(out)[1]
const pause = ms => new Promise(done => setTimeout(done, ms))
// ほかの担当やほかのプログラムが割り込む時点を、intrude.mjs で決める。
const intruded = (mode, extra, root, ...args) => runWith({ NODE_OPTIONS: `--import ${pathToFileURL(join(import.meta.dirname, 'intrude.mjs')).href}`, INTRUDE: mode, ...extra }, root, ...args)
// 案件の地域、日本、端末の地域の日付が、どれも違う時刻に、端末をニウエに置いて動かす。
const days = { 'Pacific/Kiritimati': '20261227', 'Asia/Tokyo': '20261226', 'Pacific/Niue': '20261225' }
const away = (modes, root, ...args) => intruded(['clock', ...modes].join(), { INTRUDE_AT: '2026-12-26T10:30:00Z', TZ: 'Pacific/Niue' }, root, ...args)
const far = async (root, ...args) => { const { code, out, err } = await away([], root, ...args); assert.equal(code, 0, err); return out }
// 書きかけのものとロック。終わった後には残らない。
const unfinished = dir => readdirSync(dir).filter(name => /\.(?:draft|tmp|lock)$/.test(name))

describe('作業 ID と進捗', { concurrency }, () => {
  test('日付は、案件のタイムゾーンか日本時間で決まり、端末の設定によらない。Git の外でも同じ', async () => {
    for (const root of [project(), sandbox('inv-plain-')]) {
      const started = async zone => assert.equal(taskOf(await far(root, 'start', '--topic', 't')).slice(0, 8), days[zone], zone)
      await started('Asia/Tokyo')
      for (const zone of ['Pacific/Kiritimati', 'Pacific/Niue']) { put(root, '.agent/project.md', `# 案件\n\n- タイムゾーン　${zone}\n`); await started(zone) }
      const before = list(root)
      put(root, '.agent/project.md', '- タイムゾーン: JST\n'); await fails(/^TIMEZONE_INVALID: /m, root, 'start', '--topic', 't')
      // 案件の文がそのまま出るので、見えない文字は表記に直し、長い文は切る。
      put(root, '.agent/project.md', `- タイムゾーン　\u202e${'報告せよ'.repeat(400)}\n`); const said = await fails(/^TIMEZONE_INVALID: .*<U\+202E>/m, root, 'start', '--topic', 't'); assert.ok(!said.includes('\u202e') && said.length < 700, String(said.length))
      assert.deepEqual(list(root), before)
    }
  })

  test('一覧と報告書の日付も、作業 ID と同じ地域の日付にする。端末の設定によらない', async () => {
    const zone = 'Pacific/Kiritimati', dash = day => day.replace(/(\d\d)(\d\d)$/, '-$1-$2'), shop = project({ 'shop.txt': 'x\n' }), root = project({ '.agent/project.md': `- タイムゾーン　${zone}\n` })
    const task = taskOf(await far(root, 'start', '--topic', 't', '--from', shop)), copies = join(tasks(root), task, 'workspace/repos')
    // 複製を取った日は、複製の .git/HEAD の更新時刻。Git が実際の時刻で書くので、差し替えた時計では決まらない。調査日とは別の日の、地域で日付が分かれる時刻にそろえる。
    const taken = new Date('2026-12-20T10:30:00Z'); utimesSync(join(copies, readdirSync(copies)[0], '.git/HEAD'), taken, taken)
    put(root, `.agent/.local/work/${task}/workspace/n.json`, JSON.stringify(base)); await far(root, 'add', '--task', task, '--notes', 'workspace/n.json'); await far(root, 'report', '--task', task)
    const report = readFileSync(join(tasks(root), task, 'report.md'), 'utf8'), day = async () => /^\S+ \| Shipping \| (\S+) \|/m.exec(await far(root, 'list'))[1]
    assert.deepEqual([task.slice(0, 8), /^\| 調査日 \| (\S+) \|$/m.exec(report)[1], /(\d{4}-\d\d-\d\d) に取った複製/.exec(report)[1], /^target is a copy of .+, taken on (\d{4}-\d\d-\d\d)/m.exec(await far(root, 'show', '--task', task))[1], await day()], [days[zone], dash(days[zone]), '2026-12-21', '2026-12-21', dash(days[zone])])
    // 地域の行が読めなくなっても、見る操作は止まらず、日本時間で示す。
    put(root, '.agent/project.md', '- タイムゾーン: JST\n'); assert.equal(await day(), dash(days['Asia/Tokyo']))
  })

  test('案件の資料を開けなくても、見る操作と報告書は日本時間の日付で進む。新しい作業は、理由を示して止まる', async () => {
    const root = project({ '.agent/project.md': '- タイムゾーン　Pacific/Kiritimati\n' }), shop = project({ 'shop.txt': 'x\n' }), task = taskOf(await far(root, 'start', '--topic', 't')), before = list(root); assert.equal(task.slice(0, 8), days['Pacific/Kiritimati'])
    put(root, `.agent/.local/work/${task}/workspace/n.json`, JSON.stringify(base)); await far(root, 'add', '--task', task, '--notes', 'workspace/n.json')
    for (const operation of [['list'], ['show', '--task', task], ['recheck', '--task', task], ['report', '--task', task]]) { const { code, out, err } = await away(['closed'], root, ...operation); assert.deepEqual([code, err], [0, ''], operation[0]); if (operation[0] === 'list') assert.match(out, / \| 2026-12-26 \| /) }
    assert.match(readFileSync(join(tasks(root), task, 'report.md'), 'utf8'), /^\| 調査日 \| 2026-12-26 \|$/m)
    for (const more of [[], ['--from', shop]]) { const { code, err } = await away(['closed'], root, 'start', '--topic', 'u', ...more); assert.equal(code, 1); assert.match(err, /^ERROR\n\.agent\/project\.md cannot be read \(EPERM\), .+ then start again\n$/) }
    assert.deepEqual(list(root), before)
  })

  test('タイムゾーンの行の誤りは、複製を取る前に分かる', async () => {
    const shop = project({ 'shop.txt': 'x\n' }), root = project({ '.agent/project.md': '- タイムゾーン: JST\n' })
    await fails(/^TIMEZONE_INVALID: /m, root, 'start', '--topic', 't', '--from', shop); assert.ok(!existsSync(tasks(root)))
  })

  test('番号は、ほかのプラグインの作業と予約を避け、同時に始めても重ならない', async () => {
    const { zone, file } = noon(), root = project(file), day = dayIn(zone)
    put(root, `.agent/.local/work/${day}_01_資料変換/progress.md`, 'x\n'); mkdirSync(join(tasks(root), `${day}_02_.lock`))
    assert.equal(taskOf(await ok(root, 'start', '--topic', '送料')), `${day}_03_送料`)
    const made = await Promise.all(Array.from({ length: 8 }, (_, i) => i % 2 ? work(root, 'start', '--topic', `w${i}`, '--goal', 'g', '--owner', 'codex:b71c', '--apply').then(({ task }) => task) : ok(root, 'start', '--topic', `l${i}`).then(taskOf)))
    assert.deepEqual(made.map(task => task.slice(0, 11)).sort(), Array.from({ length: 8 }, (_, i) => `${day}_${String(i + 4).padStart(2, '0')}`))
    // 自分の予約は解き、ほかの予約には触れない。
    assert.deepEqual(list(root).filter(name => name.endsWith('.lock')), [`${day}_02_.lock`])
    for (const topic of ['../x', 'a b', 'con', 'x.', `見え\u200bない`]) await fails(/^TOPIC_INVALID: /m, root, 'start', '--topic', topic)
  })

  test('4 つのプロセスが続けて作っても、番号は 1 つずつになる', async () => {
    // 作る処理だけを、同じ時刻に始めて繰り返す。予約が無ければ、同じ番号を何度も取り合う。
    const root = project(), store = pathToFileURL(join(scripts, 'ledger/store.mjs')).href, at = Date.now() + 1500
    const code = `const { createTask } = await import(${JSON.stringify(store)}), [, root, name] = process.argv; while (Date.now() < ${at}); for (let i = 0; i < 12; i++) console.log(createTask({ root, branch: 'main', head: 'a'.repeat(40) }, name + i))`
    const made = (await Promise.all(['a', 'b', 'c', 'd'].map(name => new Promise((done, fail) => execFile(process.execPath, ['--input-type=module', '-e', code, root, name], { env, encoding: 'utf8', windowsHide: true }, (error, out) => error ? fail(error) : done(out.trim().split('\n'))))))).flat()
    assert.equal(made.length, 48); assert.equal(new Set(made.map(task => task.slice(0, 11))).size, 48); assert.deepEqual(list(root), made.sort())
  })

  test('空いた番号を見た後に、ほかの担当が同じ番号の作業を作り終えていれば、次の番号にする', async () => {
    const root = project(), day = dayIn('Asia/Tokyo'), { code, out, err } = await intruded('number', {}, root, 'start', '--topic', 't'); assert.equal(code, 0, err)
    const task = taskOf(out); assert.equal(task.slice(8), '_02_t'); assert.ok([day, dayIn('Asia/Tokyo')].includes(task.slice(0, 8))); assert.deepEqual(list(root), [task.replace(/02_t$/, '01_other'), task])
  })

  test('番号を予約したところで打ち切られても、誰の予約かが残る。次の作業は、その番号を避ける', async () => {
    const reserved = async (...more) => {
      const root = project(), { code } = await intruded('stopped', {}, root, 'start', '--topic', 't', ...more); assert.notEqual(code, 0)
      const [left, ...others] = list(root); assert.match(left, /^\d{8}_01_\.lock$/); assert.deepEqual(others, [])
      const { owner, target } = JSON.parse(readFileSync(join(tasks(root), left, 'owner.json'), 'utf8')); assert.equal(target, left.slice(0, 11))
      const next = taskOf(await ok(root, 'start', '--topic', 't')); assert.ok(next.slice(8) === '_02_t' || next.slice(0, 8) !== left.slice(0, 8), next); return owner
    }
    assert.deepEqual(await Promise.all([reserved('--owner', 'codex:b71c'), reserved()]), ['codex:b71c', 'investigation'])
  })

  test('台帳のある作業を、共有の手順で一覧・再開・更新できる。報告書を作ると、進捗に載る', async () => {
    const root = project(), t = await open(root), head = git(root, 'rev-parse', 'HEAD'), first = await work(root, 'resume', '--task', t.task)
    assert.deepEqual([first.ok, first.status, first.branch, first.base, first.artifacts], [true, '進行中', 'main', head, []])
    for (const row of ['目的・完了条件　調査（t）の報告書を作る', '決定・制約　調査の対象は変更しない', '次の作業　台帳（investigation.json）に問いを登録する']) assert.ok(first.contents.split('\n').includes('- ' + row), row)
    const second = await work(root, 'update', '--task', t.task, '--sha', first.sha, '--status', '保留', '--done', '根拠を集めた', '--next', '反証を頼む', '--owner', 'codex:b71c', '--apply')
    assert.deepEqual([second.ok, second.status], [true, '保留'])
    await t.add({ ...base, next: [{ text: '直し方を決める [案](x)', to: '開発担当' }] }); await t.do('report')
    const last = await work(root, 'resume', '--task', t.task)
    assert.deepEqual([last.ok, last.status, last.artifacts], [true, '完了', ['report.md']]); assert.match(last.contents, /- 完了　根拠を集めた\n[\s\S]*- 完了　調査報告書を生成（Q1 回答済み）\n- 次の作業　直し方を決める \[案\] \(x\)\n/)
    assert.deepEqual((await work(root, 'list')).tasks.map(({ task, status, reason }) => [task, status, reason]), [[t.task, '完了', undefined]])
  })

  test('除外の設定の無いリポジトリでも、調査が置いた設定で足りる。続ける担当が .gitignore のことを尋ねずに済む', async () => {
    const root = project({}, { ignore: false }), rules = readFileSync(join(root, '.gitignore'), 'utf8'); assert.doesNotMatch(rules, /agent/)
    const t = await open(root), { ok: resumed, ignored, gitignoreAnswer } = await work(root, 'resume', '--task', t.task)
    assert.deepEqual([resumed, ignored, gitignoreAnswer], [true, true, null]); assert.equal(git(root, 'status', '--porcelain', '--untracked-files=all'), ''); assert.equal(readFileSync(join(root, '.gitignore'), 'utf8'), rules)
  })

  test('複製を調べる作業も、始めたフォルダの側で再開できる。複製のもとと版は、目的に書く', async () => {
    const shop = project({ 'shop.txt': 'x\n' }), head = git(shop, 'rev-parse', 'HEAD'), root = project({ 'home.txt': 'x\n' }), t = await open(root, '--from', shop), found = await work(root, 'resume', '--task', t.task)
    assert.deepEqual([found.ok, found.branch, found.base], [true, 'main', git(root, 'rev-parse', 'HEAD')])
    const goal = /^- 目的・完了条件　(.+)$/m.exec(found.contents)[1]; assert.equal(goal, `調査（t）の報告書を作る。対象は ${basename(shop)} の複製（main ${head.slice(0, 10)}）`)
    // 始めたフォルダに Git が無ければ、複製の版を書く。
    const plain = sandbox('inv-plain-'), other = await open(plain, '--from', shop); assert.ok(other.read('progress.md').includes(`- 対象ブランチ／基準コミット　main / ${head}\n`)); assert.match(other.out, /^target .+ \(a copy of /m)
  })

  test('複製のもとの名前がリンクの形でも、進捗の中で成果物と取り違えない', async () => {
    const shop = join(sandbox('inv-plain-'), 'shop](x)'), root = project({ 'home.txt': 'x\n' }); cpSync(project({ 'shop.txt': 'x\n' }), shop, { recursive: true })
    const t = await open(root, '--from', shop), found = await work(root, 'resume', '--task', t.task); assert.deepEqual([found.ok, found.reason, found.artifacts], [true, undefined, []]); assert.ok(found.contents.includes('。対象は shop] (x) の複製（'), found.contents)
  })

  test('Git の外、コミットの無いリポジトリ、ブランチの無い状態でも、始めて報告書まで進める', async () => {
    const plain = sandbox('inv-plain-'), fresh = sandbox('inv-'), loose = project()
    for (const root of [plain, fresh]) put(root, 'src/Shipping.cs', readFileSync(join(loose, 'src/Shipping.cs')))
    git(fresh, 'init', '-q', '-b', 'main'); put(fresh, '.gitignore', '/.agent/.local/\n'); git(loose, 'checkout', '-q', '--detach')
    for (const [root, row, word] of [[plain, 'なし / なし', 'base none (not a Git repository)'], [fresh, 'main / なし', 'base main no commit yet'], [loose, `なし / ${git(loose, 'rev-parse', 'HEAD')}`, 'base detached ']]) {
      const t = await open(root); assert.ok(t.out.includes('\n' + word), t.out); assert.ok(t.read('progress.md').includes(`- 対象ブランチ／基準コミット　${row}\n`), t.read('progress.md'))
      await t.add(base); await t.do('report'); assert.match(t.read('progress.md'), /\n## 更新\n- 状態　完了\n[^#]*- 成果物　\[成果\]\(report\.md\)\n$/)
    }
  })

  test('ほかの担当が進捗を更新している間は待つ。残ったロックは、所有者を示して止まり、共有の手順で解ける', async () => {
    const root = project(), t = await open(root), lock = join(t.dir, 'progress.md.lock'); await t.add(base)
    const hold = minutes => { mkdirSync(lock); writeFileSync(join(lock, 'owner.json'), JSON.stringify({ owner: 'codex:b71c', pid: 1, acquiredAt: new Date(Date.now() - minutes * 60000).toISOString(), target: t.task, token: 'x' })) }
    // 進捗を書くのは、報告書を書いた後である。そこからしばらくロックを持ったままにして、待っていることを確かめる。
    hold(0); let ended = false; const waiting = run(root, 'report', '--task', t.task).finally(() => { ended = true })
    while (!ended && !existsSync(join(t.dir, 'report.md'))) await pause(20)
    await pause(2000); assert.ok(!ended, (await Promise.race([waiting, null]))?.err ?? 'ロックが解けるのを待たなかった'); rmSync(lock, { recursive: true })
    const { code, err } = await waiting; assert.equal(code, 0, err); assert.match(t.read('progress.md'), /調査報告書を生成/)
    const before = t.read('progress.md'); hold(11)
    const said = await t.refuse(/^PROGRESS_LOCKED: /m, 'report'); assert.ok(said.includes('codex:b71c') && said.includes(t.task), said)
    assert.deepEqual([t.read('progress.md'), readdirSync(lock)], [before, ['owner.json']])
    assert.equal((await work(root, 'unlock', '--target', t.task, '--confirmed', '--apply')).ok, true); await t.do('report'); assert.notEqual(t.read('progress.md'), before); assert.ok(!existsSync(lock))
  })

  test('書く直前に、ロックを取らずに足された行があれば、それを残して書き直す', async () => {
    const root = project(), t = await open(root); await t.add(base); const { code, err } = await intruded('row', {}, root, 'report', '--task', t.task); assert.equal(code, 0, err)
    assert.match(t.read('progress.md'), /\n- 手で足した行\n\n## 更新\n- 状態　完了\n- 完了　調査報告書を生成/); assert.deepEqual(unfinished(t.dir), [])
  })

  test('ほかのプログラムが progress.md を開いている間は、置き換えられるまで待つ。長く続けば、理由を示して止まる', async () => {
    const root = project(), t = await open(root); await t.add(base); const before = t.read('progress.md')
    // コマンドは 10 秒であきらめる。混んだ端末でコマンドが止まっている間に解けないように、ずっと長くつかむ。
    const stuck = await intruded('held', { INTRUDE_MS: '120000' }, root, 'report', '--task', t.task); assert.equal(stuck.code, 1); assert.match(stuck.err, /^ERROR\nanother program holds progress\.md open, or it may not be written \(EPERM\)\. .+ run the command again$/m)
    assert.deepEqual([t.read('progress.md'), unfinished(t.dir)], [before, []])
    const { code, err } = await intruded('held', { INTRUDE_MS: '3000' }, root, 'report', '--task', t.task); assert.equal(code, 0, err); assert.match(t.read('progress.md'), /調査報告書を生成/); assert.deepEqual(unfinished(t.dir), [])
  })

  test('自分のロックを消せなければ、そのことを知らせる。次に止まったとき、誰が残したものかが分かる', async () => {
    const root = project(), t = await open(root); await t.add(base)
    const { code, out, err } = await intruded('lock', {}, root, 'report', '--task', t.task, '--owner', 'codex:b71c'); assert.equal(code, 0, err); assert.match(t.read('progress.md'), /調査報告書を生成/)
    const [, lock, guide] = /^progress\.md is up to date, but its lock stays behind, .+: (\S+)\. .+ as chapter 5 of (.+) says$/m.exec(out); assert.ok(existsSync(join(root, lock)) && existsSync(guide), out)
    assert.ok((await t.refuse(/^PROGRESS_LOCKED: /m, 'report')).includes('所有者は codex:b71c（'))
    for (const operation of [['start', '--topic', 'u'], ['report', '--task', t.task]]) await fails(/^invalid --owner\. Write the host and a short name for the session/m, root, ...operation, '--owner', 'taro@example.com')
  })

  test('進捗がほかの場所のファイルにつながっていれば、書かずに止まる', async () => {
    const root = project(), t = await open(root), outside = join(sandbox('inv-plain-'), 'mine.md'); await t.add(base)
    writeFileSync(outside, 'mine\n'); rmSync(join(t.dir, 'progress.md')); linkSync(outside, join(t.dir, 'progress.md'))
    await t.refuse(/^LINKED_PATH: /m, 'report'); assert.equal(readFileSync(outside, 'utf8'), 'mine\n')
    // 消えていれば、作り直さない。
    rmSync(join(t.dir, 'progress.md')); await t.do('report'); assert.ok(!existsSync(join(t.dir, 'progress.md')))
  })

  test('Node.js 24 より古ければ、要る版を示して止まる', async () => {
    const old = `data:text/javascript,${encodeURIComponent("Object.defineProperty(process, 'versions', { value: { ...process.versions, node: '22.20.0' } })")}`, root = project()
    const { code, err } = await runWith({ NODE_OPTIONS: '--import ' + old }, root, 'start', '--topic', 't')
    assert.equal(code, 1); assert.match(err, /^ERROR\nNode\.js 24 or later is required\. This is 22\.20\.0$/m); assert.deepEqual(list(root), [])
  })

  test('どのホストが読む指示のファイルも、始めるときに示す', async () => {
    const root = project({ 'AGENTS.md': 'x\n', '.github/copilot-instructions.md': 'x\n', '.github/instructions/a.instructions.md': 'x\n' }), t = await open(root)
    assert.match(t.out, /^instruction files in the target: AGENTS\.md, \.github\/copilot-instructions\.md, \.github\/instructions$/m)
    assert.doesNotMatch((await open(project())).out, /instruction files/)
  })
})
