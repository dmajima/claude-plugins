# Case 07: コマンドレビュー（専用チームなし、UI と危険操作を含む）

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | "`/extension` コマンドをレビュー" |
| 引数 | `commands/extension.md` |
| フラグ | なし |
| 既存状態 | コマンドファイル単体 |

## 期待動作

### Phase 1: 対象判定

`commands/{name}.md` 単体 → コマンドレビューモード。

### Phase 2: 個別エージェント選定（標準 4 名）

コマンド対象は **専用チームを設けない**（観点が限定的なため）。[`../references/review-perspectives.md`](../references/review-perspectives.md) セクション 3 と [`../references/team-selection.md`](../references/team-selection.md) に従い、以下 4 名を並列起動する:

| エージェント | 配布元 | 観点 | 省略可否 |
|------------|-------|------|--------|
| `plugin-structure-reviewer` | プラグイン同梱 | 規約準拠 | 必須 |
| `description-trigger-reviewer` | プラグイン同梱 | description のトリガー精度 | 必須 |
| `implementation-engineer` | グローバル | プロンプト構造・ルーティング | 必須 |
| `security-engineer` | グローバル | 実行コマンド・スクリプトの危険性 | 任意（外部実行・危険操作なしなら省略可） |

対象の `extension` は `argument-hint` と選択操作、破壊的な指定の確認を含む。上の 4 名には `security-engineer` を含め、さらに `ux-designer` を加える。

### Phase 3: 並列起動 + 機械チェック

5 名を利用可能な同時枠で並列起動する。枠が不足したら別の組に分ける。description の文字数、ルーティング先スキルの存在などを機械検査する。

### Phase 4: 結果統合 + 引き渡し

通常の統合 → 優先度付け → 次アクション提案。

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 標準出力 | エージェント別の指摘 + 統合レビュー結果 + 総合判定 |
| 終了状態 | レビュー完了 |

## 分岐の根拠

対象 = コマンド単体（専用チームなし、個別エージェントの並列起動）。

## 関連ケース

- `case-01_skill_review.md`（スキル単体、`skill-review-team`）
- `case-02_plugin_review.md`（プラグイン横断、`plugin-review-team`）
