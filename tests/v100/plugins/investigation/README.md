# investigation の試験と保守

[調査プラグイン](../../../../sources/investigation/core/README.md) の台帳スクリプト（正本は `sources/investigation/core/scripts/`）を直す人のための手引き。利用者には配らない。

## 試験

リポジトリのルートで動かす。Node.js 24 以上と Git だけを使い、外部とは通信しない。利用者の Git の設定を読ませないための環境変数（`GIT_CONFIG_GLOBAL`）が要るので、Git は、プラグインの下限より新しい 2.32 以上で動かす。試すのは生成した配布物なので、正本を直したら、先に作り直す。

```bash
node tooling/toolkit.mjs build --name investigation --apply
node --test "tests/v100/plugins/investigation/*.test.mjs"
```

短いプロセスを大量に起こす。[helper.mjs](helper.mjs) が、同じ検体を写して使い回し、同時に動かす数を端末の処理装置の数から決める。Windows で起動の失敗（0xC0000142）が出たら、`--test-concurrency` で同時に動かすファイルを減らす。検体は一時フォルダに作り、終わると消す。残して見るには、環境変数 `V100_KEEP=1` を付ける。

| ファイル | 確かめること |
|---|---|
| [ledger.test.mjs](ledger.test.mjs) [reviews.test.mjs](reviews.test.mjs) | 開始から報告書までの流れ。`reviews` は、依頼書、判定、反例、書き直し |
| [demo.test.mjs](demo.test.mjs) | 受付のスキルの評価ケースにある実演（`demo.sh`）が、最後まで動くこと |
| [bundled.test.mjs](bundled.test.mjs) | 調べるリポジトリに同梱した手順書とスクリプトが、検索の結果に出ないこと。同じフォルダにある案件のファイルは出ること |
| [levels.test.mjs](levels.test.mjs) | 確度。期待値は規則の表から作り、実装から写さない |
| [recheck.test.mjs](recheck.test.mjs) [recheck-commits.test.mjs](recheck-commits.test.mjs) [recheck-searches.test.mjs](recheck-searches.test.mjs) | 過去の台帳と今の内容の照合。`commits` は、引用した変更、版、名前の変わったファイル、`searches` は、検索と伏せた値 |
| [history.test.mjs](history.test.mjs) | 変更履歴と、記録したあとに変わった所 |
| [place.test.mjs](place.test.mjs) [around.test.mjs](around.test.mjs) [told.test.mjs](told.test.mjs) | 引用のまわりの見分け。`told` は 1 文字ずつ変えて、知らせのない変化がないかを見る |
| [content.test.mjs](content.test.mjs) | 文字コード、行の範囲、検索 |
| [secrets.test.mjs](secrets.test.mjs) [tables.test.mjs](tables.test.mjs) [forms.test.mjs](forms.test.mjs) [names.test.mjs](names.test.mjs) | 伏せる値と、伏せない値。`tables` は表（文書、チケット、CSV、照会の結果、画面）、`forms` は 1 つのパスワードの書き方の違い（見出し、注記、文、改行）、`names` は外に出る文章の中の名前 |
| [random.test.mjs](random.test.mjs) | 見出し、項目、値を乱数で並べた表、設定、見出しのない一覧（毎回同じ並び）で、秘密の値だけが伏せられ、ほかは 1 文字も変わらないこと。伏せる規則を直したら `ROUNDS=1500 SEED=7` のように増やして流す |
| [beside.test.mjs](beside.test.mjs) | 隣の行、隣の項目、見出しの変化が、引用と仕分けに関わるときと、関わらないとき。書き出しが同じで並んだ塊を、入れ替え、差し替え、足し、消したときに、判断が自分の塊に付いていくこと（39 の書式） |
| [hits.test.mjs](hits.test.mjs) | 今のどの行が、記録したどの行か。仕分けが別の行に付かず、ヒットが消えないこと |
| [veil.test.mjs](veil.test.mjs) | 一度伏せた値が、設定が消えたあとや、ほかの行と版でも出ないこと。普通の行まで伏せないこと。指紋のファイルから値が読めないこと |
| [known.test.mjs](known.test.mjs) [amend.test.mjs](amend.test.mjs) | 引用がどの値を覚え、何を覚えないか。伏せた所に入れ替わった値。`amend` は、あとから秘密だと分かった値の伏せ直しと、指紋がないときの知らせ |
| [remote.test.mjs](remote.test.mjs) [folders.test.mjs](folders.test.mjs) [server.mjs](server.mjs) | 手元の試験用サーバーからの複製。`folders` は、渡されたフォルダからの複製 |
| [safety.test.mjs](safety.test.mjs) [outside.test.mjs](outside.test.mjs) [watch.mjs](watch.mjs) | リポジトリの設定に書かれたプログラムと、リポジトリの中に置かれた `git` を動かさないこと。`outside` は、秘密、氏名、社内の名前を、作業フォルダの外に出す文章と記録に残さないこと。`watch` は、コマンドが起動したプログラムと、触れてはならない場所を書き出す。かかった時間では確かめない |
| [shared.test.mjs](shared.test.mjs) [intrude.mjs](intrude.mjs) | 作業 ID、日付、`progress.md` とロックが、ほかのプラグインと同じであること。Git の外、コミットのないリポジトリ、ブランチのない状態でも始められること。`intrude` は、決めた時点で、ほかの担当やほかのプログラムが割り込んだことにする |
| [area.test.mjs](area.test.mjs) | 作業領域の境界。経路のリンク、追跡済みのファイル、除外の設定 |
| [package.test.mjs](package.test.mjs) | 手順書、記入例、一覧と、スクリプトの食い違い。README の手順で同梱したものが、そろっていて動くこと |
| [fixtures/](fixtures/make.mjs) | 公開した版で作った台帳の見本。あとの版で開いても、確定のままかを `recheck.test.mjs` が見る |

