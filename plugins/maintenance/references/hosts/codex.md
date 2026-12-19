# Codex の運用

## 更新

Node.js 22 以上で [codex-update.mjs](../scripts/update/codex-update.mjs) を使う。`codex plugin list --json` と `codex plugin marketplace list --json` から導入済みかつ有効な ID を選択する。`codex plugin marketplace upgrade <名前> --json` で Git カタログを更新し、`codex plugin add <ID> --json` で導入済みプラグインを再適用する。既定のホーム以外を使うときは明示された既存の Codex の設定ディレクトリ を維持する。

- `update-all` なら `node "<script>" --target all --dry-run`。特定市場だけなら `--marketplace <名前>` を指定し、さらに単一の導入済みプラグインを対象にする場合は `--plugin <名前>` を加える。単一の再試行ではカタログを更新しない。
- `update` は `node "<script>" --target current-project --root "<対象ルート>" --dry-run`。CLI 0.163.0 にプロジェクト単位の更新オプションはない。対象の `.agent/.local/` 内に明示的に分離している既存プロフィールに限る。Git 除外と未追跡を確認し、通常のホームや不明な範囲では停止する。カタログ更新はスキップする。
- 変更の許可を受けた場合のみ `--dry-run` を `--apply <digest>` に置き換えて同じ引数で実行する。識別子と導入状態を再検査し、対象が変化していれば停止する。
- カタログ更新失敗または同じ市場で 3 件の導入失敗後は、その市場の残りをスキップする。`Local` はローカルの配布元を更新しなかったこと、`Verified` は再適用結果と取得バージョンの照合成功を示す。全体の終了コード 2 は一部失敗。個別の再試行は再度プレビューと許可を必要とする。

## 設定同期

[共通手順](../portable-settings.md) のグローバルの起点は Codex の設定ディレクトリ または `~/.codex`。プロジェクトでは `AGENTS.md`、`.agents/skills/`、その他は `.codex` 以下の指定済み項目を使う。認証・トラストやセッションの自動移行はしない。
