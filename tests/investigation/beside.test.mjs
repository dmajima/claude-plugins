// What stands beside a line may decide about it, or have nothing to do with it. Every case changes one thing in a file: what becomes of a quotation of the marked line, and of a verdict that somebody gave about it?
import assert from 'node:assert/strict'
import test from 'node:test'
import { commentsIn } from '../../plugins/investigation/references/scripts/ledger/comments.mjs'
import { mergeHits } from '../../plugins/investigation/references/scripts/ledger/hits.mjs'
import { fileOf, homeOf, scopeOf } from '../../plugins/investigation/references/scripts/ledger/outline.mjs'
import { compare, describe } from '../../plugins/investigation/references/scripts/ledger/place.mjs'

const quote = (path, lines, n, now) => compare({ lines: [n, n], excerpt: lines[n - 1], ...describe(path, lines, lines, [n, n], lines[n - 1], lines[n - 1]) }, path, Buffer.from(now.join('\n')), null).state
function find(path, lines, words) {
  const silent = commentsIn(path, lines), { whole, rest } = fileOf(lines, path)
  return lines.flatMap((line, i) => line.trim().replace(/,$/, '') === words.replace(/,$/, '') ? [{ path, line: i + 1, text: line.trim(), raw: line.trim(), scope: scopeOf(lines, i + 1, path), home: homeOf(lines, i + 1, path), file: whole, code: rest, ...(silent.has(i) && { comment: true }) }] : [])
}
// Each found line gets the number of its line as its label. What do the lines of today say?
function verdicts(path, lines, words, now) {
  const { hits } = mergeHits([], 'Q1', 'S1', undefined, find(path, lines, words))
  for (const hit of hits) Object.assign(hit, { as: 'in', label: 'line ' + hit.line })
  return mergeHits(hits, 'Q1', 'S1', undefined, find(path, now, words)).hits
}
// [path, text with «the line», what changes, what it becomes, whether the quotation has to be read again, whether the verdict has to be given again]
const [READ, FINE, AGAIN, KEPT] = [true, false, true, false]
function all(cases) {
  for (const [path, marked, from, to, isRead, isAgain] of cases) {
    const text = marked.replace(/[«»]/g, ''), lines = text.split('\n'), n = marked.split('\n').findIndex(line => line.includes('«')) + 1, told = `${path}: ${from} -> ${to}\n${marked}`
    assert.equal(text.split(from).length, 2, told)
    const now = text.replace(from, () => to).split('\n'), words = lines[n - 1].trim()
    assert.equal(!['same', 'moved', 'spaces'].includes(quote(path, lines, n, now)), isRead, 'quotation, ' + told)
    assert.equal(!verdicts(path, lines, words, now).some(hit => hit.as && hit.label === 'line ' + n), isAgain, 'verdict, ' + told)
  }
}
const rows = (...lines) => lines.join('\n') + '\n', many = (n, write) => Array.from({ length: n }, (_, i) => write(i))

