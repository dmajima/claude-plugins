// V100-10(a) 作成と追加の操作。期待値は、設計書 8.1 節の表（create・add-*）、1.3 節、5.5 節、6.4 節から決める。
import assert from 'node:assert/strict'
import { describe, test } from 'node:test'
import { conform, manifestProblems, splitSkill } from '../support/oracle.mjs'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { adapter, core, ledgerFile, output, placeShared, targetsFile } from '../support/example.mjs'
import { claudeCatalog, codexCatalog, importedRepository } from '../support/legacy.mjs'
import { allTargets, assertPassed, assertUnchanged, at, cli, cloned, commit, difference, explain, filesUnder, git, has, initialize, native, readJson, readText, snapshot, write } from '../support/repo.mjs'

async function emptyRepository(root) {
  initialize(root)
  write(root, 'README.md', '# 検体\n')
  placeShared(root)
  commit(root)
  git(root, 'checkout', '-q', '-b', 'work')
}
const empty = t => cloned(t, 'empty', emptyRepository)
const create = (root, ...extra) => cli(root, ['create', '--name', 'fresh', '--author', 'Example Publisher', '--description', '新しい検体を作る', ...extra, '--apply'])
const add = (root, operation, ...extra) => cli(root, [operation, '--name', 'fresh', ...extra, '--apply'])
const plan = root => cli(root, ['plan', '--name', 'fresh'])
const chosen = root => Object.keys(readJson(root, targetsFile('fresh')).targets).sort()

// 生成し、承認待ちを書けば、そのまま検査に合格すること。
async function assertReleasable(root, message) {
  assertPassed(await cli(root, ['build', '--name', 'fresh', '--apply']), `${message}: 生成`)
  assertPassed(await cli(root, ['record', '--name', 'fresh', '--type', 'pending', '--from-validate', '--reason', '試験', '--apply']), `${message}: 承認待ち`)
  assertPassed(await cli(root, ['validate', '--name', 'fresh']), `${message}: 検査`)
}

