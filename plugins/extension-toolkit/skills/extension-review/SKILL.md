---
name: extension-review
description: "Claude Code・Codex のプラグイン、スキル、カタログ、フック、コマンド、エージェントとチームを検査し、根拠付きの総合判定を報告する。「スキルをレビュー」「プラグインを全体チェック」「マーケットプレイスをレビュー」で使う。Use when reviewing extensions and catalogs. SKIP when creating a package (plugin-toolkit) or publishing (marketplace-publish)."
---

# Extension Reviewer

[両ホストの作成・実行手順](../../references/authoring.md)で対象と作業 ID を確認する。以下の専用形式は該当する出力先だけに適用する。

[共通の生成・検査手順](../../references/native.md)を優先する。両カタログと共通スキルを `check.mjs` で確認する。以下の Claude Code 固有項目は該当する配布対象だけで検査する。`TOOLKIT` はこのスキルの2階層上、`SKILL_DIR` はこの文書の親ディレクトリ。

Claude Code と Codex の拡張要素（スキル・プラグイン・コマンド・エージェント・チーム・フック）を **多角的に横断レビュー** するスキル。実装エンジニア・アーキテクト・セキュリティエンジニア等の複数エージェントを並列起動し、専門観点別の指摘を統合する（ADR-006 並列起動最低 3 名・ADR-011 専門家分散準拠）。

## 責務

- 対象種別の判定とレビュー観点の選定
- 複数の専門エージェントの **並列起動**（最低 3 名）
- 観点別レビュー結果の統合・優先度付け（Critical / High / Medium / Low）
- 構造妥当性・内容妥当性・パスポータビリティ・AI 誤認回避・evals 充実度の確認
- **レビュー結果報告前の [`references/checklists/`](references/checklists/) 全項目走査（MANDATORY）**
- 修正提案（任意で実施、合意のもとで適用）

## 責務外（他スキルが担当）

| 業務 | 担当スキル |
|-----|----------|
| 拡張要素の新規作成 | 各 `*-toolkit` |
| マーケットプレイス公開 | `marketplace-publish` |
| 修正の実装 | レビュー結果に基づき各 `*-toolkit` を再起動 |

## トリガー条件

- 「`{name}` スキルをレビュー」「`{name}` プラグインをチェック」
- 「`{name}` マーケットプレイスをレビュー」「`marketplace.json` 妥当性チェック」
- 「`{path}` の構造妥当性を確認」
- 「公開前に多角レビュー」

このスキルを起動しないケース:

- 「新しいスキルを作って」（→ `skill-toolkit`）
- 「マーケットプレイスに公開」（→ `marketplace-publish`、ただし内部で本スキルを呼ぶ場合あり）

## 前提

- レビュー対象が既存（パスを Read 可能）
- 対象種別（スキル / プラグイン / コマンド / エージェント / フック）が判定可能

## 実行モード判定

| 入力 | モード | 動作 |
|-----|-------|------|
| `--non-interactive` と `--auto-fix` を併用 | 非対話で自動修正 | 質問せず、置換内容が一意な軽微な指摘だけを修正し、未解決の指摘を報告 |
| `--non-interactive` のみ | 非対話 | 自動レビュー、結果のみ提示、修正は実施しない |
| `--auto-fix` のみ | 自動修正 | 軽微で明確な修正だけを適用し、判断を要する内容はユーザに確認 |
| 上記以外 | 対話 | 観点・修正方針をユーザに確認 |

セキュリティ上の指摘、構造変更、置換値が未確定のプレースホルダは自動修正しない。

## 実行フロー

### 1. 対象判定

| 対象 | 判定基準 |
|-----|--------|
| スキル | `SKILL.md` 含むディレクトリ |
| プラグイン | `.claude-plugin/plugin.json` または `.codex-plugin/plugin.json` を含むディレクトリ |
| マーケットプレイス | `.claude-plugin/marketplace.json` または `.agents/plugins/marketplace.json` を含むリポジトリルート |
| コマンド | 既定の `commands/{name}.md` またはマニフェストで明示されたコマンドファイル |
| エージェント | 同梱・単体の Markdown 役割、単体の Codex `agents/{name}.toml`（設定ファイルと区別） |
| チーム | チーム定義ファイル |
| フック | `adapters/claude-code.json`、既存の `hooks/hooks.json`、各マニフェストの明示指定先 |