[実モデルでの評価](live/README.md) は、答えの正しさ、時間、費用、起動するかどうかを測る。

## 直すときの決まり

| 直すもの | すること |
|---|---|
| 通信 | `copies.mjs` にだけ書く。ほかの部品が `git` を呼ぶときは、どの転送方式も通らない設定（`git.mjs`）を使う |
| サーバーの種類 | `links.mjs` の `SERVERS` に、アドレスの形を実物で確かめてから足す。知らない種類にはリンクを作らない。だれでも読めるサーバーなら、`git.mjs` の `privateNames`、`names.mjs`、`copies.mjs`、`kinds.mjs` にあるホスト名の並びにも足す |
| ホスト | `client-adapters/<対象>/investigation/` に、手引き（`host.md`）と導入の手順（`readme.md`）を足す。ほかに、同梱の置き場所（`scan.mjs` の `ownIn`）、指示のファイルの場所（`commands.mjs` の `about`）、クラウドの見分け（`store.mjs` の `inCloud`）を直す |
| 作業 ID、`progress.md` | 書式と排他は共有の部品（`sources/_shared/work/`）にある。使うのは `store.mjs` だけ。追跡済みの見分け（`git.mjs` の `inArea`）は、共有の部品と同じ式を書いてある。共有の部品が変わったら、`shared.test.mjs` と `area.test.mjs` を流す |
| 担当、スキル、手順書、台帳の部品 | `scan.mjs` の `NAMES`（スキルは `OWN`）に名前を足す。足さないと、同梱したリポジトリの検索に、手順書の記入例やスクリプトの中の語が出る。`package.test.mjs` が、名前とファイルを突き合わせる。フォルダの中身から作らないのは、同じフォルダに案件が置いたファイルまで、検索から黙って外さないため。手引きは `roles.md`、`references/CLAUDE.md` |
| 確度の規則 | [confidence.md](../../../../sources/investigation/core/references/confidence.md) を先に直し、`store.mjs` の `RULES` を上げる。過去の台帳を開くと、規則が違うことが表示される。支持が何に対するものか（`level.mjs` の `pinOf`）を変えるときは、`ledger.rules` で分け、前の版の台帳の支持を残す |
| 引用のまわりの決め方（`outline.mjs`、`comments.mjs`）、伏せる範囲（`mask.mjs`、`spans.mjs`、`tables.mjs`、`cells.mjs`、`secrets.mjs`） | `outline.mjs` の `READING` を上げる。上げないと、コミットされていない内容の引用と検索が、変わっていないのに「まわりが変わった」と出る。上げても、コミットに版がある引用は、その版を今の規則で読み直して比べる（`place.mjs` の `compare`）。検索と、コミットされていない内容の引用は「照合できない」になり、ファイルが変わっていれば有力までになる。そのたびに過去の台帳の値打ちが下がるので、小さな直しはまとめる |
| コメントの読み方（`comments.mjs`） | 公開された大きなリポジトリで、言語の解析器の答えと比べる。コードをコメントと読むと、その行の変化が「コメントの変化」になってしまう。例: JavaScript は acorn、Python は `tokenize` と `ast`、C# と PowerShell は PowerShell 7 に付いている解析器、シェルは、コメントを消した写しと `bash --pretty-print` の出力 |
| まとまりの見分け（`outline.mjs`） | 公開されたコードで、言語の構文木から「同じ関数」と「別の関数」を決め、1 語ずつ変えて、見落としと誤反応を変更の前後で数える。1 つの書き方を直すと、ほかの書き方が崩れることがある |
| 変化の知らせ | 見分けの規則は必ず何かを見落とす。どの規則に載らない変化も、`place.mjs` の `kindOfChange` が全文の比較で知らせる（引用、コミット、検索のどれも）。伏せた値を比べる版がないことは、ほかの変化が見つかっても必ず添える（`code+veiled`）。この知らせを条件付きにしない。知らせの文を足したら、[照合の結果の読み方](../../../../sources/investigation/core/references/recheck.md) の表に扱いを足す |
| 伏せる書き方 | 書き方は `spans.mjs`、表は `tables.mjs`（どの行が見出しか）と `cells.mjs`（1 つのセル）、名前と値の見分けは `secrets.mjs`。どの値を覚えて、ほかの行でも伏せるかは `mask.mjs` の `valuesIn` と `secretsIn`。覚え方（鍵付きの指紋）は `memory.mjs`、2 つの版を並べるときは `veil.mjs`、あとから分かった値の伏せ直しは `amend.mjs`。直したら、変更の前後で 3 つを数える。公開された大きなリポジトリで伏せる行の差、伏せた行を全部引用したあとで、ほかに伏せられる行（覚えてはいけない例: 正規表現の `A-Za-z0-9`、鍵の最初の行、コードの呼び出し）、無作為に作った値（英数字、16 進、Base64、記号入り。8〜64 文字）のうち、伏せないものと覚えないものの割合 |
| 台帳の形 | `store.mjs` の `FORMAT` を上げ、`upgrades` に旧版からの変換を足す。過去の調査を読めなくしない |
| 根拠の種類 | `kinds.mjs` に定義し、取り込みを `capture.mjs`、照合を `recheck.mjs`、表示を `brief.mjs` と `report.mjs`、説明を [ledger.md](../../../../sources/investigation/core/references/ledger.md) の 3 章と confidence.md の 2 章に足す |
| 問いの型と主張の役割 | `fields.mjs` の `CHOICES` に並ぶ。型は、`level.mjs` の `ANSWER_ROLES`、[types/](../../../../sources/investigation/core/references/types/CLAUDE.md) の手順、受付のスキルの表にも足す。役割は `level.mjs`、`words.mjs`、confidence.md の 3 章にも足す |
| スキルの説明文 | [live/trigger.mjs](live/trigger.mjs) で、直す前と後の起動を測る |
| 公開 | `FORMAT`、`RULES`、`READING` のどれかを上げた版を公開したら、[fixtures/make.mjs](fixtures/make.mjs) でその版の台帳の見本を作って足す |

