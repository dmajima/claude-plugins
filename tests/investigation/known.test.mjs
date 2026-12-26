// What a quotation teaches about the values that it hides, and what becomes of the ledger when a value turns out to be a secret later on. The values are made up here.
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { existsSync, readdirSync, readFileSync, rmSync } from 'node:fs'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { amend } from '../../plugins/investigation/references/scripts/ledger/amend.mjs'
import { heirsOf } from '../../plugins/investigation/references/scripts/ledger/heirs.mjs'
import { pinOf } from '../../plugins/investigation/references/scripts/ledger/level.mjs'
import { cover, isMixture, knownSecrets, mask, secretsIn, valuesIn, veilPatch, veilRows } from '../../plugins/investigation/references/scripts/ledger/mask.mjs'
import { openMemory } from '../../plugins/investigation/references/scripts/ledger/memory.mjs'
import { READING } from '../../plugins/investigation/references/scripts/ledger/outline.mjs'
import { worked } from './clock.mjs'
import { commit, handOn, open, project, put, result, run, sandbox } from './helper.mjs'

const strong = ['Zk4m', 'Q8tR2wXc'].join(''), second = ['Kd7L', 'm2Qp9RsT4'].join(''), low = ['k3y7m2q9', 'w4x8z1c5'].join(''), P = 'pass' + 'word', T = 'to' + 'ken', env = '.' + 'env'
const Q = { id: 'Q1', type: 'explain', text: 'q' }, notes = more => ({ title: 't', request: 'r', questions: [Q], ...more }), quote = (id, path, lines, expect) => ({ id, path, lines, expect, fact: 'f' })
const everything = t => { const ledger = t.ledger(); return JSON.stringify(ledger) + (ledger.hits ? readFileSync(join(t.dir, ledger.hits), 'utf8') : '') }
// Remember line `n` of a text, and see what is hidden in another one from then on.
function after(path, text, n = 0, { people = false } = {}) {
  const memory = openMemory(), rangesOf = tied => veilRows(text, { path, tied, people }).ranges[n]
  memory.learn(path, text.split('\n')[n], rangesOf(false), rangesOf(true))
  return other => cover(other, memory.spans(other))
}

// How a value counts from then on, when it stands behind a name
const strength = value => { const found = valuesIn('a.txt', value, [[0, value.length]], [[0, value.length]]); return found.has(value) ? found.get(value) ? 'weak' : 'strong' : 'none' }

