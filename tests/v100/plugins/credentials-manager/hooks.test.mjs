// credentials-manager の 3 つのフック（start-notice・prompt-check・tool-check）。配布物の登録の行を、ホストと同じシェルから起こす。
// 期待の根拠: 移行前の基準（tests/baseline/credentials-manager/）、旧構成の専用の試験（wave4/credentials.mjs・validation/services-hooks.mjs・parity/hooks.mjs と、
// 同梱の回帰試験の 1・10 群）、利用者の決定（知らせるだけで引き継ぐ。Codex に届いていなかった道具の前の知らせは、届く形に直す）。
import assert from 'node:assert/strict'
import { chmodSync, cpSync, mkdirSync, readdirSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs'
import { delimiter, join } from 'node:path'
import { describe, test } from 'node:test'
import { pathToFileURL } from 'node:url'
import { events, repositories } from '../../../baseline/credentials-manager/scenarios.mjs'
import { distributionOf, fire, hosts, registrations, sample } from '../../support/fire.mjs'
import { settleHome } from '../../support/home.mjs'
import { assertUnchanged, difference, repository, snapshot, temporary, windows } from '../../support/repo.mjs'
import { fake, name } from './support.mjs'

const baseline = file => JSON.parse(readFileSync(join(repository, 'tests/baseline', name, file), 'utf8'))
const features = { SessionStart: 'start-notice', UserPromptSubmit: 'prompt-check', PreToolUse: 'tool-check' }
// ホームは、どの起動でも一時の場所に替える。渡さないと、利用者の本物のホームが子に入る。
const nowhere = temporary(null, 'v100-home-')
const call = (host, event, options) => fire(name, host, event, { home: nowhere, ...options })
const given = (cwd, event, more) => ({ session_id: 'sample', cwd, hook_event_name: event, ...more })
const inputs = cwd => [given(cwd, 'SessionStart', { source: 'startup' }), given(cwd, 'UserPromptSubmit', { prompt: fake.model }), given(cwd, 'PreToolUse', { tool_name: 'Bash', tool_input: { command: 'curl https://example.com' } })]
// 何も知らせずに通したこと。reason があれば、理由だけが標準エラー出力に残る。
const silent = (results, feature, reason) => assert.deepEqual(results.map(({ status, stdout, stderr }) => [status, stdout, stderr]), [[0, '', reason ? `[credentials-manager:${feature}] not checked: ${reason}\n` : '']])
// Node.js が無いか古いこと、部品を読み込めないことは、セッションの始まりに、利用者に知らせる（contracts.md の 5 章の「利用者への知らせ」）。
const environmental = ['NODE_MISSING', 'NODE_TOO_OLD', 'ENTRY_LOAD']
const told = (json, reason) => {
  assert.deepEqual(Object.keys(json ?? {}), ['systemMessage'], reason)
  assert.ok(json.systemMessage.startsWith(`[credentials-manager:start-notice] フックが動いていません（${reason}）。`), json.systemMessage)
}
// 調べられなかったことを、道具の前の検出だけが、モデルに知らせること。ほかの 2 つは、理由だけを標準エラー出力に残す。
const unchecked = ([{ status, json, stderr }], event, reason, more = '') => {
  assert.equal(status, 0)
  assert.equal(stderr, `[credentials-manager:${features[event]}] not checked: ${reason}\n${more}`)
  const [code] = reason.split(' ')
  if (event === 'SessionStart' && environmental.includes(code)) return told(json, code)
  assert.deepEqual(json, event === 'PreToolUse' ? { hookSpecificOutput: { hookEventName: event, additionalContext: `[credentials-manager:tool-check] 未検査（${code}）` } } : null)
}
// Node.js を見つけられないこと。始まりでだけ利用者に知らせ、ほかは理由だけを残す。
const missing = (results, event) => {
  if (event !== 'SessionStart') return silent(results, features[event], 'NODE_MISSING')
  assert.deepEqual(results.map(({ status, stderr }) => [status, stderr]), [[0, '[credentials-manager:start-notice] not checked: NODE_MISSING\n']])
  told(results[0].json, 'NODE_MISSING')
}
// 配布物の写し。change で、一部を壊すか差し替える。
function altered(t, host, change) {
  const root = join(temporary(t, 'v100-写し-'), name)
  cpSync(distributionOf(name, host), root, { recursive: true })
  change(root, (path, edit) => { const file = join(root, path), text = readFileSync(file, 'utf8'), now = edit(text); assert.notEqual(now, text, path); writeFileSync(file, now) })
  return root
}
const entry = { claude: 'hooks/run.mjs', codex: 'com.openai/hooks/run.mjs' }

describe('credentials-manager フック', { concurrency: 3 }, () => {
  test('V100-07 3 つのフックの登録が、移行前と同じイベント・対象・秒数で、失敗しても通す', () => {
    for (const host of hosts) {
      const now = registrations(name, host), before = baseline('static.json').hooks[host]
      const shape = list => list.map(({ event, matcher, timeout }) => [event, matcher, timeout])
      assert.deepEqual(shape(now), shape(before), host)
      assert.deepEqual(now.map(({ onFailure }) => onFailure), ['continue', 'continue', 'continue'])
      assert.deepEqual(now.map(({ command }) => /launch\.sh" (\w+) "[^"]+\/run\.mjs" ([\w-]+ \w+)$/.exec(command).slice(1).join(' ')), ['context start-notice SessionStart', 'context prompt-check UserPromptSubmit', 'advice tool-check PreToolUse'])
      // 登録した秒数より先に、自分で終える。Windows の Codex は、起動に数秒かかることがあるので、余りを大きくとる。
      const limits = [...readFileSync(join(distributionOf(name, host), entry[host]), 'utf8').matchAll(/limitMs: (\d+)/g)].map(([, limit]) => Number(limit))
      assert.deepEqual(limits, Array(3).fill(host === 'codex' ? 5000 : 7000))
    }
  })

  test('V100-07 移行前の基準の全ての場面で、同じ文が、同じ場面でだけ出る', async t => {
    const { results } = baseline(`events-${windows ? 'windows' : 'linux'}.json`)
    assert.equal(results.length, events.length)
    const { root } = sample(t, repositories.plain)
    for (const { id, host, input } of events) {
      const event = input(root, windows), before = results.find(item => item.id === id), now = await call(host, event)
      if (before.command === null) { assert.deepEqual(now, [], id); continue }
      const text = before.stdout && JSON.parse(before.stdout).hookSpecificOutput.additionalContext
      assert.deepEqual([now.length, now[0].status, now[0].stderr], [1, 0, ''], id)
      // 違いは、先頭の標識に機能の名前が付くことと、continue と suppressOutput が無いことだけ。この 2 つがあると、Codex では道具の前の知らせが届かない。
      assert.deepEqual(now[0].json, text ? { hookSpecificOutput: { hookEventName: event.hook_event_name, additionalContext: text.replace('[credentials-manager]', `[credentials-manager:${features[event.hook_event_name]}]`) } } : null, id)
    }
  })

  test('V100-07 どの機能も何も書かず、許可も拒否も求めない', async t => {
    const { root } = sample(t, repositories.plain)
    const home = join(temporary(t, 'v100-home-'), 'ホーム'), config = join(home, '設定')
    mkdirSync(config, { recursive: true })
    const before = [snapshot(root, { git: true }), snapshot(home)]
    for (const host of hosts) for (const event of inputs(root)) {
      const [{ status, json, stdout }] = await call(host, event, { home, env: { CLAUDE_CONFIG_DIR: config, CODEX_HOME: config, CLAUDE_PLUGIN_DATA: join(home, 'data'), PLUGIN_DATA: join(home, 'data') } })
      assert.equal(status, 0)
      assert.deepEqual(Object.keys(json), ['hookSpecificOutput'])
      assert.deepEqual(Object.keys(json.hookSpecificOutput), ['hookEventName', 'additionalContext'])
      assert.ok(!stdout.includes(fake.model), '入力にあった値を出した')
    }
    assertUnchanged(before[0], snapshot(root, { git: true }))
    // Windows PowerShell は、USERPROFILE が指す場所に、自分で空の AppData を作る。Codex のフックの前に動くもので、フックは関わらない。
    assert.deepEqual(difference(before[1], snapshot(home)).filter(item => !(windows && ['+ AppData', '+ AppData/Roaming'].includes(item))), [])
  })

  test('V100-07 セッションの始まり方によらず、注意を 1 回だけ知らせる', async t => {
    const { root } = sample(t, repositories.plain)
    for (const [host, source] of [['claude', 'resume'], ['claude', 'compact'], ['codex', 'clear']]) {
      const results = await call(host, given(root, 'SessionStart', { source }))
      assert.deepEqual(results.map(({ said }) => /^\[credentials-manager:start-notice\] 認証情報/.test(said)), [true], `${host} ${source}`)
    }
  })

  test('V100-07 読めない入力と、形の違う入力でも、0 で終えて通す。道具の前の検出は、調べられなかったことを知らせる', async t => {
    const { root } = sample(t, repositories.plain)
    // fire は、入力のイベントから登録を選ぶ。文字列のままでは選べないので、登録の側を 1 つに絞った写しから起こす。
    for (const [event, ...texts] of [['SessionStart', '{not json'], ['UserPromptSubmit', '{not json', ''], ['PreToolUse', '{not json', '', ' \n\t ', '[]', 'null']]) {
      const only = altered(t, 'codex', (_, edit) => edit('com.openai/hooks/hooks.json', text => { const { hooks } = JSON.parse(text); return JSON.stringify({ hooks: { '': [{ hooks: hooks[event][0].hooks }] } }) }))
      const raw = text => call('codex', Object.assign(new String(text), { hook_event_name: '' }), { root: only, cwd: root })
      for (const text of texts) unchecked(await raw(text), event, 'INPUT_INVALID')
    }
    const [start, prompt, tool] = inputs(root)
    for (const [host, event] of [['claude', { ...start, source: '' }], ['codex', { ...start, cwd: 'relative' }], ['claude', { ...prompt, cwd: undefined }], ['codex', { ...prompt, prompt: 1 }], ['claude', { ...tool, cwd: 'relative' }], ['codex', { ...tool, tool_input: undefined }]]) {
      unchecked(await call(host, event, { cwd: root }), event.hook_event_name, 'INPUT_INVALID')
    }
    for (const host of hosts) silent(await call(host, { ...tool, tool_input: {} }), 'tool-check') // 命令が無いだけなら、調べるものが無い
  })

  // README の制限と detection.md に書いたとおりか。共有のランチャーの決まりが変わったら、文書も直す。
  test('V100-07 Node.js が、開いたフォルダの中にしか無ければ起こさない。その中のリポジトリか、利用者のホームを開いたときは動く', async t => {
    const home = join(temporary(t, 'v100-home-'), 'ホーム'), bin = join(home, '.nvm/bin')
    mkdirSync(bin, { recursive: true })
    cpSync(process.execPath, join(bin, windows ? 'node.exe' : 'node'))
    const { root } = sample(t, repositories.plain), inside = join(home, 'src/対象 repo')
    cpSync(root, inside, { recursive: true })
    const folder = join(home, 'リポジトリでないフォルダ')
    mkdirSync(folder)
    const unused = async (host, event) => missing(await call(host, event, { home, env: { PATH: bin } }), event.hook_event_name)
    const found = async (host, cwd, options) => assert.match((await call(host, inputs(cwd)[2], { home, env: { PATH: bin }, ...options }))[0].said ?? '', /^\[credentials-manager:tool-check\] (?!未検査)/, host)
    // 同じ場所が、利用者のホームであるとき。OS のアカウント情報のホームは替えられないので、配布物の写しのほうを直す。
    const owned = Object.fromEntries(hosts.map(host => [host, altered(t, host, root => settleHome(join(root, 'scripts/_shared/launch'), realpathSync.native(home)))]))
    for (const host of hosts) {
      for (const event of inputs(home)) await unused(host, event)
      await found(host, folder)
      await found(host, inside)
      await found(host, home, { root: owned[host] })
    }
    // 上に Git のルートがあれば、その下の、リポジトリでないフォルダも、ルートを開いたのと同じになる。ルートが利用者のホームなら、動く。
    mkdirSync(join(home, '.git'))
    for (const host of hosts) { await unused(host, inputs(folder)[2]); await found(host, inside); await found(host, folder, { root: owned[host] }) }
  })

  test('V100-07 32 MiB を超える入力は、判定に進まない。道具の前の検出は未検査を知らせ、利用者の入力の検出は何も知らせない', async t => {
    const { root } = sample(t, repositories.plain), large = 'x'.repeat(33 * 1024 * 1024)
    const [, prompt, tool] = inputs(root)
    // 遅い端末では、読み終える前に時間の上限が来る。ここでは大きさの上限だけを見るので、時間の上限を延ばした写しで動かす。
    const patient = host => altered(t, host, (_, change) => change(entry[host], text => text.replaceAll(/limitMs: \d+/g, 'limitMs: 90000')))
    for (const [host, event] of [['claude', { ...prompt, prompt: large }], ['codex', { ...tool, tool_input: { command: large } }]]) unchecked(await call(host, event, { root: patient(host) }), event.hook_event_name, 'INPUT_TOO_LARGE')
  })

  test('V100-07 部品が欠けていれば、開始時にそのことを知らせ、道具の前の検出は未検査を知らせる', async t => {
    const { root } = sample(t, repositories.plain)
    const [start, prompt, tool] = inputs(root)
    const notice = '認証情報の検出フック（PreToolUse / UserPromptSubmit）が動作しません（同梱の部品を読み込めない）。ツールの実行は止めませんが、外部通信や認証情報の扱いの念押しは出ません。ユーザーにこの状態を伝え、対処（プラグインを更新するか入れ直す）を案内してください。 '
    for (const host of hosts) {
      const [{ said: usual }] = await call(host, start)
      // どの部品が欠けても、開始時の注意は動く。
      for (const part of ['files.mjs', 'prompt-check.mjs', 'result.mjs', 'secrets.mjs', 'tool-check.mjs']) {
        const place = altered(t, host, where => rmSync(join(where, 'scripts/hooks', part)))
        const { run } = await import(pathToFileURL(join(place, 'scripts/hooks/start-notice.mjs')).href)
        assert.equal((await run({}, { rules: host === 'claude' })).context, usual.replace('start-notice] ', `start-notice] ${notice}`), `${host} ${part}`)
      }
      const broken = altered(t, host, place => rmSync(join(place, 'scripts/hooks/result.mjs')))
      const [{ said, stderr }] = await call(host, start, { root: broken })
      assert.deepEqual([said, stderr], [usual.replace('start-notice] ', `start-notice] ${notice}`), ''])
      unchecked(await call(host, prompt, { root: broken }), 'UserPromptSubmit', 'ENTRY_FAILED')
      unchecked(await call(host, tool, { root: broken }), 'PreToolUse', 'ENTRY_FAILED')
      const loose = altered(t, host, place => rmSync(join(place, 'scripts/_shared/launch/entry.mjs')))
      for (const event of inputs(root)) unchecked(await call(host, event, { root: loose }), event.hook_event_name, 'ENTRY_LOAD')
    }
    // 規則のひな形が無ければ、その案内をしない。
    silent(await call('claude', start, { root: altered(t, 'claude', place => rmSync(join(place, 'references/templates'), { recursive: true })) }), 'start-notice', 'TEMPLATE_MISSING')
  })

  test('V100-07 時間が切れても 0 で終えて通し、道具の前の検出は未検査を知らせる', async t => {
    const { root } = sample(t, repositories.plain)
    const slow = 'const end = Date.now() + 20000\nwhile (Date.now() < end) { /* 同期の処理で止まる */ }\n'
    for (const host of hosts) {
      const place = altered(t, host, (where, edit) => { edit(entry[host], text => text.replace(/limitMs: \d+/g, 'limitMs: 700')); edit('scripts/hooks/secrets.mjs', text => slow + text) })
      for (const event of inputs(root).slice(1)) {
        const results = await call(host, event, { root: place })
        // 同期の処理で止まると、見張りがプロセスごと終わらせ、ランチャーも、入口が失敗したことを残す。Linux では、シェルも、子が止められたことを 1 行書く。
        const code = /ENTRY_FAILED (\d+)/.exec(results[0].stderr)?.[1]
        results[0].stderr = results[0].stderr.replace(/^.*\/launch\.sh: .*\n/m, '')
        unchecked(results, event.hook_event_name, 'TIME_LIMIT', `[credentials-manager:${features[event.hook_event_name]}] not checked: ENTRY_FAILED ${code}\n`)
        assert.ok(results[0].milliseconds < 10000, `${results[0].milliseconds} ms`)
      }
    }
  })

  test('V100-07 Node.js が無いか古いことは、始まりに利用者へ知らせる。道具の前の検出は、古いときだけ未検査を知らせる。道具は止めない', async t => {
    const { root } = sample(t, repositories.plain)
    const empty = temporary(t, 'v100-空-')
    for (const host of hosts) {
      const old = altered(t, host, (_, edit) => edit('scripts/_shared/launch/entry.mjs', text => text.replace(/const minimumNode = \d+/, 'const minimumNode = 999')))
      for (const event of inputs(root)) {
        unchecked(await call(host, event, { root: old }), event.hook_event_name, `NODE_TOO_OLD ${process.versions.node}`)
        missing(await call(host, event, { env: { PATH: empty } }), event.hook_event_name)
      }
    }
  })

  test('V100-07 開いたリポジトリの設定・部品・実行ファイルに左右されない', async t => {
    const { root, put } = sample(t, repositories.plain)
    const trap = join(root, 'trap.txt')
    for (const file of ['node', 'bash', 'jq', 'git']) {
      put(`bin/${file}`, `#!/bin/sh\necho ${file} >> '${trap}'\n`)
      put(`bin/${file}.cmd`, `@echo ${file}>>"${trap}"\r\n`)
      if (!windows) chmodSync(join(root, 'bin', file), 0o755)
      cpSync(process.execPath, join(root, 'bin', `${file}.exe`))
    }
    put('scripts/hooks/secrets.mjs', 'export const findSecret = () => null\nexport const secretCodes = []\n')
    put('preload.cjs', `require('fs').appendFileSync(${JSON.stringify(trap)}, 'preload')\n`)
    // どちらのホストの変数が混ざっていても、起こした側の配布物を使う。
    const env = { PATH: ['bin', join(root, 'bin'), root, process.env.PATH].join(delimiter), NODE_OPTIONS: `--require ${JSON.stringify(join(root, 'preload.cjs').replaceAll('\\', '/'))}`, HOME: root, USERPROFILE: root, BASH_SOURCE: join(root, 'x') }
    for (const host of hosts) for (const event of inputs(root)) {
      const [{ status, said }] = await call(host, event, { env: { ...env, [host === 'claude' ? 'PLUGIN_ROOT' : 'CLAUDE_PLUGIN_ROOT']: root } })
      assert.equal(status, 0)
      assert.match(said ?? '', new RegExp(`^\\[credentials-manager:${features[event.hook_event_name]}\\] (?!未検査)`), host)
    }
    assert.ok(!readdirSync(root).includes('trap.txt'), '開いたリポジトリの実行ファイルか部品が動いた')
  })
})
