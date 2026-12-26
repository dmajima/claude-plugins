# maintenance/scripts の案内

## 目的

設定の同期・更新と完了作業の整理候補を確認する。

## ファイル一覧

| 参照先 | 内容 |
|---|---|
| [enabled-plugins.mjs](update/enabled-plugins.mjs) | 有効なプラグインを確認 |
| [cleanup-config.mjs](cleanup/cleanup-config.mjs) | 作業整理設定の確認と変更 |
| [cleanup-preview.mjs](cleanup/cleanup-preview.mjs) | 整理候補と除外理由の確認 |
| [codex-update.mjs](update/codex-update.mjs) | Codex で更新範囲を限定して実行 |
| [sync-settings.mjs](sync/sync-settings.mjs) | 同期設定と差分の確認・適用 |

## 利用ルール

プレビューを照合し、適用先と承認を確認する。整理対象の作業は削除しない。 [プラグインの共通原則](../references/CLAUDE.md) を確認する。
