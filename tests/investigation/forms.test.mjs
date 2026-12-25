// The many ways in which people write down one password: headings, notes in a cell, sentences, a page, a part of a long result. The values are put together here, so no scanner takes this file for a leak.
import assert from 'node:assert/strict'
import test from 'node:test'
import { heirsOf } from '../../plugins/investigation/references/scripts/ledger/heirs.mjs'
import { cover, mask } from '../../plugins/investigation/references/scripts/ledger/mask.mjs'

const MADE = ['Qx7mK2', 'vR9tB4'].join(''), WORD = ['open', 'sesame'].join(''), PHRASE = ['maple', 'river', 'stone'].join('-'), DIGITS = '62787528', ALL = [MADE, WORD, PHRASE, DIGITS], P = 'pass' + 'word', given = { people: true }
// "@" stands for the value. Everything else has to stay as it was, whichever kind of value it is.
const hides = (path, text, options = {}, values = ALL) => { for (const value of values) assert.equal(mask(text.replaceAll('@', value), { path, ...options }), text.replaceAll('@', '****'), `${path}: ${text} (${value})`) }
const leaves = (path, text, options = {}) => assert.equal(mask(text, { path, ...options }), text, `${path}: ${text}`)

// ---- Tables
const layouts = {
  'docs/a.md': name => `| 環境 | ID | ${name} |\n|---|---|---|\n| 検証 | app | @ |\n| 本番 | web | @ |\n`, 'a.csv': name => `環境,ID,${name}\n検証,app,@\n本番,web,@\n`,
  'a.html': name => `<table><tr><th>ID</th><th>${name}</th></tr><tr><td>app</td><td>@</td></tr></table>`, 'docs/ticket.md': name => `|環境|ID|${name}|h\n|検証|app|@|\n`
}
const results = { 'inputs/tabs.txt': name => `id\tname\t${name}\n1\tapp\t@\n2\tweb\t@\n`, 'inputs/psql.txt': name => ` id | name | ${name}\n----+------+-------\n 1 | app | @\n 2 | web | @\n`, 'inputs/jira.txt': name => `||環境||ID||${name}||\n|検証|app|@|\n`, 'inputs/box.txt': name => `+----+------+-------+\n| id | name | ${name} |\n+====+======+=======+\n| 1 | app | @ |\n+----+------+-------+\n` }

test('the name above a column may be written in many ways', () => {
  for (const name of ['PWD', '初期PW', '管理者PW', 'ログイン PW', 'DB PW', '本番PW', '管理者 Password', '初期 Password', 'ログインpassword', 'パスワード①', 'ＰＷ', 'ﾊﾟｽﾜｰﾄﾞ', 'パスワード（更新後）', 'パスワード（期限なし）', 'Password (updated)']) {
    for (const [path, write] of Object.entries(layouts)) hides(path, write(name))
    for (const [path, write] of Object.entries(results)) hides(path, write(name), given)
  }
  for (const name of ['【パスワード】', '**パスワード**<br>（初期）', 'パスワード*', 'パス ワード']) hides('docs/a.md', layouts['docs/a.md'](name))
  // A place, a rule and a period tell about it.
  for (const name of ['パスワード（保管場所）', 'パスワード（変更日）', 'Password (expires)']) leaves('docs/a.md', layouts['docs/a.md'](name).replaceAll('@', WORD))
})

test('a column that speaks of two things holds them in every order of signs', () => {
  for (const name of ['ID/PW', 'ID（PW）', 'ID・パスワード', 'IDとパスワード', 'ID & PW', 'ログイン情報（ID/PW）', 'ログイン情報(ID/PW)', 'Basic認証（ID/PW）']) for (const cell of ['app01 / @', 'app01/@', 'app01 @', 'app01, @', 'app01<br>@', '`app01` / `@`', 'app01：@']) hides('docs/a.md', `| 環境 | ${name} |\n|---|---|\n| 検証 | ${cell} |\n`)
  hides('docs/a.md', '| 環境 | 旧/新パスワード |\n|---|---|\n| 検証 | @ / @ |\n')
})

