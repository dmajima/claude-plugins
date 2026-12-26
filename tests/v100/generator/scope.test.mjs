// V100-10(a) 版・公開範囲・基準・台帳。期待値は、設計書 8.1 節（validate）、8.2 節（公開範囲の拡大、台帳）、11.2 節（版）から決める。
import assert from 'node:assert/strict'
import { describe, test } from 'node:test'
import { adapter, builtRepository, core, ledgerFile, output, placeSkill, release, setVersion, sourceRepository, targetsFile } from '../support/example.mjs'
import { allTargets, assertPassed, assertRejected, at, categoriesOf, cli, cloned, commit, copyFiles, editJson, editText, explain, filesUnder, git, readJson, readText, remove, snapshot, temporary, write } from '../support/repo.mjs'

const validate = (root, ...extra) => cli(root, ['validate', '--name', 'example', ...extra])
const build = async root => assertPassed(await cli(root, ['build', '--name', 'example', '--apply']), '生成')
const record = (root, type, input, ...extra) => cli(root, ['record', '--name', 'example', '--type', type, '--at', '2026-12-26', '--apply', ...(input ? ['--input', '-'] : []), ...extra], { input: input && JSON.stringify(input) })
const pending = root => record(root, 'pending', null, '--from-validate', '--reason', '試験')
const built = t => cloned(t, 'built', builtRepository)
// 作業用の枝の内容を、公開した状態（main）にする。
const publish = root => { commit(root); git(root, 'branch', '-f', 'main', 'HEAD') }

const claudeSkill = skill => `${adapter('claude-code')}/skills/${skill}.json`

// 検出の対象を全て持つ検体。制限つきの Skill と、リモートの MCP サーバーを足してある。
async function richRepository(root) {
  await sourceRepository(root)
  editJson(root, `${adapter('claude-code')}/agents/inspector.json`, data => { data.frontmatter.disallowedTools = ['Edit', 'Write'] })
  placeSkill(root, 'inner', {}, { portable: 'unsupported', codex: 'unsupported', copilot: 'unsupported' })
  write(root, claudeSkill('inner'), { formatVersion: 1, frontmatter: { 'user-invocable': false } })
  editJson(root, `${core()}/mcp.json`, data => { data.mcpServers.remote = { type: 'streamable-http', url: 'https://example.com/mcp' } })
  editJson(root, targetsFile(), data => {
    data.restrictions = { inner: ['internal'] }
    data.mcpServers.push('remote')
    for (const entry of Object.values(data.targets)) entry.required.push('mcp:remote')
  })
  await release(root, 'example')
}
const rich = t => cloned(t, 'rich', richRepository)

