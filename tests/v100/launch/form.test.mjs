// V100-08(a)　起動の行、入出力、2 つのランチャーの一致、ファイルの形、所要時間。
// 期待の根拠: 設計書 6.4 節の「ランチャー」の 4 番目と 5 番目の要件、ADR-105 の「起こし方」、contracts.md の 4 章（TEXT_ASCII・TEXT_BOM・TEXT_NEWLINE）と 5 章。
import assert from 'node:assert/strict'
import { cpSync, mkdirSync, readdirSync, readFileSync, realpathSync, symlinkSync } from 'node:fs'
import { join } from 'node:path'
import { test } from 'node:test'
import { handler, launchLines, launchProblems } from '../../../sources/extension-toolkit/core/scripts/native/rules.mjs'
import { bash, cmd, each, elsewhere, ends, environment, everyWay, execute, forward, fresh, launch, nodeFolder, nowhere, pathOf, Plugin, powershell, repository, shortName, sideOf, subject, ways, windows } from './lib.mjs'

const echo = new Plugin()
const guard = new Plugin(ends.quit(2))
const kinds = ['advice', 'context', 'lifecycle', 'guard']

// --- 起動の行 ------------------------------------------------------------------------------------------------

test('V100-08(a) 起動の行は、インタープリターを絶対パスで書き、パスを二重引用符で囲み、目印を書かない', () => {
  for (const kind of kinds) {
    // 守りが止めると、ホストが登録の行を付けてモデルへ渡す。行に目印があると、記録の置き場所がモデルに届く。
    const feature = { kind, markers: { Stop: ['control/*/window.json'] } }
    const made = target => handler(target, 'some-id', feature, 'Stop', {})
    for (const line of [made('claude-code').command, made('codex').command, made('copilot').bash]) assert.match(line, new RegExp(`^/bin/bash -p "[^"]+/scripts/_shared/launch/launch\\.sh" ${kind} "[^"]+/run\\.mjs" some-id Stop$`))
    for (const line of [made('codex').commandWindows, made('copilot').powershell]) assert.match(line, new RegExp(`^C:\\\\Windows\\\\System32\\\\WindowsPowerShell\\\\v1\\.0\\\\powershell\\.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "[^"]+/scripts/_shared/launch/launch\\.ps1" ${kind} "[^"]+/run\\.mjs" some-id Stop$`))
    // 失敗したとき、助言は通し、守りは止める（6.4 節の 2 つの表）。
    for (const target of ['claude-code', 'codex']) assert.equal(made(target).onFailure, kind === 'guard' ? 'block' : 'continue')
  }
})

test('V100-08(a) 生成器の書く一覧は、名前・登録した機能とイベントの目印・終わりの行で、検査は違う形を見つける', () => {
  const features = {
    watch: { kind: 'guard', markers: { PreToolUse: ['control/*/window.json', 'x.json'], Stop: ['y.json'] } }, former: { kind: 'lifecycle', markerBase: 'legacy-claude', markers: { SessionEnd: ['z/*.json'] } },
    always: { kind: 'guard', markers: 'always' }, plain: { kind: 'advice' }
  }
  const registered = { watch: ['PreToolUse'], former: ['SessionEnd'], always: ['PreToolUse'], plain: ['Stop'] }
  // contracts.md の 5 章の「一覧」と「目印」。登録していないイベントの目印は書かない。
  const text = ['plugin demo', 'marker watch PreToolUse .agent/.local/plugins/demo/control/*/window.json', 'marker watch PreToolUse .agent/.local/plugins/demo/x.json', 'marker former SessionEnd .claude/.local/plugins/demo/z/*.json', 'end', ''].join('\n')
  assert.equal(launchLines('demo', features, registered), text)
  assert.equal(launchLines('demo', features, { plain: ['Stop'] }), 'plugin demo\nend\n')
  const known = new Set(Object.entries(registered).flatMap(([id, events]) => events.map(event => `${id} ${event}`)))
  assert.deepEqual(launchProblems(text, 'demo', known), [])
  assert.deepEqual(launchProblems('plugin demo\nend\n', 'demo', known), [])
  const wrong = [text.replace('plugin demo', 'plugin other'), text.replace('\nend\n', '\n'), text.replace('end\n', 'end'), text + 'marker x\n', text.slice(0, 80), '', text.replace('watch', 'unknown'), text.replace('PreToolUse', 'Stop'), text.replace('plugins/demo/x', 'plugins/other/x'), text.replace('x.json', '../x.json'), text.replace('x.json', 'x.json y'), text.replace('marker', 'markers'), text.replaceAll('\n', '\r\n')]
  for (const value of wrong) assert.notDeepEqual(launchProblems(value, 'demo', known), [], JSON.stringify(value))
})

