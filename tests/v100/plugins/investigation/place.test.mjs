// Whether a quotation still means the same after the file around it was edited.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { commentsIn } from '../../../../distributions/claude-code/investigation/scripts/ledger/comments.mjs'
import { compare, describe, place } from '../../../../distributions/claude-code/investigation/scripts/ledger/place.mjs'
import { inTime, worked } from '../../support/clock.mjs'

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

const cs = 'using System;\n\nnamespace Shop\n{\n    [Service]\n    public class Shipping\n    {\n        private const int Days = 14;\n\n        [HttpGet]\n        public decimal Fee(decimal total, bool member)\n        {\n            var tax = GetTax();\n            var sum = total * tax;\n            var rate = GetRate(sum);\n            Log(sum, rate);\n            Audit(sum, rate);\n            return sum >= 5000m ? 0m : 550m;\n        }\n\n        public decimal Other(decimal total)\n        {\n            var other = total;\n            return other;\n        }\n    }\n}\n'
const js = 'export default {\n  methods: {\n    fee(member, total) {\n      if (member) {\n        log("member")\n        audit(member)\n        notify(member)\n        return 0\n      } else {\n        return 550\n      }\n    },\n    other(member) {\n      return member\n    }\n  }\n}\n'
const py = 'class Shipping:\n    @cached\n    def fee(self, member, total):\n        if member:\n            log("member")\n            audit(member)\n            notify(member)\n            return 0\n        else:\n            return 550\n\n    def other(self):\n        return 1\n'
const vue = '<template>\n  <div class="cart">\n    <p v-if="member">\n      <b>a</b>\n      <b>b</b>\n      <b>c</b>\n    </p>\n    <p v-else>\n      <b>550 yen</b>\n    </p>\n    <p>\n      <i>other</i>\n    </p>\n  </div>\n</template>\n<script>\nexport default {\n  computed: {\n    fee() {\n      const base = 1\n      return base + 9000\n    }\n  }\n}\n</script>\n'
const toml = '[production]\nhost = "db1"\nport = 5432\ntimeout = 30\nretry = 3\nfree_limit = 5000\n\n[staging]\nhost = "db2"\n'
const yml = 'on:\n  push:\njobs:\n  deploy:\n    runs-on: ubuntu-latest\n    timeout-minutes: 30\n    steps:\n      - name: Setup\n        uses: actions/setup-node@v4\n      - name: Deploy\n        run: ./deploy.sh production\n  test:\n    runs-on: ubuntu-latest\n'
const sql = 'CREATE PROCEDURE GetFee @member bit AS\nBEGIN\nSET NOCOUNT ON\nDECLARE @a int\nDECLARE @b int\nDECLARE @c int\nSELECT 550 AS fee FROM fees\nEND\nGO\nCREATE PROCEDURE Other AS\nSELECT 1\nGO\n'
const md = '# Shipping\n\n## Free\n\nMembers and guests differ.\n\nDetails follow.\n\nFree from 5,000 yen.\n\n## Other\n\nSomething else.\n'
const xml = '<configuration>\n  <appSettings>\n    <add key="A" value="1" />\n    <add key="FreeLimit" value="5000" />\n    <add key="B" value="2" />\n  </appSettings>\n</configuration>\n'
const sh = '#!/bin/sh\nset -e\necho one\necho two\necho three\n./deploy.sh production\n'

// A section of settings has no depth, and still its lines belong together.
test('a whole section that went to another place in its file has only moved', () => {
  const parts = {
    'a.toml': ['[report]\ntimeout = "30"\nenabled = "true"\nlevel = "info"', '[total]\nenabled = "true"\npath = "/data/total"', '[mail]\nqueue = "default"\nport = "1433"', '[tax]\nretry = "3"\nqueue = "default"'], 'a.ini': ['[close]\nretry = 3\nhost = db\nport = 1433', '[total]\ntimeout = 30\nlevel = info', '[export]\nqueue = default\nhost = db\nenabled = true', '[tax]\nhost = db\nretry = 3'],
    'a.md': ['## Close\n\nIt retries.\n\nIt returns 0.', '## Total\n\nIt adds up.\n\nIt returns 0.', '## Export\n\nIt writes a file.\n\nIt retries.', '## Tax\n\nIt returns 0.']
  }, order = (path, list) => list.map(i => parts[path][i]).join('\n\n') + '\n'
  const move = (path, word, list, size) => [path, order(path, [0, 1, 2, 3]), word, () => order(path, list), size]
  says([move('a.toml', '/data/total', [0, 2, 3, 1]), move('a.ini', '[export]', [2, 0, 1, 3], 2), move('a.ini', 'enabled', [0, 1, 3, 2]), move('a.md', '## Tax', [3, 0, 1, 2])], 'moved')
  // The same words in another section are not simply the quoted ones.
  says([['a.ini', order('a.ini', [0, 1, 2, 3]), 'enabled', text => text.replace('enabled = true\n', '').replace('level = info', 'level = info\nenabled = true')]], 'around')
})

