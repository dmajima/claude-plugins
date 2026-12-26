// 参考資料の検査用の文字列が、配布物のどこにも引用されていないこと。全文の全ての位置を照らすので、1 件で 1 分を超えることがある。
import { describe, test } from 'node:test'
import { groups, selftest, skip } from './place.mjs'

describe('anaguma 同梱の自己試験（引用の検査）', { skip, concurrency: true }, () => {
  for (const [title, pattern] of Object.entries(groups.quotes)) test(title, t => selftest(t, pattern))
})
