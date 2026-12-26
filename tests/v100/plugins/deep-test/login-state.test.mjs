// deep-test のログイン状態の置き場と、Playwright Test の実走の入口。
// 期待値は、playwright-test.md 2 章・3.1 と fixture-procedures.md 5.1、利用者の決定（未除外は警告だけで続ける）から決める。
// ランナーは、結果の形を本物（1.61.0）に合わせた代わりを置く。本物での確かめは、環境変数 V100_PLAYWRIGHT_TEST に、
// @playwright/test の入った node_modules を持つフォルダの絶対パスがあるときだけ動く（取得はしない）。
import assert from 'node:assert/strict'
import { existsSync, lstatSync, mkdirSync, readFileSync, readdirSync, rmdirSync, rmSync, statSync, symlinkSync, unlinkSync } from 'node:fs'
import { createServer } from 'node:http'
import { dirname, isAbsolute, join, resolve } from 'node:path'
import { describe, test } from 'node:test'
import { setTimeout as wait } from 'node:timers/promises'
import { linkDirectory, outside, assertUntouched } from '../../support/links.mjs'
import { project } from '../../support/packaged.mjs'
import { assertUnchanged, filesUnder, git, launch, snapshot, temporary, windows, write } from '../../support/repo.mjs'
import { at, code, explain, isolated, read, refused, shell, slashed, succeeds } from './helper.mjs'

