// 乖離の試験: 長い履歴。製品コードの乖離数（screens/drift.mjs）を、時間内に数え終えること。期待の根拠は references/sync-spec.md の 2.2 節と 3 節。
import { test } from 'node:test'
import * as cases from './drift-cases.mjs'

test('モックだけの長い履歴', () => cases.longHistory())
