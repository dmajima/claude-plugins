# 照合の結果の読み方

`recheck` の出力と、`show` と `report` にも出る「記録したあとに変わった」という知らせの、意味と扱い。`recheck` は何も書き込まない。

## 1. 結論を 3 つに分ける

| 分け方 | 当てはまるとき |
|---|---|
| 影響なし | 頼っている根拠も検索の結果も変わっていない。または、引用した行は同じで、変わった所を見て、結論に関わらないと分かった |
| 影響あり | 3 章の表で「影響あり」と決まっている行が出た。または、見た変化が結論に関わる |
| 照合していない | 比べられず、利用者にも分からない。「影響なし」とは言わず、何を照合していないかを答えに書く |

答えに書く確度は、`recheck` の `Q1 …` の行に出たもの。変わった所を見て影響なしと決めても、上げない。`as far as it was compared. Not compared with today: E1` と付いたら、`E1` は記録したときのままとみなした確度なので、`E1` を照合していない根拠として添える。前回の確度は `list` に出る。

## 2. 変わった所を見る

`node "$LEDGER" history --root "$ROOT" --task "$ID" --since E1` で見る。検索で出たファイルなら `--since S1 --path src/Order/Shipping.cs`。記録したときの版と今の違いが、コミットしていない変更も含めて出る。パスワードのような値は `****` に伏せて出る。

**`.env`、設定ファイル、`hidden` か `may hold secrets` と出たファイルは、自分で開かない。** 秘密の値を読んでしまう。ほかの行に同じファイルが出ていても、この操作だけで見る。手元の検索ツールで探すときも、ファイル名だけを出す（例: `rg -l`）。当たった行に、秘密の値が並ぶことがある。

| 出力 | 意味 |
|---|---|
| `@@ line 8, under …` | 続く行の始まりと、それが何の中にあるか（関数、設定の項目、見出し）。`-` は前の行、`+` は今の行 |
| `a hidden value in it is new or changed` | その行の、伏せた値が変わった。値は出ない |
| `The hidden values … are not the same as then` | 比べる版はないが、指紋で見て、伏せた値が当時と違う（変わった、増えた、なくなった）。`…` は場所（記録した行の中、その外、どちらとも言えないときは `in it`） |
| `The hidden values in it are the same as then` | 比べる版はないが、指紋で見て、伏せた値は当時と同じ |
| `nothing in it is different` | そのファイルは、比べた版と同じ。`Whatever was not committed then is gone` が付けば、記録したときにあった、コミットしていない変更がなくなっている |
| `Whatever was not committed when E1 was recorded …` | 記録したときの内容がコミットと同じだったかを確かめられない（コミットしていない変更があった、検索に当たる行がなかった、前の版のプラグインが記録した）。比べた相手はコミットなので、`recorded in E1:` が出ていれば、それとも読み比べる |
| `… does not hold it` `this folder has no history` `no commit from that time is known` `the version that E1 saw …` | 比べる版がない（例: コミットしたことのないファイル、Git を使っていないフォルダ、取り直した複製）。`recorded in E1:` の行と、今の行を読み比べる。版を取り戻す方法が示されていれば、先にそれを行う。ただし、利用者のリポジトリで `git fetch --unshallow` を自分で動かさず、利用者に頼む。動かしてよいのは、クラウドが用意した使い捨ての複製だけ |
| `It holds hidden values, and nobody can tell …` | 比べる版がないので、`****` の所は、値が変わっていても同じに見える。そのファイルの値を変えたかを利用者に聞く |
| `E1 fits 3 places now …` `Only line 8 still fits …` | 引用した文がどの行だったかが、1 つに決まらない。示された行のまわりを見て、引用したときの文脈に合う所があるかを確かめる |
| `… is empty` `this file cannot be opened now` | ファイルが空になった。または、ほかのプログラムが開いているか、読む権限がない。後者は、閉じてもらってからやり直す |
| `S1 finds nothing in …` | 検索した語は、今のファイルにない。`as far as it can be read` が付けば、読めない文字の所は分からない |
| `…[120 more signs]` `… (3 more parts of this line differ)` | 長い行は、違う所の前後だけを出す。その行の、示していない文字の数か、ほかに違う所の数 |

## 3. 出た行の扱い

「違いを見る」は、2 章の操作を指す。見ても決められないときは利用者に聞き、分からなければ照合していないとする。

