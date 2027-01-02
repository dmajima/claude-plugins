// 乖離の試験: 枝とマージ。製品コードの乖離数（screens/drift.mjs）と、検査・差分の一覧・開始時の通知の答えがそろうこと。期待の根拠は references/sync-spec.md の 2.2 節と 3 節。
import { test } from 'node:test'
import * as cases from './drift-cases.mjs'

test('画面を登録していない案件では、Git の数えた件数のまま', () => cases.withoutScreens())
test('台帳を作って消した案件', () => cases.cameAndWent())
test('製品を元に戻すマージ', () => cases.turnedBack())
test('登録より前からの枝と、差分の一覧', () => cases.lateBranch())
test('製品を 2 回取り込む枝', () => cases.mergedAgain())
test('一時だけ登録した画面', () => cases.forAWhile())
test('台帳を消すマージ', () => cases.takenAway())
test('登録より前の枝が、画面を取り込む', () => cases.earlySide())
test('ハーネスだけの枝が、製品の変更を落とす', () => cases.dropped())
test('台帳が壊れたマージ', () => cases.brokenMerge())