test('a second row may name the columns below a wider name', () => {
  hides('docs/a.md', '| 環境 | 接続 | |\n|---|---|---|\n| | ID | パスワード |\n| 検証 | app | @ |\n| 本番 | web | @ |\n'); hides('a.html', '<table><tr><th rowspan="2">環境</th><th colspan="2">接続</th></tr><tr><th>ID</th><th>パスワード</th></tr><tr><td>検証</td><td>app</td><td>@</td></tr></table>')
  // An item of a group has an empty cell before it as well.
  leaves('docs/a.md', '| 画面 | 項目 | 必須 |\n|---|---|---|\n| | パスワード | 必須 |\n| 会員 | mail | yes |\n'); leaves('docs/a.md', '| 画面 | 項目 | 説明 |\n|---|---|---|\n| ログイン | ID | app |\n| | パスワード | 合言葉 |\n| 会員 | mail | open |\n')
})

test('a note in a cell, in front of the value or behind it, does not hide the value from the rules', () => {
  for (const cell of ['@ 変更済み', '@ 要変更', '@【初期】', '@（仮）', '旧 @ 新 @', '・@', '@ または @', '{{@}}', '@ [詳細](https://example.com/x)', '[@](https://example.com/x)', '(@)', 'ex) @']) hides('docs/a.md', `| 環境 | パスワード |\n|---|---|\n| 検証 | ${cell} |\n`)
  hides('docs/a.md', '| パスワード | @ 変更済み |\n', {}, [MADE]); hides('docs/a.md', `| ID | ${P} |\n|---|---|\n| app | a\\|@ |\n`.replace('a\\|@', '@')); leaves('docs/a.md', '| 環境 | パスワード |\n|---|---|\n| 検証 | Keycloak で管理 |\n| 本番 | 1Password を見る |\n')
  // "\\|" is a sign of the value.
  assert.equal(mask(`| ID | ${P} |\n|---|---|\n| app | ${MADE}\\|x9 |\n`, { path: 'docs/a.md' }), `| ID | ${P} |\n|---|---|\n| app | **** |\n`)
})

test('a row may lack its last cells, and a page may write its names in ordinary cells', () => {
  hides('docs/a.md', '| ID | パスワード | 備考 |\n|---|---|---|\n| app | @ |\n| web | @ | 仮 |\n', {}, [MADE]); hides('inputs/mail.html', `<table><tr><td>ID</td><td>${P}</td></tr><tr><td>app</td><td>@</td></tr></table>`, given)
  hides('dump.sql', `INSERT INTO M_USER (USER_ID, PWD) VALUES ('app', '@');`); hides('a.xml', '<user><id>app</id><PWD>@</PWD></user>')
  for (const name of ['変更前', '変更後', '旧', '新', '入力値', '入力例', 'デフォルト値', 'Default value', '本番(prod)']) hides('docs/a.md', `| 項目 | ${name} |\n|---|---|\n| ホスト | db1 |\n| パスワード | @ |\n`)
})

test('a table between "```" is read whatever the language is called', () => {
  for (const lang of ['', 'sql', 'mysql', 'psql', 'markdown', 'md', 'log', 'csv', 'plaintext', 'json', 'diff', 'powershell']) { hides('docs/a.md', `手順\n\n\`\`\`${lang}\n| id | ${P} |\n|----|------|\n| 1 | @ |\n\`\`\`\n`); hides('docs/a.md', `\`\`\`${lang}\n+----+------+\n| id | ${P} |\n+----+------+\n| 1 | @ |\n+----+------+\n\`\`\`\n`) }
  for (const lang of ['', 'text', 'sql', 'csv', 'log', 'console', 'output']) hides('docs/a.md', `\`\`\`${lang}\n${lang === 'sql' ? `id  ${P}\n--  ------------\n1   @` : `id,name,${P}\n1,app,@`}\n\`\`\`\n`)
  // A union of types in a program is no table.
  leaves('docs/a.md', '```ts\ntype Field =\n  | \'password\' | \'sunflower\'\n```\n')
})

test('a table about the columns of a table keeps all of its words', () => {
  leaves('inputs/a.md', '| 項目 | 必須 |\n|---|---|\n| password | 必須 |\n| email | 任意 |\n', given); leaves('inputs/a.md', '| name | type | null |\n|---|---|---|\n| password | varchar(255) | NO |\n| failed_count | int | YES |\n', given)
  leaves('inputs/d.txt', '    Column    |          Type          | Nullable | Default \n--------------+------------------------+----------+---------\n id           | bigint                 | not null | \n password     | character varying(255) | not null | \n failed_count | integer                | not null | 0\n', given)
  leaves('inputs/d.txt', ' Name                  Null?    Type\n --------------------- -------- --------------\n USER_ID               NOT NULL VARCHAR2(10)\n PASSWORD              NOT NULL VARCHAR2(64)\n LOCKED_AT                      DATE\n', given)
  // Quoted from the row of the password on
  leaves('inputs/d.txt', 'PASSWORD   NOT NULL\nLOCKED_AT  DATE\n', given); leaves('inputs/d.txt', 'password | varchar(255) | not null\nlocked_at | timestamp | \n', given); leaves('inputs/d.txt', 'password\tvarchar(255)\tNO\nlocked_at\tdatetime\tYES\n', given); leaves('inputs/d.txt', 'PASSWORD   TEXT\nLOCKED_AT  DATE\n', given)
})