test('V100-08(a) 登録の行を、そのホストのシェルで起こすと、種類と機能 ID が入口に渡る', async () => {
  // ホストは、行の中の変数を置き換えるか、環境変数で渡す。
  const registered = kind => {
    const made = target => handler(target, 'some-id', { kind }, 'Stop', {})
    return [
      ...(windows ? [] : [['Codex', made('codex').command, '${PLUGIN_ROOT}', echo.entries.windows, line => ['/bin/sh', ['-c', line]]]]),
      ['Claude Code', made('claude-code').command, '${CLAUDE_PLUGIN_ROOT}', echo.entries.unix, line => [windows ? 'C:\\Program Files\\Git\\bin\\bash.exe' : '/bin/sh', ['-c', line]]],
      ...(windows ? [
        ['Codex（cmd.exe）', made('codex').commandWindows, '${PLUGIN_ROOT}', echo.entries.windows, line => [cmd, ['/d', '/s', '/c', `"${line}"`], { windowsVerbatimArguments: true }]],
        ['Codex（PowerShell）', made('codex').commandWindows, '${PLUGIN_ROOT}', echo.entries.windows, line => [powershell, ['-NoProfile', '-Command', line]]]
      ] : [])
    ]
  }
  await each(kinds.flatMap(kind => registered(kind).map(item => [kind, ...item])), async ([kind, label, line, variable, , start]) => {
    const root = windows && label.startsWith('Claude') ? forward(echo.root) : echo.root
    const [file, args, more] = start(line.replaceAll(variable, () => root))
    const { status, stdout, stderr } = await execute(file, args, { input: '{"a":1}', env: environment({ V100_RECORD: `r${kind}` }), ...more })
    assert.deepEqual([status, stdout.toString(), stderr], [0, '{"a":1}', ''], `${label} ${kind}`)
  })
  // 変数を環境から読む形。
  for (const [file, variable, line] of [[windows ? bash : '/bin/sh', 'CLAUDE_PLUGIN_ROOT', handler('claude-code', 'some-id', { kind: 'advice' }, 'Stop', {}).command]]) {
    const { status, stdout } = await execute(file, ['-c', line], { input: 'x', env: environment({ [variable]: forward(echo.root), V100_RECORD: 'env' }) })
    assert.deepEqual([status, stdout.toString()], [0, 'x'])
  }
})

