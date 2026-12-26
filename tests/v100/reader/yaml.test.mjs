// frontmatter を読む YAML の部品。期待は YAML 1.2.2 の仕様（core schema）から決めた。
import assert from 'node:assert/strict'
import test from 'node:test'
import { parseYaml, untypedKey, YamlError } from './yaml.mjs'

const lines = (...list) => list.join('\n')
const valid = {
  '値の型': [
    ['a: true\nb: True\nc: TRUE\nd: false\ne: False\nf: FALSE', { a: true, b: true, c: true, d: false, e: false, f: false }],
    ['a: null\nb: Null\nc: NULL\nd: ~\ne:\nf: # 注釈', { a: null, b: null, c: null, d: null, e: null, f: null }],
    ['a: 42\nb: +3\nc: -7\nd: 007\ne: 0x1F\nf: 0o17', { a: 42, b: 3, c: -7, d: 7, e: 31, f: 15 }],
    ['a: 1.0\nb: 1.\nc: .5\nd: -.5\ne: 1e3\nf: 1.5E-2', { a: 1, b: 1, c: 0.5, d: -0.5, e: 1000, f: 0.015 }],
    ['a: .inf\nb: -.Inf\nc: +.INF\nd: .nan', { a: Infinity, b: -Infinity, c: Infinity, d: NaN }],
    ['a: yes\nb: No\nc: on\nd: 1_000\ne: 0b1\nf: 1.2.3\ng: 2026-12-26\nh: 12:30\ni: 0x', { a: 'yes', b: 'No', c: 'on', d: '1_000', e: '0b1', f: '1.2.3', g: '2026-12-26', h: '12:30', i: '0x' }],
    ['a: "1.0"\nb: \'true\'\nc: "null"\nd: ""\ne: \'\'', { a: '1.0', b: 'true', c: 'null', d: '', e: '' }]
  ],
  '引用符の無い値': [
    ['a: x # 注釈\nb: y#z\nc: x, y]\nd: http://example.com/?q=1#part\ne: a "b" \'c\'', { a: 'x', b: 'y#z', c: 'x, y]', d: 'http://example.com/?q=1#part', e: 'a "b" \'c\'' }],
    ['a: -x\nb: ?x\nc: :x\nd: x:y\ne: --\nf: 変更対象を検査し、確認する。', { a: '-x', b: '?x', c: ':x', d: 'x:y', e: '--', f: '変更対象を検査し、確認する。' }],
    ['a:   x  \nb:\tx\t', { a: 'x', b: 'x' }],
    ['a: one\n  two\n\n  three\n\n\n  four\nb: 1', { a: 'one two\nthree\n\nfour', b: 1 }],
    ['a: x\n  - y\n  "z"\n  # 注釈\nb: 1', { a: 'x - y "z"', b: 1 }],
    ['a: x\n  y # 注釈\nb: 1', { a: 'x y', b: 1 }],
    ['a:\n  x\n  y\nb:\n    z', { a: 'x y', b: 'z' }]
  ],
  '引用符': [
    ['a: "\\0\\a\\b\\t\\n\\v\\f\\r\\e\\ \\"\\/\\\\\\N\\_\\L\\P"', { a: '\0\x07\b\t\n\v\f\r\x1b "/\\\x85\xa0\u2028\u2029' }],
    ['a: "\\x41\\u3042\\U0001F9ED\\U0010FFFF"', { a: 'Aあ🧭\u{10ffff}' }],
    ["a: 'it''s'\nb: '\\n \"x\"'\nc: '''x'''", { a: "it's", b: '\\n "x"', c: "'x'" }],
    ['a: "x" # 注釈\nb: \'# x: y\'\nc: "a\'b"', { a: 'x', b: '# x: y', c: "a'b" }],
    [lines('a: "x  ', '  y\t', '', '  \tz"', "b: 'x  ", '', '', "  y'", 'c: 1'), { a: 'x y\nz', b: 'x\n\ny', c: 1 }],
    [lines('a: "x \\', '  y\\t', '  z\\ ', '  w"'), { a: 'x y\t z  w' }],
    [lines('a: "x\\', '  y  \\', '  \\  z"'), { a: 'xy    z' }],
    [lines('a: "x\\', '', '  y"'), { a: 'x\ny' }],
    [lines("a: 'x'' ", "  y'"), { a: "x' y" }],
    [lines('"x', '', 'y"'), 'x\ny']
  ],
  '| と >': [
    [lines('a: |', '  x', '   y', '', '  z', 'b: 1'), { a: 'x\n y\n\nz\n', b: 1 }],
    [lines('a: >', '  x', '  y', '', '  z', '', '', '  w', 'b: 1'), { a: 'x y\nz\n\nw\n', b: 1 }],
    [lines('a: >', '  x', '    y', '', '    z', '  w', '  \tv', '  u'), { a: 'x\n  y\n\n  z\nw\n\tv\nu\n' }],
    [lines('a: >', '  x', '    y', '  z', '  w'), { a: 'x\n  y\nz w\n' }],
    [lines('a: |-', '  x', '', 'b: |+', '  x', '', 'c: |', '  x', '', '', 'd: >-', '  x', '  y', 'e: >+', '  x', '', ''), { a: 'x', b: 'x\n\n', c: 'x\n', d: 'x y', e: 'x\n\n' }],
    [lines('a: |1', '  x', ' y', 'b: |2-', '   x', 'c: |-2', '   x', 'd: >1+', '  x', '', ''), { a: ' x\ny\n', b: ' x', c: ' x', d: ' x\n\n' }],
    [lines('a:', '  b: |2', '      x', '    y', '  c: 1'), { a: { b: '  x\ny\n', c: 1 } }],
    [lines('a: | # 注釈', '  # 注釈でない', '  k: v', '# 注釈', 'b: 1'), { a: '# 注釈でない\nk: v\n', b: 1 }],
    [lines('a: |', '', ' ', '  ', '  x', 'b: >', '', '  x'), { a: '\n\n\nx\n', b: '\nx\n' }],
    [lines('a: |', 'b: |+', '', 'c: |-', '', 'd: >', '  ', 'e: 1'), { a: '', b: '\n', c: '', d: '', e: 1 }],
    [lines('a: |', '  x', '    ', '  y'), { a: 'x\n  \ny\n' }],
    [lines('- |', ' x', '- >-', '  y', '  z'), ['x\n', 'y z']]
  ],
  '対応と列': [
    ['a:\n  b:\n    c: 1\n  d: 2\ne: 3', { a: { b: { c: 1 }, d: 2 }, e: 3 }],
    ['a:\n- x\n- y\nb:\n  - z', { a: ['x', 'y'], b: ['z'] }],
    ['- a: 1\n  b: 2\n-   c: 3\n    d: 4\n- - x\n  - y\n-\n  z\n-\n- w: # 注釈\n    v', [{ a: 1, b: 2 }, { c: 3, d: 4 }, ['x', 'y'], 'z', null, { w: 'v' }]],
    ['a:\n  - x\n    y\n  - "z"', { a: ['x y', 'z'] }],
    ['# 注釈\n\na: 1\n\t\n   # 注釈\nb: 2\n', { a: 1, b: 2 }],
    ['a: # 注釈\n  # 注釈\n  b: 1\nc:\n\nd: 2', { a: { b: 1 }, c: null, d: 2 }],
    ['"a b": 1\n\'c\' : 2\nd e : 3\nf:g: 4\nh#i: 5\n-j: 6\n?k: 7\n"l: m": 8', { 'a b': 1, c: 2, 'd e': 3, 'f:g': 4, 'h#i': 5, '-j': 6, '?k': 7, 'l: m': 8 }],
    ['http://x: 1\n__proto__: 2\nconstructor: 3', JSON.parse('{"http://x":1,"__proto__":2,"constructor":3}')]
  ],
  'かっこ': [
    ['a: []\nb: {}\nc: [ ]\nd: { }', { a: [], b: {}, c: [], d: {} }],
    ['a: [x, "y, z", \'w\', 1, null, a b, x#y, x:y, -1, -x, Bash(git:*)]', { a: ['x', 'y, z', 'w', 1, null, 'a b', 'x#y', 'x:y', -1, '-x', 'Bash(git:*)'] }],
    ['a: {b: 1 "c", d: x\'y}', { a: { b: '1 "c"', d: "x'y" } }],
    ['a: [[1, [2]], {b: [3]}, {}]', { a: [[1, [2]], { b: [3] }, {}] }],
    ['a: {b: 1, "c": 2, \'d\' : 3, e, f: , g:, "h":4, i: {j: k}, "l"}', { a: { b: 1, c: 2, d: 3, e: null, f: null, g: null, h: 4, i: { j: 'k' }, l: null } }],
    ['a: {b: }\nc: {d: {e: }}\nf: {g :1}\nh: {"i" :2}\nj: {k:}', { a: { b: null }, c: { d: { e: null } }, f: { 'g :1': null }, h: { i: 2 }, j: { k: null } }],
    ['a: [\n# 注釈\n  x, # 注釈\n#注釈\n  y ]', { a: ['x', 'y'] }],
    ['a: [x,]\nb: {c: 1, }\nc: [x] # 注釈', { a: ['x'], b: { c: 1 }, c: ['x'] }],
    [lines('a: [ # 注釈', '  x, # 注釈', '', '  y', '  , "z', '  w"', '  ]', 'b: {', '  c', '   :', '  1}', 'd: 2'), { a: ['x', 'y', 'z w'], b: { c: 1 }, d: 2 }]
  ],
  '最上位': [
    ['', null], ['# 注釈\n', null], ['x', 'x'], ['a #b: 1', 'a'], ['"x"', 'x'], ['[1]', [1]], ['a: 1\n', { a: 1 }], ['  a: 1\n  b: 2', { a: 1, b: 2 }]
  ]
}

