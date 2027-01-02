// 旧配置（.claude/）の移行候補の比較（legacy-preview.mjs）と、手順どおりに手で移した案件の続け方。期待の根拠は references/legacy-preview.md。
// Fixed samples only. The CLI under test never accepts an apply option, and no test accepts a project path.
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { constants, copyFileSync, linkSync, mkdirSync, readFileSync, readdirSync, rmSync, statSync, symlinkSync, unlinkSync, utimesSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { test } from 'node:test'
import { changedPlugin, folderLink, forward, open } from './support/lib.mjs'
import { plugin, sandbox } from './support/place.mjs'

const home = sandbox('legacy-')
const secret = 'SAMPLE_PRIVATE_TEXT'
const rule = '/.agent/.local/\n', former = '/.claude/.local/\n'
function repository(name) {
  const root = join(home, name)
  mkdirSync(root)
  const made = open(root, home)
  made.git('init', '-q', '-b', 'sample')
  return made
}
// 1 回の比較。索引のファイルを変えず、本文を出さない。
function preview(made, status, args, tools = plugin, more = {}) {
  const index = readFileSync(made.at('.git/index'))
  const before = made.tree()
  const out = spawnSync(process.execPath, [join(tools, 'scripts/legacy-preview.mjs'), ...args], { ...made.options, cwd: made.root, env: { ...made.env, ...more } })
  assert.deepEqual(readFileSync(made.at('.git/index')), index)
  assert.deepEqual(made.tree(), before)
  assert.ok(!(out.stdout + out.stderr).includes(secret))
  assert.equal(out.status, status, out.stdout + out.stderr)
  return out.stdout ? JSON.parse(out.stdout) : out.stderr
}
const state = '.claude/references/.sync-state.json'

test('旧いハーネスの候補を比べる。除外の行が無くても、注意だけを付けて続ける', () => {
  const made = repository('旧案件 例')
  const { root, put, git, commit } = made
  const harness = ['harness', '--root', root, '--legacy', '.claude']
  const blocked = (args = harness) => preview(made, 1, args)
  put('app.txt', 'baseline')
  put('.gitignore', former)
  const baseline = commit('starting point')
  const sync = { last_synced_commit: baseline, threshold_commits: 7, harness_spec_version: '1.2' }
  put(state, JSON.stringify(sync))
  put('.claude/CLAUDE.md', '# プロジェクト\n')
  put('.claude/references/specs/CLAUDE.md', secret)
  put('CLAUDE.md', '既存の入口')
  commit('legacy')
  const compared = plan => {
    assert.deepEqual([plan.baseline, plan.threshold, plan.entries, plan.holds], [baseline, 7, ['CLAUDE.md'], []])
    assert.deepEqual(plan.files.map(({ to, status }) => [to, status]).sort(), [
      ['.agent/project.md', 'add'], ['.agent/references/.sync-state.json', 'add'], ['.agent/references/specs/README.md', 'add']
    ])
    return plan.notes
  }
  assert.deepEqual(compared(preview(made, 0, harness)), ['Not ignored by Git: .agent/.local/'])
  // 行があっても、後の行が打ち消していれば同じ。
  put('.gitignore', former + rule + '!' + rule)
  assert.match(blocked(), /Uncommitted/)
  commit('negated')
  assert.deepEqual(compared(preview(made, 0, harness)), ['Not ignored by Git: .agent/.local/'])
  // 作業の置き場だけ、除外を取り消した案件。置き場がリンクでも、調べられる。
  put('.gitignore', former + rule.trim() + '*\n!/.agent/.local/work/\n')
  commit('taken back')
  assert.deepEqual(compared(preview(made, 0, harness)), ['Not ignored by Git: .agent/.local/'])
  put('.gitignore', former + rule)
  commit('linked')
  mkdirSync(join(home, 'よその作業'))
  mkdirSync(made.at('.agent/.local'), { recursive: true })
  symlinkSync(join(home, 'よその作業'), made.at('.agent/.local/work'), folderLink)
  assert.equal(compared(preview(made, 0, harness)), undefined)
  // 空白だけの行は、末尾が / のパスなら、どれにも当たる。除外の行ではない。
  for (const [ignore, notes] of [['a/\n  \nb/\n', ['Not ignored by Git: .agent/.local/']], [rule, undefined]]) {
    put('.gitignore', former + ignore)
    git('commit', '-q', '-m', 'rules', '--', '.gitignore')
    assert.deepEqual(compared(preview(made, 0, harness)), notes)
  }
  unlinkSync(made.at('.agent/.local/work'))
  made.remove('.agent')
  assert.equal(compared(preview(made, 0, harness)), undefined)
  assert.ok(!made.exists('.agent'))

  for (const args of [['harness', '--legacy', '.claude'], ['harness', '--root', root], ['harness', '--root', join(root, '.claude'), '--legacy', '.claude'],
    [...harness, '--apply'], [...harness, '--root', root], [...harness, '--task', '20251201_01_例'], ['other', '--root', root, '--legacy', '.claude']]) blocked(args)

  put('.agent/project.md', 'conflict')
  commit('conflict')
  assert.deepEqual(blocked().holds, ['.agent/project.md'])
  // 履歴から外れた基準、形の違う基準、共有の資料まで除外する規則、追跡済みのローカルのデータ。
  for (const [last, message] of [[git('commit-tree', 'HEAD^{tree}', '-m', 'orphan'), /merge-base/], ['x'.repeat(40), /baseline/]]) {
    put(state, JSON.stringify({ ...sync, last_synced_commit: last }))
    commit('state')
    assert.match(blocked(), message)
  }
  put(state, JSON.stringify(sync))
  put('.gitignore', former + rule + '/.agent/references/specs/\n')
  commit('ignored destination')
  assert.match(blocked(), /Ignored destination/)
  put('.gitignore', former + rule)
  commit('ignored again')
  put('.agent/.local/work/note.md', 'mock')
  git('add', '-f', '.agent/.local/work/note.md')
  assert.match(blocked(), /Tracked/)
})

test('選んだ作業だけを比べる。進行中・リンク・ロック・指定の無い成果物では保留にする', () => {
  const made = repository('旧案件 作業')
  const { root, put, commit } = made
  const id = '20251201_01_例'
  const work = ['work', '--root', root, '--legacy', '.claude/.local/work', '--task', id]
  const selected = [...work, '--artifact', '結果.md']
  const source = '.claude/.local/work/' + id + '/', target = '.agent/.local/work/' + id + '/'
  const blocked = args => preview(made, 1, args)
  put('app.txt', 'baseline')
  put('.gitignore', former + rule)
  const baseline = commit('starting point')
  blocked(work.slice(0, -2))
  blocked([...work.slice(0, -1), '../outside'])
  assert.match(blocked(selected), /Missing task/)
  const progress = '対象　sample / 基準コミット ' + baseline + '\r\n- 状態　引き継ぎ待ち\r\n[結果](結果.md)\r\n'
  put(source + '結果.md', secret)
  put(source + 'private.log', secret)
  put(source + 'progress.md', progress + '- 状態　進行中\n')
  assert.match(blocked(selected), /Active/)
  put(source + 'progress.md', progress)
  assert.match(blocked(work), /Unselected or unsafe progress link/)
  blocked([...selected, '--artifact', '../escape.md'])
  blocked([...selected, '--artifact', 'private.log'])
  assert.deepEqual(preview(made, 0, selected).files.map(file => file.status), ['add', 'add'])
  assert.ok(!made.exists(target))
  put(target + 'progress.md', 'different')
  assert.ok(blocked(selected).holds.includes(target + 'progress.md'))
  put(target + 'progress.md', progress)
  put(target + '結果.md', secret)
  const stamp = new Date('2025-12-01T00:00:00Z')
  for (const folder of [source, target]) for (const file of ['progress.md', '結果.md']) utimesSync(made.at(folder + file), stamp, stamp)
  const same = preview(made, 0, selected)
  assert.ok(same.files.every(file => file.status === 'same') && !Object.hasOwn(same, 'notes'))
  // 除外の行が無ければ、旧い場所と新しい場所のそれぞれを注意として示す。コミットするのは、除外の設定だけ。
  const rules = () => made.git('commit', '-q', '-m', 'rules', '--', '.gitignore')
  const part = (folder, name) => `/${folder}*\n!/${folder}${name}/\n`
  for (const [ignore, notes] of [['', ['.agent/.local/', '.claude/.local/']], [former, ['.agent/.local/']], [rule, ['.claude/.local/']],
    // 一部だけ除外を取り消した案件。作業の置き場が入っていなければ、注意を付ける。
    [former + part('.agent/.local/', 'work'), ['.agent/.local/']], [rule + part('.claude/.local/', 'work'), ['.claude/.local/']], [former + part('.agent/.local/', 'plugins'), []],
    // 空白だけの行と CRLF の空行は、末尾が / のパスなら、どれにも当たる。
    ['a/\r\n\r\nb/\r\n', ['.agent/.local/', '.claude/.local/']], ['a/\n  \nb/\n', ['.agent/.local/', '.claude/.local/']], ['a/\r\n\r\n' + former + rule, []]]) {
    put('.gitignore', ignore)
    assert.match(blocked(selected), /Uncommitted changes/)
    rules()
    // 作業フォルダは git status に出るが、案件の未コミットの変更とは数えない。
    assert.ok(notes.every(folder => made.git('status', '--porcelain', '-z', '--untracked-files=all').includes('?? ' + folder)))
    const plan = preview(made, 0, selected)
    assert.deepEqual([plan.notes ?? [], plan.holds], [notes.map(folder => 'Not ignored by Git: ' + folder), []])
  }
  // ほかの未追跡のファイルは、これまでどおり止まる。
  put('.claude/other.md', '')
  assert.match(blocked(selected), /Uncommitted changes/)
  made.remove('.claude/other.md')
  put('.gitignore', former + rule)
  rules()
  const sibling = join(home, 'sibling')
  mkdirSync(sibling)
  symlinkSync(sibling, made.at(source + 'alias'), folderLink)
  assert.match(blocked([...selected, '--artifact', 'alias/file.md']), /Linked path/)
  linkSync(made.at(source + 'private.log'), made.at(source + 'alias.md'))
  assert.match(blocked([...selected, '--artifact', 'alias.md']), /hard link/)
  put(source + 'progress.md.lock', '')
  assert.match(blocked(selected), /Lock/)
})

test('手順どおりに移した案件は、同期基準と閾値を保ち、同じ作業 ID で続けられる。旧い側は変わらない', () => {
  const made = repository('旧案件 移行')
  const { root, put, load, at, commit, harness, git } = made
  put('app.txt', 'baseline')
  put('.gitignore', former)
  const baseline = commit('starting point')
  const record = { harness_spec_version: '1.2', last_synced_commit: baseline, threshold_commits: 7, last_synced_at: '2026-01-01T00:00:00+09:00', initialized_at: '2025-01-01T00:00:00+09:00' }
  const doc = 'references/specs/sample.md'
  put(state, JSON.stringify(record))
  put('.claude/' + doc, '# サンプル\n')
  put('CLAUDE.md', '既存のルール\n')
  commit('legacy')
  // 骨格を作り、選んだ資料と同期基準を移す。基準を HEAD に進めない。
  const init = (...args) => harness(['init', '--host', 'both', ...args])
  const plan = init()
  assert.ok(!made.exists('.agent'))
  assert.deepEqual(init('--apply').files, plan.files)
  assert.match(load('CLAUDE.md'), /^既存のルール\n@\.agent\/project.md/m)
  assert.match(load('AGENTS.md'), /\]\(\.agent\/project\.md\)/)
  const index = '.agent/references/specs/README.md'
  copyFileSync(at('.claude/' + doc), at('.agent/' + doc), constants.COPYFILE_EXCL)
  put(index, load(index) + '\n[サンプル](sample.md)\n')
  put('.agent/references/.sync-state.json', JSON.stringify({ ...record, harness_spec_version: '2.0' }))
  commit('migrated')
  assert.deepEqual(init('--apply').files, [])
  // 資料を移しただけでは、製品の変更に数えない。
  const check = harness(['check', '--host', 'both'])
  assert.deepEqual([check.baseline, check.threshold, check.drift], [baseline, 7, 0])
  assert.equal(load(state), JSON.stringify(record))

  // 作業は、選んだ 1 つだけを、比べ直してから写す。
  const [id, active] = ['20251201_01_試験', '20251201_02_active']
  const from = '.claude/.local/work/', to = '.agent/.local/work/'
  const chosen = ['progress.md', '結果.md']
  const stamp = new Date('2025-12-01T09:00:00+09:00')
  for (const [task, status] of [[id, '引き継ぎ待ち'], [active, '進行中']]) {
    put(from + task + '/progress.md', `# 旧見出し\r\n対象　sample / 基準コミット ${baseline}\r\n- 状態　${status}\r\n[結果](結果.md)\r\n`)
    put(from + task + '/結果.md', '合成した結果')
    put(from + task + '/private.log', secret)
    for (const file of chosen) utimesSync(at(from + task + '/' + file), stamp, stamp)
  }
  const compare = (task, status) => preview(made, status, ['work', '--root', root, '--legacy', '.claude/.local/work', '--task', task, '--artifact', '結果.md'])
  assert.match(compare(active, 1), /Active/)
  const planned = compare(id, 0).files
  assert.deepEqual(planned.map(file => file.status), ['add', 'add'])
  mkdirSync(at(to + id), { recursive: true })
  // フォルダだけがある途中の状態は、保留になる。
  assert.deepEqual(compare(id, 1).holds, ['Existing task: ' + to + id])
  for (const { from: old, to: next } of planned) {
    copyFileSync(at(old), at(next), constants.COPYFILE_EXCL)
    utimesSync(at(next), statSync(at(old)).atime, statSync(at(old)).mtime)
  }
  assert.deepEqual(compare(id, 0).files.map(file => file.status), ['same', 'same'])
  assert.deepEqual([readdirSync(at(to)), readdirSync(at(to + id)).sort()], [[id], chosen])

  const work = (...args) => {
    const out = spawnSync(process.execPath, [join(plugin, 'scripts/_shared/work/work.mjs'), ...args, '--root', root, '--task', id], made.options)
    assert.equal(out.status, 0, out.stdout + out.stderr)
    return JSON.parse(out.stdout)
  }
  const resumed = work('resume')
  assert.deepEqual([resumed.status, resumed.artifacts], ['引き継ぎ待ち', ['結果.md']])
  const original = load(from + id + '/progress.md')
  work('update', '--sha', resumed.sha, '--done', '照合', '--status', '保留', '--next', '確認', '--owner', 'codex:1a2b', '--apply')
  assert.equal(load(from + id + '/progress.md'), original)
  assert.ok(load(to + id + '/progress.md').startsWith(original))
  assert.ok(compare(id, 1).holds.includes(to + id + '/progress.md'))
  assert.deepEqual([git('status', '--porcelain'), git('ls-files', '.agent/.local')], ['', ''])
})

