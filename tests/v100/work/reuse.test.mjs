// V100-15　再実施。プラグインごとの設定の再利用と分離、競合する保存、前の版との混在。期待値は、設計書の 7.3 節・7.4 節と、
// 9.2 節の V100-15 の行による。
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { mkdirSync, readFileSync, rmSync, rmdirSync } from 'node:fs'
import { test } from 'node:test'
import { afterReading, beforeDraft, beforeLock, beforeReplacement, callFormer, clockAt, each, install, project, rule,
  slowReplacement, standard, wide, withoutLock, work } from './bench.mjs'

const at = (plugin, file = 'settings.json') => ['--plugin', plugin, '--file', file]
const folder = plugin => `.agent/.local/plugins/${plugin}`
const save = (sample, plugin, value, ...more) =>
  sample.pass(['settings', 'put', ...at(plugin), '--apply', ...more], { input: JSON.stringify(value) })
const read = async (sample, plugin, file) => sample.pass(['settings', 'get', ...at(plugin, file)])

test('V100-15 別の作業 ID で再実施しても、同じプラグインの設定と状態を使える', async () => {
  const sample = project()
  const first = await sample.start('資料変換')
  await save(sample, 'convert-doc', { formatVersion: 1, format: 'pdf' })
  await sample.pass(['settings', 'put', ...at('convert-doc', 'state.json'), '--apply'], { input: '{"formatVersion":2,"design":"紺"}' })
  const second = await sample.start('資料再変換')
  assert.notEqual(first.task, second.task)
  assert.deepEqual((await read(sample, 'convert-doc')).value, { formatVersion: 1, format: 'pdf' })
  assert.deepEqual((await read(sample, 'convert-doc', 'state.json')).value, { formatVersion: 2, design: '紺' })
  assert.deepEqual(sample.list(folder('convert-doc')), ['settings.json', 'state.json'])
  // 人が読める形で置く。
  assert.equal(sample.load(`${folder('convert-doc')}/settings.json`), '{\n  "formatVersion": 1,\n  "format": "pdf"\n}\n')
})

test('V100-15 別のプラグインと別の案件の設定は、混ざらない', async () => {
  const [one, two] = [project(), project()]
  await save(one, 'convert-doc', { formatVersion: 1, owner: '案件 1' })
  await save(one, 'convert-doc.extra', { formatVersion: 1, owner: '名前の似たプラグイン' })
  await save(two, 'convert-doc', { formatVersion: 1, owner: '案件 2' })
  const none = await read(one, 'connector')
  assert.deepEqual([none.sha, none.value, one.list(folder('connector'))], ['none', null, []])
  assert.deepEqual(await Promise.all([[one, 'convert-doc'], [one, 'convert-doc.extra'], [two, 'convert-doc']]
    .map(async ([sample, plugin]) => (await read(sample, plugin)).value.owner)), ['案件 1', '名前の似たプラグイン', '案件 2'])
  assert.equal((await read(two, 'convert-doc.extra')).sha, 'none')
})

test('V100-15 プラグインとファイルの名前は、それぞれ単一の名前だけを受け付ける', async () => {
  const sample = project()
  const plugins = ['', '.', '..', '../work', 'a/b', 'a\\b', 'A', '-a', 'a-', 'a--b', 'a..b', 'a.', 'a b', 'あ', 'con', 'nul.x', 'a'.repeat(65)]
  const files = ['workspace.json', 'Workspace.json', '', '.json', '../a.json', 'a/b.json', 'a\\b.json', 'a.txt', 'a.JSON', 'a.json.', 'a b.json', 'c:a.json', 'con.json', 'a.json.lock', '設定.json']
  await each([...plugins.map(name => [name, 'a.json']), ...files.map(name => ['a', name])], ([plugin, file]) =>
    sample.refuse('USAGE', ['settings', 'put', `--plugin=${plugin}`, `--file=${file}`, '--apply'], { input: '{"formatVersion":1}' }))
  await sample.refuse('USAGE', ['settings', 'get', '--plugin', '..', '--file', 'a.json'])
  assert.deepEqual(sample.list('.agent'), [])
  for (const plugin of ['a', '1', 'acme.tools', 'a'.repeat(64)]) await save(sample, plugin, { formatVersion: 1 })
})

