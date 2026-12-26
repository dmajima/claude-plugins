# 生成と検査の手順

一組の正本から、標準版・Codex 版・Copilot CLI 版・Claude Code 版を作る。Node.js 24 以上を使う。
以下の `TOOL` は、この文書からの相対で [scaffold.mjs](../scripts/native/scaffold.mjs) の絶対パス、`ROOT` は利用者が指定した対象リポジトリのルート。
`--root` を省くと、今の作業ツリーのルートを使う。プラグインの導入先には出力しない。

## 1. 考え方

| 決まり | 内容 |
|---|---|
| 正本だけを直す | `sources/<名前>/` と `client-adapters/<対象>/<名前>/`。`distributions/` と `docs/maps/` は生成物なので、手で直さない |
| 既定はプレビュー | 書く操作は、計画を示すだけで終わる。依頼の範囲を確かめてから、同じ引数に `--apply` を足す |
| まとめて書く | 計画の後に変わったファイルがあれば止まる。途中で失敗したら、自分の変更だけを戻す |
| 作成・掲載・公開は別 | 生成、カタログへの登録、外部への公開は、別の操作として、それぞれ頼まれたときだけ行う |

終了コードは、0 が合格、1 が不合格か失敗、2 が未検査あり。`--json` を付けると、理由コードつきの JSON を返す。置き場の決まりは [構造規約](policies/conventions-structure.md)。

## 2. 作る・足す

```sh
node "$TOOL" create --root "$ROOT" --name example --skill inspect --author "Example" --description "仕様書を確認する"
node "$TOOL" add-skill --root "$ROOT" --name example --skill summarize --description "結果を要約する"
node "$TOOL" add-hook --root "$ROOT" --name example --feature edit-advice --kind advice --target claude-code,codex --event "claude-code/PreToolUse:Edit|Write" --event "codex/PreToolUse:apply_patch" --description "編集の対象を知らせる"
```

| 操作 | すること |
|---|---|
| `create` | 正本、評価例、配布の設定を作る。既定の配布先は Claude Code・Codex と標準版。Copilot CLI は `--target` に書いたときだけ加える。作者と目的が不明なら、先に利用者に確かめる。前にあったプラグインの台帳が残っている名前は使えない |
| `add-skill`・`add-mcp` | 正本に足し、全ての配布先を必須か未対応に分類する。公開の範囲が増えるので、台帳の承認待ちに書く |
| `add-hook` | 配布先・機能 ID・種類（助言 `advice`、文脈の追加 `context`、守り `guard`、開始と終了 `lifecycle`）・イベントが必須。標準版には出せない。Copilot CLI には守りを出せない。2 つ目からは、雛形のままの `run.mjs` に読み込みも足す。手を入れた `run.mjs` では、足す行が注意に出る |
| `add-agent`・`add-command` | 役割定義の本文は正本に、付与情報とコマンドは Claude Code のアダプターに足す |

改行の設定（`.gitattributes` の `* text=auto eol=lf`）が無いと知らせが出る。足してコミットしておかないと、Windows で取り出した人の検査が `TEXT_NEWLINE` で落ちる。
雛形には、具体的な入力・処理・出力・完了と停止の条件を書き足す。旧構成の引数も使える（`--host claude` は `claude-code`、`--host codex` は `codex`、`--host both` はその両方）。

## 3. 生成する・確かめる

```sh
node "$TOOL" build --root "$ROOT" --name example --apply
node "$TOOL" validate --root "$ROOT" --name example --base "$BASE_SHA"
```

`BASE_SHA` は、比べる相手のコミット。公開の枝（main）との分かれ目を使う。`--base` を省くと、`origin/main` か `main` との分かれ目を自分で求める。`build` は、正本に誤りがあれば何も書かない。`validate` は次を別々に判定する。

| 区分 | 見ること |
|---|---|
| 規格 | Agent Plugins v1.0.0 の Schema、Skill と MCP の書式 |
| リリース条件 | 版・説明・作者名・ライセンス、第三者の資料の台帳（規格の違反とは分ける） |
| 配置・意味・固有形式 | 置いてよいもの、分類の漏れ、リンク切れ、SKILL.md の本文に残ったホスト固有の語、ホストごとの登録の形 |
| 安全 | 見えない文字、SKILL.md の本文で Claude Code が置換・実行する形、秘密値、記録に入った個人の値 |
| 生成差分 | 再生成した結果と、パス・内容・mode が一致すること |
| 版・公開範囲・台帳 | 比較の基準（`--base`。省くと公開の枝との分かれ目）からの変化。基準が取れなければ未検査になる。CI では失敗として扱う |
| 証跡 | 必須機能の実測。掲載していなければ、足りないことを「未実測あり」と示すだけで、終了コードは変わらない。掲載していれば、同じ内容での合格が要る |

`version` は、配布物の内容が変わったら上げる（[版の決まり](policies/versioning.md)）。カタログとルートの README は `validate` では見ない。8 節の `check.mjs` が見る。
Git が無視するファイルは、正本の中にあっても配布物に入らず、`SOURCE_IGNORED` の警告が出る。配るものなら、除外の設定から外す。

### 3.1 掲載しているプラグインを直すとき

配布物の内容が変わると、前の内容での実測は使えない。同じ内容かどうかは、配布物の tree SHA で決まる。
Claude Code か Codex のカタログに載せているプラグインでは、新しい内容の実測合格を台帳に書くまで、`validate` と `check.mjs` が `EVIDENCE_REQUIRED` で不合格になる。次の順に進める。

