// 画面の試験: 競合と検証スクリプト。画面の台帳・管理欄・検査・操作（screens.mjs と screens/）。期待の根拠は references/screen-spec.md。
import { test } from 'node:test'
import * as cases from './screens-cases.mjs'

test('競合: 入力の変化、ほかの書き手、各ファイルでの中断、リンク、壊れた台帳', () => cases.conflictRules())
test('validate_harness.sh と harness.mjs が、初回コミットの前も同じことを言う', () => cases.validatorRules())
