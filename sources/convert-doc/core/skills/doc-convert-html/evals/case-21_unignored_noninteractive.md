# Case 21: 未除外で、質問できない

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 別スキルから、入力・出力・標準 CSS・全 JS を指定した呼び出し |
| モード | 非対話 |
| 既存状態 | [case-20](case-20_unignored_workspace.md) と同じ |

## 期待動作

1. 除外の設定については尋ねず、`.gitignore` にも足さない
2. 変換を最後まで行う
3. `.agent/.local/` が除外の設定に入っていないことを、結果と一緒に伝える

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | 指定された出力先の HTML |
| `.gitignore` | 変わらない |
| 終了状態 | 成功 |

## 分岐の根拠

`references/workspace.md`「対象と境界」3 の、非対話の扱い。

## 関連ケース

- [case-20_unignored_workspace.md](case-20_unignored_workspace.md): 対話の場合