// A quotation whose value is hidden looks like its neighbours. The seal tells which one it was: here the line `original`.
test('the seal finds a line with a hidden value, unless another value stands in its old place', () => {
  const head = ['first: a', 'second: b', 'third: c'], tail = ['fourth: d', 'fifth: e', 'sixth: f'], key = 'key: ****', text = [...head, key, ...tail], item = { lines: [4, 4], excerpt: key, ...describe('a.yml', text, text, [4, 4], key) }, found = (lines, original) => { const { state, lines: at } = place(lines, item, start => start === original); return [state, at?.[0]] }
  const other = n => Array.from({ length: n }, (_, i) => `other${i}: ${i}`)
  // The same line went to another place, and another value came into the old one.
  assert.deepEqual(found([...text, ...other(4), key], 12), ['same', 4])
  // Nothing of the old neighbours is left. Then only the seal can tell, and it does.
  assert.deepEqual(found([...other(1), key, ...other(5), key, ...other(2)], 8), ['moved', 8]); assert.notEqual(found([...other(1), key, ...other(5), key, ...other(2)], 0)[0], 'moved')
  // The line itself has moved with all of its neighbours.
  assert.deepEqual(found([...other(3), ...text, key], 7), ['moved', 7])
})

test('a function that nobody touched has moved at most, whatever is put in or taken away beside it', () => {
  const tax = '(total) {\n  // of one order\n  if (total < 0) {\n    throw new Error("total")\n  }\n  const rate = 0.1\n  return Math.floor(total * rate)\n}\n'
  const files = {
    'a.py': ['import os\n\n\n', 'def join(*args):\n    return os.path.join(*args)\n\n\n', 'def fee(total, member):\n    if member:\n        return 0\n    return 0 if total >= 8000 else 550\n', '\n\nclass Cart:\n    rows = []\n', 'def tax(total):\n    if total < 0:\n        raise ValueError("total")\n    rate = 0.1\n    net = total * rate\n    return int(net)\n\n\n', '    return 0 if', '    return 1 if'],
    'a.js': ['import os from "node:os"\n\n', 'function join(...args) {\n  return args.join("/")\n}\n\n', 'function fee(total, member) {\n  if (member) return 0\n  return total >= 8000 ? 0 : 550\n}\n', '\nexport class Cart {\n  rows = []\n}\n', 'function tax' + tax + '\n', '>= 8000', '>= 9000'],
    'a.cs': ['namespace Shop\n{\n    public class Shipping\n    {\n', '        public string Join(string a)\n        {\n            return a;\n        }\n\n', '        public decimal Fee(decimal total, bool member)\n        {\n            if (member) return 0;\n            return total >= 8000 ? 0 : 550;\n        }\n', '\n        public int Rows;\n    }\n}\n', '        public decimal Tax' + tax.replace(/^/gm, '        ').trimStart() + '\n', '>= 8000', '>= 9000']
  }
  for (const [path, [head, first, fee, tail, more, from, to]] of Object.entries(files)) {
    const text = head + first + fee + tail, size = fee.trimEnd().split('\n').length, word = /\S.*[fF]ee.*/.exec(fee)[0], state = (now, count = size, of = word) => look(path, text, of, () => now, count).state
    for (const now of [head + first + more + fee + tail, head + fee + tail, head + first + fee + '\n' + more + tail, head + more + fee + tail, head + more + more.replaceAll('tax', 'vat').replaceAll('Tax', 'Vat') + first + fee + tail]) assert.equal(state(now), now.startsWith(head + first + fee) ? 'same' : 'moved', path + '\n' + now)
    // It is another one once a word in it changed, wherever it stands. A copy beside it takes nothing away from the one that stayed.
    for (const now of [head + first + more + fee.replace(from, to) + tail, head + first + more + tail]) assert.equal(state(now), 'changed', path + '\n' + now); assert.notEqual(state(head + first + fee + '\n' + fee + tail), 'moved')
    // It went to the other end, and its old neighbours stand together now. In a function or as a whole one, the same surroundings show that it is the same.
    const others = ['One', 'Two', 'Three'].map(name => more.replaceAll('tax', name).replaceAll('Tax', name)).join(''); assert.equal(state(head + fee + '\n' + others + first + tail), 'moved', path)
    // One line of it, with the new function right above
    assert.equal(state(head + first + more + fee + tail, 1), 'moved', path)
  }
  // The other half of a list: here nothing but the neighbours tells the place, and those of one side stayed with the line.
  const list = n => Array.from({ length: 6 }, (_, i) => `${n}${i} = ${i}\n`).join(''); assert.equal(look('a.properties', list('a') + 'limit = 5000\n' + list('b'), 'limit', text => text.replace('limit', list('new') + list('more') + 'limit')).state, 'moved')
  assert.equal(look('a.properties', list('a') + 'limit = 5000\n' + list('b') + list('c'), 'limit', text => text.replace('limit = 5000', 'limit = 8000') + 'limit = 5000\n').state, 'changed')
  // In a list without heads the surroundings are the same everywhere.
  assert.equal(look('a.properties', list('a') + 'limit = 5000\n' + list('b'), 'limit', () => list('a') + list('b') + list('c') + list('d') + 'limit = 5000\n').state, 'changed')
  // Of two procedures with the same words the one that stayed is meant.
  const procedure = (name, n) => `CREATE PROCEDURE ${name} @total INT AS\nBEGIN\n  SELECT ${n};\n  SELECT total FROM ${name};\nEND;\nGO\n\n`, procedures = names => names.map((name, i) => procedure(name, name.length)).join(''); assert.notEqual(look('a.sql', procedures(['Load', 'Count', 'Send', 'Check']), 'SELECT 5', () => procedures(['Load', 'Count', 'Count', 'Send', 'Check']), 4).state, 'moved')
  const state = (text, now) => look('a.properties', text, 'limit', () => now).state, limit = 'limit = 5000\n', one = list('a') + limit + list('b')
  // Somebody has copied the line as well, or one of two is gone. Then the new lines beside it do not tell enough.
  assert.equal(state(one, list('a') + list('new') + list('more') + limit + list('b') + limit), 'changed'); assert.equal(state(one + list('c') + limit + list('d'), list('a') + list('new') + list('more') + limit + list('b') + list('c') + list('d')), 'changed')
  // Both sides stand around another value, and one line of them came along with the old one.
  assert.equal(state(one, list('a') + 'limit = 8000\n' + list('b') + 'a5 = 5\n' + limit), 'changed')
})

