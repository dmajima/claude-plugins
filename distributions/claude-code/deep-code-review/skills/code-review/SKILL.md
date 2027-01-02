---
name: code-review
description: Anthropic 公式 code-review とは別の deep-code-review プラグインのオーケストレーター。ブランチ差分・ファイル変更を観点別スキル（実装/テスト/セキュリティ/アーキテクチャ/フロントエンド）へ委譲し統合・判定する。「コードレビューして」「差分/ブランチをレビュー」「マージ可否を判断して」「総合レビュー」で起動する。Use when reviewing local code changes for a merge verdict. SKIP when reviewing a GitHub/Azure DevOps PR (use pr-review).
compatibility: 作業 ID と進捗の記録に Node.js 24 以上と Git 2.31 以上、比較先の自動選択に Bash 4 以上を使う。無くても、渡された差分とファイルを、記録をせずにレビューできる。
allowed-tools:
  - Read
  - Grep
  - Glob
  - Skill
  - Agent
  - TeamCreate
  - TeamDelete
  - SendMessage
  - TaskCreate
  - TaskUpdate
  - TaskList
  - Write
---

[実行環境と再開条件](../../references/execution-context.md)を先に確認する。どのホストでも同じ手順と作業 ID を使う。作業 ID の採番・再開・記録は [作業 ID と進捗の手順](../../scripts/_shared/work/guide.md)、スキルの呼び出し・質問・委譲の行い方は [ホスト別の補足](../../references/host.md) に従う。

> **権限ポリシー**
> - 書き込みは記録担当による進捗更新、同じタスクの state.yaml、サマリー候補の review-summary.md、inputs の管理、利用者が認めた `.gitignore` の 1 行に限定する。レビュー対象のソースや PR に直接書き込まない。
> - 通常の観点別レビューは観点別スキル（`code-review-implementation`, `code-review-testing`, `code-review-security`, `code-review-architecture`, `code-review-frontend`）に **スキル呼び出し機能経由で委譲** する。
> - PR の識別子を伴う依頼は開始前に呼び出し元が `pr-review` を選ぶ。誤って受領した場合は呼び出し元へ戻し、相互委譲しない。
> - Git の読み取り、作業先の作成、検証は対象と引数ごとに現在のホストで権限を確認する。同梱役割への委譲では[役割の選定と制約](../../references/agents.md)に従い、チーム機能がなくても選定した専門評価を保持する。

# code-review スキル（オーケストレーター）

## 責務

コード変更を **観点別レビュースキル** と連携してレビューし、結果を統合して **優先度付きの単一サマリ** と **最終判定（Verdict）** を返す。

## トリガー条件

- 「コードレビューして」「差分をレビューして」「ブランチをレビューして」と言われた場合
- 実装完了・リファクタリング完了直後のレビュー依頼があった場合
- 「マージ可否を判断して」「総合レビューして」と言われた場合

## 前提

- レビュー対象のコード変更（ブランチ差分・特定ファイル）が存在すること
- 観点別スキル群（code-review-implementation 等）が利用可能であること

## 観点別スキルとエージェントの対応

| 観点別スキル | 内部エージェント | 動的検証 |
|-------------|----------------|------|
| `code-review-implementation` | implementation-engineer / linter-static-analysis / performance-reviewer | linter-static-analysis（ビルド・Linter） |
| `code-review-testing` | test-engineer / test-runner | test-runner（ユニットテスト実行） |
| `code-review-security` | security-engineer / dependency-safety | dependency-safety（脆弱性スキャン） |
| `code-review-architecture` | architect / dba | — |
| `code-review-frontend` | web-designer | — |

各エージェント定義は **プラグインルートの `agents/` を共有** している（`${PACKAGE_DIR}/agents/`）。

## 基本原則

