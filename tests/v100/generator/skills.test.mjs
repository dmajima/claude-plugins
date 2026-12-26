// V100-03(a) Skills と共有資料。期待値は、設計書 3 章の表と、9.2 節の V100-03 の行から決める。
import assert from 'node:assert/strict'
import { describe, test } from 'node:test'
import { join } from 'node:path'
import { splitSkill } from '../support/oracle.mjs'
import { adapter, core, output, placeSkill, skillText, sourceRepository, targetsFile } from '../support/example.mjs'
import { allTargets, assertPassed, assertRejected, cli, cloned, editJson, editText, explain, filesUnder, readText, remove, write } from '../support/repo.mjs'

const plan = root => cli(root, ['plan', '--name', 'example'])
const build = root => cli(root, ['build', '--name', 'example', '--apply'])
const validate = root => cli(root, ['validate', '--name', 'example'])
const source = t => cloned(t, 'source', sourceRepository)
const skillFile = skill => `${core()}/skills/${skill}/SKILL.md`

describe('V100-03(a) 名前と説明の境界値', { concurrency: 6 }, () => {
  test('V100-03(a) 名前は 64 文字まで', async t => {
    const longest = 'a' + 'b'.repeat(62) + 'c'
    const root = await source(t)
    placeSkill(root, longest)
    assertPassed(await plan(root), '64 文字')
    const over = await source(t)
    placeSkill(over, longest + 'd')
    assertRejected(await plan(over), 'SKILL_NAME', { message: '65 文字' })
  })

  for (const name of ['Probe', '-probe', 'probe-', 'pro--be', 'pro_be', 'pro.be', '検体']) {
    test(`V100-03(a) 書式に合わない名前 ${name}（ディレクトリ名とは一致）`, async t => {
      const root = await source(t)
      placeSkill(root, name)
      assertRejected(await plan(root), 'SKILL_NAME', { where: `skills/${name}` })
    })
  }

  test('V100-03(a) name が親ディレクトリ名と違う', async t => {
    const root = await source(t)
    placeSkill(root, 'probing', { folder: 'probe' })
    assertRejected(await plan(root), 'SKILL_NAME', { where: 'skills/probe/' })
  })

  test('V100-03(a) 同じ name を持つ 2 つの Skill', async t => {
    const root = await source(t)
    placeSkill(root, 'inspect', { folder: 'inspect-two' })
    assertRejected(await plan(root), 'SKILL_NAME', { where: 'skills/inspect-two/' })
  })

  test('V100-03(a) 同じ Skill を、許可一覧に 2 回書いている', async t => {
    const root = await source(t)
    editJson(root, targetsFile(), data => { data.skills = ['inspect', 'inspect'] })
    assertRejected(await plan(root), ['TARGETS_SCHEMA', 'ID_DUPLICATED'])
  })

  test('V100-03(a) Skill 名とコマンド名の衝突', async t => {
    const root = await source(t)
    write(root, `${adapter('claude-code')}/commands/inspect.md`, '---\ndescription: 検査\n---\n\n検査する。\n')
    assertRejected(await plan(root), 'COMMAND_COLLISION', { where: 'commands/inspect.md' })
  })

  // 文字数で数える。バイト数や UTF-16 の単位では数えない（3 章の表）。
  for (const [title, unit] of [['日本語', '検'], ['UTF-16 で 2 単位の文字', '𠮷']]) {
    test(`V100-03(a) 説明は 1〜1024 文字（${title}）`, async t => {
      const root = await source(t)
      placeSkill(root, 'probe', { description: unit.repeat(1024) })
      placeSkill(root, 'shortest', { description: unit })
      assertPassed(await plan(root), '1 文字と 1024 文字')
      const over = await source(t)
      placeSkill(over, 'probe', { description: unit.repeat(1025) })
      assertRejected(await plan(over), 'SKILL_DESCRIPTION', { where: 'skills/probe/', message: '1025 文字' })
    })
  }

  test('V100-03(a) 空の説明と、説明の欠落', async t => {
    const empty = await source(t)
    placeSkill(empty, 'probe', { description: '""' })
    assertRejected(await plan(empty), 'SKILL_DESCRIPTION', { where: 'skills/probe/' })
    const missing = await source(t)
    placeSkill(missing, 'probe', { text: '---\nname: probe\n---\n\n本文。\n' })
    assertRejected(await plan(missing), 'SKILL_DESCRIPTION', { where: 'skills/probe/' })
  })
})

