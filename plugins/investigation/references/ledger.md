# 調査台帳の使い方

`LEDGER` は [台帳スクリプト](scripts/ledger.mjs) の絶対パス、`ROOT` は調査対象のリポジトリのルート、`ID` は作業 ID を指す。Node.js 22 以上で動く。追加のパッケージは要らない。

書き込み先は `ROOT/.agent/.local/work/ID/` の中だけ。調査対象のファイルは変更しない。

## 1. 操作

```sh
node "$LEDGER" start --root "$ROOT" --topic free-shipping
node "$LEDGER" add --root "$ROOT" --task "$ID" --notes workspace/notes-01.json
```

`start` が作業 ID を表示する。それ以外の操作は、同じ形で `--task "$ID"` を付ける（`list` を除く）。

| 操作 | 内容 | 主な指定 |
|---|---|---|
| `start` | 作業フォルダ、進捗、空の台帳を作る | `--topic`（新規）、`--task`（既存の作業に足す）、`--previous <前回のID>`（続編。題名は引き継ぎ、依頼は書く）。徹底なら `--depth deep` |
| `add` | notes を取り込む。引用を取り出し、検索を実行し、確度を計算する | `--notes <作業フォルダからの相対パス>` |
| `show` | 確度と不足を示す。`--q Q1` で検索結果を一覧にする | `--state unsorted / in / out / unsure`、`--limit` |
| `brief` | 独立した担当への依頼書を作る | `--for`、`--targets C1,C2`、`--lens support / counter`、`--q`（[roles.md](roles.md)） |
| `report` | 検索をやり直して変化がないかを見たうえで、報告書を作り、進捗に追記する | `--for external`（対外回答の下書き。検索結果が変わっていれば止まる） |
| `recheck` | 過去の台帳を今の内容と照合する。書き込まない | |
| `list` | このリポジトリの過去の調査を新しい順に示す。確度は記録したときのもの | |

`start` が「除外対象ではない」と止まったら、[workflow.md](workflow.md) の 4 章の聞き方で利用者に確かめる。スクリプトは除外設定を書き換えない。`show`、`recheck`、`list` は読むだけなので、除外設定がなくても使える。

## 2. notes の渡し方

- 必ずファイルに書いて渡す。検索語や文章をコマンドの引数に書かない。ログの中の `$(...)` や引用符が、シェルで実行されるおそれがある
- 作業フォルダの `workspace/` に `notes-01.json`、`notes-02.json` のように置く
- 1 件でも誤りがあれば何も取り込まれず、すべての誤りが場所付きで返る。直して同じファイルを渡し直す
- 同じ ID を渡すと更新になる。問い、主張、`gaps` は、書いた項目だけが変わる。根拠は全体が置き換わる。検索は、`not` を足すことだけができる
- 1 つの notes に、同じ ID を 2 度書かない
- 問いが 1 つなら `q` は省ける。`evidence` と `gaps` の `id` を省くと、空いている番号が付く
- パスはルートからの相対で書く（絶対パスも受け付ける）
- 記入例は [templates/](templates/CLAUDE.md) にある。最初に近いものを開いて形をまねる

## 3. 項目

先頭に `title`（題名）と `request`（依頼の原文）を書く。`origin`（チケット番号など依頼元）、`depth`（`deep` へ上げるとき）は任意。

### questions（問い）

| 項目 | 内容 |
|---|---|
| `id` `type` `text` | `Q1`、型、問いの文 |
| `checks` | 確認項目。結果しだいで答えが覆るものだけを書く。`[{ "id": "K1", "text": "…", "by": ["C2"] }]`。`by` に主張か、分かっていないこと（`G1`）を入れて閉じる。消せない |
| `answer` | 答えにあたる主張の ID。役割を問いの型に合わせる（[confidence.md](confidence.md) の 3 章） |
| `plain` | 業務の言葉での答え。1〜3 文。報告書の最初に載り、対外回答の下書きにも使う |
| `assumed` | 置いた前提。依頼をどう読んだか。`["「会員」は、ログイン中の人とみなす"]` |
| `diagram` `terms` | mermaid の図、用語の表 `[{ "term": "…", "meaning": "…" }]` |
| `official` | 公式とみなす場所。`example.com`、`github.com/owner` |
| `matrix` | 比較表。[compare](types/compare.md) で使う |

### evidence（根拠）

`fact` に、その箇所から読み取れる事実を 1〜2 文で書く。引用は書かない。スクリプトが原本から写す。

| `kind` | 必要な項目 | 補足 |
|---|---|---|
| `file`（省略時） | `path` `lines` `expect` | `lines` は `"120-145"`。`expect` はその範囲に必ずある語（3 文字以上、日本語なら 2 文字以上）。ずれた行を引用していないかを確かめる |
| `commit` | `commit` | `path`（1 ファイル）と `expect`（位置を選ぶ語）を足すと、その変更を引用する。足さなければ、日付と件名しか示せない |
| `run` | `path` `lines` `expect` `command` `where` `approved` | 出力を `evidence/` に保存してから。`where` は実行した場所と接続先、`approved` は許可した人 |
| `log` `data` | `path` `lines` `expect` `origin` | 渡されたファイルを `inputs/` に置いてから。`origin` は誰から、いつの分か |
| `web` | `url` `title` `quote` `accessed` | `quote` は原文のまま。`version` に対象の版 |
| `person` | `who` `when` `quote` | 名前ではなく立場を書く |

