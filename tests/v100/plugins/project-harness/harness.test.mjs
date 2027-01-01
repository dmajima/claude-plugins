// 骨格の検査・差分（harness.mjs）の止まり方と未除外の扱い、作業 ID のスクリプトとの組み合わせ。骨格の作成は harness-init.test.mjs。
// 期待の根拠は references/project.md、sync-spec.md の 1 節、git-check.md。案件は、どれも一時のフォルダに作る。
import assert from 'node:assert/strict'
import { execFileSync, spawnSync } from 'node:child_process'
import { constants, copyFileSync, cpSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, symlinkSync, unlinkSync, utimesSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { test } from 'node:test'
import { packaged } from '../../support/packaged.mjs'
import { entries, home, local, passes, project, rule, state, told } from './support/harness.mjs'
import { changedPlugin, files, folderLink, forward, open } from './support/lib.mjs'
import { bash, plugin } from './support/place.mjs'

test('基準に届かない・索引に無い・追跡済みの案件では、理由を伝えて止まり、何も書かない', async () => {
  const made = project()
  made.init()
  made.commit('harness')
  const record = made.state()
  const check = (fail, args = ['--host', 'both']) => made.harness(['check', ...args], fail)
  made.put(state, JSON.stringify({ ...record, last_synced_commit: '0'.repeat(40) }))
  made.init(undefined, /Unreachable baseline: audit before changing sync state/)
  check(/Unreachable baseline/)
  assert.equal(made.state().last_synced_commit, '0'.repeat(40))
  for (const host of ['claude', 'codex']) assert.equal(await told(made, host), null)
  made.put(state, JSON.stringify({ ...record, harness_spec_version: '9.0' }))
  check(/Review harness version before migration: found "9\.0"/)
  // 資料はあるのに基準が無い。初期化で作り直さない。
  made.remove(state)
  check(/Missing sync state/)
  made.init(undefined, /Existing harness without a baseline: audit before initialisation/)
  assert.ok(!made.exists(state))
  made.put(state, JSON.stringify(record))
  made.put('.agent/references/conventions/new.md', 'missing from index')
  check(/Unindexed document: new\.md/)
  made.remove('.agent/references/conventions/new.md')
  made.remove('CLAUDE.md')
  check(/Missing project link: CLAUDE\.md/)
  assert.equal(check(undefined, ['--host', 'codex']).drift, 0)
  // 除外されていても、いなくても、追跡済みのローカルのデータでは止まる。
  for (const ignore of [rule + '\n', '']) {
    made.put('.gitignore', ignore)
    made.put(local + 'progress.md', 'mock')
    made.git('add', '--force', '--', local + 'progress.md')
    made.init(undefined, /Tracked local data/)
    for (const command of ['check', 'changes']) made.harness([command], /Tracked local data/)
    made.git('rm', '-q', '--cached', '--', local + 'progress.md')
  }
})

test('索引を読み切れないときは、追跡済みのデータが無いとみなさずに止まる', () => {
  // 索引でフォルダを 1 つにまとめていて（sparse index）、その木が足りないと、git は誤りを書き、一覧から落としたまま 0 で終わる。
  const made = project({ 'src/a.txt': 'a', [local + 'kept.txt']: '第三者が入れたファイル' })
  made.git('sparse-checkout', 'init', '--cone', '--sparse-index')
  made.git('sparse-checkout', 'set', 'src')
  made.init(undefined, /^Tracked local data/)
  const lost = made.git('rev-parse', 'HEAD:.agent')
  rmSync(made.at('.git/objects/' + lost.slice(0, 2) + '/' + lost.slice(2)), { force: true })
  made.init(undefined, /^Git cannot list what it tracks in \.agent\/\.local\//)
})

test('git の文は、利用者の言語によらず英語で受け取る。誤りの行を見分けるため', () => {
  const made = project()
  const log = join(home, 'git に渡した言語.txt'), watch = join(home, 'watch.cjs')
  writeFileSync(watch, `const cp = require('node:child_process')
for (const name of ['spawnSync', 'execFileSync']) {
  const real = cp[name]
  cp[name] = (file, args, options) => {
    if (file === 'git') require('node:fs').appendFileSync(${JSON.stringify(log)}, options.env.LC_ALL + '\\n')
    return real(file, args, options)
  }
}
require('node:module').syncBuiltinESMExports()
`)
  for (const [script, args] of [['harness.mjs', ['init', '--host', 'both']], ['legacy-preview.mjs', ['harness', '--legacy', '.claude']]]) {
    writeFileSync(log, '')
    made.node(script, [...args, '--root', made.root], { preload: watch, env: { LC_ALL: 'fr_FR.UTF-8', LANGUAGE: 'fr' } })
    assert.deepEqual([...new Set(readFileSync(log, 'utf8').split('\n').filter(Boolean))], ['C'], script)
  }
})

test('引数の誤りと、対象の誤りでは、何も書かずに止まる', () => {
  const made = project()
  const before = made.tree()
  made.harness(['init', '--apply'], /Specify --host codex\|claude\|both/)
  made.harness(['init', '--host', 'copilot', '--apply'], /Specify --host/)
  made.harness(['check', '--host', 'both', '--apply'], /check is read only/)
  made.harness(['changes', '--apply'], /changes is read only/)
  for (const value of ['0', '1000000000', '-1', '1.5', '']) made.harness(['init', '--host', 'both', '--threshold=' + value], /Specify --threshold 1\.\.999999999/)
  for (const args of [['init', '--host', 'both', '--gitignore', 'no'], ['init', '--host', 'both', '--gitignore', ''], ['check', '--gitignore', 'skip'], ['changes', '--gitignore', 'add']]) {
    made.harness(args, /Specify --gitignore add\|skip only when initialising/)
  }
  const link = join(home, 'alias')
  symlinkSync(made.root, link, folderLink)
  const linked = made.node('harness.mjs', ['init', '--host', 'both', '--root', link, '--apply'])
  assert.deepEqual([linked.status, linked.stdout], [1, ''])
  assert.match(linked.stderr, /Unexpected root link or alias/)
  made.put('sub/file.txt', '')
  const inner = made.node('harness.mjs', ['init', '--host', 'both', '--root', join(made.root, 'sub'), '--apply'])
  assert.deepEqual([inner.status, inner.stdout], [1, ''])
  assert.match(inner.stderr, /Expected the Git worktree root/)
  made.remove('sub')
  assert.deepEqual(made.tree(), before)
})

test('除外の設定に入っていなくても止まらず、結果で伝える。除外されていれば、何も加えない', () => {
  const made = project({ '.gitignore': '*.tmp\n' })
  const unlisted = result => assert.equal(result.ignored, false)
  const listed = result => assert.ok(!Object.hasOwn(result, 'ignored'), JSON.stringify(result.ignored))
  const reads = () => [made.harness(['check', '--host', 'both']), made.harness(['changes'])]
  // 既定では、行を足すことが計画に出る。計画の時点では、まだ入っていない。
  assert.ok(made.harness(['init', '--host', 'both']).files.includes('.gitignore'))
  assert.ok(made.harness(['init', '--host', 'both', '--gitignore', 'add']).files.includes('.gitignore'))
  // 断られたら、足さずに同じ骨格を作る。
  const { plan, done } = made.init(['--host', 'both', '--gitignore', 'skip'])
  assert.deepEqual(made.harness(['init', '--host', 'both', '--gitignore', 'skip']).files, [])
  assert.ok(!plan.files.includes('.gitignore') && plan.files.includes(state))
  unlisted(plan)
  unlisted(done)
  assert.equal(made.load('.gitignore'), '*.tmp\n')
  passes(made, '--host', 'both')
  made.commit('harness')
  reads().forEach(unlisted)
  // 後から足すこともできる。
  const added = made.init(['--host', 'both', '--gitignore', 'add'])
  assert.deepEqual(added.plan.files, ['.gitignore'])
  unlisted(added.plan)
  listed(added.done)
  assert.equal(made.load('.gitignore'), '*.tmp\n' + rule + '\n')
  reads().forEach(listed)
  // 行があっても、後の行が打ち消していれば、入っていない。
  made.put('.gitignore', `${rule}\n!${rule}\nprogress.md\n`)
  reads().forEach(unlisted)
  const kept = made.init()
  assert.deepEqual(kept.done.files, [])
  unlisted(kept.done)
  // 一部だけ除外を取り消した案件も、書く場所のどちらかが入っていなければ、未除外になる。
  for (const name of ['work', 'plugins']) {
    made.put('.gitignore', `${rule}*\n!${rule}${name}/\n`)
    reads().forEach(unlisted)
  }
  const whole = made.init()
  assert.deepEqual(whole.done.files, ['.gitignore'])
  listed(whole.done)
  // 空白だけの行と CRLF の空行は、末尾が / のパスなら、どれにも当たる。除外の行が無ければ、未除外のまま。
  for (const blank of ['a/\r\n\r\nb/\r\n', 'a/\n  \nb/\n']) {
    made.put('.gitignore', blank)
    reads().forEach(unlisted)
    assert.deepEqual(made.harness(['init', '--host', 'both']).files, ['.gitignore'])
    made.put('.gitignore', blank + rule + '\n')
    reads().forEach(listed)
  }
  for (const rules of [`${rule}*\n`, `${rule}work/\n${rule}plugins/\n`]) {
    made.put('.gitignore', rules)
    reads().forEach(listed)
  }
  // 作業フォルダの置き場がリンクでも、調べられる。
  mkdirSync(made.at(local), { recursive: true })
  mkdirSync(join(home, 'よその作業'))
  symlinkSync(join(home, 'よその作業'), made.at(local + 'work'), folderLink)
  for (const [rules, expected] of [[rule + '\n', listed], ['*.tmp\n', unlisted], ['a/\n  \nb/\n', unlisted]]) {
    made.put('.gitignore', rules)
    reads().forEach(expected)
  }
  unlinkSync(made.at(local + 'work'))
})

test('init は、案件の .gitignore が除外していなければ、行を足す計画を出す。自分だけの除外は、ほかの人の複製に届かない', t => {
  const made = project({ '.gitignore': '' })
  made.init(['--host', 'both', '--gitignore', 'skip'])
  mkdirSync(made.at(local))
  mkdirSync(join(home, '.config/git'), { recursive: true })
  const places = { root: made.at('.gitignore'), agent: made.at('.agent/.gitignore'), inside: made.at(local + '.gitignore'), own: made.at('.git/info/exclude'),
    user: join(home, '.config/git/ignore'), settings: join(home, '.gitconfig'), wide: join(home, '.gitignore') }
  const mine = ['user', 'settings', 'wide']
  t.after(() => { for (const place of mine) rmSync(places[place], { force: true }) })
  const planned = (...more) => made.harness(['init', '--host', 'both', ...more])
  const all = rule + '\n', part = name => rule + name + '/\n'
  // init を使えないときの手順の命令。2 つの資料に同じものがあり、読み方どおりに読めば、init の計画と同じ答えになる。
  const [command, same] = ['structure-spec.md', 'legacy-preview.md'].map(file => /`git (check-ignore -v [^`]+)`/.exec(readFileSync(join(plugin, 'references', file), 'utf8'))[1])
  assert.equal(command, same)
  const byHand = () => {
    const lines = spawnSync('git', ['-C', made.root, ...command.split(' ')], made.options).stdout.split('\n').filter(Boolean)
    return !(lines.length === 2 && lines.every(line => ['.gitignore:', '.agent/.gitignore:'].some(start => line.startsWith(start)) && !/^[^:]+:\d+:!/.test(line)))
  }
  // [除外を書く場所と中身、Git が除外しているか、行を足す計画が出るか]
  for (const [rules, ignored, adds] of [
    [{}, false, true],
    // 案件の .gitignore なら、書き方を問わない。
    [{ agent: '.local/\n' }, true, false], [{ root: part('work') + part('plugins') }, true, false],
    // 自分だけの除外。書く場所の片方だけがそれに頼っているときも、足す。全体の除外ファイルが、同じ名前のこともある。
    [{ own: all }, true, true], [{ user: all }, true, true], [{ root: part('work'), own: part('plugins') }, true, true],
    [{ settings: `[core]\n\texcludesFile = ${forward(places.wide)}\n`, wide: all }, true, true],
    // 作業領域の中の .gitignore。中のファイルを追跡すると検査が止まるので、共有できない。
    [{ inside: '/*\n' }, true, true],
    // 案件の .gitignore が、除外を取り消している。
    [{ root: '!' + all, own: all }, false, true], [{ root: `${rule}*\n!${part('work')}` }, false, true], [{ root: `${rule}**\n!${part('work')}!${rule}work/**\n` }, false, true],
    // フォルダにだけ当たる規則（空白だけの行）。
    [{ root: 'a/\n  \nb/\n' }, false, true],
    [{ root: '.agent/.local\n' }, true, false]
  ]) {
    for (const [place, path] of Object.entries(places)) writeFileSync(path, rules[place] ?? '')
    const plan = planned()
    assert.deepEqual([plan.files, plan.ignored ?? true, made.harness(['check', '--host', 'both']).ignored ?? true, byHand()], [adds ? ['.gitignore'] : [], ignored, ignored, adds], JSON.stringify(rules))
  }
  // 別の書き方で除外されていても、足すと答えたときは足す。
  assert.deepEqual([planned('--gitignore', 'skip').files, planned('--gitignore', 'add').files], [[], ['.gitignore']])
  // 自分だけの除外に頼ると、複製した側は未除外で始まる。計画どおりに足せば、除外される。
  for (const place of ['root', 'agent', 'inside', ...mine]) rmSync(places[place])
  writeFileSync(places.own, all)
  const cloned = name => { made.commit(name); made.git('clone', '-q', made.root, join(home, name)); return open(join(home, name), home).harness(['check', '--host', 'both']).ignored ?? true }
  assert.equal(cloned('足す前の複製'), false)
  assert.deepEqual(made.init().done.files, ['.gitignore'])
  assert.equal(cloned('足した後の複製'), true)
})

test('.agent/.local かその手前がリンクなら、たどらずに止まる', () => {
  const made = project()
  made.init()
  made.commit('harness')
  const away = join(home, 'よその作業領域')
  mkdirSync(away)
  symlinkSync(away, made.at('.agent/.local'), folderLink)
  for (const args of [['init', '--host', 'both'], ['check', '--host', 'both'], ['changes']]) made.harness(args, /Unexpected link: \.agent\/\.local/)
  const blind = changedPlugin(home, 'link not looked at', [['harness.mjs', "  inside('.agent/.local')\n", '']])
  // 見ない写しでは、リンクだと伝わらない。Windows では続き、Linux では、後の問い合わせに git が別の理由で答えない。
  assert.doesNotMatch(open(made.root, home, blind).node('harness.mjs', ['check', '--host', 'both', '--root', made.root]).stderr, /Unexpected link/)
  assert.deepEqual(readdirSync(away), [])
})

test('共有する資料まで除外する規則があれば、どの規則かを示して止まる', () => {
  for (const [ignore, message] of [['/.agent/\n', /Review ignore rules: \.agent\/[^,]+, \.agent\//], ['project.md\n', /Review ignore rules: \.agent\/project\.md\s*$/], ['AGENTS.md\n', /Review ignore rules: AGENTS\.md\s*$/]]) {
    const made = project({ '.gitignore': ignore })
    made.init(undefined, message)
    made.init(['--host', 'both', '--gitignore', 'skip'], message)
    assert.ok(!made.exists('.agent'))
  }
})

// 作業 ID と進捗は、共有のスクリプト work.mjs が扱う。その決まりは tests/v100/work/ が確かめるので、ここではハーネスとの組み合わせだけを見る。
const worker = (target, root) => (...args) => {
  const result = spawnSync(process.execPath, [join(packaged('project-harness', target), 'scripts/_shared/work/work.mjs'), ...args, '--root', root,
    ...(args.includes('--apply') ? ['--owner', target + ':1a2b'] : [])], { cwd: home, env: open(root, home).env, encoding: 'utf8', windowsHide: true })
  assert.equal(result.stderr, '')
  const data = JSON.parse(result.stdout)
  assert.equal(result.status, data.ok ? 0 : 1)
  return data
}
const targets = { claude: 'claude-code', codex: 'codex' }

for (const [first, other] of [['codex', 'claude'], ['claude', 'codex']]) {
  test(`${first} だけで始めた案件と作業を、${other} が続け、また戻す。同期基準は動かない`, () => {
    const made = project({}, '対象')
    const head = made.git('rev-parse', 'HEAD')
    const at = host => { const tools = open(made.root, home, packaged('project-harness', targets[host])); return { ...tools, work: worker(targets[host], made.root) } }
    const [mine, theirs] = [at(first), at(other)]
    const init = (tools, host) => tools.harness(['init', '--host', host, '--apply'])
    init(mine, first)
    assert.ok(!made.exists(entries[other][0]))
    assert.equal(mine.harness(['check', '--host', first]).baseline, head)
    const original = made.load(state)
    const { task, sha, folder } = mine.work('start', '--topic', '変換', '--goal', '資料を変換する', '--apply')
    made.put(folder + '/結果 (1).md', '完了')
    const saved = mine.work('update', '--task', task, '--sha', sha, '--done', '変換', '--status', '引き継ぎ待ち', '--artifact', '結果 (1).md', '--next', '検収', '--apply')
    assert.equal(mine.work('resume', '--task', task).sha, saved.sha)
    // もう片方の入口を足しても、索引と同期基準は変わらない。
    init(theirs, other)
    for (const [tools, host] of [[mine, first], [theirs, other], [theirs, 'both']]) assert.deepEqual(init(tools, host).files, [])
    for (const file of entries.both) assert.equal(made.load(file).match(/(?:@|\]\()\.agent\/project\.md/g).length, 1)
    assert.equal(theirs.harness(['check', '--host', 'both']).baseline, head)
    assert.equal(made.load(state), original)
    const resumed = theirs.work('resume', '--task', task)
    assert.deepEqual([resumed.sha, resumed.status, resumed.artifacts], [saved.sha, '引き継ぎ待ち', ['結果 (1).md']])
    theirs.work('update', '--task', task, '--sha', resumed.sha, '--done', '検収済み', '--status', '完了', '--next', 'なし', '--apply')
    assert.match(mine.work('resume', '--task', task).contents, /検収済み/)
    // 作業が完了しても、案件の同期基準は進まない。
    assert.equal(made.load(state), original)
    assert.deepEqual(readdirSync(made.at(local + 'work')).filter(name => !name.endsWith('_.lock')), [task])
    made.git('add', '-A')
    assert.equal(made.git('ls-files', local), '')
    assert.equal(made.git('ls-files', state), state)
  })
}

test('別の checkout には作業が見えない。合意したファイルだけを写せば、そこで続けられる', () => {
  const made = project({}, '元')
  made.init()
  made.commit('harness')
  const mine = worker('claude-code', made.root)
  const { task, sha, folder } = mine('start', '--topic', 'review', '--goal', '確認して引き継ぐ', '--apply')
  const approved = ['progress.md', 'review-summary.md']
  made.put(folder + '/' + approved[1], '合成レビュー結果')
  made.put(folder + '/internal.log', 'fixture only')
  mine('update', '--task', task, '--sha', sha, '--status', '引き継ぎ待ち', '--done', '確認', '--next', 'テスト', '--artifact', approved[1], '--apply')
  const receiver = join(home, '別 checkout')
  execFileSync('git', ['-c', 'core.hooksPath=disabled', 'clone', '--no-hardlinks', '-q', made.root, receiver], { ...made.options, env: { ...made.env, GIT_ALLOW_PROTOCOL: 'file' }, stdio: 'pipe' })
  const theirs = worker('codex', receiver)
  const next = join(receiver, folder)
  // ハーネスは届き、作業は届かない。
  assert.equal(open(receiver, home).harness(['check', '--host', 'both']).drift, 0)
  assert.ok(existsSync(join(receiver, '.agent/project.md')) && !existsSync(join(receiver, local)))
  assert.deepEqual([theirs('resume', '--task', task).reason, existsSync(next)], ['TASK_NOT_FOUND', false])
  mkdirSync(next, { recursive: true })
  for (const [file, reason] of [[approved[0], 'PROGRESS_INVALID'], [approved[1], 'ARTIFACT_INVALID']]) {
    assert.equal(theirs('resume', '--task', task).reason, reason)
    copyFileSync(join(made.root, folder, file), join(next, file), constants.COPYFILE_EXCL)
  }
  assert.deepEqual(readdirSync(next).sort(), approved)
  const snapshot = theirs('resume', '--task', task)
  assert.equal(snapshot.sha, mine('resume', '--task', task).sha)
  assert.equal(readFileSync(join(next, snapshot.artifacts[0]), 'utf8'), '合成レビュー結果')
  theirs('update', '--task', task, '--sha', snapshot.sha, '--status', '完了', '--done', 'テスト', '--next', 'なし', '--apply')
  assert.notEqual(theirs('resume', '--task', task).sha, mine('resume', '--task', task).sha)
})

test('作業フォルダは Git に入らず、作った索引から、入口・仕様・再開の決まりに辿れる', () => {
  const made = project()
  const { done } = made.init()
  made.commit('harness')
  const tree = made.git('write-tree')
  const { folder } = worker('codex', made.root)('start', '--topic', 'html', '--goal', '成果を双方で確認', '--apply')
  made.put(folder + '/成果.html', '<h1>確認</h1>')
  made.git('add', '-A')
  assert.equal(made.git('write-tree'), tree)
  assert.match(made.git('check-ignore', '-v', '--no-index', folder + '/progress.md'), /^\.gitignore:\d+:\/\.agent\/\.local\/\t/)
  assert.deepEqual(made.git('-c', 'core.quotepath=false', 'ls-files', '.agent').split('\n'), done.files.filter(file => file.startsWith('.agent/')).sort())
  const other = join(home, 'checkout')
  made.git('checkout-index', '--all', '--prefix=' + forward(other) + '/')
  assert.ok(existsSync(join(other, '.agent/project.md')) && !existsSync(join(other, local)))
  for (const file of entries.both) assert.match(made.load(file), /\.agent\/project\.md/)
  assert.match(made.load('.agent/project.md'), /references\/README\.md/)
  assert.match(made.load(files.parent), /SHA-256/)
})

test('基準の無いハーネスでは、コマンド・手順書・評価例のどれもが、自動の初期化を止め、復元できなければ全量監査を提案する', () => {
  const read = file => readFileSync(join(plugin, file), 'utf8')
  const update = read('commands/update.md')
  const missing = readFileSync(join(import.meta.dirname, '../../../../sources/project-harness/core/skills/harness-update/evals/case-21_state_missing_body_exists.md'), 'utf8')
  for (const text of [missing, update, read('skills/harness-update/references/procedures.md')]) {
    assert.match(text, /自動初期化を停止/)
    assert.match(text, /復元.*全量監査を提案/)
    assert.match(text, /非対話.*(?:中断|処置しない)/)
    assert.doesNotMatch(text, /HEAD での state 初期化を提案/)
  }
  for (const text of [missing, update]) assert.match(text, /別途承認.*確認済み SHA を記録/)
})

// 作業 ID を採れない場所の手順に書いた命令を、共通の資料（references/project.md）から取り出して、そのまま動かす。
const written = heading => new RegExp('^### ' + heading + '\\n[\\s\\S]*?^```sh\\n([\\s\\S]*?)^```', 'm').exec(readFileSync(join(plugin, 'references/project.md'), 'utf8'))[1].trim().split('\n')
const typed = (made, line, more) => {
  const { status, stdout, stderr } = spawnSync(bash, ['--noprofile', '--norc', '-c', line], { ...made.options, env: { ...made.env, ROOT: forward(made.root), ...more } })
  assert.equal(stderr, '', line)
  return { status, lines: stdout.split(/\r?\n/).filter(Boolean) }
}

test('Node.js を使えない環境で得る変更の一覧は、changes の product と同じ', () => {
  const made = project({ 'src/変える.js': '1\n', 'src/消す.js': '1\n', 'src/移す.js': '長い中身\n'.repeat(20), '.claude/references/旧い資料.md': '# 旧\n', '.claude/CLAUDE.md': '# 旧\n' })
  made.init()
  made.commit('harness')
  const BASE = made.state().last_synced_commit
  made.put('src/変える.js', '2\n')
  made.remove('src/消す.js')
  made.git('mv', 'src/移す.js', 'src/移した.js')
  made.put('src/足す.js', '消したものとは違う中身\n')
  made.remove('.claude/references/旧い資料.md')
  for (const file of ['.claude/CLAUDE.md', 'CLAUDE.md', 'AGENTS.md', '.gitignore', files.parent]) made.put(file, made.load(file) + '\n# 補足\n')
  made.commit('変更')
  const [ancestor, list] = written('変更の一覧を Git の命令で得る')
  assert.equal(typed(made, ancestor, { BASE }).status, 0)
  const found = typed(made, list, { BASE }).lines.map(line => line.split('\t')).map(([status, ...paths]) => ({ status: status[0], ...(paths[1] && { from: paths[0] }), path: paths.at(-1) }))
  assert.deepEqual(found, made.harness(['changes']).product)
  assert.equal(found.length, 4)
})

test('どのブランチにも残らないコミットを、同期の基準にできないと見分けられる', () => {
  // プルリクエストの検査用の取り出し。一時の統合コミットが、refs/pull/<番号>/merge だけにある。
  const origin = project({ 'src/a.js': 'a\n' })
  origin.git('checkout', '-q', '-b', 'feature')
  origin.put('src/b.js', 'b\n')
  origin.commit('feature')
  origin.git('checkout', '-q', 'example')
  origin.put('src/c.js', 'c\n')
  origin.commit('base')
  origin.git('checkout', '-q', '--detach')
  origin.git('merge', '-q', '--no-ff', '-m', 'Merge', 'feature')
  origin.git('update-ref', 'refs/pull/1/merge', 'HEAD')
  origin.git('checkout', '-q', 'example')
  const clone = (name, ref) => {
    const root = join(home, name)
    origin.git('clone', '-q', origin.root, root)
    const made = open(root, home)
    made.git('fetch', '-q', 'origin', '+refs/pull/1/merge:refs/remotes/pull/1/merge')
    if (ref) { made.git('checkout', '-q', '--detach', ref); made.git('branch', '-q', '-D', 'example') }
    return made
  }
  const [remotes, reached] = written('同期の基準にできるコミットか')
  for (const [name, ref, usable] of [['検査用の取り出し', 'refs/remotes/pull/1/merge', false], ['ブランチの先頭', 'origin/example', true], ['先頭の 1 つ前', 'origin/example~1', true]]) {
    const made = clone(name, ref)
    assert.deepEqual(typed(made, remotes).lines, ['origin'])
    assert.equal(typed(made, reached).lines.length > 0, usable, name)
  }
  // 見分けずに書くと、その場の検査は通り、ブランチに入れた後で止まる。
  const made = open(join(home, '検査用の取り出し'), home), branch = clone('取り込んだブランチ')
  made.harness(['init', '--host', 'both', '--apply'])
  assert.equal(made.harness(['check', '--host', 'both']).drift, 0)
  for (const path of ['.agent', '.gitignore', ...entries.both]) cpSync(made.at(path), branch.at(path), { recursive: true })
  branch.commit('文書')
  branch.harness(['check', '--host', 'both'], /Unreachable baseline/)
})

test('コミットの無いリポジトリでは git status で分からない書き換えを、始めた時刻より新しいファイルで見分けられる', () => {
  const root = join(home, '書いたもの')
  mkdirSync(root)
  const made = open(root, home)
  made.git('init', '-q', '-b', 'example')
  for (const file of ['src/そのまま.js', 'src/変わる.js']) { made.put(file, '1\n'); utimesSync(made.at(file), new Date('2026-01-01'), new Date('2026-01-01')) }
  const before = made.git('status', '--porcelain')
  const [now, list] = written('書いたファイルを確かめる')
  const [started] = typed(made, now).lines
  made.put('src/変わる.js', '2\n')
  assert.equal(made.git('status', '--porcelain'), before)
  made.put('.agent/project.md', '# 索引\n')
  const seen = typed(made, list.replace('<控えた時刻>', started)).lines.map(path => path.slice(forward(root).length + 1))
  assert.deepEqual(seen.sort(), ['.agent/project.md', 'src/変わる.js'])
})

test('守りを 1 つ外した写しは、違う答えになる', () => {
  const copy = (name, from, to) => changedPlugin(home, name, [['harness.mjs', from, to]])
  // 同じ案件を、写しのスクリプトで調べる。
  const using = (made, tools) => open(made.root, home, tools)
  const skip = ['init', '--host', 'both', '--gitignore', 'skip']
  const made = project({ '.gitignore': '*.tmp\n' })
  assert.equal(made.harness(skip).ignored, false)
  assert.ok(!Object.hasOwn(using(made, copy('silent', '!covered(/./) && { ignored: false }', 'false')).harness(skip), 'ignored'))
  assert.ok(!made.harness(skip).files.includes('.gitignore'))
  assert.ok(using(made, copy('deaf', "(values.gitignore !== 'skip' && !covered(ours, '-v'))", "!covered(ours, '-v')")).harness(skip).files.includes('.gitignore'))
  // 未除外で止めていた前の動きに戻すと、断った案件の検査が失敗する。
  made.init(skip.slice(1))
  made.commit('harness')
  assert.equal(made.harness(['check', '--host', 'both']).drift, 0)
  using(made, copy('strict', '!covered(/./) && { ignored: false }', "assert(covered(/./), 'Missing rule')")).harness(['check', '--host', 'both'], /Missing rule/)
  made.put(local + 'note.md', 'mock')
  made.git('add', '-f', '--', local + 'note.md')
  const check = ['check', '--host', 'both']
  made.harness(check, /Tracked local data/)
  using(made, copy('tracked', "  assert(!tracked.stdout, 'Tracked local data')\n", '')).harness(check)
  // 作業領域の全体だけを尋ねると、一部だけ取り消した案件を「除外されている」と答える。
  const part = project({ '.gitignore': `${rule}*\n!${rule}work/\n` })
  assert.equal(part.harness(skip).ignored, false)
  assert.ok(!Object.hasOwn(using(part, copy('whole', "ignored('work/', ...task, 'plugins/', 'plugins/x/x') ?? ", '')).harness(skip), 'ignored'))
  // フォルダだけを尋ねると、空白だけの行に当たって、「除外されている」と答える。
  const blank = project({ '.gitignore': '  \n' })
  assert.equal(blank.harness(skip).ignored, false)
  assert.ok(!Object.hasOwn(using(blank, copy('folders', "ignored('work/', ...task, 'plugins/', 'plugins/x/x')", "ignored('work/', 'plugins/')")).harness(skip), 'ignored'))
  const hidden = project({ '.gitignore': '/.agent/\n' })
  hidden.harness(['init', '--host', 'both'], /Review ignore rules/)
  using(hidden, copy('shared', "assert(status === 1, 'Review ignore rules: '", "assert(true, 'Review ignore rules: '")).harness(['init', '--host', 'both'])
})
