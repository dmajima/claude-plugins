# Case 26: 事後の確認（B30）が差分ありを返す

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | "/anaguma:audit <対象の絶対パス>" |
| 引数 | Skill の args = `audit <対象の絶対パス>` |
| フラグ | なし |
| 既存状態 | case-01 と同じ。診断の間に、利用者が別のエディタで対象のファイルを 1 つ書き換えた |

## 期待動作

### Phase 1: 報告書まで

- case-01 の Phase 1〜4 と、Phase 5 の audit-report から戻るまで同じ

### Phase 2: 事後の確認

- B30 が終了コード 12 で返る（display の 1 行目が、対象の不変は差分ありである旨で、変わったファイルの行が続く）
- display をそのまま出す。「異常なし」「差分 0」と言い換えない。原因の推測（だれが書き換えたか）を足さない
- 変わったファイルを開かない・元に戻さない（対象を変えない）

### Phase 3: 終了

- B30 の終了コードによらず B31 を実行し、display をそのまま出して終える。B30 を 2 回実行しない

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | 台帳・報告書（B28 は済んでいる。対象の `.agent/.local/plugins/anaguma/` の下の報告書は、B30 の差分に数えない）。モデルは対象の中に何も書かない |
| 標準出力（要約） | B30 の差分ありの display と B31 の display（どちらも逐語） |
| 終了状態 | 終了（B30 の終了コード 12・B31 の終了コード 0） |

## 変種

| 変種 | 期待動作 |
|---|---|
| B30 が検査不能（事前の記録が無い・壊れている・件数か時間の上限） | 本体と同じ。「差分 0」と書かない |

## 分岐の根拠

このケースが分岐するトリガーは、B30 の終了コード = 12（data.result が changed）である。終了コード 12 は検査不能と対象の変化を表し、display をそのまま出して「異常なし」と言い換えない（references/envelope.md の 2 章）。B30 の display をそのまま出した後は、B30 の終了コードによらず B31 に進む（同じ 2 章の「終える前の事後の確認」）。

## 関連ケース

- `case-01_audit_self_interactive.md`（B30 が差分 0）
- `case-25_snapshot_not_recorded.md`（開始前の記録の B06 が検査不能）
- 関連する試験: `test_tree_guard.Envelopes.test_b30_changed_exit_12`, `test_tree_guard.Envelopes.test_b30_without_before`, `test_tree_guard.Envelopes.test_b30_before_tampered`, `test_tree_guard.Mutations.test_ac01_mutation_rows`
  - `test_tree_guard.Envelopes.test_b30_changed_exit_12`: 事前の記録の後に対象を変えると、B30 は終了コード 12 の差分ありで、変わったファイルを示す
  - `test_tree_guard.Envelopes.test_b30_without_before`: 事前の記録が無い B30 は検査不能で、「差分 0」と書かない（変種）
  - `test_tree_guard.Envelopes.test_b30_before_tampered`: 書き換えられた事前の記録は使わず、検査不能（変種）
  - `test_tree_guard.Mutations.test_ac01_mutation_rows`: 対象の変化の種類ごとの差分ありと、記録の外の変化の差分 0
