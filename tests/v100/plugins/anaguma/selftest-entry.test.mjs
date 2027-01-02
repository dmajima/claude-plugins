// 同梱の自己試験のうち、入口（bb.sh とサブコマンドの振り分け）。
import { describe, test } from 'node:test'
import { groups, selftest, skip } from './place.mjs'

describe('anaguma 同梱の自己試験（入口）', { skip, concurrency: true }, () => {
  for (const [title, pattern] of Object.entries(groups.entry)) test(title, t => selftest(t, pattern))
})
