# 設計ワークフロー詳細（4 フェーズ）

`orchestrator-design` の各フェーズの手順・成果物・品質ゲート。
成果物配置・品質ゲート形式・遡行規定の共通事項は `orchestrator-coding` と同一の運用とする（本ファイルでは設計 WF 固有の差分のみ規定）。

## 0. 共通規定

### 0.1 成果物の配置

[作業領域と引き継ぎ](../../../references/work.md) に従い、同じタスクでは進捗と成果物を再利用する。

```
.agent/.local/work/<作業 ID>/
├── progress.md                # 進捗と再開情報
├── implementation-plan.md      # Phase 1 成果物
├── impact-analysis.md          # Phase 2 成果物
├── implementation-design.md    # Phase 3 成果物
├── design-report.md            # Phase 4 成果物（最終）
├── inputs/                     # ユーザ提供資料（読み取り専用）
└── workspace/                  # 中間生成物・一時ファイル
```

テンプレートは `../../../references/template/`（SSOT）を使用する。**コードの変更は行わない**（設計のみ）。

作業 ID を採れないときは、作業領域を作らず、[作業領域と引き継ぎ](../../../references/work.md) の 5 節のとおり、設計書を含む成果物の全文を会話で示す（フォルダの指定があれば、そこに置く）。以下で成果物のファイルを挙げている所は、会話で示した成果物と読み替える。

### 0.2 品質ゲート判定

品質ゲート判定の形式・判定値は orchestrator-coding の `references/workflow.md` 0.2 節に従う

### 0.3 遡行規定

| 状況 | 遡行先 |
|------|-------|
| Phase 2 で前提（依頼理解）の誤りが判明 | Phase 1 |
| Phase 3 で分析不足が判明 | Phase 2 |
| Phase 4 で成果物の欠落を検出 | 該当フェーズ |

同一フェーズへの遡行は最大 3 回。超過時はユーザに状況（試行内容・残る問題・選択肢）を報告して判断を仰ぐ。

## Phase 1: Intake（指示受領）

| 項目 | 内容 |
|------|------|
| 目的 | 設計依頼の正確な理解とゴールの明文化 |
| 入力 | ユーザの設計依頼（テキスト / 参照ファイル / URL） |
| 成果物 | `implementation-plan.md`（`../../../references/template/implementation-plan.md`） |

手順:

1. 作業 ID を採れるかを、書き込まずに確かめる（[作業領域と引き継ぎ](../../../references/work.md) の 1 節）。採れなければ、同じ文書の 5 節に従う。再開では、指定された作業を読み直す。新規作業の採番は手順 4 で行う
2. 設計のゴール（何を決めれば完了か: 構造 / 技術選定 / データフロー / 移行方針 等）を明文化する
3. 制約（既存資産の維持・期限・技術制約）を整理し、不明点は対話 UI または会話で確認する
4. 新規作業は、作業 ID を採番して作業領域を作る（採れなければ、作らない）。`--goal` には、手順 2・3 で決まった設計のゴールを渡す。ブランチ方針は「コード変更なし」のため確認不要（成果物は作業領域のみ）。`implementation-plan.md` の「ブランチ方針」には「未確認（設計だけ）」と書く。実装に進むときに、`orchestrator-coding` が確認する

品質ゲート観点: 設計ゴールが明文化されているか。

## Phase 2: Analyze（分析）

| 項目 | 内容 |
|------|------|
| 目的 | 言語・規約の確定と現状構造の把握 |
| 入力 | implementation-plan.md |
| 成果物 | `impact-analysis.md`（`../../../references/template/impact-analysis.md`） |

手順:

1. **言語・FW 検出**: [language-detection.md](../../../references/language-detection.md) に従い適用言語スキルを確定する
2. **規約解決**: [conventions-resolution.md](../../../references/conventions-resolution.md) に従い適用規約サマリを生成する（設計書の記法・命名提案に使用）
3. **現状構造の把握**: 既存コードのアーキテクチャ（層構造・モジュール境界・依存方向）と設計対象への影響範囲を調査する。調査量が多く委任可能なら読み取り専用の担当者に依頼する

品質ゲート観点: 言語検出・規約サマリ・現状構造が記録されているか。

## Phase 3: Design（設計）

| 項目 | 内容 |
|------|------|
| 目的 | 設計書の作成と多角的検証 |
| 入力 | impact-analysis.md |
| 成果物 | `implementation-design.md`（`../../../references/template/implementation-design.md`） |

手順:

1. [design-principles.md](../../../references/design-principles.md)（SSOT）の設計観点（節 1）・リスク分類（節 2）・データフロー原則（節 3）に従って設計する
2. 言語のコード構造・FW 構造規約は適用言語スキルの references（`conventions.md` / `frameworks/`）を参照する
3. 実現方式が複数ある場合は代替案を比較し（評価軸: 設計観点 + リスク + 工数）、推奨案を対話 UI または会話で確認する（非対話モードでは推奨案を採用し理由を記録）
4. **設計レビュー**: [design-principles.md](../../../references/design-principles.md) 節 2.3 の判定基準に該当する場合、設計レビュー担当（`architect`）のレビューを実施し指摘を反映する（[agents.md](agents.md)）

品質ゲート観点: 設計観点・リスク対応・データフローが設計書に含まれるか / 代替案の採否理由が記録されているか。

## Phase 4: Report（報告）

| 項目 | 内容 |
|------|------|
| 目的 | 設計成果の集約と実装への引き継ぎ準備 |
| 入力 | 全フェーズ成果物 |
| 成果物 | `design-report.md`（`../../../references/template/design-report.md`） |

手順:

1. 設計の要点・代替案の採否・リスク対応方針・実装への引き継ぎ事項を design-report.md に集約する
2. **機密情報チェック**: 全成果物を内容検索で走査し（`password` / `token` / `secret` / `Bearer ` / `sk-` / `AKIA` / PEM ヘッダ等）、検出時は `***` にマスクする。会話で示す成果物は、示す前にも確かめる
3. ユーザへ設計の要約を報告する（作業領域が無ければ、直し終えた設計書と報告書の全文と、記録が残っていないことも）。実装に進む場合は `orchestrator-coding` に設計成果物のパス（ファイルに置いていなければ全文）を引き継ぐ（実装はユーザの明示指示があるまで開始しない）

品質ゲート観点: 全フェーズの成果物が揃っているか / 機密チェックが完了したか。
