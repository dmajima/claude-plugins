// Tables that hold secrets: documents, tickets, CSV, what a query prints, and pages. The values are put together here, so no scanner takes this file for a leak.
import assert from 'node:assert/strict'
import test from 'node:test'
import { mask } from '../../plugins/investigation/references/scripts/ledger/mask.mjs'

const MADE = ['Qx7mK2', 'vR9tB4'].join(''), WORD = ['open', 'sesame'].join(''), PHRASE = ['maple', 'river', 'stone'].join('-'), DIGITS = '62787528', P = 'pass' + 'word', given = { people: true }
// "@" stands for the value. Everything else has to stay as it was, whichever kind of value it is.
const hides = (path, text, options = {}, values = [MADE, WORD, PHRASE, DIGITS]) => { for (const value of values) assert.equal(mask(text.replaceAll('@', value), { path, ...options }), text.replaceAll('@', '****'), `${path}: ${text} (${value})`) }
const leaves = (path, text, options = {}) => assert.equal(mask(text, { path, ...options }), text, `${path}: ${text}`)

test('signs and digits in the name of another column do not keep the table from being read', () => {
  for (const name of ['No.', 'NO.', 'Tel.', '氏名(カナ)', '登録日時(JST)', '削除フラグ(0/1)', '区分(1:有効/2:無効)', 'gender(1:男 2:女)', '年齢[歳]', 'メール/電話', 'b2b_flg', 'b2b_c2c_flg', 'md5sum', 'k8s_name', 'utf8mb4_name', 'a_name_of_more_than_sixty_signs_because_nobody_ever_made_it_any_shorter']) {
    hides('docs/env.md', `| ${name} | ID | パスワード |\n|---|---|---|\n| 1 | app | @ |\n| 2 | web | @ |\n`); hides('a.csv', `${name},ID,パスワード\n1,app,@\n2,web,@\n`); hides('inputs/a.csv', `${name},ID,パスワード\n1,app,@\n2,web,@\n`, given)
    hides('inputs/r.txt', `+---+-----+------+\n| ${name} | ID | ${P} |\n+---+-----+------+\n| 1 | app | @ |\n| 2 | web | @ |\n+---+-----+------+\n`, given); hides('inputs/r.txt', `${name}\tID\t${P}\n1\tapp\t@\n2\tweb\t@\n`, given)
  }
})

test('a title may stand above the names, and only the cell below the name is hidden', () => {
  for (const [path, options] of [['a.csv'], ['inputs/a.csv', given]]) {
    hides(path, '利用者一覧,,\nID,氏名,パスワード\n1,山田,@\n2,鈴木,@\n', options); hides(path, '利用者一覧\nID,氏名,パスワード\n1,山田,@\n', options); hides(path, 'ID,ログインID,パスワード\n1,yamada01,@\n2,suzuki02,@\n', options)
    hides(path, `key,value\nsmtp_host,mail1\nsmtp_${P},@\n`, options); hides(path, `"No.","${P}","note"\n"1","@","a, b"\n`, options); hides(path, `id;name;${P}\n1;bob;@\n`, options)
  }
  // Only a part of a long file is read. Its first lines tell what the columns mean.
  assert.equal(mask(`600,bob,${WORD}\n601,eve,${WORD}`, { path: 'a.csv', head: `利用者一覧,,\nNo.,name,${P}\n1,a,b` }), '600,bob,****\n601,eve,****'); assert.equal(mask(`| 600 | bob | ${WORD} |`, { path: 'inputs/r.txt', people: true, head: `| No. | name | ${P} |\n|---|---|---|` }), '| 600 | bob | **** |')
  // The number behind a name stands in its own line.
  hides('inputs/memo.txt', 'パスワード1: @\n', given); hides('inputs/memo.txt', 'パスワード_旧: @\n', given); hides('docs/a.md', '- パスワード 2: @\n')
})

