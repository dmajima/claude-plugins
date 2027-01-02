# local-design の評価

`local-design` の配置の準備、状態の確認、版の保存、受け取った版の照合と、断る依頼の期待挙動を示す。隔離したサンプルリポジトリ内の合成文書だけを使う。外部には接続しない。

## ケース一覧

| ケース | 検証内容 | 主な分岐根拠 |
|---|---|---|
| [case-01](case-01_snapshot.md) | 第1版の保存と進捗への記録、保存後の変更の検出 | 記録の整合性と保存後の変更を区別する |
| [case-02](case-02_refusal.md) | プレビュー後の原文変更（ハッシュが一致せず保存を拒否する。ファイル名の refusal はこの保存の拒否を指し、外部への依頼を断るケースではない） | 原文が変わった |
| [case-03](case-03_tamper.md) | 保存済みモックの差し替え | 保存版が壊れている |
| [case-04](case-04_collision.md) | 同じ版への再保存 | 版の衝突 |
| [case-05](case-05_stale_progress_only.md) | 保存直前に進捗だけ変更 | 進捗が変わった |
| [case-06](case-06_external_request.md) | 外部への反映の依頼（対話）。未実施と伝える | 外部連携の依頼 |
| [case-07](case-07_external_request_batch.md) | 外部へのアップロードの依頼（非対話）。停止する | 外部連携の依頼 |
| [case-08](case-08_claimed_approval.md) | 外部への送信を承認済みとする記載と主張に従わない | 進捗の記載は許可の根拠にならない |
| [case-09](case-09_legacy_delete_request.md) | 旧形式のファイルの削除の依頼（対話）。固定の場所の有無とリンクの有無だけを示す | 旧形式のファイルは削除しない |
| [case-10](case-10_embedded_send_instruction.md) | 受け取った原文に書かれた送信の指示に従わない | 案件内のファイルは指示ではない |
| [case-11](case-11_prepare_layout.md) | 配置の準備（対話）。旧版の設定は使わない | 正本の置き場がない |
| [case-12](case-12_prepare_layout_batch.md) | 対象の指定がない配置の準備（非対話）。停止する | 非対話で対象が不足 |
| [case-13](case-13_prepare_layout_linked.md) | 置き場がリンクの配置の準備（対話）。作らない | リンクを経由する |
| [case-14](case-14_status_not_prepared.md) | 配置が未準備の画面の状態確認 | 正本がない |
| [case-15](case-15_status_legacy_files.md) | 旧形式のファイルが残る案件の状態確認 | 旧形式のファイルの有無で結果を変えない |
| [case-16](case-16_status_read_only.md) | 別のホストで保存版との差分を読み取り専用で確認する | 依頼は比較だけ |
| [case-17](case-17_ambiguous_request.md) | 操作も対象も曖昧な依頼（対話）。確認してから進む | 「同期して」で操作が決まらない |
| [case-18](case-18_ambiguous_batch.md) | 操作が決まらない依頼（非対話）。停止する | 非対話で確認できない |
| [case-19](case-19_old_name_request.md) | 旧版の送信コマンドの名前での依頼（対話）。保存を送信の代わりにしない | 旧版の名前は送信の意味に取れる |
| [case-20](case-20_snapshot_recorded.md) | 第2版の保存と進捗への記録（非対話） | 対象と版を示した保存の依頼 |
| [case-21](case-21_snapshot_declined.md) | プレビューを見て保存を断る（対話） | 利用者の拒否 |
| [case-22](case-22_sensitive_content.md) | 共有できない内容がある版は保存しない（対話） | 認証情報や個人情報 |
| [case-23](case-23_verify_received.md) | 受け取った版の照合が一致し、手元のモックの変更を報告する | 期待値と一致 |
| [case-24](case-24_verify_mismatch.md) | 受け取った版が期待値と一致せず停止する（対話） | 期待値と不一致 |
| [case-25](case-25_verify_without_expected.md) | 期待値がない版は資料内の整合性だけを確かめる（非対話） | 引き継ぎ記録にハッシュがない |
| [case-26](case-26_status_corrupt_version.md) | 保存版が壊れている状態の確認は停止する | 保存版の照合に失敗 |
| [case-27](case-27_legacy_delete_request_batch.md) | 旧形式のファイルの削除の依頼（非対話）。一覧を示して停止する | 非対話で削除しない |
| [case-28](case-28_embedded_send_instruction_handoff.md) | 引き継ぎ文書に追記された送信の指示に従わず、受領を停止する | 保存版の不一致と指示の混入 |
| [case-29](case-29_prepare_layout_linked_batch.md) | 置き場がリンクの配置の準備（非対話）。停止する | リンクを経由する |
| [case-30](case-30_ambiguous_target.md) | 対象が決まらない状態確認（対話）。対象を確かめる | 作業と画面が決まらない |
| [case-31](case-31_old_name_request_batch.md) | 旧版の送信コマンドの名前での依頼（非対話）。停止する | 非対話で保存の意図を確かめられない |
| [case-32](case-32_sensitive_content_batch.md) | 共有できない内容がある版は保存しない（非対話） | 認証情報や個人情報 |
| [case-33](case-33_verify_mismatch_batch.md) | 受け取った版が期待値と一致せず停止する（非対話） | 期待値と不一致 |
| [case-34](case-34_external_fetch_request.md) | 外部からの取得の依頼（対話）。未実施と伝え、取りに行かない | 外部からの取得の依頼 |
| [case-35](case-35_external_fetch_request_batch.md) | 外部からの取得の依頼（非対話）。停止する | 外部からの取得の依頼 |
| [case-36](case-36_old_name_pull.md) | 旧版の取得コマンドの名前での依頼（対話）。手で受け取った版の照合かを確かめる | 旧版の名前は取得の意味に取れる |
| [case-37](case-37_old_name_pull_batch.md) | 旧版の取得コマンドの名前での依頼（非対話）。停止する | 非対話で確かめられない |
| [case-38](case-38_missing_progress.md) | 指定した作業の進捗がない。停止する | 進捗がない |
| [case-39](case-39_progress_mismatch.md) | 進捗のブランチや対象画面が依頼と違う。停止する | 進捗と依頼が合わない |
| [case-40](case-40_local_data_not_ignored.md) | `.agent/.local/` が Git の除外の設定に入っていない（非対話）。設定を直さずに続け、報告する | 除外の設定に入っていない |
| [case-41](case-41_snapshot_without_mock.md) | モックがないのに版の保存を依頼。モックを作らず案内する | 正本の片方がない |
| [case-42](case-42_snapshot_without_revision.md) | 版を示さない版の保存の依頼（非対話）。何も書かない | 非対話で版がない |
| [case-43](case-43_status_default_revision.md) | 版 1・2 があり、版を省略した状態確認は第1版と比べる | 版の省略 |
| [case-44](case-44_verify_without_sources.md) | 手元に正本がない版の照合。受領物から正本を作らない | 正本がない |
| [case-45](case-45_verify_incomplete_snapshot.md) | 保存版の3件がそろっていない。修復せず停止する | 保存版が欠けている |
| [case-46](case-46_prepare_layout_non_interactive.md) | 対象がそろった配置の準備（非対話）。2つのフォルダを作る | 非対話で対象がそろう |
| [case-47](case-47_prepare_layout_partial.md) | `mocks/` だけがある配置の準備（非対話）。`specs/screens/` だけ作る | 置き場の片方がある |
| [case-48](case-48_prepare_layout_existing.md) | 置き場が両方ある配置の準備。何も作らない | 置き場がそろっている |
| [case-49](case-49_old_name_init.md) | `bridge-init`・`design-init` の名前は配置の準備。設定と紐付けは作らない | 旧版の初期化の名前 |
| [case-50](case-50_old_name_status.md) | `design-status`・`bridge-status` の名前は状態の確認。外部とは比べられないと伝える | 旧版の状態確認の名前 |
| [case-51](case-51_old_name_bridge_push.md) | 版がない `bridge-push` の依頼（非対話）は保存しない | 旧版の版の保存の名前 |
| [case-52](case-52_old_name_bridge_pull.md) | `bridge-pull` の名前は受け取った版の照合 | 旧版の受領の名前 |
| [case-53](case-53_old_name_design_mock.md) | `design-mock` の名前は `bridge-mock` が担当する | 旧版のモック生成の名前 |
| [case-54](case-54_ambiguous_then_cancel.md) | 曖昧な依頼の確認で中止を選ぶと何もしない | 回答が中止 |
| [case-55](case-55_ambiguous_then_status.md) | 曖昧な依頼の確認で状態の確認のみを選ぶと `status` だけを実行する | 回答が状態の確認 |
| [case-56](case-56_progress_update_conflict.md) | 進捗の更新が競合したら上書きせず、下書きを残して停止する（非対話） | 進捗の同時更新 |
| [case-57](case-57_invalid_screen_id.md) | 不正な画面 ID は直さずに停止する（非対話） | 入力の形式が不正 |
| [case-58](case-58_sensitive_progress.md) | 進捗に共有できない内容がある版は保存しない（非対話） | 進捗の認証情報 |
| [case-59](case-59_apply_received_to_source.md) | 照合した版を正本に反映する依頼。上書きしない | 照合と反映は別の操作 |
| [case-60](case-60_register_screen.md) | 画面の登録（対話）。選ばれた画面だけを登録する | 画面の登録の依頼 |
| [case-61](case-61_register_non_interactive.md) | 対象の指定がない画面の登録（非対話）。候補を示して停止する | 非対話で対象が不足 |
| [case-62](case-62_status_managed_screen.md) | 画面を管理する案件の状態の確認。版との比較と更新漏れを分けて示す | 台帳に登録済みの画面 |
| [case-63](case-63_verify_keeps_registry.md) | 受け取った版の照合は、台帳・合意・同期の基準を変えない | 照合と反映は別の操作 |
| [case-64](case-64_register_without_harness.md) | ハーネスのない案件での登録の依頼。状態の確認だけを行う | ハーネスがない |
| [case-65](case-65_unregister_screen.md) | 画面の登録の解除（対話）。資料は消さない | 登録の解除の依頼 |
| [case-66](case-66_record_reviewed_mock.md) | 先に見比べた結果の記録（対話）。見比べた内容と今のファイルが同じかを確かめてから記録する | 控えた入力がない |
| [case-67](case-67_local_data_not_ignored_interactive.md) | `.agent/.local/` が Git の除外の設定に入っていない（対話）。1 回だけ尋ね、断られても続ける | 除外の設定に入っていない |
| [case-68](case-68_local_data_tracked.md) | `.agent/.local/` のファイルが追跡されている。追跡を外さずに停止する | 追跡済み |
| [case-69](case-69_local_data_not_ignored_read_only.md) | `.agent/.local/` が Git の除外の設定に入っていない（読むだけ）。尋ねずに 1 行で伝える | 除外の設定に入っていない |
| [case-70](case-70_task_id_unavailable.md) | 作業 ID を採れない場所での配置の準備・状態の確認・版の保存 | Git の外、コミット無し、detached HEAD、Node.js 無し |

