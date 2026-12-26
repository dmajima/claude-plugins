// 同梱の自己試験のうち、フックの分。配布物の中の試験を、そのまま動かす。判定の網羅は、ここで動かす試験にある。
// 通しの試験（hooks/tests/test_hooks.sh）は、1 行ごとに本番の入口を起こすので、Windows では 5 分ほどかかる。
import assert from 'node:assert/strict'
import { readdirSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { describe, test } from 'node:test'
import { launch, temporary, windows } from '../../support/repo.mjs'
import { bash, covers, isolated, plugin, python, selftest, skip, slashed } from './place.mjs'

const groups = {
  '許可名と文の一致・python の段の判定・締め切り・所要時間を測る道具': 'test_hooks_[a-m]*.py',
  'Node.js の段と python の段の突き合わせ・パスの欄・記録の見本・実行 ID の束縛': 'test_hooks_[pqrw]*.py',
  '封印と /clear の持ち越し・残った封印の知らせと release': 'test_hooks_s*.py',
  'フックの死と、フックの環境の PATH（診断の流れの中で）': 'test_l2_hook_*.py'
}

describe('anaguma 同梱の自己試験（フック）', { skip, concurrency: 2 }, () => {
  test('フックの試験を、1 つも落とさずに 1 回ずつ動かす', () => {
    const names = readdirSync(join(plugin, 'scripts/tests')).filter(name => /^test_(?:hooks|l2_hook)_.*\.py$/.test(name))
    assert.ok(names.length > 10, `試験が少なすぎる: ${names.length}`)
    for (const name of names) assert.equal(Object.values(groups).filter(pattern => covers(pattern, name)).length, 1, name)
  })

  test('入口からの通し', async t => {
    const home = temporary(t, 'v100-anaguma-')
    // Git の bin/bash.exe は、端末と同じく、PATH に Git の命令の場所を足してから起こす。
    const shell = windows ? resolve(bash, '../../../bin/bash.exe') : bash
    // 自己試験の入口（bb.sh）と同じく、Git Bash の綴りの変換を止めて起こす。
    const { code, stdout, stderr } = await launch(shell, [slashed(join(plugin, 'scripts/hooks/tests/test_hooks.sh')), slashed(python)], { cwd: home, env: { ...isolated(home), MSYS_NO_PATHCONV: '1' } })
    const counts = /^test_hooks\.sh: 成功 (\d+)・失敗 (\d+)・未実施 (\d+)・参考 (\d+)$/m.exec(stdout)?.slice(1).map(Number)
    const wrong = stdout.split('\n').filter(line => /^(?:NG|未実施) /.test(line)).join('\n')
    assert.ok(counts, `${stdout.slice(-2000)}\n${stderr.slice(-2000)}`)
    assert.deepEqual({ code, failed: counts[1], missing: counts[2] }, { code: 0, failed: 0, missing: 0 }, wrong)
    assert.ok(counts[0] > 900, `動いた行が少なすぎる: ${counts[0]}`)
    t.diagnostic(`成功 ${counts[0]} 行、この環境では確かめられない ${counts[3]} 行`)
  })

  for (const [title, pattern] of Object.entries(groups)) test(title, t => selftest(t, pattern))
})