test('a step on a line of its own belongs to the statement above it', () => {
  const endpoint = (name, tail) => `app.MapPost("/${name}", async (Db db) =>\n{\n    await db.Save();\n    return Results.Ok();\n})\n${tail}\n\n`
  all([
    ['Program.cs', endpoint('orders', '«.RequireAuthorization();»') + endpoint('health', '.AllowAnonymous();'), '"/orders"', '"/carts"', READ, AGAIN], ['Program.cs', endpoint('orders', '«.RequireAuthorization();»') + endpoint('health', '.AllowAnonymous();'), '"/health"', '"/ping"', FINE, KEPT],
    ['a.js', rows('load("/orders", data => {', '  show(data)', '})', '«.catch(report)»', '', 'other()'), '"/orders"', '"/carts"', READ, AGAIN], ['web.php', rows('<?php', "Route::group(['prefix' => 'admin'], function () {", "    Route::get('/a', 'A');", '})', "«->middleware('auth');»"), "'admin'", "'guest'", READ, AGAIN],
    ['V.swift', rows('struct V: View {', '    var body: some View {', '        Button("a") {', '            go()', '        }', '        «.disabled(true)»', '    }', '}'), '"a"', '"b"', READ, AGAIN], ['A.kt', rows('class A {', '    init {', '        flow.onEach {', '            show(it)', '        }', '        «.launchIn(scope)»', '    }', '}'), 'flow.', 'other.', READ, AGAIN], ['a.rb', rows('FEES = orders.map do |o|', '  o.fee', '  o.tax', 'end', '«.sort»'), 'orders', 'bills', READ, AGAIN],
    // In a style sheet, in settings and in a text such a word begins something else.
    ['a.css', rows('.a {', '  x: 1;', '}', '.b {', '  «y: 1;»', '}'), '.a', '.c', FINE, KEPT], ['Makefile', rows('build:', '\tmake a', '«.PHONY: test»'), 'build', 'make', FINE, KEPT], ['.gitlab-ci.yml', rows('.base:', '  x: 1', '.next:', '  «y: 1»'), '.base', '.basis', FINE, KEPT],
    ['a.md', rows('# A', '', 'Old words.', '', '«.NET 8 is needed.»'), 'Old words', 'New words', READ, KEPT], ['a.html', rows('<p>', '  Old words.', '  «.NET 8 is needed.»', '</p>'), 'Old words', 'New words', READ, KEPT]
  ])
  // The right was taken from one address and given to a new one.
  const old = (endpoint('orders', '.RequireAuthorization();') + endpoint('carts', '.RequireAuthorization();')).split('\n'), now = (endpoint('orders', ';') + endpoint('refunds', '.RequireAuthorization();') + endpoint('carts', '.RequireAuthorization();')).split('\n')
  assert.deepEqual(verdicts('Program.cs', old, '.RequireAuthorization();', now).map(hit => [now[hit.line - 6], hit.label ?? null]), [['app.MapPost("/refunds", async (Db db) =>', null], ['app.MapPost("/carts", async (Db db) =>', 'line 13']])
})

test('a head may go on over several lines that stand equally deep', () => {
  all([
    ['a.js', rows('function fee(total,', 'options = {}) {', '  «return 0»', '}'), 'total,', 'sum,', READ, AGAIN], ['a.js', rows('// fees', 'function fee(total,', 'min,', 'options = {}) {', '  «return 0»', '}'), 'total,', 'sum,', READ, AGAIN]
  ])
})

test('calls that begin alike are told apart by what they get, line by line', () => {
  const calls = { 'a.py': kind => `Fee(\n    kind=Kind.${kind},\n    free=True,\n)\n`, 'A.java': kind => `        new Fee(\n            Kind.${kind},\n            true\n        ),\n`, 'a.rb': kind => `Fee.new(\n  kind: :${kind},\n  free: true,\n)\n`, 'a.js': kind => `check(\n  '${kind}',\n  true,\n)\n`, 'a.rs': kind => `    Fee::new(\n        Kind::${kind},\n        true,\n    ),\n` }
  const words = { 'a.py': 'free=True,', 'A.java': 'true', 'a.rb': 'free: true,', 'a.js': 'true,', 'a.rs': 'true,' }
  for (const [path, write] of Object.entries(calls)) {
    const file = kinds => kinds.map(write).join('').split('\n'), found = verdicts(path, file(['MEMBER', 'VIP']), words[path], file(['GUEST', 'VIP']))
    assert.deepEqual(found.map(hit => hit.label ?? null), [null, found[1].label], path); assert.ok(found[1].label, path)
  }
  // The difference may come late. Of something very long only the beginning counts.
  const fees = (own, n) => rows('Fee(', ...many(n, i => `    a${i}=1,`), '    kind="a",', ')', 'Fee(', '    «a0=1,»', ...many(n - 1, i => `    a${i + 1}=1,`), `    kind="${own}",`, ')')
  all([
    ['a.py', fees('b', 2), '"b"', '"c"', READ, AGAIN], ['a.py', fees('b', 14), '"b"', '"c"', READ, AGAIN], ['a.py', fees('b', 45), '"b"', '"c"', READ, KEPT], ['a.ini', rows('[job]', 'a=1', 'b=2', 'c=3', '[job]', 'a=1', '«b=2»', 'c=4'), 'c=4', 'c=5', READ, AGAIN],
    ['a.xml', rows('<rules>', '  <rule>', '    <a>1</a>', '    «<b>2</b>»', '    <c>3</c>', '  </rule>', '  <rule>', '    <a>1</a>', '    <b>2</b>', '    <c>4</c>', '  </rule>', '</rules>'), '<c>3', '<c>5', READ, AGAIN]
  ])
})