test('a line that was taken away here and added to a similar block elsewhere has not moved there', () => {
  const block = (name, retry, line = []) => [name + ':', '  host: db.internal', '  port: 1433', ...line, '  timeout: 30', '  retry: ' + retry], free = '  free: 5000', other = Array.from({ length: 14 }, (_, i) => `other${i}: ${i}`)
  const text = [...block('production', 3, [free]), ...other, ...block('staging', 4)], item = { lines: [4, 4], excerpt: free, ...describe('a.yml', text, text, [4, 4], free) }
  assert.notEqual(place([...block('production', 3), ...other, ...block('staging', 4, [free])], item).state, 'moved')
  // With the whole block it has.
  const moved = place([...other, ...block('production', 3, [free]), ...block('staging', 4)], item); assert.deepEqual([moved.state, moved.lines[0]], ['moved', 18])
})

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
  // A field stands alone in its class, a branch in its page, and a setting beside the switch of its section.
  ['a.cs', cs, 'Days', put('        private const', '        [Obsolete]')], ['a.cs', cs, 'Days', put('    public class', '    [Obsolete]')], ['a.vue', '<div>\n  <p v-if="a">0</p>\n  <p v-else>550</p>\n</div>\n', '550', text => text.replace('v-if="a"', 'v-if="b"')], ['a.blade.php', '<div>\n  @if(a)\n    <p>0</p>\n  @else\n    <p>550</p>\n  @endif\n</div>\n', '550', text => text.replace('@if(a)', '@if(b)')], ['a.svelte', '<script>\nfunction fee() {\n  let base = 1\n  return base + 550\n}\n</script>\n', '550', text => text.replace('base = 1', 'base = 2')],
  ['a.toml', toml, 'free_limit', put('port = 5432', 'enabled = false')], ['a.yml', 'limit: 5000\n', 'limit', text => 'enabled: false\n' + text], ['a.toml', 'limit = 5000\n', 'limit', text => 'enabled = false\n' + text], ['a.yml', 'shop:\n  # note\n\n  limit: 5000\n', 'limit', put('  # note', '  when: never')], ['a.json', '{\n  "shop": {\n    "limit": 5000\n  }\n}\n', 'limit', put('    "limit"', '    "enabled": false,')], ['a.config', xml, 'FreeLimit', put('    <add key="A"', '    <enabled>false</enabled>')],
  // A part of the section, and the other branch of the same condition.
  ['a.md', md.replace('## Other', '### Exceptions\n\nNot on islands.\n\n## Other'), '5,000', text => text.replace('Not on islands.', 'Not in winter.')], ['a.js', 'if (member) {\n  setFee(0)\n  log(member)\n} else {\n  setFee(550)\n}\n', 'setFee(0)', text => text.replace('setFee(550)', 'setFee(0, 1)')],
  // The first lines of a script decide whether the rest runs.
  ['a.py', 'import sys\nif ready:\n    log()\n    deploy(5000)\n', '5000', put('if ready', 'sys.exit(1)')], ['a.js', 'load()\nlog()\ncheck()\nrun(5000)\n', '5000', put('load()', 'process.exit()')],
  ['a.sh', sh, 'deploy.sh', put('echo one', '[ -z "$CI" ] || exit 0\nexit 0')], ['a.bat', '@echo off\necho one\necho two\necho three\necho four\ncall deploy.cmd\n', 'deploy.cmd', put('echo one', 'if "%CI%"=="" goto :eof')]
], 'around'))

