# マーケットプレイス README の同期

対象はリポジトリ直下の `README.md`。登録済みプラグインの版と導入コマンドを [共通の生成手順](../../../references/native.md) に従って確認する。新規掲載には `register`、掲載解除には `unregister` を使う。公開や利用者設定の変更は行わない。

## 同期対象

| ホスト | カタログ | 版 | 導入コマンド |
|---|---|---|---|
| Claude Code | `.claude-plugin/marketplace.json` | `.claude-plugin/plugin.json` | `/plugin install {name}@{market}` |
| Codex | `.agents/plugins/marketplace.json` | `.codex-plugin/plugin.json` | `codex plugin add {name}@{market}` |

## 両ホストの共通表

`## プラグイン一覧` に次の6列を用意する。各プラグインは1行とし、版は両マニフェストで一致させる。

| プラグイン | 説明 | バージョン | Codex CLI での導入 | Claude Code での導入 | 備考 |
|---|---|---|---|---|---|
| `example` | 仕様書の確認 | 0.1.0 | `codex plugin add example@sample-codex-plugins` | `/plugin install example@sample-claude-plugins` | 利用手順を参照 |

片側だけに掲載する場合は未掲載側のコマンドを `—` とする。掲載数はホストごとにコマンドのある行を数える。再登録は同じ行にコマンドを戻す。新規行の備考は `—` で始め、必要な使い方や制限を追記する。

## 掲載解除

[操作詳細のモード D](operations.md) に従う。`unregister` は指定したホストの登録とコマンドを外す。もう一方に掲載がある間は説明、版、備考とそのホストのコマンドを保持する。最後の掲載を外したときだけ行を削除する。プラグイン本体、表の見出しや列名、表の外の例は保持する。

## 登録済みプラグインの同期手順

1. カタログの名前とローカルソース `./plugins/{name}` を照合する。共通表はどちらのホストの操作でも両列を検査する。
2. `node "$TOOL" sync-readme --root "$ROOT" --host "$HOST" --name "$NAME"` でプレビューし、依頼された変更だけに `--apply` を指定する。両方に掲載済みの同名プラグインには `--host both` を使える。
3. 通常は版だけを更新する。説明変更を明示された場合に限り、Claude 用カタログの description と同じ値を `--host claude` と `--description` で指定する。共通表では説明と版の変更が両ホストの表示に反映される。
4. `check.mjs` で掲載数、版、パス、導入コマンドを照合する。重複、未登録、欠落、列の不一致や壊れた JSON は修正するまで停止する。

従来の `## Claude Code プラグイン一覧`（旧 `## プラグイン一覧`）と `## Codex プラグイン一覧` の4列表も引き続き扱える。既存の形式を維持し、表のない新規カタログには従来のホスト別表を生成する。Claude Code 用の案内は [テンプレート](../../../references/templates/marketplace/README.md) を参照。
