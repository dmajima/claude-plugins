# プラグインのフック

新構成のプラグイン（`sources/<名前>/targets.json` がある）に、フックを足す・直す手順。
イベントの選び方は [イベントとホストの違い](hook-events.md)、守りの条件は [守りのフック](guard-hooks.md)、確かめ方は [発火と到達の確かめ方](verification.md) にある。

## 1. ファイルの分担

```mermaid
flowchart LR
    H["ホストのイベント"] --> L["ランチャー"]
    L --> R["run.mjs（入力の変換）"]
    R --> M["共通処理（判定）"]
    C["手動の検査・CI"] --> M
    M --> R2["run.mjs（結果の返し方）"]
    R2 --> N["モデル・利用者・拒否"]
```

| ファイル | 書くこと | 書かないこと |
|---|---|---|
| `core/scripts/<業務>/`（`add-hook` は `scripts/hooks/<機能>.mjs` に作る） | 共通処理。判定と、モデルに渡す固定文 | ホストの入出力の形式 |
| `core/features.json` | 機能の種類、共通処理の場所、ほかに要るファイル、使う共有スクリプト、守りの目印 | イベント、どの配布先に出すか |
| `client-adapters/<対象>/<名前>/hooks.json` | 機能ごとの、イベント・matcher・打ち切りの秒数 | 起動の行、シェル、失敗したときの扱い |
| `client-adapters/<対象>/<名前>/run.mjs` | 入力をホストの形式から共通処理の形へ変え、結果をホストの形式で返す | 判定 |
| `sources/<名前>/targets.json` | 配布先ごとの必須・任意・未対応（理由が必須） | 登録の内容 |

機能 ID は、どのファイルでも同じ綴りにする。どの配布先に出すかは `targets.json` だけで決まり、登録があっても、未対応に分類した配布先には出ない。

## 2. 足す

`TOOL` と `ROOT` の決め方は [生成の手順](../../../references/native.md) にある。

```sh
node "$TOOL" add-hook --root "$ROOT" --name example --feature edit-advice --kind advice --target claude-code,codex --event "claude-code/PreToolUse:Edit|Write|NotebookEdit" --event "codex/PreToolUse:apply_patch" --description "編集の対象を知らせる"
```

`--event` は `[配布先/]イベント[:matcher]` の形で、いくつでも書ける。道具の名前はホストで違うので、matcher を書くときは配布先を付けて分ける。配布先を付けないものは、`--target` に書いた全ての配布先に同じ値で入る。

種類によって、登録できるイベントが違う。合わないイベントでは、`add-hook` が断る。

| 種類 | イベント |
|---|---|
| 助言 | どれでも |
| 文脈の追加 | `SessionStart`・`UserPromptSubmit`。雛形は、利用者の入力か、セッションの始まり方を読む |
| 守り | `PreToolUse`・`PermissionRequest`・`UserPromptSubmit` |
| 開始と終了 | `SessionStart`・`SessionEnd`・`Setup`・`PreCompact`・`PostCompact`。雛形は、始まり方か、終わる理由を読む |

プレビューを確かめて `--apply` を足すと、機能の定義、共通処理と入口の雛形、登録、分類ができる。判定はまだ無く、雛形は `error`（`NOT_IMPLEMENTED`）を返す。助言は未検査と知らせ、守りは対象を全て止めるので、続けて次を直す。

| 直すもの | 内容 |
|---|---|
| 共通処理 | 判定と、知らせる固定文を書く |
| `run.mjs` の `edited` | 雛形は、編集の道具（Claude Code の `Edit`・`Write`・`NotebookEdit`、Codex の `apply_patch`）から対象のパスを取り出す。ほかの道具から対象を決める助言では、取り出し方を足す |
| `run.mjs` の `features` の表 | 入口は配布先に 1 つで、機能ごとに、共通処理の読み込みと、自分で終える上限（`limitMs`）を書く。雛形のままなら、2 つ目からの機能も `add-hook` が足す。書き方を変えてあれば知らせが出るので、自分で足す |
| `targets.json` の理由 | `--target` に書かなかった配布先は未対応になる。入った理由を、実際の理由に直す |

雛形の入口は、Claude Code と Codex の入力を読む。Copilot CLI は項目の綴りと返し方が違うので、実測した形に合わせて書き直す。直すまでは、調べずに通す。

