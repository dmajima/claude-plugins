// deep-test のログイン状態の置き場と、Playwright Test の実走の入口。
// 期待値は、playwright-test.md 2 章・3.1 と fixture-procedures.md 5.1、利用者の決定（未除外は警告だけで続ける）から決める。
// ランナーは、結果の形を本物（1.61.0）に合わせた代わり（runner.mjs）を置く。誤りの文の伏せ字は messages.test.mjs で見る。本物での確かめは、環境変数 V100_PLAYWRIGHT_TEST に、
// @playwright/test の入った node_modules を持つフォルダの絶対パスがあるときだけ動く（取得はしない）。
import assert from 'node:assert/strict'
import { chmodSync, existsSync, lstatSync, mkdirSync, readFileSync, readdirSync, rmdirSync, rmSync, statSync, symlinkSync } from 'node:fs'
import { createServer } from 'node:http'
import { dirname, isAbsolute, join, resolve } from 'node:path'
import { describe, test } from 'node:test'
import { setTimeout as wait } from 'node:timers/promises'
import { linkDirectory, outside, assertUntouched } from '../../support/links.mjs'
import { project } from '../../support/packaged.mjs'
import { assertUnchanged, filesUnder, git, launch, snapshot, temporary, windows, write } from '../../support/repo.mjs'
import { at, code, explain, isolated, read, refused, shell, slashed, succeeds } from './helper.mjs'
import { answered, entry, home, one, other, pass, passing, png, site, slug, token, unlink } from './runner.mjs'

const patterns = 'skills/test-fixture/references/fixture-patterns.md', rules = 'references/playwright-test.md'

describe('deep-test 生成するテストコード', { concurrency: 4 }, () => {
  // 手順書のコードを、ES モジュールのプロジェクトに置く。手順書のとおり __dirname を import.meta.dirname に替え、
  // Node.js が読めるように、相対の import に拡張子を付ける。Playwright は、呼び出しを記録するだけの代わりを置く。
  function site(t) {
    const { root } = project(t)
    const adapt = text => text.replaceAll('__dirname', 'import.meta.dirname').replace(/from '(\.[^']+)'/g, "from '$1.ts'")
    for (const name of ['auth-state', 'auth.setup', 'auth.teardown']) write(root, `tests/${name}.ts`, adapt(code(patterns, `// tests/${name}.ts`)))
    write(root, 'playwright.config.ts', adapt(code(rules, 'defineConfig')))
    write(root, 'package.json', '{ "type": "module" }')
    write(root, 'node_modules/@playwright/test/package.json', '{ "name": "@playwright/test", "type": "module", "exports": "./index.js" }')
    write(root, 'node_modules/@playwright/test/index.js', `export const registered = []
export const test = (title, body) => registered.push(body)
export const expect = () => ({ toHaveURL: async () => {} })
export const defineConfig = value => value
`)
    write(root, 'drive.js', `import { writeFileSync } from 'node:fs'
import { registered } from '@playwright/test'
import config from './playwright.config.ts'
import { authFile } from './tests/auth-state.ts'
const action = process.argv[2]
if (action === 'config') console.log(JSON.stringify({ config, roles: ['user', 'admin'].map(authFile) }))
else {
  await import(\`./tests/auth.\${action}.ts\`)
  const page = { goto: async () => {}, getByLabel: () => ({ fill: async () => {} }), getByRole: () => ({ click: async () => {} }),
    context: () => ({ storageState: async ({ path }) => { writeFileSync(path, '{"cookies":[]}'); console.log(path) } }) }
  for (const body of registered) await body({ page })
}
`)
    // 起動したフォルダに左右されないことも見るため、プロジェクトの外から動かす。
    const drive = (action, task, account = { E2E_USER: 'tester', E2E_PASS: 'dummy' }) => launch(process.execPath, [join(root, 'drive.js'), action], { cwd: dirname(root), env: { ...isolated, DEEP_TEST_TASK: task, ...account } })
    return { root, drive }
  }

  test('設定・保存・削除の全てが、対象と作業とロールで分けた同じ絶対パスを使う。使い終わったら、その作業の分だけを消す', async t => {
    const { root, drive } = site(t)
    const state = (task, role = 'user') => join(root, home, 'auth', slug, task, `${role}.json`)
    const { config: { projects }, roles } = JSON.parse(await succeeds(drive('config', one)))
    assert.deepEqual(roles.map(path => resolve(path)), [state(one), state(one, 'admin')])
    const [setup, cleanup, authenticated] = ['setup', 'cleanup', 'authenticated'].map(name => projects.find(item => item.name === name))
    assert.ok(isAbsolute(authenticated.use.storageState))
    assert.equal(resolve(authenticated.use.storageState), state(one))
    assert.deepEqual([authenticated.dependencies, setup.teardown], [['setup'], cleanup.name])

    for (const task of [one, other]) assert.equal(resolve((await succeeds(drive('setup', task))).trim()), state(task))
    assert.equal(resolve((await succeeds(drive('setup'))).trim()), state('manual'))
    if (!windows) assert.equal(lstatSync(dirname(state(one))).mode & 0o777, 0o700)
    assert.equal(git(root, 'status', '--porcelain', '--', '.agent'), '', 'ログイン状態が、追加の対象に見えている')

    await succeeds(drive('teardown', one))
    assert.deepEqual(readdirSync(join(root, home, 'auth', slug)).sort(), [other, 'manual'].sort())
    // もう消えていても、終わりの処理は失敗しない。
    await succeeds(drive('teardown', one))
  })

  test('設定は、トレース・動画・HTML レポートを作らず、生の出力を、ログイン状態と同じ扱いの置き場に書かせる', async t => {
    const { root, drive } = site(t)
    const { config } = JSON.parse(await succeeds(drive('config', one)))
    assert.deepEqual([config.reporter, config.use.trace, config.use.video, config.use.screenshot], ['line', 'off', 'off', 'only-on-failure'])
    assert.ok(isAbsolute(config.outputDir))
    assert.equal(resolve(config.outputDir), join(root, home, 'raw', slug, one, 'output'))
  })

  test('作業 ID に使えない名前は受けず、置き場の外へ書かない。アカウントが無ければ、ログインの前に止まる', async t => {
    const { root, drive } = site(t)
    for (const task of ['..', '.', '../x', 'a/b', '.hidden', ...(windows ? ['a\\b', 'C:x'] : [])]) await refused(drive('setup', task), /DEEP_TEST_TASK/)
    await refused(drive('setup', one, {}), /E2E_USER/)
    assert.ok(!existsSync(join(root, '.agent/.local/plugins')))
  })

  test('置き場までの途中にリンクがあれば、リポジトリの外に書かず、外のファイルを消さない', async t => {
    const { root, drive } = site(t), beyond = outside(t)
    // 後始末が消しそうな形を、外に用意しておく。
    mkdirSync(join(beyond.root, 'auth', slug, one), { recursive: true })
    beyond.before = snapshot(beyond.root)
    for (const place of [home, `${home}/auth`, `${home}/auth/${slug}`, `${home}/auth/${slug}/${one}`]) {
      linkDirectory(root, place, beyond.root)
      for (const action of ['setup', 'teardown']) await refused(drive(action, one), /リンク/)
      assertUntouched(beyond, place)
      unlink(join(root, place))
    }
  })
})

