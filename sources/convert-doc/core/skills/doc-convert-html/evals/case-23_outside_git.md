# Case 23: Git の外での変換

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「この仕様.md を HTML に変換して。結果は、資料のあるフォルダに置いて」 |
| モード | 対話 |
| 既存状態 | 資料のあるフォルダは Git の管理下に無い |

## 期待動作

1. 作業 ID と進捗が残らないので、ほかの担当への引き継ぎと、途中からの再開ができないことを、始める前に伝える
2. 採番も `progress.md` の作成もしない
3. `setup_venv.sh -WorkDir "<指定されたフォルダ>/workspace" --outside-git` で環境を作る
4. 指定されたフォルダの直下に出力する

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | `<指定されたフォルダ>/仕様.html` と `workspace/.venv/` |
| `progress.md` | 無い |
| 終了状態 | 成功 |

## 分岐の根拠

`references/workspace.md`「作業 ID を採れないとき」。

## 関連ケース

- [case-24_no_task_id_no_folder.md](case-24_no_task_id_no_folder.md): 作業先の指定が無い場合
- [case-25_no_task_id_in_repository.md](case-25_no_task_id_in_repository.md): リポジトリの中で採番できない場合
- [case-26_no_node.md](case-26_no_node.md): Node.js を使えない場合