test('a heading and a caption speak for what they stand above, and for nothing else', () => {
  const vue = rows('<template>', '  <div>', '    <h2>Fees</h2>', '    <p>{{ fee }}</p>', '  </div>', '</template>', '', '<script>', 'export default {', '  computed: {', '    fee() {', '      «return this.member ? 0 : 550»', '    },', '  },', '}', '</script>')
  const form = rows('<form action="/signup">', '  <label for="name">Name</label>', '  <input id="name" required>', '  «<label for="mail">Mail</label>»', '  <input id="mail" required>', '</form>')
  all([
    ['Cart.vue', vue, 'Fees', 'Costs', FINE, KEPT], ['Cart.razor', rows('<h3>Fees</h3>', '<p>@Fee(1)</p>', '', '@code {', '    int Fee(int total)', '    {', '        «return total >= 5000 ? 0 : 550;»', '    }', '}'), 'Fees', 'Costs', FINE, KEPT],
    ['signup.html', form, 'Name', 'Your name', FINE, KEPT], ['signup.html', form, '  <label for="mail">', '  <label for="kana">Kana</label>\n  <input id="kana">\n  <label for="mail">', FINE, KEPT], ['signup.html', form.replace(/[«»]/g, '').replace('<input id="mail" required>', '«<input id="mail" required>»'), 'Mail', 'Phone', READ, AGAIN],
    // The title of the page, a section that has ended, and the one that is open
    ['guide.html', rows('<main>', '  <h1>Guide</h1>', '  <section>', '    <h2>Fees</h2>', '    «<p>Free from 5000.</p>»', '  </section>', '</main>'), 'Guide', 'Help', FINE, KEPT], ['guide.html', rows('<main>', '  <h1>Guide</h1>', '  <section>', '    <h2>Fees</h2>', '    «<p>Free from 5000.</p>»', '  </section>', '</main>'), 'Fees', 'Costs', READ, AGAIN],
    ['a.html', rows('<body>', '  <section>', '    <h2>Fees</h2>', '    <p>free</p>', '  </section>', '  <footer>', '    «<p>Call us</p>»', '  </footer>', '</body>'), 'Fees', 'Costs', FINE, KEPT], ['a.html', rows('<div>', '  <div>', '    <h3>Fees</h3>', '  </div>', '  <div>', '    «<p>free</p>»', '  </div>', '</div>'), 'Fees', 'Costs', READ, AGAIN],
    // The stage of a Dockerfile, by its name and not by the version of its image
    ['Dockerfile', rows('FROM node:20 AS build', 'RUN npm ci', '', '«FROM nginx:1.25»', 'COPY a b'), 'node:20', 'node:22', FINE, KEPT], ['Dockerfile', rows('FROM node:20 AS build', '«RUN npm ci»', 'FROM nginx:1.25'), 'node:20', 'node:22', READ, KEPT], ['Dockerfile', rows('FROM node:20 AS build', '«RUN npm ci»', 'FROM nginx:1.25'), 'AS build', 'AS test', READ, AGAIN]
  ])
})

