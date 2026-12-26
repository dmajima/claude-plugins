// 画面の試験: 規則と検査。画面の台帳・管理欄・検査・操作（screens.mjs と screens/）。期待の根拠は references/screen-spec.md。
import { test } from 'node:test'
import * as cases from './screens-cases.mjs'
import { plugin } from './support/place.mjs'

test('台帳: 画面 ID、主仕様、書式、1 通りの書き方', () => cases.registryRules(plugin))
test('管理欄: 目印、改行、BOM、親の索引の行', () => cases.sectionRules(plugin))
test('検査: 変更を 1 つずつ、理由が複数、一覧、リンク、未登録のファイル', () => cases.inspectionRules(plugin))
test('上限: ほかの名前、大きさ、文字コード、長い行', () => cases.limitRules(plugin))
test('検査の code が、screen-spec.md の表と一致する', () => cases.documentedCodes())
