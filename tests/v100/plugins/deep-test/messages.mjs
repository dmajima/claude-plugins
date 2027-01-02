// 不合格のときの誤りの文・件名・飛ばした理由。よくある書き方のテストを、本物の Playwright Test 1.61.0 で落として写した
// （下の「本物では」と断る行だけは、形を本物に合わせて作った）。v は、試験の中で組み立てる値。
//   pass   パスワード（環境変数か、設定ファイルが読む .env で渡る）
//   state  ログイン状態に保管された値。英字だけなので、知っていなければ見分けられない
//   plain  本体で受け取った Cookie の値。英字だけなので、書かれ方でしか見分けられない
//   token  本体で受け取った、英字と数字の混ざる値。名前が付いていない
// keeps は、伏せた後も残ってほしい所（何が足りなかったかを読めるように）。
export const inJson = text => JSON.stringify(text).slice(1, -1)
export const inUrl = encodeURIComponent
export const inForm = text => String(new URLSearchParams([['', text]])).slice(1)

const equality = '// Object.is equality', plainFailure = `Error: expect(received).toBe(expected) ${equality}\n\nExpected: 2\nReceived: 1`
const header = name => [`Set-Cookie に Secure があるか（${name}）`, v => ({
  message: `Error: expect(received).toContain(expected) // indexOf\n\nExpected substring: "Secure"\nReceived string:    "${name}=${v.plain}; HttpOnly; Path=/"`, keeps: [`"${name}=`, '; HttpOnly; Path=/"']
})]

