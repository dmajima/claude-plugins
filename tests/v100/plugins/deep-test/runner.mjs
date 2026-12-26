// 実走の入口（run-playwright.mjs）の試験で使う、入口の起動と、代わりのランナー。ここには期待値を置かない。
import assert from 'node:assert/strict'
import { mkdirSync, readFileSync, rmdirSync, unlinkSync } from 'node:fs'
import { join } from 'node:path'
import { project } from '../../support/packaged.mjs'
import { filesUnder, launch, temporary, windows, write } from '../../support/repo.mjs'
import { explain, isolated, plugin } from './helper.mjs'

export const home = '.agent/.local/plugins/deep-test', slug = 'sample-web-app', one = '20261213_01_確認', other = '20261213_02_別の作業'
// どこから起こしても同じに動くことも見るため、入口は、対象と関係の無いフォルダから起こす。
const elsewhere = temporary(null, 'v100-cwd-')
export const entry = (args, env = isolated, folder = plugin) => launch(process.execPath, [join(folder, 'scripts/run/run-playwright.mjs'), ...args], { cwd: elsewhere, env })
export const answered = async (promise, exit) => { const done = await promise; assert.equal(done.code, exit, explain(done)); return { ...done, answer: JSON.parse(done.stdout) } }
// リンクだけを外す。指す先には触れない。
export const unlink = path => (windows ? rmdirSync : unlinkSync)(path)

export const user = 'user-unique-4711', pass = ['pass', 'word', 'unique', '4711'].join('-'), token = ['session', 'token', 'unique'].join('-')
// コードに直に書いた値は、環境変数からは分からない。操作の記録の形で見分ける。
export const literal = ['literal', 'secret', '55'].join('-')
export const png = Buffer.from('89504e470d0a1a0a0000', 'hex')

// 代わりのランナー。結果の形と、レポーターの呼び出し（公開されている Reporter API）を、本物の 1.61.0 に合わせる。
// 渡されたものを控えてから、設定ファイルの読み込み（early）・ログイン・本体（body）の順に進む。early と body では、下の道具が使える。
const stub = (body, early) => `import { existsSync, mkdirSync, statSync, writeFileSync } from 'node:fs'
import { execSync, spawn } from 'node:child_process'
import { homedir } from 'node:os'
import { dirname, join } from 'node:path'
import { pathToFileURL } from 'node:url'
const args = process.argv.slice(2), option = name => args.find(arg => arg.startsWith(name + '='))?.slice(name.length + 1)
const { E2E_TOKEN: token, DEEP_TEST_TASK: task, PLAYWRIGHT_JSON_OUTPUT_FILE: result } = process.env
const output = option('--output'), place = join(output, '../../../..'), state = join(place, 'auth/${slug}', task, 'user.json')
const put = (path, data) => { mkdirSync(dirname(path), { recursive: true }); writeFileSync(path, data) }
const png = Buffer.from('${png.toString('hex')}', 'hex')
put(join(process.cwd(), 'seen.json'), JSON.stringify({ args, cwd: process.cwd(), task, path: process.env.PATH ?? process.env.Path, before: existsSync(output) || existsSync(state) }))
${early}
const { E2E_PASS: pass } = process.env
const listed = [...option('--reporter').split(',').slice(1), process.env.PW_TEST_REPORTER].filter(Boolean)
const reporters = await Promise.all(listed.map(async file => new (await import(pathToFileURL(file))).default()))
const tell = (event, ...given) => reporters.forEach(reporter => reporter[event]?.(...given))
const running = (id, project, file, line, title) => ({ id, location: { line }, titlePath: () => ['', project, file, title] }), login = running('login', 'setup', 'auth.setup.ts', 6, 'authenticate')
tell('onBegin', { projects: [{ name: 'setup', use: {} }, { name: 'authenticated', use: { storageState: state } }] })
tell('onTestBegin', login)
put(state, JSON.stringify({ cookies: [{ name: 'session', value: token }], origins: [] }))
tell('onTestEnd', login, { status: 'passed' })
// 標準出力・トレース・失敗時の記録には、入力した値が入る。
const log = '  - fill("' + pass + '")', shown = '- textbox "パスワード" [ref=e5]: ' + pass
put(join(output, 'x/trace.zip'), 'PK' + pass)
put(join(output, 'x/error-context.md'), shown)
console.log(log); console.error(shown); console.log('  \\x1b[1mpw:api \\x1b[0m  fill("${literal}")')
const once = (status, more = {}) => ({ status, duration: 12.4, retry: 0, errors: [], attachments: [], ...more })
const test = (projectName, status, results, annotations = []) => ({ projectName, projectId: projectName, status, expectedStatus: 'passed', annotations, results })
const spec = (title, line, ...tests) => ({ title, line, column: 1, tests })
const inFile = (file, specs) => specs.map(item => ({ ...item, file }))
const suite = (file, specs, suites = []) => ({ title: file, file, line: 0, column: 0, specs: inFile(file, specs), suites: suites.map(inner => ({ ...inner, file, specs: inFile(file, inner.specs) })) })
const report = (suites, errors = []) => { tell('onEnd', { status: 'passed' }); put(result, JSON.stringify({ config: { version: '1.61.0', rootDir: process.cwd() }, suites, errors, stats: { startTime: '2026-12-13T01:11:00.000Z' } })) }
${body}
`
export const passing = `report([suite('auth.setup.ts', [spec('authenticate', 6, test('setup', 'expected', [once('passed')]))]),
  suite('top.spec.ts', [], [{ title: '一覧', line: 2, specs: [spec('開ける', 3, test('authenticated', 'expected', [once('passed')]))] }])])`

