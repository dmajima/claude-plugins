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