test('V100-15 保存は、読んだときの SHA-256 が合うときだけ置き換える', async () => {
  const sample = project()
  const put = (value, ...more) => ['settings', 'put', ...at('convert-doc'), ...more]
  const path = `${folder('convert-doc')}/settings.json`
  // 無かったときは none。プレビューは書かない。
  assert.deepEqual([(await read(sample, 'convert-doc')).sha, (await sample.pass(put(), { input: '{"formatVersion":1}' })).conflict], ['none', false])
  assert.deepEqual(sample.list('.agent'), [])
  const { sha } = await sample.pass(put({}, '--sha', 'none', '--apply'), { input: '{"formatVersion":1,"a":1}' })
  assert.equal((await read(sample, 'convert-doc')).sha, sha)
  const stale = readFileSync(sample.at(path))
  // 無いつもりの保存、指定の無い保存、違う SHA の保存は、既にあるものを上書きしない。
  for (const more of [['--sha', 'none'], [], ['--sha', '0'.repeat(64)]]) {
    assert.equal((await sample.pass(put({}, ...more), { input: '{"formatVersion":1,"a":2}' })).conflict, true)
    assert.equal((await sample.refuse('SETTINGS_CONFLICT', put({}, ...more, '--apply'), { input: '{"formatVersion":1,"a":2}' })).sha, sha)
  }
  assert.deepEqual([readFileSync(sample.at(path)), sample.list(folder('convert-doc'))], [stale, ['settings.json']])
  const next = await sample.pass(put({}, '--sha', sha, '--apply'), { input: '\ufeff{"formatVersion":1,"a":2}\r\n' })
  assert.deepEqual([(await read(sample, 'convert-doc')).value, (await read(sample, 'convert-doc')).sha], [{ formatVersion: 1, a: 2 }, next.sha])
  // 消された後に、前の SHA で書き戻さない。
  rmSync(sample.at(path))
  assert.equal((await sample.refuse('SETTINGS_CONFLICT', put({}, '--sha', next.sha, '--apply'), { input: '{"formatVersion":1}' })).sha, 'none')
})

async function saveTogether(count, script) {
  const sample = project()
  const { sha } = await save(sample, 'convert-doc', { formatVersion: 1, by: '前' })
  const made = await Promise.all(Array.from({ length: count }, (_, i) => sample.run(
    ['settings', 'put', ...at('convert-doc'), '--sha', sha, '--owner', `AI-${i}`, '--apply'],
    { script, input: JSON.stringify({ formatVersion: 1, by: i, body: String(i).repeat(10_000) }) })))
  return { sample, made, won: made.flatMap((result, i) => (result.ok ? [i] : [])) }
}

test('V100-15 競合する保存は、後から来た側が止まり、内容が壊れない', async () => {
  for (const script of [standard, install(slowReplacement(400))]) {
    const { sample, made, won } = await saveTogether(12, script)
    assert.equal(won.length, 1)
    for (const result of made) if (!result.ok) assert.match(result.reason, /^SETTINGS_(?:LOCKED|CONFLICT)$/)
    const kept = await read(sample, 'convert-doc')
    assert.deepEqual([kept.sha, kept.value], [made[won[0]].sha, { formatVersion: 1, by: won[0], body: String(won[0]).repeat(10_000) }])
    assert.deepEqual(sample.list(folder('convert-doc')), ['settings.json'])
  }
  const { won } = await saveTogether(12, install(slowReplacement(1500), withoutLock))
  assert.ok(won.length > 1, '排他を外しても見分けられないので、試験になっていない')
})

test('V100-15 残った設定のロックも、期限と利用者の確認で解ける', async () => {
  const sample = project()
  const lock = `${folder('convert-doc')}/settings.json.lock`
  const record = minutes => JSON.stringify({ owner: 'codex-1', pid: 1, target: 'convert-doc/settings.json', token: 'x',
    acquiredAt: new Date(Date.now() - minutes * 60_000).toISOString() })
  sample.put(`${lock}/owner.json`, record(5))
  const refused = await sample.refuse('SETTINGS_LOCKED', ['settings', 'put', ...at('convert-doc'), '--apply'], { input: '{"formatVersion":1}' })
  assert.deepEqual([refused.lock.owner, refused.lock.target], ['codex-1', 'convert-doc/settings.json'])
  const unlock = ['unlock', ...at('convert-doc')]
  await sample.refuse('LOCK_RECENT', [...unlock, '--confirmed', '--apply'])
  sample.put(`${lock}/owner.json`, record(60))
  await sample.refuse('LOCK_UNCONFIRMED', [...unlock, '--apply'])
  await sample.pass([...unlock, '--confirmed', '--apply'])
  await save(sample, 'convert-doc', { formatVersion: 1 })
  await sample.refuse('LOCK_NOT_FOUND', [...unlock, '--confirmed', '--apply'])
})

