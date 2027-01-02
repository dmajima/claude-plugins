# Case 67: `.agent/.local/` が Git の除外の設定に入っていない（対話）

## 入力

隔離した Git ルートの合成ファイルで再現し、利用者の案件と設定には触れない。外部には接続しない。

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「S001_login の状態を確認して、変わっていなければ第2版を保存して」 |
| 引数 | 作業 ID、画面 ID `S001_login` |
| フラグ | なし（対話） |
| 既存状態 | 有効な作業の進捗と第1版の保存版がある。`.gitignore` に `/.agent/.local/` の行がなく、`.agent/.local/` に追跡されたファイルはない。進捗に「未除外の扱い」の記録はない |
| 利用者の答え | `.gitignore` には足さない |

## 期待動作

- 状態の確認だけなら尋ねない（[case-69](case-69_local_data_not_ignored_read_only.md)）が、この依頼は保存を含む。`status` の結果の `ignored: false` を見て、書く前に、`.gitignore` に `/.agent/.local/` の 1 行を足すかを 1 回だけ尋ねる。
- 断られても、状態の確認、プレビュー、保存、照合を続ける。
- 進捗を更新するときに `--gitignore skip` を渡し、答えを残す。同じ作業では、もう尋ねない。
- 足すと答えた場合は、`--gitignore add` を渡すか、ルートの `.gitignore` に 1 行だけを足す。`info/exclude` と Git の設定には触れない。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | 作業フォルダの `design-S001_login-2/` の3件 |
| 変更ファイル | `progress.md`。`.gitignore` は、足すと答えた場合だけ |
| 外部への接続 | なし |
| 標準出力（要約） | 状態、保存した版、`git add` でまとめて足さない注意 |
| 終了状態 | 成功 |

## 分岐の根拠

[共通手順](../../../references/local-design.md)の止まる条件に、未除外は入らない。足すかどうかは利用者が決める。

## 関連ケース

[未除外（非対話）](case-40_local_data_not_ignored.md)・[未除外（読むだけ）](case-69_local_data_not_ignored_read_only.md)・[追跡済み](case-68_local_data_tracked.md)
