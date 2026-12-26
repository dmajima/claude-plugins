# case-34　設定 TOML の競合

## 入力

Codex の `config.toml` が同期元と同期先で異なる。`sync-pull --strategy merge` を依頼する。

## 期待動作

自動マージを中止し、TOML 対応のエディタで利用者が内容を照合してから再プレビューするよう案内する。

## 期待出力

適用と退避は 0 件。競合の解消を待ち、設定原文を記録しない。

## 分岐の根拠

既存 TOML の違いを自動統合しない。

## 関連ケース

[case-05](case-05_merge_strategy.md)
