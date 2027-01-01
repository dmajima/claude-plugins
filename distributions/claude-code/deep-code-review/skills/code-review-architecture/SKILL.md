---
name: code-review-architecture
description: deep-code-review の観点別スキル。コード変更をアーキテクチャ観点（システム構造・技術選定・データ層）でレビュー。「アーキテクチャ観点でレビューして」「設計影響を確認して」「DB スキーマ変更/マイグレーションをレビューして」や code-review の委譲で起動する。Use when reviewing architecture or DB-layer changes. SKIP when reviewing implementation (code-review-implementation) or other non-design issues.
compatibility: 作業 ID と進捗の記録に、Node.js 24 以上と Git 2.31 以上を使う。無くても、記録をせずにレビューできる。
allowed-tools:
  - Read
  - Grep
  - Glob
  - Agent(architect)
  - Agent(dba)
---

[実行環境と再開条件](../../references/execution-context.md)を先に確認する。どのホストでも同じ手順と作業 ID を使う。作業 ID の採番・再開・記録は [作業 ID と進捗の手順](../../scripts/_shared/work/guide.md)、スキルの呼び出し・質問・委譲の行い方は [ホスト別の補足](../../references/host.md) に従う。

> **.NET の一次情報照合**　[共通の照合手順](../../references/frameworks/dotnet.md) と [外部取得の条件](../../references/safe-external-fetch.md) に従い、利用可能な Microsoft Learn 接続または許可された公式資料を使用する。

# code-review-architecture スキル

## 責務

コード変更を **アーキテクチャ観点・データ層観点** からレビューする。観点は2つ:

## トリガー条件

- code-review オーケストレーターからスキル呼び出し機能経由で委譲された場合（標準モード）
- 「アーキテクチャ観点でレビューして」「設計影響を確認して」「DB スキーマ変更をレビューして」と言われた場合

## 前提

- レビュー対象の差分・プロジェクト規約サマリが引数で渡されていること
- architect / dba エージェント定義が `${PACKAGE_DIR}/agents/` に存在すること

| 観点 | 担当エージェント | 責務 |
|------|----------------|------|
| アーキテクチャ全体整合性 | architect | システム設計・技術選定・拡張性・技術的負債・コンポーネント境界・依存方向 |
| データ層 | dba | DB スキーマ・SQL 最適化・マイグレーション安全性・インデックス・データ整合性 |

## 動的に省略可（責務はオーケストレーター）

> **注意**　architect は常に評価し、DB 変更時は dba も独立して評価する。並列実行が使えなければ担当を分けて順次実行する。本スキルの呼び出しは `code-review` オーケストレーターが判断する。

| エージェント | 内部省略条件（本スキル内で判定） |
|------------|---------|
| architect | 常に起動 |
| dba | SQL / DB スキーマ / マイグレーション変更が一切ない場合のみ内部で省略 |

オーケストレーター側で本スキル自体を省略する条件:
- アーキテクチャに影響しない単純変更（コメント追記・タイプミス修正等）のみ かつ DB 変更なし

## 実行モード判定

**起動形態（委譲 / 単独）** を判定する。対話 / 非対話の UI モード判定（対話）はオーケストレーター（`code-review`）責務であり本スキルは行わない。

| 入力 | 起動形態 | 動作 |
|-----|---------|------|
| `code-review` から Skill 委譲（引数に規約サマリ / `language-profiles` 等） | 委譲 | モード・スコープ・言語プロファイルは確定済みとして受領し、非対話で観点別レビューを実行。同じ `task` と `progress-owner` を各役割へ伝え、進捗を編集せず状態・結果・未確認事項を親へ返す |
| ユーザーが直接起動（「アーキテクチャ観点でレビューして」等） | 単独 | 対象差分・言語/FW を自己検出（O10）し、指定の作業 ID の `progress.md` を記録担当として維持（新規時のみ作成、O8）。標準/簡易モードの確認は行わない |

