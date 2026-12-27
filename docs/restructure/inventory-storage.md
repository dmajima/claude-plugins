# 保存先の棚卸し（旧配置の一覧）

13 個のプラグインが、現行のコードと手順書で読み書きする場所の一覧。基準はコミット 56618a56 の `plugins/` の下。
後から main に加わった investigation は、`b6e8cfa4` の内容で [1.15 節](#115-investigation)に足した。

## 0. 読み方

### 0.1 範囲と数え方

- 根拠は、スクリプト・フックの設定・手順書・テンプレートに置いた。`evals/` と `tests/` の下は根拠にしていない。利用者の端末にある実データは見ていない。
- 1 行を 1 件と数える。用途と中身が同じで、条件（環境変数・OS・リポジトリの中か外か）だけが違う場所は 1 行にまとめ、条件ごとに書き分けた。
- 読むだけの場所と、手順書に記述だけがある場所も 1 件に数え、そう書いた。
- プラグインのスクリプトは 1 つも実行していない。コードから確定できないものは「未確認」とし、何を見れば分かるかを 4 章に書いた。

### 0.2 件数

| プラグイン | 件数 | 合う | 違う | 対象外 | 要判断 | 未確認 |
|---|---|---|---|---|---|---|
| extension-toolkit | 19 | 7 | 2 | 9 | 0 | 1 |
| credentials-manager | 7 | 4 | 2 | 1 | 0 | 0 |
| skill-router | 17 | 4 | 10 | 3 | 0 | 0 |
| anaguma | 27 | 2 | 22 | 2 | 1 | 0 |
| project-harness | 15 | 7 | 4 | 3 | 1 | 0 |
| maintenance | 19 | 4 | 10 | 5 | 0 | 0 |
| session-usage | 4 | 2 | 0 | 2 | 0 | 0 |
| convert-doc | 10 | 5 | 0 | 3 | 0 | 2 |
| connector | 11 | 6 | 3 | 1 | 0 | 1 |
| deep-test | 14 | 8 | 1 | 1 | 0 | 4 |
| deep-code-review | 8 | 6 | 0 | 1 | 0 | 1 |
| coding | 4 | 3 | 0 | 1 | 0 | 0 |
| meeting-minutes | 4 | 4 | 0 | 0 | 0 | 0 |
| 合計 | 159 | 62 | 54 | 32 | 2 | 9 |

件数は 1.1 から 1.13 までの表の行の数。1.14 の表にある行 ID は再掲で、数えていない。1.15 節の investigation の 12 件（合う 7、違う 1、対象外 3、要判断 1）も、この表には入れていない。

### 0.3 略記

| 記号 | 意味 |
|---|---|
| `<P>` | 対象プロジェクトの Git のルート |
| `<H>` | 利用者のホーム。求め方はプラグインごとに違う（2 章。表の「ホーム」の欄の H-1 などは 2 章の番号） |
| `<CC>` | Claude Code の設定フォルダ。`CLAUDE_CONFIG_DIR` があればその値、無ければ `<H>/.claude` |
| `<CX>` | Codex の設定フォルダ。`CODEX_HOME` があればその値、無ければ `<H>/.codex` |
| `<ID>` | 作業 ID（`yyyyMMdd_nn_topic`） |
| `<W>` | 作業フォルダ `<P>/.agent/.local/work/<ID>` |
| `S/` | 根拠の欄で、プラグインの `references/scripts/` |

根拠のパスは、1.1 から 1.13 までの表では `plugins/<名前>/` からの相対、それ以外の章では先頭にプラグイン名を付けた。

### 0.4 領域と判定

「領域」の欄は、新しい規則ならどこに置くものかを示す。

| 記号 | 領域 |
|---|---|
| A | 配布パッケージ（読み取り専用） |
| B | 導入単位のデータ（Claude Code の `CLAUDE_PLUGIN_DATA`、Codex の `PLUGIN_DATA`） |
| C | 利用者単位の領域 `~/.agent/.local/plugins/<プラグイン名>/` |
| D | OS の資格情報ストア |
| E | 作業フォルダ `.agent/.local/work/<作業 ID>/` |
| F | `.agent/` の Git 管理の部分 |
| G | プラグイン固有のデータ `.agent/.local/plugins/<プラグイン名>/` |
| 外 | どれにも当たらない（ホストの設定、対象リポジトリの成果物、OS の一時領域、外部のツールの場所、利用者が指定した場所） |

| 判定 | 意味 |
|---|---|
| 合う | 今の場所が、領域の場所と同じ |
| 違う | 今の場所が、領域の場所と違う。条件のどれか 1 つでも違えば「違う」とした |
| 対象外 | 領域が「外」のもの |
| 要判断 | 規則の文だけでは領域が決まらないもの |
| 未確認 | 場所か、書き込みの有無を、コードから確定できないもの |

フックが起動する同梱のスクリプトは、配布パッケージ（A）として数えた。C の「フックが実行するファイル」は、配布パッケージの外に置くものだけと読んだ（3.3 の J-10）。

## 1. プラグインごとの保存先

### 1.0 7 プラグインに共通の実行環境の部品

connector・convert-doc・credentials-manager・deep-test・extension-toolkit・meeting-minutes・skill-router は、`S/setup/check-workspace.mjs`・`setup_venv.sh`・`teardown_venv.sh` の同じ写しを持つ（`check-workspace.mjs` は 10 行目のプラグイン名だけが違う。差分とハッシュで確かめた）。各表の「作業用の実行環境」の行は、この部品の動きを指す。

| 項目 | 内容 | 根拠 |
|---|---|---|
| 場所（単独の作業） | `<W>/workspace/.venv/` | `extension-toolkit/S/setup/check-workspace.mjs:17-19,27-29,35` |
| 場所（親から分担した作業） | `<W>/workspace/<プラグイン名>/workspace/.venv/` | `extension-toolkit/S/setup/check-workspace.mjs:14-17,36` |
| 所有印 | `.venv/.agent-venv-owner`。プラグイン名と `.venv` の絶対パスを記録する | `extension-toolkit/S/setup/check-workspace.mjs:98-99,132` |
| 作る処理 | `python -m venv` と `pip install`（外部と通信する） | `extension-toolkit/S/setup/check-workspace.mjs:127-134` |
| 消す処理 | `--apply` を付けたとき、所有印が一致する `.venv` だけを消す | `extension-toolkit/S/setup/check-workspace.mjs:101-108` |
| 止まる条件 | `progress.md` が無い、`.agent/.local/` が Git の除外対象でないか追跡中 | `extension-toolkit/S/setup/check-workspace.mjs:34,46-51` |
| ホーム | 使わない | 同じファイルの全体 |

7 本とも、旧プラグイン `design-bridge` 用の分岐（`<P>/.agent` か `<P>/.claude` の下の `.local/plugins/design-bridge`）が残っている（`extension-toolkit/S/setup/check-workspace.mjs:20-26,89-93,135`）。10 行目の名前が違うので動かない。

### 1.1 extension-toolkit

ホームを求めるコードは無い。フックは ET-18 だけで、書き込みをしない。

| ID | 保存先（条件ごと） | 主体・読み書き | 置くもの・ファイル名 | ホーム | 根拠 | 領域 | 判定 |
|---|---|---|---|---|---|---|---|
| ET-01 | 単独: `<W>/workspace/.venv/`<br>分担: `<W>/workspace/extension-toolkit/workspace/.venv/` | スクリプト（手順が起動）。読み書き | 作業用の実行環境（PyYAML） | 使わない | `S/setup/check-workspace.mjs:14-19,27-36,97-108,127-134`、`S/setup/requirements.txt:7`、`skills/environment-setup-toolkit/references/python-venv.md:7-11` | E | 合う |
| ET-02 | `<W>/progress.md`、排他 `<W>/progress.md.lock/` | スキルの手順。読み書き | 進捗 | 使わない | `references/authoring.md:5`、`skills/environment-setup-toolkit/references/procedures.md:74` | E | 合う |
| ET-03 | `<W>/workspace/checks_result.json`（引数 `--output` で渡す） | スクリプト。書く | 機械検査の結果 | 使わない | `skills/extension-review/references/automated-checks.md:21`、`skills/extension-review/references/scripts/checks/run_checks.py:1913,1958-1970` | E | 合う |
| ET-04 | `<W>/workspace/evals-result.json`（引数 `--output` で渡す） | スクリプト。書く | 評価の結果 | 使わない | `references/guides/eval-guide.md:167-170` | E | 合う |
| ET-05 | リポジトリの中で、利用者が保存先を指定して保存を許可したとき: `<P>/.agent/.local/plugins/extension-toolkit/license-info.json`<br>指定が無いとき: 探さず、保存しない<br>リポジトリの外: 新規の保存先の定めが無い | スキルの手順。読み書き | 設定（著作権者・年・別名。氏名を含む） | 使わない | `references/policies/license-policy.md:83-90,184-185`、`skills/mit-license-toolkit/SKILL.md:71`、`skills/mit-license-toolkit/references/procedures.md:19-21,100` | G | 合う（中身は利用者の情報。3.3 の J-08） |
| ET-06 | 利用者が指定した既存の `license-info.json`（場所は任意） | スキルの手順。読む。「保存する」を選んだときは追記する | 設定（ET-05 と同じ形） | 使わない | `references/policies/license-policy.md:88`、`skills/mit-license-toolkit/references/procedures.md:19,100` | 外 | 対象外（利用者が指定した場所） |
| ET-07 | リポジトリの中: `<P>/.claude/.local/plugins/extension-toolkit/license-info.json`<br>リポジトリの外: `<H>/.claude/.local/plugins/extension-toolkit/license-info.json` | 記述だけ（ADR-029）。今の手順は探さず、読み書きしない | 設定（旧配置） | H-10 | `references/architecture/decisions-021-033.md:109,112`、`skills/mit-license-toolkit/SKILL.md:71` | G | 違う（`.claude/.local` の下。外ではホストの設定フォルダの下） |
| ET-08 | `<P>/plugins/<名前>/` の下のマニフェスト・`SKILL.md`・`README.md`・手順・進捗のひな形・`LICENSE`。一時 `<ファイル>.<UUID>.draft` と `.restore` を同じ場所に作る | スクリプト（`scaffold.mjs` の `create`・`add-skill` に `--apply`）。書く | 作るプラグインの本体 | 使わない | `S/native/scaffold.mjs:185-212,284-328`、`S/native/files.mjs:17`、`references/native.md:3` | 外 | 対象外（対象リポジトリの成果物） |
| ET-09 | `<P>/.claude-plugin/marketplace.json`、`<P>/.agents/plugins/marketplace.json`、`<P>/README.md` | スクリプト（`scaffold.mjs` の登録・解除・README の同期）。読み書き | カタログ | 使わない | `S/native/files.mjs:12-15`、`S/native/scaffold.mjs:219-279` | 外 | 対象外（対象リポジトリの成果物） |
| ET-10 | 新しいカタログのフォルダ `<target-path>/` の `.claude-plugin/marketplace.json`・`README.md`・`.gitignore` | スキルの手順。書く | カタログ、Git の除外設定 | 使わない | `skills/marketplace-toolkit/references/operations.md:33-40`、`skills/marketplace-toolkit/SKILL.md:73-77` | 外 | 対象外（成果物）。`.gitignore` の除外の行は記述が食い違う（`SKILL.md` は `/.agent/.local/`、`operations.md` は `<Claude設定名>/.local/`） |
| ET-11 | 対象のプラグインの `LICENSE` と両ホストの `plugin.json`、排他 `.license.lock/`、同じフォルダの一時ファイル | スクリプト（`apply_license.py` に `--apply`）。読み書き | ライセンス本文、マニフェスト | 使わない | `skills/mit-license-toolkit/references/scripts/license/apply_license.py:54-65,73-87,90-117` | 外 | 対象外（対象リポジトリの成果物） |
| ET-12 | プロジェクト: `<P>/.claude/settings.json`<br>利用者: `<CC>/settings.json` | スキルの手順（利用者が配置先に選んだとき）。読み書き | ホストの設定（フックの登録） | H-10 | `skills/hook-toolkit/SKILL.md:59-60,109-113`、`references/hosts/claude-code.md:15` | 外 | 対象外（ホストの設定） |
| ET-13 | 単体のエージェント: `<P>/.claude/agents/<名前>.md`、`<CC>/agents/<名前>.md`、`<P>/.codex/agents/<名前>.toml`<br>チームの定義: `<CC>/teams/<名前>.md` | スキルの手順。書く | ホストの定義ファイル | H-10 | `references/hosts/claude-code.md:12`、`skills/agent-toolkit/references/procedures.md:27,103`、`skills/agent-toolkit/references/team-design.md:123` | 外 | 対象外（ホストの設定） |
| ET-14 | 単体のコマンド: `<P>/.claude/commands/<名前>.md`、`<CC>/commands/<名前>.md` | スキルの手順。書く | ホストの定義ファイル | H-10 | `skills/command-toolkit/references/procedures.md:9-10`、`skills/command-toolkit/SKILL.md:12,47` | 外 | 対象外（ホストの設定） |
| ET-15 | 単体のスキル: `<P>/.claude/skills/<名前>/`、`<CC>/skills/<名前>/` | スキルの手順。書く | ホストの定義ファイル | H-10 | `skills/skill-toolkit/references/procedures.md:37` | 外 | 対象外（ホストの設定） |
| ET-16 | 生成するプラグインに教える置き場。永続データ: `${CLAUDE_PLUGIN_DATA}`（Codex は `${PLUGIN_DATA}`）、作業: `<P>/.agent/.local/work/<ID>/` | 記述だけ | フックのデータ、作業データ | 使わない | `references/hosts/claude-code.md:11`、`references/policies/conventions-general.md:53`、`references/policies/self-containment.md:93-94` | B・E | 合う（利用者単位の領域 C の記述は、このプラグインの中に無い） |
| ET-17 | 記載例: `<P>/.claude/.local/skills/<スキル名>/` の `state.json`・`settings.yaml`・`cache.jsonl`・`notes.md` | 記述だけ（「既存 Claude 専用の保存例」） | 状態・設定・キャッシュ | 使わない | `references/policies/state-files.md:141-151` | G | 違う（`.claude/.local` の下。生成するスキルに伝わる例） |
| ET-18 | 配布パッケージの `references/scripts/hooks/` | フック。実行するだけで、何も書かない | フックのスクリプト。外部の命令は PATH の `bash`・`jq`・`git` | 使わない | `adapters/claude-code.json:9,20,32`、`adapters/codex.json:9,19,30`、`S/hooks/enforce_toolkit_routing.sh:20-41` | A | 合う |
| ET-19 | 配布パッケージの `skills/mit-license-toolkit/references/scripts/license/__pycache__/` | スクリプト（`verify_license.py` が隣の `apply_license.py` を import する。使い方の例に `-B` が無い）。書く可能性がある | Python のバイトコード | 使わない | `skills/mit-license-toolkit/references/scripts/license/verify_license.py:5,27-28` | A | 未確認（U-09） |

### 1.2 credentials-manager

フックは検出して通知するだけで、値・状態・制御記録を書かない（CM-07）。

| ID | 保存先（条件ごと） | 主体・読み書き | 置くもの・ファイル名 | ホーム | 根拠 | 領域 | 判定 |
|---|---|---|---|---|---|---|---|
| CM-01 | `--apply user`: `<CC>/rules/security/credentials-management.md`<br>`--apply project`: `<P>/.claude/rules/security/credentials-management.md`（`<P>` は `CLAUDE_PROJECT_DIR`） | スクリプト。SessionStart のフックは引数なしで起動し、通知だけを出す。利用者が `--apply` を付けて起動したときだけ、無ければ書く | ホストの規則ファイル | H-1 | `S/hooks/install_rule_template.sh:78-94,106-107`、`README.md:30,121-123` | 外 | 対象外（ホストの設定） |
| CM-02 | プロジェクトを明示したとき: `<P>/.claude/.local/plugins/credentials-manager/credentials.json`<br>利用者の領域を明示したとき: `<H>/.claude/.local/plugins/credentials-manager/credentials.json` | スキルの手順（操作は利用者本人）。読み書き。フックとスクリプトは触らない | 認証情報（平文の JSON） | H-10 | `skills/credentials-manager/references/operations.md:9-26,42-44`、`README.md:280-289` | D | 違う（平文のファイル。`.claude/.local` の下） |
| CM-03 | `credentials.json.bak.<timestamp>`（置くフォルダは手順に書かれていない） | スキルの手順（利用者本人が修復を頼んだときだけ）。書く | 認証情報の退避（平文） | H-10 | `skills/credentials-manager/references/operations.md:60` | D | 違う（平文のファイル） |
| CM-04 | Windows: 資格情報マネージャー<br>Linux: Secret Service<br>ほかの OS: 停止する（ファイルには書かない） | スクリプト（利用者本人が自分の端末で `--apply` を付けて起動する）。読み書き | 認証情報。サービス名 `dmajima.credentials.v1.<ホスト>.<別名>`、アカウント `local` | 使わない | `S/local_vault.py:24-34,54-60,65-82`、`references/local-vault.md:5-20` | D | 合う |
| CM-05 | 単独: `<W>/workspace/.venv/`<br>分担: `<W>/workspace/credentials-manager/workspace/.venv/` | スクリプト。読み書き | 作業用の実行環境（keyring） | 使わない | `S/setup/check-workspace.mjs:10,14-19,127-134`、`references/local-vault.md:24,35` | E | 合う |
| CM-06 | `<W>/progress.md`、排他 `<W>/progress.md.lock/` | スキルの手順。読み書き | 進捗（工程だけ。値・別名は書かない） | 使わない | `references/local-vault.md:11-13`、`skills/credentials-reader/SKILL.md:40` | E | 合う |
| CM-07 | 配布パッケージの `references/scripts/hooks/` | フック。実行するだけで、何も書かない | フックのスクリプト。外部の命令は PATH の `bash`・`jq` | 使わない | `adapters/claude-code.json:8,20,33`、`adapters/codex.json:8,19,31` | A | 合う |

### 1.3 skill-router

保存先の基点は 2 つある。`<base>` は索引・設定・記録・ログ、`<venv-base>` は実行環境と、依存の導入を有効にする設定の基点。

| 条件 | 場所 | 使う基点 | 根拠 |
|---|---|---|---|
| P1: Claude Code で、`CLAUDE_PLUGIN_DATA` が絶対パスで、作れて書けるとき | `${CLAUDE_PLUGIN_DATA}/` | `<base>` と `<venv-base>` | `skill-router/S/commands/resolve_base.sh:86-98,132,145`、`skill-router/S/routing/config_io.py:230-242,280-282,307` |
| P2: Claude Code で P1 が使えず、`CLAUDE_PROJECT_DIR`（無ければ作業ディレクトリ）から上に `.git` があり、途中にリンクが無いとき | `<P>/.claude/.local/plugins/skill-router/` | `<base>` だけ | `skill-router/S/commands/resolve_base.sh:59-81,133-138`、`skill-router/S/routing/config_io.py:170-179,284-288` |
| P3: Claude Code で、上のどれも使えないとき | `<CC>/.local/plugins/skill-router/` | `<base>` と `<venv-base>` | `skill-router/S/commands/resolve_base.sh:115-127,139,146`、`skill-router/S/routing/config_io.py:208-227,290,307` |
| P4: Codex のとき（`PLUGIN_DATA` は見ない） | `<CX>/.local/plugins/skill-router/` | `<base>` と `<venv-base>` | `skill-router/S/commands/resolve_base.sh:117-118,130,143`、`skill-router/S/routing/config_io.py:215-219,278-279,305-306` |

| ID | 保存先（条件ごと） | 主体・読み書き | 置くもの・ファイル名 | ホーム | 根拠 | 領域 | 判定 |
|---|---|---|---|---|---|---|---|
| SR-01 | `<venv-base>/runtime/workspace/.venv/`、印 `.venv/.skill-router-runtime` と `runtime/workspace/.venv-ready`<br>作りかけが残っているとき: `<venv-base>/runtime/recovery-<n>/workspace/` | フック。SessionStart が作り、SessionStart と UserPromptSubmit が実行する | フックの実行環境（標準ライブラリだけ） | H-2 | `S/commands/resolve_base.sh:186-238`、`S/hooks/build_index_on_start.sh:25,41-48`、`S/hooks/route_prompt.sh:33,39` | C | 違う（P1 は導入単位のデータ、P3・P4 はホストの設定フォルダの下） |
| SR-02 | `<venv-base>/.venv/`（印 `.venv/.skill-router-venv`）と、`<venv-base>` の直下の `.venv-ready`・`.venv-last-used`・`.venv-rebuild-count`・`.venv-construct-failed`・`.venv.lock`・`venv-construct.log`・`venv-lifecycle.log` | フック。SessionStart が pip で依存を取得して作り、両方のフックが実行する。有効化（SR-03）のときだけ | フックの実行環境（埋め込み用）、その状態とログ | H-2・H-3 | `S/routing/venv_lifecycle.py:131-140,357-362,458-466,478-484,502,618-722,757-762`、`S/commands/resolve_base.sh:152-182` | C | 違う（SR-01 と同じ） |
| SR-03 | `<venv-base>/config.json` の `embedding`・`venv.ttl_hours` | 利用者が書き、フックが読む。リポジトリの中（P2）は見ない | 依存の導入とモデルの取得を有効にする設定（`embedding.enabled` が true のときだけ動く） | H-3 | `S/routing/config_io.py:310-342`、`S/routing/venv_lifecycle.py:254-284`、`README.md:234`、`references/templates/CLAUDE.md:22-26` | C | 違う（SR-01 と同じ） |
| SR-04 | 既定: `<venv-base>/embeddings_cache/models/`<br>`embedding.cache_dir` があるとき: その場所<br>Windows で既定のパスが 100 文字を超えるとき: `<H>/AppData/Local/skill-router/models/` | フック。SessionStart が取得し、両方のフックが読み込んで動かす | モデル（ONNX） | H-3・H-4 | `S/routing/embedding_client.py:135-155,176-210,249-261` | C | 違う（SR-01 と同じ。加えて OS のキャッシュの場所。POSIX 用の `<H>/.cache/skill-router/models` は定義だけで使われない） |
| SR-05 | `<base>/config.json` | フックが読み、無ければ既定値で作る。利用者が編集する | 設定（重み・しきい値）。P1・P3・P4 では SR-03 と同じファイルになる | H-3 | `S/routing/route.py:159-181`、`S/routing/build_index.py:393-416` | B | 違う（P1 だけ合う） |
| SR-06 | `<base>/index-<32 桁>.json`、一時 `<base>/.router-*.tmp`。旧 `<base>/index.json` は読むだけ | フック。SessionStart が書き、UserPromptSubmit が読む | 索引（キャッシュ） | H-3 | `S/routing/index_store.py:27-46`、`S/routing/build_index.py:422-432`、`S/routing/config_io.py:146-156` | B | 違う（P1 だけ合う） |
| SR-07 | `<base>/index.log`・`route.log`（それぞれ `.1` から `.3`）・`error.log` | フック。書く | ログ | H-2・H-3 | `S/routing/build_index.py:108-128,616-630`、`S/routing/route.py:122-148,804-814`、`S/hooks/route_prompt.sh:41-55` | B | 違う（P1 だけ合う） |
| SR-08 | `<base>/sessions/<セッション ID>/context.jsonl`・`route_decisions.jsonl`、`<base>/.gitignore`。旧 `prompts.jsonl` は整理のときに消すだけ | フック。読み書き。30 日を過ぎたものは、承認の後にコマンドが消す | 会話ごとの状態（言及したスキルの識別子と判定） | H-3 | `S/routing/session_state.py:107-173,187-215`、`S/commands/clean_old_sessions.py:15-50` | B | 違う（P1 だけ合う） |
| SR-09 | Claude Code: P1・P2・P3 のどれかの `disabled`<br>Codex: P4 の `disabled` | コマンド（`toggle.sh`）が `<base>` に作り、全部の場所から消す。両方のフックが読む | フックを止める印 | H-2 | `S/commands/resolve_base.sh:264-297`、`S/commands/toggle.sh:50-81`、`S/hooks/build_index_on_start.sh:22-24`、`S/hooks/route_prompt.sh:25-27` | B か C | 違う（P2 から P4 は `.claude`・`.codex` の下。リポジトリの中の印でもフックが止まる。3.3 の J-04） |
| SR-10 | `<base>/embeddings_cache/vectors.npz`・`manifest.json`（一時 `.tmp`） | フック。読み書き | ベクトルのキャッシュ | H-3 | `S/routing/embedding_enrich.py:54-56,107-116,252-281` | B | 違う（P1 だけ合う） |
| SR-11 | 単独: `<W>/workspace/.venv/`<br>分担: `<W>/workspace/skill-router/workspace/.venv/` | スクリプト。読み書き | 作業用の実行環境 | 使わない | `S/setup/check-workspace.mjs:10,14-19,127-134` | E | 合う |
| SR-12 | `<W>/progress.md` | スキルの手順。読み書き | 進捗 | 使わない | `skills/skill-router/SKILL.md:10` | E | 合う |
| SR-13 | OS の一時領域（`mktemp`） | フック。書いて消す | 標準エラー出力の写し | 使わない | `S/hooks/build_index_on_start.sh:31-36` | 外 | 対象外（OS の一時領域） |
| SR-14 | `SKILL_ROUTER_RESEARCH_DIR` の下の `s1_session_id.log`・`s2_hook_concat.log`・`s4_session_start_clear.log`。変数が無ければ書かない | 開発者が起動する調査用のスクリプト。書く | 調査のログ | 使わない | `S/research/s1_session_id.py:20-24,44`、`S/research/s2_hook_concat.py:25-28,46`、`S/research/s4_session_start_clear.py:23-26,46` | 外 | 対象外（指定した場所） |
| SR-15 | Claude Code: `<CC>/settings.json`、`<CC>/plugins/installed_plugins.json`、`<P>/.claude/settings.json`、`<P>/.claude/settings.local.json`<br>Codex: `<CX>/config.toml`、`<CX>/plugins/cache/` | フック。読むだけ | ホストの設定と導入の記録 | H-3 | `S/routing/build_index.py:458-467`、`S/routing/installed.py:105`、`S/routing/codex_registry.py:20,62` | 外 | 対象外（ホストの設定） |
| SR-16 | 配布パッケージの `references/scripts/hooks/`・`routing/`・`commands/` | フック。実行するだけ（バイトコードも書かない） | フックのスクリプト。SR-01 を作る python は PATH の `python3`・`python` | 使わない | `adapters/claude-code.json:9,21`、`adapters/codex.json:8,19`、`S/hooks/build_index_on_start.sh:14`、`S/commands/resolve_base.sh:24-36` | A | 合う |
| SR-17 | `<P>/docs/commands.md`、無ければ `<P>/.agent/references/commands.md` | スクリプト（手動推薦）。読むだけ | コマンドの一覧表 | 使わない | `S/suggest.mjs:38-46` | F | 合う（読むだけ） |

### 1.4 anaguma

Claude Code だけで動く。Codex のフック 4 本は何もせずに終わり、入口の `bb.sh` も最初に止まる（`S/entry/bb.sh:887-892`）。書き込みは `S/core/safe_io.py` に集まっていて、書く途中で落ちると、同じフォルダに一時 `.<16 桁>.tmp` が残る（`references/ops/incident.md:236`）。

| 記号 | 場所 | 根拠 |
|---|---|---|
| `<AH>`（ホーム側の基点） | `<H>/.claude/.local/plugins/anaguma` | `anaguma/S/core/names.py:21`、`anaguma/S/entry/bb.sh:246,454`、`anaguma/S/hooks/guard.sh:1967` |
| `<AD>`（診断の記録の基点） | 作業ディレクトリのリポジトリが `.claude/.local/` を Git で除外し、対象と重ならず、経路にリンクが無いとき: `<作業リポジトリ>/.claude/.local/plugins/anaguma`<br>それ以外: `<AH>` | `anaguma/S/core/paths.py:397-421` |
| `<AT>`（対象ごとのフォルダ） | 自社の資産: `<AD>/targets/<対象>-<8 桁>`<br>顧客の資産: `<AD>/customers/<顧客>-<8 桁>/targets/<対象>-<8 桁>` | `anaguma/S/core/paths.py:288-303` |

| ID | 保存先（条件ごと） | 主体・読み書き | 置くもの・ファイル名 | ホーム | 根拠 | 領域 | 判定 |
|---|---|---|---|---|---|---|---|
| AN-01 | `<AH>/control/<セッション ID>/window.json`、片づけの一時 `.window.json.tidy.*` | スクリプト（`bb.sh`）が書き、フックが道具の呼び出しのたびに読んで、期限切れを消す | 守りの制御記録（診断区間の印） | H-5・H-6 | `S/core/paths.py:91-96`、`S/core/window.py:200,204-212`、`S/hooks/guard.sh:1141-1155,1980`、`S/hooks/seal.sh:392-414` | C | 違う（`.claude/.local` の下） |
| AN-02 | `<AH>/control/<セッション ID>/seal.json`・`resumed`、終わったセッションは `<AH>/sealed-ended/<セッション ID>.json`、その下の `released/`・`broken/` | スクリプトとフックが書く。フックが移す・戻す・読む | 守りの制御記録（封印） | H-5・H-6 | `S/core/paths.py:135-146`、`S/core/window.py:256-268`、`S/hooks/seal.sh:149-151,1146,1341-1348,1459-1469,1638-1647` | C | 違う（同上） |
| AN-03 | `<AH>/pending/<SHA-256>.json`、`<AH>/control/<セッション ID>/canary.json`・`canary-seen/<SHA-256>.json` | スクリプトが `pending` を、フックが `canary` を書く | 守りの制御記録（フックが効いているかの自己確認） | H-5・H-6 | `S/core/paths.py:99-100,149-154,220-228`、`S/core/window.py:309-326`、`S/hooks/guard.py:1628-1630,1701-1703`、`S/hooks/guard.sh:582-587` | C | 違う（同上） |
| AN-04 | `<AH>/clear-handoff/` の `ended/`・`started/`・`broken/`、比べる時刻の一時 `<AH>/.seal-ref.*` | フック。読み書き | 守りの制御記録（`/clear` で封印を持ち越す） | H-5 | `S/hooks/seal.sh:98-101,1149-1153,561-568,623-630` | C | 違う（同上） |
| AN-05 | `<AH>/control/<セッション ID>/answers/`・`answers-used/` | フックが利用者の回答を書き、スクリプトが使用済みの印を書く | 守りの制御記録（承認の質問への回答） | H-6 | `S/core/askbind.py:48-49,427-450,507-509`、`S/hooks/guard.py:1793` | C | 違う（同上） |
| AN-06 | `<AH>/control/<セッション ID>/nonce/`・`witness/` | スクリプトが `nonce` を、フックが `witness` を書く | 守りの制御記録（送信の命令がフックを通ったことの記録） | H-6 | `S/core/paths.py:103-116`、`S/probe/witness.py:105-108`、`S/hooks/guard.py:1400-1402` | C | 違う（同上） |
| AN-07 | `<AH>/control/<セッション ID>/hook.jsonl`、判定の一時 `.guard-tmp.*/` | フック。書く | 守りの制御記録（判定の記録） | H-5・H-6 | `S/core/paths.py:119-120`、`S/hooks/guard.py:1188`、`S/hooks/guard.sh:426-468,519-530,558` | C | 違う（同上） |
| AN-08 | `<AH>/control/STOP`、`<AH>/control/<セッション ID>/STOP` | 利用者が作り、フックとスクリプトが読む | 守りの制御記録（送信を止めるファイル） | H-5・H-6 | `S/core/paths.py:127-132`、`S/hooks/guard.sh:259`、`references/ops/incident.md:59-60` | C | 違う（同上） |
| AN-09 | 診断区間の中: `<AH>/control/<セッション ID>/probe.pid`<br>外: `<AH>/work/<実行 ID>/probe.pid` | スクリプト。書いて消す | 送信しているプロセスの番号 | H-6 | `S/core/paths.py:123-124`、`S/probe/probe_net.py:1009-1018`、`references/ops/incident.md:70` | C | 違う（同上） |
| AN-10 | `<AH>/work/<実行 ID>/.venv/`、`venv.json` | スクリプトが作る（`--without-pip`。通信しない）。フックがこの python で `guard.py` を動かす | フックの実行環境と、その照合の記録 | H-5・H-6 | `S/entry/bb.sh:600-617`、`S/setup/setup_venv.sh:169-180,250`、`S/entry/dispatch.py:567-582`、`S/hooks/guard.sh:533-542,590-605` | C | 違う（同上） |
| AN-11 | `<AH>/work/<実行 ID>/state.json`・`canary.ran`・`tree-before.json`・`tree-after.json` | スクリプト。読み書き | 実行の状態、対象が変わっていないことの記録 | H-6 | `S/core/paths.py:207-212`、`S/core/window.py:506-512`、`S/entry/bb.sh:777-785`、`S/tree/tree_guard.py:106,1052-1053,1268` | C | 違う（同上） |
| AN-12 | `<AH>/work/<実行 ID>/` の `inbox/`・`workspace/`・`packets/`・`tmp/` | スクリプトとスキルの手順。読み書き。実行の終わりに消える（異常終了では残る） | 作業データ | H-6 | `S/core/paths.py:183-196`、`S/entry/dispatch.py:583-584`、`README.md:393` | E | 違う（作業フォルダでなく、ホームの `.claude/.local` の下） |
| AN-13 | `<AH>/registry/targets/<対象の鍵>.json`、排他 `<AH>/registry/locks/*.lock` | スクリプト。読み書き | 守りの制御記録（登録簿。範囲・承認・台帳のハッシュと、保存先の固定） | H-6 | `S/core/paths.py:231-246`、`S/core/registry.py:93-109,151-157`、`S/runlog/run_log.py:176-198` | C | 違う（同上） |
| AN-14 | `<AH>/registry/outputs/<対象の鍵>.json` | スクリプト。読み書き | 成果物の置き場所の記録 | H-6 | `S/core/outputs.py:224-231,312-331` | C | 違う（同上） |
| AN-15 | `<AH>/shared/locks/<対象の鍵>.lock`、`<AH>/shared/rate/<宛先の鍵>.json` | スクリプト。読み書き | 守りの制御記録（送信の排他と間隔） | H-6 | `S/core/paths.py:161-166`、`S/probe/probe_net.py:941-963,978-1006` | C | 違う（同上） |
| AN-16 | `<AH>/shared/git-empty/<乱数>/` | スクリプト。作って消す | 対象の Git の設定を読むときの空のフォルダ | H-6 | `S/core/paths.py:169-172`、`S/tree/git_ro.py:1011-1032` | C | 違う（同上） |
| AN-17 | `<AT>/scope.json` | スクリプト。読み書き | 範囲の設定。通信を有効にする設定（照会の事前承認 `intel_preapproval`、`network`・プロキシ）を含む | H-6 | `S/scope/scope_guard.py:38,342`、`S/intel/intel_net.py:918-927` | C | 違う（`.claude/.local` の下。条件によって作業リポジトリの中） |
| AN-18 | `<AT>/runs/<実行 ID>/plan.json`・`approval.json`・`ask-<段>.json` | スクリプト。読み書き | 送信の計画と、利用者の承認 | H-6 | `S/scope/plan.py:1036`、`S/scope/ask.py:728,1216`、`S/scope/scope_guard.py:741` | C | 違う（同上） |
| AN-19 | `<AT>/acceptance.json`・`ledger.jsonl`・`evidence/<指摘>/<SHA-256>.txt` | スクリプト。読み書き | 指摘台帳、受容の記録、証拠の断片 | H-6 | `S/ledger/acceptance.py:41,374-376`、`S/ledger/ledger.py:53,1113-1127,1187` | G | 違う（`.agent` でなく `.claude` の下。条件によってホーム側） |
| AN-20 | `<AT>/runs/<実行 ID>/runlog.jsonl`・`probe-results.json`・`report.json`・`tree-before.json`・`tree-after.json` | スクリプト。読み書き | 実行の記録 | H-6 | `S/runlog/run_log.py:35,502-505`、`S/probe/probe_net.py:1486-1494`、`S/core/outputs.py:415-432,444-445`、`S/tree/tree_guard.py:1232-1237` | G | 違う（同上） |
| AN-21 | `<AT>/reports/<実行 ID>/` | スクリプト。読むだけ（版 0.1.0 が書いた物） | 旧版の報告書 | H-6 | `S/core/outputs.py:38,486-498` | G | 違う（旧配置） |
| AN-22 | `<AD>/cache/intel/`。基点が決まらないときはメモリだけ | スクリプト。読み書き | 依存の照会のキャッシュ | H-6 | `S/intel/intel_net.py:871-889` | G | 違う（`.agent` でなく `.claude` の下） |
| AN-23 | 対象がリポジトリのとき: `<対象のリポジトリ>/.agent/.local/plugins/anaguma/<名前>/` の `consents/`・`yyyyMMdd_reports/` | スクリプト。書く | 成果物（報告書、承諾の記録と承諾書の写し） | 使わない | `S/core/names.py:24`、`S/core/outputs.py:207-218,334-347`、`S/scope/consent.py:32-33,728-753`、`S/report/report_render.py:1647-1665` | G | 合う |
| AN-24 | 対象がリポジトリでない、対象の中に置けないとき: `<H>/.agent/.local/plugins/anaguma/<名前>/` の `consents/`・`yyyyMMdd_reports/` | スクリプト。書く | 成果物（同上） | H-6 | `S/core/outputs.py:144-152,297-304,341-345`、`README.md:288-295` | C か 外 | 要判断（場所は C の中だが、中身は成果物。3.3 の J-02） |
| AN-25 | `<対象>/.anaguma/acceptance.json` | スクリプト。読むだけ | 対象の側の、受容の提案 | 使わない | `S/core/names.py:27`、`S/ledger/acceptance.py:39,189-195` | 外 | 対象外（対象リポジトリの資料） |
| AN-26 | `<H>/.claude/projects/*/<セッション ID>.jsonl`<br>`CLAUDE_CONFIG_DIR` がホームの下のとき: `<CC>/projects/*/<セッション ID>.jsonl` も見る | フックとスクリプト。更新時刻だけを見る（中身は読まない） | ホストの会話の記録 | H-5・H-6 | `S/entry/dispatch.py:397-453`、`S/hooks/seal.sh:815-863` | 外 | 対象外（ホストの記録） |
| AN-27 | 配布パッケージの `references/scripts/hooks/` | フック。実行するだけ | フックのスクリプト。`bash` は `"$BASH" -p`、python は AN-10 | 使わない | `adapters/claude-code.json:11,24,36,48`、`adapters/codex.json:10,21,32,43` | A | 合う |

### 1.5 project-harness

フックは同期の基準を読むだけで、何も書かない（PH-15）。

| ID | 保存先（条件ごと） | 主体・読み書き | 置くもの・ファイル名 | ホーム | 根拠 | 領域 | 判定 |
|---|---|---|---|---|---|---|---|
| PH-01 | `<P>/.agent/project.md`、`<P>/.agent/references/**`、`<P>/.agent/references/.sync-state.json`（一時 `.<UUID>.draft`） | スクリプトとスキルの手順。読み書き | 案件の文書、同期の基準 | 使わない | `S/harness.mjs:13-21,139`、`S/sync-state.mjs:4`、`S/project-files.mjs:75-88`、`references/authoring-spec.md:76` | F | 合う |
| PH-02 | `<P>/CLAUDE.md`・`AGENTS.md`・`.gitignore` | スクリプト（利用者の承認の後）。読み書き | 入口の文書、除外の行 `/.agent/.local/` | 使わない | `S/harness.mjs:20-21,54-60`、`references/authoring-spec.md:80` | 外 | 対象外（対象リポジトリの成果物） |
| PH-03 | `<P>/.agent/references/design/screens.json`・`design/README.md` | スクリプト（`screens.mjs`）。読み書き | 画面の台帳と一覧 | 使わない | `S/screens/registry.mjs:5-8`、`S/screens.mjs:233-246,268-275` | F | 合う |
| PH-04 | `<P>/specs/screens/<画面>.md`、`<P>/mocks/<画面>.html`・`_tokens.html`・`_layout.html`、`<P>/specs/assets/<画面>.png`（一時 `.capture-<16 桁>.tmp`） | スキルの手順が設計書とモックを、スクリプト（`capture.py`）が画像を書く | 画面の設計書・モック・画像 | 使わない | `S/screens/registry.mjs:9,47`、`skills/mock-capture/references/scripts/capture/capture.py:490-498,515-540`、`references/authoring-spec.md:77-78` | 外 | 対象外（対象リポジトリの成果物） |
| PH-05 | `<P>/.agent/references-backup-<yyyyMMdd>/` | スキルの手順（作り直しで「退避」を選んだとき）。書く | `.agent/references/` の退避 | 使わない | `skills/harness-init/references/procedures.md:21-27` | F か G | 要判断（場所は F。退避を Git 管理の側に置くかは規則に無い。3.3 の J-01） |
| PH-06 | `<P>/.agent/.local/plugins/project-harness/screens.lock` | スクリプト。適用の間だけ置く | 排他 | 使わない | `S/screens.mjs:25-26,352`、`S/project-files.mjs:102-110`、`references/authoring-spec.md:79` | G | 合う |
| PH-07 | `<W>/progress.md`、排他 `progress.md.lock/`、下書き `progress.md.<UUID>.draft`、番号の予約 `<P>/.agent/.local/work/yyyyMMdd_nn_.lock/` | スクリプト（`work.mjs`）。読み書き | 進捗 | 使わない | `S/work.mjs:10,48-74,96-110` | E | 合う |
| PH-08 | `<W>/design-<画面>-<版>/` の `spec.md.txt`・`mock.html.txt`・`handoff.md` | スクリプト（`local-design.mjs`）。書く | 設計書とモックの版の写し | 使わない | `S/local-design.mjs:9-11,73-80,134-143` | E | 合う |
| PH-09 | `<W>/capture-log.jsonl`、`<W>/capture-pending/<画面>.png`・`.json` | スクリプト（`capture.py`）。読み書き | 撮影の記録、承認待ちの画像 | 使わない | `skills/mock-capture/references/scripts/capture/capture.py:68-69,555-585,707-720` | E | 合う |
| PH-10 | `<P>/.agent/.local/plugins/design-bridge/capture/` の `.venv/`・`ms-playwright/`・`owner.json`。撤去の途中は `capture.removing-<16 桁>/` | スクリプト（`setup_venv.sh`）。作るときだけ PyPI と Playwright の配布元から取得する。承認は毎回の引数 `--allow-download <要約値>` で受け、設定としては保存しない。フックは使わない | 撮影の実行環境 | 使わない | `S/setup/check-workspace.mjs:12,95-100,446-453,525-532`、`references/capture-environment.md:3,15-21`、`README.md:291` | G | 違う（名前が旧プラグインの `design-bridge`） |
| PH-11 | `<H>/.agent/.local/plugins/design-bridge/capture-environments.json`、排他 `capture-environments.lock/` | スクリプト（`setup_venv.sh`・`teardown_venv.sh`）。読み書き | 制御記録（PH-10 を信頼してよいかの台帳） | H-7 | `S/setup/check-workspace.mjs:21-25,169-183`、`references/capture-environment.md:31-33` | C | 違う（場所の形は C と同じ。名前が旧プラグインの `design-bridge`） |
| PH-12 | OS の一時領域の `design-bridge-git-*/` | スクリプト。作って消す | 案件の設定を読ませないための、空の Git フォルダ | 使わない | `S/git-boundary.mjs:173-200` | 外 | 対象外（OS の一時領域） |
| PH-13 | 案件: `<P>/.agent/design-bridge.json`、`<P>/.agent/.local/plugins/design-bridge/` の `pending.tsv`・`bundle/`・`last-push.json`・`.venv/`（`.agent` を `.claude` に読み替えた場所も同じ）<br>利用者: `<H>/.agent/.local/plugins/design-bridge/user-config.json`（同じく `.claude` も）<br>旧版の Chromium: Windows の既定は `%LOCALAPPDATA%\ms-playwright` | 読まず、書かず、消さない（利用者に手で消すよう案内する） | 旧プラグインの設定・状態・実行環境の残り | H-10 | `README.md:351-360`、`references/local-design.md:164-174` | C・G | 違う（旧配置の残り。今のコードは触らない） |
| PH-14 | `<P>/.claude/CLAUDE.md`、`<P>/.claude/references/**`、`<P>/.claude/.local/work/<ID>/` | スクリプト（移行の下見）。読むだけ | 旧配置の文書と作業 | 使わない | `S/legacy-preview.mjs:25,93-98,121-134` | F・E | 違う（旧配置。読むだけ） |
| PH-15 | 配布パッケージの `references/scripts/hooks/`。読む物は `<P>/.agent/references/.sync-state.json` | フック（SessionStart）。読むだけ | フックのスクリプト。外部の命令は PATH の `bash`・`git`・`node` | 使わない | `adapters/claude-code.json:9`、`adapters/codex.json:9`、`S/hooks/freshness_check.sh:27-48,61`、`S/hooks/codex_freshness.sh:3` | A | 合う |

### 1.6 maintenance

フックは無い。MT-01 から MT-10 は両ホスト共通の現行のスクリプト、MT-11 から MT-18 は同梱されている旧 Claude Code 専用のスクリプト。旧版は現行の手順が使わない（`skills/cleanup-workspace/references/procedures.md:6`、`skills/sync-settings/references/procedures.md:3`）。

| ID | 保存先（条件ごと） | 主体・読み書き | 置くもの・ファイル名 | ホーム | 根拠 | 領域 | 判定 |
|---|---|---|---|---|---|---|---|
| MT-01 | Claude Code: `<CC>/.local/plugins/maintenance/portable-mappings.json`<br>Codex: `<CX>/.local/plugins/maintenance/portable-mappings.json` | スクリプト（`sync-settings.mjs`）。読み書き | 設定（同期先のリポジトリの URL・ブランチ・項目） | H-8 | `S/sync/sync-settings.mjs:131-134,164-168,233`、`references/portable-settings.md:13` | C | 違う（ホストの設定フォルダの下） |
| MT-02 | `<CC>` か `<CX>` の `.local/plugins/maintenance/backup/<UUID>/` | スクリプト。書く | 上書き・削除する前の設定の退避（プロジェクトの分もここに入る） | H-8 | `S/sync/sync-settings.mjs:223,229-232`、`references/portable-settings.md:21` | C か B | 違う（同上） |
| MT-03 | `<CC>` か `<CX>` の `.local/plugins/maintenance/sync.lock/` | スクリプト。適用の間だけ置く | 排他 | H-8 | `S/sync/sync-settings.mjs:224-226,234` | C か B | 違う（同上） |
| MT-04 | 利用者: `<CC>` の `settings.json`・`CLAUDE.md`・`skills/`・`rules/`・`agents/`・`hooks/`、`<CX>` の `config.toml`・`AGENTS.md` と同じフォルダ<br>プロジェクト: `<P>/.claude/`・`<P>/.codex/` の同じ項目、`<P>/.agents/skills/`、`<P>/AGENTS.md`（一時 `.<UUID>.tmp`） | スクリプト（承認の後）。読み書き | ホストの設定（同期の適用先） | H-8 | `S/sync/sync-settings.mjs:45-54,136-137,153,181-184,233` | 外 | 対象外（ホストの設定） |
| MT-05 | `<W>/workspace/` の下の新しいフォルダ | スキルの手順（`git clone`）とスクリプト。読み書き | 同期先の複製 | 使わない | `references/portable-settings.md:18`、`S/sync/sync-settings.mjs:171-174` | E | 合う |
| MT-06 | `<P>/.agent/.local/cleanup-config.json`、排他 `cleanup-config.json.lock/`、一時 `.<UUID>.tmp` | スクリプト（`cleanup-config.mjs`）。読み書き | 設定（整理のしきい値） | 使わない | `S/cleanup/cleanup-config.mjs:27-40,66-73`、`references/cleanup-preview.md:30` | G | 違う（`.agent/.local/` の直下で、`plugins/maintenance/` の下でない） |
| MT-07 | `<P>/.agent/.local/work/` | スクリプト（`cleanup-preview.mjs`）。読むだけ | 整理の候補の下見 | 使わない | `S/cleanup/cleanup-preview.mjs:24-34` | E | 合う（読むだけ） |
| MT-08 | `<W>/progress.md`、排他 `<W>/progress.md.lock/` | スキルの手順。読み書き | 進捗 | 使わない | `references/portable-settings.md:33-35` | E | 合う |
| MT-09 | `<CC>/settings.json`、`<CC>/plugins/installed_plugins.json` | スクリプト（プラグインの更新）。読むだけ | ホストの設定と導入の記録 | H-8 | `S/update/enabled-plugins.mjs:12-18` | 外 | 対象外（ホストの設定） |
| MT-10 | 全体の更新: `<CX>`<br>案件だけの更新: `CODEX_HOME` が `<P>/.agent/.local/` の下にあるときの、そのフォルダ | スクリプト（`codex-update.mjs`）が場所を確かめ、書くのは Codex の CLI | Codex の設定フォルダ | H-8 | `S/update/codex-update.mjs:28-33`、`references/hosts/codex.md:8` | 外 | 対象外（ホストの設定フォルダ。場所は利用者が決める） |
| MT-11 | `<H>/.claude/.local/plugins/maintenance/sync-config.json` | 旧スクリプト（`sync.sh`）。読み書き | 設定（前回の取得元と履歴） | H-9 | `skills/sync-settings/references/scripts/sync/sync.sh:72-77,458,674` | C | 違う（旧配置） |
| MT-12 | `<H>/.claude/.local/plugins/maintenance/sync-mappings.json` | 旧スクリプト（`sync-mappings.sh` が書く。`sync.sh`・`sync-push.sh` は読んで、同期の時刻を書く） | 設定（同期先の URL の対応） | H-9 | `skills/sync-settings/references/scripts/sync/sync-mappings.sh:61-66,98-108`、`skills/sync-settings/references/scripts/sync/sync-push.sh:59,411`、`skills/sync-settings/references/scripts/sync/sync.sh:78,666` | C | 違う（旧配置） |
| MT-13 | `<H>/.claude/.local/plugins/maintenance/repo/`（取得）・`repo-push/`（送信） | 旧スクリプト。読み書き | 同期先の複製 | H-9 | `skills/sync-settings/references/scripts/sync/sync.sh:79,237`、`skills/sync-settings/references/scripts/sync/sync-push.sh:60,176` | E | 違う（旧配置） |
| MT-14 | `<H>/.claude/.local/plugins/maintenance/backup/<yyyyMMdd_HHmmss>/` | 旧スクリプト。書く | 上書きする前の設定の退避 | H-9 | `skills/sync-settings/references/scripts/sync/sync.sh:80,464-476` | C か B | 違う（旧配置） |
| MT-15 | `<H>/.claude/.local/plugins/maintenance/cleanup-config.json` | 旧スクリプト（`cleanup-config.sh` は `--legacy-claude` が要る）。読み書き。旧設定を名指しされたときは今も使う | 設定（整理のしきい値） | H-9 | `skills/cleanup-workspace/references/scripts/cleanup/cleanup-config.sh:13-23,92-102`、`skills/cleanup-workspace/references/scripts/cleanup/cleanup.sh:56-61`、`references/hosts/claude-code.md:13-15` | C か G | 違う（旧配置） |
| MT-16 | `<H>/.claude/` の `settings.json`・`CLAUDE.md`・`skills/`・`rules/`・`agents/`・`hooks/` | 旧スクリプト。読み書き | ホストの設定（同期の適用先） | H-9 | `skills/sync-settings/references/scripts/sync/sync.sh:81-83,603-650` | 外 | 対象外（ホストの設定） |
| MT-17 | `<H>/.claude/.local/work/`、`<P>/.claude/.local/work/` | 旧スクリプト（`cleanup.sh`）。読んで、古い作業を消す | 旧配置の作業フォルダ | H-9 | `skills/cleanup-workspace/references/scripts/cleanup/cleanup.sh:119-123,202,411,426-429` | E | 違う（旧配置） |
| MT-18 | OS の一時領域（`mktemp`）、固定の名前 `/tmp/sync_err.<PID>`・`/tmp/sync_merge_err.<PID>` | 旧スクリプト。書いて消す | 差分の一覧、エラー出力 | 使わない | `skills/sync-settings/references/scripts/sync/sync.sh:315-316,604,617`、`skills/sync-settings/references/scripts/sync/sync-push.sh:377` | 外 | 対象外（OS の一時領域） |
| MT-19 | `<P>/.agent/project.md`、`<P>/.agent/references/` | スキルの手順。読むだけ | 案件の規約 | 使わない | `references/cleanup-preview.md:3` | F | 合う（読むだけ） |

### 1.7 session-usage

自分の保存先を持たない。根拠は次のとおり。

- フックが無い。両ホストの `plugin.json` に `hooks` の欄が無く、`adapters/claude-code.json`・`adapters/codex.json`・`hooks/` も無い。
- スクリプトに書き込みの呼び出しが無い（`writeFile`・`appendFile`・`mkdir`・書き込み用の `open` を検索して 0 件）。`S/local-usage.mjs:1` にも「No host log discovery or writes」とある。
- `--copy` の出力先は OS のクリップボードで、ファイルではない（`S/usage-report.mjs:120-130`）。

書くのは、結果を共有するときの手順（SU-02・SU-03）だけ。

| ID | 保存先（条件ごと） | 主体・読み書き | 置くもの・ファイル名 | ホーム | 根拠 | 領域 | 判定 |
|---|---|---|---|---|---|---|---|
| SU-01 | Claude Code: `<CC>/projects/<プロジェクト>/<UUID>.jsonl`<br>Codex: `<CX>/sessions/YYYY/MM/DD/rollout-*-<UUID>.jsonl` | スクリプト。読むだけ | ホストの会話の記録 | H-8 | `S/usage-report.mjs:23-43`、`skills/usage-report/references/procedures.md:7-8` | 外 | 対象外（ホストの記録） |
| SU-02 | `<W>/inputs/<名前>.csv` | スクリプトは読むだけ。共有するときは手順が書く | 匿名の数値表 | 使わない | `S/local-usage.mjs:18-26`、`references/local-usage.md:3`、`skills/usage-report/SKILL.md:37` | E | 合う |
| SU-03 | `<W>/progress.md`、排他 `<W>/progress.md.lock/` | スキルの手順（共有するとき）。読み書き | 進捗 | 使わない | `skills/usage-report/SKILL.md:37-39` | E | 合う |
| SU-04 | `<H>/.claude/projects/<キー>/`、実行環境は `VIRTUAL_ENV` が指す作業用の `workspace/.venv` | 旧スクリプト（`aggregate.sh`・`aggregate.py`）。読むだけ。今の手順は呼ばない | ホストの会話の記録 | H-9 | `skills/usage-report/references/scripts/aggregate/aggregate.py:324-335`、`skills/usage-report/references/scripts/aggregate/aggregate.sh:4-5,28-37` | 外 | 対象外（ホストの記録） |

### 1.8 convert-doc

フックは無い。ホームを求めるコードも無い。

| ID | 保存先（条件ごと） | 主体・読み書き | 置くもの・ファイル名 | ホーム | 根拠 | 領域 | 判定 |
|---|---|---|---|---|---|---|---|
| CD-01 | `<W>/inputs/`、`<W>/workspace/`、`<W>/` の直下 | スキルの手順とスクリプト。読み書き | 入力の写し、中間物、変換の成果物 | 使わない | `references/workspace.md:19` | E | 合う |
| CD-02 | 単独: `<W>/workspace/.venv/`<br>分担: `<W>/workspace/convert-doc/workspace/.venv/` | スクリプト。読み書き | 作業用の実行環境 | 使わない | `S/setup/check-workspace.mjs:10,14-19,127-134`、`references/workspace.md:20` | E | 合う |
| CD-03 | `<W>/progress.md`、番号の予約 `<P>/.agent/.local/work/yyyyMMdd_nn_.lock/` | スキルの手順。読み書き | 進捗 | 使わない | `references/workspace.md:11-13` | E | 合う |
| CD-04 | `<P>/.agent/.local/plugins/convert-doc/designs/` の `css/`・`html/`・`pptx-themes/` | スキルの手順。読み書き | 利用者が足すデザイン | 使わない | `references/design-locations.md:44-56,65` | G | 合う |
| CD-05 | `<P>/plugins/convert-doc/assets/` の `css/`・`html/`・`pptx-themes/`（convert-doc の開発リポジトリで、配布物への追加を明示したときだけ） | スキルの手順。書く | 配布元のデザイン | 使わない | `references/design-locations.md:64` | 外 | 対象外（配布元のソース） |
| CD-06 | 出力先を省いたとき: 入力ファイルの隣の `<名前>.pdf`・`<名前>.html` | スクリプト。書く | 成果物 | 使わない | `S/convert-pdf/convert_pdf.py:187`、`S/convert-html/convert.py:677` | 外 | 対象外（利用者の入力の場所） |
| CD-07 | OS の一時領域の `convert-pdf-*/`、出力と同じフォルダの一時ファイル | スクリプト。作って消す | 中間の HTML、検証の報告の下書き | 使わない | `S/convert-pdf/convert_pdf.py:198-199`、`S/convert-from-pptx/verify_md.py:587-597` | 外 | 対象外（一時ファイル） |
| CD-08 | `PLAYWRIGHT_BROWSERS_PATH` があるとき: その場所<br>無いとき: Playwright の既定の場所（コードに無い） | スキルの手順（`playwright install chromium`。外部から取得する）。書く | 実行環境（Chromium） | 未確認 | `skills/doc-convert-pdf/references/setup.md:35-43`、`S/convert-pdf/convert_pdf.py:129` | 外 | 未確認（U-03） |
| CD-09 | 配布パッケージの `references/scripts/shared/__pycache__/`・`references/scripts/convert-pptx/__pycache__/` | スクリプト（`-B` なしで起動し、同じパッケージの部品を import する）。書く可能性がある | Python のバイトコード | 使わない | `S/convert-from-pptx/run_via_job.sh:108,116`、`S/convert-from-pptx/convert_from_pptx.py:21-23`、`S/convert-pptx/run_via_job.sh:109,117`、`S/convert-pptx/convert_pptx.py:32-34`、`S/add-design-pptx/validate_theme.py:23-26` | A | 未確認（U-09） |
| CD-10 | `<P>/.agent/project.md`、`<P>/.agent/references/` | スキルの手順。読むだけ | 案件の規約 | 使わない | `references/workspace.md:6` | F | 合う（読むだけ） |

### 1.9 connector

フックは無い。ホームを求めるコードも無い。認証情報の値は見ていない。

| ID | 保存先（条件ごと） | 主体・読み書き | 置くもの・ファイル名 | ホーム | 根拠 | 領域 | 判定 |
|---|---|---|---|---|---|---|---|
| CN-01 | `<W>/progress.md` | スキルの手順（呼び出し元が更新する）。読み書き | 進捗 | 使わない | `references/service-context.md:48-50` | E | 合う |
| CN-02 | 単独: `<W>/workspace/.venv/`<br>分担: `<W>/workspace/connector/workspace/.venv/` | スクリプト。読み書き | 作業用の実行環境 | 使わない | `S/setup/check-workspace.mjs:10,14-19,127-134`、`skills/ailead/SKILL.md:76`、`skills/projectboard/references/setup.md:26-42` | E | 合う |
| CN-03 | `<W>/workspace/` の `transcript.txt`・`summary.md`・`metadata.json`・`response.json`（同じフォルダに一時フォルダを作る） | スクリプト（`fetch_share.py`）。書く | 取得結果（ailead） | 使わない | `skills/ailead/references/scripts/fetch/fetch_share.py:350-365,473` | E | 合う |
| CN-04 | `<W>/workspace/connector/<取得回>/` | スキルの手順（委譲された担当）。書く | 取得結果（プルリクエストなど） | 使わない | `references/subagent-protocol.md:47-55` | E | 合う |
| CN-05 | `<W>/workspace/projectboard-<6 文字>/` の `.projectboard-owner`・`pb_*.json`・`pb_tasks.csv` | スクリプト。書き、処理の終わりに消す | 取得結果と送信の本文（ProjectBoard） | 使わない | `skills/projectboard/references/scripts/cleanup/run-dir.mjs:6-11,33-46`、`skills/projectboard/references/setup.md:51-63` | E | 合う |
| CN-06 | `<W>/workspace/projectboard-<6 文字>/cookies.txt` | スクリプト。書いて読み、処理の終わりに消す | 認証情報（ログインの Cookie。平文、権限 600） | 使わない | `skills/projectboard/references/scripts/auth/login.sh:38-40,58-64`、`skills/projectboard/references/scripts/auth/with_session.sh:42`、`skills/projectboard/references/setup.md:73-81` | D | 違う（平文のファイル。一時のもの。3.3 の J-09） |
| CN-07 | 環境変数 `CONNECTOR_STORE` が指す既存の `credentials.json`（場所は利用者が決める。同じフォルダに一時 `credentials.json.<UUID>` と排他 `credentials.json.lock`） | スクリプト（`store.mjs`）。読み書き。フォルダの自動選択はしない | 認証情報（平文の JSON） | 使わない | `S/credentials/store.mjs:20-27,104-127`、`references/credentials-precheck.md:13-17` | D | 違う（平文のファイル） |
| CN-08 | OS の一時領域（`mktemp`、権限 600）の netrc・curl の設定・ログイン名・パスワード | スクリプト。書き、終わりに消す | 認証情報（平文） | 使わない | `S/http/request-files.sh:20-27,63-68`、`skills/projectboard/references/scripts/auth/login.sh:48-56` | D | 違う（平文のファイル。一時のもの。3.3 の J-09） |
| CN-09 | OS の一時領域（`mktemp`、権限 600）の応答・送信の本文・ヘッダー | スクリプト。書き、終わりに消す | 通信の中間物 | 使わない | `S/http/request-files.sh:6-18,29-35`、`references/safe-api-access.md:39` | 外 | 対象外（OS の一時領域） |
| CN-10 | `gh`・`az` の認証の保存先（それぞれのツールが決める）、環境変数 `AZURE_DEVOPS_EXT_PAT` | 外部のツール。手順は有無を確かめるだけ | 認証情報 | 未確認 | `references/credentials-precheck.md:24-25` | 外 | 未確認（U-06） |
| CN-11 | `<P>/.agent/project.md`、`<P>/.agent/references/` | スキルの手順。読むだけ | 案件の規約 | 使わない | `references/service-context.md:48` | F | 合う（読むだけ） |

### 1.10 deep-test

フックは無い。ホームを求めるコードも無い。

| ID | 保存先（条件ごと） | 主体・読み書き | 置くもの・ファイル名 | ホーム | 根拠 | 領域 | 判定 |
|---|---|---|---|---|---|---|---|
| DT-01 | `<W>/workspace/deep-test/<対象>/` の `analysis.yaml`・`target-analysis.md`・`fixtures.yaml`・`environment.yaml`・`environment/`・`test-plan.md`・`test-cases.yaml`・`test-results.yaml`（排他 `.lock`、一時 `.tmp`）・`manual/`・`evidence/<実行>/` | スキルの手順とスクリプト。読み書き | 試験の計画・状態・証跡。`environment/.env.test` はダミー値か空欄だけ | 使わない | `references/data-locations.md:10-42`、`skills/orchestrator-test/references/scripts/results/results_manager.py:199-205,334-340` | E | 合う |
| DT-02 | `<W>/workspace/deep-test/playwright/` | Playwright MCP。書く。手順が証跡へ移す | 画面の画像などの一時置き場 | 使わない | `references/data-locations.md:100-117`、`references/playwright-mcp.md:19,25,33` | E | 合う |
| DT-03 | `<W>/test-report_<対象>_<日付>` の `.xlsx`・`.md` | スクリプト。書く | 報告書 | 使わない | `references/data-locations.md:121-124`、`S/report/local_report.py:159-162` | E | 合う |
| DT-04 | `<W>/inputs/<対象>/` | スクリプト（共通の報告）。読むだけ | 確定した試験の実績 | 使わない | `references/data-locations.md:4,12`、`S/report/local_report.py:129-139` | E | 合う（読むだけ） |
| DT-05 | 単独: `<W>/workspace/.venv/`<br>分担: `<W>/workspace/deep-test/workspace/.venv/` | スクリプト。読み書き | 作業用の実行環境 | 使わない | `S/setup/check-workspace.mjs:10,14-19,127-134`、`references/data-locations.md:142` | E | 合う |
| DT-06 | `<W>/progress.md`、排他 `progress.md.lock/`、下書き、番号の予約 `yyyyMMdd_nn_.lock/` | スキルの手順。読み書き | 進捗 | 使わない | `references/execution-context.md:15-18` | E | 合う |
| DT-07 | 試験対象のリポジトリの `playwright.config.ts`、`<テストのフォルダ>/fixtures/*.ts`・`auth.setup.ts`・シード | スキルの手順。書く | 試験のコード | 使わない | `references/data-locations.md:44`、`references/playwright-test.md:197-199` | 外 | 対象外（対象リポジトリの成果物） |
| DT-08 | 試験対象のリポジトリの `tests/.auth/*.json` | 生成した試験のコード。書いて読む。`.gitignore` への追記は提案するだけ | 認証情報（ログイン状態。トークンを平文で含む） | 使わない | `references/playwright-test.md:152,166-168`、`skills/test-fixture/references/fixture-patterns.md:26,40-46` | D | 違う（平文のファイルが対象リポジトリの中に残る。3.3 の J-09） |
| DT-09 | `npx playwright test` の出力（JUnit・`playwright-report/`・トレース）。証跡へ保存する前の置き場は手順に無い | 外部のツール。書く。手順が `<W>/workspace/deep-test/<対象>/evidence/` へ保存する | 試験の結果 | 使わない | `skills/test-run-functional/references/functional-execution.md:104-111,124` | 外 | 未確認（U-04） |
| DT-10 | `claude mcp add playwright -s local`、`codex mcp add playwright` が書くホストの設定 | スキルの手順（利用者の許可の後）。書く | 依存の取得と通信を有効にする登録（起動のたびに `npx @playwright/mcp@latest`） | 未確認 | `references/playwright-mcp.md:10-28` | 外 | 未確認（U-05） |
| DT-11 | `<W>/workspace/deep-test/<対象>/archive/evidence-<実行>.tar.gz`（同じフォルダに一時 `.evidence-*/`） | スクリプト。書く | 証跡の退避 | 使わない | `references/data-locations.md:136-156`、`S/run/archive-evidence.mjs:147-163` | E | 合う |
| DT-12 | Docker のコンテナ・ネットワーク・named volume（プロジェクト名 `<対象>-test`） | スキルの手順（`docker compose`）。作って消す | 試験用の環境 | 使わない | `skills/test-environment/references/compose-derivation.md:10,54` | 外 | 未確認（U-07） |
| DT-13 | 配布パッケージの `references/scripts/common/__pycache__/`・`skills/test-report/references/scripts/report/__pycache__/` | スクリプト（`-B` なしで起動し、同じパッケージの部品を import する）。書く可能性がある。`local_report.py` だけは止めている | Python のバイトコード | 使わない | `S/run/run_via_job.sh:46-47`、`skills/orchestrator-test/references/scripts/results/results_manager.py:73-83`、`skills/test-report/references/procedures.md:32,41`、`skills/test-report/references/scripts/report/generate_excel.py:36-37`、`S/report/local_report.py:6` | A | 未確認（U-09） |
| DT-14 | `<P>/.agent/project.md`、`<P>/.agent/references/` | スキルの手順。読むだけ | 案件の規約 | 使わない | `references/execution-context.md:15` | F | 合う（読むだけ） |

### 1.11 deep-code-review

フックは無い。ホームを求めるコードも無い。認証情報の扱いは connector に任せている（`references/universal-rules-quality.md:16,24`）。

| ID | 保存先（条件ごと） | 主体・読み書き | 置くもの・ファイル名 | ホーム | 根拠 | 領域 | 判定 |
|---|---|---|---|---|---|---|---|
| DR-01 | `<W>/progress.md`、排他 `progress.md.lock/`、下書き、番号の予約 `yyyyMMdd_nn_.lock/` | スキルの手順。読み書き | 進捗 | 使わない | `references/execution-context.md:19-22` | E | 合う |
| DR-02 | `<W>/workspace/deep-code-review/<ブランチ>/` の `inputs/`、`<yyyyMMdd_HHmmss>/state.yaml`・`review-summary.md`。パスが長いときは `<12 桁>/_branch_name.txt` | スキルの手順。読み書き | レビューの状態・仕様の資料・要約 | 使わない | `skills/code-review/SKILL.md:131-141`、`skills/code-review/references/state/state-management.md:19-29,57,76`、`skills/code-review/references/state/inputs-management.md:20-31` | E | 合う |
| DR-03 | `<W>/finding-thread-map.json`・`finding-thread-map.prev.json`、排他 `finding-thread-map.json.lock` | スクリプト。読み書き | 指摘とスレッドの対応 | 使わない | `skills/pr-review/references/scripts/state/start-review.mjs:18-49` | E | 合う |
| DR-04 | `<W>/workspace/deep-code-review/_worktree/pr-<20 桁>/`、隣の `pr-<20 桁>.json`、排他 `.review-lock/`。`git worktree add` なので、対象の `.git` にも管理情報ができる | スクリプト。作って、承認の後に消す | レビュー用の作業ツリー | 使わない | `S/worktree/review-tree.mjs:53-65,93-98,113-114`、`skills/pr-review/references/local-checkout-review.md:52-55` | E | 合う |
| DR-05 | 読む: `<W>/inputs/changes.diff`・`<W>/workspace/review-results.json`<br>書く: `<W>/workspace/review-input.json`、`<W>/` の `review-summary.md`・`next-tests.md` | スクリプト（`local-review.mjs`）。読み書き | 手元の差分のレビュー | 使わない | `S/local-review.mjs:154-172` | E | 合う |
| DR-06 | OS の一時領域（`mktemp`） | スクリプト。書いて消す | 取得した公開資料の本文 | 使わない | `S/fetch/safe_fetch.sh:31-33` | 外 | 対象外（OS の一時領域） |
| DR-07 | winget・`dotnet tool install --global`・`npm install --global`・`az extension add` の導入先（それぞれのツールが決める） | スキルの手順（承認の後）。書く | 外部のツール | 未確認 | `skills/env-setup/SKILL.md:30-42,58-66`、`skills/env-setup/references/tools-catalog.md:45,96-99,107` | 外 | 未確認（U-06） |
| DR-08 | `<P>/.agent/project.md`、`<P>/.agent/references/` | スキルの手順。読むだけ | 案件の規約 | 使わない | `references/conventions-resolution.md:12` | F | 合う（読むだけ） |

### 1.12 coding

フックは無い。同梱のスクリプトは読み取り専用の `read.mjs` だけで、ホームは使わない。

| ID | 保存先（条件ごと） | 主体・読み書き | 置くもの・ファイル名 | ホーム | 根拠 | 領域 | 判定 |
|---|---|---|---|---|---|---|---|
| CG-01 | `<W>/progress.md`、排他 `progress.md.lock/`、番号の予約 `yyyyMMdd_nn_.lock/` | スキルの手順。読み書き | 進捗 | 使わない | `references/work.md:5-8` | E | 合う |
| CG-02 | `<W>/` の `implementation-plan.md`・`impact-analysis.md`・`implementation-design.md`・`file-list.md`・`self-review-result.md`・`implementation-report.md`・`design-report.md`・`inputs/`・`workspace/` | スキルの手順。読み書き | 各工程の成果物 | 使わない | `skills/orchestrator-coding/references/workflow.md:13-24`、`skills/orchestrator-design/references/workflow.md:12-21` | E | 合う |
| CG-03 | `<P>` のソース | スキルの手順。読み書き | 実装 | 使わない | `skills/orchestrator-coding/references/workflow.md:26` | 外 | 対象外（対象リポジトリの成果物） |
| CG-04 | `<P>/.agent/project.md`、`<P>/.agent/references/README.md`、`<P>/.agent/references/conventions/` | スクリプト（`read.mjs`）。読むだけ | 案件の規約 | 使わない | `S/conventions/read.mjs:39-53` | F | 合う（読むだけ） |

### 1.13 meeting-minutes

フックは無い。ホームを求めるコードも無い。

| ID | 保存先（条件ごと） | 主体・読み書き | 置くもの・ファイル名 | ホーム | 根拠 | 領域 | 判定 |
|---|---|---|---|---|---|---|---|
| MM-01 | `<W>/progress.md` | スキルの手順。読み書き。スクリプトは読むだけ | 進捗 | 使わない | `references/work.md:6-8`、`S/minutes/local_minutes.py:156-157` | E | 合う |
| MM-02 | `<W>/inputs/`、`<W>/workspace/` の `transcript.txt`・`metadata.json`・`response.json`・`summary.md`・`minutes.json`・`verification-log.md`・`review-result.json`・`minutes-template.docx`、`<W>/` の `minutes.md`・`minutes.docx` | スキルの手順とスクリプト。読み書き | 入力、中間物、議事録 | 使わない | `references/work.md:7,13,45-47`、`S/minutes/local_minutes.py:154-170`、`skills/docx-renderer/references/procedures.md:20,30` | E | 合う |
| MM-03 | 手元の入力: `<W>/workspace/.venv/`<br>外部から取得した後: `<W>/workspace/meeting-minutes/workspace/.venv/` | スクリプト。読み書き | 作業用の実行環境 | 使わない | `S/setup/check-workspace.mjs:10,14-19,127-134`、`references/work.md:24-30` | E | 合う |
| MM-04 | `<P>/.agent/project.md`、`<P>/.agent/references/` | スキルの手順。読むだけ | 案件の規約 | 使わない | `references/work.md:5` | F | 合う（読むだけ） |

### 1.14 フックに関わる 3 つの置き場（横断）

フックを持つのは anaguma・credentials-manager・extension-toolkit・project-harness・skill-router の 5 つ。残りの 8 つは、両ホストの `plugin.json` に `hooks` の欄が無く、`adapters/claude-code.json`・`adapters/codex.json`・`hooks/` も無い。

**フックが実行するファイルと実行環境**

| プラグイン | 配布パッケージの中 | 配布パッケージの外 |
|---|---|---|
| anaguma | AN-27 | AN-10（`guard.py` を動かす仮想環境） |
| credentials-manager | CM-07 | 無い（PATH の `bash`・`jq`） |
| extension-toolkit | ET-18 | 無い（PATH の `bash`・`jq`・`git`） |
| project-harness | PH-15 | 無い（PATH の `bash`・`git`・`node`）。PH-10 はフックが使わない |
| skill-router | SR-16 | SR-01（軽量の仮想環境）、SR-02（埋め込み用の仮想環境）、SR-04（モデル） |

**通信や依存の導入を有効にする設定**

| 有効にするもの | 行 | 今の置き場 |
|---|---|---|
| フックの中での pip による導入と、モデルの取得 | SR-03 | P1・P3・P4 の `config.json`。リポジトリの中は見ない |
| 依存の照会（外部の脆弱性情報）と、承諾した環境への送信 | AN-17・AN-18 | `<AT>` の `scope.json`・`approval.json`。条件によって作業リポジトリの中。登録簿（AN-13）のハッシュと照合する |
| ホストの起動のたびに `npx` で部品を取得する MCP サーバ | DT-10 | ホストの設定 |
| 設定の同期先の URL（取得と送信は、毎回の承認が別に要る） | MT-01・MT-12 | ホストの設定フォルダの下 |

保存しないもの（毎回の引数か会話で承認する）: PH-10 の取得、7 プラグインの作業用の実行環境、CD-08 の Chromium、DR-07 の導入。

**守りの制御記録**

| 中身 | 行 |
|---|---|
| 診断区間の印、封印、自己確認、`/clear` の持ち越し、回答、送信の証明、判定の記録、停止ファイル、送信プロセスの番号 | AN-01 から AN-09 |
| 実行の状態、登録簿、成果物の場所の記録、送信の排他と間隔、Git の設定を読むときの空のフォルダ | AN-11、AN-13 から AN-16 |
| 撮影の実行環境を信頼してよいかの台帳 | PH-11 |
| フックを止める印（守りのフックではないが、フックが動くかどうかを決める） | SR-09 |

credentials-manager・extension-toolkit・project-harness のフックは、制御記録を持たない。

### 1.15 investigation

フックは無い。ホームを求めるコードと、OS の一時領域を使うコードも無い。`<P>` は、対象が手元に無いときは、始めたフォルダを指す。読む環境変数は、`PATH`（git の場所）と `CLAUDE_CODE_REMOTE`（クラウドの見分け）だけ（`S/ledger/git.mjs:21`、`S/ledger/store.mjs:18`）。

| ID | 保存先（条件ごと） | 主体・読み書き | 置くもの・ファイル名 | ホーム | 根拠 | 領域 | 判定 |
|---|---|---|---|---|---|---|---|
| IV-01 | `<W>/progress.md`、排他 `<W>/progress.md.lock/`、番号の予約 `<P>/.agent/.local/work/<yyyyMMdd_nn>_.lock/` | スクリプト（`start` が作り、`report` が追記する） | 進捗 | 使わない | `S/ledger/store.mjs:80-99,108-135,265-278` | E | 合う |
| IV-02 | `<W>/investigation.json`、`<W>/hits-<12 桁>.jsonl`、排他 `<W>/investigation.json.lock/`、置き換えの一時 `<名前>.<8 桁>.tmp` | スクリプト。読み書き | 台帳（問い・主張・引用・判定）と、検索のヒットの全件。秘密の値は伏せる | 使わない | `S/ledger/store.mjs:137-141,156-171,218-238` | E | 合う |
| IV-03 | `<W>/report.md`・`report-external.md`<br>ほかの作業に足した調査: `<W>/investigation-report.md`・`investigation-report-external.md` | スクリプト（`report`）。書く。手で直された跡があれば書かない | 報告書、対外回答の下書き | 使わない | `S/ledger/commands.mjs:398,412-425`、`S/ledger/store.mjs:240-253` | E | 合う |
| IV-04 | `<W>/workspace/brief-<番号>.md` など | スクリプト（`brief`）。書く。上書きしない | 担当に渡す依頼書 | 使わない | `S/ledger/commands.mjs:375-385`、`S/ledger/store.mjs:255-263` | E | 合う |
| IV-05 | `<W>/workspace/` の `notes-*.json`・`review-*.json`・`connector/<取得回>/`・検証用の複製、`<W>/inputs/`、`<W>/evidence/` | スキルの手順（主担当と、委譲された担当）が書き、スクリプトが読む。フォルダはスクリプトが作る | 台帳に足す内容、担当の判定、チケットと PR の内容、渡されたログと文書、実行の出力 | 使わない | `references/ledger.md:33,68-70`、`references/roles.md:22`、`references/handoff.md:20-22`、`references/sources/running.md:8,17`、`S/ledger/store.mjs:162` | E | 合う |
| IV-06 | `<W>/workspace/repos/<名前>/`、排他 `<名前>.lock/`<br>複製の途中: `<P>/.agent/.local/work/.copy-<プロセス番号>-<4 桁>/`（取り直すときの前の複製は、末尾に `-old`） | スクリプト（`fetch.mjs` はサーバーから、`ledger.mjs` は手元のフォルダから）。読み書き。途中で止まった分は、6 時間を過ぎたら次の複製のときに消す | 調べるリポジトリの複製 | 使わない | `S/ledger/copies.mjs:16-19,132-142,204-221` | E | 合う（途中の分は `work/` の直下） |
| IV-07 | `<P>/.agent/.local/work/.fingerprints/<ID>.json` | スクリプト。読み書き | 伏せた値の指紋（鍵付きの符号と、その鍵）。値は入らない。作業フォルダと一緒に人へ渡さないように、`<W>` の外に置く | 使わない | `S/ledger/store.mjs:143-151,167-168,224`、`references/safety.md`（3 章） | G | 違う（`work/` の直下で、作業 ID のフォルダの外） |
| IV-08 | `<P>/.agent/.local/.gitignore`（除外されていなくて、同じ名前のファイルが無いときだけ） | スクリプト。書く | Git の除外の設定（`/*` の 1 行と説明） | 使わない | `S/ledger/store.mjs:48-57`、`references/ledger.md:28` | 外 | 要判断（どの領域にも当たらない。案件の `.gitignore` を変えずに済ませるためのもの） |
| IV-09 | `<P>` のファイルと Git のオブジェクト | スクリプト。読むだけ。クラウドの使い捨ての複製で履歴が途中までのときだけ、手順が `git fetch --unshallow` を動かす | 調べる対象 | 使わない | `references/ledger.md:5`、`references/hosts/claude-code.md`・`codex.md`（履歴の行） | 外 | 対象外（対象リポジトリ） |
| IV-10 | 利用者が示した、この端末のほかのリポジトリとフォルダ（`start --root`、`--from`、台帳の `repos`） | スクリプト。読むだけ。よそで作られた台帳に書かれている場所は開かない | 調べる対象 | 使わない | `references/ledger.md:76`、`S/ledger/commands.mjs:43-53,82-83` | 外 | 対象外（利用者が指定した場所） |
| IV-11 | `<P>/.agent/project.md` | スキルの手順。読むだけ（スクリプトは有無だけを見る） | 案件の規約 | 使わない | `references/sources/code.md:5`、`S/ledger/commands.mjs:204` | F | 合う（読むだけ） |
| IV-12 | 利用者が選んだブランチの、了承された場所（例: `<P>/docs/investigations/<ID>.md`） | スキルの手順（作業フォルダが後で消える環境で、利用者がこの渡し方を選んだとき）。書く | 報告書の写し | 使わない | `references/report.md:85-89` | 外 | 対象外（対象リポジトリの成果物） |

## 2. ホームの場所の求め方

| 番号 | 求め方 | 使う所 | 注意 |
|---|---|---|---|
| H-1 | `CLAUDE_CONFIG_DIR` → `USERPROFILE` → `HOME`（bash） | `credentials-manager/S/hooks/install_rule_template.sh:84-86` | OS を問わず `USERPROFILE` が先 |
| H-2 | `CLAUDE_CONFIG_DIR`（Codex は `CODEX_HOME`）→ `USERPROFILE` → チルダ展開（bash） | `skill-router/S/commands/resolve_base.sh:38-45,115-123` | OS を問わず `USERPROFILE` が先 |
| H-3 | `CLAUDE_CONFIG_DIR`（Codex は `CODEX_HOME`）→ `Path.home()`（Python） | `skill-router/S/routing/config_io.py:208-219` | Linux で `USERPROFILE` があると、H-2 と違う場所になり得る |
| H-4 | `os.path.expanduser("~")`（Python） | `skill-router/S/routing/config_io.py:172`、`skill-router/S/routing/embedding_client.py:152,183` | 上へ `.git` を探すときの終点と、モデルの代わりの置き場。`CLAUDE_CONFIG_DIR` は見ない |
| H-5 | MSYS・Cygwin は `USERPROFILE` だけ、ほかは `HOME` だけ（bash） | `anaguma/S/entry/bb.sh:436-447`、`anaguma/S/hooks/guard.sh:264-276`、`anaguma/S/hooks/seal.sh:236-249`、`anaguma/S/hooks/claude-pre.sh:11-20`、`anaguma/S/setup/setup_venv.sh:57-61` | 求められないときは、フックは何もせずに通し、`bb.sh` は止まる |
| H-6 | `Path.home()`（Python） | `anaguma/S/core/deps.py:47-49`、`anaguma/S/core/outputs.py:144-152` | H-5 と食い違えば止まる（`anaguma/S/entry/dispatch.py:140-141`、`anaguma/S/hooks/guard.py:1333-1351`） |
| H-7 | OS のアカウント情報 `os.userInfo().homedir`（Node.js） | `project-harness/S/setup/check-workspace.mjs:21-25` | `HOME`・`USERPROFILE` が違えば止まる（`project-harness/S/setup/check-workspace.mjs:103-112`） |
| H-8 | `CLAUDE_CONFIG_DIR`（Codex は `CODEX_HOME`）→ `os.homedir()`（Node.js） | `maintenance/S/sync/sync-settings.mjs:131`、`maintenance/S/update/codex-update.mjs:28`、`maintenance/S/update/enabled-plugins.mjs:12-13`、`session-usage/S/usage-report.mjs:25-26` | 無し |
| H-9 | `USERPROFILE` → `HOME`（bash・Python） | `maintenance/skills/sync-settings/references/scripts/sync/sync.sh:72`、`maintenance/skills/sync-settings/references/scripts/sync/sync-push.sh:54`、`maintenance/skills/sync-settings/references/scripts/sync/sync-mappings.sh:61`、`maintenance/skills/cleanup-workspace/references/scripts/cleanup/cleanup.sh:56`、`maintenance/skills/cleanup-workspace/references/scripts/cleanup/cleanup-config.sh:21`、`session-usage/skills/usage-report/references/scripts/aggregate/aggregate.py:324` | 設定フォルダの変数を見ない。どれも旧スクリプト |
| H-10 | 手順書に `~` か「設定ディレクトリ」と書くだけで、求めるコードが無い | CM-02・CM-03、ET-07、ET-12 から ET-15、PH-13 | 解決は手順を読む側に任される |

- ホームを使わない: coding・connector・convert-doc・deep-code-review・deep-test・extension-toolkit・meeting-minutes（H-10 の記述を除く）。
- 新しい規則の `~/.agent/.local/plugins/<プラグイン名>/` と同じ形の場所を、今のコードで求めているのは 2 か所だけ。project-harness（PH-11。H-7）と anaguma（AN-24。H-6）で、求め方が違う。
- OS の一時領域は、`mktemp`（connector・deep-code-review・maintenance・skill-router）、`os.tmpdir()`（project-harness）、`tempfile`（convert-doc）で求める。maintenance の旧スクリプトは `/tmp/` の固定の名前も使う（MT-18）。

## 3. 規則と違う置き場のまとめ

### 3.1 違いの種類

判定が「違う」の 54 件を、違い方で分けた。1 件が複数の種類に入ることがある。

| 違い | 行 | 規則の領域 |
|---|---|---|
| ホストの設定フォルダの下（`<CC>`・`<CX>`・`<H>/.claude` の `.local/plugins/`） | SR-01 から SR-10（P3・P4）、AN-01 から AN-16、AN-17 から AN-22（ホーム側になる条件のとき）、MT-01 から MT-03、MT-11 から MT-15、MT-17（利用者の側）、CM-02（利用者の領域）、ET-07（リポジトリの外） | C。例外は、SR-05 から SR-08・SR-10 が B、CM-02 が D、AN-12・MT-13・MT-17 が E、AN-19 から AN-22・ET-07 が G |
| リポジトリの `.claude/.local/` の下 | SR-05 から SR-10（P2）、AN-17 から AN-22（作業リポジトリ側になる条件のとき）、CM-02（プロジェクト）、ET-07（リポジトリの中）、ET-17、PH-14、MT-17（リポジトリの側） | SR-05 から SR-08・SR-10 は B、SR-09 は B か C、AN-17・AN-18 は C、AN-19 から AN-22・ET-07・ET-17 は G、CM-02 は D、MT-17 は E、PH-14 は F と E |
| フックの実行環境・有効化の設定・モデルが、導入単位のデータに入る | SR-01 から SR-04（P1） | C |
| 認証情報が平文のファイルに入る | CM-02、CM-03、CN-06、CN-07、CN-08、DT-08 | D |
| 名前が旧プラグインの `design-bridge` | PH-10、PH-11、PH-13 | PH-10 は G、PH-11 は C の、それぞれ `project-harness/` |
| `.agent/.local/` の直下 | MT-06 | G |
| OS のキャッシュの場所 | SR-04（Windows でパスが長いとき） | C |
| 作業データが作業フォルダの外 | AN-12、MT-13 | E |
| 旧版の残り、または旧配置を読むだけ・記述だけ | AN-21、ET-07、ET-17、MT-11 から MT-15、MT-17、PH-13、PH-14 | 今の手順は書かない。例外は MT-15 で、旧設定を名指しされたときに使う。ほかの MT の行は、旧スクリプトを直接起動したときに読み書きする |

利用者単位の領域（C）に置くべき 3 種類が、今どこにあるか。

- フックの実行環境: SR-01・SR-02・SR-04 と AN-10。全部が C の外。
- 有効化の設定: SR-03 と AN-17・AN-18。全部が C の外。AN-17・AN-18 は、条件によって作業リポジトリの中に入る。
- 制御記録: AN-01 から AN-09、AN-11、AN-13 から AN-16 は C の外。PH-11 は C の中だが、名前が旧プラグインのもの。

### 3.2 移すときに効く事実

- anaguma の制御記録は、版の違うスクリプトが同じ場所で読み書きする前提で作られている（`anaguma/S/records-compat.md:5-17`）。場所だけを変えると、旧版が置いた封印・停止ファイル・診断区間の印は、新版から見えなくなる。
- 撮影環境（PH-10）は、台帳（PH-11）が場所ごと照合する。フォルダを移すと一致しなくなり、使われず、撤去もされない（`project-harness/references/capture-environment.md:31-33`）。
- 利用者がホストの権限設定で撮影環境を守っている場合、その規則は `design-bridge` の文字に当てている（`project-harness/README.md:256-269`）。名前を変えると、規則が効かなくなる。
- 作業用の実行環境の所有印は `.venv` の絶対パスを含む（1.0）。移した `.venv` は、所有者が違うものとして扱われる。
- skill-router の停止の印（SR-09）は、Claude Code では 3 つの場所のどれかにあれば効く。場所を足すと、消す処理の対象にも足す必要がある（`skill-router/S/commands/resolve_base.sh:264-287`）。
- skill-router では、P1・P3・P4 のとき SR-03 と SR-05 が同じ `config.json` になる。SR-03 を C へ移すと、1 つのファイルを 2 つに分けることになる（`skill-router/references/templates/CLAUDE.md:24-26`）。

### 3.3 規則の文だけでは決まらない点

| 番号 | 決めること | 行 |
|---|---|---|
| J-01 | 作り直しのときの退避を、`.agent/` の Git 管理の側に置いてよいか | PH-05 |
| J-02 | 対象がリポジトリでないときの成果物を、利用者単位の領域に置いてよいか | AN-24 |
| J-03 | 実行環境（C）と作業データ（E）が 1 つのフォルダに入っているものを、分けるか | AN-10・AN-11・AN-12 |
| J-04 | フックを止める印を、導入単位のデータと利用者単位の領域のどちらに置くか | SR-09 |
| J-05 | 導入単位のデータの変数が無いときの、代わりの置き場 | SR-05 から SR-08、SR-10 |
| J-06 | フックが使わない実行環境を、案件の中（G）に置いたままでよいか | PH-10 |
| J-07 | ホストの設定への書き込みを、規則の対象に入れるか | CM-01、ET-12 から ET-15、MT-04、DT-10 |
| J-08 | 利用者の氏名を含む設定を、案件ごと（G）と利用者単位（C）のどちらに置くか | ET-05 |
| J-09 | 処理の間だけ使う認証情報（Cookie・netrc・ログイン状態）を、OS の資格情報ストアの例外にするか | CN-06、CN-08、DT-08 |
| J-10 | C の「フックが実行するファイル」に、配布パッケージに同梱したスクリプトを含めるか。含めるなら、この 5 件も「違う」になる | AN-27、CM-07、ET-18、PH-15、SR-16 |

## 4. 未確認の点

| 番号 | 分からないこと | 関係する行 | 手がかり | 何を見れば分かるか |
|---|---|---|---|---|
| U-01 | Claude Code が、フックとスキルの実行のときに `CLAUDE_PLUGIN_DATA` を渡すか。渡すなら、どこを指すか | SR-01 から SR-10（P1）、ET-16 | `anaguma/references/ops/incident.md:251` は `~/.claude/plugins/data/` の下を「Claude Code が作るフォルダ」と書く。確かめるための道具が `skill-router/S/research/s3_plugin_data_var.py:1` にある | Claude Code の公式資料（プラグインの環境変数）か、フックで変数の有無と場所だけを出す試験 |
| U-02 | Codex が、フックに `PLUGIN_DATA` を渡すか | ET-16、SR-01 から SR-10（P4） | `extension-toolkit/references/hosts/claude-code.md:11` の記述だけ。使っているコードは無い | Codex の公式資料か、フックでの試験 |
| U-03 | Playwright が既定でブラウザを置く場所 | CD-08、DT-09、DT-10 | `project-harness/README.md:357` が Windows の既定を `%LOCALAPPDATA%\ms-playwright` と書く。ほかの OS の記述は無い | `playwright install --dry-run chromium` の表示か、Playwright の公式資料 |
| U-04 | `npx playwright test` の出力が、証跡へ保存される前に置かれる場所 | DT-09 | 手順は `playwright-report/` という名前だけを書く（`deep-test/skills/test-run-functional/references/functional-execution.md:124`） | 試験対象の `playwright.config.ts` の `outputDir`・レポーターの設定と、Playwright の既定値 |
| U-05 | `claude mcp add -s local` と `codex mcp add` が書くファイル | DT-10 | コードに無い | 両ホストの公式資料か、隔離した設定フォルダで実行した前後の差分 |
| U-06 | 外部のツールの導入先と、認証の保存先（`gh`・`az`・winget・npm・dotnet） | CN-10、DR-07 | dotnet だけ `%USERPROFILE%\.dotnet\tools` と書く（`deep-code-review/skills/env-setup/references/tools-catalog.md:99`） | 各ツールの公式資料 |
| U-07 | 試験用の Docker の named volume が、実際に置かれる場所 | DT-12 | コードに無い | `docker volume inspect` と、Docker の設定 |
| U-08 | 依存を取得するときのキャッシュの場所（pip・npm。モデルの取得が `cache_dir` の外にも書くか） | 作業用の実行環境の 7 件、SR-02、SR-04、PH-10、DT-10 | pip はキャッシュを止める引数を付けていない（`extension-toolkit/S/setup/check-workspace.mjs:134`、`skill-router/S/routing/venv_lifecycle.py:718-722`）。モデルには `cache_dir` を渡している（`skill-router/S/routing/embedding_client.py:258-261`） | `pip cache dir`・`npm config get cache` の表示、導入した版のライブラリの実装か、実行の前後の差分 |
| U-09 | 同梱の Python が、配布パッケージの中に `__pycache__/` を書くか | CD-09、DT-13、ET-19 | 起動に `-B` が無く、同じパッケージの部品を import している。CPython は既定で、import した `.py` の隣に書く。この調査では実行していない | 配布パッケージの写しで手順どおりに起動し、前後のファイルの差分を見る |
| U-10 | エージェントの定義の `memory_scope: project` をホストが解釈して、永続メモリのフォルダを作るか | coding の 4 本、deep-code-review の 13 本、deep-test の 9 本（1 章の件数には入れていない） | `coding/agents/architect.md:6` など。`deep-code-review/references/execution-context.md:30` と `deep-test/references/execution-context.md:24` は「ホスト設定例」と書く | Claude Code のサブエージェントの資料（frontmatter の欄）か、起動の前後の `.claude/` の差分 |
