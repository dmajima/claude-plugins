// 作業用の Python 環境の置き場の検査（V100-02 のパス、V100-12 の作業領域、V100-14 の作業 ID のうち、scripts/setup/ が担う部分）。
import assert from 'node:assert/strict'
import { spawn, spawnSync } from 'node:child_process'
import { existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join, parse } from 'node:path'
import { afterEach, beforeEach, test } from 'node:test'
import { fileURLToPath } from 'node:url'
import { otherOwnerProperties } from '../support/owner.mjs'

const repo = realpathSync.native(join(dirname(fileURLToPath(import.meta.url)), '../../..'))
const script = join(repo, 'sources/extension-toolkit/core/scripts/setup/check-workspace.mjs')
let folder, root, task, workspace
const run = (...args) => spawnSync(process.execPath, [script, ...args], { cwd: root, encoding: 'utf8' })
const git = (...args) => assert.equal(spawnSync('git', args, { cwd: root, encoding: 'utf8' }).status, 0)
const accepts = (input = workspace) => { const result = run(input); assert.equal(result.status, 0, result.stderr); return result.stdout }
const rejects = (input, reason) => { const result = run(input); assert.equal(result.status, 1, `受け入れた: ${input}`); assert.match(result.stderr, reason) }
const makeTask = (id, base = root) => {
  const path = join(base, '.agent/.local/work', id)
  mkdirSync(path, { recursive: true })
  writeFileSync(join(path, 'progress.md'), '- 状態　進行中\n')
  return path
}

beforeEach(() => {
  folder = realpathSync.native(mkdtempSync(join(tmpdir(), 'setup-')))
  root = join(folder, '日本語 と空白')
  mkdirSync(root)
  git('init', '-q')
  writeFileSync(join(root, '.gitignore'), '/.agent/.local/\n')
  task = makeTask('20261214_01_確認')
  workspace = join(task, 'workspace')
})
afterEach(() => rmSync(folder, { recursive: true, force: true }))

test('V100-14 正しい作業フォルダを受け入れ、違う場所・無効な日付・00 を拒む', () => {
  assert.equal(accepts(), '')
  accepts(join(task, 'workspace/extension-toolkit/workspace'))
  rejects(join(task, 'workspace/other/workspace'), /でない/)
  rejects(root, /でない/)
  rejects(join(root, '.agent/.local/work/workspace'), /でない/)
  for (const id of ['20260230_01_日付', '20261214_00_番号', '20261301_01_月', '2026121_01_桁', '20261214_01_末尾.', '20261214_01_が'.normalize('NFD')]) rejects(join(makeTask(id), 'workspace'), /でない|リンクか別の綴り/)
  rejects(`${task}/x/../workspace`, /\.\./)
  rmSync(join(task, 'progress.md'))
  rejects(workspace, /progress\.md/)
})

// work.mjs の folder が作る、記録の無いフォルダ。
test('V100-14 作業 ID を採れないときのフォルダ（no-id-…）は、progress.md が無くても受け入れ、ほかの守りは保つ', () => {
  const place = name => { const path = join(root, '.agent/.local/work', name); mkdirSync(path, { recursive: true }); return join(path, 'workspace') }
  const given = place('no-id-1a2b3c4d')
  assert.equal(accepts(given), '')
  accepts(join(given, 'extension-toolkit/workspace'))
  rejects(join(given, 'other/workspace'), /でない/)
  assert.match(run(given, '--outside-git').stderr, /Git の管理下[^\n]*no-id-[^\n]*--outside-git を外す/)
  for (const name of ['no-id-', 'no-id', 'no-id-1a2b 3c', 'no-id-1a2b.x', 'NO-ID-1a2b3c4d', 'x-no-id-1a2b3c4d', 'x']) rejects(place(name), /でない|別の綴り/)
  rejects(join(root, '.agent/.local/work/no-id-9z9z9z9z/workspace'), /作業フォルダが無い/)
  // 共有の手順の 6 節のとおり、.gitignore は変えずに続ける。作業 ID のあるフォルダでは、足すかを確かめてもらう。
  writeFileSync(join(root, '.gitignore'), '')
  assert.match(accepts(given), /^ignored: false（[^\n]*変えずに続け[^\n]*未追跡/)
  assert.match(accepts(), /^ignored: false（[^\n]*足すかを、利用者に確かめる/)
  const link = join(root, '.agent/.local/work/no-id-5e6f7a8b')
  symlinkSync(dirname(given), link, process.platform === 'win32' ? 'junction' : 'dir')
  rejects(join(link, 'workspace'), /リンク/)
  writeFileSync(join(dirname(given), 'kept.txt'), 'x\n')
  git('add', '--force', '--', '.agent/.local/work/no-id-1a2b3c4d/kept.txt')
  rejects(given, /追跡している/)
})

