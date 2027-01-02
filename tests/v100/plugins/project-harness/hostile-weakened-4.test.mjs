// 守りを 1 つ外した写しを、敵対的な入力の試験が見つけること。大きい履歴を作り直すので時間がかかり、4 つのファイルに分けて並べる（このファイルは 4 つ目）。
// 期待の根拠は references/sync-spec.md の 2.2・2.3・3 節と、scripts/CLAUDE.md の利用ルール。
import { test } from 'node:test'
import * as cases from './hostile-cases.mjs'

for (const [i, item] of cases.weakened.entries()) if (i % 4 === 3) test(`写し ${i + 1}（${item[1][0]}）`, () => cases.expectNoticed(item, i))
