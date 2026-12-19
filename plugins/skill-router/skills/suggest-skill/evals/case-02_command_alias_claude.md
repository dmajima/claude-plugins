---
runnable: true
command: |
  printf %s router-rebuild | node plugins/skill-router/references/scripts/suggest.mjs --root . --host claude
expect_exit_code: 0
expect_output_regex:
  - "\"host\":\"claude\""
  - "\"id\":\"skill-router:skill-router\"[^}]*\"byAlias\":1"
expect_output_not_regex:
  - "router-rebuild"
timeout_sec: 20
---

# case-02 操作名による手動検索（claude）

## 入力

対象ホスト `claude` とこのマーケットプレイスを明示し、`router-rebuild` を検索する。

## 期待動作

カタログで公開されたスキルに限定し、操作名対応表と照合する。

## 期待出力

`skill-router:skill-router` の一致数 `byAlias` は1。入力本文を出力しない。

## 分岐の根拠

[検索手順](../../../references/suggestion.md) に従い、操作名の完全一致を優先する。

## 関連ケース

[case-01 対象を限定した手動推薦](case-01_local.md)
