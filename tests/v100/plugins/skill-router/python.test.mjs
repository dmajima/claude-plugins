// 同梱の Python（索引・採点・埋め込み・環境の管理）の単体試験を、配布物に対して動かす。
// 試験（core/scripts/tests/）と評価例（evals/）は配布物に入らないので、写しに足して動かす。標準ライブラリだけで完走する。
import assert from 'node:assert/strict'
import { cpSync, mkdirSync, readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { test } from 'node:test'
import { distributionOf } from '../../support/fire.mjs'
import { launch, repository, temporary } from '../../support/repo.mjs'
import { name, python, withPython } from './support.mjs'

const source = join(repository, 'sources', name, 'core')
const files = readdirSync(join(source, 'scripts/tests')).filter(file => /^test_.*\.py$/.test(file)).sort()

for (const host of ['claude', 'codex']) {
  test(`V100-06 ${host} の配布物の Python が、単体試験 ${files.length} 本の全部に合格する`, withPython, async t => {
    const root = temporary(t, 'v100-python-')
    const copy = join(root, name), home = join(root, 'home')
    cpSync(distributionOf(name, host), copy, { recursive: true })
    cpSync(join(source, 'scripts/tests'), join(copy, 'scripts/tests'), { recursive: true })
    cpSync(join(source, 'skills', name, 'evals'), join(copy, 'skills', name, 'evals'), { recursive: true })
    mkdirSync(home)
    // 本物の設定と記録に触れさせない。Python の側はホームを環境変数から求め、設定の場所の変数は、試験が自分で決める。
    const unset = ['CLAUDE_CONFIG_DIR', 'CODEX_HOME', 'CLAUDE_PLUGIN_DATA', 'CLAUDE_PROJECT_DIR', 'SKILL_ROUTER_HOST'].map(key => [key, undefined])
    const env = { ...Object.fromEntries(unset), HOME: home, USERPROFILE: home, TMP: root, TEMP: root, TMPDIR: root }
    const tests = join(copy, 'scripts/tests')
    const { code, stderr } = await launch(python, ['-I', '-B', '-X', 'utf8', '-m', 'unittest', 'discover', '-v', '-s', tests, '-t', tests, '-p', 'test_*.py'], { cwd: root, env })
    assert.equal(code, 0, stderr.split('\n').filter(line => /^(?:ERROR|FAIL|FAILED|\w*Error)/.test(line)).slice(0, 20).join('\n') || stderr.slice(-3000))
    // 見つけそこねた試験が無いこと。
    const written = files.map(file => readFileSync(join(source, 'scripts/tests', file), 'utf8').match(/^\s+def test_/gm).length).reduce((sum, count) => sum + count, 0)
    assert.equal(Number(/^Ran (\d+) tests/m.exec(stderr)?.[1]), written)
    for (const file of files) assert.ok(stderr.includes(`(${file.slice(0, -3)}.`), `${file} が動いていない`)
    const reasons = [...stderr.matchAll(/\.\.\. skipped (['"])(.*)\1/g)].map(([, , reason]) => reason)
    t.diagnostic(`${written} 件のうち、飛ばしたもの ${reasons.length} 件: ${[...new Set(reasons)].map(reason => `${reason}（${reasons.filter(item => item === reason).length}）`).join('、') || '無し'}`)
  })
}
