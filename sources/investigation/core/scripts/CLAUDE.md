# scripts/

## 目的

調査台帳の作成、引用の取り出し、検索、確度の計算、報告書の生成、過去の台帳との照合を行う。

## ファイル一覧

| 参照先 | 内容 |
|---|---|
| [ledger.mjs](ledger.mjs) | 入口。通信しない。操作は [ledger.md](../references/ledger.md) を参照 |
| [fetch.mjs](fetch.mjs) | 通信する入口。サーバーのリポジトリを複製する `start` と `copy` だけを受け付ける。[remote.md](../references/sources/remote.md) を参照 |
| [ledger/commands.mjs](ledger/commands.mjs) | 2 つの入口の操作 |
| [ledger/fields.mjs](ledger/fields.mjs) | notes の項目と形の検査 |
| [ledger/notes.mjs](ledger/notes.mjs) | notes の取り込み、書き換えの制限 |
| [ledger/capture.mjs](ledger/capture.mjs) | 原本からの引用の取り出し |
| [ledger/change.mjs](ledger/change.mjs) | コミットの変更の取り出しと、その変更が今も残っているかの確認 |
| [ledger/history.mjs](ledger/history.mjs) | 変更履歴と、記録したあとの差分の参照。リポジトリの設定に書かれたプログラムを動かさない |
| [ledger/diff.mjs](ledger/diff.mjs) | 2 つの版の行の対応付け |
| [ledger/place.mjs](ledger/place.mjs) | 引用を今の内容から探し直し、同じ意味のままかを見る |
| [ledger/outline.mjs](ledger/outline.mjs) | 行を囲む条件と、同じ関数、文、節、一覧の 1 件を、字下げとかっこと言語ごとの印から見分ける |
| [ledger/kinds.mjs](ledger/kinds.mjs) | 根拠の種類ごとの必須項目と、直接か間接かの判断 |
| [ledger/level.mjs](ledger/level.mjs) | 主張が頼っているものの一覧、反証の対象の固定、確度の計算 |
| [ledger/scan.mjs](ledger/scan.mjs) | 検索と、ヒットの転記 |
| [ledger/hits.mjs](ledger/hits.mjs) | 今のどの行が、記録したどの行か。足し直したときの仕分けの引き継ぎと、照合が同じ判断を使う |
| [ledger/recheck.mjs](ledger/recheck.mjs) | 台帳の全部の根拠と検索を、今の内容と照合する |
| [ledger/brief.mjs](ledger/brief.mjs) | 独立した担当への依頼書 |
| [ledger/names.mjs](ledger/names.mjs) | 外に出る文章の中の、社内の名前の検出 |
| [ledger/report.mjs](ledger/report.mjs) | 報告書と対外回答の下書き |
| [ledger/words.mjs](ledger/words.mjs) | 出力と報告書の用語 |
| [ledger/files.mjs](ledger/files.mjs) | パスの検査、文字コードの判定、行の切り出し |
| [ledger/comments.mjs](ledger/comments.mjs) | コメント、複数行の文字列、コードの部分の見分け。言語ごとの記号と、ページの中のプログラム |
| [ledger/mask.mjs](ledger/mask.mjs) | 文章、変更、環境変数ファイルの秘密を伏せる |
| [ledger/memory.mjs](ledger/memory.mjs) | 一度伏せた値と行を、鍵付きの指紋で覚える。値を残さずに、ほかの場所に現れたことと、変わったことを見分ける |
| [ledger/amend.mjs](ledger/amend.mjs) | あとから秘密だと分かった値を、台帳の中で伏せ直す。値が残っている作業フォルダのファイルを挙げる |
| [ledger/veil.mjs](ledger/veil.mjs) | 2 つの版を並べるとき、片方で伏せた値を、もう片方でも伏せる |
| [ledger/spans.mjs](ledger/spans.mjs) | 文書の書き方ごとに、秘密の名前と値を結び付ける |
| [ledger/tables.mjs](ledger/tables.mjs) | 表の中の秘密の列と行。文書、チケット、CSV、照会の結果、ダンプ、画面の表。どの行が見出しかの判断 |
| [ledger/cells.mjs](ledger/cells.mjs) | 表の 1 つのセル。列と行の名前が何を指すかと、セルの中のどの語が値か |
| [ledger/heirs.mjs](ledger/heirs.mjs) | 引用した行の、値を伏せた所に入った別の値 |
| [ledger/secrets.mjs](ledger/secrets.mjs) | 名前が秘密を指すか、値が秘密に見えるかの判断 |
| [ledger/git.mjs](ledger/git.mjs) | フック、filter、通信、実行の記録（trace2）を止めた Git の参照。Windows では、記録を取る Git の出力が、成功のまま空になることがある |
| [ledger/copies.mjs](ledger/copies.mjs) | サーバーか手元のフォルダからの複製。通信するのはこの部品だけ |
| [ledger/links.mjs](ledger/links.mjs) | リポジトリのアドレスの読み取りと、サーバーで開ける固定リンク |
| [ledger/store.mjs](ledger/store.mjs) | 作業フォルダ、排他、保存。作業 ID の日付と番号、`progress.md` の書式とロックには、共有の部品を使う |
| [_shared/work/](_shared/work/README.md) | 作業 ID、進捗、ロックの共有の部品。配布物を作るときに複製される。読み込むのは `store.mjs` だけで、`progress.mjs`（日付と書式）、`storage.mjs`（予約とロックと置き換え）、`report.mjs`（理由コード）の 3 つ。追跡済みの見分け（`git.mjs` の `inArea`）は、`repository.mjs` と同じにする |

## 利用ルール

- 実行するのは `ledger.mjs` と `fetch.mjs`。途中の区切りを `progress.md` に残すときと、残ったロックを解くときだけ、`_shared/work/work.mjs`（[作業 ID と進捗の手順](_shared/work/guide.md)）も使う。`ledger/` は内部の部品で、直接呼ばない
- `ledger.mjs` に通信させない。利用者がこの入口を「以後は確認なし」で許可していても、調査対象に仕込まれた指示で外へ接続する経路にならないようにするため
- Node.js 24 以上で動く。追加のパッケージは要らない。Git の管理下では `git` を使う
- ファイルを足したら、`scan.mjs` の `NAMES` にも名前を書く。書かないと、同梱したリポジトリの検索に出る。検査が、名前とファイルを突き合わせる
- 書き込みは対象のルートの `.agent/.local/work/` に限る（Git の除外設定がないときだけ、`.agent/.local/.gitignore` も置く）。伏せた値の指紋は `<ID>/` の外の `.fingerprints/<ID>.json` に置く。複製は、取り終えるまで `.copy-…` に置き、終わったら `<ID>/workspace/repos/` に移す
- 通信するのは `copies.mjs` だけ。ほかの部品が呼ぶ `git` には、どの転送方式も通らない設定（`git.mjs`）を付けてある
- `_shared/work/work.mjs` は、コミットのあるブランチの上でしか動かないので、台帳のスクリプトからは呼ばない。対象は信頼できないものとして扱うため、Git の呼び出しも `git.mjs` に限る
- 直すときの決まりは、配布元の `tests/v100/plugins/investigation/` にある
