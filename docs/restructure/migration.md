# 移行対応表

旧構成（`plugins/<名前>/`）のファイルと機能が、新構成でどうなるかの表。フェーズ 2 で、プラグインごとの差を足していく。

## 1. 取り込みで、機械が作るものと、人が書くもの

`import` は、同じプラグインに何度でも実行できる。main で旧構成が変わるたびに取り込み直し、新構成で書き足した内容を失わない。

| 分け方 | 内容 | 取り込み直したとき |
|---|---|---|
| 機械が作る | 下の 2 章の表のファイル。変換した結果の要約値を `docs/imports/<名前>.json` に残す | 手を入れていなければ入れ替える。手を入れていれば、旧構成の変更と合わせる |
| 機械が作り、人が手を入れる | SKILL.md・資料・README・スクリプト・`adapter.json`・`targets.json`・`plugin.json` | 旧構成が変わっていなければ、手を入れた内容を残す。両方が変われば合わせ、合わせられなければ何も書かずに止まる |
| 人が書く | `features.json`、`hooks.json`、`run.mjs`、新しく足した Skill・資料・スクリプト・試験 | 触れない |
| 生成する | `distributions/`、`docs/maps/` | `build` で作り直す |
| 追記する | `docs/releases/<名前>.json`（台帳） | 取り込み元の main のコミット・tree SHA・版と、凍結した旧構成の要約値を 1 件足す |

合わせ方の詳細は [import-rules.md](../../sources/extension-toolkit/core/skills/restructure-toolkit/references/import-rules.md)。

main との差は、台帳の最後の `imported` の `source.tree` と、main の `plugins/<名前>` の tree SHA を比べると分かる。

```sh
git rev-parse origin/main:plugins/<名前>      # 台帳の source.tree と違えば、取り込み直す
```

## 2. ファイルの対応

| 旧構成 | 新構成 | 扱い |
|---|---|---|
| `.claude-plugin/plugin.json`・`.codex-plugin/plugin.json` | `core/plugin.json`、`adapter.json` の上書き | 機械。共通の説明は Codex 用の文面、Claude Code 用は上書き（利用者の決定） |
| Claude Code の manifest の `category` | カタログの項目 | 機械。manifest からは外す |
| Codex の `interface` | `adapter.json` の `display` | 機械。生成器が、導出される全ての項目を出す |
| `skills/<Skill>/` | `core/skills/<Skill>/` | 機械 |
| Skill と役割定義の、ホスト固有の frontmatter | `client-adapters/claude-code/<名前>/skills/`・`agents/`、制限は `targets.json` の `restrictions` | 機械 |
| `references/`（`scripts/`・`hosts/` を除く） | `core/references/` | 機械 |
| `references/scripts/`、Skill の `references/scripts/` | `core/scripts/`、Skill の `scripts/` | 機械。自分の位置からの数え方は人が確かめる |
| `references/hosts/claude-code.md`・`codex.md` | `client-adapters/<対象>/<名前>/host.md` | 機械。生成先の表記の対応表は、別名の共有資料にする（extension-toolkit では `references/notation.md`） |
| `commands/`・`adapters/claude-commands/` | `client-adapters/claude-code/<名前>/commands/` | 機械 |
| `adapters/claude-code.json`・`codex.json`、`hooks/hooks.json` | `core/features.json`、`client-adapters/<対象>/<名前>/hooks.json`・`run.mjs` | 人。入口を Node.js に移す |
| `agents/` | `core/agents/` | 機械 |
| `assets/`（convert-doc、anaguma） | `core/assets/` | 機械。維持するのは convert-doc だけ。anaguma の分は、手直しで `core/skills/audit-report/assets/` へ移す |
| `evals/`、`tests/` | `core/` の同じ場所 | 機械。配布物には入れない |
| `LICENSE`、`THIRD_PARTY_NOTICES.md`、`licenses/` | `core/` の同じ場所 | 機械。全ての配布物に入れる |
| BOM、CRLF | 取り除く、LF にする | 機械 |