const patterns = 'skills/test-fixture/references/fixture-patterns.md', rules = 'references/playwright-test.md'
const home = '.agent/.local/plugins/deep-test', slug = 'sample-web-app', one = '20261213_01_確認', other = '20261213_02_別の作業'
// どこから起こしても同じに動くことも見るため、入口は、対象と関係の無いフォルダから起こす。
const elsewhere = temporary(null, 'v100-cwd-')
const entry = (args, env = isolated) => launch(process.execPath, [at('scripts/run/run-playwright.mjs'), ...args], { cwd: elsewhere, env })
// リンクだけを外す。指す先には触れない。
const unlink = path => (windows ? rmdirSync : unlinkSync)(path)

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

  test('未除外なら知らせるだけで続け、何も書かない。除外は、実際に書くファイルの場所で確かめる', async t => {
    const cases = [
      ['/.agent/.local/\n', true], ['', false],
      // 作業領域の全体は除外に見えても、書く場所だけが取り消されている。
      ['/.agent/.local/*\n!/.agent/.local/plugins/\n', false],
      [`/.agent/.local/*\n!/.agent/.local/plugins/\n/${home}/*\n!/${home}/auth/\n`, false],
      [`/.agent/.local/*\n!/.agent/.local/plugins/\n/${home}/*\n!/${home}/raw/\n`, false],
      [`/.agent/.local/*\n!/.agent/.local/plugins/\n/${home}/auth/\n/${home}/raw/\n`, true]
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
    const rows = (user, admin) => [{ file: 'tests/.auth/user.json', ...user }, { file: 'tests/.auth/admin.json', ...admin }]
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
  const user = 'user-unique-4711', pass = ['pass', 'word', 'unique', '4711'].join('-'), token = ['session', 'token', 'unique'].join('-')
  // コードに直に書いた値は、環境変数からは分からない。操作の記録の形で見分ける。
  const literal = ['literal', 'secret', '55'].join('-'), secrets = [user, pass, token, literal]
  const png = Buffer.from('89504e470d0a1a0a0000', 'hex')

  // 代わりのランナー。渡されたものを控えてから、body を実行する。body では、下の道具が使える。
  const stub = body => `import { appendFileSync, existsSync, mkdirSync, readdirSync, writeFileSync } from 'node:fs'
import { spawn } from 'node:child_process'
import { homedir } from 'node:os'
import { dirname, join } from 'node:path'
const args = process.argv.slice(2), option = name => args.find(arg => arg.startsWith(name + '='))?.slice(name.length + 1)
const { E2E_PASS: pass, E2E_TOKEN: token, DEEP_TEST_TASK: task, PLAYWRIGHT_JSON_OUTPUT_FILE: result } = process.env
const output = option('--output'), place = join(output, '../../../..'), state = join(place, 'auth/${slug}', task, 'user.json')
const put = (path, data) => { mkdirSync(dirname(path), { recursive: true }); writeFileSync(path, data) }
const png = Buffer.from('${png.toString('hex')}', 'hex')
put(join(process.cwd(), 'seen.json'), JSON.stringify({ args, cwd: process.cwd(), task, before: existsSync(output) || existsSync(state) }))
// 標準出力・トレース・失敗時の記録には、入力した値が入る。
const log = '  - fill("' + pass + '")', shown = '- textbox "パスワード" [ref=e5]: ' + pass
put(state, JSON.stringify({ cookies: [{ name: 'session', value: token }], origins: [] }))
put(join(output, 'x/trace.zip'), 'PK' + pass)
put(join(output, 'x/error-context.md'), shown)
console.log(log); console.error(shown); console.log('  \\x1b[1mpw:api \\x1b[0m  fill("${literal}")')
const once = (status, more = {}) => ({ status, duration: 12.4, retry: 0, errors: [], attachments: [], ...more })
const test = (projectName, status, results, annotations = []) => ({ projectName, projectId: projectName, status, expectedStatus: 'passed', annotations, results })
const spec = (title, line, ...tests) => ({ title, line, column: 1, tests })
const inFile = (file, specs) => specs.map(item => ({ ...item, file }))
const suite = (file, specs, suites = []) => ({ title: file, file, line: 0, column: 0, specs: inFile(file, specs), suites: suites.map(inner => ({ ...inner, file, specs: inFile(file, inner.specs) })) })
const report = (suites, errors = []) => put(result, JSON.stringify({ config: { version: '1.61.0', rootDir: process.cwd() }, suites, errors, stats: { startTime: '2026-12-13T01:11:00.000Z' } }))
${body}
`
  const passing = `report([suite('auth.setup.ts', [spec('authenticate', 6, test('setup', 'expected', [once('passed')]))]),
  suite('top.spec.ts', [], [{ title: '一覧', line: 2, specs: [spec('開ける', 3, test('authenticated', 'expected', [once('passed')]))] }])])`

  // inner は、モノレポの中の、試験対象のフォルダ。
  function site(t, body = passing, { inner = '', ...options } = {}) {
    const { root, folder } = project(t, options), sut = join(root, inner)
    mkdirSync(sut, { recursive: true })
    if (body !== null) {
      write(sut, 'node_modules/@playwright/test/package.json', '{ "name": "@playwright/test", "type": "module", "exports": { "./package.json": "./package.json" } }')
      write(sut, 'node_modules/@playwright/test/cli.js', stub(body))
    }
    const evidence = join(folder, 'workspace/deep-test', slug, 'evidence/R20261213-101100/TC-FUNC-001')
    const common = ['--sut', sut, '--target', slug, '--task', one]
    const env = { ...isolated, E2E_USER: user, E2E_PASS: pass, E2E_TOKEN: token, E2E_PIN_PW: 'ab12' }
    const call = (...args) => entry(args, env)
    const run = (args = ['--project=authenticated'], ...more) => call('run', ...common, '--evidence', evidence, ...more, '--', ...args)
    const result = (name = '80_playwright-result.json') => JSON.parse(readFileSync(join(evidence, name), 'utf8'))
    const seen = () => JSON.parse(readFileSync(join(sut, 'seen.json'), 'utf8'))
    const left = () => filesUnder(join(root, home))
    // 入力した値も、ログイン状態も、証跡と画面の表示に無いこと。
    const clean = ({ stdout, stderr }) => {
      for (const value of secrets) {
        assert.ok(!`${stdout}${stderr}`.includes(value), '画面の表示に秘密の値がある')
        for (const file of filesUnder(evidence)) assert.ok(!readFileSync(join(evidence, file)).includes(value), `${file} に秘密の値がある`)
      }
    }
    return { root, evidence, common, call, run, result, seen, left, clean }
  }
  const answered = async (promise, exit) => { const done = await promise; assert.equal(done.code, exit, explain(done)); return { ...done, answer: JSON.parse(done.stdout) } }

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
    assert.deepEqual(args.slice(5), ['--reporter=json', '--trace=off', `--output=${join(root, home, 'raw', slug, one, 'output')}`])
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
      ["console.error('SyntaxError: playwright.config.ts: 読めない'); process.exit(1)", ({ errors }) => assert.match(errors[0], /SyntaxError: playwright\.config\.ts: 読めない$/)],
      ["report([], [{ message: 'Error: No tests found' }])", ({ errors }) => assert.deepEqual(errors, ['Error: No tests found'])],
      ["report([suite('top.spec.ts', [spec('開ける', 3, test('authenticated', 'skipped', [once('skipped')], [{ type: 'skip', description: '未対応の環境' }]))])])",
        ({ counts, tests }) => { assert.deepEqual([counts.skipped, counts.notRun], [1, 0]); assert.equal(tests[0].reason, '未対応の環境') }]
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
setInterval(() => put(join(output, 'x/late.txt'), pass), 20)`)
      const done = await answered(run(undefined, '--timeout-sec', '6'), 3)
      assert.equal(done.answer.outcome, 'timed-out')
      clean(done)
      const beats = () => statSync(join(root, 'beat.txt')).size
      const stopped = beats()
      assert.ok(stopped > 0, '試験の準備の誤り: 子が動いていない')
      await wait(300)
      assert.equal(beats(), stopped, 'ランナーの子が残っている')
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

    assert.equal((await answered(run(), 0)).answer.kept, undefined)
    assert.equal(seen().before, false, '前の実行の残りがあるまま始めた')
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
  const user = 'user-unique-4711', pass = ['pass', 'word', 'unique', '4711'].join('-'), prefix = ['SESSION', 'TOKEN'].join('-')

  // ログインのある最小のアプリ。127.0.0.1 だけで待つ。
  function application(t, { stuck = false } = {}) {
    let count = 0
    const server = createServer((request, response) => {
      const page = (status, body, headers = {}) => { response.writeHead(status, { 'content-type': 'text/html; charset=utf-8', ...headers }); response.end(`<!doctype html><html lang="ja"><title>t</title><body>${body}</body></html>`) }
      if (request.url === '/login' && request.method === 'POST') return page(302, '', { location: '/dashboard', 'set-cookie': `session=${prefix}-${++count}; HttpOnly; Path=/` })
      if (request.url === '/login') return page(200, `<form method="post" action="/login"><label>ユーザー名 <input name="u"></label><label>パスワード <input type="password" name="p"></label><button type="${stuck ? 'button' : 'submit'}">ログイン</button></form>`)
      return request.headers.cookie?.includes(prefix) ? page(200, '<h1>ダッシュボード</h1>') : page(302, '', { location: '/login' })
    })
    t.after(() => server.close())
    return new Promise(done => server.listen(0, '127.0.0.1', () => done(`http://127.0.0.1:${server.address().port}`)))
  }

  test('手順書のコードと命令で、ログインを伴う試験の合格・不合格・ログインの失敗・認可の確認のどれでも、秘密の値が残らない', { skip }, async t => {
    const heading = name => `await page.goto('/dashboard'); await expect(page.getByRole('heading', { name: '${name}' })).toBeVisible({ timeout: 2000 })`
    const access = "await page.goto('/dashboard'); await expect(page).toHaveURL(info.project.name === 'unauthenticated' ? /login/ : /dashboard/)"
    const cases = [
      ['合格', 0, {}, 'top.spec.ts', heading('ダッシュボード'), []], ['不合格', 1, {}, 'top.spec.ts', heading('無い見出し'), ['81_screenshot.png']],
      ['ログインの失敗', 2, { stuck: true }, 'top.spec.ts', heading('ダッシュボード'), ['81_screenshot.png']], ['認可の確認', 0, {}, 'top.access.spec.ts', access, [], ['--project=unauthenticated']]
    ]
    for (const [title, exit, app, spec, body, images, more = []] of cases) {
      const { root, folder } = project(t), url = await application(t, app)
      symlinkSync(join(kit, 'node_modules'), join(root, 'node_modules'), windows ? 'junction' : 'dir')
      for (const name of ['auth-state', 'auth.setup', 'auth.teardown']) write(root, `tests/${name}.ts`, code(patterns, `// tests/${name}.ts`))
      write(root, 'playwright.config.ts', code(rules, 'defineConfig'))
      write(root, 'package.json', '{ "private": true }')
      write(root, `tests/${spec}`, `import { test, expect } from '@playwright/test'\ntest('開ける', async ({ page }, info) => { ${body} })\n`)
      const evidence = join(folder, 'workspace/deep-test', slug, 'evidence/R20261213-101100/TC-FUNC-001')
      // ブラウザは、利用者のホームの下（ms-playwright）にあるものを使う。
      const done = await entry(['run', '--sut', root, '--target', slug, '--task', one, '--evidence', evidence, '--', `tests/${spec}`, '--project=authenticated', ...more],
        { ...isolated, HOME: process.env.HOME, USERPROFILE: process.env.USERPROFILE, BASE_URL: url, E2E_USER: user, E2E_PASS: pass })
      assert.equal(done.code, exit, `${title}: ${explain(done)}`)
      if (!exit) assert.equal(JSON.parse(done.stdout).counts.passed, 1 + more.length)
      assert.deepEqual(filesUnder(evidence), ['80_playwright-result.json', ...images], title)
      for (const value of [user, pass, prefix]) {
        assert.ok(!explain(done).includes(value), `${title}: 画面の表示に秘密の値がある`)
        for (const file of filesUnder(evidence)) assert.ok(!readFileSync(join(evidence, file)).includes(value), `${title}: ${file} に秘密の値がある`)
      }
      assert.deepEqual(filesUnder(join(root, home)), [], title)
    }
  })
})
