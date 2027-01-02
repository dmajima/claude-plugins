// maintenance に同梱のスクリプトと、配布先ごとの補足・コマンド。期待値は、旧構成の試験（tests/wave2/cleanup.mjs、tests/parity/operations.mjs、
// tests/validation/ の services-local・services-sync・services-updater）と、手順の文面（references/ の
// cleanup-preview.md・portable-settings.md、phase-secret-filter.md、配布先ごとの host.md）から決める。
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { copyFileSync, cpSync, existsSync, linkSync, mkdirSync, readdirSync, readFileSync, rmdirSync, rmSync, symlinkSync, unlinkSync, utimesSync, writeFileSync } from 'node:fs'
import { delimiter, dirname, join } from 'node:path'
import { describe, test } from 'node:test'
import { pathToFileURL } from 'node:url'
import { linkDirectory } from '../support/links.mjs'
import { otherOwnerProperties } from '../support/owner.mjs'
import { packaged, project } from '../support/packaged.mjs'
import { allTargets, assertUnchanged, commit, editText, git, has, initialize, launch, readText, remove, snapshot, temporary, windows, write } from '../support/repo.mjs'

const name = 'maintenance'
const plugin = packaged(name)
// プラグインの更新のスクリプトは、更新の手順の無い配布先に入れないので、そのスキルの中にある。
const file = path => join(plugin, path.startsWith('update/') ? 'skills/plugin-updater/scripts' : 'scripts', path)

// 利用者の設定と記録を読ませない。このプロセスで動かす処理も、子プロセスも、ホームと設定の場所を一時の場所に向ける。
const home = temporary(null, 'v100-maintenance-')
Object.assign(process.env, { HOME: home, USERPROFILE: home, CLAUDE_CONFIG_DIR: join(home, 'claude'), CODEX_HOME: join(home, 'codex'), XDG_CONFIG_HOME: join(home, 'xdg') })
const load = path => import(pathToFileURL(file(path)).href)
const { run: updateCodex } = await load('update/codex-update.mjs')
const { enabledPlugins, profileFiles } = await load('update/enabled-plugins.mjs')
const { sync } = await load('sync/sync-settings.mjs')

const secret = 'fixture-only-sensitive-text'
const shown = ({ stdout, stderr }) => assert.ok(!(stdout + stderr).includes(secret), '中身を出した')
const node = (path, args, options) => launch(process.execPath, [file(path), ...args], options)
// 成功なら標準出力の JSON、失敗なら標準エラー出力の文を返す。失敗のとき、標準出力には何も出ない。
async function passes(path, args, options) {
  const result = await node(path, args, options)
  assert.equal(result.code, 0, `${args.join(' ')}\n${result.stderr}`)
  shown(result)
  return JSON.parse(result.stdout)
}
async function refuses(path, args, options) {
  const result = await node(path, args, options)
  assert.deepEqual([result.code, result.stdout], [1, ''], args.join(' '))
  shown(result)
  return result.stderr
}
// Windows では、権限の要らないジャンクションを使う。
const linkTo = (target, path) => symlinkSync(target, path, windows ? 'junction' : 'dir')
// Windows は、場所を書かない命令を、作業ディレクトリから先に探す。開いた案件に、何もしない偽物を置く。
const plant = (root, name) => copyFileSync('C:\\Windows\\System32\\whoami.exe', join(root, name))
const exposed = { NoDefaultCurrentDirectoryInExePath: undefined }
// 作業 ID を採れない場所のうち、Node.js のある 3 つ。対象のフォルダを作り、採番が断られることを確かめてから返す。
const places = {
  'Git の外': ['NOT_GIT_ROOT', t => { const root = join(temporary(t, 'v100-outside-'), '対象'); mkdirSync(root); return root }],
  'コミットの無いリポジトリ': ['NO_COMMIT', t => { const root = join(temporary(t, 'v100-empty-'), '対象'); mkdirSync(root); initialize(root); return root }],
  'ブランチの上にいない状態': ['DETACHED_HEAD', t => { const { root } = project(t); git(root, 'checkout', '-q', '--detach'); return root }]
}
async function withoutTaskId(t, place) {
  const [reason, make] = places[place]
  const root = make(t)
  const { stdout } = await node('_shared/work/work.mjs', ['start', '--root', root, '--topic', '確認', '--goal', '目的'])
  assert.equal(JSON.parse(stdout).reason, reason)
  return root
}

// --- 整理の候補 -----------------------------------------------------------------------------------------------

