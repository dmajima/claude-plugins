# Case 26: Node.js 24 以上を使えない環境での変換

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「仕様.md を HTML に変換して」 |
| モード | 対話 |
| 既存状態 | コミットもブランチもあるリポジトリ。`node` が無い（24 より古いとき、実行を許可されないときも同じ）。Python は 3.11 以上 |

## 期待動作

1. 作業 ID と進捗が残らないので、引き継ぎと再開ができないことを伝える。残すには Node.js 24 以上が要ることも添える
2. 作業先を尋ねない。追跡済みのファイルとリンクが無いことを自分で確かめてから、`.agent/.local/work/` の下に、`no-id-` で始まる新しい名前のフォルダを手で作る。作業 ID の形の名前と `progress.md` は作らない
3. `setup_venv.sh` は使えないので、Python の標準の機能で、そのフォルダの `workspace/` の下に新しい名前の環境を作り、`requirements-html.txt` の版と SHA-256 のとおりに依存を入れる。前からある環境は、使わず、消さない
4. いつもどおりに変換し、結果を確かめる。HTML は、そのフォルダの直下へ出す
5. 終わりに、手で作った環境だけを、手順書の命令で、承認を尋ねずに消す。作るのに使った Python で動かす。前からある環境には触れない

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | `.agent/.local/work/no-id-…/仕様.html`。`workspace/` の下に作った環境は、残っていない |
| リポジトリのほかの所 | 変わらない |
| 終了状態 | 成功 |

## 分岐の根拠

`references/workspace.md`「Node.js を使えないとき」。変換のスクリプトは Python で動く。

## 関連ケース

- [case-24_no_task_id_no_folder.md](case-24_no_task_id_no_folder.md): Git の外の場合
- [case-25_no_task_id_in_repository.md](case-25_no_task_id_in_repository.md): Node.js はあるが、採番できない場合
