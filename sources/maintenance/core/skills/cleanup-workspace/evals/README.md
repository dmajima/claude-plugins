# cleanup-workspace の検証

隔離したサンプルプロジェクトとダミーの進捗だけで確認する。どのホストでも同じ結果になる。実案件、利用者設定、実認証情報には触れない。旧配置の設定の名指し（case-28）は、ホームを一時の場所に向けて、読み書きしないことを確かめる。

対象は [共通の整理手順](../../../references/cleanup-preview.md) の Node.js スクリプト。CLI の各例では `--root` にサンプルプロジェクトの絶対パスを指定する。成功時は `dryRun: true`、失敗時は候補出力なし、閾値の変更（case-22・25・30）のほかは、ファイル一覧・内容・更新時刻が不変であることを確認する。

## ケース一覧

| ケース | 検証内容 |
|---|---|
| [case-01](case-01_dry_run.md) | ドライランで候補表示 |
| [case-02](case-02_interactive_approve.md) | 削除の明示承認 |
| [case-03](case-03_interactive_cancel.md) | 確認の取り消し |
| [case-04](case-04_non_interactive.md) | 自動削除の拒否 |
| [case-05](case-05_scope_global.md) | ホーム探索の拒否 |
| [case-06](case-06_keep_recent.md) | 追加保持件数 |
| [case-07](case-07_no_candidates.md) | 作業領域なし |
| [case-08](case-08_validation_fail.md) | 不正な名前と数値 |
| [case-09](case-09_active_session.md) | 直近の更新と進行中 |
| [case-10](case-10_include_tmp.md) | 一時ファイル探索の拒否 |
| [case-11](case-11_dry_run_overrides_yes.md) | フラグ混在の拒否 |
| [case-12](case-12_symlink_skipped.md) | リンク・ジャンクション |
| [case-13](case-13_config_show.md) | 旧設定の読み取り拒否 |
| [case-14](case-14_config_set.md) | 設定保存の拒否 |
| [case-15](case-15_progress_md_fallback.md) | 進捗が欠落・不明 |
| [case-16](case-16_config_interactive_mode.md) | 対話での条件指定 |
| [case-17](case-17_scope_project.md) | 対象プロジェクトの明示 |
| [case-18](case-18_scope_both_dedup.md) | 複数スコープの拒否 |
| [case-19](case-19_partial_delete_failure.md) | 一部の進捗が不正 |
| [case-20](case-20_shared_preview.md) | 共通作業領域の整理候補 |
| [case-21_config_stale.md](case-21_config_stale.md) | 整理設定の競合 |
| [case-22_config_apply.md](case-22_config_apply.md) | 整理の閾値だけ変更 |
| [case-23_unsafe_workspace.md](case-23_unsafe_workspace.md) | 作業領域の実体が不正 |
| [case-24](case-24_show_unignored.md) | Git の除外の設定に入っていない案件で、閾値を表示 |
| [case-25](case-25_change_unignored.md) | Git の除外の設定に入っていない案件で、閾値を変更 |
| [case-26](case-26_shared_records.md) | 作業 ID の手順が書いた進捗とロック |
| [case-27](case-27_tracked_area.md) | 追跡済みの作業領域での閾値操作 |
| [case-28](case-28_legacy_config.md) | 旧配置の整理設定の名指し |
| [case-29](case-29_leftover_lock.md) | 閾値の変更のロックが残っている |
| [case-30](case-30_without_task_id.md) | 作業 ID を採れない場所（Git の外など）での候補と閾値 |
