// 調査スクリプトを手動で動かすときの、作業フォルダの環境（共有の scripts/_shared/venv/）と、依存の一覧。
// 期待の根拠: 旧構成の tests/repair/setup.mjs の自分の分（ほかの担当の環境を使わず、消さない。引数の誤りでは何もしない）。
// 部品そのものの試験は tests/v100/setup/ にある。ここでは、このプラグインの配布物の中で動くことを見る。
import assert from 'node:assert/strict'
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { test } from 'node:test'
import { distributionOf, hosts } from '../../support/fire.mjs'
import { project } from '../../support/packaged.mjs'
import { launch, windows } from '../../support/repo.mjs'
import { bash, name, python, withPython } from './support.mjs'

const slashed = path => path.replaceAll('\\', '/')
const run = (host, script, args, options) => launch(bash, [slashed(join(distributionOf(name, host), 'scripts/_shared/venv', script + '_venv.sh')), ...args], options)
const refused = /このプラグインが作った環境でないので/

test('V100-14 ほかの担当が作った環境は、使わず、消さない。自分の環境だけを残し、承認のときだけ消す', async t => {
  for (const host of hosts) {
    const { root, folder } = project(t)
    const workspace = join(folder, 'workspace'), venv = join(workspace, '.venv'), marker = join(venv, '.agent-venv-owner'), config = join(venv, 'pyvenv.cfg')
    mkdirSync(venv, { recursive: true })
    writeFileSync(config, 'sample')
    const call = async (script, code, ...args) => {
      const result = await run(host, script, args, { cwd: root })
      assert.equal(result.code, code, `${host} ${script} ${args.join(' ')}: ${result.stderr || result.stdout}`)
      return result.stdout + result.stderr
    }
    const given = slashed(workspace)
    for (const value of [null, [name, join(workspace, 'other')], ['another-owner', venv]]) {
      if (value) writeFileSync(marker, JSON.stringify(value))
      for (const flags of [[], ['--install-existing']]) {
        assert.match(await call('setup', 1, '-WorkDir', given, ...flags), refused)
        assert.match(await call('teardown', 1, given, '--apply'), refused)
        assert.equal(readFileSync(config, 'utf8'), 'sample')
        assert.equal(existsSync(marker) ? readFileSync(marker, 'utf8') : null, value && JSON.stringify(value))
      }
    }
    // 塞がっているときは、自分の名前の置き場に作る。
    const scoped = join(workspace, name, 'workspace'), own = join(scoped, '.venv')
    mkdirSync(own, { recursive: true })
    writeFileSync(join(own, 'pyvenv.cfg'), 'scoped')
    writeFileSync(join(own, '.agent-venv-owner'), JSON.stringify([name, own]))
    assert.match(await call('setup', 0, slashed(scoped)), /既にある環境を残した/)
    await call('setup', 1, slashed(join(workspace, 'wrong/workspace')))
    await call('teardown', 0, slashed(scoped), '--apply')
    assert.ok(!existsSync(own) && existsSync(marker))
    // 自分のもの。見せるだけでは消さない。
    writeFileSync(marker, JSON.stringify([name, venv]))
    assert.match(await call('teardown', 0, given), /プレビュー/)
    await call('setup', 2, '-WorkDir')
    assert.match(await call('setup', 0, given), /既にある環境を残した/)
    assert.match(await call('setup', 1, given, '--install-existing', '-RequirementsPath', slashed(join(root, 'nonexistent'))), /依存の一覧が無い/)
    assert.equal(readFileSync(config, 'utf8'), 'sample')
    await call('teardown', 0, given, '--apply')
    assert.ok(!existsSync(venv) && existsSync(join(folder, 'progress.md')))
    // 作業 ID の形でない場所。
    const invalid = join(dirname(folder), '20261213_00_確認', 'workspace')
    mkdirSync(invalid, { recursive: true })
    writeFileSync(join(dirname(invalid), 'progress.md'), 'sample')
    await call('teardown', 1, slashed(invalid))
  }
})

test('V100-14 依存を入れずに作った環境で、標準ライブラリだけで足りる同梱のスクリプトが動く', withPython, async t => {
  const { root, folder } = project(t)
  const workspace = join(folder, 'workspace')
  mkdirSync(workspace)
  const env = { PATH: dirname(python) + (windows ? ';' : ':') + process.env.PATH }
  const made = await run('claude', 'setup', ['-WorkDir', slashed(workspace), '--no-packages'], { cwd: root, env })
  assert.equal(made.code, 0, made.stderr)
  const local = join(workspace, '.venv', windows ? 'Scripts/python.exe' : 'bin/python')
  // 評価例は配布物に入らないので、読み取りの結果は空になる。
  const plugin = distributionOf(name, 'claude')
  const { code, stdout, stderr } = await launch(local, ['-I', '-B', '-X', 'utf8', join(plugin, 'scripts/routing/parse_evals.py'), join(plugin, 'skills', name)], { cwd: root })
  assert.deepEqual([code, stdout.trim()], [0, '[]'], stderr)
  const done = await run('claude', 'teardown', ['-WorkDir', slashed(workspace), '--apply'], { cwd: root })
  assert.equal(done.code, 0, done.stderr)
  assert.ok(!existsSync(join(workspace, '.venv')))
})

test('V100-14 依存の一覧は、全ての行が版と SHA-256 を持ち、ソースからのビルドをさせず、両ホストで同じ', () => {
  const lists = hosts.map(host => readFileSync(join(distributionOf(name, host), 'scripts/setup/requirements.txt'), 'utf8'))
  assert.equal(lists[0], lists[1])
  const entries = lists[0].replaceAll('\r\n', '\n').replaceAll('\\\n', ' ').split('\n').map(line => line.trim()).filter(line => line && !line.startsWith('#'))
  const settings = entries.filter(line => line.startsWith('--'))
  assert.deepEqual(settings, ['--only-binary :all:'])
  for (const line of entries.filter(line => !settings.includes(line))) assert.match(line, /^[a-z0-9._-]+(?:\[[a-z,]+\])?==[^\s;]+(?:\s*;[^#]+?)?(?:\s+--hash=sha256:[0-9a-f]{64})+(?:\s+#.*)?$/i, line.slice(0, 80))
  for (const wanted of ['fastembed', 'numpy', 'onnxruntime']) assert.ok(entries.some(line => line.startsWith(wanted + '==')), wanted)
})
