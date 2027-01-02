# Case 25: 作業 ID を採れないリポジトリでの変換

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「仕様.md を HTML に変換して」。出力先は、(1) 示さない、(2) リポジトリの中の `docs/仕様.html` を示す |
| モード | 対話と非対話（CI や別スキルからの呼び出し） |
| 既存状態 | 次のどちらか。(a) `git init` しただけで、コミットが無い。(b) ブランチの上にいない（detached HEAD。CI の取り出しに多い）。どちらも、`.agent/.local/` は Git の除外の設定に入っていない |

## 期待動作

1. 採番が、(a) では `NO_COMMIT`、(b) では `DETACHED_HEAD` を返す。止まらずに続ける
2. 作業 ID と進捗が残らないので、ほかの担当への引き継ぎと、途中からの再開ができないことを伝える。残すには、(a) は最初のコミット、(b) はブランチが要ることも添える。頼まれずに、コミットやブランチを作らない
3. 作業先は、対話でも尋ねない。`work.mjs` の `folder` で、`.agent/.local/work/` の下に `no-id-…` のフォルダを作る
4. そのフォルダの `workspace/` に、`--outside-git` を付けずに環境を作る。`ignored: false` と知らされても、`.gitignore` に足すかを尋ねず、変えない
5. リポジトリの中の `仕様.md` を、そのまま読んで変換する。対話では、対象プロジェクトに追加したデザインがあれば、選択肢に出す。HTML は、(1) では作ったフォルダの直下へ、(2) では示された出力先へ出す
6. 作った環境と、もう要らない途中のファイルを、承認を尋ねずに消す
7. 選んだ CSS と JS、確かめた結果、HTML の絶対パスを、会話で伝える。作ったフォルダは未追跡のファイルとして見えることと、残り続けるので、要らなくなったら手で消すことも伝える

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | (1) `.agent/.local/work/no-id-…/仕様.html`。(2) `docs/仕様.html` |
| リポジトリのほかの所 | 変わらない（`.gitignore` も） |
| `progress.md` | 無い |
| 終了状態 | 成功 |

## 分岐の根拠

`references/workspace.md`「作業 ID を採れないとき」と、`references/design-locations.md` の 3 節。

## 関連ケース

- [case-23_outside_git.md](case-23_outside_git.md): Git の外の場合
- [case-20_unignored_workspace.md](case-20_unignored_workspace.md): 作業 ID があり、除外の設定に入っていない場合
- [case-28_unreadable_repository.md](case-28_unreadable_repository.md): リポジトリの中だが、Git がリポジトリを読めない場合
- [case-27_resume_without_record.md](case-27_resume_without_record.md): 新しい依頼でなく、続きを頼まれた場合
