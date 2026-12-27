// deep-test の実走の入口が、証跡と画面に出す文（誤りの文・件名・飛ばした理由・引数）から、秘密の値を除くこと。
// 期待値は、playwright-test.md 2.2・3.1 と evidence-policy.md 5.1 から決める。文の形は messages.mjs、代わりのランナーは runner.mjs。
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { cpSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { pathToFileURL } from 'node:url'
import { filesUnder, temporary, windows } from '../../support/repo.mjs'
import { code, plugin, shell, succeeds } from './helper.mjs'
import { messages, named, reasons } from './messages.mjs'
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

  test('名前の後ろの値は、知らない値でも伏せる。値ではない、不合格の理由（null・型・状態・検証の文・件名）は、1 文字も変えずに残す', async t => {
    const pairs = named({
      plain: values.plain, word: ['P@ss', 'w0rd!', '99'].join(''), digits: ['1234', '5678'].join(''), short: ['Kd83', 'jfLq'].join(''), padded: ['q83v', 'EjRW', 'eJCr', 'zehg', 'TQ=='].join(''), jwt: ['eyJhbGciOiJI', 'eyJzdWIiOiIx', 'c2lnbmVk'].join('.'),
      odd: [['Welcome', '2026'].join(','), ['Summer', '26x'].join("'"), ['Test', '1234'].join(';'), ['Abc', '1234'].join('}'), ['Passw', 'ord1'].join('\\'), ['(abc)', '1234'].join(''), ['</x>', '1234'].join('')]
    }), given = [...pairs.map(([before]) => before), ...reasons]
    const { run, result } = site(t, `report([suite('top.spec.ts', ${JSON.stringify(given)}.map((message, i) => spec('パスワード: 空欄はエラー', i + 1, test('authenticated', 'unexpected', [once('failed', { errors: [{ message }] })]))))])`)
    await answered(run(), 1)
    const told = result().tests
    assert.deepEqual(told.map(({ errors }) => errors[0]), [...pairs.map(([, after]) => after), ...reasons])
    assert.ok(told.every(({ title }) => title === 'パスワード: 空欄はエラー'), '件名が読めない')
  })

  test('名前の付かないトークンは、大文字と小文字の混ざる形でも見分ける。識別子と日時は残す', async () => {
    const { veil } = await import(pathToFileURL(join(plugin, 'scripts/run/secret-values.mjs')).href)
    // 乱数の代わりに、番号のハッシュを使う。いつ動かしても同じ値になる。見分けられずに残ってよい割合は、短いほど大きい。
    const made = Array.from({ length: 2000 }, (_, i) => createHash('sha512').update(`値 ${i}`).digest('base64url'))
    for (const [length, most] of [[20, 0.06], [21, 0.06], [24, 0.04], [32, 0.02], [43, 0.01]]) {
      const left = made.map(value => value.slice(0, length)).filter(value => veil(`Received: "${value}"`).includes(value)).length / made.length
      assert.ok(left <= most, `${length} 文字: ${left}`)
    }
    for (const word of ['toBeGreaterThanOrEqual', 'toHaveAccessibleErrorMessage', 'hasExcessAtStartOrEnd', 'NoDefaultCurrentDirectoryInExePath', 'checkout-form-step2-address1', 'order-row-2026-000123', 'screenshot-2026-12-27T19-22-42']) assert.equal(veil(word), word)
  })

  test('環境変数は、名前で見分ける。設定の値・公開の場所・画面の環境の名前・値に @ の無いアカウントの名前は残す', async t => {
    const hide = Object.fromEntries(['E2E_PASSWORD', 'DB_PWD', 'SMTP_PASSWD', 'KEY_PASSPHRASE', 'CLIENT_SECRET', 'GH_TOKEN', 'STRIPE_KEY', 'STRIPE_APIKEY', 'APP_CREDENTIALS', 'SESSION_COOKIE', 'adminPassword'].map((name, i) => [name, word('Secret', 'Value', String.fromCharCode(65 + i))]))
    // 番号の付いた名前。署名の付いた URL と、/ で始まる鍵とパスワードは、場所とみなさない。
    Object.assign(hide, { E2E_PASS1: word('First', 'Role', 'Value'), ADMIN_PW: word('Admin', 'Value', 'X'), PW_ADMIN: word('Prefix', 'Value', 'X'), SAS_TOKEN: `https://example.invalid/c?sig=${word('Signature')}`, STORAGE_KEY: ['/bPxRfi', 'CYEXAMPLE', 'KEYwJalr'].join(''), ROOT_PASS: ['/Pass', 'w0rd1'].join('') })
    // 暗証番号は、短い数でも伏せる。トークンと鍵は、ふつうの語と短い数だけを、設定とみなす。
    Object.assign(hide, { E2E_PIN: ['48', '29'].join(''), LOGIN_OTP: ['7731', '08'].join(''), ADMIN_PASSCODE: ['5520', '91'].join(''), API_TOKEN: ['AbCd', 'EfGh'].join(''), ACCESS_KEY: ['9047', '1186'].join('') })
    const keep = { PW_BASE_URL: 'http://127.0.0.1:3000', PW_ENV: 'staging', PW_GREP: '@smoke', TOKEN_URL: '/oauth/token', TOKEN_ISSUER: 'https://example.invalid/issuer', TOKEN_TYPE: 'Bearer', SESSION_LIFETIME: '1440', DB_PASSWORD_FILE: '/run/secrets/db', PASSWORD_LOGIN: 'disabled', COOKIE_SECURE: 'true', TOKEN_CHECK: 'disabled', XDG_SESSION_CLASS: 'user', DESKTOP_SESSION: 'gnome', E2E_USER: 'plain-account', KEYBOARD_NAME: 'dvorak-layout', PASSAGE: 'corridor-east' }
    const mail = { LOGIN_EMAIL: ['person', 'example.invalid'].join('@') }
    const text = await shown(t, Object.entries({ ...hide, ...mail, ...keep }).map(([, value], i) => `${i}: ${value}.`).join('\n'), { values: { ...hide, ...mail, ...keep } })
    const hidden = Object.keys({ ...hide, ...mail }).length
    assert.deepEqual(text.split('\n'), [...Array(hidden).fill('********'), ...Object.values(keep)].map((value, i) => `${i}: ${value}.`))
  })

  test('設定ファイルとログイン状態だけにある値も伏せる。表示の設定・日時・時刻帯・版・文面・場所は残す', async t => {
    const hide = { header: word('Header', 'Api', 'Value'), basic: word('Basic', 'Auth'), proxy: word('Proxy', 'Auth'), passphrase: word('Certificate'), cookie: word('Inline', 'Cookie'), nested: word('Nested', 'Access', 'Value'), encoded: word('Encoded', 'Refresh', 'Value'),
      // 名前か httpOnly で秘密と分かれば、短くても伏せる。文字列だけの JSON と、JSON の中の JSON も見る。
      short: ['csrf', '4711x'].join('-'), http: word('Http', 'Only'), quoted: word('Quoted', 'Token', 'Value'), inner: word('Persisted', 'Token', 'Value'), long: ['f3a9c1', 'd7e2b8', '4a6c0d'].join(''),
      // 名前から秘密と分からなくても、ふつうの文に出ない形なら、8 文字から伏せる。
      visitor: ['zx91', 'kq8w'].join(''), member: ['2048', '1977', '36'].join('') }
    const keep = ['darkmode', 'お知らせを読みました', 'https://example.invalid/after-login', 'ja-JP', 'two-columns', '/dashboard', 'Asia/Tokyo', 'America/Argentina/Buenos_Aires', '2026-12-27', '2026-12-27T10:00:00.000Z', '1.24.3-beta', 'user-0001', '/orders/2026/december', 'premium-annual-2026']
    const use = {
      extraHTTPHeaders: { 'X-Api-Key': hide.header, Accept: 'ja-JP' }, httpCredentials: { username: 'x', password: hide.basic }, proxy: { server: 'http://127.0.0.1:1', password: hide.proxy }, clientCertificates: [{ origin: 'x', passphrase: hide.passphrase }],
      storageState: {
        cookies: [{ name: 'sid', value: hide.cookie }, { name: 'theme', value: 'darkmode' }, { name: 'id', value: hide.http, httpOnly: true }, { name: 'auth', value: encodeURIComponent(JSON.stringify({ refresh: hide.encoded })) }],
        origins: [{ origin: 'http://127.0.0.1', localStorage: [{ name: 'user', value: JSON.stringify({ session: { accessValue: hide.nested }, locale: 'ja-JP', layout: 'two-columns' }) }, { name: 'notice', value: keep[1] }, { name: 'next', value: keep[2] },
          { name: 'csrfToken', value: hide.short }, { name: 'idToken', value: JSON.stringify(hide.quoted) }, { name: 'persist:root', value: JSON.stringify({ auth: JSON.stringify({ accessToken: hide.inner }) }) }, { name: 'device', value: hide.long }, { name: 'visitor', value: hide.visitor }, { name: 'member', value: hide.member },
          ...Object.entries({ returnTo: '/dashboard', timezone: 'Asia/Tokyo', place: 'America/Argentina/Buenos_Aires', lastLogin: '2026-12-27', seen: '2026-12-27T10:00:00.000Z', version: '1.24.3-beta', name: 'user-0001', state: JSON.stringify({ route: '/orders/2026/december', plan: 'premium-annual-2026' }) }).map(([name, value]) => ({ name, value }))] }]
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
    // 1 つでも長さの 2 乗になると、数秒から数十秒かかる。比例していれば、どれも 0.3 秒ほどまでで終わる。端末が一瞬止まることが
    // あるので、上限を超えたら測り直す。3 回とも超えたら不合格。
    for (const [unit, head = '', tail = ''] of [['a'], ['a', '', '; Path=/'], ['a1b2c3d4'], [' '], ['a='], ['cookie: '], ['cookie: x '], ['token='], ['token=', '', '****'], ['eyJ'], ['%2B'], ['; Path=/'], ['pass ', 'textbox "'], [' ', 'token'], [' ', 'x\n', 'y'], ['- '], ['://a:'], ['abc_', 'token: '], ['abc.', '"token": "'], ['x;', 'cookie: '], ['aB'], ['あ', 'パスワード: '],
      ['a', 'cookie: '], ['\\', 'token: '], ['\\', 'textbox "pass": '], ['token=a=b;'], ['pin:?a=b&'], ['password:must be '], ['"a', 'token: "'], ['cookie=a=b, '], ['"token":{"a":["x",']]) {
      const text = head + unit.repeat(200_000 / unit.length) + tail
      let spent = Infinity
      for (let i = 0; i < 3 && spent >= 2000; i++) {
        const began = performance.now()
        veil(text)
        brief(text, plugin)
        spent = performance.now() - began
      }
      assert.ok(spent < 2000, `「${head}${unit}…」に ${Math.round(spent)} ミリ秒かかった`)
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
