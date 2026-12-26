// V100-12・V100-15　保存する中身の検査。Schema、秘密値、完了の判定と許可、入力の渡し方。期待値は、設計書の 7.3 節の 5
// （設定は Schema で検査する）と 7.4 節（秘密値を保存しない。完了の判定と実行の許可を引き継がない）による。
import assert from 'node:assert/strict'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { test } from 'node:test'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { call, each, handed, home, place, project, settings, standard, work } from './bench.mjs'

const toolkit = fileURLToPath(new URL('../../../sources/extension-toolkit/core', import.meta.url))
const load = name => import(pathToFileURL(join(dirname(standard), name)).href)
const put = (...more) => ['settings', 'put', ...place, ...more]
const file = (name, contents) => { writeFileSync(join(home, name), typeof contents === 'object' && !Buffer.isBuffer(contents) ? JSON.stringify(contents) : contents); return join(home, name) }

// --- 秘密値 -------------------------------------------------------------------------------------------------

// 試験のために組み立てた値。形のままファイルに書くと、リポジトリの機密の検査が、本物と区別できない。
const core = count => 'aB3dE5gH7jK9mN2pQ4rS6tU8vW1xY0zA'.repeat(8).slice(0, count)
const samples = {
  クラウドの鍵: 'AK' + 'IA' + core(16).toUpperCase(), 'GitHub のトークン': 'gh' + 'p_' + core(36), 'GitLab のトークン': 'gl' + 'pat-' + core(20),
  'Slack のトークン': 'xo' + 'xb-' + core(24), 'Google の鍵': 'AI' + 'za' + core(35), 'モデルの API の鍵': 's' + 'k-ant-' + core(40),
  パッケージ管理のトークン: 'np' + 'm_' + core(36), 決済の鍵: 's' + 'k_live_' + core(24), ストレージの鍵: 'Account' + 'Key=' + core(86) + '==',
  秘密鍵: ['-----BEGIN', 'RSA PRIVATE', 'KEY-----\n'].join(' ') + `${core(64)}\n${core(20)}\n-----END`,
  署名つきトークン: ['ey' + 'J' + core(20), 'ey' + 'J' + core(40), core(43)].join('.'), 認証のヘッダー: 'Bear' + 'er ' + core(40)
}
const leaked = stdout => stdout.toLowerCase().includes(core(12).toLowerCase())

test('V100-15 秘密値の形をした値は、設定にも進捗にも書かず、値を出力に出さない', async () => {
  const { sample, task, sha, folder } = await handed('作業')
  const before = sample.everything()
  await each(Object.entries(samples), async ([kind, value]) => {
    const refused = [
      [put('--apply'), { formatVersion: 1, 接続: { 鍵: [`前 ${value} 後`] } }], [put(), { formatVersion: 1, 鍵: value }], [put('--apply'), { formatVersion: 1, [value]: 1 }]
    ].map(([args, input]) => [args, { input: JSON.stringify(input) }])
    if (!value.includes('\n')) refused.push([['start', '--topic', '次', '--goal', `${value} で接続する`, '--apply']], [sample.update(task, sha, '--done', `値は ${value}`, '--apply')],
      [sample.update(task, sha, '--next', value)])
    for (const [args, options] of refused) {
      const { stdout, message } = await sample.refuse('SECRET_FOUND', args, options)
      assert.ok(message.includes(kind), `${kind}\n${message}`)
      assert.ok(!leaked(stdout), kind)
    }
  })
  // 名前や所有者の欄に入れても同じ。
  for (const args of [['start', '--topic', samples['GitHub のトークン'], '--goal', '目的'], [...sample.update(task, sha, '--apply'), '--owner', samples['GitLab のトークン']]]) {
    assert.ok(!leaked((await sample.refuse('SECRET_FOUND', args)).stdout))
  }
  assert.deepEqual([sample.everything(), sample.list(work), sample.list(folder)], [before, [task], ['progress.md']])
})

