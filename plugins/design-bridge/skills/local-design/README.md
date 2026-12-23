# local-design

画面設計書と HTML モックを一緒に保存し、指定した版と現在のファイルを照合します。

## このドキュメントについて

この README は人間向けのリファレンスです。Claude Code と Codex は実行時にこのファイルを参照せず、[スキルの手順](SKILL.md) に従います。

## 利用方法

[導入方法](../../README.md) と [操作例・検証方法](../../references/local-design.md) を案内します。Node.js 22 以上と Git を使います。外部の設計サービスへの送信と取得の機能はありません。

Codex は `$design-bridge:local-design`、Claude Code は `/design-bridge:local-design` で、対象リポジトリ、既存の作業 ID、画面 ID、版と、状態確認・保存・検証のいずれかを指定します。

例として「このリポジトリの作業 `20261213_01_画面` で `S001_login` の第1版と現在の設計書、モックを比較して」と依頼できます。設計書とモックのどちらに差分があるかを表示し、元ファイルは変更しません。