test('a heading holds until its section ends, however far away it stands', () => {
  const component = rows('export function F() {', '  return (', '    <div>', '      <section>', '        <h2>Fees</h2>', '        <Fee kind="a" />', '        «<Tax />»', '      </section>', '      <section>', '        <h2>Days</h2>', '        <Fee kind="c" />', '        <Tax />', '      </section>', '    </div>', '  )', '}')
  all([
    ['a.html', rows('<main>', '  <h2>Fees</h2>', ...many(25, () => '  <p>x</p>'), '  <div>', '    «<p>free</p>»', '  </div>', '</main>'), 'Fees', 'Costs', READ, AGAIN], ['a.html', rows('<h2>Fees</h2>', ...many(25, () => '<p>x</p>'), '', '<div>', '  «<p>free</p>»', '</div>'), 'Fees', 'Costs', READ, AGAIN], ['a.html', rows('<h2>Fees as of May</h2>', '«<p>free</p>»'), 'Fees', 'Costs', READ, AGAIN],
    ['a.html', rows('<section>', '  <h2>Fees</h2>', '', '  <p>x</p>', '</section>', '<footer>', '  «<p>Call us</p>»', '</footer>'), 'Fees', 'Costs', FINE, KEPT], ['a.html', rows('<h2>Fees</h2>', '<p>x</p>', '«<h2>Days</h2>»', '<p>3</p>'), 'Fees', 'Costs', FINE, KEPT], ['a.html', rows('<h2>Fees</h2>', '<script>', '«let fee = 550»', '</script>'), 'Fees', 'Costs', FINE, KEPT],
    ['a.html', rows('<main>', '  <h2>Fees</h2>', ...many(25, () => '  <p>x</p>'), '', '  <div>', '    «<p>free</p>»', '  </div>', '</main>'), 'Fees', 'Costs', READ, AGAIN], ['a.html', rows('<header>', '  <h2>Fees</h2>', '', '</header>', '<div>', '  «<p>free</p>»', '</div>'), 'Fees', 'Costs', READ, AGAIN], ['a.html', rows('<header>', '  <h2>Fees</h2>', '  <hr>', '</header>', '<div>', '  «<p>free</p>»', '</div>'), 'Fees', 'Costs', FINE, KEPT],
    // Its words may stand on lines of their own.
    ['a.tsx', rows('export function F() {', '  return (', '    <section>', '      <h2 className="x">', '        Fees', '      </h2>', '      «<Tax />»', '    </section>', '  )', '}'), 'Fees', 'Costs', READ, AGAIN], ['a.html', rows('<h2>Fees</h2>', '«<p>free</p>»', '<h2>', '  Days', '</h2>'), 'Days', 'Time', FINE, KEPT],
    ['a.html', rows('<section>', '  <h2 class="x">', '    Fees', '  </h2>', '  <div>', '    «<p>free</p>»', '  </div>', '</section>'), 'Fees', 'Costs', READ, AGAIN], ['a.html', rows('<header>', '  <h2>', '    Fees', '  </h2>', '</header>', '<div>', '  «<p>free</p>»', '</div>'), 'Fees', 'Costs', READ, AGAIN],
    ['a.html', rows('<label for="name">Name</label>', '«<input id="name">»'), 'Name<', 'Your name<', READ, AGAIN], ['a.tsx', component, 'Fees', 'Costs', READ, AGAIN], ['a.tsx', component, 'kind="a"', 'kind="b"', READ, KEPT],
    // Only one <h1> speaks for the whole page.
    ['a.html', rows('<h1>Fees</h1>', '«<p>free</p>»', '<h1>Days</h1>', '<p>3</p>'), 'Fees', 'Costs', READ, AGAIN], ['a.html', rows('<main>', '  <h1>Guide</h1>', '  <div>', '    «<p>free</p>»', '  </div>', '</main>'), 'Guide', 'Help', FINE, KEPT], ['a.html', rows('<h1>Guide</h1>', '«<p>free</p>»', '<script>', "show('<h1>no</h1>')", '</script>'), 'Guide', 'Help', FINE, KEPT],
    // In a plain text a number begins a heading, and also a step of a list or a sentence.
    ['notes.txt', rows('1. Open', '', '«Free from 5000»', '', '2. Pay', '', 'Costs 550'), '550', '600', FINE, KEPT], ['notes.txt', rows('1. Open the shop.', '', '«Free from 5000.»', '', '2. Pay.', '', 'Costs 550'), '550', '600', READ, KEPT],
    ['notes.txt', rows('1. Open', '2. Pay', '', '«Free from 5000»', '', '1. Wait', '2. Go', '', 'Costs 550'), '550', '600', READ, KEPT], ['notes.txt', rows('1. Open', '   the shop', '', '«Free from 5000»', '', '2. Pay', '   the fee', '', 'Costs 550'), '550', '600', READ, KEPT],
    ['Dockerfile', rows('FROM nginx:1.25', '«COPY a b»'), 'nginx', 'caddy', READ, AGAIN], ['a.rb', rows('validates(', '  :name,', '  presence: true', ')', '', '«rate = 1»'), ':name', ':mail', FINE, KEPT]
  ])
})

