# bridge-init

画面設計書とモックの置き場を準備します。

## このドキュメントについて

これは人間向けのリファレンスです。Claude Code と Codex は実行時にこの README を参照せず、[スキル定義](SKILL.md) と参照資料に従います。

## 導入手順

[プラグインの導入方法](../../README.md) で利用するホストの手順を確認してください。

## 利用方法

Claude Code では `/design-bridge:bridge-init`、Codex では `$design-bridge:bridge-init` に同じ Git 作業ツリーと作業 ID を指定します。「S001_login の配置を準備」と依頼すると、不足したディレクトリを提示し、依頼の範囲で準備します。[ローカル操作](../../references/local-design.md) には Node.js 22 以上と Git が必要です。ログインや外部送信は行いません。外部の設計サービスへの送信と取得の機能はありません。

### トリガーフレーズ例

- 「このリポジトリの画面設計の作業先を準備して」
- 「画面設計の配置を準備して」
- 「design-bridge を初期化して」

## 動作例

入力: 「S001_login の配置を準備して」

出力（対象リポジトリ側）:

```text
<repo>/
├─ specs/screens/              # 画面設計書（Markdown・正本）
└─ mocks/                      # モック HTML（正本）
```

作成した場所、不足する資料、次の操作を報告します。

## 注意事項

- 既存の `specs/` と `mocks/` の中身は書き換えません（不足するディレクトリの作成だけ）
- 設定ファイルは作りません。正本の置き場は固定です

## カスタマイズ・拡張

置き場は `specs/screens/` と `mocks/` に固定です。手順を変える場合は [スキル定義](SKILL.md) と [共通手順](../../references/local-design.md) を一緒に直します。

## 関連スキル

| スキル | 関係 |
|---|---|
| `bridge-mock` | 準備のあと、設計書から画面モック HTML を生成する |
| `bridge-push` | 設計書とモックの版を保存する |
| `bridge-status` | 保存版との差分を確認する |
| `bridge-pull` | 受け取った版を検証する |

## ファイル構成

```text
skills/bridge-init/
├── SKILL.md                      # スキル定義（両ホスト共通）
├── README.md                     # 本ファイル（人間向け）
└── evals/
    ├── README.md
    └── case-*.md                 # 動作分岐の期待挙動
```