変換では決まらず、人が確かめるもの（`import --verbose` か `--json` の `review` に出る）。取り込み直しでは、前回から変わったものが、「前回の取り込みから変わった」として別に出る。

| 箇所 | することと、見込みの件数 |
|---|---|
| `evals/` へのリンク | 評価は配布しないので、配布物ではリンクが切れ、生成が止まる。消すか、本文に書く。生成のリンク切れの大半を占める（下の表） |
| 相対パスを持つスクリプト | 置き場が 1 段浅くなる。自分の位置からの数え方を直す |
| 旧構成の置き場の綴り（`references/scripts/` など）が残る JSON など | 新しい置き場に直す |
| `homepage` | `plugins/<名前>` を指していると、切り替えたときに無くなる。anaguma・maintenance・session-usage の 3 件 |
| フックの登録 | 変換しない。`features.json`・`hooks.json`・`run.mjs` を書く |
| `references/hosts/CLAUDE.md` | 変換しない。要る説明を `host.md` か `references/` へ移す。anaguma・convert-doc・investigation・maintenance の 4 件 |
| 対応する所の無い manifest の項目、共通の値に選ばれなかった値 | 変換しない。今の main では、credentials-manager の、Claude Code のカタログだけにあるキーワード |

取り込んだままでは、session-usage のほかの 12 プラグインで、生成か検査が止まる。手直しの見積もりに使う（main の `b6e8cfa4` の 14 件から、extension-toolkit を除いて数えた。リンク切れは 4 配布先の合計）:

| 止まる理由 | プラグインと件数 | すること |
|---|---|---|
| `REFERENCE_BROKEN`（リンク切れ） | anaguma 13、coding 16、connector 76、convert-doc 32、credentials-manager 38、deep-code-review 28、deep-test 56、investigation 24、maintenance 11、meeting-minutes 16、project-harness 16、skill-router 4。計 330 件のうち 277 件が `evals/` へのもの | 消すか、本文に書く |
| `SECRET_VALUE`（秘密値の形） | anaguma 3、connector 1、credentials-manager 2、investigation 1、skill-router 9 | 試験や説明のための架空の値。形を崩すか、試験の中で組み立てる |
| `INVISIBLE_TEXT`（見えない文字） | convert-doc 2 ファイル、skill-router 1 ファイル | 文字の番号の表記に替える |
| `HOST_EXPANSION`（Claude Code が置換・実行する形） | connector の `render-check` | 形を崩すか、資料へ移す |
| `LAYOUT_ENTRY`（直下の `assets/`） | anaguma | 使う Skill の `assets/` へ移す（利用者の決定） |

extension-toolkit では、変換した後に次の 11 ファイルを消した。

| 消したもの | 理由 |
|---|---|
| `scripts/hooks/` の Bash の入口と処理（`check_version_bump.sh`・`check_version_bump_on_commit.sh`・`codex_advice.sh`・`enforce_toolkit_routing.sh`） | Node.js の共通処理（`scripts/hooks/*.mjs`）と、アダプターの `run.mjs` に置き換えた |
| `references/templates/native/` の 5 件 | 両ホストの配布物を 1 つの木に作る雛形。正本の雛形 `references/templates/source/` に置き換えた |
| `references/templates/plugin/.claude-plugin/plugin.json` | 新しいプラグインの manifest は、生成器が作る |
| `skills/marketplace-publish/references/marketplace-json.md` | カタログの項目は、生成器がアダプターから作る。残る決まりは `marketplace-toolkit` の資料へ移した |

## 3. 公開範囲と動作の差

### 3.1 extension-toolkit（フェーズ 1 で確定）

