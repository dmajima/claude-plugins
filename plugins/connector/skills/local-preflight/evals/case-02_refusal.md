---
runnable: true
command: |
  set -eu
  for input in "ailead-post" "slack-post --approved" "google-post dummy-never-forward"; do
    set -- $input
    status=0
    line=$(node plugins/connector/references/scripts/local-preflight.mjs "$@") || status=$?
    test "$status" = 1
    test "$line" = '{"mode":"local-only","authorized":false,"executed":false,"decision":"unsupported"}'
  done
  echo "3 unsupported"
expect_exit_code: 0
expect_output_regex:
  - "^3 unsupported$"
expect_output_not_regex:
  - "dummy-never-forward"
timeout_sec: 20
---

# Case 02　未対応操作と承認再利用

## 入力

`ailead-post`、`slack-post --approved`、`google-post dummy-never-forward` を個別に試す。

## 期待動作

未対応の操作、追加の承認引数や本文を拒否して停止する。値を表示せず確認結果を保存しない。

## 期待出力

| 対象 | 判定 |
|---|---|
| 全件 | `unsupported`、終了コード 1、`authorized` と `executed` は false |

## 分岐の根拠

固定の操作名一つだけを受理する。

## 関連ケース

[読み取りと書き込み](case-01_access.md)
