import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { existsSync, mkdirSync, readFileSync, readdirSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import { basename, dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { repo, sandbox } from '../wave0/sandbox.mjs'

const program = fileURLToPath(new URL('../../plugins/deep-test/references/scripts/run/archive-evidence.mjs', import.meta.url))
// Windows runners may expose TEMP through an 8.3 alias. The archive tool
// deliberately rejects those paths, so build the fixture in the canonical work area.
const parent = join(repo, '.agent', '.local', 'work')
const tmp = sandbox('archive-test-')
const target = join(tmp, 'my-target')
const evidence = join(target, 'evidence')
const input = join(evidence, 'R20260601-090000', 'ログ 1.txt')
const report = join(tmp, 'report.md')
function check(args, pass) {
  const r = spawnSync(process.execPath, [program, ...args], { encoding: 'utf8', cwd: tmp })
  assert.equal(r.status === 0, pass, JSON.stringify({ args, stderr: r.stderr }))
  if (pass) assert.match(r.stdout, /照合済み 2 ファイル/)
  assert.equal(readFileSync(input, 'utf8'), '証跡\n')
  assert.equal(readFileSync(report, 'utf8'), 'report\n')
  assert(!readdirSync(tmp).some(path => path.startsWith('.evidence-')))
}

try {
  mkdirSync(dirname(input), { recursive: true })
  mkdirSync(join(evidence, 'R20260602-090000'))
  writeFileSync(input, '証跡\n')
  writeFileSync(join(evidence, 'R20260602-090000', 'next.txt'), '別の日')
  writeFileSync(report, 'report\n')
  for (const ext of ['tar.gz', 'zip']) {
    const path = join(tmp, 'archive.' + ext)
    check(['--run', basename(dirname(input)), target, path, report], true)
    const original = readFileSync(path)
    assert.equal(original.subarray(0, 2).toString('hex'), ext === 'zip' ? '504b' : '1f8b')
    check([target, path], false)
    assert.deepEqual(readFileSync(path), original)
    check([target, join(tmp, 'all.' + ext)], true)
    const failed = join(tmp, 'failed.' + ext)
    check([target, failed, report, report], false)
    check(['--run', '../', target, failed], false)
    check(['--run', 'missing', target, failed], false)
    check([target, failed, join(tmp, 'missing.md')], false)
    assert(!existsSync(failed))
    check([target, join(evidence, 'nested.' + ext)], false)
    assert(!existsSync(join(evidence, 'nested.' + ext)))
  }
  const link = join(evidence, 'linked')
  try {
    symlinkSync(tmp, link, process.platform === 'win32' ? 'junction' : 'dir')
    check([target, join(tmp, 'linked.tar.gz')], false)
  } catch (err) {
    if (err.code !== 'EPERM') throw err
    console.log('Skipped symlink fixture (permission denied)')
  }
  console.log('archive round-trip, collision, failure and source preservation OK')
} finally {
  assert.equal(dirname(tmp), parent)
  assert(basename(tmp).startsWith('archive-test-'))
  rmSync(tmp, { recursive: true })
}