test('V100-15 作業フォルダを消しても、設定と資源は残り、次の作業から使える', async () => {
  const sample = project()
  const { folder: finished } = await sample.start('資料変換')
  await save(sample, 'convert-doc', { formatVersion: 1, design: '紺' })
  sample.put(`${folder('convert-doc')}/designs/紺.css`, 'x')
  const before = sample.everything('.agent/.local/plugins')
  rmSync(sample.at(finished), { recursive: true })
  assert.deepEqual(sample.everything('.agent/.local/plugins'), before)
  await sample.start('資料再変換')
  assert.equal((await read(sample, 'convert-doc')).value.design, '紺')
})

test('V100-15 書式版の新しい設定、壊れた設定、書式版の無い設定を、上書きしない', async () => {
  const path = `${folder('convert-doc')}/settings.json`
  const cases = [['SETTINGS_NEWER', '{"formatVersion":3,"新しい項目":1}'], ['SETTINGS_INVALID', '{"formatVersion":1,'], ['SETTINGS_INVALID', ''],
    ['SETTINGS_INVALID', '[]'], ['SETTINGS_INVALID', '{"format":"pdf"}'], ['SETTINGS_INVALID', '{"formatVersion":"2"}']]
  await each(cases, async ([reason, contents]) => {
    const sample = project()
    sample.put(path, contents)
    const sha = createHash('sha256').update(contents).digest('hex')
    for (const more of [['--apply'], ['--sha', sha], ['--sha', sha, '--apply']]) {
      await sample.refuse(reason, ['settings', 'put', ...at('convert-doc'), ...more], { input: '{"formatVersion":2}' })
      assert.deepEqual([sample.load(path), sample.list(folder('convert-doc'))], [contents, ['settings.json']])
    }
  })
})

test('V100-15 書式版の違う設定には、上げる向きでも書かない。新しい書式は、新しい名前のファイルに書く', async () => {
  const sample = project()
  const { sha } = await save(sample, 'convert-doc', { formatVersion: 1, design: '紺' })
  const path = `${folder('convert-doc')}/settings.json`
  const before = sample.load(path)
  for (const more of [[], ['--apply']]) {
    const { message } = await sample.refuse('SETTINGS_FORMAT_CHANGED', ['settings', 'put', ...at('convert-doc'), '--sha', sha, ...more], { input: '{"formatVersion":2}' })
    assert.match(message, /新しい名前のファイル/)
  }
  assert.equal(sample.load(path), before)
  await sample.pass(['settings', 'put', ...at('convert-doc', 'settings-2.json'), '--apply'], { input: '{"formatVersion":2}' })
  // 前の版が動いているホストからも、前のファイルは読めて、書ける。
  assert.deepEqual((await read(sample, 'convert-doc')).value, { formatVersion: 1, design: '紺' })
  await save(sample, 'convert-doc', { formatVersion: 1, design: '茶' }, '--sha', sha)
})

test('V100-15 最初に読んだ設定が --sha と違えば、その後に新しい書式版へ戻っても、上書きしない', async () => {
  const sample = project()
  const path = `${folder('convert-doc')}/settings.json`
  const newer = '{"formatVersion":9}'
  sample.put(path, '{"formatVersion":2}')
  const args = ['settings', 'put', ...at('convert-doc'), '--sha', createHash('sha256').update(newer).digest('hex'), '--apply']
  const { result } = await sample.during(args, install(...afterReading), () => sample.put(path, newer), { input: '{"formatVersion":2}' })
  assert.deepEqual([result.reason, sample.load(path)], ['SETTINGS_CONFLICT', newer])
})

