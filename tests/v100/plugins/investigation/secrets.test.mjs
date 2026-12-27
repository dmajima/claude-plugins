// What is hidden and what is left alone. Every value is put together here, so no scanner takes this file for a leak.
import assert from 'node:assert/strict'
import test from 'node:test'
import { hasSecret, hiddenParts, isPeculiar, knownSecrets, mask, maskPatch, valuesIn, veilRows } from '../../../../distributions/claude-code/investigation/scripts/ledger/mask.mjs'
import { hideValues, isEnvFile } from '../../../../distributions/claude-code/investigation/scripts/ledger/files.mjs'
import { isSecret, isWords, looksMade, secrecy } from '../../../../distributions/claude-code/investigation/scripts/ledger/secrets.mjs'
import { put, sandbox } from './helper.mjs'

const j = (...parts) => parts.join(''), V = j('Qx7', 'mK2', 'vR9', 'tB4'), P = j('pass', 'word'), T = j('to', 'ken'), S = j('sec', 'ret')
const fill = (text, value) => text.replaceAll('@V@', value).replaceAll('@P@', P).replaceAll('@PP@', P.toUpperCase()).replaceAll('@T@', T).replaceAll('@S@', S)
// Everything but the value stays as it was. A third text says what is left when that is not so.
// Beside the name of a password an ordinary word is hidden as well. It does not look like a secret, so only the rule for this way of writing can find it.
const hides = (rows, options = {}) => { for (const [path, text, left = text] of rows) for (const value of /@PP?@|Password|PASSWORD|PWD|パスワード/.test(text) && !options.made ? [V, 'opensesame'] : [V]) assert.equal(mask(fill(text, value), { path, ...options }), fill(left, '****'), `${path}: ${text} (${value})`) }
const leaves = (rows, options = {}) => { for (const [path, text] of rows) assert.equal(mask(fill(text, V), { path, ...options }), fill(text, V), `${path}: ${text}`) }

test('settings hide the value that follows a name', () => hides([
  ['app.yml', 'db_@P@: @V@ # production\nnext: 1\n'], ['app.yml', 'db_@P@: @V@ （本番）\n'], ['app.properties', 'db.@P@=@V@#x\n', 'db.@P@=@V@\n'], ['app.ini', '@P@ = @V@ ; note\n'], ['app.yml', '@P@：@V@\n'],
  ['compose.yml', '      DB_@PP@: ${DB_@PP@:-@V@}\n', '      DB_@PP@: ${DB_@PP@:-@V@}\n'], ['application.yml', '  @P@: ${DB_@PP@:@V@}\n'], ['compose.yml', 'environment:\n  - "DB_@PP@=@V@"\n'], ['app.yml', 'db_@P@: >-\n  @V@\nx: 1\n', 'db_@P@: >-\n@V@\nx: 1\n'],
  ['deploy.yaml', 'env:\n  - name: DB_@PP@\n    value: @V@\n  - name: LEVEL\n    value: info\n'], ['deploy.yaml', 'env:\n  - value: @V@\n    name: DB_@PP@\n'], ['deploy.yaml', '- name: DB_@PP@\n  value: "@V@"\n'],
  ['config/database.yml.erb', '  @P@: @V@\n'], ['app.yml.j2', 'db_@P@: @V@\n'], ['.my.cnf', '[client]\n@P@=@V@\n'], ['group_vars/all', 'db_@P@: @V@\n'], ['hosts', 'web1 ansible_@P@=@V@\n'], ['.kube/config', '  user:\n    @T@: @V@\n'],
  ['nginx.conf', '  proxy_set_header X-Api-Key @V@;\n'], ['nginx.conf', '  fastcgi_param DB_@PP@ @V@;\n'], ['.htaccess', 'SetEnv DB_@PP@ @V@\n'], ['shop.service', 'Environment=DB_@PP@=@V@\n'], ['Dockerfile', 'ENV DB_@PP@ @V@\n'], ['Dockerfile', 'RUN DB_@PP@=@V@ npm ci\n'], ['Procfile', 'web: DB_@PP@=@V@ node a.js\n'], ['Makefile', 'DB_@PP@ ?= @V@\n'], ['Dockerfile.prod', 'ENV DB_@PP@ @V@\n'], ['app.yml', 'conn: Server=db;User Id=sa;@P@=@V@;Encrypt=on\n']
]))

test('scripts and commands hide what is typed', () => hides([
  ['run.sh', 'export DB_@PP@=@V@\n'], ['run.sh', 'DB_@PP@=@V@ npm start\n'], ['bin/run', '#!/bin/sh\nDB_@PP@=@V@ npm start\n'], ['.bashrc', 'export DB_@PP@=@V@ LEVEL=info\n'], ['a.sh', 'tool --@P@ @V@ -v\n'], ['a.sh', 'tool --@P@=@V@ -v\n'], ['a.sh', 'aws configure set aws_secret_access_key @V@\n'], ['bin/deploy', '#!/bin/bash\nDB_@PP@=${DB_@PP@:-@V@}\n'], ['a.sh', 'DB_@PP@="@V@" npm start\n'], ['a.sh', 'curl -H "X-Api-Key: @V@" https://h/x\n'], ['a.sh', "curl -d '@P@=@V@&a=1' https://h/x\n"], ['a.sh', 'curl -d "{\\"@P@\\":\\"@V@\\"}" https://h/x\n'],
  ['a.sh', 'curl -u admin:@V@ https://h/x\n'], ['a.sh', 'curl --user admin:@V@ https://h/x\n'], ['a.sh', 'mysql -u root -p@V@ shop\n'], ['a.sh', 'sshpass -p @V@ ssh h\n'], ['a.sh', 'docker login -u app -p @V@ h\n'], ['a.sh', 'sqlplus app/@V@@ORCL @run.sql\n'], ['a.sh', 'echo "root:@V@" | chpasswd\n'],
  ['a.bat', 'set DB_@PP@=@V@\n'], ['a.bat', 'sqlcmd -S db -U sa -P @V@ -i a.sql\n'], ['a.bat', 'net use \\\\fs\\share @V@ /user:app\n'], ['a.ps1', 'Connect -Username sa -Password @V@\n'], ['a.ps1', 'Connect -Password "@V@"\n'], ['a.ps1', '$env:DB_@PP@ = "@V@"\n'], ['a.ps1', '$@P@ = ConvertTo-SecureString "@V@" -Force\n'],
  ['a.sql', "CREATE LOGIN a WITH PASSWORD = '@V@';\n"], ['a.sql', 'CREATE USER app IDENTIFIED BY @V@;\n'], ['a.sql', "SET PASSWORD FOR 'a' = PASSWORD('@V@');\n"]
]))

test('the settings of servers may begin with "<", part a name from its value by blanks, or stand in the middle of a line', () => {
  hides([['vhost.conf', '<VirtualHost *:80>\n  SetEnv DB_@PP@ @V@\n</VirtualHost>\n'], ['fluent.conf', '<match **>\n  @type x\n  @P@ @V@\n</match>\n'], ['client.ovpn', '<ca>\nx\n</ca>\n@P@ @V@\n'], ['redis.conf', 'port 6379\nrequire@P@ @V@ # note\n'], ['redis.conf', 'masterauth @V@\n'], ['redis.conf', 'requirepass @V@\n'], ['haproxy.cfg', '  user admin insecure-@P@ @V@\n'], ['.wgetrc', '@P@ @V@;\n'],
    ['a.yml', '<!-- x -->\n@P@: @V@\n'], ['app.log', '<13>Dec 25 app: @P@=@V@\n'], ['a.config', '<!--\n  DB_@PP@=@V@\n-->\n'], ['a.xml', '<a>\n  @P@: @V@\n</a>\n'], ['a.props', '<?xml version="1.0"?>\n<a>\n@P@=@V@\n</a>\n']])
  // An ordinary word is known by the way of writing only. In a file of settings the whole line is the value.
  for (const [path, row, shown] of [['redis.conf', 'masterauth opensesame', 'masterauth ****'], ['a.conf', 'aws_@S@_key opensesame;', 'aws_@S@_key ****;'], ['a.config', '@P@ = open sesame now', '@P@ = ****'], ['a.html', '<!-- @P@: opensesame -->', '<!-- @P@: **** -->']]) assert.equal(mask(fill(row, ''), { path }), fill(shown, ''), row)
  // XML and lists of settings hold sentences, files and choices as well.
  leaves([['a.data', '<?xml version="1.0"?>\n<a>\n  @P@: the word of the user\n</a>'], ['a.xml', '<a>\n  @P@: the word of the user\n</a>'], ['a.conf', 'ssl_@P@_file /etc/nginx/pw'], ['sshd_config', 'PasswordAuthentication yes\nPermitEmptyPasswords no'], ['a.conf', '@P@_encryption scram-sha-256'], ['a.conf', '# set the @P@ here'], ['a.txt', 'Password required\nPassword manager\n@T@ expired']])
})

test('a value in quotation marks goes on to the same mark, and one of YAML to a blank and "#"', () => {
  const odd = j('Xy7(k', 'L9,mQ;2p'), apostrophe = j("Kd7L'", 'm2Qp9'), hash = j('Zk4m', '#Q8tR'), bang = j('!QAZ', '2wsx')
  for (const [path, before, value, after] of [['a.sql', "CREATE USER 'app'@'%' IDENTIFIED BY '", odd, "';"], ['a.sql', 'ALTER USER app IDENTIFIED BY "', apostrophe, '";'], ['a.sql', "CREATE USER a IDENTIFIED WITH mysql_native_password BY '", odd, "';"], ['a.sql', 'CREATE USER app IDENTIFIED BY ', V, ' ACCOUNT UNLOCK;'], ['A.java', 'getConnection("jdbc:x", "app", "', apostrophe, '")'], ['a.sql', "EXEC sp_addlogin 'app', '", odd, "'"], ['a.ps1', 'ConvertTo-SecureString "', apostrophe, '" -AsPlainText'], ['A.cs', 'new NetworkCredential("app", "', odd, '")'],
    ['deploy.yml', `- name: DB_${P.toUpperCase()}\n  value: `, hash, ' # since May'], ['deploy.yml', '- value: ', hash, `\n  name: DB_${P.toUpperCase()}`], ['a.json', `{ "${P}": "`, bang, '" }'], ['web.config', `<${P}>`, bang, `</${P}>`], ['a.yml', 'url: postgres://app:', bang, '@db/shop']]) assert.equal(mask(before + value + after, { path }), before + '****' + after, before)
  leaves([['a.yml', '@P@: !Ref DbSecretName'], ['a.yml', '@P@: !Sub "${Stack}-db"'], ['a.yml', '@P@: !vault |'], ['a.yml', '@P@: !reference [.base, x]']])
})

test('an entry of a list is no heading of a table', () => {
  leaves([['main.tf', 'ignore_changes = [\n  @P@,\n  engine_version,\n  allocated_storage,\n]'], ['a.sql', 'select\n  id,\n  @P@,\n  created_at,\n  updated_at\nfrom users'], ['a.txt', '@P@,\nengine_version,\n']]); hides([['a.csv', 'name,@P@\nbob,@V@\n'], ['a.csv', '@P@,name\n@V@,bob\n']])
  // Neither is a sentence with commas in it.
  leaves([['a.txt', 'The @P@, as the user has given it, is checked\nfirst, second, third']]); assert.equal(mask(`| ${P} | opensesame |`, { path: 'a.log', people: true }), `| ${P} | **** |`)
})

test('a manual that somebody handed over is read like one of the repository, and the lines of a log are not', () => {
  const rows = [['ops.md', '| 項目 | 値 | 備考 |\n| --- | --- | --- |\n| 管理者パスワード | @V@ | 本番 |\n'], ['ops.md', '**Password:** @V@\n'], ['ops.md', '**API Key** (staging): @V@\n'], ['ops.md', '```yaml\n- name: DB_@PP@\n  value: @V@\n```\n'], ['app.yml', '@P@: |\n  @V@\n', '@P@: |\n@V@\n'], ['page.html', '<b>Password:</b> @V@\n']]
  hides(rows, { made: true, people: true }); hides([...rows, ['page.html', '<pre>@P@=@V@</pre>\n']], { made: true })
  for (const path of ['app.log', 'app.txt', 'catalina.out', 'app.log.1', 'access']) assert.match(mask(`${P}: must be changed by bob`, { path, people: true }), / be changed by bob$/, path)
})