test('one statement, one value and one paragraph belong together over several lines', () => {
  all([
    ['a.html', rows('<main>', '  <p>', '    «Shipping is free.»', '    Not to Okinawa.', '  </p>', '  <p>x</p>', '</main>'), 'Not to Okinawa', 'Not at all', READ, KEPT], ['a.html', rows('<main>', '  <p>', '    «Shipping is free.»', '    Not to Okinawa.', '  </p>', '  <p>x</p>', '</main>'), '<p>x', '<p>y', FINE, KEPT], ['a.html', rows('<p>«Shipping is free.<br>»', 'Not to Okinawa.</p>', '<p>x</p>'), 'Not to Okinawa', 'Not at all', READ, KEPT], ['a.html', rows('<ul>', '  <li>', '    «Shipping is free.»', '    <small>Not to Okinawa.</small>', '  </li>', '</ul>'), 'Not to Okinawa', 'Not at all', READ, KEPT],
    ['a.yml', rows('shop:', '  note: |', '    «Shipping is free.»', '    Not to Okinawa.', '  x: 1'), 'Not to Okinawa', 'Not at all', READ, KEPT], ['a.yml', rows('shop:', '  note: |', '    «Shipping is free.»', '    Not to Okinawa.', '  x: 1'), 'x: 1', 'x: 2', FINE, KEPT], ['ci.yml', rows('steps:', '  - run: |', '      # build', '      «make»'), '# build', '# make it', FINE, KEPT],
    ['a.toml', rows('[shop]', 'note = """', '«Shipping is free.»', 'Not to Okinawa.', '"""', 'x = 1'), 'Not to Okinawa', 'Not at all', READ, KEPT], ['a.service', rows('[Service]', '«ExecStart=/bin/shop \\»', '  --mode=fast', 'Restart=no'), 'fast', 'slow', READ, KEPT], ['a.properties', rows('«roles=admin,\\»', '  staff', 'x=1'), 'staff', 'guest', READ, KEPT], ['nginx.conf', rows("«log_format main '$a '»", "                '$b';", 'gzip on;'), '$b', '$c', READ, KEPT], ['nginx.conf', rows("«log_format main '$a '»", "                '$b';", 'gzip on;'), 'gzip on', 'gzip off', FINE, KEPT],
    ['nginx.conf', rows('server {', '  location / {', '    allow 10.0.0.1;', '    «proxy_pass http://a;»', '  }', '  location /b {', '    x 1;', '  }', '}'), '10.0.0.1', '10.0.0.2', READ, KEPT], ['nginx.conf', rows('server {', '  location / {', '    allow 10.0.0.1;', '    «proxy_pass http://a;»', '  }', '  location /b {', '    x 1;', '  }', '}'), 'x 1', 'x 2', FINE, KEPT],
    ['deploy.sh', rows('cat list |', '«sort»', 'echo done'), 'cat list', 'cat other', READ, KEPT], ['public/.htaccess', rows('RewriteEngine On', '', 'RewriteCond %{HTTPS} off', '«RewriteRule ^ https://x/ [R=301]»'), 'off', 'on', READ, AGAIN],
    ['nginx.conf', rows('server {', '  location / {', '    «proxy_pass http://a;»', '', '    allow 10.0.0.1;', '  }', '}'), '10.0.0.1', '10.0.0.2', READ, KEPT], ['public/.htaccess', rows('«RewriteCond %{HTTPS} off»', 'RewriteRule ^ https://x/ [R=301]'), 'https://x', 'https://y', READ, KEPT], ['public/.htaccess', rows('RewriteCond %{HTTPS} off', '«RewriteCond %{HTTP_HOST} x»', 'RewriteRule ^ https://x/ [R=301]'), 'off', 'on', READ, AGAIN],
    ['a.bat', rows('«call a ^»', '  /b'), '/b', '/c', READ, KEPT], ['a.ps1', rows('«Send-A `»', '-B 1'), '-B 1', '-B 2', READ, KEPT], ['a.html', rows('<p>', '  «Shipping is free.»', '  #1 is Okinawa.', '</p>'), 'Okinawa', 'Kyoto', READ, KEPT],
    ['a.html', 'Shipping is free.\n«Not to Okinawa.»', 'free', 'cheap', READ, KEPT],
    // What only stands below it is none of them.
    ['deploy.sh', rows('«sort a»', 'echo done'), 'echo done', 'echo ok', FINE, KEPT], ['Dockerfile', rows('FROM node', '«RUN npm ci»', 'COPY a b'), 'COPY a b', 'COPY a c', FINE, KEPT], ['a.bat', rows('«call a»', 'call b'), 'call b', 'call c', FINE, KEPT], ['a.ps1', rows('«Send-A»', 'Send-B'), 'Send-B', 'Send-C', FINE, KEPT], ['a.ts', rows('const a = `x`', '«const b = 1»'), '`x`', '`y`', FINE, KEPT], ['a.html', rows('<script>', '«let a = 1»', 'let b = 2', '</script>'), 'b = 2', 'b = 3', FINE, KEPT],
    ['a.conf', rows('[remote "a"]', '«url = x»', 'fetch = y'), 'fetch = y', 'fetch = z', FINE, KEPT], ['a.toml', rows('[shop]', 'note = """', '«Shipping is free.»', '', 'Not to Okinawa.', '"""'), 'Not to Okinawa', 'Not at all', FINE, KEPT], ['public/.htaccess', rows('RewriteRule ^a$ /b', '«RewriteRule ^c$ /d»'), '^a$', '^z$', FINE, KEPT],
    ['a.html', rows('<div>', '  «Shipping is free.»', '  <p>Not to Okinawa.</p>', '</div>'), 'Not to Okinawa', 'Not at all', FINE, KEPT], ['a.html', rows('<li>', '  «<a href="/fees">»', '    Fees', '  </a>', '</li>'), '    Fees', '    Costs', FINE, KEPT],
    // Whoever quotes the name of a list speaks about all of it.
    ['a.json', rows('{', '  «"roles": [»', '    "admin",', '    "staff"', '  ],', '  "x": 1', '}'), 'staff', 'guest', READ, KEPT], ['a.json', rows('{', '  «"roles": [»', '    "admin",', '    "staff"', '  ],', '  "x": 1', '}'), '"x": 1', '"x": 2', FINE, KEPT], ['a.yml', rows('shop:', '  «roles:»', '  - admin', '  - staff', '  x: 1'), 'staff', 'guest', READ, KEPT],
    ['a.yml', rows('shop:', '  «roles:»', '    - admin', '', '    - staff', '  x: 1'), 'staff', 'guest', READ, KEPT], ['a.json', rows('{', '  «"roles": [»', ...many(50, i => `    "r${i}",`), '    "last"', '  ]', '}'), 'last', 'end', FINE, KEPT], ['a.json', rows('{', '  «"roles": [»', ...many(50, i => `    "r${i}",`), '    "last"', '  ]', '}'), '"r1"', '"x1"', FINE, KEPT], ['a.yml', rows('shop:', '  «roles:»', '    - admin', '    - staff'), 'staff', 'guest', READ, KEPT], ['a.yaml', rows('containers:', '- name: a', '  «env:»', '  - name: MODE', '    value: x', '- name: b', '  image: y'), 'name: b', 'name: c', FINE, KEPT], ['a.yaml', rows('containers:', '«- env:»', '  - name: MODE', '    value: x', '- image: y'), 'image: y', 'image: z', FINE, KEPT]
  ])
})

