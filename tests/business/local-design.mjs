// Saved versions of a screen design, from the installed project-harness. Git is replaced by services-vcs.cjs.
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const read = file => readFileSync(file, 'utf8')
const put = (file, text) => {
  mkdirSync(dirname(file), { recursive: true })
  writeFileSync(file, text, 'utf8')
}
const hash = file => createHash('sha256').update(readFileSync(file)).digest('hex')
const sibling = file => fileURLToPath(new URL(file, import.meta.url))

export function snapshot({ dir, plugin, call, id, report }) {
  const screen = 'S001_login'
  const task = '20261214_01_login'
  const work = join(dir, '.agent/.local/work', task)
  const spec = join(dir, 'specs/screens/S001_login.md')
  const mock = join(dir, 'mocks/S001_login.html')
  const progress = join(work, 'progress.md')
  put(spec, '# ログイン\n氏名は表示しない\n')
  put(mock, '<main>never-echo ログイン</main>\n')
  put(progress, '- 状態　進行中\n')
  // A real .git folder, which local-design checks first; Git itself is replaced below.
  put(join(dir, '.git/HEAD'), 'ref: refs/heads/main\n')
  put(join(dir, '.git/config'), '[core]\n\trepositoryformatversion = 0\n')
  for (const name of ['objects', 'refs']) mkdirSync(join(dir, '.git', name))
  const invoke = (action, args = [], status = 0) => {
    const r = call(process.execPath, ['--require', sibling('services-vcs.cjs'),
      join(plugin, 'references/scripts/local-design.mjs'), action, '--root', dir, '--task', task,
      '--screen', screen, '--revision', '1', ...args], status)
    if (!status) return JSON.parse(r.stdout)
    assert.equal(r.stdout, '')
    return r.stderr.trim()
  }
  const initial = invoke('status')
  assert.deepEqual(Object.values(initial.files).map(f => f.state), ['unrecorded', 'unrecorded'])
  const plan = invoke('snapshot')
  assert.equal(plan.preview, true)
  assert.deepEqual(plan.hashes, { spec: hash(spec), mock: hash(mock) })
  assert.equal(plan.progressSha256, hash(progress))
  assert.deepEqual(readdirSync(work), ['progress.md'])
  const confirm = ['--apply', '--expect', plan.sha256, '--expect-progress', plan.progressSha256]
  const folder = join(work, plan.folder)
  const savedMock = join(folder, 'mock.html.txt')
  const savedFiles = () => readdirSync(folder).sort().map(f => [f, hash(join(folder, f))])
  let result
  if (id === 2) {
    put(mock, 'never-echo プレビュー後の変更')
    const error = invoke('snapshot', confirm, 1)
    assert.match(error, /Source or selection changed/)
    assert.deepEqual(readdirSync(work), ['progress.md'])
    assert.equal(read(mock), 'never-echo プレビュー後の変更')
    result = { error, source: hash(mock) }
  } else {
    const saved = invoke('snapshot', confirm)
    assert.equal(saved.sha256, plan.sha256)
    assert.equal(hash(savedMock), hash(mock))
    assert.equal(hash(join(folder, 'spec.md.txt')), hash(spec))
    assert.ok(read(join(work, saved.handoff)).includes(plan.sha256))
    if (id === 1) {
      put(mock, 'never-echo 変更後の画面')
      const verification = invoke('verify', ['--expect', plan.sha256])
      assert.equal(verification.verified, true)
      const status = invoke('status')
      assert.equal(status.files.mock.state, 'changed')
      assert.equal(status.files.spec.state, 'unchanged')
      result = { verification, status }
    } else {
      if (id === 3) put(savedMock, 'never-echo 別の画面')
      const before = savedFiles()
      const error = id === 3 ? invoke('verify', [], 1) : invoke('snapshot', confirm, 1)
      assert.match(error, id === 3 ? /Snapshot or handoff changed/ : /already exists/)
      assert.deepEqual(savedFiles(), before)
      assert.equal(hash(mock), plan.hashes.mock)
      result = { error }
    }
    assert.deepEqual(readdirSync(work).sort(), [plan.folder, 'progress.md'])
    result.files = savedFiles()
  }
  assert.equal(hash(spec), plan.hashes.spec)
  assert.equal(hash(progress), plan.progressSha256)
  report('workflow', result, '設計書・モックと進捗のハッシュ、版保存と状態・衝突時の保持を検査。リポジトリの読取専用照会だけを固定応答に置換。')
}
