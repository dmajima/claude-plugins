// 同梱の自己試験のうち、中核の部品（判定の表・記録・面・置き場所）と、在庫・依存の照会の解釈（応答は同梱の偽物）。
import { describe, test } from 'node:test'
import { groups, selftest, skip } from './place.mjs'

describe('anaguma 同梱の自己試験（中核）', { skip, concurrency: true }, () => {
  for (const [title, pattern] of Object.entries(groups.core)) test(title, t => selftest(t, pattern))
})
