// 画面の試験: 修復。画面の台帳・管理欄・検査・操作（screens.mjs と screens/）。期待の根拠は references/screen-spec.md。
import { test } from 'node:test'
import * as cases from './screens-cases.mjs'

test('修復: 改名・移動・欠落、台帳の消失、候補', () => cases.repairRules())
