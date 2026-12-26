// 検体 example のフック（tests/fixtures/example）。正本の共通処理と 3 つの入口を、配布物と同じ配置に並べて起こす。
// 期待値は、設計書 6.1 節の助言の入力と結果、通知文の決まりから書いたもの。
import assert from 'node:assert/strict'
import { cpSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { test } from 'node:test'
import { pathToFileURL } from 'node:url'
import { each, execute, fresh, patch, problems, Repository, root } from './lib.mjs'

const fixture = join(root, 'tests/fixtures/example')
const entries = { 'claude-code': 'hooks/run.mjs', codex: 'com.openai/hooks/run.mjs', copilot: 'com.github.copilot/hooks/run.mjs' }
const targets = Object.keys(entries)
const place = target => {
  const dist = fresh(`検体 ${target}`)
  cpSync(join(fixture, 'sources/example/core/scripts'), join(dist, 'scripts'), { recursive: true })
  cpSync(join(root, 'sources/_shared/launch'), join(dist, 'scripts/_shared/launch'), { recursive: true })
  mkdirSync(dirname(join(dist, entries[target])), { recursive: true })
  cpSync(join(fixture, 'client-adapters', target, 'example/run.mjs'), join(dist, entries[target]))
  return dist
}
const installed = Object.fromEntries(targets.map(target => [target, place(target)]))
const hook = async (target, input, dist = installed[target]) => {
  const { status, stdout, stderr } = await execute(process.execPath, [join(dist, entries[target]), 'advice', 'edit-advice'], { input: typeof input === 'string' ? input : JSON.stringify(input) })
  const out = stdout && JSON.parse(stdout)
  assert.deepEqual(Object.keys(out), out ? [target === 'copilot' ? 'additionalContext' : 'hookSpecificOutput'] : [])
  return { status, stderr: stderr.trim(), said: out ? out.additionalContext ?? out.hookSpecificOutput.additionalContext : null }
}
// ホストごとの、編集の入力。
const editing = {
  'claude-code': (cwd, path) => ({ cwd, hook_event_name: 'PreToolUse', tool_name: 'Write', tool_input: { file_path: join(cwd, path), content: 'x' } }),
  codex: (cwd, path) => ({ cwd, hook_event_name: 'PreToolUse', tool_name: 'apply_patch', tool_input: { command: patch(`*** Add File: ${path}`, '+x') } }),
  copilot: (cwd, path) => ({ cwd, sessionId: 's', timestamp: 1, toolName: 'edit', toolArgs: { path: join(cwd, path) } })
}
const repository = new Repository(undefined, { 'skills/one/SKILL.md': 'x\n' })
const cwd = repository.root

test('V100-08 検体の入口は、対象の作業ツリーを決めて、助言の Schema に合う入力を渡す', async () => {
  await each(targets, async target => {
    const dist = place(target)
    const note = join(dist, 'given.json')
    writeFileSync(join(dist, 'scripts/hooks/edit-advice.mjs'), `import { writeFileSync } from 'node:fs'
export function run(input) { writeFileSync(${JSON.stringify(note)}, JSON.stringify(input)); return { status: 'ok' } }
export const message = () => ''
`)
    assert.deepEqual(await hook(target, editing[target](repository.at('skills'), 'two/SKILL.md'), dist), { status: 0, stderr: '', said: null }, target)
    const { until, ...given } = JSON.parse(readFileSync(note, 'utf8'))
    assert.deepEqual(problems('input', 'advice', { until, ...given }), [], target)
    assert.deepEqual(given, { formatVersion: 1, feature: 'edit-advice', worktree: cwd, paths: ['skills/two/SKILL.md'] }, target)
  })
})

test('V100-08 検体の案内は、対象の編集だけをモデルに知らせ、調べられなければ通して残す', async () => {
  const told = '[example:edit-advice] 編集の対象に、配布前の検査の対象が含まれる（WATCHED_FILE 1 件）。対応するスキルは inspect。'
  const outside = fresh('管理外')
  await each(targets, async target => {
    const edit = editing[target]
    assert.deepEqual(await hook(target, edit(cwd, 'skills/one/SKILL.md')), { status: 0, stderr: '', said: told }, target)
    assert.deepEqual(await hook(target, edit(cwd, 'README.md')), { status: 0, stderr: '', said: null }, target)
    assert.deepEqual(await hook(target, edit(outside, 'plugin.json')), { status: 0, stderr: '[edit-advice] not checked: WORKTREE_MISSING', said: null }, target)
    assert.deepEqual(await hook(target, '{'), { status: 0, stderr: '[edit-advice] not checked: INPUT_INVALID', said: '[example:edit-advice] 未検査（INPUT_INVALID）' }, target)
  })
})

test('V100-08 検体の結果が、どの状態でも助言の Schema に合う', async () => {
  const { run } = await import(pathToFileURL(join(fixture, 'sources/example/core/scripts/hooks/edit-advice.mjs')))
  const many = Array.from({ length: 12 }, (_, i) => `${'長'.repeat(300)}/${i}/SKILL.md`)
  for (const [paths, status, count] of [[[], 'skipped', 1], [['a.md'], 'ok', 0], [['plugin.json', 'a/mcp.json', 'b.md'], 'finding', 2], [many, 'finding', 12]]) {
    const result = run({ paths })
    assert.deepEqual([result.status, result.count, problems('result', 'advice', result)], [status, count, []])
  }
})

test('V100-08 検体の入口の、対象を決める処理が、雛形と同じである', () => {
  const template = readFileSync(join(root, 'sources/extension-toolkit/core/references/templates/source/run.mjs.tmpl'), 'utf8')
  const part = (text, name) => new RegExp(`^function ${name}\\([\\s\\S]*?\\n}\\n`, 'm').exec(text)?.[0]
  for (const target of targets) {
    const entry = readFileSync(join(fixture, 'client-adapters', target, 'example/run.mjs'), 'utf8')
    // Copilot CLI は、道具の入力の形が違う。
    for (const name of target === 'copilot' ? ['targetOf'] : ['targetOf', 'edited']) assert.ok(part(template, name) && part(entry, name) === part(template, name), `${target} ${name}`)
  }
})
