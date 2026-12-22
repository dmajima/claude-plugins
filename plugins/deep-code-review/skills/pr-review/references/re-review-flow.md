# 再レビュー時の動作（既存スレッド起点フロー）

[書き込みの条件](comment-status-policy.md)を先に適用する。以下の投稿・返信・状態変更とその必須手順は、今回許可された操作に限る。未承認なら候補の報告のみ。ステータス変更は既定で無効。

`pr-review` スキルが **修正後の再レビュー** で既存自著スレッドを起点に動作するための **4 パターン分岐 + reply テンプレート + 対象抽出条件 + API 呼び出し** をまとめたファイル。

---

## 1. 動作原則

修正後の再レビューでは **新規スレッド作成前に、まず既存の自著スレッドを起点に動作する** こと。

| 状態 | 動作 |
|------|------|
| 既存スレッドの指摘が **解消されている** | 該当スレッドの **status を `fixed` / `resolved` に更新** + 同スレッドへの **解消確認 reply** を投稿（Pattern A。明示許可と `auto-resolve=true` の両方が必要） |
| 既存スレッドの指摘が **解消されていない** | スレッドの status は **active のまま維持** + 同スレッドへの **再観察 reply** を投稿（新規スレッドは作らない）（Pattern C） |
| **ユーザーが「スコープ外として了承」と Finding ID 指定で指示** | 該当スレッドに **了承 reply** を投稿 + status を `wontFix` / `resolved` に更新（Pattern D） |
| **ユーザーが修正指示 + 担当エージェントが修正コミットを作成済み** | 該当スレッドに **修正完了 reply**（修正コミットへの明示リンク必須）を投稿 + status を `fixed` / `resolved` に更新（Pattern E） |
| **新規発見の指摘** | 新スレッドを別途作成（既存スレッドへの追加コメントとしては入れない） |

これにより:

- 既存指摘の追跡性が保たれる（同スレッド内に修正履歴が積み上がる）
- 同じ箇所に新規スレッドが乱立しない
- 起票者・PR 閲覧者が「このスレッドはどこまで解消したか」を時系列で把握できる

---

## 2. 4 パターン分岐

再レビュー実行時 / スコープ外指示 / 修正完了指示の受領時、各既存自著スレッドを以下 4 パターンのいずれかに分類する:

```
        ┌─ Pattern A: 解消（自動）
        │    → 既定は候補報告。明示承認かつ auto-resolve=true の場合のみ status = fixed
        │    → 解消確認 reply
        │
        ├─ Pattern C: 未解消 / 自動判定不能
スレッド ─┤    → status は active 維持
        │    → 🔄 再観察 reply
        │
        ├─ Pattern D: ユーザー指示によるスコープ外了承（ack-scope-out=CR-NNN）
        │    → status = wontFix（Azure DevOps）/ resolved（GitHub）
        │    → ✋ スコープ外了承 reply
        │
        └─ Pattern E: ユーザー指示による修正完了確認（ack-fixed=CR-NNN）
             → status = fixed（Azure DevOps）/ resolved（GitHub）
             → 修正完了 reply（修正コミットへの明示リンク必須）
```

| トリガー | パターン |
|---------|--------|
| 再レビュー実行時の自動判定 | A / C のいずれか |
| ユーザーが `ack-scope-out=CR-NNN` で明示指示 | D（自動判定とは独立に動作） |
| **ユーザーが「修正してください」「対応してください」「全て対応して」等で指示 + 担当エージェントが修正コミット作成** | **E の候補。修正指示とコミットだけでは実行しない** |

判定の前提となる「解消判定アルゴリズム」は `${PACKAGE_DIR}/references/comment-resolution-judge.md`、安全方針（auto-resolve=false が既定 / 自著限定）は `comment-status-policy.md` を参照。
Pattern D / E の詳細手順は `${SKILL_DIR}/references/scope-out-acknowledgment.md` を参照。

---

## 3. 各パターンの reply テンプレート（必須要素）

すべての reply には Bot 識別子（`[deep-code-review-plugin]`）が含まれること。Bot 識別子は connector が署名に統合して自動付加する（`signatures.md` 参照）。reply 本文には `🤖` 行を含めず、connector 呼び出し時の args に `marker:` で渡す。

### Pattern A（解消・自動）

```
✅ [deep-code-review-plugin / pr-review] 解消確認（自動判定）
- 再レビュー実施日: <YYYY-MM-DD>
- 対象 head SHA: <sha>
- 判定: コード差分から指摘どおりの修正を確認したため status を fixed に更新しました
- 誤判定の場合は手動でスレッドを再オープンしてください
```

connector 呼び出し時: `marker: [deep-code-review-plugin] auto-resolve`

> `auto-resolve=false` 指定時は status を変更せず、上記 reply の「status を fixed に更新しました」を「解消候補と判定しました（status は未変更）」に差し替え、返信を明示承認された場合だけ投稿する。

### Pattern C（未解消・再観察）

```
🔄 [deep-code-review-plugin / pr-review] 再レビュー観察
- 再レビュー実施日: <YYYY-MM-DD>
- 対象 head SHA: <sha>
- 判定: 該当箇所は指摘どおりの修正が確認できませんでした（または自動判定不能）
- スレッドは active のまま維持。修正完了済みの場合は手動で resolve / fixed にしてください
```

