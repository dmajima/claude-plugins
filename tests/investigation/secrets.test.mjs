// What is hidden and what is left alone. Every value is put together here, so no scanner takes this file for a leak.
import assert from 'node:assert/strict'
import test from 'node:test'
import { hasSecret, hiddenIn, isPeculiar, knownSecrets, mask, maskPatch } from '../../plugins/investigation/references/scripts/ledger/mask.mjs'
import { isSecret, isWords, looksMade, secrecy } from '../../plugins/investigation/references/scripts/ledger/secrets.mjs'
import { put } from './helper.mjs'
import { sandbox } from '../wave0/sandbox.mjs'

const j = (...parts) => parts.join(''), V = j('Qx7', 'mK2', 'vR9', 'tB4'), P = j('pass', 'word'), T = j('to', 'ken'), S = j('sec', 'ret')
const fill = (text, value) => text.replaceAll('@V@', value).replaceAll('@P@', P).replaceAll('@PP@', P.toUpperCase()).replaceAll('@T@', T).replaceAll('@S@', S)
// Everything but the value stays as it was. A third text says what is left when that is not so.
const hides = (rows, options = {}) => { for (const [path, text, left = text] of rows) assert.equal(mask(fill(text, V), { path, ...options }), fill(left, '****'), `${path}: ${text}`) }
const leaves = (rows, options = {}) => { for (const [path, text] of rows) assert.equal(mask(fill(text, V), { path, ...options }), fill(text, V), `${path}: ${text}`) }

test('settings hide the value that follows a name', () => hides([
  ['app.yml', 'db_@P@: @V@ # production\nnext: 1\n'], ['app.yml', 'db_@P@: @V@ （本番）\n'], ['app.properties', 'db.@P@=@V@#x\n', 'db.@P@=@V@\n'], ['app.ini', '@P@ = @V@ ; note\n'], ['app.yml', '@P@：@V@\n'],
  ['compose.yml', '      DB_@PP@: ${DB_@PP@:-@V@}\n', '      DB_@PP@: ${DB_@PP@:-@V@}\n'], ['application.yml', '  @P@: ${DB_@PP@:@V@}\n'], ['compose.yml', 'environment:\n  - "DB_@PP@=@V@"\n'], ['app.yml', 'db_@P@: >-\n  @V@\nx: 1\n', 'db_@P@: >-\n@V@\nx: 1\n'],
  ['deploy.yaml', 'env:\n  - name: DB_@PP@\n    value: @V@\n  - name: LEVEL\n    value: info\n'], ['deploy.yaml', 'env:\n  - value: @V@\n    name: DB_@PP@\n'], ['deploy.yaml', '- name: DB_@PP@\n  value: "@V@"\n'],
  ['config/database.yml.erb', '  @P@: @V@\n'], ['app.yml.j2', 'db_@P@: @V@\n'], ['.my.cnf', '[client]\n@P@=@V@\n'], ['group_vars/all', 'db_@P@: @V@\n'], ['hosts', 'web1 ansible_@P@=@V@\n'], ['.kube/config', '  user:\n    @T@: @V@\n'],
  ['nginx.conf', '  proxy_set_header X-Api-Key @V@;\n'], ['nginx.conf', '  fastcgi_param DB_@PP@ @V@;\n'], ['.htaccess', 'SetEnv DB_@PP@ @V@\n'], ['shop.service', 'Environment=DB_@PP@=@V@\n'], ['Dockerfile', 'ENV DB_@PP@ @V@\n'], ['Dockerfile', 'RUN DB_@PP@=@V@ npm ci\n'], ['Procfile', 'web: DB_@PP@=@V@ node a.js\n'], ['Makefile', 'DB_@PP@ ?= @V@\n']
]))