test('V100-08(a) 導入先の名前と綴りが違っても、入口を起こす', async t => {
  const start = async (label, root, { using = everyWay, env, place = root } = {}) => {
    await each(using, async way => {
      const entry = `${root}/${sideOf(way) === 'unix' ? 'hooks' : 'com.openai/hooks'}/run.mjs`
      const { status, ran, stderr } = await launch(guard, { way, kind: 'guard', args: ['guard', sideOf(way) === 'unix' && !label.startsWith('\\') ? forward(entry) : entry, 'feature', 'PreToolUse'], root, env })
      assert.ok(status !== 0 && ran.length === 1 && stderr === '', `${label} ${way}: ${status} ${stderr.slice(0, 200)}`)
      assert.equal(realpathSync.native(ran[0].cwd), realpathSync.native(join(place, 'scripts/_shared/launch')), `${label} ${way}`)
    })
  }
  for (const name of ["it's (x86) & co #1 @ [a] !", 'a^b=c;d,e', '100% 日本', 'ａ　ｂ']) {
    const root = join(fresh('導入先'), name)
    cpSync(guard.root, root, { recursive: true })
    await start(name, root)
  }
  const linked = join(fresh('外'), 'リンク')
  symlinkSync(guard.root, linked, windows ? 'junction' : 'dir')
  await start('リンク', linked)
  if (!windows) return
  await start('短い名前', shortName(guard.root))
  // Git Bash に渡る 3 つの綴り。パスの変換を止める変数があっても変わらない。
  const spelled = { '\\ の区切り': guard.root, '/ の区切り': forward(guard.root), '/c/': forward(guard.root).replace(/^([A-Za-z]):/, (_, letter) => '/' + letter.toLowerCase()) }
  const wrong = []
  for (const [label, root] of Object.entries(spelled)) {
    for (const env of [{}, { MSYS_NO_PATHCONV: '1' }, { MSYS2_ARG_CONV_EXCL: '*' }]) await start(label, root, { using: ['Git Bash'], env, place: guard.root }).catch(error => wrong.push(`${label} ${JSON.stringify(env)}: ${error.message.split('\n')[0].slice(0, 160)}`))
  }
  // UNC の導入先を使えるかどうかは、文面が定めていない。
  for (const way of ways) {
    const root = '\\\\localhost\\' + guard.root.replace(':', '$')
    const { status, reasons, ran } = await launch(guard, { way, kind: 'guard', args: ['guard', forward(join(root, 'hooks/run.mjs')), 'feature', 'PreToolUse'], root })
    t.diagnostic(`UNC の導入先 ${way}: 終了コード ${status}、入口 ${ran.length} 回 [${reasons}]`)
  }
  assert.deepEqual(wrong, [])
})

// --- 入出力 --------------------------------------------------------------------------------------------------

test('V100-08(a) 標準入力はそのまま入口に届き、標準出力はそのまま返る', async () => {
  const bytes = Buffer.from(Array.from({ length: 70_000 }, (_, i) => (i * 7 + (i >> 8)) & 0xff))
  const inputs = {
    '空': '', '末尾の改行なし': '{"a":1}', '末尾の改行あり': '{"a":1}\n', 'CRLF': '{\r\n"a":1}\r\n', '改行だけ': '\n\n', '日本語': '{"a":"日本語 表示 ソ能 😀"}', 'BOM': '\ufeff{"a":1}',
    'シェルの記号': '{"a":"$HOME `id` $(id) \\" \' % ! ^ & | < > * ?"}', '空白': '  \t x \t ', 'NUL を含むバイト列': bytes, '1 MiB': JSON.stringify({ a: 'あ\n"\\'.repeat(130_000) }), '5 MiB': Buffer.alloc(5 * 1024 * 1024, 'あいう\r\n')
  }
  for (const [label, text] of Object.entries(inputs)) {
    const input = Buffer.from(text)
    await each(everyWay, async way => {
      const { status, stdout, stderr, ran } = await launch(echo, { way, kind: 'context', input })
      assert.deepEqual([status, stderr, ran.length], [0, '', 1], `${label} ${way}`)
      assert.ok(Buffer.from(ran[0].input, 'base64').equals(input), `${label} ${way}: 入力 ${ran[0].input.length}`)
      assert.ok(stdout.equals(input), `${label} ${way}: 出力 ${stdout.length}、期待 ${input.length}、先頭 ${stdout.subarray(0, 8).toString('hex')}`)
    })
  }
})

test('V100-08(a) 入口が標準入力を読まずに終わっても、固まらない', async () => {
  const plugin = new Plugin(null, "process.stdout.write('読まない')\n")
  const input = Buffer.alloc(4 * 1024 * 1024, 0x20)
  await each(everyWay, async way => {
    const { status, stdout } = await launch(plugin, { way, input, limit: 15_000 })
    assert.deepEqual([status, stdout.toString()], [0, '読まない'], way)
  })
})

// --- 一致 ----------------------------------------------------------------------------------------------------