test('未追跡のファイルが極端に多くても、理由は「未コミットの変更」のまま', () => {
  // 一覧が、子プロセスの出力の既定の上限（1 MiB）を、パイプに入る量（64 KiB）より大きく超える。少しだけだと、上限で切られる前に git が終わることがある。
  const made = repository('旧案件 多い')
  made.put('.gitignore', former + rule)
  made.commit('starting point')
  mkdirSync(made.at('多い'))
  for (let i = 0; i < 6000; i++) writeFileSync(made.at('多い/' + String(i).padStart(5, '0') + 'あ'.repeat(75)), '')
  assert.ok(Buffer.byteLength(made.git('status', '--porcelain', '-z', '--untracked-files=all')) > 1280 * 1024)
  assert.match(preview(made, 1, ['harness', '--root', made.root, '--legacy', '.claude']), /Uncommitted changes/)
})

test('索引を読み切れないときは、追跡済みのデータが無いとみなさずに止まる', () => {
  // 索引でフォルダを 1 つにまとめていて（sparse index）、その木が足りないと、git は誤りを書き、一覧から落としたまま 0 で終わる。
  const made = repository('旧案件 索引')
  const { root, put, git, commit } = made
  put('src/a.txt', 'a')
  put('.claude/.local/work/20251201_01_a/progress.md', '第三者が入れたファイル')
  git('add', '-f', '--', '.claude')
  commit('starting point')
  git('sparse-checkout', 'init', '--cone', '--sparse-index')
  git('sparse-checkout', 'set', 'src')
  const args = ['harness', '--root', root, '--legacy', '.claude']
  assert.match(preview(made, 1, args), /Tracked local data/)
  const lost = git('rev-parse', 'HEAD:.claude')
  rmSync(made.at('.git/objects/' + lost.slice(0, 2) + '/' + lost.slice(2)), { force: true })
  assert.match(preview(made, 1, args), /Git check failed: ls-files/)
})

