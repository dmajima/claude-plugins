// 乖離の試験: 通知。製品コードの乖離数（screens/drift.mjs）と、検査・差分の一覧・開始時の通知の答えがそろうこと。期待の根拠は references/sync-spec.md の 2.2 節と 3 節。
import { test } from 'node:test'
import * as cases from './drift-cases.mjs'

test('検査と、2 つのホストの通知の答えが同じ', () => cases.notices())
test('数える処理が失敗しても、セッションを止めない', () => cases.failingCount())