共有スクリプトのランチャー（`sources/_shared/launch/`）は、リポジトリに無ければ一緒に置かれる。中身が違うと知らせが出たら、上書きせずに見比べる。

## 3. 定義と登録

`features.json` の項目。

| 項目 | 必須 | 内容 |
|---|---|---|
| `kind` | 必須 | `advice`・`context`・`guard`・`lifecycle` |
| `summary` | 必須 | 何をするかを 1 文で |
| `module` | 必須 | 共通処理の場所（`core/` からの相対） |
| `requires` | 任意 | 共通処理がほかに読むファイル |
| `shared` | 任意 | この機能だけが使う共有スクリプト。機能を出す配布先にだけ複製される |
| `markers`・`markerBase` | 守りは必須 | [守りのフック](guard-hooks.md) の 2 節 |

`hooks.json` は、機能 ID の下に、イベントごとの登録を書く。登録に書ける項目は次のとおりで、これ以外は不合格になる。

| 対象 | 登録の形 | 書ける項目 |
|---|---|---|
| `claude-code` | `matcher` と `hooks` の組 | `type`・`timeout`・`statusMessage` |
| `codex` | 同じ | `type`・`timeout`・`statusMessage`・`additionalContextLimit` |
| `copilot` | イベントの直下に並べる | `type`・`timeoutSec`・`matcher` |

`type` は `command` だけ。打ち切りの秒数は必ず書く。1 つの機能を、同じイベントと matcher で 2 回登録しない。

## 4. 共通処理

モジュールは、判定をする `run(入力)` と、結果から知らせる文を作る `message(結果)` を公開する。`message` が使われるのは、助言の `finding`・`error` と、守りが止めるとき。

入力と結果の形は、種類ごとに決まっている。正は [hook-input.schema.json](../../../scripts/native/schemas/toolkit/hook-input.schema.json) と [hook-result.schema.json](../../../scripts/native/schemas/toolkit/hook-result.schema.json) で、種類と同じ名前の定義に従う。Schema に無い項目は足さない。

### 4.1 入力

どの種類にも、書式の版 `formatVersion`、機能 ID `feature`、締め切りの時刻 `until`（1970 年からのミリ秒）が入る。残りは、種類ごとに判定に使う項目だけにする。任意の項目は、判定に使う機能だけが渡す。

| 種類 | 項目 |
|---|---|
| 助言 | `worktree`（対象の作業ツリーのルート）と `paths`（ルートからの相対。空なら絞らない）。変更を比べるなら `compare` と、任意で基準のコミット `base`。道具の呼び出しそのものを調べる助言では、代わりに `event`・`cwd`・`tool`・`input` と、任意で `session` |
| 文脈の追加 | `event`・`cwd` と、`prompt`（利用者の入力）か `source`（セッションの始まり方）。任意で `session` |
| 守り | `event`・`cwd` と、`tool`・`input`（道具の名前と入力）。利用者の入力を調べるイベントでは、代わりに `prompt`。任意で `session`・`call`・`agent`・`mode`（呼び出しの ID、呼び出した担当、許可の求め方） |
| 開始と終了 | `event`・`cwd` と、`source` か `reason`（終わる理由か、会話を圧縮するきっかけ）。道具の後の記録（`PostToolUse`）では、代わりに `tool`・`input`・`response`。任意で `session`・`call`・`transcript`（会話の記録の場所。中は読まない） |

```json
{ "formatVersion": 1, "feature": "edit-advice", "worktree": "C:/work/repo", "paths": ["sources/example/core/plugin.json"], "until": 1798251600000 }
{ "formatVersion": 1, "feature": "network-advice", "event": "PreToolUse", "cwd": "C:/work/repo", "tool": "Bash", "input": { "command": "curl https://example.com" }, "until": 1798251600000 }
{ "formatVersion": 1, "feature": "start-context", "event": "SessionStart", "cwd": "C:/work/repo", "source": "startup", "until": 1798251600000 }
{ "formatVersion": 1, "feature": "write-guard", "event": "PreToolUse", "cwd": "C:/work/repo", "tool": "Bash", "input": { "command": "git push" }, "until": 1798251600000 }
{ "formatVersion": 1, "feature": "session-cleanup", "event": "SessionEnd", "cwd": "C:/work/repo", "reason": "other", "until": 1798251600000 }
```

### 4.2 結果