describe('deep-test 置き場の確かめ', { concurrency: 4 }, () => {
  // 手順書の命令の、埋める所に値を入れる。
  const command = code('skills/test-fixture/references/fixture-procedures.md', 'run-playwright.mjs', ' check ').replace('<SUT の project= ルートの絶対パス>', '$SUT').replace('<target-slug>', slug).replace('<作業 ID>', one)
  const check = (root, ...more) => shell([command, ...more].join(' '), { SUT: root })

  test('未除外なら知らせるだけで続け、何も書かない。除外は、書くフォルダと、その中に書くファイルの両方で確かめる', async t => {
    const cases = [
      ['/.agent/.local/\n', true], ['', false],
      // 作業領域の全体は除外に見えても、書く場所だけが取り消されている。
      ['/.agent/.local/*\n!/.agent/.local/plugins/\n', false],
      [`/.agent/.local/*\n!/.agent/.local/plugins/\n/${home}/*\n!/${home}/auth/\n`, false],
      [`/.agent/.local/*\n!/.agent/.local/plugins/\n/${home}/*\n!/${home}/raw/\n`, false],
      [`/.agent/.local/*\n!/.agent/.local/plugins/\n/${home}/auth/\n/${home}/raw/\n`, true],
      // 種類で除外した案件では、トレースや標準出力が除外されていない。
      ['*.json\n', false], [`*.json\n/${home}/auth/\n`, false], [`/${home}/raw/\n`, false], ['*.json\n*.txt\n*.zip\n*.md\n*.png\n', false],
      // 種類で取り消した案件では、フォルダは除外に見えても、中のファイルが追加の対象になる。
      ...['*.json', '*.txt', '*.md', '*.zip', '*.png', 'admin.json', 'notes.json'].map(name => [`/.agent/.local/**\n!/.agent/.local/**/\n!/.agent/.local/**/${name}\n`, false])
    ]
    const { root } = project(t)
    for (const [rule, ignored] of cases) {
      write(root, '.gitignore', rule)
      const before = snapshot(root)
      const answer = JSON.parse(await succeeds(check(root)))
      assert.deepEqual([answer.ok, answer.ignored], [true, ignored], rule)
      assert.deepEqual(answer.places, { auth: `${home}/auth/${slug}/${one}`, raw: `${home}/raw/${slug}/${one}` })
      assertUnchanged(before, snapshot(root))
    }
  })

  test('既存の別の保存先は、未除外なら知らせて続け、追跡済みなら止まる。中身は出さない', async t => {
    const { root } = project(t), token = ['fixture', 'session', 'token'].join('-')
    write(root, 'tests/.auth/user.json', token)
    write(root, 'tests/.auth/admin.json', token)
    const files = ['--also', 'tests/.auth/user.json', '--also', 'tests/.auth/admin.json']
    const rows = (user, admin) => [{ file: 'tests/.auth/user.json', exists: true, ...user }, { file: 'tests/.auth/admin.json', exists: true, ...admin }]
    const open = { ignored: false, tracked: false }, kept = { ignored: true, tracked: false }
    let answer = JSON.parse(await succeeds(check(root, ...files)))
    assert.deepEqual([answer.ok, answer.ignored, answer.also], [true, true, rows(open, open)])
    write(root, '.gitignore', '/.agent/.local/\n/tests/.auth/user.json\n')
    answer = JSON.parse(await succeeds(check(root, ...files)))
    assert.deepEqual([answer.ok, answer.also], [true, rows(kept, open)])
    git(root, 'add', '--force', '--', 'tests/.auth/user.json')
    const { stdout, stderr } = await refused(check(root, ...files), /"tracked": true/, 4)
    assert.deepEqual([JSON.parse(stdout).ok, JSON.parse(stdout).also], [false, rows({ ignored: true, tracked: true }, open)])
    assert.ok(!(stdout + stderr).includes(token))
    for (const file of ['../user.json', '/user.json', 'C:/user.json']) await refused(check(root, '--also', `'${file}'`), /USAGE/)
  })

  test('既存の別の保存先は、Git のルートからの相対で受ける。SUT からの相対と取り違えたら、正しい書き方を伝えて止まる', async t => {
    const { root } = project(t), inner = join(root, 'apps/web'), file = 'apps/web/tests/.auth/user.json'
    mkdirSync(inner, { recursive: true })
    const also = async given => JSON.parse(await succeeds(check(inner, '--also', given))).also[0]
    // まだ作られていないだけなら、無いことを伝えて続ける。
    assert.deepEqual(await also(file), { file, exists: false, ignored: false, tracked: false })
    assert.deepEqual(await also('tests/.auth/user.json'), { file: 'tests/.auth/user.json', exists: false, ignored: false, tracked: false })
    write(root, file, '{}')
    assert.deepEqual(await also(file), { file, exists: true, ignored: false, tracked: false })
    for (const tracked of [false, true]) {
      if (tracked) git(root, 'add', '--force', '--', file)
      const { stdout } = await refused(check(inner, '--also', 'tests/.auth/user.json'), /USAGE/, 64)
      assert.ok(JSON.parse(stdout).message.includes(file), '正しい書き方が無い')
    }
    await refused(check(inner, '--also', file), /"tracked": true/, 4)
  })

  test('追跡済みのファイル・リンク・別のリポジトリが、置き場までの途中にあれば止まり、中身を出さない', async t => {
    const { root } = project(t), token = ['fixture', 'session', 'token'].join('-'), file = `${home}/auth/${slug}/manual/user.json`
    write(root, file, token)
    git(root, 'add', '--force', '--', file)
    const { stdout, stderr } = await refused(check(root), /TRACKED_FILES/, 4)
    assert.ok(!(stdout + stderr).includes(token))
    git(root, 'rm', '--cached', '-q', '--', file)
    await succeeds(check(root))
    rmSync(join(root, '.agent/.local/plugins'), { recursive: true })
    const beyond = outside(t)
    for (const place of ['.agent/.local/plugins', home, `${home}/auth`, `${home}/auth/${slug}`, `${home}/auth/${slug}/${one}`, `${home}/raw`, `${home}/raw/${slug}/${one}`]) {
      linkDirectory(root, place, beyond.root)
      await refused(check(root), /LINKED_PATH/, 4)
      assertUntouched(beyond, place)
      unlink(join(root, place))
      mkdirSync(join(root, place, '.git'), { recursive: true })
      await refused(check(root), /NESTED_REPOSITORY/, 4)
      rmdirSync(join(root, place, '.git'))
    }
    await succeeds(check(root))
  })

  test('Git の管理下に無い対象でも確かめられる。モノレポでは、リポジトリのルートの置き場を使う', async t => {
    const plain = join(temporary(t), '対象')
    mkdirSync(plain)
    assert.equal(JSON.parse(await succeeds(check(plain))).ignored, null)
    const { root } = project(t), inner = join(root, 'apps/web')
    mkdirSync(inner, { recursive: true })
    assert.equal(JSON.parse(await succeeds(check(inner))).ignored, true)
    linkDirectory(root, `${home}/auth`, outside(t).root)
    await refused(check(inner), /LINKED_PATH/, 4)
  })

  test('場所の外を指せる名前は受けない', async t => {
    const { root } = project(t)
    const given = { sut: root, target: slug, task: one }
    const wrong = [{ sut: 'relative' }, { sut: join(root, 'none') }, { target: '../x' }, { target: 'A b' }, { task: '..' }, { task: '20261213_00_x' }, { task: `${one}/x` }, { role: '../x' }, { role: 'a/b' }]
    for (const change of wrong) {
      const args = Object.entries({ ...given, ...change }).flatMap(([name, value]) => [`--${name}`, value])
      await refused(entry(['check', ...args]), /USAGE/, 64)
    }
    for (const args of [[], ['show'], ['check'], ['check', '--unknown']]) await refused(entry(args), /USAGE/, 64)
  })
})

