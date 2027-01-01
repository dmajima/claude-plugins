// add-hook の雛形から作った入口（V100-08 のうち、実機を使わない部分）。4 つの種類を 1 つずつ持つプラグインを生成器で作り、配布物の入口を起こす。
// 期待値は、設計書 6.1 節の種類ごとの表と「対象 worktree の確定」、6.4 節の失敗時の扱い、ADR-104・105 から書いたもの。
// 試す生成器の置き場は、環境変数 V100_GENERATOR で変えられる。
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { cpSync, existsSync, mkdirSync, readFileSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import { join, relative } from 'node:path'
import { test } from 'node:test'
import { pathToFileURL } from 'node:url'
import { bash, brief, each, execute, forward, fresh, gitIn, hosts, module, patch, problems, Repository, root, ways, windows } from './lib.mjs'

const { toInput } = await module('advice.mjs')
const targets = { claude: 'claude-code', codex: 'codex' }
const entries = { claude: 'hooks/run.mjs', codex: 'com.openai/hooks/run.mjs' }
const events = {
  advice: ['claude-code/PreToolUse:Edit|Write|NotebookEdit', 'codex/PreToolUse:apply_patch', 'Stop'], context: ['SessionStart', 'UserPromptSubmit'],
  guard: ['PreToolUse', 'PermissionRequest', 'UserPromptSubmit'], lifecycle: ['SessionStart', 'SessionEnd', 'PreCompact']
}
const kinds = Object.keys(events)

const market = new Repository(fresh('雛形'), { 'README.md': 'x\n' })
const scaffold = join(process.env.V100_GENERATOR ?? join(root, 'sources/extension-toolkit/core/scripts/native'), 'scaffold.mjs')
const toolkit = (operation, ...args) => execFileSync(process.execPath, [scaffold, operation, '--root', market.root, '--name', 'probe', ...args, '--apply'], { encoding: 'utf8', windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] })
toolkit('create', '--author', 'Example', '--description', '検体', '--target', 'claude-code,codex')
for (const [kind, names] of Object.entries(events)) toolkit('add-hook', '--feature', `probe-${kind}`, '--kind', kind, '--target', 'claude-code,codex', ...names.flatMap(name => ['--event', name]), '--description', '検体')
// 秒数の違う機能を、後から足す。自分で終える上限は、15 秒のものが 12 秒、4 秒のものが 1 秒になる。
toolkit('add-hook', '--feature', 'probe-short', '--kind', 'guard', '--target', 'claude-code,codex', '--event', 'PreToolUse', '--description', '検体', '--timeout', '4')
toolkit('build')
const built = host => market.at(`distributions/${targets[host]}/probe`)

// 共通処理を、受け取った入力を書き残して、決めた結果を返すものに替えた配布物。
const spying = Object.fromEntries(hosts.map(host => {
  const dist = join(fresh('替えた配布物'), 'probe')
  cpSync(built(host), dist, { recursive: true })
  for (const kind of kinds) {
    writeFileSync(join(dist, `scripts/hooks/probe-${kind}.mjs`), `import { writeFileSync } from 'node:fs'
export function run(input) {
  writeFileSync(process.env.PROBE_INPUT, JSON.stringify(input))
  return JSON.parse(process.env.PROBE_RESULT)
}
export const message = ({ status }) => '知らせる文（' + status + '）'
`)
  }
  return [host, dist]
}))

const outcome = (kind, status, more = {}) => ({ formatVersion: 1, feature: `probe-${kind}`, status, reasons: [], count: 0, skills: [], detail: [], ...more })
const passing = { advice: 'ok', context: 'context', guard: 'allow', lifecycle: 'ok' }
const pass = kind => outcome(kind, passing[kind], kind === 'context' ? { context: '足す文' } : {})
let serial = 0
const notes = fresh('受け取った入力')
// 守りは、通すときに 90 で終える。0 は、判定せずに終わったものとみなされる（contracts.md の 5 章）。
const passed = kind => kind === 'guard' ? 90 : 0
// 入口を、ランチャーと同じ引数と変数で起こす。given は、共通処理が受け取った入力。呼ばれていなければ null。
async function enter(host, kind, input, { result = pass(kind), dist = spying[host] } = {}) {
  const note = join(notes, `${++serial}.json`)
  const env = { PROBE_INPUT: note, PROBE_RESULT: JSON.stringify(result), LAUNCH_LABEL: `probe:probe-${kind}` }
  const run = await execute(process.execPath, [join(dist, entries[host]), kind, `probe-${kind}`], { input: typeof input === 'string' ? input : JSON.stringify(input), env })
  return { ...run, stderr: brief(run.stderr), given: existsSync(note) ? JSON.parse(readFileSync(note, 'utf8')) : null }
}
// ホストの形式。モデル宛と、利用者宛。
const toModel = (event, text) => JSON.stringify({ hookSpecificOutput: { hookEventName: event, additionalContext: text } })
const toUser = text => JSON.stringify({ systemMessage: text })
const shape = ({ status, stdout, stderr, given }) => ({ status, stdout, stderr, called: given !== null })

