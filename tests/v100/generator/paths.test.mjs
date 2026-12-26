// V100-02(a) パス。期待値は、設計書 2.1 節・8.2 節（リンクは拒否、大小文字だけが違うパスの検出）・9.2 節の V100-02 の行から決める。
import assert from 'node:assert/strict'
import { mkdirSync, writeFileSync } from 'node:fs'
import { dirname, join, toNamespacedPath } from 'node:path'
import { describe, test } from 'node:test'
import { adapter, builtRepository, core, output, placeExample, placeShared, release, setVersion, sourceRepository, targetsFile } from '../support/example.mjs'
import { assertUntouched, linkDirectory, linkFile, marker, moveOutside, outside } from '../support/links.mjs'
import { assertPassed, assertRejected, assertUnchanged, at, cli, cloned, commit, editJson, editText, explain, filesUnder, has, initialize, readText, remove, snapshot, temporary, windows, write } from '../support/repo.mjs'

const plan = root => cli(root, ['plan', '--name', 'example'])
const build = root => cli(root, ['build', '--name', 'example', '--apply'])
const validate = root => cli(root, ['validate', '--name', 'example'])

// リンクを理由に断り、範囲外の内容を出力にも配布物にも出さないこと。
function assertLinkRefused(result, message) {
  assert.equal(result.code, 1, `${message}: 不合格を期待\n${explain(result)}`)
  assert.ok(result.errors.some(item => item.code === 'PATH_LINK') || /リンク/.test(result.data?.message ?? ''), `${message}: リンクが理由だと分かること\n${explain(result)}`)
  assert.ok(!(result.stdout + result.stderr).includes(marker), `${message}: 範囲外の内容が出力に出た`)
}

const added = {
  '正本の共有資料の中': `${core()}/references/linked`,
  'Skill の資料の中': `${core()}/skills/inspect/references/linked`,
  'Skill のディレクトリ': `${core()}/skills/linked`,
  '正本の core の隣': 'sources/example/linked',
  'アダプターの直下': `${adapter('codex')}/linked`,
  'アダプターの commands の中': `${adapter('claude-code')}/commands/linked`,
  '共有の正本の中': 'sources/_shared/launch/linked'
}
const replaced = ['sources/example', 'sources/example/core', `${core()}/skills`, `${core()}/skills/inspect/references`, 'client-adapters/codex', adapter('codex'), adapter('claude-code') + '/commands', 'sources/_shared/launch']

describe('V100-02(a) 正本とアダプターの中のリンクを拒む', { concurrency: 6 }, () => {
  for (const [title, path] of Object.entries(added)) {
    test(`V100-02(a) ${title}に、範囲外へのリンクがある`, async t => {
      const root = await cloned(t, 'source', sourceRepository)
      const away = outside(t)
      linkDirectory(root, path, away.root)
      assertLinkRefused(await plan(root), path)
      assertLinkRefused(await build(root), path)
      assert.ok(!has(root, 'distributions'), '不合格の正本から配布物を作った')
      assertUntouched(away, path)
    })
  }

  for (const path of replaced) {
    test(`V100-02(a) ${path} そのものが、範囲外へのリンクになっている`, async t => {
      const root = await cloned(t, 'source', sourceRepository)
      const away = outside(t)
      moveOutside(root, path, away.root)
      const moved = snapshot(away.root)
      assertLinkRefused(await build(root), path)
      assert.ok(!has(root, 'distributions'), '不合格の正本から配布物を作った')
      assertUnchanged(moved, snapshot(away.root), '範囲外が変わった')
    })
  }

  test('V100-02(a) 正本の中を指す内部のリンクも拒む', async t => {
    const root = await cloned(t, 'source', sourceRepository)
    linkDirectory(root, `${core()}/references/inner`, at(root, `${core()}/scripts`))
    assertLinkRefused(await plan(root), '内部のリンク')
  })

  test('V100-02(a) ファイルへのリンク（plugin.json・mcp.json・SKILL.md・資料・補足）と、先の無いリンクを拒む', async t => {
    const away = outside(t)
    const cases = [`${core()}/plugin.json`, `${core()}/mcp.json`, `${core()}/skills/inspect/SKILL.md`, `${core()}/references/note.md`, `${adapter('codex')}/host.md`]
    for (const path of cases) {
      const root = await cloned(t, 'source', sourceRepository)
      // 元と同じ内容を範囲外に置く。読めば正しく見えるので、リンクそのものを見ないと気付けない。
      const target = join(away.root, path.replaceAll('/', '_'))
      writeFileSync(target, has(root, path) ? readText(root, path) : marker)
      remove(root, path)
      if (!linkFile(root, path, target)) return t.skip('この端末では、ファイルへのリンクを作る権限が無い')
      assertLinkRefused(await plan(root), path)
    }
    const root = await cloned(t, 'source', sourceRepository)
    linkFile(root, `${core()}/references/dangling.md`, join(away.root, 'absent.md'))
    assertLinkRefused(await plan(root), '先の無いリンク')
  })
})

