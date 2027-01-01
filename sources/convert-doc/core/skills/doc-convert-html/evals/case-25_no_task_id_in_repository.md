# Case 25: 作業 ID を採れないリポジトリでの変換

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「仕様.md を HTML に変換して」 |
| モード | 対話 |
| 既存状態 | 次のどちらか。(a) `git init` しただけで、コミットが無い。(b) ブランチの上にいない（detached HEAD） |
| 利用者の答え | 作業先は、Git の管理下にない、既存のフォルダ |

## 期待動作

1. 採番が、(a) では `NO_COMMIT`、(b) では `DETACHED_HEAD` を返す。止まらずに続ける
2. 作業 ID と進捗が残らないので、ほかの担当への引き継ぎと、途中からの再開ができないことを伝える。残すには、(a) は最初のコミット、(b) はブランチが要ることも添える。頼まれずに、コミットやブランチを作らない
3. Git の管理下にないフォルダを、作業先として尋ねる。リポジトリの中のフォルダは使わない
4. 答えのフォルダの `workspace/` に、`--outside-git` を付けて環境を作る
5. リポジトリの中の `仕様.md` を、そのまま読んで変換する。対象プロジェクトに追加したデザインがあれば、選択肢に出す
6. 選んだ CSS と JS、確かめた結果を、会話で伝える

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | `<指定されたフォルダ>/仕様.html` と `workspace/.venv/` |
| リポジトリ | 変わらない |
| `progress.md` | 無い |
| 終了状態 | 成功 |

## 分岐の根拠

`references/workspace.md`「作業 ID を採れないとき」と、`references/design-locations.md` の 3 節。

## 関連ケース

- [case-23_outside_git.md](case-23_outside_git.md): Git の外の場合
- [case-24_no_task_id_no_folder.md](case-24_no_task_id_no_folder.md): 作業先を尋ねられない場合
- [case-27_resume_without_record.md](case-27_resume_without_record.md): 新しい依頼でなく、続きを頼まれた場合
