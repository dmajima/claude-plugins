# 調査台帳の使い方

`LEDGER` は [台帳スクリプト](scripts/ledger.mjs) の絶対パス、`ROOT` は調査対象のリポジトリのルート、`ID` は作業 ID を指す。Node.js 22 以上で動く。追加のパッケージは要らない。

書き込み先は `ROOT/.agent/.local/work/ID/` の中だけ。調査対象のファイルは変更しない。

## 1. 操作

```sh
node "$LEDGER" start --root "$ROOT" --topic free-shipping
node "$LEDGER" add --root "$ROOT" --task "$ID" --notes workspace/notes-01.json
node "$LEDGER" show --root "$ROOT" --task "$ID"
node "$LEDGER" brief --root "$ROOT" --task "$ID" --for claim-refuter
node "$LEDGER" report --root "$ROOT" --task "$ID"
```

| 操作 | 内容 | 主な指定 |
|---|---|---|
| `start` | 作業フォルダ、進捗、空の台帳を作る | `--topic`（新規）か `--task`（既存の作業に足す）。`--depth deep`、`--previous <前回のID>` |
| `add` | notes を取り込む。引用を取り出し、検索を実行し、確度を計算する | `--notes <作業フォルダからの相対パス>` |
| `show` | 確度と不足を示す。`--q Q1` で検索結果を一覧にする | `--state unsorted / in / out / unsure`、`--limit` |
| `brief` | 独立した担当への依頼書を作る | `--for`、`--targets C1,C2`、`--lens support / counter`、`--q` |
| `report` | 報告書を作り、進捗に追記する | `--for external`（対外回答の下書き） |
| `recheck` | 過去の台帳を今の内容と照合する。書き込まない | |
| `list` | このリポジトリの過去の調査を新しい順に示す | |

`start` が「除外対象ではない」と止まったら、示された 1 行を加えてよいか利用者に聞く。了承がなければ [workflow.md](workflow.md) の 4 章に進む。スクリプトは除外設定を書き換えない。

## 2. notes の渡し方

- 必ずファイルに書いて渡す。検索語や文章をコマンドの引数に書かない。ログの中の `$(...)` や引用符が、シェルで実行されるおそれがある
- 作業フォルダの `workspace/` に `notes-01.json`、`notes-02.json` のように置く
- 1 件でも誤りがあれば何も取り込まれず、すべての誤りが場所付きで返る。直して同じファイルを渡し直す
- 同じ ID を渡すと更新になる。書いた項目だけが変わる
- 記入例は [templates/](templates/CLAUDE.md) にある。最初に近いものを開いて形をまねる

## 3. 項目

先頭に `title`（題名）と `request`（依頼の原文）を書く。`origin`（チケット番号など依頼元）、`depth`（`deep` へ上げるとき）は任意。

### questions（問い）

| 項目 | 内容 |
|---|---|
| `id` `type` `text` | `Q1`、型、問いの文 |
| `checks` | 確認項目 `[{ "id": "K1", "text": "…", "by": ["C2"] }]`。`by` に主張か、分かっていないこと（`G1`）を入れて閉じる。消せない |
| `answer` | 答えにあたる主張の ID |
| `plain` | 業務の言葉での説明。対外回答の下書きにも使う |
| `diagram` `terms` | mermaid の図、用語の表 `[{ "term": "…", "meaning": "…" }]` |
| `official` | 公式とみなす場所。`example.com`、`github.com/owner` |
| `matrix` | 比較表。[compare](types/compare.md) で使う |

### evidence（根拠）

`fact` に、その箇所から読み取れる事実を 1〜2 文で書く。引用は書かない。スクリプトが原本から写す。