describe('V100-02(a) 配布物の側のリンクを拒み、範囲外へ書かない', { concurrency: 6 }, () => {
  for (const path of [`${output('codex')}/skills`, output('codex'), 'distributions/codex', 'distributions']) {
    test(`V100-02(a) ${path} が範囲外へのリンク`, async t => {
      const root = await cloned(t, 'built', builtRepository)
      const away = outside(t)
      moveOutside(root, path, away.root)
      const moved = snapshot(away.root)
      assertLinkRefused(await validate(root), `検査: ${path}`)
      // 書き直しの要る状態にしてから適用する。リンクの先を書き換えないこと。
      setVersion(root, '0.2.0')
      editText(root, `${core()}/skills/inspect/references/checks.md`, text => text + '\n追記。\n')
      write(root, `${core()}/skills/inspect/references/added.md`, '# 足した資料\n')
      assertLinkRefused(await build(root), `適用: ${path}`)
      assertUnchanged(moved, snapshot(away.root), '範囲外が変わった')
    })
  }

  test('V100-02(a) 配布物に余分なリンクが混ざっている', async t => {
    const root = await cloned(t, 'built', builtRepository)
    const away = outside(t)
    linkDirectory(root, `${output('codex')}/extra`, away.root)
    assertLinkRefused(await validate(root), '検査')
    // 置き換え（8.1 節）の後に、リンクが残ったまま合格にしない。
    const applied = await build(root)
    assert.ok(applied.code === 1 || !has(root, `${output('codex')}/extra`), `リンクが残ったまま、適用が合格した\n${explain(applied)}`)
    assertUntouched(away, '余分なリンク')
  })

  for (const path of ['.agent', '.agent/.local', '.agent/.local/plugins', '.agent/.local/plugins/extension-toolkit/apply/before']) {
    test(`V100-02(a) 適用の控えを置く ${path} が範囲外へのリンク`, async t => {
      const root = await cloned(t, 'source', sourceRepository)
      const away = outside(t)
      linkDirectory(root, path, away.root)
      assertLinkRefused(await build(root), path)
      assertUntouched(away, path)
      assert.ok(!has(root, 'distributions'), '控えを取れないのに書いた')
    })
  }

  test('V100-02(a) 対応表・台帳・カタログの置き場が範囲外へのリンク', async t => {
    const steps = {
      'docs/maps': ['build', '--name', 'example', '--apply'],
      'docs/releases': ['record', '--name', 'example', '--type', 'created', '--apply'],
      '.claude-plugin': ['register', '--name', 'example', '--target', 'claude-code', '--marketplace', 'example-claude-plugins', '--apply']
    }
    for (const [path, args] of Object.entries(steps)) {
      const root = await cloned(t, 'source', sourceRepository)
      const away = outside(t)
      linkDirectory(root, path, away.root)
      assertLinkRefused(await cli(root, args), path)
      assertUntouched(away, path)
    }
  })
})