connector 呼び出し時: `marker: [deep-code-review-plugin] unresolved; reply only`

### Pattern D（ユーザー指示によるスコープ外了承）

```
✋ [deep-code-review-plugin / pr-review] スコープ外として了承（ユーザー指示）

- 指示日時: <YYYY-MM-DD HH:MM>（<タイムゾーン>）
- Finding ID: <CR-NNN>
- 判定: ユーザーから「本 PR のスコープ外」として了承指示を受領しました
- 本 PR では対応しません。別の取り組みとして検討するかは PR 作成者・PdM が判断します
```

connector 呼び出し時: `marker: [deep-code-review-plugin] user-acknowledged scope-out`

> Pattern D は **ユーザーの明示指示時のみ** 適用（自動判定では発火しない）。詳細は `scope-out-acknowledgment.md` を参照。

### Pattern E（ユーザー指示による修正完了確認）

```
✅ [deep-code-review-plugin / pr-review] 修正対応完了（ユーザー指示）

- 確認日時: <YYYY-MM-DD HH:MM>（<タイムゾーン>）
- Finding ID: <CR-NNN>
- 対応コミット: [<sha7>](<commit-url>)
- 修正内容: <要約 1〜2 行>
- 判定: ユーザー指示による修正コミット作成を確認・status を fixed に更新しました
- 誤判定の場合は手動でスレッドを再オープンしてください
```

connector 呼び出し時: `marker: [deep-code-review-plugin] user-acknowledged fix`

> Pattern E は **ユーザー修正指示 + 担当エージェントによる修正コミット作成** が両方成立したら候補とする。実行には [書き込みの条件](comment-status-policy.md) の充足と、当該スレッドへの返信・状態変更の双方の承認が必要。
> 修正コミットへの明示リンク（`[<sha7>](<commit-url>)`）が **必須**（実証なき status 変更を防ぐ）。
> 詳細は `scope-out-acknowledgment.md` セクション 8 を参照。

---

## 4. 対象スレッドの抽出条件

再レビュー実行時、以下を **すべて** 満たすスレッドのみを対象にする:

| 条件 | 内容 |
|------|------|
| status | `active`（GitHub: `isResolved=false` / Azure DevOps: `status="active"` または `"pending"`） |
| 自著判定 | `comments[0].author.uniqueName` または `login` が現在の認証ユーザーと一致（詳細: `author-identity.md`） |
| インライン | GitHub は `PullRequestReviewThread` の `path`、Azure DevOps / TFS は `threadContext.filePath` があるもの。全体コメントは対象外 |
| Bot 識別 | 本文や署名にある `[deep-code-review-plugin]` は候補の絞り込みにだけ使用する。投稿者と最新の対応表を必ず照合する |

PR 全体宛のサマリーを行スレッドの解消処理から除外する。再レビューのサマリーは承認後に新規投稿する。GitHub は通常の全体コメントを使い、過去分も解消や active 件数の判定に含めない。Azure DevOps / TFS に限り、条件を満たす旧自著サマリーを個別承認後に閉じる。
詳細は `comment-posting.md` セクション 7.5.0 を参照。

---

## 5. API 呼び出し

### 5.1 Azure DevOps / TFS（connector:azure 委譲）

> **委譲設計**: Azure DevOps の全 PR 操作は `connector:azure` に委譲。pr-review から直接 `curl` / `az` コマンドを実行しない。

**reply（既存スレッドへの返信）:**

```text
invoke(skill: "connector:azure", args: "PR URL: <PR_URL> のスレッド <threadId> に返信。本文: <reply_content>。")
```

**status 更新（fixed / closed / byDesign など）:**

```text
invoke(skill: "connector:azure", args: "PR URL: <PR_URL> のスレッド <threadId> のステータスを <new_status> に変更。")
```

API 実装詳細は connector プラグインの `skills/azure/references/pr-operations.md` を参照。

### 5.2 GitHub（connector:github 委譲）

> **委譲設計**: GitHub の全 PR 操作は `connector:github` に委譲。pr-review から直接 `gh` CLI を実行しない。

[再開時の照合規則](../../code-review/references/state/state-management.md) に従い、同一行スレッドのノード ID と先頭コメントの数値 ID の対応を確認する。どちらかが不足・不一致なら操作しない。

**reply（既存コメントへの返信）:**

```text
invoke(skill: "connector:github", args: "PR URL: <PR_URL> の先頭レビューコメント <fullDatabaseId> に返信。本文: <reply_content>。")
```

**status 更新（resolve）:**

```text
invoke(skill: "connector:github", args: "PR URL: <PR_URL> の行スレッド <PullRequestReviewThread.id> を resolve。")
```

API 実装詳細は connector プラグインの `skills/github/references/pr-operations.md` を参照。

---

## 6. 関連リファレンス

- `comment-status-policy.md` — 安全方針（auto-resolve=false が既定 / 自著限定 / Bot 識別子）
- `${PACKAGE_DIR}/references/comment-resolution-judge.md` — 解消判定アルゴリズム（コード修正系 / テスト追加系 / ドキュメント系）
- `author-identity.md` — 自著判定の詳細（GitHub login / クラウド ADO UPN / NTLM 3 形式）
- `azure-devops-tfs-ntlm.md` セクション 5（status 更新）/ セクション 7（既存スレッドへの reply）— TFS NTLM API
- `github.md` — GitHub の reply / resolve API