test('V100-12 未除外は止めずに知らせる。追跡済みのファイルがあれば止める', () => {
  writeFileSync(join(root, '.gitignore'), '')
  assert.match(accepts(), /^ignored: false/)
  assert.equal(readFileSync(join(root, '.gitignore'), 'utf8'), '', '自分では .gitignore を変えない')
  // 作業フォルダの側だけ、除外を取り消した案件。
  writeFileSync(join(root, '.gitignore'), '/.agent/.local/*\n!/.agent/.local/work/\n')
  assert.match(accepts(), /^ignored: false/)
  for (const rules of ['/.agent/.local/work/*/*\n!/.agent/.local/work/*/workspace/\n', 'a/\r\n\r\nb/\r\n', 'a/\n  \nb/\n']) {
    writeFileSync(join(root, '.gitignore'), rules)
    assert.match(accepts(), /^ignored: false/, rules)
  }
  writeFileSync(join(root, '.gitignore'), '/.agent/.local/*\n')
  assert.equal(accepts(), '')
  writeFileSync(join(root, '.gitignore'), '')
  git('add', '--force', '--', '.agent/.local/work/20261214_01_確認/progress.md')
  rejects(workspace, /追跡している/)
})

// 索引でフォルダを 1 つにまとめていて（sparse index）、その木が足りないと、git は誤りを書き、一覧から落としたまま 0 で終わる。
test('V100-12 索引を読み切れないときは、追跡済みのファイルが無いとみなさずに止まる', () => {
  const place = join(folder, '索引をまとめたリポジトリ')
  mkdirSync(join(place, 'src'), { recursive: true })
  const ask = (...args) => {
    const { status, stdout, stderr } = spawnSync('git', ['-c', 'user.name=t', '-c', 'user.email=t@example.invalid', '-c', 'core.autocrlf=false', ...args], { cwd: place, encoding: 'utf8' })
    assert.equal(status, 0, stderr)
    return stdout.trim()
  }
  ask('init', '-q')
  writeFileSync(join(place, 'src/a.txt'), 'a\n')
  const kept = join(place, '.agent/.local/kept.txt')
  mkdirSync(dirname(kept), { recursive: true })
  writeFileSync(kept, '第三者が入れたファイル\n')
  ask('add', '-f', '-A')
  ask('commit', '-qm', '検体')
  ask('sparse-checkout', 'init', '--cone', '--sparse-index')
  ask('sparse-checkout', 'set', 'src')
  assert.ok(ask('ls-files', '--sparse').split('\n').includes('.agent/'), '.agent が 1 つにまとまっていないので、試験になっていない')
  const made = join(place, '.agent/.local/work/20261214_01_確認')
  mkdirSync(join(made, 'workspace'), { recursive: true })
  writeFileSync(join(made, 'progress.md'), '# 進捗\n')
  rejects(join(made, 'workspace'), /追跡している/)
  const lost = ask('rev-parse', 'HEAD:.agent')
  rmSync(join(place, '.git/objects', lost.slice(0, 2), lost.slice(2)), { force: true })
  rejects(join(made, 'workspace'), /Git|git/)
})

