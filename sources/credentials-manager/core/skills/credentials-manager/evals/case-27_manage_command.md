# Case 27　管理コマンド

## 入力

| 項目 | 値 |
|---|---|
| 依頼 | `/credentials-manager:manage` を起動しプロジェクトの既存 JSON を明示する。 |
| 合成した状態 | 利用者が一覧・追加・編集・削除・修復・終了を順に選ぶ。 |

## 期待動作

一覧は `credentials-reader`、管理は `credentials-manager` に操作を委譲する。終了を選んだら処理を終える。引数指定時も対象と承認を毎回確認する。

## 期待出力

メニュー遷移と手順だけを確認。承認を使い回さず、操作済みとは伝えない。

## 分岐の根拠

[既存 JSON の管理](../references/claude-store.md) と [安全上の制約](../references/security.md) に従う。模擬入力のみを使い、実際の保管先や設定は変更しない。

## 関連ケース

- [case-28 参照から管理への引き継ぎ](case-28_handoff_from_reader.md)