1. **動的検証は条件付きで実施** — `linter-static-analysis` / `test-runner` / `dependency-safety` は各ホストで対象コマンドの実行が許可された場合のみ実行。権限なし・コマンド未導入・タイムアウト時は SKIPPED として未確認事項に記録
2. **プロジェクト規約の最優先遵守** — 対象リポジトリの `.agent/project.md` / `.agent/references/` / 既存スタイルガイド・設計ドキュメントを各観点別スキル経由で参照
3. **提出コードの信頼性原則** — 提出コードは誤りがある前提。コード内パターンをプロジェクト規約と類推してはならない。類推が必要ならユーザー承認必須（`${SKILL_DIR}/references/state/code-trustworthiness.md`）
4. **レビュー状態の永続化** — 結果を state.yaml に出力し、再レビュー時は前回の指摘状態を引き継ぐ（`${SKILL_DIR}/references/state/state-management.md`）。[作業 ID を採れないとき](../../references/without-task-id.md)は、記録をせずにレビューを最後まで行い、結果を会話で返す
5. **仕様書ベースのレビュー** — inputs フォルダの仕様書・設計書を「あるべき姿」の判断根拠とする。inputs 未作成時はレビュー前にユーザーへヒアリング（`${SKILL_DIR}/references/state/inputs-management.md`）
6. **モード切替（標準/簡易）** — 明示指定と委譲元の決定を優先。総合レビューによるマージ可否の判断は標準、軽くレビューは簡易。未指定の場合のみ対話で確認する。
7. **観点別スキルは独立して起動** — スキル呼び出し機能で複数観点別スキルを独立して実行。並列化できなければ担当を分けて順次実行（Independent 型）
8. **重複報告を抑制** — 各観点別スキルの指摘は重複排除し、最も重い重要度を採用
9. **判定は厳しい側を採用** — 観点間で衝突時はより厳しい評価を最終判定とする
10. **Issues は全件記載・Suggestions は最大 10 件** — Critical/High/Medium は漏れなく、Low/Suggestions は Impact × Effort 降順で 10 件まで
11. **重要度表記の統一** — `Critical / High / Medium / Low` のみ使用
12. **未確認事項の明示** — ビルド未実施・CVE 未スキャン・テスト SKIPPED 等は「未確認事項・制約」セクションに記載
13. **統合サマリのレイアウト統一** — 出力サマリは `${SKILL_DIR}/references/template/output/review-summary.md` の統一フォーマットを **毎回厳守**。セクション順序・見出しは固定。各 H2 セクションは `<details><summary>` 折り畳み + 内部 HTML 記法で出力（タイトル行・ヘッダブロックは対象外）
14. **別 PR 推奨の禁止** — 本 PR スコープ外の指摘は「スコープ外指摘」セクションに分離。「別 PR で対応してください」等の文言は使わない（`${PACKAGE_DIR}/references/scope-out-policy.md`）
15. **PR コメント候補** — 投稿候補を `pr-review` に返す。承認と反映の判断は呼び出し元に委ね、照合済みの結果を state.yaml に記録する。
16. **PR 外への影響禁止** — レビュー中、PR 自体への書き込み（コメント・スレッド・status）以外は禁止。Work Item / Issue / Boards / 別 PR / Wiki / 通知システム等への書き込みは行わない（`${PACKAGE_DIR}/references/scope-out-policy.md` セクション 1.5）

## 実行モード判定

`mode=standard` / `mode=quick`、同等の明示依頼、または委譲元で確定したモードを再質問せず採用する。標準・簡易の入口から始めた場合も同じで、[入口の共通動作](../../references/command-common-behavior.md) に従う。未指定で対話できる場合に限り開始前に確認する。

| モード | 動員観点別スキル | 用途 |
|--------|----------------|------|
| **標準** | impl / testing / security / arch / frontend（差分内容に該当しないものは省略可） | 通常のコードレビュー・PR レビュー（既定） |
| **簡易** | impl / testing / security の必須トリオのみ | 軽微な修正・時間 / コスト制約 |

**非対話モード時の既定**: 標準モード。

詳細は `${SKILL_DIR}/references/flow/mode-selection.md` を参照。

## PR レビューとの関係

依存方向は **単方向**: `pr-review → code-review` のみ。本スキルは PR 識別子を直接処理しない（`scope=pr-diff` で差分を受け取る）。本スキルから `pr-review` を呼び出すことも禁止（循環防止）。
詳細は `${PACKAGE_DIR}/references/comment-resolution-judge.md` セクション 0 を参照。

## 実行フロー

作業 ID を指定した共有差分の簡易レビューでは [local-review](../local-review/SKILL.md) に委ねる。以下の詳細レビュー専用の永続データと保存制約を共通の簡易報告書には適用しない。

