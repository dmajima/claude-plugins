// 第三者が用意した履歴と、一部しか無い複製。何も取りに行かず、案件のプログラムを起こさず、仕事の量に上限がある。
// 期待の根拠は references/sync-spec.md の 2.2・2.3・3 節と、scripts/CLAUDE.md の利用ルール。
import { test } from 'node:test'
import * as cases from './hostile-cases.mjs'
import { plugin } from './support/place.mjs'

test('部分的な複製では、数えるか、理由を付けて断り、何も取りに行かない', () => cases.partial(cases.clones(), plugin))
test('部分的な複製で、利用者が取り寄せると答えがそろう', () => cases.fetched(cases.clones()))
test('取得先が命令になっていても、どのスクリプトと通知も、それを起こさない', () => cases.trapped(cases.snare(), plugin))
test('答えが間に合わない通知は、何も言わない', () => cases.late(cases.clones(), plugin))
