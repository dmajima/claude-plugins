# スキルを作る・直す手順

コマンドの `TOOL` と `ROOT` は [生成と検査の手順](../../../references/native.md) と同じ意味で使う。`BASE_SHA` は、比較の基準のコミット。書く操作は、まず `--apply` を付けずに動かして、変わるファイルを確かめる。
プラグインに入れない単独のスキルは [単独のスキル](standalone.md) の手順で作る。

## 1. 決めること

| 項目 | 必須 | 決め方 |
|---|---|---|
| 名前 | 必須 | 英小文字で始まる kebab-case で、64 文字まで。ディレクトリ名と同じにし、同じプラグインのコマンドと重ねない |
| 目的 | 必須 | 何を受け取り、何を作るか |
| 起動の合図 | 必須 | 利用者の言い回しを 3 つ以上と、使わない場合 |
| 置き場 | 必須 | 入れるプラグインの名前。入れないなら単独 |
| 公開する配布先 | 任意 | 既定は、そのプラグインの全ての配布先 |
| 制限 | 任意 | 直接起動させない、モデルに起動させない、道具を禁止する。既定は無し |
| 実行環境 | 任意 | 同梱のスクリプトが使うランタイムと最低版。既定は無し |
| 動作の分岐 | 任意 | 既定は「あり」。評価例を作る |
| 参考にする外部のスキル | 任意 | 指定されたときだけ [参考にする条件](external-dependencies.md) を確かめる |

## 2. 骨組みを作る

```sh
node "$TOOL" add-skill --root "$ROOT" --name dev-toolkit --skill code-formatter --description "コードの整形を確かめて直す"
```

一部の配布先だけに出すときは `--target claude-code,codex` のように足す。入れるプラグインが無ければ、先に `plugin-toolkit` で作る。
作られた雛形は、次のとおり具体的な内容に置き換える。雛形の文を残したままにしない。

| ファイル | 書くこと |
|---|---|
| `SKILL.md` | 必須の 8 つの節。何を決め、何をして、どこで止まるか |
| `README.md` | 人向けの説明。使い方の例と、知っておくこと。実行のときは読まれない |
| `references/procedures.md` | 本文に書くと長くなる手順。要らなければ消し、リンクも消す |
| `evals/case-01_basic.md` | 基本の依頼。分岐ごとにケースを足す |

## 3. 本文を書く

- `description` は、何を行い、いつ使い、いつ使わないかを書く（[書き方](../../../references/guides/description-guide.md)）。
- 本文には、入力、手順、判断の基準、成果物、完了と停止の条件を書く。解釈の分かれる言い方を避ける（[誤認を避ける書き方](../../../references/policies/ai-readability.md)）。
- 全ての配布物で同じ本文になるので、特定のホストを前提にしない。書けない形の一覧は [構造規約](../../../references/policies/conventions-structure.md) の 4.1 節にある。

| 書きたいこと | 書き方 |
|---|---|
| 依頼の対象や引数 | 「依頼にある対象を読み取る。無ければ尋ねる」のように、手順で受け取る |
| 資料やスクリプトの場所 | 書いてあるファイルからの相対リンク。資料は SKILL.md から 1 段までにする |
| スキルの呼び方、質問の出し方、委譲の仕方 | 「スキルを呼ぶ」「尋ねる」「委譲する」と書き、行い方は補足（`references/host.md`）を参照させる。補足は `client-adapters/<対象>/<プラグイン>/host.md` に、配布先ごとに書く |
| 作るファイルに書くホストの表記 | 補足とは別に、表記の対応表を共通の資料として 1 つ置く |

SKILL.md は 200 行まで。超えそうなら、判断と流れを本文に残し、細かい手順を `references/<話題>.md` に分ける。

## 4. 資料とスクリプトを置く

| 使う範囲 | 置き場 |
|---|---|
| そのスキルだけ | スキルの `references/`・`scripts/<業務>/`・`assets/` |
| 同じプラグインの、2 つ以上のスキル | `core/references/`・`core/scripts/<業務>/` |
| 2 つ以上のプラグイン | `sources/_shared/<名前>/`。使うプラグインの `targets.json` の `shared` に書く |

- 共有の資料は、`../../references/…` の相対リンクで参照する。スキルの中へ写すのは、`targets.json` の `bundle.references` で宣言した場合だけ。
- 単体試験は配布されない。導入先の自己診断に使うものだけ、`bundle.tests` で宣言する。
- 実行するものを本文や資料に直接書かない。置き方は [スクリプトの方針](../../../references/policies/scripts-policy.md) に従う。
- 同梱のスクリプトを使うなら、`compatibility` にランタイムと最低版を書く。

Python を使うとき:

