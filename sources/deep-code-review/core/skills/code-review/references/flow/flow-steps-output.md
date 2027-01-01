# レビュー実行フロー — 出力・状態 Step（8〜8.5）

> 親: [flow.md](flow.md)（全体図・用語定義・Step 索引）。本ファイルは **出力・状態フェーズ**（Step 8 / Step 8.5）の詳細を保持。
> 前フェーズ: 準備〜動員決定（Step 0-P〜3.5）は [flow-steps-early.md](flow-steps-early.md)、レビュー実行（Step 4〜7）は [flow-steps-review.md](flow-steps-review.md)。

---

## Step 8: 統合サマリ出力

`output-format.md` の出力フォーマットに従い最終サマリを生成する。

### 出力先

- メインコンテキストへの **テキスト返却** が基本
- `pr-review` から呼ばれた場合は構造化された結果を **フロー内部データとして** 返却し、`pr-review` が投稿候補を管理する。ユーザー向けメッセージとして整形したり、「レビュー結果は以下の通りです」等の対話的な導入文を付けたりしてはならない（pr-review が受領後 Step 7 で投稿の可否を確認するため）
- ユーザーがファイル出力を希望した場合は Step 8.5 で出力済みの `.agent/.local/work/<ID>/workspace/deep-code-review/{branch}/{timestamp}/review-summary.md` のパスを案内する
- [作業 ID を採れないとき](../../../../references/without-task-id.md)は、テキスト返却だけで終える。ユーザーが作業先のフォルダを指定した場合だけ、その直下に `review-summary.md` を置く

### 必須セクション（すべて日本語・順序固定）

統合サマリは **必ず** `template/review-summary.md` の統一フォーマットで出力する。**毎回同一のレイアウト** を厳守し、該当なしのセクションも `<details>` ブロックを残し本文に「該当なし」と記載する（ブロックを削除しない）。
各 H2 セクションは `<details><summary><見出し></summary>` + `<h2>` 再掲の折り畳み形式・内部 HTML 記法で出力する（タイトル行・ヘッダブロックは折り畳み対象外）。

1. **タイトル + ヘッダブロック**: `# 🤖 [deep-code-review-plugin] PR レビューサマリー （第 <N> 回）` + レビュー結果（統合フィールド）/ 件数 / 実施日時 / 対象 head SHA / レビュー対象 / レビューモード
2. `1. 対応が必要な指摘 （X 件）` — Issues 全件・重要度順
3. `2. 改善提案 （X 件）` — Low 改善提案・Impact×Effort 順・最大10件
4. `3. スコープ外指摘 （X 件）` — 本 PR スコープ外の指摘（別 PR 推奨はしない）
5. `4. 観点別の指摘なし` — エージェント単位で1行集約
6. `5. 観点間の見解の差異` — 衝突がある場合のみ・なければ「該当なし」
7. `6. 既存指摘の解消判定 （X 件 ／ 再レビュー時のみ）` — `pr-review` 再レビュー時のみ・初回は「該当なし」
8. `7. 未確認事項・制約` — SKIPPED 等。「未実施」を「問題なし」と書き換えない
9. `8. 集計` — 実施日時・モード・参加観点別スキル・比較ブランチ・参照規約・参照仕様書 等
10. `9. レビュー実施環境` — `pr-review` 経由時の worktree 作成・処理状況。それ以外は「該当なし」

詳細は `output-format.md` セクション 1〜2 と `template/review-summary.md`。

---

## Step 8.5: state.yaml 出力（必須）

Step 8 完了直後にレビュー結果を state.yaml として永続化する。[作業 ID を採れないとき](../../../../references/without-task-id.md)は、この Step を行わない。フォルダも、state.yaml も、サマリー候補のファイルも作らず、統合サマリの「7. 未確認事項・制約」に「作業の記録」の行があることを確かめて終える。

### 8.5-1: タイムスタンプフォルダ作成（出力先パスの厳守）

```
REPO_ROOT/.agent/.local/work/<ID>/workspace/deep-code-review/{branch_name}/{yyyyMMdd_HHmmss}/
```

ブランチ名に `/` を含む場合はそのままディレクトリ階層化する。

> 親の記録担当だけが出力した状態と報告書の相対リンクを同じタスクの `progress.md` に残す。再開時はこのリンクで照合する。

### 8.5-1.1: 出力先パスの検証（必須）

フォルダ作成前と作成後に次の条件を確認する。

1. 対象のプロジェクト相対パスが `.agent/.local/work/<ID>/workspace/deep-code-review/` で始まること
2. 正規化後に対象タスク内であること。親を含め、リンク・ジャンクションや既存ファイルの上書きがないこと
3. ブランチ名ディレクトリとタイムスタンプディレクトリが含まれること