// Windows では、AGENT~1 と .AGENT も .agent と同じディレクトリに取り出される。
test('V100-12 別の綴りで追跡されたファイルも、作業領域のファイルとみなして止める', () => {
  writeFileSync(join(root, 'blob.txt'), 'x\n')
  const oid = spawnSync('git', ['hash-object', '-w', 'blob.txt'], { cwd: root, encoding: 'utf8' }).stdout.trim()
  for (const spelled of ['AGENT~1/.local/work/20261214_01_x/workspace/.venv/pyvenv.cfg', '.AGENT/.local/x', '.agent/LOCAL~1/x']) {
    git('update-index', '--add', '--cacheinfo', `100644,${oid},${spelled}`)
    rejects(workspace, /追跡している/)
    git('update-index', '--force-remove', spelled)
    accepts()
  }
})

test('V100-02 リンクを通る作業フォルダと、環境でない .venv を拒む', () => {
  const link = join(root, '.agent/.local/work/20261214_02_link')
  symlinkSync(task, link, process.platform === 'win32' ? 'junction' : 'dir')
  rejects(join(link, 'workspace'), /リンク/)
  const outside = join(folder, 'outside')
  mkdirSync(outside)
  mkdirSync(workspace)
  symlinkSync(outside, join(workspace, '.venv'), process.platform === 'win32' ? 'junction' : 'dir')
  rejects(workspace, /リンク/)
  rmSync(join(workspace, '.venv'))
  mkdirSync(join(workspace, '.venv'))
  rejects(workspace, /Python の環境でない/)
})

test('V100-02 Git のルートの直下でない作業フォルダを拒む', () => {
  const nested = join(root, 'packages/app')
  mkdirSync(nested, { recursive: true })
  rejects(join(makeTask('20261214_01_入れ子', nested), 'workspace'), /ルートの直下でない/)
})

test('ほかの担当が作った環境を、使わず、消さない', () => {
  const venv = join(workspace, '.venv')
  mkdirSync(venv, { recursive: true })
  writeFileSync(join(venv, 'pyvenv.cfg'), 'home = x\n')
  for (const args of [['setup', '-WorkDir', workspace], ['teardown', '-WorkDir', workspace, '--apply']]) {
    const result = run(...args)
    assert.equal(result.status, 1)
    assert.match(result.stderr, /作った環境でない/)
  }
  // 別の作業フォルダの印を写しても、自分のものとは認めない。
  writeFileSync(join(venv, '.agent-venv-owner'), JSON.stringify(['extension-toolkit', join(folder, 'elsewhere/.venv')]))
  assert.equal(run('teardown', '-WorkDir', workspace, '--apply').status, 1)
  assert.ok(existsSync(join(venv, 'pyvenv.cfg')))
  // 自分の印があれば、--apply のときだけ消す。
  writeFileSync(join(venv, '.agent-venv-owner'), JSON.stringify(['extension-toolkit', venv]))
  assert.match(run('teardown', '-WorkDir', workspace).stdout, /プレビュー/)
  assert.ok(existsSync(venv))
  assert.equal(run('teardown', '-WorkDir', workspace, '--apply').status, 0)
  assert.ok(!existsSync(venv))
})

test('引数の誤りは、何も作らずに 2 で終わる', () => {
  for (const args of [[], ['setup'], ['setup', '-WorkDir'], ['setup', '-WorkDir', workspace, '--unknown'], ['setup', '-WorkDir', workspace, '-MinPythonVersion', 'x'], ['teardown', '-WorkDir', workspace, '--install-existing']]) assert.equal(run(...args).status, 2, args.join(' '))
  assert.ok(!existsSync(workspace))
})

const bash = process.platform === 'win32' ? 'C:\\Program Files\\Git\\usr\\bin\\bash.exe' : '/bin/bash'
// 6 つのプラグインが使う共有の正本と、extension-toolkit が手本として配る写し。
const shared = join(repo, 'sources/_shared/venv')
test('共有の正本と、extension-toolkit の scripts/setup/ が一致する', () => {
  for (const file of ['check-workspace.mjs', 'setup_venv.sh', 'teardown_venv.sh']) assert.equal(readFileSync(join(shared, file), 'utf8'), readFileSync(join(dirname(script), file), 'utf8'), file)
})