### 2. レビュー観点の選定

詳細は [references/review-perspectives.md](references/review-perspectives.md) を参照。

| 対象 | 主な観点（最低 3 名のエージェント担当） |
|-----|-------------------------------------|
| スキル | 実装品質 / アーキテクチャ / テスト・evals |
| プラグイン | 全スキル/コマンド/フック横断 + マーケットプレイス整合性 |
| マーケットプレイス | `marketplace.json` 妥当性 / マーケットプレイス README 整合性（ADR-019 同期）/ プラグイン一覧テーブルの正確性 |
| コマンド | 実装品質 / セキュリティ（実行コマンドの危険性） |
| エージェント | 観点網羅性 / 専門性の妥当性 |
| チーム | 観点網羅性 / メンバー相補性 / サイズ妥当性 |
| フック | セキュリティ（command 実行内容） / パスポータビリティ |

### 3. チームの選定 + 並列レビュー実施

レビューは **専門家を集めたチーム単位で起動** する（単独レビュアーへの集約を避け、観点ごとに分散）。

対象別の採用チームと専門家エージェント一覧は [references/team-selection.md](references/team-selection.md) を参照。

ホストの並列委譲機能で、過去の結論を渡さず独立評価する。専用チームが使えない場合も [選定表](references/team-selection.md) の観点を配分し、同時枠を超える役割は複数回に分ける。利用できない機能と担当の対応を記録し、未実施を合格に含めない。

### 4. 共通自動チェック

[機械検査手順](references/automated-checks.md) に従い、レビューと並行して `run_checks.py` を実行する。対象パス、版比較の基準、対象数、失敗・省略、JSON の各指摘を確認する。
[配布検査](../../references/native.md) の `node <plugin>/references/scripts/native/check.mjs --root <repo>` でカタログ、公開範囲、フック分離も調べる。実機で未実行の動作は未検証とする。

### 5. 結果統合

各エージェントの結果と自動チェック結果を統合し、優先度別に整理（Critical / High / Medium / Low / Suggestion + 総合判定 APPROVE / CONDITIONAL_APPROVE / REJECT）。詳細フォーマットは [`references/review-perspectives.md`](references/review-perspectives.md) の「総合判定ルール」を参照。

### 6. チェックリスト走査（**最重要・MANDATORY**）

**ユーザへの最終報告を組み立てる前に必ず実施する。本ステップを省略してレビュー結果を報告してはならない。**

| 動作 | 内容 |
|-----|------|
| 適用ファイル選定 | [`references/checklist-selection.md`](references/checklist-selection.md) 節 2 のテーブルから対象種別に応じた適用ファイルを決定 |
| 全項目走査 | 適用ファイル（`common.md` + 対象種別別 + `process.md` + 該当時 `versioning.md` / `scripts-policy.md`）の全項目を走査 |
| 判定 | 各項目を OK / NG / NA / 未確認（後二者は理由必須）の 4 値で判定 |
| 未確認項目の解消 | High 以上に未確認が残る場合、追加レビューまたは未確認理由の確定 |
| 通過記録の作成 | 適用ファイルごとに項目数 / OK / NG / NA / 未確認の集計を組み立てる |

このステップ完了まで「総合判定」を確定してはならない。詳細は [`references/checklist-selection.md`](references/checklist-selection.md) を参照。

### 7. 修正提案 / 自動修正

| モード | 動作 |
|-------|------|
| 通常 | 結果を提示、修正は別スキル（`*-toolkit`）で実施するよう案内 |
| `--auto-fix` | 明らかなパス表記や書式など、置換内容が一意な軽微な指摘だけを自動修正 |

自動修正の対象外: 構造的問題（責務分離違反）/ description 不適切 / セキュリティ指摘（必ずユーザ確認）。

修正後は関係する項目を再検査し、差分、自動修正件数、残る指摘と手動での対応箇所を報告する。規則の例示と実際の違反を区別する。非対話の自動修正では Critical または High の指摘が残れば `exit 1`、解消していれば `exit 0` とし、未確認の有無と公開可否を別に示す。

### 8. 引き渡し