const place = new Repository(undefined, { 'src/a.txt': 'x\n' })
const cwd = place.root
const samples = {
  advice: { cwd, hook_event_name: 'Stop' },
  context: { cwd, hook_event_name: 'UserPromptSubmit', prompt: '頼む' },
  guard: { cwd, hook_event_name: 'PreToolUse', tool_name: 'Bash', tool_input: { command: 'ls' } },
  lifecycle: { cwd, hook_event_name: 'SessionStart', source: 'startup' }
}

test('V100-08 雛形の入口は、ホストの入力を、種類ごとの Schema に合う形で共通処理へ渡す', async () => {
  const tool = (event, name, given) => ({ cwd, session_id: 's', hook_event_name: event, tool_name: name, tool_input: given })
  const own = (event, more) => ({ event, cwd, ...more })
  const cases = [
    ['advice', samples.advice, { worktree: cwd, paths: [] }],
    ['advice', { ...samples.advice, cwd: place.at('src') }, { worktree: cwd, paths: [] }],
    ['advice', tool('PreToolUse', 'Write', { file_path: join(cwd, 'src/新しい 場所/b.md'), content: 'x' }), { worktree: cwd, paths: ['src/新しい 場所/b.md'] }],
    ['advice', tool('PreToolUse', 'Edit', { file_path: forward(join(cwd, 'src/a.txt')) }), { worktree: cwd, paths: ['src/a.txt'] }],
    ['advice', tool('PreToolUse', 'NotebookEdit', { notebook_path: join(cwd, 'n.ipynb') }), { worktree: cwd, paths: ['n.ipynb'] }],
    ['advice', { ...tool('PreToolUse', 'apply_patch', { command: patch('*** Update File: a.txt', '*** Move to: ../docs/b.txt', '@@', '-x', '+*** Add File: c.txt', '*** Delete File: a.txt') }), cwd: place.at('src') }, { worktree: cwd, paths: ['src/a.txt', 'docs/b.txt'] }],
    ['context', samples.context, own('UserPromptSubmit', { prompt: '頼む' })],
    ['context', { cwd, hook_event_name: 'SessionStart', source: 'resume', model: 'm' }, own('SessionStart', { source: 'resume' })],
    ['guard', samples.guard, own('PreToolUse', { tool: 'Bash', input: { command: 'ls' } })],
    ['guard', tool('PermissionRequest', 'mcp__x__y', null), own('PermissionRequest', { tool: 'mcp__x__y', input: null })],
    ['guard', { cwd, hook_event_name: 'UserPromptSubmit', prompt: '' }, own('UserPromptSubmit', { prompt: '' })],
    ['lifecycle', samples.lifecycle, own('SessionStart', { source: 'startup' })],
    ['lifecycle', { cwd, hook_event_name: 'SessionEnd', reason: 'other' }, own('SessionEnd', { reason: 'other' })],
    ['lifecycle', { cwd, hook_event_name: 'PreCompact', trigger: 'auto' }, own('PreCompact', { reason: 'auto' })]
  ]
  await each(hosts.flatMap(host => cases.map(row => [host, ...row])), async ([host, kind, input, expected]) => {
    const start = Date.now()
    const { status, stderr, given } = await enter(host, kind, input)
    const label = `${host} ${kind} ${JSON.stringify(input)} ${stderr}`
    assert.deepEqual([status, stderr], [passed(kind), ''], label)
    assert.deepEqual(problems('input', kind, given), [], label)
    const { until, ...rest } = given
    assert.deepEqual(rest, { formatVersion: 1, feature: `probe-${kind}`, ...expected }, label)
    assert.ok(until > start && until < start + 60000, label)
  }, 4)
})

