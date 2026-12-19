---
runnable: true
command: |
  node plugins/extension-toolkit/references/scripts/native/scaffold.mjs add-skill --root . --name skill-router --skill router-rebuild --description demo
expect_exit_code: 1
expect_output_regex:
  - "Command and skill collide: router-rebuild"
expect_output_not_regex:
  - "^write "
  - "^preview "
timeout_sec: 20
---

# case-05 コマンドと同名のスキル追加を拒否

## 入力

このマーケットプレイスで `skill-router` に `router-rebuild` スキルを追加するプレビューを依頼する。

## 期待動作

明示されたコマンドの配置を確認し、スキル作成予定の前に同名を拒否する。

## 期待出力

終了コード1、衝突した名前。ファイル作成・書込みなし。

## 分岐の根拠

[共通生成手順](../../../references/native.md) に従い、同じプラグイン内の公開名を照合する。

## 関連ケース

[case-01 雛形と再実行](case-01_generation.md)
