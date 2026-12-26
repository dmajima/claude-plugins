// Tables and settings put together by chance, the same ones in every run: exactly the values of the secret are hidden, and no other sign changes.
// A larger number of rounds and other seeds: ROUNDS=2000 SEED=7 node --test tests/investigation/random.test.mjs
import assert from 'node:assert/strict'
import test from 'node:test'
import { mask } from '../../../../distributions/claude-code/investigation/scripts/ledger/mask.mjs'

const rounds = Number(process.env.ROUNDS ?? 60), seed = Number(process.env.SEED ?? 1)
let state = seed
const random = below => { state = (state + 0x6D2B79F5) | 0; let t = Math.imul(state ^ (state >>> 15), 1 | state); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) % below }, pick = list => list[random(list.length)]
const some = (list, size) => { const found = new Set(); while (found.size < size) found.add(pick(list)); return [...found] }
// Nobody writes these by hand: small and capital letters with digits between them. One that ends like a name by chance, as in "…Pw", would be taken for one.
const made = () => { const signs = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789'; let value; do value = Array.from({ length: 10 + random(6) }, () => pick(signs)).join(''); while (!/\d.*\d/.test(value) || !/[a-z]/.test(value) || !/[A-Z]/.test(value) || /p(?:w|ass)\d*$/i.test(value)); return value }
const secret = () => pick([made, made, () => pick(['sunflower', 'opensesame', 'maplegate']), () => pick(['maple-river-stone', 'green-apple-tree']), () => String(10000000 + random(89999999)), () => pick(['P@ssw0rd!', 'Summer#2026'])])()
const check = (path, text, values, options) => assert.equal(mask(text, { path, ...options }), values.reduce((left, value) => left.replaceAll(value, '****'), text), `seed ${seed}, ${path}\n${text}`)

test('of a table only the column of the secret is hidden, whatever stands beside it', () => {
  const names = ['ID', 'No.', '番号', '氏名', '氏名(カナ)', 'user_name', 'ログインID', 'role', '権限', '環境', 'host', 'ホスト名', 'URL', 'port', 'status', '登録日時(JST)', 'created_at', '備考', 'b2b_flg', '削除フラグ(0/1)', 'Tel.', 'amount', '件数', '種別', 'schema', 'nickname', 'birthday', 'plan', 'expires', 'gender', 'フリガナ', '性別', '対象', '更新者', 'プラン', '部門※']
  const secrets = ['パスワード', '初期パスワード', 'password', 'PASSWORD', 'PW', 'passwd', 'db_password', 'パスワード（初期）', 'client_secret', '秘密鍵', '暗証番号', 'login_password']
  const cells = ['1', '42', '1001', 'x', '○', '山田', '鈴木 花子', 'app01', 'admin', '検証', 'true', '2026-12-01', '2026/12/01 10:00', 'https://stg.example.com/', 'db1.example.com', '3306', 'OK', '有効', 'なし', 'ap-northeast-1', 'v1.2.3', 'see the wiki']
  const wide = text => [...text].reduce((sum, c) => sum + (c > '\u1100' ? 2 : 1), 0), pad = rows => { const size = rows[0].map((_, k) => Math.max(...rows.map(row => wide(row[k])))); return [rows.map(row => row.map((cell, k) => cell + ' '.repeat(size[k] - wide(cell)))), size] }
  const bars = row => `| ${row.join(' | ')} |`, rule = ([head]) => `|${head.map(() => '---').join('|')}|`, quoted = cell => `"${cell}"`, given = { people: true }
  const kinds = [
    ['docs/a.md', rows => [bars(rows[0]), rule(rows), ...rows.slice(1).map(bars)]], ['inputs/a.md', rows => [bars(rows[0]), rule(rows), ...rows.slice(1).map(bars)], given], ['docs/a.md', rows => [rows[0].join(' | '), rows[0].map(() => '---').join(' | '), ...rows.slice(1).map(row => row.join(' | '))]],
    ['inputs/ticket.md', rows => [`|${rows[0].join('|')}|h`, ...rows.slice(1).map(row => `|${row.join('|')}|`)], given], ['inputs/ticket.txt', rows => [`||${rows[0].join('||')}||`, ...rows.slice(1).map(row => `|${row.join('|')}|`)], given],
    ['a.csv', rows => rows.map(row => row.join(','))], ['inputs/a.csv', rows => rows.map(row => row.map(quoted).join(',')), given], ['a.csv', rows => rows.map(row => row.join(';'))], ['a.tsv', rows => rows.map(row => row.join('\t'))], ['inputs/a.txt', rows => rows.map(row => row.join('\t')), given], ['inputs/r.txt', rows => rows.map(row => row.join('|')), given],
    ['inputs/r.txt', rows => { const [lines, size] = pad(rows), line = `+${size.map(n => '-'.repeat(n + 2)).join('+')}+`; return [line, bars(lines[0]), line, ...lines.slice(1).map(bars), line] }, given], ['inputs/r.txt', rows => { const [lines, size] = pad(rows); return [` ${lines[0].join(' | ')}`, size.map(n => '-'.repeat(n + 2)).join('+'), ...lines.slice(1).map(row => ` ${row.join(' | ')}`)] }, given],
    ['a.html', rows => ['<table>', `<tr>${rows[0].map(cell => `<th>${cell}</th>`).join('')}</tr>`, ...rows.slice(1).map(row => `<tr>${row.map(cell => `<td>${cell}</td>`).join('')}</tr>`), '</table>']],
    // Without any sign for the names. They are written in one language then.
    ['b.html', rows => ['<table>', ...rows.map(row => `<tr>${row.map(cell => `<td>${cell}</td>`).join('')}</tr>`), '</table>'], {}, true], ['inputs/a.txt', rows => rows.map(row => `|${row.join('|')}|`), given, true], ['inputs/a.txt', rows => pad(rows)[0].map(row => row.join('   ').trimEnd()), given, true]
  ]
  for (let round = 0; round < rounds; round++) for (const [path, write, options, isBare] of kinds) {
    const isJapanese = random(2) === 1, isOwn = name => !isBare || /[^\x00-\x7f]/.test(name) === isJapanese, pool = names.filter(isOwn), size = 3 + random(4), at = random(size), head = some(pool, size).map((name, k) => k === at ? pick(secrets.filter(isOwn)) : name), values = Array.from({ length: 1 + random(4) }, secret)
    check(path, write([head, ...values.map(value => head.map((_, k) => k === at ? value : pick(cells)))]).join('\n') + '\n', values, options)
  }
})

test('of many settings only the value of the secret is hidden, in a file, in a program and in a log', () => {
  const names = ['host', 'port', 'user', 'name', 'region', 'timeout', 'max_retries', 'log_level', 'bucket', 'endpoint', 'debug', 'locale', 'image', 'version', 'commit', 'request_id', 'prefix', 'schema', 'queue', 'cache_ttl', 'charset', 'driver', 'sender', 'theme', 'workers', 'trace_id', 'label', 'primary', 'session_timeout', 'cookie_name', 'public_key', 'cache_key', 'token_ttl', 'password_min_length', 'auth_mode']
  const secrets = ['password', 'db_password', 'passwd', 'client_secret', 'secret_key', 'smtp_password', 'admin_pw', 'private_key', 'passphrase', 'jwt_secret'], common = ['db1.example.com', 'app', 'shop', 'ap-northeast-1', 'info', 'utf8mb4_bin', 'true', '30', '3306', 'https://api.example.com/v1/orders', '1.2.3', '2026-12-01', 'Asia/Tokyo', 'orders-created', 'ja-JP', 'v2', 'dark']
  const own = { image: 'registry.local/shop:build-20261201-7c9f1ab', commit: '3f2a9c1d2e4b5a69788796', request_id: '8f14e45fceea167a', trace_id: '7c9f1ab2', version: '2026.12.01-7c9f1ab' }
  const camel = name => name.replace(/_(\w)/g, (_, c) => c.toUpperCase()), pascal = name => camel(name).replace(/^./, c => c.toUpperCase()), upper = name => name.toUpperCase(), given = { people: true }
  const kinds = [
    ['a.yml', pairs => ['db:', ...pairs.map(([name, value]) => `  ${name}: "${value}"`)]], ['compose.yml', pairs => ['    environment:', ...pairs.map(([name, value]) => `      - ${upper(name)}=${value}`)]], ['deploy.yaml', pairs => ['env:', ...pairs.flatMap(([name, value]) => [`  - name: ${upper(name)}`, `    value: "${value}"`])]],
    ['a.json', pairs => ['{', pairs.map(([name, value]) => `  "${camel(name)}": "${value}"`).join(',\n'), '}']], ['b.json', pairs => [`{ ${pairs.map(([name, value]) => `"${name}": "${value}"`).join(', ')} }`]], ['a.ini', pairs => ['[db]', ...pairs.map(([name, value]) => `${name} = "${value}"`)]], ['a.xml', pairs => ['<config>', ...pairs.map(([name, value]) => `  <${name}>${value}</${name}>`), '</config>']], ['web.config', pairs => pairs.map(([name, value]) => `<add key="${pascal(name)}" value="${value}" />`)],
    ['a.sh', pairs => pairs.map(([name, value]) => `export ${upper(name)}="${value}"`)], ['a.js', pairs => ['export const config = {', ...pairs.map(([name, value]) => `  ${camel(name)}: '${value}',`), '}']], ['a.py', pairs => ['CONFIG = {', ...pairs.map(([name, value]) => `    "${name}": "${value}",`), '}']], ['a.php', pairs => ['return [', ...pairs.map(([name, value]) => `    '${name}' => env('${upper(name)}', '${value}'),`), '];']], ['A.java', pairs => pairs.map(([name, value]) => `    config.set${pascal(name)}("${value}");`)], ['A.cs', pairs => pairs.map(([name, value]) => `    ${pascal(name)} = "${value}",`)], ['main.tf', pairs => ['resource "x" "y" {', ...pairs.map(([name, value]) => `  ${name.padEnd(20)} = "${value}"`), '}']],
    ['a.sql', pairs => [`INSERT INTO settings (${pairs.map(([name]) => name).join(', ')}) VALUES (${pairs.map(([, value]) => `'${value}'`).join(', ')});`]], ['inputs/a.log', pairs => [`{"level":"info",${pairs.map(([name, value]) => `"${camel(name)}":"${value}"`).join(',')}}`], given], ['inputs/b.log', pairs => [`2026-12-01 10:00:00 INFO start ${pairs.map(([name, value]) => `${name}=${value}`).join(' ')}`], given]
  ]
  for (let round = 0; round < rounds; round++) for (const [path, write, options] of kinds) {
    const size = 3 + random(5), at = random(size), value = secret()
    check(path, write(some(names, size).map((name, k) => k === at ? [pick(secrets), value] : [name, own[name] ?? pick(common)])).join('\n') + '\n', [value], options)
  }
})

test('in a list without any names above it, the values stand behind the name of the secret', () => {
  const others = [['ホスト', 'db01'], ['ホスト名', 'web01'], ['ポート', '3306'], ['ユーザー名', 'yamada'], ['DB名', 'shop'], ['スキーマ', 'public'], ['バージョン', '15'], ['OS', 'Windows Server 2022'], ['タイムゾーン', 'Asia/Tokyo'], ['接続方式', 'SSH'], ['リージョン', 'ap-northeast-1'], ['ログインID', 'app01'], ['host', 'db01'], ['port', '5432'], ['user', 'shop'], ['timezone', 'Asia/Tokyo'], ['database', 'shop'], ['担当者', '山田'], ['環境', '検証']]
  const secrets = ['パスワード', 'DBパスワード', '初期パスワード', 'パスワード（初期）', 'PW', 'DB PW', 'Password', 'db_password', 'client_secret'], remarks = ['', '-', '共通', '変更済み', '担当に確認', '2026/12/01', '読み取り専用'], given = { people: true }
  const page = (row, sign) => `<tr><${sign}>${row[0]}</${sign}>${row.slice(1).map(cell => `<td>${cell}</td>`).join('')}</tr>`
  const kinds = [
    ['docs/a.md', row => `|${row.join('|')}|`], ['inputs/a.txt', row => `| ${row.join(' | ')} |`, given], ['docs/a.md', ([name, ...cells]) => `|~${name}|${cells.join('|')}|`], ['inputs/a.txt', ([name, ...cells]) => `|_. ${name} | ${cells.join(' | ')} |`, given], ['inputs/a.txt', ([name, ...cells]) => `||${name}|${cells.join('|')}|`, given],
    ['a.csv', row => row.join(',')], ['a.tsv', row => row.join('\t')], ['inputs/a.txt', row => row.join('\t'), given], ['a.html', row => page(row, 'th')], ['a.html', row => page(row, 'td')]
  ]
  for (let round = 0; round < rounds; round++) for (const [path, write, options] of kinds) {
    const size = 2 + random(4), at = random(size), width = 1 + random(2), hasRemark = random(2) === 1, values = Array.from({ length: width }, secret), rows = some(others, size).map(([name, value], k) => [...(k === at ? [pick(secrets), ...values] : [name, ...values.map(() => value)]), ...(hasRemark ? [pick(remarks)] : [])])
    check(path, (path.endsWith('.html') ? ['<table>', ...rows.map(write), '</table>'] : rows.map(write)).join('\n') + '\n', values, options)
  }
})
