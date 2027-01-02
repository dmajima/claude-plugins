// The many ways in which people write down one password: headings, notes in a cell, sentences, a page, a part of a long result. The values are put together here, so no scanner takes this file for a leak.
import assert from 'node:assert/strict'
import test from 'node:test'
import { heirsOf } from '../../../../distributions/claude-code/investigation/scripts/ledger/heirs.mjs'
import { cover, mask } from '../../../../distributions/claude-code/investigation/scripts/ledger/mask.mjs'

const SIGNS = ['Zk4m!', 'Q8t#R2'].join(''), CAPS = ['Summer', '2026!'].join(''), MIXED = ['Pa$$', 'w0rd!'].join('')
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

test('the first name may speak of a secret itself, and the rows below it still tell what they hold', () => {
  const kinds = [['docs/a.md', name => `| ${name} | 値 |\n|---|---|\n| ホスト | db1 |\n| パスワード | @ |\n`], ['docs/b.md', name => `|${name}||h\n|ホスト|db1|\n|パスワード|@|\n`], ['a.html', name => `<table><tr><th>${name}</th><th>値</th></tr><tr><td>ホスト</td><td>db1</td></tr><tr><td>パスワード</td><td>@</td></tr></table>`]]
  const lists = [['data/a.csv', name => `${name},値\nホスト,db1\nパスワード,@\n`, {}], ['inputs/a.csv', name => `${name},値\nホスト,db1\nパスワード,@\n`, given], ['inputs/a.txt', name => `${name}\t値\nホスト\tdb1\nパスワード\t@\n`, given], ['inputs/b.txt', name => `+-----+-----+\n| ${name} | Value |\n+-----+-----+\n| host | db1 |\n| ${P} | @ |\n+-----+-----+\n`, given]]
  for (const name of ['接続情報', 'ログイン情報', '認証情報', 'DB接続情報', 'シークレット', 'トークン', 'Secret', 'Credentials', 'Auth', 'Cookie', 'SID', 'ID/PW', '各種パスワード']) { for (const [path, write] of kinds) { hides(path, write(name)); hides('inputs/' + path.split('/').at(-1), write(name), given) } for (const [path, write, options] of lists) hides(path, write(name), options) }
  // Below "APIキー" every row tells of one key, unless it names something else.
  hides('docs/a.md', '| パスワード | 値 |\n|---|---|\n| 決済 | @ |\n'); hides('docs/a.md', '| APIキー | 値 |\n|---|---|\n| 決済 | @ |\n', {}, [MADE, DIGITS]); leaves('docs/a.md', '| Secret | 値 |\n|---|---|\n| SMTP_HOST | mail.example.com |\n| ユーザー | shopuser |\n')
})

test('the names stand below a command, a title or another table, and above the first line that fits them', () => {
  hides('inputs/a.txt', `$ psql shop -c 'select * from users' | head -20\n id | name | ${P}\n----+------+-------\n 1 | app | @\n`, given); hides('inputs/a.txt', `$ mysql -t shop -e 'select id, ${P} from users' | head\n+----+------+\n| id | ${P} |\n+----+------+\n| 1 | @ |\n+----+------+\n`, given)
  hides('inputs/a.txt', `-------------------\n|    ListUsers    |\n+-----+-----+-----+\n| id | login | ${P} |\n+-----+-----+-----+\n| 1 | app | @ |\n| 2 | web | @ |\n+-----+-----+-----+\n`, given); hides('inputs/a.txt', `--------------\n| ListUsers  |\n+------------+\n| ${P}   |\n+------------+\n| @ |\n+------------+\n`, given)
  hides('inputs/a.txt', '---------------------\n|   GetParameters   |\n+-------------------+\n||   Parameters    ||\n|+----+----+-----+|\n|| Name | Type | Value ||\n|+----+----+-----+|\n|| /shop/db/password | SecureString | @ ||\n|+----+----+-----+|\n', given)
  hides('docs/a.md', '| 検証環境 | | |\n|---|---|---|\n| ID | パスワード | 備考 |\n| app | @ | |\n| web | @ | 仮 |\n'); hides('docs/a.md', '| 検証環境 |\n|---|\n| ID | パスワード | 備考 |\n| app | @ | |\n'); hides('docs/a.md', '| | |\n|---|---|\n| ID | パスワード |\n| app | @ |\n'); hides('docs/a.md', '| 環境 | ログイン情報 | ログイン情報 |\n|---|---|---|\n| 環境 | ID | パスワード |\n| 検証 | app | @ |\n')
  hides('inputs/a.txt', '環境\tログイン情報\t\n\tID\tパスワード\n検証\tapp\t@\n', given); hides('inputs/a.txt', 'システム名\t会員サイト\t\n環境\t検証\t\nID\tパスワード\t備考\napp\t@\t共通\n', given); hides('data/a.tsv', 'システム名\t会員サイト\t\nID\tパスワード\t備考\napp\t@\t共通\n')
  // The name above a blank cell holds, in a table and in a list. A blank first cell is no command, and what stands above the names is one.
  hides('docs/a.md', '| 環境 | DB | | APIキー |\n|---|---|---|---|\n| | ID | パスワード | |\n| 検証 | app | none | @ |\n', {}, [MADE]); hides('inputs/a.txt', '環境\tDB\t\tAPIキー\n\tID\tパスワード\t\n検証\tapp\tnone\t@\n', given, [MADE]); hides('docs/a.md', '| 環境 | 接続先 | 認証 |\n|---|---|---|\n| | ID | パスワード |\n| 検証 | app | @ |\n')
  hides('inputs/a.txt', ` id | login | ${P}\n----+-------+-------\n    | app | @\n`, given); hides('inputs/a.txt', `$ mysql -t shop -e 'select shop_cd, ${P} from users' | head\n+---------+------+\n| shop_cd | ${P} |\n+---------+------+\n| A1 | @ |\n+---------+------+\n`, given); hides('inputs/a.txt', `$ cat users.txt | head\n|店番|${P}|\n|1|@|\n`, given); leaves('inputs/a.txt', `$ show ${P} | head\n id | name\n----+------\n 1 | bob\n`, given)
  // A row of the table before does not hold for the next one, and a list of a page or a program is none.
  leaves('inputs/a.txt', '項目,設定値,備考\nホスト,db1,x\nビルド,' + ['8f3a91c2', '7b4d4e8a'].join('') + ',y,z\n', given)
  leaves('docs/a.md', '説明\n\n```html\nNAME   PASSWORD\nbob    62787528\n```\n')
  // "password,…" beside "host,…" is a pair of a list. In a sentence a comma parts something else.
  hides('inputs/a.txt', 'host,db1\npassword,@\n', given, [WORD, DIGITS]); hides('inputs/a.txt', 'password,@\nhost,db1\n', given, [WORD, DIGITS])
  leaves('inputs/a.txt', 'name,address\npassword,email\n', given); leaves('inputs/a.txt', 'The user name, a host,\npassword, or nothing. Once Git has acquired both a username and a\npassword, it runs.\n', given); leaves('inputs/a.txt', 'password,sunflower\n', given)
  // Names of one's own stand below a title, behind a blank line, and above a second line
  hides('docs/a.md', '| 環境 | 接続 | |\n|---|---|---|\n| お店 | ID | パスワード |\n| A | app | @ |\n'); hides('docs/a.md', '| 項目 | 値 |\n|---|---|\n| a | b |\n\n| お店 | パスワード |\n| 1号店 | @ |\n'); hides('docs/a.md', '| 項目 | 内容 |\n|---|---|\n| URL | x |\n| お店 | パスワード |\n|---|---|\n| A | @ |\n'); hides('a.html', '<table><tr><th colspan="2">検証環境</th></tr><tr><td>お店</td><td>パスワード</td></tr><tr><td>A</td><td>@</td></tr></table>')
  hides('inputs/a.txt', 'お店     PASSWORD\nA店     @\n', given, [MADE, WORD]); hides('docs/a.md', '```\nSHOP     PASSWORD\nakiba    @\n```\n', {}, [MADE, WORD]); hides('a.html', '<tr><th>ID</th><th>パスワード</th></tr>\n<tr><td>app</td><td>@</td></tr>\n')
  // Another table right below the first one: with a line of its own, or by its names alone
  hides('docs/a.md', '| 項目 | 内容 |\n|---|---|\n| URL | https://stg.example.com/ |\n| ID | パスワード |\n|---|---|\n| app | @ |\n'); for (const [path, options] of [['inputs/a.txt', given], ['a.tsv', {}]]) hides(path, 'サーバー名\tIP\t用途\nweb01\t192.168.1.10\tWeb\nユーザー\tパスワード\t用途\nroot\t@\t管理\n', options)
  hides('data/a.csv', `server,ip,use\nweb01,192.168.1.10,web\nuser,${P},use\nroot,@,admin\n`); hides('docs/a.md', '| サーバー | IP | 用途 |\n|---|---|---|\n| web01 | 192.168.1.10 | Web |\n| **ユーザー** | **パスワード** | **用途** |\n| root | @ | 管理 |\n')
  hides('inputs/a.txt', '| ID | パスワード |\n\n| app | @ |\n', given); hides('inputs/a.txt', '|パスワード|\n|@|\n', given)
})

test('without any sign for the names, a row that can hold nothing else names the columns', () => {
  for (const [path, options] of [['docs/a.md', {}], ['inputs/a.txt', given]]) { hides(path, '|ID|パスワード|\n|app|@|\n', options); hides(path, '|環境|ID|パスワード|\n|検証|app|@|\n|本番|web|@|\n', options); hides(path, '|パスワード|ID|\n|@|app|\n', options); hides(path, '|_. ID |_. パスワード |\n| app | @ |\n', options); hides(path, '|~ID|~パスワード|\n|app|>. @|\n'.replace('>. ', ''), options) }
  for (const above of ['$ list-users', '利用者の一覧です。', '[users]', 'a, b', '2026-12-25  10:00:00']) hides('inputs/a.txt', `${above}\nNAME   PASSWORD\nbob    @\neve    @\n`, given)
  hides('inputs/a.txt', '$ kubectl get users\nNAME   LOGIN   PASSWORD   AGE\nbob    app   @   3d\n', given)
  hides('docs/a.md', '|ID|決済手段|PW|\n|app|カード|@|\n'); hides('docs/a.md', '|お店|パスワード|\n|A店|password|\n|B店|@|\n'); hides('docs/a.md', `|ID|${P}|\n|admin|${P}|\n|web|@|\n`); hides('docs/a.md', '|用途|備考|\n|パスワード|@|\n')
  // The first of two names is rather the name of the second one, and nothing stands beside a name alone.
  assert.equal(mask('|パスワード|system|\n|備考|x|\n', { path: 'docs/a.md' }), '|パスワード|****|\n|備考|x|\n'); leaves('docs/a.md', '| パスワード | |\n| nginx | on |\n'); leaves('docs/a.md', '|field|\n|password|\n|nickname|\n')
  leaves('docs/a.md', '| field | password |\n| field | email |\n| field | nickname |\n'); leaves('docs/a.md', '| entity | field |\n|---|---|\n| user | name |\n| user | password |\n| user | email |\n| user | nickname |\n')
  // Rows about one thing each, results, and one name in two languages name no columns.
  leaves('docs/a.md', '| password | パスワード |\n| email | メール |\n| nickname | あだ名 |\n'); leaves('docs/a.md', '| 列 | 名前 |\n|---|---|\n| id | ID |\n| password | パスワード |\n| role | 権限 |\n| plan | sunflower |\n'); leaves('docs/a.md', '| 画面 | 日本語 | 英語 |\n|---|---|---|\n| login | パスワード | password |\n| login | 送信 | submit |\n')
  leaves('docs/a.md', '| 条件 | 判定 |\n|---|---|\n| 閾値以下 | `pass`（値を記録する） |\n| 計測不能 | `blocked` + reason（時間切れ） |\n'); leaves('inputs/README.txt', '├── auth/\n│   ├── login.sh   # 入口（環境変数 PB_EMAIL/PB_PASSWORD）\n│   └── urlkey.py  # urlKey ⇔ UUID（検証）\n', given)
})

test('names and values may stand by turns in one row', () => {
  for (const [path, options] of [['docs/a.md', {}], ['inputs/a.md', given]]) { hides(path, '| | | | |\n|---|---|---|---|\n| ID | app01 | パスワード | @ |\n| URL | https://stg.example.com/ | 備考 | |\n', options); hides(path, '| ID | app01 | パスワード | @ |\n|---|---|---|---|\n| URL | https://stg.example.com/ | 備考 | |\n', options) }
  hides('inputs/a.txt', 'ID\tapp01\tパスワード\t@\n', given); hides('data/a.csv', 'ID,app01,パスワード,@\nURL,https://stg.example.com/,備考,\n'); hides('a.html', '<table><tr><th>ID</th><td>app01</td><th>パスワード</th><td>@</td></tr></table>'); hides('a.html', '<table><tr><th>パスワード</th><td>@</td><th>権限</th><td>admin</td></tr></table>')
  hides('a.html', '<table><tr><th>パスワード</th><td>@</td><th>利用開始</th><td>monday</td></tr></table>'); hides('inputs/a.txt', '||ID|app01||PW|@|\n', given); hides('docs/a.md', '| | | | |\n|---|---|---|---|\n| ID | | PW | @ |\n'); hides('docs/a.md', '| | | | |\n|---|---|---|---|\n| ID | app01 | パスワード | @ |\n| 店 | 1 | 予備 | 2 |\n')
  // A heading may look like that as well, as long as the rows below it do not.
  hides('docs/a.md', `| ID | method | ${P} | policy |\n|---|---|---|---|\n| app | form | @ | strong |\n`)
  leaves('inputs/a.md', '- When a text holds a credential, key, token, or\n  a password, hide it.\n', given); leaves('docs/a.md', '| 項目 | 値 | 項目 | 値 |\n|---|---|---|---|\n| パスワード | none | ホスト | db1.example.com |\n')
})

test('PASS above a column or before a value is a password, unless the table tells the results of tests', () => {
  for (const text of ['| 項目 | 値 |\n|---|---|\n| ID | test |\n| PASS | @ |\n', '| 項目 | 内容 |\n|---|---|\n| ID | app01 |\n| PASS | @ |\n| 疎通確認 | OK |\n', '| No | ID | PASS | 期待値 | 結果 |\n|---|---|---|---|---|\n| 1 | test01 | @ | ログインできる | OK |\n', '| ID | pass | 件数 |\n|---|---|---|\n| test01 | @ | 3 |\n', '| test | user | pass |\n|---|---|---|\n| T01 | app01 | @ |\n', '| ID | pass | error |\n|---|---|---|\n| test01 | @ | なし |\n']) { hides('docs/a.md', text); hides('inputs/a.md', text, given) }
  hides('data/a.csv', 'No,ID,PASS,結果\n1,test01,@,OK\n2,test02,@,NG\n'); hides('inputs/a.txt', 'No\tID\tPASS\t結果\n1\ttest01\t@\tOK\n2\ttest02\t@\tNG\n', given); hides('docs/a.md', '| 環境 | 項目 | 値 |\n|---|---|---|\n| 検証 | ID | app |\n| 検証 | PASS | @ |\n| 本番 | ID | web |\n| 本番 | PASS | @ |\n')
  hides('docs/a.md', '| 項目 | 値 |\n|---|---|\n| パスワード | @ |\n| NG | なし |\n'); hides('inputs/a.txt', 'ID\tapp\t共通\nPASS\t@\t共通\n', given, [MADE]); leaves('docs/a.md', '| case | pass | fail |\n|---|---|---|\n| login | chrome | safari |\n')
  leaves('docs/a.md', '| case | pass |\n|---|---|\n| login | ok |\n| logout | clean |\n'); leaves('docs/a.md', '| suite | pass | total |\n|---|---|---|\n| unit | 12045 | 12050 |\n'); leaves('docs/a.md', '| テスト | 結果 | 担当 |\n|---|---|---|\n| login | PASS | yamada |\n'); leaves('docs/a.md', '| PASS | login_test |\n| PASS | logout_test |\n')
})

