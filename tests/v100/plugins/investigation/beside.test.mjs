// What stands beside a line may decide about it, or have nothing to do with it. Every case changes one thing in a file: what becomes of a quotation of the marked line, and of a verdict that somebody gave about it?
import assert from 'node:assert/strict'
import test from 'node:test'
import { commentsIn } from '../../../../distributions/claude-code/investigation/scripts/ledger/comments.mjs'
import { mergeHits } from '../../../../distributions/claude-code/investigation/scripts/ledger/hits.mjs'
import { fileOf, homeOf, scopeOf } from '../../../../distributions/claude-code/investigation/scripts/ledger/outline.mjs'
import { compare, describe } from '../../../../distributions/claude-code/investigation/scripts/ledger/place.mjs'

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
const [READ, FINE, AGAIN, KEPT] = [true, false, true, false], isFine = state => ['same', 'moved', 'spaces'].includes(state)
function all(cases) {
  for (const [path, marked, from, to, isRead, isAgain] of cases) {
    const text = marked.replace(/[«»]/g, ''), lines = text.split('\n'), n = marked.split('\n').findIndex(line => line.includes('«')) + 1, told = `${path}: ${from} -> ${to}\n${marked}`
    assert.equal(text.split(from).length, 2, told)
    const now = text.replace(from, () => to).split('\n'), words = lines[n - 1].trim()
    assert.equal(!isFine(quote(path, lines, n, now)), isRead, 'quotation, ' + told)
    assert.equal(!verdicts(path, lines, words, now).some(hit => hit.as && hit.label === 'line ' + n), isAgain, 'verdict, ' + told)
  }
}
// The same for a quotation of several lines
function ranges(cases) {
  for (const [path, marked, from, to, isRead] of cases) {
    const text = marked.replace(/[«»]/g, ''), lines = text.split('\n'), own = marked.split('\n'), range = [own.findIndex(line => line.includes('«')) + 1, own.findIndex(line => line.includes('»')) + 1], excerpt = lines.slice(range[0] - 1, range[1]).join('\n'), told = `${path}: ${from} -> ${to}\n${marked}`
    assert.equal(text.split(from).length, 2, told); assert.equal(!isFine(compare({ lines: range, excerpt, ...describe(path, lines, lines, range, excerpt, lines[range[0] - 1]) }, path, Buffer.from(text.replace(from, () => to)), null).state), isRead, told)
  }
}
const rows = (...lines) => lines.join('\n') + '\n', many = (n, write) => Array.from({ length: n }, (_, i) => write(i))