### 8.5-2: state.yaml の生成

`${SKILL_DIR}/references/template/state/state-template.yaml` のプレースホルダを埋める。

| プレースホルダ | 値の取得元 |
|---------------|-----------|
| `branch` | Step 0-P-1 で取得したブランチ名 |
| `reviewed_at` | 現在日時 |
| `git_head` | PR は `pr-review` が照合した対象の完全な head SHA。ローカルは `git rev-parse HEAD`（取得不可なら null）。短縮 SHA は表示のみ |
| `review_round` | Step 0-P-2 で算出した回数 |
| `mode` | Step 0 で選択したモード |
| `verdict` | Step 7 の判定結果 |
| `previous_review_dir` | Step 0-P-2 で読み込んだ前回フォルダ名 |
| `counts` | Step 5-6 の集計結果 |
| `findings` | Step 6 で採番した全 Finding ID と詳細 |
| `remaining_issues` | Step 5 の解消確認で未解消と判定された前回指摘 |
| `resolved_since_last` | Step 5 の解消確認で解消と判定された前回指摘 |
| `ignored_by_user` | 前回 state + 今回ユーザーが除外指示した項目 |
| `inputs_used` | Step 0-P-3 / Step 2 で読み込んだ inputs ファイル一覧 |
| `code_as_reference_decisions` | コード信頼性のユーザー承認記録 |

### 8.5-3: detail_summary の記述

各 finding の `detail_summary` は再レビュー時に前回指摘を正確に理解する鍵。記述要件（含めるべき4項目・悪い例/良い例）は `${SKILL_DIR}/references/state/state-management.md` セクション 5.3（SSOT）に従う。

### 8.5-4: PR Thread ID の記録

`code-review` は PR に書き込まない。初回出力では未確認の連携項目を `null` にする。`pr-review` 経由で承認済みの操作を行った場合のみ、同スキルが Step 7.4 で再取得・照合した `finding-thread-map.json` の結果を今回の state.yaml に反映する。[照合規則](../state/state-management.md) を再開時にも適用する。

- GitHub は解消用の `pr_thread_id`（GraphQL の PullRequestReviewThread.id）と返信用の `pr_comment_id`（先頭レビューコメントの数値 fullDatabaseId）を対で保持。リンク `#discussion_r` には後者を使う。全体コメントとレビュー本体の ID は別管理。
- Azure DevOps / TFS は `pr_thread_id` に threadId の文字列表現を記録し、`pr_comment_id` は `null`。
- `pr_thread_url` と `pr_thread_status` は照合した投稿先の URL と実際の状態を記録する。対応が一意でないものは未確認として分け、旧記録を上書きしない。

### 8.5-5: 投稿結果に応じた finding.status 更新

指摘は投稿の成否にかかわらず原則 `open`。対象外の了承は `scope_out`、修正確認済みは `resolved`、明示的な除外は `wont_fix` とする。投稿失敗を確認した場合のみ `post_failed: true`。未実施・応答不明・照合不足は区別して進捗に残し、`false` を成功の証拠に使わない。失敗や再開を契機とする自動再送は禁止。

### 8.5-6: サマリー候補の保存と結果の記録

1. [共通テンプレート](../template/output/review-summary.md) で本文を整形し、エスケープ・機密情報の除去を確認して Step 8.5-1 の state.yaml と同じフォルダに `review-summary.md` として保存する。
2. インライン候補も含め、投稿判断は `pr-review` に委ねる。保存だけで投稿済みにしない。投稿前の最終確認と承認を経た操作のみ対応する connector で実施する。
3. 実行後は確認済みの結果だけを記録する。サマリーは GitHub の全体コメント ID または Azure のサマリースレッド ID と URL を進捗に残し、指摘の ID と混在させない。結果不明時は候補を保全し、投稿先と既存投稿を照合できるまで操作を保留する。

### 8.5-7: 検証

- [ ] state.yaml が valid YAML
- [ ] `findings` の全エントリに `detail_summary` が記述されている
- [ ] 照合済みの指摘には `pr_thread_id`、GitHub では `pr_comment_id` も記録し、未確認の操作は別記した
- [ ] `review_round` が前回 +1 で正しい
- [ ] `remaining_issues` と `resolved_since_last` に矛盾がない（同一 ID が両方に存在しない）

詳細は `${SKILL_DIR}/references/state/state-management.md`。

---

> 前フェーズ: [flow-steps-review.md](flow-steps-review.md)（Step 4〜7） / [flow-steps-early.md](flow-steps-early.md)（Step 0-P〜3.5） / 索引・全体図: [flow.md](flow.md)