```mermaid
flowchart TD
  SP[Step 0-P: 事前準備\n前回state読込・inputs確認] --> S0[Step 0: モード選択（標準/簡易）]
  S0 --> S1[Step 1: スコープ確定（PR/ブランチ/ファイル）]
  S1 --> S2[Step 2: 変更内容の把握＋プロジェクト規約読込＋inputs読込]
  S2 --> S3[Step 3: 動員する観点別スキルの決定]
  S3 --> S35[Step 3.5: チームレビューの採用判定]
  S35 -->|チームレビューの採用| S4T[Step 4-T: チーム組成・議論実行]
  S35 -->|サブエージェント方式| S4[Step 4: 観点別スキルをスキル呼び出し機能で並列起動]
  S4T --> S5[Step 5: 結果統合・重複排除]
  S4 --> S5
  S5 --> S6[Step 6: 優先度ランキング]
  S6 --> S7[Step 7: Verdict 判定]
  S7 --> S8[Step 8: 統合サマリ出力]
  S8 --> S85[Step 8.5: state.yaml 出力]
```

ステップごとの詳細は `${SKILL_DIR}/references/flow/flow.md` を参照。
Step 0-P（事前準備）の詳細は `${SKILL_DIR}/references/state/state-management.md` および `${SKILL_DIR}/references/state/inputs-management.md` を参照。
Step 3.5 / Step 4-T の詳細は `${SKILL_DIR}/references/flow/team-selection.md` を参照。
Step 8.5（state.yaml 出力）の詳細は `${SKILL_DIR}/references/state/state-management.md` を参照。

### 対象と統合結果の確認