```json
{ "formatVersion": 1, "feature": "edit-advice", "status": "finding", "reasons": [{ "code": "WATCHED_FILE", "count": 2 }], "count": 2, "skills": ["inspect"], "detail": ["利用者にだけ見せる詳細"] }
{ "formatVersion": 1, "feature": "start-context", "status": "context", "reasons": [], "count": 1, "skills": [], "detail": [], "context": "[example:start-context] モデルに渡す文" }
{ "formatVersion": 1, "feature": "write-guard", "status": "deny", "reasons": [{ "code": "OUT_OF_SCOPE", "count": 1 }], "count": 1, "skills": [], "detail": [] }
```

| 項目 | 決まり |
|---|---|
| `status` | 種類ごとの値（SKILL.md の手順 2）。対象外・依存の不足・情報の不足は `skipped`、途中の失敗は `error` に分ける |
| `reasons` | 理由コードと件数。`finding`・`skipped`・`deny`・`error` では必ず書く。コードの一覧は 1 つのファイルに固定する |
| `count` | 件数の合計 |
| `skills` | 勧めるスキルの名前 |
| `detail` | パスや版などの詳細。利用者にだけ見せ、モデルへ渡さない。秘密らしい名前は伏せ、10 件まで、1 件 200 文字までにする |
| `context` | 文脈の追加で、`status` が `context` のときだけ書く。モデルに渡す文 |

### 4.3 守ること

- **対象の作業ツリー**　入口が、入力の `cwd` と、道具の入力にあるパスから Git のルートを求めて渡す。相対パスは `cwd` を基準に解決する。ルートの外、Git の外、1 つに決められないときは、共通処理を呼ばずに未検査とする。守りで対象の確定が要るのに決められなければ、`error` を返して止める。
- **Git を呼ぶとき**　呼び出しを 1 つのモジュールに集める。`GIT_` で始まる環境変数を外し、対象は `-C` で渡す。先に、対象の作業ツリーに合わせて PATH を絞り直す（`entry.mjs` の `narrowPath`）。
- **道具の入力**　字句として読むだけにする。命令を、解釈するために実行しない。
- **手動の検査と CI**　同じ共通処理を、フックを通さずにも呼べるようにする。フックが動かない環境でも、同じ判定ができる。

## 5. 入口（run.mjs）

入口は、共有スクリプトの `entry.mjs` にある `serve` を呼ぶ。入力の読み取り、時間切れ、例外、終了コードは `serve` が受け持つので、入口には変換と返し方だけを書く。

- 項目が足りない入力は、`HookFailure('INPUT_INVALID')` を投げて共通処理に渡さない。守りは止まり、ほかは通る。
- 共通処理は、try の中で動的に読み込む。入口の部品（`entry.mjs`）を読み込めなければ、標準出力に何も書かずに 91 で終える。ランチャーが、理由を添えて、守りなら 2、ほかなら 0 に直す。
- 守りは、通すときに 90 で終える（`serve` が行う）。0 で終わると、ランチャーは、判定せずに終わったものとみなして止める。
- 読み込むパスは、配布物の中での相対にする。Claude Code は `../scripts/…`、Codex と Copilot CLI は `../../scripts/…`。
- 自分で終える上限（`limitMs`）は、機能ごとに、登録した打ち切りの秒数より短くする。雛形は 3 秒短い（最短で 1 秒）。`hooks.json` の秒数を直したら、表の値も直す。短くなっていなければ、`validate` が `HOOK_LIMIT` で知らせる。
- 作業ディレクトリは、ランチャーの場所になる。対象の場所は、入力の `cwd` から取る。
- 正本の木には `scripts/_shared/` が無いので、入口は生成した配布物で動かす。

| 伝えたいこと | 返し方 |
|---|---|
| モデルに知らせる | `hookSpecificOutput` に、イベントの名前と `additionalContext` を入れた JSON |
| 利用者に知らせる | `systemMessage` を入れた JSON |
| 守りが止める | `serve` に `{ block: 理由 }` を返す。理由は標準エラー出力に出て、終了コードは 2 になる |
| 知らせることが無い | `serve` に空の文字列を返す。守りでは、通すことになる |
| 調べていない、または失敗した（守りのほか） | `serve` に `{ skip: 理由コード }` を返す。理由は標準エラー出力に残り、終了コードは 0 になる |

