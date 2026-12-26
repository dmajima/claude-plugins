# code-review-testing スキル

コード変更を **テスト観点**（テストコード品質・ユニットテスト実行）からレビューする観点別スキル。
test-engineer と test-runner が独立して評価し、結果を観点別中間レポートとして返す。並列実行が使えない場合は担当を分けて順に進める。

Claude Code では `/deep-code-review:code-review-testing`、Codex では `$deep-code-review:code-review-testing` で同じ [スキル](SKILL.md) を指定できます。

## このドキュメントについて

この README は人間向けのリファレンスです。Claude Code と Codex は実行時にこの README を参照せず、[スキル定義](SKILL.md) と参照資料に従います。

[プラグインの導入方法](../../README.md) で利用するホストの手順を確認してください。

## 評価観点

| 観点 | 担当エージェント | 責務 |
|------|----------------|------|
| テストコード品質 | test-engineer | ユニットテストの網羅性・エッジケース・モック過剰・命名・AAA パターン遵守 |
| ユニットテスト実行 | test-runner | プロジェクトのユニットテスト実行・pass/fail 報告（実行コマンド可） |

補足:

- test-runner の実行対象は **ユニットテストのみ**。E2E / 結合 / ブラウザテスト / 性能テストは本スキルの対象外
- ユニットテストと E2E を同時に依頼された場合も単体分を扱い、未実施の E2E は業務シナリオの担当先を案内する。
- テスト実行は対象コマンド（`dotnet` / `npm` / `jest` / `vitest` / `pytest` 等）が許可されている
  場合のみ行い、権限がない・テスト基盤が存在しない・実行不能の場合は SKIPPED として記録する

## 使い方

### トリガーフレーズ例

```
テストコードをレビューして
テスト網羅性を確認して
差分のテスト品質をレビューしてユニットテストを実行して結果を見せて
エッジケース・モック過剰がないか確認して
```

### 起動経路

| 経路 | 説明 |
|------|------|
| code-review オーケストレーター経由 | 標準・簡易モード両方の必須スキルとして スキル呼び出し機能経由で委譲される |
| 単独起動 | 上記トリガーフレーズで本スキルのみを直接実行する |

## 出力

`SKILL.md` の「出力フォーマット」に従い、test-engineer のテスト品質指摘・推奨追加テストケースと、
test-runner の実行ステータス（GREEN | RED | SKIPPED）を **観点別中間レポート** として返却する。
統合サマリの最終フォーマット・Verdict 判定はオーケストレーター（`code-review`）の責務。

## ファイル構成

[評価一覧](evals/README.md) に入力例と期待結果をまとめています。

```
sources/deep-code-review/core/skills/code-review-testing/
├── SKILL.md                              # 担当エージェントが実行時に読むスキル定義
├── README.md                             # 本ファイル（人間向け）
├── evals/                                # 動作例と期待結果
└── references/
    └── checklist.md                      # 中間レポート返却前の達成チェックリスト
```

## スコープ外

- レビュー対象ソースコードの変更（指摘提示のみ）
- E2E / 結合 / ブラウザ / 性能テストの実行・評価
- 統合サマリ生成・Verdict 判定（code-review オーケストレーターが担当）

## 関連スキル

- `code-review` — オーケストレーター（モード選択・観点別スキル統合）
- `code-review-implementation` / `code-review-security` / `code-review-architecture` / `code-review-frontend` — 他の観点別レビュー