test('所有者の違うリポジトリでも、環境変数で信頼を渡されていれば比べられる。ほかの設定と、利用者の設定は使わない', () => {
  // 隔離したアカウントで命令を動かすホスト（Codex の Windows など）は、safe.directory を GIT_CONFIG_COUNT の組で渡す。
  // 所有者の違いは、git の試験用の変数で起こす。
  const made = repository('旧案件 所有者')
  const { root, put, commit } = made
  const id = '20251201_01_a'
  put('.gitignore', former)
  const baseline = commit('starting point')
  put('.claude/.local/work/' + id + '/progress.md', '対象　sample / 基準コミット ' + baseline + '\n- 状態　引き継ぎ待ち\n')
  const args = ['work', '--root', root, '--legacy', '.claude/.local/work', '--task', id]
  const copy = (name, from, to) => changedPlugin(home, name, [['legacy-preview.mjs', from, to]])
  const plain = preview(made, 0, args)
  assert.deepEqual(plain.notes, ['Not ignored by Git: .agent/.local/'])

  const other = copy('other owner', "GIT_NO_REPLACE_OBJECTS: '1' }", "GIT_NO_REPLACE_OBJECTS: '1', GIT_TEST_ASSUME_DIFFERENT_OWNER: '1' }")
  const pairs = (...entries) => Object.fromEntries([['GIT_CONFIG_COUNT', String(entries.length)],
    ...entries.flatMap(([key, value], i) => [['GIT_CONFIG_KEY_' + i, key], ['GIT_CONFIG_VALUE_' + i, value]])])
  const trust = ['safe.directory', forward(root)]
  for (const env of [{}, pairs(['safe.directory', forward(home)])]) assert.match(preview(made, 1, args, other, env), /Git check failed: rev-parse/)
  // 除外の一覧を足す設定まで引き継ぐと、「除外されている」と答えてしまう。
  const listed = join(home, '除外の一覧')
  writeFileSync(listed, '.agent/\n')
  for (const env of [pairs(trust), pairs(['core.excludesFile', forward(listed)], trust, ['core.worktree', forward(home)])]) {
    assert.deepEqual(preview(made, 0, args, other, env), plain)
  }
  // 利用者の全体の除外ファイルも数えない。ホームの場所を渡す写しは、これを読んでしまう。
  mkdirSync(join(home, '.config/git'), { recursive: true })
  writeFileSync(join(home, '.config/git/ignore'), '.agent/\n')
  try {
    assert.deepEqual(preview(made, 0, args), plain)
    assert.equal(preview(made, 0, args, copy('home', ".filter(([name]) => /^(?:PATH|SystemRoot|LC_ALL|GIT_.*)$/i.test(name))", '')).notes, undefined)
  } finally { rmSync(join(home, '.config'), { recursive: true }) }
})

