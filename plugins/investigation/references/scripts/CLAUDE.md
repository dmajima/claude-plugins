# scripts/

## 目的

調査台帳の作成、引用の取り出し、検索、確度の計算、報告書の生成、過去の台帳との照合を行う。

## ファイル一覧

| 参照先 | 内容 |
|---|---|
| [ledger.mjs](ledger.mjs) | 入口。通信しない。操作は [ledger.md](../ledger.md) を参照 |
| [fetch.mjs](fetch.mjs) | 通信する入口。サーバーのリポジトリを複製する `start` と `copy` だけを受け付ける。[remote.md](../sources/remote.md) を参照 |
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
| [ledger/scan.mjs](ledger/scan.mjs) | 検索、ヒットの転記、仕分け |
| [ledger/recheck.mjs](ledger/recheck.mjs) | 台帳の全部の根拠と検索を、今の内容と照合する |
| [ledger/brief.mjs](ledger/brief.mjs) | 独立した担当への依頼書 |
| [ledger/names.mjs](ledger/names.mjs) | 外に出る文章の中の、社内の名前の検出 |
| [ledger/report.mjs](ledger/report.mjs) | 報告書と対外回答の下書き |
| [ledger/words.mjs](ledger/words.mjs) | 出力と報告書の用語 |
| [ledger/files.mjs](ledger/files.mjs) | パスの検査、文字コードの判定、行の切り出し |
| [ledger/comments.mjs](ledger/comments.mjs) | コメント、複数行の文字列、コードの部分の見分け。言語ごとの記号と、ページの中のプログラム |
| [ledger/mask.mjs](ledger/mask.mjs) | 文章、変更、環境変数ファイルの秘密を伏せる |
| [ledger/spans.mjs](ledger/spans.mjs) | 文書の書き方ごとに、秘密の名前と値を結び付ける |
| [ledger/secrets.mjs](ledger/secrets.mjs) | 名前が秘密を指すか、値が秘密に見えるかの判断 |
| [ledger/git.mjs](ledger/git.mjs) | フック、filter、通信を止めた Git の参照 |
| [ledger/copies.mjs](ledger/copies.mjs) | サーバーか手元のフォルダからの複製。通信するのはこの部品だけ |
| [ledger/links.mjs](ledger/links.mjs) | リポジトリのアドレスの読み取りと、サーバーで開ける固定リンク |
| [ledger/store.mjs](ledger/store.mjs) | 作業フォルダ、排他、保存 |

## 利用ルール

- 実行するのは `ledger.mjs` と `fetch.mjs` だけ。ほかは内部の部品で、直接呼ばない
- `ledger.mjs` に通信させない。利用者がこの入口を「以後は確認なし」で許可していても、調査対象に仕込まれた指示で外へ接続する経路にならないようにするため
- Node.js 22 以上で動く。追加のパッケージは要らない。Git の管理下では `git` を使う
- 書き込みは対象のルートの `.agent/.local/work/` に限る。複製は、取り終えるまで `.copy-…` に置き、終わったら `<ID>/workspace/repos/` に移す
- 通信は `copies.mjs` にだけ書く。ほかの部品が `git` を呼ぶときは、どの転送方式も通らない設定（`git.mjs`）を使う
- サーバーの種類を足すときは `links.mjs` の `SERVERS` に、アドレスの形を実物で確かめてから足す。知らない種類にはリンクを作らない
- 確度の規則を変えるときは、[confidence.md](../confidence.md) を先に直し、`store.mjs` の `RULES` を上げる。過去の台帳を開くと、規則が違うことが表示される
- 引用のまわりの決め方（`outline.mjs`、`comments.mjs`）を変えるときは、`outline.mjs` の `READING` を上げる。伏せ方（`mask.mjs`、`spans.mjs`、`secrets.mjs`）で伏せる範囲を変えるときも同じ。上げないと、コミットされていない内容の引用と検索が、変わっていないのに「まわりが変わった」と出る。上げると、前の版の記録は「照合できない」になり、ファイルが変わっていれば有力までになる
- コメントの読み方（`comments.mjs`）を変えたら、公開された大きなリポジトリで、言語の解析器の答えと比べる。コードをコメントと読むと、その行の変化が「コメントの変化」になってしまう。例: JavaScript は acorn、Python は `tokenize` と `ast`、C# と PowerShell は PowerShell 7 に付いている解析器、シェルは、コメントを消した写しと `bash --pretty-print` の出力を比べる
- まとまりの見分け（`outline.mjs`）を変えたら、公開されたコードで、言語の構文木から「同じ関数」と「別の関数」を決め、1 語ずつ変えて、見落としと誤反応を変更の前後で数える。1 つの書き方を直すと、ほかの書き方が崩れることがある
- 見分けの規則は必ず何かを見落とす。どの規則に載らない変化も、`place.mjs` の `kindOfChange` が全文の比較で知らせる（引用、コミット、検索のどれも）。この知らせを条件付きにしない。知らせの文を足したら、[再検証のスキル](../../skills/recheck-findings/SKILL.md) の表に扱いを足す
- 伏せる書き方を足すときは `spans.mjs`、名前と値の見分けは `secrets.mjs`。公開された大きなリポジトリで新旧を比べ、ふつうの行を伏せていないかを確かめる
- 台帳の形を変えるときは `FORMAT` を上げ、`store.mjs` の `upgrades` に旧版からの変換を足す。過去の調査を読めなくしない
- 根拠の種類を足すときは `kinds.mjs` に定義し、取り込みを `capture.mjs`、照合を `recheck.mjs`、表示を `brief.mjs` と `report.mjs`、説明を [ledger.md](../ledger.md) の 3 章と [confidence.md](../confidence.md) の 2 章に足す
- 問いの型と主張の役割は `fields.mjs` の `CHOICES` に並ぶ。型を足すときは、`level.mjs` の `ANSWER_ROLES`、[types/](../types/CLAUDE.md) の手順、受付のスキルの表に足す。役割を足すときは `level.mjs`、`words.mjs`、[confidence.md](../confidence.md) の 3 章に足す
- どの一覧も、説明が抜けていると `tests/investigation/package.test.mjs` が失敗する

[プラグインの共通原則](../CLAUDE.md) も確認する。
