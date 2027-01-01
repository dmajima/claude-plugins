// commit 前の版の照合（V100-07 のうち、実機を使わない部分）。検出する形としない形は、設計書 6.4 節の決まりから書いたもの。
// 次の 2 つは、利用者の決定（2026-12-26 の D6・D7）で、設計書 6.2 節の文面から変えた。
//   新構成のプラグインは、公開の枝がある限り、そこにある版より上かだけを見る。HEAD から上がっているかは見ない。
//   同じ命令に git add があれば、作業中の内容を見る。
import assert from 'node:assert/strict'
import { existsSync } from 'node:fs'
import { join } from 'node:path'
import { test } from 'node:test'
import { ask, each, former, forward, fresh, hook, hosts, mixed, module, Repository, shell, targets, version, ways, windows } from './lib.mjs'

const { findCommit } = await module('commit-command.mjs')

const stale = count => `[extension-toolkit:commit-check] commit の直前の照合で、変更のあるプラグインの版が、比較の基準から上がっていなかった（VERSION_NOT_RAISED ${count} 件）。` +
  '比較の基準は、新構成では公開の枝（origin/main、無ければ main、それも無ければ HEAD）の版、旧構成では HEAD の版。' +
  '版の更新は、続く commit にも含められる。対応するスキルは plugin-toolkit。'
const message = lines => `"$(cat <<'EOF'\n${lines}\nEOF\n)"`

