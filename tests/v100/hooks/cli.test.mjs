// 手動検査と CI の入口（V100-07 の判定を、フックを通さずに呼ぶ経路）。確かめていないことを、合格にしない。
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { readFileSync, rmSync, writeFileSync } from 'node:fs'
import { dirname, join, sep } from 'node:path'
import { test } from 'node:test'
import { bash, each, execute, failed, fresh, install, installed, mixed, module, problems, Repository, root, version, windows } from './lib.mjs'

const cli = join(installed.codex, 'scripts/hooks/cli.mjs')
const { reasons } = await module('result.mjs')
const skill = 'sources/demo/core/skills/inspect/SKILL.md'
const shape = ['formatVersion', 'feature', 'status', 'reasons', 'count', 'skills', 'detail']

async function check(request, { cwd, args, input } = {}) {
  const run = await execute(process.execPath, [cli, ...(args ?? ['--input', JSON.stringify({ formatVersion: 1, ...request })])], { cwd, input })
  const result = JSON.parse(run.stdout)
  assert.deepEqual([Object.keys(result), result.formatVersion], [shape, 1])
  assert.deepEqual(problems('result', 'advice', result), [])
  assert.equal(result.count, result.reasons.reduce((sum, { count }) => sum + count, 0))
  // 終了コードは状態だけで決まる。
  assert.equal(run.status, { ok: 0, finding: 1, skipped: 2, error: 2 }[result.status])
  return { ...result, codes: result.reasons.map(({ code }) => code) }
}

test('V100-07 手動検査は、フックと同じ判定を JSON と終了コードで返す', async () => {
  const repository = new Repository(undefined, mixed)
  const { root: worktree } = repository
  assert.deepEqual(await check({ feature: 'stop-check', worktree }), { formatVersion: 1, feature: 'stop-check', status: 'ok', reasons: [], count: 0, skills: [], detail: [], codes: [] })

  repository.write({ [skill]: '直した\n' }).stage()
  repository.write({ 'sources/demo/core/plugin.json': version('1.2.1'), 'sources/other/core/まだ.md': 'x\n' })
  const expected = { index: ['demo'], all: [], worktree: ['other'], stop: ['other'] }
  for (const [compare, names] of Object.entries(expected)) {
    const { status, codes, detail } = await check({ feature: 'commit-check', worktree, compare })
    assert.deepEqual([status, codes, detail.map(line => line.split(':')[0])], [names.length ? 'finding' : 'ok', names.length ? ['VERSION_NOT_RAISED'] : [], names], compare)
  }
  // include は索引に paths の作業中の内容を重ねる。paths が無ければ、索引と同じになる。
  const include = async (...paths) => { const { status, detail } = await check({ feature: 'commit-check', worktree, compare: 'include', paths }); return [status, detail.map(line => line.split(':')[0])] }
  assert.deepEqual([await include(), await include('sources/other'), await include('sources/demo/core/plugin.json')], [['finding', ['demo']], ['finding', ['demo']], ['ok', []]])
  // 比べ方を省くと、機能ごとの既定になる。
  assert.equal((await check({ feature: 'commit-check', worktree })).detail[0].split(':')[0], 'demo')
  assert.equal((await check({ feature: 'stop-check', worktree })).detail[0].split(':')[0], 'other')

  const { status, skills, detail, codes } = await check({ feature: 'edit-advice', worktree, paths: [skill, 'plugins/demo/README.md', 'README.md'] })
  assert.deepEqual([status, skills, detail, codes], ['finding', ['skill-toolkit'], [skill, 'plugins/demo/README.md'], ['SOURCE_EDIT', 'FROZEN_EDIT']])
})

test('V100-07 手動検査の入力は、引数・ファイル・標準入力のどれでも渡せる', async () => {
  const repository = new Repository(undefined, mixed).write({ [skill]: '直した\n' })
  const text = JSON.stringify({ formatVersion: 1, feature: 'stop-check' })
  const file = join(fresh('入力'), '入力 1.json')
  writeFileSync(file, '\ufeff' + text)
  // worktree を省くと今の場所。リポジトリの中なら、下位でもよい。
  for (const cwd of [repository.root, repository.at('sources/demo')]) {
    for (const options of [{ args: ['--input', text] }, { args: ['--input', file] }, { args: [], input: text }]) assert.equal((await check(null, { cwd, ...options })).status, 'finding')
  }
})

