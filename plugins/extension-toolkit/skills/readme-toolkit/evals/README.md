# Evals: readme-toolkit

`readme-toolkit` の動作分岐の期待挙動を例示する。

## ケース一覧

| ケース | 内容 | 主な分岐根拠 |
|-------|-----|-------------|
| case-01 | プラグイン README 新規作成 | プラグイン対象 + README 未存在 |
| case-02 | スキル README 更新 | スキル対象 + README 既存 |
| case-03 | 過去履歴除去 | 既存 README に履歴記載あり |
| case-04 | `--non-interactive` モード（自動抽出して書き戻し） | `--non-interactive` フラグ |
| case-05 | ADR-018 必須 4 要素欠落の自動補完 | プラグイン対象 + B/C/D 要素欠落 |
| [case-06_catalog_root.md](case-06_catalog_root.md) | ルートの掲載一覧 | marketplace-toolkit に対象と掲載先を引き継ぐ。 |

## 実行確認方法

各ケースは `readme-toolkit` の動作分岐を例示する仕様書である。実装側で本ケースを満たすか確認する手順:

1. ケースの「入力」を再現する状態（前提ファイル・フラグ）を整える
2. `readme-toolkit` を起動（自然言語フレーズ or `/extension readme`）
3. ケースの「期待動作」「期待出力」と実動作が一致することを確認
4. 不整合があれば指摘として記録