// [命令, 比べるもの, 絞り込むパス]
const detected = {
  bash: [
    ['git commit', 'index'],
    ['git  commit\t-m x', 'index'],
    ['git commit -m "document --all option"', 'index'],
    ["git commit --message 'note -a and --'", 'index'],
    ['git commit -mminor', 'index'],
    ['git commit -m --all', 'index'],
    ['git commit -S -m signed', 'index'],
    ['git commit -Sabcdef -m x', 'index'],
    ['git commit -uno -m x', 'index'],
    ['git commit --amend --no-edit', 'index'],
    ['git commit --amend -C HEAD', 'index'],
    ['git commit --fixup HEAD~1', 'index'],
    ['git commit --author "A <a@example.invalid>" --date now -m x', 'index'],
    ['git commit -F message.txt', 'index'],
    ["git commit -F - <<'EOF'\nsubject -a file.txt\nEOF", 'index'],
    [`git commit -m ${message('feat: it\'s "quoted" -a\n\n- git commit -am\n- (a) `b` $HOME')}`, 'index'],
    ['git commit -m "a\nb -a"', 'index'],
    ['git commit -m "it is \\"x\\" -a"', 'index'],
    ["git commit -m $'it\\'s -a'", 'index'],
    ['git commit -m "$(date) -a"', 'index'],
    ['git commit -m x > log.txt 2>&1', 'index'],
    ['git commit -m x &> log.txt', 'index'],
    ['git commit -m x # -a', 'index'],
    ['git \\\n  commit -m x', 'index'],
    ['git commit -m x && git add -A', 'index'], // commit の後の git add は、関わらない
    ['echo "git add -A" && git commit -m x', 'index'],
    ['git add -A && git commit -m x && git push', 'worktree'],
    ['git add plugins/a; git status; git commit -m "x -a"', 'worktree'],
    ['(git stage .) && git commit -am x', 'worktree'],
    ['git add . && git commit -m x plugins/a', 'worktree', ['plugins/a']],
    ['npm test; git commit -m x', 'index'],
    ['git commit -m x|cat', 'index'],
    ['GIT_EDITOR=true git commit', 'index'],
    ['timeout 60 git commit -m x', 'index'],
    ['if git commit -m x; then echo done; fi', 'index'],
    ['(git commit -m x)', 'index'],
    ['{ git commit -m x; }', 'index'],
    ['out=$(git commit -m x)', 'index'],
    ['out=`git commit -m x`', 'index'],
    ['/usr/bin/git commit -m x', 'index'],
    ['echo git commit', 'index'], // 引数として書かれた形は見分けない
    ['cat <<A <<-B\ngit commit -a\nA\n\tgit commit -a\n\tB\ngit commit -m x', 'index'],
    ['git commit -a', 'all'],
    ['git commit -am x', 'all'],
    ['git commit -qam "x"', 'all'],
    ['git commit --all -m "document option"', 'all'],
    ['git commit -m "text" -a', 'all'],
    ['git commit -m "$MESSAGE" -a', 'all'],
    ['git commit -m"$MESSAGE" -a', 'all'],
    // -i は、索引と、指定したパスの作業中の内容を commit する。
    ['git commit -i a.txt -m x', 'include', ['a.txt']],
    ['git commit --include a.txt -m x', 'include', ['a.txt']],
    ['git commit -im x a.txt "b c"', 'include', ['a.txt', 'b c']],
    ['git commit -i plugins/*.json -m x', 'all'],
    ['git add b.txt && git commit -i a.txt -m x', 'worktree'],
    ['git commit --pathspec-from-file=list.txt -m x', 'all'],
    ['git commit --pathspec-from-file list.txt -m x', 'all'],
    ['git commit -m x plugins/a/plugin.json', 'all', ['plugins/a/plugin.json']],
    ['git commit -m x -- plugins/a "plugins/b c"', 'all', ['plugins/a', 'plugins/b c']],
    ['git commit -S -m signed "plugins/a/plugin.json"', 'all', ['plugins/a/plugin.json']],
    ['git commit -o plugins/a -m x', 'all', ['plugins/a']],
    ['git commit --only plugins/a -m x', 'all', ['plugins/a']],
    // パターンと、値の決まらない語が混ざれば、絞り込まない。
    ['git commit -m x plugins/*.json', 'all'],
    ["git commit -m x ':/plugins'", 'all'],
    ['git commit -m x plugins/a "$FILE"', 'all'],
    ['git commit -m x {a,b}.txt', 'all'],
    ['git commit "$@"', 'all']
  ],
  powershell: [
    ['git commit -m "x"', 'index'],
    ["git commit -m 'it''s -a'", 'index'],
    ['git commit -m "say ""x"" -a"', 'index'],
    ['git commit -m "say `"x`" -a"', 'index'],
    ["git commit -m @'\nit's \"x\" -a\n'@", 'index'],
    ['git commit -m @"\nit\'s "x" $env:HOME -a\n"@', 'index'],
    ['git `\r\n  commit -m x', 'index'],
    ['& git commit -m x', 'index'],
    ['git.exe commit -m x', 'index'],
    ['C:\\tools\\git.exe commit -m x', 'index'],
    ['if (Test-Path a) { git commit -m x }', 'index'],
    ['git commit -m x *> log.txt', 'index'],
    ['<# git commit -a #> git commit -m x', 'index'],
    ['git add .; git commit -am x', 'worktree'],
    ['git add plugins; if ($?) { git commit -m x }', 'worktree'],
    ['git commit -m (Get-Content message.txt -Raw) -a', 'all'],
    ['git commit -m x plugins/a', 'all', ['plugins/a']],
    ['git commit -m x plugins\\a', 'all']
  ]
}
const ignored = {
  bash: [
    'git status', 'commit', 'git', 'echo "git commit -m x"', "echo 'git commit -m x'", 'echo "a \\" git commit"', 'bash -c "git commit -m x"',
    'git commit-tree HEAD^{tree} -m x', 'git commit-graph write', 'git commits', 'git log --grep commit', 'git show commit',
    'git -C other commit -m x', 'git -c user.name=x commit -m x', 'git --no-pager commit -m x', 'git "commit" -m x', '"git" commit -m x',
    'gc -m x', 'git ci -m x', 'legit commit', 'git-commit -m x', 'git\ncommit', 'git; commit', 'git | commit', 'git > commit',
    '# git commit -m x', 'echo x # git commit', "cat > run.sh <<'EOF'\ngit commit -am x\nEOF", 'cat <<-EOF\n\tgit commit\n\tEOF\necho done',
    'echo "$(git commit -m x)"', "git log -1 --format='%s' # commit", 'echo git\\ commit'
  ],
  powershell: [
    'Write-Output "git commit -m x"', "Write-Output 'git commit'", "@'\ngit commit -m x\n'@ | Set-Content run.ps1", '@"\ngit commit -m x\n"@ | Set-Content run.ps1',
    '# git commit -m x', '<#\ngit commit -m x\n#>', 'git commit-tree x', 'git -C other commit -m x', 'git `"commit`"', 'pwsh -Command "git commit -m x"'
  ]
}