test('scripts and commands hide what is typed', () => hides([
  ['run.sh', 'export DB_@PP@=@V@\n'], ['bin/deploy', '#!/bin/bash\nDB_@PP@=${DB_@PP@:-@V@}\n'], ['a.sh', 'DB_@PP@="@V@" npm start\n'], ['a.sh', 'curl -H "X-Api-Key: @V@" https://h/x\n'], ['a.sh', "curl -d '@P@=@V@&a=1' https://h/x\n"], ['a.sh', 'curl -d "{\\"@P@\\":\\"@V@\\"}" https://h/x\n'],
  ['a.sh', 'curl -u admin:@V@ https://h/x\n'], ['a.sh', 'curl --user admin:@V@ https://h/x\n'], ['a.sh', 'mysql -u root -p@V@ shop\n'], ['a.sh', 'sshpass -p @V@ ssh h\n'], ['a.sh', 'docker login -u app -p @V@ h\n'], ['a.sh', 'sqlplus app/@V@@ORCL @run.sql\n'], ['a.sh', 'echo "root:@V@" | chpasswd\n'],
  ['a.bat', 'set DB_@PP@=@V@\n'], ['a.bat', 'sqlcmd -S db -U sa -P @V@ -i a.sql\n'], ['a.bat', 'net use \\\\fs\\share @V@ /user:app\n'], ['a.ps1', 'Connect -Username sa -Password @V@\n'], ['a.ps1', 'Connect -Password "@V@"\n'], ['a.ps1', '$env:DB_@PP@ = "@V@"\n'], ['a.ps1', '$@P@ = ConvertTo-SecureString "@V@" -Force\n'],
  ['a.sql', "CREATE LOGIN a WITH PASSWORD = '@V@';\n"], ['a.sql', 'CREATE USER app IDENTIFIED BY @V@;\n'], ['a.sql', "SET PASSWORD FOR 'a' = PASSWORD('@V@');\n"]
]))

test('code hides values in quotation marks, however they reach the name', () => hides([
  ['a.cs', 'var @P@ = "@V@";'], ['a.cs', 'var @P@ =\n    "@V@";'], ['a.cs', 'var @P@ = $@"@V@";'], ['a.py', '@P@ = f"@V@"'], ['a.kt', 'val @P@: String = "@V@"'], ['a.rs', 'const API_KEY: &str = "@V@";'], ['a.go', 'const @P@ string = "@V@"'], ['a.vb', 'Const DB_@PP@ As String = "@V@"'],
  ['a.php', "define( 'DB_@PP@', '@V@' );"], ['a.php', "'@P@' => env('DB_@PP@', '@V@'),"], ['a.py', 'x = os.environ.get("DB_@PP@", "@V@")'], ['a.js', "const x = process.env.DB_@PP@ || '@V@'"], ['a.java', 'ds.setPassword("@V@");'], ['a.java', '@Value("${db.@P@:@V@}") String p;'], ['a.gradle', "storePassword '@V@'"], ['a.cs', 'if (@P@.Equals("@V@")) return;'],
  ['a.cs', 'client.Headers.Add("X-Api-Key", "@V@");'], ['a.php', "['X-Api-Key: @V@']"], ['a.js', "{ 'X-Api-Key': '@V@' }"], ['a.js', "f('https://h/x?a=1&api_key=@V@')"],
  ['a.cs', '"Server=db;User Id=sa;Password=@V@;"'], ['a.py', '"host=db user=app @P@=@V@ dbname=shop"'], ['a.py', '"postgres://app:@V@@db/shop"'], ['a.py', '"postgres://app:@V@@x@db/shop"', '"postgres://app:@V@@db/shop"'], ['a.go', '"app:@V@@tcp(db:3306)/shop"']
]))

test('XML, JSON and lists of names hide the value that belongs to the name', () => hides([
  ['web.config', '<add key="Db@P@" value="@V@" />'], ['web.config', '<add value="@V@" key="Db@P@" />'], ['web.config', "<add key='Db@P@' value='@V@' />"], ['web.config', '<network host="h" @P@="@V@" />'], ['a.xml', '<@P@>@V@</@P@>'], ['Info.plist', '<key>ApiToken</key>\n<string>@V@</string>'], ['a.config', '<setting name="Api@T@" x="1">\n  <value>@V@</value>\n</setting>'],
  ['a.json', '{ "Db": { "Password": "@V@" } }'], ['a.json', '{ "name": "DB_@PP@", "value": "@V@" }'], ['a.json', '[{ "ParameterKey": "DB@P@", "ParameterValue": "@V@" }]'], ['a.json', '[{ "Value": "@V@", "Key": "DB_@PP@" }]'], ['a.tf', 'variable "db_@P@" {\n  type = string\n  default = "@V@"\n}']
]))

