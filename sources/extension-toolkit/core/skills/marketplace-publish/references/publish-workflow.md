# 公開ワークフロー詳細

ハンドオフモードとフルオートモードの実行手順。

掲載・説明更新・掲載解除だけの例では対象カタログとルート README の該当差分に限定する。新規本体を同時に公開する場合だけ、承認済みの個別ファイルを明記して追加する。既存のステージ済み変更や対象ファイル内の無関係な差分があるときは変更せず停止する。ステージ前とコミット直前に、対象ファイル全体の秘密検査と承認済み差分との一致を確認し、送信前に未送信コミット全体と送信先も再照合する。不一致なら自動解除・コミット・送信を行わない。

## モード A: ハンドオフフォーマット

ユーザが「1. ハンドオフ」を選択した場合に提示する内容。

### 提示する項目

1. **変更ファイル一覧**
2. **marketplace.json の差分**
3. **推奨コミットメッセージ**
4. **次のコマンド**
5. **PR 作成リンク**（branch 名がわかる場合）

### フォーマット例

````text
## 変更ファイル

- 更新: .claude-plugin/marketplace.json
- 更新: README.md

## marketplace.json の差分

(追加されたエントリの JSON を表示)

## 次のステップ

```bash
git status
git add -- .claude-plugin/marketplace.json README.md
git diff --cached --check
git diff --cached --stat
git commit -m "Add plugin: {plugin-name}"
git push origin <branch>
```

## PR 作成

main は保護ブランチのため、必ずフィーチャーブランチで作業し PR を作成してください:

{リモート種別に応じた PR 作成 URL}
````

### 制約

- main への直接 push は不可。フィーチャーブランチを使うようユーザに案内
- 「コミット以降はユーザが実施」と明示

## モード B: フルオートモード手順

ユーザが「2. フルオート」を選択した場合に実行する手順。

`--full-auto` は実行方法の選択に限る。デモ後、対象ホスト・送信先・ブランチ・差分を示し、push と PR 作成のそれぞれに明示承認があるか確認する。承認が不足する操作の直前で停止し、非対話時は必要な確認事項を返す。対象や差分が変わった場合は承認を引き継がない。

### 1. 現在のブランチ確認

```bash
git branch --show-current
```

| 結果 | 動作 |
|-----|------|
| `main` / `master` / `release` / `production` / `develop` 等の保護ブランチ候補名 | フルオートを **中断**、フィーチャーブランチへの切り替えを依頼 |
| 上流追跡が `origin/main` 等の保護候補へ直接 fast-forward する設定 | フルオートを **中断**、利用者に確認 |
| その他 | 進行 |

ブランチ名候補リストはユーザリポジトリの慣習に応じて拡張可能。利用者が組織独自の保護ブランチ名（例: `staging`、`hotfix-*`）を使う場合は 質問機能で確認する。

#### 推奨実装

[現在のブランチと上流の検査](../scripts/git/check-branch.sh) を対象リポジトリで実行する。失敗時は中止する。検査の成功は送信の許可を意味しない。

### 2. リモート種別判定

`git remote -v` でリモート URL を取得し、以下を判定:

| パターン | リモート種別 | PR 作成方法 |
|---------|------------|------------|
| `github.com` | GitHub | `gh pr create` |
| `tfs.*` | TFS / Azure DevOps | TFS MCP `tfs_create_pull_request` |
| その他 | 不明 | ユーザに確認 |

### 3. git add & commit

`marketplace.json` の編集とマーケットプレイス README 同期は事前に `marketplace-toolkit` へ委譲済み（ADR-019 / ADR-020 準拠）。本ステップではコミット対象に **README.md** を必ず含める:

```bash
git add -- .claude-plugin/marketplace.json README.md
git diff --cached --check
git diff --cached --stat
git commit -m "Add plugin: {plugin-name}"
```

コミットメッセージは以下の形式:

| シナリオ | コミットメッセージ |
|---------|-----------------|
| 新規登録 | `Add plugin: {plugin-name}` |
| 既存更新 | `Update plugin: {plugin-name}` |
| 削除 | `Remove plugin: {plugin-name}` |

#### マーケットプレイス README 同期確認（必須・ADR-019）

git add 前に以下を確認:

- [ ] `marketplace.json` の編集差分が、マーケットプレイス README（リポジトリルート `README.md`）の同期と整合しているか
- [ ] 対象ホストの導入コマンドがある行数と、そのカタログの `plugins[]` 件数が一致する
- [ ] バージョン列 = 各 `plugin.json` の `version`

不整合があれば対象ホストを指定して [掲載内容を再確認](../../marketplace-toolkit/references/readme-sync.md) し、再検査に合格するまで push しない。

### 4. git push

```bash
git push origin <branch>
```

リモートが上流追跡なしの場合は `git push -u origin <branch>`。

### 5. PR 作成

#### GitHub の場合

```bash
gh pr create \
  --title "Add plugin: {plugin-name}" \
  --body "{PR 説明}" \
  --base main
```

#### TFS の場合

`tfs_create_pull_request` を呼び出す:

| パラメータ | 値 |
|-----------|---|
| `collection` | プロジェクトコレクション |
| `repo_id` | リポジトリ GUID |
| `source_branch` | 現在のブランチ名 |
| `target_branch` | `main` |
| `title` | `Add plugin: {plugin-name}` |
| `description` | 変更ファイル一覧 + 利用者向けインストール手順 |

### 6. PR URL を提示

```text
PR 作成完了: {PR URL}

マージ後の利用者向けインストール手順:
  /plugin marketplace add {marketplace-url}
  /plugin install {plugin-name}@{marketplace-name}
```

### 制約

- フルオート実行前に必ず **ユーザの明示的選択**（「2」または「フルオート」）があること
- main / master 直接 push は禁止
- `git commit` 失敗時（nothing to commit 等）はエラーを提示してユーザに確認
- リモート種別不明時はハンドオフにフォールバック

## エラー時のリカバリ

| エラー | リカバリ |
|-------|---------|
| `git commit` で nothing to commit | 送信せず停止。対象コミット、送信先、差分、承認を照合して再開判断を求める |
| `git push` で rejected | `git pull --rebase` を提案、解決後に再 push |
| PR 作成失敗 | ハンドオフに切り替え、PR 作成 URL を提示 |
| 認証エラー | ユーザに認証情報の確認を依頼（`credentials-manager` スキルがインストール済みなら接続を提案、未導入時は **ユーザに直接** 認証情報の確認・再設定を依頼。ADR-022 自己完結性原則のグローバルスキル依存フォールバック）|

## PR 説明テンプレート

外側フェンスを 4 バッククォートにして内側の 3 バッククォートフェンスをネスト可能にしている（CommonMark 仕様）。

````markdown
## 概要

{plugin-name} プラグインを {新規追加 / 更新} します。

## 変更内容

- {変更点 1}
- {変更点 2}

## 利用方法

```text
/plugin install {plugin-name}@{marketplace-name}
```

## 動作確認

- {確認手順 1}
- {確認手順 2}
````
