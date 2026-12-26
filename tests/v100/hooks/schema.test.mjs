// 共通処理の入力と結果の Schema（設計書 6.1 節の「契約」）。検証は、生成器の検証器（native/schema.mjs）で行う。
// 期待値は、設計書 6.1 節の種類ごとの表と「助言の内部入力」の文、理由コードの決まりから書いたもの。
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { test } from 'node:test'
import { ask, fresh, mixed, module, problems, Repository, root, version, windows } from './lib.mjs'

const { advise, toInput } = await module('advice.mjs')
const { reasons, result } = await module('result.mjs')
const skill = 'sources/demo/core/skills/inspect/SKILL.md'
const until = () => Date.now() + 60000

test('V100-07 手動検査が受ける入力と断る入力が、助言の Schema と一致する', () => {
  const { root: worktree } = new Repository(undefined, mixed)
  const sha = '0123456789abcdef0123456789abcdef01234567'
  const base = { formatVersion: 1, feature: 'edit-advice', worktree, paths: [], until: until() }
  const without = key => Object.fromEntries(Object.entries(base).filter(([name]) => name !== key))
  const cases = [
    [true, [{}, { until: 0 }, { base: sha }, ...['worktree', 'index', 'include', 'all', 'stop'].map(compare => ({ compare })),
      ...['', '.', 'a', 'a/b.md', './a/', 'a/./b', '..a', 'a..', 'a/...', 'a b/日本語', '改行\nの後/..x', 'ab:c'].map(path => ({ paths: [path] }))]],
    [false, [
      { formatVersion: 2 }, { formatVersion: '1' }, { worktree: '' }, { worktree: 1 }, { worktree: null }, { worktree: 'relative' }, { worktree: worktree + '\0' },
      ...[null, 'sources', {}, [1], [null], ['/a'], ['a\\b'], ['C:/a'], ['c:a'], ['..'], ['../a'], ['a/..'], ['a/../b'], ['a\0b'], ['a', '../b']].map(paths => ({ paths })),
      ...['none', '', null, 1, ['all']].map(compare => ({ compare })),
      ...[sha.slice(1), sha + '0', sha.toUpperCase(), 'main', '', null, 1, [sha]].map(base => ({ base })),
      ...[-1, 1.5, 2 ** 53, '1', null].map(until => ({ until })),
      { path: ['a'] }, { cwd: worktree }
    ]]
  ]
  for (const [sound, changes] of cases) {
    const inputs = [...changes.map(change => ({ ...base, ...change })), ...(sound ? [] : ['formatVersion', 'worktree', 'paths', 'until'].map(without))]
    for (const input of inputs) {
      assert.equal(problems('input', 'advice', input).length === 0, sound, `Schema: ${JSON.stringify(input)}`)
      const { reasons: found } = advise(input)
      assert.equal(!found.some(({ code }) => code === 'INPUT_INVALID'), sound, `advise: ${JSON.stringify(input)} ${JSON.stringify(found)}`)
    }
  }
})

test('V100-07 フックの入口から共通処理へ渡る入力が、助言の Schema に合う', () => {
  const repository = new Repository(undefined, mixed)
  const cwd = repository.root
  const given = [
    [{ feature: 'edit-advice', paths: [join(cwd, skill), 'sources/demo/まだ無い/a b.md'] }, { paths: [skill, 'sources/demo/まだ無い/a b.md'] }],
    [{ feature: 'edit-advice', cwd: repository.at('sources/demo'), paths: ['../other/core/README.md', windows ? 'core\\plugin.json' : 'core/plugin.json'] }, { paths: ['sources/other/core/README.md', 'sources/demo/core/plugin.json'] }],
    [{ feature: 'commit-check', command: 'git commit -m x' }, { paths: [], compare: 'index' }],
    [{ feature: 'commit-check', command: 'git commit -am x' }, { paths: [], compare: 'all' }],
    [{ feature: 'commit-check', command: 'git add -A && git commit -m x' }, { paths: [], compare: 'worktree' }],
    [{ feature: 'commit-check', command: 'cd sources && git commit -m x demo ./other/core/' }, { paths: ['sources/demo', 'sources/other/core'], compare: 'all' }],
    [{ feature: 'commit-check', command: 'git commit -m x .' }, { paths: [''], compare: 'all' }],
    [{ feature: 'commit-check', command: 'git commit -i README.md -m x' }, { paths: ['README.md'], compare: 'include' }],
    [{ feature: 'stop-check', cwd: repository.at('sources/demo/core') }, { paths: [], compare: 'stop' }]
  ]
  for (const [input, expected] of given) {
    const limit = until()
    const made = toInput({ cwd, until: limit, ...input })
    assert.deepEqual(problems('input', 'advice', made), [], JSON.stringify(input))
    assert.deepEqual(made, { formatVersion: 1, feature: input.feature, worktree: cwd, until: limit, ...expected }, JSON.stringify(input))
  }
  assert.equal(toInput({ feature: 'commit-check', cwd, command: 'git status', until: until() }), null)
})