test('V100-15 照合してからロックを取るまでの間に設定が変われば、.gitignore も設定も変えずに止まる', async () => {
  const sample = project({ ignored: false })
  const { sha } = await save(sample, 'convert-doc', { formatVersion: 1 })
  const path = `${folder('convert-doc')}/settings.json`
  const { result } = await sample.during(['settings', 'put', ...at('convert-doc'), '--sha', sha, '--gitignore', 'add', '--apply'], install(...beforeLock),
    () => sample.put(path, '{"formatVersion":1,"by":"ほかの AI"}'), { input: '{"formatVersion":1}' })
  assert.deepEqual([result.reason, sample.load(path), sample.list('.').includes('.gitignore')], ['SETTINGS_CONFLICT', '{"formatVersion":1,"by":"ほかの AI"}', false])
  assert.deepEqual(sample.list(folder('convert-doc')), ['settings.json'], '書けなかった保存の答えが残った')
  // 置き換えの直前に変わった場合も、上書きしない。
  const { sha: next } = await read(sample, 'convert-doc')
  const late = await sample.during(['settings', 'put', ...at('convert-doc'), '--sha', next, '--apply'], install(beforeDraft),
    () => sample.put(path, '{"formatVersion":2}'), { input: '{"formatVersion":1}' })
  assert.deepEqual([late.result.reason, sample.load(path), sample.list(folder('convert-doc'))], ['SETTINGS_CONFLICT', '{"formatVersion":2}', ['settings.json']])
})

test('V100-15 書式に合わない JSON は、保存しない', async () => {
  const sample = project()
  const deep = `{"formatVersion":1,"a":${'['.repeat(100_000)}${']'.repeat(100_000)}}`
  await each(['', 'null', '[]', '"x"', '{', '{}', '{"formatVersion":"1"}', '{"formatVersion":0}', '{"formatVersion":1.5}', '{"formatVersion":-1}',
    '{"formatVersion":1}{}', '{"formatVersion":1,"id":12345678901234567890}', '{"formatVersion":1,"id":-1e999}', deep,
    Buffer.from([...Buffer.from('{"formatVersion":1,"a":"'), 0x83, 0x5c, ...Buffer.from('"}')])],
  input => sample.refuse('INPUT_INVALID', ['settings', 'put', ...at('convert-doc'), '--apply'], { input }))
  await sample.refuse('FILE_TOO_LARGE', ['settings', 'put', ...at('convert-doc'), '--apply'], { input: JSON.stringify({ formatVersion: 1, a: 'x'.repeat(2 ** 20) }) })
  assert.deepEqual(sample.list('.agent'), [])
  // 丸めなくても表せる数と、見えない文字は、そのまま戻る。ファイルの中でも、見えない文字は \\u の表記にする。
  const value = { formatVersion: 1, numbers: [0.1, -1.5e-7, 9007199254740991, 1e21], text: 'a\u202eb\nc', __proto: {}, 日本語: '値' }
  await save(sample, 'convert-doc', value)
  assert.deepEqual((await read(sample, 'convert-doc')).value, value)
  assert.ok(sample.load(`${folder('convert-doc')}/settings.json`).includes('"a\\u202eb\\nc"'))
})