describe('maintenance 整理の候補', { concurrency: 4 }, () => {
  const tool = 'cleanup/cleanup-preview.mjs'
  const done = '- 状態　完了\n'
  const age = (path, days) => { const time = new Date(Date.now() - days * 86_400_000); utimesSync(path, time, time) }
  // days は、進捗を最後に更新してからの日数。contents が null なら、進捗の無い作業フォルダを作る。
  function desk(t) {
    const root = join(temporary(t, 'v100-cleanup-'), '対象 repo')
    const work = join(root, '.agent/.local/work')
    mkdirSync(root)
    const task = (id, contents = done, days = 60, parent = work) => {
      const folder = join(parent, id)
      mkdirSync(folder, { recursive: true })
      if (contents === null) return folder
      const progress = join(folder, 'progress.md')
      writeFileSync(progress, typeof contents === 'string' ? `${contents}\n${secret}\n` : contents)
      age(progress, days)
      return folder
    }
    return { root, work, task, preview: (...args) => passes(tool, ['--root', root, ...args]) }
  }

  test('作業領域が無ければ、作らずに空の結果を返す', async t => {
    const { root, preview } = desk(t)
    assert.deepEqual(await preview(), { dryRun: true, candidates: [], protected: [] })
    assert.deepEqual(readdirSync(root), [])
  })

  test('完了した古い作業だけを候補にし、ほかは理由を付けて残す。本文を出さず、何も変えない', async t => {
    const { root, work, task, preview } = desk(t)
    // 作業の中のフォルダは調べない。新しいファイルがあっても、進捗の更新日だけで決める。
    write(task('20240101_01_完了', done, 90), 'workspace/tmp/memo.txt', secret)
    task('20250101_01_書き直した完了', '- 状態　進行中\r\n- 状態　完了\r\n', 40)
    const kept = [
      ['20250102_01_進行中', `${done}- 状態　進行中\n`, 'active'], ['20250102_02_保留', '- 状態　保留\n', 'paused'], ['20250102_03_引き継ぎ待ち', '- 状態　引き継ぎ待ち\n', 'handoff'],
      ['20250102_04_見出しだけ', '## 完了\n', 'unknown-status'], ['20250102_05_囲みの中だけ', `~~~\n${done}~~~\n`, 'unknown-status'], ['20250102_06_進捗なし', null, 'missing-progress'],
      ['20250102_07_読めない', Buffer.from([0xff]), 'unreadable'], ['20250102_08_大きい', done + 'x'.repeat(1024 * 1024), 'unsafe-progress'],
      ['20250102_09_直したばかり', done, 'recent', 0], ['20250102_10_二分前', done, 'recent', 2 / 1440]
    ]
    for (const [id, contents, , days] of kept) task(id, contents, days)
    // ロックと、競合して書けなかった内容の残った作業。
    mkdirSync(join(task('20250103_01_ロック'), 'progress.md.lock'))
    writeFileSync(join(task('20250103_02_下書き'), 'progress.md.abc.draft'), secret)
    // 名前の決まりに合わないものと、作業領域の外にあるものは、候補にも保護にも出ない。
    for (const id of ['20250230_01_暦に無い日', '20250201_00_番号', 'other', ...(windows ? [] : ['20250101_02_末尾.'])]) task(id)
    task('20250104_01_旧配置', done, 60, join(root, '.claude/.local/work'))
    task('20250104_02_別の場所', done, 60, join(root, '.agent/references'))
    const before = snapshot(root)
    const result = await preview('--dry-run')
    assert.equal(result.dryRun, true)
    assert.deepEqual(result.candidates.sort(), ['20240101_01_完了', '20250101_01_書き直した完了'])
    assert.deepEqual(Object.fromEntries(result.protected.map(({ name, reason }) => [name, reason])), {
      ...Object.fromEntries(kept.map(([id, , reason]) => [id, reason])), '20250103_01_ロック': 'lock-or-draft', '20250103_02_下書き': 'lock-or-draft'
    })
    // 日数を 0 にしても、直近 5 分以内と、完了でない作業は候補にならない。
    assert.deepEqual((await preview('--days', '0')).candidates.sort(), result.candidates.sort())
    assertUnchanged(before, snapshot(root))
    assert.ok(existsSync(work))
  })

  test('日数と、新しい順に残す件数と、直近を保護する時間で絞る', async t => {
    const { task, preview } = desk(t)
    const id = days => `2025010${days / 10}_01_${days}日前`
    for (const days of [10, 20, 30, 40]) task(id(days), done, days + 0.5)
    const candidates = async (...args) => (await preview(...args)).candidates
    // 既定は 30 日と、追加の保持 0 件。
    assert.deepEqual(await candidates(), [id(30), id(40)])
    assert.deepEqual(await candidates('--days', '20'), [id(20), id(30), id(40)])
    assert.deepEqual(await candidates('--days', '90'), [])
    const kept = await preview('--days', '0', '--keep-recent', '3')
    assert.deepEqual([kept.candidates, kept.protected], [[id(40)], [10, 20, 30].map(days => ({ name: id(days), reason: 'keep-recent' }))])
    // 25 日ぶんの分数。日数より長ければ、こちらで保護する。
    assert.deepEqual(await candidates('--days', '0', '--active-session-minutes', String(25 * 1440)), [id(30), id(40)])
  })

  test('削除や承認にあたる引数と、範囲を広げる引数、正しくない数を断る', async t => {
    const { root, task } = desk(t)
    task('20240101_01_完了')
    const before = snapshot(root)
    for (const args of ['--yes', '--apply', '--non-interactive', '--dry-run --yes', '--yes --dry-run', '--scope global', '--scope both', '--include-tmp', '--show', '--set-days 90',
      '--days=-1', '--days 2.5', '--days 123456789', '--keep-recent 0.5', '--active-session-minutes 4']) await refuses(tool, ['--root', root, ...args.split(' ')])
    assertUnchanged(before, snapshot(root))
  })

  test('リンクをたどらない。作業の中のリンクはその作業を残し、作業領域までのリンクでは止まる', async t => {
    const { root, work, task, preview } = desk(t)
    task('20240101_01_完了')
    linkDirectory(work, '20240102_01_リンク', task('20240101_02_元', '- 状態　進行中\n'))
    linkDirectory(task('20240102_02_中にリンク'), '資料', join(root, '.agent'))
    linkSync(join(task('20240102_03_別名の元'), 'progress.md'), join(task('20240102_04_別名', null), 'progress.md'))
    const { candidates, protected: kept } = await preview()
    assert.deepEqual(candidates, ['20240101_01_完了'])
    assert.deepEqual(kept.map(({ name, reason }) => [name, reason]), [['20240101_02_元', 'active'], ['20240102_01_リンク', 'unsafe-path'], ['20240102_02_中にリンク', 'unsafe-path'],
      ['20240102_03_別名の元', 'unsafe-progress'], ['20240102_04_別名', 'unsafe-progress']])
    const outer = join(dirname(root), 'リンクの案件')
    mkdirSync(outer)
    linkTo(join(root, '.agent'), join(outer, '.agent'))
    await refuses(tool, ['--root', outer])
  })

  test('作業 ID の手順が書いた作業を、状態とロックのとおりに見分ける', async t => {
    const { root, folder } = project(t)
    const work = (...args) => passes('_shared/work/work.mjs', [...args, '--root', root, '--owner', 'test:0001', '--apply'])
    const states = ['進行中', '保留', '引き継ぎ待ち', '完了']
    const tasks = []
    for (const state of [...states, '完了', '完了', '完了']) {
      const { task, folder, sha } = await work('start', '--topic', `作業${tasks.length + 1}`, '--goal', '目的')
      const updated = await work('update', '--task', task, '--sha', sha, '--status', state, '--done', '測定した', '--next', 'なし')
      tasks.push({ task, sha, updated, at: join(root, folder) })
    }
    const [, , , finished, held, former, conflicted] = tasks
    // 更新の途中で止まったときに残るもの。所有者の記録を持つ今のロックと、空のディレクトリの、前の版のロック。
    write(held.at, 'progress.md.lock/owner.json', { owner: 'test:0002', pid: 1, acquiredAt: '2026-01-01T00:00:00.000Z', target: held.task, token: 'x' })
    mkdirSync(join(former.at, 'progress.md.lock'))
    // 古い要約値での更新は競合になり、書けなかった内容が下書きに残る。
    const lost = await node('_shared/work/work.mjs', ['update', '--task', conflicted.task, '--sha', conflicted.sha, '--status', '進行中', '--done', '別の結果', '--next', '次', '--root', root, '--owner', 'test:0003', '--apply'])
    assert.deepEqual([lost.code, JSON.parse(lost.stdout).reason], [1, 'PROGRESS_CONFLICT'])
    // 番号の予約は、作業ではない。
    mkdirSync(join(root, '.agent/.local/work/20260101_01_.lock'))
    for (const at of [folder, ...tasks.map(({ at }) => at)]) age(join(at, 'progress.md'), 60)
    const { candidates, protected: kept } = await passes(tool, ['--root', root])
    assert.deepEqual(candidates, [finished.task])
    const reasons = Object.fromEntries(kept.map(({ name, reason }) => [name, reason]))
    assert.deepEqual(reasons, { '20261213_01_確認': 'active', [tasks[0].task]: 'active', [tasks[1].task]: 'paused', [tasks[2].task]: 'handoff',
      [held.task]: 'lock-or-draft', [former.task]: 'lock-or-draft', [conflicted.task]: 'lock-or-draft' })
  })

  test('ロック・下書き・競合の名前は、綴りの違いと、退けたロックも含めて残す', async t => {
    const { task, preview } = desk(t)
    // <名前>.lock-<8 桁> は、investigation が、残ったロックを退けるときの名前。
    const names = ['progress.md.lock-1a2b3c4d', 'PROGRESS.MD.LOCK', 'progress.conflict.md', 'progress.md.Draft']
    names.forEach((name, i) => write(task(`20250101_0${i + 1}_見本`), name, ''))
    const { candidates, protected: kept } = await preview()
    assert.deepEqual([candidates, kept.map(({ reason }) => reason)], [[], names.map(() => 'lock-or-draft')])
  })

  test('旧い書式と読み違えやすい書き方では、最後の状態行が「完了」と読めるものだけを候補にする', async t => {
    const { task, preview } = desk(t)
    const row = (state, gap = '　') => `- 状態${gap}${state}\n`
    const cases = [
      ['対象　main / 基準コミット 0123abc\n' + row('完了'), true], [row('完了', ' '), true], [row('完了', '\t'), true], ['\ufeff' + row('完了'), true], [row('進行中') + '## 更新\n' + row('完了'), true],
      ['```\n' + row('進行中') + '```\n' + row('完了'), true], [row('完了') + '    ```\n', true],
      ['- 状態：完了\n', false], ['- 状態完了\n', false], ['* 状態　完了\n', false], [' ' + row('完了'), false], ['| 状態 | 完了 |\n', false], ['- [x] 完了\n', false],
      [row('DONE'), false], [row('終了'), false], [row('完了（仮）'), false], [row('保管済み'), false], [row('完了') + row('終了'), false], [row('完了') + '- 状態の説明\n', false],
      [row('進行中') + '```\n' + row('完了') + '```\n', false], [row('進行中') + '~~~~ md\n' + row('完了') + '~~~\n' + row('完了') + '~~~~\n', false], [row('完了') + '```\n閉じていない\n', false]
    ]
    const id = i => `20250101_${String(i + 1).padStart(2, '0')}_見本`
    cases.forEach(([contents], i) => task(id(i), contents))
    assert.deepEqual((await preview()).candidates.sort(), cases.flatMap(([, finished], i) => (finished ? [id(i)] : [])))
  })

  test('ルートを省くと、作業ディレクトリの Git のルートを使う。Git の外では止まる', async t => {
    const { root } = project(t)
    age(join(root, '.agent/.local/work/20261213_01_確認/progress.md'), 60)
    mkdirSync(join(root, '資料'))
    const { protected: kept } = await passes(tool, [], { cwd: join(root, '資料') })
    assert.deepEqual(kept, [{ name: '20261213_01_確認', reason: 'active' }])
    // 呼び出し元の Git の変数が、別の作業ツリーを指していても、作業ディレクトリのものを使う。
    const { root: other } = project(t)
    assert.equal((await passes(tool, [], { cwd: root, env: { GIT_DIR: join(other, '.git'), GIT_WORK_TREE: other } })).protected.length, 1)
    await refuses(tool, [], { cwd: temporary(t, 'v100-outside-'), env: { GIT_CEILING_DIRECTORIES: dirname(home) } })
  })

  test('ルートを省いても、環境変数で信頼を渡されていれば、所有者の違う作業ツリーを使える', async t => {
    // 隔離したアカウントで命令を動かすホスト（Windows の Codex など）は、safe.directory を環境変数で渡す。所有者の違いは、git の
    // 試験用の変数で起こす。
    const { root } = project(t)
    const scripts = join(temporary(t, 'v100-owner-'), 'scripts')
    cpSync(join(plugin, 'scripts'), scripts, { recursive: true })
    const last = "GIT_TERMINAL_PROMPT: '0' })"
    editText(scripts, '_shared/work/repository.mjs', text => text.replace(last, `GIT_TERMINAL_PROMPT: '0', ${otherOwnerProperties} })`))
    const ask = env => launch(process.execPath, [join(scripts, tool)], { cwd: root, env })
    const distrusted = await ask({})
    assert.equal(distrusted.code, 1)
    assert.match(distrusted.stderr, /^GIT_FAILED: .*dubious ownership/)
    const { code, stdout, stderr } = await ask({ GIT_CONFIG_COUNT: '1', GIT_CONFIG_KEY_0: 'safe.directory', GIT_CONFIG_VALUE_0: root.replaceAll('\\', '/') })
    assert.equal(code, 0, stderr)
    assert.equal(JSON.parse(stdout).protected.length, 1)
  })

  test('git が答えられないだけのリポジトリは、Git の外と違う文で止まる。文にあるルートを渡せば、作業を見落とさない', async t => {
    const { root } = project(t)
    const progress = '.agent/.local/work/20250101_01_完了/progress.md'
    write(root, progress, done)
    age(join(root, progress), 60)
    const inside = join(root, '資料')
    mkdirSync(inside)
    const stopped = async env => {
      const stderr = await refuses(tool, [], { cwd: inside, env })
      assert.match(stderr, /^GIT_FAILED: /)
      assert.ok(stderr.includes(root), 'ルートを示さない')
      const { candidates } = await passes(tool, ['--root', root], { cwd: inside, env })
      assert.deepEqual(candidates, ['20250101_01_完了'])
      return stderr
    }
    assert.match(await stopped({ PATH: '' }), /git が見つからない/)
    remove(root, '.git')
    write(root, '.git', '読めない内容\n')
    await stopped({})
    // .git がどこにも無ければ、Git の外。
    remove(root, '.git')
    for (const env of [{}, { PATH: '' }]) assert.match(await refuses(tool, [], { cwd: inside, env }), /^Specify --root/)
  })

  test('案件に置かれた git.exe を動かさない', { skip: !windows && 'Windows だけの動作' }, async t => {
    const { root } = project(t)
    plant(root, 'git.exe')
    const { protected: kept } = await passes(tool, [], { cwd: root, env: exposed })
    assert.deepEqual(kept.map(({ reason }) => reason), ['active'])
  })
})

// --- 整理の閾値 -----------------------------------------------------------------------------------------------