test('the column that holds the value is known by its name, or because nothing else can hold it', () => {
  for (const heads of ['項目 | 現在', '項目 | 現状', '項目 | 修正後', '項目 | 現在の設定', '項目 | 登録内容', '項目 | バリュー', '項目 | 東京']) hides('docs/a.md', `| ${heads} | 備考 |\n|---|---|---|\n| ユーザー | app | 共通 |\n| パスワード | @ | 毎月変更 |\n`)
  hides('docs/a.md', '| No. | 項目 | 設定 | 備考 |\n|---|---|---|---|\n| 1 | パスワード | @ | |\n'); hides('docs/a.md', '| 項目 | 管理者 | 一般 |\n|---|---|---|\n| ID | app | web |\n| パスワード | @ | @ |\n'); hides('docs/a.md', '| 環境 | 種別 | 文字列 |\n|---|---|---|\n| 検証 | パスワード | @ |\n'); hides('docs/a.md', '| 項目 | 東京 | 担当 |\n|---|---|---|\n| パスワード | @ | 山田 |\n')
  // Without names above them the cells themselves tell, for a password. A blank cell belongs to a table, and not to a list in a program.
  hides('docs/a.md', '| 検証 | パスワード | @ |\n| 検証 | ホスト | db1 |\n'); hides('docs/a.md', '| 項目 | 東京 | 大阪 | 福岡 |\n|---|---|---|---|\n| パスワード | @ | | @ |\n'); leaves('inputs/a.py', '     "splituser",\n     "splitpasswd", "splitport", "splitquery", "splittag",\n     "splittype", "splitvalue", ]\n', given); leaves('inputs/a.py', '     "urlencode", "splitattr", "splithost", "splitnport",\n     "splitpasswd", "splitport", "splitquery", "splittag",\n     "splittype", "splituser", "splitvalue", ]),\n', given)
  leaves('docs/a.md', '| 接続情報 | 値 |\n|---|---|\n| 決済 | sunflower |\n'); hides('docs/a.md', '| パスワード | 値 |\n|---|---|\n| | @ |\n')
  // A column of remarks counts where the value stands nowhere else, or where the remark says so.
  hides('docs/a.md', '| 項目 | 値 | 備考 |\n|---|---|---|\n| パスワード | 変更済み | 旧: @ |\n'); hides('docs/a.md', '| 項目 | 値 | 備考 |\n|---|---|---|\n| パスワード | none | 旧：@ |\n'); hides('docs/a.md', '| 項目 | 状態 | 備考 |\n|---|---|---|\n| パスワード | 発行済み | @ |\n', {}, [MADE]); hides('docs/a.md', '| 項目 | 説明 |\n|---|---|\n| パスワード | @ |\n', {}, [MADE])
  leaves('docs/a.md', '| サービス | 認証方式 | ホスト |\n|---|---|---|\n| 決済 | パスワード | pay.example.com |\n'); hides('inputs/a.txt', '環境\tID\tパスワード\t備考\n検証\tapp\t@\n本番\tweb\t@\t仮\n', given); hides('docs/a.md', '| サービス | APIキー |\n|---|---|\n| 決済 | @ |\n', {}, [MADE, DIGITS])
  leaves('docs/a.md', '| パターン | 名称 | 置換後 |\n|---|---|---|\n| `AIza[0-9A-Za-z_-]{35}` | GCP API キー | `AIza***` |\n'); leaves('docs/a.md', '| 項目 | 値 |\n|---|---|\n| 秘密鍵 | ~/.ssh/id_rsa |\n| パスワード | process.env.DB_PASSWORD |\n')
})

test('a cell of a page may reach over several columns and rows, and a printed table may tell names and values', () => {
  hides('a.html', '<table><tr><th>環境</th><th>ID</th><th>パスワード</th></tr><tr><td rowspan="2">検証</td><td>app</td><td>@</td></tr><tr><td>web</td><td>@</td></tr></table>'); hides('a.html', '<table><tr><td colspan="2">検証環境</td></tr><tr><td>ID</td><td>パスワード</td></tr><tr><td>app</td><td>@</td></tr></table>'); hides('a.html', '<table><tr><td>パスワード</td><td>ID</td></tr><tr><td>@</td><td>app</td></tr></table>')
  // A table inside of a cell ends, and the outer one goes on.
  hides('a.html', '<table><tr><th>ID</th><th>パスワード</th></tr><tr><td>app</td><td>@</td></tr><tr><td><table><tr><td>x</td><td>y</td></tr></table></td></tr><tr><td>web</td><td>@</td></tr></table>')
  for (const [names, line] of [['Variable_name Value', '------------- ----------'], ['name          setting', '------------- ----------']]) hides('inputs/a.txt', `${names}\n${line}\nhost          db1\n${P}      @\n`, given)
  hides('inputs/a.txt', `Key         Value\n---         -----\n${P}    @\n`, given)
})