for (const [syntax, forms] of Object.entries(detected)) {
  test(`V100-07 検出する git commit の形（${syntax}）`, () => {
    for (const [command, compare, paths = []] of forms) {
      const { moves, ...found } = findCommit(command, syntax === 'powershell') ?? {}
      assert.deepEqual([found, moves], [{ compare, paths }, []], command)
    }
  })
}
for (const [syntax, forms] of Object.entries(ignored)) {
  test(`V100-07 検出しない形（${syntax}）`, () => {
    for (const command of forms) assert.equal(findCommit(command, syntax === 'powershell'), null, command)
  })
}

test('V100-07 commit より前の cd を、読み取れる範囲でたどる', () => {
  const moves = (command, powershell = false) => findCommit(command, powershell).moves
  assert.deepEqual(moves('cd "a b" && make; cd c; git commit -m x'), ['a b', 'c'])
  assert.deepEqual(moves('(cd a && make); git commit -m x'), [])
  assert.deepEqual(moves('echo $(cd a; pwd); git commit -m x; cd b'), [])
  assert.deepEqual(moves('for d in a b; do cd "$d"; git commit -m x; done'), [null])
  for (const command of ['cd', 'cd -', 'cd ~/a', 'popd', 'cd $DIR', 'cd a*']) assert.deepEqual(moves(command + ' && git commit -m x'), [null], command)
  assert.deepEqual(moves('Set-Location -Path a; git commit -m x', true), ['a'])
  assert.deepEqual(moves('cd C:\\work\\repo; git commit -m x', true), ['C:\\work\\repo'])
  if (windows) assert.deepEqual(moves('cd /d/work/repo && cd /tmp && git commit -m x'), ['d:/work/repo', null])
})

// 索引と作業中の差がある状態。demo の Skill の変更は、どちらでも索引に入っている。
const change = 'sources/demo/core/skills/inspect/SKILL.md'
const manifest = 'sources/demo/core/plugin.json'
const branched = files => { const made = new Repository(undefined, files ?? mixed); made.git('checkout', '-q', '-b', 'work'); return made }
function staged(inIndex, inWorktree) {
  const repository = new Repository(undefined, mixed)
  repository.write({ [change]: '直した\n', [manifest]: version(inIndex) }).stage()
  return repository.write({ [manifest]: version(inWorktree) })
}
const said = async (host, repository, command, options = {}) => (await hook(host, 'commit-check', shell(repository.root, command, options.tool), options)).said
// 入口を通さない版。形の多い照合に使う。
const told = (repository, command) => ask('commit-check', repository.root, { command }).said

test('V100-07 索引だけ版が古いとき、通常の commit で知らせ、-a とパスの指定では知らせない', async () => {
  const repository = staged('1.2.0', '1.2.1')
  await each(hosts.flatMap(host => ways.map(way => [host, way])), async ([host, way]) => {
    for (const command of ['git commit -m "x"', 'git commit --amend --no-edit', `git commit -m ${message('x -a')}`]) assert.equal(await said(host, repository, command, { way }), stale(1), command)
    for (const command of ['git commit -am "x"', `git commit -m x ${manifest}`, 'git commit --all --amend --no-edit']) assert.equal(await said(host, repository, command, { way }), null, command)
  })
})

test('V100-07 索引だけ版が新しいとき、通常の commit では知らせず、-a とパスの指定で知らせる', async () => {
  const repository = staged('1.2.1', '1.2.0')
  await each(hosts, async host => {
    // -i は、索引の内容も commit する。
    for (const command of ['git commit -m "x"', 'git commit --amend --no-edit', `git commit -i ${change} -m x`]) assert.equal(await said(host, repository, command), null, command)
    for (const command of ['git commit -am "x"', `git commit -m x ${change}`, `git commit -i ${manifest} -m x`]) assert.equal(await said(host, repository, command), stale(1), command)
  })
})

