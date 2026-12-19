import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { existsSync, mkdirSync, readFileSync, readdirSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import { basename, dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { repo, sandbox } from '../wave0/sandbox.mjs'

const [, , python, installed, bash] = process.argv
const program = installed ? join(installed, 'references/scripts/run/archive_evidence.sh')
  : fileURLToPath(new URL('../../plugins/deep-test/references/scripts/run/archive-evidence.mjs', import.meta.url))
// Windows runners may expose TEMP through an 8.3 alias. The archive tool
// deliberately rejects those paths, so build the fixture in the canonical work area.
const parent = join(repo, '.agent', '.local', 'work')
const tmp = sandbox('archive-test-')
const target = join(tmp, 'my-target')
const evidence = join(target, 'evidence')
const run = 'R20260601-090000'
const input = python ? join(evidence, run, '資料 🗂', 'ログ 🌏 1.txt')
  : join(evidence, run, process.platform === 'win32' ? 'log 1.txt' : 'ログ 1.txt')
const report = join(tmp, 'report.md')
function check(args, pass, interpreter = python) {
  const options = interpreter ? ['--python', interpreter] : []
  const r = spawnSync(bash || process.execPath, [program, ...options, ...args], { encoding: 'utf8', cwd: tmp })
  assert.ifError(r.error)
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
    check(['--run', run, target, path, report], true)
    const original = readFileSync(path)
    assert.equal(original.subarray(0, 2).toString('hex'), ext === 'zip' ? '504b' : '1f8b')
    check([target, path], false)
    assert.deepEqual(readFileSync(path), original)
    check([target, join(tmp, 'all.' + ext)], true)
    const failed = join(tmp, 'failed.' + ext)
    check(['--python', 'untrusted', target, failed], false)
    if (python && !installed) {
      const bin = dirname(python)
      check([target, failed], false, bin + '/../' + basename(bin) + '/' + basename(python))
    }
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
  console.log('archive round-trip, collision, failure and source preservation OK', python ? 'UTF-8' : 'native')
} finally {
  assert.equal(dirname(tmp), parent)
  assert(basename(tmp).startsWith('archive-test-'))
  rmSync(tmp, { recursive: true })
}