助言の失敗は、届く経路でも `[<プラグイン>:<機能>] 未検査（<理由コード>）` の形で知らせる。入力を読めなかったときは、宛先が決まらないので、標準エラー出力にだけ残る。文脈の追加では、失敗したら何も足さない。
プラグインの名前は、ランチャーが環境変数 `LAUNCH_LABEL`（`<プラグイン>:<機能>`）で渡す。
`additionalContext` は、応答の終わり（`Stop`・`SubagentStop`）では続きを求めたことになる。雛形は、モデルに渡せるイベントのほかでは利用者に知らせる。

## 6. 宛先と文面

1. 宛先を、モデルか利用者のどちらかに決める。編集の案内のように次の行動に関わるものはモデル、応答の後に人が見て判断するものは利用者にする。
2. モデルに渡すのは、固定文・理由コード・件数・スキルの名前だけにする。パス、ファイル名、Git の出力、開いたプロジェクトの文章は入れない。そこに書かれた文が、指示として働くのを防ぐため。文脈の追加で渡す文も、プラグインに同梱したものに限る。
3. 固定文は、命令ではなく事実を述べる。先頭に `[<プラグイン>:<機能>]` を付け、届いたことを後で確かめられるようにする。
4. 道具を使う直前の知らせも、モデルが読むのは、その道具が動いた後になる（Claude Code では、道具の結果の隣に入る）。「編集する前に」ではなく、直後の対応につながる事実を書く。
5. 終了コード 0 の標準エラー出力を、通知に使わない。Claude Code では誰にも届かない。

例: `[example:edit-advice] 編集の対象に、配布前の検査の対象が含まれる（WATCHED_FILE 2 件）。対応するスキルは inspect。`

## 7. ランチャー

生成器は、種類・入口・機能 ID・イベントを渡してランチャーを起こす行と、ランチャーの読む一覧（入口と同じフォルダの `launch.txt`。プラグインの名前と目印）を書く。手で書かない。決定の全体は [ADR-105](../../../references/architecture/decisions-101-108.md) にある。

| 引数 | 内容 |
|---|---|
| 1 | 種類。`advice`・`context`・`lifecycle`・`guard` |
| 2 | 入口の絶対パス |
| 3 | 機能 ID |
| 4 | イベント。一覧の目印の組を選ぶのと、利用者に知らせるかを決めるのに使う |

ランチャーは、PATH から、相対の項目と、開いたリポジトリの中の項目を除いてから入口を起こす。利用者のホームそのものは、開いた場所であっても除かない。除く前の並びが要るときは、`entry.mjs` の `originalPath` で読む。

| 終わり方 | 守り | ほかの種類 |
|---|---|---|
| 入口が 90 で終わった | 0（通す） | 0。理由を標準エラー出力に残す |
| 入口が 2 で終わった | 2（止める） | 同じ |
| 入口が 0 で終わった | 2。判定せずに終わったものとみなす | 0 |
| `node` が無い、入口が無い、入口がほかの値で終わった | 2 | 0。理由を標準エラー出力に残す |
| 一覧に目印があるが、端末に 1 つも無い | 0。`node` も起こさない | 同じ |

止めた理由は `[<プラグイン>:<機能 ID>] blocked: <理由コード> <直し方>`、通した理由は `[<プラグイン>:<機能 ID>] not checked: <理由コード>` の形で出る。
`node` が無いか古いことと、配布物のファイルが無いことは、`SessionStart` に登録した機能（守りのほか）でだけ、直し方を添えて、利用者の画面にも出る。このイベントでは、`failed` の文の代わりに出る。`Stop` では、応答のたびに繰り返さないよう、どちらの文も出さない。`SessionStart` に登録の無いプラグインでは、動いていないことが伝わらない。始まりに、ほかの機能の処理を読み込めることだけを確かめる機能（開始と終了）を足すか、README の動作要件に確認の仕方を書く。

## 8. 生成と公開範囲

```sh
node "$TOOL" build --root "$ROOT" --name example --apply
node "$TOOL" validate --root "$ROOT" --name example
node "$TOOL" record --root "$ROOT" --name example --type pending --from-validate --reason "編集の案内を足す" --apply
```

先に `core/plugin.json` の版を上げる。イベントと matcher が増えると、公開範囲の拡大として `SCOPE_UNDECLARED` が出る。増えた項目と理由を利用者に示してから、承認待ちに書く。承認は、利用者本人のマージで成立する。
フックを足すと Node.js 24 以上が動作要件に加わる。`adapter.json` の `runtimes` と、`readme.md` の承認の手順（Codex は導入と更新のたびに承認が要る）を合わせる。
