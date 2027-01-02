# pr-review スキル

GitHub と Azure DevOps Git の両方に対応した PR レビュースキル。
PR の内容を読み取り、観点別スキルでレビューして指摘と解消状況を報告します。行範囲を指定したコメント投稿や状態変更は、対象と操作内容ごとに本人の承認を確認してから実行します。

## このドキュメントについて

この README は人間向けのリファレンスです。エージェントは実行時にこの README を参照せず、[スキル定義](SKILL.md) と参照資料に従います。

導入の手順と、名前で呼び出すときの書き方は、[プラグインの README](../../README.md) の導入手順にあります。

## 提供機能

| 機能 | 内容 |
|------|------|
| マルチホスト対応 | GitHub（`github.com`）/ Azure DevOps（`dev.azure.com` / TFS）の自動判定 |
| URL/ID 受領 | URL でも ID（`#123`）でも識別可能 |
| 範囲指定インラインコメント | `start_line`-`line` を指定して該当範囲にコメント追記 |
| 未解決コメントの解消確認 | コードの差分から解消判定し、ホスティングのネイティブステータスを更新 |
| 接続機能の確認 | `connector` で必要な操作・権限を照合し、選択した経路で不足するツールのみ `env-setup verify` に委譲 |
| code-review への委譲 | レビューロジックは code-review オーケストレーターに委譲して観点別並列実行 |

## 使い方

### トリガーフレーズ例

```
PR #123 をレビューして
https://github.com/owner/repo/pull/123 をレビュー
https://dev.azure.com/org/project/_git/repo/pullrequest/45 をレビュー
PR #45 を簡易レビューして
PR #123 の未解決コメントを確認して
```

### モード指定

```
PR #123 をレビューして  mode=standard   # 既定
PR #123 をレビューして  mode=quick      # 簡易モード
```

### 必要な認証

PR 連携には `connector` の別途導入が必要です。接続できない場合は、利用者が提供した差分のローカルレビューに限定します。

| ホスト | 必要なもの |
|--------|----------|
| GitHub | 必要な操作と権限を備えた認証済み接続、または本人が選択した認証済み `gh` 経路 |
| クラウド Azure DevOps（dev.azure.com） | `az login` 済み（MS アカウント・推奨）、または `AZURE_DEVOPS_EXT_PAT` 環境変数（Code+PR の R/W スコープ） |
| **オンプレ TFS Server**（自社 TFS） | **NTLM 認証**（値は環境変数で渡す。接続するのは、依頼で示したホストか、自分で指定したストアに登録したホストだけ）。**PAT 不要・既存ドメインアカウントで動作**。詳細はプラグインルート README の「PR の接続と認証」、および `references/azure-devops-tfs-ntlm.md` を参照 |

## ファイル構成

```
skills/pr-review/
├── SKILL.md                              # 担当エージェントが実行時に読むスキル定義
├── README.md                             # 本ファイル（人間向け）
├── references/                           # 手順の資料。一覧は SKILL.md の「参照」
│   ├── github.md                         # GitHub PR 操作詳細
│   ├── azure-devops*.md                  # Azure DevOps PR 操作詳細
│   ├── comment-posting*.md               # 投稿の手順
│   ├── comment-status*.md                # コメントステータス管理（解消判定）
│   ├── completion-checklist*.md          # 完了前チェックリスト
│   ├── scope-out-*.md                    # スコープ外の了承と、修正完了の確認
│   └── template/                         # コメントのテンプレート
└── scripts/state/start-review.mjs        # 指摘とスレッドの対応表を、次のレビュー回に進める
```

## 動作フロー

1. PR 識別子からホストを判定
2. `connector` で対象の認証と操作ごとの対応範囲を確認
3. 必要な場合に限りツールの存在を確認。インストールには対象ごとの承認が必要
4. PR メタ情報・差分・スレッドを取得
5. 未解決コメントの解消判定。状態変更は本人が承認した場合のみ
6. code-review オーケストレーターへレビュー委譲（観点別スキル並列実行）
7. 指摘を報告し、承認された範囲だけ PR に追記。下書き作成と公開は別途承認
8. 完了報告

## カスタマイズ

### 解消判定ロジックの調整

`references/comment-status.md` に判定アルゴリズムが記載されている。
調整パラメータ（`confidence_threshold` / `auto_resolve_categories` / `dry_run`）は現状ハードコード。
必要に応じて `SKILL.md` に引数を追加すること。

### コメント追記フォーマットの変更

`references/template/comment-templates.md` と投稿前検証を確認する。

### 新しいホスト（GitLab / Bitbucket 等）への対応

1. `SKILL.md` の対応ホスト表に追加
2. `references/<host>.md` を新規作成
3. ホスト判定ロジックに URL パターン追加
4. `env-setup` スキルの管理対象ツールに必要な CLI を追加

## スコープ外

- PR のマージ・クローズ・承認（人間が実施）
- 認証情報の自動取得・保存
- バグ修正の実装（指摘提示のみ）
- リポジトリのセットアップ・ブランチ保護設定

## 関連スキル

- `code-review` — オーケストレーター（モード選択・観点別スキル統合）
- `code-review-implementation` / `code-review-testing` / `code-review-security` / `code-review-architecture` / `code-review-frontend` — 観点別レビュー
- `env-setup` — 必要外部ツールのインストール