test('one column may speak of two things', () => {
  for (const name of ['ID/PW', 'ID / パスワード', 'ユーザー/パスワード', 'ID・パスワード', 'ID / PASS']) for (const cell of ['app01/@', 'app01 / @', 'app01<br>@', '`app01` / `@`']) hides('docs/env.md', `| 環境 | URL | ${name} |\n|---|---|---|\n| 検証 | https://stg.example.com/ | ${cell} |\n`)
  // "/" may stand in the value as well, and a name that tells of both at once leaves open which of them is which.
  hides('docs/env.md', '| 環境 | ID/PW |\n|---|---|\n| 検証 | app01/@/x1 |\n'.replace('@/x1', '@'), {}, [['Zk4mQ8/', 'tR2wXcLm9'].join('')]); hides('docs/env.md', '| 環境 | ログイン情報 |\n|---|---|\n| 検証 | app01 / @ |\n', {}, [MADE]); leaves('docs/env.md', '| 環境 | ログイン情報 |\n|---|---|\n| 検証 | 画面の右上を見る |\n')
})

test('a cell may hold a note, an old value beside the new one, and marks', () => {
  const cell = text => `| 環境 | パスワード |\n|---|---|\n| 検証 | ${text} |\n`
  for (const text of ['@（初回変更）', '@ (temporary)', '@ ※要変更', '`@`', '**@**', '「@」', '旧: @<br>新: @', '@ → @', '`@` / `@`', '初期：@']) hides('docs/env.md', cell(text))
  for (const name of ['**パスワード**', '`パスワード`', 'パスワード※', 'パスワード<br>（初期）', 'パスワード（本番）', 'パスワード【初期】', '初期パスワード', `Admin ${P}`]) hides('docs/env.md', `| 環境 | ${name} |\n|---|---|\n| 検証 | @ |\n`)
  // Signs that a call or a pattern would have
  hides('docs/env.md', cell('@') + '\n| パスワード | @ |\n', {}, [['Zk4m(', 'Q8tR2wXc'].join(''), ['Zk4mQ8tR', ')2wXc'].join(''), ['Zk4m\\', 'Q8tR2wXc'].join('')])
})

test('a ticket has tables of its own kind', () => {
  hides('inputs/ticket.md', '検証環境です。\n\n|環境|ID|パスワード|h\n|検証|app|@|\n|本番|app|@|\n', given); hides('inputs/ticket.txt', '||環境||ID||パスワード||\n|検証|app|@|\n', given); hides('docs/a.md', '|環境|ID|パスワード|h\n|検証|app|@|\n'); hides('inputs/ticket.txt', '||パスワード|@|\n', given)
  hides('inputs/mail.txt', '> | ID | パスワード |\n> |---|---|\n> | app | @ |\n', given); hides('docs/a.md', '環境 | パスワード\n--- | ---\n検証 | @\n'); hides('docs/a.md', `- 表\n\n  | ID | ${P} |\n  |---|---|\n  | app | @ |\n`)
})

test('a page names its columns in the first row', () => {
  hides('a.html', `<table>\n<tr><th>ID</th><th>${P}</th></tr>\n<tr><td>app</td><td>@</td></tr>\n<tr><td>web</td><td><code>@</code></td></tr>\n</table>`); hides('docs/a.md', `<table>\n<tr>\n<th>ID</th>\n<th>パスワード</th>\n</tr>\n<tr>\n<td>app</td>\n<td>@</td>\n</tr>\n</table>`)
  // The next table has other names.
  leaves('a.html', `<table><tr><th>ID</th><th>${P}</th></tr></table><table><tr><th>ID</th><th>role</th></tr><tr><td>app</td><td>${WORD}</td></tr></table>`)
})

