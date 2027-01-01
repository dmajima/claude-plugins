#!/usr/bin/env bash
# 環境変数で渡された認証値を、本人が決めたホストにだけ使うための確かめ。読み込んで使う。
# 本人は、値と同じ端末で、値の変数の名前に _HOST を付けた変数に、その値を使うホストを 1 つ設定する。
# 仕様は references/credentials-precheck.md の 4.2。

# check_value_host <値の変数の名前> <対象のホスト>
# 同じなら 0。違うか、設定が無ければ、理由を標準エラー出力に書いて 1。区別しないのは、大文字と小文字だけ。
check_value_host() {
  local LC_ALL=C variable="$1_HOST" target=$2
  local given=${!variable:-}
  if [[ -z "$given" ]]; then
    printf 'エラー: %s が設定されていないので、%s へ送りません。値を使うホストを、本人が、値と同じ端末で設定してください\n' "$variable" "$target" >&2
    return 1
  fi
  [[ "${given,,}" == "${target,,}" ]] && return 0
  printf 'エラー: 対象のホスト %s は、%s に設定されたホストと違うので、送りません\n' "$target" "$variable" >&2
  return 1
}