test('V100-15 既に入っている秘密値は、読むときも渡さない。ほかの理由で止まる説明にも出さない', async () => {
  const { sample, task, folder } = await handed('作業')
  const value = samples['GitHub のトークン']
  sample.put(settings, JSON.stringify({ formatVersion: 1, 鍵: value }))
  const { message, stdout } = await sample.refuse('SECRET_FOUND', ['settings', 'get', ...place])
  assert.deepEqual([message.includes('/鍵'), leaked(stdout)], [true, false])
  sample.put(`${folder}/progress.md`, sample.load(`${folder}/progress.md`) + `[成果](${value})\n`)
  assert.ok(!leaked((await sample.refuse('ARTIFACT_INVALID', ['resume', '--task', task])).stdout))
  // 引数の誤りの説明にも、渡された値を写さない。
  for (const args of [['start', value], ['start', '--topic', 'x', '--goal', 'x', value], ['resume', '--task', task, `--sha=${value}`], [value]]) {
    assert.ok(!leaked((await sample.refuse('USAGE', args)).stdout), args[0])
  }
  // 決まった形の無い値も同じ。
  for (const args of [['start', '合い言葉'], ['resume', '--task', task, '--sha=合い言葉'], ['update', '--sha', '合い言葉'], ['合い言葉']]) {
    assert.ok(!(await sample.refuse('USAGE', args)).stdout.includes('合い言葉'), args.join(' '))
  }
})

test('V100-15 伏せ字、見本、ふつうの文は、秘密値とみなさない', async () => {
  const { sample, task, sha } = await handed('作業')
  const texts = ['gh' + 'p_' + 'x'.repeat(36), 'gh' + 'p_' + '1234...', 'Bearer authentication-is-required-here', 'Basic の認証ではなく、鍵の置き場だけを書く', 'AKIA で始まる鍵',
    ['-----BEGIN', 'PRIVATE', 'KEY-----'].join(' ') + ' ... -----END', '0123456789abcdef0123456789abcdef01234567',
    'Basic sources/example/core/skills/v2/SKILL.md を直した', 'Bearer docs/v2/api/Reference1/index2.md を読む', 'npm_config_registry_override_for_tests_only を外した']
  await sample.pass(put('--sha', (await sample.pass(['settings', 'get', ...place])).sha, '--apply'), { input: JSON.stringify({ formatVersion: 1, texts }) })
  await sample.pass(sample.update(task, sha, '--done', texts.join(' / '), '--apply'))
})

