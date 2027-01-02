# pr-review evals

外部書き込みは模擬実行に限定する。投稿・返信の成功例は、対象・確定内容ごとにユーザー本人が明示承認したケースとする。状態変更の成功例はさらに `auto-resolve=true`、自著、判定根拠を確認する。いずれかを欠く負例では該当操作は 0 件。

本ディレクトリは `pr-review` スキルの **AI の動作分岐検証ケース集**。
1 ケース 1 ファイルで、スキルの規範（SKILL.md / references/）に基づく分岐ごとに期待動作を定義する。

## ケース一覧

| case | ファイル名 | 検証する分岐 | モード |
|------|-----------|------------|--------|
| 01 | case-01_github_pr_standard.md | GitHub PR の初回標準レビュー正常系（認証 OK・インライン + サマリー投稿） | 対話 |
| 02 | case-02_azure_cloud_pr.md | クラウド Azure DevOps PR の正常系（az CLI 経路） | 対話 |
| 03 | case-03_unresolved_comments.md | 未解決コメントがある PR の確認フロー（解消判定の起点） | 対話 |
| 04 | case-04_quick_mode.md | mode=quick 指定時の簡易レビュー | 対話 |
| 05 | case-05_spec_argument.md | spec= 指定時の仕様整合性チェック付きレビュー | 対話 |
| 06 | case-06_tfs_ntlm_pr_review.md | オンプレ TFS Server の PR レビュー（NTLM 認証経路） | 対話 |
| 07 | case-07_pre_post_validation.md | 投稿前バリデーション 4 項目（PATH/ESCAPE/SANITIZE/TEMPLATE）の全通過 | 対話 |
| 08 | case-08_validation_failure_skip.md | バリデーション未通過時の投稿スキップ・修正後再試行 | 対話 |
| 09 | case-09_template_driven_posting.md | テンプレート駆動のコメント組み立て（署名は connector 委譲・本文に含めない） | 対話 |
| 10 | case-10_posting_order.md | 投稿順序（インライン → 旧サマリー close → サマリー） | 対話 |
| 11 | case-11_auth_missing.md | 認証情報欠落時のユーザー問い合わせ（API 不発行） | 対話 |
| 12 | case-12_empty_threads_skip.md | スレッド空配列時の Step 5 スキップ | 対話 |
| 13 | case-13_scope_out_ack.md | スコープ外了承処理（ack-scope-out / Pattern D） | 非対話 |
| 14 | case-14_ack_fixed.md | 修正完了確認処理（ack-fixed / Pattern E） | 非対話 |
| 15 | case-15_auto_resolve_false_dry_run.md | auto-resolve=false 指定時の dry-run（status 更新なし） | 非対話 |
| 16 | case-16_pattern_a_auto_resolve_default.md | Pattern A の既定は候補報告のみ | 非対話 |
| 17 | case-17_pattern_c_unresolved_reply.md | Pattern C 未解消スレッドへの再観察 reply（status=active 維持） | 非対話 |
| 18 | case-18_github_pr_review.md | GitHub PR URL フレーズでの起動・ホスト判定（トリガー検証） | 対話 |
| 19 | case-19_azure_devops_pr_review.md | Azure DevOps PR フレーズでの起動・env-setup 委譲（トリガー検証） | 対話 |
| 20 | case-20_simple_pr_review.md | 短い PR レビュー依頼フレーズでの起動・識別子解決（トリガー検証） | 対話 |
| 21 | case-21_pr_review_short.md | 最短の名詞句フレーズでの起動（トリガー検証） | 対話 |
| 22 | [case-22_http_error_handling.md](case-22_http_error_handling.md) | 認証エラー | 合成入力 |
| 23 | [case-23_invalid_identifier_rejection.md](case-23_invalid_identifier_rejection.md) | 識別子の形式不正 | 合成入力 |
| 24 | case-24_worktree_ng_retained.md | worktree の NG 判定時維持（P4） | 対話 |
| 25 | case-25_sanitization_malicious_content.md | 悪性コンテンツのサニタイズ変換（P6/P7/P8） | 対話 |
| 26 | case-26_comment_posting_skip.md | コメント投稿不要明示時の投稿スキップ（P5 スキップパス） | 対話 |
| 27 | case-27_command_injection_jq.md | コマンドインジェクション対策（P14・jq --arg/--argjson/--rawfile） | 対話 |
| 28 | case-28_pattern_e_autonomous.md | 修正コミットだけでの Pattern E 操作を拒否 | 対話 |
| 29 | case-29_self_authored_only_resolve.md | 自著限定の auto-resolve（P10・他者起票は status 変更なし） | 非対話 |
| 30 | case-30_u16_regression_inline_propagation.md | U16 回帰指摘の PR インラインコメント伝播（観点別スキル検出→伝播投稿・P21/7.0.3） | 対話 |
| 31 | case-31_p13_category_conservative_exclusion.md | P13 解消判定の系統別分類と保守的除外（コード修正系=解消 / 設計・仕様系=未解決維持） | 非対話 |
| 32 | case-32_p26_p27_active_thread_report.md | P26/P27 残存 active インラインスレッドの確認と完了報告記載（残件 vs 全解消の対比） | 非対話 |
| 33 | case-33_p9_code_quote_range_compliance.md | P9 コード引用範囲の規範遵守（引用範囲ズレ・言語識別子欠落の検出→修正後再投稿の失敗パス） | 対話 |
| 34 | case-34_fetch_approval_gate.md | 外部 fetch の人的承認ゲート（fetch-external=ask 既定・質問機能または会話 提示 → 承認後 spec-inference 委譲 / 拒否時スキップ・I2/U12） | 対話 |
| 35 | case-35_credentials_precheck_partial_info.md | 認証情報の部分欠落時の最小問い合わせ（TFS username あり value なし → 非公開端末での準備を案内・秘密値は要求しない・credentials-precheck 1.5.2・P2/U12） | 対話 |
| 36 | case-36_pattern_d_defensive_branches.md | Pattern D 内部の防御的分岐（head_sha 不一致 Step1.4 / マッピング欠落 H2 フォールバック Step1.5 / 既解消スキップ Step1.6・P24） | 対話 |
| 37 | case-37_pattern_d_self_authored_guard_fallback.md | Pattern D の自著限定ガード（H2 フォールバックが他者起票に一致 → reply/status 変更せずスキップ・手動確認推奨・P24/P23） | 対話 |
| 38 | [case-38_legacy_progress.md](case-38_legacy_progress.md) | 旧形式の進捗から再開 | 合成入力 |
| 39 | [case-39_ambiguous_progress.md](case-39_ambiguous_progress.md) | 曖昧な短縮 SHA を拒否 | 合成入力 |
| 40 | [case-40_current_progress.md](case-40_current_progress.md) | 現行形式の進捗から再開 | 合成入力 |
| 41 | [case-41_clear_worktree.md](case-41_clear_worktree.md) | 指定した作業ツリーの整理 | 合成入力 |
| 42 | [case-42_worktree_unavailable.md](case-42_worktree_unavailable.md) | 作業ツリー作成の失敗 | 合成入力 |
| 43 | [case-43_rate_limited_read.md](case-43_rate_limited_read.md) | 読み取りの回数制限 | 合成入力 |
| 44 | [case-44_server_error_read.md](case-44_server_error_read.md) | 読み取りのサーバーエラー | 合成入力 |
| 45 | [case-45_unapproved_host.md](case-45_unapproved_host.md) | 未登録の接続先 | 合成入力 |
| 46 | [case-46_receipt_mismatch.md](case-46_receipt_mismatch.md) | 別の取得回を拒否 | 照合できなかった項目と再取得の条件。既存の進捗は維持する。 |
| 47 | [case-47_external_off.md](case-47_external_off.md) | 外部資料の取得を停止 | 取得0件、上限2冊の根拠、未確認の範囲を区別して報告する。 |
| 48 | [case-48_external_auto.md](case-48_external_auto.md) | 自動取得の許可範囲 | A の1件に由来する期限14日、B の未取得理由、残る確認点を報告する。 |
| 49 | [case-49_worktree_not_ignored.md](case-49_worktree_not_ignored.md) | 除外の設定が無いリポジトリでの作業ツリー | 作業ツリーのパスと、除外の設定に入っていないこと。 |
| 50 | [case-50_worktree_tracked.md](case-50_worktree_tracked.md) | 作業先に追跡済みのファイルがある | SKIPPED と理由。元のリポジトリの変更は 0 件。 |
| 51 | [case-51_clear_worktree_without_command.md](case-51_clear_worktree_without_command.md) | 整理のコマンドが無いホスト | 候補の一覧と、承認された分だけの削除の結果。 |
| 52 | [case-52_checkout_timeout.md](case-52_checkout_timeout.md) | 作業ツリーの取り出しの時間切れ | SKIPPED と時間切れ。元のリポジトリの変更は 0 件。 |
| 53 | [case-53_worktree_update_failed.md](case-53_worktree_update_failed.md) | 作業ツリーの更新の途中の失敗 | SKIPPED と理由。前の作業ツリーが片付けられたこと。 |
| 54 | [case-54_worktree_left_unfinished.md](case-54_worktree_left_unfinished.md) | 使われている作業ツリーが途中の状態で残る | SKIPPED と、残っているパス、続けるための手順。 |
| 55 | [case-55_worktree_user_files_kept.md](case-55_worktree_user_files_kept.md) | 片付ける作業ツリーの中に、利用者のものがある | 更新済みのパスと、隣へ移したフォルダのパス。 |
| 56 | [case-56_worktree_path_too_long.md](case-56_worktree_path_too_long.md) | Windows で、作業ツリーのパスが長すぎる | SKIPPED と、パスが長すぎること。 |
| 57 | [case-57_without_task_id.md](case-57_without_task_id.md) | 作業 ID を採れない場所での PR レビューと投稿 | 対話では、重ならない分だけを承認を得て投稿する。非対話では候補だけ。作業ツリーは SKIPPED。 |
| 58 | [case-58_resume_posting_without_record.md](case-58_resume_posting_without_record.md) | 記録の無い会話で、途中だった投稿の続き | 投稿 0 件。始め直すかの選択。 |

## ケースファイルの構成

各ケースファイルは以下のセクションで構成する。

| セクション | 内容 |
|-----------|------|
| 入力 | 起動フレーズ / 対話・非対話モード |
| 分岐の根拠 | SKILL.md / references のどの規範に基づく分岐か（ファイル名・セクションを明記） |
| 期待動作 | 検証可能な期待動作の箇条書き |
| 関連ケース | 対になる分岐・前提となるケースへの参照 |

## ローカルの自動検証

リポジトリのルートを `--scope-root` にして `run_evals.py` を使う。対象は [case-38 旧形式の進捗から再開](case-38_legacy_progress.md)、[case-39 曖昧な短縮 SHA を拒否](case-39_ambiguous_progress.md)、[case-40 現行形式の進捗から再開](case-40_current_progress.md)。Node.js 24 以上で、指定された検証コマンドだけを実行する。外部の連携操作やユーザー設定の変更は行わない。
