// 画面の試験: 枝の統合。画面の台帳・管理欄・検査・操作（screens.mjs と screens/）。期待の根拠は references/screen-spec.md。
import { test } from 'node:test'
import * as cases from './screens-cases.mjs'
import { plugin } from './support/place.mjs'

test('枝の統合: 同じ画面を両側で記録すると競合する', () => cases.branchRules())
test('枝の統合: 値を 1 行ずつに整形していても競合する', () => cases.branchRules(plugin, true))
