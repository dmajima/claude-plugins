# bridge-init

画面設計書とモックの置き場を準備します。外部サービスを使う場合は接続先と操作を個別に指定してください。

## このドキュメントについて

これは人間向けのリファレンスです。Claude Code と Codex は実行時にこの README を参照せず、[スキル定義](SKILL.md) と参照資料に従います。

[プラグインの導入方法](../../README.md) で利用するホストの手順を確認してください。

## 共通の利用方法

Claude Code では `/design-bridge:bridge-init`、Codex では `$design-bridge:bridge-init` に同じ Git 作業ツリーと作業 ID を指定します。「S001_login の配置を準備」と依頼すると、不足したディレクトリを提示し、対象の範囲で準備します。[ローカル操作](../../references/local-design.md) には Node.js 22 以上と Git が必要です。ログインや外部送信は行いません。

## 外部連携を指定した場合の例

外部連携を明示したときだけ、[接続先と操作権限](../../references/connection.md)を確認します。Claude Code では利用可能な DesignSync、Codex では接続済みの MCP、アプリ、または許可されたブラウザを使います。認証は本人が連携先で行います。接続先の機能や権限が足りない場合は未実施として停止します。旧設定 `.claude/design-bridge.json` だけを使う既存案件では、旧設定と未反映記録を維持します。新しい共通設定を作成する前に別途移行を検討します。

## 責務（要約）

- 画面設計書・スクリーンショット・モックのディレクトリ構成を作成する
- claude.ai/design の design-system プロジェクトを選択または新規作成し、紐付けを記録する
- プロジェクト設定 `.agent/design-bridge.json` を生成する
- `.gitignore` に `.agent/.local/` が登録されていることを確認する
- スクリーンショット生成用の venv を構築する

導入だけを担当します。モック生成は `bridge-mock`、反映は `bridge-push`、取り込みは `bridge-pull`、状態確認は `bridge-status` の責務です。

## なぜ導入作業が必要なのか

design-bridge は「正本は常にローカル（`specs/` と `mocks/`）、claude.ai/design は表示・承認用の鏡」という方針で動きます。この方針を運用ルールではなく機構で担保するために、最初に次の 3 つを確定させる必要があります。

| 確定させるもの | 理由 |
|--------------|------|
| 正本の置き場（`specs/` と `mocks/`） | どのファイルが正本かが決まらないと、何を反映すべきかを機械的に判定できない |
| push 先の design-system プロジェクト ID | 反映先を毎回聞き直さずに済ませ、チーム全員が同じカード群を見るため |
| `.agent/design-bridge.json` の存在そのもの | PostToolUse / Stop フックは、このファイルの有無を「design-bridge 導入済み」の判定条件として使う |

`DesignSync` ではリモート変更を明示的に照合します。終了フックは未反映分の確認を促します。送信には別途承認が必要です。

## 使い方

### 前提

1. 対象が git リポジトリであること（`.git` をプロジェクトルート判定に使う）
2. 外部連携を選んだ場合のみ、連携先の design-system に必要な操作権限があること
3. スクリーンショットを生成する場合に Python 3.9 以上が利用可能であること

編集時・終了時のフックには Bash、`jq` とホストでの実行許可が必要です。フックが利用できない場合は変更を手動で確認してください。

権限が不足している場合は外部操作を中断します。Claude Code で `/design-login` が利用できる環境では本人が実行できます。Codex では接続先で本人が認証してください。

### トリガーフレーズ例

- 「このリポジトリに design-bridge を導入して」
- 「デザイン同期をセットアップして」
- 「画面設計書と Claude Design を連動させたい」
- 「このリポジトリで画面モックを管理したい」
- `/design-init`（確認を挟まず既定値で進める場合は `/design-init --non-interactive`）

### 入力 → 出力の流れ

1. プロジェクトルート・`jq` の有無・既存の `.agent/design-bridge.json` を確認する（既存があれば更新モード）
2. `DesignSync` の `list_projects` で書き込み可能な design-system プロジェクトを一覧し、対象を決める（候補が無ければ新規作成を確認）
3. `specs/screens` `specs/assets` `mocks` を作成する（既存ディレクトリは流用し、中身は書き換えない）
4. `.agent/design-bridge.json` を生成する
5. `.gitignore` に `.agent/.local/` があることを確認する（無ければ追記の可否を確認）
6. スクリーンショット生成用の venv を構築する
7. 作成物・紐付け先・次のアクションを報告する

## 動作例

入力:

```text
/design-init
```

出力（対象リポジトリ側）:

```text
<repo>/
├─ specs/screens/              # 画面設計書（Markdown・正本）
├─ specs/assets/               # スクリーンショット（bridge-push が自動生成）
├─ mocks/                      # モック HTML（正本）
└─ .agent/design-bridge.json  # claude.ai/design プロジェクトとの紐付け
```

報告には次が含まれます。

- 作成したディレクトリ・設定ファイル
- 紐付けた Claude Design プロジェクト名と ID
- フックが有効になる条件と手動での確認方法
- 次のアクション（`bridge-mock` でモック生成、`bridge-push` で反映）

## 生成される設定ファイル

`.agent/design-bridge.json` は **コミット対象** です（チームで共有する紐付け情報のため）。

```json
{
  "projectId": "<design-system プロジェクトの UUID>",
  "projectName": "<表示名>",
  "specsDir": "specs/screens",
  "assetsDir": "specs/assets",
  "mocksDir": "mocks",
  "watch": [
    { "dir": "specs", "ext": "md", "kind": "spec" },
    { "dir": "mocks", "ext": "html", "kind": "mock" }
  ],
  "viewport": { "width": 1280, "height": 800 }
}
```

各フィールドの意味・既定値・フックが読むフィールドは [`references/config-schema.md`](references/config-schema.md) を参照してください。

ブロックの強さ（連続通知の上限）はこのファイルには書けません。リポジトリ同梱の設定から応答終了のブロック挙動を変えられると、そのリポジトリを開いた人全員が影響を受けるためです。調整は利用者個人の `~/.agent/.local/plugins/design-bridge/user-config.json` で行います。

一方、未反映リスト（`pending.tsv`）・連続ブロック回数・push 用バンドルは `.agent/.local/plugins/design-bridge/` 配下に置かれる **コミット対象外** の状態ファイルです。これらが誤ってコミットされないよう、`.gitignore` の `.agent/.local/` 登録を必須チェック項目にしています。

## カスタマイズ・拡張

| 変更したいこと | 変更箇所 |
|--------------|---------|
| 設定ファイルの項目・既定値・判定ルール | [`references/config-schema.md`](references/config-schema.md) |
| ディレクトリ構成（`specsDir` / `assetsDir` / `mocksDir`） | 生成後の `.agent/design-bridge.json` を編集 |
| フックの監視対象 | `.agent/design-bridge.json` の `watch`（`kind` で誘導先が変わる） |
| 連続ブロックの上限 | `~/.agent/.local/plugins/design-bridge/user-config.json` の `blockLimit`（1〜10） |
| スクリーンショットのビューポート | `.agent/design-bridge.json` の `viewport` |
| スクリーンショット生成の依存パッケージ | [依存定義](../../references/scripts/setup/requirements.txt) |

## 注意事項

- 既存の `specs/` `mocks/` の中身は書き換えません（構成の作成のみ）
- `.agent/design-bridge.json` が既にある場合は更新モードとなり、差分を提示してから上書き可否を確認します
- `projectId` には design-system 型のプロジェクトのみを設定します。型は作成時に固定され、後から変更できません
- venv は [環境準備](../../references/scripts/setup/setup_venv.sh) の `--project-root` モード が `.agent/.local/plugins/design-bridge/.venv` へ永続構築します。Chromium の取得（展開後 約 690 MB）も同スクリプトが行うため、初回は時間がかかります（`--skip-browser` で後回しにできます）
- 利用するホストでフックの登録と信頼状態を確認してください
- 名前の似た `design-sync` というスキルが別のマーケットプレイスに存在する場合がありますが、本番サーバーからフロントリソースを取り込む別物であり、本スキルとは無関係です

## 関連スキル

| スキル | 関係 |
|-------|------|
| `bridge-mock` | 導入後、設計書から画面モック HTML を生成する |
| `bridge-push` | 導入後、スクショ再生成から claude.ai/design への反映までを行う |
| `bridge-pull` | 明示指示時のみ、claude.ai/design の内容をローカルへ取り込む |
| `bridge-status` | 未反映・ドリフトの状況を確認する |

## ファイル構成

```text
skills/bridge-init/
├── SKILL.md                      # スキル定義（両ホスト共通）
├── README.md                     # 本ファイル（人間向け）
├── references/
│   └── config-schema.md          # design-bridge.json のスキーマ
└── evals/
    ├── README.md
    └── case-*.md                 # 動作分岐の期待挙動
```