test('results of tests keep their numbers and their words', () => {
  leaves('inputs/ci.md', '| 結果 | 件数 |\n|---|---|\n| PASS | 120 |\n| FAIL | 3 |\n', given); leaves('docs/a.md', '| suite | pass | fail |\n|---|---|---|\n| unit | 1204 | 3 |\n'); leaves('a.csv', 'suite,pass,fail\nunit,1204,3\n'); leaves('inputs/ci.txt', 'PASS   LOGIN_00001   OK\nFAIL   LOGIN_00002   NG\n', given)
  leaves('inputs/a.md', '| 判定 | 条件 |\n|---|---|\n| `NEEDS REVISION` | 1 件以上ある |\n| `PASS` | 上記以外（Medium / Low のみ） |\n', given); leaves('inputs/a.md', '| 判定 | 動き |\n|---|---|\n| PASS | 変更すると draft に戻る |\n', given); leaves('inputs/a.md', '| status | 塗りつぶし |\n|---|---|\n| pass | 緑系 #C6EFCE |\n| fail | 赤系 |\n', given)
  leaves('inputs/a.md', '- 結果は 3 つに分ける（pass = case-11〔時間内〕/ case-16、fail = case-12、blocked = case-14）\n', given); leaves('inputs/a.js', "const word = { pass: 'fine', gap: 'open', fail: 'bad' }\n", given)
})

test('cells with several lines, one column alone, and a list behind a blank line', () => {
  hides('a.csv', `id,note,${P}\n1,"line one\nline two",@\n2,x,@\n`); hides('a.csv', `id,"${P}\n(first)",note\n1,@,x\n2,@,y\n`); hides('inputs/a.csv', `"id","note","${P}"\n"1","a ""b""\nc, d","@"\n`, given)
  // An inch mark opens no cell, and a mark that never closes does not swallow the rows below it.
  hides('a.csv', `id,size,${P}\n1,5" screen,@\n2,7" tablet,@\n`); hides('a.csv', `id,note,${P}\n1,"open,@\n2,x,@\n`, {}, [MADE])
  hides('inputs/a.txt', `${P}\n@\n@\n@\n`, given, [MADE]); hides('inputs/a.txt', `id,name,${P}\n1,app,@\n\n2,web,@\n`, given, [MADE]); leaves('inputs/a.txt', `id,name,${P}\n\nplease, call, someone\n`, given); hides('inputs/a.txt', `host,db1\n${P},@\n`, given, [MADE])
})

test('a comma, a sign of a page and a line of JSON make no list', () => {
  leaves('inputs/a.html', '<pre>login &lt;username&gt;\npassword &lt;password&gt;</pre>\n', given); leaves('inputs/a.html', '<pre>Username: &lt;type your name&gt;\nPassword: &lt;type your word&gt;\n</pre>\n', given); leaves('inputs/a.py', 'a(r"xo[b]-[a]{10,}"),  # chat トークン\na(r"AK[A]{16}"),  # AWS アクセスキー ID\n', given)
  leaves('inputs/a.json', '{"id": "a", "path": "hunt-session/SKILL.md", "sha": "8258d29726804f5b954a09c625caedc183f7130d"},\n{"id": "b", "path": "hunt-session/README.md", "sha": "9158d29726804f5b954a09c625caedc183f7130e"}\n', given)
})

// ---- Sentences
test('a Japanese word right behind the value ends it', () => {
  for (const text of ['PW：@（仮）', 'PW: @、ID: app', 'PW：「@」', 'PW=@（仮）', `${P}: @（初回ログイン時に変更）`, 'DB_PASSWORD=@（検証）', 'ID：app／PW：@（検証環境）', '管理者PW：@（変更予定）', 'PW: @です', `${P}=@。`]) for (const [path, options] of [['inputs/t.txt', given], ['inputs/t.md', given], ['docs/a.md', {}], ['docs/a.txt', {}]]) hides(path, `検証環境の件です。\n${text}\nよろしく。\n`, options)
  hides('inputs/t.txt', 'token: @（12 月まで）\n', given, [MADE])
})

