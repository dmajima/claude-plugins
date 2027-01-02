// V100-01・03・06・10(a) を、extension-toolkit そのものに当てる（設計書 9.2 節の「対象」）。期待値は、2 章・3 章・5 章の表と 6.2 節の表から決める。
// 生成器は extension-toolkit の配布物として、利用者のリポジトリでも動かす（8.1 節）。配布物の中の生成器が、正本の木に頼らず動くことも見る。
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { conform, manifestProblems, relativeLinks, splitSkill } from '../support/oracle.mjs'
import { ledgerFile, output, placeShared, setVersion, sourceRepository, targetsFile } from '../support/example.mjs'
import { evidence, recordTest } from '../support/legacy.mjs'
import { allTargets, assertPassed, at, cli, cloned, commit, copyFiles, difference, editText, filesUnder, git, has, initialize, launch, native, readJson, readText, repository, snapshot, write } from '../support/repo.mjs'

const name = 'extension-toolkit'
const dist = target => output(target, name)

async function toolkitRepository(root) {
  initialize(root)
  write(root, 'README.md', '# 検体のマーケットプレイス\n')
  for (const item of readJson(repository, targetsFile(name)).shared) placeShared(root, item)
  copyFiles(join(repository, 'sources', name), at(root, `sources/${name}`))
  for (const target of allTargets) copyFiles(join(repository, 'client-adapters', target, name), at(root, `client-adapters/${target}/${name}`))
  commit(root)
  git(root, 'checkout', '-q', '-b', 'work')
  assertPassed(await cli(root, ['build', '--name', name, '--apply']), `${name} の生成`)
  commit(root, '配布物')
}
const toolkit = t => cloned(t, 'toolkit', toolkitRepository)
const filesOf = (root, target) => filesUnder(at(root, dist(target)))

// 11.2 節: 生成器の変更が原因の不具合では、生成器も、正常だった内容へ戻して再生成する。
test('V100-10(a) 生成器を戻す差し替えは、動いている生成器でなく、戻した生成器で配布物を作る', async t => {
  const root = await toolkit(t)
  const emit = `sources/${name}/core/scripts/native/emit.mjs`
  const place = "out.add('README.md', text, where, 'compose')"
  // 正常だった生成器は、README の終わりに目印を書く。試験で操作に使う生成器（リポジトリのもの）は、書かない。
  const good = readText(root, emit).replace(place, "out.add('README.md', text + '\\n正常だった生成器の目印\\n', where, 'compose')")
  assert.notEqual(good, readText(root, emit), '検体の準備')
  const bad = readText(root, emit)
  write(root, emit, good)
  const own = (...args) => launch(process.execPath, [at(root, `sources/${name}/core/scripts/native/scaffold.mjs`), ...args, '--name', name, '--root', root])
  const done = async (...args) => { const result = await own(...args); assert.equal(result.code, 0, result.stdout + result.stderr) }
  await done('build', '--apply')
  await done('record', '--type', 'created', '--apply')
  await recordTest(root, name, evidence(root, name))
  await done('register', '--target', 'claude-code,codex', '--marketplace', 'dmajima', '--apply')
  const from = commit(root, '正常だった版')
  write(root, emit, bad)
  setVersion(root, '9.0.0', name)
  await done('build', '--apply')
  commit(root, '目印を書かなくなった版')
  assert.doesNotMatch(readText(root, `${dist('claude-code')}/README.md`), /正常だった生成器の目印/, '検体の確かめ')

  // 実測したときと同じ内容に戻るので、例外の指定は要らない。
  assertPassed(await cli(root, ['withdraw', '--name', name, '--mode', 'replace', '--from', from, '--version', '9.0.1', '--due', '2099-01-31', '--reason', '生成器の不具合', '--apply']))
  for (const target of allTargets) assert.match(readText(root, `${dist(target)}/README.md`), /正常だった生成器の目印/, target)
  assert.deepEqual(Object.keys(readJson(root, ledgerFile(name)).events.at(-1).basis).sort(), [...allTargets].sort())
  const after = snapshot(root)
  await done('build', '--apply')
  assert.deepEqual(difference(after, snapshot(root)), [], '戻した生成器で作り直しても、変わらない')
})