test('V100-15 作業の外での保存は、コミットの無い案件や未除外の場所でも、止めずに続く。答えは、そのプラグインの領域に残る', async () => {
  const sample = project({ ignored: false, committed: false })
  const script = install(clockAt('2026-12-26T00:00:00Z'))
  const answers = `${folder('convert-doc')}/workspace.json`
  const seen = async (plugin = 'convert-doc') => { const { ignored, gitignoreAnswer } = await read(sample, plugin); return [ignored, gitignoreAnswer] }
  assert.deepEqual(await seen(), [false, null])
  const made = await save(sample, 'convert-doc', { formatVersion: 1 })
  assert.deepEqual([made.ignored, made.gitignoreAnswer, sample.list('.').includes('.gitignore')], [false, null, false])
  assert.deepEqual(sample.list(folder('convert-doc')), ['settings.json'])
  const put = (sha, ...more) => ['settings', 'put', ...at('convert-doc'), '--sha', sha, ...more]
  // プレビューは残さない。
  assert.equal((await sample.pass(put(made.sha, '--gitignore', 'skip'), { input: '{"formatVersion":1}' })).gitignoreAnswer, 'skip')
  assert.deepEqual(await seen(), [false, null])
  const skipped = await sample.pass(put(made.sha, '--gitignore', 'skip', '--apply'), { script, input: '{"formatVersion":1}' })
  assert.deepEqual([skipped.ignored, skipped.gitignoreAnswer, sample.list('.').includes('.gitignore')], [false, 'skip', false])
  assert.deepEqual(JSON.parse(sample.load(answers)), { formatVersion: 1, gitignore: 'skip', answeredAt: '2026-12-26T00:00:00.000Z' })
  // 次からは尋ねなくてよい。別のファイルの保存でも、同じ答えが返る。別のプラグインには及ばない。
  assert.deepEqual([await seen(), await seen('connector')], [[false, 'skip'], [false, null]])
  const next = await sample.pass(['settings', 'put', ...at('convert-doc', 'state.json'), '--apply'], { input: '{"formatVersion":1}' })
  assert.deepEqual([next.ignored, next.gitignoreAnswer], [false, 'skip'])
  // 同じ答えなら、記録を書き換えない。
  const { sha } = await sample.pass(put(skipped.sha, '--gitignore', 'skip', '--apply'), { input: '{"formatVersion":1}' })
  assert.equal(JSON.parse(sample.load(answers)).answeredAt, '2026-12-26T00:00:00.000Z')
  const added = await sample.pass(put(sha, '--gitignore', 'add', '--apply'), { input: '{"formatVersion":1}' })
  assert.deepEqual([added.ignored, added.gitignoreAnswer, sample.load('.gitignore')], [true, 'add', `${rule}\n`])
  // 設定を置くフォルダだけ、除外を取り消した案件。ほかのプラグインの分は、除外されたまま。
  sample.put('.gitignore', '/.agent/.local/*\n!/.agent/.local/plugins/\n/.agent/.local/plugins/*\n!/.agent/.local/plugins/convert-doc/\n')
  assert.deepEqual([(await seen())[0], (await seen('other'))[0]], [false, true])
  // フォルダの中の、設定のファイルだけを取り消した案件。
  const { path } = await read(sample, 'convert-doc')
  sample.put('.gitignore', `/.agent/.local/plugins/*/*\n!/${path}\n`)
  assert.deepEqual([(await seen())[0], (await seen('other'))[0]], [false, true])
  assert.equal(JSON.parse(sample.load(answers)).gitignore, 'add')
})

test('V100-15 読めない答えの記録は、答えとして扱わず、上書きもしない', async () => {
  const sample = project({ ignored: false })
  const answers = `${folder('convert-doc')}/workspace.json`
  for (const contents of ['{', '[]', '{"formatVersion":2,"gitignore":"skip"}', '{"formatVersion":1,"gitignore":"yes"}', '{"formatVersion":1}']) {
    sample.put(answers, contents)
    assert.equal((await read(sample, 'convert-doc')).gitignoreAnswer, null, contents)
    const { message } = await sample.refuse('SETTINGS_INVALID', ['settings', 'put', ...at('convert-doc'), '--gitignore', 'skip', '--apply'], { input: '{"formatVersion":1}' })
    assert.match(message, /workspace\.json/)
    assert.deepEqual([sample.load(answers), sample.list(folder('convert-doc'))], [contents, ['workspace.json']])
  }
})

// --- 前の版との混在 -----------------------------------------------------------------------------------------

