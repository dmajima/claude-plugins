// V100-13(a) 公開判定のうち、検査に合格した候補と、公開したものが同じかの判定（compare-outputs.mjs）。
// 期待値は、設計書 11.3 節（同一性は、コミット SHA ではなく、配布ルートの tree SHA で判定する。マージでコミット SHA が変わるため）と、
// 11.2 節（全ての配布先を同時に進める。同じ版の内容を差し替えない）から決める。
import assert from 'node:assert/strict'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { builtRepository, core, ledgerFile, output, setVersion } from '../support/example.mjs'
import { allTargets, assertPassed, assertUnchanged, cli, cloned, commit, editText, git, initialize, launch, native, readJson, remove, snapshot, write } from '../support/repo.mjs'

const script = join(native, '../../skills/marketplace-publish/scripts/git/compare-outputs.mjs')
const none = '無し'

async function compare(root, args) {
  const result = await launch(process.execPath, [script, '--root', root, ...Object.entries({ name: 'alpha', ...args }).flatMap(([key, value]) => value === undefined ? [] : [`--${key}`, value])])
  const rows = Object.fromEntries(result.stdout.split('\n').filter(Boolean).map(line => { const [verdict, target, before, after] = line.trim().split(/\s+/); return [target, { verdict, before, after }] }))
  return { ...result, rows, text: `終了コード ${result.code}\n${result.stdout}${result.stderr}` }
}

// 期待する tree SHA。コミットの中の全てのディレクトリについて、Git が親の木に書いている値を読む。
const directories = (root, revision) => Object.fromEntries(git(root, 'ls-tree', '-r', '-d', revision).split('\n').map(line => { const [, , sha, path] = line.split(/\s+/); return [path, sha] }))

// 違うと判定されるべき配布先だけを渡す。ほかは、同じでなければならない。
function assertCompared(result, root, { candidate, published }, { changed = [], targets = allTargets, name = 'alpha' } = {}) {
  const [before, after] = [candidate, published].map(revision => directories(root, revision))
  assert.deepEqual(result.rows, Object.fromEntries(targets.map(target => [target, {
    verdict: changed.includes(target) ? '違う' : '同じ', before: before[output(target, name)] ?? none, after: after[output(target, name)] ?? none
  }])), result.text)
  assert.equal(result.code, changed.length ? 1 : 0, result.text)
}

function place(root, name, version) {
  for (const target of allTargets) {
    write(root, `${output(target, name)}/plugin.json`, { name, version })
    write(root, `${output(target, name)}/README.md`, `# ${name}（${target}）\n`)
    write(root, `${output(target, name)}/skills/inspect/SKILL.md`, `# 検査 ${version}\n`)
  }
}

// main に 1.0.0、作業用の枝 work に候補の 1.1.0 がある。alpha-two は、名前の先頭が同じ別のプラグイン。
async function candidateRepository(root) {
  initialize(root)
  write(root, 'README.md', '# 検体\n')
  for (const name of ['alpha', 'alpha-two']) place(root, name, '1.0.0')
  commit(root, '公開中')
  git(root, 'checkout', '-q', '-b', 'work')
  place(root, 'alpha', '1.1.0')
  commit(root, '候補')
}
const prepared = async t => {
  const root = await cloned(t, 'candidate', candidateRepository)
  return { root, candidate: git(root, 'rev-parse', 'work') }
}

// 候補を main に入れる方法。どれも、コミット SHA が候補と変わる。
const merges = {
  'squash マージ': root => { git(root, 'merge', '-q', '--squash', 'work'); git(root, 'commit', '-q', '-m', 'squash') },
  'マージコミット': root => git(root, 'merge', '-q', '--no-ff', '--no-edit', 'work'),
  'rebase マージ': root => { git(root, 'rebase', '-q', 'main', 'work'); git(root, 'checkout', '-q', 'main'); git(root, 'merge', '-q', '--ff-only', 'work') }
}

// 候補の後に main が進んでから、マージする。
function publish(root, method, advance) {
  git(root, 'checkout', '-q', 'main')
  advance(root)
  commit(root, 'main の別の変更')
  merges[method](root)
  return git(root, 'rev-parse', 'main')
}