test('V100-07 パスを指定した commit は、その commit に入る版で照合する', async () => {
  // 版は作業中だけで上げてある。commit に入らなければ、HEAD の版のまま残る。
  const repository = staged('1.2.0', '1.2.1')
  const cases = [
    [`git commit -m x ${change}`, stale(1)],
    [`git commit -o ${change} -m x`, stale(1)],
    ['git commit -m x sources/demo/core/skills', stale(1)],
    [`git add ${manifest} && git commit -m x ${change}`, stale(1)], // 索引に入れても、指定したパスだけが commit に入る
    [`git commit -i ${change} -m x`, stale(1)],
    [`git commit -m x ${change} ${manifest}`, null],
    [`git commit -i ${manifest} -m x`, null],
    ['git commit -m x sources/demo', null],
    ['git commit -m x .', null]
  ]
  for (const [command, expected] of cases) assert.equal(told(repository, command), expected, command)
  for (const host of hosts) assert.equal(await said(host, repository, `git commit -m x ${change}`), stale(1))
  // HEAD で上げてあれば、入っていなくてよい。
  const raised = staged('1.2.1', '1.2.1')
  raised.git('checkout', '-q', '-b', 'work')
  raised.commit().write({ [change]: 'また直した\n', [manifest]: version('1.2.0') })
  assert.equal(told(raised, `git commit -m x ${change}`), null)

  // 旧構成でも同じ。片方のマニフェストだけを commit すると、食い違いが残る。
  const both = ['plugins/both/.claude-plugin/plugin.json', 'plugins/both/.codex-plugin/plugin.json']
  const old = new Repository(undefined, former).write({ 'plugins/both/README.md': '直した\n', [both[0]]: version('3.0.1'), [both[1]]: version('3.0.1') })
  assert.equal(told(old, 'git commit -m x plugins/both/README.md'), stale(1))
  assert.match(told(old, `git commit -m x plugins/both/README.md ${both[0]}`), /VERSION_NOT_RAISED 1 件.*VERSION_MISMATCH 1 件/)
  assert.equal(told(old, 'git commit -m x plugins/both'), null)
})

test('V100-07 索引に入れていない変更は、通常の commit では照合しない', async () => {
  const repository = new Repository(undefined, mixed).write({ [change]: '直した\n' })
  await each(hosts, async host => {
    const { said: text, stderr } = await hook(host, 'commit-check', shell(repository.root, 'git commit -m x'))
    assert.deepEqual([text, stderr], [null, ''])
    assert.equal(await said(host, repository, 'git commit -am x'), stale(1))
  })
})

test('V100-07 同じ命令で git add をする commit では、索引に入れていない変更も照合する', async () => {
  const repository = new Repository(undefined, mixed).write({ 'sources/demo/core/references/新しい.md': '足した\n' })
  await each(hosts, async host => {
    assert.equal(await said(host, repository, 'git commit -m x'), null)
    assert.equal(await said(host, repository, 'git add -A && git commit -m x'), stale(1))
    assert.equal(await said(host, repository, 'git add -A && git commit -m x README.md'), null)
  })
  repository.write({ [manifest]: version('1.2.1') })
  for (const host of hosts) assert.equal(await said(host, repository, 'git add -A && git commit -m x'), null)
})

test('V100-07 公開の枝の版より上なら、HEAD から上がっていなくても知らせない', async () => {
  // 枝で 1 回上げた後の、2 回目からの commit。
  const repository = branched().write({ [change]: '直した\n', [manifest]: version('1.2.1') }).commit().write({ [change]: 'また直した\n' }).stage()
  for (const host of hosts) assert.equal(await said(host, repository, 'git commit -m x'), null)
  // 公開の枝が、先に同じ版まで進んだ。
  repository.git('checkout', '-q', '-f', 'main')
  repository.write({ [manifest]: version('1.2.1') }).commit()
  repository.git('checkout', '-q', 'work')
  repository.write({ [change]: 'また直した\n' }).stage()
  for (const host of hosts) assert.equal(await said(host, repository, 'git commit -m x'), stale(1))
  // origin/main があれば、手元の main より先に使う。
  repository.git('update-ref', 'refs/remotes/origin/main', 'main~1')
  assert.equal(await said('claude', repository, 'git commit -m x'), null)
})

