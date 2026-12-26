// 作業用の Python 環境の置き場の検査（V100-02 のパス、V100-12 の作業領域、V100-14 の作業 ID のうち、scripts/setup/ が担う部分）。
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { afterEach, beforeEach, test } from 'node:test'
import { fileURLToPath } from 'node:url'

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

test('V100-12 未除外は止めずに知らせる。追跡済みのファイルがあれば止める', () => {
  writeFileSync(join(root, '.gitignore'), '')
  assert.match(accepts(), /^ignored: false/)
  assert.equal(readFileSync(join(root, '.gitignore'), 'utf8'), '', '自分では .gitignore を変えない')
  git('add', '--force', '--', '.agent/.local/work/20261214_01_確認/progress.md')
  rejects(workspace, /追跡している/)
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
  rejects(join(plain, 'workspace'), /でない/)
  for (const [input, reason] of [[plain, /workspace でない/], [join(folder, '無い/workspace'), /フォルダが無い/], [join(root, 'workspace'), /Git の管理下/], [workspace, /Git の管理下/], [`${plain}/x/../workspace`, /\.\./]]) {
    const result = outside(input)
    assert.equal(result.status, 1, `受け入れた: ${input}`)
    assert.match(result.stderr, reason)
  }
  mkdirSync(join(plain, 'workspace/.venv'), { recursive: true })
  assert.match(outside(join(plain, 'workspace')).stderr, /Python の環境でない/)
  const alias = join(folder, '別名')
  symlinkSync(plain, alias, 'junction')
  assert.match(outside(join(alias, 'workspace')).stderr, /リンクか別の綴り/)
})