test('V100-08 雛形の入口は、自分で終える上限を、機能ごとに登録した秒数から決める', async () => {
  await each(hosts, async host => {
    const dist = join(fresh('遅い判定'), 'probe')
    cpSync(built(host), dist, { recursive: true })
    // どちらの判定も 1.6 秒かかる。
    for (const [feature, kind] of [['probe-guard', 'guard'], ['probe-short', 'guard']]) {
      writeFileSync(join(dist, `scripts/hooks/${feature}.mjs`), `export async function run() {
  await new Promise(done => setTimeout(done, 1600))
  return { formatVersion: 1, feature: '${feature}', status: 'allow', reasons: [], count: 0, skills: [], detail: [] }
}
export const message = () => ''
`)
      const { status, stderr } = await execute(process.execPath, [join(dist, entries[host]), kind, feature], { input: JSON.stringify(samples.guard) })
      const expected = feature === 'probe-short' ? [2, '[probe-short] blocked: TIME_LIMIT'] : [90, '']
      assert.deepEqual([status, brief(stderr)], expected, `${host} ${feature}`)
    }
  })
})

test('V100-08 雛形の助言は、対象の作業ツリーを 1 つに決められなければ、共通処理を呼ばずに未検査にする', async () => {
  const outside = fresh('管理外')
  const other = new Repository(undefined, { 'b.txt': 'x\n' })
  mkdirSync(place.at('src/中'))
  const inner = new Repository(place.at('src/中'), { 'c.txt': 'x\n' })
  const tree = join(fresh('追加'), 'tree')
  gitIn(cwd, 'worktree', 'add', '-q', '--detach', tree)
  const link = join(fresh('別名'), 'link')
  symlinkSync(cwd, link, 'junction')
  const within = (worktree, ...paths) => ({ worktree, paths })
  // [編集するパス, 作業ディレクトリ, 渡る対象か理由コード]
  const cases = [
    [[join(outside, 'a.md')], cwd, 'WORKTREE_MISSING'],
    [[], outside, 'WORKTREE_MISSING'],
    [['src/a.txt', join(outside, 'a.md')], cwd, 'PATH_OUTSIDE'],
    [['src/a.txt', other.at('b.txt')], cwd, 'WORKTREE_AMBIGUOUS'],
    [['src/a.txt', inner.at('c.txt')], cwd, 'WORKTREE_AMBIGUOUS'],
    [[join(cwd, 'src/a.txt')], outside, within(cwd, 'src/a.txt')],
    [[inner.at('c.txt')], cwd, within(inner.root, 'c.txt')],
    [[relative(cwd, join(tree, 'src/a.txt'))], cwd, within(tree, 'src/a.txt')],
    [[join(link, 'src/new/a.txt')], link, within(cwd, 'src/new/a.txt')],
    ...(windows ? [[['\\\\host.invalid\\share\\a.md'], cwd, 'PATH_UNSUPPORTED'], [['//host.invalid/share/a.md'], cwd, 'PATH_UNSUPPORTED'], [[], '\\\\host.invalid\\share', 'PATH_UNSUPPORTED'], [['Q:\\none\\a.md'], cwd, 'WORKTREE_MISSING']] : [])
  ]
  await each(cases, async ([paths, from, expected]) => {
    const input = paths.length ? { cwd: from, hook_event_name: 'PreToolUse', tool_name: 'apply_patch', tool_input: { command: patch(...paths.map(path => `*** Add File: ${path}`)) } } : { cwd: from, hook_event_name: 'Stop' }
    const run = await enter('codex', 'advice', input)
    if (typeof expected === 'string') assert.deepEqual(shape(run), { status: 0, stdout: '', stderr: `[probe:probe-advice] not checked: ${expected}`, called: false }, JSON.stringify(paths))
    else assert.deepEqual(within(run.given?.worktree, ...run.given?.paths ?? []), expected, JSON.stringify(paths) + run.stderr)
    // extension-toolkit の決め方と同じ答えになる。
    let same
    try { const { worktree, paths: inside } = toInput({ feature: 'edit-advice', cwd: from, paths, until: Date.now() + 60000 }); same = within(worktree, ...inside) } catch (error) { same = error.code }
    assert.deepEqual(same, expected, JSON.stringify(paths))
  }, 4)
})

