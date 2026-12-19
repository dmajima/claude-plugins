# マーケットプレイス README の同期

対象はリポジトリ直下の `README.md`。登録済みプラグインの版と導入コマンドを [共通の生成手順](../../../references/native.md) に従って確認する。新規掲載には `register`、掲載解除には `unregister` を使う。公開や利用者設定の変更は行わない。

## 同期対象

| ホスト | カタログ | 版 | 導入コマンド |
|---|---|---|---|
| Claude Code | `.claude-plugin/marketplace.json` | `.claude-plugin/plugin.json` | `/plugin install {name}@{market}` |
| Codex | `.agents/plugins/marketplace.json` | `.codex-plugin/plugin.json` | `codex plugin add {name}@{market}` |

## 掲載解除

[操作詳細のモード D](operations.md) に従い、掲載済みの状態から `unregister` を実行する。各ホストの表の名前・版・導入コマンドを照合し、選択したホストの登録と該当行だけを同時に外す。最終行を外しても見出しと列名は残し、表の外の例、他方の表、本体を保持する。掲載行が未登録、重複、欠落している場合は処理を止める。解除後に `sync-readme` で解除済みの名前を指定しない。

## 登録済みプラグインの同期手順

1. 対象ホストのカタログを読み、登録済みの名前とローカルソース `./plugins/{name}` を照合する。対象を絞らない場合は各カタログの掲載順で処理する。
2. `## Claude Code プラグイン一覧`（旧 `## プラグイン一覧`）または `## Codex プラグイン一覧` の表を確認する。各行はプラグイン名、説明、版、導入コマンドの 4 列。ホストと登録名に対応する導入コマンドで行を特定する。
3. 登録済みの組み合わせごとに `node "$TOOL" sync-readme --root "$ROOT" --host "$HOST" --name "$NAME"` を実行する。両方に掲載済みの同名プラグインだけ `--host both` を使える。プレビューを確認し、依頼された変更にのみ `--apply` を指定する。
4. Claude 用の説明変更を明示された場合だけ、変更したカタログの description と同じ値を `--host claude` の `sync-readme` に `--description "新しい説明"` で渡す。他方の表や別行に変更がないことを確認する。通常は説明文、前置き、他方の表、導入・更新・ライセンスの各節を保持する。新規行は対応する表の名前順の位置に追加する。初回の表はホスト別の見出しで作成する。空の表や独自の見出しで表が重複しそうな場合は先に既存の構成を確認する。
5. `check.mjs` で掲載数、版、パス、導入コマンドを照合する。重複、未登録、JSON の破損、手編集で列が異なる行、古い導入コマンドは対象を報告して停止する。既存行を無断削除しない。

Claude Code 用の導入・更新案内が不足する場合は [テンプレート](../../../references/templates/marketplace/README.md) を参照して補完案を示す。
