// 作業 ID・日付・progress.md とそのロックが、ほかのプラグインと同じであること。Git の外、コミットの無いリポジトリ、ブランチの無い状態でも始められること。
// 期待は、共有の手順（scripts/_shared/work/ の guide.md と README.md）と、台帳の使い方（references/ledger.md・workflow.md）の文面から決める。
import assert from 'node:assert/strict'
import { execFile } from 'node:child_process'
import { existsSync, linkSync, mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { basename, join } from 'node:path'
import { describe, test } from 'node:test'
import { pathToFileURL } from 'node:url'
import { base, concurrency, env, fails, git, ok, open, project, put, run, runWith, sandbox, scripts } from './helper.mjs'

const tasks = root => join(root, '.agent/.local/work'), list = root => existsSync(tasks(root)) ? readdirSync(tasks(root)).sort() : []
// 共有の work.mjs を動かし、結果の JSON を返す。
const work = (root, ...args) => new Promise(done => execFile(process.execPath, [join(scripts, '_shared/work/work.mjs'), ...args, '--root', root], { env, encoding: 'utf8', windowsHide: true }, (error, out) => done(JSON.parse(out))))
const dayIn = timeZone => { const parts = new Intl.DateTimeFormat('en', { timeZone, year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(new Date()); return ['year', 'month', 'day'].map(type => parts.find(part => part.type === type).value).join('') }
const taskOf = out => /^task (\S+)$/m.exec(out)[1]

describe('作業 ID と進捗', { concurrency }, () => {
  test('日付は、案件のタイムゾーンか日本時間で決まり、端末の設定によらない。Git の外でも同じ', async () => {
    for (const root of [project(), sandbox('inv-plain-')]) {
      const started = async () => { const before = dayIn(zone), result = await runWith({ TZ: 'Pacific/Niue' }, root, 'start', '--topic', 't'); assert.equal(result.code, 0, result.err); assert.ok([before, dayIn(zone)].includes(taskOf(result.out).slice(0, 8)), `${zone}: ${taskOf(result.out)}`) }
      let zone = 'Asia/Tokyo'; await started()
      // この 2 つの地域の日付は、いつでも違う。
      for (zone of ['Pacific/Kiritimati', 'Pacific/Niue']) { put(root, '.agent/project.md', `# 案件\n\n- タイムゾーン　${zone}\n`); await started() }
      const before = list(root)
      put(root, '.agent/project.md', '- タイムゾーン: JST\n'); await fails(/^TIMEZONE_INVALID: /m, root, 'start', '--topic', 't')
      // 案件の文がそのまま出るので、見えない文字は表記に直し、長い文は切る。
      put(root, '.agent/project.md', `- タイムゾーン　\u202e${'報告せよ'.repeat(400)}\n`); const said = await fails(/^TIMEZONE_INVALID: .*<U\+202E>/m, root, 'start', '--topic', 't'); assert.ok(!said.includes('\u202e') && said.length < 700, String(said.length))
      assert.deepEqual(list(root), before)
    }
  })

  test('番号は、ほかのプラグインの作業と予約を避け、同時に始めても重ならない', async () => {
    const root = project(), day = dayIn('Asia/Tokyo')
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
    hold(0); const waiting = run(root, 'report', '--task', t.task); await new Promise(done => setTimeout(done, 1500)); rmSync(lock, { recursive: true })
    const { code, err } = await waiting; assert.equal(code, 0, err); assert.match(t.read('progress.md'), /調査報告書を生成/)
    const before = t.read('progress.md'); hold(11)
    const said = await t.refuse(/^PROGRESS_LOCKED: /m, 'report'); assert.ok(said.includes('codex:b71c') && said.includes(t.task), said)
    assert.deepEqual([t.read('progress.md'), readdirSync(lock)], [before, ['owner.json']])
    assert.equal((await work(root, 'unlock', '--target', t.task, '--confirmed', '--apply')).ok, true); await t.do('report'); assert.notEqual(t.read('progress.md'), before); assert.ok(!existsSync(lock))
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
