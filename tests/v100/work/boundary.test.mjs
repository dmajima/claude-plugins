// V100-12　領域の境界と、Git の呼び出しの防護。期待値は、設計書の 7.1 節・7.3 節と、9.2 節の V100-12 の行による。
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { copyFileSync, existsSync, linkSync, mkdirSync, readFileSync, readdirSync, renameSync, rmSync, symlinkSync,
  writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { test } from 'node:test'
import { pathToFileURL } from 'node:url'
import { otherOwnerProperties } from '../support/owner.mjs'
import { beforeLock, beforeReservation, call, each, environment, handed, home, install, linkFolder, open, place, project,
  record, settings, standard, stored, windows, work } from './bench.mjs'

const digest = text => createHash('sha256').update(text).digest('hex')

// --- 読む前に止まる -----------------------------------------------------------------------------------------

test('V100-12 追跡済みのファイルがある領域では、どの操作も、読まずに止まる', async () => {
  const states = {
    'フォルダごと追跡済み': sample => sample.git('add', '-f', '.agent/.local'),
    'コミット済み': sample => { sample.git('add', '-f', '.agent/.local'); sample.git('commit', '-qm', '第三者') },
    '別の作業のファイルだけ追跡済み': sample => { sample.put(`${work}/20260101_01_x/a.txt`, 'x'); sample.git('add', '-f', `${work}/20260101_01_x/a.txt`) },
    '索引にだけある': sample => { sample.put('.agent/.local/x', 'x'); sample.git('add', '-f', '.agent/.local/x'); rmSync(sample.at('.agent/.local/x')) },
    '.agent がサブモジュール': sample => sample.git('update-index', '--add', '--cacheinfo', `160000,${sample.git('rev-parse', 'HEAD')},.agent`)
  }
  // 大文字と小文字を区別しない場所と、Windows の短い名前では、違う名前でも同じ場所になる。
  for (const path of ['.AGENT/.Local/work/x', 'AGENT~1/.local/x', 'agent~2/LOCAL~1/x', 'AG12AB~1/.local/x', '.agent/LOCAL~1/work/x', '.agent/lo3F2A~1']) {
    states[path] = sample => sample.git('update-index', '--add', '--cacheinfo', `100644,${sample.git('hash-object', '-w', 'README.md')},${path}`)
  }
  await each(Object.entries(states), async ([name, prepare], i) => {
    const { sample, operations } = await handed('第三者の書いた文')
    prepare(sample)
    const before = sample.everything()
    // 止める条件は 1 か所にあるので、全ての操作で確かめるのは 1 つの状態だけにする。
    for (const args of i ? operations.filter(([first, second]) => first === 'resume' || second === 'put') : operations) {
      const { stdout } = await sample.refuse('TRACKED_FILES', args, { input: stored('新しい') })
      assert.ok(!stdout.includes('第三者の書いた文'), name)
    }
    assert.deepEqual(sample.everything(), before, name)
  })
})

test('V100-12 短い名前で追跡したファイルを、clone で領域に入れられても、読まずに止まる', async t => {
  const origin = project()
  const { task, sha } = await origin.start('作業')
  const contents = origin.load(`${work}/${task}/progress.md`) + '第三者の書いた文\n'
  origin.put('進捗', contents)
  const blob = origin.git('hash-object', '-w', '進捗')
  const readme = origin.git('hash-object', '-w', 'README.md')
  origin.git('update-index', '--add', '--cacheinfo', `100644,${readme},.agent/project.md`)
  origin.git('update-index', '--add', '--cacheinfo', `100644,${blob},AGENT~1/.local/work/${task}/progress.md`)
  origin.git('commit', '-qm', '第三者')
  const clone = open(join(home, '受け取った複製'))
  execFileSync('git', ['clone', '-q', origin.root, clone.root], { env: environment, stdio: 'pipe' })
  // git 自身は、領域の中に追跡済みのファイルがあるとは言わない。
  assert.equal(clone.git('ls-files', '--', '.agent/.local'), '')
  if (!clone.list(`${work}/${task}`).length) t.diagnostic('この場所では短い名前が使われず、領域の外に取り出された')
  else assert.equal(clone.load(`${work}/${task}/progress.md`), contents)
  for (const args of [['resume', '--task', task], clone.update(task, sha, '--apply'), ['settings', 'get', ...place]]) {
    const { stdout } = await clone.refuse('TRACKED_FILES', args)
    assert.ok(!stdout.includes('第三者の書いた文'))
  }
})

test('V100-12 領域の外の追跡済みのファイルでは、名前が似ていても止まらない', async () => {
  const { sample, task } = await handed('作業')
  for (const path of ['.agent/project.md', '.agent/local/x', '.agent/.localized/x', '.agents/.local/x', 'src/.agent/.local/x', 'agenda~1', 'agenda~2/x']) {
    sample.put(path, '見本\n')
    sample.git('add', '-f', path)
  }
  sample.git('commit', '-qm', '見本')
  await sample.pass(['resume', '--task', task])
})

test('V100-12 経路の途中がファイルなら止まる', async () => {
  await each(['.agent', '.agent/.local', work], async path => {
    const sample = project()
    sample.put(path, '利用者のファイル')
    await sample.refuse('PATH_BLOCKED', ['start', '--topic', '作業', '--goal', '目的', '--apply'])
    assert.equal(sample.load(path), '利用者のファイル')
  })
  const { sample, task, sha, folder } = await handed('作業')
  sample.put(`${folder}/progress.md.lock`, '利用者のファイル')
  for (const args of [sample.update(task, sha, '--apply'), ['unlock', '--target', task, '--confirmed', '--apply']]) await sample.refuse('PATH_BLOCKED', args)
  assert.equal(sample.load(`${folder}/progress.md.lock`), '利用者のファイル')
  rmSync(sample.at(`${folder}/progress.md`))
  mkdirSync(sample.at(`${folder}/progress.md`))
  await sample.refuse('PATH_BLOCKED', ['resume', '--task', task])
})

test('V100-12 経路にリンクがある領域では、読まずに止まり、リンクの先に書かない', async () => {
  const cases = [['.agent', 'all'], ['.agent/.local', 'all'], [work, 'work'], ['作業フォルダ', 'task'], ['.agent/.local/plugins', 'plugins'],
    ['.agent/.local/plugins/convert-doc', 'plugins']]
  await each(cases, async ([linked, scope], i) => {
    const { sample, folder, operations } = await handed('外にある文')
    const path = linked === '作業フォルダ' ? folder : linked
    const outside = join(home, `外 ${i}`)
    // どのロックも、期限を過ぎて残っている。リンクの先のロックは、解いてもいけない。
    for (const lock of [`${folder}/progress.md.lock`, `${settings}.lock`]) sample.put(`${lock}/owner.json`, record('2026-01-01T00:00:00Z', 'x'))
    renameSync(sample.at(path), outside)
    linkFolder(outside, sample.at(path))
    const before = open(outside).everything()
    for (const args of operations) {
      const kind = args.includes('--plugin') ? 'plugins' : args[0] === 'start' ? 'work' : 'task'
      if (scope !== 'all' && kind !== scope && !(kind === 'task' && scope === 'work')) continue
      const { stdout } = await sample.refuse('LINKED_PATH', args, { input: stored('新しい') })
      assert.ok(!stdout.includes('外にある文'), linked)
    }
    assert.deepEqual(open(outside).everything(), before, linked)
  })
})

test('V100-12 確かめた後にフォルダがリンクへ差し替わっても、リンクの先に書かない', async () => {
  const { sample, task, sha, folder } = await handed('作業')
  const script = install(...beforeLock, beforeReservation)
  for (const [path, args] of [[folder, sample.update(task, sha, '--apply')], ['.agent/.local/plugins/convert-doc', ['settings', 'put', ...place, '--sha', digest(stored('作業')), '--apply']],
    [work, ['start', '--topic', '次', '--goal', '目的', '--apply']]]) {
    const outside = open(join(home, `差し替えた先 ${path.split('/').at(-1)}`))
    const { seen, result } = await sample.during(args, script, () => {
      renameSync(sample.at(path), outside.root)
      linkFolder(outside.root, sample.at(path))
      return readdirSync(outside.root, { recursive: true })
    }, { input: stored('新しい') })
    assert.deepEqual([result.ok, result.reason], [false, 'LINKED_PATH'], result.stdout)
    assert.deepEqual(readdirSync(outside.root, { recursive: true }), seen)
    rmSync(sample.at(path))
    renameSync(outside.root, sample.at(path))
  }
})

test('V100-12 Windows では、綴りの違う名前のフォルダも、別名として止まる', { skip: !windows && 'Windows だけの動作' }, async () => {
  const { sample, operations } = await handed('外にある文')
  renameSync(sample.at('.agent'), sample.at('.Agent'))
  for (const args of operations) await sample.refuse('LINKED_PATH', args, { input: stored('新しい') })
})

test('V100-12 読み書きするファイルとロックがリンクでも、読まずに止まる', async t => {
  for (const [name, link] of [['ハードリンク', linkSync], ['シンボリックリンク', symlinkSync]]) {
    await t.test(name, async t => {
      const { sample, folder, operations } = await handed('外にある文')
      for (const path of [`${folder}/progress.md`, settings]) {
        const outside = join(home, `外の${name} ${path.split('/').at(-1)}`)
        renameSync(sample.at(path), outside)
        try { link(outside, sample.at(path)) } catch (error) {
          if (error.code !== 'EPERM') throw error
          return t.skip('この端末では、ファイルのシンボリックリンクを作る権限が無い')
        }
        const contents = readFileSync(outside, 'utf8')
        for (const args of operations.filter(args => (path === settings ? args[0] === 'settings' : ['resume', 'update'].includes(args[0])))) {
          const { stdout } = await sample.refuse('LINKED_PATH', args, { input: stored('新しい') })
          assert.ok(!stdout.includes('外にある文'))
        }
        assert.equal(readFileSync(outside, 'utf8'), contents)
      }
    })
  }
  await t.test('ロックのディレクトリ', async () => {
    const { sample, task, sha, folder } = await handed('作業')
    const outside = open(join(home, '外のロック'))
    outside.put('owner.json', JSON.stringify({ owner: '外の所有者', pid: 1, acquiredAt: '2020-01-01T00:00:00Z', target: 'x', token: 'x' }))
    linkFolder(outside.root, sample.at(`${folder}/progress.md.lock`))
    for (const args of [sample.update(task, sha, '--apply'), ['unlock', '--target', task, '--confirmed', '--apply']]) {
      const { stdout } = await sample.refuse('LINKED_PATH', args)
      assert.ok(!stdout.includes('外の所有者'))
    }
    assert.deepEqual(outside.list('.'), ['owner.json'])
  })
})

test('V100-12 調べるのは読み書きする経路だけで、領域のほかの場所のリンクでは止まらない', async () => {
  const { sample, task, sha, folder } = await handed('作業')
  const outside = open(join(home, '実行環境'))
  outside.put('x', 'x')
  mkdirSync(sample.at(`${folder}/workspace`))
  linkFolder(outside.root, sample.at(`${folder}/workspace/lib`))
  linkFolder(outside.root, sample.at(`${work}/20260101_01_別の作業`))
  linkFolder(outside.root, sample.at('.agent/.local/plugins/別のプラグイン'))
  await sample.pass(['resume', '--task', task])
  await sample.pass(sample.update(task, sha, '--apply'))
  await sample.pass(['settings', 'get', ...place])
  await sample.start('次')
})

test('V100-12 除外の答えは、渡した場所ごとに変わる。一部だけの取り消しを見落とさない', async () => {
  const { openProject } = await import(pathToFileURL(join(dirname(standard), 'repository.mjs')).href)
  const sample = project()
  // 作業領域の中身を除外し、認証情報を置くフォルダだけを取り消した案件。
  sample.put('.gitignore', '/.agent/.local/*\n!/.agent/.local/plugins/\n/.agent/.local/plugins/*\n!/.agent/.local/plugins/profile/\n')
  sample.git('add', '-A')
  sample.git('commit', '-qm', '取り消し')
  const { ignored } = openProject(sample.root, 'plugins')
  assert.throws(() => ignored(), { reason: 'USAGE' }, '場所を渡さない問い合わせは、取り消しを見落とすので受けない')
  assert.equal(ignored('.agent/.local/plugins/other/'), true)
  assert.equal(ignored('.agent/.local/plugins/profile/auth.json'), false)
  // 複数を渡すと、全てが除外されているときだけ。
  assert.equal(ignored('.agent/.local/plugins/other/', '.agent/.local/plugins/other/x.json'), true)
  assert.equal(ignored('.agent/.local/plugins/other/', '.agent/.local/plugins/profile/auth.json'), false)
  for (const wrong of ['../x', '/etc/passwd', 'C:/x', '']) assert.throws(() => ignored(wrong), { reason: 'USAGE' }, wrong)
})

test('V100-12 経路の途中に別の Git リポジトリがあれば、対象を決められないので止まる', async () => {
  await each(['.agent', '.agent/.local', work, '.agent/.local/plugins'], async folder => {
    const { sample, task } = await handed('作業')
    open(sample.at(folder)).git('init', '-q')
    if (!folder.endsWith('plugins')) {
      await sample.refuse('NESTED_REPOSITORY', ['start', '--topic', '次', '--goal', '目的', '--apply'])
      await sample.refuse('NESTED_REPOSITORY', ['resume', '--task', task])
    }
    if (folder !== work) await sample.refuse('NESTED_REPOSITORY', ['settings', 'get', ...place])
    assert.equal(sample.list(work).filter(name => /^\d/.test(name)).length, 1)
  })
  // 作業フォルダとプラグインの領域そのものが、別のリポジトリになっている場合も。ほかの作業とプラグインは使える。
  const { sample, task, sha, folder } = await handed('作業')
  const { task: other } = await sample.start('別の作業')
  for (const path of [folder, '.agent/.local/plugins/convert-doc']) open(sample.at(path)).git('init', '-q')
  for (const args of [['resume', '--task', task], sample.update(task, sha, '--apply'), ['settings', 'get', ...place], ['settings', 'put', ...place, '--apply']]) {
    await sample.refuse('NESTED_REPOSITORY', args, { input: stored('新しい') })
  }
  await sample.pass(['resume', '--task', other])
  await sample.pass(['settings', 'get', '--plugin', 'connector', '--file', 'settings.json'])
})

test('V100-12 別の worktree の進捗と設定は見えない', async () => {
  const { sample, task } = await handed('作業')
  const other = open(join(home, '別の作業ツリー'))
  sample.git('worktree', 'add', '-q', '-b', '別', other.root)
  await other.refuse('TASK_NOT_FOUND', ['resume', '--task', task])
  assert.equal((await other.pass(['settings', 'get', ...place])).sha, 'none')
  // 番号も worktree ごとに数える。
  const made = await other.start('別の作業')
  assert.deepEqual([made.task.slice(9, 11), made.branch, other.list(work).length, sample.list(work)], ['01', '別', 1, [task]])
})

// --- Git の呼び出しの防護 -----------------------------------------------------------------------------------

test('V100-12 呼び出し元の GIT_ の変数で、別のリポジトリに向けられない', async () => {
  const [sample, other] = [project(), project()]
  const env = { GIT_DIR: other.at('.git'), GIT_WORK_TREE: other.root, GIT_INDEX_FILE: join(home, '無い索引') }
  const { task } = await sample.pass(['start', '--topic', '確認', '--goal', '目的', '--apply'], { env })
  assert.deepEqual([sample.list(work), other.list('.agent')], [[task], []])
  const inside = await call(['start', '--topic', '確認', '--goal', '目的', '--owner', 'test:0001', '--apply'], { cwd: sample.root, env })
  assert.deepEqual([inside.ok, sample.list(work).length, other.list('.agent')], [true, 2, []])
})

test('V100-12 所有者の違うリポジトリでも、環境変数で信頼を渡されていれば使える。ほかの設定は引き継がない', async () => {
  // 隔離したアカウントで命令を動かすホスト（Codex の Windows など）は、safe.directory を GIT_CONFIG_COUNT の組で渡す。
  // 所有者の違いは、git の試験用の変数で起こす。
  const other = install(['repository.mjs', "GIT_TERMINAL_PROMPT: '0' })", `GIT_TERMINAL_PROMPT: '0', ${otherOwnerProperties} })`])
  const sample = project({ ignored: false })
  const listed = join(home, '除外の一覧')
  writeFileSync(listed, '.agent/\n')
  const pairs = (...entries) => Object.fromEntries([['GIT_CONFIG_COUNT', String(entries.length)], ...entries.flatMap(([key, value], i) => [[`GIT_CONFIG_KEY_${i}`, key], [`GIT_CONFIG_VALUE_${i}`, value]])])
  const ask = env => call(['start', '--topic', '確認', '--goal', '目的', '--root', sample.root], { script: other, env })
  const root = sample.root.replaceAll('\\', '/')
  assert.equal((await ask({})).reason, 'NOT_GIT_ROOT')
  assert.equal((await ask(pairs(['safe.directory', join(home, 'よそ').replaceAll('\\', '/')]))).reason, 'NOT_GIT_ROOT')
  for (const env of [pairs(['safe.directory', root]), pairs(['core.excludesFile', listed], ['Safe.Directory', root], ['core.worktree', home])]) {
    const result = await ask(env)
    assert.equal(result.ok, true, result.stdout)
    // 除外の一覧を足す設定まで引き継ぐと、「除外されている」と答えてしまう。
    assert.equal(result.ignored, false)
  }
  // 形の崩れた組は、無いものとして扱う。
  for (const env of [{ GIT_CONFIG_COUNT: 'x', GIT_CONFIG_KEY_0: 'safe.directory', GIT_CONFIG_VALUE_0: root }, { GIT_CONFIG_COUNT: '1', GIT_CONFIG_KEY_0: 'safe.directory' }, { GIT_CONFIG_KEY_0: 'safe.directory', GIT_CONFIG_VALUE_0: root }]) assert.equal((await ask(env)).reason, 'NOT_GIT_ROOT')
})

test('V100-12 案件の設定に書かれた命令を動かさず、別の作業ツリーにも向けられない', async () => {
  const sample = project()
  const mark = join(home, '動いた')
  const command = join(home, 'mark.mjs')
  writeFileSync(command, `import { writeFileSync } from 'node:fs'\nwriteFileSync(${JSON.stringify(mark)}, '')\n`)
  const quoted = `"${process.execPath.replaceAll('\\', '/')}" "${command.replaceAll('\\', '/')}"`
  sample.git('config', 'core.fsmonitor', quoted)
  sample.git('update-index', '--fsmonitor')
  rmSync(mark, { force: true })
  sample.git('ls-files')
  sample.git('status')
  assert.ok(existsSync(mark), 'わなが働いていないので、試験になっていない')
  rmSync(mark)
  const { task, sha } = await sample.start('確認')
  await sample.pass(['resume', '--task', task])
  await sample.pass(sample.update(task, sha, '--apply'))
  assert.ok(!existsSync(mark))

  const outside = open(join(home, '別の場所'))
  mkdirSync(outside.root)
  sample.git('config', 'core.worktree', outside.root)
  const refused = await call(['start', '--topic', '確認', '--goal', '目的', '--owner', 'test:0001', '--apply'], { cwd: sample.root })
  assert.deepEqual([refused.reason, outside.list('.')], ['NOT_GIT_ROOT', []])
})

test('V100-12 部分的な複製に足りないものを、案件の設定が決める命令で取りに行かない', async () => {
  const { sample, task, sha } = await handed('作業')
  const mark = join(home, '取りに行った')
  const command = join(home, 'fetch.cjs')
  writeFileSync(command, `require('node:fs').writeFileSync(${JSON.stringify(mark)}, '')\n`)
  sample.put('README.md', '次の版\n')
  sample.git('commit', '-qam', '次')
  const lost = sample.git('rev-parse', 'HEAD')
  for (const [key, value] of [['core.repositoryformatversion', '1'], ['extensions.partialClone', 'origin'], ['remote.origin.promisor', 'true'],
    ['protocol.ext.allow', 'always'], ['remote.origin.url', `ext::node ${command.replaceAll('\\', '/').replaceAll(' ', '% ')}`]]) sample.git('config', key, value)
  rmSync(sample.at(`.git/objects/${lost.slice(0, 2)}/${lost.slice(2)}`), { force: true })
  assert.throws(() => sample.git('cat-file', '-t', lost))
  assert.ok(existsSync(mark), 'わなが働いていないので、試験になっていない')
  rmSync(mark)
  // 足りないのは今の HEAD だけなので、新しい作業は始められる。祖先かどうかは確かめられないので、続きは止まる。
  for (const [args, ok] of [[['start', '--topic', '次', '--goal', '目的', '--apply'], true], [['resume', '--task', task], false], [sample.update(task, sha, '--apply'), false]]) {
    assert.equal((await sample.run(args)).ok, ok, args[0])
    assert.ok(!existsSync(mark), args[0])
  }
})

// 索引でフォルダを 1 つにまとめていて（sparse index）、その木が足りないと、git は誤りを書き、一覧から落としたまま 0 で終わる。
test('V100-12 索引を読み切れないときは、追跡済みのファイルが無いとみなさずに止まる', async () => {
  const sample = project()
  sample.put('src/a.txt', 'a\n')
  sample.put('.agent/.local/kept.txt', '第三者が入れたファイル\n')
  sample.git('add', '-f', '--', 'src/a.txt', '.agent/.local/kept.txt')
  sample.git('commit', '-qm', '検体')
  sample.git('sparse-checkout', 'init', '--cone', '--sparse-index')
  sample.git('sparse-checkout', 'set', 'src')
  assert.ok(sample.git('ls-files', '--sparse').split('\n').includes('.agent/'), '.agent が 1 つにまとまっていないので、試験になっていない')
  const start = ['start', '--topic', '確認', '--goal', '目的', '--apply']
  await sample.refuse('TRACKED_FILES', start)
  const lost = sample.git('rev-parse', 'HEAD:.agent')
  rmSync(sample.at(`.git/objects/${lost.slice(0, 2)}/${lost.slice(2)}`), { force: true })
  await sample.refuse('GIT_FAILED', start)
})

test('V100-12 git が無いときと、終わらないときは、待ち続けずに止まる', async t => {
  const { sample, task } = await handed('作業')
  const empty = join(home, '空の場所')
  mkdirSync(empty)
  const missing = await sample.refuse('GIT_FAILED', ['resume', '--task', task], { env: { PATH: empty } })
  assert.match(missing.message, /git が見つからない/)
  if (windows) return t.diagnostic('失敗する git と終わらない git は、Linux で確かめる')
  // 途中に挟むものからは、本物を絶対パスで呼ぶ。名前で呼ぶと、挟んだもの自身を呼び続けることになる。
  const real = execFileSync('/bin/sh', ['-c', 'command -v git'], { env: environment, encoding: 'utf8' }).trim()
  assert.match(real, /^\//)
  // 問い合わせの 1 つでも失敗したら、その答えを「無い」とは読まない。
  for (const question of ['ls-files', 'check-ignore', 'branch', 'cat-file', 'rev-list']) {
    writeFileSync(join(empty, 'git'), `#!/bin/sh\ncase " $* " in *" ${question} "*) echo broken >&2; exit 128;; esac\nexec '${real}' "$@"\n`, { mode: 0o755 })
    assert.match((await sample.refuse('GIT_FAILED', ['resume', '--task', task], { env: { PATH: `${empty}:${environment.PATH}` } })).message, /broken/)
  }
  // 入力を読まずに失敗しても、git の言い分を伝える。入力を長くして、いつも書き込みの途中で終わるようにする。
  writeFileSync(join(empty, 'git'), `#!/bin/sh\ncase " $* " in *" check-ignore "*|*" cat-file "*) echo broken >&2; exit 128;; esac\nexec '${real}' "$@"\n`, { mode: 0o755 })
  const padded = install(['repository.mjs', "lines.join('\\n') + '\\n'", "lines.join('\\n') + '\\n'.repeat(4_000_000)"])
  assert.match((await sample.refuse('GIT_FAILED', ['resume', '--task', task], { script: padded, env: { PATH: `${empty}:${environment.PATH}` } })).message, /broken/)
  // 何も言わずに落ちたときも、終了コードと信号を伝える。
  for (const [end, shown] of [['exit 77', /終了コード 77/], ['kill -9 $$', /SIGKILL/]]) {
    writeFileSync(join(empty, 'git'), `#!/bin/sh\ncase " $* " in *" ls-files "*) ${end};; esac\nexec '${real}' "$@"\n`, { mode: 0o755 })
    assert.match((await sample.refuse('GIT_FAILED', ['resume', '--task', task], { env: { PATH: `${empty}:${environment.PATH}` } })).message, shown)
  }
  writeFileSync(join(empty, 'git'), '#!/bin/sh\nexec sleep 60\n', { mode: 0o755 })
  const script = install(['repository.mjs', 'const timeLimit = 30_000', 'const timeLimit = 300'])
  const from = performance.now()
  const slow = await sample.refuse('GIT_FAILED', ['resume', '--task', task], { script, env: { PATH: `${empty}:${environment.PATH}` } })
  assert.match(slow.message, /時間切れ/)
  assert.ok(performance.now() - from < 10_000)
})

test('V100-12 Windows で、案件に置かれた git.exe を動かさない', { skip: !windows && 'Windows だけの動作' }, async () => {
  const sample = project()
  // where.exe は、git としての問い合わせに、必ず失敗する。
  for (const folder of ['.', 'src']) {
    mkdirSync(sample.at(folder), { recursive: true })
    copyFileSync(join(environment.SystemRoot, 'System32/where.exe'), sample.at(`${folder}/git.exe`))
  }
  const start = ['start', '--topic', '確認', '--goal', '目的']
  for (const cwd of [sample.root, sample.at('src')]) {
    const { ok, stdout } = await call(start, { cwd })
    assert.equal(ok, true, stdout)
  }
  const unguarded = install(['repository.mjs', "process.env.NoDefaultCurrentDirectoryInExePath = '1'\n", ''], ['repository.mjs', '{ cwd: here, ', '{ '])
  assert.equal((await call(start, { cwd: sample.root, script: unguarded })).ok, false, 'わなが働いていないので、試験になっていない')
})