describe('extension-toolkit の配布物', { concurrency: 4 }, () => {
  test('V100-01(a) extension-toolkit の 3 つの標準形式の manifest は、公式 Schema と 2.2 節の表に適合する', async t => {
    const root = await toolkit(t)
    const schema = JSON.parse(readFileSync(join(native, 'schemas/agent-plugins-1.0.0/plugin.schema.json'), 'utf8'))
    for (const target of ['portable', 'codex', 'copilot']) {
      const manifest = readJson(root, `${dist(target)}/plugin.json`)
      assert.deepEqual(conform(schema, manifest), [], target)
      assert.deepEqual(manifestProblems(manifest), [], target)
      assert.deepEqual([manifest.name, manifest.license], [name, 'MIT'], target)
    }
    const { interface: shown } = readJson(root, `${dist('codex')}/plugin.json`).extensions['com.openai']
    for (const key of ['displayName', 'shortDescription', 'longDescription', 'developerName', 'category']) assert.ok(shown[key], key)
    assert.equal('websiteUrl' in shown, 'homepage' in readJson(root, `${dist('codex')}/plugin.json`))
  })

  test('V100-03(a) extension-toolkit の Skill は、3 章の表に合い、本文が全ての配布物で同じ', async t => {
    const root = await toolkit(t)
    const { skills, targets } = readJson(root, targetsFile(name))
    const bodies = {}
    for (const target of allTargets) {
      const wanted = [...targets[target].required, ...(targets[target].optional ?? [])].filter(id => id.startsWith('skill:')).map(id => id.slice(6)).sort()
      assert.deepEqual(filesOf(root, target).map(path => /^skills\/([^/]+)\/SKILL\.md$/.exec(path)?.[1]).filter(Boolean).sort(), wanted, target)
      for (const skill of wanted) {
        const text = readText(root, `${dist(target)}/skills/${skill}/SKILL.md`)
        const { lines, keys, body } = splitSkill(text)
        const where = `${target} の ${skill}`
        assert.ok(lines.includes(`name: ${skill}`), where)
        assert.ok(text.split('\n').length - 1 <= 200, `${where} の行数`)
        if (target === 'portable' || target === 'codex') assert.deepEqual(keys.filter(key => !['name', 'description', 'license', 'compatibility', 'metadata'].includes(key)), [], where)
        assert.doesNotMatch(body, /\$ARGUMENTS|\$\d|\$\{CLAUDE_|!`|^```!/m, `${where} の置換・実行の形`)
        assert.equal(bodies[skill] ??= body, body, `${where} の本文`)
      }
    }
    assert.deepEqual(Object.keys(bodies).sort(), [...skills].sort())
  })

  test('V100-03(a) extension-toolkit の資料の相対リンクは、どの配布物でも解決する', async t => {
    const root = await toolkit(t)
    for (const target of allTargets) {
      const files = new Set(filesOf(root, target))
      const folders = new Set([...files].flatMap(path => path.split('/').slice(0, -1).map((_, i, parts) => parts.slice(0, i + 1).join('/'))))
      const broken = []
      // 雛形の中のリンクは、写した先で解決する。
      for (const path of [...files].filter(item => item.endsWith('.md') && !/(^|\/)(templates|assets)\//.test(item))) {
        for (const { link, target: to } of relativeLinks(path, readText(root, `${dist(target)}/${path}`))) if (!files.has(to) && !folders.has(to)) broken.push(`${path} → ${link}`)
      }
      assert.deepEqual(broken, [], target)
    }
  })

  test('V100-06(a) extension-toolkit の配布物に、置かないものが混ざらず、配布する要素がそろう', async t => {
    const root = await toolkit(t)
    const forbidden = {
      portable: /^(com\.|\.claude-plugin\/|\.codex-plugin\/|hooks\.json$|hooks\/|commands\/|\.mcp\.json$)/, codex: /^(\.codex-plugin\/|\.claude-plugin\/|hooks\.json$|hooks\/|commands\/|com\.(?!openai\/hooks\/))/,
      copilot: /^(hooks\.json$|hooks\/|\.claude-plugin\/|\.codex-plugin\/|commands\/|com\.(?!github\.copilot\/hooks\/))/, 'claude-code': /^(plugin\.json$|mcp\.json$|com\.|\.codex-plugin\/)/
    }
    for (const target of allTargets) {
      const files = filesOf(root, target)
      assert.deepEqual(files.filter(path => forbidden[target].test(path) || /^(skills\/[^/]+\/)?evals\//.test(path) || /\.test\.mjs$/.test(path)), [], target)
      for (const path of ['README.md', 'LICENSE', 'THIRD_PARTY_NOTICES.md', 'references/host.md', 'scripts/native/scaffold.mjs', 'scripts/native/check.mjs']) assert.ok(files.includes(path), `${target} の ${path}`)
      assert.ok(files.some(path => path.startsWith('licenses/')) && files.some(path => path.startsWith('agents/')), target)
    }
    assert.ok(!('extensions' in readJson(root, `${dist('portable')}/plugin.json`)))
  })

  test('V100-06(a) extension-toolkit の 3 つの通知と始まりの確かめは、決めたイベントと道具に、1 回ずつ登録される', async t => {
    const root = await toolkit(t)
    // [機能, イベント, 対象の道具（始まりでは、始まり方）]。どれも実行を止めず、打ち切りは 15 秒（6.4 節）。通知は 6.2 節の表、始まりの確かめは
    // 利用者の決定（2027-01-02）から。
    const wanted = {
      'claude-code': [['commit-check', 'PreToolUse', ['Bash', 'PowerShell']], ['edit-advice', 'PreToolUse', ['Edit', 'NotebookEdit', 'Write']], ['start-check', 'SessionStart', ['resume', 'startup']], ['stop-check', 'Stop', []]],
      codex: [['commit-check', 'PreToolUse', ['Bash']], ['edit-advice', 'PreToolUse', ['apply_patch']], ['start-check', 'SessionStart', ['resume', 'startup']], ['stop-check', 'Stop', []]]
    }
    for (const [target, path] of [['claude-code', 'hooks/hooks.json'], ['codex', 'com.openai/hooks/hooks.json']]) {
      const { hooks } = readJson(root, `${dist(target)}/${path}`)
      const found = Object.entries(hooks).flatMap(([event, groups]) => groups.flatMap(group => group.hooks.map(item => ({ event, tools: group.matcher?.split('|').sort() ?? [], item }))))
      assert.deepEqual(found.map(({ event, tools, item }) => [new RegExp(`run\\.mjs" ([a-z-]+) ${event}$`).exec(item.command)?.[1], event, tools]).sort((a, b) => a[0] < b[0] ? -1 : 1), wanted[target], target)
      for (const { item } of found) {
        assert.match(item.command, /^\/bin\/bash -p "/, target)
        assert.deepEqual([item.onFailure, item.timeout], ['continue', 15], target)
      }
    }
    for (const target of ['portable', 'copilot']) assert.ok(!filesOf(root, target).some(path => /hooks\.json$/.test(path) && !path.includes('templates/')), `${target} に登録を出さない（6.2 節）`)
  })

  test('V100-10(a) extension-toolkit も、作り直して同じになり、検査で配布物の違いが無い', async t => {
    const root = await toolkit(t)
    const before = snapshot(root)
    const again = await cli(root, ['build', '--name', name, '--apply'])
    assertPassed(again)
    assert.deepEqual(again.data.files, [])
    assert.deepEqual(difference(before, snapshot(root)), [])
    const { verdicts, outputs } = (await cli(root, ['validate', '--name', name])).data.plugins[0]
    for (const category of ['standard', 'release', 'layout', 'semantic', 'native', 'safety', 'generated']) assert.equal(verdicts[category], 'pass', category)
    for (const target of allTargets) assert.equal(outputs[target].tree, git(root, 'rev-parse', `HEAD:${dist(target)}`), target)
  })

  test('V100-10(a) 配布物の中の生成器は、正本の木が無いリポジトリで動き、正本の生成器と同じものを作る', async t => {
    const from = await toolkit(t)
    const reference = await cloned(t, 'source', sourceRepository)
    const steps = [
      ['create', '--name', 'fresh', '--author', 'Example Publisher', '--description', '新しい検体', '--year', '2026'],
      ['add-hook', '--name', 'fresh', '--feature', 'stop-advice', '--kind', 'advice', '--target', 'claude-code,codex', '--event', 'Stop', '--description', '応答の終わりに知らせる'],
      ['add-mcp', '--name', 'fresh', '--server', 'local'], ['build', '--name', 'fresh'], ['build', '--name', 'example']
    ]
    for (const step of steps) assertPassed(await cli(reference, [...step, '--apply']), step.join(' '))
    const wanted = snapshot(reference, { except: ['.agent'] })
    for (const target of ['portable', 'claude-code']) {
      const root = await cloned(t, 'source', sourceRepository)
      for (const step of steps) {
        const result = await launch(process.execPath, [at(from, `${dist(target)}/scripts/native/scaffold.mjs`), ...step, '--root', root, '--apply', '--json'])
        assert.equal(result.code, 0, `${target}: ${step.join(' ')}\n${result.stdout.slice(0, 600)}${result.stderr.slice(0, 600)}`)
      }
      assert.deepEqual(difference(wanted, snapshot(root, { except: ['.agent'] })), [], target)
      assert.ok(has(root, 'distributions/claude-code/fresh/hooks/hooks.json'))
    }
  })
})
