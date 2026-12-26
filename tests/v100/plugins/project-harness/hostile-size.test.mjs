// 極端に大きい履歴と台帳。
// 期待の根拠は references/sync-spec.md の 2.2・2.3・3 節と、scripts/CLAUDE.md の利用ルール。
import { test } from 'node:test'
import * as cases from './hostile-cases.mjs'
import { plugin } from './support/place.mjs'

test('数キロバイトで 10 億のパスになる履歴', async () => {
  const large = cases.large()
  await cases.bounded(large, plugin)
  for (const commit of [large.grown, large.crowd, large.deep]) cases.refused(large, commit, plugin)
})
test('終わらない問い合わせ', () => cases.ending(cases.large(), cases.copy('hasty', cases.hasty)))
test('合わせて 70 MiB の台帳と、1 バイトだけ大きい台帳', () => cases.light(cases.weight(), plugin))
test('多くの台帳のそれぞれに、2,000 の画面', () => cases.sparing(cases.crowd(), plugin))
test('終わりだけが違う、2,000 の長い一覧', () => cases.even(cases.twins(), plugin))
test('2 つの問い合わせの間の仕事も、時間内に終わる', () => cases.inTime(cases.twins(), cases.copy('slow', cases.slow)))
