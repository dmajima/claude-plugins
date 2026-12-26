import assert from 'node:assert/strict'
import test from 'node:test'
import { loadPlugin } from './reader.mjs'
import { bundled, mcp, skill, temporaryPackage } from './support.mjs'

const names = plugin => plugin.skills.map(item => item.name)
const codes = plugin => plugin.reports.map(item => [item.level, item.code, item.where])
const good = { 'skills/inspect/SKILL.md': skill('inspect') }

// 1 件の Skill だけが違うパッケージを読む。ほかの Skill と MCP が残ることも、毎回確かめる。
function loadWith(t, text, directory = 'target') {
  const plugin = loadPlugin(temporaryPackage(t, { ...good, [`skills/${directory}/SKILL.md`]: text, 'mcp.json': mcp({ server: bundled('normal') }) }))
  assert.deepEqual([plugin.ok, plugin.mcp.servers.map(item => item.ok)], [true, [true]])
  assert.ok(names(plugin).includes('inspect'))
  return { skill: plugin.skills.find(item => item.name === directory), codes: codes(plugin) }
}
const rejected = (code, directory = 'target', pointer = '') => ({ skill: undefined, codes: [['error', code, `skills/${directory}/SKILL.md${pointer}`]] })

test('V100-03(b) skills/ の直下の Skill だけを見つけ、深い階層と別の場所は見つけない', t => {
  const plugin = loadPlugin(temporaryPackage(t, {
    ...good,
    'skills/review/SKILL.md': skill('review'),
    'skills/review/nested/SKILL.md': skill('nested'),
    'skills/group/inner/SKILL.md': skill('inner'),
    'skills/SKILL.md': skill('skills'),
    'skills/README.md': '一覧\n',
    'SKILL.md': skill('root'),
    'other/hidden/SKILL.md': skill('hidden'),
    'com.example.client/skills/hidden/SKILL.md': skill('hidden')
  }))
  assert.deepEqual(names(plugin), ['inspect', 'review'])
  assert.deepEqual(plugin.reports, [])
})

test('V100-03(b) SKILL.md という名前の通常のファイルだけを Skill とみなす', t => {
  const plugin = loadPlugin(temporaryPackage(t, { ...good, 'skills/lower/skill.md': skill('lower'), 'skills/mixed/Skill.md': skill('mixed'), 'skills/folder/SKILL.md/note.txt': '' }))
  assert.deepEqual(names(plugin), ['inspect'])
  assert.deepEqual(codes(plugin), [['warning', 'skill-not-file', 'skills/folder/SKILL.md']])
})

test('V100-03(b) 読んだ Skill の名前・場所・frontmatter・本文を返す', t => {
  const body = '# 見出し\n\n---\n\n区切り線の後の本文。\n'
  const { skill: found, codes: reports } = loadWith(t, `---\nname: target\ndescription: >-\n  変更対象を検査し、\n  結果を報告する。\nlicense: MIT\ncompatibility: Node.js 24 以上が必要。\nmetadata:\n  author: example\n  revision: "1.0"\nallowed-tools: Read Bash(git:*)\n---\n${body}`)
  assert.deepEqual(reports, [])
  assert.match(found.directory, /[\\/]skills[\\/]target$/)
  assert.equal(found.body, body)
  assert.deepEqual(found.frontmatter, {
    name: 'target', description: '変更対象を検査し、 結果を報告する。', license: 'MIT', compatibility: 'Node.js 24 以上が必要。',
    metadata: { author: 'example', revision: '1.0' }, 'allowed-tools': 'Read Bash(git:*)'
  })
})

test('V100-03(b) name の境界と文字。合わない Skill だけを除く', async t => {
  for (const name of ['a', '7z', 'a'.repeat(64), 'code-review', 'a-1-b']) await t.test('有効 ' + name, t => {
    const result = loadWith(t, skill(name), name)
    assert.deepEqual([result.skill?.name, result.codes], [name, []])
  })
  for (const name of ['a'.repeat(65), '-pdf', 'pdf-', 'pdf--processing', 'PDF', 'a_b', 'a.b', 'été', '検査']) await t.test('無効 ' + name, t => {
    assert.deepEqual(loadWith(t, skill(name), name), rejected('skill-name-invalid', name, '#/name'))
  })
  for (const [title, line] of [['無い', ''], ['空', 'name:\n'], ['数値', 'name: 123\n'], ['真偽値', 'name: true\n']]) await t.test('無効 ' + title, t => {
    assert.deepEqual(loadWith(t, `---\n${line}description: 説明。\n---\n`), rejected('skill-name-invalid', 'target', '#/name'))
  })
  await t.test('親ディレクトリ名と違う', t => assert.deepEqual(loadWith(t, skill('another')), rejected('skill-name-mismatch', 'target', '#/name')))
})

