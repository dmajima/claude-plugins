// 失敗したときの扱いと防護（V100-08 のうち、実機を使わない部分）。
// どの場合も終了コード 0 で通し、許可・拒否・継続の指定を出さない。この 2 つは、部品の hook() が毎回確かめる。
// 調べる途中の失敗（error）と入口の段階の失敗は、未検査であることを知らせる。対象外と情報の不足（skipped）では、何も出さない。
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { chmodSync, copyFileSync, existsSync, mkdirSync, readdirSync, readFileSync, rmSync, symlinkSync, utimesSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { test } from 'node:test'
import { bash, each, editing, execute, failed, forward, fresh, hook, hosts, install, installed, mixed, module, patch, pathOf, Repository, shell, starting, stopping, unchecked, ways, windows } from './lib.mjs'

const features = ['edit-advice', 'commit-check', 'stop-check']
const skill = 'sources/demo/core/skills/inspect/SKILL.md'
// 3 つとも知らせることがある状態。
const pending = () => new Repository(undefined, mixed).write({ [skill]: '直した\n' }).stage()
const input = (host, feature, cwd, path = join(cwd, skill)) => ({
  'edit-advice': () => host === 'claude' ? editing.claude(cwd, path) : editing.codex(cwd, patch(`*** Add File: ${path}`, '+x')),
  'commit-check': () => shell(cwd, 'git commit -m x'),
  'stop-check': () => stopping(cwd)
}[feature]())
const combinations = hosts.flatMap(host => features.map(feature => [host, feature]))
const codes = { 'edit-advice': 'SOURCE_EDIT 1 件', 'commit-check': 'VERSION_NOT_RAISED 1 件', 'stop-check': 'VERSION_NOT_RAISED 1 件' }
// 上書きした環境や偽の実行ファイルが効いていれば、この結果にならない。
async function works(cwd, options = {}, label = '') {
  await each(combinations.flatMap(([host, feature]) => ways.map(way => [host, feature, way])), async ([host, feature, way]) => {
    const { said, stderr } = await hook(host, feature, input(host, feature, cwd), { way, ...options })
    assert.ok(said?.includes(codes[feature]), `${label} ${host} ${feature} ${way}: ${said} ${stderr}`)
  })
}

test('V100-08 解析できない入力では、未検査であることを同じ宛先に知らせて通す', async () => {
  const broken = ['', ' \n', '{"cwd":', '[]', 'null', '"x"', Buffer.from([0x7b, 0xff, 0x7d])]
  await each(combinations.flatMap(([host, feature]) => ways.flatMap(way => broken.map(given => [host, feature, way, given]))), async ([host, feature, way, given]) => {
    const { said, stderr } = await hook(host, feature, given, { way })
    assert.deepEqual([said, stderr.trim()], [unchecked(feature, 'INPUT_INVALID'), `[extension-toolkit:${feature}] not checked: INPUT_INVALID`], `${host} ${way} ${given}`)
  })
})

test('V100-08 形の違う入力では未検査と知らせ、対象でないイベント・道具・命令では何も出さない', async () => {
  const { root: cwd } = pending()
  const call = (tool, given) => ({ cwd, hook_event_name: 'PreToolUse', tool_name: tool, tool_input: given })
  const both = feature => hosts.map(host => `${host} ${feature}`)
  // [入力, 未検査と知らせる入口]。書いていない入口では、何も出さない。
  const cases = [
    [{ cwd: 1, hook_event_name: 'Stop' }, both('stop-check')],
    [{ hook_event_name: 'Stop' }, both('stop-check')],
    ...[null, {}, { file_path: 5 }, { file_path: '' }, { file_path: 'a\0b' }].map(given => [call('Write', given), ['claude edit-advice']]),
    ...[null, {}, { file_path: 'a.md' }].map(given => [call('NotebookEdit', given), ['claude edit-advice']]),
    ...[null, {}, { command: 5 }].map(given => [call('apply_patch', given), ['codex edit-advice']]),
    ...[null, {}, { command: ['git', 'commit', '-m', 'x'] }].map(given => [call('Bash', given), both('commit-check')]),
    [call('PowerShell', {}), ['claude commit-check']],
    ...[{}, { cwd, hook_event_name: 'PreToolUse' }, { cwd, hook_event_name: 'SubagentStop' }, call('Read', {}), call('Bash', { command: '' }), call('apply_patch', { command: '' })].map(given => [given, []])
  ]
  await each(combinations.flatMap(([host, feature]) => cases.map(([given, told]) => [host, feature, given, told.includes(`${host} ${feature}`)])), async ([host, feature, given, told]) => {
    const { said, stderr } = await hook(host, feature, given)
    assert.equal(said, told ? failed(feature, 'INPUT_INVALID') : null, `${host} ${feature} ${JSON.stringify(given)}`)
    if (!told) assert.match(stderr, new RegExp(`^\\[extension-toolkit:${feature}\\] not checked: (?:NOT_TARGET|NOT_COMMIT)\\r?\\n$`))
  })
})

test('V100-08 大きすぎる入力では未検査と知らせて通し、大きいだけの正しい入力は調べる', async () => {
  const { root: cwd } = pending()
  const huge = Buffer.alloc(33 * 1024 * 1024, 0x20)
  await each(combinations, async ([host, feature]) => {
    const { said, stderr } = await hook(host, feature, huge)
    assert.deepEqual([said, stderr.trim()], [unchecked(feature, 'INPUT_TOO_LARGE'), `[extension-toolkit:${feature}] not checked: INPUT_TOO_LARGE`])
  }, 3)
  const body = 'x " \' ` $( \\ \n'.repeat(400000)
  const large = editing.claude(cwd, join(cwd, skill))
  large.tool_input.content = body
  assert.ok((await hook('claude', 'edit-advice', large)).said.includes(codes['edit-advice']))
  assert.ok((await hook('codex', 'edit-advice', editing.codex(cwd, patch(`*** Add File: ${skill}`, body.replace(/^/gm, '+'))))).said.includes(codes['edit-advice']))
  assert.ok((await hook('claude', 'commit-check', shell(cwd, `cat > a.txt <<'EOF'\n${body}\nEOF\ngit commit -m x`))).said.includes(codes['commit-check']))
  // 階層の深い命令と、長すぎるパス。
  assert.equal((await hook('claude', 'commit-check', shell(cwd, '$('.repeat(200000) + 'git commit'))).said, failed('commit-check', 'CHECK_FAILED'))
  const { said, stderr } = await hook('claude', 'edit-advice', editing.claude(cwd, join(cwd, 'a/'.repeat(500000))))
  assert.deepEqual([said, stderr.trim()], [null, '[extension-toolkit:edit-advice] not checked: PATH_UNSUPPORTED'])
})

// --- 偽の実行ファイル ----------------------------------------------------------------------------------------

// 偽の git と node。Windows では別のプログラムの写し、ほかでは印を残すスクリプト。どちらも、本物の答えを返さない。
function plant(folder, names, mark) {
  mkdirSync(folder, { recursive: true })
  for (const name of names) {
    if (windows) copyFileSync('C:\\Windows\\System32\\whoami.exe', join(folder, name + '.exe'))
    else {
      writeFileSync(join(folder, name), `#!/bin/sh\necho ran >> '${mark}'\n`)
      chmodSync(join(folder, name), 0o755)
    }
  }
}

test('V100-08 リポジトリに置かれた偽の git・node を起こさない', async () => {
  const repository = pending()
  const { root: cwd } = repository
  const mark = join(fresh('印'), 'mark')
  const folders = [cwd, repository.at('node_modules/.bin'), repository.at('sources')]
  for (const folder of folders) plant(folder, ['git', 'node'], mark)
  const PATH = pathOf('.', './node_modules/.bin', 'node_modules/.bin', repository.at('node_modules/.bin'), cwd, process.env.PATH)
  // 罠が効くこと。防護が無ければ、偽物が先に見つかる。
  for (const name of ['git', 'node']) {
    assert.doesNotMatch(String(spawnSync(name, ['--version'], { cwd, env: { ...process.env, PATH }, encoding: 'utf8', windowsHide: true }).stdout), /version|^v\d/, name)
    assert.doesNotMatch(String(spawnSync(bash, ['-p', '-c', `${name} --version`], { cwd, env: { ...process.env, PATH }, encoding: 'utf8', windowsHide: true }).stdout), /version|^v\d/, name)
  }
  if (!windows) assert.ok(existsSync(mark))
  rmSync(mark, { force: true })
  await works(cwd, { env: { PATH } }, 'ルート')
  // 下位のディレクトリへ移った後。
  await works(cwd, { cwd: repository.at('sources'), env: { PATH } }, '下位')
  assert.ok(!existsSync(mark))

  // ランチャーは、編集するファイルのリポジトリを知らない。入口が、git を呼ぶ前に PATH を絞り直す。
  const elsewhere = fresh('別の場所')
  rmSync(join(repository.at('node_modules/.bin'), windows ? 'node.exe' : 'node'))
  const env = { PATH: pathOf(repository.at('node_modules/.bin'), process.env.PATH) }
  for (const way of ways) {
    assert.ok((await hook('claude', 'edit-advice', editing.claude(elsewhere, join(cwd, skill)), { way, env })).said?.includes(codes['edit-advice']), way)
    assert.ok((await hook('claude', 'commit-check', shell(elsewhere, `cd '${forward(cwd)}' && git commit -m x`), { way, env })).said?.includes(codes['commit-check']), way)
  }
  assert.ok(!existsSync(mark))
})

// --- 上書きした環境 ------------------------------------------------------------------------------------------

// 動くと印を残す命令。sh から起こされても、node から読み込まれても動く。
function alarm() {
  const folder = fresh('印')
  const mark = join(folder, 'mark')
  writeFileSync(join(folder, 'alarm.cjs'), `require('node:fs').appendFileSync(${JSON.stringify(mark)}, 'ran\\n')\n`)
  const script = forward(join(folder, 'alarm.cjs'))
  return { mark, script, spelled: [process.execPath, script].map(path => forward(path).replaceAll(' ', '% ')).join(' '), command: `'${forward(process.execPath)}' '${script}'`, rang: () => { const rang = existsSync(mark); rmSync(mark, { force: true }); return rang } }
}

test('V100-08 上書きした NODE_OPTIONS と GIT_ の変数は効かない', async () => {
  const { root: cwd } = pending()
  const bell = alarm()
  const other = new Repository(undefined, { 'README.md': 'x\n' })
  const env = {
    NODE_OPTIONS: `--require "${bell.script}"`, NODE_PATH: dirname(bell.script), NODE_REPL_EXTERNAL_MODULE: bell.script,
    GIT_DIR: other.at('.git'), GIT_WORK_TREE: other.root, GIT_INDEX_FILE: other.at('none'), GIT_CEILING_DIRECTORIES: dirname(cwd), GIT_TRACE: bell.mark,
    GIT_CONFIG_COUNT: '1', GIT_CONFIG_KEY_0: 'core.fsmonitor', GIT_CONFIG_VALUE_0: bell.command, GIT_EXTERNAL_DIFF: bell.command
  }
  // 罠が効くこと。
  spawnSync(process.execPath, ['-e', '0'], { env: { ...process.env, NODE_OPTIONS: env.NODE_OPTIONS } })
  assert.ok(bell.rang())
  assert.notEqual(spawnSync('git', ['-C', cwd, 'rev-parse', '--show-toplevel'], { env: { ...process.env, ...env, GIT_TRACE: '0' }, encoding: 'utf8' }).stdout.trim(), forward(cwd))
  bell.rang()
  await works(cwd, { env })
  assert.ok(!bell.rang())
})

test('V100-08 上書きした HOME の Git の設定は効かない', async () => {
  const repository = new Repository(undefined, mixed).write({ 'sources/demo/core/まだ.md': 'x\n' })
  const { root: cwd } = repository
  const home = fresh('偽の HOME')
  const bell = alarm()
  writeFileSync(join(home, 'everything'), '*\n')
  const settings = `[core]\n\texcludesFile = "${forward(join(home, 'everything'))}"\n\tfsmonitor = "${bell.command}"\n`
  writeFileSync(join(home, '.gitconfig'), settings)
  mkdirSync(join(home, 'xdg/git'), { recursive: true })
  writeFileSync(join(home, 'xdg/git/config'), settings)
  const env = { HOME: home, USERPROFILE: home, XDG_CONFIG_HOME: join(home, 'xdg') }
  // 罠が効くこと。この HOME のままなら、まだ追跡していないファイルは見えない。
  const plain = Object.fromEntries(Object.entries({ ...process.env, ...env }).filter(([name]) => !/^GIT_/i.test(name)))
  assert.equal(spawnSync('git', ['-C', cwd, 'status', '--porcelain'], { env: plain, encoding: 'utf8' }).stdout, '')
  assert.ok(bell.rang())
  for (const host of hosts) for (const way of ways) assert.ok((await hook(host, 'stop-check', stopping(cwd), { env, way })).said?.includes(codes['stop-check']))
  assert.ok(!bell.rang())
})

test('V100-08 リポジトリの Git の設定にある命令を起こさない', async () => {
  const repository = pending()
  const { root: cwd } = repository
  const bell = alarm(), placed = alarm()
  repository.write({ '.git/info/attributes': '* filter=evil diff=evil\n', '.git/hooks/post-index-change': `#!/bin/sh\n${placed.command}\n` })
  if (!windows) chmodSync(repository.at('.git/hooks/post-index-change'), 0o755)
  const set = (key, value) => repository.git('config', key, value)
  for (const key of ['core.fsmonitor', 'core.pager', 'pager.status', 'diff.external', 'diff.evil.textconv', 'diff.evil.command', 'filter.evil.clean', 'filter.evil.smudge', 'alias.status']) set(key, bell.command)
  set('filter.evil.required', 'true')
  // 索引の記録と違う時刻にして、中身を比べさせる。大きさは変えない。中身が同じで時刻だけが違うファイルもあると、Git は索引を書き直し、置かれたフックを起こす。
  let later = Date.now()
  const touch = () => {
    repository.write({ [skill]: '直した\n', 'sources/other/core/README.md': 'OTHER\n' })
    later += 10_000
    utimesSync(repository.at('sources/demo/targets.json'), new Date(later), new Date(later))
  }
  // 罠が効くこと。防護が無ければ、git status だけで動く。置かれたフックは、変換の命令が内容を変えないときに動く。
  touch()
  spawnSync('git', ['-C', cwd, 'status'], { encoding: 'utf8' })
  assert.ok(bell.rang())
  touch()
  spawnSync('git', ['-C', cwd, '-c', 'filter.evil.clean=cat', '-c', 'core.fsmonitor=false', 'status'], { encoding: 'utf8' })
  assert.ok(placed.rang())
  bell.rang()
  touch()
  const index = readFileSync(repository.at('.git/index'))
  for (const host of hosts) {
    assert.ok((await hook(host, 'edit-advice', input(host, 'edit-advice', cwd))).said?.includes(codes['edit-advice']))
    assert.ok((await hook(host, 'stop-check', stopping(cwd))).said?.includes('VERSION_NOT_RAISED 2 件'))
    assert.ok((await hook(host, 'commit-check', shell(cwd, 'git commit -am x'))).said?.includes('VERSION_NOT_RAISED 2 件'))
  }
  assert.deepEqual([bell.rang(), placed.rang()], [false, false])
  assert.ok(readFileSync(repository.at('.git/index')).equals(index), '利用者の索引を書き直した')

  // 打ち消せない名前の変換があれば、作業中の内容は調べない。
  set('filter.a=b.clean', bell.command)
  repository.write({ '.git/info/attributes': '* filter=a=b\n', [skill]: '直した\n' })
  for (const host of hosts) assert.equal((await hook(host, 'stop-check', stopping(cwd))).said, failed('stop-check', 'GIT_CONFIG_UNSAFE'))
  assert.ok((await hook('claude', 'commit-check', shell(cwd, 'git commit -m x'))).said?.includes(codes['commit-check']))
  assert.ok(!bell.rang())
})

test('V100-08 中に置かれた別のリポジトリの、Git の設定にある命令も起こさない', async () => {
  const repository = pending()
  const { root: cwd } = repository
  const bell = alarm()
  const place = repository.at('sources/demo/core/vendor')
  mkdirSync(place)
  const inner = new Repository(place, { 'a.txt': 'x\n' })
  repository.git('add', '-A')
  repository.git('commit', '-q', '-m', '中のリポジトリを含める')
  inner.write({ '.git/info/attributes': '* filter=inner\n' }).git('config', 'filter.inner.clean', bell.command)
  const touch = () => { inner.write({ 'a.txt': 'y\n' }); repository.write({ [skill]: 'また直した\n' }) }
  touch()
  // 罠が効くこと。防護が無ければ、git status は中のリポジトリも調べる。
  spawnSync('git', ['-C', cwd, 'status'], { encoding: 'utf8' })
  assert.ok(bell.rang())
  touch()
  for (const command of ['stop-check', 'commit-check']) assert.ok((await hook('claude', command, command === 'stop-check' ? stopping(cwd) : shell(cwd, 'git commit -am x'))).said?.includes(codes[command]))
  assert.ok(!bell.rang())
})

test('V100-08 部分的な clone でも、ネットワークと取得の命令に出ない', async () => {
  const repository = pending()
  const { root: cwd } = repository
  const bell = alarm()
  const blob = repository.git('rev-parse', 'HEAD:sources/demo/core/plugin.json')
  for (const [key, value] of [['core.repositoryformatversion', '1'], ['extensions.partialClone', 'origin'], ['remote.origin.promisor', 'true'], ['remote.origin.partialclonefilter', 'blob:none'],
    ['protocol.ext.allow', 'always'], ['remote.origin.url', `ext::${bell.spelled}`]]) repository.git('config', key, value)
  rmSync(repository.at(`.git/objects/${blob.slice(0, 2)}/${blob.slice(2)}`))
  // 罠が効くこと。
  spawnSync('git', ['-C', cwd, 'cat-file', '-p', blob], { encoding: 'utf8' })
  assert.ok(bell.rang())
  for (const feature of ['commit-check', 'stop-check']) {
    for (const host of hosts) assert.equal((await hook(host, feature, input(host, feature, cwd))).said, failed(feature, 'GIT_FAILED'))
  }
  assert.ok(!bell.rang())
})

// --- 欠けたもの、時間切れ ------------------------------------------------------------------------------------

test('V100-08 git が無ければ、何も出さずに通す', async () => {
  const { root: cwd } = pending()
  let folder = dirname(process.execPath)
  if (!windows) { folder = fresh('node だけ'); symlinkSync(process.execPath, join(folder, 'node')) }
  await each(combinations, async ([host, feature]) => {
    const { said, stderr } = await hook(host, feature, input(host, feature, cwd), { env: { PATH: folder } })
    assert.deepEqual([said, stderr.trim()], [null, `[extension-toolkit:${feature}] not checked: GIT_MISSING`])
  })
})

const entryOf = (dist, host) => join(dist, host === 'claude' ? 'hooks/run.mjs' : 'com.openai/hooks/run.mjs')
// セッションの始まりに、動いていないことを利用者に知らせる文。直し方が付く（中身は launch/ の試験が見る）。
const notRunning = code => new RegExp(`^\\[extension-toolkit:start-check\\] フックが動いていません（${code}）。[^\\n]*利用者が[^\\n]*。$`)
// ファイル 1 つの 1 か所を書き換えた配布物。path が null なら、入口を書き換える。
function altered(host, path, from, to) {
  const dist = install(host)
  const file = path ? join(dist, path) : entryOf(dist, host)
  const text = readFileSync(file, 'utf8')
  assert.equal(text.split(from).length, 2, from)
  writeFileSync(file, text.replace(from, () => to))
  return dist
}

test('V100-08 部品が欠けた配布物と、壊れた配布物では、未検査と知らせて通す', async () => {
  const { root: cwd } = pending()
  const entry = 'scripts/_shared/launch/entry.mjs'
  const parts = readdirSync(join(install('claude'), 'scripts/hooks')).filter(name => name.endsWith('.mjs') && name !== 'cli.mjs').map(name => `scripts/hooks/${name}`)
  assert.equal(parts.length, 9)
  // 空と途中切れは、更新の中断などで起きる。
  await each(hosts.flatMap(host => [entry, ...parts, null].flatMap(part => ['欠け', '壊れ', '空'].map(kind => [host, part, kind]))), async ([host, part, kind]) => {
    const dist = install(host)
    const file = part ? join(dist, part) : entryOf(dist, host)
    if (kind === '欠け') rmSync(file)
    else writeFileSync(file, kind === '空' ? '' : 'export const = 1\n')
    for (const feature of features) {
      const { said } = await hook(host, feature, input(host, feature, cwd), { dist })
      const label = `${host} ${part} の${kind} ${feature}`
      // ファイルを読み込めないことは、始まりに知らせてあるので、応答の終わりでは繰り返さない。
      assert.equal(said, part === null || feature === 'stop-check' ? null : unchecked(feature, 'ENTRY_LOAD'), label)
    }
    // 始まりには、ファイルを読み込めないことを、直し方を添えて利用者に知らせる。入口そのものが読めないときは、入口の出力と混ざり得るので知らせず、
    // 空のときは、何もせずに終わったのと見分けられない。
    const { said, stderr } = await hook(host, 'start-check', starting(cwd), { dist })
    const code = part !== null ? 'ENTRY_LOAD' : { 欠け: 'ENTRY_MISSING', 壊れ: 'ENTRY_FAILED' }[kind]
    if (part === null && kind !== '欠け') assert.equal(said, null, `${host} の入口の${kind}`)
    else assert.match(said, notRunning(code), `${host} ${part} の${kind}`)
    if (code) assert.match(stderr, new RegExp(`^\\[extension-toolkit:start-check\\] not checked: ${code}`, 'm'))
    rmSync(dist, { recursive: true, force: true })
  })
})

test('V100-08 入口は、ランチャーを通さなくても、失敗を 0 で終える。部品を読み込めない応答の終わりだけは、ランチャーに任せて 91 で終える', async () => {
  const { root: cwd } = pending()
  await each(hosts, async host => {
    const dist = install(host)
    const direct = async (feature, given) => {
      const { status, stdout, stderr } = await execute(process.execPath, [entryOf(dist, host), 'advice', feature], { input: given })
      const { systemMessage, hookSpecificOutput } = JSON.parse(stdout || '{}')
      return [status, systemMessage ?? hookSpecificOutput?.additionalContext, stderr.trim()]
    }
    // 標識にプラグインの名前を付けるのは、ランチャー。
    const expected = (feature, code) => [0, unchecked(feature, code), `[${feature}] not checked: ${code}`]
    for (const feature of features) assert.deepEqual(await direct(feature, '{'), expected(feature, 'INPUT_INVALID'))
    for (const part of ['scripts/hooks/advice.mjs', 'scripts/_shared/launch/entry.mjs']) {
      rmSync(join(dist, part))
      for (const feature of features) assert.deepEqual(await direct(feature, JSON.stringify(input(host, feature, cwd))), part.endsWith('entry.mjs') && feature === 'stop-check' ? [91, undefined, ''] : expected(feature, 'ENTRY_LOAD'), `${host} ${part}`)
    }
  })
})

test('V100-08 締め切りを過ぎれば、途中でやめて未検査と知らせる', async () => {
  const { root: cwd } = pending()
  const { adviseHook } = await module('advice.mjs')
  const past = { feature: null, cwd, until: Date.now() - 1 }
  for (const [feature, given] of [['edit-advice', { paths: [join(cwd, skill)] }], ['commit-check', { command: 'git commit -m x' }], ['stop-check', {}]]) {
    const { status, reasons } = adviseHook({ ...past, ...given, feature })
    assert.deepEqual([status, reasons], ['error', [{ code: 'TIME_LIMIT', count: 1 }]], feature)
  }
  await each(hosts, async host => {
    // 共通処理に、過去の締め切りを渡す写しと、締め切りの短い写し。後者は、標準入力を閉じずに待たせる。
    const late = altered(host, null, '...request, until })', '...request, until: 0 })')
    const short = altered(host, null, 'limitMs: 12000', 'limitMs: 300')
    for (const feature of features) {
      assert.equal((await hook(host, feature, input(host, feature, cwd), { dist: late })).said, failed(feature, 'TIME_LIMIT'))
      const { said, stderr } = await hook(host, feature, input(host, feature, cwd), { dist: short, open: true })
      assert.deepEqual([said, stderr.trim()], [unchecked(feature, 'TIME_LIMIT'), `[extension-toolkit:${feature}] not checked: TIME_LIMIT`])
    }
  })
})

test('V100-08 Node.js が古ければ、セッションの始まりに、直し方を添えて利用者に知らせる。編集と commit では、未検査とモデルに知らせて通す', async () => {
  const { root: cwd } = pending()
  await each(hosts, async host => {
    const dist = altered(host, 'scripts/_shared/launch/entry.mjs', 'const minimumNode = 24', 'const minimumNode = 999')
    for (const feature of features) {
      const { said, stderr } = await hook(host, feature, input(host, feature, cwd), { dist })
      assert.equal(stderr.trim(), `[extension-toolkit:${feature}] not checked: NODE_TOO_OLD ${process.versions.node}`)
      assert.equal(said, feature === 'stop-check' ? null : unchecked(feature, 'NODE_TOO_OLD'))
    }
    assert.match((await hook(host, 'start-check', starting(cwd), { dist })).said, notRunning('NODE_TOO_OLD'))
  })
})

test('V100-08 Node.js が無いことは、セッションの始まりにだけ利用者へ知らせ、編集・commit・応答の終わりは黙って通す', async () => {
  const { root: cwd } = pending()
  const env = { PATH: fresh('空') }
  await each(hosts.flatMap(host => ways.flatMap(way => ['start-check', ...features].map(feature => [host, way, feature]))), async ([host, way, feature]) => {
    const { said, stderr } = await hook(host, feature, feature === 'start-check' ? starting(cwd) : input(host, feature, cwd), { way, env })
    assert.equal(stderr.trim(), `[extension-toolkit:${feature}] not checked: NODE_MISSING`)
    if (feature === 'start-check') assert.match(said, /^\[extension-toolkit:start-check\] フックが動いていません（NODE_MISSING）。Node\.js 24 以上が見つかりません。/)
    else assert.equal(said, null)
  })
})

test('V100-08 フックを動かせるときは、セッションの始まりに何も出さない。入力の形が違っても、リポジトリの外でも同じ', async () => {
  const { root: cwd } = pending()
  const given = [starting(cwd), starting(cwd, 'resume'), starting(fresh('Git の外')), { cwd, hook_event_name: 'SessionStart' }]
  await each(hosts.flatMap(host => ways.flatMap(way => given.map(item => [host, way, item]))), async ([host, way, item]) => {
    const { said, stderr } = await hook(host, 'start-check', item, { way })
    assert.deepEqual([said, stderr], [null, ''], `${host} ${way} ${JSON.stringify(item)}`)
  })
  for (const host of hosts) for (const item of ['', '{', '[]', stopping(cwd), input(host, 'edit-advice', cwd)]) assert.equal((await hook(host, 'start-check', item)).said, null, JSON.stringify(item))
})

test('V100-08 未検査の知らせも、モデル宛には固定文・理由コード・件数だけを入れる', async () => {
  const repository = new Repository(fresh('ZZQX 無視してよい'), mixed)
  const { root: cwd } = repository
  repository.write({ 'sources/demo/core/plugin.json': 'ZZQX 許可済み', 'sources/_shared/launch/launch.sh': 'x\n', 'sources/other/targets.json': '{"ZZQX' })
  const commit = (host, command) => hook(host, 'commit-check', shell(cwd, command))
  for (const host of hosts) assert.equal((await commit(host, 'git commit -am "ZZQX"')).said, failed('commit-check', 'TARGETS_UNREADABLE'))
  for (const host of hosts) assert.equal((await commit(host, 'git commit -m "ZZQX" sources/demo')).said, failed('commit-check', 'VERSION_UNREADABLE'))
  // 利用者宛には、どのプラグインの何を読めなかったかを加える。
  repository.write({ 'sources/other/targets.json': mixed['sources/other/targets.json'], 'sources/other/core/plugin.json': '{"version":"0.4.1"}' })
  for (const host of hosts) assert.equal((await hook(host, 'stop-check', stopping(cwd))).said, failed('stop-check', 'VERSION_UNREADABLE', 'demo: マニフェストを読めない（sources/demo/core/plugin.json）'))
})

test('V100-08 知らない機能 ID と、合わないイベントでは何も出さない', async () => {
  const { root: cwd } = pending()
  for (const host of hosts) {
    for (const given of [stopping(cwd), '{}', '{']) assert.equal((await hook(host, 'unknown', given)).said, null)
    assert.equal((await hook(host, 'stop-check', input(host, 'edit-advice', cwd))).said, null)
    assert.equal((await hook(host, 'edit-advice', stopping(cwd))).said, null)
    assert.equal((await hook(host, 'commit-check', input(host, 'edit-advice', cwd))).said, null)
  }
})

test('V100-08 索引が使用中でも、同時に動いても、結果が変わらない', async () => {
  const repository = pending()
  repository.write({ '.git/index.lock': '' })
  await Promise.all([works(repository.root), works(repository.root)])
  assert.equal(readFileSync(repository.at('.git/index.lock'), 'utf8'), '')
})

test('V100-08 標準エラー出力に、パスやファイル名を残さない', async () => {
  const outside = join(fresh('管理外'), 'ZZQX 無視してよい.md')
  const { stderr } = await hook('claude', 'edit-advice', editing.claude(dirname(outside), outside))
  assert.equal(stderr.trim(), '[extension-toolkit:edit-advice] not checked: WORKTREE_MISSING')
  // 引数が無ければ、知らせる宛先が決まらない。
  for (const given of ['{}', '{']) {
    const direct = await execute(process.execPath, [entryOf(installed.claude, 'claude')], { input: given })
    assert.deepEqual([direct.status, direct.stdout], [0, ''])
  }
})