| 項目 | 2.5.2（旧構成） | 3.0.0（新構成） | 扱い |
|---|---|---|---|
| Skill | 12 | 13。`restructure-toolkit` を足した | 承認待ちに記載 |
| コマンド | `extension` | `extension`・`restructure` | 承認待ちに記載 |
| 配布先 | Claude Code・Codex | 加えて Copilot CLI・標準版 | 承認待ちに記載 |
| 編集の案内（Claude Code） | 標準エラー出力。届いていない。対象は Edit・Write・MultiEdit | `additionalContext`。対象は Edit・Write・NotebookEdit | 承認待ちに記載（matcher の `NotebookEdit`） |
| 編集の案内（Codex） | `additionalContext`。対象は apply_patch | 同じ | 差なし |
| commit 前の版の照合 | モデルに、パスと版の入った文を渡す（Claude Code） | 固定文・理由コード・件数だけを渡す | 文面の変更 |
| commit 前と応答の終わりの版の照合（新構成のプラグイン） | HEAD から上がっていなければ知らせる | 公開の枝（`origin/main`、無ければ `main`）の版（旧構成で公開した版を含む）と比べ、上がっていなければ知らせる。`git add … && git commit …` では作業中の内容を見る | 利用者の決定（2026-12-26）。旧構成のプラグインでは、commit ごとに HEAD と比べる |
| 応答の終わりの警告（Claude Code） | 標準エラー出力。届いていない | `systemMessage` で利用者の画面に出す | 経路の変更 |
| フックの動作に要るもの | Bash 4 以上と jq | Node.js 24 以上 | 動作要件の変更 |
| フックを起こせないとき（Node.js が無い・古い、プラグインのファイルの不足） | 何も出ない | 応答の終わりのたびに、動いていないことと直し方を、利用者の画面に出す。道具も会話も止めない | 動作の追加（利用者の決定。2026-12-28） |
| 案内と照合の対象 | `plugins/` と 2 つのカタログ | 旧構成に加えて、新構成の正本・アダプター・配布物・3 つのカタログ | 広がる |
| 作業領域が未除外のとき | 止まる | 利用者に確かめて続ける | 動作の変更（設計書 7.1 節） |
| 作業 ID の日付 | 端末の時刻 | プロジェクトの指定か、日本時間 | 動作の変更（設計書 7.2 節） |
| 生成の既定の配布先 | Claude Code と Codex | 加えて標準版。Copilot CLI は明示したときだけ | 動作の変更 |
| 版の決まり | 全てのコミットで上げる | 配布物が変わったら上げる | 方針の変更 |

### 3.2 ほかの 13 プラグイン（フェーズ 2 で確定）

共通の差。どれも、決まりか利用者の決定による。

