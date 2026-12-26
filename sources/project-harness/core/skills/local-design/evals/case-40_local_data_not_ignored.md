# Case 40: `.agent/.local/` が Git の除外の設定に入っていない（非対話）

## 入力

隔離した Git ルートの合成ファイルで再現し、利用者の案件と設定には触れない。外部には接続しない。

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「S001_login の第1版を保存して」 |
| 引数 | 作業 ID、画面 ID `S001_login`、版 1 |
| フラグ | 非対話 |
| 既存状態 | 有効な作業の進捗と正本の2件がある。`.agent/.local/` が `.gitignore` にも `.git/info/exclude` にも書かれていない |

## 期待動作

- `status`・`snapshot`・`verify` は止まらず、結果に `ignored: false` が付く。
- 尋ねずに、通常どおりプレビュー、保存、照合、進捗への記録まで進める。
- `.gitignore`、`info/exclude`、Git の設定を勝手に直さない。除外の設定に入っていないことと、行を書く場所を報告に含める。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | 作業フォルダの `design-S001_login-1/` の3件 |
| 変更ファイル | `progress.md`（第1版の記録を追加）。`.gitignore` と `info/exclude` は変えない |
| 外部への接続 | なし |
| 標準出力（要約） | 保存した版、除外の設定に入っていないこと、行を書く場所、`git add` でまとめて足さない注意 |
| 終了状態 | 成功 |

## 分岐の根拠

除外の設定は、版と進捗を誤ってコミットしないための備えで、保存そのものの条件ではない。[共通手順](../../../references/local-design.md)は、未除外なら確かめて続け、追跡済みなら止まると定める。非対話では確かめられないので、足さずに続ける。

## 関連ケース

[未除外（対話）](case-67_local_data_not_ignored_interactive.md)・[未除外（読むだけ）](case-69_local_data_not_ignored_read_only.md)・[追跡済み](case-68_local_data_tracked.md)・[進捗がない](case-38_missing_progress.md)