describe('V100-10(a) 作成（create）', { concurrency: 6 }, () => {
  test('V100-10(a) 標準 manifest・正本・評価ケース・配布設定を作り、カタログと README には触れない', async t => {
    const root = await empty(t)
    const before = snapshot(root)
    assertPassed(await create(root, '--year', '2026', '--copyright-holder', '権利 者'))
    assert.deepEqual(difference(before, snapshot(root)).filter(line => !/^\+ (sources\/fresh|client-adapters)(\/|$)/.test(line)), [])
    const manifest = readJson(root, `${core('fresh')}/plugin.json`)
    assert.deepEqual(manifestProblems(manifest), [])
    assert.deepEqual(conform(JSON.parse(readFileSync(join(native, 'schemas/agent-plugins-1.0.0/plugin.schema.json'), 'utf8')), manifest), [])
    assert.deepEqual([manifest.name, manifest.description, manifest.author, manifest.license], ['fresh', '新しい検体を作る', { name: 'Example Publisher' }, 'MIT'])
    assert.match(manifest.version, /^\d+\.\d+\.\d+$/)
    assert.match(readText(root, `${core('fresh')}/LICENSE`), /^MIT License\n\nCopyright \(c\) 2026 権利 者\n/)
    assert.ok(splitSkill(readText(root, `${core('fresh')}/skills/fresh/SKILL.md`)).keys.every(key => ['name', 'description', 'license', 'compatibility', 'metadata'].includes(key)))
    assert.ok(filesUnder(at(root, `${core('fresh')}/skills/fresh/evals`)).length, '評価ケース')
    await assertReleasable(root, '既定の作成')
  })

  // 既定は既存の 2 ホストと標準版。標準版は常に併せて生成し、Copilot CLI は明示したときだけ。旧構成の --host も受ける。
  for (const [title, args, wanted] of [
    ['既定', [], ['claude-code', 'codex', 'portable']], ['--target copilot', ['--target', 'copilot'], ['copilot', 'portable']], ['--target claude-code,copilot', ['--target', 'claude-code,copilot'], ['claude-code', 'copilot', 'portable']],
    ['--host claude', ['--host', 'claude'], ['claude-code', 'portable']], ['--host codex', ['--host', 'codex'], ['codex', 'portable']], ['--host both', ['--host', 'both'], ['claude-code', 'codex', 'portable']]
  ]) {
    test(`V100-10(a) 配布先の選択（${title}）と、作ったものの合格`, async t => {
      const root = await empty(t)
      assertPassed(await create(root, ...args))
      assert.deepEqual(chosen(root), wanted)
      assert.deepEqual(allTargets.filter(target => has(root, adapter(target, 'fresh'))).sort(), wanted)
      await assertReleasable(root, title)
      assert.deepEqual(allTargets.filter(target => has(root, output(target, 'fresh'))).sort(), wanted)
    })
  }

  // 5.2 節: Copilot CLI が未実測であることは、ルートの README にだけ書く。実測に合格しただけで、配布物が変わらないようにするため。
  test('V100-10(a) 作った Copilot CLI 版の README に、未実測であることを書かない', async t => {
    const root = await empty(t)
    assertPassed(await create(root, '--target', 'copilot'))
    await assertReleasable(root, 'Copilot CLI 版')
    const lines = readText(root, `${output('copilot', 'fresh')}/README.md`).split('\n')
    assert.deepEqual(lines.filter(line => /未実測|実機/.test(line) && !/macOS/.test(line)), [])
  })

  test('V100-10(a) 記号を含む説明と作者でも、そのままの文字で入り、合格する', async t => {
    const root = await empty(t)
    const description = '"引用" と \\ と a: b と #印 と $& と {{name}} を含む'
    assertPassed(await cli(root, ['create', '--name', 'fresh', '--author', "O'Brien $1", '--description', description, '--apply']))
    assert.equal(readJson(root, `${core('fresh')}/plugin.json`).description, description)
    assert.match(readText(root, `${core('fresh')}/LICENSE`), /^Copyright \(c\) \d{4} O'Brien \$1$/m)
    await assertReleasable(root, '記号を含む説明')
    // frontmatter の値は、YAML の二重引用符の書き方で読める。
    const line = splitSkill(readText(root, `${output('codex', 'fresh')}/skills/fresh/SKILL.md`)).lines.find(item => item.startsWith('description: '))
    assert.equal(JSON.parse(line.slice('description: '.length)), description)
  })

  test('V100-10(a) 断る作成: 既にある名前、書式に合わない名前、知らない配布先、足りない引数、両方の指定', async t => {
    const root = await cloned(t, 'imported', importedRepository)
    const before = snapshot(root)
    const text = ['--author', '作者', '--description', '説明']
    for (const args of [
      ['--name', 'mini', ...text], ['--name', 'other', ...text], ['--name', 'Fresh', ...text], ['--name', 'fre--sh', ...text], ['--name', 'fresh.tools', ...text], ['--name', '1fresh', ...text], ['--name', 'a'.repeat(65), ...text],
      ['--name', 'fresh', ...text, '--target', 'other-host'], ['--name', 'fresh', ...text, '--host', 'both', '--target', 'codex'], ['--name', 'fresh', '--author', '作者'], ['--name', 'fresh', '--description', '説明'], text
    ]) {
      const result = await cli(root, ['create', ...args, '--apply'])
      assert.equal(result.code, 1, `${args.join(' ')}\n${explain(result)}`)
    }
    assertUnchanged(before, snapshot(root))
  })
})

describe('V100-10(a) 追加（add-*）', { concurrency: 6 }, () => {
  const steps = {
    'add-skill': ['--skill', 'second', '--description', '2 つ目の Skill'],
    'add-mcp（既定の実装）': ['--server', 'local'],
    'add-mcp（命令の指定）': ['--server', 'custom', '--command', 'node', '--arg', '${PLUGIN_ROOT}/skills/fresh/README.md'],
    'add-mcp（リモート）': ['--server', 'remote', '--url', 'https://example.com/mcp'],
    'add-hook（助言）': ['--feature', 'stop-advice', '--kind', 'advice', '--target', 'claude-code,codex', '--event', 'Stop', '--description', '応答の終わりに知らせる'],
    'add-hook（文脈の追加）': ['--feature', 'start-context', '--kind', 'context', '--target', 'claude-code', '--event', 'SessionStart:startup|resume', '--description', '始まりに文脈を足す'],
    'add-hook（守り）': ['--feature', 'edit-guard', '--kind', 'guard', '--target', 'claude-code,codex', '--event', 'PreToolUse', '--description', '編集を調べて止める'],
    'add-agent': ['--agent', 'reader', '--description', '結果を読む担当', '--model', 'sonnet', '--tools', 'Read, Grep'],
    'add-command': ['--command', 'start', '--skill', 'fresh', '--description', '始める']
  }
  for (const [title, args] of Object.entries(steps)) {
    test(`V100-10(a) ${title} で足したものが、そのまま生成と検査に合格する`, async t => {
      const root = await empty(t)
      assertPassed(await create(root))
      const result = await add(root, title.replace(/（.*/, ''), ...args)
      assertPassed(result, '追加')
      await assertReleasable(root, title)
    })
  }

  test('V100-10(a) 続けて足しても合格し、置き場は決まりのとおり', async t => {
    const root = await empty(t)
    assertPassed(await create(root))
    for (const title of ['add-skill', 'add-mcp（リモート）', 'add-hook（助言）', 'add-agent', 'add-command']) assertPassed(await add(root, title.replace(/（.*/, ''), ...steps[title]), title)
    await assertReleasable(root, '続けて足した後')
    // 役割定義の本文は正本に、付与情報とコマンドは Claude Code のアダプターに置く。
    assert.deepEqual(splitSkill(readText(root, `${core('fresh')}/agents/reader.md`)).keys, ['name', 'description'])
    assert.deepEqual(readJson(root, `${adapter('claude-code', 'fresh')}/agents/reader.json`).frontmatter, { model: 'sonnet', tools: 'Read, Grep' })
    assert.ok(has(root, `${adapter('claude-code', 'fresh')}/commands/start.md`) && !has(root, `${core('fresh')}/commands`))
    const data = readJson(root, targetsFile('fresh'))
    assert.deepEqual([data.skills, data.mcpServers, data.features], [['fresh', 'second'], ['remote'], ['stop-advice']])
    assert.ok('hook:stop-advice' in data.targets.portable.unsupported, '標準版は固有機能を持たない')
    assert.equal(readJson(root, `${core('fresh')}/features.json`).features['stop-advice'].kind, 'advice')
    for (const target of ['claude-code', 'codex']) assert.ok(has(root, `${adapter(target, 'fresh')}/run.mjs`) && 'stop-advice' in readJson(root, `${adapter(target, 'fresh')}/hooks.json`).features, target)
    assert.ok(!has(root, `${adapter('portable', 'fresh')}/hooks.json`))
  })

  test('V100-10(a) 一部の配布先にだけ足すと、ほかの配布先では理由つきの未対応になる', async t => {
    const root = await empty(t)
    assertPassed(await create(root))
    assertPassed(await add(root, 'add-skill', ...steps['add-skill'], '--target', 'codex'))
    const { targets } = readJson(root, targetsFile('fresh'))
    assert.ok(targets.codex.required.includes('skill:second'))
    for (const target of ['portable', 'claude-code']) assert.ok(targets[target].unsupported['skill:second'], target)
    await assertReleasable(root, '一部の配布先')
    assert.ok(has(root, `${output('codex', 'fresh')}/skills/second/SKILL.md`) && !has(root, `${output('claude-code', 'fresh')}/skills/second`))
  })

  test('V100-10(a) 公開対象の増加を、変更計画に示す', async t => {
    const root = await empty(t)
    assertPassed(await create(root))
    const { data } = await cli(root, ['add-skill', '--name', 'fresh', ...steps['add-skill']])
    assert.ok(data.files.some(item => item.path === targetsFile('fresh') && item.action === 'change'))
    assert.ok(data.notes.some(note => /承認待ち/.test(note)), data.notes.join('\n'))
  })

  test('V100-10(a) 断る追加: 名前の衝突、必須の引数の不足、標準版と Copilot CLI の守り、無い対象', async t => {
    const root = await empty(t)
    assertPassed(await create(root, '--target', 'claude-code,codex,copilot'))
    for (const title of ['add-skill', 'add-mcp（リモート）', 'add-hook（助言）', 'add-agent', 'add-command']) assertPassed(await add(root, title.replace(/（.*/, ''), ...steps[title]), title)
    const before = snapshot(root)
    const hook = (feature, kind, target, event = 'PreToolUse') => ['add-hook', '--name', 'fresh', ...(feature ? ['--feature', feature] : []), ...(kind ? ['--kind', kind] : []), ...(target ? ['--target', target] : []), ...(event ? ['--event', event] : []), '--description', '説明']
    for (const args of [
      ['add-skill', '--name', 'fresh', ...steps['add-skill']], ['add-skill', '--name', 'fresh', '--skill', 'start', '--description', 'コマンドと同じ名前'], ['add-command', '--name', 'fresh', '--command', 'second', '--skill', 'fresh', '--description', 'Skill と同じ名前'],
      ['add-command', '--name', 'fresh', '--command', 'start', '--skill', 'fresh', '--description', '既にある'], ['add-command', '--name', 'fresh', '--command', 'ghostly', '--skill', 'ghost', '--description', '無い Skill'],
      ['add-mcp', '--name', 'fresh', ...steps['add-mcp（リモート）']], ['add-agent', '--name', 'fresh', '--agent', 'reader', '--description', '別の説明'],
      hook('extra', 'advice', 'portable'), hook('extra', 'guard', 'copilot'), hook('extra', 'advice', null), hook('extra', null, 'codex'), hook(null, 'advice', 'codex'), hook('extra', 'watch', 'codex'), hook('extra', 'advice', 'codex', 'Notification'), hook('stop-advice', 'advice', 'codex'),
      ['add-skill', '--name', 'ghost', '--skill', 'second', '--description', '無いプラグイン']
    ]) {
      const result = await cli(root, [...args, '--apply'])
      assert.equal(result.code, 1, `${args.join(' ')}\n${explain(result)}`)
    }
    assertUnchanged(before, snapshot(root))
  })

  test('V100-06(a) 種類の判定に使う項目を持たないイベントには、登録しない。登録すると、いつも失敗する', async t => {
    const root = await empty(t)
    assertPassed(await create(root))
    const before = snapshot(root)
    const hook = (kind, event) => add(root, 'add-hook', '--feature', `some-${kind}`, '--kind', kind, '--target', 'claude-code,codex', '--event', event, '--description', '検体')
    for (const [kind, event] of [['context', 'SubagentStart'], ['context', 'PreToolUse'], ['context', 'SessionEnd'], ['lifecycle', 'Stop'], ['lifecycle', 'UserPromptSubmit'], ['lifecycle', 'codex/SubagentStop']]) {
      const result = await hook(kind, event)
      assert.equal(result.code, 1, `${kind} ${event}`)
      assert.match(result.data.message, /判定に使う項目が無い|イベントが指定されていない/, `${kind} ${event}`)
    }
    assertUnchanged(before, snapshot(root))
    for (const [kind, event] of [['context', 'UserPromptSubmit'], ['lifecycle', 'PreCompact'], ['advice', 'SubagentStop']]) assertPassed(await hook(kind, event), `${kind} ${event}`)
  })

  test('V100-08(a) 守りの目印は、利用者単位の領域からの相対だけを受ける。書き間違えると、守りがいつも働かない', async t => {
    const root = await empty(t)
    assertPassed(await create(root))
    const guard = marker => add(root, 'add-hook', '--feature', 'edit-guard', '--kind', 'guard', '--target', 'claude-code,codex', '--event', 'PreToolUse', '--description', '編集を調べて止める', '--marker', marker)
    const before = snapshot(root)
    for (const marker of ['.agent/.local/plugins/fresh/window.json', '.claude/.local/plugins/fresh/window.json', '~/window.json', '/window.json', 'C:\\window.json', '../window.json', 'a//b']) {
      const result = await guard(marker)
      assert.equal(result.code, 1, marker)
      assert.match(result.data.message, /からの相対/, marker)
    }
    assertUnchanged(before, snapshot(root))
    assertPassed(await guard('control/*/window.json'))
    await assertReleasable(root, '目印つきの守り')
    assert.equal(readText(root, `${output('codex', 'fresh')}/com.openai/hooks/launch.txt`), 'plugin fresh\nmarker edit-guard PreToolUse .agent/.local/plugins/fresh/control/*/window.json\nend\n')
  })

  test('V100-10(a) 旧構成のままのプラグインには足さず、取り込みを案内する', async t => {
    const root = await cloned(t, 'imported', importedRepository)
    const before = snapshot(root)
    const result = await cli(root, ['add-skill', '--name', 'other', '--skill', 'second', '--description', '説明', '--apply'])
    assert.equal(result.code, 1)
    assert.match(result.data.message, /import/)
    assertUnchanged(before, snapshot(root))
    assert.ok(has(root, claudeCatalog) && has(root, codexCatalog) && !has(root, ledgerFile('other')))
  })
})