test('V100-07 助言の結果が、どの状態でも Schema に合う', () => {
  const repository = new Repository(undefined, mixed)
  const { root: cwd } = repository
  // ask が、結果を毎回 Schema に当てる。
  assert.equal(ask('stop-check', cwd).status, 'ok')
  assert.equal(ask('stop-check', fresh('管理外')).status, 'skipped')
  assert.equal(ask('stop-check', cwd, { until: 0 }).status, 'error')
  assert.equal(ask('edit-advice', cwd, { paths: ['sources/demo/core/plugin.json', '.agents/plugins/marketplace.json', 'plugins/demo/a.md', 'distributions/codex/demo/a.md'] }).count, 4)
  repository.write({ 'sources/_shared/launch/launch.sh': 'x\n', 'sources/demo/core/plugin.json': version('1.x') })
  assert.deepEqual(ask('stop-check', cwd).codes, ['VERSION_NOT_RAISED', 'VERSION_INVALID'])
  // 全ての理由コード。詳細の件数と長さの上限も、Schema の値と合う。
  for (const [code, [status]] of Object.entries(reasons)) {
    const found = result('stop-check', Array.from({ length: 12 }, () => ({ code, skills: ['plugin-toolkit'], detail: '長い名前'.repeat(100) })))
    assert.deepEqual([found.status, problems('result', 'advice', found)], [status, []], code)
  }
  // 機能 ID を読めないときは null。
  for (const input of [null, {}, { feature: 'none' }]) assert.deepEqual([advise(input).feature, problems('result', 'advice', advise(input))], [null, []])
})

const kinds = ['advice', 'context', 'guard', 'lifecycle']
test('V100-08 種類ごとに、認める状態と、理由コードの要る状態が決まっている', () => {
  const allowed = {
    advice: ['ok', 'finding', 'skipped', 'error'], context: ['context', 'skipped', 'error'], guard: ['allow', 'deny', 'error'], lifecycle: ['ok', 'skipped', 'error']
  }
  const explained = ['finding', 'skipped', 'error', 'deny']
  const reason = [{ code: 'SOME_REASON', count: 1 }]
  for (const kind of kinds) {
    for (const status of [...new Set(Object.values(allowed).flat()), 'block', '', null]) {
      const made = { formatVersion: 1, feature: 'probe', status, reasons: reason, count: 1, skills: ['inspect'], detail: ['a/b.md'], ...(kind === 'context' && status === 'context' && { context: '足す文' }) }
      const sound = value => problems('result', kind, value).length === 0
      assert.equal(sound(made), allowed[kind].includes(status), `${kind} ${status}`)
      if (!sound(made)) continue
      assert.equal(sound({ ...made, reasons: [], count: 0 }), !explained.includes(status), `${kind} ${status} の理由なし`)
      for (const change of [{ formatVersion: 2 }, { feature: 'Probe' }, { reasons: [{ code: 'lower', count: 1 }] }, { reasons: [{ code: 'A', count: 0 }] }, { reasons: ['A'] }, { count: -1 }, { skills: ['Inspect'] },
        { detail: Array(11).fill('a') }, { detail: ['長'.repeat(201)] }, { permission: 'allow' }]) assert.ok(!sound({ ...made, ...change }), `${kind} ${status} ${JSON.stringify(change).slice(0, 60)}`)
    }
  }
  // 足す文は、状態が context のときだけ要る。ほかの種類は持たない。
  const context = { formatVersion: 1, feature: 'probe', status: 'context', reasons: [], count: 1, skills: [], detail: [] }
  assert.ok(problems('result', 'context', context).length && problems('result', 'context', { ...context, context: '' }).length)
  assert.ok(problems('result', 'context', { ...context, status: 'error', reasons: reason, context: '足す文' }).length)
  assert.ok(problems('result', 'advice', { ...context, status: 'ok', context: '足す文' }).length)
})