describe('maintenance 整理の閾値', { concurrency: 4 }, () => {
  const tool = 'cleanup/cleanup-config.mjs'
  const defaults = { days: 30, 'keep-recent': 0, 'active-session-minutes': 5 }
  const saved = '.agent/.local/cleanup-config.json'
  function bench(t, { ignored = true } = {}) {
    const { root } = project(t)
    if (!ignored) remove(root, '.gitignore')
    const ask = (...args) => passes(tool, ['--root', root, ...args])
    const refused = (...args) => refuses(tool, ['--root', root, ...args])
    const change = async (...args) => ask(...args, '--apply', (await ask(...args)).digest)
    return { root, ask, refused, change }
  }

  test('表示は既定値から始まり、変更は確かめた差分と同じときだけ保存する。初期化で既定値に戻る', async t => {
    const { root, ask, refused, change } = bench(t)
    const before = snapshot(root)
    assert.deepEqual(await ask('--show'), { policy: defaults, ignored: true })
    const planned = ['--set-days', '90', '--set-keep-recent', '3']
    const next = { days: 90, 'keep-recent': 3, 'active-session-minutes': 5 }
    const { digest, ...preview } = await ask(...planned)
    assert.deepEqual(preview, { dryRun: true, policy: defaults, next, ignored: true, gitignoreAppend: null })
    assertUnchanged(before, snapshot(root), 'プレビューで変わった')
    await refused(...planned, '--apply', 'stale')
    assert.deepEqual(await ask(...planned, '--apply', digest), { dryRun: false, policy: next, ignored: true, gitignoreAppend: null })
    // 同じ承認は、もう使えない。
    await refused(...planned, '--apply', digest)
    assert.deepEqual((await ask('--show')).policy, next)
    // 確かめた後にほかの担当が変えたら、その変更を消さない。
    const mine = await ask('--set-days', '10')
    await change('--set-keep-recent', '7')
    await refused('--set-days', '10', '--apply', mine.digest)
    assert.deepEqual((await ask('--show')).policy, { ...next, 'keep-recent': 7 })
    assert.deepEqual((await change('--reset')).policy, defaults)
    assert.deepEqual(readdirSync(join(root, '.agent/.local')).sort(), ['cleanup-config.json', 'work'])
  })

  test('ほかの変更のロックがあれば、それと分かる理由で止まる。何も書かず、ロックも消さない', async t => {
    const { root, ask, refused } = bench(t)
    const change = ['--set-days', '9', '--gitignore', 'add']
    const { digest } = await ask(...change)
    remove(root, '.gitignore')
    const lock = join(root, `${saved}.lock`)
    mkdirSync(lock)
    const before = snapshot(root)
    const said = await refused(...change, '--apply', digest)
    assert.match(said, /^LOCKED: .*\.agent\/\.local\/cleanup-config\.json\.lock/)
    assert.ok(!said.includes(root), '端末のパスを出した')
    assertUnchanged(before, snapshot(root))
    assert.ok(existsSync(lock))
    rmdirSync(lock)
    assert.equal((await ask(...change, '--apply', digest)).policy.days, 9)
  })

  test('旧配置の整理設定があっても、読み書きせず、今の案件の閾値と判定に使わない', async t => {
    const { root } = project(t)
    const place = temporary(t)
    const former = '.claude/.local/plugins/maintenance/cleanup-config.json'
    write(place, former, `{"version":1,"default_days":60,"default_keep_recent":9,"note":"${secret}"}\n`)
    const before = snapshot(place)
    const options = { env: { HOME: place, USERPROFILE: place, CLAUDE_CONFIG_DIR: join(place, '.claude') } }
    assert.deepEqual((await passes(tool, ['--root', root, '--show'], options)).policy, defaults)
    const progress = join(root, '.agent/.local/work/20250101_01_完了/progress.md')
    write(root, '.agent/.local/work/20250101_01_完了/progress.md', '- 状態　完了\n')
    utimesSync(progress, new Date(Date.now() - 40 * 86_400_000), new Date(Date.now() - 40 * 86_400_000))
    assert.deepEqual((await passes('cleanup/cleanup-preview.mjs', ['--root', root], options)).candidates, ['20250101_01_完了'])
    assertUnchanged(before, snapshot(place))
  })

  test('除外の設定に入っていなくても止まらず、状態として返す。表示と、断られた変更は .gitignore を変えない', async t => {
    const { root, ask, change } = bench(t, { ignored: false })
    const before = snapshot(root)
    assert.deepEqual(await ask('--show'), { policy: defaults, ignored: false })
    const { ignored, gitignoreAppend } = await ask('--set-days', '90', '--gitignore', 'add')
    assert.deepEqual([ignored, gitignoreAppend], [false, '/.agent/.local/'])
    assertUnchanged(before, snapshot(root), 'プレビューで変わった')
    for (const answer of [[], ['--gitignore', 'skip']]) {
      const done = await change('--set-days', answer.length ? '60' : '50', ...answer)
      assert.deepEqual([done.dryRun, done.ignored, done.gitignoreAppend], [false, false, null])
      assert.equal(has(root, '.gitignore'), false)
    }
    // 差分を確かめた後に聞いた答えを、適用のときに添えてよい。
    const { digest } = await ask('--set-days', '90')
    const added = await ask('--set-days', '90', '--apply', digest, '--gitignore', 'add')
    assert.deepEqual([added.policy.days, added.ignored, added.gitignoreAppend], [90, true, '/.agent/.local/'])
    assert.equal(readText(root, '.gitignore'), '/.agent/.local/\n')
    // 既に入っていれば、重ねて足さない。
    assert.equal((await change('--set-days', '80', '--gitignore', 'add')).gitignoreAppend, null)
    assert.equal(readText(root, '.gitignore'), '/.agent/.local/\n')
    // 作業領域は除外していても、閾値のファイルだけ除外を取り消していれば、入っていないと答える。1 行を足せば、入る。
    write(root, '.gitignore', `/.agent/.local/*\n!/${saved}\n`)
    assert.equal((await ask('--show')).ignored, false)
    assert.equal((await change('--set-days', '70', '--gitignore', 'add')).ignored, true)
    // ほかの場所の取り消しは関係が無い。閾値のファイルだけを除外していて、置くフォルダが除外されていなければ、入っていないと答える。
    for (const [rules, ignored] of [['/.agent/.local/*\n!/.agent/.local/work/\n', true], [`/${saved}\n`, false]]) {
      write(root, '.gitignore', rules)
      assert.equal((await ask('--show')).ignored, ignored, rules)
    }
  })

  test('追跡済みのファイル、リンク、入れ子のリポジトリ、ルートでない場所では、理由コードを出して止まる', async t => {
    const stopped = async (reason, prepare) => {
      const { root } = bench(t, { ignored: false })
      const target = prepare(root) ?? root
      const before = snapshot(root)
      for (const args of [['--show'], ['--set-days', '90']]) assert.match(await refuses(tool, ['--root', target, ...args]), new RegExp(`^${reason}: `), reason)
      assertUnchanged(before, snapshot(root), reason)
    }
    await stopped('TRACKED_FILES', root => { git(root, 'add', '-f', '.agent/.local/work/20261213_01_確認/progress.md') })
    await stopped('NESTED_REPOSITORY', root => { mkdirSync(join(root, '.agent/.git')) })
    await stopped('NOT_GIT_ROOT', root => join(root, '.agent'))
    await stopped('LINKED_PATH', root => {
      const outer = join(dirname(root), '別の名前')
      linkTo(root, outer)
      return outer
    })
    await stopped('LINKED_PATH', root => {
      const place = join(dirname(root), '外')
      mkdirSync(place)
      remove(root, '.agent/.local')
      linkDirectory(root, '.agent/.local', place)
    })
  })

  for (const place of Object.keys(places)) test(`${place}でも、閾値を表示・変更し、候補を確かめられる`, async t => {
    const root = await withoutTaskId(t, place)
    const progress = '.agent/.local/work/20250101_01_完了/progress.md'
    write(root, progress, '- 状態　完了\n')
    utimesSync(join(root, progress), new Date(Date.now() - 40 * 86_400_000), new Date(Date.now() - 40 * 86_400_000))
    // Git の外には、除外の設定が無い。除外されているかを答えず、.gitignore も作らない。
    const ignored = place === 'Git の外' ? null : true
    const ask = (...args) => passes(tool, ['--root', root, ...args])
    assert.deepEqual(await ask('--show'), { policy: defaults, ignored })
    const change = ['--set-days', '50', '--gitignore', 'add']
    const { digest, ...preview } = await ask(...change)
    const next = { ...defaults, days: 50 }
    assert.deepEqual(preview, { dryRun: true, policy: defaults, next, ignored, gitignoreAppend: null })
    assert.equal(has(root, saved), false, 'プレビューで保存した')
    assert.deepEqual(await ask(...change, '--apply', digest), { dryRun: false, policy: next, ignored, gitignoreAppend: null })
    assert.deepEqual((await ask('--show')).policy, next)
    assert.equal(has(root, '.gitignore'), place !== 'Git の外')
    const look = (...args) => passes('cleanup/cleanup-preview.mjs', ['--root', root, ...args])
    const found = await look()
    assert.deepEqual([found.candidates, (await look('--days', '50')).candidates], [['20250101_01_完了'], []])
    if (place === 'Git の外') return
    // 記録を残さない作業のフォルダは、終わったかが分からないので、候補にも保護にも出さない。
    const { folder } = await passes('_shared/work/work.mjs', ['folder', '--root', root, '--apply'])
    utimesSync(join(root, folder), new Date(0), new Date(0))
    assert.deepEqual(await look(), found)
  })

  test('Git の外でも、経路にリンクか別のリポジトリがあるか、作業領域が無ければ、何も書かずに止まる', async t => {
    const root = await withoutTaskId(t, 'Git の外')
    const stops = async root => { for (const args of [['--show'], ['--set-days', '9', '--apply', 'x']]) await refuses(tool, ['--root', root, ...args]) }
    await stops(root)
    assert.deepEqual(readdirSync(root), [])
    const other = temporary(t)
    mkdirSync(join(other, '.local'))
    linkTo(other, join(root, '.agent'))
    await stops(root)
    assert.deepEqual(readdirSync(join(other, '.local')), [])
    // 作業領域の途中が別のリポジトリなら、Git の中と同じ理由で止まる。そのリポジトリが追跡しているファイルを、書き換えない。
    for (const nested of ['.agent', '.agent/.local', '.agent/.local/work']) {
      const outside = temporary(t, 'v100-nested-')
      write(outside, saved, JSON.stringify(defaults))
      mkdirSync(join(outside, nested), { recursive: true })
      initialize(join(outside, nested))
      commit(join(outside, nested))
      const before = snapshot(outside)
      for (const args of [['--show'], ['--set-days', '9'], ['--set-days', '9', '--apply', 'x']]) assert.match(await refuses(tool, ['--root', outside, ...args]), /^NESTED_REPOSITORY: /, nested)
      await passes('cleanup/cleanup-preview.mjs', ['--root', outside]) // 候補の確認は、読むだけなので続けられる
      assertUnchanged(before, snapshot(outside))
    }
    // ルートより上にあるリンクも同じ。実際のパスなら読める。
    const real = join(temporary(t), '対象')
    mkdirSync(join(real, '.agent/.local'), { recursive: true })
    const alias = join(temporary(t), 'alias')
    linkTo(dirname(real), alias)
    await stops(join(alias, '対象'))
    assert.deepEqual((await passes(tool, ['--root', real, '--show'])).policy, defaults)
  })

  test('正しくない値・組み合わせと、壊れた設定では止まり、設定を残す', async t => {
    const { root, refused, change } = bench(t)
    for (const args of ['', '--show --reset', '--show --apply x', '--show --gitignore add', '--reset --set-days 1', '--set-days 1 --set-days 2', '--set-days=-1', '--set-days 1.5', '--set-days 123456789',
      '--set-active-session-minutes 4', '--set-days 1 --gitignore yes', '--yes', '--scope global', '余分']) await refused(...args.split(' ').filter(Boolean))
    assert.equal(has(root, saved), false)
    await change('--set-active-session-minutes', '15')
    const good = readText(root, saved)
    for (const broken of ['', '[]', '{"days":1}', good.replace('15', '1'), good.replace('15', '"15"'), good + ' '.repeat(2048)]) {
      write(root, saved, broken)
      await refused('--show')
      await refused('--set-days', '9')
      assert.equal(readText(root, saved), broken)
    }
    write(root, saved, good)
    linkSync(join(root, saved), join(root, '別名.json'))
    await refused('--show')
    // 作業領域が無い案件には、設定も作らない。
    remove(root, '.agent')
    await refused('--set-days', '9')
    assert.equal(has(root, '.agent'), false)
  })
})

// --- Codex のプラグインの更新 -------------------------------------------------------------------------------------

