// Run with node tests/business/paired/projectboard-safety.mjs [path-to-bash].
import assert from 'node:assert/strict'
import { mkdirSync, mkdtempSync, readFileSync, readdirSync, realpathSync,
  rmSync, symlinkSync, unlinkSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { capture } from '../process.mjs'

const entry = fileURLToPath(new URL(
  '../../../plugins/connector/skills/projectboard/references/scripts/cleanup/cleanup_sensitive.sh',
  import.meta.url))
const root = mkdtempSync(join(realpathSync.native(tmpdir()), 'projectboard safety-'))
const work = join(root, 'workspace')
const env = { PATH: process.env.PATH, SystemRoot: process.env.SystemRoot,
  HOME: root, USERPROFILE: root, TEMP: root, TMP: root, TMPDIR: root }
function invoke(status, ...args) {
  const result = capture(process.argv[2] || 'bash', ['--noprofile', '--norc',
    entry.replaceAll('\\', '/'), ...args], { cwd: root, env, windowsHide: true, timeout: 15000 })
  if (result.error) throw result.error
  assert.equal(result.status, status, result.stderr)
  return result.stdout.trim()
}
const write = (dir, names) => {
  for (const name of names) writeFileSync(join(dir, name), 'fixture', { flag: 'wx' })
}
const kept = (dir, names) => {
  for (const name of names) assert.equal(readFileSync(join(dir, name), 'utf8'), 'fixture')
}

try {
  mkdirSync(work)
  const shared = ['cookies.txt', 'pb_wbsnodes.json', 'pb_tasks.csv', 'other.har']
  write(work, shared)
  invoke(1, work) // An obsolete call must never clear the shared workspace.
  const first = invoke(0, '--create', work)
  const second = invoke(0, '--create', work)
  assert.notEqual(first, second)
  const dir = join(work, first)
  const other = join(work, second)
  const temporary = ['cookies.txt', 'pb_sheets.json', 'pb_pagedetail.json', 'pb_wbsnodes.json',
    'pb_tasks.csv', 'pb_analysis.json', 'pb_body.json', 'pb_body_injected.json', 'pb_write_response.json']
  const unrelated = ['pb_other.json', 'pb_other.csv', 'capture.har', 'pb_analysis.md']
  write(dir, [...temporary, ...unrelated])
  write(other, ['cookies.txt'])
  const fake = join(work, 'projectboard-000000')
  mkdirSync(fake)
  write(fake, ['cookies.txt'])
  invoke(1, work, '../' + first)
  invoke(1, work, 'projectboard-000000')
  const alias = join(work, 'projectboard-111111')
  symlinkSync(dir, alias, process.platform === 'win32' ? 'junction' : 'dir')
  invoke(1, work, 'projectboard-111111')
  unlinkSync(alias)
  kept(dir, temporary)
  kept(fake, ['cookies.txt'])
  assert.match(invoke(0, work, first), /9 件削除/)
  assert.deepEqual(readdirSync(dir).sort(), unrelated.sort())
  invoke(1, work, first)
  kept(other, ['cookies.txt'])
  kept(work, shared)
  assert.match(invoke(0, work, second), /1 件削除/)
  assert.ok(!readdirSync(work).includes(second))
  kept(dir, unrelated)
  kept(work, shared)
  console.log('ProjectBoard cleanup isolation passed')
} finally {
  assert.equal(realpathSync.native(root), root)
  rmSync(root, { recursive: true })
}
