# project-harness の移行の記録（4.5.3 → 5.0.0）

旧構成（main の `plugins/project-harness`）から変えたことと、旧い試験の行き先。使い方は、[正本の README](../../../sources/project-harness/core/README.md) にある。

## 1. 動作の差

| 項目 | 旧構成（4.5.3） | 新構成（5.0.0） | 扱い |
|---|---|---|---|
| 配布先 | Claude Code・Codex | 加えて Copilot CLI・標準版（Skill 7 件ずつ。フックは無い） | 承認待ちに記載 |
| Skill・コマンド | 7・3 | 同じ。コマンドの引数も同じ | 差なし |
| スクリプトの置き場 | `references/scripts/`、撮影は `skills/mock-capture/references/scripts/capture/` | `scripts/`、`skills/mock-capture/scripts/capture/` | 場所の変更。手順書やスクリプトから直接呼んでいた利用者は、直しが要る |
| 作業領域が未除外のとき（ハーネス） | `check`・`changes` は終了コード 1。`init` は行を足す計画を出し、断る方法が無い | どれも続ける。未除外のときだけ、結果に `ignored: false` が付く。`init` に `--gitignore add`・`skip` を足した（既定で足す計画を出す条件は、下の行） | 動作の変更（ADR-108） |
| 同（設計の版） | `status`・`snapshot`・`verify` の全てが終了コード 1 | 続ける。未除外のときだけ `ignored: false` | 動作の変更（ADR-108） |
| 同（撮影環境） | `setup`・`teardown`・`verify` が止まり、撮影も終了コード 2 | 続ける。`verify` は `ignored: false`、構築のプレビューは先頭に 1 行で知らせる。尋ねるのは Skill | 動作の変更（ADR-108） |
| 同（旧配置の比較） | 保留（終了コード 1） | 続ける。`notes` に `Not ignored by Git: <フォルダ>` | 動作の変更（ADR-108） |
| 旧配置の比較での「未コミットの変更」 | 未除外の `.agent/.local/`・`.claude/.local/` の中身も数えて止まる | この 2 つの中身は数えない。ほかの未追跡・変更は、今までどおり止まる | 動作の変更。停-40 のとおり続けるには、これも要った |
| 案件の Git の設定が `status.showUntrackedFiles=no` のときの、旧配置の比較 | 未追跡のファイルを見落として続ける | 未追跡のファイルも数えて止まる | 動作の変更（安全のため） |
| 除外されている案件での、上の 4 つの出力 | — | 旧版と同じ（項目は増えない） | 差なし |
| 一部だけ除外を取り消した案件（`/.agent/.local/*` と `!/.agent/.local/work/` など） | 「除外されている」とみなす。ハーネスの検査は、ルートの `.gitignore` の行の文字列も見る | これから書くフォルダと、その中に書くファイルを尋ね、全てが除外されていなければ、未除外として伝える | 動作の変更（共有の部品と同じ考え方） |
| `.gitignore` に、空白だけの行か CRLF の空行がある案件 | ハーネスの検査と旧配置の比較は、行の文字列で未除外を見つける。設計の版と撮影環境は、見落とす | どれも、未除外として伝える | 設計の版と撮影環境は、動作の変更（誤りの修正） |
| `init` が `.gitignore` に行を足す計画を出す条件 | 同じ行が無ければ、いつも出す | 案件の `.gitignore`（ルートか `.agent/`）が、`.agent/.local` のような別の書き方で除外していれば、出さない。`.git/info/exclude`、利用者の全体の設定、`.agent/.local/.gitignore` だけで除外しているときは、旧版と同じに出す（骨格は Git で共有するが、これらはほかの人の複製に届かない）。`--gitignore add` を付ければ、同じ行が無いかぎり足す | 動作の変更（レビューの 9、2 回目の 6、3 回目の 1） |
| 未除外のとき、利用者に尋ねる場面 | 尋ねずに止まる | 何かを書く依頼だけ、書く前に 1 回尋ねる。読むだけの依頼（`check`・`changes`・`status`・`verify` だけ）では、尋ねずに 1 行で伝える。非対話では尋ねない | 動作の変更 |
| 索引を読み切れない複製（sparse index で、まとめた木が足りない）での、追跡済みの確認（`harness.mjs`・`legacy-preview.mjs`） | git は誤りを書いて 0 で終わるので、「追跡済みは無い」とみなす | 誤りの行があれば、答えとして扱わずに止まる。見分けるために、git の文は英語で受け取る | 動作の変更（安全のため。共有の部品の `13fc9b4b` と同じ考え方） |
| 旧配置の比較を、所有者の違うリポジトリで動かす | 信頼（`safe.directory`）を環境変数で渡されていても止まる | 環境変数で渡された信頼だけを引き継いで動く。ほかの `GIT_` の変数と、利用者の Git の設定・全体の除外ファイルは、今までどおり使わない | 動作の変更 |
| Git の外での、ハーネスの作成と仕様の先行作成 | `git init` を断ると中断。非対話では、尋ねずに中断 | `git init` を断られても、非対話でも、文書を作る（非対話でも `git init` はしない）。同期の基準・鮮度の検査・画面の登録は行えない | 動作の変更（利用者の決定） |
| コミットの無いリポジトリでの、コードからのハーネスの作成（`harness-init`） | 中断 | 解析の前に、最初のコミットを先にするかを 1 回だけ尋ねる。しなくても、非対話でも、文書を作る（同期の基準は作らない） | 動作の変更（利用者の決定） |
| Git の外・コミットの無いリポジトリでの、変更の反映（`harness-update`） | 中断 | 差分の反映と基準の更新だけを行わない。全量監査（`--full`）は行える | 動作の変更（利用者の決定） |
| どのブランチにも残らないコミットの上（プルリクエストの検査用の取り出しなど）での、同期の基準 | 書く・進める。文書をブランチに入れた後で、検査が止まる | 書かない・進めない。文書だけを作るか直す | 動作の変更（レビューの指摘） |
| 作業 ID を採れない場所での、配置の準備とモックの作成（`local-design`・`bridge-mock`） | 進捗が無いので止まる | 作業 ID 無しで行う。版の操作と撮影は、作業フォルダを使うので行えない | 動作の変更（利用者の決定） |
| Node.js を使えない環境 | スクリプトを使う所で止まる | 文書・モックの作成と、変更の反映（Git の命令の一覧による。基準は進めない）を行う | 動作の変更（利用者の決定） |
| 作業 ID と進捗 | 同梱の `work.mjs` | 共有の `scripts/_shared/work/work.mjs`。書式は互換で、新旧を混ぜて続けられる | 置き換え |
| 　`--apply` | そのまま書ける | `--owner <ホスト:短い名前>` が必須 | 引数の変更 |
| 　失敗したとき | 標準エラー出力に英文 | 標準出力の JSON に `reason`（理由コード）と `message` | 形の変更 |
| 　日付 | 端末の日付 | `.agent/project.md` のタイムゾーンの行、無ければ日本時間 | 動作の変更（ADR-108） |
| 　文の長さ | 制限なし | `--goal`・`--done`・`--next`・`--decision` は 1 つ 1,000 文字まで | 動作の変更 |
| 　秘密値 | 検査しない | 鍵やトークンの形の値があれば、書かずに止まる | 動作の変更 |
| 　経路の途中に別の Git リポジトリ（`.git`）がある | 続ける | 止まる（`NESTED_REPOSITORY`） | 動作の変更（安全のため） |
| 　`progress.md` が 1 MiB を超える | 続ける | 止まる（`FILE_TOO_LARGE`） | 動作の変更（安全のため） |
| 　未除外 | どの操作も終了コード 1 | 続ける。答えを `--gitignore add`・`skip` で渡すと、進捗に残る | 動作の変更（ADR-108） |
| 　増えた操作 | — | `list`・`unlock`・`settings`、`update` の `--decision` | 追加 |
| 　旧 `work.mjs` にしか無い機能 | — | 見つかっていない（引数・状態・リンクのエンコード・旧書式の読み取り・競合の下書きを、1 つずつ照らした） | 差なし |
| 進捗を更新する手順が無い案件での、手での排他と置換（`local-design.md`） | 手順の文がある | 消した。共有のスクリプトがいつも同梱されるため | 手順の変更 |
| 開始時の通知の入口 | Bash（`freshness_check.sh`・`codex_freshness.sh`）から Node.js を 2 回起こす | Node.js だけ | 動作要件の変更（フックに Bash が要らない。Windows の Claude Code 版は、ホストが Git Bash を使う） |
| 　文面 | 先頭が `[project-harness]` | 先頭が `[project-harness:sync-notice]`。ほかは同じ | 文面の変更 |
| 　出力の `continue`・`suppressOutput` | 付ける | 付けない（既定と同じ値なので、動作は変わらない） | 形の変更 |
| 　何も出さなかった理由 | 環境変数 `PROJECT_HARNESS_DEBUG` を付けたときだけ | いつも、理由コードを標準エラー出力に残す。環境変数は使わない | 動作の変更 |
| 　時間の上限 | 数える処理だけで 10 秒 | 全体で 12 秒 | 動作の変更 |
| 　ハーネスの無い案件 | Git のルートを git に尋ねてから、状態のファイルを見る | 一番近い `.git` の階層に状態のファイルがあるかを先に見て、無ければ、git を起こさずに終える。ハーネスのある案件の中のサブモジュールなど（`.git` がファイル）でも同じ。理由コードは同じ | 動作の変更（レビューの 3、2 回目の 1） |
| 　ハーネスのある案件の中の、`.git` が空のフォルダか切れたリンクの場所 | git がその `.git` を飛ばすので、外側のハーネスを知らせる | 何も出さない（`HARNESS_MISSING`） | 動作の変更（上の行の結果。起こりにくい配置） |
| 　`.sync-state.json` が 1 MiB を超える | 読んで知らせる | 読まずに、何も出さない（`STATE_INVALID`） | 動作の変更（安全のため） |
| 　Git の変数と設定 | 起動したときの環境のまま | `GIT_*` と `XDG_CONFIG_HOME` を外し、設定は OS のアカウントのホームから読む | 動作の変更 |
| ランタイムの最低版 | Node.js 22、Git 2.30、Bash（版の記載なし）、Python 3.12〜3.14 | Node.js 24、Git 2.30、Bash 4、Python 3.12〜3.14 | 動作要件の変更。手順書の値（Git 2.26、Python 3.11）と違うのは、旧 README の下限と、撮影環境の依存が 3.12〜3.14 に限るため |
| 起動の書き方、`claude -p`・`codex exec`、Bash の `timeout`、質問の方法 | 本文に 2 ホスト分を並べる | 4 つの `references/host.md` と導入手順 | 文面の変更 |
| README | 2 ホストの説明を 1 つに書く | 配布先ごとに分けた。順は `readme-policy.md` の 3 節。`design-bridge` の取り除き方と、前の版への戻し方は、Claude Code 版と Codex 版の導入手順にある。同じ作業ツリーを別のホストで開くと `.agent/.local/` が読まれることを足した | 文面の変更 |

