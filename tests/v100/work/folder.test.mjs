// V100-12・V100-14　作業 ID を採れないリポジトリで、記録を残さない作業のフォルダを作る操作（folder）。
// 置き場所が、作業領域の中の、作業 ID と取り違えない名前であること。採番と同じ守り（追跡済み・リンク・別のリポジトリ）が働くこと。
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { existsSync, mkdirSync, readdirSync } from 'node:fs'
import { join } from 'node:path'
import { test } from 'node:test'
import { fileURLToPath } from 'node:url'
import { environment, home, linkFolder, open, project, work } from './bench.mjs'

const make = ['folder', '--apply']
const shape = /^\.agent\/\.local\/work\/no-id-[a-z0-9]{8}$/
const venv = fileURLToPath(new URL('../../../sources/extension-toolkit/core/scripts/setup/check-workspace.mjs', import.meta.url))

// 作業 ID を採れない 2 つの場所。
const unborn = options => project({ committed: false, ...options })
function detached(options) {
  const sample = project(options)
  sample.git('switch', '-q', '--detach')
  return sample
}

test('V100-14 コミットの無いリポジトリと detached HEAD でも、作業領域の中に、その回のフォルダを作れる', async () => {
  for (const sample of [unborn(), detached()]) {
    const { folder, ignored, preview } = await sample.pass(make)
    assert.match(folder, shape)
    assert.deepEqual([ignored, preview], [true, undefined])
    assert.deepEqual(readdirSync(sample.at(folder)), [], '進捗の記録は作らない')
    // 環境の準備が、そのまま受け付ける。
    const checked = spawnSync(process.execPath, [venv, join(sample.at(folder), 'workspace')], { cwd: home, env: environment, encoding: 'utf8', windowsHide: true })
    assert.deepEqual([checked.status, checked.stdout, checked.stderr], [0, '', ''])
    // 2 回目は、別のフォルダになる。
    assert.notEqual((await sample.pass(make)).folder, folder)
    assert.equal(sample.list(work).length, 2)
  }
})

test('V100-14 --apply が無ければ、何も作らずに、作る場所の形と除外の状態だけを返す', async () => {
  const sample = unborn()
  const { folder, ignored, preview } = await sample.pass(['folder'])
  assert.match(folder, shape)
  assert.deepEqual([ignored, preview], [true, true])
  assert.deepEqual(sample.list('.agent'), [])
})

test('V100-12 未除外でも作り、ignored: false を返す。.gitignore は変えない', async () => {
  const sample = unborn({ ignored: false })
  const { folder, ignored } = await sample.pass(make)
  assert.equal(ignored, false)
  assert.ok(existsSync(sample.at(folder)))
  assert.deepEqual(sample.list('.'), ['.agent', '.git'])
  // 作業フォルダの側だけ、除外を取り消した案件。
  sample.put('.gitignore', '/.agent/.local/*\n!/.agent/.local/work/\n')
  assert.equal((await sample.pass(make)).ignored, false)
})

test('V100-14 記録の無いフォルダは、一覧に出ず、番号も使わず、続きを始められない', async () => {
  const sample = project()
  const { folder } = await sample.pass(make)
  const { task } = await sample.start('次の作業')
  assert.match(task, /^\d{8}_01_次の作業$/)
  const { tasks, total } = await sample.pass(['list'])
  assert.deepEqual([tasks.map(row => row.task), total], [[task], 1])
  await sample.refuse('TASK_INVALID', ['resume', '--task', folder.split('/').pop()])
})

test('V100-12 採番と同じ守りで、読み書きの前に止まり、何も作らない', async () => {
  const outside = open(join(home, 'folder の Git の外'))
  mkdirSync(outside.root)
  await outside.refuse('NOT_GIT_ROOT', make)
  assert.deepEqual(outside.list('.'), [])

  const inner = unborn()
  mkdirSync(inner.at('packages'))
  const below = open(inner.at('packages'))
  await below.refuse('NOT_GIT_ROOT', make)
  assert.deepEqual(below.list('.'), [])

  const tracked = unborn()
  tracked.put('.agent/.local/kept.txt', '第三者が入れたファイル\n')
  tracked.git('add', '-f', '.agent/.local/kept.txt')
  await tracked.refuse('TRACKED_FILES', make)
  assert.deepEqual(tracked.list(work), [])

  const nested = unborn()
  nested.put('.agent/.local/.git', 'gitdir: ../elsewhere\n')
  await nested.refuse('NESTED_REPOSITORY', make)
  assert.deepEqual(nested.list(work), [])

  const linked = unborn()
  const elsewhere = join(home, 'folder のリンクの先')
  mkdirSync(elsewhere)
  linkFolder(elsewhere, linked.at('.agent'))
  await linked.refuse('LINKED_PATH', make)
  assert.deepEqual(readdirSync(elsewhere), [])
})
