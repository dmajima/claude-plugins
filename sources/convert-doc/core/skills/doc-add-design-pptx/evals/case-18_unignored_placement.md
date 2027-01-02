# Case 18: 未除外のプロジェクトへの配置

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「検証の済んだ library-blue を、このプロジェクトで使えるように置いて」 |
| モード | 対話 |
| 既存状態 | `.gitignore` に `/.agent/.local/` の行が無く、追跡済みのファイルも無い |
| 利用者の答え | `.gitignore` には足さない |

## 期待動作

1. `.gitignore` に `/.agent/.local/` を足すかを、配置の前に確かめる。作業の始めに答えを得ていれば、尋ね直さない
2. 断られても、承認された配置先に置く
3. 追跡済みのファイルかリンクがある場合だけ、置かずに止まる

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | `<repo_root>/.agent/.local/plugins/convert-doc/designs/pptx-themes/library-blue.json` |
| `.gitignore` | 変わらない |
| 終了状態 | 成功 |

## 分岐の根拠

`references/design-locations.md` 節 3。除外の設定に入っていないだけでは止まらない。

## 関連ケース

- [case-05_user_env_placement.md](case-05_user_env_placement.md): 除外の設定に入っている場合