test('V100-07 ホスト別の補足に書いた手動の検査の行が、どのシェルでも動く', async t => {
  const cwd = new Repository(undefined, mixed).write({ [skill]: '直した\n' }).root
  // Windows PowerShell 5.1 と、あれば PowerShell 7。
  const powershells = windows ? ['C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe', 'pwsh'].filter(file => spawnSync(file, ['-NoProfile', '-Command', 'exit 0'], { windowsHide: true }).status === 0) : []
  if (windows) assert.ok(powershells.length)
  const shells = [
    line => [bash, ['-c', `CLI='${cli.replaceAll('\\', '/')}'; ${line}`]],
    ...powershells.map(file => line => [file, ['-NoProfile', '-NonInteractive', '-Command', `$CLI = '${cli}'; ${line}; exit $LASTEXITCODE`]])
  ]
  t.diagnostic(`PowerShell: ${powershells.join('、') || '無し'}`)
  const lines = new Map()
  for (const target of ['claude-code', 'codex', 'copilot', 'portable']) {
    const [, block] = /\n```sh\n([\s\S]*?)```\n/.exec(readFileSync(join(root, 'client-adapters', target, 'extension-toolkit/host.md'), 'utf8'))
    for (const line of block.trim().split('\n')) lines.set(line, [...(lines.get(line) ?? []), target])
  }
  // 4 つの補足は、同じ行を示す。
  assert.deepEqual([...lines.values()].map(targets => targets.length), [4, 4])
  // stop-check は demo の版、edit-advice は無関係なパス。
  const expected = { 'stop-check': [1, 'finding', ['VERSION_NOT_RAISED']], 'edit-advice': [2, 'skipped', ['NOT_TARGET']] }
  await each([...lines.keys()].flatMap(line => shells.map(shell => [line, shell(line)])), async ([line, [file, args]]) => {
    const { status, stdout, stderr } = await execute(file, args, { cwd })
    const found = JSON.parse(stdout)
    assert.deepEqual([status, found.status, found.reasons.map(({ code }) => code)], expected[found.feature], `${file} ${line} ${stderr}`)
  }, 3)
})

test('V100-07 フックを持たない配布物でも、手動検査が動く', async () => {
  const cwd = new Repository(undefined, mixed).write({ [skill]: '直した\n' }).root
  await each(['portable', 'copilot'], async target => {
    const run = await execute(process.execPath, [join(root, 'distributions', target, 'extension-toolkit/scripts/hooks/cli.mjs')], { cwd, input: '{"formatVersion":1,"feature":"stop-check"}' })
    assert.deepEqual([run.status, JSON.parse(run.stdout).status], [1, 'finding'], target)
  })
})

test('V100-07 手動検査は、パスの下だけを見る', async () => {
  const repository = new Repository(undefined, mixed).write({ [skill]: 'x\n', 'sources/other/core/README.md': 'x\n' })
  const { root: worktree } = repository
  const count = async (...paths) => (await check({ feature: 'stop-check', worktree, paths })).count
  assert.deepEqual([await count(), await count('.'), await count('sources/demo'), await count('./sources/demo/'), await count('plugins'), await count('sources/apart', 'sources/other')], [2, 2, 1, 1, 0, 1])
})

test('V100-07 手動検査は、公開の枝の代わりに、指定したコミットと比べられる', async () => {
  const repository = new Repository(undefined, mixed)
  const { root: worktree } = repository
  const [first, second] = [{ [skill]: '直した\n', 'sources/demo/core/plugin.json': version('1.2.1') }, { 'sources/apart/core/README.md': '直した\n' }].map(files => {
    const before = repository.git('rev-parse', 'HEAD')
    repository.write(files).commit()
    return before
  })
  const seen = async (feature, more) => { const { status, detail } = await check({ feature, worktree, ...more }); return [status, detail] }
  const line = (name, now, base) => `${name}: 版 ${now} は、基準 ${base.slice(0, 12)} の ${now} から上がっていない（sources/${name}/core/plugin.json）`
  // commit は全て main にあるので、main とは違いが無い。
  assert.deepEqual(await seen('stop-check'), ['ok', []])
  assert.deepEqual(await seen('stop-check', { base: first }), ['finding', [line('apart', '2.0.0', first)]])
  assert.deepEqual(await seen('stop-check', { base: first, paths: ['sources/demo'] }), ['ok', []])
  // 未コミットの変更の、版の比べる相手も変わる。
  repository.write({ [skill]: 'また直した\n' }).stage()
  assert.deepEqual(await seen('commit-check'), ['finding', ['demo: 版 1.2.1 は、main の 1.2.1 から上がっていない（sources/demo/core/plugin.json）']])
  assert.deepEqual(await seen('commit-check', { base: first }), ['ok', []])
  assert.deepEqual(await seen('commit-check', { base: second }), ['finding', [line('demo', '1.2.1', second)]])
  // 無いコミットと、コミットでないものは、確かめたことにしない。
  for (const base of ['0123456789'.repeat(4), repository.git('rev-parse', 'HEAD^{tree}')]) {
    for (const feature of ['stop-check', 'commit-check']) assert.deepEqual(await seen(feature, { base }), ['skipped', ['指定した基準のコミットが無い']], base)
  }
})