describe('deep-test 実走の入口', { concurrency: 4 }, () => {
  test('合格したら、選んだ項目だけの結果を証跡に残し、生の出力とログイン状態を消す', async t => {
    const { root, evidence, run, result, seen, left, clean } = site(t)
    const done = await answered(run(['tests/top.spec.ts', '--project=authenticated', '-g', '開ける']), 0)
    assert.deepEqual(done.answer, { outcome: 'passed', counts: { passed: 1, failed: 0, flaky: 0, skipped: 0, notRun: 0 }, evidence: ['evidence/R20261213-101100/TC-FUNC-001/80_playwright-result.json'], ignored: true })
    assert.deepEqual(filesUnder(evidence), ['80_playwright-result.json'])
    assert.deepEqual(result().tests, [
      { file: 'auth.setup.ts', line: 6, title: 'authenticate', project: 'setup', status: 'passed', durationMs: 12, attempts: 1 },
      { file: 'top.spec.ts', line: 3, title: '一覧 › 開ける', project: 'authenticated', status: 'passed', durationMs: 12, attempts: 1 }
    ])
    assert.deepEqual([result().tool, result().startedAt, result().args], ['Playwright Test 1.61.0', '2026-12-13T01:11:00.000Z', ['tests/top.spec.ts', '--project=authenticated', '-g', '開ける']])
    clean(done)
    assert.deepEqual(left(), [])
    const { args, cwd, task, before } = seen()
    assert.deepEqual([args.slice(0, 5), resolve(cwd), task, before], [['test', 'tests/top.spec.ts', '--project=authenticated', '-g', '開ける'], root, one, false])
    // 利用者の設定のレポーターに代えて、結果の JSON と、入口に知らせる小さなレポーターだけにする。
    assert.deepEqual(args.slice(5), ['--trace=off', `--output=${join(root, home, 'raw', slug, one, 'output')}`, `--reporter=json,${at('scripts/run/playwright-notes.mjs')}`])
  })

  test('不合格なら、誤りの要点と画面の画像だけを残す。値は伏せ、画像でない物と外のファイルは写さない', async t => {
    const { root, evidence, run, result, left, clean } = site(t, `
const message = '\\u001b[31mError: 期待と違う\\u001b[39m\\n\\nExpected: "x"\\nReceived: "' + pass + '"\\n' + 'Authorization: Bearer ' + 'a'.repeat(20) + '\\n場所 ' + join(process.cwd(), 'tests/top.spec.ts') + ' と ' + join(homedir(), 'cache/x') + '\\n短い値 ab12 と cab123\\nCall log:\\n' + log + '\\n\\n  1 | code'
const at = name => join(output, 'x', name)
put(at('fail.png'), png); put(at('note.png'), 'text ' + pass); put(join(process.cwd(), 'outside.png'), png)
const image = (name, more) => ({ name, contentType: 'image/png', ...more })
report([suite('top.spec.ts', [spec('保存 ' + pass, 9, test('authenticated', 'unexpected', [once('failed', { errors: [{ message }], attachments: [
  image('screenshot', { path: at('fail.png') }), image('偽の画像', { path: at('note.png') }), image('外の画像', { path: join(process.cwd(), 'outside.png') }), image('添付', { body: Buffer.concat([png, Buffer.from('2')]).toString('base64') }),
  { name: 'trace', contentType: 'application/zip', path: at('trace.zip') }, { name: 'error-context', contentType: 'text/markdown', path: at('error-context.md') }] })]))])])`)
    const done = await answered(run(), 1)
    clean(done)
    assert.deepEqual([done.answer.outcome, done.answer.counts.failed], ['failed', 1])
    assert.deepEqual(done.answer.tests, [{ file: 'top.spec.ts', line: 9, title: '保存 ********', project: 'authenticated', status: 'failed', durationMs: 12, attempts: 1, errors: [`Error: 期待と違う\n\nExpected: "x"\nReceived: "********"\nAuthorization: Bearer ********\n場所 ${join('tests', 'top.spec.ts')} と ~/${join('cache', 'x')}\n短い値 ******** と cab123`] }])
    assert.deepEqual(result().tests, done.answer.tests)
    assert.deepEqual(filesUnder(evidence), ['80_playwright-result.json', '81_screenshot-2.png', '81_screenshot.png'])
    assert.ok(readFileSync(join(evidence, '81_screenshot.png')).equals(png))
    assert.deepEqual(left(), [])
    // やり直した分は、前の証跡を残して、番号を付けて足す。
    const again = await answered(run(), 1)
    assert.deepEqual(again.answer.evidence.map(path => path.split('/').at(-1)), ['80_playwright-result-2.json', '81_screenshot-3.png', '81_screenshot-4.png'])
    assert.equal(git(root, 'status', '--porcelain', '--', '.agent'), '')
  })

  test('ログインの失敗・設定の誤り・対象なし・飛ばしただけの実行は、合格にも不合格にもしない', async t => {
    const failure = `once('failed', { errors: [{ message: 'TimeoutError: locator.fill: 時間切れ\\nCall log:\\n' + log }] })`
    const cases = [
      [`report([suite('auth.setup.ts', [spec('authenticate', 6, test('setup', 'unexpected', [${failure}]))]), suite('top.spec.ts', [spec('開ける', 3, test('authenticated', 'skipped', []))])])`,
        ({ counts, support }) => { assert.equal(counts.notRun, 1); assert.deepEqual(support.map(({ title, errors }) => [title, errors]), [['authenticate', ['TimeoutError: locator.fill: 時間切れ']]]) }],
      // 結果の JSON が無いときは、標準出力の、誤りの文から先だけを使う。その前には、対象のコードが書いた物が混ざる。
      ["console.error('SyntaxError: playwright.config.ts: 読めない'); process.exit(1)", ({ errors }) => assert.deepEqual(errors, ['SyntaxError: playwright.config.ts: 読めない'])],
      ["report([], [{ message: 'Error: No tests found' }])", ({ errors }) => assert.deepEqual(errors, ['Error: No tests found'])],
      ["report([suite('top.spec.ts', [spec('開ける', 3, test('authenticated', 'skipped', [once('skipped')], [{ type: 'skip', description: '未対応の環境' }]))])])",
        ({ counts, tests }) => { assert.deepEqual([counts.skipped, counts.notRun], [1, 0]); assert.equal(tests[0].reason, '未対応の環境') }],
      // 始まった後に止められたテストは、飛ばしたのではなく、動き終えていない。
      ["report([suite('top.spec.ts', [spec('開ける', 3, test('authenticated', 'skipped', [once('interrupted')]))])])", ({ counts }) => assert.deepEqual([counts.skipped, counts.notRun], [0, 1])]
    ]
    for (const [body, expect] of cases) {
      const { run, left, clean } = site(t, body)
      const done = await answered(run(), 2)
      assert.equal(done.answer.outcome, 'not-run')
      expect(done.answer)
      clean(done)
      assert.deepEqual(left(), [])
    }
  })

  test('結果は、頼んだプロジェクトのテストだけで決める。準備と後始末の失敗は、分けて伝える', async t => {
    const rows = "suite('top.spec.ts', [spec('開ける', 3, test('authenticated', 'expected', [once('passed')]), test('unauthenticated', 'flaky', [once('failed'), once('passed')]))])"
    const cleanup = "suite('auth.teardown.ts', [spec('ログイン状態を消す', 5, test('cleanup', 'unexpected', [once('failed', { errors: [{ message: 'Error: EBUSY' }] })]))])"
    const { run } = site(t, `report([${rows}, ${cleanup}])`)
    const { answer } = await answered(run(['--project=authenticated', '--project=unauth*']), 0)
    assert.deepEqual([answer.counts.passed, answer.counts.flaky, answer.counts.failed, answer.support[0].errors], [1, 1, 0, ['Error: EBUSY']])
    await answered(run(['--project=cleanup']), 1)
    // 絞り込まなければ、全てのテストで決まる。
    await answered(run([]), 1)
  })

  test('プロジェクトは、空白で区切って並べた分も全て見る。頼んだどれかの不合格は、準備の失敗で隠さない', async t => {
    const failure = text => `once('failed', { errors: [{ message: 'Error: ${text}' }] })`
    const both = site(t, `report([suite('top.spec.ts', [spec('開ける', 3, test('one', 'expected', [once('passed')]), test('two', 'unexpected', [${failure('期待と違う')}]))])])`)
    for (const args of [['--project', 'one', 'two'], ['--project', 'one', '--project', 'two'], ['--project=one', '--project=two'], ['tests/top.spec.ts', '--project', 'one', 'two', '-g', '開ける']]) {
      const { answer } = await answered(both.run(args), 1)
      assert.deepEqual([answer.outcome, answer.counts.passed, answer.counts.failed, answer.support], ['failed', 1, 1, undefined], args.join(' '))
    }
    // 次のオプションの値は、プロジェクトの名前ではない。
    for (const args of [['--project', 'one'], ['--project', 'one', '-g', 'two'], ['--project=one', 'two']]) await answered(both.run(args), 0)

    // ログインに失敗して片方が動かなくても、未認証のほうが見つけた欠陥を先に伝える。
    const access = site(t, `report([suite('auth.setup.ts', [spec('authenticate', 6, test('setup', 'unexpected', [${failure('ログインできない')}]))]),
      suite('top.access.spec.ts', [spec('守られている', 3, test('authenticated', 'skipped', []), test('unauthenticated', 'unexpected', [${failure('未認証で入れる')}]))])])`)
    const { answer } = await answered(access.run(['--project=authenticated', '--project=unauthenticated']), 1)
    assert.deepEqual([answer.outcome, answer.counts.failed, answer.counts.notRun], ['failed', 1, 1])
    assert.deepEqual([answer.tests.filter(({ status }) => status === 'failed').map(({ project, errors }) => [project, errors]), answer.support.map(({ title }) => title)], [[['unauthenticated', ['Error: 未認証で入れる']]], ['authenticate']])
    // ログインを伴うほうだけを頼んだときは、対象の不合格ではない。
    assert.equal((await answered(access.run(['--project=authenticated']), 2)).answer.outcome, 'not-run')
  })

  test('対象に入っている道具は、npx と同じに、名前だけで呼べる。モノレポでは、リポジトリのルートの分も探す', async t => {
    const { root, run } = site(t, `put(join(process.cwd(), 'ran.json'), JSON.stringify(['v100-near', 'v100-both', 'v100-far'].map(name => execSync(name, { encoding: 'utf8' }).trim())))
${passing}`, { inner: 'apps/web' })
    const tool = (folder, name) => {
      const file = `${folder}node_modules/.bin/${name}`, says = folder ? 'app' : 'root'
      write(root, `${file}.cmd`, `@echo ${says}\r\n`)
      write(root, file, `#!/bin/sh\necho ${says}\n`)
      if (!windows) chmodSync(join(root, file), 0o755)
    }
    for (const [folder, name] of [['apps/web/', 'v100-near'], ['apps/web/', 'v100-both'], ['', 'v100-both'], ['', 'v100-far']]) tool(folder, name)
    await answered(run(), 0)
    assert.deepEqual(JSON.parse(readFileSync(join(root, 'apps/web/ran.json'), 'utf8')), ['app', 'app', 'root'])
  })

  test('モノレポでは、試験対象のフォルダで動かし、置き場は、リポジトリのルートに作る', async t => {
    const { root, common, call, run, seen, left } = site(t, passing, { inner: 'apps/web' })
    assert.equal((await answered(run(undefined, '--keep-trace'), 0)).answer.kept, `${home}/raw/${slug}/${one}`)
    assert.equal(resolve(seen().cwd), join(root, 'apps/web'))
    assert.ok(left().includes(`raw/${slug}/${one}/output/x/trace.zip`))
    await answered(call('discard', ...common), 0)
    assert.deepEqual([left(), existsSync(join(root, 'apps/web/.agent'))], [[], false])
  })

  test('時間を過ぎたら、ランナーとその子を止め、残った物を消す', async t => {
    // Windows 以外では、終わる合図を無視する子と、ランナー自身が無視する場合も見る。
    for (const stubborn of windows ? [false] : [false, true]) {
      const { root, run, left, clean } = site(t, `${stubborn ? "process.on('SIGINT', () => {})" : ''}
const beat = "process.on('SIGINT', () => {}); setInterval(() => require('fs').appendFileSync(process.argv[1], '.'), 20)"
spawn(process.execPath, ['-e', beat, join(process.cwd(), 'beat.txt')], { stdio: 'ignore', windowsHide: true })
const [ended, cut, last] = [['a', 3, '開ける'], ['b', 6, '閉じる'], ['c', 9, '保存 ' + pass]].map(([id, line, title]) => running(id, 'authenticated', 'top.spec.ts', line, title))
tell('onTestBegin', ended); tell('onTestEnd', ended, { status: 'passed' }); tell('onTestBegin', cut); tell('onTestEnd', cut, { status: 'interrupted' }); tell('onTestBegin', last)
console.log('Error: 途中の誤り ' + pass)
setInterval(() => put(join(output, 'x/late.txt'), pass), 20)`)
      const done = await answered(run(undefined, '--timeout-sec', '6'), 3)
      // 標準出力の文は、どこで止まったかの手掛かりにならず、値が混ざるので使わない。途中だったテストだけを伝える。
      assert.deepEqual([done.answer.outcome, done.answer.errors], ['timed-out', undefined])
      assert.deepEqual(done.answer.running, [[6, '閉じる'], [9, '保存 ********']].map(([line, title]) => ({ file: 'top.spec.ts', line, title, project: 'authenticated' })))
      clean(done)
      const beats = () => statSync(join(root, 'beat.txt')).size
      const stopped = beats()
      assert.ok(stopped > 0, '試験の準備の誤り: 子が動いていない')
      await wait(300)
      assert.equal(beats(), stopped, 'ランナーの子が残っている')
      assert.deepEqual(left(), [])
    }
  })

  test('テストの前か、テストが終わった後の後始末で止まったまま時間を過ぎたら、途中のテストが無いことを伝える', async t => {
    const stuck = "console.log('Error: ' + process.env.E2E_PASS); await new Promise(() => setInterval(() => {}, 1000))"
    for (const [body, early] of [[passing, stuck], [`const only = running('a', 'authenticated', 'top.spec.ts', 3, '開ける'); tell('onTestBegin', only); tell('onTestEnd', only, { status: 'passed' }); ${stuck}`, '']]) {
      const { run, left, clean } = site(t, body, { early })
      const done = await answered(run(undefined, '--timeout-sec', '3'), 3)
      assert.deepEqual([done.answer.outcome, done.answer.errors, done.answer.running, done.answer.tests], ['timed-out', undefined, [], undefined])
      clean(done)
      assert.deepEqual(left(), [])
    }
  })

  test('外から止められたら、ランナーを止め、残った物を消す', { skip: windows ? 'Windows では、外から止めると片付けの機会が無い（手順書は discard を案内する）' : false }, async t => {
    const { root, common, evidence, left } = site(t, "put(join(process.cwd(), 'ready'), ''); setInterval(() => {}, 1000)")
    const { spawn } = await import('node:child_process')
    const child = spawn(process.execPath, [at('scripts/run/run-playwright.mjs'), 'run', ...common, '--evidence', evidence, '--'], { env: { ...process.env, ...isolated }, stdio: 'ignore' })
    const ended = new Promise(done => child.on('exit', done))
    while (!existsSync(join(root, 'ready'))) await wait(20)
    child.kill('SIGTERM')
    assert.equal(await ended, 143)
    assert.deepEqual(left(), [])
  })

  test('--keep-trace は、生の出力だけを置き場に残す。discard は、その作業の分だけを消す。次の実行は、残りを消してから始める', async t => {
    const { root, common, call, run, seen, left, clean } = site(t)
    write(root, `${home}/raw/${slug}/${other}/keep.txt`, '別の作業')
    write(root, `${home}/auth/${slug}/${other}/user.json`, '別の作業')
    const others = [`auth/${slug}/${other}/user.json`, `raw/${slug}/${other}/keep.txt`]
    const done = await answered(run(undefined, '--keep-trace'), 0)
    clean(done)
    assert.equal(done.answer.kept, `${home}/raw/${slug}/${one}`)
    assert.ok(seen().args.includes('--trace=retain-on-failure'))
    if (!windows) assert.equal(lstatSync(join(root, home, 'raw', slug, one)).mode & 0o777, 0o700)
    assert.deepEqual(left().filter(path => !others.includes(path)).map(path => path.replace(`raw/${slug}/${one}/`, '')), ['output.txt', 'output/x/error-context.md', 'output/x/trace.zip', 'result.json'])
    assert.equal(git(root, 'status', '--porcelain', '--', '.agent'), '')

    // 生の出力は、上で残した分。ログイン状態は、途中で止まった実行が残した形。
    for (const trace of [true, false]) {
      if (!trace) write(root, `${home}/auth/${slug}/${one}/user.json`, '残り')
      assert.equal((await answered(run(), 0)).answer.kept, undefined)
      assert.equal(seen().before, false, '前の実行の残りがあるまま始めた')
    }
    await answered(run(undefined, '--keep-trace'), 0)
    write(root, `${home}/auth/${slug}/${one}/user.json`, '残り')
    const { answer } = await answered(call('discard', ...common), 0)
    assert.deepEqual(answer, { ok: true, removed: [`${home}/auth/${slug}/${one}`, `${home}/raw/${slug}/${one}`], left: [] })
    assert.deepEqual(left(), others)
    assert.deepEqual((await answered(call('discard', ...common), 0)).answer.removed, [])
  })

  test('置き場を使えなければ、ランナーを起こさずに止まる。未除外は、知らせて続ける', async t => {
    for (const place of [`${home}/auth`, `${home}/raw/${slug}`]) {
      const { root, run, evidence } = site(t), beyond = outside(t)
      linkDirectory(root, place, beyond.root)
      await refused(run(), /LINKED_PATH/, 4)
      assert.ok(!existsSync(join(root, 'seen.json')) && !existsSync(evidence))
      assertUntouched(beyond, place)
    }
    const { root, common, call, run } = site(t)
    write(root, `${home}/auth/${slug}/${one}/user.json`, token)
    git(root, 'add', '--force', '--', `${home}/auth/${slug}/${one}/user.json`)
    for (const action of [run(), call('discard', ...common)]) await refused(action, /TRACKED_FILES/, 4)
    assert.ok(existsSync(join(root, home, 'auth', slug, one, 'user.json')) && !existsSync(join(root, 'seen.json')))
    assert.equal((await answered(site(t, passing, { ignored: false }).run(), 0)).answer.ignored, false)
  })

  test('生の出力の置き場を変える引数、証跡の外への保存、足りない指定は、動かす前に断る', async t => {
    const { root, evidence, common, call, run, seen } = site(t)
    for (const arg of ['--reporter=html', '--reporter', '--output=x', '--trace=on', '--trace', '--ui', '--ui-port=1', '--debug', '--last-failed-file=x']) await refused(run([arg]), /渡せません/, 64)
    for (const seconds of ['0', '-1', '1.5', 'x', '86401']) await refused(run(undefined, `--timeout-sec=${seconds}`), /秒数/, 64)
    const away = [join(root, 'out'), join(dirname(evidence), 'memo'), join(dirname(dirname(evidence)), 'run-1/TC-FUNC-001'), slashed(evidence).replace(slashed(root), '.'), `${evidence}/../../../../TC-FUNC-001`]
    for (const place of [...away, undefined]) await refused(call('run', ...common, ...(place ? ['--evidence', place] : []), '--'), /./, place?.includes('..') ? null : 64)
    const beyond = outside(t), linked = site(t)
    linkDirectory(dirname(dirname(linked.evidence)), 'R20261213-101100', beyond.root)
    await refused(linked.run(), /リンク/)
    assertUntouched(beyond, '証跡')
    assert.throws(seen)
  })

  test('ブラウザが入っていなければ、対象の不合格としない', async t => {
    const { run, clean } = site(t, "report([suite('top.spec.ts', [spec('開ける', 3, test('authenticated', 'unexpected', [once('failed', { errors: [{ message: \"Error: browserType.launch: Executable doesn't exist at \" + join(homedir(), 'ms-playwright/chrome') }] })]))])])")
    const done = await answered(run(), 69)
    clean(done)
    assert.match(done.answer.tests[0].errors[0], /Executable doesn't exist at ~/)
  })

  test('Playwright Test が入っていなければ、取得せずに、そう答える', async t => {
    const { root, run, evidence } = site(t, null)
    const before = snapshot(root)
    assert.equal((await answered(run(), 69)).answer.outcome, 'not-installed')
    assert.ok(!existsSync(evidence))
    assertUnchanged(before, snapshot(root))
  })

  test('共通の手順書の命令で、実走し、残した生の出力を消せる', async t => {
    const { root, evidence, left } = site(t)
    const [run, discard] = [' run ', ' discard '].map(action => code(rules, 'run-playwright.mjs', action).replaceAll('<SUT の project= ルートの絶対パス>', '$SUT').replaceAll('<target-slug>', slug).replaceAll('<作業 ID>', one).replace(/<\{base\}[^>]+>/, '$EVIDENCE').replace(/tests\/<[^>]+>/, 'tests/top'))
    const variables = { SUT: root, EVIDENCE: evidence }
    assert.equal((await answered(shell(run, variables), 0)).answer.outcome, 'passed')
    assert.equal((await answered(shell(run.replace(' -- ', ' --keep-trace -- '), variables), 0)).answer.kept, `${home}/raw/${slug}/${one}`)
    assert.notDeepEqual(left(), [])
    await answered(shell(discard, variables), 0)
    assert.deepEqual(left(), [])
  })

  test('4 つの実行スキルの手順書の命令が、そのまま動く', async t => {
    for (const name of ['functional', 'integration', 'scenario', 'security']) {
      const { root, evidence, seen } = site(t, "report([suite('top.spec.ts', [spec('開ける', 3, ...args.filter(arg => arg.startsWith('--project=')).map(arg => test(arg.slice(10), 'expected', [once('passed')])))])])")
      const values = { '<SUT の project= ルート>': '$SUT', '<target-slug>': slug, '<作業 ID>': one, '<{base}/{target-slug}/evidence/{run_id}/{case_id}>': '$EVIDENCE', '<timeout_sec>': '30' }
      let command = code(`skills/test-run-${name}/references/${name}-execution.md`, 'run-playwright.mjs').replace(/tests\/<[^>]+>/, 'tests/top')
      for (const [blank, value] of Object.entries(values)) { assert.ok(command.includes(blank), `${name}: ${blank}`); command = command.replaceAll(blank, value) }
      const { answer } = await answered(shell(command, { SUT: root, EVIDENCE: evidence }), 0)
      assert.equal(answer.counts.passed, name === 'security' ? 2 : 1)
      assert.equal(seen().task, one)
      // 後始末と、終了コードの読み方は、共通の手順書を指す。消せずに残った物は、必ず確かめて伝える。
      const text = read(`skills/test-run-${name}/references/${name}-execution.md`)
      assert.match(text, /playwright-test\.md` 2\.2/)
      assert.match(text, /結果に `left` が無いことを確かめる/)
    }
  })
})

describe('deep-test 本物の Playwright Test', { concurrency: 1 }, () => {
  const kit = process.env.V100_PLAYWRIGHT_TEST
  const skip = kit ? false : '環境変数 V100_PLAYWRIGHT_TEST（@playwright/test の入った node_modules を持つフォルダの絶対パス）が無い'
  const user = ['tester-unique', 'example.invalid'].join('@'), pass = ['Pa"ss', 'w0rd&', '4711+x/y'].join(''), prefix = ['SESSION', 'TOKEN'].join('-')
  // URL や JSON の中で形が変わっても、そのまま残る所で探す。
  const secrets = ['tester-unique', 'ssw0rd', '4711', prefix]
  const imports = "import { test, expect } from '@playwright/test'\n"

  // ログインのある最小のアプリ。127.0.0.1 だけで待つ。get は、入力した値を URL に載せるフォーム。
  function application(t, { stuck = false, get = false, flags = 'HttpOnly' } = {}) {
    let count = 0
    const server = createServer((request, response) => {
      const page = (status, body, headers = {}) => { response.writeHead(status, { 'content-type': 'text/html; charset=utf-8', ...headers }); response.end(`<!doctype html><html lang="ja"><title>t</title><body>${body}</body></html>`) }
      if (request.url === '/login' && request.method === 'POST') return page(302, '', { location: '/dashboard', 'set-cookie': `session=${prefix}-${++count}; ${flags}; Path=/` })
      if (request.url === '/login') return page(200, `<form method="${get ? 'get' : 'post'}" action="${get ? '/enter' : '/login'}"><label>ユーザー名 <input name="u"></label><label>パスワード <input type="password" name="p"></label><button type="${stuck ? 'button' : 'submit'}">ログイン</button></form>`)
      if (request.url.startsWith('/enter')) return page(200, '<h1>まだ入れない</h1>')
      return request.headers.cookie?.includes(prefix) ? page(200, '<h1>ダッシュボード</h1>') : page(302, '', { location: '/login' })
    })
    t.after(() => { server.closeAllConnections(); server.close() })
    return new Promise(done => server.listen(0, '127.0.0.1', () => done(`http://127.0.0.1:${server.address().port}`)))
  }

  // 手順書のコードで作った対象で、1 つの spec を動かす。画面の表示・証跡・置き場のどこにも、値が無いことを確かめる。
  async function play(t, { title, exit, app, spec = 'top.spec.ts', body, code: given = `${imports}test('開ける', async ({ page }, info) => { ${body} })\n`, images = [], access = false, dotenv = false, more = [] }) {
    const { root, folder } = project(t), url = await application(t, app)
    symlinkSync(join(kit, 'node_modules'), join(root, 'node_modules'), windows ? 'junction' : 'dir')
    for (const name of ['auth-state', 'auth.setup', 'auth.teardown']) write(root, `tests/${name}.ts`, code(patterns, `// tests/${name}.ts`))
    write(root, 'playwright.config.ts', code(rules, 'defineConfig').replace('export default', dotenv ? "process.loadEnvFile('.env');\nexport default" : 'export default'))
    if (dotenv) write(root, '.env', `E2E_PASS='${pass}'\n`)
    write(root, 'package.json', '{ "private": true }')
    write(root, `tests/${spec}`, given)
    const evidence = join(folder, 'workspace/deep-test', slug, 'evidence/R20261213-101100/TC-FUNC-001'), common = ['--sut', root, '--target', slug, '--task', one]
    // ブラウザは、利用者のホームの下（ms-playwright）にあるものを使う。
    const env = { ...isolated, HOME: process.env.HOME, USERPROFILE: process.env.USERPROFILE, BASE_URL: url, E2E_USER: user, ...(!dotenv && { E2E_PASS: pass }) }
    const done = await entry(['run', ...common, '--evidence', evidence, ...more, '--', `tests/${spec}`, '--project=authenticated', ...(access ? ['--project=unauthenticated'] : [])], env)
    assert.equal(done.code, exit, `${title}: ${explain(done)}`)
    assert.deepEqual(filesUnder(evidence), ['80_playwright-result.json', ...images], title)
    for (const value of secrets) {
      assert.ok(!explain(done).includes(value), `${title}: 画面の表示に秘密の値がある`)
      for (const file of filesUnder(evidence)) assert.ok(!readFileSync(join(evidence, file)).includes(value), `${title}: ${file} に秘密の値がある`)
    }
    if (!more.includes('--keep-trace')) assert.deepEqual(filesUnder(join(root, home)), [], title)
    return { answer: JSON.parse(done.stdout), raw: join(root, home, 'raw', slug, one), discard: () => entry(['discard', ...common]) }
  }
  const heading = name => `await page.goto('/dashboard'); await expect(page.getByRole('heading', { name: '${name}' })).toBeVisible({ timeout: 2000 })`
  const screen = ['81_screenshot.png']

  test('手順書のコードと命令で、ログインを伴う試験の合格・不合格・ログインの失敗・認可の確認のどれでも、秘密の値が残らない', { skip }, async t => {
    const access = "await page.goto('/dashboard'); await expect(page).toHaveURL(info.project.name === 'unauthenticated' ? /login/ : /dashboard/)"
    assert.equal((await play(t, { title: '合格', exit: 0, body: heading('ダッシュボード') })).answer.counts.passed, 1)
    await play(t, { title: '不合格', exit: 1, body: heading('無い見出し'), images: screen })
    await play(t, { title: 'ログインの失敗', exit: 2, app: { stuck: true }, body: heading('ダッシュボード'), images: screen })
    assert.equal((await play(t, { title: '認可の確認', exit: 0, spec: 'top.access.spec.ts', body: access, access: true })).answer.counts.passed, 2)
  })

  test('誤りの文に値が出る書き方でも、伏せてから残す。足りなかった所は読める', { skip }, async t => {
    const [first] = (await play(t, {
      title: 'Cookie の属性', exit: 1, images: screen, body: "await page.goto('/dashboard'); const [cookie] = await page.context().cookies(); expect(cookie).toEqual(expect.objectContaining({ secure: true }))"
    })).answer.tests
    assert.match(first.errors[0], /"secure": false/)
    assert.match(first.errors[0], /"value": "\*{8}"/)
    const [typed] = (await play(t, { title: '.env のパスワード', exit: 1, images: screen, dotenv: true, body: "await page.goto('/login'); await expect(page.getByLabel('パスワード')).toHaveValue(process.env.E2E_PASS!, { timeout: 500 })" })).answer.tests
    assert.match(typed.errors[0], /Expected: "\*{8}"/)
    const { support } = (await play(t, { title: 'URL に載せるフォーム', exit: 2, images: screen, app: { get: true }, body: heading('ダッシュボード') })).answer
    assert.match(support[0].errors[0], /\/enter\?u=\*+&p=\*+/)
  })

  test('手順書の、Cookie とトークンの確かめ方は、属性がそろえば合格し、足りなければ、伏せる前の文にも値を出さずに落ちる', { skip }, async t => {
    const given = { spec: 'session.spec.ts', code: code(patterns, '// tests/session.spec.ts') }
    assert.equal((await play(t, { title: '属性がそろう', exit: 0, app: { flags: 'HttpOnly; Secure' }, ...given })).answer.counts.passed, 2)
    const { answer, raw, discard } = await play(t, { title: '属性が足りない', exit: 1, app: { flags: 'SameSite=Lax' }, more: ['--keep-trace'], ...given })
    assert.equal(answer.counts.failed, 2)
    const errors = suites => suites.flatMap(suite => [...(suite.specs ?? []).flatMap(spec => spec.tests.flatMap(item => item.results.flatMap(result => result.errors.map(error => error.message)))), ...errors(suite.suites ?? [])])
    const written = errors(JSON.parse(readFileSync(join(raw, 'result.json'), 'utf8')).suites)
    assert.equal(written.length, 2)
    for (const value of secrets) assert.ok(!written.join('\n').includes(value), '伏せる前の文に値がある')
    assert.equal((await discard()).code, 0)
    assert.ok(!existsSync(raw))
  })

  test('時間を過ぎたら、途中だったテストを伝え、ログイン状態も生の出力も残さない', { skip }, async t => {
    const { answer } = await play(t, { title: '時間切れ', exit: 3, body: "await page.goto('/dashboard'); await page.waitForTimeout(60_000)", more: ['--timeout-sec', '12'] })
    assert.deepEqual(answer.running, [{ file: 'top.spec.ts', line: 2, title: '開ける', project: 'authenticated' }])
  })
})