for (const [group, cases] of Object.entries(valid)) {
  test(`V100-03(b) frontmatter の YAML: ${group}`, async t => {
    for (const [text, value] of cases) await t.test(JSON.stringify(text), () => {
      assert.deepEqual(parseYaml(text), value)
      assert.deepEqual(parseYaml(text.replaceAll('\n', '\r\n')), value, 'CRLF')
    })
  })
}

const invalid = {
  '引用符の無い値': ['a: b: c', 'a: b:', 'a: *x', 'a: x\n  y: z', 'a: x # c\n  y', 'a: x\n  # c\n  y', 'a: - x', 'a: -', 'a: ? x', 'a: : x', 'a: ,x', 'a: ]', 'a: }', 'a: @x', 'a: `x`', 'a: %x', 'a: #x\n  y: z\n w: 1', 'a: x\n  y # c\n  z'],
  '引用符': ['a: "x', "a: 'x", 'a: "x\nb: 1', 'a: "x\ny"', "a: 'x\ny'", 'a:\n  b: "x\n  y"', 'a: "x\n---\n  y"', 'a: "x" y', 'a: "x"# c', 'a: "\\q"', 'a: "\\x4"', 'a: "\\x4g"', 'a: "\\u304"', 'a: "\\u304\n  2"', 'a: "\\U00110000"', '"x\n---\ny"', '"x\n...\ny"', "a: 'x' 'y'"],
  '| と >': ['a: |0\n  x', 'a: |x', 'a: |+-\n  x', 'a: |#c\n  x', 'a: | x\n  y', 'a: |\n    \n  x', 'a: |\n   x\n  y', 'a: |3\n  x\n'],
  '対応と列': ['a: 1\n  b: 2', 'a:\n  b: 1\n c: 2', 'a:\n    b: 1\n  c: 2', ' a: 1\nb: 2', 'a:\n  - x\n - y', '- x\ny: 1', 'a: 1\n- x', 'a: 1\n- x: 2', '- "x"\n  - y', 'a:\n  - x\n  b: 1', 'x\ny: 1', 'a: 1\nx', 'a: 1\na: 2', '"a": 1\na: 2', 'a:\n\tb: 1', '\ta: 1', '"a": 1\n"b', '"a"b: 1', '*x : 1', ',a: 1', '"a\n b": 1', '"\\q": 1', '- a: 1\n   b: 2'],
  'かっこ': ['a: [x', 'a: [x,#y]', 'a: [x,#y\n  z]', 'a: [#x]', 'a: {x', 'a: [x\nb: 1', 'a: [\nx]', 'a: [\n  x\n]', 'a: {\n  b: 1\n}', 'a: [,]', 'a: [x,,y]', 'a: {b: 1,, c: 2}', 'a: [x, y: z', 'a: ["x" y]', 'a: ["x"y]', 'a: {"b" c}', 'a: {b: "1" "c"}', 'a: [- x]', 'a: [@x]', 'a: [x] y', 'a: [x]# c', 'a: {b: 1, b: 2}', 'a: [x]]', 'a: ["x]'],
  '使えない文字': ['a: x\u0007', 'a: "x\u0000"', 'a: \u007f', 'a: \ud800', 'a: \uffff']
}
// 仕様には合うが、読まない形。最後の 3 つは、JavaScript のオブジェクトのキーに直せない。
const unsupported = ['a: &x 1', 'a: !!str 1', 'a: [&x 1]', '&x a: 1', '!t a: 1', '? a\n: b', '?', ': 1', 'a: [b: 1]', 'a: ["b":1]', 'a: [b\n  c]', 'a: {b\n  :c}', '-\tx', 'a: 1\n---\nb: 1', '--- a', 'a: 1\n...', 'a: {[b]: 1}', 'a: {{b: 1}: 1}', '1: a\n"1": b']

