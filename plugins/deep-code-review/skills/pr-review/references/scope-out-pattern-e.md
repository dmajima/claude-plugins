# Pattern E 修正完了確認・マッピング永続化・共通事項（scope-out-acknowledgment 詳細）

[書き込みの条件](comment-status-policy.md)を先に適用する。以下の投稿・返信・状態変更とその必須手順は、今回許可された操作に限る。未承認なら候補の報告のみ。ステータス変更は既定で無効。

> **親索引**: [`scope-out-acknowledgment.md`](scope-out-acknowledgment.md) ｜ **対の詳細**（Pattern D スコープ外了承）: [`scope-out-pattern-d.md`](scope-out-pattern-d.md)
> Pattern E の手順をセクション 6〜10 に示す。Pattern D のステップ詳細（セクション 5.x）は `scope-out-pattern-d.md` を参照。

---

## 6. 観点別スキル・オーケストレーター連携

本処理は `pr-review` スキル単独で完結する（コードレビューを行わないため `code-review` への委譲不要）。
ただし、Finding ID → Thread ID マッピングは **初回レビュー時の Step 7** で `pr-review` が永続化する必要がある（後述 セクション7）。

---

## 6.5 再レビュー時の prev マッピング退避（必須）

`pr-review` Step 7.4 で `finding-thread-map.json` を保存する際、**直前のレビューラウンドのマッピングが既に存在する場合は `finding-thread-map.prev.json` に複製して退避** してから新規マッピングを書き込む。これにより、completion-checklist.md E-2.5（再レビュー時の起算番号チェック）が前回最終 ID を機械的に取得できる。

### 退避手順（Step 7.4 開始時に必ず実行）

両ホストで同じタスクを開き、`progress.md` に保存済みのレビュー回を確認する。既存の回の再開では実行しない。新しい回の開始時のみ、対象 PR 番号と完全な head SHA を確認して [マッピング初期化](scripts/state/start-review.mjs) を一度実行する。

```bash
node "$SKILL_DIR/references/scripts/state/start-review.mjs" "$SESSION_DIR" "$PR_ID" "$HEAD_SHA"
```

初期化前に作業 ID、接続先とリポジトリ、PR、前回の記録とレビュー回を照合し、未確認・旧形式は上書きしない。初期化スクリプトは空の対応表と PR 番号・SHA・回数を用意する。失敗時は停止する。成功時は実行回を進捗に残し、Step 7.4 で接続先情報と各 Finding ID の照合結果を追記する。

### prev マッピングの利用箇所

| 利用先 | 用途 |
|------|------|
| completion-checklist.md E-2.5 | 再レビュー時の起算番号チェック（`PREV_MAX_ID = max(prev.mappings[].finding_id)` を取得して `+1` を期待値とする） |
| Pattern D 操作（本ファイル セクション5.1〜5.6） | 過去 Finding ID と現在の Finding ID の対応把握（解消判定セクションで「過去 ID」として参照） |

### 重要な制約

- **退避は最初の 1 回のみ**: prev.json が既に存在する場合、さらに古い prev は削除（履歴は最大 1 世代のみ保持）
- **review_run のインクリメント**: 退避後、新規 `finding-thread-map.json` の `review_run` は `prev.review_run + 1` に設定
- **退避失敗時**: 初期化が失敗した場合は新規マッピングを **書き込まず**、ユーザーに状況報告（誤って prev を上書きするリスクを防ぐ）

---

## 7. Finding ID → Thread ID マッピングの永続化（Step 7 拡張）

`pr-review` の Step 7（PR コメント投稿）完了時に、以下を **必ず** セッション作業領域に保存する:

```
{session_dir}/finding-thread-map.json
```

| フィールド | 内容 |
|-----------|------|
| `host` / `owner` / `project` / `repository` | サービスの接続先、所有者または組織、プロジェクト（GitHub は null）、リポジトリ |
| `pr_id` | PR 番号 |
| `head_sha` | レビュー対象の head SHA（再レビュー時の整合確認用） |
| `review_run` | レビュー回数（第 N 回） |
| `mappings[]` | 各 Finding ID と PR スレッド情報の対応 |
| `mappings[].finding_id` | `CR-NNN` |
| `mappings[].thread_id` | GitHub は解消用の PullRequestReviewThread.id、Azure は threadId の文字列表現。state.yaml の pr_thread_id に対応 |
| `mappings[].comment_id` | GitHub は返信・リンク用の先頭レビューコメントの数値 fullDatabaseId（state.yaml の pr_comment_id）。Azure は親コメント ID |
| `mappings[].author` | 先頭コメントの投稿者の一意識別子 |
| `mappings[].file_path` | 指摘ファイルパス |
| `mappings[].line_range` | `<開始>-<終了>` |
| `mappings[].severity` | Critical / High / Medium / Low |
| `mappings[].category` | スコープ判定（in/out）含むカテゴリ |
| `mappings[].title` | 指摘タイトル（PR コメント本文の冒頭からも復元可能） |