test('V100-03(b) description の境界。長さは文字で数える', async t => {
  const outcomes = {
    '1 文字': ['説', true], '1024 文字': ['説'.repeat(1024), true], '1024 文字の絵文字': ['🧭'.repeat(1024), true],
    '1025 文字': ['説'.repeat(1025), false], '1025 文字の絵文字': ['🧭'.repeat(1025), false],
    '空': ['', false], '空白だけ': ['"   "', false], '数値': ['2026', false], '配列': ['[a, b]', false]
  }
  for (const [title, [description, valid]] of Object.entries(outcomes)) await t.test(title, t => {
    const result = loadWith(t, skill('target', { description }))
    assert.deepEqual([Boolean(result.skill), result.codes], valid ? [true, []] : [false, rejected('skill-description-invalid', 'target', '#/description').codes])
  })
  await t.test('無い', t => assert.deepEqual(loadWith(t, '---\nname: target\n---\n'), rejected('skill-description-invalid', 'target', '#/description')))
})

test('V100-03(b) 任意の項目の書式', async t => {
  const outcomes = [
    ['compatibility が 500 文字', `compatibility: ${'要'.repeat(500)}`, null],
    ['compatibility が 501 文字', `compatibility: ${'要'.repeat(501)}`, 'skill-compatibility-invalid', 'compatibility'],
    ['compatibility が空', 'compatibility: ""', 'skill-compatibility-invalid', 'compatibility'],
    ['compatibility が数値', 'compatibility: 24', 'skill-compatibility-invalid', 'compatibility'],
    ['license が配列', 'license: [MIT]', 'skill-license-invalid', 'license'],
    ['metadata が空の対応', 'metadata: {}', null],
    ['metadata の値が数値', 'metadata:\n  version: 1.0', 'skill-metadata-invalid', 'metadata'],
    ['metadata の値が真偽値', 'metadata: { draft: true }', 'skill-metadata-invalid', 'metadata'],
    ['metadata の値が入れ子', 'metadata:\n  tags: [a, b]', 'skill-metadata-invalid', 'metadata'],
    ['metadata のキーが数値', 'metadata:\n  1: one', 'skill-metadata-invalid', 'metadata'],
    ['metadata が文字列', 'metadata: example', 'skill-metadata-invalid', 'metadata'],
    ['metadata が空', 'metadata:', 'skill-metadata-invalid', 'metadata']
  ]
  for (const [title, line, code, field] of outcomes) await t.test(title, t => {
    const result = loadWith(t, skill('target', { extra: line + '\n' }))
    assert.deepEqual([Boolean(result.skill), result.codes], code ? [false, rejected(code, 'target', '#/' + field).codes] : [true, []])
  })
})

test('V100-03(b) 知らない項目と、仕様と違う形の allowed-tools は、報告するだけで除かない', t => {
  const result = loadWith(t, skill('target', { extra: 'user-invocable: false\nhooks:\n  PreToolUse: []\nallowed-tools:\n  - Read\n  - Grep\n' }))
  assert.ok(result.skill)
  assert.deepEqual(result.codes, [
    ['warning', 'skill-allowed-tools-form', 'skills/target/SKILL.md#/allowed-tools'],
    ['warning', 'skill-unknown-field', 'skills/target/SKILL.md#/user-invocable'],
    ['warning', 'skill-unknown-field', 'skills/target/SKILL.md#/hooks']
  ])
})

test('V100-03(b) frontmatter の書き方', async t => {
  const text = skill('target')
  const outcomes = {
    'CRLF': [text.replaceAll('\n', '\r\n'), true],
    '区切りの後ろに空白': [text.replaceAll('---\n', '--- \n'), true],
    '本文が無い': [text.slice(0, text.indexOf('\n---\n') + 4), true],
    'BOM 付き': ['\ufeff' + text, false],
    '先頭に空行': ['\n' + text, false],
    '閉じていない': [text.replace(/\n---\n/, '\n'), false],
    '中身が無い': ['---\n---\n本文\n', false],
    '対応でない': ['---\n- name\n---\n', false],
    '引用符の無い値の中のコロン': [skill('target', { description: 'Use when: reviewing' }), false],
    'キーの重なり': [skill('target', { extra: 'name: target\n' }), false],
    'タブの字下げ': [skill('target', { extra: 'metadata:\n\tauthor: example\n' }), false],
    'UTF-8 でない': [Buffer.from('---\nname: target\ndescription: caf\xe9\n---\n', 'latin1'), false]
  }
  for (const [title, [content, valid]] of Object.entries(outcomes)) await t.test(title, t => {
    const result = loadWith(t, content)
    assert.deepEqual([Boolean(result.skill), result.codes], valid ? [true, []] : [false, rejected('skill-frontmatter-invalid').codes])
  })
})