| `kind` | 必要な項目 | 補足 |
|---|---|---|
| `file`（省略時） | `path` `lines` `expect` | `lines` は `"120-145"`。`expect` はその範囲に必ずある短い語。ずれた行を引用していないかを確かめる |
| `commit` | `commit` | `path` を足すとその変更を引用する。`expect` で位置を選ぶ |
| `run` | `path` `lines` `expect` `command` `where` `approved` | 出力を `evidence/` に保存してから。`where` は実行した場所と接続先、`approved` は許可した人 |
| `log` `data` | `path` `lines` `expect` `origin` | 渡されたファイルを `inputs/` に置いてから。`origin` は誰から、いつの分か |
| `web` | `url` `title` `quote` `accessed` | `quote` は原文のまま。`version` に対象の版 |
| `person` | `who` `when` `quote` | 名前ではなく立場を書く |

- 1 件の引用は 60 行、ログとデータは 20 行まで。問いに要る行だけを選ぶ
- `at` に版（タグ、コミット）を書くと、その版の内容を引用する。本番の版が今と違うときに使う
- 別のリポジトリは `"repos": [{ "name": "api", "root": "…" }]` で名前を付け、根拠と検索に `"repo": "api"` と書く
- 文字が化けて引用されたら、`encoding` に `shift_jis` などを指定する
- `.env` はキー名だけが残り、値は伏せられる。秘密鍵や認証情報のファイルは引用できない

### claims（主張）

| 項目 | 内容 |
|---|---|
| `id` `q` `text` `role` | `C1`、問いの ID、主張、役割（[confidence.md](confidence.md) の 3 章） |
| `supports` | 支える根拠、検索、ほかの主張の ID |
| `against` `settled` | 反証の ID。解決するときは `[{ "against": "E4", "by": ["E9"], "why": "…" }]` |
| `rivals` | 同じ症状を説明しうる、別の原因の主張 |
| `depends` | 結論を変えうる、リポジトリの外の値 |
| `check` | 確かめ方。誰が何を見れば決まるか |
| `lower` | 控えめに見る指定 `{ "to": "guess", "why": "…" }` |
| `replaces` | 書き直した元の主張 |

### scans と sort（洗い出し）

`scans` は `id` `q` と、`find`（文字列）か `regex`。`in` `not` で範囲を絞り、`word`（単語単位）、`ignoreCase` を付けられる。ヒットはすべて台帳に入る。

`sort` で仕分ける。`match` はパスのパターンか `path:行`。`text` で行の内容を絞れる。`unsorted: true` で、まだ仕分けていないものだけを対象にする。

```json
{ "sort": [{ "q": "Q1", "match": "tests/**", "as": "out", "reason": "テストコード" },
  { "q": "Q1", "match": "**", "as": "in", "label": "参照", "unsorted": true }] }
```

- `as` は `in`（該当）、`out`（対象外）、`unsure`（要確認）。`out` と `unsure` には理由が要る
- 2,000 件を超えた検索は使えない。語か範囲を絞り、新しい ID で検索し直す
- 読めなかったファイルがあると、「全部」「使われていない」は確定しない。中身を確かめたうえで `not` で明示的に外す

### reviews、gaps、next

- `reviews`: 反証の担当が返した JSON をそのまま渡す。`brief`（依頼書の番号）、`target`（主張）、`verdict`（判定）、`tried`（試したこと）、`opened`（開いた場所）、`counter`（反例）、`note` からなる。自分で書かない
- `gaps`: 分かっていないこと。`text`、`needs`（何があれば分かるか）、`effect`（読み手への影響）
- `next`: 次の作業。`text`、`to`（引き継ぎ先）

## 4. 出力の読み方

```text
Q1 [explain] partial likely | todo: K2 open: 上書きする設定の有無
  C1 likely | needs review by claim-refuter (0/1)
```

- 問いの状態は `answered`（回答済み）、`partial`（一部）、`open`（未回答）。続く語が確度
- `todo` は回答済みにするための不足、`|` の後は確定に足りない条件
- `(uncommitted)` は、コミットされていない内容を引用したという印

台帳と検索結果のファイルは手で直さない。直すと以後の操作が止まる。