test('V100-08(a) launch.sh と launch.ps1 は、同じ引数と同じ状況で、同じ終了コードと同じ理由コードになる', { skip: !windows && 'Windows だけ。ほかに launch.ps1 を動かす環境は無い' }, async t => {
  const missing = new Plugin(null)
  const repo = repository()
  const at = plugin => forward(plugin.entries.unix)
  const owner = `v100-none-${process.pid}`, marker = `.agent/.local/plugins/${owner}/`
  const unusable = { '一覧が無い': null, '空の一覧': '', '終わりの行の無い一覧': `plugin ${owner}\nmarker feature PreToolUse ${marker}x\n`, 'ほかのプラグインの目印': `plugin v100\nmarker feature PreToolUse ${marker}x\nend\n`, '知らない行': 'plugin v100\nx\nend\n' }
  const situations = {
    '正常': [echo], '守りの 2': [guard], '3 で終わる': [new Plugin(ends.quit(3))], '例外': [new Plugin(ends.throws)], '入口が無い': [missing], '読み込めない入口': [new Plugin(null, 'export const = 1\n')],
    'node が無い': [echo, { env: { PATH: nowhere } }], 'node も入口も無い': [missing, { env: { PATH: nowhere } }], '相対の入口': [echo, { cwd: echo.root, entry: 'hooks/run.mjs' }],
    '入口がディレクトリ': [echo, { entry: forward(echo.root) }], '入口のパスに ..': [echo, { entry: forward(echo.root) + '/scripts/../hooks/run.mjs' }], '入口の大文字': [echo, { entry: at(echo).toUpperCase() }], '入口の \\': [echo, { entry: echo.entries.unix }],
    '入口の末尾の /': [echo, { entry: at(echo) + '/' }], '空の入口': [echo, { entry: '' }],
    '機能 ID なし': [echo, { args: way => [at(echo)] }], '空の機能 ID': [echo, { id: '' }], '書式の違う ID': [echo, { id: 'Bad_ID x' }],
    '無い目印': [guard, { owner, markers: [marker + 'x.json'] }], '* の目印': [guard, { owner, markers: [marker + '*/x.json', marker + 'a*b/*'] }], '書式の違う目印': [guard, { owner, markers: [marker + '../x'] }], '名前に * の目印': [guard, { owner: 'v*', markers: ['.agent/.local/plugins/v*/x'] }],
    '大文字で始まる名前の目印': [guard, { owner: 'V100', markers: ['.agent/.local/plugins/V100/x'] }], '記号の名前の目印': [guard, { owner: '-x', markers: ['.agent/.local/plugins/-x/x'] }], '目印と node が無い': [guard, { owner, markers: [marker + 'x'], env: { PATH: nowhere } }],
    '書式違反と node が無い': [guard, { owner, markers: [marker + '../x'], env: { PATH: nowhere } }], ...Object.fromEntries(Object.entries(unusable).flatMap(([label, list]) => [[label, [guard, { list }]], [`${label}（node なし）`, [guard, { list, env: { PATH: nowhere } }]]])),
    'イベントなし': [guard, { args: way => [at(guard), 'feature'] }], '始まりで node が無い': [echo, { event: 'SessionStart', env: { PATH: nowhere } }], '下位の作業ディレクトリ': [guard, { cwd: repo, env: { PATH: pathOf('.', repo, nodeFolder) } }],
    '作業ディレクトリがドライブのルート': [guard, { cwd: 'C:\\' }], '作業ディレクトリが node の場所': [guard, { cwd: nodeFolder }], '作業ディレクトリが node の場所の上': [guard, { cwd: join(nodeFolder, '..') }], 'プロジェクトがドライブのルート': [guard, { env: { CLAUDE_PROJECT_DIR: 'C:\\' } }]
  }
  // 絶対パスかどうかが、Git Bash と Windows で違う綴り。同じ引数とは言えないので、結果を記録するだけにする。
  const spelled = {
    'ドライブの無い入口': [echo, { entry: at(echo).slice(2) }], '/c/ の入口': [echo, { entry: at(echo).replace(/^([A-Za-z]):/, '/$1') }], 'UNC の入口': [echo, { entry: '//localhost/' + at(echo).replace(':', '$') }], '入口の末尾の空白': [echo, { entry: at(echo) + ' ' }]
  }
  // 理由コードの名前が決まりの上で違うもの（contracts.md の 5 章）。
  const same = codes => codes.map(code => code === 'LAUNCHER_FAILED' ? 'LAUNCHER_INVALID' : code).join()
  const wrong = []
  for (const [label, [plugin, { args, ...options } = {}]] of Object.entries({ ...situations, ...spelled })) {
    for (const kind of ['advice', 'guard']) {
      const [sh, ps1] = await each(ways, async way => {
        const { status, reasons, ran, said, stdout } = await launch(plugin, { way, kind, ...options, ...(args && { args: [kind, ...args(way)] }) })
        return `${status} [${same(reasons)}] 標識 ${said.map(([tag]) => tag)} 入口 ${ran.length} 回 ${stdout.length ? JSON.parse(stdout).systemMessage : ''}`
      })
      if (label in spelled) t.diagnostic(`${label} ${kind}: launch.sh は ${sh}、launch.ps1 は ${ps1}`)
      else if (sh !== ps1) wrong.push(`${label} ${kind}: launch.sh は ${sh}、launch.ps1 は ${ps1}`)
      if (/ルート|node の場所/.test(label) && kind === 'guard') t.diagnostic(`${label}: ${sh}`)
    }
  }
  assert.deepEqual(wrong, [])
})

