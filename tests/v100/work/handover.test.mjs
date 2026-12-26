// V100-12　引継ぎ。競合する更新と、第三者が用意した進捗・設定。期待値は、設計書の 7.1 節・7.3 節と、9.2 節の V100-12 の行に
// よる。
import assert from 'node:assert/strict'
import { execFile, execFileSync, spawn } from 'node:child_process'
import { createHash } from 'node:crypto'
import { chmodSync, existsSync, mkdirSync, readFileSync, renameSync, rmSync, statSync, utimesSync,
  writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { test } from 'node:test'
import { pathToFileURL } from 'node:url'
import { afterReading, beforeDraft, beforeLock, callFormer, cleanup, each, environment, handed, home, install, linkFolder, place, project,
  rule, settings, slowReplacement, standard, stored, wide, windows, withoutLock, work } from './bench.mjs'

const digestOf = file => createHash('sha256').update(readFileSync(file)).digest('hex')

// --- 競合する更新 -------------------------------------------------------------------------------------------

test('V100-12 古い SHA での更新は競合になり、本文を変えず、書けなかった内容を下書きに残す', async () => {
  const { sample, task, sha, folder } = await handed('作業')
  const next = await sample.pass(sample.update(task, sha, '--apply'))
  const contents = sample.load(`${folder}/progress.md`)
  assert.equal((await sample.pass(sample.update(task, sha))).conflict, true)
  const lost = await sample.refuse('PROGRESS_CONFLICT',
    ['update', '--task', task, '--sha', sha, '--status', '完了', '--done', '別の AI の結果', '--next', 'なし', '--apply'])
  assert.equal(sample.load(`${folder}/progress.md`), contents)
  assert.equal(lost.sha, next.sha)
  assert.match(sample.load(lost.draft), new RegExp(`^## 更新\\n- 状態${wide}完了\\n- 完了${wide}別の AI の結果\\n- 次の作業${wide}なし\\n- 更新日時${wide}\\S+\\n$`))
  assert.deepEqual(sample.list(folder), ['progress.md', lost.draft.split('/').at(-1)])
  // 読み直せば、やり直せる。
  const { sha: current } = await sample.pass(['resume', '--task', task])
  await sample.pass(sample.update(task, current, '--apply'))
})

test('V100-12 追記は、元の本文・BOM・改行コード・権限を保つ', async () => {
  const { sample, task, folder } = await handed('作業')
  const file = `${folder}/progress.md`
  const old = `\ufeff# 旧見出し\r\n対象${wide}main / 基準コミット ${sample.git('rev-parse', 'HEAD')}\r\n自由な文`
  for (const mode of [0o600, 0o666]) {
    sample.put(file, old)
    chmodSync(sample.at(file), mode)
    const { sha } = await sample.pass(['resume', '--task', task])
    await sample.pass(sample.update(task, sha, '--apply'))
    const added = sample.load(file)
    assert.ok(added.startsWith(old + '\r\n## 更新\r\n'))
    assert.doesNotMatch(added, /(?<!\r)\n/)
    if (!windows) assert.equal(statSync(sample.at(file)).mode & 0o777, mode)
  }
})

// 同じ SHA で同時に更新する。
async function updateTogether(count, script) {
  const { sample, task, sha, folder } = await handed('作業')
  const before = sample.load(`${folder}/progress.md`)
  const made = await Promise.all(Array.from({ length: count }, (_, i) => sample.run(['update', '--task', task, '--sha', sha,
    '--status', '進行中', '--done', `結果 ${i}`, '--next', '次', '--owner', `AI-${i}`, '--apply'], { script })))
  return { sample, folder, before, made, won: made.filter(result => result.ok) }
}

test('V100-12 決めたことを、更新のたびに足せる。前の版でも、そのまま続けられる', async () => {
  const sample = project()
  const { task, sha, folder } = await sample.start('作業')
  const file = `${folder}/progress.md`
  const before = sample.load(file)
  const change = (read, ...more) => ['update', '--task', task, '--sha', read, '--status', '進行中', '--done', '調べた', '--next', '直す', ...more]
  const { changes } = await sample.pass(change(sha, '--decision', '公開の API は変えない'))
  assert.equal(sample.load(file), before, 'プレビューでは書かない')
  const first = await sample.pass(change(sha, '--decision', '公開の API は変えない', '--apply'))
  assert.equal(sample.load(file).replace(/^- 更新日時.*$/gm, ''), (before + '\n' + changes).replace(/^- 更新日時.*$/gm, ''))
  assert.match(changes, new RegExp(`^- 決定・制約${wide}公開の API は変えない$`, 'm'))
  // 省けば、行を足さない。最初の「決定・制約」の行と、前に足した行は残る。
  const second = await sample.pass(change(first.sha, '--apply'))
  const rows = text => text.split('\n').filter(line => line.startsWith('- 決定・制約'))
  assert.deepEqual(rows(sample.load(file)), [...rows(before), `- 決定・制約${wide}公開の API は変えない`])
  const former = await callFormer(sample.root, change(second.sha, '--apply'))
  assert.ok(former.ok, former.error)
  assert.equal(rows((await sample.pass(['resume', '--task', task])).contents).length, 2)
  await sample.refuse('SECRET_FOUND', change(former.sha, '--decision', `鍵は ${'ghp_' + 'a1B2'.repeat(9)}`, '--apply'))
})

test('V100-12 同時の更新は 1 つだけが成功し、残りは競合になって、どの内容も失われない', async () => {
  for (const script of [standard, install(slowReplacement(400))]) {
    const { sample, folder, before, made, won } = await updateTogether(12, script)
    assert.equal(won.length, 1)
    const after = sample.load(`${folder}/progress.md`)
    assert.ok(after.startsWith(before))
    assert.equal(after.slice(before.length).match(/## 更新/g).length, 1)
    made.forEach((result, i) => {
      const text = result.ok ? after : sample.load(result.draft)
      assert.ok(text.includes(`- 完了${wide}結果 ${i}\n`))
      if (!result.ok) assert.match(result.reason, /^PROGRESS_(?:LOCKED|CONFLICT)$/)
    })
    // 自分のロックは解かれ、一時ファイルも残らない。
    assert.deepEqual(sample.list(folder), ['progress.md', ...made.filter(({ ok }) => !ok).map(({ draft }) => draft.split('/').at(-1))].sort())
  }
  const { won } = await updateTogether(12, install(slowReplacement(1500), withoutLock))
  assert.ok(won.length > 1, '排他を外しても見分けられないので、試験になっていない')
})

test('V100-12 成功した更新の後にほかの AI が書いても、読み直せば、どちらの追記も残る', async () => {
  const { sample, task, folder } = await handed('作業')
  // 競合したら読み直してやり直す。どの AI も、いつかは書ける。
  const count = 6
  await Promise.all(Array.from({ length: count }, async (_, i) => {
    for (;;) {
      const { sha } = await sample.pass(['resume', '--task', task])
      const { ok, reason } = await sample.run(['update', '--task', task, '--sha', sha, '--status', '進行中', '--done', `結果 ${i}`, '--next', '次', '--apply'])
      if (ok) return
      assert.match(reason, /^PROGRESS_(?:LOCKED|CONFLICT)$/)
    }
  }))
  const contents = sample.load(`${folder}/progress.md`)
  assert.equal(contents.match(/## 更新/g).length, count)
  for (let i = 0; i < count; i++) assert.ok(contents.includes(`- 完了${wide}結果 ${i}\n`))
})

test('V100-12 最初に読んだ内容が --sha と違えば、その後に元へ戻っても、古い内容に追記しない', async () => {
  const { sample, task, sha, folder } = await handed('作業')
  const file = `${folder}/progress.md`
  const contents = sample.load(file)
  sample.put(file, contents + '途中の版\n')
  const { result } = await sample.during(sample.update(task, sha, '--apply'), install(...afterReading), () => sample.put(file, contents))
  assert.deepEqual([result.reason, sample.load(file)], ['PROGRESS_CONFLICT', contents])
})

test('V100-12 確かめた後に本文が変わったら、置き換えない', async () => {
  const { sample, task, sha, folder } = await handed('作業')
  const { result } = await sample.during(sample.update(task, sha, '--apply'), install(beforeDraft), () => sample.put(`${folder}/progress.md`, '利用者が直した\n'))
  assert.deepEqual([result.reason, sample.load(`${folder}/progress.md`)], ['PROGRESS_CONFLICT', '利用者が直した\n'])
  assert.deepEqual(sample.list(folder), ['progress.md', result.draft.split('/').at(-1)])
})

test('V100-12 競合した更新は、.gitignore を変えない', async () => {
  const sample = project({ ignored: false })
  const { task, sha } = await sample.start('作業')
  await sample.pass(sample.update(task, sha, '--apply'))
  const { draft } = await sample.refuse('PROGRESS_CONFLICT', sample.update(task, sha, '--apply', '--gitignore', 'add'))
  assert.equal(existsSync(sample.at('.gitignore')), false)
  assert.match(sample.load(draft), /未除外の扱い\u3000追記した\n$/)
  // 照合してからロックを取るまでの間に、変わった場合も。
  const { sha: current, folder } = await sample.pass(['resume', '--task', task])
  const { result } = await sample.during(sample.update(task, current, '--apply', '--gitignore', 'add'), install(...beforeLock),
    () => sample.put(`${folder}/progress.md`, '利用者が直した\n'))
  assert.deepEqual([result.reason, existsSync(sample.at('.gitignore'))], ['PROGRESS_CONFLICT', false])
})

// 置き換えの途中のファイルは、Linux ではリンク数が 0 に見えることがあり、Windows では開けないことがある。
test('V100-12 置き換えの最中に読んでも、誤って止まらず、途中の内容も見えない', async () => {
  const sample = project()
  sample.put('対象', 'a'.repeat(5000))
  const child = join(home, 'reader.mjs')
  writeFileSync(child, `import { renameSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
const [, , storage, base, role, until] = process.argv
const { read } = (await import(storage)).openStore(base)
const seen = {}
const note = name => { seen[name] = (seen[name] ?? 0) + 1 }
while (Date.now() < Number(until)) {
  if (role === 'read') {
    try { note(/^(?:a{5000}|b{5000})$/.test(read('対象')) ? 'ok' : '途中の内容') } catch (error) { note(error.message) }
    continue
  }
  writeFileSync(join(base, role), role.repeat(5000))
  try { renameSync(join(base, role), join(base, '対象')) } catch (error) { if (!['EPERM', 'EACCES', 'EBUSY'].includes(error.code)) throw error }
}
console.log(JSON.stringify(seen))
`)
  const until = String(Date.now() + 3000)
  const storage = pathToFileURL(join(dirname(standard), 'storage.mjs')).href
  const seen = await Promise.all(['a', 'b', 'read', 'read', 'read', 'read'].map(role => new Promise((done, fail) =>
    execFile(process.execPath, [child, storage, sample.root, role, until], { env: environment, encoding: 'utf8' },
      (error, stdout) => (error ? fail(error) : done(JSON.parse(stdout)))))))
  for (const { ok, ...others } of seen.slice(2)) {
    assert.ok(ok > 10)
    assert.deepEqual(others, {})
  }
})

// 置き換えの直前に、ほかのプロセスが progress.md を、削除の共有を許さずに開く。開いている間、置き換えは失敗する。
test('V100-12 Windows でほかのプロセスが progress.md を掴んでいても、すぐ離せば更新できる', { skip: !windows && 'Windows だけの動作' }, async () => {
  // 掴まれるのを待ってから置き換え、失敗したら、そのことを合図で伝える写し。
  const meet = [['storage.mjs', '      patiently(() => renameSync(draft, path))\n', `      writeFileSync(path + '.ready', '')
      while (!readdirSync(join(path, '..')).includes('progress.md.held')) pause()
      globalThis.failed = () => writeFileSync(path + '.failed', '')
      patiently(() => renameSync(draft, path))\n`], ['storage.mjs', '      if (tries === 10 ||', '      globalThis.failed?.()\n      if (tries === 10 ||']]
  const once = ['storage.mjs', '      if (tries === 10 ||', '      if (tries === 1 ||']
  const attempt = async (release, script) => {
    const { sample, task, sha, folder } = await handed('作業')
    const path = sample.at(`${folder}/progress.md`).replaceAll("'", "''")
    const until = name => `for ($i = 0; $i -lt 6000 -and -not [IO.File]::Exists('${path}.${name}'); $i++) { Start-Sleep -Milliseconds 5 }`
    const hold = `${until('ready')}
      $held = [IO.File]::Open('${path}', 'Open', 'Read', 'Read'); [IO.File]::WriteAllText('${path}.held', '')
      ${release === '失敗したら離す' ? until('failed') : 'Start-Sleep -Milliseconds 4000'}; $held.Dispose()`
    const shell = spawn(join(environment.SystemRoot, 'System32/WindowsPowerShell/v1.0/powershell.exe'),
      ['-NoProfile', '-NonInteractive', '-Command', hold], { windowsHide: true, stdio: 'ignore' })
    const ended = new Promise(done => shell.on('close', done))
    const result = await sample.run(sample.update(task, sha, '--apply'), { script })
    await ended
    return { result, same: digestOf(sample.at(`${folder}/progress.md`)) === sha, failed: sample.list(folder).includes('progress.md.failed'),
      files: sample.list(folder).filter(name => !/\.(?:ready|held|failed)$/.test(name)) }
  }
  const [kept, ...stopped] = await Promise.all([attempt('失敗したら離す', install(...meet)), attempt('掴み続ける', install(...meet)),
    attempt('失敗したら離す', install(...meet, once))])
  assert.deepEqual([kept.result.ok, kept.failed, kept.files, kept.same], [true, true, ['progress.md'], false], kept.result.stdout)
  // 掴まれたままのときと、繰り返さない写しでは、止まって、本文もロックも元のままになる。
  for (const { result, failed, files, same } of stopped) {
    assert.deepEqual([result.ok, result.reason, failed, files, same], [false, 'IO_FAILED', true, ['progress.md'], true], result.stdout)
    assert.match(result.message, /EPERM|EBUSY|EACCES/)
  }
})

// --- 続きの候補 ---------------------------------------------------------------------------------------------

test('V100-12 作業の一覧は、状態・ブランチ・更新時刻を返し、続けられない作業には、再開と同じ理由コードを付ける', async () => {
  const sample = project()
  assert.deepEqual(await sample.pass(['list']).then(({ tasks, total }) => [tasks, total]), [[], 0])
  const head = sample.git('rev-parse', 'HEAD')
  sample.git('switch', '-q', '-c', '横')
  sample.put('README.md', '横の変更\n')
  sample.git('commit', '-qam', '横')
  const aside = sample.git('rev-parse', 'HEAD')
  sample.git('switch', '-q', 'main')
  const row = (state, target = `main / ${head}`) => `- 対象ブランチ／基準コミット${wide}${target}\n- 状態${wide}${state}\n`
  const tasks = {
    '20260101_01_進行中': [row('進行中'), '進行中', 'main'], '20260102_01_省略形のSHA': [row('完了', `main / ${head.slice(0, 8)}`), '完了', 'main'],
    '20260103_01_状態なし': [row('終了'), '未知', 'main'], '20260104_01_別のブランチ': [row('保留', `横 / ${aside}`), '保留', '横', 'BRANCH_MISMATCH'],
    '20260105_01_消えた基準': [row('引き継ぎ待ち', `main / ${aside}`), '引き継ぎ待ち', 'main', 'BASE_MISMATCH'], '20260106_01_無い基準': [row('進行中', `main / ${'0'.repeat(40)}`), '進行中', 'main', 'BASE_MISMATCH'],
    '20260107_01_成果物なし': [row('進行中') + '[a](無い.md)\n', '進行中', 'main', 'ARTIFACT_INVALID'], '20260108_01_読めない': [Buffer.from([0xff]), '未知', null, 'PROGRESS_INVALID'],
    '20260109_01_進捗なし': [null, '未知', null, 'PROGRESS_INVALID'], '20260230_01_暦に無い': [row('進行中'), '未知', null, 'TASK_INVALID']
  }
  const names = Object.keys(tasks)
  for (const [i, [name, [contents]]] of Object.entries(tasks).entries()) {
    mkdirSync(sample.at(`${work}/${name}`), { recursive: true })
    if (contents === null) continue
    sample.put(`${work}/${name}/progress.md`, contents)
    const time = new Date(Date.UTC(2026, 0, 1, i))
    utimesSync(sample.at(`${work}/${name}/progress.md`), time, time)
  }
  // 予約と、作業の名前でないものは、並べない。
  mkdirSync(sample.at(`${work}/20260101_02_.lock`))
  sample.put(`${work}/メモ.txt`, 'x')
  const before = sample.everything()
  const seen = await sample.pass(['list'])
  assert.deepEqual(sample.everything(), before)
  // 更新時刻の新しい順。時刻の無いものは最後。
  const dated = names.filter(name => tasks[name][0] !== null)
  assert.deepEqual(seen.tasks.map(({ task }) => task), [...dated.toReversed(), '20260109_01_進捗なし'])
  assert.equal(seen.total, names.length)
  for (const { task, status, branch, updatedAt, reason } of seen.tasks) {
    assert.deepEqual([status, branch, reason], [tasks[task][1], tasks[task][2], tasks[task][3]], task)
    assert.equal(updatedAt, tasks[task][0] === null ? null : new Date(Date.UTC(2026, 0, 1, names.indexOf(task))).toISOString())
  }
  // 1 つずつ再開したときと、同じ条件であること。
  await each(seen.tasks, async ({ task, reason, status, branch }) => {
    const one = await sample.run(['resume', '--task', task])
    assert.deepEqual([one.reason, one.ok], [reason, !reason], task)
    if (one.ok) assert.deepEqual([one.status, one.branch], [status, branch])
  })
  sample.git('switch', '-q', '--detach')
  await sample.refuse('DETACHED_HEAD', ['list'])
})

test('V100-12 作業の一覧は、リンクになった作業フォルダを読まない。多ければ、新しい 100 件と全ての件数を返す', async () => {
  const sample = project()
  const target = `- 対象ブランチ／基準コミット${wide}main / ${sample.git('rev-parse', 'HEAD')}\n`
  const outside = join(home, '外の作業')
  mkdirSync(outside)
  writeFileSync(join(outside, 'progress.md'), `${target}- 状態${wide}完了\n外にある文\n`)
  mkdirSync(sample.at(work), { recursive: true })
  linkFolder(outside, sample.at(`${work}/20260101_01_リンク`))
  const [linked] = (await sample.pass(['list'])).tasks
  assert.deepEqual(linked, { task: '20260101_01_リンク', status: '未知', branch: null, updatedAt: null, reason: 'LINKED_PATH' })
  for (let day = 1; day <= 11; day++) for (let i = 1; i <= 10; i++) sample.put(`${work}/202602${String(day).padStart(2, '0')}_${String(i).padStart(2, '0')}_作業/progress.md`, target)
  const { tasks, total } = await sample.pass(['list'])
  assert.deepEqual([tasks.length, total, tasks.every(({ reason }) => !reason)], [100, 111, true])
})

// --- 第三者が用意した進捗と設定 -----------------------------------------------------------------------------

test('V100-12 読めない進捗、別のブランチ、祖先でない基準、範囲外へのリンクでは止まる', async () => {
  const sample = project()
  const head = sample.git('rev-parse', 'HEAD')
  const target = `- 対象ブランチ／基準コミット${wide}main / ${head}\n`
  sample.git('switch', '-q', '-c', '横')
  sample.put('README.md', '横の変更\n')
  sample.git('commit', '-qam', '横')
  const aside = sample.git('rev-parse', 'HEAD')
  const blob = sample.git('rev-parse', 'HEAD:README.md')
  sample.git('switch', '-q', 'main')
  sample.git('tag', '-am', '注釈つき', 'v1')
  const tag = sample.git('rev-parse', 'v1')
  const cases = [
    ['PROGRESS_INVALID', Buffer.from([...Buffer.from(target), 0xff, 0xfe])], ['PROGRESS_INVALID', '# 見出しだけ\n'], ['PROGRESS_INVALID', target + target],
    ['PROGRESS_INVALID', `- 対象ブランチ／基準コミット${wide}main\n`], ['PROGRESS_INVALID', `${target}[閉じていない](a\n`],
    ['BRANCH_MISMATCH', target.replace('main', '横')],
    ['BASE_MISMATCH', target.replace(head, aside)], ['BASE_MISMATCH', target.replace(head, '0'.repeat(40))], ['BASE_MISMATCH', target.replace(head, blob)], ['BASE_MISMATCH', target.replace(head, tag)],
    ...['../../../../README.md', '/etc/passwd', 'C:/Windows/win.ini', '%2e%2e/x', 'a/../../x', '無い.md', 'a%00b', '%zz', 'https://example.invalid/x', 'con', '']
      .map(path => ['ARTIFACT_INVALID', `${target}[成果](${path})\n`]),
    ['FILE_TOO_LARGE', target + 'x'.repeat(1024 * 1024)]
  ]
  const place = i => [`20260101_${String(i + 1).padStart(2, '0')}_見本`, `${work}/20260101_${String(i + 1).padStart(2, '0')}_見本`]
  await each(cases, async ([reason, contents], i) => {
    const [task, folder] = place(i)
    const file = `${folder}/progress.md`
    sample.put(file, contents)
    const before = readFileSync(sample.at(file))
    for (const args of [['resume', '--task', task], sample.update(task, '0'.repeat(64), '--apply')]) await sample.refuse(reason, args)
    assert.deepEqual([readFileSync(sample.at(file)), sample.list(folder)], [before, ['progress.md']])
  })
  const [task, folder] = place(cases.length)
  const file = `${folder}/progress.md`
  // 説明が、第三者の書いた長い文で埋まらない。
  sample.put(file, `${target}[成果](${'x'.repeat(100_000)})\n`)
  assert.ok((await sample.run(['resume', '--task', task])).message.length < 2100)
  // 省略形の SHA、前の形の行、実在する成果物、文書の中の位置へのリンクは受け付ける。
  sample.put(`${folder}/結果 (1) #2.md`, 'x')
  sample.put(`${folder}/証跡/a.txt`, 'x')
  sample.put(file, `# 旧\r\n対象${wide}main / 基準コミット ${head.slice(0, 10)}\r\n[a](${encodeURIComponent('結果 (1) #2.md')}) [b](証跡/) [c](#旧) [d](証跡/a.txt#L1)\r\n`)
  const read = await sample.pass(['resume', '--task', task])
  assert.deepEqual([read.base, read.artifacts, read.status], [head, ['結果 (1) #2.md', '証跡/', '証跡/a.txt'], '未知'])
  rmSync(sample.at(file))
  await sample.refuse('PROGRESS_INVALID', ['resume', '--task', task])
})

test('V100-12 成果物は、作業フォルダの中に実在するファイルだけを、相対リンクで残す', async () => {
  const { sample, task, sha, folder } = await handed('作業')
  const name = '証跡/結果 (初稿) #20%25.md'
  sample.put(`${folder}/${name}`, 'x')
  sample.put(`${folder}/外へ.md`, 'x')
  const add = path => [...sample.update(task, sha, '--apply'), `--artifact=${path}`]
  await each(['証跡', '無い.md', '../../../../README.md', '/etc/passwd', 'C:/Windows/win.ini', './外へ.md', '証跡\\結果.md', '証跡//x', 'a\nb'],
    path => sample.refuse('ARTIFACT_INVALID', add(path)))
  assert.deepEqual(sample.list(folder), ['progress.md', '外へ.md', '証跡'].sort())
  const updated = await sample.pass(add(name))
  assert.ok(sample.load(`${folder}/progress.md`).endsWith('- 成果物　[成果](%E8%A8%BC%E8%B7%A1/%E7%B5%90%E6%9E%9C%20%28%E5%88%9D%E7%A8%BF%29%20%2320%2525.md)\n'))
  const read = await sample.pass(['resume', '--task', task])
  assert.deepEqual([read.sha, read.artifacts], [updated.sha, [name]])
})

test('V100-12 再開では、状態・HEAD・未除外の状態と答えの記録を返す。担当の行は無くてよい', async () => {
  const sample = project({ ignored: false })
  const { task, sha, base } = await sample.start('作業')
  sample.put('README.md', '進んだ\n')
  sample.git('commit', '-qam', '進んだ')
  const head = sample.git('rev-parse', 'HEAD')
  const before = sample.everything()
  const read = await sample.pass(['resume', '--task', task])
  assert.deepEqual(sample.everything(), before)
  assert.deepEqual([read.sha, read.status, read.branch, read.base, read.head, read.ignored, read.gitignoreAnswer], [sha, '進行中', 'main', base, head, false, null])
  assert.notEqual(base, head)
  // 答えは更新のときにも渡せる。記録があれば、次の再開で尋ねなくてよい。
  const skipped = await sample.pass(sample.update(task, sha, '--apply', '--gitignore', 'skip'))
  assert.deepEqual([skipped.ignored, skipped.gitignoreAnswer, existsSync(sample.at('.gitignore'))], [false, 'skip', false])
  const again = await sample.pass(['resume', '--task', task])
  assert.deepEqual([again.ignored, again.gitignoreAnswer], [false, 'skip'])
  assert.ok(again.contents.endsWith(`- 未除外の扱い${wide}追記しない\n`))
  const added = await sample.pass(sample.update(task, again.sha, '--apply', '--gitignore', 'add'))
  assert.deepEqual([added.ignored, added.gitignoreAnswer, sample.load('.gitignore')], [true, 'add', rule + '\n'])
  // 答えの無い更新は、前の記録を残す。確認できない場面（フック、CI）でも、足さずに続く。
  const plain = await sample.pass(sample.update(task, added.sha, '--apply'))
  assert.deepEqual([plain.gitignoreAnswer, (await sample.pass(['resume', '--task', task])).gitignoreAnswer], ['add', 'add'])
})

// 状態は、コードフェンスの外の最後の状態行。整理の処理（今配っているもの）と、同じ結論になること。
test('V100-12 読めない状態を、完了とはみなさない。整理の処理と同じ行を読む', async () => {
  const sample = project()
  const head = sample.git('rev-parse', 'HEAD')
  const row = (value, gap = wide) => `- 状態${gap}${value}\n`
  const cases = [
    [row('完了'), '完了'], [row('完了', ' '), '完了'], [row('完了', '\t'), '完了'], [`- 状態${wide}完了${wide}\r\n`, '完了'], [row('進行中') + row('完了'), '完了'],
    [row('完了') + row('進行中'), '進行中'], [row('保留'), '保留'], [row('引き継ぎ待ち'), '引き継ぎ待ち'],
    ['', '未知'], [row('終了'), '未知'], [row('完了（仮）'), '未知'], [row('完了') + row('終了'), '未知'], ['- 状態完了\n', '未知'], ['- 状態：完了\n', '未知'],
    [row('完了') + `- 状態の説明\n`, '未知'], [' ' + row('完了'), '未知'], ['* 状態　完了\n', '未知'],
    [row('進行中') + '```\n' + row('完了') + '```\n', '進行中'], [row('進行中') + '~~~~ md\n' + row('完了') + '~~~\n' + row('完了') + '~~~~\n', '進行中'],
    [row('進行中') + '```\n``` まだ中\n' + row('完了') + '```\n', '進行中'],
    ['```\n' + row('進行中') + '```\n' + row('完了'), '完了'], [row('完了') + '```\n閉じていない\n', '未知'], [row('完了') + '    ```\n', '完了']
  ]
  const task = i => `20260101_${String(i + 1).padStart(2, '0')}_見本`
  await each(cases, async ([rows, status], i) => {
    const file = `${work}/${task(i)}/progress.md`
    sample.put(file, `- 対象ブランチ／基準コミット${wide}main / ${head}\n${rows}`)
    assert.equal((await sample.pass(['resume', '--task', task(i)])).status, status, JSON.stringify(rows))
    const old = new Date(Date.now() - 86_400_000)
    utimesSync(sample.at(file), old, old)
  })
  const { candidates } = JSON.parse(execFileSync(process.execPath, [cleanup, '--root', sample.root, '--days', '0'], { env: environment, encoding: 'utf8' }))
  assert.deepEqual(candidates.sort(), cases.flatMap(([, status], i) => (status === '完了' ? [task(i)] : [])))
  // 閉じていないコードフェンスの中に足すと、状態が読めなくなるので、更新しない。
  sample.put(`${work}/${task(0)}/progress.md`, `- 対象ブランチ／基準コミット${wide}main / ${head}\n${row('進行中')}\`\`\`\n`)
  const { sha } = await sample.pass(['resume', '--task', task(0)])
  await sample.refuse('PROGRESS_INVALID', sample.update(task(0), sha, '--apply'))
})

test('V100-12 進捗と設定に書かれた見えない文字は、値を変えずに \\u の表記で出す', async () => {
  const sample = project()
  const { task, folder } = await sample.start('作業')
  const hidden = 'a\u202eb\u200bc\u0085d\u2028e\u{e0041}f\u3164g'
  writeFileSync(sample.at(`${folder}/progress.md`), sample.load(`${folder}/progress.md`) + hidden + '\n')
  const read = await sample.pass(['resume', '--task', task]) // 生のまま出ていないことは、呼び出しのたびに確かめている
  assert.ok(read.contents.endsWith(hidden + '\n'))
  assert.ok(read.stdout.includes('a\\u202eb\\u200bc\\u0085d\\u2028e\\udb40\\udc41f\\u3164g'))
  sample.put(settings, stored(hidden))
  assert.equal((await sample.pass(['settings', 'get', ...place])).value.text, hidden)
})

test('V100-12 第三者が用意した設定は、読むときの書式の検査で落ちる', async () => {
  const broken = ['', 'null', '[]', '"x"', '1', '{', '{}', '{"formatVersion":"1"}', '{"formatVersion":0}', '{"formatVersion":-1}', '{"formatVersion":1.5}',
    '{"formatVersion":null}', '{"formatVersion":1}x', '{"formatVersion":1,"id":12345678901234567890}', '{"formatVersion":1,"id":1e999}',
    '{"__proto__":{"formatVersion":1}}', Buffer.from([...Buffer.from('{"formatVersion":1,"a":"'), 0xff, ...Buffer.from('"}')])]
  const sample = project()
  await each(broken, async (contents, i) => {
    sample.put(`.agent/.local/plugins/convert-doc/${i}.json`, contents)
    await sample.refuse('SETTINGS_INVALID', ['settings', 'get', '--plugin', 'convert-doc', '--file', `${i}.json`])
  })
  sample.put(settings, stored('x'.repeat(1024 * 1024)))
  await sample.refuse('FILE_TOO_LARGE', ['settings', 'get', ...place])
  rmSync(sample.at(settings))
  mkdirSync(sample.at(settings))
  await sample.refuse('PATH_BLOCKED', ['settings', 'get', ...place])
})