for (const [group, texts] of Object.entries({ ...invalid, 'この読込器が読まない形': unsupported })) {
  test(`V100-03(b) frontmatter の YAML の誤り: ${group}`, async t => {
    for (const text of texts) await t.test(JSON.stringify(text), () => assert.throws(() => parseYaml(text), YamlError))
  })
}

test('V100-03(b) frontmatter の YAML の誤りは、行の番号を示す', () => {
  for (const [text, line] of [['a: b: c', 1], ['a: 1\n\nb: @x', 3], ['a: 1\nb: 2\na: 3', 3], ['a: 1\nb: "x', 2], ['a:\n  b: 1\n c: 2', 3], ['a: |\n     \n  x', 2], ['a: [x\n\n', 2], ['a: "x\n\n', 2]]) {
    assert.throws(() => parseYaml(text), { name: 'Error', line, message: new RegExp(`^${line} 行目: `) }, text)
  }
})

test('V100-03(b) 文字列でないキーを持つ対応に、印を付ける', () => {
  assert.deepEqual(['1: a', 'true: a', '~: a', '1.5: a'].map(text => parseYaml(text)[untypedKey]), [true, true, true, true])
  assert.deepEqual(['"1": a', 'a: 1', 'yes: a'].map(text => parseYaml(text)[untypedKey]), [undefined, undefined, undefined])
  assert.equal(parseYaml('a: {1: x}').a[untypedKey], true)
})
