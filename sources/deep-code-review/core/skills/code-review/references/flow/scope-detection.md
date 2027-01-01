# レビュースコープ検出方法

ユーザー指示からレビュー対象（PR / ブランチ / ファイル / 差分）を確定する手順を定義。

---

## 1. レビュー対象の自動判定優先順位

作業 ID を採るときに `.gitignore` へ足した 1 行は、無いものとして判定する。対象にも、変更の有無にも数えない。

ブランチの上にいない状態、コミットの無いリポジトリ、Git の外では、利用者の指定が無ければ、下の順の代わりに [作業 ID を採れないとき](../../../../references/without-task-id.md#対象の決め方) の順で決める。

```mermaid
flowchart TD
  A[1. ユーザー明示指定] --> B[2. feature ブランチ → 既定ブランチとの差分]
  B --> C[3. main/master 上で staged 変更あり → staged diff]
  C --> D[4. main/master 上で unstaged 変更あり → 未ステージ差分]
  D --> E[5. 何もなし → 直近コミット差分]
```

### 1.1 優先度 1: ユーザー明示指定（PR / ブランチ / コミット / ファイル）

| ユーザー入力 | レビュー対象 | 取得方法 |
|------------|-------------|---------|
| 「PR #123 をレビュー」「<PR URL> をレビュー」 | PR の差分 | **セクション 2 の「PR レビュー手順」** に従う |
| 「ブランチ feature/X をレビュー」 | 指定ブランチ vs 既定ブランチ | `git diff <既定>...feature/X` |
| 「コミット abc123 をレビュー」 | 指定コミット | `git show abc123` |
| 「OrderProcessor.cs をレビュー」 | 指定ファイル全文 | ファイルを読む |

### 1.2 優先度 2: カレントブランチが既定ブランチ以外の場合

既定ブランチとの差分を優先する。

#### 比較ブランチ自動判定の手順（必須）

リモート参照（`origin/`）を使い、未 fetch なローカルブランチとの差分による誤判定を防ぐ。

リモート参照の取得が許可されていれば `git fetch origin --prune` で更新する。取得不可の場合は未検証の鮮度を明記する。[比較先選択](../../../../scripts/scope/select-base.sh) は `origin/develop`、`origin/main`、`origin/master`、`origin/HEAD` の順で候補を確認する。解決できなければ比較を止める（履歴の浅い取り出しを除く）。

```bash
bash "$PACKAGE_DIR/scripts/scope/select-base.sh"
```

成功した場合だけ出力された比較先を `DIFF_BASE` とし、採用するブランチを本人へ通知する。失敗時は比較を開始しない。ただし、`git rev-parse --is-shallow-repository` が `true` なら、止まらずに [履歴が足りないとき](../../../../references/without-task-id.md#履歴が足りないとき) に従う。比較先を選べても、下の `git diff` が `no merge base` で失敗したときは同じ。

```bash
git diff "${DIFF_BASE:?}...HEAD"
```

#### ユーザー通知（必須）

採用した比較ブランチを **必ずユーザーに通知** する。例:

```
比較ブランチを自動判定しました: origin/develop
（origin/develop が存在したため採用。優先順位は develop → main → master → リモートHEAD）
```

#### プロジェクト固有の上書き

レビュー対象リポジトリの `.agent/project.md` / `.agent/references/` 等に「比較ブランチは XXX を使う」と明記されていれば、その指定を **最優先**。自動判定をスキップして指定値を使い、その旨をユーザーに通知する。

```
比較ブランチはプロジェクト規約の指定により origin/release/2026.04 を使用します。
```

#### 既定ブランチ判定

ユーザー指示・プロジェクト規約・自動判定（develop > main > master）すべてで決まらない場合のみ、リポジトリの公式デフォルトブランチを使う:

```bash
git symbolic-ref refs/remotes/origin/HEAD            # リモートの既定ブランチ
```

### 1.3 優先度 3: 既定ブランチで staged 変更がある場合

```bash
git diff --staged
```

### 1.4 優先度 4: 既定ブランチで未ステージ変更がある場合

ユーザーが明示していない限り、対象として確認する。
非対話モードでは `git diff` をレビュー対象とする。

```bash
git diff
```

### 1.5 優先度 5: 既定ブランチで未コミット変更が一切ない場合

直近コミットをレビュー対象とする。

```bash
git show HEAD                # 推奨
git diff HEAD~1 HEAD         # 互換
```

マージコミットでは、`git show HEAD` に差分が出ないことがある。履歴の浅い取り出しでは、全てのファイルが追加として出る。どちらも、[直近のコミット](../../../../references/without-task-id.md#直近のコミット) の取り方に従い、差分を取れなければ、[履歴が足りないとき](../../../../references/without-task-id.md#履歴が足りないとき) に従う。

---

## 2. PR レビューへの委譲

「PR #N をレビュー」「PR URL をレビュー」「Azure DevOps の PR をレビュー」と依頼されたら、**`pr-review` スキルへ委譲する**（オーケストレーター内では PR 操作を直接行わない）。

```
invoke(skill: "pr-review", args: "<PR識別子> mode=<standard|quick>")
```

`pr-review` は GitHub と Azure DevOps Git の両方に対応し、以下を行う:
- PR 識別子からホスト判定
- 必要外部ツールの存在確認・不足時 `env-setup` への依頼
- PR メタ情報・差分・スレッド取得
- 未解決コメントの解消判定＋ネイティブステータス更新
- `code-review`（本オーケストレーター）への差分・規約サマリ付きレビュー委譲
- レビュー結果を行範囲指定で PR にコメント追記

詳細手順は以下を参照:
- `${PACKAGE_DIR}/skills/pr-review/SKILL.md` — PR レビュー全体フロー
- `${PACKAGE_DIR}/skills/pr-review/references/github.md` — GitHub PR 操作詳細
- `${PACKAGE_DIR}/skills/pr-review/references/azure-devops.md` — Azure DevOps PR 操作詳細
- `${PACKAGE_DIR}/skills/pr-review/references/comment-status.md` — コメントステータス管理

---

## 3. 差分の分類

差分から以下を分類し、エージェント選定（`agents.md`）に渡す。

| 軸 | 観点 |
|----|------|
| 規模 | 数行 / 関数〜ファイル単位 / 複数ファイル / 設計レベル |
| 種別 | 機能追加 / バグ修正 / リファクタリング / 設定変更 / マイグレーション / UI 変更 |
| 含まれるアセット | プログラムコード / テストコード / 設定 / SQL / マイグレーション / HTML / CSS / 画像 / ドキュメント |
| 危険度 | 認証・決済・個人情報・外部公開・データ破壊リスクを含むか |

> プロジェクト固有のディレクトリ構成・モジュール分類はスキル内に保持しない。レビュー対象リポジトリの `.agent/project.md` / `.agent/references/` / `README.md` 等から各エージェントが必要に応じ読み取る。

---

## 4. 大規模差分時の取り扱い

差分が大きすぎる場合（目安: 50 ファイル超 / 5,000 行超）はユーザーに以下を確認する。

- どのモジュール・領域を優先したいか
- 軽量レビュー（重要箇所のみ）と詳細レビュー（全件）どちらを希望するか

非対話モードでは標準モードで全件レビューに進むが、所要時間とコストが大きい旨をサマリの「未確認事項・制約」セクションに記録する。
