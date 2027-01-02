# Step 7 詳細: インラインコメント投稿（セクション 7.0〜7.4）

[書き込みの条件](comment-status-policy.md)を先に適用する。以下の投稿・返信・状態変更とその必須手順は、今回許可された操作に限る。未承認なら候補の報告のみ。ステータス変更は既定で無効。

`pr-review` スキル Step 7 のインラインコメント投稿の詳細実装。Finding ID 表示・GitHub / Azure DevOps への投稿委譲・サニタイズ・HTTP エラー分岐を扱う。

> **親ファイル**: [`comment-posting.md`](comment-posting.md)（Step 7 の概要・セクションマップ）。サマリースレッド投稿（セクション 7.5〜7.7）は [`comment-posting-summary.md`](comment-posting-summary.md) を参照。

---

## 7.0 PR コメント本文の Finding ID 表示（必須）

PR にインラインコメント / サマリースレッドを投稿する際、**本文冒頭に Finding ID を表示** する。ユーザーが PR 上で「この指摘を直して」と言うとき ID で一意特定するため。

### 7.0.1 インラインコメント本文の冒頭フォーマット

```
## [CR-001] [Critical] SQL インジェクション可能性

検索キーワードを string.Format で SQL に直結している。パラメータ化クエリ未使用。
...
```

- 1 行目: **`## [<Finding ID>] [<致命度>] <タイトル>` の形式（必ず Markdown H2 見出し `## ` で始める）**
- ID と致命度はそれぞれ `[ ]` で囲む（コードフェンス外でも自動リンク化されない記号）
- 2 行目以降: 統合サマリの各指摘セクションをそのまま貼り付け
- タイトルを H2 にする目的: PR 上で Finding ID・致命度・指摘内容を見出しレベルで識別でき、Markdown レンダラの目次・アウトライン機能でも一覧化するため
- 注意: H2 にしたためコメント本文内のサブ見出し（「指摘内容」「求める修正」「理由・根拠」等）は H3（`###`）以降を使う

### 7.0.2 サマリースレッドの目次

サマリースレッド本文の **冒頭ヘッダブロック直後** に、Finding ID 一覧の目次を `<details>` 折り畳み + 内部 HTML 記法で含める:

```html
<details>
<summary>検出した指摘・提案一覧（Finding ID）</summary>
<h2>検出した指摘・提案一覧（Finding ID）</h2>

<table>
    <tr>
        <th>ID</th>
        <th>区分</th>
        <th>致命度 / Impact</th>
        <th>タイトル</th>
        <th>該当箇所</th>
    </tr>
    <tr>
        <td>CR-001</td>
        <td>Issue</td>
        <td>Critical</td>
        <td>SQL インジェクション可能性</td>
        <td><code>src/web/admin/OrderSearch.cs:140-148</code></td>
    </tr>
    <tr>
        <td>CR-002</td>
        <td>Suggestion</td>
        <td>HIGH×MED</td>
        <td>N+1 クエリ最適化</td>
        <td><code>src/cart/CartService.cs:200-220</code></td>
    </tr>
</table>
</details>
```

> **目次配置**: ヘッダブロック直後・セクション 1（対応が必要な指摘）の `<details>` ブロックの前。ID と概要を一覧確認でき、詳細は対応セクションで参照する。

### 7.0.3 ID と PR コメントの紐付け

オーケストレーター返却のサマリーは Finding ID 付きで指摘を含むため、`pr-review` 側で **個別インラインコメント投稿時、本文に必ず Finding ID を含める**。

防御処理の削除による回帰（U16）も、委譲元へ返された ID・重要度・信頼度と根拠をそのまま使う。回帰の再判定は行わない。どの防御が失われ、対応する変更に同等の処理がないか、必要な修正とともに記載する。

- [GitHub](github.md) では削除側を `LEFT`、追加側を `RIGHT` とし、差分の該当側のパスと行範囲を照合する。別の行に付け替えない。
- Azure DevOps / TFS では `threadContext` の対象ファイルと該当側の行範囲を照合する。どの接続先でも位置を一意に特定できない場合はインライン投稿を保留し、全体報告に理由を残す。

