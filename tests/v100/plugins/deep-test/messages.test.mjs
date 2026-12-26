// deep-test の実走の入口が、証跡と画面に出す文（誤りの文・件名・飛ばした理由・引数）から、秘密の値を除くこと。
// 期待値は、playwright-test.md 2.2・3.1 と evidence-policy.md 5.1 から決める。文の形は messages.mjs、代わりのランナーは runner.mjs。
import assert from 'node:assert/strict'
import { cpSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { pathToFileURL } from 'node:url'
import { filesUnder, temporary, windows } from '../../support/repo.mjs'
import { code, plugin, shell, succeeds } from './helper.mjs'
import { messages } from './messages.mjs'
import { answered, home, one, passing, site, slug } from './runner.mjs'

// 記号と空白を含むパスワードは、URL・JSON・HTML の中で形が変わる。state と plain は、英字だけなので、値の形からは秘密と分からない。
const values = {
  user: ['tester', 'example.invalid'].join('@'), pass: ['Pa"ss', 'w0rd&', '4711+x/y !z'].join(''), state: ['Stored', 'Session', 'Value'].join(''),
  plain: ['plain', 'cookie', 'value'].join('-'), token: ['a1b2c3', 'd4e5f6', 'a7b8c9', 'd0e1f2'].join('')
}
// どの形に変わっても、そのまま残る所。値の一部だけが漏れても分かるように、前後を除いて探す。
const cores = ['tester@', 'ssw0rd', '4711', ...['state', 'plain', 'token'].map(name => values[name].slice(4, -4))]
const leaked = text => cores.filter(core => text.includes(core))
// 英字だけの値。知らなければ見分けられない。
const word = (...parts) => ['Known', ...parts].join('')

// 渡した文を、1 つのテストの誤りの文にして動かし、証跡に残った文を返す。
async function shown(t, message, { before = '', ...options } = {}) {
  const { run, result, left } = site(t, `${before}\nreport([suite('top.spec.ts', [spec('開ける', 3, test('authenticated', 'unexpected', [once('failed', { errors: [{ message: ${JSON.stringify(message)} }] })]))])])`, options)
  await answered(run(), 1)
  assert.deepEqual(left(), [])
  return result().tests[0].errors[0]
}

describe('deep-test 誤りの文の伏せ字', { concurrency: 4 }, () => {
  for (const [title, dotenv] of [['環境変数で渡した', false], ['設定ファイルが .env から読んだ', true]]) {
    test(`${title}パスワードと、ログイン状態・Cookie・トークンの値が、よくある書き方のどの文からも消える。値でない所は残る`, async t => {
      const rows = messages.map(([label, make]) => ({ title: label, ...make(values) }))
      assert.deepEqual(cores.filter(core => !JSON.stringify(rows).includes(core)), [], '試験の準備の誤り: 検体に無い値がある')
      // 1 つの文を 1 つのテストの結果にして、まとめて渡す。state は、置き場のログイン状態にだけある。
      const { evidence, run, result, left } = site(t, `put(state, JSON.stringify({ cookies: [{ name: 'connect.sid', value: ${JSON.stringify(values.state)} }], origins: [] }))
report([suite('top.spec.ts', ${JSON.stringify(rows)}.map(({ title, message, skipped }, i) => spec(title, i + 1, skipped
  ? test('authenticated', 'skipped', [once('skipped')], [{ type: 'skip', description: skipped }]) : test('authenticated', 'unexpected', [once('failed', { errors: [{ message }] })]))))])`,
      { dotenv, values: { E2E_USER: values.user, E2E_PASS: values.pass } })
      const done = await answered(run(), 1), { tests } = result()
      assert.equal(tests.length, messages.length)
      for (const [i, { title, reason = '', errors = [] }] of tests.entries()) {
        const text = [title, reason, ...errors].join('\n'), [label] = messages[i]
        assert.deepEqual(leaked(text), [], `${label}: 値が残っている`)
        for (const keep of rows[i].keeps) assert.ok(text.includes(keep), `${label}: 「${keep}」が無い\n${text}`)
      }
      assert.deepEqual(leaked(`${done.stdout}${done.stderr}`), [])
      for (const file of filesUnder(evidence)) assert.deepEqual(leaked(readFileSync(join(evidence, file), 'utf8')), [], file)
      assert.deepEqual(left(), [])
    })
  }

  test('環境変数は、名前で見分ける。設定の語・画面の環境の名前・値に @ の無いアカウントの名前は残す', async t => {
    const hide = Object.fromEntries(['E2E_PASSWORD', 'DB_PWD', 'SMTP_PASSWD', 'KEY_PASSPHRASE', 'CLIENT_SECRET', 'GH_TOKEN', 'STRIPE_KEY', 'STRIPE_APIKEY', 'APP_CREDENTIALS', 'SESSION_COOKIE', 'adminPassword'].map((name, i) => [name, word('Secret', 'Value', String.fromCharCode(65 + i))]))
    const keep = { COOKIE_SECURE: 'true', TOKEN_CHECK: 'disabled', XDG_SESSION_CLASS: 'user', DESKTOP_SESSION: 'gnome', E2E_USER: 'plain-account', KEYBOARD_NAME: 'dvorak-layout', PASSAGE: 'corridor-east' }
    const mail = { LOGIN_EMAIL: ['person', 'example.invalid'].join('@') }
    const text = await shown(t, Object.entries({ ...hide, ...mail, ...keep }).map(([, value], i) => `${i}: ${value}.`).join('\n'), { values: { ...hide, ...mail, ...keep } })
    const hidden = Object.keys({ ...hide, ...mail }).length
    assert.deepEqual(text.split('\n'), [...Array(hidden).fill('********'), ...Object.values(keep)].map((value, i) => `${i}: ${value}.`))
  })

  test('設定ファイルとログイン状態だけにある値も伏せる。表示の設定のような短い値・文面・場所は残す', async t => {
    const hide = { header: word('Header', 'Api', 'Value'), basic: word('Basic', 'Auth'), proxy: word('Proxy', 'Auth'), passphrase: word('Certificate'), cookie: word('Inline', 'Cookie'), nested: word('Nested', 'Access', 'Value'), encoded: word('Encoded', 'Refresh', 'Value') }
    const keep = ['darkmode', 'お知らせを読みました', 'https://example.invalid/after-login', 'ja-JP', 'two-columns']
    const use = {
      extraHTTPHeaders: { 'X-Api-Key': hide.header, Accept: 'ja-JP' }, httpCredentials: { username: 'x', password: hide.basic }, proxy: { server: 'http://127.0.0.1:1', password: hide.proxy }, clientCertificates: [{ origin: 'x', passphrase: hide.passphrase }],
      storageState: {
        cookies: [{ name: 'sid', value: hide.cookie }, { name: 'theme', value: 'darkmode' }, { name: 'auth', value: encodeURIComponent(JSON.stringify({ refresh: hide.encoded })) }],
        origins: [{ origin: 'http://127.0.0.1', localStorage: [{ name: 'user', value: JSON.stringify({ session: { accessValue: hide.nested }, locale: 'ja-JP', layout: 'two-columns' }) }, { name: 'notice', value: keep[1] }, { name: 'next', value: keep[2] }] }]
      }
    }
    const text = await shown(t, [...Object.values(hide), ...keep].map((value, i) => `${i}: ${value} `).join('\n'), { before: `tell('onBegin', { projects: [{ name: 'x', use: ${JSON.stringify(use)} }] })` })
    assert.deepEqual(text.split('\n').map(line => line.trimEnd()), [...Object.keys(hide).map(() => '********'), ...keep].map((value, i) => `${i}: ${value}`))
  })

  test('Cookie の属性を見る手順書の命令は、値を出さずに、名前と属性を見せる', async () => {
    const answer = ['HTTP/1.1 200 OK', `Set-Cookie: session=${values.token}==; Path=/; Secure; HttpOnly; SameSite=Lax`, `set-cookie: theme=${values.plain}; Max-Age=3600`, 'Content-Length: 0']
    const command = code('skills/test-run-security/references/security-execution.md', 'set-cookie')
    assert.ok(command.includes('curl '), '試験の準備の誤り: 命令の形が変わっている')
    // curl を、決まった応答を返すものに差し替える。
    const shown = await succeeds(shell(`curl() { printf '%s\\r\\n' "$@" > /dev/null; printf '%s\\r\\n' ${answer.map(line => `'${line}'`).join(' ')}; }\n${command}`, {}))
    assert.deepEqual(shown.trim().split(/\r?\n/), ['Set-Cookie: session=********; Path=/; Secure; HttpOnly; SameSite=Lax', 'set-cookie: theme=********; Max-Age=3600'])
  })

  test('長い文でも、かかる時間は長さに比例する。同じ並びの繰り返しや、空白だけの長い行でも遅くならない', async () => {
    const [{ veil }, { brief }] = await Promise.all(['secret-values', 'playwright-result'].map(name => import(pathToFileURL(join(plugin, `scripts/run/${name}.mjs`)).href)))
    // 1 つでも長さの 2 乗になると、30 秒を超える。
    for (const [unit, head = '', tail = ''] of [['a'], ['a', '', '; Path=/'], ['a1b2c3d4'], [' '], ['a='], ['cookie: '], ['cookie: x '], ['token='], ['token=', '', '****'], ['eyJ'], ['%2B'], ['; Path=/'], ['pass ', 'textbox "'], [' ', 'token'], [' ', 'x\n', 'y'], ['- '], ['://a:']]) {
      const text = head + unit.repeat(200_000 / unit.length) + tail, began = performance.now()
      veil(text)
      brief(text, plugin)
      const spent = performance.now() - began
      assert.ok(spent < 5000, `「${head}${unit}…」に ${Math.round(spent)} ミリ秒かかった`)
    }
  })

  test('引数に入れた値も、証跡に残さない', async t => {
    const { run, result } = site(t, passing, { values: { E2E_PASS: values.pass } })
    await answered(run(['--project=authenticated', '-g', `入れる ${values.pass}`]), 0)
    assert.deepEqual(result().args, ['--project=authenticated', '-g', '入れる ********'])
  })

  test('伏せるための控えは、ログイン状態と同じ扱いの置き場に、本人だけが読める形で書き、読んだらすぐに消す', async t => {
    const { root, run, left } = site(t, `const { DEEP_TEST_NOTES: notes } = process.env
put(join(process.cwd(), 'notes.json'), JSON.stringify({ notes, mode: statSync(notes).mode & 0o777 })); ${passing}`)
    await answered(run(undefined, '--keep-trace'), 0)
    const { notes, mode } = JSON.parse(readFileSync(join(root, 'notes.json'), 'utf8'))
    assert.equal(notes, join(root, home, 'raw', slug, one, 'notes.json'))
    if (!windows) assert.equal(mode, 0o600)
    assert.ok(left().length && !left().some(path => path.endsWith('notes.json')), '控えが残っている')
  })

  test('配布物の場所に , があっても、控えを取れる。環境に残っている別のレポーターの指定は使わない', async t => {
    const folder = join(temporary(t), 'a,b/deep-test')
    cpSync(plugin, folder, { recursive: true })
    for (const from of [folder, plugin]) {
      const text = await shown(t, `値 ${values.state}`, { from, values: { PW_TEST_REPORTER: 'html' }, before: `put(state, JSON.stringify({ cookies: [{ name: 'connect.sid', value: ${JSON.stringify(values.state)} }], origins: [] }))` })
      assert.equal(text, '値 ********')
    }
  })
})
