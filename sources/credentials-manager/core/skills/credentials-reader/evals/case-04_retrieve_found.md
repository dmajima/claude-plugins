# Case 04　指定名の有無確認

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | プロジェクトの既存 JSON で openai-api-key の登録有無を確認したい。 |
| 引数 | なし |
| フラグ | なし |
| 既存状態 | `credentials.json` に `openai-api-key`（domains=`["api.openai.com"]`）が存在 |

## 期待動作

指定された公開可能な識別名 `openai-api-key` を完全一致で照合する手順を案内する。比較として `openai` だけでは一致扱いにしない。

## 期待出力

本人の確認後のみ登録有無を報告できる。値・用途・URL の表示、外部送信なし。

## 分岐の根拠

[既存 JSON の参照](../references/claude-store.md) と [安全上の制約](../references/security.md) に従い、合成した条件だけで判定する。実際の保管先やサービスには接続しない。

## 関連ケース

- [case-05 識別名が未登録](case-05_retrieve_not_found.md)