test('V100-07 HEAD から上げても、公開の枝の版と同じか下なら知らせる', async () => {
  const repository = branched()
  repository.git('checkout', '-q', 'main')
  repository.write({ [manifest]: version('1.5.0') }).commit()
  repository.git('checkout', '-q', 'work')
  const cases = [['1.2.0', stale(1)], ['1.2.1', stale(1)], ['1.5.0', stale(1)], ['1.5.1', null]]
  for (const [raised, expected] of cases) {
    repository.write({ [change]: '直した\n', [manifest]: version(raised) }).stage()
    assert.equal(told(repository, 'git commit -m x'), expected, raised)
  }
  repository.write({ [manifest]: version('1.2.1') }).stage()
  for (const host of hosts) assert.equal(await said(host, repository, 'git commit -m x'), stale(1))
  // 公開の枝が無ければ、HEAD と比べる。
  repository.git('branch', '-q', '-D', 'main')
  for (const [raised, expected] of [['1.2.0', stale(1)], ['1.2.1', null]]) {
    repository.write({ [manifest]: version(raised) }).stage()
    assert.equal(told(repository, 'git commit -m x'), expected, raised)
  }
})

test('V100-07 まだ公開していないプラグインでは知らせず、取り込んだものは旧構成で公開した版とも比べる', async () => {
  const started = new Repository(undefined, former)
  started.git('checkout', '-q', '-b', 'work')
  const fresh = 'sources/fresh/core/plugin.json', moved = 'sources/solo/core/plugin.json'
  started.write({ 'sources/fresh/targets.json': targets('fresh'), [fresh]: version('0.1.0'), 'sources/solo/targets.json': targets('solo'), [moved]: version('1.0.0') }).stage()
  // 取り込む commit そのもの。solo は、旧構成で公開した 1.0.0 から上がっていない。
  for (const host of hosts) assert.equal(await said(host, started, 'git commit -m x'), stale(1))
  started.commit()
  started.write({ 'sources/fresh/core/README.md': 'x\n' }).stage()
  assert.equal(await said('claude', started, 'git commit -m x'), null)
  // 旧構成の solo は 1.0.0 で公開している。
  started.write({ 'sources/solo/core/README.md': 'x\n' }).stage()
  assert.equal(await said('claude', started, 'git commit -m x'), stale(1))
  started.write({ [moved]: version('2.0.0') }).stage().commit().write({ 'sources/solo/core/README.md': 'y\n' }).stage()
  assert.equal(await said('claude', started, 'git commit -m x'), null)
})

test('V100-07 Codex の命令は、OS のシェルの書き方で読む', async () => {
  const command = windows ? "git commit -m @'\nit's -a\n'@" : 'git commit -m "a \\" -a"'
  assert.equal(await said('codex', staged('1.2.0', '1.2.1'), command), stale(1))
})

test('V100-07 パスを指定した commit では、そのパスの変更だけを照合する', async () => {
  const repository = new Repository(undefined, mixed).write({ [change]: '直した\n', 'sources/other/core/README.md': '直した\n' })
  assert.equal(await said('claude', repository, 'git commit -am x'), stale(2))
  assert.equal(await said('claude', repository, 'git commit -m x sources/other'), stale(1))
  assert.equal(await said('claude', repository, 'git commit -m x README.md'), null)
  assert.equal((await hook('claude', 'commit-check', shell(repository.at('sources/other'), 'git commit -m x core/README.md'))).said, stale(1))
  assert.equal((await hook('claude', 'commit-check', shell(repository.at('sources'), 'git commit -m x .'))).said, stale(2))
})

