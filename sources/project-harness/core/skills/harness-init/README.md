# harness-init

対象プロジェクトを解析し、AI エージェントの足場となる `.agent` ハーネス（`project.md` + `references/` 配下のドキュメント体系）を初期構築するスキル。

## このドキュメントについて

このファイルは **人間向けのリファレンス** です。エージェントは実行時にこの README を参照せず、[スキル定義](SKILL.md) に従います。

[プラグインの導入方法](../../README.md) で利用するホストの手順を確認してください。

## 使い方

### トリガーフレーズ例

- 「プロジェクトの共通ハーネスを整備して」
- 「.agent ハーネスを初期化して」
- 「このプロジェクトに仕様・設計ドキュメント体系を作って」
- 「既存の画面を登録して、設計書とモックを対応付けて」（構築済みのハーネスでは登録だけを行います）
- スキル名での起動（`harness-init`）。ホストごとの起動の書き方は、[プラグインの README](../../README.md) の導入手順にあります。

[共通手順](../../references/project.md) に従い、使うホストの入口だけを選びます。続きは、同じ Git 作業ツリーで作業 ID を伝えて頼みます。`.agent/.local/work/<作業 ID>/progress.md` と成果物を照合してから再開します。

### 入力 → 出力の流れ

1. 対象プロジェクト（git リポジトリ）で起動する
2. 既存資産（選択した入口・README・docs/）の取り込み方針を確認される
3. プロジェクトを観点別に調査（技術スタック / 機能・画面 / アーキテクチャ / 規約・用語）
4. 検出された機能一覧から、初期ドキュメントの生成範囲を選択する
5. `environments/` に記載する検証コマンドの実行可否を確認される（対象リポジトリのコード実行を伴うため）
6. `.agent/project.md` + `references/` 一式が生成され、検証スクリプトが実行され、`.sync-state.json` が初期化される
7. 選択した入口から `.agent/project.md` にリンクする（承認時のみ）
8. 画面のある案件では、解析した画面と既存の設計書・モック・画像の対応候補が示され、選んだ画面だけが登録される（選ばなければ何も作られない）

## 動作例

入力:

> このプロジェクトの共通ハーネスを整備して。

出力（対象プロジェクト側）:

```text
<target-repo>/.agent/
├── project.md                  # プロジェクト概要・技術スタック
└── references/
    ├── README.md              # ドキュメント索引・整理ルール
    ├── .sync-state.json       # 同期状態
    ├── specs/                 # 仕様設計書
    ├── system-designs/        # 詳細設計書
    ├── flows/                 # 画面位置・アクセス手順
    ├── environments/          # ビルド・テスト・検証コマンド
    ├── conventions/           # コーディング規約
    ├── architecture/          # システム構成・データモデル
    ├── decisions/             # ADR
    ├── design/                # 画面一覧と台帳（画面を登録したときだけ）
    └── glossary.md            # ドメイン用語集
```

画面を登録したときは、選んだ画面の設計書がリポジトリの `specs/screens/` にあります。設計書のない画面には、コードを根拠にした草案を提案します。

## カスタマイズ・拡張

| 変更したいこと | 変更箇所 |
|--------------|---------|
| ハーネスのフォルダ構成・frontmatter と sources 記法・モノレポ適用 | プラグイン共有 `references/structure-spec.md`（SSOT） |
| 記載の原則・秘匿情報の扱い・検証項目 | プラグイン共有 `references/authoring-spec.md`（SSOT） |
| 画面の台帳・判定・登録の手順 | プラグイン共有 `references/screen-spec.md`（SSOT） |
| 生成ドキュメントの雛形 | プラグイン共有 `references/templates/` 配下 |
| 調査エージェントの観点 | `references/agents.md` |
| 実行手順の詳細 | `references/procedures.md` |

## ファイル構成

```text
skills/harness-init/
├── SKILL.md                   # スキル定義
├── README.md                  # 本ファイル（人間向け）
└── references/
    ├── procedures.md          # Phase 1〜7 の詳細手順
    └── agents.md              # 調査・生成エージェントの運用定義
```