test('documents hide values in lists, tables and shown settings', () => hides([
  ['README.md', '- @P@: @V@\n'], ['README.md', '- @P@: `@V@` （本番用）\n'], ['README.md', '- **@P@**: @V@\n'], ['README.md', '- @P@：@V@\n'], ['README.md', '- 初期パスワード：@V@\n'], ['README.md', 'user: a / @P@: @V@\n'], ['README.md', '| 項目 | 値 |\n|---|---|\n| @P@ | @V@ |\n'], ['README.md', '| user | @P@ |\n|---|---|\n| a | @V@ |\n'],
  ['README.md', '```yaml\ndb:\n  @P@: @V@\n```\n'], ['README.md', '```\nDB_@PP@=@V@\n```\n'], ['memo.txt', '@P@: @V@ （本番）\n']
]))

test('logs, data and statements hide secrets and people', () => hides([
  ['a.log', 'login user=a @P@=@V@ ok'], ['a.log', '{"level":"info","body":"{\\"@P@\\":\\"@V@\\"}"}'], ['a.log', 'User(name=a, @P@=@V@)'], ['a.log', 'the @P@ is @V@'], ['a.log', 'パスワードは @V@ です'], ['a.log', 'GET /cb?access_@T@=@V@ 200'], ['a.log', '&lt;@P@&gt;@V@&lt;/@P@&gt;'], ['a.log', 'x?@P@%3D@V@&a'],
  ['a.log', 'Authorization: Bearer @V@'], ['a.log', '"authorization":["Bearer @V@"]'], ['a.log', 'Set-Cookie: sid=@V@; Path=/', 'Set-Cookie: @V@'], ['a.log', '"cookie":["sid=@V@; b=2"]', '"cookie":["@V@"]'], ['a.log', 'connect.sid=s%3A@V@', 'connect.sid=@V@'], ['a.log', 'x laravel_session=@V@ y'], ['a.log', 'GET - 443;+.ASPXAUTH=@V@ 200'], ['a.log', 'JSESSIONID=@V@ ok'],
  ['users.csv', 'id,name,@P@\n1,a,@V@\n2,b,@V@\n'], ['users.tsv', 'id\tapi_@T@\n1\t@V@\n'], ['out.txt', ' id | @P@ \n----+-----\n  1 | @V@\n'], ['a.log', '+ sqlcmd -S db -U sa -P @V@']
], { people: true }))

test('the ways to write an address, a phone number or a card are known', () => {
  for (const text of [j('taro.yamada', '@', 'example.com'), 'taro%40example.com', '090-1234-5678', '09012345678', '0312345678', '03(1234)5678', '090 1234 5678', '０９０－１２３４－５６７８', '+819012345678', '+81-90-1234-5678', '4111111111111111', '4111-1111-1111-1111', '378282246310005', '2223003122003222']) assert.equal(mask(`1,${text},x`, { path: 'a.csv', people: true }), '1,****,x', text)
  leaves([['a.log', 'react@18.2.0 and next@15.1.0-canary.3'], ['a.log', 'uses actions/checkout@v4.1.1'], ['a.log', 'at 1766480000000 order 20261223000123'], ['a.log', '2026-12-01 10:00:00,123'], ['a.log', 'git@github.com: Permission denied'], ['a.log', 'user_id=1 @T@: 401'], ['a.log', 'PASS src/cart.test.ts']], { people: true })
})

test('keys are known by their shape, wherever they stand', () => {
  const key = j('PRIVATE ', 'KEY'), body = 'MIIEvQ' + 'aB3d'.repeat(12)
  assert.equal(mask(`a\n-----BEGIN ${key}-----\n${body}\n${body}\n-----END ${key}-----\nb`, { path: 'a.txt' }), 'a\n****\n****\n****\n****\nb')
  assert.equal(mask(`a\n-----BEGIN RSA ${key}-----\n${body}\n${body}\n\nnext line\n`, { path: 'a.txt' }), 'a\n****\n****\n****\n\nnext line\n')
  assert.equal(mask(`["-----BEGIN ${key}-----", 'x=1']\nvar y = 2`, { path: 'a.js' }), `["****", 'x=1']\nvar y = 2`)
  assert.equal(mask(`Private-Lines: 1\n${body}\nPrivate-MAC: x`, { path: 'k.txt' }), 'Private-Lines: 1\n****\nPrivate-MAC: x')
  const tail = 'aB3dE5gH7jK9mN1pQ2rS4tU6vW8xY0zA1bC3d'
  for (const head of [['gh', 'p_'], ['github', '_pat_'], ['glp', 'at-'], ['npm', '_'], ['xo', 'xb-'], ['sk_', 'live_'], ['wh', 'sec_'], ['sk', '-proj-'], ['hf', '_'], ['py', 'pi-'], ['dckr_', 'pat_']]) assert.equal(mask(`f("${head.join('')}${tail}")`, { path: 'a.js' }), `f("****")`, head.join(''))
  assert.equal(mask(j('jwt ey', 'J', 'hbGciOiJI.ey', 'JzdWIiOiIx.', 'c2lnbmF0dXJl x'), { path: 'a.js' }), 'jwt **** x')
  assert.equal(mask(j('post https://hooks.', 'slack.com/services/T0/B0/', 'aB3dE5'), { path: 'a.js' }), j('post https://hooks.', 'slack.com/services/****'))
  assert.equal(mask(`Bearer ${V}`, { path: 'a.js' }), 'Bearer ****')
})