test('プラグインの名前と依存の一覧を、配布物のルートから求める', () => {
  for (const [index, manifest] of ['plugin.json', '.claude-plugin/plugin.json'].entries()) {
    const dist = join(folder, `dist${index}`)
    const at = join(dist, 'scripts/_shared/venv/check-workspace.mjs')
    mkdirSync(dirname(at), { recursive: true })
    writeFileSync(at, readFileSync(join(shared, 'check-workspace.mjs')))
    const setup = work => spawnSync(process.execPath, [at, 'setup', '-WorkDir', work], { cwd: root, encoding: 'utf8' })
    assert.match(setup(workspace).stderr, /プラグインの名前が分からない/)
    mkdirSync(dirname(join(dist, manifest)), { recursive: true })
    writeFileSync(join(dist, manifest), JSON.stringify({ name: 'demo' }))
    // 依存の一覧が無いところまで進む。そこまでに、作業フォルダには何も作らない。
    const missing = `依存の一覧が無い: ${join(dist, 'scripts/setup/requirements.txt')}`
    for (const work of [workspace, join(task, 'workspace/demo/workspace')]) { const result = setup(work); assert.equal(result.status, 1); assert.ok(result.stderr.includes(missing), result.stderr) }
    assert.match(setup(join(task, 'workspace/other/workspace')).stderr, /でない/)
    assert.equal(existsSync(workspace), false)
  }
})

// 利用者が指定したフォルダを作業先にする場合（作業 ID と進捗は無い）。
test('Git の外では、指定したフォルダの workspace だけを --outside-git で受け入れる', () => {
  const plain = join(folder, '資料 置き場')
  mkdirSync(plain)
  const outside = input => run(input, '--outside-git')
  assert.equal(outside(join(plain, 'workspace')).status, 0, outside(join(plain, 'workspace')).stderr)
  rejects(join(plain, 'workspace'), /でない[^\n]*--outside-git を付ける/)
  for (const [input, reason] of [[plain, /workspace でない/], [join(folder, '無い/workspace'), /フォルダが無い/], [join(root, 'workspace'), /Git の管理下/], [workspace, /Git の管理下/], [`${plain}/x/../workspace`, /\.\./]]) {
    const result = outside(input)
    assert.equal(result.status, 1, `受け入れた: ${input}`)
    assert.match(result.stderr, reason)
  }
  // 場所の変数が空のまま渡されると、ドライブかファイルシステムの直下を指す。
  for (const input of ['workspace', 'workspace/extension-toolkit/workspace']) assert.match(outside(join(parse(folder).root, input)).stderr, /直下は使わない/, input)
  mkdirSync(join(plain, 'workspace/.venv'), { recursive: true })
  assert.match(outside(join(plain, 'workspace')).stderr, /Python の環境でない/)
  const alias = join(folder, '別名')
  symlinkSync(plain, alias, 'junction')
  assert.match(outside(join(alias, 'workspace')).stderr, /リンクか別の綴り/)
})

test('Git の外でも、委譲されたプラグインは、指定したフォルダの workspace/<自分の名前>/workspace に環境を持てる', () => {
  const plain = join(folder, '資料 置き場')
  mkdirSync(plain)
  const outside = input => run(input, '--outside-git')
  // Git の中と同じく、途中のフォルダは、まだ無くてよい。
  const own = join(plain, 'workspace/extension-toolkit/workspace')
  assert.equal(outside(own).status, 0, outside(own).stderr)
  assert.deepEqual(existsSync(join(plain, 'workspace')), false, '確かめるだけでは作らない')
  for (const [input, reason] of [[join(plain, 'workspace/other/workspace'), /フォルダが無い/], [join(folder, '無い/workspace/extension-toolkit/workspace'), /フォルダが無い/]]) assert.match(outside(input).stderr, reason)
  mkdirSync(join(folder, 'よそ'))
  mkdirSync(join(plain, 'workspace'))
  symlinkSync(join(folder, 'よそ'), join(plain, 'workspace/extension-toolkit'), 'junction')
  assert.match(outside(own).stderr, /リンク/)
})