撮影環境の置き場と台帳、保存した版の書式、画面の台帳、同期基準の書式は同じ。描画するプログラム（`capture.py`）、依存（`requirements.txt`）、照合値（`browsers.json`）、入口のシェル 3 本は、旧版と 1 バイトも違わない（改行を除く）。

### フック

| 機能 ID | 種類 | イベントと matcher | 秒数 | 宛先 | 失敗したとき | 要るランタイム |
|---|---|---|---|---|---|---|
| `sync-notice` | 文脈の追加 | `SessionStart`（`startup\|resume`）。Claude Code・Codex | 15（自分で終える上限 12） | モデル | 何も足さず 0 で終える。理由コードを標準エラー出力に残す。フックを起こせないとき（Node.js が無い・古い、ファイルの不足）だけ、そのことと直し方を、利用者の画面に出す | Node.js 24、Git |

判定は基準と同じ（移行前の基準の全ての場面で確かめた）。文面の違いは、上の先頭の標識だけ。フックの中に残した別言語は無い。フックの中身の誤りは見つからなかったので、変えていない。

## 2. 未除外の箇所

| 番号 | 直し方 |
|---|---|
| 停-33（`git-boundary.mjs`） | 関数を `gitBoundary(root, 書く場所)` に変え、拒む理由（`problem`）か、除外されているか（`ignored`）を返す。追跡済み・リンク・リポジトリ情報の不正・git の失敗では拒む。(a) `local-design.mjs` は 4 つの結果に、(b) `check-workspace.mjs` は `verify` の結果に、未除外のときだけ `ignored: false` を付ける。(b) の構築は、プレビューの先頭に知らせの行を出して続ける |
| 停-34・35・36（`harness.mjs`） | 行の有無と、効いているかの検査を、状態に替えた。`init` に `--gitignore add`・`skip` を足した。共有する文書まで無視する規則（`/.agent/` など）では、今までどおり止まる |
| 停-37（`work.mjs`） | 共有の `work.mjs` に替えた |
| 停-38・39・40（`legacy-preview.mjs`） | 保留ではなく `notes` にした。旧い作業フォルダの未除外も同じ。未除外だと `git status` に出て「未コミットの変更」で止まるので、2 つのローカルの領域を数えないようにした |
| 停-41（`local-design.md`） | 追跡済みでは止まり、未除外は確かめて続ける、に分けた |
| 停-42（`git-check.md`） | 「拒否する案件」から未除外を外し、「除外されていない案件」の節を足した |
| 停-43（`capture-environment.md`）、停-44（mock-capture の `setup.md`） | 確かめて、断られても構築と撮影を続ける。約 500 MB あるので `git add` でまとめて足さないことを伝える |
| 停-45（`README.md`） | 「書く前に確かめます。断っても使えます」と、止まる条件に分けた |
| 確-20・21（`project.md`） | `check` の説明を直し、「除外の設定に入っていないとき」の節を新しく作った。ほかの手順は、ここを指す |
| 確-22（`legacy-preview.md`） | 案件の `.gitignore` が除外していなければ（`git check-ignore -v` の出どころで見分ける）、先に確かめる。断られても移行を続ける |
| 確-23・24・25（harness-init・define・update の SKILL.md） | 「確かめて続ける」に直した。骨格を作る 2 つは `--gitignore skip` を案内する |