test('a section of settings, and one entry of a list', () => {
  const job = rows('[[jobs]]', 'name = "a"', '«retries = 3»', 'x = 1', '', '[[jobs]]', 'name = "b"')
  all([
    ['a.ini', rows('[Fees]', '«free = 5000»'), 'Fees', 'Costs', READ, AGAIN], ['pyproject.toml', rows('[project]', 'name = "shop"', '«version = "1"»'), '"shop"', '"store"', FINE, KEPT], ['a.toml', job, '"a"', '"c"', READ, AGAIN], ['a.toml', job, 'x = 1', 'x = 2', READ, KEPT], ['a.toml', rows('[[jobs]]', 'name = "a"', '«retries = 3»', ...many(45, i => `x${i} = 1`), 'last = 1'), 'last = 1', 'last = 2', FINE, KEPT],
    ['a.ini', rows('[a]', '«x = 1»', 'enabled = false'), 'false', 'true', READ, AGAIN], ['a.ini', rows('[a]', 'enabled = false', '[b]', '«x = 1»'), 'false', 'true', FINE, KEPT], ['a.ini', rows('[a]', '«x = 1»', '[b]', 'enabled = false'), 'false', 'true', FINE, KEPT],
    ['a.yml', rows('jobs:', '- needs: build', '  name: a', '  «run: ./a.sh»'), 'build', 'test', READ, KEPT], ['a.json', rows('[', '  {', '    «"name": "a",»', '    "steps": [{', '      "x": 1', '    }]', '  }', ']'), '"steps"', '"jobs"', READ, KEPT],
    // What stands deeper in the entry around it belongs to something else there.
    ['a.yml', rows('jobs:', '- name: a', '  other:', '    enabled: true', '  steps:', '  - name: b', '    «run: x»'), 'true', 'false', FINE, KEPT], ['a.yml', rows('jobs:', '- name: a', '  other:', '    x: 1', '  steps:', '  - name: b', '    «run: y»'), 'x: 1', 'x: 2', FINE, KEPT],
    ['a.ini', rows('[job]', ...many(45, i => `a${i}=1`), 'last=1', '[job]', '«a0=1»', ...many(44, i => `a${i + 1}=1`), 'last=2'), 'last=2', 'last=3', FINE, KEPT],
    // Another entry comes before the first one.
    ['a.json', rows('{', '  "jobs": [{', '    "name": "a",', '    «"uses": "x"»', '  }]', '}'), '"jobs": [{', '"jobs": [{\n    "name": "b",\n    "uses": "y"\n  }, {', FINE, KEPT],
    ['web.config', rows('<configuration>', '  <location path="a">', '    <system.web>', '      «<allow roles="x" />»', '    </system.web>', '    <b c="1" />', '  </location>', '</configuration>'), 'c="1"', 'c="2"', FINE, KEPT]
  ])
})