test('V100-08 種類ごとに、判定に使う項目が決まっている', () => {
  const common = { formatVersion: 1, feature: 'probe', event: 'PreToolUse', cwd: windows ? 'C:\\work' : '/work', until: 1 }
  const own = {
    // 助言は、作業ツリーとパス（上の試験）のほかに、道具の呼び出しそのものを調べる形を持つ。
    advice: [[{ tool: 'Bash', input: { command: 'x' } }, true], [{ tool: 'x', input: null }, true], [{}, false], [{ tool: 'Bash' }, false], [{ input: {} }, false], [{ tool: 'Bash', input: {}, paths: [] }, false], [{ tool: 'Bash', input: {}, compare: 'index' }, false], [{ prompt: 'x' }, false]],
    context: [[{ prompt: '' }, true], [{ source: 'startup' }, true], [{}, false], [{ prompt: 'x', source: 'startup' }, false], [{ source: '' }, false], [{ tool: 'Bash', input: {} }, false]],
    guard: [[{ tool: 'Bash', input: { command: 'x' } }, true], [{ tool: 'x', input: null }, true], [{ prompt: 'x' }, true], [{}, false], [{ tool: 'Bash' }, false], [{ input: {} }, false], [{ tool: '', input: {} }, false],
      [{ tool: 'Bash', input: {}, prompt: 'x' }, false], [{ tool: 'Bash', prompt: 'x' }, false], [{ source: 'startup' }, false]],
    lifecycle: [[{ source: 'resume' }, true], [{ reason: 'other' }, true], [{}, false], [{ source: 'resume', reason: 'other' }, false], [{ prompt: 'x' }, false],
      // 道具の後始末（質問への回答の記録など）は、道具の入力と結果を受け取る。
      [{ tool: 'AskUserQuestion', input: {}, response: { answers: {} } }, true], [{ tool: 'x', input: {} }, false], [{ tool: 'x', response: {} }, false], [{ tool: 'x', input: {}, response: {}, source: 'startup' }, false]]
  }
  // どの種類でも省けるものと、種類で決まるもの。値は、ホストのまま。
  const place = common.cwd
  const more = {
    advice: [[{ session: 'abc-1' }, true], [{ call: 'toolu_1' }, false], [{ transcript: place }, false]],
    context: [[{ session: 'abc-1' }, true], [{ call: 'toolu_1' }, false], [{ agent: { id: 'a' } }, false]],
    guard: [[{ session: 'abc-1', call: 'toolu_1', mode: 'default', agent: { id: 'a', type: 'reviewer' } }, true], [{ agent: {} }, true], [{ agent: 'a' }, false], [{ agent: { name: 'a' } }, false], [{ transcript: place }, false]],
    lifecycle: [[{ session: 'abc-1', transcript: place }, true], [{ transcript: 'relative' }, false], [{ mode: 'default' }, false]]
  }
  for (const [kind, cases] of Object.entries(more)) {
    const [[good]] = own[kind]
    for (const [change, sound] of [...cases, [{ session: '' }, false], [{ session: 1 }, false], [{ session: 'a\nb' }, false], [{ session: 'x'.repeat(257) }, false]]) {
      assert.equal(problems('input', kind, { ...common, ...good, ...change }).length === 0, sound, `${kind} ${JSON.stringify(change).slice(0, 80)}`)
    }
  }
  assert.equal(problems('input', 'lifecycle', { ...common, tool: 'x', input: {}, response: {}, call: 'toolu_1' }).length, 0)
  for (const [kind, cases] of Object.entries(own)) {
    for (const [change, sound] of cases) assert.equal(problems('input', kind, { ...common, ...change }).length === 0, sound, `${kind} ${JSON.stringify(change)}`)
    const [[good]] = cases
    for (const key of Object.keys(common)) assert.ok(problems('input', kind, { ...common, ...good, [key]: undefined }).length, `${kind} の ${key}`)
    for (const change of [{ worktree: common.cwd }, { event: 'Pre Tool' }, { cwd: 'relative' }, { feature: 'Probe' }]) assert.ok(problems('input', kind, { ...common, ...good, ...change }).length, `${kind} ${JSON.stringify(change)}`)
  }
})

test('V100-08 フックの作り方の手順に書いた例が、Schema に合う', () => {
  const text = readFileSync(join(root, 'sources/extension-toolkit/core/skills/hook-toolkit/references/plugin-hooks.md'), 'utf8')
  const examples = text.split('\n').filter(line => line.startsWith('{ "formatVersion"')).map(line => JSON.parse(line))
  const kindOf = { 'edit-advice': 'advice', 'network-advice': 'advice', 'start-context': 'context', 'write-guard': 'guard', 'session-cleanup': 'lifecycle' }
  const seen = examples.map(example => {
    const side = 'until' in example ? 'input' : 'result'
    for (const kind of [kindOf[example.feature], null]) assert.deepEqual(problems(side, kind, example), [], JSON.stringify(example))
    return `${side} ${kindOf[example.feature]}`
  })
  // 助言は、作業ツリーを調べる形と、道具の呼び出しを調べる形の 2 つを載せる。
  assert.deepEqual(seen, ['input advice', ...kinds.map(kind => `input ${kind}`), 'result advice', 'result context', 'result guard'])
  // どの種類の形にも合わないもの。
  assert.ok(problems('input', null, { ...examples[0], event: 'Stop' }).length && problems('result', null, { ...examples[5], status: 'block' }).length)
})