test('blocks that begin alike keep their own verdicts when they change places, go away or make room for others', () => {
  const T = 'Tools', forms = {
    'Tools.tsx': [`export function ${T}() {\n  return (\n    <div>`, n => `      <Button\n        disabled={!canEdit}\n        onClick={${n}}\n      >\n        Go\n      </Button>`, '    </div>\n  )\n}'], 'Tools.vue': ['<template>\n  <div>', n => `    <button\n      :disabled="!canEdit"\n      @click="${n}"\n    >\n      Go\n    </button>`, '  </div>\n</template>'], 'main.xml': ['<LinearLayout>', n => `    <Button\n        android:enabled="false"\n        android:onClick="${n}" />`, '</LinearLayout>'], 'view.xaml': ['<Grid>', n => `  <Button\n    IsEnabled="False"\n    Click="${n}" />`, '</Grid>'],
    'Tools.kt': ['fun Tools(canEdit: Boolean) {\n    Row {', n => `        Button(\n            enabled = canEdit,\n            onClick = { ${n}() },\n        ) {\n            Text("Go")\n        }`, '    }\n}'], 'Page.kt': ['fun Page(canEdit: Boolean) {\n    Row {', n => `        Button(\n            enabled = canEdit,\n        ) {\n            Text("${n}")\n        }`, '    }\n}'], 'main.tf': ['resource "aws_security_group" "web" {', n => `  ingress {\n    protocol = "tcp"\n    from_port = ${n}\n  }`, '}'], 'a.js': ['function load() {', n => `  $.ajax({\n    type: 'POST',\n    url: '/${n}'\n  })`, '}'], 'Page.tsx': ['export function Page() {', n => `  useEffect(() => {\n    setReady(true)\n    ${n}()\n  }, [])`, '  return null\n}'],
    'Program.cs': ['var app = builder.Build();', n => `app.Use(async (context, next) =>\n{\n    await next();\n    ${n}(context);\n});`, 'app.Run();'], 'Fees.cs': ['public class Fees\n{\n    static readonly Dictionary<string, Fee> All = new Dictionary<string, Fee>\n    {', n => `        {\n            "${n}",\n            new Fee(true, 0)\n        },`, '    };\n}'], 'Batch.java': ['class Batch {\n    void run() {', n => `        try {\n            ${n}.send();\n            count++;\n        } catch (IOException e) {\n            log.error("failed", e);\n        }`, '    }\n}'], 'a.py': ['plan = Plan()', n => `plan.add(\n    free=True,\n    kind=${n},\n)`, 'plan.run()'],
    'shop/api.py': ['app = Flask(__name__)', n => `@app.route("/${n}", methods=["POST"])\n@login_required\ndef _():\n    save(request.json)\n    return "", 204\n`, 'app.run()'], 'nginx.conf': ['http {', n => `  server {\n    listen 80;\n    server_name ${n}.example.com;\n  }`, '}'], 'httpd.conf': ['Listen 80', n => `<VirtualHost *:80>\n    DocumentRoot /var/www\n    ServerName ${n}.example.com\n</VirtualHost>`, ''], 'pom.xml': ['<dependencies>', n => `  <dependency>\n    <groupId>org.shop</groupId>\n    <artifactId>${n}</artifactId>\n  </dependency>`, '</dependencies>'], 'a.go': ['func run() {', n => `\tgo func() {\n\t\tdefer wg.Done()\n\t\t${n}()\n\t}()`, '}'],
    'cart.html': ['<main>', n => `  <section>\n    <h2>${n}</h2>\n    <p>free</p>\n  </section>`, '</main>'], 'rules.feature': ['Feature: Fees', n => `\n  Scenario: ${n}\n    Given a cart\n    Then it is free`, ''],
    // The difference stands in a later line of the statement, in a long text, behind "else", in the block around two equal ones, or far below the beginning.
    'Seed.java': ['class Seed {\n    void run() {', n => `        add(Fee.builder()\n            .kind(Kind.${n})\n            .free(true)\n            .build());`, '    }\n}'], 'job.py': ['def run(cur):', n => `    cur.execute("""\n        UPDATE orders\n        SET fee = 0\n        WHERE kind = '${n}'\n    """)`, '    commit()'], 'job.js': ['async function run(db) {', n => `  await db.query(\`\n    UPDATE orders\n    SET fee = 0\n    WHERE kind = '${n}'\n  \`)`, '}'],
    'Job.cs': ['class Job\n{\n    void Run()\n    {', n => `        if (order.IsMember)\n        {\n            order.Lock();\n        }\n        else\n        {\n            Save(${n});\n        }`, '    }\n}'], 'Check.java': ['class Check {\n    void run() {', n => `        if (order.isMember() &&\n            order.is(${n})) {\n            order.lock();\n        }`, '    }\n}'], 'fees.json': ['{\n  "rules": [', n => `    {\n      "conditions": [\n        {\n          "field": "member",\n          "value": true\n        }\n      ],\n      "fee": "${n}"\n    },`, '    {}\n  ]\n}'],
    // The same name twice, so what stands below it tells
    'alerts.yml': ['groups:\n  - name: shop\n    rules:', n => `      - alert: HighLatency\n        expr: latency > 1\n        for: 5m\n        labels:\n          severity: ${n}`, ''], 'log4net.config': ['<log4net>\n  <appender name="File">', n => `    <filter type="log4net.Filter.LoggerMatchFilter">\n      <acceptOnMatch value="false" />\n      <loggerToMatch value="${n}" />\n    </filter>`, '  </appender>\n</log4net>'], 'routes.json': ['{\n  "routes": [', n => `    {\n      "url": "/fees",\n      "auth": true,\n      "method": "${n}"\n    },`, '    {}\n  ]\n}'],
    'routes.toml': ['', n => `[[routes]]\npath = "/fees"\nauth = true\nmethod = "${n}"\n`, ''], 'routes.ts': ['export const routes = [', n => `  {\n    path: '/fees',\n    auth: true,\n    method: '${n}',\n  },`, ']'], 'far.html': ['<main>', n => `  <div>\n${Array.from({ length: 44 }, (_, i) => `    <p>line ${i}</p>`).join('\n')}\n    <p>${n}</p>\n  </div>`, '</main>'],
    'fees.yaml': ['rules:', n => `  - when:\n      - field: member\n        value: true\n    fee: ${n}`, ''], 'card.html': ['<main>', n => `  <div>\n    <div>\n      <p>free</p>\n      <p>always</p>\n    </div>\n    <p>${n}</p>\n  </div>`, '</main>'], 'long.html': ['<main>', n => `  <div>\n${Array.from({ length: 14 }, (_, i) => `    <p>line ${i}</p>`).join('\n')}\n    <p>${n}</p>\n  </div>`, '</main>'], 'deep.html': ['<main>', n => `  <div>\n    <div>\n      <p>free</p>\n      <p>${n}</p>\n    </div>\n  </div>`, '</main>'], 'same.html': ['<main>', n => `  <section>\n    <h2>Fees</h2>\n    <input name="${n}">\n    <p>free</p>\n  </section>`, '</main>'],
    'sql.py': ['def run(cur):', n => `    sql = """\n        UPDATE orders\n        SET fee = 0\n        WHERE kind = '${n}'\n    """\n    run(sql, "${n}")`, '    commit()'], 'fees.xml': ['<rules>', n => `  <rule>\n    <when>\n      <member>true</member>\n    </when>\n    <fee>${n}</fee>\n  </rule>`, '</rules>']
  }
  for (const [path, [head, write, foot]] of Object.entries(forms)) {
    const file = names => { const rows = [], own = []; for (const [text, name] of [[head], ...names.map(name => [write(name), name]), [foot]]) for (const row of text.split('\n')) { rows.push(row); own.push(name) } return { rows, own } }, old = file(['alpha', 'bravo', 'carol']), body = write('X').split('\n')
    for (const names of [['bravo', 'alpha', 'carol'], ['carol', 'alpha', 'bravo'], ['alpha', 'delta', 'carol'], ['delta', 'bravo', 'carol'], ['bravo', 'carol'], ['delta', 'alpha', 'bravo', 'carol'], ['alpha', 'bravo', 'carol', 'delta']]) {
      const now = file(names), told = `${path}, ${names}`
      for (const [k, row] of body.entries()) {
        const words = row.trim()
        if (/X/.test(row) || (words.match(/[\p{L}\d]/gu) ?? []).length < 3 || /^<\//.test(words) || old.rows.filter(line => line.trim() === words).length !== 3) continue
        const first = mergeHits([], 'Q1', 'S1', undefined, find(path, old.rows, words)).hits; for (const hit of first) Object.assign(hit, { as: 'in', label: old.own[hit.line - 1] })
        for (const hit of mergeHits(first, 'Q1', 'S1', undefined, find(path, now.rows, words)).hits) assert.equal(hit.as ? hit.label : 'delta', now.own[hit.line - 1], `verdict, ${told}: ${words}`)
        // A quotation out of the first block is found in that block, or has to be read again.
        const n = old.own.indexOf('alpha') + k + 1, at = compare({ lines: [n, n], excerpt: old.rows[n - 1], ...describe(path, old.rows, old.rows, [n, n], old.rows[n - 1], old.rows[n - 1]) }, path, Buffer.from(now.rows.join('\n')), Buffer.from(old.rows.join('\n')))
        if (isFine(at.state)) assert.equal(now.own[at.lines[0] - 1], 'alpha', `quotation, ${told}: ${words}`)
      }
    }
  }
})

test('a condition counts as a whole, also for a line that stands in it, and so does what was tried before', () => {
  const rule = rows('rules:', '  - name: free', '    conditions:', '      - field: member', '        «value: true»', '      - field: total', '        value: 5000', '    fee: 0', '  - name: paid', '    conditions:', '      - field: guest', '        value: false', '    fee: 100'), own = rows('rules:', '  - if:', '      - field: member', '        «value: true»', '    fee: 0', '  - if:', '      - field: guest', '        value: false', '    fee: 100')
  const json = rows('{', '  "rule": {', '    "when": {', '      "kind": "and",', '      "operands": [', '        {', '          «"field": "member"»', '        },', '        {', '          "field": "total"', '        }', '      ]', '    },', '    "fee": 0', '  }', '}')
  const choose = (tag, name) => rows('<root>', `  <${tag('choose')}>`, `    <${tag('when')} ${name}="member">`, '      <fee>0</fee>', `    </${tag('when')}>`, `    <${tag('otherwise')}>`, '      «<fee>550</fee>»', `    </${tag('otherwise')}>`, `  </${tag('choose')}>`, '</root>'), ci = rows('build:', '  rules:', '    - if: $CI_COMMIT_TAG', '      when: never', '    - if: $CI_MERGE_REQUEST_ID', '      «when: manual»', '    - when: on_success')
  all([
    ['fees.yaml', rule, '5000', '8000', READ, AGAIN], ['fees.yaml', rule, 'guest', 'staff', FINE, KEPT], ['fees.yaml', rule, 'fee: 100', 'fee: 200', FINE, KEPT], ['fees.yaml', own, 'fee: 0', 'fee: 550', READ, AGAIN], ['fees.yaml', own, 'fee: 100', 'fee: 200', FINE, KEPT], ['fees.yaml', own, 'guest', 'staff', FINE, KEPT],
    ['fees.json', json, '"and"', '"or"', READ, AGAIN], ['fees.json', json, '"total"', '"points"', READ, AGAIN],
    ['fees.xsl', choose(name => 'xsl:' + name, 'test'), '="member"', '="guest"', READ, AGAIN], ['mapper.xml', choose(name => name, 'test'), '="member"', '="guest"', READ, AGAIN], ['a.props', choose(name => name[0].toUpperCase() + name.slice(1), 'Condition'), '="member"', '="guest"', READ, AGAIN], ['mapper.xml', choose(name => name, 'test'), '<fee>0', '<fee>1', FINE, KEPT],
    // GitLab takes the first rule that fits. What stands behind it does nothing for it, and elsewhere nobody knows what the order means.
    ['.gitlab-ci.yml', ci, 'when: never', 'when: always', READ, KEPT], ['.gitlab-ci.yml', ci, 'when: on_success', 'when: never', FINE, KEPT], ['ingress.yml', rows('spec:', '  rules:', '    - host: a.example.com', '      service: shop', '    - host: b.example.com', '      «service: mailer»'), 'service: shop', 'service: cart', FINE, KEPT],
    ['fees.feature', rows('Feature: Fees', '', '  Background:', '    Given a member', '', '  Scenario: order', '    «Then it is free»', '', '  Scenario: gift', '    Then it costs 550'), 'a member', 'a guest', READ, KEPT]
  ])
})

test('what somebody adds or edits beside a line does not make another one of its block', () => {
  const section = (size, own, title = '送料', kind = 'panel') => ['  <section class="' + kind + '">', ...(title ? [`    <h2>${title}</h2>`] : []), own, ...many(size - 3 - (title ? 1 : 0), i => `    <p>説明 ${title}${kind} ${i}</p>`), '  </section>']
  for (const size of [11, 12, 13, 39, 40, 41]) all([['fee.html', rows('<main>', ...section(size, '    «<p>無料</p>»'), ...section(9, '    <p>無料</p>', '返品'), '</main>'), '  </section>\n  <section class="panel">\n    <h2>返品', '    <p>追記</p>\n  </section>\n  <section class="panel">\n    <h2>返品', FINE, KEPT]])
  const ingress = rows('kind: Ingress', 'spec:', '  rules:', '    - host: a.example.com', '      http:', '        paths:', '          - path: /', '            «pathType: Prefix»', '    - host: b.example.com', '      http:', '        paths:', '          - path: /', '            pathType: Prefix')
  const cfn = own => rows('Conditions:', ...['  IsProd: !Equals [!Ref Env, prod]', '  IsTest: !Equals [!Ref Env, test]'].map((row, i) => i === own ? '  «' + row.trim() + '»' : row), 'Resources:', '  Web:', '    Type: AWS::S3::Bucket', own < 0 ? '    «Condition: IsProd»' : '    Condition: IsProd')
  const task = rows('{', '  "tasks": [', '    {', '      "name": "web",', '      «"environment": [»', '        { "name": "A" }', '      ]', '    },', '    {', '      "name": "job",', '      "environment": [', '        { "name": "B" }', '      ]', '    }', '  ]', '}')
  all([
    ['ingress.yaml', ingress, '    - host: b', '          - path: /api\n            pathType: Exact\n    - host: b', FINE, KEPT], ['ingress.yaml', ingress, 'b.example', 'c.example', FINE, KEPT], ['ingress.yaml', ingress, 'a.example', 'c.example', READ, AGAIN],
    ...[0, -1].map(own => ['template.yaml', cfn(own), 'Resources:', '  IsDev: !Equals [!Ref Env, dev]\nResources:', FINE, KEPT]), ['task.json', task, '{ "name": "A" }', '{ "name": "A" },\n        { "name": "C" }', READ, KEPT],
    // One line of a long block may change. Which one tells the block from its neighbour does not matter, as long as it is another one.
    ['cart.html', rows('<body>', '  <div class="top">', '    <a href="/">shop</a>', '  </div>', '  <div class="content">', '    <p>カートの中身</p>', ...many(14, i => `    <p>説明 ${i}</p>`), '    «<button disabled>購入</button>»', '  </div>', '</body>'), 'カートの中身', 'お買い物かごの中身', FINE, KEPT],
    ['fees.xsl', rows('<xsl:stylesheet>', '  <xsl:template match="member">', '    «<fee>0</fee>»', '  </xsl:template>', '  <xsl:template match="guest">', '    <fee>550</fee>', '  </xsl:template>', '</xsl:stylesheet>'), '550', '600', FINE, KEPT], ['fees.xsl', rows('<xsl:stylesheet>', '  <xsl:template match="member">', '    «<fee>0</fee>»', '  </xsl:template>', '</xsl:stylesheet>'), '"member"', '"guest"', READ, AGAIN]
  ])
})

test('a remark in front of a tag, a heading of several lines and a condition of the compiler change nothing', () => {
  for (const path of ['a.xml', 'web.config', 'a.csproj', 'a.xaml', 'a.svg', 'a.xsd', 'a.xsl', 'a.html', 'pom.xml']) all([[path, rows('<a>', '  <b id="x">', '    «<c>free</c>»', '  </b>', '  <b id="y">', '    <c>paid</c>', '  </b>', '</a>'), '  <b id="x">', '  <!-- one --> <!-- two --> <b id="x">', FINE, KEPT], [path, rows('<a>', '  <!-- one --> <b id="x">', '    «<c>free</c>»', '  </b>', '</a>'), 'id="x"', 'id="y"', READ, AGAIN]])
  all([
    ['a.html', rows('<h2>Member fees</h2>', '<p>free</p>', '<h2>', '  «Other fees»', '</h2>', '<p>550</p>'), 'Member', 'Gold', FINE, KEPT], ['a.html', rows('<dl>', '  <dt>Member</dt>', '  <dd>free</dd>', '  <dt>', '    «Other»', '  </dt>', '  <dd>550</dd>', '</dl>'), 'Member', 'Gold', FINE, KEPT],
    // Two functions of one name are told apart by the "#if" around them.
    ['a.c', rows('#ifdef MEMBER', 'int fee(int total)', '{', '    «audit(total);»', '    return 0;', '}', '#else', 'int fee(int total)', '{', '    audit(total);', '    return 550;', '}', '#endif'), 'return 550', 'return 600', FINE, KEPT], ['a.c', rows('#ifdef MEMBER', 'int fee(int total)', '{', '    «audit(total);»', '    return 0;', '}', '#else', 'int fee(int total)', '{', '    audit(total);', '    return 550;', '}', '#endif'), 'return 0', 'return 1', READ, KEPT]
  ])
})

test('from one brace to the other: what stands above the first one counts', () => {
  const cs = rows('public class Orders : Controller', '{', '    [Authorize(Roles = "Admin")]', '    public IActionResult Delete(int id)', '    «{', '        _orders.Delete(id);', '        return Ok();', '    }»', '', '    public IActionResult List()', '    {', '        return View();', '    }', '}'), api = rows('app.MapDelete("/orders/{id}",', '    async (int id) =>', '    {', '        «await db.Delete(id);', '        return Results.Ok();»', '    })', '.RequireAuthorization("Admin");', '', 'app.Run();')
  ranges([
    ['Orders.cs', cs, '"Admin"', '"Staff"', READ], ['Orders.cs', cs, 'Delete(int id)', 'Archive(int id)', READ], ['Orders.cs', cs, 'View()', 'View(1)', FINE], ['a.php', rows('<?php', 'class A', '{', '    #[IsGranted("ADMIN")]', '    public function delete(int $id)', '    «{', '        $this->drop($id);', '    }»', '}'), 'ADMIN', 'USER', READ], ['a.c', rows('static int fee(int total)', '«{', '    return total;', '}»'), 'int total', 'int points', READ],
    // What follows behind the block belongs to the statement as well.
    ['Program.cs', api, '"Admin"', '"Staff"', READ], ['Program.cs', api, '.RequireAuthorization("Admin");', ';', READ], ['Program.cs', api, 'app.Run()', 'app.Start()', FINE]
  ])
})

test('a mark belongs to the function below it, with its parameters', () => {
  const mvc = (get, post) => rows('public class Orders : Controller', '{', ...get, '    public IActionResult Edit(int id)', '    {', '        return View(id);', '    }', '', '    [HttpPost]', ...post, '    public IActionResult Edit(int id, Order order)', '    {', '        return Save(order);', '    }', '}').split('\n'), mark = '    [Authorize(Roles = "Admin")]'
  for (const [old, now] of [[mvc([mark], []), mvc([], [mark])], [mvc([], [mark]), mvc([mark], [])]]) assert.deepEqual(verdicts('Orders.cs', old, mark.trim(), now).map(hit => hit.label ?? null), [null])
  all([['A.cs', rows('public class A', '{', '    «[Obsolete]»', '    public int Fee(int total)', '    {', '        return Sum();', '    }', '}'), 'int total', 'int points', READ, AGAIN], ['a.css', rows('@media (max-width: 600px) {', '  «.menu {»', '    display: none;', '  }', '}', '@media (max-width: 900px) {', '  .menu {', '    display: none;', '  }', '}'), '900', '1200', FINE, KEPT]])
})

test('files of other kinds are read entry by entry as well', () => {
  const project = rows('<Project>', '  <PropertyGroup>', '    «<Level>4</Level>»', '  </PropertyGroup>', '  <ItemGroup>', '    <None Include="a" />', '  </ItemGroup>', '</Project>')
  all([
    ...['Shop.vcxproj', 'Shop.sqlproj', 'Shop.pubxml', 'Shop.runsettings', 'a.xsd', 'logo.svg'].map(path => [path, project, '"a"', '"b"', FINE, KEPT]), ['fees.feature', rows('Feature: Fees', '', '  Scenario: member', '    «Then it is free»', '', '  Scenario: guest', '    Then it costs 550'), '550', '600', FINE, KEPT], ['fees.feature', rows('Feature: Fees', '', '  Scenario: member', '    Given a member', '    «Then it is free»'), 'a member', 'a guest', READ, KEPT],
    // A list such as .gitignore holds no steps of a statement, and neither does a script of the shell.
    ...['.gitignore', '.dockerignore', '.github/CODEOWNERS'].map(path => [path, rows('dist', '*.log', '«.env»'), '*.log', '*.tmp', FINE, KEPT]), ['a.sh', rows('cd app', '«.venv/bin/python run.py»'), 'cd app', 'cd web', FINE, KEPT],
    // The names of the columns decide about every row.
    ['fees.csv', rows('kind,free', '«member,5000»', 'guest,8000'), 'kind,free', 'kind,fee', READ, KEPT], ['fees.csv', rows('kind,free', '«member,5000»', 'guest,8000'), 'guest,8000', 'guest,9000', FINE, KEPT], ['fees.html', rows('<table>', '  <tr>', '    <th>free</th>', '  </tr>', '  <tr>', '    «<td>5000</td>»', '  </tr>', '</table>'), '<th>free', '<th>fee', READ, KEPT], ['fees.html', rows('<table>', '  <tr>', '    <td>1</td>', '  </tr>', '  <tr>', '    «<td>5000</td>»', '  </tr>', '</table>'), '<td>1', '<td>2', FINE, KEPT]
  ])
})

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
  // The difference may come late.
  const fees = (own, n) => rows('Fee(', ...many(n, i => `    a${i}=1,`), '    kind="a",', ')', 'Fee(', '    «a0=1,»', ...many(n - 1, i => `    a${i + 1}=1,`), `    kind="${own}",`, ')')
  all([
    ['a.py', fees('b', 2), '"b"', '"c"', READ, AGAIN], ['a.py', fees('b', 14), '"b"', '"c"', READ, AGAIN], ['a.py', fees('b', 45), '"b"', '"c"', READ, AGAIN], ['a.ini', rows('[job]', 'a=1', 'b=2', 'c=3', '[job]', 'a=1', '«b=2»', 'c=4'), 'c=4', 'c=5', READ, AGAIN],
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
    ['a.html', rows('<label for="name">Name</label>', '«<input id="name">»'), 'Name<', 'Your name<', READ, AGAIN], ['a.html', rows('<form>', '  <label for="mail">Mail</label>', '  <input id="mail">', '  «<button type="submit">Send</button>»', '</form>'), '>Mail', '>Address', FINE, KEPT], ['a.tsx', component, 'Fees', 'Costs', READ, AGAIN], ['a.tsx', component, 'kind="a"', 'kind="b"', READ, KEPT],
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
    // Two links, and two rules of a style on one line each, are no paragraph.
    ['a.html', rows('<nav>', '  «<a href="/a">A</a>»', '  <a href="/b">B</a>', '</nav>'), '"/b"', '"/c"', FINE, KEPT], ['a.html', rows('<style>', '«.a { x: 1 }»', '.b { x: 1 }', '</style>'), '.b', '.c', FINE, KEPT],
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
    // The first line of an entry, and what switches the entry on. Another entry and another document have their own.
    ['flags.yml', rows('flags:', '  - «name: free»', '    enabled: true', '  - name: gift', '    enabled: true').replace('- «name: free»', '«- name: free»'), 'enabled: true\n  - name: gift', 'enabled: false\n  - name: gift', READ, AGAIN], ['ci.yml', rows('steps:', "  - if: os == 'a'", '    run: ./lint.sh', '  - run: npm test', '  «- run: ./deploy.sh»'), "'a'", "'b'", FINE, KEPT], ['rbac.yml', rows('kind: Role', 'metadata:', '  name: a', 'rules:', '- verbs: ["get"]', '---', 'kind: Role', 'metadata:', '  «name: b»', 'rules:', '- verbs: ["list"]'), '"get"', '"watch"', FINE, KEPT],
    // The brace below "= new()" opens the list and is no entry of it.
    ['A.cs', rows('class A', '{', '    static readonly Dictionary<string, int> Fees = new()', '    {', '        ["guest"] = 550,', '        «["member"] = 0,»', '    };', '}'), '550', '600', FINE, KEPT], ['fees.ps1', rows('$fees = @{', '  guest = 550', '  «member = 0»', '}'), '550', '600', FINE, KEPT], ['fees.ps1', rows('$fees = @(', "  'guest'", "  «'member'»", ')'), 'guest', 'staff', FINE, KEPT],
    // The last line of a list without any heads, when the one above it goes away
    ...['a.properties', 'a.yml'].map(path => [path, rows('alpha: 1', 'bravo: 2', 'carol: 3', '«delta: 4»'), 'carol: 3\n', '', FINE, KEPT]),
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
    ['view.xaml', rows('<Grid>', '  <StackPanel>', '    «<TextBlock Text="x" />»', '    <Button Text="y" />', '  </StackPanel>', '</Grid>'), '"y"', '"z"', FINE, KEPT], ['Cart.vue', rows('<template>', '  <p>{{ fee }}</p>', '</template>', '<script>', '  function fee() {', '    «return 0»', '  }', '  function tax() {', '    return 1', '  }', '</script>'), 'return 1', 'return 2', FINE, KEPT],
    ['deploy.ps1', rows('if ($Env -eq "dev") {', '    Write-Host "dev"', '}', 'else {', '    «Publish-Shop»', '}'), 'Write-Host "dev"', 'Write-Host "no"', READ, KEPT], ['deploy.ps1', rows('if ($Env -eq "dev") {', '    Write-Host "dev"', '}', 'else {', '    «Publish-Shop»', '}'), '-eq "dev"', '-eq "test"', READ, AGAIN],
    ['requirements.txt', rows('Django==4.2.7', '«requests==2.31.0»', 'pytz==2023.3'), 'Django==4.2.7', 'Django==4.2.8', FINE, KEPT], ['requirements/base.txt', rows('Django==4.2.7', '«requests==2.31.0»'), 'Django==4.2.7', 'Django==4.2.8', FINE, KEPT], ['CMakeLists.txt', rows('add_library(a a.c)', '«add_library(b b.c)»'), 'a.c', 'c.c', FINE, KEPT], ['robots.txt', rows('User-agent: *', 'Disallow: /a', '«Disallow: /b»'), '/a', '/c', FINE, KEPT],
    ['spec/fee_spec.rb', rows('RSpec.describe Fee do', "  it 'is free' do", '    «expect(fee).to eq 0»', '  end', '', "  it 'costs' do", '    expect(fee).to eq 550', '  end', 'end'), '550', '600', FINE, KEPT], ['Vagrantfile', rows("Vagrant.configure('2') do |config|", '  «config.vm.box = "a"»', '  config.vm.hostname = "b"', 'end'), '"b"', '"c"', FINE, KEPT]
  ])
})