test('another branch, another entry and another package say nothing about a line', () => {
  const env = rows('containers:', '- name: web', '  env:', '  - name: FREE', '    «value: "true"»', '  - name: LEVEL', '    value: info'), app = rows('const app = express()', '', 'app.use((req, res, next) => {', "  «res.set('X-Frame-Options', 'DENY')»", '  next()', '})', '', 'app.listen(3000)')
  all([
    ['deploy.yaml', env, 'value: info', 'value: info\n  - name: TZ\n    value: Asia/Tokyo', FINE, KEPT], ['app.json', rows('{', '  "shop": {', '    "fee": 550,', '    «"free": 5000»', '  }', '}'), '"free": 5000', '"free": 5000,\n    "days": 3', FINE, KEPT], ['app.json', rows('{', '  "shop": {', '    «"free": 5000,»', '    "days": 3', '  }', '}'), ',\n    "days": 3', '', FINE, KEPT],
    ['server.js', app, 'app.listen', 'app.use((req, res, next) => {\n  log(req)\n  next()\n})\n\napp.listen', FINE, KEPT], ['server.js', app.replace('app.listen', 'app.use((req, res, next) => {\n  log(req)\n  next()\n})\n\napp.listen'), '\napp.use((req, res, next) => {\n  log(req)\n  next()\n})\n', '', FINE, KEPT],
    // The words of the other branch. The function around both has to be read again, and the verdict stays.
    ['Cart.tsx', rows('export function Cart({ items }) {', '  return (', '    <div>', '      {items.length === 0 ? (', '        <p>empty</p>', '      ) : (', '        «<Fee free />»', '      )}', '    </div>', '  )', '}'), 'empty', 'nothing', READ, KEPT], ['Cart.tsx', rows('export function Cart({ items }) {', '  return (', '    <div>', '      {items.length === 0 ? (', '        <p>empty</p>', '      ) : (', '        «<Fee free />»', '      )}', '    </div>', '  )', '}'), '=== 0', '=== 1', READ, AGAIN], ['Cart.tsx', rows('export function Cart({ items }) {', '  return (', '    <div>', '      {items.length === 0 ? (', '        <p>empty</p>', '      ) : (', '        «<Fee free />»', '      )}', '    </div>', '  )', '}'), '<p>empty</p>\n      ) : (\n        <Fee free />', '<Fee free />\n      ) : (\n        <p>empty</p>', READ, AGAIN],
    ['view.xaml', rows('<Grid>', '  <StackPanel>', '    «<TextBlock Text="x" />»', '    <Button Text="y" />', '  </StackPanel>', '</Grid>'), '"y"', '"z"', READ, KEPT], ['Cart.vue', rows('<template>', '  <p>{{ fee }}</p>', '</template>', '<script>', '  function fee() {', '    «return 0»', '  }', '  function tax() {', '    return 1', '  }', '</script>'), 'return 1', 'return 2', FINE, KEPT],
    ['deploy.ps1', rows('if ($Env -eq "dev") {', '    Write-Host "dev"', '}', 'else {', '    «Publish-Shop»', '}'), 'Write-Host "dev"', 'Write-Host "no"', READ, KEPT], ['deploy.ps1', rows('if ($Env -eq "dev") {', '    Write-Host "dev"', '}', 'else {', '    «Publish-Shop»', '}'), '-eq "dev"', '-eq "test"', READ, AGAIN],
    ['requirements.txt', rows('Django==4.2.7', '«requests==2.31.0»', 'pytz==2023.3'), 'Django==4.2.7', 'Django==4.2.8', FINE, KEPT], ['requirements/base.txt', rows('Django==4.2.7', '«requests==2.31.0»'), 'Django==4.2.7', 'Django==4.2.8', FINE, KEPT], ['CMakeLists.txt', rows('add_library(a a.c)', '«add_library(b b.c)»'), 'a.c', 'c.c', FINE, KEPT], ['robots.txt', rows('User-agent: *', 'Disallow: /a', '«Disallow: /b»'), '/a', '/c', FINE, KEPT],
    ['spec/fee_spec.rb', rows('RSpec.describe Fee do', "  it 'is free' do", '    «expect(fee).to eq 0»', '  end', '', "  it 'costs' do", '    expect(fee).to eq 550', '  end', 'end'), '550', '600', FINE, KEPT], ['Vagrantfile', rows("Vagrant.configure('2') do |config|", '  «config.vm.box = "a"»', '  config.vm.hostname = "b"', 'end'), '"b"', '"c"', FINE, KEPT]
  ])
})

