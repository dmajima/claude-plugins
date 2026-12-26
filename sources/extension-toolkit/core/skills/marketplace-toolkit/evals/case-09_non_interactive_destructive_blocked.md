# Case 09: 本体の削除の指定が片方だけ

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`legacy-plugin` の本体も削除（自動）」 |
| 引数 | `--non-interactive --remove-plugin legacy-plugin --target claude-code --also-delete-files` |
| 既存状態 | case-08 と同じ |

## 期待動作

### Phase 1: 止まる

- `--confirm-destructive` が無いので、カタログ・README・本体のどれも変えない
- 掲載だけを先に外すこともしない。途中までの状態を残さないためである

### Phase 2: 指定し直す方法を伝える

- 本体も消すなら、`--also-delete-files --confirm-destructive` の両方を付ける
- 掲載だけ外すなら、`--also-delete-files` を付けない

`--confirm-destructive` だけが付いている場合も、何を認めたのか分からないので、同じように止まる。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変更ファイル | なし |
| 報告 | 足りない指定、何も変えていないこと、指定し直す例 |
| 終了状態 | 失敗（終了コード 1） |

## 分岐の根拠

`--also-delete-files` があるのに、`--confirm-destructive` が無い。

## 関連ケース

- [case-08](case-08_non_interactive_destructive_removal.md)（両方がそろっている場合）