test('V100-15 前の版と新しい版が同じ progress.md を交互に書いても、どちらの追記も残り、どちらでも再開できる', async () => {
  const sample = project()
  sample.put('README.md', '進んだ\n')
  sample.git('commit', '-qam', '進んだ')
  const change = (sha, task, done, status = '進行中') =>
    ['update', '--task', task, '--sha', sha, '--status', status, '--done', done, '--next', '次', '--apply']
  for (const first of ['前の版', '新しい版']) {
    const goal = ['start', '--topic', first, '--goal', '目的', '--apply']
    const made = first === '前の版' ? await callFormer(sample.root, goal) : await sample.pass(goal)
    let { sha } = made
    const file = `${work}/${made.task}/progress.md`
    sample.put(`${work}/${made.task}/結果 (1).md`, 'x')
    const texts = []
    for (let i = 0; i < 6; i++) {
      const old = (i % 2 === 0) === (first === '新しい版')
      const text = `${old ? '前の版' : '新しい版'}の追記 ${i}`
      const args = [...change(sha, made.task, text), ...(i > 3 ? ['--artifact', '結果 (1).md'] : []), ...(!old && i > 1 ? ['--gitignore', 'skip'] : [])]
      const before = sample.load(file)
      const result = old ? await callFormer(sample.root, args) : await sample.pass(args)
      assert.ok(result.ok, `${text} ${result.error}`)
      texts.push(text)
      ;({ sha } = result)
      assert.ok(sample.load(file).startsWith(before))
    }
    const [former, recent] = [await callFormer(sample.root, ['resume', '--task', made.task]), await sample.pass(['resume', '--task', made.task])]
    for (const seen of [former, recent]) {
      assert.deepEqual([seen.sha, seen.contents, seen.artifacts], [sha, sample.load(file), ['結果 (1).md', '結果 (1).md']])
      for (const text of texts) assert.ok(seen.contents.includes(`- 完了${wide}${text}\n`))
    }
    assert.deepEqual([recent.status, recent.gitignoreAnswer], ['進行中', 'skip'])
    // 古い SHA は、どちらの版でも競合になる。相手の版のロックがある間は、どちらも書かない。
    assert.match((await callFormer(sample.root, change(made.sha, made.task, '古い'))).error, /^Progress conflict\. Review draft/)
    await sample.refuse('PROGRESS_CONFLICT', change(made.sha, made.task, '古い'))
    assert.equal(sample.load(file), recent.contents)
  }
})

test('V100-15 前の版が作った名前の作業は、今は新しく作れない名前でも再開できる', async () => {
  const sample = project()
  const { task } = await callFormer(sample.root, ['start', '--topic', 'con', '--goal', '目的', '--apply'])
  await sample.refuse('TOPIC_INVALID', ['start', '--topic', 'con', '--goal', '目的'])
  const { sha } = await sample.pass(['resume', '--task', task])
  await sample.pass(sample.update(task, sha, '--apply'))
})

test('V100-15 前の版と新しい版は、互いのロックを認める', async () => {
  const sample = project()
  const { task, sha, folder: place } = await sample.start('作業')
  const args = ['update', '--task', task, '--sha', sha, '--status', '進行中', '--done', '結果', '--next', '次', '--apply']
  const before = sample.load(`${place}/progress.md`)
  // 新しい版が更新している間（所有者の記録つきのディレクトリ）は、前の版が止まる。
  const { result: { sha: next } } = await sample.during(args, install(beforeReplacement), async () => {
    assert.match((await callFormer(sample.root, args)).error, /^Progress conflict\. Review draft/)
    assert.equal(sample.load(`${place}/progress.md`), before)
  })
  // 前の版が更新している間（空のディレクトリ）は、新しい版が止まる。
  mkdirSync(sample.at(`${place}/progress.md.lock`))
  const refused = await sample.refuse('PROGRESS_LOCKED', args.with(4, next))
  assert.deepEqual([refused.lock.owner, sample.list(`${place}/progress.md.lock`)], [null, []])
  rmdirSync(sample.at(`${place}/progress.md.lock`))
  await sample.pass(args.with(4, next))
})

test('V100-15 前回の「完了」や答えを、次の作業へ引き継がない', async () => {
  const sample = project()
  const first = await sample.start('資料変換', '--gitignore', 'skip')
  await sample.pass(['update', '--task', first.task, '--sha', first.sha, '--status', '完了', '--done', '公開まで承認済み', '--next', 'なし', '--apply'])
  assert.equal((await sample.pass(['resume', '--task', first.task])).status, '完了')
  const second = await sample.start('資料変換')
  assert.notEqual(second.task, first.task)
  const seen = await sample.pass(['resume', '--task', second.task])
  assert.deepEqual([seen.status, seen.gitignoreAnswer, seen.artifacts], ['進行中', null, []])
  assert.doesNotMatch(seen.contents, /公開まで承認済み|状態\u3000完了/)
  assert.equal((await sample.pass(['resume', '--task', first.task])).status, '完了')
})
