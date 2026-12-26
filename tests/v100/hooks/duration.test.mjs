// 所要時間。ホストは 15 秒で打ち切る。この木のルートを対象にして、3 つの入口がそれぞれ 5 秒以内に終わること。
import { cpSync, existsSync } from 'node:fs'
import { join } from 'node:path'
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { editing, fresh, gitIn, hook, hosts, patch, Repository, root, shell, stopping, ways } from './lib.mjs'

const limit = 5000

// この木が Git の作業ツリーでなければ（写した先で試すとき）、同じ内容のリポジトリを作って対象にする。
function target() {
  try { if (gitIn(root, 'rev-parse', '--show-toplevel')) return root } catch { /* 下で作る */ }
  const copy = fresh('この木の写し')
  for (const folder of ['sources', 'client-adapters', 'distributions', 'plugins', 'tests']) if (existsSync(join(root, folder))) cpSync(join(root, folder), join(copy, folder), { recursive: true })
  return new Repository(copy, { 'README.md': 'x\n' }).root
}

test('V100-08 この木のルートを対象にして、3 つの入口がそれぞれ 5 秒以内に終わる', async t => {
  const cwd = target()
  const path = join(cwd, 'sources/extension-toolkit/core/plugin.json')
  for (const host of hosts) {
    const inputs = {
      'edit-advice': host === 'claude' ? editing.claude(cwd, path) : editing.codex(cwd, patch('*** Update File: sources/extension-toolkit/core/plugin.json', '@@', '-a', '+b')),
      'commit-check': shell(cwd, 'git commit -am x'),
      'stop-check': stopping(cwd)
    }
    for (const way of ways) {
      for (const [feature, input] of Object.entries(inputs)) {
        const start = performance.now()
        const { stderr } = await hook(host, feature, input, { way })
        const took = Math.round(performance.now() - start)
        t.diagnostic(`${host} ${way} ${feature} ${took} ms ${stderr.trim()}`)
        assert.ok(took < limit, `${host} ${way} ${feature} に ${took} ms かかった`)
        assert.doesNotMatch(stderr, /TIME_LIMIT|FAILED|MISSING|NOT_TARGET/) // 調べずに終わったのでないこと
      }
    }
  }
})
