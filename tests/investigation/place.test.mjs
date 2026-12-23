// Whether a quotation still means the same after the file around it was edited.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { commentsIn } from '../../plugins/investigation/references/scripts/ledger/comments.mjs'
import { compare, describe } from '../../plugins/investigation/references/scripts/ledger/place.mjs'

const lineOf = (text, word) => text.split('\n').findIndex(line => line.includes(word)) + 1
// Quote the line with the word, edit the file, and look for the quotation again.
function look(path, text, word, edit, size = 1) {
  const lines = text.split('\n'), from = lineOf(text, word), range = [from, from + size - 1], excerpt = lines.slice(from - 1, from - 1 + size).join('\n')
  const now = edit(text)
  assert.notEqual(now, text, `${path}: the edit does nothing`)
  return compare({ lines: range, excerpt, ...describe(path, lines, lines, range, excerpt) }, path, Buffer.from(now), null)
}
const says = (rows, state, note) => { for (const [path, text, word, edit, size] of rows) { const found = look(path, text, word, edit, size); assert.equal(found.state, state, `${path} ${edit}: ${JSON.stringify(found)}`); if (note) assert.match(found.note ?? '', note, `${path} ${edit}`) } }
const put = (before, line) => text => text.replace(before, line + '\n' + before)

const cs = 'namespace Shop\n{\n    [Service]\n    public class Shipping\n    {\n        [HttpGet]\n        public decimal Fee(decimal total, bool member)\n        {\n            var tax = GetTax();\n            var sum = total * tax;\n            var rate = GetRate(sum);\n            Log(sum, rate);\n            Audit(sum, rate);\n            return sum >= 5000m ? 0m : 550m;\n        }\n\n        public decimal Other(decimal total)\n        {\n            var other = total;\n            return other;\n        }\n    }\n}\n'
const js = 'export default {\n  methods: {\n    fee(member, total) {\n      if (member) {\n        log("member")\n        audit(member)\n        notify(member)\n        return 0\n      } else {\n        return 550\n      }\n    },\n    other(member) {\n      return member\n    }\n  }\n}\n'
const py = 'class Shipping:\n    @cached\n    def fee(self, member, total):\n        if member:\n            log("member")\n            audit(member)\n            notify(member)\n            return 0\n        else:\n            return 550\n\n    def other(self):\n        return 1\n'
const vue = '<template>\n  <div class="cart">\n    <p v-if="member">\n      <b>a</b>\n      <b>b</b>\n      <b>c</b>\n    </p>\n    <p v-else>\n      <b>550 yen</b>\n    </p>\n    <p>\n      <i>other</i>\n    </p>\n  </div>\n</template>\n<script>\nexport default {\n  computed: {\n    fee() {\n      const base = 1\n      return base + 9000\n    }\n  }\n}\n</script>\n'
const toml = '[production]\nhost = "db1"\nport = 5432\ntimeout = 30\nretry = 3\nfree_limit = 5000\n\n[staging]\nhost = "db2"\n'
const yml = 'on:\n  push:\njobs:\n  deploy:\n    runs-on: ubuntu-latest\n    timeout-minutes: 30\n    steps:\n      - name: Setup\n        uses: actions/setup-node@v4\n      - name: Deploy\n        run: ./deploy.sh production\n  test:\n    runs-on: ubuntu-latest\n'
const sql = 'CREATE PROCEDURE GetFee @member bit AS\nBEGIN\nSET NOCOUNT ON\nDECLARE @a int\nDECLARE @b int\nDECLARE @c int\nSELECT 550 AS fee FROM fees\nEND\nGO\nCREATE PROCEDURE Other AS\nSELECT 1\nGO\n'
const md = '# Shipping\n\n## Free\n\nMembers and guests differ.\n\nDetails follow.\n\nFree from 5,000 yen.\n\n## Other\n\nSomething else.\n'
const xml = '<configuration>\n  <appSettings>\n    <add key="A" value="1" />\n    <add key="FreeLimit" value="5000" />\n    <add key="B" value="2" />\n  </appSettings>\n</configuration>\n'
const sh = '#!/bin/sh\nset -e\necho one\necho two\necho three\n./deploy.sh production\n'

test('what else decides the meaning of a quoted line is told when it changes', () => says([
  // An earlier way out, another condition above "else", a mark on the method, a line that prepares the value.
  ['a.cs', cs, '5000m', put('            var tax', '            if (Campaign.IsActive) return 0m;')], ['a.cs', cs, '5000m', put('        public decimal Fee', '        [Authorize]')], ['a.cs', cs, '5000m', text => text.replace('total * tax', 'total')],
  ['a.cs', cs, '5000m', text => text.replace('class Shipping', 'class OldShipping')], ['a.cs', cs, '5000m', put('    public class', '    [Obsolete]')], ['a.cs', cs, 'public class', put('    public class', '    [Obsolete]')],
  ['a.js', js, '550', text => text.replace('if (member) {', 'if (member && total > 3000) {')], ['a.py', py, '550', text => text.replace('if member:', 'if member and total > 3000:')], ['a.py', py, '550', text => text.replace('    @cached\n', '    @disabled\n')],
  ['a.vue', vue, '550', text => text.replace('v-if="member"', 'v-if="member && total > 3000"')], ['a.vue', vue, '9000', text => text.replace('base = 1', 'base = 2')], ['a.vue', vue, '550', text => text.replace('<p v-else>', '<p v-else hidden>')],
  // Settings under another head, beside another condition, or in a document under another heading.
  ['a.toml', toml, 'free_limit', text => text.replace('[production]', '[old]') + '\n[production]\nfree_limit = 3000\n'], ['a.yml', yml, 'deploy.sh', text => text.replace('    runs-on', '    if: false\n    runs-on')], ['a.yml', yml, 'deploy.sh', text => text.replace('        run:', '        if: github.ref\n        run:')], ['a.yml', yml, '- name: Deploy', text => text.replace('        run:', '        if: github.ref\n        run:')],
  ['a.config', xml, 'FreeLimit', text => text.replace('<appSettings>', '<appSettings-old>')], ['a.sql', sql, '550', text => text.replace('GetFee', 'GetFee_old') + 'CREATE PROCEDURE GetFee AS\nSELECT 0 AS fee\n'],
  ['a.md', md, '5,000', text => text.replace('## Free', '## No longer valid')], ['a.md', md, '5,000', text => text.replace('# Shipping', '# Shipping until 2020')], ['a.md', md, '5,000', text => text.replace('Members and guests differ.', 'Members only.')],
  // The first lines of a script decide whether the rest runs.
  ['a.sh', sh, 'deploy.sh', put('echo one', '[ -z "$CI" ] || exit 0\nexit 0')], ['a.bat', '@echo off\necho one\necho two\necho three\necho four\ncall deploy.cmd\n', 'deploy.cmd', put('echo one', 'if "%CI%"=="" goto :eof')]
], 'around'))

