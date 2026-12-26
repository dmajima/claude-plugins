# 台帳の記録

台帳は `docs/releases/<名前>.json`。公開してよいかの判定は、台帳だけを正とする。進捗や手元の証跡と食い違うときも、台帳に合わせる。

## 1. 決まり

- 追記だけにする。既にある記録を直すと、検査が不合格にする。誤りは `correction` を足して訂正する。
- 手で書かず、`record` で足す。`seq`・`type`・`at` は道具が付けるので、入力に書かない。
- `imported`・`switched`・`withdrawn` は、それぞれの操作が書く。`record` では足せない。
- 秘密の値、個人情報、会話の全文、端末の絶対パスを書かない。秘密値・ホームのパス・メールアドレスの形があれば、`record` は書かずに止まる。`by` には、公開してよい名前（リポジトリの置き場の利用者名など）を使う。

```sh
node "$TOOL" record --root "$ROOT" --name example --type <種類> --input <JSON のファイル> --apply
```

`--input -` なら標準入力から読む。JSON のファイルは作業フォルダに置き、コミットしない。
`record` は、番号の指す先、日付の形、OS（`windows`・`linux`）、機能の名前を確かめ、合わなければ書かない。

## 2. PR の前に書くもの

### 2.1 台帳を作る（`created`）

新しく作ったプラグインで、台帳がまだ無いときに、最初に 1 回だけ書く。`--input` は要らない。台帳が無い間は、実測が足りなくても検査が不合格にしない。

### 2.2 公開範囲の拡大（`pending`）

```sh
node "$TOOL" record --root "$ROOT" --name example --type pending --from-validate --base "$BASE_SHA" --reason "要約の依頼に応えるため" --apply
```

検査が見つけた増加を、そのまま書く。スキル、コマンド、フックのイベントと対象、MCP の接続先、許可する道具（スキル・コマンド・役割定義）と、制限や道具の禁止を外すことが当たる。
増えた項目が依頼に無いものなら、書かずに正本を直す。理由には、なぜ広げるかを書く。既に書かれていれば、何も足されない。

### 2.3 実測の前か、制限のある掲載（`pending`）

Copilot CLI のカタログに、実機で確かめずに載せるときと、Claude Code・Codex の任意の機能を制限付きで出すときに書く。

```json
{
  "reason": "Copilot CLI 版を、実機で確かめずに載せる",
  "items": ["copilot/skill:inspect", "copilot/mcp:local-inspector"],
  "impact": "導入と起動を、Copilot CLI の実機で確かめていない",
  "alternative": "Claude Code か Codex で使う"
}
```

- `items` には、`<対象>/<機能の ID>` を 1 つずつ書く。Copilot CLI では、出力する全ての機能が要る。1 つでも欠けると `LIMITED_UNDECLARED` で不合格になる。「全ての機能」のようなまとめた書き方は数えない。
- `impact`（影響）と `alternative`（代わりの手順）の両方が要る。
- 標準版はカタログに載らないので、この記録は要らない。

### 2.4 試験の結果（`test`）

```json
{
  "by": "example",
  "version": "1.2.0",
  "trees": { "codex": "<試した配布物の tree SHA>" },
  "results": [
    {
      "id": "V100-09", "stage": "c", "subject": "example", "target": "codex", "feature": "skill:inspect",
      "host": "Codex", "hostVersion": "0.180.0", "surface": "CLI", "os": "windows", "route": "github", "proof": "model",
      "verdict": "pass", "observed": "導入し、inspect を起動して報告書ができた", "evidence": { "retention": "undecided" }
    }
  ]
}
```

