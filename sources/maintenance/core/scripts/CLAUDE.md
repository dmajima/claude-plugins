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
| [git.mjs](lib/git.mjs) | 上の処理が使う、Git への問い合わせ |
| [_shared/work/work.mjs](_shared/work/work.mjs) | 作業 ID の採番、再開、進捗の更新。使い方は [手順](_shared/work/guide.md) |

## 利用ルール

プレビューを照合し、適用先と承認を確認する。整理対象の作業は削除しない。 [プラグインの共通原則](../references/CLAUDE.md) を確認する。`_shared/` は生成した配布物の中だけにあり、`cleanup/` の 2 つと `codex-update.mjs` も、案件の確認（追跡済み・リンク・除外の設定）と状態の読み方に、これを使う。