describe('V100-13(a) 候補と公開したものの同一性（11.3 節）', { concurrency: 6 }, () => {
  for (const method of Object.keys(merges)) {
    test(`V100-13(a) ${method}でコミット SHA が変わっても、配布ルートの tree SHA が同じなら、同じと判定する`, async t => {
      const { root, candidate } = await prepared(t)
      const published = publish(root, method, () => {
        place(root, 'alpha-two', '1.0.1')
        write(root, 'README.md', '# 検体\n\n別の変更。\n')
      })
      assert.notEqual(published, candidate, '試験の準備の誤り: コミット SHA が変わっていない')
      assertCompared(await compare(root, { candidate, published }), root, { candidate, published })
    })

    test(`V100-13(a) ${method}で、main にあった別の変更が配布物に混ざれば、同じと判定しない`, async t => {
      const { root, candidate } = await prepared(t)
      const published = publish(root, method, () => write(root, `${output('codex', 'alpha')}/references/extra.md`, '# 先に入った変更\n'))
      assertCompared(await compare(root, { candidate, published }), root, { candidate, published }, { changed: ['codex'] })
    })
  }

  // 11.2 節: 版の番号が同じでも、内容が違えば別のもの。どの変更も、版は変えない。
  const readme = target => `${output(target, 'alpha')}/README.md`
  const changes = {
    ...Object.fromEntries(allTargets.map(target => [`${target} の 1 文字`, [target, root => write(root, readme(target), `# alpha（${target}） \n`)]])),
    '深い場所のファイルの内容': ['portable', root => write(root, `${output('portable', 'alpha')}/skills/inspect/SKILL.md`, '# 検査 1.1.1\n')],
    '足したファイル': ['codex', root => write(root, `${output('codex', 'alpha')}/hooks/hooks.json`, {})],
    '消したファイル': ['copilot', root => remove(root, readme('copilot'))],
    '変えたファイル名': ['claude-code', root => git(root, 'mv', readme('claude-code'), `${output('claude-code', 'alpha')}/Readme-2.md`)],
    '付けた実行属性': ['portable', root => git(root, 'update-index', '--chmod=+x', readme('portable'))]
  }
  for (const [title, [target, change]] of Object.entries(changes)) {
    test(`V100-13(a) 配布物の違い（${title}）を、同じ版でも、その配布先の違いとして示す`, async t => {
      const { root, candidate } = await prepared(t)
      change(root)
      // 実行属性は索引だけに付くので、作業ツリーから足し直さない。
      if (title !== '付けた実行属性') git(root, 'add', '-A')
      git(root, 'commit', '-q', '-m', title)
      const published = git(root, 'rev-parse', 'HEAD')
      assertCompared(await compare(root, { candidate, published }), root, { candidate, published }, { changed: [target] })
    })
  }

  test('V100-13(a) 片方にしか無い配布先は、向きによらず、違うと判定する', async t => {
    const { root, candidate } = await prepared(t)
    remove(root, output('copilot', 'alpha'))
    const without = commit(root, 'copilot を外す')
    for (const pair of [{ candidate, published: without }, { candidate: without, published: candidate }]) {
      const result = await compare(root, pair)
      assertCompared(result, root, pair, { changed: ['copilot'] })
      assert.ok(Object.values(result.rows.copilot).includes(none), result.text)
    }
  })

  test('V100-13(a) どちらにも無い配布先は数えず、ある配布先だけで判定する', async t => {
    const { root } = await prepared(t)
    for (const target of ['copilot', 'portable']) remove(root, output(target, 'alpha'))
    const candidate = commit(root, '2 つの配布先だけを出す')
    write(root, 'README.md', '# 検体\n\n別の変更。\n')
    const published = commit(root, '別の変更')
    assertCompared(await compare(root, { candidate, published }), root, { candidate, published }, { targets: ['codex', 'claude-code'] })
  })

  test('V100-13(a) 比べられないものを、同じと判定しない', async t => {
    const { root, candidate } = await prepared(t)
    const missing = '0123456789abcdef0123456789abcdef01234567'
    const cases = {
      '候補のコミットが無い': { candidate: missing, published: candidate },
      '公開したコミットが無い': { candidate, published: missing },
      'どちらも、同じ存在しないコミット': { candidate: missing, published: missing },
      '候補の指定が無い': { candidate: undefined, published: candidate },
      '公開したコミットの指定が無い': { candidate, published: undefined },
      '配布物がどちらにも無い': { name: 'alhpa', candidate, published: candidate },
      '名前の指定が無い': { name: undefined, candidate, published: candidate }
    }
    for (const [title, args] of Object.entries(cases)) {
      const result = await compare(root, args)
      assert.equal(result.code, 1, `${title}: ${result.text}`)
      assert.deepEqual(result.rows, {}, `${title}: 判定の行を出さない\n${result.text}`)
      assert.notEqual(result.stderr.trim(), '', `${title}: 理由を示す`)
    }
  })

  test('V100-13(a) コミットしていない変更に左右されず、リポジトリに何も書かない', async t => {
    const { root, candidate } = await prepared(t)
    const published = publish(root, 'squash マージ', () => write(root, 'README.md', '# 検体\n\n別の変更。\n'))
    write(root, readme('codex'), '# コミットしていない変更\n')
    write(root, `${output('portable', 'alpha')}/untracked.md`, '# 追跡していないファイル\n')
    write(root, readme('copilot'), '# 索引だけに入れた変更\n')
    git(root, 'add', readme('copilot'))
    const before = snapshot(root, { git: true })
    assertCompared(await compare(root, { candidate, published }), root, { candidate, published })
    assertUnchanged(before, snapshot(root, { git: true }), '読むだけの操作が書いた')
  })
})

// 8.2 節: 台帳は、配布物の tree SHA を持つ。検査・台帳・同一性の判定が、同じ値を見ていること。
test('V100-13(a) 比べる tree SHA は、候補の検査（validate）と、台帳の release が示す値と同じ', async t => {
  const root = await cloned(t, 'built', builtRepository)
  editText(root, `${core()}/README.md`, text => `${text}\n候補で足した文。\n`)
  setVersion(root, '9.0.0')
  assertPassed(await cli(root, ['build', '--name', 'example', '--apply']), '候補の生成')
  const candidate = commit(root, '候補')
  const checked = await cli(root, ['validate', '--name', 'example'])
  assertPassed(checked)
  const published = publish(root, 'squash マージ', () => write(root, 'NOTES.md', '別の変更。\n'))
  const result = await compare(root, { name: 'example', candidate, published })
  assertCompared(result, root, { candidate, published }, { name: 'example' })

  assertPassed(await cli(root, ['record', '--name', 'example', '--type', 'release', '--at', '2026-12-26', '--apply']))
  const release = readJson(root, ledgerFile()).events.at(-1)
  assert.equal(release.type, 'release')
  const trees = outputs => Object.fromEntries(Object.entries(outputs).map(([target, { tree }]) => [target, tree]))
  assert.deepEqual(Object.fromEntries(Object.entries(result.rows).map(([target, { before }]) => [target, before])), trees(checked.data.plugins[0].outputs))
  assert.deepEqual(Object.fromEntries(Object.entries(result.rows).map(([target, { after }]) => [target, after])), trees(release.outputs))
})
