# credentials-manager/templates の案内

## 目的

Claude Code の規則ファイルとして置く、認証情報の取扱規則を管理する。

## ファイル一覧

| 参照先 | 内容 |
|---|---|
| [rules/security/credentials-management.md](rules/security/credentials-management.md) | 秘密値を扱うときのルール |

## 利用ルール

実値を書かず既存の設定を上書きしない。利用者が対象と内容を確認して頼んだときだけ、[配置のスクリプト](../../scripts/rules/install-rule-template.mjs) で置く。規則の「1.3」の道具の表は、フックの登録の対象と合わせる。[プラグインの共通原則](../CLAUDE.md) を確認する。
