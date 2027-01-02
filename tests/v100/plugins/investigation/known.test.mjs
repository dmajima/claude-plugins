// What a quotation teaches about the values that it hides. The values are made up here.
import assert from 'node:assert/strict'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { amend } from '../../../../distributions/claude-code/investigation/scripts/ledger/amend.mjs'
import { heirsOf } from '../../../../distributions/claude-code/investigation/scripts/ledger/heirs.mjs'
import { pinOf } from '../../../../distributions/claude-code/investigation/scripts/ledger/level.mjs'
import { cover, isMixture, knownSecrets, mask, secretsIn, valuesIn, veilPatch, veilRows } from '../../../../distributions/claude-code/investigation/scripts/ledger/mask.mjs'
import { openMemory } from '../../../../distributions/claude-code/investigation/scripts/ledger/memory.mjs'
import { READING } from '../../../../distributions/claude-code/investigation/scripts/ledger/outline.mjs'
import { inTime, worked } from '../../support/clock.mjs'
import { put, sandbox } from './helper.mjs'

const strong = ['Zk4m', 'Q8tR2wXc'].join(''), second = ['Kd7L', 'm2Qp9RsT4'].join(''), low = ['k3y7m2q9', 'w4x8z1c5'].join(''), P = 'pass' + 'word', T = 'to' + 'ken', env = '.' + 'env'
const Q = { id: 'Q1', type: 'explain', text: 'q' }, notes = more => ({ title: 't', request: 'r', questions: [Q], ...more }), quote = (id, path, lines, expect) => ({ id, path, lines, expect, fact: 'f' })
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
    inTime(started, 5000)
    // A picture that is written into one line of a page holds such names by chance. Twice as much of it takes twice as long, and not four times. This much would take many minutes otherwise.
    const picture = 'iVBORkeyw0KGgoAuthAAPass'.repeat(50000), page = { 'a.html': `<p>a</p>\n<img src="data:image/png;base64,${picture}">\n<p>b</p>`, 'a.svg': `<svg>\n<image href="data:image/png;base64,${picture}"/>\n</svg>`, 'a.xml': `<a>\n<data>${picture}</data>\n</a>`, 'a.css': `a { background: url(data:${picture}) }`, 'a.json': `{ "logo": "${picture}" }`, 'a.md': `![x](data:${picture})`, 'a.eml': picture }, began = worked()
    for (const [path, text] of Object.entries(page)) mask(text, { path, people: path === 'a.eml' }); inTime(began, 30000)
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
    const rows = Array.from({ length: 20000 }, (_, i) => `row ${i} of the great table holds ${second}${i} at its end`), began = worked(), all = heirsOf(rows.slice(0, 2000).map(row => row.replace(/\S+ at its end$/, '**** at its end')))(rows.join('\n')); assert.equal(new Set(all.map(([from]) => from)).size, 20000); inTime(began, 5000)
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
