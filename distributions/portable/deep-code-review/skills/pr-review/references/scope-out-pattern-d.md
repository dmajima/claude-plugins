# Pattern D: スコープ外了承（scope-out-acknowledgment 詳細）

[書き込みの条件](comment-status-policy.md)を先に適用する。以下の投稿・返信・状態変更とその必須手順は、今回許可された操作に限る。未承認なら候補の報告のみ。ステータス変更は既定で無効。

> **親索引**: [`scope-out-acknowledgment.md`](scope-out-acknowledgment.md) ｜ **対の詳細**（Pattern E・マッピング永続化・共通事項）: [`scope-out-pattern-e.md`](scope-out-pattern-e.md)
> Pattern D（スコープ外了承）の手順をセクション 1〜5 に示す。

---

## 1. 想定シナリオ

```
1. pr-review がレビュー実施 → 指摘 CR-001〜CR-006 を投稿（各スレッド active）
2. PR 作成者・PdM がレビューを確認
3. ユーザー: 「CR-005 はスコープ外として OK。スレッド閉じて」
   または: 「CR-002, CR-005 はスコープ外、了承しました」
4. pr-review が Pattern D 動作:
   - 各スレッドに「ユーザー判断によりスコープ外として了承されました」reply
   - ステータスを wontFix（Azure DevOps）/ resolve（GitHub）に更新
5. 未解決の行スレッドとサマリーをサービス別に確認する
```

---

## 2. 起動方法

`pr-review` スキルへの引数で起動する。専用の引数 `ack-scope-out=CR-NNN[,CR-NNN...]` を受け取る。

```
invoke(skill: "pr-review",
      args: "<PR識別子> ack-scope-out=CR-002,CR-005")
```

または明示的に Skill 経由ではなく、ユーザーが対話で「CR-005 はスコープ外」と言った際に、担当エージェントが `pr-review` を本モードで呼び出す。

| 引数 | 形式 | 例 |
|------|------|------|
| PR 識別子 | URL / ID（既存と同じ） | `#46` / `https://.../pullrequest/46` |
| `ack-scope-out` | カンマ区切りの Finding ID | `ack-scope-out=CR-002,CR-005` |

引数に `ack-scope-out=` が含まれる場合、pr-review は **通常のレビューフロー（Step 1〜8）をスキップ** して **本ファイルのフローのみ** を実行する（既存スレッドへの追記操作のみ）。

---

## 3. 安全方針

Pattern D の安全方針 3 項目（自動判定禁止 / `auto-resolve=false` は変更なし / 自著限定）は **`${SKILL_DIR}/references/comment-status-policy.md` セクション0.5** に SSOT として集約。

加えて Pattern D 固有のロールバック方針:

| 項目 | 方針 |
|------|------|
| ロールバック | 不可（`pr-review` 側ではロールバックしない。誤指定時はユーザーが手動で再オープン） |

---

## 4. 実行フロー

```mermaid
flowchart TD
  A[ack-scope-out=CR-NNN,... 受領] --> B[Step 1: Finding ID → Thread ID 解決]
  B --> C{解決成功？}
  C -->|No| Q[ユーザーへ未解決 Finding ID を報告]
  C -->|Yes| F[Step 3: 既存返信を照合し未実施かつ承認済みの分のみ返信]
  F --> H[Step 4: 本人が承認した未実施の状態変更のみ反映]
  H --> I[Step 5: 最終状態検証（サービス別の未解決件数）]
  I --> J[Step 6: 完了報告]
```

> Step 2 は欠番。Step 1 の後に Step 3 の照合と承認を行う。

---

## 5. ステップ詳細

### Step 1: Finding ID → Thread ID の解決

`pr-review` は初回レビュー時にコメント投稿後、**Finding ID と PR Thread ID の対応マッピング** をセッション作業領域に保存しておく:

```
.agent/.local/work/{yyyyMMdd_nn_summary}/finding-thread-map.json
```

Azure DevOps の例（初期化後に照合結果を保存した状態）