test('lists of passwords, memos and requests hide every value, and a table of types hides none', () => {
  const [a, b] = [V, j('open', 'sesame')]
  for (const [path, before, after] of [['a.yml', '@P@s: [X, Y]', '@P@s: [****, ****]'], ['a.yml', 'admin_@P@s:\n  - X\n  - "Y"\n  - name: Z', 'admin_@P@s:\n  - ****\n  - "****"\n  - name: Z'], ['a.js', 'const @P@s = ["X", \'Y\', other, get("z")]', 'const @P@s = ["****", \'****\', other, get("z")]'], ['a.md', '| @P@ |\n|---|\n| X |\n| Y |', '| @P@ |\n|---|\n| **** |\n| **** |'],
    ['memo.txt', 'ユーザー名　admin\nパスワード　X\n・パスワード　Y', 'ユーザー名　admin\nパスワード　****\n・パスワード　****'], ['memo.txt', 'DB_USER\tadmin\nDB_@PP@\tX\n@P@\tY', 'DB_USER\tadmin\nDB_@PP@\t****\n@P@\t****']]) for (const [x, y] of [[a, b], [b, a]]) assert.equal(mask(fill(before, '').replace('X', () => x).replace('Y', () => y), { path }), fill(after, ''), before)
  for (const [path, row, shown] of [['a.sh', `curl -H "Authorization: Bearer ab12cd7" https://x.example/`, 'curl -H "Authorization: Bearer ****" https://x.example/'], ['a.js', "fetch(u, { headers: { 'Authorization': 'Token 62787528974' } })", "fetch(u, { headers: { 'Authorization': 'Token ****' } })"]]) assert.equal(mask(row, { path }), shown)
  leaves([['a.md', '| Parameter | Type |\n| --- | --- |\n| @P@ | SecureString |\n| @T@ | Uint8Array |'], ['a.md', '| 列 | 型 | 必須 |\n|---|---|---|\n| @P@ | VARCHAR2(255) | YES |'], ['a.py', '@S@s = (variables.get(name, "") for name in SECRETS)'], ['a.py', '@S@s = [item for item, compiled in found]'], ['a.sh', 'curl -H "Authorization: Bearer $TOKEN" https://x.example/'], ['a.js', 'headers.Authorization = `Bearer ${token}`'], ['a.yml', '@T@s: [read, write]'], ['a.txt', 'パスワード string\nパスワード VARCHAR(20)']])
})

test('a name is known however its words are written together, and other words that end alike are none', () => {
  for (const [level, names] of Object.entries({
    3: ['DB_PW', 'login_pw', 'userPw', 'db.pw', 'dbpass', 'sshpass', 'storePass', 'str' + 'PassWord', 'pass_word', 'passPhrase', 'PASS_PHRASE', 'PASS' + 'WORD_ADMIN', P + '_confirmation', S + '-string', 'シークレットキー', 'パスフレーズ', 'パスワード', '合言葉', 'ＰＷ'],
    2: ['ENCRYPT_KEY', 'aesKey', 'cipher_key', 'sign_key', '認証キー', '暗号化キー', 'ライセンスキー', 'api key'], 0: ['bypass', 'compass', 'surpass', 'keypad', 'primary_key', 'sort_key', 'pwa', 'PWD', 'キー', P + '_file', P + 'Length'] })) for (const name of names) assert.equal(secrecy(name), Number(level), name)
})

test('a value is hidden when a function gets it, when it goes on below, and when it is typed into a field', () => {
  hides([
    ['a.php', "'@P@' => Hash::make('@V@'),"], ['a.php', "'@P@' => static::$@P@ ??= Hash::make('@V@'),"], ['a.php', "$user->setPassword($hasher->hashPassword($user, '@V@'));"], ['a.js', "@P@: await bcrypt.hash('@V@', 10),"], ['a.ts', "const @P@ = await hash('@V@', 12)"], ['a.rb', "@P@_digest: BCrypt::Password.create('@V@')"],
    ['A.java', '.@P@(passwordEncoder().encode("@V@"))'], ['A.cs', 'Password = new SecureString("@V@")'], ['a.go', 'Password: aws.String("@V@"),'], ['A.java', 'new Credentials("app", "@V@")'], ['a.py', '@P@ = \\\n    "@V@"'], ['a.sql', "INSERT INTO users (name, @P@) VALUES ('bob', crypt('@V@', gen_salt('bf')));"], ['a.sql', "UPDATE users SET @P@ = MD5('@V@') WHERE id = 1;"],
    ['a.sql', "MERGE INTO users USING dual ON (id = 1) WHEN NOT MATCHED THEN INSERT (id, @P@) VALUES (1, '@V@');"], ['a.sql', 'COPY public.users (id, name, @P@) FROM stdin;\n1\tbob\t@V@\n2\teve\t@V@\n\\.\nselect 1;'],
    ['a.kts', '@P@.set("@V@")'], ['a.ts', "await page.fill('#@P@', '@V@')"], ['a.js', "cy.get('#@P@').type('@V@')"], ['a.js', "document.getElementById('@P@').value = '@V@'"], ['a.py', 'driver.find_element(By.ID, "@P@").send_keys("@V@")'], ['a.jsx', '<Input type="@P@" defaultValue="@V@" />'],
    ['a.yaml', 'args: ["--user", "app", "--@P@", "@V@"]'], ['a.yaml', 'args:\n  - --@P@\n  - @V@\n  - --verbose'], ['a.json', '"args": ["--@P@", "@V@"],'], ['a.yaml', '@P@: {{ .Values.db.@P@ | default "@V@" | b64enc }}'], ['a.xml', '<Administrator@P@><Value>@V@</Value></Administrator@P@>'],
    ['a.sh', 'curl -X POST \\\n  -u deploy:@V@ \\\n  https://ci.example.com/job'], ['a.md', '```bash\nmysql -h db1 \\\n  -u root \\\n  -p@V@ \\\n  shop\n```'], ['a.ps1', 'docker login `\n  -u app `\n  -p @V@ registry.example.com'], ['a.bat', 'sqlcmd -S db ^\n  -U sa ^\n  -P @V@'], ['Dockerfile', 'RUN sshpass \\\n  -p @V@ ssh web1'],
    ['a.sh', 'aws ssm put-parameter --name /db/x --value "@V@" --type SecureString'], ['a.sh', 'gh secret set DB_X --body "@V@"'], ['a.sh', 'expect "@P@:"\nsend "@V@"'], ['a.md', 'Log in as `admin` / `@V@` at https://stg.example.com'], ['a.md', 'ログイン情報は `admin` / `@V@`']
  ])
  // What the function is given may also be the place of the secret, the name of a kind, or another field.
  leaves([['a.js', "@P@: await getPassword('shop-db-main')"], ['a.js', "@P@: Buffer.from(@P@, 'utf8').toString('base64')"], ['a.py', '@P@ = @P@.encode("latin1")'], ['a.py', '@P@ = hashlib.new("sha256")'], ['a.ts', "await page.fill('#name', 'sunflower')"], ['a.ts', "expect(@P@).toBe(form.value)"], ['a.yaml', 'args: ["--user", "sunflower"]'], ['a.yaml', 'args:\n  - --@P@-file\n  - /run/db'],
    ['a.md', 'python run.py -t http \\\n  -u https://example.com/mcp'], ['a.md', 'Log in or sign up with `name` or `mail`'], ['a.md', 'ログイン確認とコンソールの操作（`TC-01` / `TC-02`）'], ['a.txt', 'd_.*\t\tPOSIX, dirent.h\npw_.*\t\tPOSIX, pwd.h\nsa_.*\t\tPOSIX, signal.h'], ['a.sql', "INSERT INTO logs (id, name) VALUES (1, MD5('sunflower'));"]])
})

test('names in a list, other fields and other options are no value, and which name it is may stand in brackets', () => {
  leaves([['a.md', 'ログインは `checkAccount`、`issueSessionTicket` の順に呼ぶ。'], ['a.md', 'Log in with `email`, `username` or `phone`'], ['a.md', 'ログインは `LoginController` / `AuthenticationService` が担当する'], ['a.js', "document.getElementById('@P@').setAttribute('aria-invalid', 'true')"], ['a.js', "const hidden = ['--@P@', '--username', '--host']"],
    ['a.sh', 'aws ssm put-parameter --name /shop/region --value ap-northeast-1 --type String'], ['a.md', 'Take it from the Secret `shop-db` of the cluster'], ['web.config', '<assembly name="System.IdentityModel.Tokens.Jwt" publicKeyToken\x3d"31bf3856ad364e35" culture="neutral" />'], ['a.log', "Could not load file or assembly 'System.IdentityModel.Tokens.Jwt, Version=5.0.0.0, Culture=neutral, PublicKeyToken=31bf3856ad364e35'"], ['a.log', '{"message":"@T@ issued","userId":"u-8f3a91c2","requestId":"3f2a9c1e-7b4d-4e8a-9c0f-5d6e7f8a9b0c"}']], {})
  assert.equal(mask(fill('{"message":"@T@ issued","requestId":"req-8f3a91c2","@T@":"@V@"}', V), { path: 'a.log', people: true }), fill('{"message":"@T@ issued","requestId":"req-8f3a91c2","@T@":"****"}'))
  hides([['a.md', '| 項目 | 値 |\n|---|---|\n| パスワード（本番） | @V@ |'], ['a.csv', 'ID,氏名,パスワード（初期）\n1,bob,@V@'], ['a.yml', 'WEBHOOK_@S@: https://chat.example.com/hooks/@V@@V@', 'WEBHOOK_@S@: @V@'], ['A.java', 'driver.findElement(By.id("@P@")).sendKeys("@V@");'], ['a.tsx', "await user.type(screen.getByLabelText('Password'), '@V@')"], ['a.rb', "fill_in '@P@', with: '@V@'"], ['a.sh', 'tool --@P@ \\\n  @V@ --verbose'], ['a.java', '.accessTokenSecret("@V@")']].map(([path, text, left]) => [path, text, ...(left ? [left] : [])]))
  // A name that may stand for the secret itself frees nothing.
  hides([['a.log', '{"message":"@P@ changed","new":"@V@"}'], ['a.log', '{"message":"@P@ changed","to":"@V@","userId":"7"}'], ['a.log', '{"msg":"@T@ issued","jwt":"@V@"}'], ['a.log', '{"msg":"@T@ issued","id":"@V@"}'], ['a.log', '{"msg":"@T@ issued","@T@_id":"@V@"}'], ['a.md', 'The Secret `q7x2-mk29-vr93-tb48` and `x`', 'The Secret `****` and `x`'], ['a.md', 'Secret: `@V@`'], ['a.bat', 'psexec \\\\web01 -u admin -p @V@ cmd'], ['a.md', 'The @P@ is as follows: "@V@"'], ['a.md', "API @T@, valid until May: '@V@'"], ['a.ts', "check(@P@, { expected: '@V@' })"], ['a.py', 'reset_@P@(user, {"new": "@V@"})'], ['a.log', "sql: select @T@ from t -- found: '@V@'"]], { made: true })
  // An address tells a place, unless a part of it is long and looks generated.
  leaves([['a.yml', 'WEBHOOK_@S@: https://login.example.com/realms/shop-production-environment'], ['a.md', 'WEBHOOK_@S@: https://example.com/v2/a1b2c3d4e5f6'], ['a.yml', 'WEBHOOK: https://chat.example.com/hooks/@V@@V@']])
  leaves([['a.log', '{"msg":"@T@ issued","traceId":"8f3a91c27b4d4e8a","order_id":"o-7b4d4e8a","version":"build-7c9f1ab2","commitSha":"8f3a91c27b4d4e8a"}'], ['a.log', '@T@ refresh failed trace_id=8f3a91c27b4d4e8a']], {})
  assert.equal(secrecy('(' + P + ')'), 3); assert.equal(secrecy('（パスワード）'), 0); assert.equal(secrecy('Password (staging)'), 3)
})