test('a sentence gives the value away in every form', () => {
  for (const text of ['パスワードは @（仮）です。', 'パスワードは @、ID は app です。', 'パスワードを @ にしました。', 'パスワードは @ のままです。', 'パスワードは @ を使ってください。', 'パスワードは @ と聞いています。', 'パスワードが @ に変わりました。', 'パスワードに @ を設定しました。', 'パスワードには「@」を使います。', 'パスワードとして「@」を使用', 'PW は @、ID は app です。', `${P} は @、ID は app です。`]) { hides('docs/a.md', `${text}\n`, {}, [MADE, WORD]); hides('inputs/t.txt', `${text}\n`, given, [MADE, WORD]) }
  // A mail breaks its lines anywhere.
  for (const [path, options] of [['inputs/mail.txt', given], ['docs/a.md', {}]]) { hides(path, 'パスワードは\n@\nです。\n', options, [MADE, WORD]); hides(path, 'パスワードを\n@\nに変更しました。\n', options, [MADE, WORD]) }
  hides('docs/a.md', '- ID: app/PW: @\n- ID:app/PW:@\n'); hides('docs/a.md', 'The secret is @\n', {}, [MADE]); leaves('docs/a.md', `docs/${P}: Overview of the rules\n`); leaves('docs/a.md', 'パスワードは Keycloak で管理します。\nパスワードは必須です。\nパスワードを必須にしました。\n')
})

test('the name of a scheme alone, and a caption of a page, are no value', () => {
  leaves('inputs/a.md', '`auth_method: header:Authorization:Bearer` / `domains: ["example.com"]`\n', given); leaves('inputs/a.json', '{ "auth_method": "header:Authorization:Bearer" }\n', given); hides('inputs/a.log', 'Authorization: Bearer @\n', given, [MADE])
  leaves('inputs/a.html', `<p><code>npm profile set ${P}</code>: Change your ${P}.</p>\n`, given)
})

test('the tags of a page may stand around the name and around the value', () => {
  for (const text of [`<p>パスワードは <code>@</code> です。</p>`, '<p>パスワードは<b>@</b>です。</p>', '<p>パスワードは<span class="x">@</span>です。</p>', '<ul><li><strong>パスワード:</strong> @</li></ul>', '<ul><li><strong>パスワード</strong>: @</li></ul>', `<p>The ${P} is <code>@</code>.</p>`]) { hides('a.html', text, {}, [MADE, WORD]); hides('inputs/a.html', text, given, [MADE, WORD]) }
  for (const text of ['<div>パスワード</div>\n<div>@</div>\n', '<div>パスワード</div><div>@</div>']) hides('inputs/a.html', text, given, [MADE])
  leaves('a.html', `<ul><li>${P}</li><li>Settings</li></ul>\n<div>${P}</div><div>Login</div>`)
})

// ---- What took the place of a hidden value
const after = (recorded, now) => cover(now, heirsOf(recorded)(now, []))
test('a short label, other quotation marks and more blanks do not hide what took the place of the value', () => {
  for (const [line, now] of [['- 本番: ****', '- 本番: @ 済'], ['検証：****', '検証：@（新）'], ['合い札: ****', '合い札: @ と聞いた'], ['扉は「****」で開く', '扉は「@」で開きます'], ['扉は ****で開く', '扉は @で開きます'], ["return open('****', limit)", 'return open("@", limit)'], ["return open('****', limit)", "return open( '@', limit )"]]) assert.equal(after([line], now.replace('@', MADE)), now.replace('@', '****'), line)
  // The rest of the line is the same, so any word is the next value.
  for (const line of ['- 本番: @', '検証：@', '| 本番 | @ |', '- main: @']) assert.equal(after([line.replace('@', '****')], line.replace('@', WORD)), line.replace('@', '****'))
})

test('names that tell nothing about their value do not hide the values of their neighbours', () => {
  const others = ['"ParameterValue": "ami-0a1b2c3d4e5f67890"', '"ParameterValue": "t3.medium"', '<param-value>ap-northeast-1</param-value>', '<td>8f3a91c27b4d4e8a</td>', '<li>8f3a91c27b4d4e8a</li>', '<dd>8f3a91c27b4d4e8a</dd>', 'value: 8f3a91c27b4d4e8a']
  for (const line of others) assert.equal(after(['"ParameterValue": "****"', '<param-value>****</param-value>', '<td>****</td>', '<li>****</li>', '<dd>****</dd>', 'value: ****'], line), line)
})
