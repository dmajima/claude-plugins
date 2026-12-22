import assert from 'node:assert/strict'
import { execFileSync, spawnSync } from 'node:child_process'
import { copyFileSync, existsSync, linkSync, mkdirSync, readFileSync, readdirSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { repo, sandbox } from '../wave0/sandbox.mjs'

const plugin = process.argv[2] && process.argv[2] !== '--links' ? resolve(process.argv[2]) : join(repo, 'plugins/design-bridge')
const script = join(plugin, 'references/scripts/local-design.mjs')
const home = sandbox('design-')
const root = join(home, '検証 プロジェクト')
const task = '20261213_01_画面'
const folder = '.agent/.local/work/' + task
const dir = join(root, folder)
const screen = 'S001_login'
const spec = 'specs/screens/' + screen + '.md'
const mock = 'mocks/' + screen + '.html'
const raw = '\uFEFF# ログイン\r\n[リンク](https://fixture.invalid/secret)\r\n'
const html = '<script>throw Error("private fixture")</script><p>試験</p>\n'
const work = folder + '/progress.md'
const progress = '# 進捗\n- 状態　進行中\n'
const env = { PATH: process.env.PATH, SystemRoot: process.env.SystemRoot, HOME: home, USERPROFILE: home,
  LANG: 'C.UTF-8', GIT_CONFIG_NOSYSTEM: '1' }
const options = { cwd: root, env, encoding: 'utf8', windowsHide: true }
const git = (...args) => execFileSync('git', ['-c', 'core.hooksPath=disabled', ...args], options).trim()
function put(file, text) {
  const path = join(root, file)
  mkdirSync(join(path, '..'), { recursive: true })
  writeFileSync(path, text)
}
function run(action, { args = [], fail, target = root, id = task, name = screen } = {}) {
  const result = spawnSync(process.execPath,
    [script, action, '--root', target, '--task', id, '--screen', name, ...args], options)
  assert.equal(result.status, fail ? 1 : 0, result.stderr)
  assert.doesNotMatch(result.stdout + result.stderr, /private fixture|fixture\.invalid|ログイン/)
  if (fail) {
    assert.equal(result.stdout, '')
    assert.match(result.stderr, fail)
  } else return JSON.parse(result.stdout)
}
const inspect = args => run('status', { args })
const apply = sha => ['--apply', '--expect', sha, '--expect-progress', first.progressSha256]
const snapshot = (...args) => run('snapshot', { args })
mkdirSync(root)
git('init', '-q')
run('status', { fail: /Missing task/ })
put(work, progress)
put('.gitignore', '/.agent/.local/\n!/.agent/.local/\nprogress.md\n')
run('status', { fail: /Git/ })
put('.gitignore', '/.agent/.local/\n')
run('status', { target: dir, fail: /Missing task/ })
run('status', { id: '../outside', fail: /task/ })
for (const name of ['../secret', 'C:/other', '_tokens', 'con', 'NUL', 'prn', 'aux', 'Com0', 'com1', 'LPT9',
  'COM\u00b9', 'COM\u00b2', 'lpt\u00b3', 'x.html', 'file:stream']) {
  run('snapshot', { name, fail: /Invalid screen ID/ })
}
for (const name of ['com10', 'console', 'nul_1']) assert.equal(run('status', { name }).files.spec.state, 'missing')
run('status', { args: ['--apply'], fail: /Only snapshot/ })
run('snapshot', { args: ['--revision', '../outside'], fail: /revision/ })
run('snapshot', { args: ['--root', root], fail: /Repeated/ })
put(spec, raw)
assert.equal(inspect().files.mock.state, 'missing')
run('snapshot', { fail: /Missing screen/ })
put(mock, Buffer.from([0xff]))
run('snapshot', { fail: /UTF-8/ })
put(mock, html)
const first = snapshot()
assert.equal(first.preview, true)
assert.match(first.sha256, /^[a-f0-9]{64}$/)
assert.equal(first.handoff, 'design-S001_login-1/handoff.md')
assert.deepEqual(first.sources, { spec, mock })
assert.equal(inspect().files.spec.state, 'unrecorded')
run('snapshot', { args: ['--apply'], fail: /SHA-256/ })
run('snapshot', { args: ['--apply', '--expect', first.sha256], fail: /Progress/ })
put(work, progress + '保留\n')
run('snapshot', { args: apply(first.sha256), fail: /Progress changed/ })
put(work, progress)
put(spec, raw + '変更\n')
run('snapshot', { args: apply(first.sha256), fail: /changed/ })
put(spec, raw)
assert.deepEqual(readdirSync(dir), ['progress.md'])
const result = snapshot(...apply(first.sha256))
assert.equal(result.preview, false)
assert.equal(result.sha256, first.sha256)
const dest = join(dir, result.folder)
assert.deepEqual(readdirSync(dest).sort(), ['handoff.md', 'mock.html.txt', 'spec.md.txt'])
assert.equal(readFileSync(join(dest, 'spec.md.txt'), 'utf8'), raw)
assert.equal(readFileSync(join(dest, 'mock.html.txt'), 'utf8'), html)
const handoff = readFileSync(join(dest, 'handoff.md'), 'utf8')
for (const hash of [first.sha256, first.hashes.spec, first.hashes.mock]) assert.ok(handoff.includes(hash))
assert.doesNotMatch(handoff, /private fixture|fixture\.invalid|ログイン/)
put(work, progress + '引き継ぎ待ち\n')
assert.equal(run('verify', { args: ['--expect', first.sha256] }).verified, true)
put(work, progress)
run('verify', { args: ['--expect', 'a'.repeat(64)], fail: /digest/ })
run('snapshot', { args: apply(first.sha256), fail: /already exists/ })
assert.equal(inspect().files.mock.state, 'unchanged')
put(mock, html + '<p>更新</p>')
assert.equal(inspect().files.spec.state, 'unchanged')
assert.equal(inspect().files.mock.state, 'changed')
const v2 = ['--revision', '2']
const second = snapshot(...v2)
assert.notEqual(second.sha256, first.sha256)
run('snapshot', { args: [...v2, ...apply(first.sha256)], fail: /changed/ })
snapshot(...v2, ...apply(second.sha256))
assert.equal(inspect(v2).files.mock.state, 'unchanged')
assert.equal(inspect().files.mock.state, 'changed')
assert.equal(readFileSync(join(dest, 'mock.html.txt'), 'utf8'), html)
writeFileSync(join(dest, 'spec.md.txt'), 'edited')
run('verify', { fail: /changed/ })
run('status', { fail: /changed/ })
writeFileSync(join(dest, 'spec.md.txt'), raw)
writeFileSync(join(dest, 'handoff.md'), 'edited')
run('verify', { fail: /changed/ })
mkdirSync(join(dir, 'design-S001_login-3'))
run('status', { args: ['--revision', '3'], fail: /incomplete/ })
{
  // A program placed in the project must not start instead of git or python. Windows also searches the
  // working directory, and every system resolves a relative PATH entry from it. The children run without
  // the host's lookup guard; this process sets the guard only to protect its own git calls.
  const win = process.platform === 'win32'
  assert.equal(env.NoDefaultCurrentDirectoryInExePath, undefined)
  if (win) process.env.NoDefaultCurrentDirectoryInExePath = '1'
  // where.exe fails on git's options. node.exe and the script both report "bad option" for Python's -I.
  const fakeGit = win ? join(process.env.SystemRoot, 'System32', 'where.exe') : '#!/bin/sh\nexit 3\n'
  const fakePython = win ? process.execPath : '#!/bin/sh\necho "bad option: $1" >&2\nexit 9\n'
  function plant(files, from, use) {
    for (const file of files) {
      const path = join(root, file)
      mkdirSync(join(path, '..'), { recursive: true })
      if (win) copyFileSync(from, path)
      else writeFileSync(path, from, { mode: 0o755 })
    }
    try { use() } finally {
      for (const file of files) rmSync(join(root, file), { recursive: true, maxRetries: 5, retryDelay: 200 })
    }
  }
  const relative = { ...options, env: { ...env, PATH: ['bin', env.PATH].join(win ? ';' : ':') } }
  const gits = win ? [['git.exe', options], ['git.com', options], ['bin/git.exe', relative]] : [['bin/git', relative]]
  // A plain call must find each placement, or the checks below could pass for the wrong reason.
  const naive = "require('node:child_process').execFileSync('git', ['--version'], { stdio: 'ignore' })"
  for (const [file, base] of gits) plant([file], fakeGit, () => {
    assert.notEqual(spawnSync(process.execPath, ['-e', naive], base).status, 0, file + ' was not found')
    const r = spawnSync(process.execPath, [script, 'status', '--root', root, '--task', task, '--screen', screen, ...v2], base)
    assert.equal(r.status, 0, file + ': ' + r.stderr)
  })
  const setup = join(plugin, 'references/scripts/setup/check-workspace.mjs')
  const ws = join(dir, 'workspace')
  const empty = join(home, 'requirements.txt')
  mkdirSync(ws)
  writeFileSync(empty, '')
  // Keep pip offline even if the version check below ever passed.
  const quiet = { PIP_NO_INDEX: '1', PIP_DISABLE_PIP_VERSION_CHECK: '1' }
  const prepare = (args, base) => spawnSync(process.execPath, [setup, ...args], { ...base, env: { ...base.env, ...quiet } })
  for (const [file, base] of gits) plant([file], fakeGit, () => {
    const r = prepare([ws], base)
    assert.equal(r.status, 0, file + ': ' + r.stderr)
  })
  // The real Python must be reached and fail the version check before anything is created.
  const pythons = win ? [[['python.exe'], options], [['bin/python.exe'], relative]] :
    [[['bin/python3', 'bin/python'], relative]]
  for (const [files, base] of pythons) plant(files, fakePython, () => {
    const r = prepare(['setup', '-WorkDir', ws, '-RequirementsPath', empty, '-MinPythonVersion', '99.0', '--skip-browser'], base)
    assert.equal(r.status, 1, r.stderr)
    assert.match(r.stderr, /Command failed: python3? -I -c|spawnSync python3? ENOENT/)
    assert.doesNotMatch(r.stdout + r.stderr, /bad option/)
  })
  assert.deepEqual(readdirSync(ws), [])
  rmSync(ws, { recursive: true })
  rmSync(empty)
}
if (process.argv.includes('--links')) {
  const outside = join(home, '別ルート')
  mkdirSync(outside)
  const link = join(home, '別名')
  const kind = process.platform === 'win32' ? 'junction' : 'dir'
  symlinkSync(root, link, kind)
  run('snapshot', { target: link, args: ['--revision', '4', ...apply(first.sha256)], fail: /root link/ })
  symlinkSync(outside, join(dir, 'design-S001_login-4'), kind)
  run('snapshot', { args: ['--revision', '4'], fail: /link/ })
  linkSync(join(root, spec), join(root, 'specs/screens/linked.md'))
  run('snapshot', { name: 'linked', fail: /regular file/ })
  assert.deepEqual(readdirSync(outside), [])
}
assert.equal(readFileSync(join(dir, 'progress.md'), 'utf8'), progress)
assert.equal(readFileSync(join(root, spec), 'utf8'), raw)
assert.equal(git('ls-files', '--', '.agent/.local/'), '')
git('add', '-f', '--', work)
run('status', { fail: /Tracked local/ })
assert.ok(!existsSync(join(home, '.codex')) && !existsSync(join(home, '.claude')))
console.log('PASS local design: preview, drift, revisions, immutable snapshots, handoff integrity, path guards and executable lookup')
