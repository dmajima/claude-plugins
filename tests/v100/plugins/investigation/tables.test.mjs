// Tables that hold secrets: documents, tickets, CSV, what a query prints, and pages. The values are put together here, so no scanner takes this file for a leak.
import assert from 'node:assert/strict'
import test from 'node:test'
import { mask } from '../../../../distributions/claude-code/investigation/scripts/ledger/mask.mjs'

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

test('the names of columns stand side by side, and none of them is the value of its neighbour', () => {
  const head = ['パスフレーズ', 'b2b_flg', 'server', 'created_at'], row = ['@', '1', 'db1', '2026-12-01'], both = write => [head, row].map(write).join('\n') + '\n'
  for (const mark of [',', ';', '\t', '|']) hides('inputs/r.txt', both(cells => cells.join(mark)), given)
  hides('a.csv', both(cells => cells.map(cell => `"${cell}"`).join(','))); hides('a.csv', both(cells => cells.join(';'))); hides('docs/a.md', `| ${head.join(' | ')} |\n|---|---|---|---|\n| ${row.join(' | ')} |\n`); hides('inputs/a.md', `|${head.join('|')}|\n|---|---|---|---|\n|${row.join('|')}|\n`, given)
  hides('docs/a.md', `<table><tr>${head.map(cell => `<th>${cell}</th>`).join('')}</tr><tr>${row.map(cell => `<td>${cell}</td>`).join('')}</tr></table>`); hides('inputs/r.txt', `${P}     b2b_flg port\n------------ ------- ----\n@ 1       3306\n`, given, [MADE]); hides('inputs/r.txt', ` ${P}  | note\n-----------+------\n @ | x1\n`, given)
  hides('a.csv', `${P},created_at\n@,2026-12-01\n`); hides('inputs/r.txt', `${P}\thost\n@\tdb1\n`, given); hides('inputs/r.txt', '担当者,passwd\ntx-7f3a91c2,@\n', given); hides('inputs/r.txt', `role|${P}|削除フラグ(0/1)|ID\na b|@|3306|○\n`, given)
  // A generated value among the names shows that they are none.
  const loud = MADE.toUpperCase(); assert.ok(!mask(`USER      ADMIN\nPASSWORD  ${loud}\n`, { path: 'inputs/r.txt', people: true }).includes(loud)); hides('a.html', `<table><tr><th>${P}</th><th>@</th></tr></table>`, {}, [MADE])
  // A pair in two columns is no pair of names, and neither is a sentence.
  hides('inputs/memo.txt', `${P}\t@\n`, given); hides('a.csv', `${P},@\nuser,bob\n`, {}, [DIGITS]); hides('inputs/memo.txt', `the new ${P} is @, for bob\nthe user, eve\n`, given, [MADE])
})