// 代わりのランナーを入れた対象。inner は、モノレポの中の、試験対象のフォルダ。values は、値を差し替えるとき。
// dotenv なら、パスワードを環境変数では渡さず、設定ファイルが自分で読む形にする。from は、入口を起こす配布物の場所。
export function site(t, body = passing, { inner = '', early = '', dotenv = false, values = {}, from = plugin, ...options } = {}) {
  const { root, folder } = project(t, options), sut = join(root, inner), secret = { E2E_USER: user, E2E_PASS: pass, E2E_TOKEN: token, E2E_PIN_PW: 'ab12', ...values }
  mkdirSync(sut, { recursive: true })
  if (body !== null) {
    write(sut, 'node_modules/@playwright/test/package.json', '{ "name": "@playwright/test", "type": "module", "exports": { "./package.json": "./package.json" } }')
    write(sut, 'node_modules/@playwright/test/cli.js', stub(body, (dotenv ? `process.env.E2E_PASS = ${JSON.stringify(secret.E2E_PASS)}\n` : '') + early))
  }
  const evidence = join(folder, 'workspace/deep-test', slug, 'evidence/R20261213-101100/TC-FUNC-001')
  const common = ['--sut', sut, '--target', slug, '--task', one]
  const env = { ...isolated, ...secret, ...(dotenv && { E2E_PASS: undefined }) }
  const call = (...args) => entry(args, env, from)
  const run = (args = ['--project=authenticated'], ...more) => call('run', ...common, '--evidence', evidence, ...more, '--', ...args)
  const result = (name = '80_playwright-result.json') => JSON.parse(readFileSync(join(evidence, name), 'utf8'))
  const seen = () => JSON.parse(readFileSync(join(sut, 'seen.json'), 'utf8'))
  const left = () => filesUnder(join(root, home))
  // 入力した値も、ログイン状態も、証跡と画面の表示に無いこと。
  const clean = ({ stdout, stderr }, secrets = [user, secret.E2E_PASS, secret.E2E_TOKEN, literal]) => {
    for (const value of secrets) {
      assert.ok(!`${stdout}${stderr}`.includes(value), '画面の表示に秘密の値がある')
      for (const file of filesUnder(evidence)) assert.ok(!readFileSync(join(evidence, file)).includes(value), `${file} に秘密の値がある`)
    }
  }
  return { root, sut, evidence, common, call, run, result, seen, left, clean }
}