test('what does not concern a quoted line is not held against it', () => {
  says([
    ['a.cs', cs, '5000m', text => text.replace('var other = total;', 'var other = total * 2;')], ['a.js', js, '550', text => text.replace('return member\n', 'return !member\n')], ['a.py', py, '550', text => text.replace('return 1', 'return 2')], ['a.vue', vue, '550', text => text.replace('<i>other</i>', '<i>new</i>')], ['a.vue', vue, '9000', text => text.replace('<i>other</i>', '<i>new</i>')],
    ['a.cs', cs, '5000m', text => text.replace('using System;', 'using System.Linq;')], ['a.cs', cs, '5000m', text => text.replace('Days = 14', 'Days = 30')], ['a.cs', cs, 'Days', text => text.replace('5000m', '6000m')], ['a.js', 'function a() {\n  if (x) return 1\n}\nlog()\nrun(5000)\n', '5000', text => text.replace('if (x)', 'if (y)')], ['a.md', md.replace('## Free', '## Paid\n\nIt costs.\n\n## Free'), '5,000', text => text.replace('## Paid', '## Prices')], ['a.md', '# Fees\n\n| region | fee |\n|---|---|\n| tokyo | 5,000 |\n| okinawa | 1,200 |\n\nMembers pay less.\n', '5,000', text => text.replace('1,200', '1,500')],
    ['a.yml', '- name: Deploy\n  with:\n    if: a\n  run: x\n- name: Next\n  if: b\n', 'Deploy', text => text.replace('if: b', 'if: c')], ['a.vue', '<script>\nlet a = 1\n</script>\n' + vue.replace(/<script>[\s\S]*/, ''), '550', text => text.replace('<i>other</i>', '<i>new</i>')],
    ['a.toml', toml, 'free_limit', text => text.replace('port = 5432', 'port = 5433')], ['a.toml', toml, 'free_limit', text => text.replace('"db2"', '"db3"')], ['a.yml', yml, 'deploy.sh', text => text.replace('setup-node@v4', 'setup-node@v5')], ['a.config', xml, 'FreeLimit', text => text.replace('value="2"', 'value="3"')], ['a.sql', sql, '550', text => text.replace('SELECT 1', 'SELECT 2')], ['a.md', md, '5,000', text => text.replace('Something else.', 'Something new.')]
  ], 'same')
  assert.equal(look('a.cs', cs, '5000m', text => text.replace('var other = total;', 'var other = 1;')).elsewhere, 'code')
  // Blank lines, comments and spaces at the end of a line say nothing.
  says([['a.cs', cs, '5000m', put('            return sum', '')], ['a.cs', cs, '5000m', put('            return sum', '            // the limit')], ['a.cs', cs, '5000m', put('            var tax', '\n\n            /* rate */')], ['a.cs', cs, '5000m', put('            var tax', '/*\nold = 1\n*/\n// x')], ['a.py', py, '550', put('            return 550', '# x')], ['a.py', py, '550', put('            return 550', '            # guests')], ['a.sql', sql, '550', put('SELECT 550', '-- guests')]], 'moved')
  // Still it is said that something there is new. Nobody else could tell a remark from a line that was taken for one.
  assert.equal(look('a.cs', cs, '5000m', put('            var tax', '            // note')).elsewhere, 'remarks')
  says([['a.py', py.replace('return 550', 'return 550  '), '550', text => text.replace('550  ', '550')], ['a.yml', yml.replace('production', 'production '), 'deploy.sh', text => text.replace('production ', 'production')]], 'spaces')
  says([['a.py', py, '550', text => text.replace('            return 550', '        return 550')]], 'changed', /indentation/)
})

