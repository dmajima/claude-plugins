// 画面の試験が、守りを 1 つ外した写しを見つけること。時間がかかるので、8 つのファイルに分けて並べる（このファイルは 4 つ目）。
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { weakened } from './screens-cases.mjs'

test('守りを 1 つ外した写しを、画面の試験が見つける（4/8）', async () => assert.match(await weakened([4, 8]), /^[1-9]\d* of [1-9]\d+$/))
