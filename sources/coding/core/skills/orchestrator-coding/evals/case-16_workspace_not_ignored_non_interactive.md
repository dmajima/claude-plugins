# Case 16: 作業領域が除外の設定に入っていない（非対話）

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | 「一覧の並べ替えを実装して --non-interactive」 |
| 引数 | なし |
| フラグ | `--non-interactive` |
| 既存状態 | case-15 と同じ |

## 期待動作

### Phase 1: Intake
- `.gitignore` に行を足すかを尋ねない。`--gitignore` を渡さずに採番し、続ける

### Phase 6: Report
- 作業領域が除外の設定に入っていないことを、報告に書く

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| ユーザへの確認 | 0 回 |
| `.gitignore` | 変わらない |
| 生成ファイル | 作業領域と成果物。`implementation-report.md` に、除外の設定に入っていないことがある |
| 終了状態 | 成功。未除外を理由に中断しない |

## 分岐の根拠

`references/work.md` の 1 節。非対話では、尋ねずに、足さないで続ける。

## 関連ケース

- [case-15](case-15_workspace_not_ignored.md)（対話の場合）
- [case-07](case-07_non_interactive.md)（非対話の全体の動き）