## 入力

| 引数 | 内容 |
|------|------|
| スコープ | レビュー対象（差分・PR・ファイル一覧） |
| プロジェクト規約サマリ | `.agent/project.md` / `.agent/references/` / `docs/` 配下の設計ドキュメント |
| 言語プロファイル | `language-profiles=<...>` 形式。検出言語・FW の観点プロファイルパス一覧（`${PACKAGE_DIR}/references/languages/` / `frameworks/`）。未受領時は `${PACKAGE_DIR}/references/language-detection.md` で自己検出する（O10） |
| システム全体像 | 既存アーキテクチャ・技術スタック・主要コンポーネントの構成（任意） |
| DB 情報 | DB 種別（SQL Server/PostgreSQL/MySQL等）・テーブル規模・想定データ量・アクセスパターン（DB変更ありの場合） |

## 実行フロー

1. 引数を解釈し、対象差分・関連ファイル・DB マイグレーション SQL を確定
1.5. `language-profiles` の適用観点プロファイルを確認し（未受領時は `${PACKAGE_DIR}/references/language-detection.md` で自己検出）、各エージェントのプロンプトに言語プロファイル参照指示（`${PACKAGE_DIR}/references/common-references.md` セクション 4.5 のテンプレート）を含める。**言語プロファイルは hub（`<言語>.md`）＋観点別 details（`-impl` / `-core` / `-security`）の 2 層構成**であり、各エージェントは hub と **自担当節に対応する details のみ** を読み取る（dba は sql 検出時 `sql.md` hub + `sql-core.md` + `sql-security.md`）（O10）
1.6. .NET 差分では公式資料の対象版を確認し、非推奨 API・破壊的変更を照合する。照合不可なら静的評価の範囲に限定し、一次情報は未照合と記録する。
2. SQL、スキーマ、マイグレーションの差分内容で `dba` の要否を判定する。`.csproj` の存在や DI 登録だけでは DB 変更に該当しない。受領した DB 種別・プロファイル・規模を担当に引き継ぎ、不足する情報だけを未確認とする。
3. 該当エージェントを **独立して起動（可能なら並列）**:
   ```
   delegate(role: "architect", ...)
   delegate(role: "dba",       ...)   # DB 変更あり時のみ
   ```
4. 担当ごとの結果を **観点別中間レポート** にまとめ、適用プロファイルと判断根拠を記す。単独実行では `progress.md` に対象、完了した評価と未確認範囲を記録し、委譲時は呼び出し元へ返す。

## 参照

共通リファレンスは **`${PACKAGE_DIR}/references/common-references.md`** に集約済み（プラグイン内 SSOT）。
ルール ID 体系（Universal U1〜U16 + Observation O1〜O10）は `${PACKAGE_DIR}/references/skill-rules-matrix.md` を参照。

## 達成チェックリスト

- `${SKILL_DIR}/references/checklist.md` — 中間レポート返却前のルール達成チェック

> 統合サマリの最終フォーマット・Verdict 判定はオーケストレーター（`code-review`）責務。本スキルは中間レポート（後述「出力フォーマット」の形式）を返すのみ。

## 出力フォーマット

```markdown
## アーキテクチャ観点レビュー結果

### architect
- 検出した設計上の問題: ...
- 技術的負債リスク: ...
- コンポーネント境界・依存方向に関する指摘: ...

### dba（DB変更あり時のみ）
- スキーマ変更の安全性評価: ...
- マイグレーション戦略の指摘: ...
- インデックス・クエリ最適化提案: ...
```

## 重要な制約

- ファイル書き込み機能によるレビュー対象ソースコードの変更は行わない

## 責務外

進捗管理（U5・複数エージェント並列起動時の `progress.md` 維持）と、自スキル外と判断した指摘の他観点別スキルへの振分けルールは **`${PACKAGE_DIR}/references/common-references.md` セクション4 / セクション5** に集約済み。