1. 依存を、版とハッシュを決めて、プラグイン直下の `core/scripts/setup/requirements.txt` に足す。スキルの下に `requirements.txt` や環境を作るスクリプトを置かない。
2. 同じパッケージが別の版で書かれていれば、新しい版に合わせるか、今の版を残すか、依存を見直すかを尋ねる。今の版を使っているほかのスキルも示す。非対話なら今の版を残し、版の食い違いを未解決として伝える。
3. 環境の作成と撤去は `environment-setup-toolkit` に任せ、その旨を手順に書く。

## 5. 評価例を書く

- 必要かどうかと書き方は [評価例の書き方](../../../references/guides/eval-guide.md) で決める。分岐ごとに 1 ファイルとし、止まる場合も入れる。
- [一覧](../../../references/templates/skill/evals/README.md) と [ケース](../../../references/templates/skill/evals/case-template.md) の雛形を使う。実演を繰り返すなら [実演のスクリプト](../../../references/templates/skill/evals/demo.sh) も写す。
- 評価例は配布物に入らない。SKILL.md・資料・README からリンクしない。

## 6. 生成して確かめる

```sh
node "$TOOL" plan --root "$ROOT" --name dev-toolkit
node "$TOOL" build --root "$ROOT" --name dev-toolkit --apply
node "$TOOL" validate --root "$ROOT" --name dev-toolkit --base "$BASE_SHA"
```

1. `plan` で、正本の誤りが無いことと、変わるファイルを確かめる。
2. 配布物が変わるなら、`core/plugin.json` の版を上げてから生成する。
3. 生成した `skills/` の直下を、`targets.json` の分類と照らす（[発見一覧と合わせる](frontmatter-and-scope.md)）。
4. 新しいスキルと、増えた道具や外した制限は、台帳の承認待ちに書く。
5. カタログに載せているプラグインなら、新しい内容での実測が要る。進め方は [生成と検査の手順](../../../references/native.md) の 3.1 節。誤字の修正でも、配布物の内容が変われば同じである。

## 7. 今あるスキルを直す

1. 直す場所を決める。新構成なら `sources/<プラグイン>/core/skills/<スキル>/`。`distributions/` や、導入先の写しは直さない。
2. 変えるところだけを直す。`references/` の並べ方やスキルの分け方を、頼まれずに変えない。
3. 分岐が増えたり変わったりしたら、評価例も合わせる。
4. スキルの名前を変えるのは、頼まれたときだけ。ディレクトリ・`name`・`targets.json`・アダプター・呼び出し側を同時に変え、版はメジャーを上げる。古い名前では呼べなくなることを、利用者に伝える。

旧構成（`plugins/<プラグイン>/` だけがある）のスキルは、その配置のまま直す。スクリプトは `references/scripts/<業務>/` に置き、版はコミットごとに上げ、[check.mjs](../../../scripts/native/check.mjs) で確かめる。`add-skill` は使えない。

## 8. うまくいかないとき

| 理由コード・表示 | 直し方 |
|---|---|
| 「既にある Skill」「コマンドと名前が重なる」 | 別の名前にするか、今あるスキルを直す |
| `SKILL_FIELD` | ホスト固有の項目を、アダプターへ移す |
| `HOST_SPECIFIC` | 本文から、ホストの変数・道具の名前・設定の場所を外す。行い方は補足（`references/host.md`）に分ける。資料の中では報告（`HOST_SPECIFIC_NOTE`）に留まるが、表記の説明でなければ直す |
| `SKILL_RUNTIME`（警告） | 同梱のスクリプトが使うランタイムと最低版を、`compatibility` に書く |
| `SKILL_LINES` | 細かい手順を `references/` に分ける |
| `REFERENCE_BROKEN` | リンク先を直すか、消す。`evals/` へのリンクは消す。一部の配布先に出さないスキルへのリンクは、名前だけにする |
| `REFERENCE_FORM` | 相対リンクに直す。プラグインの外を指さない |
| `HOST_EXPANSION` | 置換される形をやめ、3 節の書き方に直す |
| `INVISIBLE_TEXT` | 示された行の、見えない文字を消す |
| `LAYOUT_ENTRY`・`LAYOUT_SCRIPTS` | 4 節の置き場へ移す |
| `SOURCE_IGNORED`（警告） | Git が無視するファイルは配布物に入らない。配るなら除外の設定から外し、配らないなら正本の外へ移す |
| `ID_UNCLASSIFIED` | 全ての配布先で、そのスキルを分類する |
| `EVIDENCE_REQUIRED` | スキルの誤りではない。掲載しているプラグインの内容が変わったので、実測が要る（6 節の 5） |
| `RESTRICTION_…` | [ホスト固有の項目と制限](frontmatter-and-scope.md) の 2 節 |