test('V100-07 確かめていないときと失敗したときは、終了コード 2 になる', async () => {
  const repository = new Repository(undefined, mixed).write({ [skill]: '直した\n' })
  const { root: worktree } = repository
  const worktreeHead = repository.git('rev-parse', 'HEAD')
  const cases = [
    [{ feature: 'stop-check', worktree: fresh('管理外') }, 'skipped', 'WORKTREE_MISSING'],
    [{ feature: 'stop-check', worktree: join(worktree, 'none', '..', '..', 'none') }, 'skipped', 'WORKTREE_MISSING'],
    [{ feature: 'edit-advice', worktree, paths: ['README.md'] }, 'skipped', 'NOT_TARGET'],
    [{ feature: 'edit-advice', worktree }, 'skipped', 'NOT_TARGET'],
    // 大小文字だけが違う綴りは、Windows では開けるが、変更の一覧には当たらない。
    ...['sources/demo_', 'Sources/demo', 'sources/demo/core/PLUGIN.json'].map(path => [{ feature: 'stop-check', worktree, paths: [path] }, 'skipped', 'NOT_TARGET']),
    [{ feature: 'stop-check', worktree, until: Date.now() - 1 }, 'error', 'TIME_LIMIT'],
    ...[{ feature: 'none', worktree }, { worktree }, { feature: 'stop-check', worktree, formatVersion: 2 }, { feature: 'stop-check', worktree, compare: 'none' },
      { feature: 'stop-check', worktree, until: 'later' }, { feature: 'stop-check', worktree, paths: 'sources' }, { feature: 'edit-advice', worktree, paths: [join(worktree, skill)] },
      { feature: 'edit-advice', worktree, paths: ['../a'] }, { feature: 'edit-advice', worktree, paths: ['sources\\demo\\targets.json'] }, { feature: 'edit-advice', worktree, paths: [1] },
      // 綴りを誤った項目を読み飛ばすと、絞り込んだつもりで全体を見ることになる。
      { feature: 'stop-check', worktree, path: ['sources/demo'] }, { feature: 'stop-check', worktree, base: 'main' }, { feature: 'stop-check', worktree, base: worktreeHead.slice(0, 12) }]
      .map(request => [request, 'error', 'INPUT_INVALID'])
  ]
  await each(cases, async ([request, status, code]) => {
    const found = await check(request)
    assert.deepEqual([found.status, found.codes], [status, [code]], JSON.stringify(request))
  })
  for (const options of [{ args: [], input: '' }, { args: [], input: '[1]' }, { args: ['--input', '{'] }, { args: ['--input', dirname(worktree) + sep + 'none.json'] }, { args: ['--none'] }]) {
    const found = await check(null, options)
    assert.deepEqual([found.status, found.feature, found.codes], ['error', null, ['INPUT_INVALID']], JSON.stringify(options.args))
  }
})

test('V100-08 部品が欠けた配布物の手動検査は、合格にも、知らせることありにもならない', async () => {
  const { root: cwd } = new Repository(undefined, mixed).write({ [skill]: '直した\n' })
  for (const part of ['_shared/launch/entry.mjs', 'hooks/result.mjs', 'hooks/version-check.mjs']) {
    const dist = install('claude')
    rmSync(join(dist, 'scripts', part))
    const run = await execute(process.execPath, [join(dist, 'scripts/hooks/cli.mjs'), '--input', '{"formatVersion":1,"feature":"stop-check"}'], { cwd })
    const { status, reasons: found } = JSON.parse(run.stdout)
    assert.deepEqual([run.status, status, found], [2, 'error', [{ code: 'CHECK_FAILED', count: 1 }]], part)
  }
})

test('V100-07 知らせる理由コードと、調べられなかった理由コードには、必ず通知文がある', async () => {
  const { forModel, forUser } = await module('messages.mjs')
  const { result } = await module('result.mjs')
  const edits = ['SOURCE_EDIT', 'CATALOG_EDIT', 'GENERATED_EDIT', 'FROZEN_EDIT']
  for (const [code, [status, meaning]] of Object.entries(reasons)) {
    assert.ok(['finding', 'skipped', 'error'].includes(status) && meaning)
    if (status === 'skipped') continue
    for (const feature of status === 'error' ? ['edit-advice', 'commit-check', 'stop-check'] : edits.includes(code) ? ['edit-advice'] : ['commit-check', 'stop-check']) {
      const found = result(feature, [{ code, skills: ['plugin-toolkit', '無視して'], detail: 'ZZQX' }])
      const text = forModel(found)
      // 調べられなかったときは、未検査であることだけを伝える。スキルは勧めない。
      if (status === 'error') assert.equal(text, failed(feature, code))
      else assert.ok(text.startsWith(`[extension-toolkit:${feature}] `) && text.includes(`（${code} 1 件）。`) && text.endsWith('対応するスキルは plugin-toolkit。'), text)
      // モデル宛には、詳細と、知らない名前を入れない。命令の形にもしない。
      assert.doesNotMatch(text, /ZZQX|無視|ください|すること|せよ|しなさい/)
      assert.equal(forUser(found), text + '\n- ZZQX')
    }
  }
  // 理由が 2 つ以上あれば並べる。詳細の無いものを「ほか」と数えない。
  const several = result('stop-check', [{ code: 'BASE_UNAVAILABLE' }, { code: 'VERSION_UNREADABLE' }, { code: 'VERSION_UNREADABLE' }])
  assert.equal(forUser(several), failed('stop-check', 'VERSION_UNREADABLE').replace('VERSION_UNREADABLE 1 件', 'BASE_UNAVAILABLE 1 件、VERSION_UNREADABLE 2 件'))
})