export const messages = [
  ['Cookie の属性（objectContaining）', v => ({
    // 色の指定が入ったままの形。ほかの行では省く。
    message: `Error: \u001b[2mexpect(\u001b[22m\u001b[31mreceived\u001b[39m\u001b[2m).\u001b[22mtoEqual\u001b[2m(\u001b[22m\u001b[32mexpected\u001b[39m\u001b[2m) // deep equality\u001b[22m\n\n\u001b[31m+ Object {\u001b[39m\n\u001b[2m    "httpOnly": true,\u001b[22m\n\u001b[31m+   "name": "session",\u001b[39m\n\u001b[31m+   "secure": false,\u001b[39m\n\u001b[31m+   "value": "${v.plain}",\u001b[39m\n\u001b[2m  }\u001b[22m`,
    keeps: ['"name": "session"', '"secure": false']
  })],
  ['Cookie の属性（一覧で toContainEqual）', v => ({
    message: `Error: expect(received).toContainEqual(expected) // deep equality\n\nExpected value: ObjectContaining {"name": "session", "secure": true}\nReceived array: [{"domain": "127.0.0.1", "expires": -1, "httpOnly": true, "name": "session", "path": "/", "sameSite": "Lax", "secure": false, "value": "${v.plain}"}]`,
    keeps: ['"name": "session"', '"secure": false']
  })],
  ['Cookie の属性（toMatchObject）', () => ({ message: 'Error: expect(received).toMatchObject(expected)\n\n  Object {\n    "httpOnly": true,\n-   "secure": true,\n+   "secure": false,\n  }', keeps: ['"secure": false'] })],
  ['ログインの後にセッション ID が変わるか（not.toBe）', v => ({ message: `Error: expect(received).not.toBe(expected) ${equality}\n\nExpected: not "${v.state}"`, keeps: ['Expected: not'] })],
  ['ログアウトの後に保管したトークンが消えるか（toBeNull）', v => ({ message: `Error: expect(received).toBeNull()\n\nReceived: "${v.state}"`, keeps: ['toBeNull', 'Received:'] })],
  ...['session', 'connect.sid', 'PHPSESSID', '.AspNetCore.Cookies', 'JSESSIONID', 'laravel_session', 'auth', '__Host-id'].map(header),
  ['応答の本文の照合（sid）', () => ({ message: 'Error: expect(received).toEqual(expected) // deep equality\n\n  Object {\n    "sid": Any<String>,\n-   "user": "y",\n+   "user": "x",\n  }', keeps: ['"user": "x"'] })],
  ['応答の本文の照合（accessToken）', () => ({ message: 'Error: expect(received).toEqual(expected) // deep equality\n\n  Object {\n    "accessToken": Any<String>,\n-   "user": "y",\n+   "user": "x",\n  }', keeps: ['"user": "x"'] })],
  ['入力欄の値の照合（toHaveValue）', v => ({
    message: `Error: expect(locator).toHaveValue(expected) failed\n\nLocator:  getByLabel('パスワード')\nExpected: "${inJson(v.pass)}"\nReceived: ""\nTimeout:  500ms\n\nCall log:\n  - Expect "toHaveValue" with timeout 500ms\n  - waiting for getByLabel('パスワード')\n`,
    keeps: ["Locator:  getByLabel('パスワード')", 'Received: ""', 'Timeout:  500ms']
  })],
  ['件名に値を入れたテスト', v => ({ title: `ログイン ${v.user} / ${v.pass}`, message: plainFailure, keeps: ['Expected: 2'] })],
  ['expect の説明に値を入れた', v => ({ message: `Error: ${v.pass} で入れる\n\n${plainFailure.slice(7)}`, keeps: ['で入れる', 'Expected: 2'] })],
  ['自分で投げた誤り（JSON の形）', v => ({ message: `Error: ログインに失敗: ${JSON.stringify({ u: 'x', p: v.pass })}`, keeps: ['ログインに失敗', '"p":'] })],
  ['画面の構造の照合（toMatchAriaSnapshot）', v => ({
    message: `Error: expect(locator).toMatchAriaSnapshot(expected) failed\n\nLocator: locator('form')\nTimeout: 500ms\n- - heading "無い"\n+ - text: ユーザー名\n+ - textbox "ユーザー名"\n+ - textbox "パスワード": ${v.pass}\n+ - button "ログイン"\n\nCall log:\n      - unexpected value "- textbox "パスワード": ${v.pass}"\n`,
    keeps: ['textbox "パスワード":', 'button "ログイン"']
  })],
  ['要素が 2 つある（value 属性に値がある画面）', v => ({
    message: `Error: locator.click: Error: strict mode violation: locator('input') resolved to 2 elements:\n    1) <input name="u" value="x"/> aka getByRole('textbox', { name: 'ユーザー名' })\n    2) <input name="p" type="password" value="${v.pass}"/> aka getByRole('textbox', { name: 'パスワード' })\n\nCall log:\n  - waiting for locator('input')\n`,
    keeps: ['resolved to 2 elements', "name: 'パスワード'"]
  })],
  ['URL に認証を入れた移動', v => ({ message: `Error: page.goto: net::ERR_UNSAFE_PORT at http://x:${inUrl(v.pass)}@127.0.0.1:1/\nCall log:\n  - navigating to "http://x:${inUrl(v.pass)}@127.0.0.1:1/", waiting until "load"\n`, keeps: ['net::ERR_UNSAFE_PORT', '@127.0.0.1:1/'] })],
  ['URL の照合（パスワードが問い合わせに入る）', v => ({
    message: `Error: expect(page).toHaveURL(expected) failed\n\nExpected pattern: /dashboard/\nReceived string:  "http://127.0.0.1:61104/login?p=${inUrl(v.pass)}"\nTimeout: 500ms\n\nCall log:\n    5 × unexpected value "http://127.0.0.1:61104/login?p=${inUrl(v.pass)}"\n`,
    keeps: ['/dashboard/', 'http://127.0.0.1:61104/login?p=']
  })],
  ['飛ばした理由に値を入れた', v => ({ skipped: `${v.pass} が古い`, keeps: ['が古い'] })],
  ['GET のログインのフォーム', v => ({ message: `Error: expect(page).toHaveURL(expected) failed\n\nExpected pattern: /dashboard/\nReceived string:  "http://127.0.0.1:55954/enter?u=x&p=${inForm(v.pass)}"\nTimeout: 5000ms`, keeps: ['/enter?u=x&p='] })],
  ['本体で得た値を、名前なしで比べる（toBe）', v => ({ message: `Error: expect(received).toBe(expected) ${equality}\n\nExpected: "x"\nReceived: "${v.token}"`, keeps: ['Expected: "x"', 'Received: "'] })],
  ['本体で得た値を、配列で比べる（toEqual）', v => ({ message: `Error: expect(received).toEqual(expected) // deep equality\n\n- Array []\n+ Array [\n+   "${v.token}",\n+ ]`, keeps: ['+ Array ['] })],
  // ここから下は、形を本物に合わせて作った行。
  ['要求の Cookie ヘッダー', v => ({ message: `Error: expect(received).toEqual(expected)\n\n+ Object {\n+   "cookie": "theme=dark; connect.sid=${v.plain}",\n+   "host": "127.0.0.1",`, keeps: ['connect.sid=', '"host": "127.0.0.1"'] })],
  ['保管した値の一覧', v => ({ message: `Error: expect(received).toEqual(expected)\n\n+   "localStorage": Array [\n+     Object {\n+       "name": "auth",\n+       "value": "${v.plain}",`, keeps: ['"name": "auth"'] })],
  ['Set-Cookie の全ての属性', v => ({ message: `Error: expect(received).toContain(expected) // indexOf\n\nExpected substring: "Secure"\nReceived string:    "connect.sid=${v.plain}; Max-Age=3600; Domain=127.0.0.1; Path=/; Expires=Sun, 13 Dec 2026 02:11:00 GMT; HttpOnly; SameSite=Lax"`, keeps: ['"connect.sid=', '; Max-Age=3600; Domain=127.0.0.1; Path=/; Expires=Sun, 13 Dec 2026 02:11:00 GMT; HttpOnly; SameSite=Lax"'] })],
  ['画面の構造の照合（コードに直に書いた値）', v => ({ message: `Error: expect(locator).toMatchAriaSnapshot(expected) failed\n\n+ - textbox "Password" [active]: ${v.plain}\n+ - textbox "検索": 注文`, keeps: ['textbox "Password" [active]:', 'textbox "検索": 注文'] })],
  ['応答の本文（\\u の形で返すサーバー）', v => ({ message: `Error: 応答 {"p":"${v.pass.replace(/["&+'<>]/g, mark => `\\u${mark.charCodeAt(0).toString(16).toUpperCase().padStart(4, '0')}`)}"}`, keeps: ['応答 {"p":"'] })],
  ['画面の部品の属性（HTML の形）', v => ({ message: `Error: <input value="${v.pass.replaceAll('&', '&amp;').replaceAll('"', '&quot;')}">`, keeps: ['<input value="'] })],
  ['値の出ない、ふつうの誤り', () => ({
    message: "Error: expect(locator).toHaveText(expected) failed\n\nLocator: getByTestId('order-row-2026-000123').getByTestId('checkout-form-step2-address1')\nExpected: \"true\"\nReceived: \"注文 TC-FUNC-001 を 2026-12-13T01:11:00Z に受け付けました（chromium_headless_shell-1228）\"",
    keeps: ["getByTestId('order-row-2026-000123').getByTestId('checkout-form-step2-address1')", 'Expected: "true"', '注文 TC-FUNC-001 を 2026-12-13T01:11:00Z に受け付けました（chromium_headless_shell-1228）']
  })]
]

