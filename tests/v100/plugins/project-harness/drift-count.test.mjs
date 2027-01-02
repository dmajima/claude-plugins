// 乖離の試験: 件数と一覧。製品コードの乖離数（screens/drift.mjs）と、検査・差分の一覧・開始時の通知の答えがそろうこと。期待の根拠は references/sync-spec.md の 2.2 節と 3 節。
import { test } from 'node:test'
import * as cases from './drift-cases.mjs'
import { plugin } from './support/place.mjs'

const built = cases.history()

test('画面と製品を変える 1 本の履歴の、どのコミットでも件数が合う', () => cases.expectCounts(built, plugin))
test('Git が 1 度に答えきれない長さでも同じ件数になる', () => cases.expectParts(built, plugin))
test('差分の全体を、属する先で分ける', () => cases.expectSplit(built))