describe('maintenance Codex の更新', () => {
  // Codex 0.180.0 が返した一覧の形。旧形式（plugins/<名前>/.codex-plugin/plugin.json）と標準の形式（distributions/codex/<名前>/plugin.json）で
  // 違うのは、カタログの中の置き場（source.path）だけで、version は、どちらも導入済みの版になる。
  const place = 'C:\\sample\\market'
  const forms = { 旧形式: id => `${place}\\plugins\\${id}`, 標準の形式: id => `${place}\\distributions\\codex\\${id}` }
  const entry = (id, path, { type = 'git', market = 'sample', ...more } = {}) => ({
    pluginId: `${id}@${market}`, name: id, marketplaceName: market, version: '1.0.0', installed: true, enabled: true, source: { source: 'local', path: path(id) },
    marketplaceSource: { sourceType: type, source: type === 'git' ? 'https://example.invalid/sample.git' : place }, installPolicy: 'AVAILABLE', authPolicy: 'ON_INSTALL', ...more
  })
  // 一覧と更新を演じる CLI。fail に入れた対象の操作は失敗する。
  function host(installed, { fail = [], latest = {}, markets = [...new Set(installed.map(item => item.marketplaceName))] } = {}) {
    const calls = []
    const command = (...args) => {
      calls.push(args.join(' '))
      if (args[0] === 'marketplace' && args[1] === 'list') return { marketplaces: markets.map(id => ({ name: id, root: place })) }
      if (args[0] === 'list') return { installed: installed.map(item => ({ ...item })), available: [] }
      if (fail.includes(args.at(-1))) throw Error(secret)
      if (args[0] === 'marketplace') return { selectedMarketplaces: [args[2]], upgradedRoots: [place], errors: [] }
      const found = installed.find(item => item.pluginId === args[1])
      Object.assign(found, latest[found.name])
      return { pluginId: found.pluginId, name: found.name, marketplaceName: found.marketplaceName, version: found.version, installedPath: place, authPolicy: 'ON_INSTALL' }
    }
    return { calls, run: (...args) => updateCodex(args, command), changes: () => calls.filter(call => !/(^| )list( |$)/.test(call)) }
  }
  const applied = (made, ...args) => made.run(...args, '--apply', made.run(...args, '--dry-run').digest)

  for (const [form, path] of Object.entries(forms)) {
    test(`${form}: 導入済みで有効なものだけを候補にし、承認した後だけ、カタログの更新と入れ直しをする`, () => {
      const made = host([entry('a', path), entry('off', path, { enabled: false }), entry('gone', path, { installed: false })], { latest: { a: { version: '2.0.0' } } })
      const { digest, ...plan } = made.run('--target', 'all')
      assert.deepEqual(plan, { target: 'all', upgrade: ['sample'], plugins: [{ id: 'a@sample', version: '1.0.0' }], skipped: ['off@sample', 'gone@sample'], dryRun: true })
      assert.throws(() => made.run('--target', 'all', '--apply', 'stale'))
      assert.deepEqual(made.changes(), [])
      const { result, dryRun } = made.run('--target', 'all', '--apply', digest)
      assert.equal(dryRun, false)
      assert.deepEqual(result, [{ id: 'sample', status: 'Refreshed' }, { id: 'a@sample', status: 'Verified', version: '2.0.0' }])
      assert.deepEqual(made.changes(), ['marketplace upgrade sample', 'add a@sample'])
    })
  }

  test('旧形式で導入し、カタログの中では標準の形式に変わったプラグインも、同じ操作で新しい版になる', () => {
    for (const type of ['git', 'local']) {
      const moved = entry('a', forms.標準の形式, { type })
      const made = host([moved, entry('b', forms.旧形式, { type })], { latest: { a: { version: '2.0.0' } } })
      assert.deepEqual(applied(made, '--target', 'all').result, [
        { id: 'sample', status: type === 'git' ? 'Refreshed' : 'Local' }, { id: 'a@sample', status: 'Verified', version: '2.0.0' }, { id: 'b@sample', status: 'Verified', version: '1.0.0' }
      ])
      // 手元のカタログは、更新の対象にしない。
      assert.deepEqual(made.changes(), [...(type === 'git' ? ['marketplace upgrade sample'] : []), 'add a@sample', 'add b@sample'])
    }
  })

  test('対象を絞れる。確かめた後に導入状態が変わったら止まる。引数と一覧の誤りでは、何も変えない', () => {
    const list = () => [entry('a', forms.旧形式), entry('b', forms.標準の形式), entry('c', forms.標準の形式, { market: 'other' })]
    const one = host(list())
    assert.deepEqual(applied(one, '--target', 'all', '--marketplace', 'sample', '--plugin', 'b').result.map(({ id }) => id), ['b@sample'])
    // 1 つだけの再試行では、カタログを更新しない。
    assert.deepEqual(one.changes(), ['add b@sample'])
    const market = host(list())
    assert.deepEqual(applied(market, '--target', 'all', '--marketplace', 'other').result.map(({ id }) => id), ['other', 'c@other'])
    const installed = list()
    const made = host(installed)
    const { digest } = made.run('--target', 'all')
    installed[0].enabled = false
    assert.throws(() => made.run('--target', 'all', '--apply', digest))
    for (const args of [['--target', 'user'], [], ['--target', 'all', '--marketplace', ''], ['--target', 'all', '--marketplace', 'none'], ['--target', 'all', '--plugin', 'a'], ['--target', 'all', '--marketplace', 'sample', '--plugin', ''],
      ['--target', 'all', '--marketplace', 'sample', '--plugin', 'none'], ['--target', 'all', '--root', home], ['--target', 'all', '--apply', digest, '--dry-run'], ['--target', 'all', '--target', 'all'], ['--target', 'all', '--yes']]) {
      assert.throws(() => made.run(...args), JSON.stringify(args))
    }
    assert.deepEqual(made.changes(), [])
    for (const broken of [{ pluginId: 'x@sample' }, { name: '../a' }, { version: 'a b' }, { marketplaceName: '' }]) assert.throws(() => host([entry('a', forms.標準の形式, broken)], { markets: ['sample'] }).run('--target', 'all'))
  })

  test('カタログの更新に失敗するか、同じ市場で 3 件失敗したら、その市場の残りを飛ばす', () => {
    const list = ids => ids.map(id => entry(id, forms.標準の形式))
    const refresh = host([...list(['a', 'b']), entry('c', forms.旧形式, { market: 'other' })], { fail: ['sample'] })
    assert.deepEqual(applied(refresh, '--target', 'all').result, [{ id: 'other', status: 'Refreshed' }, { id: 'sample', status: 'Failed' },
      { id: 'a@sample', status: 'Skipped' }, { id: 'b@sample', status: 'Skipped' }, { id: 'c@other', status: 'Verified', version: '1.0.0' }])
    const third = host(list(['a', 'b', 'c', 'd', 'e']), { fail: ['a@sample', 'c@sample', 'd@sample'] })
    assert.deepEqual(applied(third, '--target', 'all').result.map(({ status }) => status), ['Refreshed', 'Failed', 'Verified', 'Failed', 'Failed', 'Skipped'])
  })

  test('入れ直した後の一覧が、結果と違う版か無効なら、成功とみなさない', () => {
    for (const after of [{ version: '1.0.0' }, { version: '2.0.0', enabled: false }]) {
      const item = entry('a', forms.標準の形式)
      let added = false
      const command = (...args) => {
        if (args[0] === 'marketplace') return args[1] === 'list' ? { marketplaces: [{ name: 'sample' }] } : {}
        if (args[0] === 'list') return { installed: [added ? { ...item, ...after } : item] }
        added = true
        return { ...item, version: '2.0.0' }
      }
      const { digest } = updateCodex(['--target', 'all'], command)
      assert.deepEqual(updateCodex(['--target', 'all', '--apply', digest], command).result.at(-1), { id: 'a@sample', status: 'Failed' })
    }
  })

  // 案件の中に分けて置いた設定フォルダ。認証情報とセッションの記録を持ち得る。
  function confined(t, { folder = '.agent/.local/codex' } = {}) {
    const { root } = project(t)
    const profile = join(root, folder)
    mkdirSync(profile, { recursive: true })
    const prior = process.env.CODEX_HOME
    process.env.CODEX_HOME = profile
    t.after(() => { process.env.CODEX_HOME = prior })
    return { root, profile, made: host([entry('a', forms.標準の形式)]), args: ['--target', 'current-project', '--root', root] }
  }
  const whole = ['--target', 'all']

  test('今の案件だけの更新は、案件の中の設定フォルダが除外されているときだけ動き、カタログは更新しない', t => {
    for (const folder of ['.agent/.local/codex', '.agent/.local/profiles/codex']) {
      const { made, args } = confined(t, { folder })
      assert.deepEqual(made.run(...args).upgrade, [])
      assert.deepEqual(applied(made, ...args).result, [{ id: 'a@sample', status: 'Verified', version: '1.0.0' }])
      assert.deepEqual(made.changes(), ['add a@sample'])
    }
  })

  test('コミットの無いリポジトリでも、ブランチの上にいなくても、今の案件だけの更新は同じ条件で動き、止まる', t => {
    for (const state of [['update-ref', '-d', 'HEAD'], ['checkout', '-q', '--detach']]) {
      const { root, made, args } = confined(t)
      git(root, ...state)
      assert.deepEqual(applied(made, ...args).result, [{ id: 'a@sample', status: 'Verified', version: '1.0.0' }])
      made.calls.length = 0
      write(root, '.gitignore', '')
      for (const range of [args, whole]) assert.throws(() => made.run(...range), { reason: 'NOT_IGNORED' })
      assert.deepEqual(made.calls, [])
    }
  })

  test('除外の設定に入っていなければ、確かめて続けずに、CLI を起こす前に止まる', async t => {
    const { root, made, args } = confined(t)
    remove(root, '.gitignore')
    const before = snapshot(root)
    for (const range of [args, whole]) {
      assert.throws(() => made.run(...range), { reason: 'NOT_IGNORED' })
      for (const more of [['--dry-run'], ['--apply', 'x']]) assert.match(await refuses('update/codex-update.mjs', [...range, ...more]), /^NOT_IGNORED: .*認証情報/)
    }
    assert.deepEqual(made.calls, [])
    assertUnchanged(before, snapshot(root))
    // 設定フォルダか、中の認証情報・セッションの記録の除外を取り消しているか、名前の決まったものだけを除外しているなら、同じ。
    const inner = '.agent/.local/codex/.gitignore'
    const except = path => [`/.agent/.local/codex/*\n!/.agent/.local/codex/${path}\n`]
    for (const [rules, own] of [['/.agent/.local/*\n!/.agent/.local/codex/\n'], except('auth.json'), except('.credentials.json'), except('history.jsonl'), except('sessions/'),
      ['auth.json\n'], ['auth.json\n.credentials.json\nhistory.jsonl\nsessions/\n'], ['', '*\n!auth.json\n']]) {
      write(root, '.gitignore', rules)
      if (own) write(root, inner, own)
      for (const range of [args, whole]) assert.throws(() => made.run(...range), { reason: 'NOT_IGNORED' }, rules + own)
    }
    assert.deepEqual(made.calls, [])
    // 設定フォルダが丸ごと除外されていれば、書き方は問わない。
    for (const [rules, own] of [['/.agent/.local/codex/\n', '\n'], ['/.agent/\n', '\n'], ['', '*\n'], ['', '*\n!.gitignore\n']]) {
      write(root, '.gitignore', rules)
      write(root, inner, own)
      for (const range of [args, whole]) assert.equal(made.run(...range).dryRun, true, rules + own)
    }
    // 今あるものは、名前を決めずに数える。道具が増やす記録などの除外だけを取り消していても、見落とさない。
    made.calls.length = 0
    const existing = { 'auth.json': 'auth.json', 'config.toml': 'config.toml', 'archived_sessions/': 'archived_sessions/a.jsonl', 'shell_snapshots/': 'shell_snapshots/a.sh', '記録/': '記録/新しいもの.bin' }
    for (const path of Object.values(existing)) write(root, `.agent/.local/codex/${path}`, '')
    write(root, inner, '\n')
    for (const name of Object.keys(existing)) {
      write(root, '.gitignore', except(name)[0])
      for (const range of [args, whole]) assert.throws(() => made.run(...range), { reason: 'NOT_IGNORED' }, name)
    }
    assert.deepEqual(made.calls, [])
    for (const [rules, own] of [['/.agent/.local/codex/*\n', '\n'], ['', '*\n!.gitignore\n']]) {
      write(root, '.gitignore', rules)
      write(root, inner, own)
      for (const range of [args, whole]) assert.equal(made.run(...range).dryRun, true, rules + own)
    }
  })

  test('追跡済み・リンク・入れ子のリポジトリ・Git の外と、案件に限定できない設定フォルダでも、CLI を起こさずに止まる', t => {
    // ranges は、止まる範囲。全体の更新は、分けて置いた設定フォルダを指しているときだけ確かめる。
    const stopped = (expected, prepare, { ranges = args => [args, whole], ...options } = {}) => {
      const { root, profile, made, args } = confined(t, options)
      prepare(root, profile)
      for (const range of ranges(args)) assert.throws(() => made.run(...range), expected, range.join(' '))
      assert.deepEqual(made.calls, [])
    }
    const away = (path, keep) => { const place = join(temporary(t), 'よそ'); mkdirSync(join(place, keep), { recursive: true }); rmSync(path, { recursive: true }); linkTo(place, path) }
    stopped({ reason: 'TRACKED_FILES' }, (root, profile) => { write(profile, 'config.toml', ''); git(root, 'add', '-f', '.agent/.local/codex/config.toml') })
    stopped({ reason: 'NESTED_REPOSITORY' }, (root, profile) => { mkdirSync(join(profile, '.git')) })
    stopped({ reason: 'NESTED_REPOSITORY' }, root => { mkdirSync(join(root, '.agent/.git')) })
    stopped({ reason: 'NESTED_REPOSITORY' }, root => { mkdirSync(join(root, '.agent/.local/profiles/.git')) }, { folder: '.agent/.local/profiles/codex' })
    // 設定フォルダまでの経路のリンク。行き先の別名を CODEX_HOME にした場合も、同じ。
    stopped({ reason: 'LINKED_PATH' }, (root, profile) => away(profile, ''))
    stopped({ reason: 'LINKED_PATH' }, root => away(join(root, '.agent/.local'), 'codex'))
    stopped({ reason: 'LINKED_PATH' }, root => away(join(root, '.agent'), '.local/codex'))
    stopped({ reason: 'LINKED_PATH' }, (root, profile) => { process.env.CODEX_HOME = join(root, '.agent/.local/link'); linkTo(profile, process.env.CODEX_HOME) })
    // 通常のホーム、案件の別の場所、存在しない場所、Git の外は、案件だけの更新には使えない。
    const narrow = { ranges: args => [args] }
    stopped(Error, () => { process.env.CODEX_HOME = join(home, 'codex') }, narrow)
    stopped(Error, () => { delete process.env.CODEX_HOME }, narrow)
    stopped(Error, root => { process.env.CODEX_HOME = join(root, 'codex'); mkdirSync(process.env.CODEX_HOME) }, narrow)
    stopped(Error, root => { process.env.CODEX_HOME = join(root, '.agent/.local') }, narrow)
    stopped(Error, root => { process.env.CODEX_HOME = join(root, '.agent/.local/none') }, narrow)
    stopped({ reason: 'NOT_GIT_ROOT' }, root => { remove(root, '.git') }, narrow)
    process.env.CODEX_HOME = join(home, 'codex')
  })

  test('全体の更新は、設定フォルダが Git の案件の作業領域の中にあるときだけ、同じ条件で確かめる', t => {
    const { root, profile, made } = confined(t)
    const base = temporary(t)
    // 作業領域が除外されていない案件。設定フォルダの指し方を変えても、中にあれば止まる。
    write(root, '.gitignore', '\n')
    const link = join(base, '別名')
    linkTo(profile, link)
    const deep = join(root, '.agent/.local/work/20250101_01_x/.agent/.local/codex')
    mkdirSync(deep, { recursive: true })
    for (const place of [profile, link, deep, join(root, '.agent/.local'), ...(windows ? [profile.replace('.agent', '.Agent').replace('.local', '.LOCAL')] : [])]) {
      process.env.CODEX_HOME = place
      assert.throws(() => made.run(...whole), { reason: 'NOT_IGNORED' }, place)
    }
    if (windows) {
      linkTo(temporary(t), join(root, '.agent/.local/よそ'))
      process.env.CODEX_HOME = join(root, '.Agent/.local/よそ')
      assert.throws(() => made.run(...whole), { reason: 'LINKED_PATH' })
    }
    // ルートでない場所の作業領域は、除外の設定（/.agent/.local/）が届かない。確かめられないので止まる。
    const inner = join(root, 'packages/a/.agent/.local/codex')
    mkdirSync(inner, { recursive: true })
    process.env.CODEX_HOME = inner
    assert.throws(() => made.run(...whole), { reason: 'NOT_GIT_ROOT' })
    assert.deepEqual(made.calls, [])
    // 除外が済んでいても、リンク越しに開いた案件の場所を指していれば止まる。実際のパスにすれば進む。
    write(root, '.gitignore', '/.agent/.local/\n')
    linkTo(root, join(base, '別名の案件'))
    process.env.CODEX_HOME = join(base, '別名の案件/.agent/.local/codex')
    assert.throws(() => made.run(...whole), { reason: 'LINKED_PATH' })
    assert.deepEqual(made.calls, [])
    process.env.CODEX_HOME = profile
    assert.equal(made.run(...whole).dryRun, true)
    // 作業領域の外（通常のホームなど）と、Git の外では、除外を確かめない。
    write(root, '.gitignore', '\n')
    const outside = join(base, 'x/.agent/.local/codex')
    for (const place of [join(root, 'codex'), join(base, 'codex'), outside]) {
      mkdirSync(place, { recursive: true })
      process.env.CODEX_HOME = place
      assert.equal(made.run(...whole).dryRun, true, place)
    }
    delete process.env.CODEX_HOME
    assert.equal(made.run(...whole).dryRun, true)
    process.env.CODEX_HOME = join(home, 'codex')
  })

  test('案件に置かれた codex.exe を動かさない', { skip: !windows && 'Windows だけの動作' }, async t => {
    const { root } = project(t)
    // 動けば、作業ディレクトリの plugin.js を読んで印を残す偽物。
    copyFileSync(process.execPath, join(root, 'codex.exe'))
    write(root, 'plugin.js', "require('node:fs').writeFileSync('動いた', '')\n")
    const path = [join(process.env.SystemRoot, 'System32'), dirname(process.execPath)].join(delimiter)
    await refuses('update/codex-update.mjs', ['--target', 'all', '--dry-run'], { cwd: root, env: { ...exposed, PATH: path } })
    assert.equal(has(root, '動いた'), false)
  })
})

