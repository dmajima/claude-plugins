# 台帳の記録

台帳は `docs/releases/<名前>.json`。公開してよいかの判定は、台帳だけを正とする。進捗や手元の証跡と食い違うときも、台帳に合わせる。

## 1. 決まり

- 追記だけにする。既にある記録を直すと、検査が不合格にする。誤りは `correction` を足して訂正する。
- 手で書かず、`record` で足す。番号（`seq`）と日時は自動で付く。書式に合わない内容は書かれない。
- `imported`・`switched`・`withdrawn` は、それぞれの操作が書く。`record` では足せない。
- 秘密の値、個人情報、会話の全文、端末の絶対パスを書かない。利用者のホームのパスとメールアドレスは、検査が不合格にする。`by` には、公開してよい名前（リポジトリの置き場の利用者名など）を使う。

```sh
node "$TOOL" record --root "$ROOT" --name example --type <種類> --input <JSON のファイル> --apply
```

`--input -` なら標準入力から読む。JSON のファイルは作業フォルダに置き、コミットしない。

## 2. PR の前に書くもの

### 2.1 台帳を作る（`created`）

新しく作ったプラグインで、台帳がまだ無いときに、最初に 1 回だけ書く。`--input` は要らない。台帳が無い間は、実測が足りなくても検査が不合格にしない。

### 2.2 公開範囲の拡大（`pending`）

```sh
node "$TOOL" record --root "$ROOT" --name example --type pending --from-validate --base "$BASE_SHA" --reason "要約の依頼に応えるため" --apply
```

検査が見つけた増加を、そのまま書く。スキル、フックのイベントと対象、許可する道具、MCP の接続先、コマンド、役割定義の道具、制限の削除が当たる。
増えた項目が依頼に無いものなら、書かずに正本を直す。理由には、なぜ広げるかを書く。既に書かれていれば、何も足されない。

### 2.3 未実測か、制限のある掲載（`pending`）

Copilot CLI 版と標準版を実機で確かめずに出すときと、任意の機能を制限付きで出すときに、その PR で書く。

```json
{
  "reason": "Copilot CLI 版と標準版を、実機で確かめずに出す",
  "items": ["copilot/全ての機能（制限付き承認。未実測）", "portable/全ての機能（制限付き承認。未実測）"],
  "impact": "導入と起動を、Copilot CLI の実機で確かめていない",
  "alternative": "Claude Code か Codex で使う"
}
```

Claude Code と Codex の任意の機能を制限付きで出すときは、`items` に `<対象>/<機能の ID>`（例: `codex/hook:edit-advice`）を書く。検査は、この形と、`impact`・`alternative` があることを見る。

### 2.4 試験の結果（`test`）

```json
{
  "by": "example",
  "results": [
    {
      "id": "V100-09", "stage": "c", "subject": "example", "target": "codex", "feature": "skill:inspect",
      "host": "Codex", "hostVersion": "0.180.0", "surface": "CLI", "os": "windows", "route": "local-directory",
      "verdict": "pass", "observed": "導入し、inspect を起動して報告書ができた", "evidence": { "retention": "undecided" }
    }
  ]
}
```

- `stage` は、`a` が静的な検査、`b` が参照用の読込器、`c` が実機。掲載の条件に数えるのは `c` だけ。
- `os` と `surface` は、`adapter.json` の `os` と `host.surfaces` の値と同じ綴りにする。違うと、確かめた組み合わせに数えられない。
- `verdict` は [区分](release-conditions.md) の値。`pass` には `observed`、ほかには `reason` が要る。失敗した結果も残す。
- 試した配布物の版と tree SHA は、`record` が今の正本から求めて付ける。**試験したものと同じ内容の作業ツリーで動かす。** 別の内容で動かすと、試していない配布物の合格になる。
- 同じ組み合わせを試し直したときは、新しい記録を足す。後の結果が使われる。
- `evidence.retention` は、証跡の保存期間。決まっていなければ `undecided` と書く。
- 足した後に `sync-readme` を動かすと、ルートの README の「動作を確認した版」に出る。出るのは、今の配布物と同じ内容で試した結果だけ。

## 3. マージの後に書くもの

main を取り込んだ作業ツリーで、[同じ内容であること](release-conditions.md)（4 節）を確かめてから、次の順に足す。

| 順 | 種類 | 内容の例 |
|---|---|---|
| 1 | `approved` | `{ "approves": [2, 3], "by": "example", "merge": "#72" }`。`approves` は、マージで承認された承認待ちの番号 |
| 2 | `listed`（カタログごとに 1 件） | `{ "catalog": "codex", "version": "1.2.0", "merge": "#72" }` |
| 3 | `release` | `--input` が無くても、版・生成器・配布先ごとの tree SHA が入る。戻し先を残すなら `{ "recovery": { "commit": "<マージのコミット>", "tag": "example--v1.2.0" } }` |

- 標準版はカタログに載らないので、`listed` は書かない。`release` に tree SHA が残る。
- マージされていない項目を `approved` に入れない。一部だけ承認されたのなら、その番号だけを書く。
- この追記だけの変更には、承認待ちは要らない。次の変更の PR に含めてよい。

## 4. 例外と訂正

| 種類 | 使うとき | 内容の例 |
|---|---|---|
| `exception` | 安全上の修正と、悪意のある内容の除去を、実測より先に出したとき | `{ "reason": "<何を急いだか>", "version": "1.2.1", "due": "2027-01-10", "followUp": "必須の機能の実測を足す" }` |
| `correction` | 前の記録に誤りがあるとき | `{ "corrects": 5, "reason": "ホストの版の書き誤り。正しくは 0.180.0" }` |

`exception` に書いた版は、実測が無くても検査が通る。`due` までに実測し、`test` を足す。機能の追加や、急がない変更には使わない。
`correction` は、誤りがあったことの記録である。判定に使う結果を直すときは、正しい `test` も足す。