1. 正本を直し、版を上げて、`build` する。
2. `validate` を動かし、`EVIDENCE_REQUIRED` のほかの不合格を無くす。
3. 候補の配布物を、実機で試す。要る組み合わせは [公開の条件](../skills/marketplace-publish/references/release-conditions.md) の 2.1 節。
4. 結果を `record --type test` で台帳に足す（[台帳の記録](../skills/marketplace-publish/references/ledger-records.md) の 2.4 節）。
5. `sync-readme` で、ルートの README の版と、対応する版の表をそろえる。
6. `validate` と `check.mjs` に合格させる。

取り込み済みで切替の前のプラグインは、まだ旧構成を配っているので、これに当たらない。
実機で試せないときは、2 で止め、「実測が残っているので、検査は不合格のまま」と伝える。検査を通すために、試していない結果を書いたり、掲載を外したりしない。
待てない修正（脆弱性の修正と、悪意のある内容の除去）だけは、期限を決めて実測を後に回せる（[止める・回復する手順](../skills/marketplace-publish/references/stop-and-recover.md) の 4 節）。

## 4. ホスト固有の内容

`client-adapters/<対象>/<名前>/` に置く。書き方の対応は [生成先ごとの表記](notation.md)。

- `adapter.json`: OS、ホストの最低対応版、要るランタイム、掲載先、表示情報の上書き
- `readme.md`: 導入手順と制限。`host.md`: ホスト固有の手順（全ての配布先に置き、無ければその旨を書く）
- `hooks.json`: 機能 ID ごとの登録。command・shell・失敗のときの扱いは、種類から生成器が決めるので書かない
- `run.mjs`: フックの入口。共通処理は `core/scripts/` に置き、入口は入出力の変換だけを行う
- `skills/<Skill>.json`・`agents/<役割>.json`: frontmatter に重ねる項目

Skill に制限（直接起動させない `internal`、モデルに起動させない `manual`、道具の禁止 `deny-tools`）を付けるときは、`targets.json` の `restrictions` に宣言する。表せない配布先では未対応に分類する。

## 5. MCP を Claude Code 版へ変換する決まり

| 標準の定義 | Claude Code 版 |
|---|---|
| `stdio` | そのまま。`${PLUGIN_ROOT}`・`${PLUGIN_DATA}` は Claude Code の変数に変え、同じ名前の環境変数でサーバーに渡す |
| `streamable-http` | `http` |
| `sse`、`./` で始まる `command` | 使わない（生成エラー） |
| 既定（`${PLUGIN_ROOT}`）と違う `cwd`、ほかの `${…}` | 実測するまで使わない（生成エラー） |

同梱するサーバーは MCP 2026-07-28 版だけに対応させ、外部の命令を起動しない。

## 6. 掲載する・外す

```sh
node "$TOOL" register --root "$ROOT" --name example --target claude-code,codex --marketplace example
node "$TOOL" unregister --root "$ROOT" --name example --target codex
```

どちらも配布先の指定が必須。対象のカタログと、ルートの README の対応する行と、対応する版の表だけを変える。ほかのプラグインが依存していれば、外さずに止まる。台帳に掲載の記録があるものは `unregister` では外せず、`withdraw` を使う。`sync-readme` は、版と、配布先ごとの対応する版の表をそろえる。カタログに版は書かない。

## 7. 旧構成からの移行

旧構成（`plugins/<名前>/`）のプラグインには、作成の操作を使わない。`import`・`switch`・`withdraw`・`record` を、[restructure-toolkit](../skills/restructure-toolkit/SKILL.md) の手順に沿って使う。

## 8. リポジトリ全体の検査

```sh
node "$CHECK" --root "$ROOT" --base "$BASE_SHA"
```

`CHECK` は [check.mjs](../scripts/native/check.mjs) の絶対パス。新旧の構成が混在していても、プラグインごとの状態に合わせて、カタログの参照先、ルートの README、版、凍結した旧構成を確かめる。

静的な検査で分かるのは、配布物の形までである。導入・起動・通知の到達は、実機で確かめて台帳に残す。確かめていないものを、合格に含めない。

### 8.1 途中で止まった操作を片付ける

強制終了の後は、`node "$TOOL" recover --root "$ROOT"` で残った変更を確かめ、`--apply` で戻す。

- 後からほかの人が変えたファイルは残し、ほかを戻したうえで、終了コード 1 で終わる。残っている間は、書く操作が全て止まる。
- 残ったファイルが今の内容のままでよいと確かめたら、`--accept-current --apply` で片付ける。前の内容に戻すなら、戻してから `recover --apply` をやり直す。
- 全て書き終えていた操作は、何も戻さずに、作業の跡だけを片付ける。
- 前の操作が動いていないことを確かめられないロックには、利用者が確かめた場合だけ `--confirmed` を付ける。WSL と Windows のように、プロセスの番号が通じない所の操作も、これに当たる。
- 同時に動かした `recover` は、1 つだけが進み、ほかは何もせずに止まる。止まったら、もう一度状態を確かめる。
- `--apply` を付けた操作は、読み始める前と、書く前の 2 回、ほかの操作が動いていないことと、読んだものが変わっていないことを確かめる。`LOCKED`・`JOURNAL_PENDING`・`PLAN_CONFLICT` で止まったら、片付けてから、もう一度動かす。