test('a note in a cell, in front of the value or behind it, does not hide the value from the rules', () => {
  // A weak password, a short number, and one with a bracket in it
  hides('docs/a.md', '| ID | パスワード |\n|---|---|\n| app | @ |\n', {}, ['sun(fl)ower']); for (const value of [P + '1', '4821', 'Zk4m(Q8t']) for (const text of ['| ID | パスワード |\n|---|---|\n| app | @ |\n', '| 項目 | 値 |\n|---|---|\n| パスワード | @ |\n']) hides('docs/a.md', text, {}, [value])
  hides('inputs/a.csv', `id,name,${P}\n1,app,@\n`, given, ['4821']); leaves('docs/a.md', `| 項目 | 列 |\n|---|---|\n| パスワード | login_${P} |\n`)
  for (const cell of ['@ [1]', '@\\*', '仮 @(admin)', '※@\\*', 'PW：@ [1]']) hides('docs/a.md', `| 環境 | パスワード |\n|---|---|\n| 検証 | ${cell} |\n`, {}, [MADE, WORD, PHRASE])
  for (const text of ['| 環境 | パスワード |\n|---|---|\n| 検証 | @ |\n', '| 項目 | 値 |\n|---|---|\n| パスワード | @ |\n']) hides('docs/a.md', text, {}, [`${MADE}-${P}`, `P${P.slice(1)}-1234`, `db_${P}_2026`])
  for (const note of ['　権限は管理者', '　権限：管理者', '共有中', 'で固定', '画面から変更可', '必須', '不要になった', '管理画面', '参照用', '利用停止', 'のはず', 'と同じ', 'を入力', 'かもしれません', '毎月変更', '使用中', '期限切れ', '廃止', '山田', '後で変更', '管理者用', '全環境共通', 'ログイン後に変更']) { hides('docs/a.md', `| 環境 | パスワード |\n|---|---|\n| 検証 | @ ${note} |\n`); hides('docs/a.md', `| 項目 | 値 |\n|---|---|\n| パスワード | @ ${note} |\n`, {}, [MADE, WORD]) }
  for (const told of ['Keycloak で管理', 'Vault を参照', 'LastPass 共有', 'Cognito 連携', 'Keychain に保存', 'Argon ハッシュ']) leaves('docs/a.md', `| 環境 | パスワード |\n|---|---|\n| 検証 | ${told} |\n`)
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

test('a heading is one, however unusual the names beside the password are', () => {
  const tables = [['id,nickname,password,birthday', '1,taro,@,1990-01-01', '2,hana,@,1992-05-10'], ['user,plan,password,expires', 'app01,gold,@,2027-03-31', 'app02,free,@,2027-03-31'], ['host,protocol,password,timeout', 'sftp01,sftp,@,30', 'sftp02,sftp,@,30'], ['ID,フリガナ,パスワード,性別', '1,ヤマダ,@,男', '2,スズキ,@,女'], ['id,gender,password,birthday,email,point', '1,M,@,1990-01-01,taro,120', '2,F,@,1991-01-01,hana,30']]
  const write = {
    'data/a.csv': rows => rows.map(row => row.join(',')), 'data/b.csv': rows => rows.map(row => row.map(cell => `"${cell}"`).join(',')), 'data/a.tsv': rows => rows.map(row => row.join('\t')), 'inputs/a.txt': rows => rows.map(row => row.join('\t')), 'inputs/b.txt': rows => rows.map(row => row.join(',')), 'inputs/c.txt': rows => rows.map(row => `|${row.join('|')}|`), 'inputs/d.txt': rows => rows.map(row => row.join(';')), 'inputs/e.txt': rows => rows.map(row => row.join('|')), 'inputs/f.txt': rows => rows.map(row => row.map(cell => cell.padEnd(14)).join('  ').trimEnd()),
    'docs/a.md': rows => ['```', ...rows.map(row => row.join(',')), '```'], 'docs/a.html': rows => ['<table>', ...rows.map(row => `<tr>${row.map(cell => `<td>${cell}</td>`).join('')}</tr>`), '</table>']
  }
  for (const table of tables) for (const [path, lines] of Object.entries(write)) hides(path, lines(table.map(row => row.split(','))).join('\n') + '\n', path.startsWith('inputs/') ? given : {})
  // The password may stand first, as in the output of a command. A list of fields looks the same, and holds no value.
  for (const text of ['|パスワード|対象|更新者|\n|@|検証環境|山田|\n', `|${P}|note|count|\n|@|shared|12|\n`, 'PASSWORD       PLAN    EXPIRES\n@   gold    2027-03-31\n', 'パスワード     対象\n@   検証環境\n']) hides('inputs/a.txt', text, given)
  hides('inputs/a.txt', '$ kubeadm token list\nTOKEN          TTL   EXPIRES\n@   23h   2026-12-26T10:00:00Z\n', given, [MADE, SIGNS]); hides('inputs/a.txt', 'アクセストークン,No.\n@,1\n', given, [MADE]); hides('inputs/a.txt', 'パスワード※   No.   更新日\n-------------- ----- ------------\n@      2     2026-12-01\n', given, [MADE, WORD])
  leaves('inputs/a.txt', `|${P}|x|\n|sunflower words|y|\n`, given); leaves('inputs/a.txt', `|${P}|パスワード|\n|email|メール|\n`, given); leaves('inputs/a.txt', 'd_.*\t\tPOSIX, dirent.h\npw_.*\t\tPOSIX, pwd.h\nsa_.*\t\tPOSIX, signal.h', given)
  leaves('inputs/a.txt', 'データ\t保存先\t期間\t備考\nセッション\tRedis\t30 分\tsession: で始まるキー\nパスワード再設定のトークン\tMySQL\t24 時間\tpassword_resets\nCookie\tブラウザー\t1 年\tremember_me\n', given)
  // The first user may have none, and a second table may follow below a title.
  hides('inputs/a.txt', '|ID|会員|パスワード|初回|\n|app|x||y|\n|web|x|@|y|\n', given); hides('inputs/a.txt', `| ID | app01 | ${P} | @ |\n| ID | web01 | ${P} | @ |\n`, given); assert.ok(!mask(`| ${P} | ${WORD} |\n| staging | db1 |\n`, { path: 'inputs/a.txt', people: true }).includes(WORD))
  // A generated word may end like the name of a column by chance, and a sign such as "※" is one column wide or two.
  hides('inputs/a.txt', `plan   ${P}   amount\n1   @   x\n`, given, [['tk7jY8', 'fsdb'].join('')]); hides('inputs/a.txt', '|秘密鍵|更新者|性別|\n|@|OK|app01|\n', given, [['52jb2ZB', 'yqaiD'].join('')]); for (const line of ['-------------- -----', '------------- -----']) hides('inputs/a.txt', `パスワード※   No.\n${line}\n@   2\n`, given, [MADE])
  hides('data/a.csv', 'サーバー一覧,,,\nサーバー名,IP,OS,備考\nweb01,192.168.10.11,AlmaLinux 9,\n,,,\nアカウント一覧,,,\n対象,ID,パスワード,フリガナ\nweb01,root,@,\n')
})

test('a row of dashes is no line, and a cell may go on in the next line', () => {
  const rows = (...own) => own.map(row => row + '\n').join('')
  for (const names of ['|環境|ID|パスワード|h', '|_. 環境|_. ID|_. パスワード|', '||環境||ID||パスワード||', '|環境|ID|パスワード|']) for (const none of ['|-|-|-|', '||-|-|']) for (const [path, options] of [['inputs/ticket.txt', given], ['docs/a.md', {}]]) hides(path, rows(names, '|検証|app01|@|', none, '|本番|app02|@|'), options)
  for (const none of ['| - | - | - |', '|---|---|---|', '| | | - |']) hides('docs/a.md', rows('| 環境 | ID | パスワード |', '|---|---|---|', '| 検証 | app01 | @ |', none, '| 本番 | app02 | @ |'))
  hides('inputs/ticket.txt', rows('|氏名|パスワード（初期）|フリガナ|h', '||@||', '|山田|@|ヤマダ|'), given)
  // Excel puts such a cell into quotation marks.
  hides('inputs/a.txt', 'ID\tパスワード\t備考\napp01\t@\t"1 行目\n2 行目"\napp02\t@\t共通\n', given); hides('inputs/a.txt', '環境\tID\t"パスワード\n（初期）"\t備考\n検証\tapp01\t@\t共通\n', given); hides('data/a.tsv', 'ID\t備考\tパスワード\napp01\t"1 行目\n2 行目"\t@\napp02\t共通\t@\n')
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

// Each of these was found by breaking one condition of the rules, which no other test noticed.
test('every condition of the rules has a form that needs it', () => {
  hides('inputs/t.txt', '|環境|ID|ログインpass|h\n|検証|app|@|\n', given, [PHRASE])
  hides('a.log', 'Authorization: Bearer @', given, [DIGITS])
  leaves('a.txt', 'PASS: 4821')
  hides('inputs/mail.eml', '<ul><li><strong>パスワード:</strong> @</li></ul>', given, [DIGITS])
  hides('docs/a.md', '<p>The password is <code>@</code>.</p>', {}, [SIGNS])
  hides('docs/a.md', '<ul><li><strong>パスワード:</strong> @</li></ul>', {}, [WORD])
  hides('docs/a.md', '説明\n\n```md\npassword: @\n```\n', {}, [CAPS])
  hides('a.html', '<table>\n<tr><th>環境</th><th>ID</th><th>パス</th></tr>\n<tr><td>検証</td><td>app</td><td>@</td></tr>\n</table>\n', {}, [CAPS])
  hides('inputs/a.csv', '環境,パスワード（用途：検証）\n検証,@\n', given, [DIGITS])
  leaves('docs/a.md', '| role | reset password | create user |\n|---|---|---|\n| admin | allowed | allowed |\n| staff | denied | denied |\n')
  hides('inputs/a.md', '| 環境 | URL | ID PW |\n|---|---|---|\n| 検証 | https://stg.example.com/ | app01／@ |\n', given, [SIGNS])
  hides('inputs/a.csv', 'ID,PASS\napp,@\n', given, [DIGITS])
  hides('docs/a.md', '| 項目 | 値 |\n|---|---|\n| ID | app |\n| パスワード | @ : 初期 |\n', {}, [DIGITS])
  hides('inputs/a.md', '| 項目 | 値 |\n|---|---|\n| ID | app |\n| パスワード | @ ? |\n', given, [CAPS])
  hides('docs/a.md', '| 項目 | 値 |\n|---|---|\n| ID | app |\n| パスワード | （@） |\n', {}, [DIGITS])
  hides('inputs/a.md', '| 環境 | URL | PW/ID |\n|---|---|---|\n| 検証 | https://stg.example.com/ | ID: app01<br>PW: @ |\n', given, [MADE])
  hides('inputs/a.csv', '項目,東京,大阪\nホスト,db1,db2\nパスワード,@,@\n', given, [DIGITS])
  leaves('docs/a.md', '| 画面 | パスワード | 会員番号 |\n|---|---|---|\n| 物理名 | login_pw | member_no |\n| 論理名 | パスワード | 会員番号 |\n')
  leaves('docs/a.md', '| plan | token | price |\n|---|---|---|\n| free | 100000 | 0 |\n| pro | 5000000 | 20 |\n')
  hides('inputs/a.md', '| 環境 | URL | 認証情報 |\n|---|---|---|\n| 検証 | https://stg.example.com/ | app01:@ |\n', given, [WORD])
  hides('inputs/a.md', '| 環境 | URL | ID/PW |\n|---|---|---|\n| 検証 | https://stg.example.com/ | app01、@ |\n', given, [CAPS])
  hides('inputs/a.md', '| 環境 | URL | ID/PW/権限 |\n|---|---|---|\n| 検証 | https://stg.example.com/ | app01 @ |\n', given, [DIGITS])
  hides('inputs/a.md', '| 環境 | URL | URL/ID/PW |\n|---|---|---|\n| 検証 | https://stg.example.com/ | app01 @ |\n', given, [DIGITS])
  hides('docs/env.md', '| 環境 | ログイン情報 |\n|---|---|\n| 検証 | app01 / @ |\n', {}, [MIXED])
  hides('docs/a.md', '| 項目 | 値 |\n|---|---|\n| ID | app |\n| ＊パスワード | @ |\n', {}, [CAPS])
  hides('docs/a.md', '| 項目 | 値 |\n|---|---|\n| ID | app |\n| Pass | @ |\n', {}, [DIGITS])
  hides('docs/a.md', '| 項目 | 値 |\n|---|---|\n| ID | app |\n| パスワード | @。 |\n', {}, [DIGITS])
  hides('docs/a.md', '| 環境 | ID | パスワード |\n|---|---|---|\n| 検証 | app | x9 |\n\n| 本番 | app | @ |\n', {}, [DIGITS])
  hides('inputs/t.txt', '||環境||ID||PASS(初期)||\n|検証|app|@|\n', given, [DIGITS])
  hides('data/a.csv', '出力日時: 2026-12-25 10:00\n件数: 2\nid,name,password\n1,app,@\n', {}, [DIGITS])
  hides('data/a.csv', 'password\n@\n@\n', {}, [DIGITS])
  hides('data/a.csv', '1,id,password\n2,app,@\n', {}, [DIGITS])
  hides('inputs/a.log', 'id,2026-12-01,password\n1,5,@\n', given, [DIGITS])
  hides('data/a.csv', 'ID,https://example.com/,パスワード\n1,x,@\n', {}, [DIGITS])
  hides('inputs/a.txt', '出力日時,2026-12-25 10:00\nid,name,password\n1,app,@\n', given, [DIGITS])
  hides('inputs/a.txt', '項目,設定値\nホスト,db1\nパスワード,@\n', given, [WORD])
  hides('data/a.csv', 'id,name\n1,app\n\nid,password\n1,@\n', {}, [DIGITS])
  hides('docs/a.md', 'username `demo`, password `@`', {}, [DIGITS])
  hides('inputs/a.txt', 'id,name,password,note\n1,app,@\n', given, [SIGNS])
  hides('inputs/a.txt', '項目,東京,大阪\nホスト,db1,db2\nパスワード,@,@\n', given, [DIGITS])
  hides('docs/a.md', '```\nID   PW\napp  @\n\n```\n', {}, [SIGNS])
  hides('inputs/a.txt', '*** 1. row ***\nid: 1\nPASS: @\n', given, [WORD])
  hides('inputs/a.md', '<table>\n<tr><th>パスワード</th><td>@<br>@</td></tr>\n</table>', given, [DIGITS])
  hides('docs/a.md', '<table>\n<tr><th>PWD</th><td>@</td></tr>\n</table>', {}, [WORD])
  hides('docs/a.html', '<table>\n<tr><th>パスワード</th><td>@（初回変更）</td></tr>\n</table>', {}, [DIGITS])
  // Pairs of names and values, and a first row that looks like them
  hides('inputs/a.txt', '| 担当 | 山田 | PW | @ |\n| 部署 | 営業 | 内線 | 1234 |\n', given); hides('inputs/a.txt', '| ID | 会員 | パスワード | 初回 |\n| app | x | @ | y |\n', given); for (const text of ['| ID | app | PW | @ |\n| URL | x | | |\n', '| URL | x | | |\n| ID | app | PW | @ |\n']) hides('inputs/a.txt', text, given)
  // The first column names the secret, and another one holds it.
  for (const name of ['パスワードの値', 'PW値', `${P} value`, 'パスワードの初期値', 'パスワード文字列']) hides('docs/a.md', `| 環境 | ${name} |\n|---|---|\n| 検証 | @ |\n`); hides('docs/a.md', '| パスワード | 設定 |\n|---|---|\n| @ | 本番 |\n'); hides('docs/a.md', '| 接続情報 | 値 | パスワード |\n|---|---|---|\n| ホスト | db1 | @ |\n'); hides('docs/a.md', '| パスワード | 値 | 用途 |\n|---|---|---|\n| 決済 | @ | batch |\n'); hides('docs/a.md', '| 項目 | 現在 | 前回 |\n|---|---|---|\n| パスワード | @ | 旧: @ |\n')
  // One column alone, usual names without a line below them, a grid, and a title of the whole table
  hides('docs/a.md', '| DB_PASSWORD=@ |\n| x |\n', {}, [MADE]); hides('docs/a.md', '| パスワード: @ |\n'); hides('docs/a.md', '| パスワード: @ |\n| x |\n'); hides('inputs/a.txt', '| ID | PASS |\n| app | @ |\n', given); hides('inputs/a.txt', '| ID | 担当 | PASS |\n| app |\n| web | x | @ |\n', given)
  for (const text of ['| 項目 | 値 | 備考 |\n| パスワード | @ | 毎月変更 |\n', '| 項目 | 環境 | 値 |\n| パスワード | staging | @ |\n', '| x | 1 | y |\n| 項目 | 値 | 備考 |\n| パスワード | @ | 毎月変更 |\n']) { hides('inputs/a.txt', text, given); hides('docs/a.md', text) }
  hides('inputs/a.txt', '+-----+-----+\n| ID | パスワード |\n+-----+-----+\n| app | @ |\n+-----+-----+\n| web | @ |\n+-----+-----+\n', given); hides('docs/a.md', '| 接続先一覧 |\n|---|---|---|\n| 店 | パスワード | 初回 |\n| 東京 | @ | x |\n'); hides('docs/a.md', '| 接続先一覧 | 2026 |\n|---|---|---|\n| 店 | パスワード | 初回 |\n| 東京 | @ | x |\n'); leaves('docs/a.md', '| ID | パスワード |\n|---|---|\n')
  // Lists: a first pair, a name with a note, rows behind tabs, and rows of another width
  hides('a.csv', `${P},@\nfoo,bar\n`, {}, [MADE, DIGITS]); hides('inputs/a.txt', `${P},folder\n@,web\n`, given, ['open_sesame']); hides('inputs/a.txt', `id\tname\n1\tapp\n\nid\t${P} [new]\n1\t@\n`, given); hides('inputs/a.txt', `${P}\tid\n@\tapp\nsunflower\n`, given)
  leaves('inputs/a.txt', `x\nf(id), ${P}, name\nq, sunflower, z\n`, given); leaves('inputs/a.txt', `x,y,z\n${P},sunflower\nport,1,y\n`, given); leaves('inputs/a.txt', `apple,tree\n${P},sunflower\ncherry,tree\n`, given); leaves('inputs/a.txt', `host,db1\n${P},email\n`, given); hides('inputs/a.txt', `host\n${P},@\nport,x\n`, given, [WORD, DIGITS])
  { const made = ['8f3a91c2', '7b4d4e8a'].join(''); leaves('inputs/a.txt', `x y\nbuild,token-${made}\nz\n`, given); leaves('inputs/a.txt', `id,kind,build\nlogin,FAIL,x\ncart,PASS,${made}\n`, given); leaves('inputs/a.txt', `ID   PW   NOTE\nbuild-${made}   x\n`, given) }
  // Two parts in one cell, whatever stands between them. Only a comma without a blank may be a part of the value.
  for (const value of ['app01、@', 'app01, @', 'app01 / @', 'app01<br>@']) hides('inputs/a.md', `| 環境 | URL | ID PW |\n|---|---|---|\n| 検証 | https://stg.example.com/ | ${value} |\n`, given, [CAPS, MADE]); hides('inputs/a.md', '| 環境 | URL | PW/ID |\n|---|---|---|\n| 検証 | https://stg.example.com/ | @<br>@ |\n', given, [CAPS, MADE])
  hides('inputs/a.md', '| 環境 | URL | ID PW |\n|---|---|---|\n| 検証 | https://stg.example.com/ | @ |\n', given, ['Zk4m,Q8t'])
  // Columns that say something else beside the name and the value
  hides('docs/a.md', '| Name | Required | Default | Description |\n|---|---|---|---|\n| ユーザー | yes | app |  |\n| パスワード | yes | @ |  |\n', {}, [MIXED, WORD]); hides('docs/a.md', '| 分類 | 項目 | 値 |\n|---|---|---|\n| DB | ユーザー | app |\n| DB | パスワード | @ |\n'); hides('inputs/a.md', '| 項目 | 1 | 2 |\n|---|---|---|\n| ID | app | app |\n| パスワード | @ | @ |\n', given)
  leaves('inputs/a.md', '| 条件 | 判定 |\n|---|---|\n| a ≦ b | `pass`（results[] に書く） |\n| a > b | `fail`（results[] に書く） |\n', given)
  // The two names of a column, and the cells below it
  hides('docs/a.md', '| 環境 | 管理画面（ID/PW） |\n|---|---|\n| 検証 | app01 / @ |\n'); hides('docs/a.md', '| 環境 | ログイン情報 |\n|---|---|\n| 検証 | @ |\n', {}, [MADE]); leaves('docs/a.md', '| 環境 | ログイン情報 |\n|---|---|\n| 検証 | wiki / see the page |\n'); leaves('docs/a.md', '| 環境 | ID/PW |\n|---|---|\n| 検証 | https://example.com/wiki |\n'); leaves('docs/a.md', '| `.htpasswd` / `*.htpasswd` | Apache 認証ファイル |\n| `.env` | x |\n')
  hides('docs/a.md', '| 環境 | パスワード |\n|---|---|\n| 検証 | @ 2026/12/01 変更 |\n'); hides('docs/a.md', '| 環境 | パスワード |\n|---|---|\n| 検証 | @（admin） |\n'); leaves('docs/a.md', '| password | userPassword (camel case) |\n'); assert.ok(!mask('| 環境 | パスワード |\n|---|---|\n| 検証 | ' + MADE + ': valid until May |\n', { path: 'docs/a.md' }).includes(MADE))
  leaves('a.csv', 'id,link,' + P + '\n1,https://example.com/' + 'a1/'.repeat(120) + ',none\n'); assert.ok(!mask(P + ',name,note\n' + WORD + ',bob,a, b\n', { path: 'a.csv' }).includes(WORD)); assert.ok(!mask('id,' + P + ',note\n1,none,y,' + MADE + '\n', { path: 'a.csv' }).includes(MADE))
  // What names the columns, and what does not
  hides('inputs/a.txt', 'id,date,' + P + '\n1,2026-12-01,@\n', given); hides('a.csv', 'pk,' + P + '\n1,@\n'); hides('a.csv', P + ',folder,x\n@,web,1\n', {}, ['open_sesame']); hides('inputs/a.txt', 'id,name,' + P + '\n1,app,none\n\nid,name,' + P + '\n2,web,@\n', given); hides('docs/a.md', 'env | ' + P + '\n--- | ---\n| stg | @ |\n')
  leaves('docs/a.md', '| 画面 | 項目 | 更新日 |\n|---|---|---|\n| | パスワード | 2026-12-01 |\n| 会員 | mail | open |\n'); leaves('docs/a.md', '| 項目 | 更新日 | 更新者 |\n|---|---|---|\n| パスワード | 2026-12-01 | admin |\n'); leaves('docs/a.md', '| 項目 | 担当者 |\n|---|---|\n| パスワード | admin |\n'); leaves('docs/a.md', '| password | varchar(255) | not null |\n| locked_at | timestamp | x |\n'); leaves('docs/a.md', '| 画面 | 項目 | 状態 | 頻度 |\n|---|---|---|---|\n| ログイン | password | rotate | weekly |\n'); leaves('docs/a.md', '| 項目 | 画面 A | 画面 B |\n|---|---|---|\n| password | required | shown |\n')
  leaves('a.html', '<table><tr><td>ID</td><td>app</td></tr><tr><td>項目</td><td>' + P + '</td></tr><tr><td>a</td><td>sunflower</td></tr></table>'); hides('inputs/a.txt', 'NAME   PASSWORD   ROLE\nbob    @   user\neve               admin\n', given, [MADE])
  // Generated words in the other columns, in a table of its own, behind a blank line and beside a result stay readable.
  const other = ['8f3a91c2', '7b4d4e8a'].join(''); leaves('docs/a.md', '|環境|ID|パスワード|h\n|検証|' + other + '|none|\n'); leaves('docs/a.md', '| ID | パスワード |\n|---|---|\n| app | none |\n\n| ' + other + ' | x | y |\n'); leaves('inputs/a.txt', 'id,name,' + P + '\n1,app,none\n\n' + other + ',web,none\n', given); leaves('inputs/a.txt', 'id,name,role\n1,' + other + ',admin,x\n', given)
  leaves('docs/a.md', '| 判定 | 版 |\n|---|---|\n| FAIL | x |\n| PASS | build-7c9f1ab2 |\n'); leaves('docs/a.md', '| 結果 | 数 |\n|---|---|\n| PASS | 1204 |\n| FAIL | 3 |\n'); leaves('docs/a.md', '| REJECT | open |\n| PASS | merged |\n')
  leaves('inputs/a.md', '- 結果は 2 つに分ける（fail = case-12、pass = case-11〔時間内〕）\n', given); assert.equal(mask('call me (090-1234-5678) today', { path: 'inputs/a.txt', people: true }), 'call me (****) today')
  for (const text of ['<li><b>Password</b>: @</li>', '<b>PW</b>：@']) hides('inputs/a.txt', text, given, [WORD])
  hides('inputs/a.txt', 'パスワード1　@\n', given, [WORD]); hides('docs/a.md', '秘密鍵 を @ に再設定\n', {}, [SIGNS]); hides('docs/a.md', '秘密鍵 を @ で上書き\n', {}, [MADE]); leaves('docs/a.md', '| ' + P + ' | email |\n|---|---|\n| x | y |\n'); leaves('inputs/x.html', 'a message, pass a strbuf that is explicitly ignored:</p>\n', given); leaves('inputs/x.sh', "NAMES='TOKEN|KEY|SECRET|PASSWORD|PASSWD|API'\n", given); leaves('inputs/a.csv', 'ID,' + other + ',パスワード\n', given)
  for (const [cell, shown] of [['{color:red}' + MADE + '{color}', '****'], ['*' + SIGNS + '*', '*****']]) assert.equal(mask('| 項目 | 値 |\n|---|---|\n| パスワード | ' + cell + ' |\n', { path: 'docs/a.md' }), '| 項目 | 値 |\n|---|---|\n| パスワード | ' + shown + ' |\n')
  // A cell of three lines, in a file of its own kind and in a text
  for (const [path, options] of [['a.csv', {}], ['inputs/a.txt', given]]) hides(path, 'id,note,' + P + '\n1,"one\ntwo\nthree",@\n2,x,@\n', options)
  hides('docs/a.md', 'パスワードが@のままです。\n')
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

test('what stands in quotation marks ends with them, and a note of the investigation hides as much', () => {
  for (const name of ['ID/PW', 'ID/管理者PW', 'ID / パスワード', '管理者ID/管理者PW', `user/${P}`]) { hides('docs/a.md', `${name}: \`app\` / \`@\`\n`); hides('docs/a.md', `- ${name}: "app"、"@"\n`, {}, [MADE, WORD]) }
  hides('docs/a.md', `{'user': 'app', '${P}': '@'}\n`); hides('inputs/db.go', `cfg := Config{User: "app", Password: "@"}\n`, given); hides('docs/a.md', `${P}: "ab\\"cd@"\n`.replace('ab\\"cd', ''), {}, [MADE, WORD])
  const note = { notes: true }; hides(undefined, '初期PW＝@', note, [MADE]); hides(undefined, '管理者PW: @', note, [MADE, CAPS]); hides(undefined, '初期PW：@ です。', note, [MADE]); hides(undefined, 'PASS: @', note, [MADE]); hides(undefined, 'ID/PW: `app` / `@`', note); leaves(undefined, 'PASS: 542 tests', note)
  hides('inputs/a.txt', `【${P}】: @\n`, given); hides('inputs/a.txt', '接続先です。\nPW: @ から変更\n', given)
  hides('docs/a.md', `- ${P}: "@"\n`, {}, ['Qx7m;K2=vR9t']); hides('docs/a.md', `${P}: @ (old); user=app\n`, {}, [MADE]); hides('docs/a.md', `${P}: @;user=app\n`, {}, [MADE]); hides('docs/a.md', `**${P}: "@"**\n`, {}, [MADE, WORD]); hides('inputs/a.txt', '<b>DB_PASSWORD</b>: "@"\n', given)
})

test('the next name behind a blank, other verbs, and a line around the value do not keep it in sight', () => {
  for (const next of ['権限：管理者', '利用者：山田', '発行日：2026/12/01', '画面：管理画面', '保管場所：金庫', '方式：SFTP']) for (const gap of ['　', ' ']) for (const [path, options] of [['docs/a.md', {}], ['inputs/a.txt', given]]) hides(path, `検証環境です。\n\nパスワード：@${gap}${next}\n`, options)
  for (const text of ['DB_PASSWORDの値は @ です。', 'パスワードの値を @ に変更しました。', '〔パスワード〕@', '【パスワード：】@', 'パスワード … @', 'パスワードは @ に変えました。', 'DB_PASSWORD には「@」を入れる。', 'パスワード @ を入力してログインします。', 'パスワード変更：@ → @', 'パスワード: @ → @', 'ID\napp01\nパスワード\n@', '[ID]\napp01\n[PW]\n@', 'ログイン情報：app01 / @', 'Basic認証（app01 / @）', '`admin` / `@` でログインする。', 'admin / @ でログインできます。', 'SSID：guest-wifi\nKEY：@', 'ID/PW：app01 / @', 'ID・パスワード：app01／@', 'ユーザー/パスワード: app01/@']) for (const [path, options] of [['docs/a.md', {}], ['inputs/a.txt', given]]) hides(path, `接続先です。\n\n${text}\n\n`, options, [MADE, WORD])
  for (const line of ['---', '━━━━━━', '＝＝＝＝', '－－－']) hides('inputs/mail.txt', `パスワードは以下になります。\n${line}\n@\n${line}\n`, given)
  // Only when a second word follows is the first one the name of the user.
  for (const text of [`ID/PW: @, see the wiki`, `user/${P}: @ (temporary)`, 'ID/PW：@ / 変更済み']) hides('inputs/a.txt', text + '\n', given, [MADE, WORD])
  leaves('inputs/a.txt', '"Password:" may also be left out\n', given); leaves('inputs/a.txt', '認証：user / admin\n', given); leaves('docs/a.md', 'ID\n利用者の番号です。\nパスワード\nsunflower\n'); hides('docs/a.md', 'パスワードは @ → @\n', {}, [MADE])
})

test('marks around the name, and around the value, change nothing', () => {
  const around = [text => text, text => `\`${text}\``, text => `**${text}**`, text => `「${text}」`, text => `【${text}】`], within = [' @ ', '`@`', ' `@` ', '「@」', '『@』', ' **@** ']
  const sentences = [(name, value) => `${name}は${value}です。`, (name, value) => `${name}を${value}に変更する。`, (name, value) => `${name}が${value}に変わりました。`, (name, value) => `${name}に${value}を設定する。`, (name, value) => `${name}：${value}`]
  // The stars around a value may be a part of it, so they may go with it.
  const starless = text => text.replace(/\*+/g, '')
  for (const name of ['パスワード', 'PW', P, 'DB_PASSWORD', '初期パスワード']) for (const mark of around) for (const value of within) for (const write of sentences) for (const [path, options] of [['docs/a.md', {}], ['inputs/a.txt', given]]) for (const word of [MADE, WORD, DIGITS]) { const text = write(mark(name), value).trim() + '\n'; assert.equal(starless(mask(text.replace('@', word), { path, ...options })), starless(text.replace('@', '')), `${path}: ${text} (${word})`) }
})

test('the name of a password may be written in many ways, with other signs before its value', () => {
  for (const text of ['【PW】@', '【PW】 @', '【PW】：@', '【パスワード】@', '【初期パスワード】@', '【ID】app01\n【PW】@', '【ID】app01 【PW】@', '[PW] @', '[パスワード] @', '＜パスワード＞@', '≪パスワード≫@', 'P/W：@', 'P/W: @', 'Ｐａｓｓｗｏｒｄ：@', 'ﾊﾟｽﾜｰﾄﾞ：@', 'パスワ－ド：@', 'パスワード；@', 'パスワード…@', 'パスワード……@', 'パスワード・・・@', 'PW…@', 'パスワード → @', '・パスワード ⇒ @']) for (const [path, options] of [['docs/a.md', {}], ['inputs/a.txt', given]]) hides(path, `接続先です。\n\n${text}\n`, options, [MADE, WORD])
  hides('docs/a.md', '```\n【PW】@\n```\n', {}, [MADE, WORD]); hides('docs/a.md', 'host:db1,password:@\n', {}, [MADE, WORD]); hides('inputs/a.patch', '+  password: @\n+  user: app\n', given, [MADE, WORD]); hides('inputs/Login.test.js', "await page.getByLabel('パスワード').fill('@')", given, [DIGITS]); hides('docs/a.md', `The ${P} is as follows: "@"\n`, {}, ['4821']); hides('inputs/a.md', 'User(id=1, name=app, password=@, role=admin)\n', given, [SIGNS]);
  leaves('docs/a.md', '- [password] refactor\n- [token] refresh\n'); leaves('docs/a.md', '# 秘密鍵 → trigger\n'); leaves('docs/a.md', '[password](https://example.com/rules)\n'); leaves('inputs/a.txt', 'トークン → refreshToken()\n', given)
})

test('a password that changes is hidden before and after, and so is one in brackets', () => {
  for (const text of ['パスワードを @ から @ に変更しました。', '`DB_PASSWORD` を `@` から `@` に変更', 'パスワードはopensesameにしてあります。'.replace(WORD, '@'), 'パスワード欄に @ と入力する', '`DB_PASSWORD` には `@` を設定する。', 'ID、パスワードともに @ です。', '環境変数 DB_PASSWORD（値: @）', '初期パスワード（@）でログインしてください。']) for (const [path, options] of [['docs/a.md', {}], ['inputs/a.txt', given]]) hides(path, text + '\n', options, [MADE, WORD])
  for (const text of ['パスワード変更: @ → @', `${P} changed from @ to @`, `The ${P} was reset from @ to @.`]) for (const [path, options] of [['docs/a.md', {}], ['inputs/a.log', given]]) hides(path, text + '\n', options, [MADE])
  hides('inputs/a.log', 'ログイン失敗 ユーザID[app] パスワード[@]\n', given, [WORD, DIGITS]); leaves('docs/a.md', '`password` を `user_password` から `app_password` に変更する。\n'); leaves('docs/a.md', 'パスワードを平文から bcrypt に変更しました。\n')
})

test('a name and a password side by side are told apart', () => {
  for (const text of ['ID：app01／PASS：@', 'ID:app01,PW:@', 'ID=app01, PASS=@', 'user:app01 pass:@', 'ID：app01，PW：@']) for (const [path, options] of [['docs/a.md', {}], ['inputs/a.txt', given]]) hides(path, text + '\n', options, [MADE, WORD])
  hides('docs/a.md', 'PW:@ ID:app01\n'); hides('docs/a.md', 'Basic認証のIDとパスワードは app と @ です。\n', {}, [MADE, WORD])
  // Whichever of the two it is: at least the password is hidden.
  for (const text of ['ID/PWは app01/@ です', 'ID/管理者PW: `app` / `@`', 'IDとパスワード：app01、@', 'ID/パスワード: app01 @', 'ID&PW：app01 @', 'ID、PW：app01、@', 'ログイン（`admin`/`@`）', 'Basic認証（app/@）', '管理者アカウント `admin` / `@` でログインします。']) for (const [path, options] of [['docs/a.md', {}], ['inputs/a.txt', given]]) assert.ok(!mask(text.replace('@', MADE) + '\n', { path, ...options }).includes(MADE), text)
  hides('inputs/a.txt', 'ID app01\nPW @\n', given, [MADE, WORD]); hides('docs/a.md', '■ID app01\n■PW @\n', {}, [MADE, WORD]); leaves('inputs/a.md', '- user name\n- password policy\n', given); leaves('inputs/a.py', 'def login(self, user=None, password=None, usenetrc=True):\n', given); leaves('inputs/a.py', '    username=username,\n    password=password,\n    num_pools=self._pool_connections,\n', given)
  leaves('docs/a.md', '実ユーザー名/パスワードを直書きした**ハードコード**・auth と mock を分ける\n'); leaves('inputs/a.html', '<pre>login &lt;username&gt;\npassword &lt;password&gt;</pre>\n', given)
})

test('a note behind "：" is no part of the value, whatever it says', () => {
  for (const note of ['を使用', 'など', 'で', 'のようです', 'らしいです', 'かもしれません', 'と同じ', 'のまま', 'のはず', ' 毎月変更', ' 使用中', '（12/1 から）']) for (const [path, options] of [['docs/a.md', {}], ['inputs/a.txt', given]]) hides(path, `接続先です。\nパスワード：@${note}\n`, options, [MADE, WORD])
})

test('what a command prints or takes tells the password by its place', () => {
  for (const text of [`{\n  "Parameter": {\n    "Name": "/shop/db/main",\n    "Type": "SecureString",\n    "Value": "@",\n    "Version": 1\n  }\n}`, 'Parameter:\n  Name: /shop/db/main\n  Type: SecureString\n  Value: @\n  Version: 1', 'PARAMETER\tarn:aws:ssm:x\ttext\t1700000000.0\t/shop/db/main\tSecureString\t@\t1', '||  Name  |  /shop/db/main  ||\n||  Type  |  SecureString   ||\n||  Value |  @ ||', '220 ready\nUSER app\n331 Password required\nPASS @\n230 Logged in']) hides('inputs/a.log', text + '\n', given, [MADE, WORD, DIGITS])
  for (const text of ['mongo -u app -p @ db1/shop', 'redis-cli -h cache1 -a @ ping', 'ldapsearch -x -D cn=admin -w @ -b dc=example', 'net user app @ /add', 'schtasks /create /tn a /tr a.bat /ru app /rp @', 'smbclient //srv/share -U app%@', 'sqlldr app/@ control=a.ctl', 'zip -P @ a.zip a.txt']) for (const [path, options] of [['docs/a.md', {}], ['inputs/a.txt', given]]) hides(path, '```\n$ ' + text + '\n```\n', options, [MADE, WORD])
  for (const text of ['exp userid=app/VALUE@ORCL file=a.dmp', 'impdp app/VALUE@ORCL directory=DP dumpfile=a.dmp', 'SQL> connect app/VALUE@db1', '[Note] A temporary password is generated for root@localhost: VALUE']) for (const value of [MADE, WORD]) assert.ok(!mask(text.replace('VALUE', value), { path: 'inputs/a.txt', people: true }).includes(value), text)
  hides('inputs/plan.txt', '      ~ password = "@" -> "@"\n', given, [WORD, MADE])
})

test('more commands that take a password by its place', () => {
  for (const text of ['net use Z: \\\\srv01\\share /user:app01 @', '7z a -p@ a.7z b', '7z x a.7z -p"@"', 'unrar x -p@ a.rar', 'rar a -hp@ a.rar b', 'lftp -u app01,@ sftp://x.example.com', 'xfreerdp /v:x /u:app01 /p:@', 'openssl enc -aes-256-cbc -k @ -in a', "echo '@' | docker login -u app01 --password-stdin r.example.com", 'echo "@" | sudo -S apt update', 'echo @ | passwd --stdin app01', "printf '%s' '@' | docker login --password-stdin", 'mysqladmin -u root password @']) for (const [path, options] of [['a.sh', {}], ['inputs/a.txt', given]]) hides(path, text + '\n', options)
  for (const [path, options] of [['a.sql', {}], ['inputs/a.txt', given]]) hides(path, "SET PASSWORD FOR 'app' = '@';\n", options)
  for (const text of ['htpasswd -b /etc/httpd/.htpasswd app01 @', 'htpasswd -nb app01 @', '    Security key           : Present\n    Key Content            : @', '    セキュリティ キー          : あり\n    主要なコンテンツ           : @']) for (const [path, options] of [['a.sh', {}], ['inputs/a.txt', given]]) hides(path, text + '\n', options)
  leaves('a.sh', 'echo "$PW" | sudo -S ls\ncat p.txt | docker login --password-stdin\necho done | tee log\n')
})

test('the name of a scheme alone, and a caption of a page, are no value', () => {
  leaves('inputs/a.md', '`auth_method: header:Authorization:Bearer` / `domains: ["example.com"]`\n', given); leaves('inputs/a.json', '{ "auth_method": "header:Authorization:Bearer" }\n', given); hides('inputs/a.log', 'Authorization: Bearer @\n', given, [MADE])
  leaves('inputs/a.html', `<p><code>npm profile set ${P}</code>: Change your ${P}.</p>\n`, given)
})

test('the tags of a page may stand around the name and around the value', () => {
  for (const text of [`<p>パスワードは <code>@</code> です。</p>`, '<p>パスワードは<b>@</b>です。</p>', '<p>パスワードは<span class="x">@</span>です。</p>', '<ul><li><strong>パスワード:</strong> @</li></ul>', '<ul><li><strong>パスワード</strong>: @</li></ul>', `<p>The ${P} is <code>@</code>.</p>`]) { hides('a.html', text, {}, [MADE, WORD]); hides('inputs/a.html', text, given, [MADE, WORD]) }
  for (const text of ['<div>パスワード</div>\n<div>@</div>\n', '<div>パスワード</div><div>@</div>']) hides('inputs/a.html', text, given, [MADE])
  for (const path of ['a.vue', 'a.jsx']) hides(path, '<p>パスワードは <code>@</code> です。</p>', {}, [MADE, WORD])
  leaves('a.html', `<ul><li>${P}</li><li>Settings</li></ul>\n<div>${P}</div><div>Login</div>`)
})

// ---- What took the place of a hidden value
const after = (recorded, now) => cover(now, heirsOf(recorded)(now, []))
test('a short label, other quotation marks and more blanks do not hide what took the place of the value', () => {
  for (const [line, now] of [['- 本番: ****', '- 本番: @ 済'], ['検証：****', '検証：@（新）'], ['合い札: ****', '合い札: @ と聞いた'], ['扉は「****」で開く', '扉は「@」で開きます'], ['扉は ****で開く', '扉は @で開きます'], ["return open('****', limit)", 'return open("@", limit)'], ["return open('****', limit)", "return open( '@', limit )"]]) assert.equal(after([line], now.replace('@', MADE)), now.replace('@', '****'), line)
  // The rest of the line is the same, so any word is the next value.
  for (const line of ['- 本番: @', '検証：@', '| 本番 | @ |', '- main: @']) assert.equal(after([line.replace('@', '****')], line.replace('@', WORD)), line.replace('@', '****'))
})

test('only a generated word is taken for the next value where the rest of the line changed, and only behind the same words', () => {
  assert.equal(after(['扉は「****」で開く'], '扉は「sunflower」で開きます'), '扉は「sunflower」で開きます'); assert.equal(after(['- 本番: ****'], 'commit: 8f3a91c27b4d4e8a'), 'commit: 8f3a91c27b4d4e8a')
  // Two recorded lines may begin with the same words.
  for (const end of ['front', 'back']) assert.equal(after(['door: **** (front)', 'door: **** (back)'], `door: ${WORD} (${end})`), `door: **** (${end})`)
})

test('names that tell nothing about their value do not hide the values of their neighbours', () => {
  const others = ['"ParameterValue": "ami-0a1b2c3d4e5f67890"', '"ParameterValue": "t3.medium"', '<param-value>ap-northeast-1</param-value>', '<td>8f3a91c27b4d4e8a</td>', '<li>8f3a91c27b4d4e8a</li>', '<dd>8f3a91c27b4d4e8a</dd>', 'value: 8f3a91c27b4d4e8a']
  for (const line of others) assert.equal(after(['"ParameterValue": "****"', '<param-value>****</param-value>', '<td>****</td>', '<li>****</li>', '<dd>****</dd>', 'value: ****'], line), line)
})

test('a note, an older value and curved quotation marks stand around the value', () => {
  const table = cell => `| ID | パスワード |\n|---|---|\n| app01 | ${cell} |\n`
  for (const cell of ['@（有効期限：2026/12/31）', '@（旧: @）', '@※期限：2026/12/31', '@ ※初回のみ']) hides('docs/a.md', table(cell)); hides('inputs/a.txt', 'ID\tパスワード\napp01\t@（変更前: @）\n', given)
  for (const line of ['PW：@※初回のみ', 'password：@→変更予定', 'DB_PASSWORD: @★重要', 'PW：@ → @', 'パスワード：@（旧: @）', 'PW：“@”']) hides('inputs/a.txt', line, given)
  hides('docs/a.md', 'パスワードは“@”です。'); leaves('docs/a.md', 'password: string → number')
})

test('a weak password looks like the name of one, and is hidden where a value has to stand', () => {
  for (const value of ['shop_pass', 'stg-pass01', 'test_password', 'SHOP2026', 'SHOP-2026', 'ABC12345']) { hides('docs/a.md', '| 環境 | ID | パスワード |\n|---|---|---|\n| 検証 | app01 | @ |\n', {}, [value]); hides('inputs/a.txt', 'ホスト\tID\tパスワード\nweb01\tdeploy\t@\n', given, [value]) }
  for (const cell of ['shop_2026（初期）', 'shopAdmin1 ※初回のみ']) { const [value] = /^\w+/.exec(cell); hides('docs/a.md', `| 項目 | 値 |\n|---|---|\n| パスワード | ${cell.replace(value, '@')} |\n`, {}, [value]) }
  leaves('docs/a.md', '| 項目 | 列 |\n|---|---|\n| パスワード | login_password |\n'); leaves('docs/a.md', '| 規格 | パスワード |\n|---|---|\n| 参照 | RFC2616 |\n')
})

test('signs of a ticket before the names, and a user before the password, tell what stands behind them', () => {
  for (const row of [['|~', '|'], ['||', '|'], ['|_. ', ' | ']]) hides('inputs/a.txt', `${row[0]}ID${row[1]}yamada${row[1]}x|\n${row[0]}パスワード${row[1]}@${row[1]}初回変更あり|\n`, given)
  hides('docs/a.md', '■ID\nadmin\n■PW\n@\n'); hides('inputs/a.txt', '1. ID\nadmin\n2. PW\n@\n', given)
  hides('docs/a.md', 'ログイン情報：yamada / @'); hides('docs/a.md', 'Basic認証：shop / @'); leaves('docs/a.md', '認証：OAuth / SAML')
  hides('inputs/a.txt', 'setx DB_PASSWORD @ /M', given); hides('src/a.js', "login({email,password:'@',remember:true})"); hides('inputs/a.txt', 'login ok user/password=@, host=db01', given)
})

test('a short name such as "Pass" is judged by the whole column below it', () => {
  const table = (names, ...rows) => [names, names.map(() => '---'), ...rows].map(row => `| ${row.join(' | ')} |`).join('\n') + '\n'
  hides('docs/a.md', table(['会議', 'ID', 'Pass'], ['定例', '912 345 678', '@']), {}, ['4821', MADE]);   // One password among them makes a password of the short number and of the plain word beside it.
  const all = (path, text, ...values) => assert.equal(mask(text, { path }), values.reduce((left, value) => left.replaceAll(value, '****'), text), text)
  for (const value of [MADE, WORD, PHRASE, 'shop2026']) for (const name of ['Pass', 'pass']) all('docs/a.md', table(['部屋', name], ['A', '4821'], ['B', value]), '4821', value)
  for (const value of [MADE, 'shop2026']) { all('docs/a.md', table(['サーバー', 'パス'], ['web01', value], ['web02', 'himawari']), value, 'himawari'); all('data/a.csv', `サーバー,パス\nweb01,${value}\nweb02,himawari\n`, value, 'himawari') }
  leaves('docs/a.md', table(['部屋', 'Pass'], ['A', '4821'], ['B', 'skipped'])); leaves('docs/a.md', table(['サーバー', 'パス'], ['web01', 'himawari'])); leaves('docs/a.md', table(['画面', 'パス'], ['会員', 'himawari'], ['注文', 'order/index2']))
  leaves('docs/a.md', table(['Suite', 'Pass'], ['unit', '4821'], ['e2e', '12'])); leaves('docs/a.md', table(['Suite', 'Pass', 'Fail'], ['checkout2', '4821', '0']))
  hides('docs/a.md', table(['サーバー', 'パス'], ['web01', '@']), {}, [MADE, 'shop2026']); hides('docs/a.md', table(['ID', 'パス'], ['web01', '@']))
  for (const path of ['members/index2', '/var/www/html5', 'C:\\inetpub\\w3', '設定 > 会員2']) leaves('docs/a.md', table(['画面', 'パス'], ['会員一覧', path]))
})

test('the column beside the secret, and the settings below it, stay in sight', () => {
  hides('inputs/a.txt', 'パスワード\tお店\n@\tshop01\n', given); hides('docs/a.md', '| パスワード | お店 |\n|---|---|\n| @ | shop01 |\n'); hides('data/a.csv', '接続情報,データ\nパスワード,@\nホスト,db01\n'); hides('inputs/a.txt', '|Password|備考|\n|@|共通|\n', given)
  hides('src/a.html', '<table><tr><th>Password</th><td>@</td><td></td></tr><tr><th>Timezone</th><td>Asia/Tokyo</td><td></td></tr></table>'); hides('inputs/a.txt', '|password|@|x|\n|timezone|Asia|y|\n', given)
  leaves('docs/a.md', '| 接続情報 | 値 |\n|---|---|\n| エンドポイント | db01.example.com:5432 |\n| タイムゾーン | Asia/Tokyo |\n| 接続文字列 | Server=db01; Database=shop |\n')
  hides('docs/a.md', '| 項目 | 東京 | 大阪 | メモ |\n|---|---|---|---|\n| パスワード | @ | @ | 共通 |\n'); hides('inputs/a.txt', '接続情報\t\t\nホスト\tdb01\t\nパスワード\t@\t\n\t\t\n利用者一覧\t\t\nID\t氏名\tパスワード\n1\t山田\t@\n', given)
  // The name of a field, and no password
  leaves('docs/a.md', '|画面|ID|項目|\n|ログイン|loginPassword|パスワード|\n|ログイン|loginMail|メール|\n')
})

test('two values behind one name, for two places or one after the other, are both hidden', () => {
  for (const line of ['PW：@／@', 'PW：@ / @', 'パスワード：@ または @', 'パスワード：@、@', 'PW(検証)：@　PW(本番)：@', 'PW：検証 @、本番 @', 'パスワード：検証環境は @、本番環境は @', 'PW：@(検証) @(本番)', 'パスワード\n検証：@\n本番：@', 'Password\n・検証環境: @\n・本番環境: @']) { hides('inputs/a.txt', line, given); hides('docs/a.md', line) }
  leaves('docs/a.md', 'パスワード：必須、API：任意'); leaves('docs/a.md', 'パスワード：検証環境は 8 文字、本番環境は 12 文字'); hides('docs/a.md', 'ID/PW：admin／@／shop')
  for (const sign of ['　', ' ', '、', '／']) hides('docs/a.md', `- パスワード：@${sign}URL：https://stg.example.com/\n`)
})

test('a mail, a page and a list of short lines tell the password in their own ways', () => {
  hides('src/a.html', '<p>パスワード&nbsp;：&nbsp;@</p>'); hides('docs/a.md', 'パスワード&nbsp;：&nbsp;@'); hides('inputs/mail.eml', 'Your temporary password is: @', given); leaves('docs/a.md', 'The password is: required')
  for (const [path, options] of [['inputs/a.txt', given], ['docs/a.md']]) for (const text of ['VPN のパスワードですが、本日「@」に変更しました。', 'ID app01 PW @ です', '■PW　@', '■パスワード　@', '■ID\nadmin\n\n■PW\n@', 'ID：\nadmin\nPassword：\n@']) hides(path, text, options)
  leaves('docs/a.md', '■パスワード reset の手順'); leaves('inputs/a.txt', 'ID card password policy', given); hides('inputs/a.txt', 'mc alias set local http://minio:9000 shop @', given)
  // 「パス」 is the path as well.
  hides('inputs/a.txt', 'ID：app01 パス：@', given, [MADE, 'shop#2026']); for (const path of ['/var/www/html5', 'members/index2', '設定 > 会員2']) leaves('docs/a.md', `パス：${path}`)
})

test('in a program each value of a list belongs to the name at the same place', () => {
  hides('src/a.py', 'user, password = "bob", "@"'); hides('src/a.py', "username, password = ('bob', '@')"); hides('src/a.go', 'id, password := "bob", "@"'); hides('src/a.php', '[$user, $password] = ["bob", "@"];')
  leaves('src/a.py', 'user, password = get("bob"), load("shop")'); leaves('src/a.py', 'name, token_type = "bob", "Bearer"')
})

test('a note in brackets changes nothing, whatever signs it holds', () => {
  for (const value of ['SunFlower', 'himawari_2026', 'shop.2026']) for (const note of [' (初期)', ' (temporary)', '（2026/12/31 まで）', '（大文字の S）', '（末尾は数字の 1）', ' （読み: ひまわり）', ' [1]']) hides('docs/a.md', `| 項目 | 値 |\n|---|---|\n| パスワード | @${note} |\n`, {}, [value])
  leaves('docs/a.md', '| 項目 | 名前 |\n|---|---|\n| パスワード | loginPassword (camel case) |\n')
})

test('what people say about a password, and the names beside it, are no value', () => {
  for (const line of ['■パスワード policy', '- パスワードは管理画面の「Settings」に設定します', 'パスワードは、管理画面の「Settings」に変更しました', 'パスワード：本番 team に確認', 'パスワード：開発チームに確認', 'パスワード\n検証：別途連絡\n本番：なし']) leaves('docs/a.md', line)
  leaves('inputs/a.txt', 'ID admin PW reset', given); leaves('docs/a.md', '|password|input|text|\n|host|db01|\n')
  // The first row names a column of a database, and no column of this list.
  for (const row of [['password', 'users.password_hash'], ['API キー', 'X-Api-Key'], ['password', 'パスワード', '文字列']]) for (const [path, sign, options] of [['inputs/a.txt', '\t', given], ['data/a.csv', ',']]) leaves(path, `${row.join(sign)}\nホスト${sign}db01${row.length > 2 ? sign : ''}\n`, options)
})

test('each condition about lists, marks and notes has a form that needs it', () => {
  const lines = (...rows) => rows.join('\n') + '\n', all = (path, text, values, options) => assert.equal(mask(text, { path, ...options }), values.reduce((left, value) => left.replaceAll(value, '****'), text), text)
  // The first row is a pair, whatever it names. Two equal cells are no names either.
  for (const first of ['ユーザー,app01,shop', '有効期限,90日,30日', 'DB名,shop,shop', 'タイムアウト,30,30']) for (const sign of [',', '\t']) hides(sign === ',' ? 'data/a.csv' : 'data/a.tsv', lines(first, 'pwd,@,@').replaceAll(',', sign))
  hides('inputs/a.txt', lines('種別,旧,新,更新日', 'DB PW,@,@,2026/12/01', 'ホスト,db01,db01,山田'), given); hides('inputs/a.txt', lines('検証環境の接続情報です。', 'OS\tAmazon Linux 2023', 'DBパスワード\t@'), given); hides('data/a.csv', lines('接続情報,value,説明', 'ポート,5432,-', 'bucket,shop-files,共通', 'Password,@,共通', 'ログインID,admin,読み取り専用'))
  hides('inputs/a.txt', lines('項目\t値', 'ホスト\tdb01', 'パスワード\t@ [1]'), given); hides('inputs/a.txt', lines('system,パスワード', '検証,4821').replace('4821', '@'), given, ['4821'])
  // Two columns of secrets in two languages, one of them empty
  hides('inputs/a.txt', lines('|Password|パスワード|機器|', '|@|@|web01|', '|@|@|web02|'), given); hides('docs/a.md', lines('|パスワード|新パスワード|備考|', '|@||共通|'))
  // Jira without names above, the end of a heading in Backlog, and a name that looks like data
  hides('inputs/a.txt', lines('||password|@|@|', '||Expires|abc|def|'), given); hides('docs/a.md', lines('|Item|現在の値|メモ|h', '|Passwd|@|必須|')); hides('inputs/a.txt', lines('|_. 2026-10 |_. PW |', '| a | @ |'), given)
  // A table whose first pair stands where the names belong
  hides('docs/a.md', lines('| パスワード | @ |', '|---|---|', '| host | db01 |'), {}, [MADE]); hides('docs/a.md', lines('| パスワード | 値 |', '|---|---|', '| 本番 | @ |'))
  // Letters without any order, and names of fields
  for (const value of ['PYGYBgMhhAR92', 'KHEffSPV59', 'YzzhZar92YYS', 'ieveAx25QS', 'PYGYBgMhhAR']) all('docs/a.md', lines(`|PW|${value}|共通|`, '|ホスト|db01|-|'), [value])
  for (const name of ['userPassword', 'btnLogin', 'txtPassword1', 'SMTPAuthPassword']) leaves('docs/a.md', lines('| 項目 | 内容 |', '|---|---|', `| パスワード | ${name} (camel case) |`))
  for (const name of ['login_password', 'loginPassword']) leaves('docs/a.md', lines('| 項目 | 物理名 |', '|---|---|', `| パスワード | ${name} |`)); hides('docs/a.md', lines('| 項目 | キー |', '|---|---|', '| パスワード | @ |'), {}, [MADE, WORD, 'himawari_2026']); hides('inputs/a.txt', lines('項目\t値', 'パスワード\t@（仮）'), given, ['sakura.mochi'])
  // What stands two lines above the name has to be the user, and a condition or a place names no password.
  leaves('docs/a.md', lines('Menu', 'Home', '', 'Password:', 'profile')); leaves('docs/a.md', lines('パスワード：必須', '検証：db01.example.com', '本番：db02.example.com')); hides('docs/a.md', 'パスワード：検証環境は @、本番環境は @ です')
  leaves('src/a.py', 'user, password = row, secretvalue'); leaves('src/a.py', '# - 環境変数 PWD（呼び出し元の bash の論理パス）: POSIX の os.getcwd() は物理パスを返す'); leaves('docs/a.md', lines('|パスワード|name|共通|', '|ホスト|db01|-|')); leaves('docs/a.md', lines('| Suite | Pass |', '|---|---|', '| unit | 4821 |', '| e2e | passed |'))
  for (const name of ['JWT_SECRET', 'DB_PASSWORD']) for (const value of ['my.secret.key', 'shop.prod.key', 'server.key']) assert.equal(mask(`${name}=${value}\n`, { path: 'app.env' }), `${name}=****\n`)
  leaves('src/a.js', "const skipped = { secret: ['cert.pem'] }"); leaves('src/a.js', 'auth.basic = { username: creds.username, password: creds.password }')
})

test('the column of places, of counts and of notes stays, and so do two words that name two things', () => {
  const table = (...rows) => rows.map((row, i) => `| ${row.join(' | ')} |` + (i ? '' : '\n' + `|${row.map(() => '---').join('|')}|`)).join('\n') + '\n', forms = [['docs/a.md', table], ['data/a.csv', (...rows) => rows.map(row => row.join(',')).join('\n') + '\n'], ['web/a.html', (...rows) => `<table>\n${rows.map((row, i) => `<tr>${row.map(cell => i ? `<td>${cell}</td>` : `<th>${cell}</th>`).join('')}</tr>`).join('\n')}\n</table>\n`]]
  for (const [path, write] of forms) {
    for (const place of ['/api/v1/orders', 'D:\\work\\app2', 'orders/detail', 'index2.html']) for (const name of ['API名', '画面ID', 'URL', 'ログインID']) leaves(path, write([name, 'メソッド', 'パス'], ['orders', 'POST', place]))
    leaves(path, write(['ID', 'Pass', 'Total'], ['checkout', '1025', '1025'])); leaves(path, write(['論理名', 'メソッド'], ['パスワード', 'POST'])); if (path === 'docs/a.md') leaves(path, write(['カラム', 'コミット'], ['password', '26eb7887']))
    // An odd word where a value would stand names no column.
    hides(path, write(['システム', 'パスワード', 'チケット'], ['勤怠', '未設定', 'SHOP-1234'], ['経費', '@', 'SHOP-1235'])); hides(path, write(['ID', 'パス', '担当'], ['app01', '@（有効期限：2026/12/31）', '佐藤']))
  }
  for (const line of ['接続情報（primary / replica）は設定ファイルにある', '認証情報（access / refresh）', 'Basic認証（nginx / Apache）', '接続情報：db01 / 3306', 'パスワード変更画面のタイトルを「Settings」に変更', 'パスワード欄の幅を「200px」に変更']) { leaves('docs/a.md', line); assert.equal(mask(line, { notes: true }), line) }
  leaves('docs/a.md', '```\nAPI_KEY=your_key_here\nTUNNEL_TOKEN=PASTE_TOKEN_HERE\n```\n')
})

test('a table without any sign for its names is read by the values below them, whatever stands behind those', () => {
  const bars = (...rows) => rows.map(row => `|${row.join('|')}|`).join('\n') + '\n', notes = ['（仮）', ' (temporary)', '（有効期限：2026/12/31）', '<br>（変更後 new-one）', ' ※初回のみ']
  for (const note of notes) for (const head of [['ID', 'パスワード', '権限', 'プラン'], ['ID', 'PWD', 'user_id', 'チケット'], ['Password', '備考'], ['**パスワード**', 'テーブル', '氏名'], ['パスワード', 'フォルダ', '初期パスワード']]) {
    const at = head.findIndex(name => /pass|pwd|パスワード/i.test(name)), row = value => head.map((_, k) => k === at ? value : k ? '共通' : 'app01'), text = bars(head, row('@' + note), row('同上'), row('@' + note))
    for (const value of [MADE, WORD, PHRASE]) { const shown = mask(text.replaceAll('@', value), { path: 'inputs/ticket.txt', people: true }); assert.ok(!shown.includes(value), shown); assert.ok(shown.includes('|' + head.join('|') + '|') && shown.includes('共通'), shown) }
  }
  // The first cells below a name are blank, and in a file of settings nothing stands above them at all.
  hides('inputs/ticket.txt', bars(['BASIC認証PW', 'シリアル', 'IP'], ['', 'JP7731', '192.0.2.10'], ['@', 'SN2039', '192.0.2.11']), given); hides('data/a.csv', 'APP_ENV,production,production\nbucket,shop-files,shop-files\ndb.password,@,@\nDB_USER,shop,shop\nssl,true,true\n')
  hides('docs/a.md', '|  |  |\n| --- | --- |\n| パスフレーズ | @ |\n| cache.ttl | 3600 |\n'); hides('inputs/a.txt', 'PW\t@\ncache.ttl\t3600\nlog_level\tinfo\n', given); hides('data/a.csv', '初期パスワード,リージョン\n@,東京\n', {}, [MADE, 'sun_flower'])
  // The marks of each row tell the name from the values.
  for (const [lead, end] of [['|~', '|'], ['|_. ', ' |']]) hides('inputs/a.txt', [['PW', '@'], ['log_level', 'info'], ['encoding', 'UTF-8']].map(([name, value]) => `${lead}${name}${end}${value}${end}`).join('\n') + '\n', given); hides('inputs/a.txt', '|~メール|パスワード|@|\n|~メール|OS|Windows Server 2022|\n', given)
})

test('a code such as TEST01 is a password where one has to stand, and nothing else is', () => {
  const codes = ['TEST01', 'ABC123', 'KEIRI01', 'SHOP-01']
  hides('inputs/t.txt', '|環境|ID|PW|h\n|検証|app|@|\n', given, codes); for (const text of ['- PW: @', '初期パスワードは @ です。', '```\nDB_PASSWORD=@\n```', '| 環境 | PW |\n|---|---|\n| 検証 | @ |\n']) hides('docs/a.md', text, {}, codes); hides('src/a.php', "$password = '@';", {}, codes); hides('src/a.sql', "UPDATE users SET password = '@' WHERE id = 1;", {}, codes)
  leaves('docs/a.md', 'PASS TC-01'); leaves('docs/a.md', '| 規格 | パスワード |\n|---|---|\n| 参照 | RFC2616 |\n'); leaves('docs/a.md', '- PW: SHA256')
})

test('the columns of several places are known by many names, and two values may stand behind a wide gap', () => {
  for (const [one, other] of [['STG', 'PRD'], ['Stage', 'Prod'], ['現行', '次期'], ['ステージング', 'プロダクション'], ['検証', '本番']]) { hides('docs/a.md', `| 項目 | ${one} | ${other} |\n|---|---|---|\n| パスワード | @ | @ |\n`); hides('inputs/a.txt', `項目\t${one}\t${other}\nパスワード\t@\t@\n`, given) }
  hides('inputs/a.txt', 'パスワード：@　@', given); hides('docs/a.md', '- SMTPパスワード: @  @')
})

test('the names of the columns may stand far above the part that is shown', () => {
  const rows = write => Array.from({ length: 6 }, (_, i) => write(i)).join('\n') + '\n', show = (head, text) => { for (const value of ALL) assert.equal(mask(text.replaceAll('@', value), { path: 'inputs/a.sql', people: true, head }), text.replaceAll('@', '****'), text) }
  show('INSERT INTO `users` (`id`, `name`, `password`) VALUES\n', rows(i => `(${i}, 'user${i}', '@'),`)); show('INSERT INTO a (id) VALUES (1);\nCOPY users (id, name, password) FROM stdin;\n', rows(i => `${i}\tuser${i}\t@`)); show('<table>\n<tr><th>ID</th><th>パスワード</th></tr>\n', rows(i => `<tr><td>user${i}</td><td>@</td></tr>`))
})

test('nothing but a gap may stand between the name and the value, whatever mark begins the line', () => {
  for (const mark of ['', '　', '・', '■', '- ', '① ', '(1) ', '2. ', '> ', '> - ', '>> ']) for (const name of ['パスワード', 'PW', '初期PW', 'DBパスワード', '**パスワード**', 'パスワード（初期）']) hides('inputs/mail.txt', `接続情報です。\n\n${mark}${name}　@\n`, given)
  // In a document a word may stand there for the name of a field, so only a value with a digit is one.
  for (const mark of ['- ', '* ', '1. ', '> ', '・']) for (const [name, end] of [['パスワード', ''], ['初期PW', '<br>'], ['**DBパスワード**', '<br/>']]) hides('docs/a.md', `${mark}${name} @${end}\n`, {}, [MADE, DIGITS, 'shop.2026'])
  for (const text of ['- パスワード password', '- パスワード LoginForm', '- パスワード #1234', '- パスワード 2.1.0', '・パスワード user.password', '・パスワード policy', '- パスワード `password`']) leaves('docs/a.md', text)
  for (const text of ['PW mismatch', 'PW reset', '・PW incorrect', '> PW policy']) leaves('inputs/app.log', text + '\n', given)
})

// ---- What stands in the documents of real work
test('of two names before two values the second one is the password, whatever the first one names', () => {
  // Several such lines stand below each other, and a line with three names between them changes nothing.
  hides('inputs/a.txt', 'SSID/PW: GUEST-5G / @\n社員番号／パスワード：E10023／@\n-スキーマ／パスワード：SCOTT／@\n- 会員番号/パスワード: 100482 / @\nユーザー名とパスワード：scott／@\n', given); hides('docs/a.md', '- SSID／パスワード：GUEST-5G／@\n- client_id/client_secret: orders-web / @\n- クライアントID／シークレット：bx-20984／@\n', {}, [MADE])
  assert.equal(mask('ID・PW：scott／tiger\nホスト／ユーザー／パスワード：db01／sato／tiger88', { path: 'inputs/a.txt', people: true }).split('\n')[0], 'ID・PW：scott／****')
  for (const value of [MADE, WORD]) assert.equal(mask(`旧パスワード／新パスワード：himawari1／${value}`, { path: 'docs/a.md' }), '旧パスワード／新パスワード：****／****')
})

test('behind an account and a slash a word with a digit or a sign is the password', () => {
  const values = [MADE, SIGNS, CAPS, 'grafana' + 2026, 'momiji-' + 1123]
  for (const who of ['admin', 'root', 'user01', 'tomcat', 'ORD_APP', 'setupadmin']) hides('docs/a.md', `- Grafana: ${who} / @\n`, {}, values); hides('inputs/a.txt', '-管理者：tomcat／@\nelastic / @ です\nDB: 10.7.1.30:1521/ORDPDB（ORD_APP / @）\n', given, values); hides('docs/a.md', '| 環境 | 管理者 |\n|---|---|\n| 検証 | admin / @ |\n', {}, values)
  for (const value of values) assert.equal(mask(`$this->info('admin@example.com / ${value}');`, { path: 'src/a.php' }), "$this->info('admin@example.com / ****');"); hides('web/a.html', '<!-- 検証用: admin / @ -->', {}, values); hides('inputs/a.eml', 'Login is acme-integration / @', given, [MADE])
  for (const text of ['admin / user01', 'root / db01.example.jp', 'E2E_USER / E2E_PASS が未設定', '`DOMAIN\\user` / `user@domain` / `user`', 'admin / 2026-12-25', 'user / v1.2.3', 'admin と user / guest']) { leaves('docs/a.md', text); leaves('inputs/a.txt', text, given) }
  leaves('src/a.py', '(root / "claude_agent_sdk-0.2.0.dist-info").mkdir()'); leaves('src/a.js', 'const share = user / total2024')
})

test('a password in a failed login is no result of a test, and any word may stand before "pass"', () => {
  for (const text of ['ERROR FTP login failed: host=ftp.example.com user=ftpcorp pass=@', 'WARN connect failed: user=shop001 pass=@ reason=timeout']) hides('inputs/a.log', text, given, [MADE, WORD, 'wakaba' + 9]); leaves('inputs/a.log', 'summary: pass = 12, fail = 3', given)
  for (const name of ['BKPASS', 'ZIPPASS', 'APPPASS', 'LDAP_BINDPW']) hides('.github/a.sh', `export ${name}=@\n`); hides('etc/nslcd.conf', 'bindpw @\n'); hides('src/a.php', "$webpass = '@';", {}, [MADE, WORD])
  for (const text of ['const minipass_1 = require("minipass")', "GIT_ASKPASS: 'echo',", 'getpass = fallback_getpass', 'const renderPass = "shadow"', 'bypass: "always"']) leaves('src/a.js', text)
  for (const value of ['hs1023', 'Rs-2026-kaE', 'es1234', 'aes2026']) hides('config/a.yml', 'password: @\n', {}, [value]); leaves('config/a.yml', 'password_algorithm: HS256\ntoken: rs512\n')
  // The keys of WordPress hold every sign there is.
  const noise = ['T3$kGm&9Xz^4Vq*7Wb(1Nc)6Rj-0Ph_e', 'p9~Rd2=Ln5;Xk8:Vt3<Zm6>Qw1?Hb4,']; for (const name of ['SECURE_AUTH_KEY', 'LOGGED_IN_KEY', 'NONCE_SALT']) hides('wp-config.php', `define( '${name}', '@' );`, {}, noise); leaves('src/a.js', "const token = `Basic ${Buffer.from(`${name}:${word}`).toString('base64')}`")
})

test('commands, routers and libraries take a password by its place', () => {
  const quoted = [MADE, WORD, SIGNS]
  hides('docs/a.md', '```sh\nopenssl genrsa -aes256 -passout pass:@ -out a.key 2048\nopenssl pkcs12 -in a.pfx -passin pass:@ -passout pass:@\ncmdkey /add:nas2 /user:svc /pass:@\nrabbitmqctl add_user billing @\n```\n', {}, quoted); hides('docker-compose.yml', 'healthcheck:\n  test: ["CMD", "mysqladmin", "ping", "-h", "localhost", "-uroot", "-p@"]\n', {}, quoted)
  hides('conf/users.acl', 'user default on >@ ~* +@all\n'.replace('+@all', '+all'), {}, quoted); hides('test/a.http', 'GET https://stg.example.jp/\nAuthorization: Basic stg @\n', {}, quoted)
  hides('docs/router.txt', 'enable secret @\nusername admin password 0 @\nlogin password @\nadministrator password @\nipsec ike pre-shared-key 1 text @\n', {}, quoted); leaves('docs/a.md', 'We need a username and password authentication.\n\nlogin password policy\n'); hides('inputs/a.tsv', 'username\tenabled\tpassword\tlocked\napp01\t1\t@\t0\napp02\t1\t@\t0\n', given)
  hides('inputs/a.txt', '$ gcloud secrets versions access latest --secret=orders\n@\n', given, quoted); hides('src/A.cs', 'var a = await users.CreateAsync(admin, "@");\nusing var ftp = new FtpClient("ftp.example.com", "ftpcorp", "@", 21);', {}, quoted); hides('src/A.java', '  static final String USER = "app";\n  static final String PASS = "@";\n', {}, quoted)
  hides('src/a.kt', 'fun old() = mapOf("url" to "http://10.30.2.8", "password" to "@")', {}, quoted); hides('src/a.ts', "const password = isDev ? '@' : ''", {}, quoted)
  // The next line belongs to another command.
  leaves('docs/a.bat', 'net use \\\\nas2\\backup$ /user:svc_backup\nrobocopy D:\\share Z:\\share /MIR\n')
})

test('settings that are kept in a table, in a template and in a plan name the password some way off', () => {
  hides('db/seed.sql', "INSERT INTO settings (k, v) VALUES\n('smtp.host', 'mail01'),\n('smtp.password', '@');\nUPDATE settings SET v = '@' WHERE k = 'smtp.password';\n", {}, [MADE, WORD]); leaves('db/a.sql', "SELECT 1 FROM c WHERE name IN ('password', 'email');\n('smtp.password', 'varchar')")
  hides('inputs/a.txt', '*** 1. row ***\n  setting_key: smtp.password\nsetting_value: @\n', given); hides('cfn/db.yaml', 'Parameters:\n  DBMasterPassword:\n    Type: String\n    NoEcho: true\n    Default: @\n  InstanceClass:\n    Default: db.r6g.large\n', {}, [MADE, WORD, PHRASE]); hides('infra/a.tf', 'resource "aws_ssm_parameter" "a" {\n  name  = "/orders/db_password"\n  type  = "SecureString"\n  value = "@"\n}\n', {}, [MADE, WORD])
  leaves('inputs/a.txt', "      SMTP_PASSWORD:  <set to the key 'password' in secret 'smtp'>  Optional: false\n", given); leaves('docs/a.md', '| Secret | Where | Interval |\n|---|---|---|\n| Stripe key | AWS SSM | 365 days |\n| smtp | k8s | 180 days |\n')
})

test('the remark beside a password may name the one before, and a mail may tell of both', () => {
  hides('inputs/a.csv', '"システム","ID","PW","備考"\n"受発注","admin","@","旧: @"\n"在庫","zaiko","@","3 拠点で共用"\n', given); hides('docs/a.md', '| ID | パスワード | 備考 |\n|---|---|---|\n| admin | @ | 旧：@ |\n')
  hides('inputs/a.txt', '共有フォルダの接続パスワードを変更します。\n\n　変更前：@\n　変更後：@\n\n以上\n', given); hides('docs/a.md', 'The rotation of `DB_PASSWORD` failed, and somebody changed it from `@` to `@` by hand.', {}, [MADE, WORD, 'cK8-old-' + 3391])
  for (const text of ['PFX のパスワードは @ とする。', 'サーバーのパスワードは @ だよ', 'PFX のパスワードを @ にする。', '旧パスワード（@）は本日無効にする。', '管理者パスワード：@']) hides('docs/a.md', text, {}, [MADE, WORD]); hides('docs/a.md', '初期の設定ファイルにはパスワード（@）が残っている。', {}, [MADE])
  hides('docs/a.md', 'The password is @ (rotated 2026-10-15).', {}, [MADE, 'Blue-Harbor-' + 42]); hides('inputs/a.eml', '- New password for the staging login: @\n', given, [MADE, 'Marble_Fox_' + 31]); leaves('docs/a.md', 'The password is required, and the password is SHA256-hashed.')
  hides('inputs/a.txt', '事前共有鍵: @', given); const wide = [...MADE].map(sign => String.fromCharCode(sign.charCodeAt(0) + 0xfee0)).join(''); assert.equal(mask(`管理者パスワード　：${wide}`, { path: 'inputs/a.txt', people: true }), '管理者パスワード　：****')
})

test('a page, a commit, an error and a parameter in the same line stay readable', () => {
  const log = token => `10.8.0.44 - - "GET /api/v2/orders/100482?limit=5&access_token=${token}&next=%2Forders HTTP/1.1" 200 1832`; assert.equal(mask(log(MADE), { path: 'inputs/a.log', people: true }), log('****')); leaves('docs/a.md', 'End-to-end tests need the `E2E_PASSWORD` variable, see `docs/e2e.md`.')
  leaves('inputs/a.txt', '$ git log --oneline\n9d02c1f chore: rotate the db password\n3f9c2ab fix: order of allocation (#4821)\n', given); for (const path of ['docs/a.md', 'docs/a.rst']) leaves(path, "``ERROR 1045: Access denied for user 'root' (using password: YES)`` means that the volume is old.")
  assert.equal(mask(`+        'password' => env('DB_PASSWORD', '${MADE}'),`, { path: 'inputs/a.diff', people: true }), "+        'password' => env('DB_PASSWORD', '****'),"); hides('inputs/a.textile', 'PGPASSWORD=@ psql -h 10.12.0.7 -U portal -d portal_stg', given, [MADE, WORD])
})

test('the rows below decide whether a row names columns or holds a name and its value', () => {
  // A page, Jira with a leading number, a first cell that says where the password is, and settings of several places
  hides('inputs/a.html', '<table><tr><th>項目</th><th>認証方式</th></tr>\n<tr><td>パスワード</td><td>@</td></tr></table>', given); hides('inputs/a.txt', '||5|root パスワード|@|\n||7|ssl|true|\n', given); hides('data/a.csv', 'パスワード,システム,備考\n別途メール,勤怠,共通\n@,経費,共通\n')
  for (const item of ['DB_CHARSET', 'db_charset', 'ssl_mode']) hides('docs/a.md', `|password|@|@|\n|${item}|abc|def|\n`)
  // Neither 「担当者」 nor 「分類」 stands above a password, and the other settings stay.
  hides('data/a.tsv', '担当者\t鈴木\nDB_PASSWORD\t@\n契約プラン\tPro', {}, [...ALL, 'Sakura01']); hides('inputs/a.csv', '分類,項目,値\nメール,FTP パスワード,@\n管理画面,host,db01\n管理画面,port,5432\n', given); hides('inputs/a.csv', '種別,パスワード,パスワード,ID\nFTP,@,,yamada\nSSH,未設定,@,yamada\n', given)
  hides('inputs/a.txt', '|PW|環境|\n|abc @|検証|\n|def @|本番|\n'.replaceAll(/abc |def /g, ''), given)
  leaves('inputs/a.txt', '|PASS|初期値|\n|○|guest|\n', given); leaves('inputs/a.csv', '権限,セッションキー,主キー,パラメータ,パス\n管理者,login_user,○,token,/members\n', given); leaves('inputs/a.md', '| Cookie名 | テーブル | カラム |\n| --- | --- | --- |\n| sid | users | password |\n| theme | orders | user_id |\n', given)
})

test('the password of a README and of a comparison stands behind the user, or before its name', () => {
  hides('README.md', 'Default credentials: `admin` / `@`'); hides('README.md', 'The default username/password is `admin`/`@`.'); hides('docs/a.md', 'パスワード - @', {}, [MADE])
  hides('src/A.java', 'if ("@".equals(password)) {'); hides('src/a.php', "if ('@' === $password) {"); leaves('src/a.js', "if ('admin' === user.name) {"); hides('docs/a.md', '【パスワード】 @（旧：@）'); hides('web/a.html', '<p>パスワード：@<br></p>')
})

// ---- What a table, a name and a neighbour tell
test('a list of secrets begins with them, and any other table holds their values', () => {
  for (const place of ['設置場所', 'Location', '保管期限']) for (const name of ['認証情報', 'Credentials']) hides('docs/a.md', `| 機器名 | ${place} | ${name} |\n|---|---|---|\n| core-sw01 | 本社 3F | cisco / @ |\n`, {}, [MADE, WORD, 'Kingyo' + '#2024']); hides('data/a.csv', '機器名,設置場所,シークレット\nsw01,本社,@\n')
  leaves('docs/a.md', '| Secret | Stored in | Rotation |\n|---|---|---|\n| orders-db | Vault | 90 days |\n')
  // An English list may say that there is none, or where it is.
  hides('docs/a.md', '| Env | Admin password |\n|---|---|\n| dev | not set |\n| stg | *ask platform* |\n| prd | see 1Password |\n| qa | in Vault |\n| uat | same as stg |\n| x | @ |\n'); leaves('db/a.sql', "INSERT INTO i18n VALUES\n('field.password', 'Passwort'),\n('field.name', 'Name');\n")
})

test('a name counts in every manner of writing it', () => {
  for (const name of ['sub_pw', 'second_pw', 'POST_PW', 'sub_pass', 'third_pass', 'wifiPsk', 'wpa_psk', 'l2tp.psk', 'preSharedKey']) hides('config/a.yml', `${name}: @\n`, {}, [MADE, 'Hibari' + '#7788']); hides('src/a.cs', 'string subPw = "@";', {}, [MADE, 'Hibari' + '#7788'])
  for (const name of ['jwt.salt', 'hash-salt', 'salt', 'userSalt']) { hides('config/a.yml', `${name}: @\n`, {}, [MADE]); hides('config/a.json', `{ "${name}": "@" }`, {}, [MADE]) }; hides('src/a.php', "$salt = '@';", {}, [MADE]); leaves('src/a.py', 'salt = os.urandom(16)\nbasalt = "rock2026stone"\n')
  // The pass of a renderer holds a word, and nothing generated.
  hides('config/a.yml', 'render_pass: @\n', {}, [MADE]); leaves('config/a.yml', 'render_pass: opaque\nfinal_pass: true\nfirst_pass: 12\n'); leaves('inputs/a.py', '    first_pass = False\n', given); for (const [path, text] of [['config/a.yml', 'sub_pass: @\n'], ['src/a.cs', 'string subPass = "@";'], ['inputs/a.log', 'connect second_pass=@ ok']]) hides(path, text); hides('docs/a.md', 'Pre-shared key: @\n', {}, [MADE, 'himawari' + 2026])
  // Below the title of a section each line has a name of its own.
  hides('config/a.ini', '[Auth]\nLoginId=kiosk0231\nPassword=@\nTimeout=30\n', {}, [MADE, 'kiosk' + '0231pw']); hides('docs/a.md', 'パスワードは以下です。\n\n@\n', {}, [MADE, 'Kx9=' + 'aB3cD7', 'KxQz=' + 'aB3cD7']); hides('config/a.ini', '[passwords]\nalice=@\nbob=@\n', {}, [MADE]); hides('config/a.ini', '[credentials]\nuser=kiosk0231\npassword=@\n', {}, [MADE])
  // What a list says in the place of a password begins a passphrase elsewhere, and a cipher stands behind the name of a key.
  for (const text of ['see you later alligator 77', 'sent from the harbour 1987', 'shared river stone lamp', 'in the middle of the night', 'ldap', 'shared', 'kennwort']) for (const [path, form] of [['config/a.yml', 'backup_passphrase: "@"\n'], ['config/a.json', '{ "passphrase": "@" }'], ['config/a.properties', 'zip.passphrase=@\n']]) hides(path, form, {}, [text])
  leaves('inputs/a.txt', 'WPA2-PSK: AES\n'); leaves('docs/a.md', '| Security | WPA2-PSK |\n|---|---|\n| cipher | CCMP |\n')
})

test('behind the name of a user stands a password, a server, a ticket or a job', () => {
  const words = ['Shop' + 2026, 'Oracle' + 2019, 'Server' + 2019, 'X7K2-' + '9QPL-M4TD', 'abcde' + 12, 'a1b2' + 'c3d4', 'Blue-build' + '#9', 'Sakura' + '01', 'Tokyo' + '@2026', 'tsubaki' + 99, 'Winter' + '-6199', 'Marmalade' + 77, 'Welcome' + 1, 'admin' + 123, MADE]
  for (const text of ['admin / @ で確認した', 'mori@example.co.jp / @'.replace('@e', '\u0001e'), 'root / @', '| k_admin / @ | 成功 |', 'viewer / @ で入れます', 'ログイン情報：app01 / @', 'log in as `whadmin` / `@`']) for (const word of words) { const doc = text.replace('@', () => word).replace('\u0001', '@'); assert.equal(mask(doc, { path: 'docs/a.md' }), text.replace('@', '****').replace('\u0001', '@'), doc) }
  // Where a sentence speaks of the login, only a server on its own is no password.
  for (const text of ['ログイン情報：app01 / @', 'ログインは `admin` / `@`']) hides('docs/a.md', text, {}, ['red-team' + 7, 'tanuki-shop' + 12, 'sakura-room' + 12, 'tanuki-river' + 12]); leaves('docs/a.md', 'ログイン情報：app01 / web01')
  for (const thing of ['stk-bat01', 'odr-web01', 'store-0231', 'INC0012345', 'T-20261203-07', 'SHOP-2207', 'INC-2026-0093', 'WIN-7QK2M9', 'PR#482', '3f9c2ab', 'e2e-shard-2', 'unit-node20', 'order-v2.1', 'iPhone16Pro', 'web01', 'admin2', '2026-11-20T10:00']) for (const text of [`admin / ${thing} で確認した`, `mori@example.co.jp / ${thing}`]) leaves('docs/a.md', text)
  leaves('inputs/a.txt', 'test / e2e-shard-2   fail\ntest / unit-node20   pass\n', given)
})

test('the name of a field and of a type in a document about screens is no password', () => {
  for (const text of ['旧パスワード（passwordOld）、新パスワード（passwordNew）を送る', '現在のパスワード（userPwd2）が違うときは E0022', 'パスワード（txtPassword1）が空のとき', 'パスワード（SCR-006）の画面', 'パスワード（newPassword）を入力する', 'パスワードを SecureString として渡す']) leaves('docs/a.md', text)
  for (const text of ['パスワード（txtAuth1）を入力する', 'パスワード（password1）が空のとき']) leaves('docs/a.md', text)
  for (const text of ['パスワード（@）を使う', 'パスワード（@）でログインする']) hides('docs/a.md', text, {}, ['rootPass' + 1, 'test_pass' + 1, MADE]); leaves('docs/a.md', 'パスワード（newPassword）を使って照合する')
  hides('docs/a.md', 'パスワードは @ で、2019 年から変わっていない。', {}, [MADE, 'Oracle' + '_2019']); leaves('docs/a.md', 'パスワードは Keycloak で、別に管理する。'); for (const text of ['* パスワード: ``@``', 'Password: ``@``', 'The password is ``@``.']) hides('docs/a.rst', text, {}, [MADE, 'Zbx-Kanshi' + '-7'])
  for (const text of ['旧パスワード（@）は無効', 'パスワードを @ と設定する', 'パスワードを @ とした。', 'The password was changed to `@`.', 'The password was changed to @ by hand.']) hides('docs/a.md', text, {}, [MADE, 'Sakura' + 2026])
  // One word, two words that name no secret, and a mixture are passwords in the same place. In a sentence the number of a ticket may be one as well.
  hides('docs/a.md', '旧パスワード（@）は無効', {}, ['secret' + 7, 'blueHarbor' + 7, 'My_secret' + '_2026']); hides('docs/a.md', 'パスワードは @ です。', {}, ['SHOP-' + 2207])
})

test('a text that is put together in a program holds no password, and a table of settings holds it in one column', () => {
  for (const [path, text] of [['src/a.cs', 'var s = "Server=db1;Password=" + password + ";Encrypt=True";'], ['src/a.vb', 's = "Server=db1;Password=" & cfg("pw") & ";"'], ['src/a.php', '$dsn = "mysql:host=db1;password=" . $pw . ";charset=utf8";'], ['src/a.js', 'const s = "user=app password="+pw+" host=db1"'], ['src/a.sql', "v := 'user=app password=' || v_pw || ' host=db1';"], ['src/a.py', 's = "password=" + cfg["pw"] + ";"']]) leaves(path, text)
  leaves('src/a.js', 'const s = `x`;\nPassword=" + pw + ";Encrypt=True";\n'); hides('config/a.yml', 'password: "@"\n', {}, ['&Kz9' + 'mQ2v', ';abc9' + 'def']); hides('src/a.cs', 'var password = "@";', {}, ['+abc' + '+D9', MADE]); hides('db/a.sql', "UPDATE m_setting SET updated_by = 'dba_ito', setting_value = '@' WHERE setting_key = 'sales.password';\nINSERT INTO m_setting VALUES ('mail', 'smtp.password', '@');\n", {}, [MADE, 'Sakura' + '#2026']); hides('src/a.ts', "const env = z.object({ sessionSecret: z.string().min(16).default('@') })", {}, ['keyboard-cat-' + 9000])
  // Of an update only the column that holds the setting counts, whatever its name is. The words of a page in another language and what became of an account are no passwords.
  for (const [before, column, after] of [['', 'ATAI', ', UPD_DATE = SYSDATE'], ["context = 'batch', ", 'setting_value', ''], ["updated_by = 'ito', ", 'cfg', ", note = 'x1'"], ['', 'v', ''], ["TENANT = 'nagoya', ", 'SETTING_VALUE', ''], ["INTERVAL_KBN = 'day', ", 'PARAMVALUE', '']]) hides('db/a.sql', `UPDATE T_SETTEI SET ${before}${column} = '@'${after} WHERE k = 'smtp.password';\n`, {}, [MADE, 'Sakura' + '#2026'])
  leaves('db/a.sql', "UPDATE m_user SET name = 'sato', updated_by = 'ito' WHERE kind = 'password';\nUPDATE orders SET status = 'paid' WHERE id = 5;\nINSERT INTO m VALUES\n('it', 'label', 'login.password', 'Parola'),\n('ja', 'label', 'login.password', 'Himitsu');\nINSERT INTO audit VALUES (101, 'ito', 'user_password', 'updated', now());\n")
  hides('db/a.sql', "INSERT INTO m_setting VALUES ('EC', 'smtp.password', '@');\nINSERT INTO m_setting VALUES (302, 'IT', 'sales.password', '@', 'ito');\n", {}, [MADE, 'Sakura' + '#2026']); leaves('db/a.sql', "INSERT INTO words VALUES ('ja', 'login.password', 'Himitsu');\nINSERT INTO words VALUES ('it-IT', 'login.password', 'Segreta');\n")
  // What a command prints, whatever options stand before its verb
  for (const command of ["kubectl -n shop get secret orders-db -o jsonpath='{.data.password}' | base64 -d", 'kubectl get secrets/orders-db -n shop -o json | base64 --decode', 'aws --profile prod secretsmanager get-secret-value --secret-id orders --output text', 'gcloud --project shop secrets versions access latest --secret=orders']) hides('inputs/a.txt', `$ ${command}\n@\n`, given, [MADE, 'sakura' + '-river']); leaves('inputs/a.txt', '$ kubectl -n shop get secret orders-db\nNAME        TYPE     DATA   AGE\n', given)
})

// ---- What stands around a value
test('what encloses a command in a sentence stays, whatever stands behind it', () => {
  const commands = ['mysql -u app -p@', 'mysql -u app -p@ shop', 'curl https://x.example/a -u app:@', 'openssl enc -aes-256-cbc -k @', 'cmdkey /add:nas2 /user:svc /pass:@', 'net user sato @', 'redis-cli -a @', 'export DB_PASSWORD=@']
  for (const [open, close] of [['`', '`'], ['<code>', '</code>'], ['「', '」'], ['（', '）'], ['"', '"']]) for (const end of [' を使う', 'を使う', '。', '']) for (const command of commands) hides('docs/a.md', `接続は ${open}${command}${close}${end}`)
  for (const path of ['a.ps1', 'a.bat', 'src/A.cs']) hides(path, 'cmdkey /add:nas2 /user:svc /pass:@\n')
  // The last word of these would be a word of the sentence, if nothing enclosed it.
  for (const [open, close] of [['`', '`'], ['<code>', '</code>'], ['「', '」'], ['（', '）']]) for (const command of ['htpasswd -b .htpasswd sato @', 'net use Z: \\\\nas2\\share @']) hides('docs/a.md', `接続は ${open}${command}${close} を使う`)
  hides('docs/a.md', '`enable secret @` を設定し、`username admin password 0 @` を足す。'); hides('docs/a.bat', 'net use \\\\nas2\\share @\nnet use Z: \\\\nas2\\share @ /persistent:yes\nnet use Z: \\\\nas2\\share @ & echo ok\n')
  hides('docs/a.md', 'Then run net use \\\\nas2\\share @ /user:app01'); for (const rest of ['> nul', '>nul 2>&1', '*', '|| exit /b 1', '/delete', '%PW%', '']) leaves('docs/a.bat', `net use Z: \\\\nas2\\share ${rest}\n`); leaves('docs/a.md', 'Then run net use Z: \\\\nas2\\share again.')
  leaves('docs/a.md', 'The pre-shared-key must match on both sides.'); for (const text of ['Enable secret scanning', 'enable secret scanning', 'enable password visibility', 'enable secret engine', 'Enable password protection', '`enable password rotation` を選ぶ']) leaves('docs/a.md', text)
  hides('docs/a.md', '```sh\ndb_password=@ psql -h db1 -U app\n```', {}, [MADE, WORD]); hides('docs/a.md', '```\npassword: @\n```', {}, ['my sunflower -x42']); for (const [path, text] of [['config/a.ini', 'password=@\n'], ['config/a.yml', 'DB_PASSWORD: @\n']]) hides(path, text, {}, ['my sunflower -x42'])
})

test('the name of a setting stays readable when digits stand among its letters', () => {
  const forms = { 'config/a.yml': name => `${name}: @\n`, '.env': name => `${name}=@\n`, 'config/a.json': name => `{ "k8s_host": "db1", "${name}": "@", "s3_region": "ap1" }`, 'src/a.py': name => `config["${name}"] = "@"`, 'web.config': name => `<add key="${name}" value="@" />`, 'docs/a.md': name => `| 名前 | 値 |\n|---|---|\n| ${name} | @ |\n` }
  for (const [path, write] of Object.entries(forms)) for (const name of ['neo4j_password', 'k8sPassword', 'fs.s3a.secret.key', 'log4j2.password', 'e2e_password', 'web01a_password', 'NEO4J_PASSWORD']) hides(path, write(name))
  for (const name of ['k8s_pw', 'neo4jPw', 's3a-pw']) for (const path of ['config/a.yml', 'config/a.json', 'src/a.py']) hides(path, forms[path](name))
  for (const name of ['b2b_api_key', 'l2tp_psk', 'L2TP_PSK', 'i18n_token']) for (const path of ['config/a.yml', 'config/a.json', 'src/a.py', 'docs/a.md']) hides(path, forms[path](name), {}, [MADE])
  hides('docs/a.md', '`neo4j_password` に `@` を設定する'); hides('inputs/a.log', '10:01 connect k8s_cluster=prod1 b2b_mode=on user=app password=@', given)
  // A weak password looks similar, but stands where no name can stand. A token may stand before its owner.
  hides('src/a.py', 'login(password, "@")', {}, ['adm1n_' + 'pass', 'Adm1n_' + 'Pass', 's3cret_' + 'pass', 'a8F3kQ_' + 'token', 'k8s_' + 'orange', 'b2b_' + 'auth']); hides('config/a.json', '{"tokens": {"@": "sato"}}', {}, [MADE, 'kqxrvt' + 'zwmpbn'])
})

test('the length of a value, its signs and its name decide together', () => {
  // Beside a weak name only a value counts that nobody writes by hand. A format, a pattern and the way to an element hold many signs as well.
  hides('config/a.yml', "session_id: '@'\n", {}, ['aB3' + 'x9Q', 'kQxRvT' + 'zWmPbN', 'T3$kGm&9Xz' + '^4Vq*7Wb(1']); for (const value of ['%Y/%m/%d-%H:%M:%S.%f', '#,##0.00_);[RED](#,##0.00)', 'tr:nth-child(2n+1)>td,#a', 'f(x1)[B]{c}<2>', '$a1+$b2+$c3+$D4+$e5+$f6']) leaves('config/a.yml', `session_id: '${value}'\n`)
  hides('config/a.yml', 'first_password: @\npost_secret: @\nlast_pwd: @\n'); hides('config/a.yml', 'password_salt: @\n', {}, ['48' + 151]); hides('config/a.yml', 'password: @\n', {}, ['kJ8' + 'mQ(']); leaves('config/a.ini', 'password=dev環境と同じ\n'); leaves('src/a.cs', '// password:;Encrypt=True\n')
  hides('docs/a.md', 'Log in with secret "@".'); hides('docs/a.md', 'Secret "@"', {}, [MADE, WORD]); hides('inputs/a.txt', 'Error: key "password" not found in secret "@"', {}, ['x7k2m9' + 'qp4w']); leaves('inputs/a.txt', 'Error: key "password" not found in secret "orders-db"')
  leaves('locales/en.json', '{\n  "hint": "admin / shop01"\n}\n'); hides('inputs/a.txt', 'crypto isakmp key @ address 203.0.113.5\ncrypto isakmp key 6 @ address 203.0.113.5\nsnmp-server community @ RO\n', {}, [MADE, WORD]); hides('docs/a.md', '接続用のパスワード（@）は、毎月変える。', {}, ['hima' + 'wari7'])
})

test('a table of secrets, a remark and a change are read for what they are', () => {
  hides('docs/a.md', '| Secret | 保管場所 | パスワード |\n|---|---|---|\n| orders-db | Vault | @ |\n'); hides('docs/a.md', '| 場所 | ユーザー | パス |\n|---|---|---|\n| 本館 | sato | @ |\n'); hides('docs/a.md', '| 利用者 | パスワード | 部署 |\n|---|---|---|\n| sato | @ | 旧: eigyo2 |\n')
  // A note in brackets belongs to no call, a number below the name is a password, and only a list of commits has numbers above it as well.
  hides('docs/a.md', 'パスワード：@', {}, ['test' + '(2026)', 'update' + '(2026)']); for (const note of ['(temporary)', '(old)', '(dev)']) { hides('inputs/a.txt', `ID：app01\nPW：@\n`, given, [MADE, WORD, 'himawari' + '_2026', 'sakura' + '.mochi', 'shop' + '.2026', 'getsu' + 'ga', 'reading' + 'glass'].map(value => value + note)); hides('config/a.yml', 'password: @\n', {}, [`himawari_2026${note}`]) }
  for (const [path, options] of [['docs/a.md', {}], ['inputs/a.txt', given]]) { hides(path, '- 【パスワード】：\n@ (temporary)\n', options, ['12345678', 'abcd1234']); hides(path, 'Basic認証のID/PWは stg/@ です', options, [MADE, 'Asagao' + '#2026']) }
  hides('inputs/a.txt', '* 9d02c1f chore: the new db password\n@ from now on\n', given, [MADE]); hides('inputs/a.txt', '* 9d02c1f chore: password: @ for all\n', given, [MADE, '3f9c2ab' + '4e1']); leaves('inputs/a.txt', '* 9d02c1f chore: rotate the db password\n* 3f9c2ab fix: order of allocation (#4821)\n', given); leaves('inputs/a.txt', '$ git log --oneline -8 -- src/auth\n9d02c1f fix: lock the account\n', given);   hides('inputs/a.log', 'connect password=@ ok', given, ['himawari' + '(stg_only)', 'test' + '(16)', 'sakura.mochi' + '(2026)']); for (const call of ['os.urandom(16)', 'get_auth_from_url(new_proxies[scheme])', 'unquote(password)', '_splitpasswd(user)', 'random.choice(API_KEYS)', 'self._get_credentials(original_url)', "request.headers.get('X-Name')", 'netrc.authenticators(host)', 'Boolean(FOCUS)']) leaves('inputs/a.log', `    username, password = ${call}`, given)
  hides('docs/a.md', '接続パスワードを変更します。\n\n\n\n変更前：@\n旧：@\n新：@\n変更後：@\n'); leaves('docs/a.md', 'パスワードの変更は次の環境で行う。\n本番: web01\n検証: web02\n'); leaves('docs/a.md', 'パスワードの入力欄の幅\n旧：w120px\n新：w240px\n')
})