// 名前の後ろの値。入口が知らない値なので、書かれ方だけで見分ける。[伏せる前, 伏せた後]
//   word   英字・数字・記号の混ざるパスワード    digits  数字だけのパスワード
const mask = '********'
export const named = ({ plain, word, digits, short, padded, jwt, odd }) => [
  // JSON と差分
  [`+   "password": "${word}",`, `+   "password": "${mask}",`], [`{"session":"${plain}","ok":true}`, `{"session":"${mask}","ok":true}`], [`{\\"token\\":\\"${plain}\\"}`, `{\\"token\\":\\"${mask}\\"}`],
  [`"accessToken": "${plain}"`, `"accessToken": "${mask}"`], [`"sessionId": "${plain}"`, `"sessionId": "${mask}"`], [`"password": "${digits}"`, `"password": "${mask}"`], [`"api-key" : "${plain}"`, `"api-key" : "${mask}"`],
  // 画面の文と、記録の形
  [`Expected: "Password: ${word}"`, `Expected: "Password: ${mask}"`], [`パスワード: ${word}を入力`, `パスワード: ${mask}を入力`], [`パスワード：${word}`, `パスワード：${mask}`], [`トークン: ${plain}`, `トークン: ${mask}`],
  [`セッション ID: ${plain}`, `セッション ID: ${mask}`], [`ID: x / PW: ${word}`, `ID: x / PW: ${mask}`], [`シークレット: ${plain}`, `シークレット: ${mask}`], [`認証コード: ${digits}`, `認証コード: ${mask}`], [`password: ${digits}`, `password: ${mask}`],
  [`{ token: '${plain}', password: undefined }`, `{ token: '${mask}', password: undefined }`], [`Cookie: theme=dark; sid=${plain}`, `Cookie: theme=${mask}; sid=${mask}`], [`Set-Cookie: sid=${plain}`, `Set-Cookie: sid=${mask}`],
  // 名前にだけ引用符が付く形と、画面の構造
  [`"token": ${plain},`, `"token": ${mask},`], [`"password": ${word}`, `"password": ${mask}`],
  [`- textbox "Session ID": ${plain}`, `- textbox "Session ID": ${mask}`], [`- textbox "API key" [active]: ${plain}`, `- textbox "API key" [active]: ${mask}`],
  // 操作の記録と、パスワードの入力欄。文字だけの短い語も伏せる
  [`- fill("${word}")`, `- fill("${mask}")`], ['- textbox "パスワード": opensesame', `- textbox "パスワード": ${mask}`],
  // = の後も、文字だけの短い語を伏せる
  ['/enter?u=x&password=opensesame', `/enter?u=x&password=${mask}`], [`/reset?token=${plain}`, `/reset?token=${mask}`], [`password="${word}"`, `password="${mask}"`],
  // 名前が無くても、形で分かる値
  [`Error: 401: Bearer ${short}`, `Error: 401: Bearer ${mask}`], [`Received: "${jwt}"`, `Received: "${mask}"`], [`connect http://admin:${short}@127.0.0.1/`, `connect http://${mask}@127.0.0.1/`],
  // 後ろに、別の値の伏せ字（JWT と、知っているメール）が続く
  [`Received string: {"sessionId":"${short}","accessToken":"${jwt}","role":"user"}`, `Received string: {"sessionId":"${mask}","accessToken":"${mask}","role":"user"}`], [`/verify?token=${short}&email=${mask}`, `/verify?token=${mask}&email=${mask}`],
  // 末尾が = の値。Cookie の「名前=値」とは読まない
  [`{"refreshToken":"${padded}","expiresIn":3600}`, `{"refreshToken":"${mask}","expiresIn":3600}`], [`"cookie": "${padded}"`, `"cookie": "${mask}"`], [`cookie: ${padded}`, `cookie: ${mask}`], [`Cookie: sid=${padded}; theme=dark`, `Cookie: sid=${mask}; theme=${mask}`],
  // 値の途中に、区切り・引用符・括弧がある。詰めて書いた次の項目は、値に含めない
  ...odd.flatMap(value => [[`"password": ${JSON.stringify(value)}, "user": "x"`, `"password": "${mask}", "user": "x"`], [`password: ${value} の後`, `password: ${mask} の後`]]), [`{password:${word},user:tester}`, `{password:${mask},user:tester}`], [`'password': '${odd[1]}', x`, `'password': '${mask}', x`],
  ['"password": "ab\\", cd1234", "x": 1', `"password": "${mask}", "x": 1`],
  // 引用符の無い数は、型の違いのこともあるので残すが、暗証番号とパスワードでは伏せる
  [`"pin": ${digits.slice(2)},`, `"pin": ${mask},`], [`"password": ${digits.slice(4)}`, `"password": ${mask}`],
  // 操作の記録とパスワードの入力欄は、短い値も、理由に見える語も伏せる。長い値は、行の終わりまで
  [`page.fill('#password', '${word}')`, `page.fill('#password', '${mask}')`], ['- fill("123")', `- fill("${mask}")`], ['- fill("required")', `- fill("${mask}")`], ['- textbox "Password": required', `- textbox "Password": ${mask}`], ...[short, 'end'].map(last => [`- textbox "API key": ${'too short '.repeat(40)}${last}`, `- textbox "API key": ${mask}`]),
  [`textbox \\"API key\\": ${short}\\n- button \\"送信\\"`, `textbox \\"API key\\": ${mask}\\n- button \\"送信\\"`],
  // 理由の語だけなら残すが、理由の無い語・知らない語で始まる文・値の混ざる文と、= の後ろは伏せる
  ['"password": "secret"', `"password": "${mask}"`], ['password: opensesame is invalid', `password: ${mask} is invalid`], [`"token": "invalid value ${short}"`, `"token": "${mask}"`], ['/login?session=expired', `/login?session=${mask}`],
  ['password: required, token: opensesame, order-2026-A1', `password: required, token: ${mask}, order-2026-A1`],
  // 理由の文に混ざる値、かぎ括弧で続く値、日本語で始まる値、認可のヘッダー
  [`トークン: 無効な値です（${short}）`, `トークン: 無効な値です（${mask}）`], [`Password: the value ${short} was rejected`, `Password: the value ${mask} was rejected`], [`パスワード「${word}」が違います`, `パスワード「${mask}」が違います`],
  [`パスワード: パスワード${digits}`, `パスワード: ${mask}`], [`パスワード（確認）: ${word}`, `パスワード（確認）: ${mask}`], ['トークン:（opensesame）', `トークン:（${mask}）`], [`authorization: Token ${short}`, `authorization: Token ${mask}`], [`access_token = Bearer ${short}`, `access_token = Bearer ${mask}`],
  // 「を入力:」と続く名前、: の後の改行（次の行が値だけのとき）、日本語の名前
  [`パスワードを入力: ${word} で失敗`, `パスワードを入力: ${mask} で失敗`], [`Error: JWT でない token:\n${short}`, `Error: JWT でない token:\n${mask}`], [`取得したトークン：\n  ${plain}\n次の行`, `取得したトークン：\n  ${mask}\n次の行`],
  [`Received: "API キー: ${short}"`, `Received: "API キー: ${mask}"`], [`APIキー：${short}`, `APIキー：${mask}`], [`アクセスキー: ${short}`, `アクセスキー: ${mask}`], [`クッキー: sid=${short}; theme=dark`, `クッキー: sid=${mask}; theme=${mask}`],
  // : のすぐ後ろの引用符。値の先頭が記号でも、名前を閉じる引用符と間違えない
  ...['/', '.', '&', '>'].map(mark => [`{password:"${mark}${short}",x:1}`, `{password:"${mask}",x:1}`]),
  // JSON の入れ物の中。値でないと分かる項目と、不合格の理由は残す
  [`{"session":{"id":"${short}","userId":"user-0001","status":"active"},"x":"order-2026-A1"}`, `{"session":{"id":"${mask}","userId":"user-0001","status":"active"},"x":"order-2026-A1"}`], [`{\\"token\\":{\\"value\\":\\"opensesame\\"}}`, `{\\"token\\":{\\"value\\":\\"${mask}\\"}}`],
  [`"token": ["${short}", "opensesame"], "password": ["8 文字以上", "too_short"]`, `"token": ["${mask}", "${mask}"], "password": ["8 文字以上", "too_short"]`], [`"session": {"locale": "ja-JP", "device": "desktop", "trace": "${short}"}`, `"session": {"locale": "ja-JP", "device": "desktop", "trace": "${mask}"}`], [`{"session":{"id":"${short}`, `{"session":{"id":"${mask}`]
]

