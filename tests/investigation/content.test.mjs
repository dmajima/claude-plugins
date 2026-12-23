// Decoding, line ranges, masking and searching. Secret samples are assembled at run time.
import assert from 'node:assert/strict'
import { mkdirSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { test } from 'node:test'
import * as files from '../../plugins/investigation/references/scripts/ledger/files.mjs'
import { hasSecret, knownSecrets, mask } from '../../plugins/investigation/references/scripts/ledger/mask.mjs'
import { place } from '../../plugins/investigation/references/scripts/ledger/recheck.mjs'
import { mergeHits, search, sortHits, toMatcher, unread } from '../../plugins/investigation/references/scripts/ledger/scan.mjs'
import { sandbox } from '../wave0/sandbox.mjs'

// Shift_JIS and EUC-JP bytes, because Node.js can only decode them.
const table = (name, leads) => {
  const map = new Map(), decoder = new TextDecoder(name)
  for (const a of leads) for (let b = 0x40; b <= 0xfe; b++) { const c = decoder.decode(Uint8Array.of(a, b)); if (c.length === 1 && c !== '\ufffd' && !map.has(c)) map.set(c, [a, b]) }
  return text => Buffer.from([...text].flatMap(c => c.charCodeAt(0) < 0x80 ? [c.charCodeAt(0)] : map.get(c)))
}
const range = (a, b) => Array.from({ length: b - a + 1 }, (_, i) => a + i)
const sjis = table('shift_jis', [...range(0x81, 0x9f), ...range(0xe0, 0xfc)]), euc = table('euc-jp', range(0xa1, 0xfe))
const words = ['送料無料', '会員', '注文', '日本', '円', '税込', '在庫数', 'ポイント付与', '設定', 'カート']

test('Japanese encodings are told apart, even for very short text', () => {
  for (const word of words) {
    assert.deepEqual(files.decode(Buffer.from(word)), { text: word, encoding: 'utf-8' })
    assert.deepEqual(files.decode(sjis(word)), { text: word, encoding: 'shift_jis' })
    assert.deepEqual(files.decode(euc(word)), { text: word, encoding: 'euc-jp' })
  }
  assert.equal(files.decode(Buffer.from('\ufeff送料')).text, '送料')
  assert.equal(files.decode(Buffer.concat([Buffer.from([0xff, 0xfe]), Buffer.from('送料', 'utf16le')])).text, '送料')
  assert.equal(files.decode(Buffer.from([1, 0, 2])), null)
  assert.equal(files.decode(euc('会員'), 'euc-jp').text, '会員')
  assert.throws(() => files.decode(Buffer.from([0xff]), 'utf-8'), /cannot decode/)
})

test('line ranges reject zero, reversed and malformed values', () => {
  assert.deepEqual([files.parseRange(3), files.parseRange('3'), files.parseRange('3-5')], [[3, 3], [3, 3], [3, 5]])
  for (const bad of ['0', '5-3', '-1', '1-', 'a', '1.5', '', null, '1 - 2']) assert.throws(() => files.parseRange(bad), /lines must/, String(bad))
  assert.deepEqual(files.toLines('a\r\nb\n'), ['a', 'b'])
  assert.deepEqual(files.toLines(''), [])
  const log = Buffer.from(Array.from({ length: 1000 }, (_, i) => 'line ' + (i + 1)).join('\n') + '\n')
  const slice = files.sliceLines(log, 500, 502, 10)
  assert.equal(slice.first, 490)
  assert.deepEqual(files.toLines(slice.bytes.toString()).slice(10, 13), ['line 500', 'line 501', 'line 502'])
  assert.equal(files.sliceLines(log, 1, 1, 0).bytes.toString(), 'line 1\n')
  assert.throws(() => files.sliceLines(log, 5000, 5000, 10), /past the end/)
})

test('paths cannot leave the root or hide a control character', () => {
  assert.equal(files.cleanPath('./src\\a.cs'), 'src/a.cs')
  for (const bad of ['../a', 'a/../b', '/etc/passwd', 'C:/a', 'c:a', '~/a', 'a//b', 'src\bin', '', '.', 'a:b', 'a\0b']) assert.throws(() => files.cleanPath(bad), undefined, JSON.stringify(bad))
})

test('documents and comments are not treated as behaviour', () => {
  for (const [path, lines, expected] of [
    ['a.cs', ['// limit is 5000', '', '  // yes'], 'comment'], ['a.cs', ['// limit', 'var x = 1;'], 'code'], ['a.py', ['# note'], 'comment'], ['a.sh', ['#!/bin/bash'], 'code'],
    ['a.css', ['#main { color: red }'], 'code'], ['a.sql', ['-- note'], 'comment'], ['a.vb', ["' note"], 'comment'], ['a.html', ['<!-- note -->'], 'comment'], ['a.html', ['<p>x</p>'], 'code'],
    ['docs/spec.md', ['x'], 'document'], ['README', ['x'], 'document'], ['a.ini', ['; note'], 'comment'], ['web.config', ['<!-- <add key="a" /> -->'], 'comment'], ['a.unknown', ['// x'], 'code']
  ]) assert.equal(files.natureOf(path, lines), expected, path + ' ' + lines[0])
})

test('files that hold secrets are recognised under other spellings', () => {
  for (const name of ['a.pem', 'A.PEM', 'x/id_rsa', 'credentials.json', 'secrets.yml', '.npmrc', 'service-account-1.json', 'a.key. ', 'key.pfx']) assert.ok(files.isSecretFile(name), name)
  for (const name of ['credentials.ts', 'SecretService.cs', 'keys.cs', 'package.json', 'monkey.txt']) assert.ok(!files.isSecretFile(name), name)
  for (const name of ['.env', '.ENV', '.env.local', 'app/.env.production']) assert.ok(files.isEnvFile(name), name)
  for (const name of ['.env.example', '.env.sample', 'a.env.cs', 'environment.ts']) assert.ok(!files.isEnvFile(name), name)
  assert.equal(files.hideValues('A=1\n# B=2\n# note\nexport C="x"\nD=\nraw line'), 'A=****\n# B=****\n# note\nexport C=****\nD=\n****')
})

const j = (...parts) => parts.join('')
const samples = [
  ['a.cs', j('var password = "', 'hunter2x', '";'), 'hunter2x'], ['a.cs', j('if (pwd == "', 'P@ss1', '") return;'), 'P@ss1'],
  ['a.json', j('{ "client_secret": "', 'abcDEF123', '" }'), 'abcDEF123'], ['a.config', j('<add key="ApiKey" value="', 'abcd1234', '" />'), 'abcd1234'],
  ['a.xml', j('<password>', 'letmein', '</password>'), 'letmein'], ['a.config', j('connectionString="Server=db;User Id=sa;Pwd=', 'S3cret!', ';"'), 'S3cret!'],
  ['a.yml', j('db_password: ', 'letmein', '\n'), 'letmein'], ['a.properties', j('api.token=', 'zzz999', '\n'), 'zzz999'], ['a.ts', j('const t = "', 'gh', 'p_', 'a'.repeat(36), '"'), 'a'.repeat(36)],
  ['a.ts', j('fetch("https://user:', 'pass1234', '@example.com")'), 'pass1234'], ['a.ts', j('Authorization: Bear', 'er ', 'abc123def456ghi7'), 'abc123def456ghi7'],
  ['a.py', j('KEY = "', 'AK', 'IA', 'ABCDEFGHIJKLMNOP', '"'), 'ABCDEFGHIJKLMNOP'], ['a.txt', j('-----BEGIN RSA PRIV', 'ATE KEY-----\nMIIabc\nxyz\n-----END RSA PRIV', 'ATE KEY-----'), 'MIIabc'],
  ['a.js', j('jwt="ey', 'J', 'hbGciOiJI.ey', 'JzdWIiOiIx.abcdefghijk', '"'), 'abcdefghijk'], ['a.js', j("token: '", 'a1b2c3d4', "'"), 'a1b2c3d4']
]
const kept = [
  ['a.ts', 'const token = req.headers.authorization;'], ['a.ts', 'password: string'], ['a.ts', 'token: "access_token"'], ['a.json', '{ "password": "パスワード" }'], ['a.cs', 'public string Password { get; set; }'],
  ['a.html', '<input type="password" name="password">'], ['a.yml', 'password: ${DB_PASSWORD}'], ['a.cs', 'var tokenType = "Bearer";'], ['a.md', 'Basic authentication is required'], ['a.cs', 'cancellationToken.ThrowIfCancellationRequested();'],
  ['a.html', '<label for="password">パスワード</label>'], ['a.ts', 'https://example.com/path?code=12345678'], ['a.cs', 'var limit = config.Get("Shipping.FreeLimit", 5000m);']
]
test('known secret formats are hidden and ordinary code is left alone', () => {
  for (const [path, text, secret] of samples) {
    const result = mask(text, { path })
    assert.ok(!result.text.includes(secret), path + ': ' + result.text)
    assert.equal(result.text.split('\n').length, text.split('\n').length)
    if (!['a.yml', 'a.properties'].includes(path)) assert.ok(hasSecret(text), text)
  }
  for (const [path, text] of kept) assert.equal(mask(text, { path }).text, text)
})

test('logs also hide contact details but keep times and numbers', () => {
  const text = 'at 1766480000000 user taro@example.com tel 090-1234-5678 card 4111 1111 1111 1111 order 20261223000123 password=abc'
  assert.equal(mask(text, { path: 'app.log', people: true }).text, 'at 1766480000000 user **** tel **** card **** order 20261223000123 password=****')
})

test('one very long line does not stall masking', () => {
  for (const unit of ['a', 'a1', 'ab.', 'a:', 'token', 'x="', '<a ', '1 ', 'a@b.']) {
    const started = performance.now()
    mask(unit.repeat(Math.floor(400000 / unit.length)), { path: 'a.log', people: true })
    assert.ok(performance.now() - started < 3000, `${JSON.stringify(unit)} took ${Math.round(performance.now() - started)} ms`)
  }
})

function folder(entries) {
  const root = sandbox('inv-')
  for (const [path, content] of Object.entries(entries)) {
    mkdirSync(dirname(join(root, path)), { recursive: true })
    writeFileSync(join(root, path), content)
  }
  return { root, git: false }
}

test('searching reads every Japanese encoding and says what it could not read', () => {
  const repo = folder({
    'src/utf8.cs': '// 送料無料\nvar a = 1;\r\n// 送料無料\n', 'src/sjis.cs': sjis('// 送料無料の条件\n'), 'src/euc.cs': euc('// 送料無料\n'),
    'src/wide.cs': Buffer.concat([Buffer.from([0xff, 0xfe]), Buffer.from('// 送料無料\n', 'utf16le')]), 'src/latin.cs': Buffer.from([0x2f, 0x2f, 0x20, 0xe9, 0x20, 0x46, 0x6f, 0x6f, 0x0a]),
    'src/raw': Buffer.from([1, 0, 2, 3]), 'img/a.png': Buffer.from([1, 0]), 'big.txt': Buffer.alloc(5 * 1024 * 1024 + 1, 0x20), 'cert.pem': 'x', '.env': 'FREE_LIMIT=5000\n', 'node_modules/a.js': '送料無料'
  })
  const result = search(repo, { find: '送料無料' })
  assert.deepEqual(result.hits.map(h => h.path + ':' + h.line + ':' + h.nth), ['src/euc.cs:1:0', 'src/sjis.cs:1:0', 'src/utf8.cs:1:0', 'src/utf8.cs:3:1', 'src/wide.cs:1:0'])
  assert.deepEqual(result.skipped, { 'too-large': ['big.txt'], secret: ['cert.pem'], unreadable: ['src/latin.cs'], binary: ['src/raw'] })
  assert.deepEqual(unread(result).sort(), ['big.txt', 'src/latin.cs', 'src/raw'])
  assert.equal(result.assets, 1)
  // ASCII words are found in unknown encodings too. Values in .env never appear.
  assert.deepEqual(search(repo, { find: 'Foo' }).hits.map(h => h.path), ['src/latin.cs'])
  assert.deepEqual(search(repo, { find: 'FREE_LIMIT' }).hits.map(h => h.text), ['FREE_LIMIT=****'])
  assert.equal(search(repo, { find: '=5000' }).total, 0)
  assert.equal(unread(search(repo, { find: '送料無料', not: ['big.txt', 'src/{latin.cs,raw}'] })).length, 0)
})

test('search options, path patterns and limits', () => {
  const repo = folder({ 'src/a.cs': 'FreeLimit FreeLimits freelimit\nFREE\n', 'Src2/b.cs': 'FreeLimit\n', 'min.js': 'x'.repeat(50000) + 'FreeLimit' + 'y'.repeat(50000), 'many.txt': 'hit\n'.repeat(2001), 'slow.txt': 'a'.repeat(40) + '!\n' })
  const paths = spec => search(repo, spec).hits.map(h => h.path + ':' + h.line)
  assert.deepEqual(paths({ find: 'freelimit', ignoreCase: true, in: ['src/**'] }), ['src/a.cs:1'])
  assert.deepEqual(paths({ find: 'FreeLimit', word: true, not: ['min.js'] }), ['Src2/b.cs:1', 'src/a.cs:1'])
  assert.deepEqual(paths({ regex: '^FREE$' }), ['src/a.cs:2'])
  assert.throws(() => search(repo, { find: 'FreeLimit', in: ['SRC/**'] }), /matches no file.*src\/a\.cs/)
  assert.throws(() => search(repo, { find: 'x', regex: 'x' }), /either/)
  assert.throws(() => search(repo, { regex: '(' }), /invalid regular expression/)
  assert.throws(() => search(repo, { regex: 'a*' }), /empty line/)
  const long = search(repo, { find: 'FreeLimit', in: ['min.js'] }).hits[0]
  assert.ok(long.text.length < 350 && long.text.includes('FreeLimit'))
  const many = search(repo, { find: 'hit' })
  assert.deepEqual([many.total, many.hits.length], [2001, 0])
  // A runaway expression is stopped and reported instead of being taken for "no hit".
  assert.deepEqual(search(repo, { regex: '^(a+)+$', in: ['slow.txt'] }).skipped, { timeout: ['slow.txt'] })
  for (const [glob, path, expected] of [['src', 'src/a.cs', true], ['src/', 'src/b/c.cs', true], ['src/*.cs', 'src/b/c.cs', false], ['**/*.cs', 'a.cs', true], ['**/x/**', 'a/x/b.cs', true],
    ['*.{cs,vb}', 'a.vb', true], ['a?.cs', 'ab.cs', true], ['a.cs', 'aXcs', false], ['src/(x)/*.cs', 'src/(x)/a.cs', true]]) assert.equal(toMatcher(glob)(path), expected, glob + ' ' + path)
  for (const bad of ['', '../a', 'a\\b', 'a{b']) assert.throws(() => toMatcher(bad), undefined, bad)
})

test('a verdict follows a line that moved, and a new line starts unsorted', () => {
  const row = (line, text, nth = 0) => ({ path: 'a.cs', line, nth, text })
  let { hits } = mergeHits([], 'Q1', 'S1', undefined, [row(1, 'x'), row(5, 'y')])
  assert.equal(sortHits(hits, { q: 'Q1', match: 'a.cs:1', as: 'in', label: 'l' }), 1)
  assert.equal(sortHits(hits, { q: 'Q1', match: '**', as: 'out', reason: 'r', unsorted: true }), 1)
  const again = mergeHits(hits, 'Q1', 'S1', undefined, [row(3, 'x'), row(9, 'new')])
  assert.deepEqual(again.hits.map(h => [h.line, h.text, h.as]), [[3, 'x', 'in'], [9, 'new', null]])
  // The same line found by a second search is one entry, and stays while either search finds it.
  const both = mergeHits(again.hits, 'Q1', 'S2', undefined, [row(3, 'x')])
  assert.deepEqual(both.hits.find(h => h.text === 'x').by, ['S1', 'S2'])
  assert.equal(mergeHits(both.hits, 'Q1', 'S1', undefined, []).hits.length, 1)
  assert.equal(sortHits(hits, { q: 'Q2', match: '**', as: 'in' }), 0)
})

test('a copy elsewhere does not hide that the quoted place changed', () => {
  const lines = ['class A', '{', '  return 20;', '}', 'class B', '{', '  return 20;', '}']
  const item = { excerpt: '  return 20;', lines: [3, 3], before: ['class A', '{'], after: ['}', 'class B'], copies: 2 }
  assert.equal(place(lines, item).state, 'same')
  assert.deepEqual(place(['// new', ...lines], item), { state: 'moved', lines: [4, 4] })
  const fixed = lines.with(2, '  return 30;')
  assert.notEqual(place(fixed, item).state, 'same')
  assert.equal(place(['x', '  return 20;', 'y', '  return 20;'], item).state, 'ambiguous')
  assert.equal(place(lines.with(2, '    return  20;').with(6, 'gone'), item).state, 'spaces')
  assert.equal(place(['nothing'], item).state, 'changed')
})

test('values from a local environment file are noticed wherever they appear', () => {
  const value = j('v3ry', 'Pr1vate')
  const { root } = folder({ '.env': `API_KEY="${value}"\nNAME=application-name\nTOKEN=short\n` })
  assert.deepEqual(knownSecrets(root), [value])
  assert.ok(hasSecret('the value is ' + value, knownSecrets(root)))
  assert.equal(mask('call(' + value + ')', { known: knownSecrets(root) }).text, 'call(****)')
})