test('the line with the expected words tells what a quotation shows', () => {
  const lines = ['class A {', '  /// members ship free', '  decimal Fee(bool member) {', '    return 0;', '  }', '}'], nature = (range, expect) => describe('a.cs', lines, lines, range, lines.slice(range[0] - 1, range[1]).join('\n'), expect).nature
  assert.deepEqual([nature([2, 3], 'ship free'), nature([2, 3], 'member'), nature([2, 3], 'Fee(bool'), nature([2, 3], 'free\n  decimal'), nature([2, 3]), nature([2, 2], 'none')], ['comment', 'code', 'code', 'code', 'code', 'comment'])
})

test('what an older version recorded is not said to be the same all around', () => {
  const lines = cs.split('\n'), from = lineOf(cs, '5000m'), range = [from, from], whole = { lines: range, excerpt: lines[from - 1], ...describe('a.cs', lines, lines, range, lines[from - 1]) }, now = cs.replace('Days = 14', 'Days = 30')
  const look = (item, text, old = null) => { const { state, blind, elsewhere } = compare(item, 'a.cs', Buffer.from(text), old); return [state, blind, elsewhere] }
  for (const older of [{ unit: '0123456789ab', scope: '0123456789ab' }, { unit: undefined, scope: undefined, rest: undefined }]) {
    const item = { ...whole, ...older }
    // Nobody can tell what changed, unless the version it was taken from is still there. Read once more, it says as much as a record of today.
    const inside = cs.replace(lines[from - 1], '    total = 0;\n' + lines[from - 1]); assert.notEqual(inside, cs)
    assert.deepEqual([look(item, now), look(item, cs, Buffer.from(cs)), look(item, now, Buffer.from(cs))], [['same', true, undefined], ['same', undefined, undefined], ['same', undefined, 'code']]); assert.deepEqual(look(item, inside, Buffer.from(cs)), look(whole, inside)); assert.equal(look(whole, inside)[0], 'around')
  }
  assert.deepEqual([look(whole, now), look({ ...whole, unit: 'x' }, cs)], [['same', undefined, 'code'], ['same', undefined, undefined]])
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

test('a quotation is found again among more equal lines than a function takes arguments', () => {
  const lines = [...Array.from({ length: 200000 }, () => '0,0,0'), 'total,1,2'], item = { lines: [200000, 200000], excerpt: '0,0,0', copies: 200000, before: lines.slice(-5, -2), after: ['total,1,2'] }, started = worked()
  assert.equal(place(lines, item).state, 'same'); assert.deepEqual(place(['1,1,1', ...lines.slice(2)], item), { state: 'moved', lines: [199999, 199999], beside: false }); assert.deepEqual(place(['1,1,1', '2,2,2', ...lines], item), { state: 'same', lines: [200000, 200000], beside: true }); inTime(started, 20000)
})