test('words that point at the value hide what stands behind them, or alone on the next line', () => {
  const both = ['a.md', 'a.txt', 'inputs/mail.eml']
  hides(both.flatMap(path => ['パスワードは次のとおり: @V@', 'パスワードは以下です。\n@V@', '新しいパスワードはこちらです → @V@', 'パスワード（検証用）は以下のとおりです。\n\n    @V@\n\n以上', 'パスワードは下記\n```\n@V@\n```', 'The @P@ is as follows:\n\n> @V@', 'The @P@ for staging is below.\n- `@V@`'].map(text => [path, text])))
  hides(both.flatMap(path => ['トークンは次の値: `@V@`', 'API キーは次のものを使う。`@V@`', 'パスワードには @V@ を設定', 'パスワードについては @V@ を使ってください', 'パスワード（初期値は @V@）', 'New @P@ → @V@', 'Please use @V@ as the new @P@', 'Password:\n\n@V@', 'Enter this @P@ below:\n@V@'].map(text => [path, text])), { made: true })
  leaves(['パスワードは以下の条件を満たすこと。\n\n- 8 文字以上', 'トークンの取得方法は以下のとおり。\n\n`getToken()`', 'パスワードの設定は以下のとおり。\nhttps://example.com/docs/password', 'トークンは以下のとおり。\n\nAuthorization', 'Enter your password here.\n\nContinue', 'Password:\n\nLogin', 'The password is as follows:\n\nstring', 'パスワードには SHA-256 を使用する', 'パスワードについては bcrypt を使う', 'トークンとして JWT を使う', 'トークン → refreshToken()', 'トークンについては RFC6750 を参照', 'Use bcrypt as the password hash', 'token → user'].flatMap(text => both.map(path => [path, text])))
  hides([['a.yml', '@P@:\n  @V@\n'], ['inputs/a.log', 'Password:\n\n\n@V@\n']], { made: true }); leaves([['a.js', '// パスワードは以下\nbreak;'], ['a.md', 'Password:\n\n\n\n\n@V@\n'], ['a.md', 'Password:']])
  // Only what stands alone there is the value.
  const next = mask(fill('パスワードは以下です。\n\n次の行に続く @V@ を見る\n', V), { path: 'a.md' }); assert.ok(next.includes(V))
})

test('tickets, memos and what a program prints hide a value behind every kind of label', () => {
  const told = row => mask(fill(row, V), { path: 'a.log', people: true })
  for (const row of ['API Key: @V@', 'Secret Access Key: @V@', '**API Key:** @V@', '**API Key**: @V@', '**Password:** @V@', '    [@P@] => @V@', '["@P@"]=> string(12) "@V@"', 'パスワード（初期）: @V@', '認証キー：@V@', 'ＰＷ：@V@', "@P@: '@V@'"]) { assert.equal(told(row), fill(row, '****'), row); assert.ok(hasSecret(fill(row, V)), row) }
  for (const row of ['API Key: rotate it', 'the key: 12 items', '**Note:** see below']) assert.equal(told(row), fill(row, V)); assert.ok(!hasSecret('API Key: rotate it every month'))
})

test('a column is known below a title, behind a comma too many, and far below its name', () => {
  hides([['a.csv', 'Users 2026-12\nid,name,@P@\n1,bob,@V@'], ['a.csv', 'id,address,@P@\n1,"1-2, Chuo",@V@\n3,x']])
  // Where a comma without quotation marks stands, nobody can tell. One cell too many is hidden then.
  assert.equal(mask(fill('id,address,@P@\n2,1-2, Chuo,@V@', V), { path: 'a.csv' }), fill('id,address,@P@\n2,1-2, ****,****'))
  const rows = (from, line) => Array.from({ length: 5 }, (_, i) => line(from + i)).join('\n'), below = (head, line, path = 'a.txt') => mask(rows(600, line), { path, people: true, head })
  assert.equal(below(fill('id  name  @P@\n--- ----- ------------'), n => `${n} bob   ${V}`), rows(600, n => `${n} bob   ****`)); assert.equal(below(fill('| id | name | @P@ |\n|---|---|---|'), n => `| ${n} | bob | ${V} |`), rows(600, n => `| ${n} | bob | **** |`)); assert.equal(below(fill('Users\nid,name,@P@'), n => `${n},bob,${V}`, 'a.csv'), rows(600, n => `${n},bob,****`))
  // One column alone, and a title that has a line below it
  hides([['a.txt', '@P@\n--------\n@V@\n@V@\n(2 rows)'], ['a.txt', 'id  name  @P@\n--- ----- ------------\n1   bob   @V@\n']]); leaves([['a.md', 'The @P@\n-------\nIt is kept in the vault.\nAsk them.'], ['a.md', '@P@\n--------\nkept\n'], ['a.txt', '@P@\n--------\nIt is kept in the vault.\nAsk'], ['a.txt', 'The @P@\n-------\nIt is kept.\nAsk']])
  assert.equal(below('id  name  mail\n--- ----- ------------', n => `${n} bob   sunflower`), rows(600, n => `${n} bob   sunflower`))
})

test('where a request goes, where a secret lies, and what was said to be missing stay readable', () => {
  leaves([['default.conf', '  proxy_pass http://app-server-01:8080;\n  fastcgi_pass php:9000;\n  fastcgi_pass unix:/run/php8.2-fpm.sock;\n  uwsgi_pass django1;\n  grpc_pass grpc://x1:50051;'], ['httpd.conf', 'ProxyPass /api http://app-server-01:8080/api'], ['a.yml', 'proxy_pass: http://app-server-01:8080\n@T@: https://idp.example.com/oauth/token'],
    ...['getSecret("shop-db-password")', 'client.getSecretValue("prod/shop/db")', "config.get_secret('db-main-password')", 'fetchToken("my-app")', 'this.vault.readPassword("shop-db-password")'].map(row => ['a.js', row])])
  hides([['default.conf', '  proxy_pass http://bob:@V@@app:80;'], ['default.conf', '  auth_pass @V@;'], ['a.yml', 'proxy_pass: @V@'], ['a.js', 'getSecret("@V@")'], ['a.php', "$proxy_pass = '@V@';"], ['a.md', '[file](https://b.example.com/x?X-Amz-Signature=@V@&a=1)']])
  const log = row => mask(fill(row, V), { path: 'a.log', people: true }); for (const row of ["denied for user 'forge'@'localhost' (using @P@: NO)", "denied for user 'forge'@'localhost' (using @P@: YES)", 'Login(user=bob, @P@=null)', '{user=bob, @T@=null}', 'sold 4527653319960, 4901234567894 and 14527653319967']) assert.equal(log(row), fill(row, V))
  assert.deepEqual([log('Login(user=bob, @P@=@V@)'), log('Login(user=bob, @P@=sunflower)'), log('card 378282246310005, 4111-1111-1111-1111')], [fill('Login(user=bob, @P@=****)'), fill('Login(user=bob, @P@=****)'), 'card ****, ****'])
  // The scope of a commit is no name. One word behind it may still be the value.
  const subject = row => mask(fill(row, V), { people: true, subject: true }); for (const row of ['@P@: allow symbols', 'fix(@T@): refresh when expired', '@S@: rotate them weekly']) assert.equal(subject(row), fill(row, V)); assert.deepEqual([subject('@P@: sunflower'), subject('@P@: @V@ is known')], [fill('@P@: ****'), fill('@P@: **** is known')])
})

test('a name in the next sentence, in a round of a program and in a report of tests stays readable', () => {
  for (const path of ['a.md', 'a.txt', 'a.yml', 'a.log', 'a.js', 'a.py', 'a.sh']) leaves(['All tests must pass. `runAll2` starts them.', 'an empty list must never pass. `p0NoTests` lists the rules', 'It checks the @P@. `login2` asks for it.', 'Every request needs a @T@. `getUser1` reads it.', 'In the second pass: `bind2x` finds the names', 'PASS src/order/a1B2c3.test.js', 'PASS\tsrc/order/a1B2c3.test.js\t0.3s', '@P@は必須です。`login2` を呼びます。'].map(row => [path, (path === 'a.js' ? '// ' : /py|sh|yml/.test(path) ? '# ' : '') + row]))
  // The end of a sentence does not hide a value that stands in its own.
  hides([['a.md', 'The @P@ is `@V@`. `login2` asks for it.'], ['a.md', 'The pass: `@V@`'], ['a.txt', 'PASS: @V@']])
})

test('notes about a login hide the word that they give away', () => {
  hides([['a.txt', 'DB @P@: @V@\n'], ['memo', 'DB @P@ = @V@\n'], ['a.log', '管理画面 @P@: @V@\n'], ['a.txt', '「@P@: @V@」\n'], ['a.txt', 'Staging @P@: @V@ (since May)\n'], ['a.txt', '@P@(staging): @V@\n'], ['a.txt', '1) @P@: @V@\n'], ['a.md', 'key/@S@: @V@\n'], ['memo', 'パスワードは @V@ です\n']])
  leaves([['a.txt', 'src/auth/@T@: JwtParser'], ['a.md', 'docs/@P@: Overview of the rules'], ['a.log', 'Reset @P@: see the wiki'], ['a.txt', 'Password policy: 12 letters'], ['a.yml', '@P@: *shared'], ['a.txt', 'Enter @P@:']])
  for (const word of [V, j('open', 'sesame')]) for (const [path, both] of [['a.txt', 'ログイン/パスワード'], ['a.log', 'ID/PW'], ['memo', 'User / ' + P]]) assert.ok(!mask(`${both}: admin/${word}`, { path }).includes(word), both)
  // In Markdown the same notes may stand between marks for code.
  hides([['a.md', '```\n| @P@ | @V@ |\n```\n'], ['a.md', '```\nパスワードは @V@ です\n```\n'], ['a.md', '~~~text\nDB_@PP@=@V@\n~~~\n']])
})