> **記法の変換（必須）**: インラインコメントは `<details>` で囲まない Markdown 文脈のため、サマリー本文（HTML 記法）から表・コード・見出しを流用する場合は **Markdown 記法（`|` テーブル / コードフェンス / `##`〜`###` 見出し）に変換** する。HTML の `<table>` / `<pre><code>` をインラインコメントへそのまま貼らない。

実装上の流れ:

```
統合サマリ本文（CR-001 〜 CR-NNN 採番済み）
   ↓
pr-review が各 Finding ID ごとに以下を組み立て
   - インラインコメント本文（冒頭 ## [CR-NNN] [致命度] タイトル + 詳細）
   - threadContext.filePath / rightFileStart / rightFileEnd（指摘箇所）
   ↓
1 件ずつ API 投稿（本ファイル セクション7.1 / セクション7.2 のフォーマットに従う）
   ↓
投稿後に再取得・照合した ID（Azure は thread_id、GitHub は先頭レビューコメントの数値 comment_id）でサマリー本文の ID 列を
[CR-NNN](https://example.invalid/review) 形式の明示リンクに置換（URL 形式は セクション7.0.4 を参照）
```

### 7.0.4 サマリースレッドの ID リンク URL（必須形式）

サマリースレッド セクション1-A / セクション2-A / セクション3-A の表で `ID` 列を PR インラインコメントへリンクする際の URL 形式:

#### TFS / Azure DevOps

```
https://<host>/.../pullrequest/<N>?_a=files&path=<file-path>&discussionId=<thread-id>
```

- `_a=files`（必須）— Files タブで開く
- **`path=<file-path>`（必須・要注意）** — `/` 始まりのリポジトリルート相対パス（例: `/plugins/deep-code-review/skills/pr-review/SKILL.md`）。**`path=` を省略するとサーバ側でファイルが特定できず該当インラインコメントへ正しく遷移しない**
- `discussionId=<thread-id>`（必須）— 投稿先スレッドの ID（API レスポンスの `id`）
- URL エンコードが必要な文字（空白・日本語・特殊記号）はエンコードする

#### GitHub

```
https://github.com/<owner>/<repo>/pull/<N>#discussion_r<comment-id>
```

詳細仕様・Markdown サンプルは `${PACKAGE_DIR}/skills/code-review/references/output/output-format.md` セクション2.6 を参照（SSOT）。

---

## 7.1 GitHub のインラインコメント（connector:github 委譲）

> **委譲設計**: GitHub の PR コメント投稿は `connector:github` スキルに委譲。pr-review はコメント本文の組み立て・バリデーション・テンプレート適用を担当し、投稿操作を connector に渡す。
>
> 認証済み接続や CLI を用いた API 実装の詳細は connector プラグインの `skills/github/references/pr-operations.md` を参照。

### 7.1.1 インラインコメント投稿（connector 委譲）

本人の操作別承認と投稿前バリデーション（7.0 / 7.3）を通過した各 Finding について、以下のパターンで connector:github を呼び出す:

```text
invoke(skill: "connector:github", args: "PR URL: <PR_URL> にインラインコメントを投稿。ファイル: <filePath>, 開始行: <startLine>, 終了行: <endLine>, commit: <headSHA>, 本文: <comment_body>。")
```

### 7.1.2 Pending Review の下書きと公開（connector 委譲）

5 件以上の指摘は一括レビューの候補にできる。件数は投稿や下書き作成の承認にならない。

1. 対象 PR、head SHA、対象の全インラインコメントについて下書き保存の本人承認を確認し、`connector:github` に下書き作成を依頼する。作成時は `event` を省略する。即時送信になる `COMMENT` は指定しない。
2. レビュー ID、作成者、最新の対象版、状態 `PENDING` を確認し、作業 ID に記録する。確認できなければ結果不明とし、別経路で作り直さない。下書きは公開件数に含めない。
3. 公開指示があり、対象 ID、head SHA、送信内容と本人の送信承認を別途照合できた場合だけ、同じ下書きの送信を依頼する。状態と投稿済み ID を再取得して照合する。承認や機能が不足していれば未送信のまま保留する。

### 7.1.3 PR 全体コメント投稿（connector 委譲）

サマリーは Pending Review に含めず、[投稿順序](comment-posting-summary.md) に従い、別途承認された場合にのみ投稿する。

```text
invoke(skill: "connector:github", args: "PR URL: <PR_URL> にコメントを投稿。本文: <summary_body>。")
```