| 項目 | 書くこと |
|---|---|
| `version`・`trees` | 試した配布物の版と tree SHA。実機の結果では必須。試したときの `validate` の表示か、試験の道具の出力から写す |
| `stage` | `a` 静的な検査、`b` 参照用の読込器、`c` 実機。掲載の条件に数えるのは `c` だけ |
| `id` | 試験の番号。機能の種類ごとに、数える番号が決まっている（[公開の条件](release-conditions.md) の 2.1 節） |
| `feature` | `skill:<名前>`・`mcp:<名前>`・`hook:<名前>`。その配布先で有効にした機能だけ |
| `os`・`surface` | `adapter.json` の `os` と `host.surfaces` と同じ綴り。違うと、確かめた組み合わせに数えられない |
| `route` | 導入の経路。`github`・`local-directory`・`manual` |
| `proof` | 実際のモデルで、発見から成果物まで通したなら `model`。省くと、実際の CLI と模擬の応答（`cli`）になる |
| `verdict` | [区分](release-conditions.md) の値。`pass` には `observed`、ほかには `reason` が要る。失敗した結果も残す |
| `evidence.retention` | 証跡の保存期間。決まっていなければ `undecided` |

- 今の配布物と違う内容の結果も書けるが、今の版の合格には数えない。そのことが注意として出る。
- 静的な検査の結果（`a`・`b`）では、`version` と `trees` を省ける。置いてある配布物が正本と合っていれば、その内容が結び付く。
- 同じ組み合わせを試し直したときは、新しい記録を足す。後の結果が使われる。`not-run` と `not-applicable` は、前の結果を取り消さない。
- 不合格（`fail`）は、段を問わず掲載を止める。標準版と Copilot CLI 版でも、`a`・`b` の不合格は全体を止める。`feature` を書かなければ配布先の全体に、`target` も書かなければ全ての配布先にかかる。取り消すのは、同じ組み合わせの合格か、`correction` だけ。`limited` と `unsupported` では取り消せない。
- 足した後に `sync-readme` を動かすと、ルートの README の「動作を確認した版」に出る。出るのは、今の配布物と同じ内容で試した結果だけ。

## 3. マージの後に書くもの

main を取り込んだ作業ツリーで、[同じ内容であること](release-conditions.md)（4 節）を確かめてから、次の順に足す。

| 順 | 種類 | 内容の例 |
|---|---|---|
| 1 | `approved` | `{ "approves": [2, 3], "by": "example", "merge": "#72" }`。`approves` は、マージで承認された承認待ちの番号。承認待ちでない番号は受け付けない |
| 2 | `listed`（カタログごとに 1 件） | `{ "catalog": "codex", "version": "1.2.0", "merge": "#72" }` |
| 3 | `release` | `--input` が無くても、版・依存・生成器・配布先ごとの tree SHA が入る。戻し先を残すなら `{ "recovery": { "commit": "<マージのコミット>", "tag": "example--v1.2.0" } }` |

- `release` には、正本のコミットも入る。コミットしていない変更があると入らないので、先に片付ける。
- 標準版はカタログに載らないので、`listed` は書かない。`release` に tree SHA が残る。
- マージされていない項目を `approved` に入れない。一部だけ承認されたのなら、その番号だけを書く。
- この追記だけの変更には、承認待ちは要らない。次の変更の PR に含めてよい。

## 4. 例外と訂正

| 種類 | 使うとき | 内容の例 |
|---|---|---|
| `exception` | 安全上の修正と、悪意のある内容の除去を、実測より先に出すとき | `{ "reason": "<何を急いだか>", "version": "1.2.1", "due": "2027-01-10", "followUp": "必須の機能の実測を足す" }` |
| `correction` | 前の記録に誤りがあるとき | `{ "corrects": 5, "reason": "ホストの版の書き誤り。正しくは 0.180.0" }` |

- `exception` に `version` を書いたら、`due`（実測の期限。記録する日以後）も要る。書けるのは、公開の枝のカタログに、このプラグインの新しい配布物が載っているときだけ。効くのは、載っている配布先の、記録したときの内容だけ。手順は [止める・回復する手順](stop-and-recover.md) の 4 節。凍結した旧構成を直したときは `--with-frozen` を付ける（同じ資料の 5 節）。
- `correction` で訂正した記録は、無かったものとして数える。正しい内容は、あらためて足す。訂正した `test` が唯一の実測合格のときと、訂正した `pending` に公開範囲の拡大が書いてあったときは、足し直すまで不合格になる。
- 訂正できるのは `release`・`test`・`pending`・`approved`・`listed`・`exception`。取り込み・切替・取り下げは、ファイルを変えた操作の記録なので、訂正できない。
