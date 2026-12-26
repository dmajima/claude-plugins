// 同梱の検査（scripts/checks/）を、配布物の全体に当てる。README・索引・名前・固定文・出典・知識資産・隠し文字など。
import { describe, test } from 'node:test'
import { groups, selftest, skip } from './place.mjs'

describe('anaguma 同梱の自己試験（配布物の検査）', { skip, concurrency: true }, () => {
  for (const [title, pattern] of Object.entries(groups.checks)) test(title, t => selftest(t, pattern))
})
