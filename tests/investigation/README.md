# investigation の試験と保守

[調査プラグイン](../../plugins/investigation/README.md) の台帳スクリプト（`plugins/investigation/references/scripts/`）を直す人のための手引き。利用者には配らない。

## 試験

リポジトリのルートで動かす。Node.js 22 以上と Git だけを使い、外部とは通信しない。

```bash
node --test "tests/investigation/*.test.mjs"
```

| ファイル | 確かめること |
|---|---|
| [ledger.test.mjs](ledger.test.mjs) | 開始から報告書までの流れ |
| [levels.test.mjs](levels.test.mjs) | 確度。期待値は規則の表から作り、実装から写さない |
| [recheck.test.mjs](recheck.test.mjs) | 過去の台帳と今の内容の照合 |
| [history.test.mjs](history.test.mjs) | 変更履歴と、記録したあとに変わった所 |
| [place.test.mjs](place.test.mjs) [around.test.mjs](around.test.mjs) [told.test.mjs](told.test.mjs) | 引用のまわりの見分け。`told` は 1 文字ずつ変えて、知らせのない変化がないかを見る |
| [content.test.mjs](content.test.mjs) | 文字コード、行の範囲、検索 |
| [secrets.test.mjs](secrets.test.mjs) [names.test.mjs](names.test.mjs) | 伏せる値と、外に出る文章の中の名前 |
| [veil.test.mjs](veil.test.mjs) | 一度伏せた値が、設定が消えたあとや、ほかの行と版でも出ないこと。普通の行まで伏せないこと |
| [remote.test.mjs](remote.test.mjs) [server.mjs](server.mjs) | 手元の試験用サーバーからの複製 |
| [safety.test.mjs](safety.test.mjs) | 作業フォルダの外に書かないこと、リポジトリの設定に書かれたプログラムを動かさないこと |
| [package.test.mjs](package.test.mjs) | 手順書、記入例、一覧と、スクリプトの食い違い |

[実モデルでの評価](live/README.md) は、答えの正しさ、時間、費用、起動するかどうかを測る。

## 直すときの決まり

| 直すもの | すること |
|---|---|
| 通信 | `copies.mjs` にだけ書く。ほかの部品が `git` を呼ぶときは、どの転送方式も通らない設定（`git.mjs`）を使う |
| サーバーの種類 | `links.mjs` の `SERVERS` に、アドレスの形を実物で確かめてから足す。知らない種類にはリンクを作らない |
| 確度の規則 | [confidence.md](../../plugins/investigation/references/confidence.md) を先に直し、`store.mjs` の `RULES` を上げる。過去の台帳を開くと、規則が違うことが表示される |
| 引用のまわりの決め方（`outline.mjs`、`comments.mjs`）、伏せる範囲（`mask.mjs`、`spans.mjs`、`secrets.mjs`） | `outline.mjs` の `READING` を上げる。上げないと、コミットされていない内容の引用と検索が、変わっていないのに「まわりが変わった」と出る。上げると、前の版の記録は「照合できない」になり、ファイルが変わっていれば有力までになる |
| コメントの読み方（`comments.mjs`） | 公開された大きなリポジトリで、言語の解析器の答えと比べる。コードをコメントと読むと、その行の変化が「コメントの変化」になってしまう。例: JavaScript は acorn、Python は `tokenize` と `ast`、C# と PowerShell は PowerShell 7 に付いている解析器、シェルは、コメントを消した写しと `bash --pretty-print` の出力 |
| まとまりの見分け（`outline.mjs`） | 公開されたコードで、言語の構文木から「同じ関数」と「別の関数」を決め、1 語ずつ変えて、見落としと誤反応を変更の前後で数える。1 つの書き方を直すと、ほかの書き方が崩れることがある |
| 変化の知らせ | 見分けの規則は必ず何かを見落とす。どの規則に載らない変化も、`place.mjs` の `kindOfChange` が全文の比較で知らせる（引用、コミット、検索のどれも）。伏せた値を比べる版がないことは、ほかの変化が見つかっても必ず添える（`code+veiled`）。この知らせを条件付きにしない。知らせの文を足したら、[照合の結果の読み方](../../plugins/investigation/references/recheck.md) の表に扱いを足す |
| 伏せる書き方 | 書き方は `spans.mjs`、名前と値の見分けは `secrets.mjs`。公開された大きなリポジトリで新旧を比べ、ふつうの行を伏せていないかを確かめる。台帳が一度伏せた値を、ほかの行や版でも伏せるのは `veil.mjs`。値は台帳に書かず、記録したときの版の、その行番号の行から読む。その版がないときだけ、今のファイルの同じ形の行から、値らしいものを選ぶ。今のファイルを先に読むと、入れ替える前の値を見落とし、普通の値を巻き込む |
| 台帳の形 | `store.mjs` の `FORMAT` を上げ、`upgrades` に旧版からの変換を足す。過去の調査を読めなくしない |
| 根拠の種類 | `kinds.mjs` に定義し、取り込みを `capture.mjs`、照合を `recheck.mjs`、表示を `brief.mjs` と `report.mjs`、説明を [ledger.md](../../plugins/investigation/references/ledger.md) の 3 章と confidence.md の 2 章に足す |
| 問いの型と主張の役割 | `fields.mjs` の `CHOICES` に並ぶ。型は、`level.mjs` の `ANSWER_ROLES`、[types/](../../plugins/investigation/references/types/CLAUDE.md) の手順、受付のスキルの表にも足す。役割は `level.mjs`、`words.mjs`、confidence.md の 3 章にも足す |
| スキルの説明文 | [live/trigger.mjs](live/trigger.mjs) で、直す前と後の起動を測る |
