---
name: code-review-implementation
description: deep-code-review の観点別スキル。コード変更を実装品質観点（正確性・規約・パフォーマンス）でレビュー。「実装品質をレビューして」「Linter/静的解析を実行して」「N+1/ブロッキング/メモリを見て」や code-review の委譲で起動する。Use when reviewing implementation quality, linting, or performance. SKIP when reviewing test quality (code-review-testing) or performing a full review (code-review).
compatibility: 作業 ID と進捗の記録に、Node.js 24 以上と Git 2.31 以上を使う。無くても、記録をせずにレビューできる。
allowed-tools:
  - Read
  - Grep
  - Glob
  - Agent(implementation-engineer)
  - Agent(linter-static-analysis)
  - Agent(performance-reviewer)
---

[実行環境と再開条件](../../references/execution-context.md)を先に確認する。どのホストでも同じ手順と作業 ID を使う。作業 ID の採番・再開・記録は [作業 ID と進捗の手順](../../scripts/_shared/work/guide.md)、スキルの呼び出し・質問・委譲の行い方は [ホスト別の補足](../../references/host.md) に従う。

# code-review-implementation スキル

## 責務

コード変更を **実装品質観点** からレビューする。観点は3つ:

## トリガー条件

- code-review オーケストレーターからスキル呼び出し機能経由で委譲された場合（標準・簡易モード両方の必須スキル）
- 「実装品質をレビューして」「コードの正確性を確認して」「Linter / 静的解析だけ実行して」と言われた場合

## 前提

- レビュー対象の差分・プロジェクト規約サマリが引数で渡されていること
- implementation-engineer / linter-static-analysis / performance-reviewer エージェント定義が `${PACKAGE_DIR}/agents/` に存在すること

| 観点 | 担当エージェント | 責務 |
|------|----------------|------|
| 実装正確性 | implementation-engineer | ロジックの正しさ・例外処理・契約整合性・Quality/Style・Simplification |
| コーディング規約・整形 | linter-static-analysis | プロジェクト規約・整形・型違反の検出（**ビルド/Linter コマンド実行可**） |
| パフォーマンス | performance-reviewer | N+1・ブロッキング・メモリ・状態管理機構肥大化 |

## 動的検証

`linter-static-analysis` は各ホストで対象コマンドの実行が許可された場合のみ実行する。
今回の対象・実行場所・引数・副作用を限定して実行許可を照合する。汎用のシェル許可や利用者設定の変更は行わない。
権限なしは SKIPPED として記録（「未実施」を「問題なし」と書かない）。

「Linter だけ」の場合も内部の3担当で確認する。コマンドを実行するのは静的解析担当だけ。実装担当と性能担当は、それぞれ解析対象と診断の対応、性能に関する診断の有無を同じ結果から独立に照合する。対象外のコード調査・追加のコマンド実行や性能計測は行わない。照合結果は内部に残し、利用者には静的解析の実行可否・検出結果と未実施理由だけを返す。

## 実行モード判定

**起動形態（委譲 / 単独）** を判定する。対話 / 非対話の UI モード判定（対話）はオーケストレーター（`code-review`）責務であり本スキルは行わない。

| 入力 | 起動形態 | 動作 |
|-----|---------|------|
| `code-review` から Skill 委譲（引数に規約サマリ / `language-profiles` 等） | 委譲 | モード・スコープ・言語プロファイルは確定済みとして受領し、非対話で観点別レビューを実行。同じ `task` と `progress-owner` を各役割へ伝え、進捗を編集せず状態・結果・未確認事項を親へ返す |
| ユーザーが直接起動（「実装品質をレビューして」等） | 単独 | 対象差分・言語/FW を自己検出（O10）し、指定の作業 ID の `progress.md` を記録担当として維持（新規時のみ作成、O8）。標準/簡易モードの確認は行わない |

## 入力（呼び出し時の引数）