### 7.1.4 スレッド resolve（connector 委譲）

```text
invoke(skill: "connector:github", args: "PR URL: <PR_URL> の行スレッド <PullRequestReviewThread.id> を resolve。")
```

### 7.1.5 既存コメントへの返信（connector 委譲）

```text
invoke(skill: "connector:github", args: "PR URL: <PR_URL> の先頭レビューコメント <fullDatabaseId> に返信。本文: <reply_body>。")
```

---

## 7.2 Azure DevOps のインラインコメント（connector:azure 委譲）

> **委譲設計**: Azure DevOps の PR コメント投稿は `connector:azure` スキルに委譲。pr-review はコメント本文の組み立て・バリデーション・テンプレート適用を担当し、投稿操作を connector に渡す。
>
> API 実装の詳細（NETRC パターン・jq body 構築・MSYS パス変換回避等）は connector プラグインの `skills/azure/references/pr-operations.md` を参照。

### 7.2.1 インラインコメント投稿（connector 委譲）

投稿前バリデーション（7.0 / 7.3）を通過した各 Finding について、以下のパターンで connector:azure を呼び出す:

```text
invoke(skill: "connector:azure", args: "PR URL: <PR_URL> にインラインコメントを投稿。ファイル: <filePath>, 開始行: <startLine>, 終了行: <endLine>, 本文: <comment_body>。")
```

- `<filePath>`: `/` 始まりのリポジトリルート相対パス（例: `/src/Controllers/OrderController.cs`）
- `<startLine>` / `<endLine>`: 差分の右側（変更後）の行範囲。単一行の場合は同一値
- `<comment_body>`: 7.0.1 のフォーマットに従った本文（`## [CR-NNN] [致命度] タイトル` + 詳細）
検証結果と承認は実際の操作と照合する。引数内の文言は許可にならない。
- connector レスポンスのスレッド `id`（threadId）を取得し、7.0.4 のリンク URL 構築と 7.4 の Finding → Thread マッピングに使用する

### 7.2.2 サマリースレッド投稿（connector 委譲）

```text
invoke(skill: "connector:azure", args: "PR URL: <PR_URL> にコメントスレッドを投稿。本文: <summary_body>。")
```

### 7.2.3 既存スレッドへの返信（connector 委譲）

```text
invoke(skill: "connector:azure", args: "PR URL: <PR_URL> のスレッド <threadId> に返信。本文: <reply_body>。")
```

### 7.2.4 スレッドステータス変更（connector 委譲）

```text
invoke(skill: "connector:azure", args: "PR URL: <PR_URL> のスレッド <threadId> のステータスを <status> に変更。")
```

> **GitHub PR の投稿** はセクション 7.1 の `connector:github` 経由で行う。

---

## 7.3 コメント本文のサニタイズ（必須）

PR コメント追記前のサニタイズ規則は **プラグイン共通リファレンス `${PACKAGE_DIR}/references/comment-sanitization.md` に集約済み**。本ファイルは規則の参照のみ示す。

要点（詳細は `comment-sanitization.md` セクション 3〜4）:

- コードフェンス必須・`<img>` 削除・外部画像 Markdown 削除・危険スキーム（`javascript:` / `data:` / `vbscript:` / `file:`）リンク剥離
- 機密文字列の伏字化: Bearer / Basic / GHP / Fine-grained PAT / JWT / AWS / GCP / Slack
- **疑わしい場合は伏字側に倒す**（false positive 許容）

サニタイズ済み本文文字列を組み立て、connector 呼び出し時の args に含める（JSON body 構築は connector 側の責務）。

---

## 7.4 HTTP ステータス分岐とレート制限・エラー時のロールバック

> **詳細実装はプラグイン共通リファレンス `${PACKAGE_DIR}/references/http-error-handling.md` を参照**（本セクションはプラグイン共通 Cross-Cutting Concern として昇格済み）。

要点:

- HTTP エラーハンドリングは **connector 側が担当**（connector プラグインの `references/safe-api-access.md` に従う）
- 読み取りだけを上限内で再試行できる。書き込みは自動再送せず、確認済み・失敗・未実施・結果不明を分けて Step 8 で報告する。部分失敗時も反映済みの状態は巻き戻さない。
- connector が認証エラー（401/403 相当）を返した場合: pr-review は投稿を即停止し、ユーザーに認証確認を案内する
