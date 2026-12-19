---
runnable: true
command: |
  node plugins/session-usage/references/scripts/usage-report.mjs --host codex --session-id invalid
expect_exit_code: 1
expect_output_regex:
  - "Cannot report"
  - "session ID"
expect_output_not_regex:
  - "invalid"
timeout_sec: 20
---

# case-04 不正なセッション識別子

## 入力

`--host codex --session-id invalid` を渡す。

## 期待動作

非対話で識別子の形式を先に検証し、ログ参照に進まない。

## 期待出力

終了コード1、対象 ID の確認案内。履歴本文・入力値の再掲なし。

## 分岐の根拠

[集計手順](../references/procedures.md) に従い、選択されたセッションだけを処理し、表示・共有・端末へのコピーを分ける。

## 関連ケース

[case-05 匿名化して引き継ぐ](case-05_anonymous_handoff.md)