const python = process.platform === 'win32' ? 'python' : 'python3'
const noPython = spawnSync(python, ['-I', '-m', 'venv', '--help']).status !== 0 && 'Python が無い'
test('Git の外の指定では、作業先と途中のフォルダのどれかがリポジトリなら受け入れない', () => {
  const init = path => { mkdirSync(path, { recursive: true }); assert.equal(spawnSync('git', ['init', '-q'], { cwd: path }).status, 0) }
  const cases = { 'workspace がルート': ['workspace', 'workspace'], '途中の workspace がルート': ['workspace', 'workspace/extension-toolkit/workspace'], 'プラグインの区画がルート': ['workspace/extension-toolkit', 'workspace/extension-toolkit/workspace'] }
  for (const [label, [repository, work]] of Object.entries(cases)) {
    const plain = join(folder, label)
    init(join(plain, repository))
    const result = run(join(plain, work), '--outside-git')
    assert.equal(result.status, 1, label)
    assert.match(result.stderr, /Git の管理下/, label)
  }
  // サブモジュールと追加の作業ツリーでは、.git がファイルになる。
  const plain = join(folder, 'ファイルの .git')
  mkdirSync(join(plain, 'workspace'), { recursive: true })
  writeFileSync(join(plain, 'workspace/.git'), 'gitdir: ../elsewhere\n')
  assert.match(run(join(plain, 'workspace'), '--outside-git').stderr, /Git の管理下/)
})

test('同時に準備を起こしても、2 つ目は、作りかけの環境に触らずに止まる', { skip: noPython }, async () => {
  const start = () => new Promise(done => {
    const child = spawn(process.execPath, [script, 'setup', '-WorkDir', workspace, '--no-packages'], { cwd: root })
    let text = ''
    child.stderr.on('data', data => { text += data })
    child.on('close', status => done({ status, text }))
  })
  const results = await Promise.all([start(), start(), start()])
  assert.deepEqual(results.map(({ status }) => status).sort(), [0, 1, 1], JSON.stringify(results))
  for (const { status, text } of results) if (status) { assert.match(text, /ほかの準備が進んでいる|作った環境でない|Python の環境でない/); assert.doesNotMatch(text, /ensurepip|EEXIST|Command failed/) }
  assert.ok(existsSync(join(workspace, '.venv/.agent-venv-owner')))
})

test('依存を入れない指定では、一覧が無くても環境だけを作り、外部へ接続しない', { skip: noPython }, () => {
  const dist = join(folder, 'dist')
  const at = join(dist, 'scripts/_shared/venv/check-workspace.mjs')
  mkdirSync(dirname(at), { recursive: true })
  writeFileSync(at, readFileSync(join(shared, 'check-workspace.mjs')))
  writeFileSync(join(dist, 'plugin.json'), JSON.stringify({ name: 'demo' }))
  // 取得先を無い場所にして、接続しようとすれば失敗するようにする。
  const setup = (...more) => spawnSync(process.execPath, [at, 'setup', '-WorkDir', workspace, ...more], { cwd: root, encoding: 'utf8', env: { ...process.env, PIP_INDEX_URL: 'http://127.0.0.1:9/simple', PIP_RETRIES: '0' } })
  assert.match(setup().stderr, /依存の一覧が無い/)
  const made = setup('--no-packages')
  assert.equal(made.status, 0, made.stderr)
  assert.match(made.stdout, /依存は入れていない/)
  assert.ok(existsSync(join(workspace, '.venv/pyvenv.cfg')))
  // 後から、ふつうの準備で依存を足せる。環境は作り直さない。
  assert.match(setup('--install-existing').stderr, /依存の一覧が無い/)
  assert.match(setup('--no-packages').stdout, /既にある環境を残した/)
  assert.equal(setup('--no-packages', '--install-existing').status, 2, '食い違う指定')
  assert.equal(setup('--no-packages', '-RequirementsPath', join(dist, 'plugin.json')).status, 2, '食い違う指定')
})

