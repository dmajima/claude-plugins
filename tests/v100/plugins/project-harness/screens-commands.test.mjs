// 画面の試験: 操作。画面の台帳・管理欄・検査・操作（screens.mjs と screens/）。期待の根拠は references/screen-spec.md。
import { test } from 'node:test'
import * as cases from './screens-cases.mjs'

test('操作: プレビューと適用、2.0 から 2.1、モックと撮影の記録、2 回目は変更なし', () => cases.commandRules())