// 1 文字も変えずに残す文。値ではなく、不合格の理由だけが書いてある。伏せると、期待と実際が同じ ******** になり、何が違ったかが分からない。
const shown = (expected, received) => `Error: expect(locator).toHaveText(expected) failed\n\nLocator:  getByRole('alert')\nExpected: ${JSON.stringify(expected)}\nReceived: ${JSON.stringify(received)}\nTimeout:  500ms`
const differs = (...lines) => `Error: expect(received).toEqual(expected) // deep equality\n\n- Expected  - 1\n+ Received  + 1\n\n  Object {\n${lines.join('\n')}\n  }`
const url = received => `Error: expect(page).toHaveURL(expected) failed\n\nExpected pattern: /done/\nReceived string:  "${received}"\nTimeout: 500ms`
const setCookie = (expected, received) => `Error: expect(received).toContain(expected) // indexOf\n\nExpected substring: "${expected}"\nReceived string:    "${received}"`
export const reasons = [
  // 画面の検証の文
  shown('パスワード: 8文字以上で入力してください', 'パスワード: 6文字以上で入力してください'), shown('パスワード: 必須です', 'パスワード: 入力してください'), shown('パスワード：必須です', 'パスワード：入力してください'), shown('パスワード: 8-64 文字', 'パスワード: 6-64 文字'),
  shown('トークン: 期限切れです', 'トークン: 無効です'), shown('Password: required', 'Password: must not be empty'), shown('password: Must contain at least 8 characters', 'password: invalid'), shown('Session: expired', 'Session: active'),
  shown('token: invalid', 'token: expired, please log in'), shown('Cookie: 同意が必要です', 'Cookie: 同意済みです'), shown('Cookie: SameSite=Strict; Secure', 'Cookie: SameSite=Lax; Secure'),
  shown('Cookie: HttpOnly/Secure', 'Cookie: HttpOnly'), shown('password: required,min:8', 'password: required,min:6'),
  shown('Password: must be at least 8 character(s)', "Password: can't be blank"), shown('トークン: TokenExpired', 'トークン: token_not_found'),
  // 値にならない形（日付・時刻・割合・版・数と単位）と、画面が伏せて見せる値
  shown('トークン: 2026-12-27', 'トークン: 2026/12/28'), shown('Session: 12:30', 'Session: 12:45:10'), shown('パスワード: 80%', 'パスワード: 100%'), shown('API key: v1.2.3', 'API key: v1.2.4-beta'), shown('トークン: 1024 文字', 'トークン: 2048文字'),
  shown('パスワード: ●●●●●●●●', 'パスワード: ••••••••'), shown('API key: cd34****9xyz', 'API key: cd34****0xyz'),
  // よく使われるフレームワークの検証の文（Django・Spring・Laravel・ASP.NET・Auth0 など）。1 行の JSON の、入れ物の中にも出る
  ...['This password is too common.', 'This password is entirely numeric.', 'The password is too similar to the username.', 'size must be between 8 and 64', "Passwords must have at least one digit ('0'-'9').", 'password_strength_error', 'has been used recently', 'length must be >=8', 'These credentials do not match our records.']
    .map(text => differs(`-   "password": ${JSON.stringify(text)},`, '+   "password": undefined,')),
  `Error: expect(received).toContain(expected) // indexOf\n\nExpected substring: "ok"\nReceived string:    ${JSON.stringify(JSON.stringify({ password: ['This password is too short. It must contain at least 8 characters.', 'This password is too common.'] }))}`,
  // : の後の改行の次に、値だけではない行が続く
  'Error: パスワード:\nuser-0001 でログインする\nAPI キー: 未設定です\ntoken:\nopen the settings page',
  // 値の代わりに出る、不具合の現れ方
  shown('Session: active', 'Session: [object Object]'), shown('トークン: 発行済み', 'トークン: {{token}}'), shown('Password: <input name="p"/>', 'Password: <input name="q"/>'),
  // 見出しが : で終わる部品の名前
  "Error: expect(locator).toBeVisible() failed\n\nLocator: getByLabel('Password:').first()\nExpected: visible\nError: element(s) not found", "Error: locator.click: Error: strict mode violation: getByText('トークン：').locator('b') resolved to 2 elements",
  // 応答の本文。型の名前は、本物が出す形
  ...['null', 'undefined', '12345', 'false', '[Function check]', 'Map {', 'Session {', '2026-12-27T01:02:03.000Z', '[Error: 切れた]'].map(received => differs('-   "token": Any<String>,', `+   "token": ${received},`)),
  differs('    "session": Object {', '-     "active": true,', '+     "active": false,', '    },'), differs('-   "session": "active",', '+   "session": "expired",'), differs('    "errors": Object {', '-     "password": "too_short",', '+     "password": "required",', '    },'),
  differs('    "errors": Object {', '      "password": Array [', '-       "8 文字以上",', '+       "6 文字以上",', '      ],', '    },'), differs('-   "hasPassword": true,', '+   "hasPassword": false,', '-   "resetPassword": true,', '+   "resetPassword": false,'),
  differs('-   "token": StringContaining "x",', '+   "token": 1,'), differs('-   "password": "validation.required",', '+   "password": "validation.min",'), differs('-   "password": "must be at least 8 character(s)",', '+   "password": "must be at least 6 character(s)",'),
  'Error: expect(received).toContainEqual(expected) // deep equality\n\nExpected value: ObjectContaining {"token": Any<String>}\nReceived array: [{"name": "x", "session": {"id": 1}, "token": null}]',
  // URL と Cookie
  url('http://127.0.0.1:3000/login?next=%2Fdashboard'), url('http://127.0.0.1:3000/reset?token=undefined'), url('http://127.0.0.1:3000/reset?token=[object%20Object]'), setCookie('Max-Age=0', 'session=; Path=/; HttpOnly'), setCookie('session=;', 'session=deleted; Expires=Thu, 01 Jan 1970 00:00:00 GMT; Path=/'),
  shown('Cookie: sid=; Path=/', 'Cookie: sid=deleted; Path=/'),
  'Error: expect(received).toContainEqual(expected) // deep equality\n\nExpected value: ObjectContaining {"httpOnly": true, "name": "session", "secure": true}\nReceived array: [{"httpOnly": true, "name": "session", "sameSite": "Lax", "secure": false}]',
  // 照合の名前と、認証の方式の名前
  'Error: expect(locator).toMatchAriaSnapshot(expected) failed\n\n- - textbox "Session": active\n+ - textbox "Session": expired\n+ - combobox "認証コード"',
  'Error: expect(received).toBeGreaterThanOrEqual(expected)\n\nExpected: >= 2\nReceived:    1', 'Error: 401 Basic authentication required', 'Error: Bearer authorization is missing', 'Error: authorization: Bearer token is required'
]
