# 波1　両ホスト向けプラグインの生成と検査

2026年12月13日（JST）。対象は `dmajima/claude-plugins`、基準は[波0](wave0.md)の最終コミット `42b5cce`。変更したプラグインは `extension-toolkit` だけ。ローカル版は **2.0.1**。

## 導入と成果物

[導入手順](../../plugins/extension-toolkit/README.md#codex-cli) に従い、Codex では `extension-toolkit@dmajima-codex-plugins` を選ぶ。Claude Code の設定や互換インポートを使わない。例として、作成先のリポジトリで次のように依頼する。

> `$extension-toolkit:native-toolkit` 作者 Example、名前 demo、スキル名 inspect、目的は仕様確認。両ホスト向けにプレビューしてください。

- 既定では `plugins/demo/` に両マニフェスト、`skills/inspect/`、`references/procedures.md`、README、MIT LICENSE を用意する。スキル本文と手順はそれぞれ一組。初期版は 0.1.0。業務固有の入出力・停止条件は雛形を作った後に具体化する。
- `create` は両対応と片側だけの新規作成、`add-skill` は既存ホストを維持する追加。公開範囲を限定している既存プラグインへの追加は停止する。ホスト追加は別の判断とする。
- 当時の `init-project` は後に廃止。現在はプラグイン内に進捗テンプレートを同梱し、利用先の案件の索引や同期基準には触れない。
- 変更時は [生成手順](../../plugins/extension-toolkit/references/native.md) に従い `--apply` を明示する。`register` は明示したローカルカタログへの掲載、`sync-readme` は掲載済みの版の反映に使う。カタログ追加や外部公開を雛形生成に含めない。

## 配布構成と実測

| 項目 | Codex CLI 0.163.0 | Claude Code 2.1.346 |
|---|---|---|
| カタログ | `.agents/plugins/marketplace.json` の2件 | `.claude-plugin/marketplace.json` の既存13件を維持 |
| 同じ配布元 | `./plugins/extension-toolkit` | `./plugins/extension-toolkit` |
| 入口 | `$extension-toolkit:native-toolkit` の1スキル | `/extension-toolkit:native-toolkit`。既存の `/extension` からも案内 |
| マニフェスト | `.codex-plugin/plugin.json`、スキルの探索先を限定 | `.claude-plugin/plugin.json`、12スキル、1コマンド、4エージェントを検出 |
| フック | 0件 | `adapters/claude-code.json` の PreToolUse と Stop、合計3処理 |

両方のカタログがある状態と、試験対象だけのカタログ・マニフェストを置いた状態で確認した。Codex 単体の試験コピーでは Claude のコマンド、エージェント、アダプターも除いた。通常の配布物にはそれらも含まれる。起動範囲の指定と梱包範囲は異なる。

**検証の境界**　各 CLI を新しいローカルプロファイルで動かし、明示起動によるスキル本文の展開をループバックの模擬 API で確認した。最初のモデル要求で停止し、テストがインストール先の生成スクリプトを実行した。生成した `demo` も登録・再導入し、`demo:inspect` の本文を両 CLI で確認した。実モデルの判断、自然文での自動起動、コマンドからの委譲は未検証。

**波1当時の Claude の依存**　元の宣言では `anthropic-agent-skills` の2件が未解決だとスキルの読み込みが止まった。隔離コピーのみで `example-skills` と `document-skills` の参照先をローカルの代替カタログに変更した。本体の依存宣言と既存カタログは維持した。

**現行の再検証**　参考スキル2件の自動導入を廃止した。[導入試験](../../tests/wave1/hosts.mjs) は両ホストで代替カタログを使わず、単独配置と同居配置を検証する。外部の参考実装を使う場合は[機能別の依存関係](../../README.md#機能別の依存関係)を参照。

## 検証結果

Windows x64 26H2 ビルド 26300.10253、PowerShell 7.7.0、Node.js 24.16.0、Git 2.41.0.windows.2、CPython 3.9.8 の隔離環境を使用。Windows PowerShell 5.1.26100.10248 でも生成試験と静的検査を実行した。

| 検査 | 結果 |
|---|---|
| 両対応・Claude 単体・Codex 単体 | プレビューで変更なし。作成、スキル追加、個別登録、版の同期と再実行を確認。編集済みの雛形や不正な名前は拒否 |
| 配布・参照 | 13パッケージを検査。版の不一致・据え置き・降格、カタログの重複、不正な配布先、共通 Markdown のホスト依存・リンク切れ・範囲外参照を検出 |
| フック | 既定位置と明示指定の混在、参照のないアダプター、処理ファイルの欠落を検出。Git Bash で振り分けと版警告を単独実行。実セッションの編集・停止イベントによる発火は未検証 |
| Git と再開 | 波0の例と生成したハーネスで両方向に同じ進捗と成果物を読んだ。競合時の原本保持、曖昧な再開とジャンクションの拒否、追跡対象と除外の境界を確認。別のチェックアウトに進捗は含まれない |
| 波0の回帰 | `convert-doc` 5.1.0 の両 CLI 各2構成で HTML の SHA-256 が [波0の値](wave0.md) と一致。既定のフック探索、明示指定、分離、ルートのマニフェスト競合も再確認 |
| 既存レビュー | toolkit は Critical 0、High 0、Medium 1。既存 Python 処理向けの `run_via_job.sh` 推奨が残る。今回の Python 実行には PowerShell の Start-Job を使用。生成した正常な Codex 単体サンプルは指摘なし |
| Claude の原本検査 | `claude plugin validate` は警告付きで通過。既存の `category` と `allowCrossMarketplaceDependenciesOn` はプラグイン側で無視され、アイコン未指定と `network.hosts` 未宣言の案内も出た |

## 主な変更ファイル

- ルートの `README.md`、`.agents/plugins/marketplace.json`、[CI](../../.github/workflows/plugin-checks.yml)、`.agent/project.md` と `.agent/references/` の検証記録。
- `plugins/extension-toolkit/` の両マニフェスト、README、`commands/extension.md`、`skills/native-toolkit/`、既存 toolkit の各入口、`skills/extension-review/`、[設計判断](../../plugins/extension-toolkit/references/architecture/decisions-034.md) と関連規約。
- 同プラグインの `references/scripts/native/`、`references/templates/native/`、`references/scripts/hooks/`。従来の `hooks/hooks.json` は `adapters/claude-code.json` に移設。
- `tests/wave1/` の生成・拒否・フック・実機試験と `tests/wave0/` のプロファイル・起動・引き継ぎ試験。全差分は波1のブランチで `git diff --name-status 42b5cce HEAD` を参照。

## 再現と保留

信頼できるチェックアウトのルートで実行する。試験データとプロファイルは `.agent/.local/work/` 配下だけに作る。基準 SHA は波1の再現用。別の変更では適切な変更前コミットを指定する。

```sh
node plugins/extension-toolkit/references/scripts/native/check.mjs --root . --base 42b5cce
node tests/wave1/generation.mjs
node tests/wave1/checks.mjs
node tests/wave0/handoff.mjs
node tests/wave0/handoff.mjs --generated
bash tests/wave1/hooks.sh
node tests/wave1/hosts.mjs --candidate
node tests/wave1/hosts.mjs
```

Bash 試験には jq、引き継ぎ試験にはリンク作成権限が必要。実機試験には両 CLI が必要。HTML 回帰は [波0の再現方法](wave0.md#再現方法) に従う。

CI は Windows と Ubuntu で上記の静的検査とローカル試験を行う構成。版は PR または push の比較元から検査する。CLI 実機試験は別途行う。今回は YAML と Windows のローカル実行まで確認した。GitHub Actions 上での実行、Linux、デスクトップ、外部配布、旧版からの更新・切り戻し、信頼を付与した Codex フックの実行は未検証。

次の波2では `project-harness`、`coding`、`maintenance` をサンプルリポジトリで検証する。共通の規約と進捗の読取・更新、掃除の dry-run を対象とし、実案件の移行、利用者設定の同期、実削除は別扱いとする。