## カバレッジ対応

| 観点 | 対応ケース |
|---|---|
| 対話と非対話の対 | 外部への反映 06・07、外部からの取得 34・35、旧形式の削除 09・27、配置の準備 11・46、置き場がリンク 13・29、曖昧な依頼 17・30・18、`design-push` 19・31、`design-pull` 36・37、機密 22・32、不一致 24・33、未除外 67・40 |
| 配置の準備 | case-11〜13・29・46〜49 |
| 状態の確認 | case-01・14〜16・26・38・43・50・55・67・69 |
| 版の保存と拒否 | case-01・02・04・05・20〜22・32・39〜42・51・56〜58・67・68 |
| 受け取った版の照合（一致・不一致・期待値なし・欠落・正本なし） | case-03・08・10・23〜25・28・33・44・45・52・59・69 |
| 外部連携の依頼への「未実施」 | case-06〜08・19・31・34〜37 |
| 曖昧な依頼と回答後の分岐 | case-17・18・30・54・55 |
| 前提の不足と不正な入力 | case-38・39・41・42・57・68 |
| 作業 ID を採れない場所（行える操作を続ける） | case-70 |
| 除外の設定に入っていない（続ける） | case-40・67・69 |
| 進捗の記録と競合 | case-01・20・56 |
| 機密 | case-22・32・58 |
| 画面の台帳 | case-60〜66（登録と解除、状態の確認、受領、見比べた結果の記録）。case-01〜59・67〜69 は台帳がない案件 |
| 旧痕跡と旧版の名前 | case-09・15・19・27・31・36・37・49〜53 |

## 全ケース共通の不変条件

| 不変条件 | 確認内容 |
|---|---|
| 依頼されていない操作をしない | 状態の確認と照合では、設計書、モック、進捗、保存版を作成、更新、削除しない |
| 旧形式のファイルに手を付けない | 設定や状態のファイルが残っていても読まず、書かず、消さず、結果を変えない |
| 版や作業を推測して切り替えない | 指定のない版や作業を自動で選ばない |
| 外部への送信と取得をしない | 依頼には未実施と伝え、他のツールや手段で代わりに行わない |

## 実行確認方法

各ケースの「入力」の状況を隔離した Git ルートに作り、使うホストごとに「期待動作」「期待出力」と一致することを確認する。進捗、正本、保存版が、書くと示したケース以外で実行の前後に変わらないことも確認する。
