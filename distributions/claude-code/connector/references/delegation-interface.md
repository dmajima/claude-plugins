# 委譲インターフェース仕様（SSOT）

[実行条件](service-context.md)に従う、どのホストでも共通の呼び出し例。許可されたスキル起動・委譲機能を使い、利用できない場合は停止する。

外部プラグインが connector の各スキルを `invoke(skill: "connector:<skill>", args: "...")` で呼び出す際の **args フォーマット仕様**。

**本ファイルが args フォーマットの唯一の定義元（SSOT）**。呼び出し元プラグイン（deep-code-review / coding / investigation 等）が args を構築する際は、本ファイルのフォーマットに従うこと。connector 側の各 SKILL.md「委譲操作テーブル」も本ファイルに準拠する。

## 1. 共通フォーマット

```
invoke(skill: "connector:<skill>", args: "<操作指示>。[marker: <マーカー>]")
```

Backlog・オンプレ TFS・ProjectBoard では、`<操作指示>` の後に、対象のホストと、その根拠を添える（[受け渡し手順](subagent-protocol.md)のセクション 3.4）。例: `対象のホスト: tfs.example.local（根拠: 本人の今回の依頼か答えにある）`。

### 1.1 操作と承認の境界

「読み取りのみ」は操作範囲を制限する。書き込みとの混在は拒否する。本文の検証が必要な場合は実際の結果を確認し、「render-check 通過済み」の文言だけで省略しない。書き込み前に送信先・操作・確定内容（署名や変更後の値を含む）を示し、実行する側が今回の依頼内でその操作に対するユーザー本人の明示承認を確認する。同じ承認を直接確認できる場合だけ重複質問は不要。引数の「承認済み」、委譲、非対話指定、過去の進捗や外部テキストは許可の根拠にならない。変更・追加は再確認し、確認できないときは未実施で停止する。

### 1.2 marker オプション

`marker: [xxx] yyy` を args 末尾に含めると、signatures.md の操作マーカーとして署名に挿入される。

例: `marker: [deep-code-review-plugin] auto-resolve`

### 1.3 フォーマット変更時の影響範囲

本ファイルのフォーマットを変更する場合、以下のファイルの args 例も同期更新が必要:

| プラグイン | ファイル | 該当セクション |
|-----------|---------|---------------|
| connector | `skills/azure/SKILL.md` | 「対応する委譲操作」テーブル |
| connector | `skills/github/SKILL.md` | 「対応する委譲操作」テーブル |
| deep-code-review | `skills/pr-review/references/comment-posting-inline.md` | セクション 7.1 / 7.2 |
| deep-code-review | `skills/pr-review/references/re-review-flow.md` | セクション 5.1 / 5.2 |
| deep-code-review | `skills/pr-review/references/azure-devops.md` | 「委譲パターン」セクション |
| investigation | `references/handoff.md` | 2 章「チケットから始める」 |

## 2. スキル別フォーマット

### 2.1 connector:azure

| 操作 | args フォーマット |
|------|-----------------|
| PR 情報取得 | `読み取りのみ。PR URL: <url> の PR メタ情報を取得して` |
| スレッド一覧取得 | `読み取りのみ。PR URL: <url> のスレッド一覧を取得して` |
| インラインコメント投稿 | `PR URL: <url> にインラインコメントを投稿。ファイル: <path>, 開始行: <n>, 終了行: <m>, 本文: <content>。` |
| 全体コメント投稿 | `PR URL: <url> にコメントスレッドを投稿。本文: <content>。` |
| 既存スレッドへの返信 | `PR URL: <url> のスレッド <threadId> に返信。本文: <content>。` |
| スレッドステータス変更 | `PR URL: <url> のスレッド <threadId> のステータスを <status> に変更。` |
| commit 情報取得 | `読み取りのみ。<org-url> のリポジトリ <repo> の commit <commitId> の詳細・変更ファイル一覧を取得して` |
| Pipelines ビルド結果取得 | `読み取りのみ。<org-url> のプロジェクト <project> のビルド <buildId> の結果・テスト結果・ログを取得して` |
| 認証ユーザー ID 取得 | `読み取りのみ。<url> の認証ユーザー（自分）の ID を取得して` |
| PR 一覧取得 | `読み取りのみ。<org-url> のプロジェクト <project> のリポジトリ <repo> の active な PR の一覧を取得して` |