| 差 | 対象 | 扱い |
|---|---|---|
| Copilot CLI 版と標準版が、新しい公開範囲として加わる | anaguma を除く 12 件 | 承認待ちに記載。フックは入れない |
| 作業領域が Git の除外の設定に入っていないと、止まっていた | 作業領域に書く全て | 利用者に確かめて続ける（設計書 7.1 節）。止まるままにした所は [5 章](#5-保存先と未除外の扱い) |
| 除外されているかの確かめ。`.gitignore` に、CRLF の空行か空白だけの行があると、除外していなくても「除外済み」と読み違え、止まらずに書いていた（Windows の既定の設定で起きやすい） | connector、convert-doc、credentials-manager、deep-code-review、deep-test、investigation、maintenance、meeting-minutes、project-harness、skill-router（extension-toolkit も同じ） | 不具合の修正。フォルダと、その中に書くファイルの両方を尋ねる |
| プラグインの置き場がリンクを通る端末（設定フォルダを、別の場所へのリンクにしているなど）で、一部のスクリプトが、何もせずに成功で終わっていた | deep-code-review、maintenance | 不具合の修正。直に起こしたときと同じに動く |
| 採番・ロック・`progress.md` を、共有のスクリプトが書く。日付は、案件のタイムゾーンか日本時間 | 作業 ID を使う全て | 設計書 7.2 節 |
| 作業 ID を採れない場所（Git の外、コミットの無いリポジトリ、ブランチの上にいない状態、Node.js 24 以上を使えない環境）では、採番と進捗の記録をせずに続ける。続きと引き継ぎができないことを、先に伝える。作業先が要る工程は、利用者が指定した、Git の管理下にないフォルダを使う。尋ねられないとき（非対話など）は、その回だけの一時フォルダで続け、場所を伝える | 作業 ID を使う全て。deep-test だけは、理由を伝えて止まる（証跡の置き場が決まらないため） | 利用者の決定（2026-12-28）。設計書 7.2 節と違う |
| 動作要件が Node.js 24 以上、Git 2.26 以上（investigation・project-harness は 2.30、deep-code-review は 2.31、anaguma は 2.38）、Python 3.11 以上（anaguma は 3.9、project-harness の撮影は 3.12〜3.14）になる | 全て（Python は使うものだけ） | README に記載 |
| Python の依存を、版と SHA-256 で固定する | Python のライブラリを使う 8 件（anaguma と project-harness は、前から固定していた） | 導入し直しになる |
| Codex 版で、フックの再承認が要る | credentials-manager、project-harness、skill-router（extension-toolkit も同じ） | README と告知 |
| Codex 版に、コマンドの入口が無い。旧形式では、導入のときに Skill へ変換されることがある（資料による。移行前の一覧には、コマンドから作られた Skill は現れなかった） | コマンドを持つ全て | 同じ入口の Skill は 4 章の表 |
| 通知の先頭の標識が `[<名前>:<機能 ID>]` になる | credentials-manager、project-harness、skill-router。anaguma は、固定文のまま標識を付けない（守りが判定できずに止めた文にだけ、標識・理由・直し方を付ける） | 文面の変更 |
| 何も知らせなかった理由を、標準エラー出力に残す | フックを持つ 4 件 | 動作の追加 |
| フックを起こせないとき（Node.js が無い・古い、プラグインのファイルの不足）は、セッションの始まりに、動いていないことと直し方を、利用者の画面に出す。道具も会話も止めない | フックを持つ 4 件（anaguma は、診断の記録があるときだけ） | 動作の追加（利用者の決定。2026-12-28） |
| 開いたフォルダ（と、それを含む Git のリポジトリ）の中に置かれた Node.js と Python を使わない。利用者のホームそのものは、この範囲に入れない | フックを持つ 4 件（extension-toolkit も同じ） | 安全側への変更（ADR-105。README に記載） |
| ホストで違うことを、`references/host.md` と配布先ごとの導入手順に分けた | 全て | 文面の変更 |

プラグインごとの主な差。全ての差と、確かめたことは、それぞれの記録にある。

| プラグイン | 版 | 利用者に見える主な差 |
|---|---|---|
| [`session-usage`](plugins/session-usage.md) | 3.1.10 → 4.0.0 | 集計を Node.js 版に一本化した。Python 版にしか無かった動作（最新のセッションの自動選択、モデルごとの呼び出し回数、所要時間）は無くなる |
| [`meeting-minutes`](plugins/meeting-minutes.md) | 2.0.27 → 3.0.0 | 作業 ID を採れない場所では、指定されたフォルダに作るか、議事録を会話で返す。独立査読の記録を、前の版でも読める形で残す |
| [`coding`](plugins/coding.md) | 2.0.16 → 3.0.0 | ブランチ方針は、再開したときも、コードを変える前に確かめる。作業 ID を採れない場所では、計画・設計書・レビューの結果を会話で示す |
| [`deep-code-review`](plugins/deep-code-review.md) | 2.3.1 → 3.0.0 | 作業ツリーの更新で、書けなかったファイルがあれば失敗と知らせる（今までは成功とみなし、PR と違う中身をレビューし得た）。片付けでは、PR の版と同じだと確かめたファイルだけを消す。作業 ID を採れない場所では、PR 用の作業ツリーを作らず、差分だけでレビューする |
| [`deep-test`](plugins/deep-test.md) | 3.2.6 → 4.0.0 | Playwright Test の実走を、専用の入口から行う。誤りの文・報告書・手動の手順書から、Cookie・トークン・パスワードを伏せる。ログイン状態を `.agent/.local/plugins/deep-test/` に置き、トレース・HTML レポート・動画を、証跡に入れない。Playwright MCP の登録に、証明書の誤りを無視する指定をいつも付ける |
| [`investigation`](plugins/investigation.md) | 0.10.0 → 1.0.0 | 作業 ID と進捗が、ほかのプラグインと同じ形になる。案件の規則が作業領域を除外から戻していても、知らせて続ける |
| [`convert-doc`](plugins/convert-doc.md) | 5.3.2 → 6.0.0 | HTML のコメントで出力が崩れる不具合を直し、PowerPoint にもコメントを出さないようにした。CSS と JavaScript の軽量化のライブラリをやめた |
| [`maintenance`](plugins/maintenance.md) | 1.2.15 → 2.0.0 | 何にも効かなくなっていた旧い整理設定（`cleanup-config.sh`）を外した。Codex の全件更新でも、認証情報を持ち得るフォルダを確かめる。`.npmrc` などを、設定の同期から外す。ホームを案件として同期する依頼は、利用者の全体の設定を書き換えるので、断って全体の範囲を勧める |
| [`connector`](plugins/connector.md) | 3.2.17 → 4.0.0 | 認証情報を、本人が設定した環境変数だけで渡す。ファイルから取り出す引数（`--private-pipe`）をやめた。Backlog・TFS・ProjectBoard では、値を使ってよいホストも、`_HOST` の付く変数に設定する（違うホストへは送らない）。ProjectBoard の Cookie の置き場が除外されていなくても、警告だけで続ける。ProjectBoard への書き込みが、WSL のある Windows でも動く |
| [`project-harness`](plugins/project-harness.md) | 4.5.3 → 5.0.0 | 作業 ID のスクリプトは、書き込むときに `--owner` が要る。Git やコミットの無い案件でも、文書とモックを作れる。除外の設定に入っていなくても、`check`・`snapshot`・撮影などが止まらない |
| [`credentials-manager`](plugins/credentials-manager.md) | 3.1.14 → 4.0.0 | Codex で、道具を使う直前の知らせがモデルに届くようになる。検出に Bash と jq が要らない |
| [`skill-router`](plugins/skill-router.md) | 2.2.3 → 3.0.0 | カタログの新旧の両方の形を読む。Claude Code で、停止などの操作が、フックと同じ保存先に効くようになる。評価例の言い回しによる加点が無くなり、言い換えへの推薦が弱まる。Python 3.10 だけの端末では休む |
| [`anaguma`](plugins/anaguma.md) | 0.1.1 → 1.0.0 | Claude Code 版だけになる。`/bin/sh` が dash の Linux（Debian など）で起動していなかったフックが、動くようになる。診断中に、守りが判定できないときは止める。`HOME` がアカウントのホームと違う環境と、`/bin/bash` が 4 より古い端末（macOS の既定）では、診断を始めない |

## 4. コマンド 56 件

Claude Code 版では全て維持する。ほかの配布先には出さず、右の Skill が同じ入口を担う。Skill を持たないコマンドは無い。

| プラグイン | コマンド | Claude Code 版 | ほかの配布先で同じ入口を担う Skill | 備考 |
|---|---|---|---|---|
| `anaguma` | `audit` | 維持 | — | Claude Code 版だけを出す |
| `anaguma` | `check-refs` | 維持 | — | 同じ |
| `anaguma` | `retest` | 維持 | — | 同じ |
| `coding` | `coding` | 維持 | `orchestrator-coding` |  |
| `coding` | `design` | 維持 | `orchestrator-design` |  |
| `connector` | `ailead-read` | 維持 | `ailead` |  |
| `connector` | `azure-approve-pr` | 維持 | `azure` |  |
| `connector` | `azure-create-pr` | 維持 | `azure` |  |
| `connector` | `azure-post` | 維持 | `azure` |  |
| `connector` | `azure-read-pr` | 維持 | `azure` |  |
| `connector` | `backlog-post` | 維持 | `backlog` |  |
| `connector` | `backlog-read` | 維持 | `backlog` |  |
| `connector` | `backlog-update` | 維持 | `backlog` |  |
| `connector` | `github-post` | 維持 | `github` |  |
| `connector` | `github-read` | 維持 | `github` |  |
| `connector` | `google-post` | 維持 | `google-workspace` |  |
| `connector` | `google-read` | 維持 | `google-workspace` |  |
| `connector` | `projectboard-post` | 維持 | `projectboard` |  |
| `connector` | `projectboard-read` | 維持 | `projectboard` |  |
| `connector` | `projectboard-sheet` | 維持 | `projectboard` |  |
| `connector` | `projectboard-update` | 維持 | `projectboard` |  |
| `connector` | `slack-post` | 維持 | `slack` |  |
| `connector` | `slack-read` | 維持 | `slack` |  |
| `convert-doc` | `add-design-html` | 維持 | `doc-add-design-html` |  |
| `convert-doc` | `add-design-pptx` | 維持 | `doc-add-design-pptx` |  |
| `convert-doc` | `convert-from-pptx` | 維持 | `doc-convert-from-pptx` |  |
| `convert-doc` | `convert-html-full` | 維持 | `doc-convert-html` |  |
| `convert-doc` | `convert-html` | 維持 | `doc-convert-html` |  |
| `convert-doc` | `convert-pdf` | 維持 | `doc-convert-pdf` |  |
| `convert-doc` | `convert-pptx` | 維持 | `doc-convert-pptx` |  |
| `credentials-manager` | `manage` | 維持 | `credentials-manager`（変更）・`credentials-reader`（参照）・`local-vault`（OS の保管先） |  |
| `deep-code-review` | `clear-worktree` | 維持 | `pr-review`（作業ツリーの整理） |  |
| `deep-code-review` | `code-review-quick` | 維持 | `code-review`（深さを quick と指定） |  |
| `deep-code-review` | `code-review-standard` | 維持 | `code-review`（深さを standard と指定） |  |
| `deep-test` | `test-retest` | 維持 | `orchestrator-test`（再試験） |  |
| `deep-test` | `test` | 維持 | `orchestrator-test` |  |
| `extension-toolkit` | `extension` | 維持 | `native-toolkit`（種別を見て、担当のスキルへ渡す） |  |
| `investigation` | `investigate` | 維持 | `orchestrator-investigation`（新しい問い）・`recheck-findings`（過去の調査の続きと再検証） |  |
| `maintenance` | `cleanup-config` | 維持 | `cleanup-workspace`（設定の表示と変更） |  |
| `maintenance` | `sync-map-delete` | 維持 | `sync-settings` |  |
| `maintenance` | `sync-map-list` | 維持 | `sync-settings` |  |
| `maintenance` | `sync-map-set` | 維持 | `sync-settings` |  |
| `maintenance` | `sync-pull` | 維持 | `sync-settings` |  |
| `maintenance` | `sync-push` | 維持 | `sync-settings` |  |
| `maintenance` | `update-all` | 維持 | `plugin-updater` | Codex 版だけ。Copilot CLI 版と標準版には、更新の手順が無い |
| `maintenance` | `update` | 維持 | `plugin-updater` | 同じ |
| `meeting-minutes` | `minutes-docx` | 維持 | `minutes-composer` |  |
| `meeting-minutes` | `minutes-md` | 維持 | `minutes-composer` |  |
| `project-harness` | `define` | 維持 | `harness-define` |  |
| `project-harness` | `init` | 維持 | `harness-init` |  |
| `project-harness` | `update` | 維持 | `harness-update` |  |
| `session-usage` | `session-usage` | 維持 | `usage-report` |  |
| `skill-router` | `router-embedding-cache` | 維持 | `skill-router` | Codex 版だけ。Copilot CLI 版と標準版には、自動推薦が無い |
| `skill-router` | `router-rebuild` | 維持 | `skill-router` | 同じ |
| `skill-router` | `router-status` | 維持 | `skill-router` | 同じ |
| `skill-router` | `router-toggle` | 維持 | `skill-router` | 同じ |

フェーズ 1 で、extension-toolkit に `restructure` を足した（担う Skill は `restructure-toolkit`）。

## 5. 保存先と、未除外の扱い

- 現行の保存先は [一覧](inventory-storage.md) にした。新しい決まりと違う置き場は「旧配置」として、そのまま読み書きする。移し替えは、配布形式の移行とは別の変更で、プラグインごとに、本人の明示の操作で行う。保存先を変えたのは、deep-test のログイン状態だけである（[3 章](#3-公開範囲と動作の差)）。
- 作業領域が Git の除外の設定に入っていないと止まっていた箇所は、利用者に確かめて続ける形に直した。[一覧](inventory-ignore-stops.md)の提案のとおりで、作業領域に追跡済みのファイルがあるときと、経路にリンクがあるときに止まる動作は残してある。
- 止まるままにしたのは、保存済みの認証情報を扱う箇所である。connector の 3 件（停-03〜05）、credentials-manager の 9 件（停-12〜20）と、`auth.json` を持ち得る案件の中の Codex の設定フォルダを扱う maintenance の `update`（確-17）。
- 短時間だけ使うもの（connector のログイン済みの Cookie）と、試験のログイン状態（deep-test）は、利用者の決定により、止めずに警告だけにする。設計書 7.1 節と 7.4 節の例外に当たる。
- investigation は、未除外のとき、尋ねずに、`.agent/.local/` の中へ自分の除外の設定（中身の全部を除外する `.gitignore`）を置いて続ける。旧構成のままで、案件のファイルは変わらない。利用者の決定により残した。設計書 7.1 節の例外に当たる。

## 6. 切替の順序

取り込んだ順と同じにする（利用者の決定。2026-12-27）。

| 順 | プラグイン |
|---|---|
| 1 | `extension-toolkit` |
| 2 | `session-usage`、`meeting-minutes`、`coding`、`deep-code-review`、`deep-test`、`investigation`（この順） |
| 3 | `convert-doc`、`maintenance`、`connector`（この順） |
| 4 | `project-harness`、`credentials-manager`、`skill-router`（この順） |
| 5 | `anaguma`。先に、Codex のカタログから外す（`withdraw --target codex`） |

切替は、構造変更ブランチの上で順に行い、main へは最後に一括で反映する（[ADR 0003](../adr/0003-migration.md) の「公開の順序」）。利用者には、全ての切替が同時に届く。

設計書 11.1 節は、カタログの新旧の両方の形を読める skill-router を、最初の切替より前に掲載しておくことを求める。先に main へは出さず、一括の公開で届けると、利用者が決めた（2026-12-27）。このため、次の影響がある。

| 誰に | 影響 | 知らせ方 |
|---|---|---|
| カタログだけが新しくなり、skill-router がまだ前の版の利用者 | 手動の推薦（`suggest.mjs`）が、参照先の形の違いで失敗し、候補を返さない。Codex では、索引から、切り替えたプラグインが消える。skill-router を 3.0.0 以上に更新すると直る | ルートの README と、公開のときの告知 |

## 7. 新構成に合わせて直す、ほかの場所

| 場所 | 直すこと | 時期 |
|---|---|---|
| CI と `tests/` の、`plugins/` を前提にした検査 | [一覧](inventory-checks.md) の案に沿って、付け替えるか止める。それまでは、構造変更ブランチに宛てた PR では動かさない（[ADR 0005](../adr/0005-mixed-checks.md)） | 最初の切替の前（フェーズ 3） |
| ルートの README | 3 つのカタログ、最低対応版、動作を確認した版、制限の表を足す（`switch`・`sync-readme` が生成する）。告知（再承認、データ領域、コマンドの入口、Node.js と Git Bash、macOS が対象外であること）を書く | 切替と同時 |
| SECURITY.md | 報告先、対応の期限、代行者 | 内容が決まってから（公開の前） |
| 利用者の端末のルール（`~/.claude/rules/skills/` の 2 件） | `plugins/*/…` で発火する設定を、`sources/*/core/…`・`client-adapters/…` にも広げる | 利用者に依頼する |
