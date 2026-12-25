---
name: marketplace-toolkit
description: "Claude Code と Codex 各ホストの marketplace.json に登録先・名前・配布元を設定し、カタログと README を整合させる。「マーケットプレイスを作って」「カタログに登録」「Codexの市場を整備」で使う。Use when editing plugin catalogs and listings. SKIP when publishing a release (marketplace-publish)."
---

# Marketplace Toolkit

[両ホストの作成・実行手順](../../references/authoring.md)で対象と作業 ID を確認する。以下の専用形式は該当する出力先だけに適用する。

[共通の生成・検査手順](../../references/native.md)を優先する。操作ごとに `--host` で `claude`、`codex`、`both` のいずれかを明示する。以下の Claude Code 専用の操作はそのカタログへの明示依頼に限る。

Claude Code の `.claude-plugin/marketplace.json` と Codex の `.agents/plugins/marketplace.json` のうち、指定されたカタログの作成・更新とルート README の同期を担当する。プラグインの公開ワークフロー（git push / PR）は `marketplace-publish` に委譲する（ADR-020 準拠）。

## 責務

- 指定されたホストのローカルカタログとマーケットプレイス README の新規作成
- 既存マーケットプレイスへのプラグイン追加・更新・掲載解除（`marketplace.json` の `plugins[]` 編集）
- マーケットプレイス直下 README の生成・同期（ADR-019 準拠、プラグイン一覧テーブル維持）
- Claude Code で別カタログのプラグインが起動に必須の場合に限り、Claude 用カタログのルートの `allowCrossMarketplaceDependenciesOn` を管理する

## 責務外（他スキルが担当）

| 業務 | 担当スキル |
|-----|----------|
| プラグイン外形作成 | `plugin-toolkit` |
| プラグイン公開（git push / PR） | `marketplace-publish` |
| 通常の README 生成（プラグイン・スキル単位） | `readme-toolkit` |
| 環境構築 | `environment-setup-toolkit` |

## トリガー条件

- 「新しいマーケットプレイス `{name}` を作って」「マーケットプレイスを構築」
- 「`marketplace.json` に `{plugin}` を追加」「マーケットプレイスのプラグイン一覧を更新」
- 「Codex だけ掲載解除」「両カタログから掲載を外す」
- 「マーケットプレイス README を更新」「マーケットプレイス README を同期」

このスキルを起動しないケース:

- 「`{plugin}` プラグインを公開」（→ `marketplace-publish`、内部で本スキルを呼ぶ）
- 「`{plugin}` プラグインを作って」（→ `plugin-toolkit`）

## 前提

- 共通手順では対象リポジトリのルートとプラグイン名を指定する。新規カタログには `--marketplace` で名前の接頭辞（kebab-case）を指定する。
- Claude Code 専用のテンプレートから新規構築する場合はマーケットプレイス名、リポジトリ URL、`marketplace.json` の owner / description 情報を確認する。

## 実行モード判定

[共通手順](../../references/native.md) の `register` は新規掲載を依頼された場合だけ使う。既掲載の版をルート README に反映する場合は `sync-readme` を使い、未掲載なら停止する。同期のために登録を追加しない。両対応では同じプラグインディレクトリを参照し、README の一覧をホスト別に照合する。

掲載解除（`--remove-plugin` を含む）は両ホスト共通の[モード D](references/operations.md) に従う。対象ホストと名前を明示して `unregister` を使い、登録と README の該当ホストの導入コマンドを一緒に外す。共通表では他方の掲載が残る行を保持する。本体は保持する。先にカタログだけを編集しない。

`--non-interactive` の場合は指定済みの入力だけで進め、必須の値や承認が足りなければ停止する。共通手順での登録・掲載解除・同期後は手順 5 に進む。次の表と実行フローの手順 1〜4 は Claude Code 専用の従来モードに限る。

| 入力 | モード | 動作 |
|-----|-------|------|
| 既存パスに `.claude-plugin/marketplace.json` なし | 新規構築 | テンプレート展開 + 初期化 |
| 既存パスに `marketplace.json` あり + `--add-plugin` 等 | プラグイン追加 | `plugins[]` にエントリ追加 + README 同期 |
| 既存パスに `marketplace.json` あり + `--update-plugin` 等 | プラグイン更新 | エントリ更新 + README 同期 |
| 既存パスに `marketplace.json` あり + `--sync-readme` | README 同期のみ | `marketplace.json` の現状から README 再生成 |

## 実行フロー

### 1. モード判定 + 入力検証

[references/operations.md](references/operations.md) の判定ロジックに従いモード確定。
新規構築モードでは `name` / `owner` / `description` を必須入力として確認。

### 2. テンプレート展開（新規構築時のみ）

[`../../references/templates/marketplace/`](../../references/templates/marketplace/) を対象ディレクトリにコピー:

| 生成ファイル | テンプレート |
|-----------|-----------|
| `.claude-plugin/marketplace.json` | `templates/marketplace/.claude-plugin/marketplace.json` |
| `README.md` | `templates/marketplace/README.md` |
| `.gitignore` | 新規生成（`/.agent/.local/` 等を含む） |

### 3. marketplace.json 編集

| シナリオ | 動作 |
|---------|------|
| 新規構築 | テンプレートのプレースホルダを置換（`{marketplace-name}` / `{owner-name}` / `{description}` 等） |
| プラグイン追加 | `plugins[]` にエントリ追加（`name` / `source` / `description`）。アルファベット順に挿入 |
| プラグイン更新 | 該当エントリの `description` / `source` を更新 |