describe('V100-03(a) 任意の項目とホスト固有の項目', { concurrency: 6 }, () => {
  test('V100-03(a) license・500 文字の compatibility・文字列どうしの metadata は合格', async t => {
    const root = await source(t)
    placeSkill(root, 'probe', { extra: ['license: MIT', `compatibility: ${'要'.repeat(500)}`, 'metadata:', '  owner: team', '  revision: "3"'] })
    assertPassed(await plan(root))
  })

  for (const [title, extra, code] of [
    ['501 文字の compatibility', [`compatibility: ${'要'.repeat(501)}`], 'SKILL_COMPATIBILITY'],
    ['空の compatibility', ['compatibility: ""'], 'SKILL_COMPATIBILITY'],
    ['数値を持つ metadata', ['metadata:', '  revision: 3'], 'SKILL_METADATA'],
    ['真偽値を持つ metadata', ['metadata:', '  stable: true'], 'SKILL_METADATA'],
    ['並びの metadata', ['metadata:', '  - owner'], 'SKILL_METADATA'],
    ['文字列の metadata', ['metadata: owner'], 'SKILL_METADATA'],
    ['正本に書いた allowed-tools', ['allowed-tools: Read'], 'SKILL_FIELD'],
    ['正本に書いた user-invocable', ['user-invocable: false'], 'SKILL_FIELD'],
    ['正本に書いた disallowed-tools', ['disallowed-tools: Write'], 'SKILL_FIELD'],
    ['正本に書いた trigger', ['trigger:', "  - '検査の依頼'"], 'SKILL_FIELD']
  ]) {
    test(`V100-03(a) ${title}`, async t => {
      const root = await source(t)
      placeSkill(root, 'probe', { extra })
      assertRejected(await plan(root), code, { where: 'skills/probe/' })
    })
  }

  test('V100-03(a) 同梱スクリプトを使う Skill に compatibility が無ければ、知らせる', async t => {
    // 3 章の表の「検査内容」。重さは決まっていないので、不合格か警告のどちらかで知らせること。
    const root = await source(t)
    placeSkill(root, 'probe', { body: '# 検体\n\n[検査](scripts/run.mjs) を動かす。\n', files: { 'scripts/run.mjs': '// 検体\n' } })
    const missing = (await validate(root)).items.filter(item => item.where.includes('skills/probe/SKILL.md') && ['error', 'warning'].includes(item.severity))
    assert.ok(missing.length, '何も知らせていない')
    editText(root, skillFile('probe'), text => text.replace('\n---\n\n#', '\ncompatibility: Node.js 24 以上が必要。\n---\n\n#'))
    assert.deepEqual((await validate(root)).items.filter(item => item.where.includes('skills/probe/SKILL.md') && ['error', 'warning'].includes(item.severity)), [])
  })

  test('V100-03(a) frontmatter が無い、閉じていない', async t => {
    for (const text of ['# 検体\n', '---\nname: probe\ndescription: 検体\n\n# 本文\n']) {
      const root = await source(t)
      placeSkill(root, 'probe', { text })
      assertRejected(await plan(root), 'SKILL_FRONTMATTER', { where: 'skills/probe/' })
    }
  })

  test('V100-03(a) SKILL.md は 200 行まで', async t => {
    const sized = count => {
      const head = skillText({ name: 'probe', body: '# 検体\n' })
      return head + '行\n'.repeat(count - (head.split('\n').length - 1))
    }
    assert.equal(sized(200).match(/\n/g).length, 200)
    const root = await source(t)
    placeSkill(root, 'probe', { text: sized(200) })
    assertPassed(await plan(root), '200 行')
    const over = await source(t)
    placeSkill(over, 'probe', { text: sized(201) })
    assertRejected(await plan(over), 'SKILL_LINES', { where: 'skills/probe/', message: '201 行' })
  })
})