未投稿・未照合は外部 ID を null とし、理由を進捗に残す。`ack-scope-out=` / `ack-fixed=` や再開時は [照合規則](../../code-review/references/state/state-management.md) を適用し、ID の転用・推測を禁止する。旧 SHA による対応は現行差分で照合し直すまで書き込みに使わない。

---

## 8. Pattern E: ユーザー指示による修正完了確認（必須運用）

ユーザーが指定した指摘の修正完了を確認し、返信と解消の候補を作る。承認済みの場合はセクション 8.2 に従い、返信と状態変更を個別に照合する。

### 8.1 引数仕様

```
invoke(skill: "pr-review",
      args: "<PR識別子> ack-fixed=CR-NNN[,CR-NNN...] commit=<sha>")
```

`ack-fixed=` を受領した場合、pr-review は通常レビューフロー（Step 1〜8）をスキップし、本セクションのフローのみ実行する。
`commit=<sha>` は Pattern E reply に明示リンクとして埋め込む修正コミットの SHA（必須）。

### 8.2 Pattern E の実行条件

修正指示やコミットだけで `ack-fixed` を実行しない。本件の修正コミット・対象スレッドと自著を確認し、[書き込みの条件](comment-status-policy.md)に基づいて返信と状態変更の両方を承認された場合だけ進む。未確認なら候補を報告する。

### 8.3 安全方針

| 項目 | 方針 |
|------|------|
| トリガー | ユーザー修正指示 + 担当エージェントによる修正コミット作成（両方必須） |
| 修正コミットへのリンク | reply に **必ず明示リンク** で含める（実証ありを表す） |
| 自著限定 | 適用する（自著スレッドのみ。他者起票は触らない） |
| `auto-resolve=false` 指定 | 状態を変更せず候補を報告 |

### 8.4 reply テンプレート + status 更新

reply は `re-review-flow.md` セクション 3 Pattern E のテンプレを使用（修正コミット明示リンク必須）。
status 更新は Azure DevOps `{status: "fixed"}` PATCH / GitHub `resolveReviewThread` mutation。
詳細サンプルコードは Pattern A のセクション 5.1 / 5.2 と同一（status 値のみ `wontFix` → `fixed` に置換）。

### 8.5 完了報告

以下は Azure DevOps の例。GitHub ではサマリーを active 件数に含めず、未解決の行スレッドを報告する。

```
## 修正完了確認結果（Pattern E）
- CR-001 / Thread 193 → status=fixed（コミット [sha7](url) で対応）
- ...
- Azure DevOps の未解決の行スレッドは 0 件。自著サマリーは active 1 件
```

### 8.6 禁止事項

- 修正コミットを根拠に無断で返信・解消すること。未承認または `auto-resolve=false` の場合は候補と保留理由を報告する。
- 修正コミットへの明示リンクを reply に含めずに status を変更すること（実証なき変更）
- 他者起票のスレッドへ Pattern E を適用すること（自著限定違反）

---

## 9. 禁止事項（Pattern D / Pattern E 共通）

- ユーザーの明示指示なしに本処理を実行すること（Pattern D / E ともに自動判定禁止）
- 他者起票のスレッドを処理すること（自著限定）
- ステータス更新を実施したスレッドを **黙ってロールバック** すること（誤指定時は明示的にユーザー報告）
- マッピングが見つからない Finding ID を **勝手に類推** して処理すること（必ずユーザー報告して判断を仰ぐ）
- **Pattern E で修正コミットへの明示リンクを含めない reply を投稿すること**（実証なき status 変更の禁止）

---

## 10. 関連リファレンス

- `${SKILL_DIR}/references/comment-status-policy.md` — 安全方針（Pattern A〜C + Pattern D セクション 0.5 + Pattern E セクション 0.5.E）
- `${SKILL_DIR}/references/re-review-flow.md` — 4 パターン分岐 + 各 reply テンプレ
- `${SKILL_DIR}/references/comment-posting.md` — Step 7 詳細実装（Finding ID マッピング永続化を含む）
- `${SKILL_DIR}/references/completion-checklist.md` — 完了前チェックリスト（最終状態検証を含む）
- `${PACKAGE_DIR}/references/comment-resolution-judge.md` — 解消判定アルゴリズム（自動判定対象。本ファイルとは独立）
- `${PACKAGE_DIR}/references/scope-out-policy.md` — 別 PR 推奨禁止 / PR 外影響禁止