test('V100-12 秘密値の種類は、リポジトリの機密の検査の「発行元が形を決めている値」にそろえる', async () => {
  const path = join(toolkit, 'scripts/native/secrets.mjs')
  const { findSecrets } = await import(pathToFileURL(path).href)
  const { secretKind } = await load('secrets.mjs')
  const kinds = [...readFileSync(path, 'utf8').split('const shaped = [')[1].split('\n]')[0].matchAll(/^ {2}\['([^']+)'/gm)].map(([, kind]) => kind)
  assert.ok(kinds.length >= 11)
  assert.deepEqual(kinds.filter(kind => !Object.hasOwn(samples, kind)), [], '検体の無い種類がある')
  for (const [kind, value] of Object.entries(samples)) assert.deepEqual([secretKind(value), findSecrets(value).some(({ rule }) => rule === kind)], [kind, true], kind)
})

test('V100-12 Basic の値は、パスワードが空でも、ASCII でない文字を含んでも、両方の検査が見つける', async () => {
  const { findSecrets } = await import(pathToFileURL(join(toolkit, 'scripts/native/secrets.mjs')).href)
  const { secretKind } = await load('secrets.mjs')
  // 種が同じなら同じ値になる、合成の値。
  let seed = 20261226
  const next = limit => (seed = seed * 48271 % 2147483647) % limit
  const word = (letters, length) => Array.from({ length }, () => letters[next(letters.length)]).join('')
  const ascii = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789', japanese = 'あいうえおかきくけこさしすせそ合言葉秘密鍵長考中', western = 'áéíóúñçßÄÖÜabcdefgh'
  const forms = {
    'ふつう': () => Buffer.from(`user${next(100)}:${word(ascii, 12)}`), 'パスワードが空': () => Buffer.from(`${word(ascii, 16 + next(20))}:`),
    '日本語': () => Buffer.from(`user${next(100)}:${word(japanese, 5 + next(8))}`), '1 バイトの文字': () => Buffer.from(`user${next(100)}:${word(western, 12)}`, 'latin1')
  }
  for (const [form, make] of Object.entries(forms)) {
    const texts = Array.from({ length: 300 }, () => `Authorization: Basic ${make().toString('base64')}`)
    assert.deepEqual([texts.filter(text => !findSecrets(text).length).length, texts.filter(text => !secretKind(text)).length], [0, 0], `${form}: 見つけ損ねた数（生成器、共有）`)
  }
  for (const text of ['Basic authenticationHeaderValue を使う', 'Basic AuthenticationMiddleware の設定', 'Basic sources/example/core/skills/v2/SKILL.md']) assert.deepEqual([findSecrets(text).length, secretKind(text)], [0, undefined], text)
})

// --- 完了の判定と許可 ---------------------------------------------------------------------------------------

test('V100-15 完了の判定と許可を表す項目は、最上位と 1 段下にあれば、設定に書かない', async () => {
  const sample = project()
  const refused = [...['approved', 'approval', 'permission', 'permissions', 'authorized', 'completed', 'done', 'status', 'Approved', 'STATUS'].map(name => ({ [name]: true })),
    { 公開: { approved: true } }, { licenses: [{ id: 'a' }, { status: '完了' }] }]
  await each(refused, async value => {
    for (const more of [[], ['--apply']]) await sample.refuse('APPROVAL_FOUND', put(...more), { input: JSON.stringify({ formatVersion: 1, ...value }) })
  })
  assert.deepEqual(sample.list('.agent'), [])
  // 2 段より下と、名前の一部だけが同じ項目は、止めない。
  await sample.pass(put('--apply'), { input: JSON.stringify({ formatVersion: 1, a: { b: { status: 1 } }, statusBar: true, 完了: '保存先の名前', doneLabel: '済' }) })
})

test('V100-15 Schema が定めている項目なら、判定と許可の名前でも書ける', async () => {
  const sample = project()
  const { sha } = await sample.pass(['settings', 'get', ...place])
  const input = JSON.stringify({ formatVersion: 1, status: 'on', tools: [{ permissions: 'read' }] })
  const item = properties => ({ type: 'object', properties })
  const named = item({ formatVersion: { const: 1 }, status: { enum: ['on', 'off'] }, tools: { type: 'array', items: item({ permissions: { type: 'string' } }) } })
  for (const properties of [{}, { status: {} }, { tools: named.properties.tools }, { status: {}, tools: { type: 'array', items: item({}) } }]) {
    await sample.refuse('APPROVAL_FOUND', put('--schema', file('部分.json', item(properties))), { input })
  }
  await sample.pass(put('--schema', file('全部.json', named), '--sha', sha, '--apply'), { input })
  // 名前の決まっていない項目の並びは、additionalProperties の Schema をたどる。
  await sample.pass(put('--schema', file('対応.json', { type: 'object', additionalProperties: item({ done: { type: 'boolean' } }), properties: { formatVersion: {} } })), { input: '{"formatVersion":1,"a":{"done":true}}' })
})

// --- Schema -------------------------------------------------------------------------------------------------

const schema = { $schema: 'https://json-schema.org/draft/2020-12/schema', type: 'object', required: ['formatVersion', 'format'], additionalProperties: false,
  properties: { formatVersion: { const: 1 }, format: { enum: ['pdf', 'html'] }, margins: { type: 'array', maxItems: 4, items: { type: 'integer', minimum: 0 } } } }

test('V100-12 設定は、渡された Schema と照合し、合わなければ書かず、渡さない', async () => {
  const sample = project()
  const given = ['--schema', file('設定.schema.json', schema)]
  const wrong = JSON.stringify({ formatVersion: 1, margins: [1, -2, 'x'], 別の項目: '値は出さない' })
  for (const more of [[], ['--apply']]) {
    const { problems, stdout } = await sample.refuse('SCHEMA_MISMATCH', put(...given, ...more), { input: wrong })
    assert.deepEqual(problems.map(({ path }) => path).sort(), ['/', '/margins/1', '/margins/2', '/別の項目'])
    assert.ok(!stdout.includes('値は出さない'))
  }
  assert.deepEqual(sample.list('.agent'), [])
  const saved = await sample.pass(put(...given, '--apply'), { input: '{"formatVersion":1,"format":"pdf","margins":[1,2]}' })
  assert.equal(saved.schemaChecked, true)
  assert.equal((await sample.pass(['settings', 'get', ...place, ...given])).schemaChecked, true)
  // 渡さなければ、照合していないことが分かる。
  assert.equal((await sample.pass(['settings', 'get', ...place])).schemaChecked, false)
  assert.equal((await sample.pass(put('--sha', saved.sha, '--apply'), { input: wrong })).schemaChecked, false)
  // 第三者が用意したものや、Schema なしで書かれたものは、読むときに止まる。
  const { value, problems } = await sample.refuse('SCHEMA_MISMATCH', ['settings', 'get', ...place, ...given])
  assert.deepEqual([value, problems.length], [undefined, 4])
})

test('V100-12 使えない Schema では、照合したことにせずに止まる', async () => {
  const sample = project()
  const cases = ['{', '[]', 'true', '"x"', Buffer.from('\ufeff{}', 'utf16le'), ...[
    { $ref: '#/$defs/a' }, { anyOf: [{}] }, { format: 'date' }, { properties: { a: { oneOf: [] } } }, { items: { not: {} } }, { additionalProperties: { if: {} } },
    { type: 'text' }, { type: [] }, { enum: [] }, { enum: [{}] }, { const: [] }, { pattern: '(' }, { pattern: 1 }, { minLength: -1 }, { maximum: '1' }, { required: 'a' }, { properties: [] },
    { properties: { a: true } }, { items: false }, { additionalProperties: 'x' }
  ].map(value => JSON.stringify(value))]
  await each(cases, async (contents, i) => {
    const given = ['--schema', file(`使えない ${i}.json`, contents)]
    await sample.refuse('SCHEMA_INVALID', put(...given, '--apply'), { input: '{"formatVersion":1}' })
  })
  await sample.refuse('SCHEMA_INVALID', ['settings', 'get', ...place, '--schema', join(home, '無い.json')])
  assert.deepEqual(sample.list('.agent'), [])
})

test('V100-12 検証器の判定は、語の意味のとおりで、生成器の検証器とも一致する', async () => {
  const { problemsIn, readSchema } = await load('schema.mjs')
  const { validateSchema } = await import(pathToFileURL(join(toolkit, 'scripts/native/schema.mjs')).href)
  const table = [
    [{ type: 'object' }, [{}], [[], null, 'x', 1]], [{ type: 'array' }, [[]], [{}, null]], [{ type: 'integer' }, [1, -1, 1.0], [1.5, '1', null]], [{ type: 'number' }, [1.5], ['1']],
    [{ type: 'null' }, [null], [0, '', false]], [{ type: 'boolean' }, [false], [0, null]], [{ type: ['string', 'null'] }, ['', null], [0, []]], [{ const: 1 }, [1], ['1', true, null]],
    [{ enum: ['a', null, 1] }, ['a', null, 1], ['b', false, '1']], [{ pattern: '^[a-z]+$' }, ['a', 1, null], ['A', 'a\n', '']], [{ minLength: 2, maxLength: 3 }, ['ab', '\u{20bb7}\u{20bb7}', 1], ['a', 'abcd', '\u{20bb7}']],
    [{ minimum: 1, maximum: 2 }, [1, 2, '9'], [0.9, 2.1]], [{ minItems: 1, maxItems: 2 }, [[1], [1, 2], {}], [[], [1, 2, 3]]], [{ items: { type: 'string' } }, [[], ['a'], {}], [['a', 1]]],
    [{ required: ['a'] }, [{ a: null }, [], 'x'], [{}, { b: 1 }]], [{ properties: { a: { type: 'string' } } }, [{}, { a: '' }, { b: 1 }], [{ a: 1 }]],
    [{ properties: { a: {} }, additionalProperties: false }, [{}, { a: 1 }, [1]], [{ b: 1 }, { a: 1, __proto: 1 }]], [{ properties: { a: {} }, additionalProperties: { type: 'integer' } }, [{ a: 'x', b: 1 }], [{ b: 'x' }]],
    [{ properties: { a: { properties: { b: { items: { required: ['c'] } } } } } }, [{ a: { b: [{ c: 1 }] } }, { a: 1 }], [{ a: { b: [{}] } }]], [{}, [null, {}, 'x'], []]
  ]
  for (const [given, good, bad] of table) {
    const checked = readSchema(Buffer.from(JSON.stringify(given)))
    for (const [values, wanted] of [[good, true], [bad, false]]) for (const value of values) {
      const shown = `${JSON.stringify(given)} ${JSON.stringify(value)}`
      assert.equal(problemsIn(checked, value).length === 0, wanted, shown)
      assert.equal(validateSchema(given, value).length === 0, wanted, `生成器: ${shown}`)
    }
  }
  // 長い値に、終わりにくい書き方を当てても、固まらない。
  const from = performance.now()
  assert.equal(problemsIn(readSchema(Buffer.from('{"pattern":"^(a+)+$"}')), 'a'.repeat(50_000) + 'b').length, 1)
  assert.ok(performance.now() - from < 1000)
})

test('V100-12 ライセンス情報の Schema は、方針の見本に合い、決まりに反するものを断る', async () => {
  const { problemsIn, readSchema } = await load('schema.mjs')
  const checked = readSchema(readFileSync(join(toolkit, 'skills/mit-license-toolkit/scripts/license/license-info.schema.json')))
  const text = readFileSync(join(toolkit, 'references/policies/license-policy.md'), 'utf8').split('```json')[1].split('```')[0]
  const paths = change => {
    const info = JSON.parse(text)
    change(info, info.licenses[0])
    return problemsIn(checked, info).map(({ path }) => path)
  }
  assert.deepEqual(paths(() => {}), [])
  assert.deepEqual(paths((info, entry) => { delete entry.author; delete entry.label; entry.copyright_year = '2024-2026'; entry.copyright_holder = '山田 花子' }), [])
  for (const [change, path] of [[info => { delete info.version }, '/'], [info => { info.note = 1 }, '/note'], [(_, entry) => { delete entry.copyright_holder }, '/licenses/0'], [(_, entry) => { entry.id = 'Acme Co' }, '/licenses/0/id'],
    [(_, entry) => { entry.type = 'Apache-2.0' }, '/licenses/0/type'], [(_, entry) => { entry.copyright_year = '26' }, '/licenses/0/copyright_year'], [(_, entry) => { entry.copyright_holder = '{name}' }, '/licenses/0/copyright_holder'],
    [(_, entry) => { entry.copyright_holder = ' \u3000' }, '/licenses/0/copyright_holder'], [(_, entry) => { entry.author = 'a\nb' }, '/licenses/0/author'], [(_, entry) => { entry.approved = true }, '/licenses/0/approved']]) {
    assert.deepEqual(paths(change), [path])
  }
})

// --- 入力の渡し方 -------------------------------------------------------------------------------------------

test('V100-15 保存する JSON は、UTF-8 のファイルでも標準入力でも渡せる', async () => {
  const sample = project()
  const value = { formatVersion: 1, name: '山田 花子（𠮷野家）' }
  let sha = 'none'
  const save = async (args, options) => {
    ;({ sha } = await sample.pass(put('--sha', sha, ...args, '--apply'), options))
    assert.deepEqual((await sample.pass(['settings', 'get', ...place])).value, value)
  }
  await save(['--input', file('保存 する.json', value)])
  await save(['--input', file('BOM.json', '\ufeff' + JSON.stringify(value, null, 2).replaceAll('\n', '\r\n'))])
  await save([], { input: JSON.stringify(value) })
  // --input があれば、標準入力は見ない。相対パスは、作業ディレクトリから数える。
  mkdirSync(join(home, '作業先'))
  file('作業先/下書き.json', value)
  await save(['--input', '下書き.json'], { cwd: join(home, '作業先'), input: '{"formatVersion":1,"name":"標準入力"}' })
  for (const [contents, shown] of [[Buffer.from('\ufeff' + JSON.stringify(value), 'utf16le'), /UTF-8/], ['{', /JSON/], ['[]', /formatVersion/], [`{"formatVersion":1,"a":${'['.repeat(60)}${']'.repeat(60)}}`, /50 段/]]) {
    assert.match((await sample.refuse('INPUT_INVALID', put('--input', file('読めない.json', contents), '--apply'))).message, shown)
  }
  await sample.refuse('INPUT_INVALID', put('--input', join(home, '無い.json')))
  await sample.refuse('INPUT_INVALID', put('--input', home))
  await sample.refuse('FILE_TOO_LARGE', put('--input', file('大きい.json', { formatVersion: 1, a: 'x'.repeat(2 ** 20) })))
  assert.equal((await call(['settings', 'get', ...place, '--root', sample.root])).sha, sha)
})