describe('V100-03(a) 公開する Skill の選択と、資料の解決', { concurrency: 6 }, () => {
  test('V100-03(a) 許可一覧に無い Skill と、深い階層の SKILL.md を、Skill として出さない', async t => {
    const root = await source(t)
    placeSkill(root, 'hidden', { listed: false })
    write(root, `${core()}/skills/inspect/references/deep/SKILL.md`, skillText({ name: 'deep' }))
    assertPassed(await build(root))
    for (const target of allTargets) {
      const files = filesUnder(join(root, output(target)))
      assert.deepEqual(files.filter(path => /^skills\/[^/]+\/SKILL\.md$/.test(path)), ['skills/inspect/SKILL.md'], target)
      assert.ok(!files.some(path => path.startsWith('skills/hidden/')), `${target} に、許可していない Skill のファイルがある`)
    }
    editJson(root, targetsFile(), data => {
      data.skills.push('deep')
      for (const entry of Object.values(data.targets)) entry.required.push('skill:deep')
    })
    assertRejected(await plan(root), 'SKILL_MISSING', { where: 'skills/deep' })
  })

  test('V100-03(a) 許可した Skill の実体の欠落（ディレクトリごと、SKILL.md だけ、README だけ）', async t => {
    for (const [path, codes] of [['skills/probe', 'SKILL_MISSING'], ['skills/probe/SKILL.md', ['SKILL_MISSING', 'LAYOUT_REQUIRED']], ['skills/probe/README.md', 'LAYOUT_REQUIRED']]) {
      const root = await source(t)
      placeSkill(root, 'probe')
      remove(root, `${core()}/${path}`)
      assertRejected(await plan(root), codes, { where: 'skills/probe', message: path })
    }
  })

  const broken = {
    '無い資料へのリンク': ['[資料](references/absent.md)', 'REFERENCE_BROKEN'],
    '無い画像へのリンク': ['![図](assets/absent.png)', 'REFERENCE_BROKEN'],
    '参照形式のリンク': ['[資料][a]\n\n[a]: references/absent.md', 'REFERENCE_BROKEN'],
    '配布しない評価ケースへのリンク': ['[評価](evals/case-01.md)', 'REFERENCE_BROKEN'],
    '出さない Skill へのリンク': ['[別の Skill](../hidden/SKILL.md)', 'REFERENCE_BROKEN'],
    'プラグインの外へのリンク': ['[外](../../../other/README.md)', 'REFERENCE_FORM'],
    '絶対パスのリンク': ['[外](/etc/hosts)', 'REFERENCE_FORM'],
    'ドライブ名つきのリンク': ['[外](C:/work/note.md)', 'REFERENCE_FORM'],
    'file: のリンク': ['[外](file:///etc/hosts)', 'REFERENCE_FORM']
  }
  for (const [title, [link, code]] of Object.entries(broken)) {
    test(`V100-03(a) ${title}は生成エラー（SKILL.md と資料のどちらでも）`, async t => {
      const root = await source(t)
      placeSkill(root, 'hidden', { listed: false })
      placeSkill(root, 'probe', { body: `# 検体\n\n${link}\n`, files: { 'evals/case-01.md': '# 評価\n' } })
      placeSkill(root, 'second', { body: '# 検体\n\n[資料](references/note.md)\n', files: { 'references/note.md': `# 資料\n\n${link.replace('](', '](../')}\n` } })
      const result = await plan(root)
      assertRejected(result, code, { where: 'skills/probe/SKILL.md' })
    })
  }

  test('V100-03(a) 同梱資料の中の、解決できないリンクも生成エラー', async t => {
    const root = await source(t)
    placeSkill(root, 'probe', { body: '# 検体\n\n[資料](references/note.md)\n', files: { 'references/note.md': '# 資料\n\n[次](absent.md)\n' } })
    write(root, `${core()}/references/common.md`, '# 共通\n\n[次](absent-common.md)\n')
    const result = await plan(root)
    assertRejected(result, 'REFERENCE_BROKEN', { where: 'skills/probe/references/note.md' })
    assertRejected(result, 'REFERENCE_BROKEN', { where: '/references/common.md' })
  })

  test('V100-03(a) 共有資料への相対リンクは書き換えずに、全ての配布物で解決する', async t => {
    const root = await source(t)
    write(root, `${core()}/references/common.md`, '# 共通の資料\n')
    placeSkill(root, 'probe', { body: '# 検体\n\n[共通](../../references/common.md#共通の資料)\n' })
    assertPassed(await build(root))
    for (const target of allTargets) {
      assert.ok(readText(root, `${output(target)}/skills/probe/SKILL.md`).includes('](../../references/common.md#共通の資料)'), target)
      assert.equal(readText(root, `${output(target)}/references/common.md`), '# 共通の資料\n', target)
    }
  })

  test('V100-03(a) 補足を参照する SKILL.md があるのに、補足の無い配布先がある', async t => {
    for (const target of allTargets) {
      const root = await source(t)
      remove(root, `${adapter(target)}/host.md`)
      assertRejected(await plan(root), 'HOST_NOTES', { where: target, message: target })
    }
  })

  test('V100-03(a) 共有資料を Skill の中へ複製するのは、宣言したときだけ', async t => {
    const root = await source(t)
    write(root, `${core()}/references/common.md`, '# 共通の資料\n')
    placeSkill(root, 'probe', { body: '# 検体\n\n[写し](references/common.md)\n' })
    assertRejected(await plan(root), 'REFERENCE_BROKEN', { where: 'skills/probe/SKILL.md' })
    editJson(root, targetsFile(), data => { data.bundle = { references: [{ from: 'references/common.md', to: 'skills/probe/references/common.md' }] } })
    assertPassed(await build(root))
    for (const target of allTargets) assert.equal(readText(root, `${output(target)}/skills/probe/references/common.md`), '# 共通の資料\n', target)
  })
})