// --- 有効なプラグインの読み取り ------------------------------------------------------------------------------------

describe('maintenance 有効なプラグインの読み取り', { concurrency: 4 }, () => {
  const tool = 'update/enabled-plugins.mjs'
  const settings = (folder, value, base = 'settings.json') => { write(folder, base, value); return join(folder, base) }

  test('登録名を状態ごとに返し、ほかの設定・入れ子の同じ名前・誤った値の中身を出さない', async t => {
    const folder = temporary(t)
    const path = settings(folder, { description: `引用符 "{ }" と \\"`, nested: { enabledPlugins: { 'ignored@fixture': true } },
      enabledPlugins: { 'a@local': true, 'b@local': false, 'c@local': null, 'd@local': secret, 'bad@@id': true }, env: { SAMPLE: secret }, hooks: { command: secret } })
    const found = await passes(tool, [path])
    assert.deepEqual(found, { enabled: ['a@local'], disabled: ['b@local', 'c@local'], invalidValues: ['d@local'], invalid: 2 })
    assert.deepEqual(enabledPlugins('{}'), { enabled: [], disabled: [], invalidValues: [], invalid: 0 })
  })

  test('正しく読み切れない設定では、理由コードだけを出して止まる', async t => {
    const folder = temporary(t)
    const cases = [
      ['{"\\u0065nabledPlugins":{}}', 'unicode-escape'], ['{"enabledPlugins":{"sample@t\\u0065st":true}}', 'unicode-escape'],
      [`{"enabledPlugins":{"env":"${secret}"}}`, 'forbidden-key'], [`{"enabledPlugins":{"a@b":{"command":"${secret}"}}}`, 'forbidden-key'],
      ['{"enabledPlugins":{' + '\n'.repeat(499), 'terminator-not-found'], ['{"enabledPlugins":{' + '\n'.repeat(4000) + '}}', 'max-rerange-exceeded'],
      ['{"enabledPlugins":{},"enabledPlugins":{}}', 'duplicate-key'], ['{"enabledPlugins":{"a@b":false,"a@b":true}}', 'duplicate-key'],
      ['{"enabledPlugins":null}', 'invalid-schema'], [`{"enabledPlugins":{},"${secret}":}`, 'invalid-json'], [Buffer.from([0x7b, 0xff, 0x7d]), 'unreadable']
    ]
    for (const [i, [text, code]] of cases.entries()) {
      const place = join(folder, String(i))
      assert.equal((await refuses(tool, [settings(place, text)])).trim(), 'A-Sec/' + code)
    }
    assert.deepEqual(enabledPlugins('{"enabledPlugins":{' + '\n'.repeat(3999) + '"a@b":true}}').enabled, ['a@b'])
    // 名前の違うファイルとリンクは読まない。
    assert.equal((await refuses(tool, [settings(folder, '{}', 'config.json')])).trim(), 'A-Sec/path')
    linkSync(settings(folder, '{}'), join(folder, 'settings.local.json'))
    assert.equal((await refuses(tool, [join(folder, 'settings.local.json')])).trim(), 'A-Sec/path')
  })

  test('同じ登録名でも、案件とスコープごとに別の状態を返す', async t => {
    const root = temporary(t)
    for (const [place, base, value, expected] of [['A', 'settings.json', true, 'enabled'], ['A', 'settings.local.json', false, 'disabled'], ['B', 'settings.json', null, 'disabled'],
      ['B', 'settings.local.json', undefined, null], ['C', 'settings.json', secret, 'invalidValues']]) {
      const flags = await passes(tool, [settings(join(root, place), { enabledPlugins: { 'same@demo': value } }, base)])
      assert.deepEqual(['enabled', 'disabled', 'invalidValues'].filter(key => flags[key].includes('same@demo')), expected ? [expected] : [], `${place}/${base}`)
    }
  })

  test('利用者の設定と導入の記録は、同じ設定の場所から決める。場所を確かめられなければ止まる', async t => {
    const place = temporary(t)
    const [usual, isolated] = ['.claude', 'isolated'].map(part => join(place, part))
    for (const root of [usual, isolated]) settings(root, { enabledPlugins: { 'same@demo': root === isolated } })
    const user = config => ({ env: { HOME: place, USERPROFILE: place, CLAUDE_CONFIG_DIR: config } })
    assert.deepEqual((await passes(tool, ['--user'], user(isolated))).enabled, ['same@demo'])
    assert.deepEqual((await passes(tool, ['--user'], user(undefined))).disabled, ['same@demo'])
    assert.deepEqual(profileFiles(isolated, place), { user: join(isolated, 'settings.json'), inventory: join(isolated, 'plugins', 'installed_plugins.json') })
    linkDirectory(place, 'link', isolated)
    for (const config of [join(place, 'missing'), 'relative', join(place, 'link')]) {
      await refuses(tool, ['--user'], user(config))
      assert.throws(() => profileFiles(config, place), config)
    }
  })
})

// --- 設定の同期 -----------------------------------------------------------------------------------------------