```json
{
  "host": "dev.azure.com",
  "owner": "sample-org",
  "project": "sample-project",
  "repository": "sample-repo",
  "pr_id": "46",
  "head_sha": "a3c4d5e678901234567890123456789012345678",
  "review_run": 1,
  "mappings": [
    {
      "finding_id": "CR-001",
      "thread_id": "1234",
      "comment_id": "5678",
      "author": "sample-bot",
      "file_path": "src/web/admin/OrderSearch.cs",
      "line_range": "140-148",
      "severity": "Critical",
      "category": "セキュリティ",
      "title": "SQL インジェクション可能性"
    }
  ]
}
```

`ack-scope-out=` を受領したら、[照合規則](../../code-review/references/state/state-management.md) で最新の対象と対応表を照合する。GitHub では解消用 `thread_id` と返信用 `comment_id` の両方を確認する。

### Step 1.4: head_sha 整合性チェック（必須）

`finding-thread-map.json` の `head_sha` と、対象サービスの connector が取得した最新の `headRefOid` または `lastMergeSourceCommit.commitId` を比較する。対象サービスが違う API への自動切替は行わない。取得失敗は未確認とし、不一致時は旧 SHA に基づく操作を停止する。

| 判定 | 対応 |
|------|------|
| `SAVED_SHA == CURRENT_SHA` | 対応表の全項目を照合し Step 1.6 へ。不足時は Step 1.5 で候補を調べる |
| `SAVED_SHA != CURRENT_SHA` | 旧 ID による返信・解消を禁止。現行差分で対象と対応表を再確認し、改めて操作別承認を照合するまで読み取りと候補報告に限定 |
| 比較不能（取得失敗） | 識別子と最新状態を再照合できるまで書き込みを保留 |

### Step 1.5: マッピングが存在しない場合のフォールバック

セッション作業領域にマッピングがない場合（前回セッション終了済み・別セッションでの操作等）:

1. 対象サービスの connector に現在の PR の全スレッド取得を依頼する。取得漏れがある場合は対象の特定を保留する
2. 各スレッドの **本文冒頭** を確認（`## [CR-NNN] [<致命度>] <タイトル>` の **H2 見出し形式** で投稿されているはず・詳細: `comment-posting.md` セクション7.0.1）
3. Finding ID は候補検索のみに使う。本人識別子、PR、完全な head SHA、レビュー回、本文、対象位置、スレッドと先頭コメントの対応を照合し、欠落・重複時は書き込み禁止。新しい対応表と対象を確認し、本人の操作別承認を得るまで候補として扱う
4. 特定できないスレッドは「不明」として完了報告に含める（処理せずユーザー報告）
5. 作業 ID を採れないときは、新しい対応表を会話の中で作り、同じ照合と承認を経て進む（[条件](../../../references/without-task-id.md#pr-への投稿返信状態変更)）

### Step 1.6: 既解消スレッドのスキップ判定（必須）

対象スレッドの **現在の status** を API で取得し、既に解消されているスレッドへの重複 reply 投稿を防止する。

対象サービスで読み取りを依頼する。Azure DevOps と TFS は `threadId` でスレッドの `status` を取得する。GitHub は `PullRequestReviewThread` のノード ID から `isResolved` を取得する。応答不明、削除済み、取得できない場合は投稿や状態変更を止める。

| ステータス | 対応 |
|-----------|------|
| Azure: `active` / `pending` / GitHub: `isResolved=false` | 既存の返信を照合し、未実施の操作だけを候補にする |
| Azure: `fixed` / `wontFix` / `closed` / `byDesign` / GitHub: `isResolved=true` | **処理スキップ**。完了報告に「CR-NNN: 既に解消済み（status=<...>）のためスキップ」と記載 |

**目的**:
- 同一スレッドへの重複 reply 投稿（スレッドノイズ）防止
- 既に Pattern A（解消候補の判定）/ Pattern D（過去のユーザー指示）で対応済みのスレッドへの誤再処理防止

### Step 2: 欠番

Step 3 の返信照合と操作ごとの承認を行う。

### Step 3: 各スレッドへ reply 投稿

現在の返信を全件取得し、対象、先頭コメント、投稿者、承認対象の本文、返信 ID と記録を照合する。返信済みで解消だけが失敗した場合は返信を繰り返さず Step 4 の状態変更のみを候補とし、改めて本人の承認を確認する。結果が不明な場合は投稿も状態変更も停止する。

返信の未実施を確認した自著スレッドごとに、今回承認済みの **了承コメント** を投稿。GitHub は先頭レビューコメントの数値 `comment_id` 宛に返信する。本文テンプレート:

```
✋ [deep-code-review-plugin / pr-review] スコープ外として了承（ユーザー指示）

- 指示日時: <YYYY-MM-DD HH:MM>（<タイムゾーン>）
- Finding ID: <CR-NNN>
- 判定: ユーザーから「本 PR のスコープ外」として了承指示を受領しました
- 本 PR では対応しません。別の取り組みとして検討するかは PR 作成者・PdM が判断します
```

connector 呼び出し時: `marker: [deep-code-review-plugin] user-acknowledged scope-out`

サニタイズ・予約文字エスケープ・コマンドインジェクション対策は `comment-posting.md` セクション7.1〜7.3 と同じ。

### Step 4: ステータス更新

#### Azure DevOps / TFS

変更の承認と対象スレッドの照合後、`connector:azure` に該当 ID の `PATCH` を依頼する。本文は `{"status":"wontFix"}` とし、再取得で状態を確認する。

#### GitHub

本人の変更承認、同一 PR・head SHA・自著スレッドの照合後、`connector:github` に該当スレッド ID の解消を依頼する。変更に必要な機能や結果を確認できなければ更新済みと数えず、別経路で再送しない。

### Step 5: 最終状態検証（必須）

スコープ外指示処理が完了した時点で、PR の **未解決スレッド一覧** を取得し、以下を確認する:

| 状態 | 期待値 |
|------|--------|
| 未解決の行スレッド | サービス別に全件を数え、残件と未確認範囲を報告 |
| サマリー | GitHub の全体コメントは件数・解消の対象外。Azure は旧自著サマリーのクローズと新規投稿の両方が承認された場合に限り active 1 件を確認 |

#### Azure DevOps / TFS

`connector:azure` で対象 PR のスレッド一覧を再取得する。取得完了を確認し、`status` が `active` かつ `threadContext.filePath` のあるスレッドを集計する。残件は `id`、ファイル、`rightFileStart.line` を添えて報告する。

#### GitHub

[スレッド一覧の取得手順](github.md) で全ページを取り込み、GraphQL エラーがないことを確認する。取得結果から未解決の行コメントを抽出し、残存件数とパスを報告する。

`isResolved` が false で `path` のあるスレッドの ID とパスを抽出する。取得不完全なら未解決件数を確定しない。

未解決の `active` インラインスレッドが残っている場合、**その一覧を完了報告に明記**してユーザーに次のアクションを提示する（「CR-XXX も対応しますか？」「コードを修正してから再レビューしますか？」等）。

### Step 6: 完了報告

以下は Azure DevOps で自著サマリーの状態も確認できた例。GitHub では未解決の行スレッドと全体コメントの投稿結果を別々に報告する。

```markdown
## スコープ外了承処理 結果

### 処理した Finding ID（{N}件）
- CR-002: 「Null ハンドリング不足」 → wontFix（thread_id=1235）
- CR-005: 「早期 return リファクタ」 → wontFix（thread_id=1238）

### スキップした Finding ID（{M}件）
- CR-007: 該当スレッドが見つからず未処理（マッピング不明）

### PR の最終状態
- active なインラインスレッド: 0 件
- Azure DevOps の自著サマリーは active 1 件。行スレッドは全件解消済み

または:
- active なインラインスレッド: 2 件（CR-001 / CR-003 が未対応）
- 未対応の指摘が残っています。コードを修正するか、追加で `ack-scope-out=...` を指示してください
```
