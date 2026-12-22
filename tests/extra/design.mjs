import assert from 'node:assert/strict'
import { execFileSync, spawnSync } from 'node:child_process'
import { existsSync, linkSync, mkdirSync, readFileSync, readdirSync, symlinkSync, writeFileSync } from 'node:fs'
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
for (const name of ['../secret', 'C:/other', '_tokens', 'con', 'NUL', 'x.html', 'file:stream']) {
  run('snapshot', { name, fail: /screen/ })
}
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
console.log('PASS local design: preview, drift, revisions, immutable snapshots, handoff integrity and path guards')