test('V100-07 Claude Code の PowerShell の命令も照合し、対象でない道具では何もしない', async () => {
  const repository = staged('1.2.0', '1.2.1')
  assert.equal(await said('claude', repository, "git commit -m @'\nit's -a\n'@", { tool: 'PowerShell' }), stale(1))
  assert.equal(await said('claude', repository, "git commit -m 'x' -a", { tool: 'PowerShell' }), null)
  for (const host of hosts) assert.equal(await said(host, repository, 'git commit -m x', { tool: 'Read' }), null)
  assert.equal(await said('codex', repository, 'git commit -m x', { tool: 'PowerShell' }), null)
})

test('V100-07 cd の先のリポジトリを照合し、行き先を読み取れなければ未検査にする', async () => {
  const repository = staged('1.2.0', '1.2.0')
  const cwd = fresh('別の場所')
  const run = command => hook('claude', 'commit-check', shell(cwd, command))
  assert.equal((await run(`cd "${forward(repository.root)}" && git commit -m x`)).said, stale(1))
  if (windows) assert.equal((await run(`cd "/${forward(repository.root).replace(':', '')}" && git commit -m x`)).said, stale(1))
  for (const to of ['"$DIR"', './none', '~']) {
    const { said: text, stderr } = await run(`cd ${to} && git commit -m x`)
    assert.deepEqual([text, stderr.trim()], [null, '[extension-toolkit:commit-check] not checked: DIRECTORY_UNKNOWN'], to)
  }
  assert.equal((await run('git commit -m x')).stderr.trim(), '[extension-toolkit:commit-check] not checked: WORKTREE_MISSING')
})

test('V100-07 命令を実行して確かめない', async () => {
  const repository = staged('1.2.0', '1.2.0')
  const mark = join(repository.root, 'mark')
  const touch = `touch "${forward(mark)}"`
  for (const host of hosts) assert.equal(await said(host, repository, `${touch}; echo $(${touch}); git commit -m "$(${touch})"`), stale(1))
  assert.ok(!existsSync(mark))
})

test('V100-07 旧構成のリポジトリでも、commit の前に従来の対象を照合する', async () => {
  const repository = new Repository(undefined, former)
  repository.write({ 'plugins/solo/試験 仕様.md': 'x\n', 'plugins/both/.claude-plugin/plugin.json': version('3.0.1') }).stage()
  const mismatch = 'commit の直前の照合で、変更のあるプラグインの版がホストごとのマニフェストで食い違っていた（VERSION_MISMATCH 1 件）。'
  await each(hosts, async host => assert.equal(await said(host, repository, 'git commit -m x'), stale(2).replace('比較の基準は、', mismatch + '比較の基準は、')))
  repository.write({ 'plugins/solo/.codex-plugin/plugin.json': version('1.0.1'), 'plugins/both/.codex-plugin/plugin.json': version('3.0.1') })
  await each(hosts, async host => assert.equal(await said(host, repository, 'git commit -am x'), null))
  repository.stage()
  await each(hosts, async host => assert.equal(await said(host, repository, 'git commit -m x'), null))
})

test('V100-07 旧構成では、公開の枝の版より上でも、commit ごとに版が上がっていなければ知らせる', async () => {
  const repository = new Repository(undefined, former)
  repository.git('checkout', '-q', '-b', 'work')
  repository.write({ 'plugins/solo/skills/doc/SKILL.md': '直した\n', 'plugins/solo/.codex-plugin/plugin.json': version('1.0.1') }).commit()
  repository.write({ 'plugins/solo/skills/doc/SKILL.md': 'また直した\n' }).stage()
  for (const host of hosts) assert.equal(await said(host, repository, 'git commit -m x'), stale(1))
})

test('V100-07 変更の無い commit と、最初の commit では何も届かない', async () => {
  const clean = new Repository(undefined, mixed)
  const unborn = new Repository().write(mixed).stage()
  for (const host of hosts) {
    assert.equal(await said(host, clean, 'git commit --allow-empty -m x'), null)
    assert.equal((await hook(host, 'commit-check', shell(unborn.root, 'git commit -m x'))).stderr.trim(), '[extension-toolkit:commit-check] not checked: BASE_UNAVAILABLE')
  }
})
