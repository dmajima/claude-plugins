// anaguma の 4 つのフック（window-guard・answer-record・session-end・session-start）。
// 期待の根拠: 移行前の基準（tests/baseline/anaguma/）、利用者の決定（4 つとも必須で、イベント・matcher・秒数は移行前のまま）、共有のランチャーの決まり
// （docs/restructure/contracts.md の 5 章。守りは、確かめられなければ止める。ほかは、どんな失敗でも 0 で終えて何もしない）。
// 判定の網羅は、同梱の試験（scripts/hooks/tests/test_hooks.sh と scripts/tests/test_hooks_*.py）にある。ここでは、登録、基準の場面、入口が渡す入力の形、
// 失敗したときの扱いを見る。
//
// 登録の行は、OS のアカウントのホームで目印を探し、見つかれば、そこの記録を動かす。そのまま起こす試験は、捨ててよいホーム（V100_DISPOSABLE_HOME=1）
// だけで動かす。ほかの試験は、配布物に同梱の起動の台（scripts/hooks/tests/drive.mjs。本番の入口を読み込み、ホームだけを一時の場所に替える）を起こす。
import assert from 'node:assert/strict'
import { chmodSync, cpSync, existsSync, mkdirSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs'
import { userInfo } from 'node:os'
import { delimiter, join } from 'node:path'
import { describe, test } from 'node:test'
import { entryOf, events, other, recordsOf, repositories, run as execution, session, state } from '../../../baseline/anaguma/scenarios.mjs'
import { problems } from '../../hooks/lib.mjs'
import { fire, registrations, sample } from '../../support/fire.mjs'
import { settleHome } from '../../support/home.mjs'
import { filesUnder, launch, repository, temporary, windows } from '../../support/repo.mjs'
import { bash, isolated, plugin, python, skip, slashed } from './place.mjs'

const name = 'anaguma'
const features = { PreToolUse: ['guard', 'window-guard'], PostToolUse: ['lifecycle', 'answer-record'], SessionEnd: ['lifecycle', 'session-end'], SessionStart: ['lifecycle', 'session-start'] }
const area = '.claude/.local/plugins/anaguma'
const baseline = file => JSON.parse(readFileSync(join(repository, 'tests/baseline', name, file), 'utf8'))

// 本番の入口を、一時のホームで起こす。launcher なら、登録の行と同じく、共有のランチャーから起こす（目印は、台が一時のホームで見る）。
async function start(event, input, { home, cwd, root = plugin, env = {}, launcher = false }) {
  const drive = slashed(join(root, 'scripts/hooks/tests/drive.mjs')), [kind, feature] = features[event]
  const [file, ...args] = launcher ? [bash, '-p', slashed(join(root, 'scripts/_shared/launch/launch.sh')), kind, drive, feature, event] : [process.execPath, drive, kind, feature]
  const text = typeof input === 'string' || Buffer.isBuffer(input) ? input : JSON.stringify(input)
  return launch(file, args, { cwd, input: text, env: { ...isolated(home), DRIVE_HOME: home, CLAUDE_PLUGIN_ROOT: slashed(root), CLAUDE_PROJECT_DIR: cwd, CLAUDE_CODE_ENTRYPOINT: 'cli', ...env } })
}
// 使い捨てのリポジトリとホーム。records は、ホームに診断の記録を置く部品。
function place(t) {
  const home = join(temporary(t, 'v100-home-'), 'ホーム')
  mkdirSync(home)
  const { root: cwd, put } = sample(t, repositories.plain)
  return { home, cwd, put, records: recordsOf({ home, plugin }) }
}
// 配布物の写し（フックが使う部分だけ）。change で、一部を壊すか差し替える。
function altered(t, change = () => {}) {
  const root = join(temporary(t, 'v100-写し-'), name)
  for (const path of ['hooks', '.claude-plugin', 'references/safety', 'scripts/_shared', 'scripts/core', 'scripts/hooks']) cpSync(join(plugin, path), join(root, path), { recursive: true })
  change({
    remove: path => rmSync(join(root, path), { recursive: true }),
    edit(path, work) { const file = join(root, path), text = readFileSync(file, 'utf8'), now = work(text); assert.notEqual(now, text, path); writeFileSync(file, now) }
  })
  return root
}
const given = (cwd, event, more) => ({ session_id: session, transcript_path: join(cwd, 'projects', 'p', `${session}.jsonl`), cwd, hook_event_name: event, permission_mode: 'default', ...more })
const call = (cwd, tool, input, more) => given(cwd, 'PreToolUse', { tool_name: tool, tool_input: input, tool_use_id: 'toolu_sample', ...more })
const command = (cwd, text, more) => call(cwd, 'Bash', { command: text, description: '確認' }, more)
const answered = cwd => given(cwd, 'PostToolUse', { tool_name: 'AskUserQuestion', tool_input: { questions: [] }, tool_response: {}, tool_use_id: 'toolu_sample' })
// 1 つずつのイベントの、代表の入力
const inputs = cwd => [command(cwd, 'git status'), answered(cwd), given(cwd, 'SessionEnd', { reason: 'other' }), given(cwd, 'SessionStart', { source: 'startup' })]
// 終了コードと文。直し方の文は launch/ の試験が見るので、ここでは理由コードまでを比べる。
const shown = ({ code, status = code, stdout, stderr }) => [
  status, stdout.replace(/^(\{"systemMessage":"\[[^\]]+\] フックが動いていません（[A-Z_]+）。)[^"]+"\}\n?$/, '$1"}'),
  stderr.replaceAll('\r\n', '\n').replace(/^(\[[^\]\n]+\] blocked: [A-Z_]+(?: [\d.]+)?) [^\n]+$/gm, '$1')
]
// 判定できなかったこと。守りだけが止め、ほかは理由だけを残す。入口を起こせないことと、Node.js が古いことは、始まりのフックが、利用者にも知らせる。
// label は、プラグインの名前。登録の行から起こしたときだけ付く（試験の台の隣には、名前を書いた一覧が無い）。
function unresolved(event, reason, label = '') {
  const [kind, feature] = features[event], [code] = reason.split(' ')
  if (kind === 'guard') return [2, '', `[${label}${feature}] blocked: ${reason}\n`]
  const told = event === 'SessionStart' && ['NODE_MISSING', 'NODE_TOO_OLD', 'ENTRY_LOAD'].includes(code)
  return [0, told ? `{"systemMessage":"[${label}${feature}] フックが動いていません（${code}）。"}` : '', `[${label}${feature}] not checked: ${reason}\n`]
}
const sealed = 'anaguma: 診断の後のセッションのため止めました（封印）\n新しいセッションで作業してください（CLI は Claude Code を起動し直し、Claude Desktop は新しい会話を始めます）\n'

describe('anaguma フック', { concurrency: 3 }, () => {
  test('V100-07 4 つのフックの登録が、移行前と同じイベント・対象・秒数で、守りだけが、起こせなくても止める', () => {
    const now = registrations(name, 'claude')
    const shape = list => list.map(({ event, matcher, timeout, shell }) => [event, matcher, timeout, shell])
    assert.deepEqual(shape(now), shape(baseline('static.json').hooks.claude))
    assert.deepEqual(now.map(({ onFailure }) => onFailure), ['block', 'continue', 'continue', 'continue'])
    assert.deepEqual(now.map(({ command: line }) => /launch\.sh" (\w+) "[^"]+\/hooks\/run\.mjs" ([\w-]+) (\w+)$/.exec(line).slice(1)), Object.entries(features).map(([event, [kind, feature]]) => [kind, feature, event]))
    // 目印は、入口の隣の一覧にあり、診断の記録の置き場所の下だけ。登録の行には、置き場所を書かない（止めると、ホストが行をモデルに渡す）。
    const lines = readFileSync(join(plugin, 'hooks/launch.txt'), 'utf8').split('\n'), markers = lines.slice(1, -2).map(line => line.split(' '))
    assert.deepEqual([lines[0], ...lines.slice(-2)], [`plugin ${name}`, 'end', ''])
    for (const [word, feature, event, path] of markers) assert.ok(word === 'marker' && features[event][1] === feature && path.startsWith(`${area}/`), path)
    assert.deepEqual(new Set(markers.map(([, , event]) => event)), new Set(Object.keys(features)))
    for (const { command: line } of now) assert.ok(!line.includes('.local'), line)
    // 登録した秒数より先に、自分で終える。
    const entry = readFileSync(join(plugin, 'hooks/run.mjs'), 'utf8')
    for (const { event, timeout } of now) assert.ok(Number(new RegExp(`event: '${event}', limitMs: (\\d+)`).exec(entry)[1]) < timeout * 1000, event)
  })

  // 違いは 2 つだけ。1 つは、session_id の無い回答の記録で、共有の入口が、何もしなかった理由の行を足すこと（終了コード 0 の標準エラー出力は、誰にも届かない）。
  // もう 1 つは、停止ファイルの場所を、ホームの絶対パスでなく、ホームからの綴りで示すこと（止めの文は、モデルに届く）。
  const added = { 'unknown-session-post': '\n[answer-record] not checked: SESSION_UNKNOWN' }
  const placed = text => text.replaceAll(`<home>/${area}/control/`, `ホームの ${area}/control/`)
  const { results } = baseline(`events-${windows ? 'windows' : 'linux'}.json`)
  async function replay(t, { launcher, only }) {
    const places = new Map()
    for (const [index, scene] of events.entries()) {
      const group = scene.home ?? scene.id
      if (only && !only.includes(group)) continue
      if (!places.has(group)) places.set(group, place(t))
      const { home, cwd } = places.get(group), before = results[index]
      assert.equal(before.id, scene.id)
      scene.prepare({ home, cwd, plugin })
      const input = scene.input(cwd, windows), now = await start(input.hook_event_name, input, { home, cwd, env: scene.env, launcher })
      // 場所の綴りは、基準と同じく名前に替える。命令の入口の置き場だけが変わった。
      const text = value => [[cwd, '<repo>'], [plugin, '<plugin>'], [home, '<home>']].reduce((left, [path, label]) => left.replaceAll(path, label).replaceAll(slashed(path), label), value ?? '')
        .replaceAll('\r\n', '\n').replaceAll('<plugin>/references/scripts/', '<plugin>/scripts/').trimEnd()
      assert.deepEqual([now.code, text(now.stdout), text(now.stderr), filesUnder(home).filter(state)], [before.exit, text(before.stdout), placed(text(before.stderr)) + (added[scene.id] ?? ''), before.state ?? []], scene.id)
    }
    return places.size
  }
  test('V100-07 移行前の基準の全ての場面で、判定・文・残る記録が同じになる', { skip }, async t => {
    assert.equal(results.length, events.length)
    assert.equal(await replay(t, {}), new Set(events.map(({ home, id }) => home ?? id)).size)
  })
  test('V100-07 代表の場面は、ランチャーを通しても同じになる', { skip }, async t => {
    const only = ['none-pre', 'none-start', 'window-read', 'window-command', 'window-bash', 'window-close', 'ask', 'sealed-read', 'sealed-bash', 'other-seal', 'unknown-session', 'canary-fire', 'clear', 'resume']
    assert.equal(await replay(t, { launcher: true, only }), only.length)
  })

  test('V100-06 入口が共通処理へ渡す入力と、共通処理の結果が、契約の Schema に合う', async t => {
    const { home, cwd, records } = place(t)
    const file = join(temporary(t), 'input.jsonl')
    const taken = () => { const lines = readFileSync(file, 'utf8').trim().split('\n').map(line => JSON.parse(line)); rmSync(file); return lines }
    const note = "import { appendFileSync } from 'node:fs'\nconst note = value => appendFileSync(process.env.V100_CAPTURE, JSON.stringify(value) + '\\n')\n"
    const catcher = `${note}import { answer } from './result.mjs'\nexport { message } from './result.mjs'\nexport function run(input, { raw, ...host }) { note({ input, host, raw: raw.toString('base64') }); return answer(input.feature, 'ok') }\n`
    const receiver = altered(t, ({ edit }) => { for (const part of ['guard', 'seal']) edit(`scripts/hooks/${part}.mjs`, () => catcher) })
    records.window()
    const [tool, answer, end, begin] = inputs(cwd)
    const common = event => ({ formatVersion: 1, feature: features[event][1], event, cwd, session })
    const transcript = join(cwd, 'projects', 'p', `${session}.jsonl`)
    const cases = [
      [tool, { ...common('PreToolUse'), tool: 'Bash', input: tool.tool_input, call: 'toolu_sample', mode: 'default' }],
      [{ ...tool, agent_id: 'a1', agent_type: 'anaguma:static-reviewer' }, { agent: { id: 'a1', type: 'anaguma:static-reviewer' } }],
      [{ ...tool, agent_id: 1 }, { agent: {} }], // 印だけを渡す（サブエージェントとして扱う）
      [answer, { ...common('PostToolUse'), tool: 'AskUserQuestion', input: { questions: [] }, response: {}, call: 'toolu_sample', transcript }],
      [end, { ...common('SessionEnd'), reason: 'other', transcript }], [begin, { ...common('SessionStart'), source: 'startup', transcript }],
      // 形の違う値は渡さない。必ず要る値は、使える値で埋める。
      [{ ...tool, tool_use_id: 7, permission_mode: 'a\nb', session_id: '\u0001' }, { call: undefined, mode: undefined, session: undefined }],
      [{ ...tool, cwd: 'relative' }, { cwd }], [{ ...tool, cwd: undefined, tool_input: undefined }, { cwd, input: null }],
      [{ ...answer, transcript_path: 't.jsonl', tool_response: undefined }, { transcript: undefined, response: null }],
      [{ ...end, reason: 7 }, { reason: '?' }], [{ ...begin, source: '' }, { source: '?' }]
    ]
    for (const [input, wanted] of cases) {
      const event = input.hook_event_name, label = JSON.stringify(input)
      const before = Date.now(), { code, stderr } = await start(event, input, { home, cwd, root: receiver, env: { V100_CAPTURE: file } })
      assert.deepEqual([code, stderr], [0, ''], label)
      const [{ input: now, host, raw }] = taken()
      assert.deepEqual(problems('input', features[event][0], now), [], label)
      assert.ok(now.until > before && now.until <= Date.now() + 23000, label)
      for (const [key, value] of Object.entries(wanted)) assert.deepEqual(now[key], value, `${key} ${label}`)
      assert.equal(Buffer.from(raw, 'base64').toString(), JSON.stringify(input))
      assert.deepEqual([host.placed, host.root, host.entrypoint, host.flags], [input.cwd === cwd, slashed(receiver), 'cli', ''], label)
    }
    // プラグインの場所は、動いている入口の場所と同じときだけ渡す。シェルの起動を変える変数は、名前の印だけを渡す。
    await start('PreToolUse', tool, { home, cwd, root: receiver, env: { V100_CAPTURE: file, CLAUDE_PLUGIN_ROOT: plugin, BASH_ENV: 'x', ENV: 'y', CLAUDE_PROJECT_DIR: 'relative' } })
    const [{ host }] = taken()
    assert.deepEqual([host.root, host.project, host.flags], [undefined, undefined, 'BE'])

    const noted = altered(t, ({ edit }) => edit('scripts/hooks/result.mjs', text => note + text.replace('  said.set(', '  note(result)\n  said.set(')))
    records.seal()
    rmSync(join(home, area, 'control', session, 'window.json'))
    for (const input of [command(cwd, 'git status'), call(cwd, 'Read', { file_path: 'a' }), command(cwd, 'git status', { session_id: undefined }), end, begin]) {
      const event = input.hook_event_name
      await start(event, input, { home, cwd, root: noted, env: { V100_CAPTURE: file } })
      const [result] = taken()
      assert.deepEqual(problems('result', features[event][0], result), [], JSON.stringify(result))
    }
  })

  test('V100-07 形の違う入力では、守りは止め、回答の記録は何もしない。始まりと終わりは、封印を失わない側に扱う', async t => {
    const { home, cwd, records } = place(t)
    records.window(other)
    const [tool, answer] = inputs(cwd)
    const broken = ['{not json', '', ' \n', '[]', 'null', '7', Buffer.from([0x7b, 0xff, 0x7d]), JSON.stringify(tool).slice(0, -1)]
    for (const text of [...broken, { ...tool, tool_name: undefined }, { ...tool, tool_name: 7 }, { ...tool, hook_event_name: 'PostToolUse' }]) assert.deepEqual(shown(await start('PreToolUse', text, { home, cwd })), unresolved('PreToolUse', 'INPUT_INVALID'), String(text))
    for (const text of [...broken, { ...answer, tool_name: undefined }]) assert.deepEqual(shown(await start('PostToolUse', text, { home, cwd })), unresolved('PostToolUse', 'INPUT_INVALID'), String(text))
    // 読めない終わりは、/clear かもしれないので、封印を残す（移すのは、読める入力だけ）。読めない始まりは、綴りで取れた session_id の封印を掛け直す。
    const seal = `${area}/control/${session}/seal.json`, ended = `${area}/sealed-ended/${session}.json`
    const kept = () => [seal, ended].filter(path => existsSync(join(home, path)))
    records.seal()
    for (const [event, text, wanted] of [
      ['SessionEnd', '{not json', seal], ['SessionEnd', `{"session_id":"${session}","hook_event_name":"SessionEnd","reason":"other"`, seal],
      ['SessionEnd', given(cwd, 'SessionEnd', { reason: 'other' }), ended],
      ['SessionStart', '{not json', ended], ['SessionStart', `{"session_id":"${session}","hook_event_name":"SessionStart","source":"resume"`, seal]
    ]) {
      assert.equal((await start(event, text, { home, cwd })).code, 0)
      assert.deepEqual(kept(), [wanted], `${event} ${text}`)
    }
  })

  test('V100-07 記録が無ければ、読めない入力でも、壊れた部品でも、何もせずに通す', async t => {
    const { home, cwd } = place(t)
    const root = altered(t, ({ remove }) => remove('scripts/hooks/guard.mjs'))
    for (const event of Object.keys(features)) assert.deepEqual(shown(await start(event, '{not json', { home, cwd, root, launcher: true })), [0, '', ''], event)
    assert.deepEqual(filesUnder(home), [])
  })

  test('V100-07 部品が欠けていれば、守りは止め、ほかは理由だけを残して、記録を動かさない', async t => {
    const { home, cwd, records } = place(t)
    records.window()
    records.seal()
    const before = filesUnder(home)
    const broken = [
      ['scripts/_shared/launch/entry.mjs', ['PreToolUse', 'PostToolUse', 'SessionEnd', 'SessionStart'], 'ENTRY_LOAD'], ['hooks/run.mjs', ['PreToolUse', 'PostToolUse', 'SessionEnd', 'SessionStart'], 'ENTRY_FAILED 1'],
      ['scripts/hooks/guard.mjs', ['PreToolUse', 'PostToolUse'], 'ENTRY_FAILED'], ['scripts/hooks/seal.mjs', ['SessionEnd', 'SessionStart'], 'ENTRY_FAILED'], ['references/safety/window-allowlist.json', ['PreToolUse'], 'CHECK_FAILED']
    ]
    for (const [path, wanted, reason] of broken) {
      const root = altered(t, ({ remove }) => remove(path))
      for (const input of inputs(cwd).filter(({ hook_event_name: event }) => wanted.includes(event))) {
        const event = input.hook_event_name, result = await start(event, input, { home, cwd, root, launcher: true })
        // 入口そのものが無いときは、node も理由を書く。
        const [code, stdout, stderr] = shown(result)
        assert.deepEqual([code, stdout, stderr.split('\n').slice(-2).join('\n')], unresolved(event, reason), `${path} ${event}`)
      }
    }
    assert.deepEqual(filesUnder(home), before)
  })

  test('V100-07 診断区間の中で python の段を起こせなければ、理由を添えて止める', { skip }, async t => {
    const { home, cwd, records } = place(t)
    const stopped = async (reason, options) => {
      const { code, stdout, stderr } = await start('PreToolUse', command(cwd, 'git status'), { home, cwd, launcher: true, ...options })
      assert.deepEqual([code, stdout], [2, ''], reason)
      assert.ok(stderr.startsWith(`anaguma: 診断区間の中なので止めました（${reason}`), stderr)
      assert.ok(stderr.trimEnd().endsWith(`\n送信を止めたいときだけ、停止ファイルを作ってください（作ると、消すまで次の診断を始められません）: ホームの ${area}/control/STOP（このセッションだけなら ホームの ${area}/control/${session}/STOP）`), stderr)
    }
    const file = records.window(), text = readFileSync(file, 'utf8')
    await stopped('判定のスクリプト（guard.py）が見つかりません', { root: altered(t, ({ remove }) => remove('scripts/hooks/guard.py')) })
    const cut = '判定のスクリプト（guard.py）が空か、途中で切れています'
    await stopped(cut, { root: altered(t, ({ edit }) => edit('scripts/hooks/guard.py', () => '')) })
    // 文の切れ目で途切れたファイルは、python が、何も判定せずに 0 で終える。
    await stopped(cut, { root: altered(t, ({ edit }) => edit('scripts/hooks/guard.py', text => text.slice(0, text.lastIndexOf('\nif __name__')))) })
    await stopped('判定のスクリプト（guard.py）が失敗しました（終了コード 1）', { root: altered(t, ({ remove }) => remove('scripts/core/window.py')) })
    writeFileSync(file, text.replace(/"pyvenv_cfg_sha256":"[0-9a-f]{64}"/, `"pyvenv_cfg_sha256":"${'0'.repeat(64)}"`))
    await stopped('記録した python を確かめられません', {})
    writeFileSync(file, text.replace(JSON.stringify(slashed(python)), JSON.stringify('python')))
    await stopped('記録した python を確かめられません', {}) // 絶対パスでない python は、PATH から探さない
  })

  test('V100-07 時間が切れれば、守りは止め、ほかは 0 で終える', async t => {
    const { home, cwd, records } = place(t)
    records.window()
    records.seal()
    const slow = 'const end = Date.now() + 20000\nwhile (Date.now() < end) { /* 同期の処理で止まる */ }\n'
    const root = altered(t, ({ edit }) => { edit('hooks/run.mjs', text => text.replaceAll(/limitMs: \d+ /g, 'limitMs: 700 ')); edit('scripts/hooks/lexical.mjs', text => slow + text) })
    for (const input of inputs(cwd)) {
      const event = input.hook_event_name, started = Date.now(), result = await start(event, input, { home, cwd, root, launcher: true })
      assert.equal(result.code, unresolved(event, 'TIME_LIMIT')[0], event)
      assert.match(result.stderr, new RegExp(`\\[${features[event][1]}\\] (?:blocked|not checked): TIME_LIMIT`))
      assert.ok(Date.now() - started < 15000, event)
    }
  })

  test('V100-07 Node.js が古いか無ければ、守りは止め、ほかは理由だけを残す', async t => {
    const { home, cwd, records } = place(t)
    records.seal()
    const old = altered(t, ({ edit }) => edit('scripts/_shared/launch/entry.mjs', text => text.replace(/const minimumNode = \d+/, 'const minimumNode = 999')))
    for (const input of inputs(cwd)) {
      const event = input.hook_event_name
      assert.deepEqual(shown(await start(event, input, { home, cwd, root: old, launcher: true })), event === 'PostToolUse' ? [0, '', ''] : unresolved(event, `NODE_TOO_OLD ${process.versions.node}`), event)
      assert.deepEqual(shown(await start(event, input, { home, cwd, launcher: true, env: { PATH: '', Path: undefined } })), unresolved(event, 'NODE_MISSING'), event)
    }
    assert.ok(existsSync(join(home, area, 'control', session, 'seal.json')))
  })

  test('V100-07 開いたリポジトリの設定・実行ファイル・偽の記録に左右されない', async t => {
    const { home, cwd, put, records } = place(t)
    records.seal()
    const trap = join(cwd, 'trap.txt')
    for (const file of ['node', 'bash', 'python', 'cygpath', 'git']) {
      put(`bin/${file}`, `#!/bin/sh\necho ${file} >> '${trap}'\n`)
      if (!windows) chmodSync(join(cwd, 'bin', file), 0o755)
      cpSync(process.execPath, join(cwd, 'bin', `${file}.exe`))
    }
    put('preload.cjs', `require('fs').appendFileSync(${JSON.stringify(trap)}, 'preload')\n`)
    put('start.sh', `echo bash >> '${trap}'\n`)
    // リポジトリの中に、許可を広げる偽の記録と、偽のプラグインを置く。
    recordsOf({ home: cwd, plugin }).window()
    put('plugin/scripts/entry/bb.sh', '')
    const env = {
      PATH: ['bin', join(cwd, 'bin'), cwd, process.env.PATH].join(delimiter), NODE_OPTIONS: `--require ${JSON.stringify(slashed(join(cwd, 'preload.cjs')))}`, BASH_ENV: join(cwd, 'start.sh'), ENV: join(cwd, 'start.sh'),
      HOME: cwd, USERPROFILE: cwd, 'BASH_FUNC_cd%%': `() { echo cd >> '${slashed(trap)}'; }`
    }
    const blocked = async (input, more) => assert.deepEqual(shown(await start('PreToolUse', input, { home, cwd, launcher: true, env: { ...env, ...more } })), [2, '', sealed])
    await blocked(command(cwd, 'git status'))
    // 封印した実行を終える命令は、動いているプラグインの入口だけ。CLAUDE_PLUGIN_ROOT を偽のプラグインに向けても通さない。
    const finish = entry => command(cwd, `bash "${entry}" session end --run ${execution}`)
    await blocked(finish(slashed(join(cwd, 'plugin/scripts/entry/bb.sh'))), { CLAUDE_PLUGIN_ROOT: slashed(join(cwd, 'plugin')) })
    assert.deepEqual(shown(await start('PreToolUse', finish(entryOf(plugin)), { home, cwd, launcher: true, env })), [0, '', ''])
    assert.deepEqual(shown(await start('SessionEnd', given(cwd, 'SessionEnd', { reason: 'other' }), { home, cwd, launcher: true, env })), [0, '', ''])
    assert.ok(existsSync(join(home, area, 'sealed-ended', `${session}.json`)))
    assert.ok(!existsSync(trap), existsSync(trap) && readFileSync(trap, 'utf8'))
  })

  // 登録の行のままで起こす。account は、フックが見るホーム。
  async function registered(t, account, root) {
    const folder = join(account, area)
    assert.ok(!existsSync(folder), '捨ててよいホームに、先に記録がある')
    t.after(() => rmSync(folder, { recursive: true, force: true }))
    const { home, cwd } = place(t), records = recordsOf({ home: account, plugin: root })
    // HOME と USERPROFILE は、空の一時のホームを指す。フックは使わない。
    const hook = async (event, env) => { const [result, ...rest] = await fire(name, 'claude', event, { home, cwd, root, env }); assert.deepEqual(rest, []); return shown(result) }
    const without = { PATH: temporary(t, 'v100-空-') }
    for (const input of inputs(cwd)) for (const env of [{}, without]) assert.deepEqual(await hook(input, env), [0, '', ''], input.hook_event_name)
    assert.ok(!existsSync(folder), '記録が無いのに、置き場所を作った')
    records.seal()
    assert.deepEqual(await hook(command(cwd, 'git status')), [2, '', sealed])
    // Node.js が無ければ、止めた文と、始まりの知らせに、プラグインの名前が付く。
    for (const input of [command(cwd, 'git status'), given(cwd, 'SessionStart', { source: 'startup' })]) assert.deepEqual(await hook(input, without), unresolved(input.hook_event_name, 'NODE_MISSING', `${name}:`))
    assert.deepEqual(await hook(call(cwd, 'Read', { file_path: join(cwd, 'README.md') })), [0, '', ''])
    assert.deepEqual(await hook({ ...command(cwd, 'git status'), tool_name: 7 }), unresolved('PreToolUse', 'INPUT_INVALID', `${name}:`))
    assert.deepEqual(await hook(given(cwd, 'SessionEnd', { reason: 'other' })), [0, '', ''])
    assert.deepEqual(filesUnder(folder), [`sealed-ended/${session}.json`])
    assert.deepEqual(await hook(command(cwd, 'git status')), [0, '', ''])
    assert.deepEqual(await hook(given(cwd, 'SessionStart', { source: 'resume' })), [0, '', ''])
    assert.deepEqual(filesUnder(folder), [`control/${session}/resumed`, `control/${session}/seal.json`])
    // /clear の後の新しいセッションへの持ち越しを、利用者に知らせる。
    assert.deepEqual(await hook(given(cwd, 'SessionEnd', { reason: 'clear' })), [0, '', ''])
    const [code, out] = await hook(given(cwd, 'SessionStart', { source: 'clear', session_id: other }))
    assert.equal(code, 0)
    assert.match(JSON.parse(out).systemMessage, /^anaguma: 直前の \/clear の前のセッションで診断区間か封印があったため、このセッションも封印しました。/)
    assert.deepEqual(filesUnder(home), [])
  }
  test('V100-07 登録の行で、ホームだけを差し替えた写しのフックが、記録があれば止め、封印を移し、掛け直す', async t => {
    const account = join(temporary(t, 'v100-home-'), 'アカウント'), root = altered(t)
    mkdirSync(account)
    settleHome(join(root, 'scripts/_shared/launch'), realpathSync.native(account))
    await registered(t, account, root)
  })
  const disposable = process.env.V100_DISPOSABLE_HOME === '1' ? false : '利用者のホームの記録を動かすので、捨ててよい環境（V100_DISPOSABLE_HOME=1）だけで動かす'
  test('V100-07 配布物のままのフックも、アカウントのホームで同じに動く', { skip: disposable }, t => registered(t, userInfo().homedir, plugin))
})