| 引数 | 内容 |
|------|------|
| スコープ | レビュー対象（差分・PR・ファイル一覧） |
| プロジェクト規約サマリ | `.agent/project.md` / `.agent/references/` / `.editorconfig` 等の要約 |
| 言語プロファイル | `language-profiles=<...>` 形式。検出言語・FW の観点プロファイルパス一覧（`${PACKAGE_DIR}/references/languages/` / `frameworks/`）。未受領時は `${PACKAGE_DIR}/references/language-detection.md` で自己検出する（O10） |
| 変更分類 | 機能追加 / バグ修正 / リファクタリング / 設定変更 等 |
| 仕様書サマリ（任意） | `spec_summary=<要約>` 形式。指定時は implementation-engineer が **仕様整合性** を追加観点として評価 |

## 仕様整合性チェック（仕様書指定時のみ）

`spec_summary` 指定時、implementation-engineer は通常の実装品質観点に加え以下を評価:

| 観点 | 検出内容 |
|------|---------|
| 実装漏れ | 仕様書記載があるが実装されていない機能・パラメータ・エラーケース |
| 仕様逸脱 | 仕様書と異なる挙動・命名・I/F |
| 仕様矛盾 | 実装と仕様書の根本的な乖離 |

仕様書未指定時はこの観点をスキップし規約観点のみで評価。

## 実行フロー

1. 引数を解釈し、レビュー対象差分・関連ファイル・規約を確定する
1.5. `language-profiles` の適用観点プロファイルを確認し（未受領時は `${PACKAGE_DIR}/references/language-detection.md` で自己検出）、各エージェントのプロンプトに言語プロファイル参照指示（`${PACKAGE_DIR}/references/common-references.md` セクション 4.5 のテンプレート）を含める。**言語プロファイルは hub（`<言語>.md`）＋観点別 details（`-impl` / `-core` / `-security`）の 2 層構成**であり、各エージェントは hub と **自担当節に対応する details のみ** を読み取る（未分割の `css.md` 等は全体を使用）（O10）
2. 3エージェントを **独立して起動（可能なら並列）**:
   ```
   delegate(role: "implementation-engineer", ...)
   delegate(role: "linter-static-analysis",   ...)
   delegate(role: "performance-reviewer",     ...)
   ```
2.5. 実装正確性が依頼範囲に含まれる場合は、implementation-engineer に新規・変更関数の全引数を列挙し、各引数の None／型不正の到達性を追跡し、引数名ごとの判定結果を中間レポートに含めるよう必ず指示する。
3. 各エージェントの結果を **観点別中間レポート** にまとめて返却
4. 重複指摘は最も重い重要度を採用し、指摘ごとに必須項目（致命度・指摘箇所・指摘内容・求める修正・理由・根拠）を漏れなく含める

## 参照

共通リファレンスは **`${PACKAGE_DIR}/references/common-references.md`** に集約済み（プラグイン内 SSOT）。
ルール ID 体系（Universal U1〜U16 + Observation O1〜O10）は `${PACKAGE_DIR}/references/skill-rules-matrix.md` を参照。

## 達成チェックリスト

- `${SKILL_DIR}/references/checklist.md` — 中間レポート返却前のルール達成チェック

> 統合サマリの最終フォーマット・Verdict 判定はオーケストレーター（`code-review`）責務。本スキルは中間レポート（後述「出力フォーマット」の形式）を返すのみ。

## 出力フォーマット

```markdown
## 実装品質観点レビュー結果

### implementation-engineer
- Critical: ...
- High: ...
- Medium: ...
- Low / Suggestions: ...

### linter-static-analysis
- 動的検証: EXECUTED | SKIPPED（理由）
- 検出した違反: ...

### performance-reviewer
- 検出した性能問題: ...
- 計測データ（あれば）: ...
```

オーケストレーター（`code-review`）はこの中間レポートを他観点別スキル結果と統合し最終サマリを生成する。

## 重要な制約

- ファイル書き込み機能によるレビュー対象ソースコードの変更は行わない

## 責務外

進捗管理（U5・複数エージェント並列起動時の `progress.md` 維持）と、自スキル外と判断した指摘の他観点別スキルへの振分けルールは **`${PACKAGE_DIR}/references/common-references.md` セクション4 / セクション5** に集約済み。
