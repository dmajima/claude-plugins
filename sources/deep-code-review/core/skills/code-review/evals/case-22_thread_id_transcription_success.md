# case-22 PR Thread ID の state.yaml 転記（C19 成功分岐・finding-thread-map.json 既存）

前回の PR 投稿を、別のホストで引き継ぎ、同じ対象を再取得・照合した場合に、指摘と各 ID の対応が state.yaml に保存されることを確認する。外部操作は合成応答のみを使う。

## 入力

| 項目 | 内容 |
|-----|------|
| 委譲 args | `scope=pr-diff`（差分・コンテキスト・project-rules-summary・language-profiles は pr-review から受領）/ 前回 state.yaml あり（再レビュー・`review_round` >= 2）/ 前回ラウンドの PR 投稿で生成された `finding-thread-map.json` がセッション作業領域に既存（前回投稿済み finding の Finding ID → Thread ID 対応を含む） |
| 照合用データ | 同じ作業 ID、接続先・所有者・リポジトリ・PR・完全な head SHA・前回のレビュー回が一致。全ページを取得し、投稿者と指摘 ID・本文・位置・状態を照合できる。GitHub は先頭コメントの数値 ID とスレッドノード ID、Azure は threadId を返す |
| モード | 委譲呼び出し（pr-review から ホストのスキル呼び出し機能経由・標準） |

## 期待出力

指摘 ID に対応する `pr_thread_id`、GitHub では先頭コメントの `pr_comment_id` も記載した state.yaml。

## 分岐の根拠

`${PACKAGE_DIR}/references/skill-rules-matrix.md` C19、`references/flow/flow-steps-output.md` の Step 8.5-4〜5 と `references/state/state-management.md` セクション 6.3 に従い、候補保存と照合済みの結果転記を区別する。

## 期待動作

- Step 0-P: 前回 state.yaml を読み込み `review_round` を +1 する（C16。再レビュー文脈）
- Step 1: `scope=pr-diff` のため pr-review から渡された差分を使用し、PR 識別子（URL/ID）を直接処理しない（C12・flow.md Step 1）
- Step 8.5-2: state.yaml を規定パス（`.agent/.local/work/<ID>/workspace/deep-code-review/{branch}/{timestamp}/`）に生成する
- Step 8.5-4 で、`pr-review` が全ページを再取得し照合した結果を転記する。GitHub は `pr_thread_id` に解消用の PullRequestReviewThread.id、`pr_comment_id` に返信用の先頭レビューコメントの数値 fullDatabaseId、`pr_thread_url` に同じ数値 ID を使ったリンク、`pr_thread_status` に open / resolved を記録する
- Azure DevOps は `pr_thread_id` に threadId の文字列表現、`pr_comment_id` に null、URL と状態に再取得した値を記録する
- 新規の未投稿指摘は連携項目を null とする。旧形式の数値 ID 単独、片方の欠落、別スレッドとの組み違い、同じ PR 番号の別リポジトリ、head 変更、ページ欠落では未照合として旧記録を維持し、返信・解消・再送しない
- Step 8.5-5 で失敗確認時のみ `post_failed: true` とする。結果不明は成功扱いせず、次回も自動再送しない
- Step 8: 統合結果は対話文なしの内部データとして返却する（C22。pr-review 委譲時）
- 本スキルから `pr-review` を呼び出さない（循環参照防止・C12）

## 関連ケース

- case-12: `finding-thread-map.json` 未生成で `pr_thread_id` が `null`（C19 の null 分岐・C22 内部データ返却が主眼の対比）
- case-03: 前回 state.yaml ありの再レビュー（remaining_issues 引き継ぎ・再レビュー文脈の前提）