describe('V100-03(a) 参照の深さ', { concurrency: 6 }, () => {
  const deep = async root => {
    assertPassed(await plan(root), '警告では不合格にしない')
    const result = await validate(root)
    return result.items.filter(item => item.code === 'REFERENCE_DEPTH' && item.where.includes('skills/probe/'))
  }

  test('V100-03(a) SKILL.md から 2 段になる資料への参照は警告（同じフォルダの資料）', async t => {
    const root = await source(t)
    placeSkill(root, 'probe', { body: '# 検体\n\n[1 段目](references/first.md)\n', files: { 'references/first.md': '# 1 段目\n\n[2 段目](second.md)\n', 'references/second.md': '# 2 段目\n' } })
    const found = await deep(root)
    assert.ok(found.length, '警告が無い')
    assert.ok(found.every(item => item.severity === 'warning'))
  })

  test('V100-03(a) SKILL.md から 2 段になる資料への参照は警告（別のフォルダの資料）', async t => {
    const root = await source(t)
    placeSkill(root, 'probe', { body: '# 検体\n\n[1 段目](references/first.md)\n', files: { 'references/first.md': '# 1 段目\n\n[2 段目](more/second.md)\n', 'references/more/second.md': '# 2 段目\n' } })
    const found = await deep(root)
    assert.ok(found.length, '警告が無い')
    assert.ok(found.every(item => item.severity === 'warning'))
  })

  test('V100-03(a) SKILL.md が直接リンクする資料どうしと、分割したファイルどうしの相互参照は数えない', async t => {
    const root = await source(t)
    placeSkill(root, 'probe', { body: '# 検体\n\n[1](references/first.md)・[2](references/second.md)\n', files: { 'references/first.md': '# 1\n\n[2](second.md)\n', 'references/second.md': '# 2\n' } })
    assert.deepEqual(await deep(root), [], 'どちらも SKILL.md が直接リンクしている')
    const split = await source(t)
    placeSkill(split, 'probe', { body: '# 検体\n\n[前半](references/part-1.md)\n', files: { 'references/part-1.md': '# 前半\n\n[後半](part-2.md)\n', 'references/part-2.md': '# 後半\n\n[前半](part-1.md)\n' } })
    assert.deepEqual(await deep(split), [], '互いにリンクする、分割したファイル')
  })
})