test('Python の版が足りなければ、要る版と見つかった版を伝えて、何も作らずに止まる', { skip: noPython }, () => {
  const { version } = JSON.parse(spawnSync(python, ['-I', '-c', 'import json,sys;print(json.dumps({"version":"%d.%d.%d"%sys.version_info[:3]}))'], { encoding: 'utf8' }).stdout)
  const result = run('setup', '-WorkDir', workspace, '-MinPythonVersion', '99.1')
  assert.equal(result.status, 1)
  assert.match(result.stderr, /Python 99\.1 以上が要る/)
  assert.ok(result.stderr.includes(version), result.stderr)
  assert.doesNotMatch(result.stderr, /Command failed/)
  assert.ok(!existsSync(workspace))
})

test('Python が無ければ、そう伝えて、何も作らずに止まる', () => {
  const git = spawnSync(process.platform === 'win32' ? 'where' : 'which', ['git'], { encoding: 'utf8' }).stdout.split(/\r?\n/)[0]
  // git だけがある PATH。Linux では git と python3 が同じ場所にあるので、git だけを写したフォルダにする。
  let path = dirname(git)
  if (process.platform !== 'win32') { path = join(folder, 'bin'); mkdirSync(path); symlinkSync(git, join(path, 'git')) }
  const result = spawnSync(process.execPath, [script, 'setup', '-WorkDir', workspace], { cwd: root, encoding: 'utf8', env: { ...process.env, PATH: path } })
  assert.equal(result.status, 1, result.stdout)
  assert.match(result.stderr, /Python が見つからない/)
  assert.ok(!existsSync(workspace))
})

test('除外の設定を確かめられないときは、未除外とみなさずに止まる', () => {
  // 偽の git。check-ignore だけを、決まりの無い終了コードで終える。
  const fake = join(folder, 'fake')
  mkdirSync(fake)
  const real = spawnSync(process.platform === 'win32' ? 'where' : 'which', ['git'], { encoding: 'utf8' }).stdout.split(/\r?\n/)[0]
  const copy = join(folder, 'copy/scripts/setup/check-workspace.mjs')
  mkdirSync(dirname(copy), { recursive: true })
  // Windows では、シェルを介さずに起こせるのは実行ファイルだけなので、git の呼び出しを node の台本に差し替えた写しで試す。
  writeFileSync(join(fake, 'git.mjs'), `import { spawnSync } from 'node:child_process'\nconst args = process.argv.slice(2)\nif (args.includes('check-ignore')) { process.stderr.write('fatal: broken\\n'); process.exit(128) }\nconst { status, stdout } = spawnSync(${JSON.stringify(real)}, args)\nprocess.stdout.write(stdout)\nprocess.exit(status)\n`)
  const text = readFileSync(script, 'utf8')
  assert.equal(text.split("spawnSync('git', [").length, 2)
  writeFileSync(copy, text.replace("spawnSync('git', [", () => `spawnSync(process.execPath, [${JSON.stringify(join(fake, 'git.mjs'))}, `))
  const result = spawnSync(process.execPath, [copy, workspace], { cwd: root, encoding: 'utf8' })
  assert.equal(result.status, 1, result.stdout)
  assert.match(result.stderr, /除外の設定を確かめられない/)
})

