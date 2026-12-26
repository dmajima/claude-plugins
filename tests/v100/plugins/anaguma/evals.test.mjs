// 評価例（evals/）は配布物に入らない。配布物の写しに、正本の評価例と、デモの検査の試験を足した場所で、同梱の検査を当てる。
// 評価例の安全に関わるケースが、実在する試験に結び付いていることと、評価例の文と値が配布物と同じ決まりを守ることを見る。
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { cpSync, readdirSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { describe, test } from 'node:test'
import { fileURLToPath } from 'node:url'
import { filesUnder, has, launch, repository, temporary } from '../../support/repo.mjs'
import { bash, isolated, plugin, python, selftest, skip, slashed } from './place.mjs'

const core = join(repository, 'sources/anaguma/core')
const here = join(dirname(fileURLToPath(import.meta.url)), 'evals')

// 配布物に評価例を足した場所。検査は読むだけなので、1 つを使い回す。
let staged
function stage() {
  if (staged) return staged
  const root = join(temporary(null, 'v100-anaguma-evals-'), 'anaguma')
  cpSync(plugin, root, { recursive: true })
  for (const name of readdirSync(join(core, 'skills'))) cpSync(join(core, 'skills', name, 'evals'), join(root, 'skills', name, 'evals'), { recursive: true })
  for (const name of readdirSync(here)) cpSync(join(here, name), join(root, 'scripts/tests', name))
  return staged = root
}

describe('anaguma 評価例', { concurrency: true }, () => {
  test('どのスキルにも評価例があり、デモのスクリプトの構文が正しい', () => {
    for (const name of readdirSync(join(core, 'skills'))) {
      assert.ok(has(core, `skills/${name}/evals/README.md`), name)
      assert.ok(filesUnder(join(core, 'skills', name, 'evals')).some(path => /^case-\d{2}_.*\.md$/.test(path)), name)
    }
    execFileSync(bash, ['-n', slashed(join(core, 'skills/orchestrator-audit/evals/demo.sh'))], { windowsHide: true })
  })

  test('安全に関わるケースが、実在する試験に結び付いている', { skip }, t => selftest(t, 'test_lint_traceability.py', stage()))
  test('デモの記録の照らしが、手順に外れた記録を見つける', { skip }, t => selftest(t, 'test_demo_verify.py', stage()))
  test('評価例の値が合成のもので、内部の番号と隠し文字と、対象の外の名前を含まない', { skip }, t => selftest(t, 'test_lint_[hinos]*.py', stage()))
  test('評価例の理由コードが、一覧にある', { skip }, t => selftest(t, 'test_lint_reason_codes.py', stage()))
  test('評価例に、持ち込まないと決めた内容が無い', { skip }, t => selftest(t, 'test_lint_[bc]*.py', stage()))

  test('評価例に、参考資料の検査用の文字列の引用が無い', { skip }, async t => {
    // 全文の全ての位置を照らすので、配布物を外し、評価例と一覧だけの場所に当てる（配布物の分は selftest-quotes が見る）。
    const root = join(temporary(t, 'v100-anaguma-quotes-'), 'anaguma')
    cpSync(join(plugin, 'references/provenance'), join(root, 'references/provenance'), { recursive: true })
    for (const name of readdirSync(join(core, 'skills'))) cpSync(join(core, 'skills', name, 'evals'), join(root, 'skills', name, 'evals'), { recursive: true })
    const code = 'import sys; sys.stdout.reconfigure(encoding="utf-8"); sys.path[:0] = [sys.argv[1]]\nfrom checks import classc, distribution\nsys.stdout.write("done\\n" + distribution.render(classc.check_teststrings(sys.argv[2])))'
    const result = await launch(python, ['-I', '-B', '-c', code, join(plugin, 'scripts'), root], { env: isolated(root) })
    assert.deepEqual([result.code, result.stdout.trim()], [0, 'done'], result.stderr)
  })
})