`structure-spec.md` の 10 節の手順 7 と、harness-init の `procedures.md` も合わせた。
除外の問い合わせは、これから書くフォルダ（末尾に `/`）と、その中に書くファイルの両方にし、全てが除外されているときだけ、除外済みとする。フォルダだけでは、一部だけ取り消した案件を見落とし、空白だけの行か CRLF の空行に当たって「除外されている」と答える。ファイルだけでは、そのファイルだけを除外した案件を見落とす。尋ねる場所は、`local-design.mjs` が作業フォルダと版の `handoff.md`、`check-workspace.mjs` が撮影環境のフォルダと `owner.json`、`harness.mjs` が作業フォルダ（`progress.md`・`inputs/`・`workspace/` の中を含む）と `plugins/`、`legacy-preview.mjs` が作業フォルダと `progress.md`。後の 2 本は、途中がリンクだと git が答えない（Linux）ので、そのときだけ全体の答えを使う。
`check` などの結果の `ignored` は、案件の `.gitignore`・`.git/info/exclude`・利用者の全体の設定の、どれによる除外も数える。`init` が行を足すかを決めるときだけは、`git check-ignore -v` の出どころを見て、案件の `.gitignore`（ルートと `.agent/`）の規則だけを数える。`.agent/.local/.gitignore` は、その下のファイルを追跡すると検査が止まり、共有できないので、数えない。`-v` は、除外を取り消す規則（先頭が `!`）でも行を返すので、それも数えない。
手で進める 2 つの手順（`legacy-preview.md` の移行の 1 と、`structure-spec.md` の 10 節の手順 7 のうち、コミットが無く `init` を使えないとき）も、同じ見分け方をする命令にした。
尋ねるのは、何かを書く依頼だけにした（`project.md` の節の 1）。`local-design.md`・`git-check.md`・mock-capture の `setup.md`、harness-project・harness-update・local-design の SKILL.md、README も同じ形にそろえた。

