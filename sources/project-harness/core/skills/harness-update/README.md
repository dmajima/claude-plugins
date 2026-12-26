# harness-update

構築済みの `.agent` ハーネスへ、開発・修正で生じたコード変更を差分反映するスキル。
最終同期コミットと HEAD の差分から影響ドキュメントを特定し、記載内容・索引・同期状態を最新化する。
`harness-define` で先行作成した未実装仕様（`status: draft` / `agreed`）への実装の紐付け（実装追随）も担う。
画面を登録した案件では、設計書・モック・画像のどれが古くなったかを、製品コードの反映とは分けて示す。

## このドキュメントについて

このファイルは **人間向けのリファレンス** です。Claude Code と Codex は実行時にこの README を参照せず、[スキル定義](SKILL.md) に従います。

[プラグインの導入方法](../../README.md) で利用するホストの手順を確認してください。

## 使い方

### トリガーフレーズ例

- 「ハーネスを更新して」
- 「変更をドキュメントに反映して」
- 「開発内容を .agent に同期して」
- 「実装を仕様に紐付けて」（spec-first で作成した仕様への実装追随）
- 「登録した画面に古いものがないか監査して」
- `$project-harness:harness-update`（Codex）または `/project-harness:harness-update`（Claude Code の短縮コマンドは `/project-harness:update`）
- `harness.mjs check` による明示的な検査、または両ホスト（Claude Code・Codex）の SessionStart フックの鮮度通知（「乖離が閾値を超えています」）を受けた実行

[共通手順](../../references/project.md) に従い、対象のホストだけを選びます。引き継ぎは同じ Git 作業ツリーで `work.mjs resume` に同じ ID を渡し、`.agent/.local/work/<ID>/progress.md` と成果物を照合します。

### 入力 → 出力の流れ

1. `.sync-state.json` の最終同期コミットと HEAD の差分（変更ファイル一覧）を取得する
2. 各ドキュメントの frontmatter `sources` と照合し、影響を 5 分類（更新 / ソース移動 / 新規候補 / 整理候補 / ハーネス直接編集）する。どの `sources` にもマッチしない追加ファイル群は、新規候補とする前に未実装仕様（`status: draft` / `agreed`）との対応を照合する（実装追随）
3. 反映計画が提示され、対象を選択する（実装追随は `sources` 設定 + `implemented` 昇格を常に個別確認）
4. ドキュメント更新・新規作成・実装追随・索引同期が実行される
5. 製品変更の反映と検証が完了し、保留がない場合のみ `.sync-state.json` の基準を更新する

### 画面を登録した案件

製品コードの乖離がなくても、登録した画面を検査してから終わります。たとえば画面設計書のエラー文言を変えると「設計書変更・モック要確認」、そのあとモックを直すと「モック変更・再撮影候補」と示します。ほかの画面には影響しません。登録した画面の設計書・モック・画像だけのコミットは、製品コードの変更として数えません。台帳と資料の対応が壊れているときは、候補を示して直してから同期します。画面のない案件と、登録していない構成仕様 2.0 の案件では、これまでと同じ動作です。

用語集・規約など対応ソースを持たないドキュメントも棚卸しする場合は `harness-update` に `--full` を指定する方法（全量監査モード）を使う。登録した全画面と、まだ登録していない画面の候補も調べる。

## 動作例

入力:

```text
Codex  $project-harness:harness-update
Claude Code  /project-harness:update
```

出力（反映計画の例）:

```text
| 分類 | ドキュメント | 起因する変更 | 反映内容 |
|------|-------------|-------------|---------|
| 更新 | specs/login-screen.md | src/auth/（M） | バリデーション仕様の変更反映 |
| 実装追随 | specs/order-entry.md（agreed） | src/features/order/（A 群） | sources 設定 + 突合 + implemented 昇格 |
| 新規 | specs/report-export.md | src/report/（A 群） | 新機能の仕様書作成 |
| 整理候補 | flows/legacy-menu.md | src/menu/（D） | 対応ソース削除のためアーカイブ提案 |
```

## カスタマイズ・拡張

| 変更したいこと | 変更箇所 |
|--------------|---------|
| 差分検出・分類のルール・全量監査 | プラグイン共有 `references/sync-spec.md`（SSOT） |
| 記載の原則・秘匿情報の扱い・検証項目 | プラグイン共有 `references/authoring-spec.md`（SSOT） |
| 画面の判定・記録・修復 | プラグイン共有 `references/screen-spec.md`（SSOT） |
| 鮮度通知の閾値 | 対象プロジェクトの `.sync-state.json` の `threshold_commits` |
| 反映エージェントの構成 | `references/agents.md` |
| 実行手順の詳細 | `references/procedures.md` |

## ファイル構成

```text
skills/harness-update/
├── SKILL.md                   # スキル定義（両ホスト共通）
├── README.md                  # 本ファイル（人間向け）
├── references/
│   ├── procedures.md          # Phase 1〜7 の詳細手順
│   └── agents.md              # 反映エージェントの運用定義
└── evals/
    ├── README.md
    └── case-*.md              # 動作分岐の期待挙動
```