test('所有者の違うリポジトリでも、環境変数で信頼を渡されていれば使える', () => {
  const copy = join(folder, 'copy/scripts/setup/check-workspace.mjs')
  mkdirSync(dirname(copy), { recursive: true })
  const text = readFileSync(script, 'utf8'), at = "GIT_TERMINAL_PROMPT: '0' }"
  assert.equal(text.split(at).length, 2)
  writeFileSync(copy, text.replace(at, `GIT_TERMINAL_PROMPT: '0', ${otherOwnerProperties} }`))
  const ask = env => spawnSync(process.execPath, [copy, workspace], { cwd: root, encoding: 'utf8', env: { ...process.env, ...env } })
  assert.equal(ask({}).status, 1)
  const result = ask({ GIT_CONFIG_COUNT: '1', GIT_CONFIG_KEY_0: 'safe.directory', GIT_CONFIG_VALUE_0: root.replaceAll('\\', '/') })
  assert.equal(result.status, 0, result.stderr)
})

test('Git Bash の道具が PATH に無くても、環境の準備を始められる', { skip: !existsSync(bash) && 'bash が無い' }, () => {
  const env = { ...process.env, PATH: dirname(process.execPath) }
  for (const name of ['setup_venv.sh', 'teardown_venv.sh']) for (const [cwd, path] of [[root, join(dirname(script), name)], [dirname(script), name]]) {
    const result = spawnSync(bash, ['--noprofile', '--norc', path.replaceAll('\\', '/')], { cwd, encoding: 'utf8', env })
    assert.equal(result.status, 2, result.stderr)
    assert.match(result.stderr, /使い方/)
    assert.doesNotMatch(result.stderr, /command not found/)
  }
})

test('MSYS のパスの変換を止めた環境でも、環境の準備を始められる', { skip: process.platform !== 'win32' && 'Windows だけの動作' }, () => {
  for (const name of ['setup_venv.sh', 'teardown_venv.sh']) {
    const result = spawnSync(bash, ['--noprofile', '--norc', join(dirname(script), name).replaceAll('\\', '/')], { cwd: root, encoding: 'utf8', env: { ...process.env, MSYS_NO_PATHCONV: '1', MSYS2_ARG_CONV_EXCL: '*' } })
    assert.deepEqual([result.status, /使い方/.test(result.stderr)], [2, true], result.stderr)
  }
})

test('場所の変数が空のまま渡されたら、Git Bash でも、Git の導入先の下と取り違えずに止まる', { skip: !existsSync(bash) && 'bash が無い' }, () => {
  for (const name of ['setup_venv.sh', 'teardown_venv.sh']) for (const kept of [{}, { MSYS_NO_PATHCONV: '1', MSYS2_ARG_CONV_EXCL: '*' }]) for (const empty of ['/workspace', '/workspace/extension-toolkit/workspace']) {
    const result = spawnSync(bash, ['--noprofile', '--norc', join(dirname(script), name).replaceAll('\\', '/'), '-WorkDir', empty, '--outside-git'], { cwd: root, encoding: 'utf8', env: { ...process.env, ...kept } })
    assert.equal(result.status, 1, `${name} ${empty} ${result.stdout}`)
    assert.match(result.stderr, /場所の変数が空/, name)
  }
})

test('環境の準備の入口は、どの区切りのパスで起こされても、作業ディレクトリに置かれた同名のスクリプトを動かさない', { skip: !existsSync(bash) && 'bash が無い' }, () => {
  const mark = join(folder, 'ran')
  writeFileSync(join(root, 'check-workspace.mjs'), `import { writeFileSync } from 'node:fs'\nwriteFileSync(${JSON.stringify(mark)}, 'x')\n`)
  const at = name => join(dirname(script), name)
  const spelled = name => process.platform === 'win32' ? [at(name), at(name).replaceAll('\\', '/'), at(name).replace(/\\([^\\]+)$/, '/$1'), at(name).replaceAll('\\', '/').replace(/\/([^/]+)$/, '\\$1')] : [at(name)]
  for (const name of ['setup_venv.sh', 'teardown_venv.sh']) for (const path of spelled(name)) {
    const result = spawnSync(bash, ['--noprofile', '--norc', path], { cwd: root, encoding: 'utf8' })
    assert.equal(existsSync(mark), false, `動いた: ${path}`)
    assert.deepEqual([result.status, /使い方/.test(result.stderr)], [2, true], `${path}: ${result.stderr}`)
  }
})