## 3. 保存先の変化

無い。PH-10・PH-11（名前が旧プラグインの `design-bridge`）は、読み書きとも元の場所のまま。名前を変えない理由を README の「撮影で守ること」に書いた。進捗と番号の予約のロックの中に、所有者の記録（`owner.json`）が入るようになった。

## 4. 消したファイルと理由

| ファイル | 理由 |
|---|---|
| `scripts/work.mjs`・`scripts/progress-anchor.mjs` | 共有の `scripts/_shared/work/` に置き換えた |
| `scripts/hooks/freshness_check.sh`・`codex_freshness.sh`・`count-drift.mjs`・`read-state.mjs` | `scripts/hooks/sync-notice.mjs` に置き換えた |

配布しない `evals/` へのリンク（SKILL.md と Skill の README）も消した。

## 5. 旧い試験の行き先

| 旧い試験 | 移した先 | 止めてよいか |
|---|---|---|
| `tests/harness/screens.mjs` | `screens-{rules,commands,shared,repair,branch,conflict}`・`screens-weakened-{1..8}` | 止めてよい |
| `tests/harness/drift.mjs` | `drift-{count,merge,notice,long}`・`drift-weakened-{1..4}` | 止めてよい |
| `tests/harness/hostile.mjs` | `hostile-{history,size,names}`・`hostile-weakened-{1..4}` | 止めてよい |
| `tests/harness/compat.mjs` | `compat` | 止めてよい |
| `tests/harness/acceptance.mjs`・`acceptance-tools.mjs` | `acceptance-{01..08}` と `support/acceptance.mjs` | 止めてよい |
| `tests/harness/acceptance-capture.mjs` | `acceptance-capture-{04,05,06,08}` | 止めてよい。Windows では、代役でない本物の取得が起き得るので、早いほうがよい |
| `tests/harness/capture-compat.mjs` | `capture-compat` | 止めてよい |
| `tests/harness/fixtures.mjs`・`lib.mjs`、`tests/extra/account-home.cjs`・`capture_driver.py`・`design-ids.json`、`tests/fixtures/` の検体 | `support/`・`specimens/` | 使う試験と一緒に |
| `tests/extra/design.mjs`・`design-profiles.mjs` | `local-design`（版の管理と、git を実行する前の検査）と `package`・`support/profiles.mjs`（外へ出ないこと） | 止めてよい |
| `tests/extra/design-capture.mjs` | `capture-entry` | 止めてよい |
| `tests/extra/design-setup.mjs` | `capture-setup` | 止めてよい |
| `tests/extra/capture_flow.mjs` | `capture-flow` | 止めてよい |
| `tests/extra/capture_static.py`・`capture_unit.py` | `capture-python`（Node.js の試験から起こす） | 止めてよい |
| `tests/extra/capture-record.mjs`・`capture-regression.json`・`capture_network.py`（手動） | `capture-record` と同じ名前のファイル | 止めてよい（撮影の回帰試験をやり直してから） |
| `tests/wave2/harness.mjs` | `harness-init`・`harness` | 止めてよい |
| `tests/wave3/handoff.mjs`、`tests/wave0/handoff.mjs` の `--generated` | `harness` | 止めてよい。`--generated` なしの実行は、リポジトリの設定の検査なので、対象の外 |
| `tests/continuity/legacy.mjs`、`tests/native/legacy.mjs` | `legacy` | 止めてよい |
| `tests/continuity/flow.mjs`（B9）の自分の分 | `harness`（2 つのホストの間で続けて戻す） | 自分の分は止めてよい。変換との組み合わせは移していない |
| `tests/parity/quality.mjs`（B5）の自分の分 | 基準の無いハーネスの文は `harness`。進捗の読み取りは `tests/v100/work/` が受け持つ | 自分の分は止めてよい |
| `tests/validation/conventions-freshness.mjs`（手動） | `notice` | 止めてよい |
| `tests/wave2/work.mjs` | 移していない。`tests/v100/work/` が受け持つ | 止めてよい |
| `tests/validation/services-local.mjs`（B13、手動）の自分の分 | 移していない。同じことを `local-design` が本物の git で、`package` が呼び出しの一覧で確かめる | 止めてよい |
| `tests/harness/router-switch.mjs`（B12） | 移していない。`design-bridge` から移った 1 回の移行の回帰試験 | 棚卸しの提案どおり止める |
| `tests/extra/design-hosts.mjs`（A19）・`switch-hosts.mjs`・`hosts.mjs`、`tests/continuity/flow.mjs --hosts` | 移していない。ホストの実機の CLI で導入する試験 | 実機の試験の段で決める |

**期待を変えたもの**

判定の期待を変えたのは、未除外だけ。「止まる」を「続けて `ignored: false` を返す」にした。根拠は決定（ADR-108）と 2 節。ほかは、1 節にある形の変更（`--owner`、失敗の JSON と理由コード、通知の先頭の標識、場所）に合わせただけである。除外の数え方（案件や利用者の全体の設定を使わない、大文字と小文字の両方で問う、環境変数で差し込めない）の試験は、止まるかどうかの代わりに `ignored` の有無で、同じ場面を全て確かめる。

## 6. 確かめていないこと

手元で確かめていないこと。試験は、CI の Ubuntu と Windows でも、固定した依存を PyPI から入れた環境（Python は 3.12）で動かしている（実機の CLI や Playwright Test の本体が要る数件を除く）。

- 実機のホストと実際のモデルでの起動、発見から成果物までの通し
- 本物のブラウザでの撮影と、撮影環境の実際の構築（取得を伴うため）
- Python 3.12 と 3.13、Git 2.30 そのもの、macOS、Windows の Bash 4 系での動作
- Codex の Windows（PowerShell）から、`.sh` を Git Bash で起こすこと
- Copilot CLI と標準版で、Skill の手順がそのまま進むこと