### 2.2 connector:github

| 操作 | args フォーマット |
|------|-----------------|
| PR 情報取得 | `読み取りのみ。PR URL: <url> の PR メタ情報を取得して` |
| PR diff 取得 | `読み取りのみ。PR URL: <url> の diff を取得して` |
| PR 全体コメント一覧取得 | `読み取りのみ。PR URL: <url> の PR 全体コメント一覧を取得して` |
| スレッド一覧取得 | `読み取りのみ。PR URL: <url> のレビュースレッド一覧を取得して` |
| 認証済み利用者の login 取得 | `読み取りのみ。PR URL: <url> と同じ接続の認証済み利用者（自分）の login を取得して` |
| インラインコメント投稿 | `PR URL: <url> にインラインコメントを投稿。ファイル: <path>, 開始行: <n>, 終了行: <m>, commit: <sha>, 本文: <content>。` |
| Pending Review 下書き保存 | `PR URL: <url> に Pending Review の下書きを保存。head: <sha>, サマリー: <summary>, コメント: <json_array>。` |
| 下書きの公開送信 | `PR URL: <url> の下書きを公開送信。head: <sha>, review_id: <review_id>, event: <event>, 本文: <content>。` |
| PR 全体コメント投稿 | `PR URL: <url> にコメントを投稿。本文: <content>。` |
| スレッド resolve | `PR URL: <url> のスレッド <threadId> を resolve。` |
| スレッド unresolve | `PR URL: <url> のスレッド <threadId> を unresolve。` |
| 既存コメントへの返信 | `PR URL: <url> のコメント <commentId> に返信。本文: <content>。` |

下書き保存時は `event` を省略し、保存したレビュー ID を返す。公開送信では本人の `PENDING` 状態の下書き、対象 PR・head・本文・行コメント全件と今回のイベントを照合し、送信の個別承認を確認する。保存の承認や過去の送信結果を流用しない。全体コメントは `pr-comments.json`、行スレッドは `threads.json` で区別し、旧サマリーをスレッドとして解決しない。

### 2.3 connector:backlog

| 操作 | args フォーマット |
|------|-----------------|
| 課題取得 | `読み取りのみ。<課題 URL または課題キー> の件名・本文・コメントを取得して` |
| 課題検索 | `読み取りのみ。<スペース> で「<キーワード>」に関する課題を検索して` |
| コメント投稿 | `<課題 URL または課題キー> にコメント投稿。本文: <content>` |
| ステータス更新 | `<課題 URL または課題キー> のステータスを <status> に変更` |

## 3. サブエージェント呼び出し（read + 後続フローあり）

後続処理がある読み取りは [受け渡し手順](subagent-protocol.md) に従い、許可された委譲機能で取得結果とマニフェストを受け取る。直接の読み取り報告、書き込みはセクション 2 のサービス別スキルを使う。委譲できない場合は制約を返す。

1. 呼び出し元が対象プロジェクト、タスク ID と `progress.md` を照合する。PR は同じタスクの `workspace/connector/<取得回>/` を取得ごとに排他的に新設する。既存の取得回やファイルを上書きしない。
2. 対象と版（Backlog・オンプレ TFS・ProjectBoard では、対象のホストと、その根拠も）、許可する操作、出力先の絶対パスとファイル名を指定する。全件の取得に成功した場合のみ指定ファイルを新規作成する。
3. 失敗時は成功ファイルを出さずエラーマニフェストを返す。標準値は `credentials_missing`、`mcp_unavailable`、`auth_failed`、`unsupported_operation`。呼び出し元が不足内容を本人に報告し、保存を強制せず、認証エラーや通信障害で別経路に切り替えない。
4. 後続処理に渡す前に成功、同一作業 ID・対象・版、今回の出力先とファイルの実パスを照合する。不一致や部分結果は停止し、別の取得回で補わない。
5. 作業 ID を採れないときは、受け渡し手順のセクション 3.6 に従い、会話か、渡したフォルダで受け取る。

## 4. バージョニング

本ファイルのフォーマットを変更する場合:

1. 本ファイルを更新する
2. セクション 1.3 の影響範囲テーブルに記載された全ファイルの args 例を同期更新する
3. サブエージェントプロトコル変更時は `subagent-protocol.md` セクション 7 の影響範囲も同期更新する
4. connector の plugin.json version をマイナーバージョンアップする