test('names, captions, rules and references are left alone', () => leaves([
  ['locales/en.json', '"password": "Password must be at least 8 characters",'], ['src/i18n/x.json', '"forgotPassword": "Forgot password?"'], ['en.json', '"password": "Mot de passe"'], ['a.php', "'password' => 'required|string|min:8',"], ['openapi.json', '"password": "string"'], ['app.yml', 'access_token: 3600'], ['app.yml', 'token: 30m'], ['app.yml', 'reset_password: 5/hour'],
  ['cfn.yaml', '  Password: !Ref DBPassword'], ['values.yaml', '  existingSecret: shop-db'], ['app.ini', 'password = %(db_password)s'], ['a.yml', 'password: ENC(abc)'], ['ci.yml', '  password: ${{ secrets.X }}'], ['a.yml', 'password: ${DB_PASSWORD}'], ['a.yml', 'password: vault:secret/x'], ['a.json', '"secretId": "prod/shop/db"'],
  ['a.cs', 'const string InvalidToken = "AUTH-002";'], ['a.cs', 'const string Password = "USER_PWD2";'], ['a.cs', 'const string CookieName = "shop_auth";'], ['a.cs', 'var token = parseJwt2(x);'], ['a.cs', 'var first_pass = 1; // bypass = 2'], ['a.ts', 'token: "csrf_v2"'], ['a.js', 'createToken("NUMERICIDENTIFIERLOOSE", 1)'],
  ['a.md', 'docker run -u node:node -p 3306:3306 mysql:8'], ['a.md', '- token: `ACCESS_TOKEN2`'], ['a.md', 'password: must hold a digit'], ['a.md', 'pass `--force-process-config` to it'], ['a.md', '| credential | Critical |\n|---|---|\n| x | Critical |'], ['a.md', '| キー | 値 |\n|---|---|\n| `comments[0]` | `parentCommentId` |'], ['a.md', 'https://user:password@host/x'],
  ['a.sh', 'root="$(cd "$dir/../.." && pwd)"'], ['a.sh', "RE='\"session_id\": \"([A-Za-z0-9._-]{1,128})\"'"], ['a.sh', 'printf "url = %s?apiKey=%s%s\\n"'], ['a.md', '`?apiKey=***&count=100`'], ['a.md', '```ts\nconst pass = process.env.E2E_PASS;\n```'], ['a.js', '// an auth token, used here\ntoken(a, b)'], ['a.pm', "$pw = getpwnam('daemon');"], ['a.md', 'a user identified by email']
]))

test('a patch hides a value whose name stands on another line, before and after', () => {
  const [old, now] = [V, V.split('').reverse().join('')]
  const patch = (...rows) => ['--- a/x', '+++ b/x', '@@ -1,3 +1,3 @@ env:', ...rows].join('\n')
  assert.equal(maskPatch(patch(` - name: DB_${P.toUpperCase()}`, `-  value: ${old}`, `+  value: ${now}`, ' - name: TZ'), { path: 'a.yaml' }), patch(` - name: DB_${P.toUpperCase()}`, '-  value: ****', '+  value: ****', ' - name: TZ'))
  assert.equal(maskPatch(patch(` <setting name="Api${T}">`, `-  <value>${old}</value>`, `+  <value>${now}</value>`, ' </setting>'), { path: 'a.config' }), patch(` <setting name="Api${T}">`, '-  <value>****</value>', '+  <value>****</value>', ' </setting>'))
  assert.equal(maskPatch(patch('-  <add key="Limit"', `+  <add key="Api${T}"`, `   value="${now}" />`), { path: 'a.config' }), patch('-  <add key="Limit"', `+  <add key="Api${T}"`, '   value="****" />'))
})

