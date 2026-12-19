---
name: skill-toolkit
description: "Claude Code と Codex が共通利用する SKILL.md と手順、参照資料、評価ケースを作成・改修する。「スキルを作成」「スキルを改修」「SKILL.mdを書いて」で使う。Use when authoring reusable skills and references. SKIP when packaging a plugin (plugin-toolkit) or auditing one (extension-review)."
---

# Skill Toolkit

[両ホストの作成・実行手順](../../references/authoring.md)で対象と作業 ID を確認する。以下の専用形式は該当する出力先だけに適用する。

[共通の生成・検査手順](../../references/native.md)を優先する。`add-skill` で共通のスキルを1つ生成する。旧スキルの記法をそのまま共通本文に転記しない。

Claude Code と Codex の共通スキル一式（`SKILL.md` + `README.md` + `references/` + `evals/`）を新規作成・改修するスキル。共通の雛形と同梱の手順に従って構造化された生成物を出力する。スキル固有の実行スクリプトが必要な場合は ADR-025 に従い `references/scripts/{業務単位}/` に配置する（スキル直下 `scripts/` は禁止）。

## 責務

- 新規スキルの一式生成（SKILL.md / README.md / references / evals。実行スクリプトは references/scripts/{業務}/）
- 既存スキルの改修（差分追加・分割・整理）
- 利用者が指定した外部スキルを、利用可能なときだけ参考にする
- 配布先に応じた同梱テンプレートの展開とプレースホルダの置換
- 生成物の構造妥当性検証（行数・必須セクション・パスポータビリティ）

## 責務外（他スキルが担当）

| 業務 | 担当スキル |
|-----|----------|
| プラグイン外形（plugin.json・README） | `plugin-toolkit` |
| スラッシュコマンド作成 | `command-toolkit` |
| サブエージェント・チーム作成 | `agent-toolkit` |
| フック作成 | `hook-toolkit` |
| README 単体の生成・更新 | `readme-toolkit` |
| マーケットプレイス公開 | `marketplace-publish` |
| 完成後のレビュー | `extension-review` |

## トリガー条件

- 「新しいスキル `{name}` を作って」「`{name}` というスキルを作成」
- 「`{name}` スキルを更新」「`{name}` に {機能} を追加」
- 「○○用のスキルが欲しい」（用途のみ指定）
- 「`{name}` スキルを refactor」「`{name}` を分割整理して」

このスキルを起動しないケース:

- 「プラグインを作って」（→ `plugin-toolkit`）
- 「`/cmd` を作って」（→ `command-toolkit`）
- 「エージェントを作って」（→ `agent-toolkit`）

## 前提

呼び出し時に以下が決まっている、または確認可能:

1. スキル名（kebab-case）
2. スキルの目的・トリガー
3. 配置先（スタンドアロン or 既存プラグイン内）
4. 参考にしたい外部スキルの指定（任意。指定がなければ同梱テンプレートを使用）

不足した必須項目だけを確認する。非対話モードでは必須項目を引数で受け取り、任意項目は既定値を使う。

## 実行モード判定

| 入力 | モード | 動作 |
|-----|-------|------|
| `--non-interactive` フラグあり、または引数で全パラメータ指定 | 非対話 | デフォルト値・引数値で確定し進行 |
| 上記以外 | 対話 | 不足パラメータをユーザに確認 |

## 実行フロー

### 1. モード判定（新規 / 改修）

[references/procedures.md](references/procedures.md) の「モード判定」に従い、新規 or 改修 を確定する。

### 2. テンプレート展開（新規時）

プラグイン内のスキルは [共通の生成手順](../../references/native.md) で新規の `create`（既定は両対応）または既存への `add-skill` を使う。両ホストで同じ本文と参照を使い、既存の公開範囲を維持する。Claude 専用の単独スキルには [既存の手順](references/procedures.md) の「新規生成手順」を適用する。

### 3. 既存改修（改修時）

[references/procedures.md](references/procedures.md) の「既存改修手順」に従い、差分のみを追加・分割整理する。

### 4. 外部スキル参照の組み込み

同梱テンプレートから作成する。利用者が参考実装を指定した場合だけ、[外部スキルの参照手順](references/external-dependencies.md)に従い、現在のホストで利用できる範囲を確認する。参照できた場合は README に参照元と用途を示す。参照できなければ未参照と記録し、同梱テンプレートで生成・検査を進める。照合必須ならその工程を未実施とし、完了扱いにしない。参考実装を生成物の必須依存にしない。同じ作業の `progress.md` に参照の有無と残条件を記録する。

### 5. evals 整備

