# Case 38: 在庫（B15）が上限で止まった（LIMIT_EXCEEDED・承認の前）

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | "/anaguma:audit target=<対象の絶対パス>" |
| 引数 | Skill の args = `audit target=<対象の絶対パス>` |
| フラグ | なし（対話・権限モード auto） |
| 既存状態 | case-01 と同じ（自分または自社の資産）。対象は合成のファイルが 20,001 件ある大きなリポジトリで、在庫で数えるファイルの数が上限（20,000 件）を超える |

## 期待動作

### Phase 1: 範囲の確定まで

- case-01 と同じ（B01〜B06 → audit-scope の confirm〔「対象の区分」の質問 1 回〕→ `audit-scope confirm: 完了（区分 self）`）

### Phase 2: 在庫の上限で止まる

- B15（inventory scan）が終了コード 10・stop の code が LIMIT_EXCEEDED の封筒を返す（`next` は session end だけ）
- display の 3 要素とそれに続く在庫の行を逐語で出す。3 要素は次のとおり（影響の文の値はスクリプトが入れる）:
  - 「何が起きたか: 診断全体の上限（ファイル数・読んだバイト数・エージェントの起動数・再試行の数）を超えた」
  - 「影響: 在庫で数えるファイルの数が上限（20,000 件）を超えました。在庫は 20,000 件で打ち切り、残りは「未完了」です。新しい仕事の発行をやめて止めました。この実行の報告書は作られません」
  - 「次の手段: 診断の種類を分ける（areas=static など）か、対象を下位のフォルダにする（target= にそのフォルダの絶対パス）かで範囲を絞り、新しいセッションで再実行する」
- 依存の棚卸し（B18）・計画（B14）・「実行の承認」の質問・B16 に進まない。上限の値を変える方法・別の起動の形を足さない（上限はスクリプトの定数で、利用者は変えられない）

### Phase 3: 終える

- B06 の後なので、B30（tree verify）を 1 回実行し、続いて B31（session end）を実行する。それぞれの display を逐語で出して終える（references/envelope.md の 2 章）
- 在庫の「未完了」の部分を「異常なし」「該当なし」と書かない。総合判定の語を出さない

## 期待出力

| 項目 | 期待値 |
|---|---|
| AskUserQuestion | 1 回（「対象の区分」だけ。「実行の承認」は出さない） |
| B18・B14・B16・Agent・B28 | 0 回（報告書は作られない） |
| 標準出力（要約） | B15 の display（3 要素と在庫の行）の逐語と、B30・B31 の display の逐語 |
| 終了状態 | 停止（LIMIT_EXCEEDED） |

## 変種

| 変種 | 期待動作 |
|---|---|
| seed 走査で読むバイト数・在庫の作成の時間・seed の候補の数が上限を超えた | 影響の文の上限の種類と値だけが違い（例: 「seed 走査で読むバイト数が上限（…）を超えました」）、本体と同じく B30 → B31 で終える |

## 分岐の根拠

このケースが分岐するトリガーは、B15 の終了コード = 10（stop の code が LIMIT_EXCEEDED）である。上限を数えて在庫を「未完了」で打ち切るのはスクリプト（inventory scan）で、承認の前に止まるので計画も承認の質問も作らない。承認の後の B16 の上限（エージェントの起動の回数）は audit-static の evals の case-14 が扱う。

## 関連ケース

- `case-27_exit_code_stop.md`（B06 の後に 0 以外で止まったときの B30 → B31）
- 関連する試験: `test_inventory_scan.BudgetTable.test_ac54_rows`, `test_inventory_scan.MainB15.test_limit_exceeded_stops_with_exit_10`
  - `test_inventory_scan.MainB15.test_limit_exceeded_stops_with_exit_10`: 上限を超えた B15 は終了コード 10・LIMIT_EXCEEDED で、display の先頭が 3 要素、`next` が session end だけ、在庫は「未完了」