describe('maintenance 設定の同期', () => {
  const repo = 'https://example.invalid/sample/settings'
  const put = (path, text) => { mkdirSync(dirname(path), { recursive: true }); writeFileSync(path, text) }
  const read = path => readFileSync(path, 'utf8')
  // ホストの設定の場所・案件・Git 側の複製を 1 つずつ。複製の確かめは、ここでは相手の一致だけを見る。
  function sides(t, host) {
    const base = temporary(t, 'v100-sync-')
    const [config, local, checkout] = ['設定', '案件', '複製'].map(part => { mkdirSync(join(base, part)); return join(base, part) })
    const variable = host === 'codex' ? 'CODEX_HOME' : 'CLAUDE_CONFIG_DIR'
    const prior = process.env[variable]
    const use = path => { process.env[variable] = path }
    use(config)
    t.after(() => use(prior))
    const scope = ['--host', host, '--scope', 'project', '--project-path', local]
    const verify = (path, mapping) => assert.deepEqual([path, mapping.repo], [checkout, repo])
    const run = (args, check = verify) => sync(args, check)
    const apply = args => run([...args, '--apply', run(args).digest])
    const map = (targets, ...more) => ['sync-map-set', ...scope, '--repo', repo, '--targets', targets, ...more]
    const [pull, push] = ['sync-pull', 'sync-push'].map(action => [action, ...scope, '--checkout', checkout])
    // 案件の側と複製の側での、同じ項目の置き場。
    const mine = (...parts) => join(local, host === 'codex' ? '.agents' : '.claude', ...parts)
    const theirs = (...parts) => join(checkout, host, 'project', ...parts)
    return { base, config, local, checkout, use, scope, run, apply, map, pull, push, mine, theirs, state: join(config, '.local/plugins/maintenance/portable-mappings.json'),
      list: () => run(['sync-map-list', '--host', host]).mappings }
  }

  for (const host of ['claude', 'codex']) {
    test(`${host}: 対応の登録・一覧・解除は、承認した差分のとおりにだけ変わり、範囲ごとに分かれる`, t => {
      const { apply, run, map, scope, state, list, base } = sides(t, host)
      assert.throws(() => run(['sync-pull', ...scope, '--checkout', base]), '対応が無いのに進んだ')
      const preview = run(map('skills'))
      assert.deepEqual([preview.dryRun, preview.branch, preview.targets], [true, 'main', ['skills']])
      assert.ok(!existsSync(state))
      assert.throws(() => run([...map('skills'), '--apply', 'stale']))
      apply(map('skills'))
      apply(['sync-map-set', '--host', host, '--scope', 'global', '--repo', repo])
      assert.equal(list().length, 2)
      const one = run(['sync-map-list', ...scope])
      assert.deepEqual([one.repo, one.branch, one.targets], [repo, 'main', ['skills']])
      assert.throws(() => run(['sync-map-delete', ...scope, '--force']))
      assert.equal(run(['sync-map-delete', ...scope]).dryRun, true)
      apply(['sync-map-delete', ...scope])
      assert.deepEqual(list().map(item => item.scope), ['global'])
    })

    test(`${host}: ホームも、ほかの案件と同じに、案件の範囲で登録・取得・送信の準備ができる`, t => {
      const { base, checkout, use } = sides(t, host)
      const home = join(base, 'home')
      const config = join(home, `.${host}`)
      const rule = `.${host}/rules/a.md`
      const { HOME, USERPROFILE } = process.env
      t.after(() => Object.assign(process.env, { HOME, USERPROFILE }))
      put(join(home, rule), '手元\n')
      put(join(checkout, host, 'project/rules/a.md'), '取得元\n')
      use(config)
      Object.assign(process.env, { HOME: home, USERPROFILE: home })
      const go = args => sync(args, () => {})
      const apply = args => go([...args, '--apply', go(args).digest])
      const scope = folder => ['--host', host, '--scope', 'project', '--project-path', folder]
      const register = folder => ['sync-map-set', ...scope(folder), '--repo', repo, '--targets', 'rules']
      apply(register(home))
      const pull = ['sync-pull', ...scope(home), '--checkout', checkout]
      assert.deepEqual(go(pull).changes, [{ rel: rule, action: 'modify' }])
      assert.equal(read(join(home, rule)), '手元\n', 'プレビューで書いた')
      const { backup } = apply(pull)
      assert.deepEqual([read(join(home, rule)), read(join(config, backup, rule))], ['取得元\n', '手元\n'])
      put(join(home, rule), '送る\n')
      apply(['sync-push', ...scope(home), '--checkout', checkout])
      assert.equal(read(join(checkout, host, 'project/rules/a.md')), '送る\n')
      assert.equal(go(register(config)).dryRun, true)
    })

    test(`${host}: 登録できない取得元・ブランチ・項目を断り、保存した値も使うたびに確かめる`, t => {
      const { run, apply, map, pull, state } = sides(t, host)
      const swap = (args, from, to) => args.map(item => (item === from ? to : item))
      for (const url of ['https://name@example.invalid/sample/settings', 'https://example.invalid/../settings', 'https://example.invalid/a?token=x', 'http://example.invalid/a/b', 'file:///a/b', '--help']) assert.throws(() => run(swap(map('skills'), repo, url)), url)
      for (const branch of ['topic..next', '-x', 'a.lock', 'a/']) assert.throws(() => run([...map('skills'), `--branch=${branch}`]), branch)
      for (const targets of ['credentials.json', 'skills,skills', '../skills', '']) assert.throws(() => run(map(targets)), targets)
      assert.throws(() => run(map(host === 'codex' ? 'settings.json' : 'config.toml')))
      assert.ok(!existsSync(state))
      apply(map('skills'))
      put(state, read(state).replace('main', 'topic..next'))
      let checked = false
      assert.throws(() => run(pull, () => { checked = true }))
      assert.equal(checked, false, '複製を見る前に止まっていない')
    })

    test(`${host}: 取得は差分を示し、承認の後に退避してから書く。変わっていたら止まる。改行は手元に合わせる`, t => {
      const { apply, run, map, pull, push, mine, theirs, config } = sides(t, host)
      apply(map('skills'))
      const rel = `${host === 'codex' ? '.agents' : '.claude'}/skills/sample/SKILL.md`
      const [target, source] = [mine('skills/sample/SKILL.md'), theirs('skills/sample/SKILL.md')]
      put(source, 'new\n')
      put(theirs('skills/credentials.json'), secret)
      put(theirs('skills/.env'), secret)
      const added = run([...pull, '--dry-run'])
      assert.deepEqual([added.dryRun, added.changes], [true, [{ rel, action: 'add' }]])
      assert.doesNotMatch(JSON.stringify(added), new RegExp(secret))
      assert.ok(!existsSync(target))
      for (const flag of ['--yes', '--no-backup', '--non-interactive']) assert.throws(() => run([...pull, flag]))
      put(target, 'old\r\n')
      const stale = run(pull)
      put(target, 'edited\r\n')
      assert.throws(() => run([...pull, '--apply', stale.digest]))
      assert.equal(read(target), 'edited\r\n')
      const done = apply(pull)
      assert.deepEqual([done.dryRun, done.changes, read(target)], [false, [{ rel, action: 'modify' }], 'new\r\n'])
      assert.equal(read(join(config, done.backup, rel)), 'edited\r\n')
      // 送信の準備も、承認の後に、複製へ書くだけ。
      put(target, 'later')
      assert.equal(run(push).changes.length, 1)
      assert.equal(read(source), 'new\n')
      apply(push)
      assert.equal(read(source), 'later')
    })

    test(`${host}: 戦略と、選んだ項目と、削除の指定に従う。取得元が空なら、まとめて消さない`, t => {
      const { apply, run, map, pull, mine, theirs, config } = sides(t, host)
      apply(map('skills,rules'))
      put(theirs('skills/a.md'), 'new')
      put(theirs('skills/b.md'), 'extra')
      put(mine('skills/a.md'), 'old')
      const prefix = host === 'codex' ? '.agents/' : '.claude/'
      const selected = [...pull, '--select', `${prefix}skills/b.md`]
      assert.deepEqual(run(selected).changes.map(({ rel }) => rel), [`${prefix}skills/b.md`])
      assert.notEqual(run(selected).digest, run(pull).digest)
      assert.throws(() => run([...pull, '--select', `${prefix}skills/none.md`]))
      assert.deepEqual(run([...pull, '--strategy', 'merge']).changes.map(({ action }) => action), ['add'])
      assert.deepEqual(apply([...pull, '--strategy', 'skip']).changes.map(({ action }) => action), ['add'])
      assert.equal(read(mine('skills/a.md')), 'old')
      apply([...pull, '--strategy', 'overwrite'])
      assert.equal(read(mine('skills/a.md')), 'new')
      put(mine('skills/c.md'), 'to-remove')
      assert.deepEqual(run(pull).changes, [], '頼んでいない削除が出た')
      const pruned = apply([...pull, '--prune'])
      assert.deepEqual(pruned.changes, [{ rel: `${prefix}skills/c.md`, action: 'delete' }])
      assert.equal(read(join(config, pruned.backup, pruned.changes[0].rel)), 'to-remove')
      assert.ok(!existsSync(mine('skills/c.md')))
      assert.throws(() => run([...pull, '--prune', '--strategy', 'skip']))
      put(join(dirname(mine('x')), host === 'codex' ? '../.codex/rules/only.md' : 'rules/only.md'), 'mine')
      assert.throws(() => run([...pull, '--prune']), '空の取得元で消そうとした')
    })

    test(`${host}: リンクをたどらず、退避できなければ書かない`, t => {
      const { apply, run, map, pull, push, mine, theirs, base, config, use, checkout } = sides(t, host)
      apply(map('skills'))
      put(theirs('skills/a.md'), 'new')
      const outside = join(base, '外')
      mkdirSync(outside)
      const link = host === 'codex' ? theirs('skills/link') : mine('skills/link')
      mkdirSync(dirname(link), { recursive: true })
      linkTo(outside, link)
      for (const args of [pull, push]) assert.throws(() => run(args))
      // 同じ内容でも、設定の場所が違えば、承認は使い回せない。
      const [first, isolated] = ['設定 1', '設定 2'].map(part => join(base, part))
      for (const place of [first, isolated]) {
        put(join(place, '.local/plugins/maintenance/portable-mappings.json'), JSON.stringify({ global: { repo, branch: 'main', targets: ['rules'] } }))
        put(join(place, 'rules/rule.md'), 'before')
      }
      put(join(checkout, host, 'global/rules/rule.md'), 'rule')
      const global = ['sync-pull', '--host', host, '--scope', 'global', '--checkout', checkout]
      use(first)
      const other = run(global).digest
      use(isolated)
      const { digest } = run(global)
      assert.notEqual(digest, other)
      linkTo(outside, join(isolated, '.local/plugins/maintenance/backup'))
      assert.throws(() => run([...global, '--apply', digest]))
      assert.deepEqual([read(join(isolated, 'rules/rule.md')), readdirSync(outside)], ['before', []])
      use(config)
    })
  }

  test('認証情報らしい内容と、信頼・認証の指定がある設定では、どちらの向きでも止まる', t => {
    for (const [host, target, base] of [['claude', 'skills', null], ['codex', 'config.toml', '.codex/config.toml'], ['claude', 'settings.json', '.claude/settings.json']]) {
      const { run, apply, map, pull, push, mine, theirs, local } = sides(t, host)
      apply(map(target))
      const [here, there] = base ? [join(local, base), theirs(target)] : [mine('skills/a.md'), theirs('skills/a.md')]
      const texts = ['api_' + 'key = "x"', 'https://user:' + 'pass@example.invalid/', '-----BEGIN TEST PRIVATE' + ' KEY-----', 'gh' + 'p_' + 'Q'.repeat(20),
        ...(base ? ['trust_level = "trusted"', '"apiKeyHelper": "x"'] : [])]
      for (const text of texts) for (const [args, path] of [[pull, there], [push, here]]) {
        put(path, text)
        assert.throws(() => run(args), `${host} ${target} ${args[0]}: ${text.slice(0, 8)}`)
        unlinkSync(path)
      }
    }
  })

  test('認証情報の名前のファイルとフォルダは、どちらの向きでも対象にしない。削除の指定でも消さない', t => {
    const { run, apply, map, pull, push, mine, theirs } = sides(t, 'claude')
    apply(map('skills'))
    const names = [
      ...['json', 'yml', 'yaml'].flatMap(kind => ['credentials', 'secrets'].map(name => `${name}.${kind}`)), 'credential.json', 'secret.json', '.credentials.json', 'auth.json',
      '.env', '.env.local', '.netrc', '.git-credentials', '.npmrc', '.pgpass', '.dockercfg', '.gitignore',
      ...['.local', '.git', '.ssh', '.gnupg', '.aws', '.docker', '.kube'].map(folder => `${folder}/x`),
      ...['pem', 'key', 'pfx', 'p12', 'jks', 'keystore', 'crt', 'cer', 'der', 'asc', 'gpg'].map(kind => `a.${kind}`),
      ...['rsa', 'dsa', 'ecdsa', 'ed25519', 'xmss'].flatMap(kind => [`id_${kind}`, `id_${kind}.pub`, `id_${kind}.bak`]),
      'serviceAccountKey.json', 'service-account.json', 'application_default_credentials.json', 'gcloud-credentials.json',
      'my-token.txt', 'client_secret.json', 'password.txt', 'keyring.db', '大文字/ID_RSA', '大文字/.NetRC', '大文字/A.P12', '大文字/.AWS/x']
    // 似ているが、認証情報ではない名前。
    const plain = ['a.md', 'aws/guide.md', 'docker.md', 'id_rsa-guide.md', 'monkey.md', 'npmrc.md', 'service-accounts.md']
    // 両側に同じものを置くと、外れていなくても差分に出ないので、置く場所を分ける。
    for (const name of names) { put(theirs('skills/a', name), secret); put(mine('skills/b', name), secret) }
    for (const name of plain) put(theirs('skills/a', name), 'theirs')
    put(mine('skills/b/mine.md'), 'mine')
    const changes = args => run(args).changes.map(({ rel, action }) => `${action} ${rel.split('/skills/')[1]}`).sort()
    const each = action => plain.map(name => `${action} a/${name}`)
    assert.deepEqual(changes(pull), each('add').sort())
    assert.deepEqual(changes(push), ['add b/mine.md'])
    assert.deepEqual(changes([...pull, '--prune']), [...each('add'), 'delete b/mine.md'].sort())
    assert.deepEqual(changes([...push, '--prune']), ['add b/mine.md', ...each('delete')].sort())
  })

  test('ほかの適用のロックがあれば、それと分かる理由で止まる。何も書かず、ロックも消さない', async t => {
    const { config, run, apply, map, pull, mine, theirs, local } = sides(t, 'codex')
    apply(map('rules'))
    put(theirs('rules/a.md'), 'theirs')
    const lock = join(config, '.local/plugins/maintenance/sync.lock')
    mkdirSync(lock)
    const { digest } = run(pull)
    assert.throws(() => run([...pull, '--apply', digest]), { reason: 'LOCKED' })
    assert.deepEqual([existsSync(lock), existsSync(join(local, '.codex/rules/a.md'))], [true, false])
    // 対応の登録も、同じロックで止まる。端末のパスは出さない。
    const again = map('rules,skills')
    const said = await refuses('sync/sync-settings.mjs', [...again, '--apply', (await passes('sync/sync-settings.mjs', again)).digest])
    assert.match(said, /^LOCKED: .*\.local\/plugins\/maintenance\/sync\.lock/)
    assert.ok(!said.includes(config), '端末のパスを出した')
    rmdirSync(lock)
    apply(pull)
    assert.equal(read(join(local, '.codex/rules/a.md')), 'theirs')
  })

  test('Codex の設定は、食い違うと自動では合わせない', t => {
    const { run, apply, map, pull, local, theirs } = sides(t, 'codex')
    apply(map('config.toml'))
    put(join(local, '.codex/config.toml'), 'mode = "local"')
    put(theirs('config.toml'), 'mode = "remote"')
    assert.throws(() => run([...pull, '--strategy', 'merge']))
    assert.equal(read(join(local, '.codex/config.toml')), 'mode = "local"')
  })

  test('Claude Code の設定を合わせるとき、保護する項目を、新規でも既存でも、どちらの向きでも書き換えない', t => {
    const { run, apply, map, pull, push, mine, theirs, config, checkout } = sides(t, 'claude')
    apply(map('settings.json'))
    // 似た綴り（キリル文字・ギリシャ文字・全角・見えない文字）も、保護する項目として扱う。
    const guarded = { env: { SAMPLE: secret }, permissions: { allow: [] }, hooks: {}, mcpServers: {}, extraKnownMarketplaces: {}, customApiKeyResponses: {}, awsAuthRefresh: secret, awsCredentialExport: secret,
      enabledPlugins: {}, disabledPlugins: {}, 'h\u043eoks': {}, '\u0435nv': {}, 'h\u03bfoks': {}, 'ｍｃｐＳｅｒｖｅｒｓ': {}, 'permi\u200bssions': {} }
    for (const [from, to, action] of [[theirs('settings.json'), mine('settings.json'), pull], [mine('settings.json'), theirs('settings.json'), push]]) {
      const args = [...action, '--strategy', 'merge']
      for (const invalid of ['null', '[]', '"text"', '{}{']) { put(from, invalid); assert.throws(() => run(args), invalid) }
      put(from, JSON.stringify(guarded))
      const nothing = apply(args)
      assert.deepEqual([nothing.settingsProtection, nothing.changes, existsSync(to)], [true, [], false])
      const source = { ...guarded, theme: 'dark', 表示名: '例', hooks表示: true, display: { compact: true, ...guarded } }
      put(from, JSON.stringify(source))
      const preview = run(args)
      assert.deepEqual([preview.settingsProtection, preview.changes[0].action, existsSync(to)], [true, 'add', false])
      assert.doesNotMatch(JSON.stringify(preview), new RegExp(secret))
      apply(args)
      const expected = { theme: 'dark', 表示名: '例', hooks表示: true, display: { compact: true } }
      assert.deepEqual(JSON.parse(read(to)), expected)
      put(to, '[]')
      assert.throws(() => run(args))
      const existing = { env: { OLD: 'keep' }, permissions: { deny: [] }, hooks: { Stop: [] }, mcpServers: { local: {} }, 'h\u043eoks': { keep: true }, display: { width: 4 } }
      put(to, '\ufeff' + JSON.stringify(existing))
      assert.ok(apply(args).backup)
      const merged = read(to)
      assert.deepEqual([merged[0], JSON.parse(merged.slice(1))], ['\ufeff', { ...existing, ...expected, display: { width: 4, compact: true } }])
      assert.deepEqual(run(args).changes, [], '同じ内容なのに差分が出た')
      assert.deepEqual(JSON.parse(read(from)), source)
      for (const path of [from, to]) unlinkSync(path)
    }
    // 全体の範囲で、保護する項目しか無いときは、ファイルを作らない。
    apply(['sync-map-set', '--host', 'claude', '--scope', 'global', '--repo', repo, '--targets', 'settings.json'])
    put(join(checkout, 'claude/global/settings.json'), '{"hooks":["x"]}')
    assert.deepEqual(run(['sync-pull', '--host', 'claude', '--scope', 'global', '--checkout', checkout, '--strategy', 'merge']).changes, [])
    assert.ok(!existsSync(join(config, 'settings.json')))
  })

  for (const place of Object.keys(places)) test(`${place}でも、複製から取り込める。控えは、作業フォルダでなく設定の場所に残る`, async t => {
    const root = await withoutTaskId(t, place)
    const config = temporary(t, 'v100-config-')
    const records = () => has(root, '.agent') ? snapshot(join(root, '.agent')) : null
    const run = (...args) => passes('sync/sync-settings.mjs', args, { cwd: root, env: { CODEX_HOME: config } })
    const apply = async (...args) => run(...args, '--apply', (await run(...args)).digest)
    // 複製を置くフォルダ。利用者が指定したものと、リポジトリの中なら、共有の手順が作るもの。
    const folders = [temporary(t, 'v100-folder-')]
    if (place !== 'Git の外') folders.push(join(root, (await passes('_shared/work/work.mjs', ['folder', '--root', root, '--apply'])).folder))
    for (const folder of folders) {
      const checkout = join(folder, 'workspace/設定')
      mkdirSync(checkout, { recursive: true })
      initialize(checkout)
      for (const scope of ['global', 'project']) write(checkout, `codex/${scope}/rules/a.md`, `${scope}\n`)
      commit(checkout)
      git(checkout, 'remote', 'add', 'origin', repo)
      git(checkout, 'update-ref', 'refs/remotes/origin/main', 'HEAD')
      const before = records()
      for (const [range, path] of [[['--scope', 'global'], join(config, 'rules/a.md')], [['--scope', 'project', '--project-path', root], join(root, '.codex/rules/a.md')]]) {
        put(path, '手元\n')
        await apply('sync-map-set', '--host', 'codex', ...range, '--repo', repo, '--targets', 'rules')
        const { changes, backup } = await apply('sync-pull', '--host', 'codex', ...range, '--checkout', checkout)
        assert.deepEqual([changes.length, changes[0].action, read(path)], [1, 'modify', `${range[1]}\n`])
        assert.equal(read(join(config, backup, changes[0].rel)), '手元\n', '控えから戻せない')
      }
      assert.deepEqual(records(), before, '作業フォルダか進捗を変えた')
    }
  })

  test('複製は、ホストの設定の場所と、案件のフォルダの中には置けない。案件の作業フォルダの中と、全体の範囲での案件の中は使える', t => {
    const { config, local, scope } = sides(t, 'codex')
    const accept = () => {}
    const whole = ['--host', 'codex', '--scope', 'global']
    const own = ['--host', 'codex', '--scope', 'project', '--project-path', config] // 設定の場所そのものを案件にしたとき
    for (const range of [scope, whole, own]) {
      const register = ['sync-map-set', ...range, '--repo', repo, '--targets', 'rules']
      sync([...register, '--apply', sync(register, accept).digest], accept)
    }
    const changes = (range, folder) => {
      const checkout = join(folder, '複製')
      for (const name of ['global', 'project']) put(join(checkout, `codex/${name}/rules/a.md`), 'x')
      return sync(['sync-pull', ...range, '--checkout', checkout], accept).changes.length
    }
    const task = '.agent/.local/work/20260101_01_x/workspace'
    for (const range of [scope, whole, own]) for (const folder of [config, join(config, 'workspace'), join(config, task)]) assert.throws(() => changes(range, folder), folder)
    for (const range of [scope, whole, own]) assert.equal(changes(range, temporary(t, 'v100-folder-')), 1)
    for (const folder of [local, join(local, 'workspace')]) assert.throws(() => changes(scope, folder), folder)
    assert.equal(changes(scope, join(local, task)), 1)
    assert.equal(changes(whole, join(local, 'workspace')), 1)
  })

  test('複製は、登録した取得元とブランチの先頭にあり、変更も除外されたファイルも無いものだけを使う', async t => {
    const { map, pull, theirs, checkout, local } = sides(t, 'codex')
    const tool = 'sync/sync-settings.mjs'
    initialize(checkout)
    write(checkout, 'codex/project/rules/a.md', 'rule\n')
    commit(checkout)
    git(checkout, 'remote', 'add', 'origin', repo)
    git(checkout, 'update-ref', 'refs/remotes/origin/main', 'HEAD')
    const { digest } = await passes(tool, map('rules'))
    await passes(tool, [...map('rules'), '--apply', digest])
    // 開いた案件を作業ディレクトリにしても、置かれた git.exe と、別の作業ツリーを指す変数に影響されない。
    if (windows) plant(local, 'git.exe')
    const options = { cwd: local, env: { ...exposed, GIT_DIR: join(home, 'none'), GIT_INDEX_FILE: join(home, 'none') } }
    const { changes } = await passes(tool, pull, options)
    assert.deepEqual(changes, [{ rel: '.codex/rules/a.md', action: 'add' }])
    const refused = async (message, spoil, restore) => { spoil(); assert.match(await refuses(tool, pull, options), /clean checkout/, message); restore() }
    await refused('未コミットの変更', () => write(theirs(), 'rules/a.md', 'edited\n'), () => write(theirs(), 'rules/a.md', 'rule\n'))
    await refused('除外されたファイル', () => write(checkout, '.agent/.local/x', ''), () => remove(checkout, '.agent'))
    await refused('別の取得元', () => git(checkout, 'remote', 'set-url', 'origin', `${repo}-other`), () => git(checkout, 'remote', 'set-url', 'origin', repo))
    await refused('別の送信先', () => git(checkout, 'remote', 'set-url', '--push', 'origin', `${repo}-other`), () => git(checkout, 'config', '--unset', 'remote.origin.pushurl'))
    await refused('ブランチの先頭でない', () => git(checkout, 'commit', '-q', '--allow-empty', '-m', '先へ'), () => git(checkout, 'reset', '-q', '--hard', 'refs/remotes/origin/main'))
    await passes(tool, pull, options)
  })
})