test('守りを 1 つ外した写しは、違う答えになる', () => {
  const made = repository('旧案件 写し')
  const { root, put, commit } = made
  const id = '20251201_01_a'
  const source = '.claude/.local/work/' + id + '/progress.md'
  put('.gitignore', former)
  const baseline = commit('starting point')
  put(source, '対象　sample / 基準コミット ' + baseline + '\n- 状態　引き継ぎ待ち\n')
  const args = ['work', '--root', root, '--legacy', '.claude/.local/work', '--task', id]
  const copy = (name, from, to) => changedPlugin(home, name, [['legacy-preview.mjs', from, to]])
  const notes = ['Not ignored by Git: .agent/.local/']
  assert.deepEqual(preview(made, 0, args).notes, notes)
  assert.equal(preview(made, 0, args, copy('silent', 'if (!answer) (report', 'if (answer === null) (report')).notes, undefined)
  // 作業領域の全体だけを尋ねると、一部だけ取り消した案件を見落とす。
  put('.gitignore', former + rule.trim() + '*\n!/.agent/.local/work/\n')
  made.git('commit', '-q', '-m', 'part', '--', '.gitignore')
  assert.deepEqual(preview(made, 0, args).notes, notes)
  assert.equal(preview(made, 0, args, copy('whole', "ignored(task, task + 'progress.md') ?? ", '')).notes, undefined)
  // 除外の行が無いと、比べる作業そのものが git status に出る。そこで止まると、未除外の案件では一度も比べられない。
  put('.gitignore', '')
  made.git('commit', '-q', '-m', 'rules', '--', '.gitignore')
  assert.deepEqual(preview(made, 0, args).notes, [...notes, 'Not ignored by Git: .claude/.local/'])
  assert.match(preview(made, 1, args, copy('counted', ", '--untracked-files=all', '--', ':(exclude).agent/.local', ':(exclude).claude/.local'", '')), /Uncommitted changes/)
  put('new.txt', '')
  assert.match(preview(made, 1, args), /Uncommitted changes/)
  preview(made, 0, args, copy('dirty', "  check(!git('status', ", "  check(true || !git('status', "))
  made.remove('new.txt')
  made.git('add', '-f', '--', source)
  assert.match(preview(made, 1, args), /Tracked local data/)
  preview(made, 0, args, copy('tracked', "  check(!git('ls-files', '--', '.claude/.local', '.agent/.local'), 'Tracked local data')\n", ''))
})
