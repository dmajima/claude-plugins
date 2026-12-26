# Case 08: 非対話で、掲載の解除と本体の削除を行う

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`legacy-plugin` を完全に削除（自動）」 |
| 引数 | `--non-interactive --remove-plugin legacy-plugin --target claude-code --also-delete-files --confirm-destructive` |
| 既存状態 | 旧構成。Claude Code のカタログだけに載っている。公開の前。依存するプラグインは無い。全てコミット済み。削除の承認が依頼に書かれている |

## 期待動作

### Phase 1: 条件を全て確かめる

- 2 つの指定がそろい、対象・範囲・掲載・依存・コミットの条件を満たすことを、何も変える前に確かめる
- 1 つでも満たさなければ、掲載も外さずに終了コード 1 で止まる

### Phase 2: 順に行う

- `unregister` を適用し、掲載と README の行が外れたことを確かめる
- その後で `plugins/legacy-plugin/` だけを消す

### Phase 3: 報告する

- 消した範囲、戻し方（消す前のコミット）、`check.mjs` の結果（確認の無い削除として不合格になる）を伝える
- 公開の手順へは進めない

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変更ファイル | カタログ、`README.md`、`plugins/legacy-plugin/` |
| 質問 | 0 回 |
| 終了状態 | 削除は成功。公開は人の確認待ち |

## 分岐の根拠

`--non-interactive` に、本体の削除の 2 つの指定がそろっている。

## 関連ケース

- [case-03](case-03_remove_plugin.md)（対話の場合）
- [case-09](case-09_non_interactive_destructive_blocked.md)（指定が片方だけの場合）
