// 案件に置かれたプログラムと、見えない文字の名前。
// 期待の根拠は references/sync-spec.md の 2.2・2.3・3 節と、scripts/CLAUDE.md の利用ルール。
import { test } from 'node:test'
import * as cases from './hostile-cases.mjs'
import { plugin } from './support/place.mjs'
import { windows } from '../../support/repo.mjs'

test('案件に置かれた git.exe を起こさない', { skip: !windows && 'Windows だけが、作業ディレクトリの実行ファイルを先に探す' }, () => cases.untouched(cases.program(), plugin))
test('見えない文字は、どの答えでも書き出す', () => cases.visible(cases.names(), plugin))
test('検証スクリプトも、同じ文字を置き換える', () => cases.sameUnseen(plugin))