見分けの規則（正規表現）を足すのは、公開されたコードで見落としか誤反応を確かめたときだけにする。規則に載らない変化も、全文の比較で必ず知らせている。

## 設計の決定

| 決定 | 理由 | 引き受けたこと | 選ばなかった案 |
|---|---|---|---|
| 通信する入口（`fetch.mjs`）と、しない入口（`ledger.mjs`）を分ける | 「以後は確認しない」で許可しても、外へ出る経路にならない | 入口が 2 つになる | 1 つの入口で、操作ごとの確認に頼る |
| 確度は計算し、反証の支持を、担当に見せた内容に固定する | AI の自己申告を防ぐ | 直すたびに、もう一度反証が要る | AI が確度を付けて、理由を書く |
| 構文解析器を使わない | 追加のパッケージなしで、どの言語にも同じように動く | 見分けの規則を自分で保守する。規則に載らない変化は、全文の比較で知らせる | 解析器を同梱する。または、ファイルが変われば必ず読み直しにする |
| 版番号を 3 つに分ける（`FORMAT` は台帳の形、`RULES` は確度の計算、`READING` は引用のまわりの読み方） | 別々に変わる。1 つ変えても、ほかの記録は使える。台帳には 3 つとも書き、新しい版の台帳は古い版で開かない | どれを上げるかを、直す人が判断する | 番号を 1 つにする |
| 一度伏せた値を、鍵付きの指紋で覚える。指紋と鍵は、作業フォルダの外に置く | 値を残さずに、どこに現れても、変わっても、確実に見分けられる | 指紋のファイルがあると、推測しやすい値は当てられる。台帳をほかの端末に渡すと、見分けられない | 記録したときの版から値を読み直す（v0.8.9 まで。コミットされていない行では推測になり、レビューのたびに漏れが見つかった） |
| 作業フォルダが、自分を Git から除外する | 利用者に聞かずに始められる | 同じ作業を引き継ぐほかのプラグインが、`.gitignore` に足すかを尋ねることがある | ほかのプラグインと同じく、`.gitignore` に足すかを利用者に尋ねる |
| 作業 ID と進捗の書式は共有の部品を使い、`work.mjs` は呼ばない | 番号と日付が、ほかのプラグインと重ならず、ずれない。Git の外、コミットのないリポジトリ、ブランチのない状態でも始められる。対象に置かれた `git` や設定を避ける守りを、1 か所（`git.mjs`）に保てる | 共有の部品の形が変わると、こちらも直すことがある | `work.mjs start` を呼ぶ。コミットのあるブランチの上でしか始められない |
| 複製は作業ごとに、全履歴を取る | 互いに影響せず、消しやすい。「いつ、なぜ」に答えられる | 容量と時間 | 作業の間で共有する |
| 公開の前（0.x）でも、台帳の形を変えたら変換を足す | 調査の記録は、版より長く使われる | 変換の保守 | 1.0.0 までは互換を約束しない |