// 増加の種類ごとに、増えたことを挙げるはずの配布先と、その変更。
const growth = {
  '公開する Skill': [allTargets, root => placeSkill(root, 'extra')],
  '許可一覧にあった Skill を出す配布先': [['portable'], root => {
    placeSkill(root, 'extra', {}, { codex: 'unsupported', copilot: 'unsupported', 'claude-code': 'unsupported' })
  }],
  '新しい配布先': [['copilot'], root => {
    copyFiles(at(root, adapter('codex')), at(root, 'client-adapters/copilot/example'), (path, data) => [/^(adapter\.json|readme\.md|host\.md)$/.test(path) ? path : null, data])
    editJson(root, `${adapter('copilot')}/adapter.json`, data => Object.assign(data, { target: 'copilot', host: { name: 'GitHub Copilot CLI', minimumVersion: '1.0.129' }, catalog: { file: '.github/plugin/marketplace.json', id: 'example-copilot-plugins' }, display: { category: 'productivity' } }))
    editJson(root, targetsFile(), data => { data.targets.copilot = structuredClone(data.targets.portable) })
  }],
  'フックのイベント': [['claude-code'], root => editJson(root, `${adapter('claude-code')}/hooks.json`, data => { data.features['edit-advice'].PostToolUse = data.features['edit-advice'].PreToolUse })],
  'フックの matcher': [['claude-code'], root => editJson(root, `${adapter('claude-code')}/hooks.json`, data => { data.features['edit-advice'].PreToolUse[0].matcher += '|Bash' })],
  'フックの matcher を外して全てに当てる': [['codex'], root => editJson(root, `${adapter('codex')}/hooks.json`, data => { delete data.features['edit-advice'].PreToolUse[0].matcher })],
  'allowed-tools': [['claude-code'], root => editJson(root, claudeSkill('inspect'), data => { data.frontmatter['allowed-tools'] = ['Read'] })],
  'MCP の command': [allTargets, root => editJson(root, `${core()}/mcp.json`, data => { data.mcpServers['local-inspector'].command = 'deno' })],
  'MCP の url': [allTargets, root => editJson(root, `${core()}/mcp.json`, data => { data.mcpServers.remote.url = 'https://example.org/mcp' })],
  '新しい MCP サーバー': [['codex'], root => {
    editJson(root, `${core()}/mcp.json`, data => { data.mcpServers.second = { type: 'stdio', command: 'node' } })
    editJson(root, targetsFile(), data => {
      data.mcpServers.push('second')
      for (const [target, entry] of Object.entries(data.targets)) target === 'codex' ? entry.required.push('mcp:second') : entry.unsupported = { ...entry.unsupported, 'mcp:second': '試験のため' }
    })
  }],
  'コマンド': [['claude-code'], root => write(root, `${adapter('claude-code')}/commands/more.md`, '---\ndescription: 足したコマンド\n---\n\n検査する。\n')],
  'コマンドの allowed-tools': [['claude-code'], root => editText(root, `${adapter('claude-code')}/commands/check.md`, text => text.replace('---\n\n', 'allowed-tools: Bash\n---\n\n'))],
  '役割定義の disallowedTools を減らす': [['claude-code'], root => editJson(root, `${adapter('claude-code')}/agents/inspector.json`, data => { data.frontmatter.disallowedTools = ['Write'] })],
  '役割定義の tools': [['claude-code'], root => editJson(root, `${adapter('claude-code')}/agents/inspector.json`, data => { data.frontmatter.tools += ', Bash' })],
  '役割定義の tools の指定を外して全てを許す': [['claude-code'], root => editJson(root, `${adapter('claude-code')}/agents/inspector.json`, data => { delete data.frontmatter.tools })],
  '制限の削除': [['claude-code'], root => {
    remove(root, claudeSkill('inner'))
    editJson(root, targetsFile(), data => { delete data.restrictions })
  }]
}

