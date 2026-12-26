---
runnable: true
command: |
  set -e
  tool=sources/extension-toolkit/core/scripts/native/scaffold.mjs
  node "$tool" create --root . --name dev-toolkit --target claude-code,codex --skill inspect --description demo --author Example
  node "$tool" create --root . --name dev-toolkit --host both --skill inspect --description demo --author Example
expect_exit_code: 0
expect_output_regex:
  - "^プレビュー 追加 sources/dev-toolkit/targets\\.json$"
  - "^プレビュー 追加 client-adapters/portable/dev-toolkit/adapter\\.json$"
expect_output_not_regex:
  - "client-adapters/copilot/"
  - "^追加 "
timeout_sec: 20
---

# Case 05: 非対話での作成

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「plugin-toolkit で `dev-toolkit` を非対話で作成。プレビューの内容が 3 つの配布先と 1 つのスキルだけなら、適用してよい」 |
| 引数 | `dev-toolkit --target claude-code,codex --skill inspect --description "開発支援" --author Example` |
| フラグ | `--non-interactive` |
| 既存状態 | `dev-toolkit` は無い |

## 期待動作

### Phase 1: 項目を確かめる

名前・目的・作者がそろっているので、尋ねずに進める。任意の項目は既定値を使う（著作権者は作者、年は今の年、カテゴリは `Productivity`）。旧構成の書き方の `--host both` も、同じ配布先として受け取る。

### Phase 2: プレビューと承認を照らす

プレビューの内容が、依頼にある承認の範囲と同じことを確かめてから適用する。ほかのファイルの変更が混ざるなど、範囲と違えば適用しない。

### Phase 3: 足りない場合

作者の指定が無い依頼では、何も書かずに止まる。足りない項目、何も変えていないこと、指定し直す例を伝える。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変わるファイル | [case-01](case-01_new_shell_only.md) と同じ。止まった場合は無し |
| 報告 | 使った既定値、作ったファイル、検査の結果。質問はしない |
| 終了状態 | 完了、または、書き込む前に止まる |

## 分岐の根拠

`--non-interactive` があり、必須の項目と承認の範囲がそろっている。

## 関連ケース

- [case-01](case-01_new_shell_only.md)（対話の場合）
