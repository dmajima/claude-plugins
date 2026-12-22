import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { join } from 'node:path'
import test from 'node:test'

// Omit task and host so a broken guard cannot make a real request.
// CI must reject the mode before task validation or writes.
for (const [file, mode] of [['live/measure.mjs', '--live'], ['paired/run.mjs', 'live']]) {
  for (const [flag, value] of [['GITHUB_ACTIONS', 'true'], ['CI', 'true'], ['CI', '1']]) {
    test(file + ' rejects ' + mode + ' with ' + flag + '=' + value, () => {
      const env = { ...process.env }
      delete env.CI
      delete env.GITHUB_ACTIONS
      env[flag] = value
      const result = spawnSync(process.execPath, [join(import.meta.dirname, file), mode], {
        env, encoding: 'utf8', timeout: 15000, windowsHide: true
      })
      assert.ifError(result.error)
      assert.equal(result.status, 1)
      assert.match(result.stderr, /Error: Live model tests must run locally, outside CI/)
    })
  }
}
