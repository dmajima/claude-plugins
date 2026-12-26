# github

GitHub の PR 操作を、現在のホストの認証済み接続で行います。接続や必要機能がない場合は本人の選択で `gh` も使えます。

Claude Code では `/connector:github`、Codex では `$connector:github` で同じ [スキル](SKILL.md) を指定できます。

## このドキュメントについて

この README は人間向けのリファレンスです。Claude Code と Codex は実行時にこの README を参照せず、[スキル定義](SKILL.md) と参照資料に従います。

## 提供機能

| 機能 | 説明 |
|------|------|
| PR 情報取得 | PR メタ情報・変更ファイル一覧・差分・コミット履歴 |
| インラインコメント投稿 | ファイルパス・行範囲指定付きコメント（単一行 / 複数行） |
| Pending Review の作成 | 複数のインラインコメントを下書き保存。公開送信は別途承認が必要 |
| 下書きの公開送信 | 本人のレビュー ID、head、イベント、最終内容を照合して個別承認 |
| PR 全体コメント一覧取得・投稿 | サマリーを含む全体コメントの取得と投稿。行スレッドとは区別 |
| レビュースレッド取得 | 各ページのスレッド・コメントと解決状態を取得 |
| スレッド resolve/unresolve | スレッドの解決・再オープン |
| 既存コメントへの返信 | レビューコメントへの返信。PR 全体への新規コメントと区別する |

## 使い方

### Claude Code の短縮コマンド

| コマンド | 操作 |
|---------|------|
| `/connector:github-read` | PR 情報取得・diff・スレッド一覧（読み取り専用） |
| `/connector:github-post` | コメント投稿・Pending Review・スレッド resolve |

### 他プラグインからの委譲呼び出し

```text
invoke(skill: "connector:github", args: "PR URL: https://github.com/owner/repo/pull/42 にインラインコメントを投稿。ファイル: src/auth.ts, 開始行: 30, 終了行: 35, commit: <確認済みの head SHA>, 本文: セキュリティ上の懸念。")
```

Codex は `$connector:github operation=github-read` または `$connector:github operation=github-post` の後に対象と依頼内容を指定します。実行前に head と必要な差分、対象スレッドを確認します。書き込み前には署名付きの確定本文や変更後の状態を確認し、下表の承認を行います。

## 呼び出しパターン

| パターン | 呼び出し元 | 安全ゲート |
|---------|-----------|-----------|
| A: ユーザー直接 | 自然言語 / コマンド | ユーザー承認必須 |
| B: 他プラグイン委譲 | deep-code-review 等 | ユーザー本人の個別承認が必要 |

## 導入手順

[プラグインの導入方法](../../README.md) で利用するホストの手順を確認してください。

### 前提

- Claude Code または Codex に connector を導入します。
- [操作別の必要機能](references/pr-operations.md)とアカウント・権限を確認します。対応する GitHub 接続があれば `gh`、`jq`、特定のホスト専用プラグインは不要です。
- 必要機能がなく本人が CLI を選ぶ場合に限り、`gh` の導入と対象アカウントの認証が必要です。権限拒否や結果不明時に経路を変更したり、自動再送したりしません。

### 起動方法

「使い方」のトリガーフレーズ / コマンドで自動起動します。追加のセットアップは不要です。

## ファイル構成

[評価一覧](evals/README.md) に入力例と期待結果をまとめています。

```
skills/github/
├── SKILL.md                          # スキル定義
├── README.md                         # 本ファイル（人間向けリファレンス）
├── references/
│   ├── pr-operations.md              # 操作別の必要機能と CLI 手順
│   └── scripts/
│       ├── graphql/review-threads.graphql
│       └── operations/plan.mjs        # 経路確認用の関数
└── evals/                             # 動作例と期待結果、check-routes.mjs
```
