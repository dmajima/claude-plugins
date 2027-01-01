---
name: code-review-testing
description: "コード差分のテスト品質・網羅性をレビューし、許可された単体テストを実行する。「テストコードをレビューして」「テスト網羅性を確認」「ユニットテストを実行して」や code-review の委譲で使う。E2E との混合依頼では単体分を担当。Use when reviewing or running unit tests. SKIP when running planned cases (deep-test:test-run-unit) or reviewing app logic (code-review-implementation)."
compatibility: 作業 ID と進捗の記録に、Node.js 24 以上と Git 2.31 以上を使う。無くても、記録をせずにレビューできる。
allowed-tools:
  - Read
  - Grep
  - Glob
  - Agent(test-engineer)
  - Agent(test-runner)
---

[実行環境と再開条件](../../references/execution-context.md)を先に確認する。どのホストでも同じ手順と作業 ID を使う。作業 ID の採番・再開・記録は [作業 ID と進捗の手順](../../scripts/_shared/work/guide.md)、スキルの呼び出し・質問・委譲の行い方は [ホスト別の補足](../../references/host.md) に従う。

# code-review-testing スキル

## 責務

コード変更を **テスト観点** からレビューする。観点は2つ:

## トリガー条件

- code-review オーケストレーターからスキル呼び出し機能経由で委譲された場合（標準・簡易モード両方の必須スキル）
- 「テストコードをレビューして」「テスト網羅性を確認して」「差分のテスト品質をレビューしてユニットテストを実行して」と言われた場合
- 直接起動でユニットテストと E2E の実行を同時に求められた場合。計画書で指定された TC-UNIT の実行は `deep-test:test-run-unit` が担当する。

## 前提

- レビュー対象の差分・プロジェクト規約サマリが引数で渡されていること
- test-engineer / test-runner エージェント定義が `${PACKAGE_DIR}/agents/` に存在すること

| 観点 | 担当エージェント | 責務 |
|------|----------------|------|
| テストコード品質 | test-engineer | ユニットテストの網羅性・エッジケース・モック過剰・命名・AAA パターン遵守 |
| ユニットテスト実行 | test-runner | プロジェクトのユニットテスト実行・pass/fail 報告（**実行コマンド可**） |

## 動的検証

`test-runner` は利用中のホストで対象のテストコマンドの実行が許可された場合のみ実行する。
今回の対象・実行場所・引数・副作用を限定して実行許可を照合する。汎用のシェル許可や利用者設定の変更は行わない。
権限なし・テスト基盤なし・実行不能の場合は SKIPPED として記録。

## E2E・結合テストはスコープ外

`test-runner` が実行するのは **ユニットテストのみ**。E2E / 結合 / ブラウザテスト / 性能テストは本スキルの対象外。
混合依頼では対象の差分と基盤を確認し、単体は通常どおり評価して実行件数と成否、または SKIPPED の理由を返す。E2E は未実施と明記し、業務シナリオの実行先として `deep-test:test-run-scenario` を案内する。対象外のテストを自動実行してはならない。対象外の指摘は中間レポートに含めない。

## 実行モード判定

**起動形態（委譲 / 単独）** を判定する。対話 / 非対話の UI モード判定（対話）はオーケストレーター（`code-review`）責務であり本スキルは行わない。

| 入力 | 起動形態 | 動作 |
|-----|---------|------|
| `code-review` から Skill 委譲（引数に規約サマリ / `language-profiles` 等） | 委譲 | モード・スコープ・言語プロファイルは確定済みとして受領し、非対話で観点別レビューを実行。同じ `task` と `progress-owner` を各役割へ伝え、進捗を編集せず状態・結果・未確認事項を親へ返す |
| ユーザーが直接起動（「テストコードをレビューして」等） | 単独 | 対象差分・言語/FW を自己検出（O10）し、指定の作業 ID の `progress.md` を記録担当として維持（新規時のみ作成、O8）。標準/簡易モードの確認は行わない |

## 入力

| 引数 | 内容 |
|------|------|
| スコープ | レビュー対象（差分・PR・ファイル一覧） |
| プロジェクト規約サマリ | `.agent/project.md` / `.agent/references/` 等の要約 |
| 言語プロファイル | `language-profiles=<...>` 形式。検出言語・FW の観点プロファイルパス一覧（`${PACKAGE_DIR}/references/languages/` / `frameworks/`）。未受領時は `${PACKAGE_DIR}/references/language-detection.md` で自己検出する（O10） |
| テストプロジェクト情報 | 対象テストプロジェクトの場所・実行コマンド・想定実行時間（任意） |

## 実行フロー

1. 引数を解釈し、テストファイル差分・関連プロダクトコード・テストプロジェクトを確定
1.5. `language-profiles` の適用観点プロファイルを確認し（未受領時は `${PACKAGE_DIR}/references/language-detection.md` で自己検出）、各エージェントのプロンプトに言語プロファイル参照指示（`${PACKAGE_DIR}/references/common-references.md` セクション 4.5 のテンプレート）を含める。**言語プロファイルは hub（`<言語>.md`）＋観点別 details（`-impl` / `-core` / `-security`）の 2 層構成**であり、各エージェントは hub と **自担当節に対応する details のみ** を読み取る（test-engineer / test-runner は主に hub 節6 の動的検証コマンド）（O10）
2. 2エージェントを **独立して起動（可能なら並列）**:
   ```
   delegate(role: "test-engineer", ...)
   delegate(role: "test-runner",   ...)
   ```
3. 各エージェントの結果を **観点別中間レポート** にまとめて返却

## 参照

共通リファレンスは **`${PACKAGE_DIR}/references/common-references.md`** に集約済み（プラグイン内 SSOT）。
ルール ID 体系（Universal U1〜U16 + Observation O1〜O10）は `${PACKAGE_DIR}/references/skill-rules-matrix.md` を参照。

## 達成チェックリスト

- `${SKILL_DIR}/references/checklist.md` — 中間レポート返却前のルール達成チェック

> 統合サマリの最終フォーマット・Verdict 判定はオーケストレーター（`code-review`）責務。本スキルは中間レポート（後述「出力フォーマット」の形式）を返すのみ。

## 出力フォーマット

```markdown
## テスト観点レビュー結果

### test-engineer
- 検出したテスト品質問題: ...
- 推奨される追加テストケース: ...

### test-runner
- 実行ステータス: GREEN | RED | SKIPPED（理由）
- 実行コマンド: ...
- 失敗したテスト（RED時）: ファイル:メソッド・失敗理由
```

## 重要な制約

- ファイル書き込み機能によるレビュー対象ソースコードの変更は行わない

## 責務外

進捗管理（U5・複数エージェント並列起動時の `progress.md` 維持）と、自スキル外と判断した指摘の他観点別スキルへの振分けルールは **`${PACKAGE_DIR}/references/common-references.md` セクション4 / セクション5** に集約済み。
