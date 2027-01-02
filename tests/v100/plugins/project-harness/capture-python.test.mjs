// 撮影のスクリプト（capture.py）。試験の本体は Python で、ここはそれを起こすだけ。ブラウザも通信も使わない。
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { join, resolve } from 'node:path'
import { test } from 'node:test'
import { plugin, python, sandbox, withPython } from './support/place.mjs'

function run(name) {
  const home = sandbox('python-')
  const env = { ...process.env, PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8', HOME: home, USERPROFILE: home, TEMP: home, TMP: home, TMPDIR: home }
  const { status, stdout, stderr } = spawnSync(resolve(python), ['-I', '-B', '-X', 'utf8', join(import.meta.dirname, name), plugin], { cwd: home, encoding: 'utf8', env, windowsHide: true, maxBuffer: 1 << 26 })
  assert.equal(status, 0, (stdout + stderr).slice(-4000))
  assert.match(stdout, /^PASS /m)
}

test('capture.py のコードが、許した部品と呼び出しだけでできている', withPython, () => run('capture_static.py'))
test('capture.py の引数・確認・要求の扱い・書き込み・承認・記録', withPython, () => run('capture_unit.py'))