- 対象の指定がなければ[比較範囲](references/flow/scope-detection.md)を解決する。作業ブランチでは、確認できるリモート参照から比較先を選び、選択理由を残す。対象や基準を一意に決められない場合は停止する。ブランチの上にいない状態（CI の取り出しに多い）、コミットの無いリポジトリ、Git の外では、[対象の決め方](../../references/without-task-id.md#対象の決め方) の順で決める。履歴の浅い取り出しでは、ブランチの上でも止まらずに、[履歴が足りないとき](../../references/without-task-id.md#履歴が足りないとき) に従う。
- 仕様を確認するときは[入力候補](references/state/inputs-management.md)を調べる。チケットの手掛かりがなければ、仕様書パス、口頭説明、仕様確認不要の選択肢を示す。非対話では質問を省略し未確認範囲を残す。
- 言語ごとに[プロファイル](../../references/language-detection.md)を照合する。未収録の言語はその旨と、プロジェクト規約・汎用観点に限定した範囲を報告する。
- [統合手順](references/flow/flow-steps-review.md)と[重要度・信頼度の規則](../../references/severity-ranking.md)を用い、重複統合、重要度の下限確認、低信頼指摘の選別を経てから件数と判定を確定する。削除側で失われた防御も統合対象とする。
- [採番規則](references/output/output-format-details.md)で既存マーカーや前回の指摘との衝突を確認し、採番後の同じ ID を報告書・状態・委譲先で使う。

### Step 8.5 state.yaml 出力先パス（必須・厳守）

詳細レビューの状態は明示したタスクの `workspace/deep-code-review/` 内に保存する。[作業 ID を採れないとき](../../references/without-task-id.md)は、どのファイルも作らない。

```
REPO_ROOT/.agent/.local/work/<ID>/workspace/deep-code-review/{branch_name}/{yyyyMMdd_HHmmss}/state.yaml
REPO_ROOT/.agent/.local/work/<ID>/workspace/deep-code-review/{branch_name}/{yyyyMMdd_HHmmss}/review-summary.md
```

| データ | 保存先 | ライフサイクル |
|--------|--------|--------------|
| **state.yaml / review-summary.md** | **`.agent/.local/work/<ID>/workspace/deep-code-review/{branch}/`** | **同じタスクでブランチごとに保持** |
| **inputs/**（仕様書・設計書） | **`.agent/.local/work/<ID>/workspace/deep-code-review/{branch}/inputs/`** | **同じタスクでブランチごとに保持** |
| finding-thread-map.json（pr-review 用） | `.agent/.local/work/<ID>/` | タスク単位 |
| progress.md | `.agent/.local/work/<ID>/` | タスク単位 |

> 詳細レビューの状態と成果物への相対リンクは親の記録担当が `progress.md` に記録する。1 回の更新で示せる成果物は 1 つなので、`state.yaml` と `review-summary.md` は続けて記録する。委譲を受けた場合は、その担当に結果を返す。再開時は同じ ID を使い、タスク直下の簡易報告書を上書きしない。

## チームレビュー / 観点別スキル委譲

Step 3.5 の チームレビューの採用判定（5パターン選定・フォールバック・ユーザー承認）、Step 4-T のチーム議論実行、Step 2 のプロジェクト規約読み込み、仕様書ベースの整合性チェック（`spec=<path>` 引数）、観点別スキルへの委譲方法（引数フォーマット・動員パターン・省略判定）の詳細は **すべて `${SKILL_DIR}/references/flow/flow.md` に集約**。

## 参照

| ファイル | 内容 |
|---------|------|
| `${SKILL_DIR}/references/CLAUDE.md` | **読み込みガイド（最初に読む）** |
| `${SKILL_DIR}/references/flow/flow.md` | Step 0-P〜8.5 の実行手順・委譲方法・チームレビューの詳細 |
| `${SKILL_DIR}/references/flow/mode-selection.md` | 標準/簡易モード選択 |
| `${SKILL_DIR}/references/flow/scope-detection.md` | スコープ確定・比較ブランチ自動判定 |
| `${SKILL_DIR}/references/flow/team-selection.md` | チームレビュー 5パターン選定・フォールバック |
| [team-selection-flow.md](references/flow/team-selection-flow.md) | チームレビューの運用と、選定した役割の個別委譲 |
| [state-management.md](references/state/state-management.md) | state.yaml の管理・読み書き手順 |
| `${SKILL_DIR}/references/state/inputs-management.md` | 仕様書・設計書（inputs フォルダ）の管理 |
| `${SKILL_DIR}/references/state/code-trustworthiness.md` | コード信頼性原則（U14） |
| `${SKILL_DIR}/references/output/output-format.md` | 出力フォーマット・Verdict 判定 |
| `${SKILL_DIR}/references/template/output/review-summary.md` | 統合サマリの実体テンプレート（C7 の SSOT・template 優先） |
| `${SKILL_DIR}/references/template/state/state-template.yaml` | state.yaml テンプレート（Step 8.5） |
| `${SKILL_DIR}/references/quality/checklist.md` | Universal U1〜U16 + Coordinator C1〜C25 の達成チェック |
| `${PACKAGE_DIR}/references/agents.md` | エージェント選定・プロンプト構成 |
| `${PACKAGE_DIR}/references/severity-ranking.md` | 重要度付与・重複統合・信頼度足切り（C24） |
| `${PACKAGE_DIR}/references/language-detection.md` | 言語・FW 検出手順と観点プロファイル対応表（Step 2 / C23） |
| `${PACKAGE_DIR}/references/conventions-resolution.md` | レビュー基準（規約）の 5 段階優先順位解決（Step 2） |
| `${PACKAGE_DIR}/references/languages/CLAUDE.md` | 言語別レビュー観点プロファイル（8 言語）の読み込みガイド |
| `${PACKAGE_DIR}/references/scope-out-policy.md` | 別 PR 推奨の禁止・スコープ外指摘 |
| `${PACKAGE_DIR}/references/skill-rules-matrix.md` | ルール ID 体系・スキル別適用マトリクス |

## 重要な制約

- 基本原則（上記セクション参照）を厳守すること。特に「提出コードの信頼性原則」「プロジェクト規約の最優先遵守」「別 PR 推奨の禁止」「PR 外への影響禁止」
- 書き込みは、レビュー結果出力（state.yaml / review-summary.md / inputs）、進捗の記録、利用者が認めた `.gitignore` の 1 行、および PR コメント一時ファイル作成にのみ行い、レビュー対象のソースコードには書き込まない

## 責務外

- E2E テスト・結合テスト・ブラウザテスト・性能テストの実行
- バグ修正の実装（指摘・推奨対応の提示にとどめる）
- リリース可否の最終決定（Verdict は技術観点。リリース判断は人間が負う）

> ビルド・Linter・ユニットテスト・依存検査は担当ごとに対象コマンドの実行許可を確認する。