test('a name tells how much its value weighs', () => {
  for (const name of ['password', 'DbPassword', 'dbpassword', 'DB_PASSWORD_PROD', 'password2', 'pwd', 'clientSecret', 'encryptionKey', 'secret_access_key', 'パスワード', '共有シークレット']) assert.equal(secrecy(name), 3, name)
  for (const name of ['token', 'authToken', 'apiKey', 'API-KEY', 'googleapikey', 'accessKey2', 'credentials', 'APIキー', 'アクセストークン']) assert.equal(secrecy(name), 2, name)
  for (const name of ['resetPassword', 'passwordSecret', 'existingSecret', 'invalid_token', 'sid', 'session_id', 'auth', 'PASS']) assert.equal(secrecy(name), 1, name)
  for (const name of ['key', 'keyboard', 'primaryKey', 'tokenizer', 'passwordPolicy', 'author', 'PWD', 'キー', 'トークン数', 'first_pass_count']) assert.equal(secrecy(name), 0, name)
})

test('a value tells whether somebody wrote it by hand', () => {
  for (const value of [V, 's3cretValue', 'P@ssw0rd', '9f86d081884c7d65', 'aGVsbG8gd29ybGQ=', 'xkqzwvplmtrbdfgh']) assert.ok(looksMade(value), value)
  for (const value of ['shop-db', 'AUTH-002', 'v1.2.3-rc1', '2026-12-01', '#B72525', 'sha256', 's3Bucket', 'p11-kit-URIs.html', 'raw.githubusercontent.com', 'R20260717-143000', 'config/%s.json', '${HOME}/x1', 'id_ed25519', 'A-Za-z0-9._-', 'short', '09012345678']) assert.ok(!looksMade(value), value)
  assert.ok(isWords('warehouse-batch-shared') && !isWords('web2') && isWords('web2', 1) && !isWords(''))
  // The same word is a password in the settings, and a name in the code.
  assert.deepEqual([undefined, 'data', 'log', 'code', 'captions'].map(loose => isSecret(2, 'opensesame', loose)), [true, true, false, false, false])
  assert.deepEqual([undefined, 'data', 'log', 'code', 'captions'].map(loose => isSecret(3, 'opensesame', loose)), [true, true, true, true, false])
  assert.deepEqual([undefined, 'data', 'code'].map(loose => [isSecret(3, 'ab', loose), isSecret(2, 'ab', loose)]), [[true, true], [true, false], [false, false]])
})

test('a sentence of the notes may name a secret, but not spell it', () => {
  for (const text of [`the ${P} is ${V}`, `${P}: ${V}`, `tool --${P} ${V}`, `パスワードは ${V} です`, `curl -u a:${V} http://h`]) assert.ok(hasSecret(text), text)
  for (const text of ['the token is read from DB_PASSWORD', 'InvalidToken = "AUTH-002" を返す', "'password' => 'required|string|min:8' で確かめる", 'react@18.2.0 の token', 'tool --password $DB_PASSWORD -p 8080', '画面の「Forgot password?」']) assert.ok(!hasSecret(text), text)
  assert.ok(hasSecret('it says hunter2x today', ['hunter2x']))
})

test('what stands behind the stars can be told from the untouched line', () => {
  assert.deepEqual(hiddenIn(`a: ${V} b: ${V}2 c`, 'a: **** b: **** c'), [V, V + '2'])
  assert.deepEqual([hiddenIn('a: word', 'a: ****'), hiddenIn('other', 'a: ****')], [[], []])
  assert.deepEqual(['postgres', 'admin1', 'hunter2x', 'correcthorsebattery', 'winter-sale-2'].map(isPeculiar), [false, false, true, true, true])
})

test('environment files give away only what cannot be an ordinary word', () => {
  const [a, b, c, d, e] = ['a', 'b', 'c', 'd', 'e'].map(name => name + V)
  const root = sandbox('inv-')
  put(root, '.env', `# old ${T}: ${a}\nAPI_${T.toUpperCase()}=${b} # since May\nDB_${P.toUpperCase()}=postgres\nJOB_${P.toUpperCase()}=correcthorsebattery\nURL=postgres://app:${c}@db/x\nLOGIN="${d}" # x\nREGION=ap-northeast-1\n#SMTP_PASS=${e}\n`)
  assert.deepEqual(knownSecrets([root + '/.env']).sort(), [a, b, c, d, e, 'correcthorsebattery'].sort())
})
