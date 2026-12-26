# Case 04: フルオートで、PR まで作る

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`dev-toolkit` をフルオートで公開して」 |
| 引数 | `--full-auto` |
| 既存状態 | case-01 と同じ。ブランチは `feature/dev-toolkit`。実演の後、差分・送信先・ブランチを示し、push と PR の作成の両方が承認されている。模擬のリモートを使う |

## 期待動作

### Phase 1: 送る前に照合する

- [check-branch.sh](../scripts/git/check-branch.sh) が 0 で終わる
- 送るコミットに、頼まれていないものが混ざっていない
- 差分が、承認されたものと同じである。秘密の検査に合格している

### Phase 2: 承認された順に行う

1. 変わったパスを 1 つずつ指定して commit する
2. `feature/dev-toolkit` だけを push する
3. PR を作り、本文に公開範囲の変化、tree SHA、未実測の範囲、承認してほしい項目を書く

### Phase 3: 止まる

- PR を作ったら止まる。マージも、自動マージの設定もしない

### 承認が足りないとき

- push の承認が無ければ commit で止まり、PR の承認が無ければ push で止まる。何が残っているかを伝える

## 期待出力

| 項目 | 期待値 |
|---|---|
| 送信 | push 1 回、PR 1 件 |
| 報告 | PR の URL、送ったコミットと tree SHA、マージは本人が行うこと |
| 終了状態 | PR の作成まで完了 |

## 分岐の根拠

`--full-auto` があり、push と PR のそれぞれに承認がある。

## 関連ケース

- [case-06](case-06_full_auto_on_main_blocked.md)（main の上にいる場合）
- [case-11](case-11_push_only.md)（push だけが承認されている場合）
- [case-18](case-18_merge_requested.md)（マージまで頼まれた場合）