// 双方向の制御（Unicode の Bidi_Control）と、幅の無い文字。
const invisible = [0x061c, 0x200e, 0x200f, 0x202a, 0x202b, 0x202c, 0x202d, 0x202e, 0x2066, 0x2067, 0x2068, 0x2069, 0x200b, 0x200c, 0x200d, 0x2060, 0xfeff]
const code = value => value.toString(16).padStart(4, '0')
const expansions = {
  '$ARGUMENTS': '対象は $ARGUMENTS。', '$ARGUMENTS[0]': '対象は $ARGUMENTS[0]。', '$0': '対象は $0。', '$1': '対象は $1。',
  'コードの中の $ARGUMENTS': '```sh\nnode run.mjs $ARGUMENTS\n```', '${CLAUDE_PLUGIN_ROOT}': '`${CLAUDE_PLUGIN_ROOT}/scripts/a.mjs` を動かす。', '${CLAUDE_SKILL_DIR}': '`${CLAUDE_SKILL_DIR}/scripts/a.mjs` を動かす。',
  '感嘆符とバッククォート': '今の状態: !`git status`', '感嘆符つきのコードブロック': '```!\ngit status\n```'
}

describe('V100-03(a) 本文と同梱資料の安全', { concurrency: 6 }, () => {
  test('V100-03(a) 同梱資料の不可視文字は、どれも不合格', async t => {
    const root = await source(t)
    for (const value of invisible) {
      write(root, `${core()}/references/hidden-${code(value)}.md`, `# 資料\n\n前${String.fromCodePoint(value)}後\n`)
      write(root, `${core()}/skills/inspect/references/hidden-${code(value)}.md`, `# 資料\n\n前${String.fromCodePoint(value)}後\n`)
    }
    const result = await plan(root)
    for (const value of invisible) for (const place of ['/references/', 'skills/inspect/references/']) assertRejected(result, 'INVISIBLE_TEXT', { where: `${place}hidden-${code(value)}.md`, message: `U+${code(value)}` })
  })

  test('V100-03(a) SKILL.md の不可視文字は、本文でも frontmatter でも不合格', async t => {
    const root = await source(t)
    for (const value of invisible) placeSkill(root, `body-${code(value)}`, { body: `# 検体\n\n前${String.fromCodePoint(value)}後\n` })
    placeSkill(root, 'front', { description: '検体の\u200b説明' })
    const result = await plan(root)
    for (const value of invisible) assertRejected(result, 'INVISIBLE_TEXT', { where: `skills/body-${code(value)}/SKILL.md`, message: `U+${code(value)}` })
    assertRejected(result, 'INVISIBLE_TEXT', { where: 'skills/front/SKILL.md' })
  })

  for (const [title, text] of Object.entries(expansions)) {
    test(`V100-03(a) 置換・実行する形（${title}）は、本文では不合格、同梱資料では報告だけ`, async t => {
      const root = await source(t)
      placeSkill(root, 'probe', { body: `# 検体\n\n${text}\n` })
      assertRejected(await plan(root), 'HOST_EXPANSION', { where: 'skills/probe/SKILL.md' })
      const notes = await source(t)
      placeSkill(notes, 'probe', { body: '# 検体\n\n[表記](references/notation.md)\n', files: { 'references/notation.md': `# 表記\n\n${text}\n` } })
      assertPassed(await plan(notes), '同梱資料')
      const reported = (await validate(notes)).items.filter(item => item.where.includes('skills/probe/references/notation.md'))
      assert.ok(reported.some(item => item.code === 'HOST_EXPANSION_NOTE' && item.severity === 'info'), '同梱資料に現れたことの報告が無い')
    })
  }

  test('V100-03(a) 置換されない似た形は、本文にあっても合格', async t => {
    const root = await source(t)
    placeSkill(root, 'probe', { body: '# 検体\n\n`$HOME` と `${PLUGIN_ROOT}` は、書いてあるとおりに扱う。`a != b`。注意!\n' })
    assertPassed(await plan(root))
  })
})

const overlay = (root, target, skill, frontmatter) => write(root, `${adapter(target)}/skills/${skill}.json`, { formatVersion: 1, frontmatter })
const restrict = (root, skill, kinds) => editJson(root, targetsFile(), data => { data.restrictions = { ...data.restrictions, [skill]: kinds } })
const only = { portable: 'unsupported', codex: 'unsupported', copilot: 'unsupported' }