describe('what is known from then on', () => {
  test('a value tells by itself how much it says', () => {
    const word = (...parts) => parts.join(''), table = {
      strong: [strong, strong + '!', low, 'Ab1Cd2Ef', word('Zk0-9', 'mQ8tR2w'), word('qwrtzp', 'sdfghjklmn'), '8f14e45fceea167a', word('Zk4mQ8/', 'tR2wXcLm9='), '/' + strong, word('Qwrtz2', 'Bcdfghkl9'), 'P@ssw0rd!', 'abcd1234', 'keyboard-cat-9x', 'Summer2026', word('!QAZ', '2wsx')],
      weak: ['ab12cd', 'Ab1Cd2E', 'a1b2c', 'x9k2', word('eztfkl', 'qcskaces'), word('1a^', '&*(9'), word('planet', '-summer-', 'stone'), word('diQw', 'kkRc'), word('vjtg', 'hhxg'), word('VJTG', 'HHXGQ'), '62787528', word('Maple', '@', 'Garden'), 'hanako.suzuki@example.com', 'hanako77@example.com', 'a@b.cc', 'sunflower!', 'open sesame now', word('correct horse ', 'battery staple'), '12345678', 'monkey-river-stone'],
      none: ['a1b', 'admin1', 'db01', 'maplecloud', 'administrator', 'Password' + '1', 'Uint8Array', 'Utf8JsonReader', 'must be at least 8 characters', 'please enter your name', 'sunflower', 'Shipping', 'MAINTENANCE', 'ab-cd', 'ab_cd-e', '1234567', 'vjtghhx', 'user' + 'Password', 'my sec' + 'ret key', 'work.sec' + 'ret', 'A-Za-z0-9', '[A-Za-z0-9+/=]+', '(?i)(' + P, '[^,;]{8,}x1', '\\bfoo\\s1ab', '[Ii][Dd]_x1', '0123456789abcdef', 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567', '-----BEGIN', '-----END RSA PRIVATE' + ' KEY-----', 'Math.random().toString(36)', '//example.com/mcp/v1', 'https://api.example.com/v1/orders-2', 'hooks.example.com/T0/B1x', '$HOME/keys/app-1', 'C:\\\\keys\\\\app-1.pem', '/etc/app/key-1.pem', 'keys/Prod2024Key1.pfx', '/app/keys/main', 'reset-pass' + 'word', 'development-key']
    }
    for (const [wanted, values] of Object.entries(table)) assert.deepEqual(values.filter(value => strength(value) !== wanted).map(value => value + ' ' + strength(value)), [], wanted)
  })

  test('a value with more words behind it, with a sign that ends it, or with marks around it', () => {
    for (const [path, text, n = 0] of [['a.txt', `${P}: ${strong}, user: app`], ['a.conf', `${P} = ${strong}, role = admin`], ['a.properties', `db.${P}=${strong}; db.user=app`], ['a.ini', `${P}=${strong}; the old one`], ['a.conf', `${P} ${strong}; user app;`], ['a.yml', `${P}: ${strong} / app`], ['a.txt', `${P}: "${strong}", user: app`],
      ['a.sh', `${P.toUpperCase()}=${strong}, USER=app`], ['a.yml', `- ${P}: ${strong}, changed in 2026`], ['a.md', `**${P}**: **${strong}**`], ['a.md', `Password: *${strong}* (prod)`], ['a.md', `| user | ${P} |\n| --- | --- |\n| bob | **${strong}** |`, 2], ['a.csv', `name,${P}\nbob,${strong}*`, 1], ['a.csv', `name,${P},${T}\nbob,${strong},*${second}`, 1],
      ['a.txt', `Set-Cookie: theme=dark; sid=${strong}`], ['a.yml', `url: postgres://app:${strong}@db/shop?sslmode=require`]]) { assert.ok(!mask(text, { path }).includes(strong), text); assert.equal(after(path, text, n)(`go ${strong} now`), 'go **** now', `${path} ${text}`) }
    // Of several values on one line, each one
    for (const [path, text] of [['a.yml', `api_${T}s: ${strong}, ${second}`], ['a.yml', `${P}: ${strong} # before: ${second}`], ['a.txt', `Cookie: a=${strong}; b=${second}`]]) assert.equal(after(path, text)(`${strong} / ${second}`), '**** / ****', text)
  })

  test('the heading of a table, another word behind the value and a sign at its end count as well', () => {
    const phrase = ['planet', 'summer', 'stone'].join('-'), other = ['k3y7m', '2q9w4x'].join('')
    // Only the heading tells what stands in this column, and only the name tells that the second word belongs to it.
    assert.equal(after('a.csv', `name,${P}\nbob,${phrase}`, 1)(`go ${phrase} now`), 'go **** now'); assert.equal(after('a.yml', `${P}: sunflower ${other}`)(`go ${other} now, sunflower`), 'go **** now, sunflower')
    assert.equal(after('a.yml', `${P}: ${strong}!`)(`go ${strong}! now, ${strong} then`), 'go **** now, **** then'); assert.ok(secretsIn([`NOTE=see ${strong}.`]).has(strong)); assert.ok(secretsIn([`postgres://app:${phrase}@db/x`]).has(phrase)); assert.ok(secretsIn(['BUILD=' + ['Zk4mQ8/', 'tR2wXcLm9='].join('')]).has(['Zk4mQ8/', 'tR2wXcLm9='].join('')))
    // A file that is too large or no text gives nothing, and the others still count.
    const root = sandbox('inv-'); put(root, 'big', `API_KEY=${second}\n` + 'x'.repeat(1024 * 1024)); put(root, 'odd', Buffer.from([0, 1, 2, 0xff, 0xfe, 0, 9])); put(root, 'good', `API_KEY=${strong}\n`); assert.deepEqual([...knownSecrets(['big', 'odd', 'none', 'good'].map(name => join(root, name))).keys()], [strong])
  })

  test('a name in a sentence takes its value along, whatever marks stand around the name', () => {
    for (const row of [`**Password:** ${strong}`, `*Password:* ${strong}`, `__Password:__ ${strong}`, `- **Password:** \`${strong}\``, `<b>Password:</b> ${strong}`, `**API Key:** ${strong}`, `**Password** (staging): ${strong}`, `**パスワード：** ${strong}`]) assert.ok(!mask(row, { path: 'a.md' }).includes(strong), row)
    for (const row of ['**Password:** must hold a digit', '**Token:** see the wiki']) assert.equal(mask(row, { path: 'a.md' }), row)
  })

  test('what stands in when nothing is given is a value as well', () => {
    // An ordinary word shows that the way of writing is known, and not only the shape of the value.
    const name = 'DB_' + P.toUpperCase(), low = ['planet', 'summer', 'stone'].join('-')
    for (const [path, row] of [['a.php', `$p = getenv('${name}') ?: '${low}';`], ['a.pl', `my $p = $ENV{${name}} // '${low}';`], ['a.rs', `let p = env::var("${name}").unwrap_or("${low}".into());`], ['a.java', `String p = Optional.ofNullable(System.getenv("${name}")).orElse("${low}");`], ['a.py', `p = config("${name}", default="${low}")`], ['a.j2', `x: {{ db_${P} | default('${low}') }}`], ['a.rb', `p = ENV.fetch("${name}") { "${low}" }`]]) {
      assert.ok(!mask(row, { path }).includes(low), row); assert.equal(after(path, row)(`go ${low} now`), 'go **** now', row)
    }
    for (const [path, row] of [['a.php', "$r = getenv('REGION') ?: 'ap-northeast-1a';"], ['a.rs', 'let r = env::var("REGION").unwrap_or("ap-northeast-1a".into());'], ['a.py', 'r = config("REGION", default="ap-northeast-1a")']]) assert.equal(mask(row, { path }), row)
  })

  test('some values count only where they stand as a word of their own, and a plain word only in its own line', () => {
    for (const word of [['planet', 'summer', 'stone'].join('-'), ['diQw', 'kkRc'].join(''), ['62787', '528974'].join(''), ['Maple', '@', '123'].join(''), 'hanako.suzuki@example.com']) {
      const shown = after('a.yml', `${P}: ${word}`); assert.deepEqual([shown(`go ${word} now`), shown(`go "${word}"`), shown(`${word}s`), shown(`x${word}`)], ['go **** now', 'go "****"', `${word}s`, `x${word}`], word)
    }
    for (const value of [strong, ['Ab1C', 'd2Ef'].join(''), 'x'.repeat(8) + '7y', 'qwrtzpsdfghjklmn'].slice(0, 3)) assert.equal(after('a.yml', `${P}: ${value}`)(`x${value}s`), 'x****s', value)
    // Nobody can pronounce it, or a sign stands at its end. Where the sign parts it from the word beside it, it is a word of its own.
    const odd = ['vjtg', 'hhxg'].join(''), signed = ['+maple', 'rain', 'park+'].join('-'); assert.equal(after('a.yml', `${P}: ${odd}`)(`go ${odd} now`), 'go **** now'); assert.deepEqual(['go x' + signed + 'y', 'go ' + signed].map(after('a.md', `${P}: "${signed}"`)), ['go x****y', 'go ****'])
    for (const word of ['sunflower', 'Shipping', 'MAINTENANCE', 'ab-cd', 'ab_cd-e', '1234567', 'my ' + 'sec' + 'ret key', 'user' + 'Password', '/etc/app/key-1.pem', 'config/gcp-key-1.json']) { const row = `${P}: ${word}`, shown = after('a.yml', row); assert.equal(shown(`go ${word} now`), `go ${word} now`, word); if (!mask(row, { path: 'a.yml' }).includes(word)) assert.equal(shown(`  ${row}`), `  ${P}: ****`) }
  })

  test('what only looks like a value is hidden in its own line at most', () => {
    // A regular expression, an alphabet, the frame of a key, a call, an address, a file and a name
    const frame = '-----BEGIN PRIVATE' + ' KEY-----'
    for (const [path, row, word] of [['a.md', 'AccountKey=[A-Za-z0-9+/=]+', 'A-Za-z0-9'], ['a.py', `"generic_${P}": r"(?i)(${P}|${T})\\s*[:=]\\s*[^,]{8}",`, `(?i)(${P}`], ['a.py', `ACTIVE_${T.toUpperCase()} = "0123456789abcdef"`, '0123456789abcdef'], ['a.json', `"private_key": "${frame}\\nabc"`, frame], ['a.yml', `${T}: Math.random().toString(36)`, 'Math.random().toString(36)'],
      ['a.yml', `${T}: //example.com/mcp/v1`, '//example.com/mcp/v1'], ['a.yml', `${P}: $HOME/keys/app-${T}`, `$HOME/keys/app-${T}`], ['a.yml', `${P}: work.${'sec' + 'ret'}`, `work.${'sec' + 'ret'}`]]) assert.equal(after(path, row)(`go ${word} now`), `go ${word} now`, row)
    assert.equal(after('a.yml', `${P}: ${T}=//example.com/mcp/v1`)('go //example.com/mcp/v1'), 'go //example.com/mcp/v1')
    // A generated value may begin like the path of a file, or hold the same signs as an expression.
    for (const value of ['/' + strong + '/' + second, '//' + low, `${strong}/${second}=`, `${strong}(${second})`, `[${strong}]${second}`]) assert.ok(!after('a.yml', `${P}: ${value}`)(`go ${value} now`).includes(strong) || value.includes(low), value)
    assert.equal(after('a.yml', `${P}: //${low}`)(`go //${low} now`), 'go **** now')
    const slashed = ['BZ4', 'XCpfzEYN'].join('/'); assert.deepEqual(['xkqzwvpl/mtrbdfgh', 'PROD/DB1', '#1a^&*'].map(value => mask(`${P}: "${value}"`, { path: 'a.yml' }).includes(value)), [false, true, false]); assert.deepEqual([slashed, 'prod/orders-db', 'Teams/OrdersDb', 'teams/shop/db2'].map(value => mask(`${P}: ${value}`, { path: 'a.yml' }).includes(value)), [false, true, true, true]); assert.equal(after('a.yml', `${P}: ${slashed}`)(`go ${slashed} now`), 'go **** now')
    // A short value counts as a word of its own.
    const shown = after('a.yml', `${P}: ab12cd`); assert.deepEqual([shown('go ab12cd now'), shown('toolu_ab12cd9'), shown('xab12cd')], ['go **** now', 'toolu_ab12cd9', 'xab12cd'])
  })

  test('neither the beginning of a call nor the names of cookies are values', () => {
    assert.equal(after('app.min.js', `x=s.replace(/"/g,"");y=/"/g;o.setPassword=function(e,p){e.${P}="";return p}`)('on("click", function(e) {'), 'on("click", function(e) {'); assert.equal(after('a.yml', `${P}: ${strong}(x,y`)(`go ${strong}(x,y now`), 'go **** now')
    // In a packed program pieces of the code stand where a value could stand. In a line that somebody wrote they are values.
    const packed = row => `${'a.b(1);'.repeat(200)}${row};${'c.d(2);'.repeat(20)}`; for (const piece of ['{serializedName:', 'before{content:', 'Math.log1p']) assert.equal(after('a.txt', packed(`x.${P}=${piece}`))(`go ${piece} serializedName now`), `go ${piece} serializedName now`); assert.equal(after('a.txt', packed(`x.${P}=${strong}`))(`go ${strong} now`), 'go **** now'); assert.equal(after('a.yml', `${P}: maple(rain-42`)('go maple(rain-42 now'), 'go **** now')
    const cookies = after('a.txt', `Cookie: theme=dark; sid=${strong}; lang=ja-JP`), set = after('a.log', `Set-Cookie: sid=${strong}; Path=/shop; HttpOnly; SameSite=Lax`); for (const shown of [cookies, set, after('a.log', `GET / Cookie: theme=dark-mode; sid=${strong}; lang=ja-JP`, 0, { people: true }), after('a.log', `Set-Cookie: sid=${strong}; Path=/shop-front; HttpOnly; SameSite=Lax-strict`, 0, { people: true })]) assert.equal(shown(`document.cookie = "theme=dark"; HttpOnly SameSite=Lax ${strong}`), 'document.cookie = "theme=dark"; HttpOnly SameSite=Lax ****')
  })

  test('of the settings, a value that nobody writes by hand counts under any name, and a key goes on over several lines', () => {
    const body = [1, 2].map(n => Buffer.from('made up line number ' + n).toString('base64')), hex = ['8f14e45fceea167a', '5a36dedd4bea2543'].join('')
    // The last line of a key is short, and too short a rest says nothing. What stands behind the closing mark is read as before.
    const short = Buffer.from('made up 1 abc').toString('base64'), rest = 'bW9kZTE1cA=='; assert.deepEqual([...secretsIn(['MODE=x', `TLS_KEY="-----BEGIN PRIVATE` + ' KEY-----', ...body, short, rest, '-----END PRIVATE' + ' KEY-----"', 'NAME=application', `API_KEY=${strong}`]).keys()], [...body, short, strong]); assert.deepEqual([...secretsIn(["TLS_KEY='x", short, "'", body[0]]).keys()], [short, body[0]])
    for (const [row, value] of [[`SENTRY_DSN=https://${hex}@o1.example.io/42`, hex], [`HASH_SALT=${low}`, low], [`BUILD=${strong}`, strong], [`API_KEY=${strong}, ${second}`, second]]) assert.ok(secretsIn([row]).has(value), row)
    for (const row of ['AWS_REGION=ap-northeast-1', 'IMAGE_TAG=Release2024Build7A', 'LICENSE=ABCD-1234-EFGH-5678', `REV=${'9f8e7d6c5b'.repeat(4)}`, 'API_BASE_URL=https://api.example.com/v1/orders', 'NAME=X509Certificate2']) assert.equal(secretsIn([row]).size, 0, row)
    const made = [strong, strong.slice(0, 10), low, hex, hex + hex, ['Qwrtz2', 'Bcdfghkl9'].join(''), ['AbaCod3', 'EfuGi'].join(''), ['Zk4mQ8/', 'tR2wXcLm9='].join('')], other = [strong.slice(0, 9), low.slice(1), 'X509Certificate2', 'XMLHttpRequest2Handler', 'utf8mb4', '9f8e7d6c5b'.repeat(4), 'ap-northeast-1', 'MyApp-Server2', 'AbCdEfGhIjKlMnOp', '1234567890123456', 'https://x.example/' + strong, '0123456789abcdef', 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567', 'Release-1.2.3-Beta4', `run(${strong})`]
    assert.deepEqual([made.filter(value => !isMixture(value)), other.filter(isMixture)], [[], []])
  })

  test('whatever a line hides is known afterwards, however it was written, in a file, in a log and in a change', () => {
    const values = [['planet', 'summer', 'stone'].join('-'), strong, low, 'k3y7m2q9' + 'w4x8', ['Zk4mQ8/', 'tR2wXcLm9+aB3'].join(''), ['62787', '528974'].join(''), ['diQw', 'kkRc'].join(''), ['Maple', '@', '123!'].join('')], U = P.toUpperCase()
    const forms = v => [`${P}: ${v}`, `${P}: ${v}, user: app`, `"${P}": "${v}",`, `const ${P} = "${v}"`, `DB_${U}=${v}`, `<${P}>${v}</${P}>`, `# ${P}: ${v}`, `* ${P}: **${v}**`, `| ${P} | ${v} |`, `| ${P} | **${v}** |`, `パスワードは ${v} です`, `mysql -u root -p${v} shop`, `<add key="${P}" value="${v}" />`, `'${P}' => '${v}',`, `Server=db;Uid=a;Pwd=${v};`, `postgres://app:${v}@db/shop`, `$p = getenv('DB_${U}') ?: '${v}';`, `The ${P} is "${v}".`, `INSERT INTO users (name, ${P}) VALUES ('bob', '${v}');`, `**Password:** ${v}`, `requirepass ${v}`, `user admin ${P} ${v}`, `ID/PW: admin/${v}`, `Authorization: Bearer ${v}`, `api_${T}: ${v} # since May`]
    let hidden = 0
    for (const path of ['a.yml', 'a.md', 'a.txt', 'a.conf', 'a.log', 'a.xml']) for (const v of values) for (const [n, row] of forms(v).entries()) {
      // Words behind the name of a token are the name of something more often than a secret.
      if (v === values[0] && row.startsWith('api_')) continue
      const patch = `@@ -6,1 +6,1 @@ ${row}\n-  - a\n+  - b`, before = ['top', row, '  1', '  2', '  3', '  - a'].join('\n'), change = `@@ -1,2 +1,3 @@\n x\n+${row}\n y`
      for (const [role, veil] of [['file', tied => veilRows(row, { path, tied })], ['log', tied => veilRows(row, { path, tied, people: true })], ['added', tied => veilPatch(change, { path, tied, after: `x\n${row}\ny` })], ...(/^\w/.test(row) ? [['heading', tied => veilPatch(patch, { path, tied, before })]] : [])]) {
        const all = veil(false), { ranges } = veil(true), memory = openMemory(); if (all.shown.join('\n').includes(v)) continue
        hidden++; all.rows.forEach((one, i) => { if (all.ranges[i].length) memory.learn(path, one, all.ranges[i], ranges[i]) }); const other = `go ${v} now`; assert.equal(cover(other, memory.spans(other)), 'go **** now', `${path} ${role}: ${forms('V')[n]} (${v})`)
      }
    }
    assert.ok(hidden > 3500, String(hidden))
  })

  test('what is known goes on as it was: how a value counts, and that a line was seen', () => {
    const phrase = ['planet', 'summer', 'stone'].join('-'), row = `${P}: ${phrase}`, memory = openMemory(), learn = one => { const { ranges: [ranges] } = veilRows(row, { path: 'a.yml' }); one.learn('a.yml', row, ranges, ranges) }; learn(memory); memory.keep(strong)
    const again = openMemory(JSON.parse(JSON.stringify(memory))); learn(again); again.keep(strong, true); assert.ok(!again.isDirty); assert.equal(mask(`${phrase} ${phrase}s x${strong}s`, { known: again }), `**** ${phrase}s x****s`)
    // Of an environment file no rule hides this line, and yet its value is known.
    const hex = ['8f14e45fceea167a', '5a36dedd4bea2543'].join(''); assert.equal(after(env, `SENTRY_DSN=https://${hex}@o1.example.io/42`)(`go ${hex} now`), 'go **** now')
  })

  test('a line that repeats the same name thousands of times is read in a moment', () => {
    const started = worked(); for (const path of ['a.txt', 'a.yml']) assert.equal(mask(`${P}=`.repeat(15000) + strong, { path }), `${P}=****`)
    assert.ok(worked() - started < 5000)
    // A picture that is written into one line of a page holds such names by chance. Twice as much of it takes twice as long, and not four times. This much would take many minutes otherwise.
    const picture = 'iVBORkeyw0KGgoAuthAAPass'.repeat(50000), page = { 'a.html': `<p>a</p>\n<img src="data:image/png;base64,${picture}">\n<p>b</p>`, 'a.svg': `<svg>\n<image href="data:image/png;base64,${picture}"/>\n</svg>`, 'a.xml': `<a>\n<data>${picture}</data>\n</a>`, 'a.css': `a { background: url(data:${picture}) }`, 'a.json': `{ "logo": "${picture}" }`, 'a.md': `![x](data:${picture})`, 'a.eml': picture }, began = worked()
    for (const [path, text] of Object.entries(page)) mask(text, { path, people: path === 'a.eml' }); assert.ok(worked() - began < 30000, `${worked() - began} ms`)
  })
})

describe('what took the place of a hidden value', () => {
  const found = (lines, text) => [...new Set(heirsOf([lines].flat())(text).map(([from, to]) => text.slice(from, to)))], phrase = ['maple', 'river', 'stone'].join('-')
  test('the words before it tell the place, whatever else changed in that line', () => {
    for (const [line, now] of [['画面には app / **** で入る（11 月に変更）。', `画面には app / ${second} で入る（12 月に変更）。`], ['  return connect("db1", "****", 30)', `\treturn connect("db1", "${second}", 60) // 2026-12-01`], ['"login": "****"', `  "login": "${second}",`], ['合い札は 「****」', `合い札は 「${second}」 です`], ['The door opens with ****.', `Ask Bob. The door opens with ${second} since May`], ['a **** b then the gate wants **** too', `x\nnow the gate wants ${second}, please\ny`]]) assert.deepEqual(found(line, now), [second], now)
    // Where all the other words are the same, any word is the value.
    for (const value of [second, phrase, 'sunflower', '62787528']) assert.deepEqual(found('画面には app / **** で入る。', `x\n  画面には app / ${value} で入る。\ny`), [value])
    // Four letters are enough where the line begins with them, and six elsewhere.
    assert.deepEqual([found('door **** at noon', `door ${second} b`), found('the door **** at noon', `a door ${second} b`), found('a wooden **** at noon', `b wooden ${second} c`)], [[second], [], [second]])
    // Each of two values, and in the text of many lines the right place of each
    const text = `a\n  try ${second} or ${strong} here\n`; assert.deepEqual(heirsOf(['try **** or **** here'])(text).map(([from, to]) => text.slice(from, to)).sort(), [second, strong])
  })
  test('where these words say too little, or another word stands there, nothing is taken for one', () => {
    for (const [line, now] of [['value: ****', 'value: registry.local/shop:build-20261201-7c9f1ab'], ['- name: "****"', '- name: "t1a2b3c4d5"'], ['default = "****"', 'default = "ami-0a1b2c3d4e5f67890"'], ['101,****,0012,A12B34C5', '102,b77k21m3,0012,A12B34C5'], ['id: **** x', 'id: 7c9f1ab2 y'], ['The door opens with ****', 'The window opens to 7c9f1ab2'], ['The door opens with **** at noon', 'The door opens with care and a key'], ['The door opens with ****', `The door opens with ****`], ['The door opens with… ****', `The door opens with… ${second}`], ['no star here', `no star here ${second}`], ['order 1001 mail=**** item=A12B34C5', 'order 1002 mail=none item=B77K21M3'], ['a glass door ****', `the brass door ${second}`], ['doors ****!', `doors ${second}?`.replace('doors', 'door s')], ['x', second]]) assert.deepEqual(found(line, now), [], now)
    assert.deepEqual(found([], second), [])
  })
  test('a line beside it is no such line: one that the ledger shows, and one of the same kind while the earlier value still stands', () => {
    const at = (text, word) => [[text.indexOf(word), text.indexOf(word) + word.length]], shown = (lines, text, sure) => heirsOf(lines)(text, sure).map(([from, to]) => text.slice(from, to))
    assert.deepEqual(shown(['login("bob", "****")', 'login("bob", "wrong-one")'], 'login("bob", "wrong-one")\nlogin("bob", "other-one")'), ['other-one'])
    const both = `x\n  login("bob", "${strong}")\n  login("bob", "other-one")\n  login("bob", "${second}")\n`; assert.deepEqual([...new Set(shown(['login("bob", "****")'], both, at(both, strong)))], [strong, second]); assert.ok(shown(['login("bob", "****")'], both).includes('other-one'))
    // It counts where the earlier value stands, not that it stands anywhere.
    const moved = `say ${strong}\nlogin("bob", "other-one")`; assert.deepEqual(shown(['login("bob", "****")'], moved, at(moved, strong)), ['other-one']); const far = 'y'.repeat(600) + `${strong}\nlogin("bob", "other-one")`; assert.deepEqual(shown(['login("bob", "****")'], far, at(far, strong)), ['other-one'])
  })
  test('thousands of recorded lines cost no time', () => {
    const rows = Array.from({ length: 20000 }, (_, i) => `row ${i} of the great table holds ${second}${i} at its end`), began = worked(), all = heirsOf(rows.slice(0, 2000).map(row => row.replace(/\S+ at its end$/, '**** at its end')))(rows.join('\n')); assert.equal(new Set(all.map(([from]) => from)).size, 20000); assert.ok(worked() - began < 5000, `${worked() - began} ms`)
  })
})

test('a ledger loses such a value wherever it stands as text, also a piece of it at the end of a long line', () => {
  const memory = openMemory(), unit = READING + ':u', evidence = (id, excerpt, more) => ({ id, kind: 'file', path: `src/${strong}.js`, unit, copies: 1, excerpt, fact: 'f', ...more }), hit = (line, text, more) => ({ q: 'Q1', path: 'a', line, file: READING + ':f', text, by: ['S1'], ...more })
  const [first, last] = [strong.slice(0, 5), strong.slice(-5)], ledger = { rules: 8, title: `Why ${strong}`, request: 'r', origin: `by ${strong}`, questions: [{ id: 'Q1', type: 'explain', text: `q ${strong}`, public: [strong], checks: [{ id: 'K1', text: strong }] }], claims: [{ id: 'C1', q: 'Q1', text: `It is ${strong}`, supports: ['E1'] }, { id: 'C2', q: 'Q1', text: 'It runs', supports: ['E2'] }], gaps: [], next: [{ text: `Ask ${strong}` }], reviews: [], briefs: [],
    scans: [{ id: 'S1', q: 'Q1', find: strong }, { id: 'S2', q: 'Q1', find: 'run' }], evidence: [evidence('E1', `go ${strong}`), evidence('E2', `…${last} run ${first}…`, { cut: true }), evidence('E3', `${last} run ${first}`), evidence('E4', `…${strong.slice(-3)} run ${strong.slice(0, 3)}…`, { cut: true }), evidence('E5', `**** ${strong}`, { copies: 2 }), evidence('E6', 'nothing')] }
  const hits = [hit(1, `run ${strong}`, { label: `l ${strong}`, as: 'in' }), hit(2, `…${last} x ${first}…`, { mark: 'm' }), hit(3, `${last} x ${first}`), hit(4, `**** ${strong}`), hit(5, 'plain')]
  const pinned = id => pinOf(ledger.claims.find(claim => claim.id === id), ledger, hits); ledger.briefs = [{ id: 'B1', for: 'claim-refuter', targets: { C1: pinned('C1'), C2: 'another one', C9: 'gone' } }]
  const places = text => { const found = []; for (let at = text.indexOf(strong); at >= 0; at = text.indexOf(strong, at + 1)) found.push([at, at + strong.length]); return found }
  assert.deepEqual(amend({ ledger, hits, memory }, places, [strong]).toSorted(), ['C1', 'E1', 'E2', 'E5', 'K1', 'Q1', 'S1', 'next', 'origin', 'title'])
  assert.deepEqual(ledger.evidence.map(e => e.excerpt), ['go ****', '…**** run ****…', `${last} run ${first}`, `…${strong.slice(-3)} run ${strong.slice(0, 3)}…`, '**** ****', 'nothing']); assert.deepEqual(hits.map(({ text }) => text), ['run ****', '…**** x ****…', `${last} x ${first}`, '**** ****', 'plain'])
  assert.deepEqual([ledger.title, ledger.request, ledger.origin, ledger.questions[0].text, ledger.questions[0].checks[0].text, ledger.claims[0].text, ledger.next[0].text, hits[0].label], ['Why ****', 'r', 'by ****', 'q ****', '****', 'It is ****', 'Ask ****', 'l ****'])
  // Names and what the user gives to everybody stay. A search without its words cannot be run again.
  assert.deepEqual([ledger.questions[0].public, ledger.evidence[0].path, ledger.scans[0], ledger.scans[1].find], [[strong], `src/${strong}.js`, { id: 'S1', q: 'Q1', find: '****', lost: true }, 'run'])
  // Only what was readable in full until now can be sealed, and an approval goes on for the same words.
  assert.deepEqual(ledger.evidence.map(e => e.seals), [{ lines: memory.seal(`go ${strong}`), only: true }, undefined, undefined, undefined, { lines: memory.seal(`**** ${strong}`) }, undefined]); assert.deepEqual(hits.map(one => one.seal), [memory.seal(`run ${strong}`), undefined, undefined, memory.seal(`**** ${strong}`), undefined])
  assert.deepEqual(ledger.briefs[0].targets, { C1: pinned('C1'), C2: 'another one', C9: 'gone' }); assert.deepEqual(amend({ ledger, hits, memory }, places, [strong]), [])
})

test('one field alone is enough to amend a ledger, and only what was readable in full can be sealed', () => {
  const memory = openMemory(), places = text => { const at = text.indexOf(strong); return at < 0 ? [] : [[at, at + strong.length]] }, fresh = () => ({ ledger: { title: 't', request: 'r', origin: '', questions: [{ id: 'Q1', text: 'q' }], claims: [{ id: 'C1', q: 'Q1', text: 'c', supports: [] }], evidence: [{ id: 'E1', kind: 'file', unit: READING + ':u', excerpt: 'e', fact: 'f' }], gaps: [{ id: 'G1', text: 'g' }], next: [{ text: 'n' }], reviews: [{ brief: 'B1', target: 'C1', tried: ['t'], note: 'r' }], briefs: [], scans: [{ id: 'S1', q: 'Q1' }] }, hits: [{ q: 'Q1', path: 'a', line: 1, text: 'h', by: ['S1'] }], memory })
  const fields = [['title'], ['request'], ['origin'], ['questions', 0, 'text'], ['claims', 0, 'text'], ['evidence', 0, 'excerpt'], ['evidence', 0, 'fact'], ['gaps', 0, 'text'], ['next', 0, 'text'], ['reviews', 0, 'note'], ['reviews', 0, 'tried', 0], ['scans', 0, 'find'], ['scans', 0, 'regex']], words = `x ${strong} y`
  for (const path of fields) { const state = fresh(); path.slice(0, -1).reduce((at, key) => at[key], state.ledger)[path.at(-1)] = words; assert.equal(amend(state, places, [strong]).length, 1, path.join('.')); assert.equal(path.reduce((at, key) => at[key], state.ledger), 'x **** y', path.join('.')) }
  for (const field of ['text', 'label', 'reason']) { const state = fresh(); state.hits[0][field] = words; assert.deepEqual([amend(state, places, [strong]), state.hits[0][field]], [['S1'], 'x **** y'], field) }
  assert.deepEqual(amend(fresh(), places, [strong]), [])
  // Stars of an older reading may cover anything. A change, a line that is shown in part, and what has a seal get none.
  const sealed = more => { const state = fresh(); Object.assign(state.ledger.evidence[0], { excerpt: words, ...more }); amend(state, places, [strong]); return state.ledger.evidence[0].seals }, own = { lines: memory.seal(words) }
  assert.deepEqual([sealed(), sealed({ excerpt: '**** ' + words }), sealed({ excerpt: '**** ' + words, unit: '3:u' }), sealed({ kind: 'commit' }), sealed({ cut: true }), sealed({ seals: { lines: 'before' } })], [own, { lines: memory.seal('**** ' + words) }, undefined, undefined, undefined, { lines: 'before' }])
  const hit = more => { const state = fresh(); Object.assign(state.hits[0], { text: words, ...more }); amend(state, places, [strong]); return state.hits[0].seal }; assert.deepEqual([hit(), hit({ mark: 'm' })], [memory.seal(words), undefined])
})

describe('what turns out to be a secret after it was recorded', { concurrency: 6 }, () => {
  test('where a value was hidden, the next one is a secret as well, and a printed result knows its columns far below them', async () => {
    const code = value => `export function connect(limit) {\n  return open('${value}', limit)\n}\n`, root = project({ 'src/a.js': code(strong), '.env': `APP_${'SEC' + 'RET'}=${strong}\n` }), t = await open(root), third = ['Hq5T', 'v3Bn8LmW'].join(''), kept = () => readdirSync(t.dir).filter(name => /^(?:investigation\.json|hits-)/.test(name)).map(name => t.read(name)).join('\n')
    await t.add(notes({ evidence: [quote('E1', 'src/a.js', '1-3', 'connect')], scans: [{ id: 'S1', q: 'Q1', find: 'open(' }] })); assert.ok(!kept().includes(strong))
    // Nobody has told the settings yet.
    put(root, 'src/a.js', code(second)); const out = await t.do('recheck') + await t.do('history', '--since', 'E1') + await t.add({ scans: [{ id: 'S1' }], evidence: [quote('E2', 'src/a.js', '1-3', 'connect')] }); assert.ok(!out.includes(second)); assert.ok(!kept().includes(second)); assert.match(out, /^ {2}~ src\/a\.js:2 return open\('\*{4}', limit\) \(a hidden value in it changed\)$/m)
    put(t.dir, 'inputs/users.txt', `id  name  ${P}\n--- ----- ------------\n` + Array.from({ length: 700 }, (_, i) => `${100 + i} bob   ${i === 600 ? third : 'x'.repeat(12)}\n`).join('')); await t.add({ evidence: [{ ...quote('E3', 'inputs/users.txt', 603, 'bob'), kind: 'data', origin: 'ops' }] }); assert.equal(t.ledger().evidence[2].excerpt, '700 bob   ****')
    // The query stands above its result, and the names do not stand in the first lines of the file.
    const query = 'SELECT\n  u.id,\n  u.name,\n  u.secret_word\nFROM users u\nWHERE u.deleted = 0\nORDER BY u.id;\n\n', layouts = [[` id  | name | ${P} \n-----+------+----------\n`, value => `700 | bob  | ${value}`], [`id\tname\t${P}\n`, value => `700\tbob\t${value}`], [`| id | name | ${P} |\n|---|---|---|\n`, value => `| 700 | bob | ${value} |`], [`id,name,${P}\n1,app,x\n\n`, value => `700,bob,${value}`]]
    for (const [n, [names, row]] of layouts.entries()) { put(t.dir, `inputs/result-${n}.txt`, query + names + Array.from({ length: 700 }, (_, i) => row(i === 600 ? third : 'none') + '\n').join('')); const line = (query + names).split('\n').length + 600; await t.add({ evidence: [{ ...quote('E' + (4 + n), `inputs/result-${n}.txt`, line, 'bob'), kind: 'data', origin: 'ops' }] }); assert.equal(t.ledger().evidence.at(-1).excerpt, row('****')) }
  })
  test('a new value stays hidden although another word of its line changed too, in every operation that shows or records it', async () => {
    const page = (value, month) => `# Shop\n\n画面には app / ${value} で入る（${month} 月に変更）。\n困ったら運用担当に聞く。\n`, conf = value => `db:\n  ${P}: ${value}\n  host: db1\n`
    for (const value of [second, ['maple', 'river', 'stone'].join('-')]) {
      const root = project({ 'docs/env.md': page(strong, 11), 'conf.yml': conf(strong) }), t = await open(root), month = value === second ? 12 : 11
      await t.add(notes({ evidence: [quote('E1', 'conf.yml', '1-3', 'host'), quote('E2', 'docs/env.md', '3-4', '画面')], scans: [{ id: 'S1', q: 'Q1', find: '画面' }] }))
      put(root, 'docs/env.md', page(value, month)); put(root, 'conf.yml', conf(value))
      const out = await t.do('recheck') + await t.do('history', '--since', 'E2') + await t.add({ scans: [{ id: 'S1' }], evidence: [quote('E3', 'docs/env.md', '3-4', '画面')] }) + await t.do('show', '--q', 'Q1')
      assert.ok(!out.includes(value) && !everything(t).includes(value), value); assert.equal(t.ledger().evidence[2].excerpt, page('****', month).split('\n').slice(2, 4).join('\n'))
    }
  })
  test('a password that is an ordinary word of the same settings leaves these readable, and people may look for ordinary words', async () => {
    const compose = value => `db:\n  environment:\n    MYSQL_DATABASE: shop_app\n    MYSQL_USER: shop_app\n    MYSQL_${P.toUpperCase()}: ${value}\n`, root = project({ 'compose.yml': compose('shop_app'), 'init.sql': "GRANT ALL ON shop_app.* TO 'shop_app'@'%';\n", 'b.yml': compose('shop_app9x'), 'users.txt': 'admin and shop_app\n', '.env': `DB_${P.toUpperCase()}=admin1234\n` }), t = await open(root)
    await t.add(notes({ evidence: [quote('E1', 'compose.yml', '1-5', 'MYSQL'), quote('E2', 'init.sql', 1, 'GRANT')], claims: [{ id: 'C1', q: 'Q1', text: 'The database is shop_app', supports: ['E1'] }], scans: [{ id: 'S1', q: 'Q1', find: 'shop_app' }, { id: 'S2', q: 'Q1', find: 'admin' }] }))
    assert.deepEqual(t.ledger().evidence.map(e => e.excerpt), [compose('****').trimEnd(), "GRANT ALL ON shop_app.* TO 'shop_app'@'%';"])
    // The whole of it, or most of what nobody would say by chance, is still refused.
    for (const find of ['admin1234', 'min1234', 'shop_app9x']) await t.reject(/the search words hold a value that is hidden as a secret|scans\[0\]\.find: looks like a secret value/, { scans: [{ id: 'S9', q: 'Q1', find }] })
    // The same in XML. A value that nobody would choose for a name stays a secret, whatever else holds it.
    const xml = project({ 'web.config': `<add key="DbName" value="shop_app" />\n<add key="Db${P}" value="shop_app" />\n`, 'init.sql': "GRANT ALL ON shop_app.* TO 'x';\n", 'c.yml': `seed: ${strong}\n${P}: ${strong}\n`, 'd.txt': `say ${strong}\n` }), u = await open(xml)
    await u.add(notes({ evidence: [quote('E1', 'web.config', '1-2', 'add'), quote('E2', 'c.yml', '1-2', 'seed')], scans: [{ id: 'S1', q: 'Q1', find: 'shop' }] })); await u.add({ evidence: [quote('E3', 'init.sql', 1, 'GRANT'), quote('E4', 'd.txt', 1, 'say')] })
    assert.deepEqual(u.ledger().evidence.map(e => e.excerpt), [`<add key="DbName" value="shop_app" />\n<add key="Db${P}" value="****" />`, `seed: ****\n${P}: ****`, "GRANT ALL ON shop_app.* TO 'x';", 'say ****'])
  })
  test('a value that stands under a name such as "value" is remembered, and its neighbours under the same name stay readable', async () => {
    const key = P.toUpperCase(), phrase = ['orange', 'river', 'stone'].join('-'), files = value => ({
      'app.yaml': `env:\n  - name: DB_${key}\n    value: ${value}\n  - name: IMAGE\n    value: registry.local/shop:build-7c9f1ab2\n`, 'task.json': `{ "environment": [\n  { "name": "DB_${key}",\n    "value": "${value}" },\n  { "name": "IMAGE",\n    "value": "registry.local/shop:build-7c9f1ab2" }\n] }\n`, 'vars.tf': `variable "db_${P}" {\n  default = "${value}"\n}\nvariable "image" {\n  default = "registry.local/shop:build-7c9f1ab2"\n}\n` })
    for (const [path, text] of Object.entries(files(phrase))) {
      const root = project({ [path]: text, 'ops.md': `Say ${phrase} at the door.\n- build-7c9f1ab2: the fee was corrected\n` }), t = await open(root), rows = text.trimEnd().split('\n').length, image = text.split('\n').findIndex(row => row.includes('build-')) + 1
      await t.add(notes({ evidence: [quote('E1', path, `1-${image - 2}`, key === 'x' ? '' : /name|variable/.exec(text)[0])], scans: [{ id: 'S1', q: 'Q1', find: 'Say' }] })); await t.add({ evidence: [quote('E2', path, `${image - 1}-${rows}`, 'build-'), quote('E3', 'ops.md', '1-2', 'door')], claims: [{ id: 'C1', q: 'Q1', text: 'The image is build-7c9f1ab2', supports: ['E2'] }] })
      const [first, second_, third] = t.ledger().evidence.map(e => e.excerpt); assert.ok(first.includes('****') && !first.includes(phrase), path); assert.ok(second_.includes('build-7c9f1ab2'), path); assert.equal(third, 'Say **** at the door.\n- build-7c9f1ab2: the fee was corrected', path)
      await t.reject(/looks like a secret value|hidden as a secret/, { scans: [{ id: 'S9', q: 'Q1', find: phrase }] })
    }
  })
  test('the rows of a table that hides one column keep the others, and a refusal shows which word it means', async () => {
    const root = project({ 'conf.yml': `${P}: ${strong}\n` }), t = await open(root), row = (n, id) => `${n},user${n}@example.com,1200,tx-${id},ok\n`; put(t.dir, 'inputs/pay.csv', 'id,email,amount,transaction_id,status\n' + row(101, '7f3a91c2') + row(102, '9b1c44de') + row(103, '2d8e07fa')); put(t.dir, 'inputs/app.log', 'pay start tx-2d8e07fa\n'); const data = (id, lines, path = 'inputs/pay.csv', expect = 'tx-') => ({ ...quote(id, path, lines, expect), kind: path.endsWith('csv') ? 'data' : 'log', origin: 'ops' })
    await t.add(notes({ evidence: [data('E1', '1-2'), quote('E9', 'conf.yml', 1, P)] })); await t.add({ evidence: [data('E2', '3-4'), data('E3', '1', 'inputs/app.log', 'pay')], claims: [{ id: 'C1', q: 'Q1', text: 'tx-9b1c44de failed', supports: ['E2'] }] })
    assert.deepEqual(t.ledger().evidence.map(e => e.excerpt), ['id,email,amount,transaction_id,status\n101,****,1200,tx-7f3a91c2,ok', `${P}: ****`, '102,****,1200,tx-9b1c44de,ok\n103,****,1200,tx-2d8e07fa,ok', 'pay start tx-2d8e07fa'])
    await t.reject(/claims\[0\]\.text: looks like a secret value\. Describe it without the value\. It is what the stars stand for here: The key is \*{4}, says Bob$/m, { claims: [{ id: 'C2', q: 'Q1', text: `The key is ${strong}, says Bob`, supports: ['E1'] }] })
    // Of a long text only what stands around it
    const more = 'And there is more to be said. '.repeat(8), told = (text, pattern) => t.reject(pattern, { claims: [{ id: 'C2', q: 'Q1', text, supports: ['E1'] }] }); await told(`The key is ${strong}. ${more}`, /for here: The key is \*{4}\. And there is more .{20,80}…$/m); await told(`${more}The key is ${strong}. ${more}`, /for here: ….{30,60}The key is \*{4}\. And there is more .{20,80}…$/m)
    // Where nothing but the value was written, there is nothing to show.
    await told(strong, /Describe it without the value$/m)
  })
  test('the words of a person and of a request are kept with the value hidden, and a sentence about them is refused', async () => {
    const root = project({ 'conf.yml': `${P}: ${strong}\n` }), t = await open(root), told = { id: 'E2', kind: 'person', who: 'operator', when: '2026-12-25', quote: `It runs with ${strong} since May`, fact: 'It runs since May' }
    await t.reject(/evidence\[1\]\.fact: looks like a secret value/, notes({ evidence: [quote('E1', 'conf.yml', 1, P), { ...told, fact: `It runs with ${strong}` }] }))
    await t.add(notes({ evidence: [quote('E1', 'conf.yml', 1, P), told] })); assert.equal(t.ledger().evidence[1].quote ?? t.ledger().evidence[1].excerpt, 'It runs with **** since May'); await t.add({ request: `Why does ${strong} fail?` }); assert.equal(t.ledger().request, 'Why does **** fail?')
  })

  const late = { 'conf.yml': `${P}: ${strong}\n` }, know = quote('E9', 'conf.yml', 1, P), told = /^a value that is hidden now also stood in (.+?), and is hidden there as well/m

  test('a confirmed claim stays confirmed, and a review that is under way still counts', async () => {
    const claim = n => ({ id: 'C1', q: 'Q1', text: `It sends ${n}`, supports: ['E1'] })
    for (const isUnderWay of [false, true]) {
      const root = project({ ...late, 'a.js': `function pay() {\n  send("${strong}", 5)\n}\n` }), t = await open(root); await t.add(notes({ questions: [{ ...Q, answer: 'C1' }], evidence: [quote('E1', 'a.js', '1-3', 'pay')], claims: [claim(5)] })); await t.do('brief', '--for', 'claim-refuter', '--targets', 'C1')
      const review = { reviews: [result('B1', 'C1', 'upheld', { opened: ['a.js:1-3'] })] }; if (!isUnderWay) await t.add(review); assert.equal(told.exec(await t.add({ evidence: [know] }))[1], 'E1')
      // Any other change of what was handed out still ends the review.
      if (isUnderWay) { await t.add({ claims: [claim(6)] }); await t.reject(/C1 or what it rests on changed after B1 was issued/, review); await t.add({ claims: [claim(5)] }); await t.add(review) }
      assert.match(await t.do('show'), /^ {2}C1 confirmed$/m); assert.ok(!everything(t).includes(strong)); assert.match(await t.do('recheck'), /^nothing changed$/m)
    }
  })

  test('a quoted change that was found by such a value still stands, and only what is gone is reported', async () => {
    const root = project(late), before = '#!/bin/sh\nstart()\n'; put(root, 'run.sh', before); commit(root, 'start'); put(root, 'run.sh', `${before}send ${strong} --fast\ncheck one\ncheck two\n`); const sha = commit(root, 'send'), t = await open(root)
    await t.add(notes({ evidence: [{ id: 'E1', kind: 'commit', commit: sha, path: 'run.sh', expect: `send ${strong}`, fact: 'f' }] })); assert.equal(told.exec(await t.add({ evidence: [know] }))[1], 'E1'); assert.equal(t.ledger().evidence[0].expect, 'send ****'); assert.match(await t.do('recheck'), /^nothing changed$/m)
    // Now the words can only be given with the stars, as the message says.
    await t.reject(/evidence\[0\]\.expect: looks like a secret value/, { evidence: [{ id: 'E2', kind: 'commit', commit: sha, path: 'run.sh', expect: `send ${strong}`, fact: 'f' }] }); await t.add({ evidence: [{ id: 'E2', kind: 'commit', commit: sha, path: 'run.sh', expect: 'send ****', fact: 'f' }] })
    put(root, 'run.sh', `${before}send ${strong} --fast\ncheck one\n`); const out = await t.do('recheck'); for (const id of ['E1', 'E2']) assert.match(out, new RegExp(`^${id} around: run\\.sh \\(another part of the quoted change is no longer in the file\\)$`, 'm'))
    put(root, 'run.sh', `${before}check one\ncheck two\n`); assert.match(await t.do('recheck'), /^E1 changed: run\.sh \(the change is no longer in the file\)$/m)
  })

  test('a value in the line behind "@@" is known as well, in full, although Git cuts that line', async () => {
    for (const front of ['', 'note '.repeat(13)]) {
      const text = last => `${front}${P}: ${strong}\n${Array.from({ length: 12 }, (_, i) => `  - step${i}\n`).join('')}  - ${last}\n`, root = project({ 'a.txt': text('old one') }); put(root, 'a.txt', text('new one')); put(root, 'b.sh', `go ${strong} now\n`); const sha = commit(root, 'change'), t = await open(root)
      await t.add(notes({ evidence: [{ id: 'E1', kind: 'commit', commit: sha, path: 'a.txt', expect: 'new one', fact: 'f' }] })); const [, heading] = /^@@ .+? @@ (.+)$/m.exec(t.ledger().evidence[0].excerpt); assert.equal(heading, `${front}${P}: ****`)
      await t.add({ evidence: [quote('E2', 'b.sh', 1, 'now')] }); assert.equal(t.ledger().evidence[1].excerpt, 'go **** now')
    }
  })

  test('what the user gives to everybody stays readable, also when a log holds it', async () => {
    for (const word of ['0120-123-456', 'support@example.com']) for (const isLogFirst of [false, true]) {
      const root = project(), t = await open(root); put(t.dir, 'inputs/a.log', `start\n2026-12-01 call from ${word} and 090-1234-5678 about the fee\nend\n`); const log = { evidence: [{ ...quote('E1', 'inputs/a.log', '1-3', 'start'), kind: 'log', origin: 'ops' }] }
      const open_ = { questions: [{ ...Q, answer: 'C1', public: [word], plain: `Ask ${word}.` }], evidence: [quote('E2', 'src/Shipping.cs', '4-6', 'FreeLimit')], claims: [{ id: 'C1', q: 'Q1', text: 'Free from 5000', supports: ['E2'] }], gaps: [{ q: 'Q1', text: 'x', needs: 'y', effect: 'z' }] }
      await t.add(notes(isLogFirst ? log : open_)); await t.add(isLogFirst ? open_ : log); assert.deepEqual([t.ledger().questions[0].public, t.ledger().questions[0].plain], [[word], `Ask ${word}.`]); await t.do('report', '--for', 'external'); assert.ok(t.read('report-external.md').includes(`Ask ${word}.`))
      // Nobody declared the other number.
      await t.reject(/claims\[0\]\.text: looks like a secret value/, { claims: [{ id: 'C2', q: 'Q1', text: 'It is 090-1234-5678', supports: ['E2'] }] })
    }
  })

  test('nothing that is written or printed keeps it, not even a part at the end of a long line', async () => {
    for (const gap of [150, 185, 191, 196]) {
      const root = project({ ...late, 'a.txt': `go ${'x'.repeat(gap)} ${strong} ${'y '.repeat(120)}\n` }), t = await open(root); await t.add(notes({ scans: [{ id: 'S1', q: 'Q1', find: 'go ' }], sort: [{ q: 'Q1', match: '**', as: 'in', label: 'l' }], next: [{ text: `Ask who uses ${strong}` }], claims: [{ id: 'C1', q: 'Q1', text: `${'x'.repeat(gap - 60)} ${strong} there`, supports: ['S1'] }] }))
      if (gap % 2) put(root, env, `API_KEY=${strong}\n`); else await t.add({ evidence: [know] })
      const out = await t.do('show') + await t.do('show', '--q', 'Q1', '--state', 'in') + await t.do('report'); put(root, 'a.txt', 'other\n'); const all = out + await t.do('recheck') + ['report.md', 'progress.md'].map(t.read).join('\n') + (gap % 2 ? '' : everything(t)); assert.ok(!all.includes(strong.slice(0, 4)), `${gap} ${all.match(new RegExp('.{30}' + strong.slice(0, 4) + '.{30}'))}`)
    }
    // A report writes some signs in another way. The value is looked for before that.
    const odd = ['Zk4|m', 'Q8<tR2wXc'].join(''), root = project(), t = await open(root); await t.add(notes({ questions: [{ ...Q, answer: 'C1' }], evidence: [quote('E1', 'docs/spec.md', 1, 'free')], claims: [{ id: 'C1', q: 'Q1', text: `It uses ${odd} there`, supports: ['E1'] }] })); put(root, env, `API_KEY=${odd}\n`); await t.do('report'); assert.ok(!/Q8.{0,5}tR2/.test(t.read('report.md')))
  })

  test('the ledger does not keep it either, whatever operation notices it first', async () => {
    for (const operation of [['show'], ['recheck'], ['report'], ['history', '--path', 'a.sh'], ['brief', '--for', 'claim-refuter', '--targets', 'C1']]) {
      const root = project({ 'a.sh': `run ${strong}\n` }), t = await open(root); await t.add(notes({ title: `Why ${strong}`, questions: [{ ...Q, answer: 'C1' }], evidence: [quote('E1', 'a.sh', 1, 'run')], scans: [{ id: 'S1', q: 'Q1', find: 'run' }], claims: [{ id: 'C1', q: 'Q1', text: 'It runs', supports: ['E1'] }] })); assert.ok(everything(t).includes(strong)); put(root, env, `API_KEY=${strong}\n`)
      const out = await t.do(...operation); assert.match(out, told, operation[0]); assert.ok(!everything(t).includes(strong), operation[0]); assert.ok(!/investigation\.json|hits-/.test(out)); if (operation[0] === 'recheck') assert.match(out, /^Apart from what is hidden in it now, the old ledger was not changed$/m)
      // It is told once. From then on it is known without the settings.
      rmSync(join(root, env)); assert.doesNotMatch(await t.do('show'), told); assert.match(await t.do('history', '--commit', 'HEAD', '--path', 'a.sh'), /^\+run \*{4}$/m)
    }
    const root = project({ 'a.sh': `run ${strong}\n` }), t = await open(root); await t.add(notes({ title: `Why ${strong}` })); put(root, env, `API_KEY=${strong}\n`); assert.match(await run(root, 'list').then(({ out }) => out), /\| Why \*{4} \|/)
    const out = await t.add({ next: [{ text: 'Ask' }] }); assert.equal(out.match(/hidden now/g).length, 1)
  })

  test('a word that is also the name of a folder, a file or a plain setting stays readable everywhere but beside its name', async () => {
    const word = ['shop', 'admin', 'web'].join('-'), other = ['shop', 'main', 'data'].join('_'), root = project({ '.gitignore': `/.agent/.local/\n/${env}\n`, [`services/${word}/fee.js`]: 'fee(5000)\n', 'compose.yml': `db:\n  name: ${other}\n  ${P}: ${word}\n`, 'b.sh': `deploy ${word} ${other}\n` }); put(root, env, `DB_DATABASE=${other}\nDB_${P.toUpperCase()}=${other}\nADMIN_${P.toUpperCase()}=${word}\n`); const t = await open(root)
    await t.add(notes({ questions: [{ ...Q, answer: 'C1' }], evidence: [quote('E1', `services/${word}/fee.js`, 1, 'fee'), quote('E2', 'compose.yml', '1-3', 'name'), quote('E3', 'b.sh', 1, 'deploy')], scans: [{ id: 'S1', q: 'Q1', find: 'fee', in: [`services/${word}/**`] }], sort: [{ q: 'Q1', match: `services/${word}/**`, as: 'in', label: word }], claims: [{ id: 'C1', q: 'Q1', text: `The service ${word} uses ${other}`, supports: ['E1'] }] }))
    assert.deepEqual(t.ledger().evidence.map(e => e.excerpt), ['fee(5000)', `db:\n  name: ${other}\n  ${P}: ****`, `deploy ${word} ${other}`]); await t.do('brief', '--for', 'claim-refuter', '--targets', 'C1'); assert.ok(t.read('workspace/brief-B1.md').includes(`services/${word}/fee.js`)); assert.match(await t.do('recheck'), /^nothing changed$/m)
  })

  test('the files that still show it are named, and whoever hands them over knows which ones', async () => {
    const root = project({ ...late, 'b.sh': `run ${strong}\n` }), t = await open(root); await t.add(notes({ questions: [{ ...Q, answer: 'C1' }], evidence: [quote('E1', 'b.sh', 1, 'run')], claims: [{ id: 'C1', q: 'Q1', text: `It runs with ${strong}`, supports: ['E1'] }] })); await t.do('report'); assert.ok(t.read('report.md').includes(strong)); for (const [path, bytes] of [['workspace/notes.txt', `kept ${strong}\n`], ['workspace/connector/issue.json', `{"a":"${strong}"}`], ['evidence/run1.log', Buffer.from(`\ufeffrun ${strong}\n`, 'utf16le')], ['inputs/given.txt', strong], ['workspace/repos/x/a.txt', strong]]) put(t.dir, path, bytes)
    assert.match(await t.add({ evidence: [know] }), /^a value that is hidden now also stood in C1, E1, and is hidden there as well\. It still stands in evidence\/run1\.log, report\.md, workspace\/connector\/issue\.json, workspace\/n\d+\.json, workspace\/notes\.txt\. Make a report again, and take it out of the other files$/m); await t.do('report'); assert.ok(!t.read('report.md').includes(strong))
  })
})

describe('without the fingerprints', { concurrency: 6 }, () => {
  const missed = /^what this ledger has hidden is remembered only where it was recorded \(\.agent\/\.local\/work\/\.fingerprints\/ there\)\./m

  test('every operation that shows or records something says that they are missing, and so does a follow-up', async () => {
    const root = project({ 'conf.yml': `${P}: ${strong}\n`, 'b.sh': `go ${strong} now\n` }), t = await open(root); await t.add(notes({ questions: [{ ...Q, answer: 'C1' }], evidence: [quote('E1', 'conf.yml', 1, P)], claims: [{ id: 'C1', q: 'Q1', text: 'It has one', supports: ['E1'] }] }))
    const operations = [['show'], ['recheck'], ['brief', '--for', 'claim-refuter', '--targets', 'C1'], ['report'], ['history', '--path', 'b.sh'], ['history', '--commit', 'HEAD', '--path', 'b.sh'], ['history', '--since', 'E1']]
    for (const operation of operations) assert.doesNotMatch(await t.do(...operation), missed, operation.join(' ')); handOn(t); for (const operation of operations) assert.match(await t.do(...operation), missed, operation.join(' ')); assert.match(await t.add({ next: [{ text: 'a' }] }), missed)
    const later = await open(root, '--previous', t.task); assert.match(later.out, missed); assert.match(await later.add(notes({ evidence: [quote('E1', 'docs/spec.md', 1, 'free')] })), missed); assert.match(await later.do('show'), missed)
  })

  test('the ledger alone does not tell which value a log held, and the lines around it still tell whether it is the same log', async () => {
    const root = project(), t = await open(root), log = n => `2026-12-01 start\n2026-12-01 order 12 tel=090-1234-567${n}\nfree ${n}\n`; put(t.dir, 'inputs/a.log', log(1)); put(t.dir, 'inputs/b.log', 'start\nend\n')
    await t.add(notes({ evidence: [{ ...quote('E1', 'inputs/a.log', '1-2', 'start'), kind: 'log', origin: 'ops' }, { ...quote('E2', 'inputs/b.log', 1, 'start'), kind: 'log', origin: 'ops' }] })); const [a, b] = t.ledger().evidence.map(e => e.digest); assert.doesNotMatch(a, /^[0-9a-f]{64}$/); assert.match(b, /^[0-9a-f]{64}$/)
    const look = async () => /^E1 (changed|as taken): inputs\/a\.log/m.exec(await t.do('recheck'))[1]; assert.equal(await look(), 'as taken'); put(t.dir, 'inputs/a.log', log(2)); assert.equal(await look(), 'changed')
    handOn(t); assert.equal(await look(), 'as taken'); put(t.dir, 'inputs/a.log', log(1).replace('order 12', 'order 13')); assert.equal(await look(), 'changed')
  })

  test('a ledger of a version that had no fingerprints says so as well', async () => {
    const root = project({ 'conf.yml': `${P}: ${strong}\n` }), t = await open(root); await t.add(notes({ evidence: [quote('E1', 'conf.yml', 1, P)] })); const file = join(t.dir, 'investigation.json'), ledger = t.ledger(); delete ledger.keys; delete ledger.seal
    const write = now => put(t.dir, 'investigation.json', JSON.stringify({ ...now, seal: createHash('sha256').update(JSON.stringify({ ...now, seal: undefined })).digest('hex') }))
    write({ ...ledger, evidence: [{ ...ledger.evidence[0], excerpt: 'nothing' }] }); assert.doesNotMatch(await t.do('show'), missed); write(ledger); assert.match(await t.do('show'), missed); assert.ok(existsSync(file))
    // What is recorded from now on has fingerprints, and the rest still has none. A follow-up knows as little.
    assert.match(await t.add({ evidence: [quote('E2', 'conf.yml', 1, P)] }), missed); assert.equal(t.ledger().keys.length, 2); assert.match(await t.do('show'), missed); assert.match((await open(root, '--previous', t.task)).out, missed)
  })

  test('logs, data and stars that stood in the source are no sign of another machine', async () => {
    const root = project({ 'masked.txt': 'key ****\n' }), t = await open(root), said = []; put(t.dir, 'inputs/a.log', `start\nlogin bob ${P}=${strong} tel=090-1234-5678\n`); put(t.dir, 'inputs/a.csv', `id,${P}\n1,${strong}\n`)
    said.push(await t.add(notes({ questions: [{ ...Q, answer: 'C1' }], evidence: [quote('E1', 'masked.txt', 1, 'key')], claims: [{ id: 'C1', q: 'Q1', text: 'It is masked', supports: ['E1'] }] })))
    said.push(await t.add({ evidence: [{ ...quote('E2', 'inputs/a.log', '1-2', 'login'), kind: 'log', origin: 'ops' }, { ...quote('E3', 'inputs/a.csv', '1-2', 'id,'), kind: 'data', origin: 'ops' }] })); assert.ok(t.ledger().evidence.slice(1).every(e => e.excerpt.includes('****') && !e.excerpt.includes(strong)))
    for (const operation of [['show'], ['recheck'], ['report'], ['brief', '--for', 'claim-refuter', '--targets', 'C1']]) said.push(await t.do(...operation)); said.push((await open(root, '--previous', t.task)).out); assert.doesNotMatch(said.join('\n'), missed)
  })

  test('a search may name an ordinary word, and nothing that is only hidden there', async () => {
    const root = project({ 'conf.yml': `${P}: 482913\n`, 'b.yml': `${P}: sunflower\n`, 'c.txt': 'sunflower 482913\n' }), t = await open(root), search = find => notes({ scans: [{ id: 'S1', q: 'Q1', find }] }); await t.reject(/the search words hold a value that is hidden as a secret \(conf\.yml:1\)/, search('482913')); assert.match(await t.add(search('sunflower')), /^S1 2 hit\(s\)/m)
  })

  test('a new investigation with the number of one that was deleted begins without its fingerprints', async () => {
    const root = project({ 'conf.yml': `${P}: ${strong}\n`, 'b.sh': `go ${strong} now\n` }), t = await open(root), file = join(t.dir, '..', '.fingerprints', t.task + '.json'); await t.add(notes({ evidence: [quote('E1', 'conf.yml', 1, P)] })); assert.ok(existsSync(file)); rmSync(t.dir, { recursive: true }); const u = await open(root); assert.equal(u.task, t.task); assert.ok(!existsSync(file))
    await u.add(notes({ evidence: [quote('E1', 'b.sh', 1, 'now')] })); assert.equal(u.ledger().evidence[0].excerpt, `go ${strong} now`)
  })

  test('without an earlier version, the seals tell where a hidden value is another one', async () => {
    const root = project(), yml = (a, b, fee = 5000) => `main:\n  ${P}: ${a}\n  fee: ${fee}\nother:\n  ${P}: ${b}\n`, third = ['Hq5T', 'v3Bn8LmW'].join(''); put(root, 'c.yml', yml(strong, second)); const t = await open(root), look = async (...args) => (await t.do('history', '--since', ...args)).trimEnd().split('\n').at(-1)
    await t.add(notes({ evidence: [quote('E1', 'c.yml', '1-3', 'main')], scans: [{ id: 'S1', q: 'Q1', find: 'main:' }, { id: 'S2', q: 'Q1', find: P, in: ['c.yml'] }] })); const same = 'The hidden values in it are the same as then', other = where => `The hidden values ${where} are not the same as then`
    for (const [text, e1, s1, s2] of [[yml(strong, second), same, same, same], [yml(strong, second, 6000), same, same, same], [yml(third, second), other('in the recorded lines'), other('in it'), other('in the recorded lines')], [yml(strong, third), other('outside of the recorded lines'), other('in it'), other('in the recorded lines')]]) {
      put(root, 'c.yml', text); assert.deepEqual([await look('E1'), await look('S1', '--path', 'c.yml'), await look('S2', '--path', 'c.yml')], [e1, s1, s2], text)
    }
    assert.match(await t.do('history', '--since', 'S2', '--path', 'c.yml'), new RegExp(`^ {6}2 {3}${P}: \\*{4}\\n[^]*^ {6}5 {3}${P}: \\*{4} \\(a hidden value in it is new or changed\\)$`, 'm'))
    handOn(t); assert.match(await look('E1'), /^It holds hidden values, and nobody can tell here whether one of them changed$/)
  })
})