| 出力 | 意味 | すること |
|---|---|---|
| `moved` `spaces` `same` | 引用した行は同じ。場所か空白だけが変わった | 影響なし。かっこの中に注記があれば、その語の行に従う |
| `changed` `missing` | 引用した行が変わった、なくなった、読めなくなった。`the same text is in …` は、同じ文がある別のファイル | 影響あり。何が変わったかを見て、頼っている結論を挙げる。結論そのものは変わらないと分かったら、そのことも添える |
| `around` `ambiguous` `a line next to it changed` | 引用した行は同じだが、まわりが変わった（囲む条件、同じ関数や節のほかの行、何行かに続く 1 つの文、段落、値のほかの行、見出しと項目の名前、表の列の見出し、置き場所）。または、同じ文が複数あり、どれか決まらない | 違いを見る。意味が変わっていれば影響あり |
| `S1 5 -> 6` | 検索の結果が変わった。`+` は増えた行、`-` は消えた行。`~` は、仕分けた理由が変わりうる行（別の関数、節、項目に移った、囲む条件が変わった、コメントの内と外、長い行の示していない部分、伏せた値） | 出た行をすべて見る。結論が変わるなら影響あり |
| `C1 needs another look` `Q1 needs another look` | その主張か問いが、`:` の後の根拠か検索に頼っている | この行では決めない。`:` の後にある `E1` や `S1` の扱いで決まる。`rests on C2` なら `C2` と同じ。`which was written anew` が付けば、書き直す前の文に頼ったままなので、新しい文に頼るように直す |
| `… changed outside the function or section around E1` `S1 finds its lines unchanged in 2 file(s) that changed around them` | 引用した行と検索の行は同じだが、同じファイルのほかの所が変わった。結論に関わるかどうかを、スクリプトは決められない | 違いを見る。関わるなら影響あり。見るまで「影響なし」と答えない |
| `… other remarks, blanks or looks than before …` | 同じファイルの、コメント、空白、見た目の指定だけが変わったように見える | 違いを見て、動くコードの変化が混じっていないかを確かめる。混じっていれば、結論に関わるかを見る |
| `… holds another hidden value …` `a hidden value … changed` | `****` に伏せた値（例: パスワード、`.env` の値）が変わった | 違いを見て、どの項目かを確かめる。その項目に頼る結論は影響あり |
| `nobody can tell here whether one of …` `its hidden part cannot be compared` | 伏せた値を比べる手掛かりがない（例: 台帳をほかの端末から受け取った） | そのファイルの値を変えたかを利用者に聞く。変えていれば、伏せた値が変わったときと同じ |
| `S1 did not open 1 new file(s) that may hold secrets` | 秘密を含みうるファイルが増えた | 探した語をその中で使っているかを利用者に聞く。使っていれば影響あり |
| `S1 cannot read 2 more file(s)` | 検索が読めないファイルが増えた。かっこの中が理由（例: `ignored by Git` は、Git の除外対象） | 違いを見る操作に `--path <そのファイル>` を付けると、探した語のある行が出る。`only in the folder that was copied` なら複製にはないので、元のフォルダに `repos` で名前を付けて調べ直す。ほかの理由で出せなければ、そのファイルが何かを利用者に聞く。手元の検索ツールは、こうしたファイルを黙って飛ばす |
| `S1 failed` | 検索できなかった。後ろに理由（例: 当たる行が多すぎる） | 範囲を絞り、手元の検索ツールで同じ語を探す。できなければ照合していない |
| `S1 finds no file any more` `S1 searches 3 file(s) now, 120 when …` | 検索した範囲のファイルがなくなった、半分未満に減った。0 件のままでも「ない」とは言えない | 影響あり。移った先を手元の検索ツールで探して添える |
| `E1 quotes the committed version of …, and the folder that was copied holds another one` | 複製した元のフォルダに、コミットしていない変更がある | 影響あり。2 章の操作は複製の中しか見ないので、違いは出ない。調べ直すときは、新しい台帳で、フォルダそのものに `repos` で名前を付けて引用する |
| `by hand` `as taken` | Web、証言、ログ、データ、実行結果。今とは比べられない。`the quoted lines are the same …` は、渡されたファイルのほかの行が変わったときに出る（例: ログに行が増えた）。`stand at 5 now` は、今の行番号 | Web のページは、開き直して、引用した文が今もあるかを見る。ほかは照合していないとし、日付と、確かめ直す方法（本人に聞く、取り直す）を示す |
| `pinned to 1a2b3c4d` | 版を固定した引用。`and the current files differ from it` が付けば、今のファイルに同じ文がない。`and the file is … now` なら、名前だけが変わった | その版についての結論なら影響なし。今についての結論なら、違いを見て決める |
| `this folder has no history any more` | 履歴のないフォルダでは、版を固定した引用とコミットの引用を、今とは比べられない | 照合していないとする |
| `not compared: C1 (E1, S2)` | かっこの中の根拠か検索に頼る主張 | この行では決めない。`E1` と `S2` の行の扱いで決まる |
| `E1 not compared` `S1 not compared` | リポジトリが手元にない | 今の場所を利用者に聞き、`repos` の同じ名前に書いて（`add`）照合し直す。`the copy of … is gone` も出ていれば、その行のコマンドで取り直す |
| `an older version of the plugin recorded it` `S1 was recorded by an older version` | 前の版のプラグインの記録で、引用した版もコミットになく、変わったファイルのまわりを比べられない | 違いを見て、引用した箇所と、示されたファイルの行を読み直す。意味が変わっていれば影響あり |

ほかに、次の行が出ることがある。

- `the change had been taken back, and is in the file again`: 引用したときは取り消されていた変更が、また今のファイルにある。「取り消された」と書いた結論は影響あり
- `its commit is not in the current history, but the change is in the file`: 引用したコミットは今のブランチにないが、変更は今のファイルにある（例: 1 つのコミットにまとめて取り込まれた）。影響なし
- `not in the current history`: 引用したコミットが、今のブランチの履歴にない。`history` の操作（ファイルが分かるなら `--path` を付ける）で、同じ変更が別のコミットとして入っていないかを探す。見つからなければ、今の版に入っているとは言わず、照合していないとする
- `"main" is 1a2b3c4d now`: 引用したブランチが進んだ。扱いは、行の頭の語（例: `changed`、`same`）で決まる
- `recorded under level rules 7`: 確度の決め方が新しくなった。前の報告書ではなく、`recheck` が示した確度を書く
- `... 12 more in …`: 示しきれない行。後ろに挙げられたファイルを、2 章の操作で見る
- `and 3 more`: 示しきれないファイルがある。手元の検索ツールで同じ語のあるファイル名を出し、残りも 2 章の操作で見る