test('V100-08 雛形の入口は、種類ごとに決めた形で結果を返す', async () => {
  const why = { reasons: [{ code: 'FIRST', count: 2 }, { code: 'SECOND', count: 1 }], count: 3 }
  const quiet = { status: 0, stdout: '', stderr: '' }
  const unchecked = (kind, codes = 'FIRST SECOND') => ({ status: 0, stdout: '', stderr: `[probe:probe-${kind}] not checked: ${codes}` })
  const stopped = status => ({ status: 2, stdout: '', stderr: `知らせる文（${status}）` })
  const at = (event, more) => ({ cwd, hook_event_name: event, ...more })
  const cases = [
    ['advice', 'ok', at('Stop'), quiet],
    ['advice', 'finding', { ...samples.guard }, { ...quiet, stdout: toModel('PreToolUse', '知らせる文（finding）') }],
    // 応答の終わりに additionalContext を返すと、続きを求めたことになる。
    ['advice', 'finding', at('Stop'), { ...quiet, stdout: toUser('知らせる文（finding）') }],
    ['advice', 'finding', at('SubagentStop'), { ...quiet, stdout: toUser('知らせる文（finding）') }],
    ['advice', 'error', at('PostToolUse'), { ...quiet, stdout: toModel('PostToolUse', '知らせる文（error）') }],
    ['advice', 'skipped', at('Stop'), unchecked('advice')],
    ['context', 'context', samples.context, { ...quiet, stdout: toModel('UserPromptSubmit', '足す文') }],
    ['context', 'skipped', samples.context, unchecked('context')],
    // 失敗しても、何も足さない。
    ['context', 'error', samples.context, unchecked('context')],
    ['lifecycle', 'ok', samples.lifecycle, quiet],
    ['lifecycle', 'skipped', samples.lifecycle, unchecked('lifecycle')],
    ['lifecycle', 'error', at('SessionEnd', { reason: 'other' }), unchecked('lifecycle')],
    ['guard', 'allow', samples.guard, { ...quiet, status: 90 }],
    ['guard', 'deny', samples.guard, stopped('deny')],
    ['guard', 'error', samples.guard, stopped('error')]
  ]
  await each(hosts.flatMap(host => cases.map(row => [host, ...row])), async ([host, kind, status, input, expected]) => {
    const result = outcome(kind, status, { ...why, ...(status === 'context' && { context: '足す文' }) })
    assert.deepEqual(problems('result', kind, result), [])
    assert.deepEqual(shape(await enter(host, kind, input, { result })), { ...expected, called: true }, `${host} ${kind} ${status}`)
  }, 4)
})

test('V100-08 雛形の入口は、決まりに無い結果を、守りでは止め、ほかでは未検査にする', async () => {
  const invalid = kind => ({ status: 0, stdout: kind === 'advice' ? toUser('[probe:probe-advice] 未検査（RESULT_INVALID）') : '', stderr: `[probe:probe-${kind}] not checked: RESULT_INVALID` })
  // 種類に無い状態と、理由の無い未検査。
  const cases = [
    ...['advice', 'context', 'lifecycle'].flatMap(kind => ['deny', '', null].map(status => [kind, outcome(kind, status), invalid(kind)])),
    ...['advice', 'context', 'lifecycle'].map(kind => [kind, outcome(kind, 'skipped'), invalid(kind)]),
    ...['ok', 'skipped', 'finding', ''].map(status => ['guard', outcome('guard', status), { status: 2, stdout: '', stderr: `知らせる文（${status}）` }]),
    ['guard', null, { status: 2, stdout: '', stderr: '[probe:probe-guard] blocked: ENTRY_FAILED' }]
  ]
  await each(cases, async ([kind, result, expected]) => {
    assert.ok(problems('result', kind, result).length, '試験の準備の誤り')
    assert.deepEqual(shape(await enter('claude', kind, samples[kind], { result })), { ...expected, called: true }, `${kind} ${JSON.stringify(result)}`)
  }, 4)
})