test('a title may stand above the names, and only the cell below the name is hidden', () => {
  for (const [path, options] of [['a.csv'], ['inputs/a.csv', given]]) {
    hides(path, '利用者一覧,,\nID,氏名,パスワード\n1,山田,@\n2,鈴木,@\n', options); hides(path, '利用者一覧,,,出力日,2026/12/01\nID,氏名,パスワード,備考,\n1,山田,@,,\n', options); hides(path, '利用者一覧\nID,氏名,パスワード\n1,山田,@\n', options); hides(path, 'ID,ログインID,パスワード\n1,yamada01,@\n2,suzuki02,@\n', options)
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

// Every condition below was once taken out, and no test noticed.
test('a first row that holds data already gives no names to the columns', () => {
  // By chance its second word is the name of a secret. Below it stand ordinary words.
  for (const first of ['2026-12-01', '12:30', '1.024', 'bob@example.com', 'https://example.com/a', 'she asked for a new one']) { leaves('a.csv', `${first},token\n${first},renewed\n`); leaves('r.txt', `${first}\ttoken\n${first}\trenewed\n`) }
  assert.ok(mask('8f3a91c27b4d4e8a,token\n8f3a91c27b4d4e8a,renewed\n', { path: 'a.csv' }).endsWith('\n8f3a91c27b4d4e8a,renewed\n'))
  leaves('inputs/memo.txt', 'token, name (new), mail\nrenewed, and bob has none\n', given)
})

test('a cell counts by the name before it, not by a word that merely looks like one', () => {
  const table = rows => `| 項目 | 値 | 前回 |\n|---|---|---|\n${rows}\n`, narrow = rows => `| 項目 | 値 |\n|---|---|\n${rows}\n`
  leaves('docs/a.md', narrow('| https://idp.example.com/oauth/token | refresh |')); leaves('docs/a.md', narrow('| trace | 8f3a91c27b4d4e8a |\n| password | 8 文字以上 |')); leaves('docs/a.md', table('| 8f3a91c27b4d4e8a | token | 変更した |'))
  // Of a row with more cells, the one below "値" is the value, whatever word it is. The others count when nobody writes them by hand.
  hides('docs/a.md', table('| DB_PASSWORD | @ | rotate |')); hides('docs/a.md', table('| DB_PASSWORD | x | @ |'), {}, [MADE]); leaves('docs/a.md', table('| DB_PASSWORD | x | build-7c9f1ab2 |').replace('前回', '備考')); leaves('docs/a.md', table('| DB_PASSWORD | x | rotate |')); hides('docs/a.md', '| 検証 | DB_PASSWORD | @ |\n| 本番 | DB_PASSWORD | x |\n', {}, [MADE])
})

test('two things in one name leave open what a cell with one word holds, and a cell may tell it by itself', () => {
  hides('docs/a.md', '| 環境 | ID/PW |\n|---|---|\n| 検証 | @ |\n'); leaves('docs/a.md', '| 環境 | ID/PW |\n|---|---|\n| 検証 | 同上 |\n| 本番 | none |\n'); hides('docs/a.md', '| 環境 | URL/ID/PW |\n|---|---|\n| 検証 | https://stg.example.com / app01 / @ |\n', {}, [MADE])
  hides('docs/a.md', '| 環境 | ログイン情報 |\n|---|---|\n| 検証 | ID: app01<br>PW: @ |\n'); hides('docs/a.md', '| 環境 | アカウント情報 |\n|---|---|\n| 検証 | パスワード：@ |\n')
  // A passphrase holds blanks. Beside a name several words are a description.
  hides('docs/a.md', '| 環境 | パスワード |\n|---|---|\n| 検証 | @ |\n', {}, ['blue horse battery']); leaves('docs/a.md', '| パスワード | blue horse battery |\n')
})

test('a very long cell is one value or a description', () => {
  const long = [MADE, 'Zz9y'].join('').repeat(30), told = 'what this one is good for, '.repeat(20)
  hides('a.csv', 'id,access_token\n1,@\n', {}, [long]); hides('docs/a.md', '| ID | access_token |\n|---|---|\n| 1 | @ |\n', {}, [long]); leaves('docs/a.md', `| ID | password |\n|---|---|\n| 1 | ${told}|\n`); leaves('docs/a.md', `| ${told} password | sunflower |\n|---|---|\n| 1 | x |\n`)
})

test('lines with a bar are a table only where something shows it', () => {
  hides('inputs/r.txt', ` id | name | ${P}  \n----+------+------------\n  1 | bob  | @\n  2 | eve  | @\n(2 rows)\n`, given); hides('docs/a.md', '環境 | パスワード\n--- | ---\n検証 | @\n本番 | @\n開発 | @\n')
  leaves('inputs/memo.txt', `ls -l | sort\ncut -f1 | ${P} | sunflower | tee x\n`, given); leaves('docs/a.md', '```ts\ntype Field =\n  | \'password\' | \'sunflower\'\n  | \'token\' | \'renewed\'\n```\n')
  // The first lines of a long result tell the names, also when rows stand below them. A table of its own does not take them over.
  const head = `| No. | name | ${P} |\n|---|---|---|\n| 1 | bob | x |\n| 2 | eve | y |`
  assert.equal(mask(`| 600 | bob | ${WORD} |\n| 601 | eve | ${WORD} |`, { path: 'inputs/r.txt', people: true, head }), '| 600 | bob | **** |\n| 601 | eve | **** |'); leaves('inputs/r.txt', `done\n\nThe roles:\n\n| 1 | token | ${WORD} |`, { ...given, head })
  assert.equal(mask(`| 600 | bob | ${WORD} |`, { path: 'inputs/r.txt', people: true, head: `| a | b |\n|---|---|\n| 1 | x |\n\n${head}` }), '| 600 | bob | **** |')
})

test('a row with more or fewer cells than there are names is read from both ends', () => {
  hides('a.csv', 'id,address,password\n1,Chuo,@\n2,"1-2, Chuo",@\n'); assert.equal(mask(`id,address,password\n2,1-2, Chuo,${WORD}\n`, { path: 'a.csv' }), 'id,address,password\n2,1-2, ****,****\n'); hides('a.csv', 'id,address,password\n3,@\n', {}, [MADE])
  hides('docs/a.md', '| ID | 名前 | パスワード |\n|---|---|---|\n| 1 | app | @ | x |\n', {}, [MADE]); hides('docs/a.md', '| ID | 名前 | パスワード |\n|---|---|---|\n| 1 | @ |\n', {}, [MADE]); hides('docs/a.md', '| ID | 名前 | パスワード |\n|---|---|---|\n| 1 | x \\| y | @ |\n'.replace('x \\| y', 'x | y'))
  // Without a name of a secret above them nothing is hidden.
  leaves('a.csv', 'id,name,role\n1,8f3a91c27b4d4e8a,admin,x\n'); leaves('docs/a.md', '| ID | 名前 |\n|---|---|\n| 1 | 8f3a91c27b4d4e8a | x |\n')
})

test('names that nothing marks as such have to look like names', () => {
  leaves('docs/a.md', `| 1 | app | ${P} |\n| 2 | web | sunflower |\n`); leaves('inputs/memo.txt', `docs/${P}, name\nsunflower, b\n`, given); assert.ok(mask('bob,password,8f3a91c27b4d4e8a\neve,renewed,1\n', { path: 'a.csv' }).endsWith('\neve,renewed,1\n'))
  hides('r.txt', `No.\t${P}\n1\t@\n`); hides('a.csv', `${P},name,mail\n@,bob,none\n`, {}, ['open_sesame']); hides('inputs/memo.txt', `id, ${P} rule, role\n1, ${P}, @\n`, given, [MADE])
})

test('pairs of a name and a value are no table of columns', () => {
  hides('a.csv', `smtp_${P},@\nsmtp_host,mail1\n`); hides('a.csv', `smtp_host,mail1\nsmtp_${P},@\n`); hides('a.csv', `DB_${P.toUpperCase()},@\n`); hides('a.csv', `db.${P};@\ndb.host;db1\n`)
  // Below the name of a column stand values, also when the first of them is missing.
  hides('a.csv', `${P},folder\n-,web\n@,web\n`.replace('folder', 'bucket')); hides('a.csv', `${P},金額\n,web\n@,web\n`);  hides('a.csv', `${P},name\n@,bob\n@,eve\n`)
})

test('a list in a text ends at a blank line, and another one may follow', () => {
  for (const [path, options] of [['inputs/memo.txt', given], ['r.txt', {}]]) {
    hides(path, `id,name,${P}\n1,bob,@\n2,eve,@\n\nplease, call, someone\n\nid,name,access_token\n3,joe,@\n`, options, [MADE]); leaves(path, `id,name,${P}\n\nplease, call, someone\n`, options); hides(path, `id\tname\t${P}\n------------------------\n1\tbob\t@\n`, options)
    // Signs in the other names, and a line of a sentence with as many commas
    hides(path, `No.,ID,${P}\n1,app,@\n2,web,@\n`, options); leaves(path, `Reset the ${P}, please.\nIt is kept, she said.\n`, options); leaves(path, 'id, password rule, role\n1, password, renewed\n', options)
  }
  assert.equal(mask(`600\tbob\t${WORD}\n601\teve\t${WORD}`, { path: 'inputs/r.txt', people: true, head: `id\tname\t${P}\n1\ta\tb\n2\tc\td` }), '600\tbob\t****\n601\teve\t****')
  // Of a long file only the first lines tell the names, whatever stands in the part that is read.
  assert.equal(mask(`z,renewed,${WORD}`, { path: 'a.csv', head: `No.,name,${P}\nx,token,y` }), 'z,renewed,****'); leaves('a.csv', 'x,token,y\nz,renewed,w', { head: '1,2,3\n4,5,6' }); leaves('inputs/r.txt', '+---+---+\n(2 rows)', { ...given, head: `| id | ${P} |\n|---|---|\n| 1 | x |` })
})

test('the smaller kinds of tables are read as well', () => {
  hides('docs/a.md', '|ID|パスワード|h\n|app|@|\n'); hides('docs/a.md', '| ID | 名前 | パスワード |\n| 1 | app | @ |\n| 2 | web | @ |\n'); hides('a.html', `<table><tr><th>${P}</th></tr><tr><td>@</td></tr></table>`)
  hides('docs/a.md', `-[ RECORD 1 ]----\nname     | bob\n${P} | @\n`); hides('a.html', `<table><tr><th>ID</th><th>${P}</th></tr><tr></tr><tr><td>app</td><td>@</td></tr></table>`); leaves('dump.sql', `COPY users (id, ${P}) FROM stdin;\n\\.\n\n2\t${WORD}\n`); hides('dump.sql', `COPY users (id, ${P}) FROM stdin;\n1\t@\n2\t@\n\\.\n`)
  // By chance the first cell ends like the name of a password.
  { const chance = ['uYBmD5', 'CgrPw9'].join(''); assert.equal(mask(`client_id|role|note\n${chance}|admin|x\n`, { path: 'inputs/r.txt', people: true }), `client_id|role|note\n${chance}|admin|x\n`); assert.equal(mask(`${chance} | admin\n`, { path: 'inputs/r.txt', people: true }), `${chance} | admin\n`) }
  // Quoted from the middle of a record, and with a name of one letter beside it
  hides('inputs/r.txt', `name     | bob\n${P} | @\n`, given); hides('inputs/r.txt', 'N   PASSWORD\n1   @\n', given)
  leaves('a.html', `<table><tr><th>ID</th><th>${P}</th></tr></table><table><tr><td>app</td><td>${WORD}</td></tr></table>`); leaves('docs/a.md', `The ${P} | sunflower\n`); leaves('a.txt', `How to set the ${P}\n-----------------------\nSummary\n`); leaves('inputs/r.txt', `id  name  ${P}\n--- ----- ------------\n1   bob   none\n\nsee the   wiki first\n`, given); leaves('inputs/a.txt', 'PASSWORD..........|netrw-passwd|\n', given)
})

// Whole files that a user has handed over: a program, a manual, a list. In each of these a word was hidden that nobody would miss.
test('a program, a manual and a list that somebody handed over keep their words', () => {
  for (const [path, text] of [['a.py', 'def weak_password_hash(text):\n    if re.search(X, text):\n        return 1\n'], ['a.py', 'def password(self):\n    return self._userinfo[1]\n'], ['a.py', '    password (bool): Enable password entry.\n'], ['a.py', '    vars.append((prefix + token, prefix, value))\n    vars.sort((prefix, token, value))\n'], ['a.py', '# Investigate, the second pass, and refute.\nassert (m["a"], m["b"]) == (9, 3000)\n'], ['a.js', "const bos = { type: 'bos' };\nconst tokens = [bos];\n"],
    ['a.md', '| `pass` | 対象 | 対象外 |\n| `fail` | 対象 | **対象** |\n'], ['a.md', '| PASS | 指摘なし |\n| WARN | 軽微 |\n'], ['a.md', '| Matcher type | Condition to pass |\n|---|---|\n| `string` | Exact match |\n'], ['a.md', '| 種別 | personal | credential |\n|---|---|---|\n| public | Critical | Critical |\n'], ['a.md', '| Bearer | OAuth Bearer Token |\n| PEM | 秘密鍵ヘッダ（RSA / EC / OPENSSH 等） |\n'],
    ['a.md', '- Sensitive files: `.env`, `credentials`, `x.pem`\n- Generated files: `node_modules/`, `dist/`, `build/`\n'], ['a.md', '- Clear cached auth tokens\n- Re-authenticate\n'], ['a.txt', '33BA\t\tSQUARED PW\n33BB\t\tSQUARED NW\n'], ['a.txt', 'summarized by an earlier pass (verify anything): sunflower\n']]) leaves(`inputs/${path}`, text, given)
})

test('a name in a table of names, and what a note says about one, stay readable', () => {
  leaves('docs/a.md', '| 種類 | トークン |\n|---|---|\n| password | renewed |\n'); leaves('docs/a.md', '| 環境 | パスワード | 説明 |\n|---|---|---|\n| 検証 | なし | password: the word of the user |\n'); leaves('a.csv', 'id,password,note\n1,none,"token: ask the team"\n')
  leaves('docs/a.md', '| password | b2b_flg |\n|---|---|\n| x | 1 |\n'); leaves('docs/a.md', '| パスワード | 2026-12-01 |\n|---|---|\n| 変更 | x |\n'); leaves('a.csv', '1,token,renewed\n2,user,bob\n'.replace('token', 'tokens'))
})