test('what a query prints is read in every layout', () => {
  hides('inputs/r.txt', `-[ RECORD 1 ]----\nid       | 1\nname     | bob\n${P} | @\n-[ RECORD 2 ]----\nid       | 2\nname     | eve\n${P} | @\n`, given); hides('inputs/r.txt', `*************************** 1. row ***************************\n      id: 1\n    name: bob\n${P}: @\n`, given)
  hides('inputs/r.txt', `id|name|${P}\n1|bob|@\n2|eve|@\n`, given); hides('inputs/r.txt', `┌────┬──────┬───────────┐\n│ id │ name │ ${P}  │\n├────┼──────┼───────────┤\n│ 1  │ bob  │ @ │\n└────┴──────┴───────────┘\n`, given); hides('inputs/r.txt', '1) "name"\n2) "bob"\n3) "password"\n4) "@"\n', given)
  hides('inputs/r.txt', 'NAME   PASSWORD\nbob    @\neve    @\n', given); hides('docs/a.rst', `=====  ================\nID     ${P}\n=====  ================\napp    @\n=====  ================\n`)
  // In other lines of capitals nothing stands below the name.
  leaves('inputs/r.txt', 'NAME   PASSWORD   ROLE\nbob               admin\n', given); leaves('inputs/r.txt', `id|name|role\n1|bob|${WORD}\n`, given)
})

test('a row may begin with the name, and name the places above its columns', () => {
  hides('docs/a.md', '| 項目 | 本番 | 検証 |\n|---|---|---|\n| ホスト | db1 | db2 |\n| パスワード | @ | @ |\n'); hides('docs/a.md', '| 項目 | 本番の値 | 検証の値 | 備考 |\n|---|---|---|---|\n| DB_HOST | db1 | db2 | x |\n| DB_PASSWORD | @ | @ | rotate |\n'); hides('docs/a.md', '| 環境変数 | 例 | 説明 |\n|---|---|---|\n| DB_PASSWORD | @ | sunflower |\n')
  // The names were left out, and the first pair stands where they belong. A caption may stand there too, so only a value that nobody writes by hand counts.
  hides('docs/a.md', '| パスワード | @ |\n|---|---|\n| ID | app |\n', {}, [MADE])
})

test('what a table tells about a secret stays readable', () => {
  for (const [name, text] of [['変更日', '2026-12-01'], ['最終更新', '2026/12/01'], ['保管場所', '1Password'], ['保管場所', 'KeePass'], ['方式', 'bcrypt'], ['ファイル名', 'deploy_key.pem'], ['列名', 'password_hash'], ['名前', 'shop-db-credentials']]) { leaves('docs/a.md', `| 項目 | 値 |\n|---|---|\n| パスワード（${name}） | ${text} |\n`); leaves('docs/a.md', `| 環境 | パスワード（${name}） |\n|---|---|\n| 検証 | ${text} |\n`); leaves('docs/a.md', `- パスワード（${name}）: ${text}\n`); leaves('inputs/a.txt', `パスワード（${name}）: ${text}\n`, given) }
  // A generated value is one all the same.
  hides('docs/a.md', '| パスワード（有効期限 90 日） | @ |\n\n- パスワード（変更日の後）: @\n', {}, [MADE])
  for (const row of ['| 秘密鍵 | `id_rsa` / `id_dsa` / `id_ed25519` |', '| Stripe Secret Key | `sk_live_[0-9a-zA-Z]{24,}` |', '| Generic Password | `(password|secret|token)=` |', '| `X_SECRET` | `work.secret` - the credential that the worker inside uses |', '| password | the word of the user |', '| 秘密鍵（種類） | RSA |', '| 秘密鍵 | ed25519 |']) leaves('docs/a.md', `| 項目 | 値 |\n|---|---|\n${row}\n`)
  leaves('docs/a.md', '| 名前 | 型 | 説明 |\n|---|---|---|\n| password | string | hashed |\n'); leaves('docs/a.md', `| 名前 | 説明 |\n|---|---|\n| ${P} | ${'long words of a manual '.repeat(20)}|\n`)
  leaves('inputs/memo.txt', `The ${P}, the name and the mail\nare needed, please, now\n`, given)
})