test('a name may stand behind the word that begins a block, and another list may use the same one', () => {
  const lists = rows('Alpha:', '- id: 1', '  «uses: mailer»', '  note: x', 'Bravo:', '- id: 1', '  uses: mailer', '  note: z'), folders = rows('<Directory "/a">', '    «Options None»', '    Require all granted', '</Directory>', '<Directory "/b">', '    Options None', '    Require all denied', '</Directory>'), sinks = rows('<match shop.a>', '  @type file', '  «path /var/log/x»', '</match>', '<match shop.b>', '  @type file', '  path /var/log/x', '</match>')
  // A line of two letters, as "ok", stands in many blocks sooner or later.
  const page = name => ['<div>', `  <h2>${name}</h2>`, ...many(12, i => `  <p>${i}</p>`)], html = rows('<body>', ...page('a'), '  ok', '  «<b>x</b>»', '</div>', ...page('b'), '  <b>x</b>', '</div>', '</body>')
  all([
    ['a.yml', lists, 'note: x', 'note: y', READ, KEPT], ['a.yml', lists, 'Alpha:', 'Delta:', READ, AGAIN], ['httpd.conf', folders, 'granted', 'denied', READ, KEPT], ['httpd.conf', folders, '"/a"', '"/c"', READ, AGAIN], ['httpd.conf', folders, '"/b"', '"/c"', FINE, KEPT], ['httpd.conf', folders, '<Directory "/a">\n    Options None\n    Require all granted\n</Directory>\n', '', READ, AGAIN],
    ['fluent.conf', sinks, 'shop.a', 'shop.c', READ, AGAIN], ['fluent.conf', sinks, '<match shop.a>\n  @type file\n  path /var/log/x\n</match>\n', '', READ, AGAIN], ['a.html', html, '  <b>x</b>\n</div>\n</body>', '  ok\n  <b>x</b>\n</div>\n</body>', FINE, KEPT]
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

test('a job that is suspended, a step that waits for somebody, a unit and a prefix of properties have conditions of their own', () => {
  const props = rows('mail.enabled=true', '«mail.host=smtp1.example.net»', 'db.enabled=true', 'db.host=db1'), cron = rows('kind: CronJob', 'metadata:', '  name: fee', 'spec:', '  suspend: false', '  schedule: "0 3 * * *"', '  jobTemplate:', '    spec:', '      «image: fee:1»')
  const steps = rows('steps:', '- step:', '    name: Deploy', '    trigger: manual', '    script:', '    - «./deploy.sh»', '- step:', '    name: Test', '    trigger: automatic', '    script:', '    - ./test.sh'), unit = rows('[Unit]', 'Description=Fee', 'ConditionPathExists=/opt/fee', '', '[Service]', '«ExecStart=/opt/fee/run»', 'Restart=always')
  all([
    ['application.properties', props, 'mail.enabled=true', 'mail.enabled=false', READ, AGAIN], ['application.properties', props, 'db.enabled=true', 'db.enabled=false', FINE, KEPT], ['application.properties', props, 'db.host=db1', 'db.host=db2', FINE, KEPT], ['cron.yaml', cron, 'suspend: false', 'suspend: true', READ, AGAIN], ['cron.yaml', cron, '"0 3', '"0 4', FINE, KEPT],
    ['bitbucket-pipelines.yml', steps, 'trigger: manual', 'trigger: other', READ, AGAIN], ['bitbucket-pipelines.yml', steps, 'trigger: automatic', 'trigger: other', FINE, KEPT], ['fee.service', unit, 'ists=/opt/fee', 'ists=/opt/fee2', READ, AGAIN], ['fee.service', unit, 'Restart=always', 'Restart=no', FINE, KEPT], ['fee.service', unit, 'Description=Fee', 'Description=Fees', FINE, KEPT]
  ])
})

test('a switch in a name with dots decides about the names that begin like it, in every kind of settings', () => {
  const elastic = (first, second) => rows('cluster.name: shop', 'xpack.security.enabled: true', first, second), two = rows('mail.enabled=true', 'mail.active=true', '«mail.host=smtp1»'), note = rows('mail.enabled=true', '«# the host of mails»', 'mail.host=smtp1')
  all([
    ['elasticsearch.yml', elastic('«xpack.security.http.ssl.mode: full»', 'network.host: 0.0.0.0'), 'enabled: true', 'enabled: false', READ, AGAIN], ['elasticsearch.yml', elastic('xpack.security.http.ssl.mode: full', '«network.host: 0.0.0.0»'), 'enabled: true', 'enabled: false', FINE, KEPT], ['php.ini', rows('[opcache]', 'opcache.enable=1', '«opcache.memory=128»'), 'enable=1', 'enable=0', READ, AGAIN],
    ['application.properties', two, 'mail.enabled=true', 'mail.enabled=false', READ, AGAIN], ['application.properties', two, 'mail.active=true', 'mail.active=false', READ, AGAIN], ['application.properties', note, 'smtp1', 'smtp2', FINE, KEPT],
    // Only a unit of systemd has such names for its conditions. The next section and the lines above the first one are apart. In a program the line itself tells of it.
    ['src/a.js', rows('const mail = {', '  enabled: true,', "  «host: 'smtp1',»", '}'), 'enabled: true', 'enabled: false', READ, KEPT],
    ['app.ini', rows('[mail]', 'ConditionMode=1', '«host=smtp1»'), 'Mode=1', 'Mode=2', FINE, KEPT], ['app.ini', rows('[mail]', '«host=smtp1»', '[db]', 'enabled=1'), 'enabled=1', 'enabled=0', FINE, KEPT], ['app.ini', rows('enabled=1', '[mail]', '«host=smtp1»'), 'enabled=1', 'enabled=0', FINE, KEPT], ['app.ini', rows('[mail]', '«host=smtp1»', 'enabled=1', '[db]', 'host=db1'), 'enabled=1', 'enabled=0', READ, AGAIN]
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