- 1 件の引用は 60 行と 4,000 文字、ログとデータは 20 行まで。長い 1 行は `expect` の前後だけが残る
- `at` に版（タグ、コミット）を書くと、その版の内容を引用する。本番の版が今と違うときに使う。`commit` は `kind: commit` だけの項目で、ほかの種類に書くと断られる
- 別のリポジトリは `"repos": [{ "name": "api", "root": "…" }]` で名前を付け、根拠と検索に `"repo": "api"` と書く
- 文字が化けたり読めなかったりしたら、`encoding` に `shift_jis` などを指定する。読めない文字は � になり、報告書にもそう書かれる
- 引用と検索では、`.env`、`.env.*`、`*.env`、`.envrc` の値は伏せられ、キー名だけが残る。秘密鍵や認証情報のファイルは引用できない。`inputs/` に置いた、渡されたファイルも同じ
- 読めるのは 5 MB まで（ログとデータは 500 MB）。notes は 1 MB まで

### claims（主張）

| 項目 | 内容 |
|---|---|
| `id` `q` `text` `role` | `C1`、問いの ID、主張、役割（[confidence.md](confidence.md) の 3 章） |
| `supports` | 支える根拠、検索、ほかの主張の ID |
| `against` `settled` | 反例の ID。解決するときは `[{ "against": "E4", "by": ["E9"], "why": "…" }]` |
| `rivals` | 同じ症状を説明しうる、別の原因の主張 |
| `depends` | 結論を変えうる、リポジトリの外の値。報告書の「分かっていないこと」に自動で載るので、`gaps` に同じことを書かない |
| `check` | 確かめ方。誰が何を見れば決まるか |
| `lower` | 控えめに見る指定 `{ "to": "guess", "why": "…" }` |
| `replaces` | 書き直した元の主張 |

### scans と sort（洗い出し）

`scans` は `id` `q` と、`find`（文字列）か `regex`。`in` `not` で範囲を絞り、`word`（単語単位。英数字の名前だけ）、`ignoreCase` を付けられる。ヒットはすべて台帳に入る。検索は 1 回の `add` にまとめると速い。

パスのパターンは、`in`、`not`、`match` で共通。`src/Order` はその下すべて、`*.cs` はどの階層でも、`/*.cs` はルート直下だけ、`src/**/*.cs` は src の下すべての階層に当てはまる。

`sort` で仕分ける。`match` はパスのパターンか `path:行`。`text` で行の内容を絞れる。`unsorted: true` で、まだ仕分けていないものだけを対象にする。

```json
{ "sort": [{ "q": "Q1", "match": "tests/**", "as": "out", "reason": "テストコード" },
  { "q": "Q1", "match": "src/Order/Shipping.cs:9", "as": "in", "label": "読み取り" }] }
```

- `as` は `in`（該当）、`out`（対象外）、`unsure`（要確認）。`out` と `unsure` には理由が要る。`in` は、開いて確かめてから付ける
- 2,000 件を超えた検索は使えない。語か範囲を絞り、新しい ID で検索し直す
- 調べていないもの（`unread`）があると、「全部」「使われていない」は確定しない。大きすぎる、壊れている、取り出していないファイルのほか、Git の除外対象（`config/local.json` など）もここに出る。開いて確かめたうえで、同じ ID の `not` に足して検索し直す（フォルダは `data` か `data/**`）。報告書には、外したことが残る。反証を頼む前に済ませる。後で足すと、その検索に頼る主張の反証がやり直しになる
- `node_modules`、`bin`、ログなどの生成物は、除外対象でも `unread` に数えない。報告書の「調べていないもの」には出る
- 画像と Office、PDF は検索されない。件数が `not searched` に出る。中に名前が書かれていそうなら、別に開く
- 1 回の操作で検索に使う時間は 60 秒まで。越えた分は `unread` になる
- 同じ内容の行が増えたら、どれが新しいか決められないので、その行の仕分けはやり直しになる

### reviews、gaps、next

- `reviews`: 反証の担当が返した JSON をそのまま渡す。`brief`（依頼書の番号）、`target`（主張）、`verdict`（判定）、`tried`（試したこと）、`opened`（開いた場所）、`counter`（反例。台帳にある根拠なら `{ "evidence": "E4" }`）、`note` からなる。自分で書かない
- `gaps`: 分かっていないこと。`text`、`needs`（何があれば分かるか）、`effect`（読み手への影響）。後で分かったら、`by` に答えの主張を入れて閉じる。推測や不成立の主張では閉じない
- `next`: 次の作業。`text`、`to`（誰がするか。「開発担当」「運用担当」のように、読む人に通じる言葉で書く）

## 4. 出力の読み方

```text
Q1 [explain] partial likely | todo: K2 open: 上書きする設定の有無
  C1 likely | needs review by claim-refuter (0/1)
```

- 問いの状態は `answered`（回答済み）、`partial`（確認の残りあり）、`open`（未回答）。続く語が確度
- `todo` は回答済みにするための不足、`|` の後は確定に足りない条件
- `(uncommitted)` は、コミットされていない内容を引用したという印

台帳と検索結果のファイルは手で直さない。直すと以後の操作が止まる。
