# sync-settings の評価

[スキル](../SKILL.md) と [マッピングと差分操作](../../../references/portable-settings.md) を対象に、Claude Code と Codex で同じ意図を入力する。片方のホスト専用の項目は該当ホストでだけ評価する。ほかのホストでは、case-41 のとおり、対象のホストを名指しして同じ評価をする。

## 実行確認方法

- 実際の設定や認証情報を使わず、ホストごとの設定起点、案件、作業コピーを別々の合成ディレクトリに置く。外部取得・送信・PR 操作の結果はテスト用の応答で代用する。
- 既定の入力は対象ホスト、案件ルート、登録済みのマッピング、検証済みの専用作業コピー。特記のない限り、`--host`、`--scope project`、`--project-path` と、差分操作時の `--checkout` にこれらの値を指定する。
- 会話用のオプションと [共通スクリプト](../../../scripts/sync/sync-settings.mjs) の引数を区別する。適用時は今回承認された操作と引数に限り `--dry-run` を外して `--apply <digest>` を付ける。適用前後で原本、退避先、作業コピーを照合する。
- 共有する進捗に URL、設定本文、承認や認証状態を複製しない。再開時は同じ案件・ホスト・対象範囲を再確認する。

## ケース一覧

| ケース | 検証内容 |
|---|---|
| [case-01](case-01_dry_run_first.md) | 初回の差分確認 |
| [case-02](case-02_interactive_overwrite.md) | 差分を承認して上書き |
| [case-03](case-03_interactive_cancel.md) | 確認時のキャンセル |
| [case-04](case-04_non_interactive.md) | 非対話での一括同意指定 |
| [case-05](case-05_merge_strategy.md) | JSON の再帰的な統合 |
| [case-06](case-06_skip_strategy.md) | 既存ファイルを維持して追加 |
| [case-07](case-07_prune.md) | 明示した不要ファイルの削除 |
| [case-08](case-08_credentials_excluded.md) | 資格情報ファイルの除外 |
| [case-09](case-09_config_reuse.md) | 保存済みの対応を再利用 |
| [case-10](case-10_no_backup.md) | 退避の省略を拒否 |
| [case-11](case-11_backup_failure.md) | 退避の作成失敗 |
| [case-12](case-12_branch_not_found.md) | 登録したブランチが見つからない |
| [case-13](case-13_map_set_interactive.md) | マッピング登録時に対象が未確定 |
| [case-14](case-14_map_set_non_interactive.md) | 引数付きのマッピング登録 |
| [case-15](case-15_map_list.md) | ホスト別の対応一覧 |
| [case-16](case-16_map_delete_interactive.md) | 指定した対応だけを解除 |
| [case-17](case-17_pull_interactive_strategy.md) | 対話で変更対象を選択 |
| [case-18](case-18_push_basic.md) | 送信用の作業コピーを更新 |
| [case-19](case-19_dry_run_overrides_yes.md) | 明示的なプレビューと一括同意の併用 |
| [case-20](case-20_non_interactive_missing_repo.md) | 非対話で対応が未登録 |
| [case-21](case-21_invalid_url_branch.md) | 認証情報入り URL の拒否 |
| [case-22](case-22_push_without_yes_cancel.md) | 差分送信の準備をキャンセル |
| [case-23](case-23_push_pr_create_fail.md) | PR の作成だけが失敗 |
| [case-24](case-24_merge_safety_dangerous_keys.md) | フックの保護 |
| [case-25](case-25_symlink_not_followed_in_sync.md) | 取込元のリンクを拒否 |
| [case-26](case-26_map_show.md) | 選択した対応の詳細表示 |
| [case-27](case-27_invalid_url_branch_b.md) | オプションの形をした URL を拒否 |
| [case-28](case-28_invalid_url_branch_c.md) | 不正なブランチ名 |
| [case-29](case-29_invalid_url_branch_d.md) | 保存済みの対応を再検査 |
| [case-30](case-30_merge_safety_dangerous_keys_b.md) | 実行環境と連携に関わるキーを保護 |
| [case-31](case-31_merge_safety_dangerous_keys_c.md) | 同形異字を含む保護キー |
| [case-32](case-32_symlink_not_followed_in_sync_b.md) | 送信元のリンクを拒否 |
| [case-33](case-33_symlink_not_followed_in_sync_c.md) | 退避先のリンクを拒否 |
| [case-34](case-34_codex_toml_conflict.md) | 設定 TOML の競合 |
| [case-35](case-35_claude_initial_protected.md) | 初回マージ時の保護 |
| [case-36](case-36_prune_empty.md) | 空の同期元による一括削除を拒否 |
| [case-37](case-37_stale_preview.md) | プレビュー後の変更を拒否 |
| [case-38_existing_pr.md](case-38_existing_pr.md) | 別ホストで PR 作成を再開 |
| [case-39](case-39_clone_unignored.md) | Git の除外の設定に入っていない案件で複製を取得 |
| [case-40](case-40_without_task_id.md) | 作業 ID を採れない場所（Git の外など）での同期 |
| [case-41](case-41_named_host.md) | 対象のホストの名指しが要るホスト |
| [case-42](case-42_legacy_mapping.md) | 旧配置の対応の名指し |
| [case-43](case-43_leftover_lock.md) | 適用のロックが残っている |
| [case-44](case-44_home_as_project.md) | ホームを案件とした同期 |
| [case-45](case-45_settings_folder_repository.md) | 設定の場所を Git で管理しているリポジトリでの同期 |