test('a line hides its value whatever stands above it, below it or in front of it', () => {
  // A word that stands where a value could stand is the name of the next pair: "token:", and "password": "…" in the next line.
  const word = j('planet-', 'summer-', 'stone'), rows = ['@P@: @V@', '"@P@": "@V@",', "@P@ = '@V@'", 'DB_@PP@=@V@', '<@P@>@V@</@P@>', '- @P@: @V@', '// @P@: @V@', '| @P@ | @V@ |', 'パスワードは @V@ です', 'mysql -u root -p@V@ shop', '<add key="@P@" value="@V@" />', "'@P@' => '@V@',", 'Server=db;Uid=a;Pwd=@V@;', 'postgres://app:@V@@db/shop', "define('DB_@PP@', '@V@');", "$p = getenv('DB_@PP@') ?: '@V@';", 'private String @P@ = "@V@";']
  const others = ['@P@:', '@T@:', '@T@ =', '```', '/*', '"""', '<!--', '|', '@P@: |', 'name: @P@', 'user,@P@', '`', "'", '"', '{', '${', '#', '"@P@"', '"@P@",', '"@P@":', '"type": "@P@",', '@S@ = foo(', 'cat <<EOF', '[client]', '<VirtualHost *:80>', '<?php', '| @P@ |', '\\', 'create user a identified by']
  let tried = 0
  for (const path of ['a.yml', 'a.js', 'a.md', 'a.txt', 'a.json', 'a.cs', 'a.php', 'a.conf', 'a.unknown']) for (const row of rows) {
    const line = fill(row, word); if (mask(line, { path }).includes(word)) continue
    for (const other of others) for (const last of ['', other]) { tried++; assert.ok(!mask(fill([other, '@@', last].join('\n'), '').replace('@@', () => line), { path }).includes(word), `${path}: ${other} | ${row}`) }
    for (const front of ['"@T@", ', "'@P@' ", '} ', '; ']) if (!/^(?:[-|*#]|\/\/|\w+[:=] ?@V@|パ)/.test(row)) { tried++; assert.ok(!mask(fill(front, '') + line, { path }).includes(word), `${path}: ${front}${row}`) }
  }
  assert.ok(tried > 5000, String(tried))
})

test('names in Japanese hide their values in the same places', () => {
  hides([['a.json', '{ "パスワード": "@V@", "名前": "taro" }\n'], ['a.md', '- **パスワード**: @V@\n'], ['a.md', '- **パスワード:** @V@\n'], ['a.md', '- 【パスワード】@V@\n'], ['a.txt', '管理画面のパスワードは @V@ です。\n'], ['a.txt', 'パスワードは、「@V@」です。\n'], ['a.txt', '管理者のパスワードを @V@ に変更した。\n'], ['a.html', '<p>パスワードは @V@ です。</p>\n'],
    ['a.sql', "INSERT INTO 利用者 (氏名, パスワード) VALUES ('太郎', '@V@');\n"], ['a.xml', '<利用者><氏名>太郎</氏名><パスワード>@V@</パスワード></利用者>\n'], ['a.txt', 'The @P@ is "@V@" now.\n']])
  leaves([['a.txt', 'パスワードは必須です。\nThe @P@ is wrong.\n'], ['a.html', '<p>パスワードは8文字以上です。</p>\n<td>パスワード</td><td>必須</td>\n'], ['a.md', '| 項目 | 物理名 | 型 |\n|---|---|---|\n| パスワード | login_pw | varchar |\n']])
})

test('a name and its value may stand in elements, columns and cells of their own', () => {
  hides([['hive-site.xml', '<property>\n  <name>javax.jdo.option.Connection@P@</name>\n  <value>@V@</value>\n</property>\n<property>\n  <name>hive.port</name>\n  <value>10000</value>\n</property>\n'], ['web.xml', '<param-name>db_@P@</param-name>\n<param-value>@V@</param-value>\n'], ['web.xml', '<env-entry-name>db.@P@</env-entry-name>\n<env-entry-type>java.lang.String</env-entry-type>\n<env-entry-value>@V@</env-entry-value>\n'], ['a.xml', '<name>db.@P@</name>\n<!-- shop -->\n<value><![CDATA[@V@]]></value>\n'],
    ['a.csv', 'id;name;@P@\n1;taro;@V@\n2;"a;b";@V@\n'], ['a.md', '| 名前 | 値 | 環境 |\n|---|---|---|\n| DB_@PP@ | @V@ | production |\n'], ['a.md', '| 環境 | 名前 | 値 |\n|---|---|---|\n| production | DB_@PP@ | @V@ |\n'], ['a.md', '| 名前 | 環境 | 値 |\n|---|---|---|\n| DB_@PP@ | production | @V@ |\n'], ['a.md', '| DB_@PP@ | @V@ |\n']])
  // In a wider table without such a heading only a value that nobody writes by hand counts.
  hides([['a.md', '| DB_@PP@ | production | @V@ |\n']]); leaves([['a.md', '| DB_@PP@ | production | required |\n']])
  const wide = (name, rows) => `id          name       ${name.padEnd(20)} note\n----------- ---------- -------------------- ----\n${rows.join('\n')}\n\n(2 rows affected)\n`
  hides([['result.txt', wide('@P@', ['1           taro       @V@            ok', '2           太郎       @V@            ok', '3           太郎         @V@            ok'])], ['ps.txt', 'Name @P@ Role\n---- -------- ----\ntaro @V@ admin\n'], ['app.log', 'data: id;name;@P@\nid;name;@P@\n1;taro;@V@\n']], { people: true }); leaves([['result.txt', wide('role', ['1           taro       @V@            ok'])]], { people: true })
  leaves([['a.txt', 'Steps\n---- ----\nreset the @P@ of the user\n']])
})

test('what a program has hidden, and the public name of an assembly, stay as they are', () => {
  leaves([['app.log', '"@P@"=>"[FILTERED]" @T@=[Filtered] @S@: (hidden)\n']], { people: true }); leaves([['web.config', '<assemblyIdentity name="x" publicKeyToken\x3d"b03f5f7f11d50a3a" />\n<add name="x" type="y, PublicKeyToken=31bf3856ad364e35" />\n']])
  hides([['app.log', '@P@ for user5 is now @V@\n'], ['app.log', '@P@ of the account was reset to @V@\n']], { people: true, made: true }); leaves([['app.log', '@P@ reset for user12345 failed\n']], { people: true })
  hides([['a.cs', '/*\n  @P@: @V@\n  note\n*/\nvar a = 1;\n']], { made: true })
})

test('a password that is typed into a command is hidden, even when it is an ordinary word', () => {
  for (const text of ['curl -u admin:@V@ https://h/x', 'mysql -u root -p@V@ shop', 'sshpass -p @V@ ssh h', 'docker login -u app -p @V@ h', 'sqlcmd -S db -U sa -P @V@ -i a.sql', 'sqlplus app/@V@@ORCL @run.sql', 'echo "root:@V@" | chpasswd', 'net use \\\\fs\\share @V@ /user:app', 'psql postgres://app:@V@@db/shop'])
    for (const path of ['a.sh', 'a.md', 'a.py']) assert.equal(mask(text.replace('@V@', 'letmein'), { path }), text.replace('@V@', '****'), `${path}: ${text}`)
  assert.equal(mask('CREATE USER app IDENTIFIED BY letmein;', { path: 'a.sql' }), 'CREATE USER app IDENTIFIED BY ****;')
  leaves([['a.sh', 'docker run -p 3306:3306 mysql'], ['a.sh', 'mysql -h db -P 3306 shop'], ['a.sh', 'curl -u "$USER:$PASS" http://h'], ['a.sh', 'ssh -p 22 h']])
})

test('code hides values in quotation marks, however they reach the name', () => hides([
  ['a.cs', 'var @P@ = "@V@";'], ['a.cs', 'var @P@ =\n    "@V@";'], ['a.cs', 'var @P@ = $@"@V@";'], ['a.py', '@P@ = f"@V@"'], ['a.kt', 'val @P@: String = "@V@"'], ['a.rs', 'const API_KEY: &str = "@V@";'], ['a.go', 'const @P@ string = "@V@"'], ['a.vb', 'Const DB_@PP@ As String = "@V@"'],
  ['a.php', "define( 'DB_@PP@', '@V@' );"], ['a.php', "'@P@' => env('DB_@PP@', '@V@'),"], ['a.py', 'x = os.environ.get("DB_@PP@", "@V@")'], ['a.js', "const x = process.env.DB_@PP@ || '@V@'"], ['a.java', 'ds.setPassword("@V@");'], ['a.java', '@Value("${db.@P@:@V@}") String p;'], ['a.gradle', "storePassword '@V@'"], ['a.cs', 'if (@P@.Equals("@V@")) return;'],
  ['a.js', "run('tool --@P@=@V@ x')"], ['a.js', "run('tool --api-@T@ @V@ x')"], ['a.js', "run('tool @P@=@V@ x')"], ['a.js', "send('Proxy-@P@: @V@')"], ['a.cs', 'new NetworkCredential("app", "@V@")'], ['a.cs', 'client.Headers.Add("X-Api-Key", "@V@");'], ['a.php', "['X-Api-Key: @V@']"], ['a.js', "{ 'X-Api-Key': '@V@' }"], ['a.js', "f('https://h/x?a=1&api_key=@V@')"],
  ['a.cs', '"Server=db;User Id=sa;Password=@V@;"'], ['a.py', '"host=db user=app @P@=@V@ dbname=shop"'], ['a.py', '"postgres://app:@V@@db/shop"'], ['a.py', '"postgres://app:@V@@x@db/shop"', '"postgres://app:@V@@db/shop"'], ['a.go', '"app:@V@@tcp(db:3306)/shop"']
]))

test('XML, JSON and lists of names hide the value that belongs to the name', () => hides([
  ['web.config', '<add key="Db@P@" value="@V@" />'], ['web.config', '<add value="@V@" key="Db@P@" />'], ['web.config', "<add key='Db@P@' value='@V@' />"], ['web.config', '<add key="Db@P@" lockItem="true" value="@V@" />'], ['web.config', '<add value="@V@" lockItem="true" key="Db@P@" />'], ['web.config', '<network host="h" @P@="@V@" />'], ['a.json', '{ "apiKey": "@V@" }'], ['a.xml', '<@P@>@V@</@P@>'], ['Info.plist', '<key>ApiToken</key>\n<string>@V@</string>'], ['a.config', '<setting name="Api@T@" x="1">\n  <value>@V@</value>\n</setting>'],
  ['a.json', '{ "Db": { "Password": "@V@" } }'], ['a.json', '{ "name": "DB_@PP@", "value": "@V@" }'], ['a.json', '[{ "ParameterKey": "DB@P@", "ParameterValue": "@V@" }]'], ['a.json', '[{ "Value": "@V@", "Key": "DB_@PP@" }]'], ['a.tf', 'variable "db_@P@" {\n  type = string\n  default = "@V@"\n}']
]))

test('the settings of a connection hide the password, however its name is written', () => hides([
  ['web.config', '<add name="Main" connectionString="Driver={SQL Server};Server=db1;UID=sa;PWD=@V@;Database=shop" />'], ['conn.asp', 'conn.Open "Provider=SQLOLEDB;Data Source=db1;User ID=sa;PWD=@V@;"'], ['Db.vb', 'Dim cs As String = "DSN=shop;UID=sa;PWD=@V@"'], ['odbc.ini', 'PWD = @V@\n'], ['appsettings.json', '{ "ConnectionStrings": { "Main": "Server=db1;UID=sa;PWD=@V@;" } }'], ['app.yml', 'conn: "Driver=x;Server=db1;UID=sa;PWD=@V@"\n'], ['app.udl', 'Provider=SQLOLEDB.1;Password=@V@;User ID=sa\n'], ['shop.dsn', 'PASSWORD=@V@\n'],
  ['web.config', '<add name="M" connectionString\x3d"Server=db1;Password=a&amp;b@V@;Database=x" />', '<add name="M" connectionString="Server=db1;Password=****;Database=x" />'], ['a.cs', "\"Server=db1;Password='a;b@V@';Database=x\"", "\"Server=db1;Password='****';Database=x\""],
  ['Db.java', 'String url = "jdbc:oracle:thin:scott/@V@@//db1:1521/orcl"; // PWD'], ['Db.java', 'DriverManager.getConnection("jdbc:mysql://db1/shop", "root", "@V@"); // PWD'], ['a.php', "mysqli_connect('h', 'root', '@V@', 'shop'); // PWD"], ['a.php', "new PDO($dsn, 'root', '@V@') // PWD"], ['a.sql', "EXEC sp_addlogin 'app', '@V@' -- PWD"], ['a.sql', "EXEC sp_addlogin @loginame = N'app', @passwd = N'@V@' -- PWD"]
]))

test('a sign inside a value leaves none of it readable', () => {
  const signs = [...`,;&(<|# '"\`$%@:=\\{[!/^*`]
  // Behind each form stand the signs that end the value there.
  const forms = [['web.config', v => `<add name="M" connectionString="Server=db1;User Id=sa;Password=${v};" />`, ';"<'], ['a.cs', v => `"Server=db1;User Id=sa;Password=${v};Encrypt=true";`, ';"\\'], ['a.cs', v => `password = "${v}";`, '"\\'], ['a.yml', v => `password: ${v}\n`, ''], ['a.json', v => `{"password": "${v}"}`, '"\\'], ['web.config', v => `<add key="Password" value="${v}" />`, '"<'], ['a.xml', v => `<password>${v}</password>`, '<'],
    ['a.sh', v => `export DB_PASSWORD='${v}'\n`, "'"], ['a.sh', v => `mysql -u root -p'${v}' shop\n`, "'"], ['a.sh', v => `tool --password '${v}' -v\n`, "'"], ['a.sh', v => `curl -u 'admin:${v}' http://h/x\n`, "'"], ['a.py', v => `url = "postgres://app:${v}@db/shop"`, '"\\/#<> '], ['README.md', v => `- パスワード: \`${v}\`\n`, '`'], ['README.md', v => `- password: ${v}\n`, ' *'], ['.env', v => `DB_PASSWORD=${v}\n`, ''],
    ['a.log', v => `login user=a password=${v} ok`, ' '], ['a.log', v => `{"password":"${v}"}`, '"\\'], ['a.log', v => `Server=db1;User Id=sa;Password=${v};Encrypt=on`, ';'], ['a.log', v => `POST user=a&password=${v}&x=1`, '& '], ['a.log', v => `パスワード: ${v}`, ' ']]
  for (const [path, form, ends] of forms) for (const sign of signs) if (!ends.includes(sign)) { const text = form(`Ab3x${sign}Yz8wQ`); assert.ok(!mask(isEnvFile(path) ? hideValues(text) : text, { path, people: path === 'a.log' }).includes('Yz8wQ'), `${path}: ${text}`) }
})

test('files of an unknown kind hide bare values as well', () => hides([
  ['.wgetrc', '@P@=@V@\n'], ['.s3cfg', 'secret_key = @V@\n'], ['.boto', 'aws_secret_access_key = @V@\n'], ['app.settings', '@P@=@V@\n'], ['db.local', '@P@=@V@\n'], ['application.production', '@P@: @V@\n'], ['a.http', 'POST /login\n\nuser=a&@P@=@V@\n'], ['a.patch', '+  @P@: @V@\n'], ['app.log.1', '@P@=@V@\n'],
  ['a.yml', '@P@:\n  # kept here\n\n  @V@\n'], ['a.yml', 'db:\n  @P@:\n    # kept here\n    value: @V@\n'], ['a.yml', '@P@: {value: @V@}\n'], ['a.yml', 'db: {user: a, @P@: @V@}\n'], ['a.json', '{"credentials":{"value":"@V@"}}'], ['a.json', '{"@P@":["@V@"]}']
]))

test('elements and tables of XML and of a page hide the value beside the name', () => hides([
  ['a.xml', '<property name="hibernate.connection.@P@">@V@</property>'], ['a.xml', '<property name="@P@">\n  <value>@V@</value>\n</property>'], ['a.xml', '<entry key="@P@">@V@</entry>'], ['a.xml', '<string name="api_@T@">@V@</string>'], ['a.xml', '<@P@><![CDATA[@V@]]></@P@>'], ['a.xml', '<Parameter Name="@P@">@V@</Parameter>'], ['web.config', '<add key="Db@P@" note="a>b" value="@V@" />'],
  ['a.html', '<input type="@P@" value="@V@">'], ['a.html', '<input value="@V@" name="x" type="@P@">'], ['a.html', '<td>パスワード</td><td>@V@</td>'], ['a.html', '<th>@P@</th>\n<td><code>@V@</code></td>'], ['a.html', '<dt>@P@:</dt><dd>@V@</dd>']
]))

// Every one of these conditions was once taken out without any test noticing.
test('what stands beside a value, before it and behind it, is told apart from it', () => {
  hides([['a.log', 'open failed: Server=db1;PWD=@V@ after 3 s'], ['a.log', '{\\"@P@\\":@V@}']], { people: true, made: true })
  hides([['a.js', 'f(DB_PASSWORD, "Ab3x,Yz8wQ@V@")', 'f(DB_PASSWORD, "@V@")'], ['a.js', '// @P@: @V@, old'], ['README.md', '**@P@: @V@**'], ['app.log.1', 'the @P@ of app was sent: @V@'], ['a.sh', "mysql -u root -p'@V@\nnext 'x'"], ['a.yml', 'passwords:\n  - @V@\nbuild: 1a2b3c\n'], ['a.js', '// @P@=@V@']], { made: true })
  assert.equal(mask('// password=opensesame', { path: 'a.js' }), '// password=****')
  leaves([['a.xml', '<setting name="password"/>opensesame</x>'], ['a.xml', '<a>\n  password: the word of the user\n</a>'], ['a.html', '<b id="password">opensesame words</b>'], ['a.js', '// @P@: config.Password2'], ['a.js', '// password: getPassword()'], ['a.js', '// password = opensesame'], ['npm-login.1', 'the \\fBpassword\\fR and \\fBauthToken2\\fR'], ['a.json', '{"password": "Choose a longer one please"}'], ['Jenkinsfile', '  password = credentials.get(name)\n'], ['page.ejs', 'password = user.password1x\n'], ['a.yml', 'tokens:\n  - name: a\nbuild: Qx7mK2vR9tB4\n']])
})

test('statements that fill a table hide the column of the secret, on every line', () => {
  hides([['a.sql', "INSERT INTO users (name, @P@) VALUES ('a', '@V@');"], ['seed.sql', "INSERT INTO [dbo].[users] ([id], [@P@], [note]) VALUES\n  (1, N'@V@', CONCAT('a', 'b')),\n  (2, '@V@', NULL),\n\n  (3, '@V@', 'it''s, (x)')\nGO\n"], ['a.log', "INSERT INTO users (name, @P@) VALUES ('a', '@V@')"], ['a.cs', 'Run("insert into users (name, @P@) values (\'a\', \'@V@\')");']])
  leaves([['a.sql', 'INSERT INTO users (name, password)\nSELECT name, x FROM old;'], ['a.sql', "INSERT INTO users (name, password) VALUES (@name, @password), (f(1), NULL"]])
})

test('remarks in code and sentences tell a value as well', () => {
  hides([['a.js', '// @P@: @V@'], ['a.js', '// test account: admin / @P@: @V@'], ['a.py', 'x = 1  # @P@: @V@'], ['a.sql', '-- @P@: @V@'], ['a.html', '<!-- @P@: @V@ -->'], ['a.java', '/** @P@: @V@ */'], ['a.java', ' * @P@: @V@'], ['a.js', '// パスワード: @V@'], ['a.cs', '// 初期パスワードは @V@ です'], ['README.md', '初期パスワードは @V@ です。'], ['README.md', '初期パスワードは「@V@」です。'], ['README.md', '管理者のパスワードは `@V@` です。'], ['README.md', 'The admin @P@ is `@V@`.'],
    ['README.md', '- パスワード `@V@`'], ['README.md', 'ログインは パスワード「@V@」 で'], ['README.md', 'ID/PW: admin/@V@'], ['a.adoc', '@P@:: @V@']])
  hides([['a.log', 'DB のパスワードを @V@ に変更'], ['a.log', 'パスワードを「@V@」に変えた'], ['a.log', 'ID/PW: admin / @V@']], { people: true })
  for (const value of [V, 'opensesame']) assert.ok(!mask(`ユーザー名/パスワード: admin/${value}`, { path: 'README.md' }).includes(value))
  // Only a generated value is told from an ordinary word here.
  hides([['a.cs', '// API key: @V@'], ['a.py', '# db @P@ is @V@'], ['a.cs', '/* @T@=@V@ */'], ['a.txt', 'パスワード @V@'], ['a.py', 'PASSWORDS = ["@V@", "@V@"]'], ['a.yml', 'passwords:\n  - @V@\n  - @V@\nx: y\n'], ['README.md', 'Log in with admin / `@V@` (@P@).']], { made: true })
  hides([['a.log', 'reset @P@ to @V@ for user 5'], ['a.log', '@T@ @V@ is invalid'], ['a.log', 'the @P@ has been changed to @V@'], ['a.log', 'initial @P@ @V@'], ['a.log', 'パスワード @V@ でログインできない'], ['a.log', 'パスワードを @V@ に設定した']], { people: true, made: true })
  leaves([['a.js', '// password: must be longer'], ['a.js', '// password = getPassword();'], ['a.js', '// this.@P@ = config.Password2;'], ['a.js', '// token: string'], ['a.cs', '// パスワードは必須です'], ['a.cs', '// パスワードは bcrypt で保存する'], ['README.md', 'トークンを Cookie に設定する'], ['README.md', 'パスワードを bcrypt に変更する'], ['README.md', 'パスワード `users.password_hash` の列'], ['a.js', 'x = "token refresh"; // the token is stored in localStorage'], ['a.py', '# pass Qx7 to it']])
})

test('documents hide values in lists, tables and shown settings', () => hides([
  ['README.md', '- @P@: @V@\n'], ['README.md', '- @P@: `@V@` （本番用）\n'], ['README.md', '- **@P@**: @V@\n'], ['README.md', '- @P@：@V@\n'], ['README', '- @P@: `@V@`\n'], ['README.md', '- api_@T@: @V@ for the demo\n'], ['README.md', '```sh\naws configure set aws_secret_access_key @V@\n```\n'], ['README.md', '- 初期パスワード：@V@\n'], ['README.md', 'user: a / @P@: @V@\n'], ['README.md', '| 項目 | 値 |\n|---|---|\n| @P@ | @V@ |\n'], ['README.md', '| user | @P@ |\n|---|---|\n| a | @V@ |\n'],
  ['README.md', '```yaml\ndb:\n  @P@: @V@\n```\n'], ['README.md', '```\nDB_@PP@=@V@\n```\n'], ['memo.txt', '@P@: @V@ （本番）\n']
]))

test('logs, data and statements hide secrets and people', () => hides([
  ['a.log', 'login user=a @P@=@V@ ok'], ['a.log', '{"level":"info","body":"{\\"@P@\\":\\"@V@\\"}"}'], ['a.log', 'User(name=a, @P@=@V@)'], ['a.log', 'the @P@ is "@V@"'], ['a.log', 'パスワードは @V@ です'], ['a.log', 'パスワードは「@V@」でした'], ['a.log', '初期パスワードは @V@ だ。'], ['a.log', 'GET /cb?access_@T@=@V@ 200'], ['a.log', '&lt;@P@&gt;@V@&lt;/@P@&gt;'], ['a.log', 'x?@P@%3D@V@&a'],
  ['a.log', 'Authorization: Bearer @V@'], ['a.log', '"authorization":["Bearer @V@"]'], ['a.log', 'Set-Cookie: sid=@V@; Path=/', 'Set-Cookie: @V@'], ['a.log', '"cookie":["sid=@V@; b=2"]', '"cookie":["@V@"]'], ['a.log', 'connect.sid=s%3A@V@', 'connect.sid=@V@'], ['a.log', 'x laravel_session=@V@ y'], ['a.log', 'GET - 443;+.ASPXAUTH=@V@ 200'], ['a.log', 'JSESSIONID=@V@ ok'], ['a.log', 'env: Environment=DB_@PP@=@V@ x'], ['a.log', 'tool --@P@ @V@ -v'],
  ['users.csv', 'id,name,@P@\n1,a,@V@\n2,b,@V@\n'], ['users.tsv', 'id\tapi_@T@\n1\t@V@\n'], ['out.txt', ' id | @P@ \n----+-----\n  1 | @V@\n'], ['a.log', '+ sqlcmd -S db -U sa -P @V@'], ['a.log', ' id | @P@ \n----+-----\n  1 | @V@\n(1 row)\n'], ['a.log', 'Query OK, 1 row\n+----+----+\n| id | @P@ |\n+----+----+\n|  1 | @V@ |\n'],
  // A comma inside quotation marks, a name of a product that sounds like a heading, and rows of another length.
  ['users.csv', 'id,name,@P@\n1,"a, b",@V@\n2,c\n\n3,"@P@, token","@V@"\n'], ['out.txt', 'id,api_@T@,x\n1,@V@,2\n']
], { people: true }))

test('the ways to write an address, a phone number or a card are known', () => {
  for (const text of [j('taro.yamada', '@', 'example.com'), 'taro%40example.com', '090-1234-5678', '09012345678', '0312345678', '03(1234)5678', '090 1234 5678', '０９０－１２３４－５６７８', '+819012345678', '+81-90-1234-5678', '4111111111111111', '4111-1111-1111-1111', '378282246310005', '2223003122003222']) assert.equal(mask(`1,${text},x`, { path: 'a.csv', people: true }), '1,****,x', text)
  leaves([['a.log', 'password reset: the id is @V@'], ['a.log', 'the id is @V@'], ['a.log', 'order 4111111111111112'], ['a.log', 'no 00123456789'], ['a.log', 'token refresh for user: 5, ok\n@V@, b'], ['a.log', 'id,@P@\n1,****\n\nname, word\nx, opensesame'], ['products.csv', 'id,name\n1,@P@ manager\n2,opensesame\n']], { people: true })
  leaves([['a.cs', '// call 090-1234-5678 or mail x@y.example']])
  // A remark about a password is no password.
  leaves([['a.log', 'the password is wrong'], ['a.log', 'password: incorrect'], ['a.log', 'パスワードは必須です'], ['a.log', 'パスワードは bcrypt で保存している'], ['a.log', 'the password was reset by support'], ['a.log', 'token: expired'], ['a.log', '"password"=>"filtered"'], ['a.log', 'react@18.2.0 and next@15.1.0-canary.3'], ['a.log', 'uses actions/checkout@v4.1.1'], ['a.log', 'at 1766480000000 order 20261223000123'], ['a.log', '2026-12-01 10:00:00,123'], ['a.log', 'git@github.com: Permission denied'], ['a.log', 'user_id=1 @T@: 401'], ['a.log', 'PASS src/cart.test.ts']], { people: true })
})

test('keys are known by their shape, wherever they stand', () => {
  const key = j('PRIVATE ', 'KEY'), body = 'MIIEvQ' + 'aB3d'.repeat(12)
  assert.equal(mask(`a\n-----BEGIN ${key}-----\n${body}\n${body}\n-----END ${key}-----\nb`, { path: 'a.txt' }), 'a\n****\n****\n****\n****\nb')
  assert.equal(mask(`a\n-----BEGIN RSA ${key}-----\n${body}\n${body}\n\nnext line\n`, { path: 'a.txt' }), 'a\n****\n****\n****\n\nnext line\n')
  assert.equal(mask(`["-----BEGIN ${key}-----", 'x=1']\nvar y = 2`, { path: 'a.js' }), `["****", 'x=1']\nvar y = 2`)
  assert.equal(mask(`-----BEGIN PGP ${key} BLOCK-----\n\n${body}\n-----END PGP ${key} BLOCK-----`, { path: 'a.txt' }), '****\n\n****\n****')
  assert.equal(mask(`Private-Lines: 1\n${body}\nPrivate-MAC: x`, { path: 'k.txt' }), 'Private-Lines: 1\n****\nPrivate-MAC: x')
  const tail = 'aB3dE5gH7jK9mN1pQ2rS4tU6vW8xY0zA1bC3d'
  for (const head of [['gh', 'p_'], ['github', '_pat_'], ['glp', 'at-'], ['npm', '_'], ['xo', 'xb-'], ['sk_', 'live_'], ['wh', 'sec_'], ['sk', '-proj-'], ['hf', '_'], ['py', 'pi-'], ['dckr_', 'pat_'], ['gl', 'rt-'], ['gl', 'dt-'], ['ya', '29.'], ['lin_', 'api_'], ['fi', 'gd_'], ['snt', 'rys_'], ['gs', 'k_'], ['xa', 'i-'], ['12345678', '9:AA']]) assert.equal(mask(`f("${head.join('')}${tail}")`, { path: 'a.js' }), `f("****")`, head.join(''))
  assert.equal(mask(j('jwt ey', 'J', 'hbGciOiJI.ey', 'JzdWIiOiIx.', 'c2lnbmF0dXJl x'), { path: 'a.js' }), 'jwt **** x')
  assert.equal(mask(j('post https://hooks.', 'slack.com/services/T0/B0/', 'aB3dE5'), { path: 'a.js' }), j('post https://hooks.', 'slack.com/services/****'))
  assert.equal(mask(`Bearer ${V}`, { path: 'a.js' }), 'Bearer ****')
  assert.equal(mask(`https://x.example/c?sv=1&sig=${V}%3D&x=1`, { path: 'a.js' }), 'https://x.example/c?sv=1&sig=****&x=1')
})

test('a file holds captions when it is named after a language, and not after anything else of two letters', () => {
  for (const path of ['config/db.yml', 'db-dev.yml', 'db_prod.properties', '.github/workflows/ci.yml', 'qa.properties', 'my-app.yml', 'deploy/values/prod.yaml', 'chart/values.yaml']) assert.equal(mask('password: opensesame', { path }), 'password: ****', path)
  for (const [path, line] of [['config/db.json', '"password": "opensesame"'], ['config/db.php', "'password' => 'opensesame'"]]) assert.equal(mask(line, { path }), line.replace('opensesame', '****'), path)
  leaves(['ja.yml', 'pt_BR.properties', 'zh-Hant.yml', 'es-419.yml', 'sr-Latn-RS.yml', 'config/locales/db.yml'].map(path => [path, 'password: Passwort'])); leaves([['app/res/values-ja/strings.xml', '<string name="password">Passwort</string>'], ['pt-BR.json', '"password": "Senha"']])
  // What nobody writes by hand is no caption.
  for (const path of ['ja.yml', 'en-US.properties', 'config/locales/en.yml']) assert.equal(mask('password: ' + V, { path }), 'password: ****', path)
})

test('many known values are looked for at once, and the longest one counts', () => {
  const known = Array.from({ length: 60 }, (_, i) => V + 'x'.repeat(i % 3) + i), text = `a(${known[7]}) b(${known[59]}) c(${V}) ${known[0]}${known[1]}\nd ${known[31]}`
  assert.equal(mask(text, { path: 'a.js', known }), `a(****) b(****) c(${V}) ****\nd ****`); assert.equal(mask(text, { path: 'a.js', known: known.slice(0, 8) }), `a(****) b(****9) c(${V}) ****\nd ${known[31]}`)
})

test('names, captions, rules and references are left alone', () => leaves([
  ['locales/de.json', '"password"\x3a "Passwort"'], ['a.js', 'headers: { Authorization: getToken() }'], ['a.md', 'Set the token, then the name\nfoo, bar12345x\n'], ['a.js', 'password, name\nopensesame, b'], ['a.txt', 'cannot pass it to @V@()'], ['a.js', "help('use --password when asked')"], ['a.md', '- pass = case-11'], ['a.md', '| password | the word of the user |'], ['a.md', '| token | note |\n|---|---|\n| csrf | x |'],
  ['a.md', '```js\npassword = getPassword();\n```'], ['a.md', '```\nx\n```\npassword: must hold a digit\n'], ['a.md', '| password | x |\n| opensesame words | y |'],
  ['locales/en.json', '"password": "Password must be at least 8 characters",'], ['src/i18n/x.json', '"forgotPassword": "Forgot password?"'], ['en.json', '"password": "Mot de passe"'], ['a.php', "'password' => 'required|string|min:8',"], ['openapi.json', '"password": "string"'], ['app.yml', 'access_token: 3600'], ['app.yml', 'token: 30m'], ['app.yml', 'reset_password: 5/hour'],
  ['cfn.yaml', '  Password: !Ref DBPassword'], ['values.yaml', '  existingSecret: shop-db'], ['app.ini', 'password = %(db_password)s'], ['a.yml', 'password: ENC(abc)'], ['ci.yml', '  password: ${{ secrets.X }}'], ['a.yml', 'password: ${DB_PASSWORD}'], ['a.yml', 'password: vault:secret/x'], ['a.json', '"secretId": "prod/shop/db"'],
  ['a.cs', 'const string InvalidToken = "AUTH-002";'], ['a.cs', 'const string Password \x3d "USER_PWD2";'], ['a.cs', 'const string CookieName = "shop_auth";'], ['a.cs', 'var token = parseJwt2(x);'], ['a.cs', 'var first_pass = 1; // bypass = 2'], ['a.ts', 'token: "csrf_v2"'], ['a.js', 'createToken("NUMERICIDENTIFIERLOOSE", 1)'],
  ['a.yml', 'permissions:\n  id-token: write\n  contents: read'], ['main.tf', '  @P@ = var.db1_password'], ['main.tf', '  @S@ = aws_secretsmanager_secret.db.arn'], ['main.tf', '  token = data.aws_eks_cluster_auth.this.token'], ['package.json', '"jsonwebtoken": "^9.0.2"'], ['package.json', '"token": "node scripts/token.js"'], ['theme.json', '{"token": "color.primary"}'], ['a.yml', 'password: *shared'], ['web.config', '<add key="Password" value="#{DbPassword}#" />'], ['web.config', '<add key="Password" value="__DB_PASSWORD__" />'], ['openapi.yaml', 'password:\n  type: string\n  format: password'], ['messages.properties', 'login.password=Enter your password'], ['env.log', 'PWD=/builds/shop'], ['Makefile', 'PWD := $(shell pwd)'], ['a.html', '<a id="password">Change it</a>'], ['a.cs', 'x = "<b>password</b><td>required</td>"'],
  ['a.md', 'docker run -u node:node -p 3306:3306 mysql:8'], ['a.md', '- token: `ACCESS_TOKEN2`'], ['a.md', 'password: must hold a digit'], ['a.md', 'pass `--force-process-config` to it'], ['a.md', '| credential | Critical |\n|---|---|\n| x | Critical |'], ['a.md', '| キー | 値 |\n|---|---|\n| `comments[0]` | `parentCommentId` |'], ['a.md', 'https://user\x3apassword@host/x'],
  ['a.sh', 'root="$(cd "$dir/../.." && pwd)"'], ['a.sh', "RE='\"session_id\": \"([A-Za-z0-9._-]{1,128})\"'"], ['a.sh', 'printf "url = %s?apiKey=%s%s\\n"'], ['a.md', '`?apiKey=***&count=100`'], ['a.md', '```ts\nconst pass = process.env.E2E_PASS;\n```'], ['a.js', '// an auth token, used here\ntoken(a, b)'], ['a.pm', "$pw = getpwnam('daemon');"], ['a.md', 'a user identified by email']
]))

test('a patch hides a value whose name stands on another line, before and after', () => {
  const [old, now] = [V, V.split('').reverse().join('')]
  const patch = (...rows) => ['--- a/x', '+++ b/x', '@@ -1,3 +1,3 @@ env:', ...rows].join('\n')
  assert.equal(maskPatch(patch(` - name: DB_${P.toUpperCase()}`, `-  value: ${old}`, `+  value: ${now}`, ' - name: TZ'), { path: 'a.yaml' }), patch(` - name: DB_${P.toUpperCase()}`, '-  value: ****', '+  value: ****', ' - name: TZ'))
  assert.equal(maskPatch(patch(` <setting name="Api${T}">`, `-  <value>${old}</value>`, `+  <value>${now}</value>`, ' </setting>'), { path: 'a.config' }), patch(` <setting name="Api${T}">`, '-  <value>****</value>', '+  <value>****</value>', ' </setting>'))
  assert.equal(maskPatch(patch(`-  <add key="Api${T}"`, '+  <add key="Limit"', `   value="${now}" />`), { path: 'a.config' }), patch(`-  <add key="Api${T}"`, '+  <add key="Limit"', '   value="****" />'))
  assert.equal(maskPatch(patch('-  <add key="Limit"', `+  <add key="Api${T}"`, `   value="${now}" />`), { path: 'a.config' }), patch('-  <add key="Limit"', `+  <add key="Api${T}"`, '   value="****" />'))
})

// Seen alone, the rows around a change do not show the heading of a table or the key above a block.
test('a patch of an environment file shows no value, whatever its name', () => {
  assert.equal(maskPatch('@@ -1,2 +1,2 @@\n-MODE=blue\n+MODE=green\n A=1', { path: '.env' }), '@@ -1,2 +1,2 @@\n-MODE=****\n+MODE=****\n A=****')
})

test('a patch hides what the whole file would hide', () => {
  const rows = value => ['name,mail,password', ...Array.from({ length: 30 }, (_, i) => `g${i},x,${i === 20 ? value : 'maplegate'}`)].join('\n') + '\n', before = rows('opensesame'), after = rows('moresesame')
  const patch = '--- a/x\n+++ b/x\n@@ -21,3 +21,3 @@ g18,x,maplegate\n g19,x,maplegate\n-g20,x,opensesame\n+g20,x,moresesame\n g21,x,maplegate\n\\ No newline at end of file'
  assert.equal(maskPatch(patch, { path: 'users.csv', before, after }), '--- a/x\n+++ b/x\n@@ -21,3 +21,3 @@ g18,x,****\n g19,x,****\n-g20,x,****\n+g20,x,****\n g21,x,****\n\\ No newline at end of file')
  // The heading of a column can change while the rows below it stay. Then they count as what they are now, or as what they were.
  const heads = (was, is) => maskPatch(`@@ -1,2 +1,2 @@\n-name,${was}\n+name,${is}\n g1,opensesame`, { path: 'users.csv', before: `name,${was}\ng1,opensesame\n`, after: `name,${is}\ng1,opensesame\n` }).split('\n').at(-1)
  assert.deepEqual([heads('note', 'password'), heads('password', 'note'), heads('note', 'remark')], [' g1,****', ' g1,****', ' g1,opensesame'])
  // Without the files, the heading is enough for a table. What does not fit the file is judged by itself.
  assert.ok(!/opensesame|moresesame/.test(maskPatch(patch, { path: 'users.csv', head: 'name,mail,password' })))
  assert.equal(maskPatch(`@@ -1 +1 @@\n-password: ${V}\n+password: ${V}x`, { path: 'a.yml', before: 'other\n', after: '' }), '@@ -1 +1 @@\n-password: ****\n+password: ****')
})

test('environment files are known by many names, and hide values that go over several lines', () => {
  for (const name of ['.env', '.env.local', '.env-production', '.env_prod', '.env~', '.envrc', 'prod.env', 'env.production', 'config/env.local']) assert.ok(isEnvFile(name), name)
  for (const name of ['.env.example', '.env-sample', '.env_template', 'env.js', 'env.d.ts', 'environment', '.environment']) assert.ok(!isEnvFile(name), name)
  assert.equal(hideValues(`A=1\nKEY="first\n${V}==\n  last"\n# note\nB='x' # y\nC="a\\"b"\nD=\n`), 'A=****\nKEY=****\n****\n****\n# note\nB=****\nC=****\nD=\n')
})

test('a name tells how much its value weighs', () => {
  assert.deepEqual([j('Jh26DWJhd', '6p3Pw'), 'adminPw', 'db1_s3_pw', 'smtp2Pass'].map(secrecy), [0, 3, 3, 3])
  for (const name of ['password', 'DbPassword', 'dbpassword', 'DB_PASSWORD_PROD', 'password2', 'pwd', 'clientSecret', 'encryptionKey', 'secret_access_key', 'パスワード', '共有シークレット', '管理者PWD', 'ログインpass', '旧pass']) assert.equal(secrecy(name), 3, name)
  for (const name of ['token', 'authToken', 'apiKey', 'API-KEY', 'googleapikey', 'accessKey2', 'credentials', 'private_token', 'password_token', 'APIキー', 'アクセストークン']) assert.equal(secrecy(name), 2, name)
  for (const name of ['resetPassword', 'passwordSecret', 'existingSecret', 'invalid_token', 'sid', 'session_id', 'auth', 'PASS', 'user_session', 'api_session', '判定 pass']) assert.equal(secrecy(name), 1, name)
  for (const name of ['key', 'keyboard', 'primaryKey', 'tokenizer', 'passwordPolicy', 'author', 'PWD', 'キー', 'トークン数', 'first_pass_count', 'session', 'session_count', 'author_id', 'password_policy_id', 'monkey']) assert.equal(secrecy(name), 0, name)
})

test('a value tells whether somebody wrote it by hand', () => {
  for (const value of [V, 's3cretValue', 'P@ssw0rd', '9f86d081884c7d65', 'aGVsbG8gd29ybGQ=', 'xkqzwvplmtrbdfgh', j('qhgao', 'eiruwnxbzkd'), 'xkqzwv12', 'Qx7mK2', 'Qx7-mK2-vR9-tB4', 'Qx7mK-abcd']) assert.ok(looksMade(value), value)
  for (const value of ['shop-db', 'AUTH-002', 'v1.2.3-rc1', '2026-12-01', '#B72525', 'sha256', 's3Bucket', 'p11-kit-URIs.html', 'raw.githubusercontent.com', 'R20260717-143000', 'config/%s.json', '${HOME}/x1', 'id_ed25519', 'A-Za-z0-9._-', 'short', '09012345678', 'Qx7mK', 'xkqzwv', 'Qx7mK2 vR9tB4', 'XMLHTTP', 'p11-kit-v2', '値Qx7mK2']) assert.ok(!looksMade(value), value)
  assert.ok(isWords('warehouse-batch-shared') && !isWords('web2') && isWords('web2', 1) && !isWords(''))
  assert.ok(isWords('XMLHTTP') && !isWords('xkqzwv'))
  // The same word is a password in the settings, and a name in the code.
  assert.deepEqual([undefined, 'data', 'log', 'code', 'captions'].map(loose => isSecret(2, 'opensesame', loose)), [true, true, false, false, false])
  assert.deepEqual([undefined, 'data', 'log', 'code', 'captions'].map(loose => isSecret(3, 'opensesame', loose)), [true, true, true, true, false])
  assert.deepEqual([undefined, 'data', 'code'].map(loose => [isSecret(3, 'ab', loose), isSecret(2, 'ab', loose)]), [[true, true], [true, false], [false, false]])
})

test('a value ends where the text around it ends', () => {
  for (const [path, text, left] of [['a.json', `{ "${P}": 83746152 }`, `{ "${P}": **** }`], ['a.yml', `${P}: Qx7(mK2)`, `${P}: ****`], ['a.log', `User(name=a, ${P}=opensesame)`, `User(name=a, ${P}=****)`], ['a.yml', `a: { ${P}: "${V}", b: 1 }`, `a: { ${P}: "****", b: 1 }`]]) assert.equal(mask(text, { path, people: path === 'a.log' }), left)
  // The cookie of a session is one, however short it is, and JSON holds values where code holds names.
  assert.equal(mask('GET /x laravel_session=abcd; .ASPXAUTH=ef01 200', { path: 'a.log', people: true }), 'GET /x laravel_session=****; .ASPXAUTH=**** 200')
  assert.deepEqual(['a.json', 'a.js'].map(path => mask('{ "apiKey": "opensesame" }', { path })), ['{ "apiKey": "****" }', '{ "apiKey": "opensesame" }'])
  // Two rules that see neighbouring pieces give one mark.
  assert.equal(mask(`x ${V}${V}x`, { path: 'a.txt', known: [V, V + 'x'] }), 'x ****')
  // The heading of a table may stand far above the quotation.
  assert.equal(mask('5,opensesame\n6,x', { path: 'a.csv', people: true, head: `id,${P}` }), '5,****\n6,****')
  assert.equal(mask('5,opensesame\n6,x', { path: 'a.csv', people: true }), '5,opensesame\n6,x')
})

test('numbers, paths, captions and constants are judged by where they stand', () => {
  for (const [level, value, loose, expected] of [[3, '123456', undefined, true], [2, '123456', undefined, false], [3, 'prod/shop/db', undefined, false], [3, 'abc/' + V, undefined, true], [3, 'Correct horse battery staple', undefined, true], [3, 'Correct horse battery staple', 'data', false], [3, 'Correct horse battery staple', 'code', false],
    [3, 'USER_PWD', 'data', true], [3, 'USER_PWD', 'code', false], [2, '#B72525', 'code', false], [2, 'xkqzwv', 'code', true], [2, 'AUTH-002', 'code', false], [1, 'opensesame', undefined, false], [1, V, 'code', true], [0, V, undefined, false], [9, 'x', 'code', true], [3, 'New password', undefined, false], [3, 'required|min:8', undefined, false], [3, '90d', undefined, false], [3, 'パスワード', undefined, false], [3, 'abcd\\n', undefined, true]]) assert.equal(isSecret(level, value, loose), expected, JSON.stringify([level, value, loose]))
})

test('a sentence of the notes may name a secret, but not spell it', () => {
  assert.equal(mask(`the ${P} is ${V}, パスワードは ${V} に変えた`, { people: true }), `the ${P} is ****, パスワードは **** に変えた`)
  assert.ok(hasSecret('パスワードは opensesame です') && !hasSecret('パスワードは bcrypt で保存する') && !hasSecret('the password is wrong'))
  for (const text of [`the ${P} is ${V}`, `${P}: ${V}`, `tool --${P} ${V}`, `パスワードは ${V} です`, `curl -u a:${V} http://h`]) assert.ok(hasSecret(text), text)
  for (const text of ['the token is read from DB_PASSWORD', 'InvalidToken = "AUTH-002" を返す', "'password' => 'required|string|min:8' で確かめる", 'react@18.2.0 の token', 'tool --password $DB_PASSWORD -p 8080', '画面の「Forgot password?」']) assert.ok(!hasSecret(text), text)
  assert.ok(hasSecret('it says hunter2x today', ['hunter2x']) && hasSecret(`パスワードは ${V} に変えた`))
  assert.ok(!hasSecret('token: csrf') && !hasSecret(`build = ${V}`))
})

test('what stands behind the stars can be told from the untouched line', () => {
  const hiddenIn = (line, shown) => hiddenParts(line, shown).filter(isPeculiar)
  assert.deepEqual(hiddenIn(`a: ${V} b: ${V}2 c`, 'a: **** b: **** c'), [V, V + '2'])
  assert.deepEqual([hiddenIn('a: word', 'a: ****'), hiddenIn('other', 'a: **** b'), hiddenIn(`a: ${V}`, 'a: ****')], [[], [], [V]]); assert.deepEqual([hiddenIn(`f("${V}")${V}")`, 'f("****")'), hiddenIn(`a: ${V} b`, 'a: **** c')], [[`${V}")${V}`], []])
  assert.deepEqual(['postgres', 'admin1', 'hunter2x', 'correcthorsebattery', 'winter-sale-2'].map(isPeculiar), [false, false, true, true, true])
  // At the borders, and lines that part a text
  assert.deepEqual(['2024-12-0101', '2024-12-010', 'summertimeflower', 'summertimeflowe', 'a1b2c!', 'a1b2!', '-'.repeat(20), '_'.repeat(20), '*'.repeat(20)].map(isPeculiar), [true, false, true, false, true, false, false, false, false])
})

test('environment files give away only what cannot be an ordinary word', () => {
  const [a, b, c, d, e] = ['a', 'b', 'c', 'd', 'e'].map(name => name + V)
  const root = sandbox('inv-')
  put(root, '.env', `# old ${T}: ${a}\nAPI_${T.toUpperCase()}=${b} # since May\nDB_${P.toUpperCase()}=postgres\nJOB_${P.toUpperCase()}=correcthorsebattery\nURL=postgres://app:${c}@db/x\nLOGIN="${d}" # x\nREGION=ap-northeast-1\nTITLE=MyShopFrontend24\nBUILD=2026AB12CD34EF\nHOST=ip-10-0-0-1x7.ec2.internal\nNAME=MyShopFrontend\n#SMTP_PASS=${e}\n`)
  assert.deepEqual([...knownSecrets([root + '/.env']).keys()].sort(), [a, b, c, d, e, 'correcthorsebattery'].sort())
})

test('a name right behind another one is seen, on the next line and on the same one', () => {
  // The name in front speaks of no secret. It must not take the right one along as if that were its type.
  const word = ['open', 'sesame'].join('')
  for (const [path, form] of [['a.yml', 'db:\n  password: "#"\n  host: db01'], ['a.yml', "mail:\n\n  password: '#'"], ['a.py', 'if ready:\n    password = "#"'], ['a.py', 'try:\n    db_password = "#"\nexcept:'], ['a.kt', 'val conf:\n  Password = "#"'], ['a.rb', 'x ? a : password = "#"'], ['a.txt', 'db:\n  password: "#"'], ['a.ts', 'const dbPassword: string = "#"'], ['a.js', 'user: { password: "#" }']]) assert.equal(mask(form.replace('#', word), { path }), form.replace('#', '****'), form)
  for (const [path, form] of [['a.yml', 'db:\n  title: "opensesame"'], ['a.ts', 'let title: string = "opensesame"'], ['a.html', '<input type="password" name="opensesame">']]) assert.equal(mask(form, { path }), form)
})

test('of one line only what belongs to a name, or what nobody writes by hand, is a secret elsewhere', () => {
  const V = ['s3cr', 'etValue1'].join(''), of = (path, row) => [...valuesIn(path, row, veilRows(row, { path }).ranges[0], veilRows(row, { path, tied: true }).ranges[0]).keys()]
  assert.deepEqual(of('a.sh', 'mysqldump --password="$P" --default-character-set=utf8mb4 shop'), []); assert.deepEqual(of('a.sh', `mysqldump --password="$P" --set=${V} shop`), [V]); assert.deepEqual(of('a.yml', `password: ${V}`), [V]); assert.deepEqual(of('a.yml', 'password: opensesame'), []); assert.deepEqual(of('a.yml', 'open'), [])
  // The heading above keeps the rules from reading this line together with the others. Alone it tells enough.
  const text = `db:\n  api_key: "pBz8kRpxHKb"\n`; assert.deepEqual([...valuesIn('a.yml', '  api_key: "pBz8kRpxHKb"', [[12, 23]], [])], [['pBz8kRpxHKb', false]]); assert.ok(!mask(text, { path: 'a.yml' }).includes('pBz8'))
})

// ---- What people write in tickets, memos and manuals. "@V@" is a generated value and an ordinary word in turn, see `hides`.
test('a Japanese sentence gives the value away under an English name as well', () => {
  for (const name of ['@P@', 'Password', 'PW', 'pw', 'pass', 'Pass', 'PASS', 'DB_@PP@', 'passwd', 'root の @P@', '管理者の PW', 'パスワード', '初期パスワード']) for (const row of ['N は @V@ です。', 'Nは@V@です', 'N は、@V@ でした。', 'N が @V@ だと聞いた', 'N は「@V@」です。', 'N は『@V@』', 'N は `@V@` です。', 'N は @V@ になります。', 'N は @V@ に設定しています。', 'N は @V@ で統一しています。', 'N は @V@', 'N は @V@。', 'N を @V@ に変更しました。', 'N を「@V@」に戻した', 'N は以下です。\n@V@', 'N は次のとおりです。\n・@V@', 'N は以下をお使いください。\n\n@V@', 'N↓\n@V@', 'N をお知らせします。\n@V@']) for (const [path, options] of [['inputs/memo.txt', { people: true }], ['docs/ops.md', {}]])
    for (const value of [V, 'opensesame']) assert.equal(mask(fill(row.replace('N', name), value), { path, ...options }), fill(row.replace('N', name), '****'), `${path}: ${row} (${name}, ${value})`)
  // What else is said about a password: a rule, a column, a file, another setting, an example
  for (const row of ['PW は必須です。', 'PW は 8 文字以上です。', '@P@ は @P@_hash 列に入る。', '@P@ は `config/app.yml` に設定しています。', '@P@ は app.config["DB_@PP@"] に設定する', '@P@ は「user_@P@」列です', 'パスワードは「Password1」のような形なら通る', '@P@ を @P@_hash に変更する', '@P@ は bcrypt でハッシュ化する', 'パスワードは utf8mb4_bin で比べる', '秘密鍵は ed25519 を使う', '@T@ は TokenV2 で表す', 'パスワードは以下です。\n\n- 8 文字以上', '@P@ は AUTH_MODE で切り替える']) for (const [path, options] of [['inputs/memo.txt', { people: true }], ['docs/ops.md', {}], ['x', { notes: true }]]) assert.equal(mask(fill(row, V), { path, ...options }), fill(row, V), `${path}: ${row}`)
})

test('two words behind "login" are a user and a password, and two classes are not', () => {
  for (const row of ['Log in as `admin` / `@V@` at http://localhost:8080.', 'Login: `admin`, `@V@`', 'ログインは `admin`、`@V@` で行う。', 'Sign in with "user1" / "@V@"', 'ログインは `a@example.com` / `@V@`']) for (const value of [V, 'opensesame', '62787528']) assert.equal(mask(fill(row, value), { path: 'README.md' }), fill(row, '****'), row)
  // Without marks around them only a value that nobody writes by hand counts, because two folders look the same.
  hides([['README.md', 'ログイン情報: app / @V@'], ['README.md', 'ログイン: app/@V@'], ['README.md', 'アカウント: app / @V@'], ['README.md', 'app / @V@ でログインする'], ['README.md', 'Login: app / @V@'], ['README.md', 'Login with app / @V@'], ['README.md', 'Use app/@V@ to log in'], ['README.md', 'creds: app:@V@'], ['README.md', 'ID とパスワードは以下です。\napp\n@V@'], ['README.md', 'ID とパスワードは以下です。\napp / @V@'], ['README.md', 'ID・パスワード：app・@V@']], { made: true })
  leaves([['a.md', 'ログインは `LoginController`、`AuthenticationService` が担当する。'], ['a.md', 'ログインは `user_id` / `login_pw` の 2 項目'], ['a.md', 'ログイン: src/auth/login.ts'], ['a.md', 'Login: `admin` / `guest`'], ['a.md', 'アカウント: 管理/一般'], ['a.md', 'ログイン画面: views/login'], ['a.js', "load('login: views/page2x1b')"], ['a.md', 'ID とパスワードは以下です。\napp / none'], ['a.md', 'パスワードは以下です。'], ['a.md', '@P@:']])
  hides([['a.md', 'ID とパスワードは以下です。\n@V@'], ['a.md', 'パスワードは以下です。\napp / @V@']], { made: true })
})

test('the usual ways to write one value in English are known', () => {
  for (const row of ['The password is: @V@', "My password's @V@", 'Password - @V@', 'Password – @V@', 'Password (staging): @V@', 'パスワード／@V@', '(パスワード) @V@', '＜パスワード＞@V@', '〇パスワード　@V@', 'パスワード @V@ でログインできる。']) assert.equal(mask(fill(row, V), { path: 'inputs/memo.txt', people: true }), fill(row, '****'), row)
  for (const value of [V, 'opensesame']) assert.equal(mask(`Use "${value}" as the ${P}`, { path: 'a.md' }), `Use "****" as the ${P}`)
  for (const value of [V, 'opensesame']) for (const row of ['パスワード @V@ でログインできる。', 'パスワード "@V@"', 'パスワード「@V@」']) assert.equal(mask(fill(row, value), { path: 'a.md' }), fill(row, '****'), row)
  leaves([['a.md', '- Password (last changed): 2026-12-01'], ['a.md', '- Password (stored in): KeePass'], ['a.md', 'API key (issuer): Auth0']]); leaves([['x', '@P@: must hold a digit']], { notes: true })
  // Under a title only a value that nobody writes by hand counts.
  hides([['a.md', '## パスワード\n\n@V@\n'], ['a.md', '**@P@**\n@V@\n'], ['inputs/memo.txt', '■パスワード\n@V@\n']], { made: true }); leaves([['a.md', '## パスワード\n\nopensesame\n'], ['a.md', '## Password\n\nIt is kept in the vault.\n']])
})

test('the test of a screen may name its field in Japanese or by a symbol', () => hides([
  ['a.spec.ts', "await page.getByLabel('パスワード').fill('@V@')"], ['a.spec.ts', "await page.getByLabel('Password').fill('@V@')"], ['login_spec.rb', "fill_in 'パスワード', with: '@V@'"], ['login_spec.rb', "fill_in :@P@, with: '@V@'"], ['a.test.tsx', "fireEvent.change(screen.getByLabelText('Password'), { target: { value: '@V@' } })"], ['a.test.tsx', "await user.type(screen.getByLabelText('パスワード'), '@V@')"]
]))

test('a name such as Secret holds a value in settings, and the name of a place in a sentence', () => {
  for (const value of [V, ['maple', 'river', 'stone'].join('-')]) for (const [path, row] of [['appsettings.json', '"Jwt": { "Secret": "@V@" }'], ['a.yml', 'Secret: @V@'], ['a.cs', 'Secret = "@V@"'], ['a.yml', 'x: ["--Secret", "@V@"]'], ['a.php', "define('Secret', '@V@');"]]) assert.equal(mask(fill(row, value), { path }), fill(row, '****'), row)
  leaves([['a.md', 'It reads the Secret `shop-db` of the cluster.'], ['a.md', 'the Secret "shop-db-prod" is mounted']]); hides([['a.md', 'It reads the Secret `@V@` of the cluster.']], { made: true })
})

test('commands and connections of other kinds hide the value alone', () => {
  hides([['a.md', '```sh\nPG@PP@=@V@ psql -h db1 -U app shop\n```'], ['a.md', '```\nMYSQL_PWD=@V@ mysqldump -u app shop > a.sql\n```'], ['a.md', '```\nexport DB_@PP@=@V@ && npm start\n```'], ['a.sh', 'aws ssm put-parameter --name /shop/db/@P@ --value @V@ --overwrite'], ['a.yml', 'dsn: app:@V@@tcp(db1:3306)/shop?parseTime=true'], ['a.log', 'connect app:@V@@tcp(db1:3306)/shop ok']])
  assert.equal(mask(fill("#0 /app/Connector.php(70): PDO->__construct('mysql:host=db1', 'app', '@V@', Array)", V), { path: 'a.log', people: true }), "#0 /app/Connector.php(70): PDO->__construct('mysql:host=db1', 'app', '****', Array)")
  // More than one word may be the value where no command follows.
  assert.equal(mask(`\`\`\`\nDB_${P.toUpperCase()}=blue horse battery\n\`\`\``, { path: 'a.md' }), `\`\`\`\nDB_${P.toUpperCase()}=****\n\`\`\``); assert.equal(mask(`${P}: blue horse -v`, { path: 'a.yml' }), `${P}: ****`)
  // What stands between "```" is read like a file of its own: a list, and a generated value beside the name
  hides([['a.md', '```\nid,name,@P@\n1,bob,@V@\n```']]); hides([['a.md', '```\nlogin bob @V@ # the @P@\n```']], { made: true })
  leaves([['a.sh', 'aws ssm put-parameter --name /shop/region --value ap-northeast-1 --type String'], ['a.sh', 'aws ssm put-parameter --name /shop/region --value ap-northeast-1 --overwrite']])
  // Square brackets may stand around a value, and around what a program has put in its place.
  assert.equal(mask(`login user=[bob] ${P}=[opensesame] ok`, { path: 'a.log', people: true }), `login user=[bob] ${P}=**** ok`); leaves([['a.log', `login ${P}=[FILTERED] ${T}=[redacted] ok`]], { people: true })
})

test('a link to a line of a commit is no secret, and one with a key in it is', () => {
  const sha = '3f2a9c1d2e4b5a6978879605f4e3d2c1b0a99887'
  for (const row of [`トークンは https://github.com/acme/shop/blob/${sha}/src/token.ts#L4 で作る。`, 'token: https://console.example.com/iam?project=shop-prod-123456', `token: https://github.com/acme/shop/commit/${sha}`, 'token: https://support.example.com/articles/360045678912-Token-auth']) for (const options of [{ path: 'a.md' }, { path: 'inputs/a.txt', people: true }, { notes: true }]) assert.equal(mask(row, options), row)
  leaves([['a.yml', '@T@: https://example.com/internationalization/x']]); assert.ok(!isSecret(0, `https://hooks.example.com/x/${V}${V}`))
  hides([['a.yml', '@T@: https://hooks.example.com/x/@V@@V@', '@T@: @V@'], ['a.yml', '@T@: https://hooks.example.com/x/@V@-@V@', '@T@: @V@']], { made: true })
})

test('full-width letters and other dashes make no difference to an address and a number', () => {
  const log = row => mask(row, { path: 'inputs/a.log', people: true })
  for (const row of ['０９０−１２３４−５６７８', '090−1234−5678', '０３－１２３４－５６７８', 'ｈａｎａｋｏ＠ｅｘａｍｐｌｅ．ｊｐ']) assert.equal(log(`連絡先 ${row} まで`), '連絡先 **** まで', row)
  assert.equal(log('単価＠100 円、合計＠5'), '単価＠100 円、合計＠5')
})

test('a log about a token keeps the numbers of the trace', () => leaves([
  ['a.log', '{"level":"error","pod":"shop-api-7d9f8b6c5-x2x9q","msg":"@T@ expired","trace":"8f3a91c27b4d4e8a","span":"b7f3a91c55d0"}']
], { people: true }))

test('of several pairs in one line only the value of the secret is hidden', () => {
  hides([['a.json', '{ "image": "registry.local/shop:build-7c9f1ab2x", "@P@": "@V@", "charset": "utf8mb4_bin", "collation": "utf8mb4_0900_ai_ci", "requestId": "8f14e45fceea167a" }'], ['a.sql', "INSERT INTO settings (host, @P@, request_id) VALUES ('db1', '@V@', '8f14e45fceea167a');"], ['a.sh', 'mysqldump --@P@=@V@ --default-character-set=utf8mb4 shop']])
  hides([['a.log', 'start cache_ttl=sid @P@=@V@ locale=ja-JP'], ['a.log', 'start x-csrf-@T@ @P@=@V@ locale=ja-JP']], { people: true })
  // Any other name may stand for the secret, and so may a value whose column says nothing.
  hides([['a.log', '{"message":"@P@ changed","new":"@V@"}'], ['a.sql', "INSERT INTO settings (name, value) VALUES ('smtp_@P@', '@V@');"]], { made: true })
})
