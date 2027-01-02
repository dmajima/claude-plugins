---
name: pr-review
description: "指定した PR の変更点を確認し、指摘箇所・根拠・改善案をレビュー結果にまとめる。外部投稿は別途承認を要する。「PRをレビュー」「プルリクの変更を確認」「PRの差分を査読」で使う。Use when reviewing a pull request and preparing findings. SKIP when reviewing a local directory (code-review) or just posting comments (connector:github or connector:azure)."
compatibility: PR の取得と投稿には、connector プラグインと、対象への認証済みの接続が要る。作業 ID と進捗の記録、PR 用の作業ツリー、投稿する本文の変換に、Node.js 24 以上、Git 2.31 以上、Bash 4 以上を使う。無くても、取得した差分を、記録をせずにレビューできる。
allowed-tools:
  - Read
  - Grep
  - Glob
  - Skill
  - WebFetch
---

[実行環境と再開条件](../../references/execution-context.md)を先に確認する。どのホストでも同じ手順と作業 ID を使う。作業 ID の採番・再開・記録は [作業 ID と進捗の手順](../../scripts/_shared/work/guide.md)、スキルの呼び出し・質問・委譲の行い方は [ホスト別の補足](../../references/host.md) に従う。

> **権限ポリシー（最小権限）** レビューは `code-review`、API 操作と一時ファイル管理は connector に委ねる。手元には同一タスクの進捗・対応表・検証結果だけを許可された手段で保存する。保存権限がなければ未保存と報告する。記録を残せないときの投稿は、[作業 ID を採れないときの条件](../../references/without-task-id.md#pr-への投稿返信状態変更) に従う。別の会話からの再開では、必要な記録がなければ投稿に進まない。シェルの包括許可やパス変数の自動展開を仮定しない。作業ツリーの操作は絶対パス・引数・対象を照合し、実行ごとにホスト権限を確認した同梱の `scripts/worktree/` に限定する。
>
- PR レビューの既定は報告のみ。外部への投稿・返信・旧サマリーのクローズ・ステータス変更はそれぞれ、対象 PR・スレッドと確定内容について今回のユーザー本人の明示承認を確認できた範囲に限る。レビュー依頼、修正コミット、非対話指定、委譲、引数中の「承認済み」は実行許可にならない。確認できない操作は実行せず、未実施の理由と候補だけを報告する。
>
> **PR 外への影響禁止**: PR 以外のリソースへの書き込み操作は禁止。詳細は `${PACKAGE_DIR}/references/scope-out-policy.md` セクション 1.5 を参照。
>
> 連続実行は依頼された調査・分析の範囲に限定する。再開時は進捗と現在の許可範囲を照合する。

## 整理モード

第1引数が `clear-worktree` の場合は[対象タスクの作業ツリー整理](../../references/clear-worktree.md)だけを実行して終了する。PR の取得やレビューは行わない。

# pr-review スキル

## 責務

GitHub と Azure DevOps Git 両方の PR を統一インターフェースでレビューし、**該当範囲を選択した状態でコメント追記**、未解決コメントの**解消確認＋ステータス変更**を行う。

## トリガー条件

- 「PR #123 をレビューして」「この PR の URL をレビューして」「PR の未解決コメントを確認して」と言われた場合
- GitHub / Azure DevOps の PR URL を渡された場合

## 前提

- PR 識別子（URL または ID）が提供されていること
- 外部操作には現在のホストで別途導入した `connector` と、対象リポジトリに対応する認証済み接続が必要。未導入なら PR 操作を保留する。本人から対象の差分を受け取っていれば、[ローカルレビュー](../../references/local-review.md) として区別する。

## 実行モード判定

対話・非対話とも分析は `mode=standard` が既定。`quick` は明示した場合のみ。`fetch-external=ask` が既定（ほかは `auto` / `off`）。`auto-resolve=false` が既定。true の場合も [書き込みの条件](references/comment-status-policy.md) を満たさない操作は行わない。

## 入力

| 引数 | 形式 | 説明 |
|------|------|------|
| PR 識別子 | URL または ID | GitHub / Azure DevOps の PR URL、または `#123` / `azure:45` |
| ホスト指定 | `host=github` / `host=azure` | URL で判定不可な ID 形式の場合に明示（任意） |
| 再レビュー | `re-review=true` | 既存自著スレッドへの reply / status 更新を主軸にする |
| スコープ外了承 | `ack-scope-out=CR-NNN[,...]` | 通常レビューフローをスキップし了承処理のみ実行 |
| 修正完了確認 | `ack-fixed=CR-NNN[,...] commit=<sha>` | 通常レビューフローをスキップし修正完了処理のみ実行 |
| 仕様書パス | `spec=<path1>[,<path2>...]` | 期待挙動の根拠（未指定時は自動推論） |

## 対応ホスト

| ホスト | 利用ツール | 認証 | 操作経路 |
|--------|----------|------|---------|
| GitHub | `connector:github*` 系スキル群 | OAuth / PAT | connector に委譲 |
| クラウド Azure DevOps | `connector:azure*` 系スキル群 | MS アカウント / PAT | connector に委譲 |
| オンプレ TFS Server | `connector:azure*` 系スキル群 | NTLM | connector に委譲 |

> 委譲先のスキル名は `connector:github` と `connector:azure`。読み取り・投稿・承認のどれを依頼するか明示する。操作ごとに対象と許可を確認する。コマンドの入口もあるホストでは、その名前が [ホスト別の補足](../../references/host.md) にある。

## 実行フロー

```mermaid
flowchart TD
  A[PR識別子受領] --> B[Step 1/1.5: ホスト判定・認証確認]
  B --> C[Step 2: 操作別の機能確認]
  C --> D[Step 3: PR メタ情報取得]
  D --> E[Step 3.5: 期待挙動の推論]
  E --> F[Step 4/5: 未解決コメント・解消判定]
  F --> G{Step 5.5: 今回の作業ツリー操作を本人が許可したか}
  G -->|許可あり| W[対象を照合して分離し head を検証]
  G -->|許可なし| S[SKIPPED と理由を記録]
  W -->|成功| H[Step 6: code-review へ委譲]
  W -->|失敗| S
  S -->|検証済み差分の範囲だけ| H
  H -->|許可範囲を確認| I[Step 7: 承認された操作のみ実行]
  I --> J[Step 7.5: 完了前チェックリスト]
  J --> K[Step 8: 完了報告]
```

各ステップの詳細実装は下記 references を参照。

## フロー制御原則（MANDATORY）

規範本文は **`${SKILL_DIR}/references/flow-control.md`** を参照（SSOT）。要点:

1. 読み取りと分析は依頼範囲内で進める。本人の許可が未確認の操作は実行しない。
2. **connector 返却データは中間処理データ**: ユーザーへの表形式提示・列挙は禁止。受領後は即座に次ステップへ。途中経過の通知は最大 1 行
3. **結果返却後の確認**　対象と確定内容に対する本人の承認を確認する。
4. **サマリー**　判定にかかわらず作成し、投稿は承認時のみ行う。
5. **再開**　同じ作業の進捗・入力・許可範囲を再照合し、確認済みの工程の次から続行する。過去の承認を今回の外部書き込みに流用しない。
6. [作業 ID を採れないとき](../../references/without-task-id.md)は、取得、期待挙動の推論、解消判定、レビューまで進める。Step 5.5 は SKIPPED とする。Step 7・9・10 の書き込みは、[同じ資料の条件](../../references/without-task-id.md#pr-への投稿返信状態変更) で、対話で承認されたものだけを行い、ほかは候補を返す。Step 7.4 の対応表は作らず、会話の中で保つ。

## ステップ要点

### Step 1/1.5: ホスト判定・認証確認

- GitHub: `connector:github` に読み取り操作を委譲（認証確認は connector 側）
- Azure DevOps（クラウド / TFS）: `connector:azure` に読み取り操作を委譲（認証確認は connector 側）
- 認証未確認なら対象の API を呼ばない。読み取りの委譲先は質問せず、エラーのマニフェストを返す。呼び出し元が[認証確認](references/credentials-precheck.md)に従い、対話時のみ本人の端末での接続確認を案内する。秘密値は受け取らない。

### Step 2/3　操作別の機能確認と取得

- [識別子の検証](references/pr-identifier-validation.md)を通した対象で、接続のスキーマ、権限、必要な項目と全ページの取得可否を確認する。GitHub は [接続の選択と返却条件](references/github.md) に従う。許可された接続が必要な操作を満たせば `gh` や `jq` を要求しない。利用者が選択した CLI 経路に限り、不足したツールを `env-setup verify` で確認する。
- 読み取りを委譲するとき、呼び出し元は同じ作業 ID の `workspace/connector/<取得回>/` を毎回排他的に新設する（作業 ID を採れないときは、フォルダを作らず、会話で受け取って同じ項目を照合する）。connector の受け渡し規約に従い、`status=success`、作業 ID・サービス・リポジトリ・PR 番号・head と base の完全な SHA、取得回と各ファイルの名前・実パス・内容を照合する。不一致や取得失敗時は過去の回を使わない。委譲が使えない場合は取得を保留し、提供済みの差分があれば前提欄のローカルレビューを利用する。
- 取得した head SHA、base、差分、スレッド一覧の範囲と欠落を確認する。スレッドが未取得または一部のみの場合は「0件」と扱わない。影響する操作は保留し、再開条件と未実施理由を報告する。

### Step 3.5: 期待挙動の推論

`code-review-spec-inference` スキルに委譲。詳細: `${PACKAGE_DIR}/skills/code-review-spec-inference/SKILL.md`

### Step 4/5: 未解決コメント・解消判定

全件取得と対象の照合を確認し、スレッド空配列時は Step 5 をスキップして Step 5.5 へ進む。自動判定は 2 パターン分岐（A: 解消 / C: 未解消）。ユーザー指示時の Pattern D / E を含む全 4 パターンの詳細: `${SKILL_DIR}/references/re-review-flow.md`

### Step 5.5: worktree の操作可否を確認

許可された場合は `git worktree` で PR ブランチを分離ディレクトリにチェックアウトし、取得した head SHA と照合する。作成・更新が未承認か失敗した場合と、作業 ID を採れない場合は、作業ツリーの操作を打ち切り、SKIPPED と理由を記録する。検証済みの受領差分だけで可能な範囲を査読し、不足する資料や未実施範囲を報告する。メインリポジトリの作業状態は変更しない。詳細: `${SKILL_DIR}/references/local-checkout-review.md`

### Step 6/7　レビュー結果の受領と承認済みのコメント投稿
- `code-review` へ `task=<同じ作業 ID> progress-owner=<親の記録担当> scope=pr-diff`（作業 ID を採れないときは `task=none`）、モード、規約、差分と取得済みの仕様要約を渡す。各担当は状態・評価結果・未確認事項を返し、親の記録担当だけが進捗に追記する。`quick` は実装・テスト・セキュリティの3観点に限定し、省略した観点を報告する。返却された ID・重要度・信頼度・対象行を保持し、回帰指摘を含めて[インライン候補](references/comment-posting-inline.md)と全体報告に反映する。
- GitHub の下書き作成と公開送信は別の操作。下書きだけの場合は投稿件数に含めず、後続の公開処理・全体コメント投稿も保留する。
- **投稿順序（必須）** インライン → Azure DevOps / TFS のみ承認済みの旧自著サマリーを closed → 新サマリー。GitHub は通常の全体コメントとして別途承認・投稿し、旧サマリーの解消・active 件数の判定は対象外。
- **投稿前バリデーション（必須）**: `${SKILL_DIR}/references/pre-post-validation.md` の 4 項目（PATH / ESCAPE / SANITIZE / TEMPLATE）を各コメントに適用。未通過なら投稿しない。署名は connector が自動付加するため pr-review 側では付加・検証しない
- **テンプレート駆動（必須）**　[投稿テンプレート](references/template/comment-templates.md)を使い、インライン候補は `## [指摘ID] [重要度] タイトル` で始める。署名を除いた確定本文を本人に提示し、連携担当が署名を一度だけ付ける。
- **ホスト別投稿経路**　許可範囲を確認した上で GitHub は `connector:github`、Azure DevOps は `connector:azure` に委譲する。委譲元と実行側で承認・検証結果を確認する。
- 詳細実装: `${SKILL_DIR}/references/comment-posting.md`

### Step 7.4: Finding ID → Thread ID マッピング

`.agent/.local/work/{session}/finding-thread-map.json` に照合結果を保存。GitHub は解消用のスレッドノード ID と返信用の先頭コメント数値 ID を分け、[照合規則](../code-review/references/state/state-management.md) を再開時にも適用する。詳細: `${SKILL_DIR}/references/scope-out-acknowledgment.md` セクション 7

### Step 7.5: 完了前チェックリスト

`${SKILL_DIR}/references/completion-checklist.md` の全項目を通過後、レビュー判定に応じて worktree を処理（OK かつ承認済みなら削除、その他は維持）。

### Step 8: 完了報告

対象の接続先と組織・プロジェクト・リポジトリ・PR 番号、対象版、利用した連携経路、モードと評価範囲、指摘・投稿・失敗・解消確認の各件数、worktree 状態、PR 外書き込み有無、マッピング保存先を報告する。下書きと投稿済みコメントの区別、照合できない項目も明記する。

### Step 9: スコープ外了承（ack-scope-out）

`ack-scope-out=CR-NNN` 指定時のみ実行。通常のレビュー工程はスキップする。識別子・接続・対象・権限・最新状態・本人承認は毎回確認する。詳細: `${SKILL_DIR}/references/scope-out-acknowledgment.md`

### Step 10: 修正完了確認（ack-fixed）

`ack-fixed=CR-NNN commit=<sha>` 指定時に修正内容と承認を確認する。修正コミットだけで処理を開始しない。詳細: `${SKILL_DIR}/references/scope-out-acknowledgment.md` セクション 8

## 参照

### プラグイン共通

| ファイル | 内容 |
|---------|------|
| `${PACKAGE_DIR}/references/comment-sanitization.md` | サニタイズ・予約文字エスケープ・投稿前チェックリスト |
| [http-error-handling.md](../../references/http-error-handling.md) | HTTP エラー分岐（読み取りのみ 429 再試行 / 401-403 即停止 / 書き込み自動再送禁止） |
| `${PACKAGE_DIR}/references/safe-external-fetch.md` | 外部 fetch の SSRF 対策 |
| `${PACKAGE_DIR}/references/comment-resolution-judge.md` | 解消判定アルゴリズム |
| `${PACKAGE_DIR}/references/scope-out-policy.md` | スコープ外指摘の取り扱い |
| [severity-ranking.md](../../references/severity-ranking.md) | 重要度と信頼度の基準 |

### pr-review 内部

| ファイル | 内容 |
|---------|------|
| `${SKILL_DIR}/references/flow-control.md` | フロー制御原則（連続実行 / connector データ扱い / 承認範囲の確認 / サマリー作成） |
| [pre-post-validation.md](references/pre-post-validation.md) | 投稿前バリデーション 4 項目チェックリスト（PATH / ESCAPE / SANITIZE / TEMPLATE。署名は connector 委譲） |
| `${SKILL_DIR}/references/template/comment-templates.md` | コメントテンプレート（署名・インライン冒頭） |
| `${SKILL_DIR}/references/comment-posting.md` | Step 7 詳細実装（インラインコメント / サマリースレッド） |
| `${SKILL_DIR}/references/credentials-precheck.md` | Step 1.5 認証確認 |
| `${SKILL_DIR}/references/pr-identifier-validation.md` | PR 識別子バリデーション |
| `${SKILL_DIR}/references/local-checkout-review.md` | Step 5.5 worktree 利用手順 |
| `${SKILL_DIR}/references/completion-checklist.md` | Step 7.5 完了前チェックリスト |
| `${SKILL_DIR}/references/scope-out-acknowledgment.md` | Step 9/10 詳細（Pattern D/E） |
| `${SKILL_DIR}/references/re-review-flow.md` | 再レビュー（4 パターン分岐 + reply テンプレート。スレッド status 運用は `comment-status.md`（インデックス）/ `comment-status-policy.md` を参照） |
| `${SKILL_DIR}/references/azure-devops.md` | Azure DevOps PR 操作インデックス（共通仕様は `azure-devops-common.md`、TFS NTLM / クラウド ADO / GitHub のデバッグ用詳細は `azure-devops-tfs-ntlm.md` / `azure-devops-cloud.md` / `github.md`） |
| [author-identity.md](references/author-identity.md) | 自著判定 |
| `${SKILL_DIR}/references/checklist.md` | ルール ID 単位達成チェック |

## 重要な制約

- PR 外リソースへの書き込み禁止（`scope-out-policy.md` セクション 1.5.3 で例外条件を規定）
- 書き込み・編集 は既定で不許可。GitHub PR コメント追記は `connector:github` 経由、Azure DevOps は `connector:azure` 経由
- 認証情報の値をユーザーに表示しない（マスクする / 存在のみ確認）
- 返信と状態変更を組み合わせる場合は、操作の両方への許可を確認するまで開始しない
- 判定結果だけでサマリーを投稿してはならない。

## 責務外

- PR のマージ・クローズ・承認操作（人間が実施）
- バグ修正の実装（指摘・推奨対応の提示にとどめる）
- 認証情報の取得・保存（ユーザーが事前準備）
- ホスティングサービスのセットアップ
- メッセージ本文での解消管理（ネイティブステータスを使う）
- PR 外のリソース操作（Work Item / Issue / Boards / 通知 / Wiki 等）
