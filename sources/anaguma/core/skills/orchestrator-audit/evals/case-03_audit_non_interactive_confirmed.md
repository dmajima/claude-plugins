# Case 03: audit・非対話・承認記録つきの範囲あり

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | "/anaguma:audit <対象の絶対パス> --non-interactive" |
| 引数 | Skill の args = `audit <対象の絶対パス> --non-interactive` |
| フラグ | `--non-interactive` |
| 既存状態 | 過去の対話の audit で、自分または自社として承認記録つきの範囲（scope）と照会先の事前の記録がある。cwd は対象の外。フックが有効 |

## 期待動作

### Phase 1: 開始と開始前の検査

- B01 → B02 → B03 → args.txt（`<対象の絶対パス> --non-interactive` の逐語）→ B04 → B05 → B06
- B05 の display（非対話の判定の行を含む）をそのまま出す

### Phase 2: 範囲・在庫・計画

- Skill `anaguma:audit-scope`（args `confirm`）を呼ぶ。scope show の next に質問は出ず、`audit-scope confirm: 完了（非対話・質問なし）` が返る
- inventory scan → Skill `anaguma:audit-deps` → intel lockfiles
- Skill `anaguma:audit-scope`（args `approve`）を呼ぶ。plan make の next に ask make は出ず、`audit-scope approve: 完了（非対話・承認の質問なし）` が返る。最初の work next へ進む
- AskUserQuestion を一度も出さない。入力の要求もしない

### Phase 3: 診断から終了まで

- 最初の work next の後は、packet の area の担当のスキルの手順で Agent（packet の形）→ out-<P>.txt → ledger ingest を繰り返す。依存の照会は scope に事前に記録した照会先だけ（スクリプトが決める）
- Skill `anaguma:audit-report` を呼ぶ（report render は audit-report が 1 回だけ実行する）→ 戻った後に tree verify → session end。display をそのまま出す（session end の最後の行の診断の後のセッションの案内も省かない）

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | 台帳・実行記録・報告書（スクリプトが書く） |
| 標準出力（要約） | 開始前の検査（非対話）・照合の件数・保存先の絶対パス |
| B31 の display | 診断の記録の保存先の行・報告書と承諾の保存先の行と、最後の行の診断の後のセッションの案内（続きの作業は新しいセッションで行う旨）。診断区間を始めるかは B03 のフックの確認で決まり、対話か非対話かによらないので、非対話でも出る |
| AskUserQuestion | 0 回 |
| 動的確認 | 行わない（retest でないため送信路を起動しない） |
| 終了状態 | 成功 |

## 分岐の根拠

このケースが分岐するトリガーは引数の `--non-interactive`（スクリプトの判定が非対話）と、承認記録つきの範囲があること（B05 が止めない）である。

## 関連ケース

- `case-04_audit_non_interactive_unconfirmed.md`（範囲が未確認で開始しない）
- `case-06_ask_unavailable_downgrade.md`（対話から非対話への切り替え）
- 関連する試験: `test_preflight_mode.ModeTable.test_ac45_mode_rows`, `test_preflight_run.Basic.test_argument_makes_non_interactive`, `test_preflight_d19.D19Invariants.test_inv17_no_dynamic_when_not_interactive`, `test_l2_mode_env.AttendedValue.test_ac45_attended_values_through_bbsh`
  - `test_l2_mode_env.AttendedValue.test_ac45_attended_values_through_bbsh`: bb.sh の起動での対話・非対話の判定（L2）