test('what does not concern a quoted line is not held against it', () => {
  says([
    ['a.cs', cs, '5000m', text => text.replace('var other = total;', 'var other = total * 2;')], ['a.js', js, '550', text => text.replace('return member\n', 'return !member\n')], ['a.py', py, '550', text => text.replace('return 1', 'return 2')], ['a.vue', vue, '550', text => text.replace('<i>other</i>', '<i>new</i>')], ['a.vue', vue, '9000', text => text.replace('<i>other</i>', '<i>new</i>')],
    ['a.toml', toml, 'free_limit', text => text.replace('port = 5432', 'port = 5433')], ['a.toml', toml, 'free_limit', text => text.replace('"db2"', '"db3"')], ['a.yml', yml, 'deploy.sh', text => text.replace('setup-node@v4', 'setup-node@v5')], ['a.config', xml, 'FreeLimit', text => text.replace('value="2"', 'value="3"')], ['a.sql', sql, '550', text => text.replace('SELECT 1', 'SELECT 2')], ['a.md', md, '5,000', text => text.replace('Something else.', 'Something new.')]
  ], 'same')
  assert.equal(look('a.cs', cs, '5000m', text => text.replace('var other = total;', 'var other = 1;')).elsewhere, true)
  // Blank lines, comments and spaces at the end of a line say nothing.
  says([['a.cs', cs, '5000m', put('            return sum', '')], ['a.cs', cs, '5000m', put('            return sum', '            // the limit')], ['a.cs', cs, '5000m', put('            var tax', '\n\n            /* rate */')], ['a.py', py, '550', put('            return 550', '            # guests')], ['a.sql', sql, '550', put('SELECT 550', '-- guests')]], 'moved')
  assert.equal(look('a.cs', cs, '5000m', put('            var tax', '            // note')).elsewhere, undefined)
  says([['a.py', py.replace('return 550', 'return 550  '), '550', text => text.replace('550  ', '550')], ['a.yml', yml.replace('production', 'production '), 'deploy.sh', text => text.replace('production ', 'production')]], 'spaces')
  says([['a.py', py, '550', text => text.replace('            return 550', '        return 550')]], 'changed', /indentation/)
})

test('one of several equal lines is known by its neighbours, also after lines came between them', () => {
  const twice = 'class A {\n  void One() {\n    var a = Load(1);\n    Save(a);\n    Close();\n  }\n  void Two() {\n    var b = Load(2);\n    Save(a);\n    Finish();\n  }\n}\n', second = { lines: [9, 9], excerpt: '    Save(a);', ...describe('a.cs', twice.split('\n'), twice.split('\n'), [9, 9], '    Save(a);') }
  const now = text => compare(second, 'a.cs', Buffer.from(text), null)
  assert.deepEqual([now(twice.replace('    var b', '\n    // two\n    var b')).state, now(twice.replace('    var b', '\n    // two\n    var b')).lines], ['moved', [11, 11]])
  assert.deepEqual([now(twice.replace('    Finish', '    Check(b);\n    Finish')).state, now(twice.replace('    Finish', '    Check(b);\n    Finish')).lines], ['around', [9, 9]])
  // It was taken away or replaced, and the other one must not stand in for it. Not even when a third one appears.
  for (const text of [twice.replace('Load(2);\n    Save(a);', 'Load(2);'), twice.replace('Load(2);\n    Save(a);', 'Load(2);\n    Save(b);'), twice.replace('Load(2);\n    Save(a);', 'Load(2);\n    Save(b);').replace('Close();', 'Close();\n    Save(a);')]) assert.ok(['changed', 'ambiguous'].includes(now(text).state), JSON.stringify(now(text)))
})

test('a page that is commented out is noticed in every kind of template', () => {
  const page = '<div>\n  <p>one</p>\n  <p>two</p>\n  <p class="fee">550 yen</p>\n</div>\n', wrap = (open, close) => text => text.replace('  <p>one', `  ${open}\n  <p>one`).replace('yen</p>\n', `yen</p>\n  ${close}\n`)
  says([['a.html', page, '550', wrap('<!--', '-->')], ['a.php', page, '550', wrap('<!--', '-->')], ['a.jsp', page, '550', wrap('<%--', '--%>')], ['a.blade.php', page, '550', wrap('{{--', '--}}')], ['a.html.erb', page, '550', wrap('<!--', '-->')], ['a.tf', 'resource "x" "y" {\n  size = "t3"\n}\n', 't3', text => `/*\n${text}*/\n`]], 'changed', /inside a comment/)
  assert.equal(commentsIn('a.html', page.split('\n')).size, 0)
})
