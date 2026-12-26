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
| `assets/`（convert-doc、anaguma） | `core/assets/` | 機械。維持するのは convert-doc だけ。anaguma の分は決まっておらず、生成が `LAYOUT_ENTRY` で止まる（[決まっていないこと](README.md#決まっていないこと)） |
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
| `LAYOUT_ENTRY`（直下の `assets/`） | anaguma | 利用者の決定を待つ（[決まっていないこと](README.md#決まっていないこと)） |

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
| 案内と照合の対象 | `plugins/` と 2 つのカタログ | 旧構成に加えて、新構成の正本・アダプター・配布物・3 つのカタログ | 広がる |
| 作業領域が未除外のとき | 止まる | 利用者に確かめて続ける | 動作の変更（設計書 7.1 節） |
| 作業 ID の日付 | 端末の時刻 | プロジェクトの指定か、日本時間 | 動作の変更（設計書 7.2 節） |
| 生成の既定の配布先 | Claude Code と Codex | 加えて標準版。Copilot CLI は明示したときだけ | 動作の変更 |
| 版の決まり | 全てのコミットで上げる | 配布物が変わったら上げる | 方針の変更 |

### 3.2 ほかの 12 プラグイン（見込み。取り込むときに確定する）

| 差 | 対象 |
|---|---|
| Codex 版にコマンドの入口が無い。旧形式では、導入のときに Skill へ変換されることがある（資料による。extension-toolkit では、Codex 0.180.0 の一覧に、コマンドから作られた Skill は現れなかった） | コマンドを持つ全てのプラグイン。同じ入口の Skill は 4 章の表。変換されていたかは、取り込みのときに基準として採る |
| Codex 版で、フックの再承認とデータ領域の変更が要る | フックを持つ 4 プラグイン |
| 制限を表せない配布先で、Skill が未対応になる | anaguma の 8 件 |
| Copilot CLI 版と標準版が、新しい公開範囲として加わる | 全て |
| Claude Code 用と Codex 用で説明文が違う | 今の 13 件のうち 10 件。共通の既定は Codex 用にする |
| 守りの判定で、ホームを確かめられないときの扱い（今は通す、新しいランチャーは止める） | anaguma |

## 4. コマンド 55 件

Claude Code 版では全て維持する。ほかの配布先には出さず、右の Skill が同じ入口を担う。Skill を持たないコマンドは無い。

| プラグイン | コマンド | Claude Code 版 | ほかの配布先で同じ入口を担う Skill | 備考 |
|---|---|---|---|---|
| `anaguma` | `audit` | 維持 | `orchestrator-audit` | 内部用の指定があるので、Codex 版と標準版では入口が無い（未決定） |
| `anaguma` | `check-refs` | 維持 | `maintain-references` | 内部用の指定があるので、Codex 版と標準版では入口が無い（未決定） |
| `anaguma` | `retest` | 維持 | `orchestrator-audit`（再試験） | 内部用の指定があるので、Codex 版と標準版では入口が無い（未決定） |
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
| `maintenance` | `cleanup-config` | 維持 | `cleanup-workspace`（設定の表示と変更） |  |
| `maintenance` | `sync-map-delete` | 維持 | `sync-settings` |  |
| `maintenance` | `sync-map-list` | 維持 | `sync-settings` |  |
| `maintenance` | `sync-map-set` | 維持 | `sync-settings` |  |
| `maintenance` | `sync-pull` | 維持 | `sync-settings` |  |
| `maintenance` | `sync-push` | 維持 | `sync-settings` |  |
| `maintenance` | `update-all` | 維持 | `plugin-updater` |  |
| `maintenance` | `update` | 維持 | `plugin-updater` |  |
| `meeting-minutes` | `minutes-docx` | 維持 | `minutes-composer` |  |
| `meeting-minutes` | `minutes-md` | 維持 | `minutes-composer` |  |
| `project-harness` | `define` | 維持 | `harness-define` |  |
| `project-harness` | `init` | 維持 | `harness-init` |  |
| `project-harness` | `update` | 維持 | `harness-update` |  |
| `session-usage` | `session-usage` | 維持 | `usage-report` |  |
| `skill-router` | `router-embedding-cache` | 維持 | `skill-router` |  |
| `skill-router` | `router-rebuild` | 維持 | `skill-router` |  |
| `skill-router` | `router-status` | 維持 | `skill-router` |  |
| `skill-router` | `router-toggle` | 維持 | `skill-router` |  |

フェーズ 1 で、extension-toolkit に `restructure` を足した（担う Skill は `restructure-toolkit`）。

## 5. 保存先と、未除外の扱い

- 現行の保存先は [一覧](inventory-storage.md) にした。新しい決まりと違う置き場は「旧配置」として、当面そのまま読み書きする。移し替えは、配布形式の移行とは別の変更で、プラグインごとに、本人の明示の操作で行う。
- 作業領域が Git の除外の設定に入っていないと止まる箇所は [一覧](inventory-ignore-stops.md) にした。認証情報を置く箇所は、止めるままにする。connector の 3 件、credentials-manager の 9 件と、`auth.json` を持ち得る Codex の設定フォルダを扱う maintenance の `update`（一覧の 確-17）である。deep-test が `tests/.auth/*.json` に置くセッションの素材は、今は何も確かめていないので、取り込みのときに停止を足すかを決める。ほかは、利用者に確かめて続ける形に直す。extension-toolkit の分はフェーズ 1 で直した。ほかは、各プラグインの取り込みのときに直す。
- connector の作業用環境の検査を緩めると、ログイン済みの Cookie を、除外されていない場所へ置けるようになる。先に、取得回を作るスクリプトの側に停止を足してから緩める。

## 6. 切替の順序（未決定。案）

**フェーズ 2 の始めに、利用者に確認する。** 下は、危険の小さいものから進める案で、まだ決まっていない。

| 順 | プラグイン | 理由 |
|---|---|---|
| 1 | `extension-toolkit` | 道具そのもの。フェーズ 1 で作り替えが済む |
| 2 | `skill-router` | カタログの参照先と導入済みの manifest を読む。ほかのプラグインを切り替える前に、新旧の両方の形に対応した版を掲載しておく必要がある |
| 3 | `session-usage`、`meeting-minutes` | 小さく、フックが無い |
| 4 | `coding`、`deep-code-review`、`deep-test` | フックが無い。役割定義が多い |
| 5 | `convert-doc`、`maintenance`、`connector` | 状態か外部との接続を持つ。connector は Cookie の扱いの決定が要る |
| 6 | `project-harness`、`credentials-manager` | フックを持つ。必須機能の決定が要る |
| 7 | `anaguma` | 守りのフックと第三者の資料を持ち、決まっていない事項が最も多い |

取り込みの順は、切替の順と同じでなくてよい。取り込むと旧構成は凍結の対象になるが、main での開発が続く間は、取り込み直して差を埋める。

切替は、構造変更ブランチの上で順に行い、main へは最後に一括で反映する（[ADR 0003](../adr/0003-migration.md) の「公開の順序」）。このとき、設計書 11.1 節の「skill-router を新旧の両方に対応させ、その版を、最初の切替の前に掲載しておく」との間に、決めることが 1 つ残る。

| 案 | 内容 | 影響 |
|---|---|---|
| A（推奨） | 新旧の両方を読める skill-router を、旧構成のまま main で先に公開する。ふつうの開発として進める | 一括の公開の時点で、多くの利用者が対応した版を持っている |
| B | skill-router も、一括の公開で同時に届ける | 対応した版へ更新するまで、手動の推薦（`suggest.mjs`）が失敗し、Codex の登録の照合から、切り替えたプラグインが消える |

どちらでも、公開のときに、ルートの README で skill-router の更新が要ることを知らせる。

## 7. 新構成に合わせて直す、ほかの場所

| 場所 | 直すこと | 時期 |
|---|---|---|
| skill-router | `./plugins/<名前>` の参照先と `.codex-plugin/plugin.json` を読む処理を、新旧の両方に対応させる | 最初の切替の前 |
| CI と `tests/` の、`plugins/` を前提にした検査 | [一覧](inventory-checks.md) の案に沿って、付け替えるか止める | 最初の切替の前 |
| ルートの README | 3 つのカタログ、最低対応版、動作を確認した版、制限の表を足す（`switch`・`sync-readme` が生成する）。告知（再承認、データ領域、コマンドの入口、Node.js と Git Bash、macOS が対象外であること）を書く | 切替と同時 |
| SECURITY.md | 報告先、対応の期限、代行者 | 内容が決まってから（公開の前） |
| 利用者の端末のルール（`~/.claude/rules/skills/` の 2 件） | `plugins/*/…` で発火する設定を、`sources/*/core/…`・`client-adapters/…` にも広げる | 利用者に依頼する |
