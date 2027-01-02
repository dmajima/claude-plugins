// 画面の試験: 保存のあとの変化。画面の台帳・管理欄・検査・操作（screens.mjs と screens/）。期待の根拠は references/screen-spec.md。
import { test } from 'node:test'
import * as cases from './screens-cases.mjs'

test('版を保存したあとに、共有のファイル・設計書・モック・画像が変わる', () => cases.sharedRules())