describe('V100-10(a) 公開範囲の拡大は、台帳の承認待ちに全て書かれていなければ不合格', { concurrency: 6 }, () => {
  for (const [title, [where, change]] of Object.entries(growth)) {
    test(`V100-10(a)・V100-13(a) ${title}の増加`, async t => {
      const root = await rich(t)
      if (title === '新しい配布先') {
        // まだ copilot を持たない状態を、公開した状態にしておく。
        editJson(root, targetsFile(), data => { delete data.targets.copilot })
        remove(root, adapter('copilot'))
        setVersion(root, '0.1.5')
        await build(root)
        publish(root)
      }
      change(root)
      setVersion(root, '0.2.0')
      await build(root)
      const silent = await validate(root)
      assertRejected(silent, 'SCOPE_UNDECLARED', { where: ledgerFile() })
      assert.deepEqual(categoriesOf(silent), ['scope'], explain(silent))
      for (const target of where) assert.ok(silent.errors.some(item => item.detail.startsWith(`${target}/`)), `${target} の増加を挙げる\n${explain(silent)}`)
      assertPassed(await pending(root))
      assertPassed(await validate(root), '承認待ちに書いた後')
    })
  }

  test('V100-13(a) 承認待ちの記載が 1 件でも欠けていれば不合格', async t => {
    const root = await rich(t)
    placeSkill(root, 'extra')
    setVersion(root, '0.2.0')
    await build(root)
    const items = (await validate(root)).errors.map(item => item.detail)
    assert.equal(items.length, 4)
    assertPassed(await record(root, 'pending', { reason: '試験', items: items.slice(1) }))
    const result = await validate(root)
    assertRejected(result, 'SCOPE_UNDECLARED', { detail: items[0] })
    assert.equal(result.errors.length, 1, explain(result))
  })

  // 台帳の決まり（ADR 0004）: 訂正した記録は、無かったものとして数える。
  test('V100-13(a) 訂正した承認待ちは、記載に数えない。足し直せば通る', async t => {
    const root = await rich(t)
    placeSkill(root, 'extra')
    setVersion(root, '0.2.0')
    await build(root)
    assertPassed(await pending(root))
    assertPassed(await validate(root), '検体の確かめ')
    const { seq } = readJson(root, ledgerFile()).events.at(-1)
    assertPassed(await record(root, 'correction', { corrects: seq, reason: '承認を求める理由を書き間違えた' }))
    const result = await validate(root)
    assertRejected(result, 'SCOPE_UNDECLARED', { detail: 'skill:extra' })
    assertPassed(await pending(root))
    assert.deepEqual([...readJson(root, ledgerFile()).events.at(-1).items].sort(), result.errors.map(item => item.detail).sort(), '足し直した内容')
    assertPassed(await validate(root), '足し直した後')
  })

  test('V100-10(a) 前の変更で書いた承認待ちは、今回の増加の記載に数えない', async t => {
    const root = await rich(t)
    const folder = `${core()}/skills/extra`
    const without = readJson(root, targetsFile())
    placeSkill(root, 'extra')
    setVersion(root, '0.2.0')
    await build(root)
    assertPassed(await pending(root))
    publish(root)
    remove(root, folder)
    write(root, targetsFile(), without)
    setVersion(root, '0.3.0')
    await build(root)
    assertPassed(await validate(root), '縮小だけなら、承認待ちは要らない')
    publish(root)
    placeSkill(root, 'extra')
    setVersion(root, '0.4.0')
    await build(root)
    // その PR で書かれていること（8.2 節）。
    assertRejected(await validate(root), 'SCOPE_UNDECLARED')
  })

  test('V100-10(a) 範囲が増えない変更（縮小、文面、結果の追記）には、承認待ちを求めない', async t => {
    const root = await rich(t)
    remove(root, `${adapter('claude-code')}/commands/check.md`)
    editText(root, `${adapter('claude-code')}/readme.md`, text => text.replace(/\n`\/example:check[^\n]*\n/, '\n'))
    editText(root, `${adapter('claude-code')}/host.md`, text => text.replace(' か `/example:check`', ''))
    editJson(root, `${adapter('claude-code')}/agents/inspector.json`, data => { data.frontmatter.tools = 'Read' })
    setVersion(root, '0.2.0')
    await build(root)
    assertPassed(await validate(root))
    publish(root)
    assertPassed(await record(root, 'approved', { approves: [1], by: '利用者本人', merge: '#1' }))
    assertPassed(await validate(root), '承認の結果を追記しただけ')
  })
})

describe('V100-10(a) 版の検査', { concurrency: 6 }, () => {
  const reword = root => editJson(root, `${core()}/plugin.json`, data => { data.description = '説明を変えた検体' })
  const changes = {
    '正本': root => editText(root, `${core()}/scripts/lib/checks.mjs`, text => `${text}\n// 足した行\n`),
    'アダプター': root => editText(root, `${adapter('codex')}/readme.md`, text => `${text}\n足した説明。\n`),
    '共有の正本': root => editText(root, 'sources/_shared/launch/entry.mjs', text => `${text}\n// 足した行\n`),
    '公開する範囲': root => editJson(root, targetsFile(), data => { data.targets.portable.unsupported['hook:edit-advice'] = '理由の書き方を変えた' })
  }
  for (const [title, change] of Object.entries(changes)) {
    test(`V100-10(a) ${title}が原因で配布物が変わったのに、版が同じ`, async t => {
      const root = await built(t)
      change(root)
      await build(root)
      const result = await validate(root)
      assertRejected(result, 'VERSION_NOT_RAISED')
      assert.deepEqual(categoriesOf(result), ['version'], explain(result))
      setVersion(root, '0.1.1')
      await build(root)
      assertPassed(await validate(root), '版を上げた後')
    })
  }

  // 11.2 節: 版は、前の掲載版（カタログが参照している配布物の版）から変わったら上げる。公開の前の枝では、まだ誰にも届いていない。
  test('V100-10(a) 公開の前の枝の上の版とは比べない。カタログが新しい配布物を指していれば比べる', async t => {
    const root = await built(t)
    const change = async text => { editText(root, `${core()}/skills/inspect/README.md`, before => `${before}\n${text}\n`); await build(root) }
    setVersion(root, '0.2.0')
    await change('枝で直した。')
    const base = commit(root, '枝の上の 0.2.0')
    await change('もう一度直した。')
    assertPassed(await validate(root, '--base', base), '同じ 0.2.0 のまま、内容が変わった')
    assertPassed(await validate(root), '公開の枝の 0.1.0 より上')
    setVersion(root, '0.1.9')
    await build(root)
    assertRejected(await validate(root, '--base', base), 'VERSION_NOT_RAISED', { detail: '下がった' })
    // 基準のカタログに載っていれば、同じ番号で内容を変えられない。
    setVersion(root, '0.2.0')
    await build(root)
    assertPassed(await cli(root, ['register', '--name', 'example', '--target', 'copilot', '--apply']))
    const listed = commit(root, '枝の上で載せた')
    await change('載せた後に直した。')
    assertRejected(await validate(root, '--base', listed), 'VERSION_NOT_RAISED', { detail: '0.2.0 から 0.2.0' })
  })

  test('V100-10(a) 版が下がった、欠番は認める、配布物が変わらなければ上げなくてよい', async t => {
    const root = await built(t)
    editText(root, `${core()}/skills/inspect/evals/case-01_missing_manifest.md`, text => `${text}\n- 足した期待\n`)
    assertPassed(await validate(root), '配布しない評価ケースだけの変更')
    reword(root)
    setVersion(root, '0.0.9')
    await build(root)
    assertRejected(await validate(root), 'VERSION_NOT_RAISED')
    setVersion(root, '0.7.0')
    await build(root)
    assertPassed(await validate(root), '欠番')
  })

  test('V100-10(a) 版は数値で比べる（0.9.0 より 0.10.0 が上）', async t => {
    const root = await built(t)
    setVersion(root, '0.9.0')
    await build(root)
    publish(root)
    reword(root)
    setVersion(root, '0.10.0')
    await build(root)
    assertPassed(await validate(root))
  })

  test('V100-10(a) 一度公開した番号を、違う内容で再利用する', async t => {
    const root = await built(t)
    const first = readJson(root, `${core()}/plugin.json`)
    setVersion(root, '0.3.0')
    await build(root)
    assertPassed(await record(root, 'release'))
    assertPassed(await record(root, 'listed', { catalog: 'claude-code', version: '0.3.0', merge: '#1' }))
    publish(root)
    // 正本だけを前の内容へ戻した main。台帳には、0.3.0 を公開した記録が残っている。
    write(root, `${core()}/plugin.json`, first)
    await build(root)
    publish(root)
    reword(root)
    setVersion(root, '0.3.0')
    await build(root)
    const result = await validate(root)
    assert.equal(result.code, 1, explain(result))
    assert.ok(categoriesOf(result).includes('version'), explain(result))
  })
})

describe('V100-10(a) 比べる基準', { concurrency: 6 }, () => {
  test('V100-10(a) 基準が取れなければ未検査（終了コード 2）、ほかに不合格があれば 1', async t => {
    const root = await built(t)
    git(root, 'branch', '-D', 'main')
    const result = await validate(root)
    assert.equal(result.code, 2, explain(result))
    assert.ok(result.items.some(item => item.code === 'BASE_UNAVAILABLE' && item.severity === 'skipped'))
    assert.equal(result.data.plugins[0].verdicts.version, 'not-checked')
    // 公開範囲の増加も基準が無いと分からない。確かめていないものを、合格と書かない。
    assert.notEqual(result.data.plugins[0].verdicts.scope, 'pass')
    assertPassed(await validate(root, '--base', 'HEAD'), '基準を渡せば検査できる')
    assert.equal((await validate(root, '--base', '0123456789012345678901234567890123456789')).code, 2, '無いコミットを渡した場合')
    editText(root, `${output('codex')}/README.md`, text => text + '\n手で足した行。\n')
    assert.equal((await validate(root)).code, 1)
  })

  test('V100-10(a) Git のリポジトリでない場所でも、未検査にする', async t => {
    const from = await built(t)
    const root = temporary(t)
    copyFiles(from, root, (path, data) => [path.startsWith('.git/') ? null : path, data])
    const result = await validate(root)
    assert.equal(result.code, 2, explain(result))
  })

  test('V100-10(a) origin/main があれば、手元の main より先に基準にする', async t => {
    const root = await built(t)
    git(root, 'update-ref', 'refs/remotes/origin/main', 'HEAD')
    git(root, 'checkout', '-q', 'main')
    placeSkill(root, 'extra')
    setVersion(root, '0.2.0')
    await build(root)
    commit(root, '手元の main に積んだ、まだ公開していない変更')
    assertRejected(await validate(root), 'SCOPE_UNDECLARED')
  })
})

describe('V100-10(a) 台帳は追記だけ', { concurrency: 6 }, () => {
  async function recorded(root) {
    await builtRepository(root)
    assertPassed(await record(root, 'release'))
    assertPassed(await record(root, 'approved', { approves: [1], by: '利用者本人', merge: '#1' }))
    publish(root)
  }
  const rewrites = {
    '既存の記録の文面を変える': data => { data.events[0].reason = '書き換えた理由' },
    '既存の記録の要約値を変える': data => { data.events[1].outputs.codex.tree = '0'.repeat(40) },
    '最後の記録を消す': data => { data.events.pop() },
    '途中の記録を消して番号を詰める': data => { data.events.splice(1, 1); data.events.forEach((event, i) => { event.seq = i + 1 }) },
    '順番を入れ替える': data => { data.events.reverse(); data.events.forEach((event, i) => { event.seq = i + 1 }) },
    '途中に差し込む': data => { data.events.splice(1, 0, { seq: 0, type: 'created', at: '2026-12-26' }); data.events.forEach((event, i) => { event.seq = i + 1 }) }
  }
  for (const [title, change] of Object.entries(rewrites)) {
    test(`V100-10(a) ${title}と不合格`, async t => {
      const root = await cloned(t, 'recorded', recorded)
      assertPassed(await validate(root))
      editJson(root, ledgerFile(), change)
      assertRejected(await validate(root), 'LEDGER_REWRITTEN', { where: ledgerFile() })
    })
  }

  test('V100-10(a) 台帳ごと消す、番号が続かない、Schema に合わない', async t => {
    const gone = await cloned(t, 'recorded', recorded)
    remove(gone, ledgerFile())
    assertRejected(await validate(gone), 'LEDGER_REWRITTEN')
    const jumped = await cloned(t, 'recorded', recorded)
    editJson(jumped, ledgerFile(), data => { data.events.push({ seq: 9, type: 'created', at: '2026-12-26' }) })
    assertRejected(await validate(jumped), 'LEDGER_SCHEMA')
    const unknown = await cloned(t, 'recorded', recorded)
    editJson(unknown, ledgerFile(), data => { data.events.push({ seq: 4, type: 'note', at: '2026-12-26' }) })
    assertRejected(await validate(unknown), 'LEDGER_SCHEMA')
    const broken = await cloned(t, 'recorded', recorded)
    write(broken, ledgerFile(), '{ "formatVersion": 1,')
    assertRejected(await validate(broken), 'LEDGER_SCHEMA')
    const other = await cloned(t, 'recorded', recorded)
    editJson(other, ledgerFile(), data => { data.plugin = 'other' })
    assertRejected(await validate(other), 'LEDGER_SCHEMA')
  })

  test('V100-10(a) release の記録は、版と、全ての配布先の tree SHA・要約値・件数・容量と、生成器の要約値を持つ', async t => {
    const root = await cloned(t, 'recorded', recorded)
    const event = readJson(root, ledgerFile()).events.find(item => item.type === 'release')
    assert.equal(event.version, '0.1.0')
    assert.match(event.generator.digest, /^[0-9a-f]{64}$/)
    assert.equal(event.generator.node, process.versions.node)
    assert.deepEqual(Object.keys(event.outputs).sort(), [...allTargets].sort())
    for (const target of allTargets) {
      const files = filesUnder(at(root, output(target)))
      assert.equal(event.outputs[target].tree, git(root, 'rev-parse', `HEAD:${output(target)}`), target)
      assert.equal(event.outputs[target].files, files.length, target)
      assert.equal(event.outputs[target].bytes, files.reduce((sum, path) => sum + Buffer.byteLength(readText(root, `${output(target)}/${path}`)), 0), target)
    }
  })

  test('V100-10(a) record は、番号を続けて 1 件ずつ足し、既存の記録と、ほかのファイルを変えない', async t => {
    const root = await cloned(t, 'recorded', recorded)
    const before = readJson(root, ledgerFile())
    const others = snapshot(root, { except: ['docs/releases'] })
    const cases = [
      ['correction', { corrects: 1, reason: '理由の書き間違い' }], ['exception', { reason: '脆弱性の修正を急ぐ', followUp: '1 週間の内に実測する' }],
      // 掲載の結果（listed）は、実際に載っていなければ状態の食い違いになる。operations.test.mjs で、切り替えた後に足す。
      ['pending', { reason: '制限付き承認での掲載', items: ['copilot'], impact: '未実測', alternative: '手動の検査' }]
    ]
    for (const [i, [type, input]] of cases.entries()) {
      assertPassed(await record(root, type, input), type)
      const { events } = readJson(root, ledgerFile())
      assert.equal(events.length, before.events.length + i + 1)
      assert.deepEqual(events.slice(0, before.events.length), before.events, '既存の記録')
      assert.deepEqual(events.at(-1), { seq: events.length, type, at: '2026-12-26', ...input })
    }
    assert.deepEqual([...snapshot(root, { except: ['docs/releases'] })], [...others])
    assertPassed(await validate(root))
  })

  test('V100-10(a) record は、操作が書くはずの記録と、書式に合わない記録を断る', async t => {
    const root = await cloned(t, 'recorded', recorded)
    const before = snapshot(root)
    for (const [type, input] of [
      ['imported', { source: { commit: '0'.repeat(40), tree: '0'.repeat(40), version: '1.0.0' }, frozen: { digest: '0'.repeat(64), files: 1 } }], ['switched', { version: '0.1.0', catalogs: [{ catalog: 'codex', source: './distributions/codex/example' }] }],
      ['withdrawn', { mode: 'removed', catalogs: ['codex'], reason: '試験' }], ['approved', { by: '利用者本人' }],
      // 実測合格には観測した値が、合格でない判定には理由が要る（9.2 節、ADR 0004）。
      ['test', { by: 'tester', results: [{ id: 'V100-06', stage: 'c', subject: 'example', verdict: 'pass' }] }], ['test', { by: 'tester', results: [{ id: 'V100-06', stage: 'c', subject: 'example', verdict: 'not-run' }] }],
      ['test', { by: 'tester', results: [{ id: 'V100-99', stage: 'c', subject: 'example', verdict: 'pass', observed: '標識' }] }], ['unknown', {}]
    ]) assert.equal((await record(root, type, input)).code, 1, `${type} ${JSON.stringify(input)}`)
    assert.deepEqual([...snapshot(root)], [...before], '断った記録が書かれた')
  })
})