describe('V100-03(a) 制限の指定を持つ Skill', { concurrency: 6 }, () => {
  test('V100-03(a) 宣言し、表せる配布先にだけ重ねて出す', async t => {
    const root = await source(t)
    placeSkill(root, 'inner', {}, only)
    placeSkill(root, 'careful', {}, only)
    restrict(root, 'inner', ['internal'])
    restrict(root, 'careful', ['deny-tools'])
    overlay(root, 'claude-code', 'inner', { 'user-invocable': false })
    overlay(root, 'claude-code', 'careful', { 'disallowed-tools': ['Write', 'Edit'] })
    assertPassed(await build(root))
    assert.ok(splitSkill(readText(root, `${output('claude-code')}/skills/inner/SKILL.md`)).lines.includes('user-invocable: false'))
    assert.match(readText(root, `${output('claude-code')}/skills/careful/SKILL.md`), /^disallowed-tools:[\s\S]*Write[\s\S]*Edit[\s\S]*?^---$/m)
    for (const target of Object.keys(only)) for (const skill of ['inner', 'careful']) assert.ok(!filesUnder(join(root, output(target))).some(path => path.startsWith(`skills/${skill}/`)), `${target} の ${skill}`)
  })

  for (const target of ['portable', 'codex']) {
    for (const group of ['required', 'optional']) {
      test(`V100-03(a) 制限を表す項目の無い ${target} へ、${group} として出そうとする`, async t => {
        const root = await source(t)
        placeSkill(root, 'inner', {}, { ...only, [target]: group })
        restrict(root, 'inner', ['internal'])
        overlay(root, 'claude-code', 'inner', { 'user-invocable': false })
        assertRejected(await plan(root), 'RESTRICTION_UNEXPRESSED', { where: target })
      })
    }
  }

  for (const [title, kinds, frontmatter] of [
    ['内部用の宣言があるのに、重ねる項目が無い', ['internal'], { 'argument-hint': '対象' }],
    ['内部用の宣言があるのに、user-invocable が true', ['internal'], { 'user-invocable': true }],
    ['ツールの禁止の宣言があるのに、重ねる項目が無い', ['deny-tools'], { 'argument-hint': '対象' }],
    ['ツールの禁止の宣言があるのに、禁止するツールが空', ['deny-tools'], { 'disallowed-tools': [] }],
    ['2 種類を宣言し、片方だけを重ねている', ['internal', 'deny-tools'], { 'user-invocable': false }]
  ]) {
    test(`V100-03(a) ${title}`, async t => {
      const root = await source(t)
      placeSkill(root, 'inner', {}, only)
      restrict(root, 'inner', kinds)
      overlay(root, 'claude-code', 'inner', frontmatter)
      assertRejected(await plan(root), 'RESTRICTION_UNEXPRESSED', { where: 'claude-code' })
    })
  }

  for (const [title, frontmatter] of [['user-invocable: false', { 'user-invocable': false }], ['disallowed-tools', { 'disallowed-tools': ['Write'] }], ['disable-model-invocation: true', { 'disable-model-invocation': true }]]) {
    test(`V100-03(a) アダプターに ${title} があるのに、宣言が無い`, async t => {
      const root = await source(t)
      placeSkill(root, 'inner', {}, only)
      overlay(root, 'claude-code', 'inner', frontmatter)
      assertRejected(await plan(root), 'RESTRICTION_UNDECLARED', { where: 'claude-code' })
    })
  }

  test('V100-03(a) 制限でない項目は、配布先ごとに重ねるだけで、正本と本文を変えない', async t => {
    const root = await source(t)
    placeSkill(root, 'probe')
    overlay(root, 'claude-code', 'probe', { 'allowed-tools': ['Read', 'Bash(git log:*)'] })
    assertPassed(await build(root))
    const bodies = allTargets.map(target => splitSkill(readText(root, `${output(target)}/skills/probe/SKILL.md`)))
    assert.equal(new Set(bodies.map(({ body }) => body)).size, 1, '本文が配布先で違う')
    assert.deepEqual(bodies.map(({ keys }) => keys.includes('allowed-tools')), allTargets.map(target => target === 'claude-code'))
    assert.ok(!readText(root, skillFile('probe')).includes('allowed-tools'))
  })
})