// --- ファイルの形 --------------------------------------------------------------------------------------------

test('V100-08(a) launch.ps1 は ASCII だけで、どのファイルも BOM が無く、改行は LF', () => {
  const files = readdirSync(subject)
  assert.deepEqual(files.sort(), ['entry.mjs', 'launch.ps1', 'launch.sh', 'reasons.txt'])
  for (const file of files) {
    const data = readFileSync(join(subject, file))
    assert.ok(!data.includes(0x0d), `${file} の改行`)
    assert.notEqual(data.subarray(0, 3).toString('hex'), 'efbbbf', `${file} の BOM`)
    assert.equal(data.at(-1), 0x0a, `${file} の末尾`)
    assert.ok(Buffer.from(data.toString('utf8')).equals(data), `${file} は UTF-8`)
  }
  // Windows PowerShell 5.1 は、BOM の無いファイルを、端末のコードページで読む。
  assert.deepEqual([...readFileSync(join(subject, 'launch.ps1'))].filter(byte => byte > 0x7e || (byte < 0x20 && byte !== 0x0a && byte !== 0x09)), [])
  assert.ok(readFileSync(join(subject, 'launch.sh'), 'utf8').startsWith('#!/bin/bash\n'))
})

// --- 所要時間 ------------------------------------------------------------------------------------------------

test('V100-08(a) ランチャーの所要時間は、Windows で 3 秒以内、Linux で 1 秒以内', async t => {
  const limit = windows ? 3000 : 1000
  const quick = new Plugin(null, 'process.exit(0)\n')
  const many = fresh('たくさんの場所')
  const folders = Array.from({ length: 200 }, (_, i) => join(many, `階層 ${i % 10}`, `場所 ${i}`, 'bin'))
  for (const folder of folders) mkdirSync(folder, { recursive: true })
  const cases = {
    '入口がすぐ終わる': { kind: 'advice' },
    'PATH に 200 項目': { kind: 'advice', env: { PATH: pathOf(...folders, nodeFolder) } },
    // 守りが有効でないとき。全てのツール呼出しで動く。
    '目印が無い': { kind: 'guard', owner: `v100-none-${process.pid}`, markers: [1, 2, 3, 4].map(number => `.claude/.local/plugins/v100-none-${process.pid}/control/*/${number}.json`) },
    'node が無い': { kind: 'advice', env: { PATH: nowhere } }
  }
  for (const [label, options] of Object.entries(cases)) {
    for (const way of everyWay) {
      // 1 つずつ動かす。端末が混んでいるときのばらつきを除くため、5 回の中央の値で見る。
      const times = []
      for (let i = 0; i < 5; i++) times.push((await launch(quick, { way, cwd: elsewhere, ...options })).took)
      times.sort((a, b) => a - b)
      t.diagnostic(`${label} ${way}: ${times.join('・')} ms`)
      // 外側の PowerShell の時間は、ランチャーのものではないので、記録だけにする。
      if (way !== 'PowerShell') assert.ok(times[2] < limit, `${label} ${way}: ${times.join('・')} ms`)
    }
  }
})