test('V100-08 雛形の入口は、形の違う入力と欠けた部品を、守りでは止め、ほかでは通す', async () => {
  const expected = (kind, code, event) => kind === 'guard' ? { status: 2, stdout: '', stderr: `[probe:probe-guard] blocked: ${code}`, called: false }
    : { status: 0, stdout: kind === 'advice' && event ? (event === 'PreToolUse' ? text => toModel(event, text) : toUser)(`[probe:probe-advice] 未検査（${code}）`) : '', stderr: `[probe:probe-${kind}] not checked: ${code}`, called: false }
  const without = (kind, key) => Object.fromEntries(Object.entries(samples[kind]).filter(([name]) => name !== key))
  const edit = (tool, given) => ({ cwd, hook_event_name: 'PreToolUse', tool_name: tool, tool_input: given })
  const wrong = [
    ...kinds.flatMap(kind => ['{', '[]', without(kind, 'cwd'), without(kind, 'hook_event_name'), { ...samples[kind], cwd: 1 }, { ...samples[kind], cwd: 'relative' }, { ...samples[kind], hook_event_name: 5 }].map(input => [kind, input])),
    ['context', without('context', 'prompt')], ['lifecycle', without('lifecycle', 'source')], ['guard', without('guard', 'tool_name')], ['guard', without('guard', 'tool_input')],
    ['context', { ...samples.context, prompt: 5 }], ['guard', { ...samples.guard, tool_name: '' }], ['guard', { ...samples.guard, prompt: null }], ['lifecycle', { ...samples.lifecycle, source: null }],
    ['advice', { ...samples.advice, cwd: cwd + '\0' }],
    // Copilot CLI の入力は、項目の綴りが違い、イベントの名前が無い。
    ['advice', { cwd, sessionId: 's', timestamp: 1, toolName: 'edit', toolArgs: { path: 'a.md' } }],
    ...[['Write', null], ['Edit', {}], ['Write', { file_path: '' }], ['Write', { file_path: 5 }], ['NotebookEdit', { file_path: 'a' }], ['apply_patch', {}], ['apply_patch', { command: 5 }]].map(([tool, given]) => ['advice', edit(tool, given)])
  ]
  await each(wrong, async ([kind, input]) => {
    assert.deepEqual(shape(await enter('codex', kind, input)), expected(kind, 'INPUT_INVALID', input.hook_event_name), `${kind} ${JSON.stringify(input)}`)
  }, 4)

  // 共通処理を読めない配布物と、入口の部品が無い配布物。
  const lacking = part => { const dist = join(fresh('欠けた配布物'), 'probe'); cpSync(spying.claude, dist, { recursive: true }); rmSync(join(dist, part), { recursive: true }); return dist }
  const [noHooks, noParts] = ['scripts/hooks', 'scripts/_shared'].map(lacking)
  await each(kinds, async kind => {
    assert.deepEqual(shape(await enter('claude', kind, samples[kind], { dist: noHooks })), expected(kind, 'ENTRY_FAILED', samples[kind].hook_event_name), kind)
    // 部品を読み込めないことは、91 でランチャーに伝える。理由を添えるのも、種類ごとの値で終えるのも、ランチャー。
    assert.deepEqual(shape(await enter('claude', kind, samples[kind], { dist: noParts })), { status: 91, stdout: '', stderr: '', called: false }, kind)
  }, 4)
})

test('V100-08 判定を書く前の雛形は、調べたことにせず、守りは止める', async () => {
  for (const host of hosts) {
    for (const kind of kinds) {
      const { run } = await import(pathToFileURL(join(built(host), `scripts/hooks/probe-${kind}.mjs`)))
      assert.deepEqual(problems('result', kind, run({})), [], kind)
      const text = `[probe:probe-${kind}] 判定の結果は error（NOT_IMPLEMENTED 1 件）。`
      const expected = {
        advice: { status: 0, stdout: toUser(text), stderr: '' }, guard: { status: 2, stdout: '', stderr: text },
        context: { status: 0, stdout: '', stderr: '[probe:probe-context] not checked: NOT_IMPLEMENTED' }, lifecycle: { status: 0, stdout: '', stderr: '[probe:probe-lifecycle] not checked: NOT_IMPLEMENTED' }
      }[kind]
      assert.deepEqual(shape(await enter(host, kind, samples[kind], { dist: built(host) })), { ...expected, called: false }, `${host} ${kind}`)
    }
  }
})

test('V100-08 雛形の入口は、ランチャーから起こしても同じ結果になる', async () => {
  const start = (host, way, kind) => {
    const at = path => `${forward(built(host))}/${path}`
    const tail = [kind, at(entries[host]), `probe-${kind}`, samples[kind].hook_event_name]
    const [file, args] = way === 'bash' ? [bash, ['-p', at('scripts/_shared/launch/launch.sh'), ...tail]]
      : ['C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe', ['-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', at('scripts/_shared/launch/launch.ps1'), ...tail]]
    return execute(file, args, { input: JSON.stringify(samples[kind]), cwd })
  }
  await each(hosts.flatMap(host => ways.flatMap(way => ['advice', 'guard'].map(kind => [host, way, kind]))), async ([host, way, kind]) => {
    const { status, stdout, stderr } = await start(host, way, kind)
    assert.deepEqual([status, (stdout || stderr).includes(`[probe:probe-${kind}]`)], [kind === 'guard' ? 2 : 0, true], `${host} ${way} ${kind} ${stdout} ${stderr}`)
  }, 4)
})