**作業完了報告の前に**: 本スキルは「レビュー結果レポート」自体が成果物のため、[`../../references/checklists/completion-checklist.md`](../../references/checklists/completion-checklist.md) 節 2.4 の動作デモは原則対象外（節 2.4.4 の ADR 追加等と同様、レポート生成は実行確認済み）。ただし、レビュー結果に基づく **修正フェーズへの委譲時** は該当 `*-toolkit` 側でデモ承認を取得する責務がある（ADR-032）。

| 結果 | 接続先 |
|-----|-------|
| `APPROVE` で公開希望あり | `marketplace-publish` への接続を提案 |
| High 以上の未確認あり | 未確認の理由を報告し、必要な確認後に再レビュー。公開提案は保留 |
| Critical/High の指摘あり | 該当 `*-toolkit` への接続を提案（修正後再レビュー推奨、修正完了時にはデモ承認も必要）|

報告には [`references/checklist-selection.md`](references/checklist-selection.md) 節 5 の「チェックリスト通過記録」テーブルを **必ず含める**。

## 重要な制約

- **【最重要・MANDATORY】レビュー結果報告の直前に必ず [`references/checklists/`](references/checklists/) の適用ファイル全項目を走査する**。未走査・部分走査での総合判定確定は禁止。High 以上の未確認項目がある場合、総合判定は最大 `CONDITIONAL_APPROVE` とし、未確認理由を報告に明記する
- **専用チームまたは同等の独立並列評価で起動**（[`../../references/teams/`](../../references/teams/) のチーム定義に従う）
- **レビューは必ずフレッシュ Agent インスタンスで起動**（[`../../references/checklists/review-freshness.md`](../../references/checklists/review-freshness.md)、ADR-021 準拠）。修正実装と同一コンテキストでレビューを行わない。スポーンプロンプトに必須引き継ぎ事項（目的 / 役割 / ユーザー指摘 / 対象 / 観点 / フォーマット）を明記し、引き継ぎ禁止事項（過去レビュー結論等）を含めない
- 標準は最低 3 名（観点が 2 つに固定の場合は 2 名でも可）。メンバーは並列起動（独立観点）
- 自動修正は軽微な指摘のみ。セキュリティ指摘は必ずユーザ確認
- このスキル自身では構造変更を伴う修正は行わない
- ユーザに選択を求める場合は 質問機能または会話（[`../../references/guides/user-interaction.md`](../../references/guides/user-interaction.md) + [`../../references/guides/askquestion-strategy.md`](../../references/guides/askquestion-strategy.md)）
- PowerShell スクリプトのレビュー観点は [`../../references/guides/powershell-pitfalls.md`](../../references/guides/powershell-pitfalls.md)
- レビュー対象のコミット粒度は [`../../references/policies/commit-granularity.md`](../../references/policies/commit-granularity.md) 節 7 に従い、専門家レビューで判定する
- 作業完了報告前に [`../../references/checklists/completion-checklist.md`](../../references/checklists/completion-checklist.md) に基づく自己検証を実施

## 参照

| 用途 | ファイル |
|-----|---------|
| **【最重要】レビュー全項目チェックリスト** | [`references/checklists/`](references/checklists/) |
| 命名・配置規約 | [`../../references/policies/conventions-structure.md`](../../references/policies/conventions-structure.md) |
| AI 誤認回避 | [`../../references/policies/ai-readability.md`](../../references/policies/ai-readability.md) |
| ポータブルパス | [`../../references/policies/path-portability.md`](../../references/policies/path-portability.md) |
| evals 設計 | [`../../references/guides/eval-guide.md`](../../references/guides/eval-guide.md) |
| 検証ルール（SSOT） | [`../../references/checklists/validation-rules.md`](../../references/checklists/validation-rules.md)（全節） |
| アーキテクチャ決定 | [`../../references/architecture/decisions-001-010.md`](../../references/architecture/decisions-001-010.md) |
| レビューフレッシュ起動原則 | [`../../references/checklists/review-freshness.md`](../../references/checklists/review-freshness.md) |
| 自己完結性ポリシー | [`../../references/policies/self-containment.md`](../../references/policies/self-containment.md) |
| レビュー観点 | [`references/review-perspectives.md`](references/review-perspectives.md) |
| チーム選定 | [`references/team-selection.md`](references/team-selection.md) |
| 自動チェック | [`references/automated-checks.md`](references/automated-checks.md) |
| 動作例 | [`evals/`](evals/) |