// --- 実機の CLI -------------------------------------------------------------------------------------------------

// 実行ファイルの絶対パスを V100_CODEX・V100_CLAUDE で渡したときだけ動く。使い捨てのプロファイルと、手元のカタログだけを使う。
describe('maintenance 実機の CLI で、新旧の形のプラグインを更新する', () => {
  // CLI が自分から外へ出ようとしても、閉じた中継先へ向けて、つながらないようにする。claude は、つながらないと、命令 1 つに 20 秒ほどかかる。
  const offline = { HTTPS_PROXY: 'http://127.0.0.1:9', HTTP_PROXY: 'http://127.0.0.1:9', ALL_PROXY: 'http://127.0.0.1:9', NO_PROXY: undefined, no_proxy: undefined }
  const skill = '---\nname: look\ndescription: look at a file. Use when asked.\n---\n\n# look\n'
  // カタログの中に、同じ名前の旧い形（1.0.0）と新しい形（2.0.0）を置き、参照先だけを切り替える。still は旧い形のまま。
  const shapes = {
    codex: { folder: 'distributions/codex', manifest: 'plugin.json', former: '.codex-plugin/plugin.json', catalog: '.agents/plugins/marketplace.json',
      item: (id, path) => ({ name: id, source: { source: 'local', path }, policy: { installation: 'AVAILABLE', authentication: 'ON_INSTALL' }, category: 'Productivity' }) },
    claude: { folder: 'distributions/claude-code', manifest: '.claude-plugin/plugin.json', former: '.claude-plugin/plugin.json', catalog: '.claude-plugin/marketplace.json',
      item: (id, source) => ({ name: id, source, description: '見本' }) }
  }
  function market(root, host) {
    const { folder, manifest, former, catalog, item } = shapes[host]
    const facts = version => ({ version, description: '見本', author: { name: 'Example' } })
    for (const id of ['demo', 'still']) {
      write(root, `plugins/${id}/${former}`, { name: id, ...facts('1.0.0') })
      write(root, `plugins/${id}/skills/look/SKILL.md`, skill)
    }
    write(root, `${folder}/demo/${manifest}`, { ...(host === 'codex' && { $schema: 'https://agent-plugins.org/schemas/1.0.0/plugin.schema.json', license: 'MIT' }), name: 'demo', ...facts('2.0.0') })
    write(root, `${folder}/demo/skills/look/SKILL.md`, skill)
    const point = path => write(root, catalog, { name: 'probe', ...(host === 'claude' && { owner: { name: 'Example' } }), plugins: [item('demo', path), item('still', './plugins/still')] })
    point('./plugins/demo')
    return () => point(`./${folder}/demo`)
  }

  for (const kind of ['手元の', 'Git の']) test(`Codex: ${kind}カタログ`, { skip: !process.env.V100_CODEX && 'V100_CODEX が無い' }, async t => {
    const { profile } = await import('../hosts/isolate.mjs')
    const base = temporary(t, 'v100-')
    const p = profile(base, 'codex', offline)
    const env = { ...p.env, PATH: [dirname(p.exe), p.env.PATH].join(delimiter) }
    const catalog = join(base, 'market')
    const move = market(catalog, 'codex')
    const publish = () => { if (kind === 'Git の') commit(catalog) }
    if (kind === 'Git の') {
      initialize(catalog)
      publish()
      const url = 'https://example.invalid/sample/probe.git'
      for (const [key, value] of [[`url.file:///${catalog.replaceAll('\\', '/')}.insteadOf`, url], ['protocol.file.allow', 'always']]) execFileSync('git', ['config', '-f', p.env.GIT_CONFIG_GLOBAL, key, value])
      p.run('plugin', 'marketplace', 'add', url)
    } else p.run('plugin', 'marketplace', 'add', catalog)
    for (const id of ['demo', 'still']) p.run('plugin', 'add', `${id}@probe`, '--json')
    const versions = () => Object.fromEntries(JSON.parse(p.run('plugin', 'list', '--json')).installed.map(({ name, version, enabled }) => [name, [version, enabled]]))
    assert.deepEqual(versions(), { demo: ['1.0.0', true], still: ['1.0.0', true] })
    move()
    publish()
    const tool = (...args) => passes('update/codex-update.mjs', ['--target', 'all', ...args], { cwd: p.cwd, env })
    const { digest, plugins, skipped } = await tool('--dry-run')
    assert.deepEqual([plugins, skipped], [['demo', 'still'].map(id => ({ id: `${id}@probe`, version: '1.0.0' })), []])
    assert.deepEqual(versions().demo, ['1.0.0', true], 'プレビューで更新した')
    const { result } = await tool('--apply', digest)
    assert.deepEqual(result, [{ id: 'probe', status: kind === 'Git の' ? 'Refreshed' : 'Local' }, { id: 'demo@probe', status: 'Verified', version: '2.0.0' }, { id: 'still@probe', status: 'Verified', version: '1.0.0' }])
    assert.deepEqual(versions(), { demo: ['2.0.0', true], still: ['1.0.0', true] })
  })

  test('Claude Code: 利用者と案件の範囲', { skip: !process.env.V100_CLAUDE && 'V100_CLAUDE が無い' }, async t => {
    const { profile } = await import('../hosts/isolate.mjs')
    const base = temporary(t, 'v100-')
    const p = profile(base, 'claude', offline)
    const catalog = join(base, 'market')
    const move = market(catalog, 'claude')
    p.run('plugin', 'marketplace', 'add', catalog)
    p.run('plugin', 'install', 'demo@probe')
    p.run('plugin', 'install', 'demo@probe', '--scope', 'project')
    p.run('plugin', 'install', 'still@probe')
    move()
    // 手順が使うのは、版 2 の導入の記録の scope と projectPath だけ。ほかの項目は、手順の表に挙げたものに限る。
    const { inventory } = profileFiles(p.config, p.home)
    const record = () => JSON.parse(readFileSync(inventory, 'utf8'))
    assert.equal(record().version, 2)
    const known = ['scope', 'projectPath', 'installPath', 'version', 'installedAt', 'lastUpdated', 'gitCommitSha', 'entryDeclarations']
    for (const entries of Object.values(record().plugins)) for (const item of entries) assert.deepEqual(Object.keys(item).filter(key => !known.includes(key)), [])
    const user = await passes('update/enabled-plugins.mjs', ['--user'], { env: p.env })
    assert.deepEqual(user.enabled.sort(), ['demo@probe', 'still@probe'])
    assert.deepEqual((await passes('update/enabled-plugins.mjs', [join(p.cwd, '.claude/settings.json')], { env: p.env })).enabled, ['demo@probe'])
    p.run('plugin', 'marketplace', 'update')
    assert.match(p.run('plugin', 'update', 'demo@probe', '--scope', 'user'), /updated from 1\.0\.0 to 2\.0\.0/)
    assert.match(p.run('plugin', 'update', 'demo@probe', '--scope', 'project'), /updated from 1\.0\.0 to 2\.0\.0/)
    assert.match(p.run('plugin', 'update', 'still@probe', '--scope', 'user'), /already at the latest version/)
    assert.deepEqual(record().plugins['demo@probe'].map(({ scope, version }) => [scope, version]).sort(), [['project', '2.0.0'], ['user', '2.0.0']])
    // 更新の後、再起動の前に内容を確かめてもらう命令が、実際にある。
    const [, word] = /^ +claude plugin (\S+) <plugin>@<marketplace>$/m.exec(readText(plugin, 'skills/plugin-updater/references/output-formats.md'))
    assert.match(p.run('plugin', word, 'demo@probe'), /^demo 2\.0\.0$[^]*\bHooks\b[^]*\bMCP servers\b/m)
  })
})