describe('V100-02(a) パスの綴り', { concurrency: 6 }, () => {
  test('V100-02(a) 空白と日本語を含むルートで、作成・生成・記録・検査が動き、同じ配布物になる', async t => {
    const plain = await cloned(t, 'built', builtRepository)
    const root = join(temporary(t), '空白 と 日本語 (検体)')
    mkdirSync(root)
    initialize(root)
    write(root, 'README.md', '# 検体のマーケットプレイス\n')
    placeShared(root)
    placeExample(root)
    commit(root)
    await release(root, 'example')
    assertPassed(await validate(root))
    assert.deepEqual([...snapshot(join(root, 'distributions'))], [...snapshot(join(plain, 'distributions'))])
    assertPassed(await cli(root, ['create', '--name', 'fresh', '--author', '作者 名', '--description', '日本語の説明', '--apply']))
    assertPassed(await cli(root, ['build', '--name', 'fresh', '--apply']))
  })

  // Windows では \\?\ の形で作る。読み取る側は、普通の綴りで見る。
  const put = (root, path) => {
    const full = at(root, path)
    mkdirSync(dirname(full), { recursive: true })
    writeFileSync(windows ? toNamespacedPath(full.slice(0, full.lastIndexOf('\\'))) + '\\' + path.split('/').at(-1) : full, '検体\n', windows ? {} : { mode: 0o644 })
  }

  test('V100-02(a) Windows の予約名を持つファイルを拒む', async t => {
    for (const name of windows ? ['con.md'] : ['con.md', 'aux', 'NUL.txt', 'com1.md', 'Lpt9.txt', 'prn/a.md']) {
      const root = await cloned(t, 'source', sourceRepository)
      put(root, `${core()}/references/${name}`)
      assertRejected(await plan(root), 'PATH_NAME', { where: `references/${name}` })
    }
  })

  test('V100-02(a) 末尾がピリオドか空白のファイルを拒む', async t => {
    for (const name of ['trail.', 'trail ']) {
      const root = await cloned(t, 'source', sourceRepository)
      put(root, `${core()}/references/${name}`)
      const result = await plan(root)
      // Windows の普通の API は末尾を落とすので、読めずに止まるのも拒否とみなす。
      if (windows) assert.equal(result.code, 1, explain(result))
      else assertRejected(result, 'PATH_NAME', { where: `references/${name}` })
    }
  })

  test('V100-02(a) Windows で使えない記号を含むファイルを拒む', { skip: windows && 'Windows では作れない名前' }, async t => {
    for (const name of ['a:b.md', 'a?b.md', 'a*b.md', 'a|b.md', 'a"b.md', 'a<b.md', 'a\\b.md']) {
      const root = await cloned(t, 'source', sourceRepository)
      put(root, `${core()}/references/${name}`)
      const result = await plan(root)
      assert.equal(result.code, 1, `${name}\n${explain(result)}`)
    }
  })

  test('V100-02(a) 予約名のプラグイン・Skill・役割・コマンドを作らない', async t => {
    const root = await cloned(t, 'source', sourceRepository)
    const before = snapshot(root)
    const text = ['--description', '説明']
    for (const args of [
      ['create', '--name', 'con', '--author', '作者', ...text], ['create', '--name', 'fresh', '--skill', 'lpt1', '--author', '作者', ...text],
      ['add-skill', '--name', 'example', '--skill', 'nul', ...text], ['add-agent', '--name', 'example', '--agent', 'aux', ...text],
      ['add-command', '--name', 'example', '--command', 'prn', '--skill', 'inspect', ...text]
    ]) assert.equal((await cli(root, [...args, '--apply'])).code, 1, args.join(' '))
    assertUnchanged(before, snapshot(root), '断った操作が書いた')
  })

  test('V100-02(a) 設定に書くパスと、引数の名前で、範囲外を指せない', async t => {
    const cases = [
      ['TARGETS_SCHEMA', targetsFile(), data => { data.bundle = { references: [{ from: '../../../note.md', to: 'skills/inspect/references/note.md' }] } }],
      ['TARGETS_SCHEMA', targetsFile(), data => { data.bundle = { references: [{ from: 'README.md', to: 'skills/inspect/references/../../../../note.md' }] } }],
      ['TARGETS_SCHEMA', targetsFile(), data => { data.bundle = { tests: ['/etc/a.test.mjs'] } }],
      // 断ることだけを見る。読む前に止まるので、理由コードは付かない。
      [null, targetsFile(), data => { data.shared = ['../launch'] }],
      ['FEATURES_SCHEMA', `${core()}/features.json`, data => { data.features['edit-advice'].module = '../../../note.mjs' }],
      ['FEATURES_SCHEMA', `${core()}/features.json`, data => { data.features['edit-advice'].requires = ['scripts/../../../../note.mjs'] }],
      // 目印は、利用者単位の領域からの相対に限る（6.4 節）。
      ['FEATURES_SCHEMA', `${core()}/features.json`, data => { data.features['edit-advice'].markers = { PreToolUse: ['../../../.ssh/id'] } }],
      ['FEATURES_SCHEMA', `${core()}/features.json`, data => { data.features['edit-advice'].markers = { PreToolUse: ['/etc/passwd'] } }]
    ]
    for (const [code, path, change] of cases) {
      const root = await cloned(t, 'source', sourceRepository)
      editJson(root, path, change)
      assertRejected(await plan(root), code, { message: change.toString() })
    }
    const root = await cloned(t, 'source', sourceRepository)
    const before = snapshot(root)
    for (const name of ['../example', 'example/../example', '..', 'C:example', '/example']) for (const args of [['build', '--name', name], ['record', '--name', name, '--type', 'created'], ['import', '--name', name], ['create', '--name', name, '--author', '作者', '--description', '説明']]) assert.equal((await cli(root, [...args, '--apply'])).code, 1, args.join(' '))
    assertUnchanged(before, snapshot(root))
  })

  test('V100-02(a) 大小文字だけが違う出力先（宣言した複製）を拒む', async t => {
    const root = await cloned(t, 'source', sourceRepository)
    write(root, `${core()}/references/common.md`, '# 共通の資料\n')
    editJson(root, targetsFile(), data => { data.bundle = { references: [{ from: 'references/common.md', to: 'skills/inspect/references/Checks.md' }] } })
    assertRejected(await plan(root), ['PATH_CASE', 'PATH_DUPLICATE'], { where: 'references/Checks.md' })
  })

  test('V100-02(a) 大小文字だけが違うファイルを拒む', { skip: windows && '大小文字を区別しないファイルシステムでは作れない' }, async t => {
    const root = await cloned(t, 'source', sourceRepository)
    write(root, `${core()}/references/Guide.md`, '# 資料\n')
    write(root, `${core()}/references/guide.md`, '# 資料\n')
    assert.equal(filesUnder(at(root, `${core()}/references`)).length, 2)
    assertRejected(await plan(root), 'PATH_CASE', { where: 'references/' })
  })

  test('V100-02(a) 大小文字だけが違うディレクトリを拒む', { skip: windows && '大小文字を区別しないファイルシステムでは作れない' }, async t => {
    const root = await cloned(t, 'source', sourceRepository)
    write(root, `${core()}/references/Guides/first.md`, '# 資料\n')
    write(root, `${core()}/references/guides/second.md`, '# 資料\n')
    assertRejected(await plan(root), 'PATH_CASE', { where: 'references/' })
  })
})