動作分岐があるスキルは `evals/` を作成する。分岐のない単純な手順は実行モード判定を残し、動作分岐表と分岐用の `evals/` を省略できる。判定基準は [`../../references/guides/eval-guide.md`](../../references/guides/eval-guide.md) を参照。

`evals/` 作成時は以下を併せて配置する（B-3、ADR-032 のデモ承認フローと整合）:

- [`evals/demo.sh`](../../references/templates/skill/evals/demo.sh) テンプレートをコピーし、`{...}` プレースホルダをスキル固有のコマンド・期待値で埋める
- フロントマターの `runnable: true` を付与した case-*.md は B-2 の `run_evals.py` で自動実行可能（オプトイン）

### 6. 検証

- [ ] SKILL.md が 200 行以内
- [ ] frontmatter `name` がディレクトリ名と一致
- [ ] description が [`../../references/guides/description-guide.md`](../../references/guides/description-guide.md) の方針に準拠
- [ ] パスポータビリティチェック合格（[`../../references/policies/path-portability.md`](../../references/policies/path-portability.md)）
- [ ] スキル固有スクリプトは `references/scripts/{業務}/` に配置されている（スキル直下 `scripts/` は ADR-025 で禁止）
- [ ] Python 利用時、依存はプラグイン直下 `references/scripts/setup/requirements.txt` に統合され、venv 構築は `environment-setup-toolkit` への委譲が明記されている（ADR-024）
- [ ] `agents/` を重複理由で削除していない
- [ ] 動作分岐がある場合 `evals/` が存在する

### 7. 引き渡し

**作業完了報告の前に必須**: [`../../references/checklists/completion-checklist.md`](../../references/checklists/completion-checklist.md) 節 2.4 に従い、ユーザ向け動作デモ（実行コマンド・標準出力・生成ファイル・対話での確認）を実施し、質問機能または会話で承認を取得する（ADR-032）。不具合や追加デモの希望があれば修正・再検証して再提示する。承認なしに以下を提示しても引き渡し完了とみなさない。

生成・変更したファイル一覧を提示する。

- `extension-review` への接続を提案（レビュー実施推奨時）
- プラグイン内に配置した場合は `marketplace-publish` への接続を提案

## 重要な制約

- SKILL.md 200 行超過禁止（超過時は references に分離）
- スキル直下 `scripts/` 禁止、`references/scripts/{業務}/` に配置（ADR-025、`knowledge/` `lib/` `bin/` 不可）
- `agents/` ディレクトリは重複理由で削除しない（プラグイン配布のため）
- 既存ファイル更新時はエンコーディング・改行コード維持（新規は UTF-8、既存は元の形式を維持）
- パスポータビリティチェック必須
- 利用者環境非依存性の維持（[`../../references/policies/self-containment.md`](../../references/policies/self-containment.md)、ADR-022）
- 第三者レビュー起動時はフレッシュ Agent インスタンスで起動（[`../../references/checklists/review-freshness.md`](../../references/checklists/review-freshness.md)、ADR-021）
- `git commit` 以降の操作は実行しない
- ユーザに選択を求める場合は 質問機能または会話（[`../../references/guides/user-interaction.md`](../../references/guides/user-interaction.md) + [`../../references/guides/askquestion-strategy.md`](../../references/guides/askquestion-strategy.md) 発火戦略）
- コミットを伴う変更は [`../../references/policies/commit-granularity.md`](../../references/policies/commit-granularity.md) の作業単位ごと分割原則に従う
- 作業完了報告前に [`../../references/checklists/completion-checklist.md`](../../references/checklists/completion-checklist.md) に基づく自己検証（ルール順守 + 要件適合 + 結果完全性）を実施

## 参照

| 用途 | ファイル |
|-----|---------|
| 命名・配置規約 | [`../../references/policies/conventions-structure.md`](../../references/policies/conventions-structure.md) |
| AI 誤認回避 | [`../../references/policies/ai-readability.md`](../../references/policies/ai-readability.md) |
| description 設計 | [`../../references/guides/description-guide.md`](../../references/guides/description-guide.md) |
| ポータブルパス | [`../../references/policies/path-portability.md`](../../references/policies/path-portability.md) |
| evals 作成 | [`../../references/guides/eval-guide.md`](../../references/guides/eval-guide.md) |
| 検証ルール | [`../../references/checklists/validation-rules.md`](../../references/checklists/validation-rules.md)（節 1 + 2.1） |
| 詳細手順 | [`references/procedures.md`](references/procedures.md) |
| 外部スキルの任意参照 | [`references/external-dependencies.md`](references/external-dependencies.md) |
| 動作例 | [`evals/`](evals/) |