// --- 配布先ごとの内容 -------------------------------------------------------------------------------------------

describe('maintenance 配布先ごとの内容', () => {
  const updating = ['claude-code', 'codex'] // 更新の手順があるホスト

  test('コマンド 8 件は Claude Code 版だけにある。プラグインの更新は手順のあるホストだけに入り、ほかの操作はどの配布先でも受ける', () => {
    const operations = { 'skills/plugin-updater/SKILL.md': ['update', 'update-all'], 'references/cleanup-preview.md': ['cleanup-config'],
      'references/portable-settings.md': ['sync-map-delete', 'sync-map-list', 'sync-map-set', 'sync-pull', 'sync-push'] }
    assert.deepEqual(readdirSync(join(plugin, 'commands')).sort(), Object.values(operations).flat().map(id => `${id}.md`).sort())
    for (const target of allTargets) {
      const place = packaged(name, target), updates = updating.includes(target)
      assert.equal(has(place, 'commands'), target === 'claude-code', target)
      assert.deepEqual(readdirSync(join(place, 'skills')).sort(), ['cleanup-workspace', ...(updates ? ['plugin-updater'] : []), 'sync-settings'], target)
      // 出さない配布先には、そのスクリプトも入れない。使えないことと理由は、README に出る。
      assert.equal(readdirSync(place, { recursive: true }).some(path => /codex-update|enabled-plugins/.test(path)), updates, target)
      const guide = readText(place, 'README.md')
      assert.equal(/^\| スキル `plugin-updater` \| .*更新の手順が無い/m.test(guide), !updates, target)
      assert.equal(guide.includes('update-all'), updates, target)
      assert.equal(/^### プラグインの更新$/m.test(guide), updates, target)
      for (const [path, ids] of Object.entries(operations)) {
        if (!updates && path.startsWith('skills/plugin-updater/')) continue
        for (const id of ids) assert.ok(readText(place, path).includes(`\`${id}\``), `${target} の ${id}`)
      }
    }
  })

  test('どの配布先の補足にも、共通の手順が指す項目がある。更新の節は、手順のあるホストだけにある', () => {
    for (const target of allTargets) {
      const text = readText(packaged(name, target), 'references/host.md')
      const sections = text.split(/^## /m).slice(1).map(part => part.split('\n')[0])
      assert.equal(sections.includes('更新'), updating.includes(target), target)
      assert.ok(sections.some(title => title.startsWith('設定同期')), target)
      for (const row of ['コマンドの入口', 'スキルに続けた操作', '利用者に尋ねる', '対象のホスト']) assert.ok(text.includes(`\n| ${row}`), `${target} の ${row}`)
    }
    // 認証情報を持ち得る設定フォルダは、確かめて続けずに止まることを、Codex の補足に明記する。
    const codex = readText(packaged(name, 'codex'), 'references/host.md')
    assert.match(codex, /auth\.json/)
    for (const code of ['NOT_IGNORED', 'TRACKED_FILES', 'LINKED_PATH', 'NOT_GIT_ROOT']) assert.ok(codex.includes(`\n| \`${code}\` | `), code)
  })
})
