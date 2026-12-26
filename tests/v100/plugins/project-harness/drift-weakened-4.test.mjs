// 乖離数の試験が、規則を 1 つ外した写しを見つけること。写しごとに履歴を数え直すので時間がかかり、4 つのファイルに分けて並べる（このファイルは 4 つ目）。
import { test } from 'node:test'
import * as cases from './drift-cases.mjs'

const built = cases.history()
for (const [i, item] of cases.weakened.entries()) if (i % 4 === 3) test(`写し ${i + 1}（${item[0]}）`, () => cases.expectNoticed(built, item, i))