JSON 整合性は編集後に必ず検証（[`../../references/checklists/validation-rules.md`](../../references/checklists/validation-rules.md) 節 2.8）。

### 4. マーケットプレイス README 同期（ADR-019 準拠）

両ホストの共通表は [README 同期手順](references/readme-sync.md) で更新し、説明・版・備考を共有する。Claude Code 専用の従来形式を作成する場合は以下の列を使う。

| 列 | 値の取得元 |
|---|----------|
| プラグイン名 | `marketplace.json` の `plugins[].name` |
| 説明 | `marketplace.json` の `plugins[].description` |
| バージョン | 各プラグインの `plugin.json` から **直接転記** |
| インストール | `/plugin install {name}@{marketplace-name}` の固定形式 |

詳細は [references/readme-sync.md](references/readme-sync.md) を参照。

### 5. 検証

- [ ] `marketplace.json` JSON valid
- [ ] [依存の判断基準](../../references/policies/dependencies-policy.md) に従い、任意参照用の許可を追加せず、Codex 版に Claude 専用の依存宣言や許可を転記しない
- [ ] `plugins[].name` がプラグインディレクトリ名と対象ホストのマニフェストに一致
- [ ] Claude Code の `source`、Codex の `source.path` が指定したプラグインの実在するディレクトリを指す
- [ ] README のホスト別の掲載数・名前・導入コマンドを各カタログと照合し、版を各マニフェストと照合した
- [ ] 掲載解除の前後に `check.mjs` で両カタログを検査し、選択外のホストの導入コマンド・カタログと本体が不変であることを確認
- [ ] README 必須セクション（[`../../references/policies/readme-policy.md`](../../references/policies/readme-policy.md) 節 11.1）が揃う
- [ ] [`../../references/checklists/completion-checklist.md`](../../references/checklists/completion-checklist.md) に基づく自己検証

### 6. 引き渡し

**作業完了報告の前に必須**: [`../../references/checklists/completion-checklist.md`](../../references/checklists/completion-checklist.md) 節 2.4 に従い、`marketplace.json` JSON 妥当性確認 + 同期 README の到達性確認を実施し、質問機能または会話で承認を取得する（ADR-032）。

| 結果 | 接続先 |
|-----|-------|
| 新規構築完了 | `plugin-toolkit` への接続提案（最初のプラグイン作成） |
| プラグイン追加・更新完了 | `marketplace-publish` への接続提案（公開フロー） |
| README 同期のみ完了 | コミット案内のみ（`marketplace-publish` のフルオートを使う場合は連携可） |

## 重要な制約

- `marketplace.json` の編集と **同一の操作内** で必ず README を同期する（ADR-019 違反を防ぐ）
- バージョン情報は `marketplace.json` には持たず、各プラグインの `plugin.json` を正典とする
- 掲載解除はユーザの **明示的確認** を必須とする。`unregister` は本体削除を受け付けない
- **ファイル本体削除（`--also-delete-files`）は `--confirm-destructive` との二段フラグでのみ受理**。対話では掲載解除と本体削除を選択画面または会話で別々に確認する。非対話で必要なフラグが不足すれば掲載・README・本体を一切変更せず `exit 1`。両フラグがあっても本体削除の明示許可と他ホストの掲載有無を確認し、共有中の本体は削除しない。
- 新規構築時の `<target-path>` はシステムパス・ホームディレクトリ等の拒否リストと照合（パストラバーサル対策、[references/operations.md](references/operations.md) の検証ロジック）
- 配布元（Claude Code は `plugins[].source`、Codex は `plugins[].source.path`）は `./plugins/` プレフィックス必須（パストラバーサル対策）
- パスポータビリティチェック必須（[`../../references/policies/path-portability.md`](../../references/policies/path-portability.md)）
- エンコーディング・改行コード維持必須（新規は UTF-8、既存は元の形式を維持）
- 利用者環境非依存性の維持（[`../../references/policies/self-containment.md`](../../references/policies/self-containment.md)、ADR-022）
- 第三者レビュー起動時はフレッシュ Agent インスタンスで起動（[`../../references/checklists/review-freshness.md`](../../references/checklists/review-freshness.md)、ADR-021）
- ユーザに選択を求める場合は 質問機能または会話（[`../../references/guides/user-interaction.md`](../../references/guides/user-interaction.md) + [`../../references/guides/askquestion-strategy.md`](../../references/guides/askquestion-strategy.md)）
- 作業完了報告前に [`../../references/checklists/completion-checklist.md`](../../references/checklists/completion-checklist.md) に基づく自己検証を実施

## 参照

| 用途 | ファイル |
|-----|---------|
| 命名・配置規約 | [`../../references/policies/conventions-structure.md`](../../references/policies/conventions-structure.md) |
| README 規約（マーケットプレイス節） | [`../../references/policies/readme-policy.md`](../../references/policies/readme-policy.md)（節 11.1） |
| 検証ルール | [`../../references/checklists/validation-rules.md`](../../references/checklists/validation-rules.md)（節 1 + 2.8） |
| バージョン管理 | [`../../references/policies/versioning.md`](../../references/policies/versioning.md)（`marketplace.json` 編集時のプラグインバージョン同期確認）|
| 操作詳細 | [`references/operations.md`](references/operations.md) |
| README 同期詳細 | [`references/readme-sync.md`](references/readme-sync.md) |
| テンプレート | [`../../references/templates/marketplace/`](../../references/templates/marketplace/) |
| 動作例 | [`evals/`](evals/) |