test('a condition beside a line, or on the second line above it, decides about it', () => {
  const step = rows('on: push', 'jobs:', '  deploy:', '    steps:', '      - name: Deploy', "        if: github.ref == 'main'", '        «run: ./deploy.sh»', '      - run: a')
  all([
    ['.github/workflows/a.yml', step, "'main'", "'dev'", READ, AGAIN], ['.github/workflows/a.yml', step, '- run: a', '- run: b', FINE, KEPT], ['.github/workflows/a.yml', step, 'on: push', 'on: pull_request', READ, AGAIN], ['tasks/main.yml', rows('- name: a', '  service:', '    name: web', '    «state: restarted»', '  when: env == "prod"'), '"prod"', '"dev"', READ, AGAIN], ['.gitlab-ci.yml', rows('deploy:', '  script:', '    «- ./deploy.sh»', '  only:', '    - main'), '- main', '- dev', READ, AGAIN],
    ['a.json', rows('{', '  "job": {', '    "enabled": true,', '    «"fee": 550»', '  }', '}'), 'true', 'false', READ, AGAIN], ['a.json', rows('{', '  "rules": ["a"],', '  «"fee": 550»', '}'), '"a"', '"b"', READ, KEPT],
    ['a.go', rows('func f() {', '\tif a &&', '\t\tb {', '\t\t«free()»', '\t}', '}'), '\tb {', '\tc {', READ, AGAIN], ['a.rb', rows('def f', '  if a &&', '      b', '    «free»', '  end', 'end'), '      b\n', '      c\n', READ, AGAIN], ['a.swift', rows('func f() {', '    switch x {', '    case 1,', '         2:', '        «free()»', '    }', '}'), '         2:', '         3:', READ, AGAIN]
  ])
})

test('a condition of the next entry, and a list that is called like a condition, decide nothing', () => {
  const alerts = rows('groups:', '- name: shop', '  rules:', '  - alert: HighError', '    expr: errors > 1', '    «for: 5m»', '  - alert: SlowApi', '    expr: latency > 2'), steps = rows('steps:', "  - if: ref == 'x'", '    «run: ./a.sh»', "  - if: ref == 'y'", '    run: ./b.sh')
  all([
    ['rules.yml', alerts, 'latency > 2', 'latency > 3', FINE, KEPT], ['rules.yml', alerts, 'SlowApi', 'SlowWeb', FINE, KEPT], ['rules.yml', alerts, 'errors > 1', 'errors > 2', READ, KEPT], ['rules.yml', alerts, 'HighError', 'LowError', READ, AGAIN], ['a.yml', steps, "'y'", "'z'", FINE, KEPT], ['a.yml', steps, './b.sh', './c.sh', FINE, KEPT], ['a.yml', steps, "'x'", "'z'", READ, AGAIN],
    ['tasks/main.yml', rows('- when: env == "prod"', '  block:', '    - name: a', '      service:', '        «state: restarted»'), '"prod"', '"dev"', READ, AGAIN]
  ])
})

test('another width of the steps changes nothing, another depth does', () => {
  const deep = (text, width) => text.replace(/^(?: {2})+/gm, blanks => ' '.repeat(blanks.length / 2 * width)), py = rows('def fee(total):', '  if total > 5000:', '    return 0', '  return 550'), yml = rows('shop:', '  fee:', '    free: 5000', '  x: 1')
  for (const [path, text, n] of [['a.py', py, 3], ['a.yml', yml, 3]]) { const lines = text.split('\n'); assert.equal(quote(path, lines, n, deep(text, 4).split('\n')), 'spaces', path) }
  assert.equal(quote('a.py', py.split('\n'), 4, py.replace('  return 550', '    return 550').split('\n')), 'changed'); assert.equal(quote('a.yml', yml.split('\n'), 4, yml.replace('  x: 1', '    x: 1').split('\n')), 'changed')
})
