# Evals: bridge-pull

このディレクトリは `bridge-pull` の受領版の照合の分岐を記述する。隔離した Git ルートの合成ファイルだけを使い、外部には接続しない。

## ケース一覧

| ケース | 内容 | 主な分岐根拠 |
|-------|-----|-------------|
| [case-02_ambiguous_direction.md](case-02_ambiguous_direction.md) | 「同期して」など方向が読み取れない発話。操作の前に確認する | 対象と方向が不明瞭 |
| [case-08_handoff_mismatch.md](case-08_handoff_mismatch.md) | 受領時の版不一致 | 期待ハッシュと保存版が一致しない |
| [case-09_local_verify.md](case-09_local_verify.md) | 別ホストでローカルの受領版を検証し、モックの変更を報告する | 保存版は一致、正本のみ変更 |
| [case-10_ambiguous_batch.md](case-10_ambiguous_batch.md) | 非対話で方向不明 | 未確定の方向と再開に必要な入力の一覧 |

## 中心的な不変条件

1. 対象と方向が曖昧なまま操作しない（case-02、case-10）
2. 受け取っただけで正本を上書きしない（case-09）
3. 期待ハッシュが一致しなければ受領を停止する（case-08）

## 実行確認方法

隔離した Git ルートで各ケースの「入力」を使い、「期待動作」「期待出力」を確認する。進捗、正本、保存版が実行前後で変わらないことも確認する。
