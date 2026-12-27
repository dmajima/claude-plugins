# 未除外で停止する箇所の一覧

`plugins/` の 13 プラグインについて、作業データのディレクトリ（`.agent/.local/`、一部は `.claude/.local/`）が Git の除外設定に入っていないときに止まる箇所を洗い出した。

- 対象: 基準コミット 56618a56 の作業ツリー（変更なし）。行番号とハッシュはこの版のもの
- パス: 断りが無ければ `plugins/` からの相対。`tests/…` で始まるものだけはリポジトリのルートから
- 調査日: 2026-12-26
- 後から main に加わった investigation は、`b6e8cfa4` の内容で [2.15 節](#215-investigation)に足した。1 章と 2 章の件数には入れていない

## 数え方と用語

| 語 | 意味 |
|---|---|
| 未除外 | `.agent/.local/`（または `.claude/.local/`）が除外設定に入っていないこと。追跡済み、リンクは別の条件として扱う |
| 止まる箇所（停-番号） | スクリプトは、未除外のときに非ゼロで終わる、例外を投げる、処理をしない、のどれかを判定している行を 1 件とする。呼び出し元が複数でも 1 件、複製は 1 本ずつ数える。手順書は、未除外なら「停止する」「行わない」「使えない」と書いてある箇所を 1 件とする |
| 確認だけ（確-番号） | 手順書に「除外を確認する」とあるが、未除外のときにどうするかが書かれていない箇所。止まる箇所には数えない |
| 参照だけ | 「Git 境界を確認する」とだけ書き、条件を共通の手順に任せている箇所。どちらにも数えず、場所だけ挙げる |
| 提案 | 「確認して続ける」は、対話なら `.gitignore` に 1 行を足すかを尋ね、断られても続ける。フックや CI では足さずに続ける。「停止のまま」は今の動きを変えない |
| 裏付け | 「実行」は、この調査で未除外の状態で動かした（`GIT_DIR` と `GIT_WORK_TREE` で既存の `docs/` を作業ツリーの根に見せた。書き込みなし。Windows、Node.js 24.16.0、git 2.41.0）。「試験」は、リポジトリの既存の試験が未除外での停止を確かめている（この調査では動かしていない）。「読解」はコードを読んだだけ。「文言」は手順書の引用 |

## 1. プラグインごとのまとめ

| プラグイン | 止まる（スクリプト） | 止まる（手順書） | 止まる計 | うち停止のままを提案 | 確認だけ | evals・tests（ファイル / 行） |
|---|---:|---:|---:|---:|---:|---:|
| anaguma | 0 | 0 | 0 | 0 | 0 | 21 / 147 |
| coding | 0 | 1 | 1 | 0 | 0 | 0 / 0 |
| connector | 2 | 2 | 4 | 3 | 1 | 0 / 0 |
| convert-doc | 2 | 3 | 5 | 0 | 3 | 0 / 0 |
| credentials-manager | 1 | 9 | 10 | 9 | 0 | 6 / 6 |
| deep-code-review | 1 | 1 | 2 | 0 | 3 | 0 / 0 |
| deep-test | 1 | 0 | 1 | 0 | 2 | 8 / 20 |
| extension-toolkit | 4 | 1 | 5 | 0 | 6 | 7 / 13 |
| maintenance | 1 | 0 | 1 | 0 | 3 | 0 / 0 |
| meeting-minutes | 2 | 1 | 3 | 0 | 1 | 0 / 0 |
| project-harness | 8 | 5 | 13 | 0 | 6 | 14 / 37 |
| session-usage | 0 | 0 | 0 | 0 | 1 | 0 / 0 |
| skill-router | 4 | 0 | 4 | 0 | 0 | 3 / 8 |
| 合計 | 26 | 23 | 49 | 12 | 26 | 59 / 231 |

- 止まる 49 件の提案: 停止のまま 12 件、確認して続ける 37 件（うち停-02 は条件つき）
- 確認だけ 26 件の提案: 停止と明記する 1 件（確-17）、確認して続ける 25 件
- evals・tests の件数は、除外設定に触れるファイルと行の数で、未除外での停止を扱うものに限らない（たとえば deep-test は、認証状態のファイルを `.gitignore` に足す提案の話）。数えた式は次のとおり

```text
check-ignore|gitignore|Git 除外|Git の除外|Git 境界|除外・未追跡|除外と未追跡|除外・追跡|除外済み|未除外|not ignored|除外され|除外対象|除外を確認|除外規則|除外設定
```

### 1.1 止まる箇所が無いことの根拠

| プラグイン | 根拠 |
|---|---|
| anaguma | 除外を確かめる処理は 2 つあり、どちらも止めない。診断の記録は、作業ディレクトリのリポジトリで `.claude/.local/` が未除外なら、ホーム側に置いて知らせる（`anaguma/references/scripts/core/paths.py:419-421`、`preflight/preflight.py:107-118`）。報告書と承諾の記録は対象の `.agent/.local/plugins/anaguma/` に置き、未除外なら診断の最後に警告する（`entry/dispatch.py:793-877`、`tree/git_ro.py:1743-1770`、`core/outputs.py:14-15`）。仮想環境はホーム側の作業フォルダに限り、除外は見ない（`setup/setup_venv.sh:169-174`）。文書も同じ説明である（`anaguma/README.md:296`・`361`、`references/ops/limits.md:109`、`references/ops/env-guide.md:23`・`121`） |
| session-usage | スクリプト 4 本（`references/scripts/local-usage.mjs`・`usage-report.mjs`、`skills/usage-report/references/scripts/aggregate/aggregate.py`・`aggregate.sh`）を全文読み、Git を呼ぶ処理が無いことを確かめた。手順書は確-26 の 1 か所だけ |

anaguma には間接的に止まる場合が 1 つある。診断の記録の保存先をリポジトリ側に固定した後で未除外になると、ホーム側に固定し直して範囲の確認からやり直す（`core/paths.py:424-448`・`481`、`core/registry.py:285-287`）。非対話の診断は、範囲が未確認になるため終了コード 10（`SCOPE_UNCONFIRMED`）で止まる（`preflight/preflight.py:419-420`・`783-785`・`1234`）。止める理由は範囲の再確認なので、件数に入れていない。

coding のスクリプトは `references/scripts/conventions/read.mjs` の 1 本だけで、読み取り専用である。除外は見ない。

### 1.2 決める前に見る点

1. **停-02 を緩めると、ログイン済みの Cookie を未除外の場所に置けるようになる。** connector の projectboard は `workspace/projectboard-XXXXXX/cookies.txt` にセッションを置く。その前に未除外を見ているのは、仮想環境を作る `check-workspace.mjs` だけで、取得回を作る `run-dir.mjs` は見ていない。先に `run-dir.mjs` の `--create` に未除外の停止を足す必要がある。
2. **未除外を、追跡済みやリンクと同じ文言・同じ終了コードで返すスクリプトが 13 本ある**（停-02・03・06・11・21・23・24・29・30・31・46・47・48）。「未除外だけ続ける」には、先に結果を分ける必要がある。
3. **行の文字列だけを見て、実際に除外されているかを見ない箇所が 3 件ある**（停-26・34・38）。`.gitignore` に `/.agent/.local/` という行が無ければ、`.agent/.local/` という書き方や `.git/info/exclude` で実際には除外されていても止まる。
4. **除外とみなす設定の範囲が実装ごとに違う。**

   | 数える範囲 | 実装 |
   |---|---|
   | `.gitignore`、`.git/info/exclude`、利用者の全体の設定 | 7 本の `check-workspace.mjs`、`store.mjs`、`review-tree.mjs`、`check.mjs`、`cleanup-config.mjs`、`harness.mjs`、`work.mjs`、`config_io.py`、`toggle.sh`、`session_state.py` |
   | 利用者とシステムの Git 設定は読まない | `convert.py`、`local_minutes.py`、`legacy-preview.mjs` |
   | `.gitignore` と `.git/info/exclude` だけ。大文字と小文字を区別する場合としない場合の両方で除外されていること | `git-boundary.mjs` |

5. **足す行が `/.agent/.local/` では足りない箇所がある。** 停-40（旧配置の `.claude/.local/`）と、skill-router の停-47〜49（`.claude/.local/plugins/skill-router/` か、利用者の設定フォルダの下）。credentials-manager の JSON と anaguma の診断の記録も `.claude/.local/` に置く。
6. **すでに新しい規則に近い所がある。** `harness.mjs init` は `.gitignore` に足す行をプレビューに出し、`--apply` で足す（`project-harness/references/scripts/harness.mjs:58-60`）。手順書も、追記を提案して利用者の承認を得る形で、非対話では報告だけにする（`project-harness/references/structure-spec.md:293-295`）。ただし `init` には行を足さずに適用する指定が無く、手順書にもこの行を断られたときの扱いが書かれていない。
7. **git の呼び出しの文字列を固定している試験がある。** `tests/extra/design-profiles.mjs:51`・`63`・`86-87`、`tests/extra/design.mjs:871`、`tests/business/services-vcs.cjs:4-6`。project-harness の呼び出しを書き換えると、これらも直すことになる。

## 2. 箇所ごとの表

### 2.1 anaguma

止まる箇所、確認だけの箇所とも無い（1.1）。新しい規則との差は、未除外のときに `.gitignore` へ足すかを尋ねる手順が無く、「変えない」と決めていること（`anaguma/references/safety/prohibited.md:37`、`README.md:296`）。

### 2.2 coding

| 番号 | 場所（種類） | 確かめること | 未除外のときの動き | 呼び出し元 | 置くデータ（認証情報・セッションの素材） | 提案と理由 | 裏付け |
|---|---|---|---|---|---|---|---|
| 停-01 | `coding/references/work.md:3`（手順書） | 未除外・追跡済み・リンク | 「`git check-ignore --no-index -q -- .agent/.local/` が成功し」ていることを「作成・再開・保存前に確認する」。「除外が一部だけ、既追跡、確認不能の場合は停止する」。全く除外されていない場合は名指ししていないが、`check-ignore` の成功を求めているので停止と読んだ | orchestrator-coding（`SKILL.md:55`）、orchestrator-design（`SKILL.md:54`）、言語別の 8 スキルの `SKILL.md` | 作業フォルダの `progress.md` と、設計・実装の成果物。認証情報なし（秘密は共有しない規定） | 確認して続ける。置くのは設計と進捗の文書だけのため | 文言 |

### 2.3 connector

| 番号 | 場所（種類） | 確かめること | 未除外のときの動き | 呼び出し元 | 置くデータ（認証情報・セッションの素材） | 提案と理由 | 裏付け |
|---|---|---|---|---|---|---|---|
| 停-02 | `connector/references/scripts/setup/check-workspace.mjs:49`（スクリプト） | 未除外（49）・追跡済み（50）・リンク（29、39） | 終了コード 1。`setup`・`teardown` は「Expected a verified task workspace and a regular virtual environment」（追跡済み・リンクと同じ文言）。パスだけを渡す検査は「Command failed: git … check-ignore …」 | `setup_venv.sh:6`・`teardown_venv.sh:6` を通して ailead（`skills/ailead/references/setup.md:12`）と projectboard（`skills/projectboard/references/setup.md:32`） | `workspace/.venv`（requests）。同じ `workspace/` に、ailead の 4 ファイル（会議の内容と、共有キーを含む URL）と、projectboard の取得回（`cookies.txt`。**ログイン済みのセッション**）が入る | 条件つきで確認して続ける。仮想環境に認証情報は無いが、Cookie の置き場所を守る検査はここだけなので、`run-dir.mjs` に未除外の停止を足すまでは停止のままにする | 読解（停-24 と名前の行だけが違う） |
| 停-03 | `connector/references/scripts/credentials/store.mjs:49`（スクリプト） | 未除外（49）・追跡済み（48）・リンク（24、26、31）。上位のリポジトリも全て見る | 終了コード 1。「Unavailable or invalid store, entry or operation. No value displayed.」で、理由は出ない。`save` は、一時ファイル `credentials.json.<UUID>` が未除外でも書く前に止まる | `cred_lookup.sh:3`・`cred_save.sh:3`（`references/credentials-precheck.md:17`・`169`、`skills/backlog/references/api-read.md:9`） | 本人が `CONNECTOR_STORE` で選んだ `credentials.json`。**API キーとパスワード** | 停止のまま。認証情報そのものを置くファイルのため | 試験（`tests/parity/quality.mjs:190-193` の `save`）。`lookup` は同じ関数を読解 |
| 停-04 | `connector/references/credentials-precheck.md:15`（手順書） | 未除外・追跡済み・リンク | 一時ファイルも「全ての上位リポジトリで追跡対象外かつ除外済みであること」。「条件を満たさない場合は保存せず、除外設定も変更しない」 | connector の各サービスの認証の事前確認 | 停-03 と同じ。**認証情報** | 停止のまま。認証情報の保存の条件のため | 文言 |
| 停-05 | `connector/references/scripts/credentials/CLAUDE.md:10`（手順書） | 未除外・追跡済み | 「Git 配下は除外済み・未追跡かつ同名の更新のみ」 | `cred_save.sh` の説明 | 停-03 と同じ。**認証情報** | 停止のまま。停-03 の説明のため | 文言 |

| 番号 | 場所 | 文言 | 呼び出し元 | 置くデータ | 提案と理由 |
|---|---|---|---|---|---|
| 確-01 | `connector/references/subagent-protocol.md:53` | 「作業領域は Git 管理外であることを確認する」。未追跡で足りるのか、除外まで求めるのかは読み取れない（4 章の 2） | PR の取得を任せる側と受ける側（connector の azure・github、deep-code-review の pr-review） | PR の情報・差分・コメント。認証情報なし | 確認して続ける。「追跡されていないこと」に書き直せば足りるため |

`connector/references/service-context.md:48` の「Git 管理対象の作業ファイル…には書き込まない」は追跡済みの条件で、未除外には触れていない。

### 2.4 convert-doc

| 番号 | 場所（種類） | 確かめること | 未除外のときの動き | 呼び出し元 | 置くデータ（認証情報・セッションの素材） | 提案と理由 | 裏付け |
|---|---|---|---|---|---|---|---|
| 停-06 | `convert-doc/references/scripts/setup/check-workspace.mjs:49`（スクリプト） | 停-02 と同じ | 停-02 と同じ | `setup_venv.sh`・`teardown_venv.sh` を通して 6 スキルの `references/setup.md` | `workspace/.venv`（playwright、python-pptx など）。認証情報なし | 確認して続ける。仮想環境だけのため | 読解（停-24 と名前の行だけが違う） |
| 停-07 | `convert-doc/references/scripts/convert-html/convert.py:90`（スクリプト） | 未除外（90）・追跡済み（91）・リンク（51-63） | 終了コード 2。「Cannot verify .agent/.local/ workspace: Command … returned non-zero exit status 1.」。開始時（685）と、書く直前（805）の 2 回見る。出力先が `.agent/.local/` の外なら見ない（50） | doc-convert-html（`references/procedures.md:11`・`15`）。doc-convert-pdf は一時フォルダに出すので当たらない（`convert_pdf.py:199`） | 変換した HTML（入力の文書の内容）。認証情報なし | 確認して続ける。利用者の文書の変換結果のため | 試験（`tests/continuity/convert.mjs:59-64`） |
| 停-08 | `convert-doc/references/workspace.md:7`（手順書） | 未除外・追跡済み（リンクは 6 行） | 「一部の子だけの除外、否定規則、既追跡、検査不能では停止する」 | 6 スキル全ての共通手順 | 作業フォルダの進捗・中間ファイル・変換結果。認証情報なし（保存しない規定） | 確認して続ける。停-06・07 と同じ条件の説明のため | 文言 |
| 停-09 | `convert-doc/skills/doc-convert-html/SKILL.md:32`（手順書） | 未除外・追跡済み | 「ディレクトリ全体の除外と未追跡を確認し、満たさなければ作業前に停止して報告する」 | doc-convert-html | 停-07 と同じ | 確認して続ける。停-08 の繰り返しのため | 文言 |
| 停-10 | `convert-doc/skills/doc-convert-html/references/procedures.md:20`（手順書） | 未除外・追跡済み・リンク | 「対象ルートのディレクトリ全体が除外・未追跡でなければ停止する」 | doc-convert-html | 停-07 と同じ | 確認して続ける。`convert.py` の動きの説明のため | 文言 |

| 番号 | 場所 | 文言 | 呼び出し元 | 置くデータ | 提案と理由 |
|---|---|---|---|---|---|
| 確-02 | `convert-doc/references/design-locations.md:46` | 「共通手順の Git 除外・未追跡と実パスを確認し」。止めると明記しているのはリンクだけ | デザインを使う 3 スキル（doc-convert-html・doc-convert-pdf・doc-convert-pptx）と、足す 2 スキル（doc-add-design-html・doc-add-design-pptx） | `.agent/.local/plugins/convert-doc/designs/` の CSS・テーマ。認証情報なし | 確認して続ける。利用者のデザインの置き場のため |
| 確-03 | `convert-doc/README.md:19` | 「`/.agent/.local/` が Git 除外され、追跡ファイルがないことを確認します」 | 利用者向けの説明（Codex の導入） | 停-08 と同じ | 確認して続ける。停-08 に合わせて直すため |
| 確-04 | `convert-doc/README.md:42` | 「`.agent/.local/` 全体の除外と未追跡を確認します」 | 利用者向けの説明 | 停-08 と同じ | 確認して続ける。停-08 に合わせて直すため |

参照だけ（7 か所）: `skills/doc-add-design-html/SKILL.md:12`、`skills/doc-add-design-pptx/SKILL.md:14`、`skills/doc-convert-from-pptx/SKILL.md:16`、`skills/doc-convert-pdf/SKILL.md:12`、`skills/doc-convert-pptx/SKILL.md:12`、`skills/doc-add-design-html/references/procedures.md:92`、`skills/doc-add-design-pptx/references/procedures.md:94`。

### 2.5 credentials-manager

停-12〜20 のデータは、既存の JSON 保管先 `<リポジトリ>/.claude/.local/plugins/credentials-manager/credentials.json` と、その退避先である。平文の**認証情報**が入るため、9 件とも停止のままを提案する。

| 番号 | 場所（種類） | 確かめること | 未除外のときの動き | 呼び出し元 | 置くデータ（認証情報・セッションの素材） | 提案と理由 | 裏付け |
|---|---|---|---|---|---|---|---|
| 停-11 | `credentials-manager/references/scripts/setup/check-workspace.mjs:49`（スクリプト） | 停-02 と同じ | 停-02 と同じ | `setup_venv.sh`・`teardown_venv.sh`（`README.md:101`、`references/scripts/CLAUDE.md:33`）。local-vault の仮想環境 | `workspace/.venv`（keyring）。秘密値は OS の保管先に入り、作業フォルダには置かない（`references/local-vault.md:7`） | 確認して続ける。仮想環境だけで、秘密値は入らないため | 読解（停-24 と名前の行だけが違う） |
| 停-12 | `credentials-manager/skills/credentials-manager/references/operations.md:43`（手順書） | 未除外・追跡済み（リンクは 42 行） | 「除外・追跡状況を確認できない場合は処理を停止する。設定や追跡状態を自動で変更しない」 | credentials-manager の保存・更新・削除・修復と、credentials-reader の参照 | 上記の JSON。**認証情報** | 停止のまま。認証情報を置くため | 文言 |
| 停-13 | `credentials-manager/skills/credentials-manager/references/operations.md:60`（手順書） | 未除外 | 「上書きしない退避先と Git 除外を確認する」「失敗時は中止する」 | 修復（repair） | 退避した JSON。**認証情報** | 停止のまま。認証情報の写しを作るため | 文言 |
| 停-14 | `credentials-manager/skills/credentials-manager/references/claude-store.md:7`（手順書） | 未除外・追跡済み | 「設定不備を警告だけで済ませず停止する」 | credentials-manager の JSON の操作 | 上記の JSON。**認証情報** | 停止のまま。認証情報を置くため | 文言 |
| 停-15 | `credentials-manager/skills/credentials-manager/references/security.md:13`（手順書） | 未除外・追跡済み | 「検査が通らない場合、書き込み・退避・修復を行わない」 | 同上 | 上記の JSON。**認証情報** | 停止のまま。認証情報を置くため | 文言 |
| 停-16 | `credentials-manager/references/templates/rules/security/credentials-management.md:65`（手順書。止める文言は 67 行） | 未除外・追跡済み | 「Git 除外・追跡状況を確認する」「確認不能の場合、…保存、適用、変更を行わない」 | 利用者のルールとして配る雛形（`install_rule_template.sh`） | 上記の JSON。**認証情報** | 停止のまま。認証情報を置くため | 文言 |
| 停-17 | `credentials-manager/references/completion-checklist.md:8`（手順書。止める文言は 10 行） | 未除外・追跡済み・リンク | 「実際の Git 除外と未追跡を確認した」「確認不能の場合は処理を止めた」 | JSON の操作の終了時の点検 | 上記の JSON。**認証情報** | 停止のまま。認証情報を置くため | 文言 |
| 停-18 | `credentials-manager/README.md:93`（手順書） | 未除外・追跡済み | 「条件を満たせなければ、保管先を開かず停止します」 | 利用者向けの説明 | 上記の JSON。**認証情報** | 停止のまま。認証情報を置くため | 文言 |
| 停-19 | `credentials-manager/README.md:289`（手順書） | 未除外・追跡済み | 「確認できなければ停止します」 | 利用者向けの説明 | 上記の JSON。**認証情報** | 停止のまま。認証情報を置くため | 文言 |
| 停-20 | `credentials-manager/skills/credentials-manager/README.md:28`（手順書） | 未除外・追跡済み | 「除外・追跡状況が不明な場合、…停止します」 | 利用者向けの説明 | 上記の JSON。**認証情報** | 停止のまま。認証情報を置くため | 文言 |

参照だけ（1 か所）: `skills/credentials-reader/references/claude-store.md:7`。停-12 の検査に従うので、参照の操作でも同じ停止が掛かる。

### 2.6 deep-code-review

| 番号 | 場所（種類） | 確かめること | 未除外のときの動き | 呼び出し元 | 置くデータ（認証情報・セッションの素材） | 提案と理由 | 裏付け |
|---|---|---|---|---|---|---|---|
| 停-21 | `deep-code-review/references/scripts/worktree/review-tree.mjs:42`（スクリプト） | 未除外（42）・追跡済み（43）・リンク（12-18、47） | 終了コード 1。「Cannot verify or change the requested review worktree」（git の失敗すべてと同じ文言）。`setup`・`teardown` だけでなく、読むだけの `list`・`preview` も止まる | `setup.sh`・`teardown.sh`・`list.sh` を通して pr-review（`skills/pr-review/references/local-checkout-review.md:64`）と、作業ツリーの整理（`references/clear-worktree.md:14`。失敗時は「一覧なしと扱わず停止する」17） | `workspace/deep-code-review/_worktree/pr-…/`（PR のソース一式）と、所有の記録の JSON。認証情報なし（PR の中身による） | 確認して続ける。レビュー用の取り出しで、認証情報を置く場所ではないため。`list`・`preview` は確認も要らない | 実行（`list`・`preview`）。`setup`・`teardown` は読解 |
| 停-22 | `deep-code-review/skills/pr-review/references/local-checkout-review.md:59`（手順書。止める文言は 68 行） | 未除外（ほかに進捗・ブランチ・基準） | 「`setup.sh` は…Git 除外…を検証する」「失敗時は作業ツリー操作を停止し、1.1 の手順に従う」 | pr-review の Step 5.5 | 停-21 と同じ | 確認して続ける。停-21 の説明のため | 文言 |

| 番号 | 場所 | 文言 | 呼び出し元 | 置くデータ | 提案と理由 |
|---|---|---|---|---|---|
| 確-05 | `deep-code-review/references/execution-context.md:19` | 「Git の除外と未追跡を確認する」 | code-review と観点別の 5 スキル、spec-inference、env-setup、pr-review の `SKILL.md` | 作業フォルダの差分・指摘・状態の YAML・スレッドの対応表。認証情報なし（秘密値は記録しない規定） | 確認して続ける。レビューの中間結果だけのため |
| 確-06 | `deep-code-review/references/local-review.md:8` | 「`/.agent/.local/` の Git 除外と未追跡を確認する」 | local-review | 機密と個人情報を除いた差分と、レビュー結果。認証情報なし | 確認して続ける。機密を除いた入力だけのため |
| 確-07 | `deep-code-review/references/universal-rules-environment.md:64` | 規則 U3（MANDATORY）「…Git 除外、作業ファイルの未追跡を確認する」。要約の行が `references/universal-rules.md:38` にある | 全スキル共通の規則 | 確-05 と同じ | 確認して続ける。確-05 の繰り返しのため |

### 2.7 deep-test

| 番号 | 場所（種類） | 確かめること | 未除外のときの動き | 呼び出し元 | 置くデータ（認証情報・セッションの素材） | 提案と理由 | 裏付け |
|---|---|---|---|---|---|---|---|
| 停-23 | `deep-test/references/scripts/setup/check-workspace.mjs:49`（スクリプト） | 停-02 と同じ | 停-02 と同じ。test-setup は失敗を `failed` と記録し、続けるかは orchestrator が決める（`skills/test-setup/references/setup-procedures.md:173`・`201`） | orchestrator-test（`SKILL.md:68`）、test-setup（`references/setup-procedures.md:164`）、test-report（`references/setup.md:22`） | `workspace/.venv`（PyYAML、openpyxl）。同じ `workspace/` に入る試験の証跡は、マスクが漏れるとトークンを含み得る（`references/evidence-policy.md:96`） | 確認して続ける。仮想環境だけで、証跡は伏せて保存する規定があるため | 読解（停-24 と名前の行だけが違う） |

| 番号 | 場所 | 文言 | 呼び出し元 | 置くデータ | 提案と理由 |
|---|---|---|---|---|---|
| 確-08 | `deep-test/references/execution-context.md:15` | 「Git の除外と未追跡を確認する」（確-05 と同じ 1 行） | orchestrator-test と `test-` で始まる 13 スキルの `SKILL.md` | 試験の計画・実績・証跡。認証情報なし（秘密値は記録しない規定） | 確認して続ける。試験の記録だけのため |
| 確-09 | `deep-test/references/local-report.md:5` | 「Git で `/.agent/.local/` が除外され、既追跡の作業ファイルがないことを確認する」 | local-report | マスク済みの実績と報告書。認証情報なし | 確認して続ける。マスク済みの入力だけのため |

### 2.8 extension-toolkit

| 番号 | 場所（種類） | 確かめること | 未除外のときの動き | 呼び出し元 | 置くデータ（認証情報・セッションの素材） | 提案と理由 | 裏付け |
|---|---|---|---|---|---|---|---|
| 停-24 | `extension-toolkit/references/scripts/setup/check-workspace.mjs:49`（スクリプト） | 未除外（49）・追跡済み（50）・リンク（29、39） | 停-02 と同じ | environment-setup-toolkit（`references/procedures.md:27`・`45`・`63`）、extension-review（`references/automated-checks.md:10`）。スキルの雛形の例にも同じ呼び出しがある（`references/templates/skill/references/setup.md:9`） | `workspace/.venv`（PyYAML）。認証情報なし | 確認して続ける。仮想環境だけのため | 試験（`tests/continuity/workspace.mjs:26-29`） |
| 停-25 | `extension-toolkit/references/scripts/native/check.mjs:226`（スクリプト） | 未除外・追跡済み（222、227） | `.gitignore` に `/.agent/` の行があるのに、否定の規則などで効いていない場合。終了コード 1、「Command failed: git … check-ignore … .agent/」 | CI（`.github/workflows/plugin-checks.yml:45`）、native-toolkit（`SKILL.md:33`）、marketplace-toolkit（`SKILL.md:109`、`references/operations.md:111`・`115`）、extension-review（`SKILL.md:98`、`references/automated-checks.md:27`）、anaguma の公開前の点検（`anaguma/references/ops/release-checks.md:31`） | 何も書かない（配布物の静的な検査）。認証情報なし | 確認して続ける。検査は何も置かないので、CI では警告にして続ける | 読解 |
| 停-26 | `extension-toolkit/references/scripts/native/check.mjs:229`（スクリプト） | 未除外（行の文字列だけ） | `.agent/project.md` があり、`.gitignore` に `/.agent/` も `/.agent/.local/` も無い場合。終了コード 1、「Missing /.agent/.local/ rule」。実際に除外されているかは見ない | 停-25 と同じ | 停-25 と同じ | 確認して続ける。停-25 と同じ理由 | 試験（`tests/wave1/checks.mjs:165`） |
| 停-27 | `extension-toolkit/references/scripts/native/check.mjs:230`（スクリプト） | 未除外 | `/.agent/.local/` の行はあるが効いていない場合。終了コード 1、「Command failed: git … check-ignore … .agent/.local/」 | 停-25 と同じ | 停-25 と同じ | 確認して続ける。停-25 と同じ理由 | 試験（`tests/wave1/checks.mjs:167`） |
| 停-28 | `extension-toolkit/skills/environment-setup-toolkit/references/python-venv.md:10`（手順書。止める文言は同じスキルの `references/procedures.md:30`） | 未除外・追跡済み | 「`.agent/.local/` が除外され、その配下に追跡ファイルがないことを確認する」「検査失敗時は停止する」 | environment-setup-toolkit。対象はほかのプラグインの仮想環境も含む | 停-24 と同じ | 確認して続ける。停-24 の説明のため | 文言 |

| 番号 | 場所 | 文言 | 呼び出し元 | 置くデータ | 提案と理由 |
|---|---|---|---|---|---|
| 確-10 | `extension-toolkit/references/authoring.md:5` | 「`.agent/.local/` が除外・未追跡であることを確認する」 | 12 スキル全ての `SKILL.md` | `progress.md` と成果物へのリンク。認証情報なし（引き継がない規定） | 確認して続ける。進捗の記録だけのため |
| 確-11 | `extension-toolkit/references/templates/native/procedures.md:5` | 「`.agent/.local/` の Git 除外と未追跡を確認する」 | `scaffold.mjs:187`・`203` が、新しく作るプラグインとスキルに写す。作成済みの写しは変わらない | 生成したスキルの作業フォルダ。認証情報なし（記録しない規定） | 確認して続ける。雛形が古い規則を配り続けないようにするため |
| 確-12 | `extension-toolkit/references/templates/skill/references/setup.md:3` | 「`.agent/.local/` 全体の除外・未追跡を確認する」 | スキルの雛形 | 仮想環境。認証情報なし | 確認して続ける。確-11 と同じ理由 |
| 確-13 | `extension-toolkit/skills/mit-license-toolkit/references/procedures.md:35` | 「プロジェクトへの保存前に Git 除外・未追跡・リンクがないことを確認する」 | mit-license-toolkit | `.agent/.local/plugins/extension-toolkit/license-info.json`（著作権者の氏名・年）。認証情報なし | 確認して続ける。公開する著作権表示と同じ内容のため |
| 確-14 | `extension-toolkit/skills/mit-license-toolkit/README.md:72` | 「Git 除外と未追跡を確認し、リンクがある場合は停止します」。止めると明記しているのはリンクだけ | 利用者向けの説明 | 確-13 と同じ | 確認して続ける。確-13 に合わせて直すため |
| 確-15 | `extension-toolkit/references/policies/license-policy.md:185` | 点検項目「`license-info.json` は `.gitignore` 対象である」 | mit-license-toolkit の保存後の点検 | 確-13 と同じ | 確認して続ける。続けた場合に、必ず不合格になる項目が残るため |

除外すると書いてあるだけで、確認も停止も無い所: `references/policies/state-files.md:7`、`references/policies/license-policy.md:90`・`193`、`skills/mit-license-toolkit/SKILL.md:132`、`skills/marketplace-toolkit/SKILL.md:77`、`skills/marketplace-toolkit/references/operations.md:40`。`check.mjs:231` の「Ignored harness」は、共有する文書が無視されていると止まる逆向きの検査で、対象外とした。フック 4 本は除外を見ない（`enforce_toolkit_routing.sh:37` は `.agent/.local/` と `.claude/.local/` の下の編集を素通りさせる）。

### 2.9 maintenance

| 番号 | 場所（種類） | 確かめること | 未除外のときの動き | 呼び出し元 | 置くデータ（認証情報・セッションの素材） | 提案と理由 | 裏付け |
|---|---|---|---|---|---|---|---|
| 停-29 | `maintenance/references/scripts/cleanup/cleanup-config.mjs:23`（スクリプト） | 未除外（23）・追跡済み（24）・リンク（22、33） | 終了コード 1。「Check project, Git exclusions, threshold values and preview digest.」（引数の誤りを含む全ての失敗と同じ文言）。読むだけの `--show` も止まる | cleanup-workspace の `cleanup-config`（`references/cleanup-preview.md:30`）、`/maintenance:cleanup-config` | `.agent/.local/cleanup-config.json`（日数と件数の数値 3 つ）。認証情報なし | 確認して続ける。整理の閾値だけのため | 実行（`--show`）。変更の操作は同じ関数を読解 |

| 番号 | 場所 | 文言 | 呼び出し元 | 置くデータ | 提案と理由 |
|---|---|---|---|---|---|
| 確-16 | `maintenance/references/cleanup-preview.md:30` | 「Git 管理から除外され未追跡の `.agent/.local/` があるとき」に `cleanup-config.mjs` を使う | cleanup-workspace | 停-29 と同じ | 確認して続ける。停-29 に合わせて直すため |
| 確-17 | `maintenance/references/hosts/codex.md:8` | 「Git 除外と未追跡を確認し、通常のホームや不明な範囲では停止する」。未除外で止めるかは書かれていない。`codex-update.mjs:31-32` は場所とリンクだけを見て、除外は見ない | plugin-updater の `update`（Codex） | 案件の中に分けて置いた Codex の設定フォルダ。**`auth.json` とセッションの記録を持ち得る**（4 章の 3） | 停止のまま。認証情報を持ち得るフォルダなので、未除外でも停止と明記する |
| 確-18 | `maintenance/references/portable-settings.md:18` | 「Git 管理から除外され、未追跡の `.agent/.local/work/<ID>/workspace/` に置く」 | sync-settings | 設定用リポジトリの複製（`settings.json`、`config.toml` など）。認証情報の疑いがあれば同期を中止する規定（同 19 行） | 確認して続ける。すでに別のリポジトリに置かれている内容のため |

### 2.10 meeting-minutes

| 番号 | 場所（種類） | 確かめること | 未除外のときの動き | 呼び出し元 | 置くデータ（認証情報・セッションの素材） | 提案と理由 | 裏付け |
|---|---|---|---|---|---|---|---|
| 停-30 | `meeting-minutes/references/scripts/setup/check-workspace.mjs:49`（スクリプト） | 停-02 と同じ | 停-02 と同じ | docx-renderer（`references/setup.md:17`）、md-renderer（`references/setup.md:16`）、transcript-converter（`references/setup.md:14`） | `workspace/.venv` か `workspace/meeting-minutes/workspace/.venv`（python-docx など）。認証情報なし | 確認して続ける。仮想環境だけのため | 読解（停-24 と名前の行だけが違う） |
| 停-31 | `meeting-minutes/references/scripts/minutes/local_minutes.py:46`（スクリプト） | 未除外（46）・追跡済み（47）・リンク（54、151） | 終了コード 1。「Check Git workspace, task, progress, inputs, …」（全ての失敗と同じ文言）。プレビューでも止まり（152）、書く直前にもう一度見る（165） | local-minutes（`references/local-minutes.md:15`・`44`） | 会議の文字起こしと議事録（機密になり得る）。認証情報なし | 確認して続ける。認証情報は無いが、会議の内容が入ることを確認の文に添える | 試験（`tests/wave3/minutes.mjs:43-49`・`147-149`） |
| 停-32 | `meeting-minutes/references/work.md:5`（手順書） | 未除外・追跡済み（リンクは 6 行） | 「部分的な除外、既追跡、確認不能の場合は停止する」 | 6 スキル全てと、`minutes-docx`・`minutes-md` のコマンド | 停-31 と同じ。外部取得した会議は、共有キーを含む URL も入る | 確認して続ける。停-30・31 と同じ条件の説明のため | 文言 |

| 番号 | 場所 | 文言 | 呼び出し元 | 置くデータ | 提案と理由 |
|---|---|---|---|---|---|
| 確-19 | `meeting-minutes/references/local-minutes.md:9` | 「`prepare` と `render` は…除外と未追跡をプレビュー・適用で検査し、書き込み前に再確認する」 | local-minutes | 停-31 と同じ | 確認して続ける。停-31 の説明のため |

参照だけ（9 か所）: `references/work.md:36`、`references/local-minutes.md:3`・`5`、`skills/docx-renderer/SKILL.md:15`、`skills/local-minutes/SKILL.md:10`、`skills/md-renderer/SKILL.md:15`、`skills/minutes-composer/SKILL.md:16`、`skills/minutes-reviewer/SKILL.md:15`、`skills/transcript-converter/SKILL.md:17`。

### 2.11 project-harness

| 番号 | 場所（種類） | 確かめること | 未除外のときの動き | 呼び出し元 | 置くデータ（認証情報・セッションの素材） | 提案と理由 | 裏付け |
|---|---|---|---|---|---|---|---|
| 停-33 | `project-harness/references/scripts/git-boundary.mjs:194-195`（スクリプト） | 未除外（194-195）・追跡済み（188-191）・`.git` まわりのリンク（80、128、142） | 理由「.agent/.local/ of the project is not ignored by Git」を返し、呼び出し元が終了コード 1 にする。撮影では `verify` が `ok: false` を返し、撮影の入口が終了コード 2 で終わる（`launch.mjs:61`） | (a) `local-design.mjs:45`: `status`・`snapshot`・`verify` の全て（local-design、bridge-mock）。(b) `setup/check-workspace.mjs:136`: `setup`・`teardown`・`verify`（mock-capture） | (a) 作業フォルダの、設計書とモックの写し。(b) `.agent/.local/plugins/design-bridge/capture/` の仮想環境と headless shell。どちらも認証情報なし | 確認して続ける。設計の写しと撮影の道具だけのため | 試験（`tests/extra/design.mjs:101-102`・`268-303`、`tests/extra/design-setup.mjs:773-775`・`823-827`） |
| 停-34 | `project-harness/references/scripts/harness.mjs:59`（スクリプト） | 未除外（行の文字列だけ）・追跡済み（57）・リンク（56） | `check`・`changes` は終了コード 1、「Missing /.agent/.local/ rule」。`init` は止まらず、足す行をプレビューに出す（60） | harness-init・harness-define・harness-update・harness-project（`references/project.md:8-9`・`23`） | 検査は何も書かない。認証情報なし | 確認して続ける。検査と差分の一覧は何も置かないため。`init` には、断られたときに足さずに続ける道を加える | 実行（`check`・`changes` は 1、`init` のプレビューは 0） |
| 停-35 | `project-harness/references/scripts/harness.mjs:61`（スクリプト） | 未除外 | 行はあるが、否定の規則などで効いていない場合。`init`・`check`・`changes` のどれも終了コード 1、「Review ignore rules: .agent/.local/」 | 停-34 と同じ | `init` は `.agent/` の索引と文書を作る。認証情報なし | 確認して続ける。停-34 と同じ理由 | 試験（`tests/wave2/harness.mjs:53-54`） |
| 停-36 | `project-harness/references/scripts/harness.mjs:140`（スクリプト） | 未除外 | `init --apply` が書いた後の見直し。効いていなければ停-35 と同じ文言で終了コード 1（ファイルは書いた後） | 停-34 と同じ | 停-35 と同じ | 確認して続ける。書いた後に失敗扱いにしても、戻るものが無いため | 読解 |
| 停-37 | `project-harness/references/scripts/work.mjs:46`（スクリプト） | 未除外（46）・追跡済み（43）・リンク（37、45） | `start`・`resume`・`update` の全てで、プレビューでも終了コード 1、「Command failed: git … check-ignore …」 | project-harness の 4 つの harness スキル（`references/project.md:37-39`）。convert-doc の手順も任意で案内する（`convert-doc/references/workspace.md:12`） | `progress.md`（目的・状態・次の作業）。認証情報なし | 確認して続ける。進捗の記録だけのため | 実行（`start` のプレビュー）、試験（`tests/wave2/work.mjs:35-38`） |
| 停-38 | `project-harness/references/scripts/legacy-preview.mjs:91`（スクリプト） | 未除外（行の文字列だけ）・追跡済み（47）・リンク（58） | 比較の結果は出すが、`holds` に「Missing /.agent/.local/ rule」が入り、終了コード 1（保留） | harness-project（`references/legacy-preview.md:10`・`16`） | 何も書かない（移行の診断）。認証情報なし | 確認して続ける。保留にせず、注意として出せば足りるため | 試験（`tests/continuity/legacy.mjs:52`） |
| 停-39 | `project-harness/references/scripts/legacy-preview.mjs:92`（スクリプト） | 未除外 | 行はあるが効いていない場合。終了コード 1、「Git check failed: check-ignore」。比較の結果は出ない | 停-38 と同じ | 停-38 と同じ | 確認して続ける。停-38 と同じ理由 | 読解 |
| 停-40 | `project-harness/references/scripts/legacy-preview.mjs:97`（スクリプト） | 旧配置 `.claude/.local/` の未除外 | 旧作業の比較（`work`）だけ。終了コード 1、「Git check failed: check-ignore」 | 停-38 と同じ | 旧作業の進捗と成果物を読むだけ。認証情報なし | 確認して続ける。読むだけのため。足す行は旧配置のもので、`/.agent/.local/` ではない | 読解 |
| 停-41 | `project-harness/references/local-design.md:79`（手順書） | 未除外・追跡済み・リンク | 「除外されていない場合や追跡がある場合は、`.gitignore`・`info/exclude`・Git の設定を勝手に直さず、利用者に伝えて停止する」 | local-design、bridge-mock | 停-33 の (a) | 確認して続ける。停-33 の説明のため | 文言 |
| 停-42 | `project-harness/references/git-check.md:24`（手順書） | 未除外・追跡済み | 「拒否する案件」の一覧に「`.agent/.local/` が除外されていないか、…追跡されている」 | local-design、mock-capture の検査の規定 | 停-33 と同じ | 確認して続ける。停-33 の説明のため。追跡の条件と行を分ける | 文言 |
| 停-43 | `project-harness/references/capture-environment.md:11-12`（手順書） | 未除外・追跡済み | 「Git の除外対象かつ未追跡であること」「当てはまれば止まる」 | mock-capture の環境の構築・確認・撤去 | 停-33 の (b) | 確認して続ける。停-33 の説明のため | 文言 |
| 停-44 | `project-harness/skills/mock-capture/references/setup.md:38`（手順書） | 未除外・追跡済み | `not ignored by Git` で止まったときの対応として「利用者に確かめる。勝手に直さない」 | mock-capture | 停-33 の (b) | 確認して続ける。未除外なら行を足すかを尋ね、断られても撮影を続ける形に直すため | 文言 |
| 停-45 | `project-harness/README.md:206`（手順書） | 未除外・追跡済み | 「除外され、追跡されていないことを確かめてから動きます。止まる条件は…」 | 利用者向けの説明 | 停-33 と同じ | 確認して続ける。停-42 に合わせて直すため | 文言 |

| 番号 | 場所 | 文言 | 呼び出し元 | 置くデータ | 提案と理由 |
|---|---|---|---|---|---|
| 確-20 | `project-harness/references/project.md:15` | 「`check` では索引、除外、…を確認し」「不整合で失敗したら、再初期化せず報告する」 | 4 つの harness スキル | 何も書かない | 確認して続ける。停-34 に合わせて直すため |
| 確-21 | `project-harness/references/project.md:34` | 「`.agent/.local/` 全体を除外し未追跡なら単体でも使える」 | `work.mjs` を使う全ての作業 | 停-37 と同じ | 確認して続ける。停-37 に合わせて直すため |
| 確-22 | `project-harness/references/legacy-preview.md:25` | 「`.gitignore` で `/.agent/.local/` を先に除外する」 | harness-project の手動の移行 | 移す進捗と成果物。認証情報は対象外 | 確認して続ける。停-38 に合わせて直すため |
| 確-23 | `project-harness/skills/harness-init/SKILL.md:58` | 「骨格と Git 除外の確認後に `start`」 | harness-init | 停-37 と同じ | 確認して続ける。停-37 に合わせて直すため |
| 確-24 | `project-harness/skills/harness-define/SKILL.md:60` | 「初回コミット・骨格・Git 除外の確認後に `start` を使う」 | harness-define | 停-37 と同じ | 確認して続ける。停-37 に合わせて直すため |
| 確-25 | `project-harness/skills/harness-update/SKILL.md:59` | 「骨格と Git 除外の確認後に `start`」 | harness-update | 停-37 と同じ | 確認して続ける。停-37 に合わせて直すため |

除外すると書いてあるだけの所と、報告だけの所: `references/project.md:16`、`references/authoring-spec.md:113`、`skills/harness-define/SKILL.md:132`、`skills/harness-define/references/procedures.md:125`。`harness.mjs:105-106`、`screens.mjs:324-326`、`legacy-preview.mjs:136-139` は、共有する文書が無視されていると止まる逆向きの検査で、対象外とした。鮮度のフックは除外を見ない。

### 2.12 session-usage

| 番号 | 場所 | 文言 | 呼び出し元 | 置くデータ | 提案と理由 |
|---|---|---|---|---|---|
| 確-26 | `session-usage/skills/usage-report/references/procedures.md:19` | 「共有する場合は作業フォルダの Git 除外と未追跡、…を確認する」 | usage-report | `inputs/` の匿名の数値の CSV。認証情報なし | 確認して続ける。トークン数の合計だけのため |

### 2.13 skill-router

保存先は、Claude Code では `CLAUDE_PLUGIN_DATA`、`<リポジトリ>/.claude/.local/plugins/skill-router/`、利用者の設定フォルダの順に決まる。Codex は利用者の設定フォルダだけを使う。停-47〜49 は、保存先が Git のリポジトリの中にあるときだけ除外を見る（設定フォルダ自体を Git で管理している場合を含む）。

| 番号 | 場所（種類） | 確かめること | 未除外のときの動き | 呼び出し元 | 置くデータ（認証情報・セッションの素材） | 提案と理由 | 裏付け |
|---|---|---|---|---|---|---|---|
| 停-46 | `skill-router/references/scripts/setup/check-workspace.mjs:49`（スクリプト） | 停-02 と同じ | 停-02 と同じ | `setup_venv.sh`・`teardown_venv.sh`。開発とテスト用で、自動推薦は使わない（`README.md:145`） | `workspace/.venv`（fastembed など）。認証情報なし | 確認して続ける。仮想環境だけのため | 読解（停-24 と名前の行だけが違う） |
| 停-47 | `skill-router/references/scripts/routing/config_io.py:256-266`（スクリプト） | 未除外・追跡済み（同じ繰り返しの中）・リンク（247） | 例外「Router storage must be ignored and untracked」。フックの中で握りつぶされ、**終了コード 0 のまま、索引が作られず推薦も出ない**。理由は画面にもログにも残らない。手動の `router-rebuild` も終了コード 0 で何もしない | **フック**: SessionStart（`build_index.py:425`・`445`・`605`）と UserPromptSubmit（`route.py:559`・`801`）。両ホスト。`router.sh:17` の `router-rebuild` | 索引・設定・ログ・言及のハッシュ。認証情報なし（入力の本文は保存しない） | 確認して続ける。フックなので足さずに続ける。黙って働かなくなる今の動きも直せるため | 試験（`skill-router/references/scripts/tests/test_config_io.py:252-253` の例外）。フック全体の動きは読解 |
| 停-48 | `skill-router/references/scripts/commands/toggle.sh:47`（スクリプト） | 未除外（47）・追跡済み（45-46）・リンク（34） | `off` と、フラグがある層への `on` が終了コード 1、「skill-router: toggle failed. Check permissions, links and ignored, untracked storage.」。`status` は止まらない | `router.sh:13` の `router-toggle`（skill-router スキル、`/skill-router:router-toggle`） | 空のファイル `disabled`。認証情報なし | 確認して続ける。空の目印だけのため | 試験（`tests/business/paired/router-toggle.mjs:39-44`） |
| 停-49 | `skill-router/references/scripts/routing/session_state.py:134-135`（スクリプト） | 未除外（134）・追跡済み（126-128）・リンク（109、112） | 自分のフォルダに `*` だけの `.gitignore` を置いてから確かめる。それでも無視されなければ例外を投げ、呼び出し元（206、227）が握りつぶす。**履歴を保存しないだけで、推薦は続く** | **フック**: UserPromptSubmit（`route.py:581`・`621`） | セッションごとの、言及のハッシュと判定の記録。認証情報なし（入力の本文は保存しない） | 確認して続ける。今も止まらないので、自分の `.gitignore` を置く動きを残せばよい | 試験（`skill-router/references/scripts/tests/test_session_state.py:247-257`） |

### 2.14 今は止まらないが、認証情報やセッションの素材を置く箇所

件数には入れていない。新しい規則の「認証情報を置く箇所は未除外なら停止」に合わせるなら、検査を足すかを決めることになる。

| 場所 | 置くもの | 今の検査 |
|---|---|---|
| `connector/skills/projectboard/references/scripts/cleanup/run-dir.mjs:33-36` と `auth/login.sh:38-61` | ログイン済みの Cookie（`workspace/projectboard-XXXXXX/cookies.txt`） | 場所とリンクだけ。未除外は、前の手順の停-02 が見ている |
| `deep-test/skills/test-fixture/`（`SKILL.md:119`・`151`、`references/fixture-patterns.md:150-157`、`references/fixture-procedures.md:106`・`112`）と `deep-test/references/playwright-test.md:168`・`199` | 試験の対象のリポジトリの `tests/.auth/*.json`（セッショントークンを含む storageState） | 無し。`.gitignore` への追記を提案するだけで、対話でも非対話でも止まらない |
| `maintenance/references/scripts/update/codex-update.mjs:29-32` | 案件の中の Codex の設定フォルダ（確-17） | 場所とリンクだけ |
| `connector/skills/ailead/references/scripts/fetch/fetch_share.py:296` | 会議の動画の URL（共有キーを含む）を `metadata.json` に保存。認証の要らない公開共有リンクだが、画面には出さない扱い（`references/procedures.md:111`） | Git は見ない。未除外は、前の手順の停-02 が見ている |

### 2.15 investigation

止まるのは 2 件（スクリプト 1、手順書 1）。どちらも、確認して続けることを提案する。確認だけの箇所は無い。

| 番号 | 場所（種類） | 確かめること | 未除外のときの動き | 呼び出し元 | 置くデータ（認証情報・セッションの素材） | 提案と理由 | 裏付け |
|---|---|---|---|---|---|---|---|
| 停-50 | `investigation/references/scripts/ledger/store.mjs:56`（スクリプト） | 未除外（52-56）・追跡済み（51）・リンク（43） | 除外の設定が無いだけなら、`.agent/.local/.gitignore`（`/*`）を自分で置いて続ける（54-55）。それでも除外されないとき（同じ場所に、案件の決めた別の `.gitignore` がある場合など）だけ、終了コード 1。「a rule of this repository brings .agent/.local/ back into Git. Ask the user to exclude it, …」 | `ledger/commands.mjs:73`（書き込む操作の全部）・`227`（`start`）・`261`（`copy`） | 台帳、伏せ字をした引用、報告書、渡されたログと文書（`inputs/`）、リポジトリの複製、伏せた値の指紋。認証情報なし（保存しない規定） | 確認して続ける。認証情報を置かないため | 試験（`tests/investigation/ledger.test.mjs`） |
| 停-51 | `investigation/references/workflow.md:52`（手順書） | 未除外・追跡済み | 「`start` が `already tracks files` か `brings .agent/.local/ back into Git` と止まったら、出力を利用者に見せて、どう直すかを聞く。リポジトリの設定を自分で変えない」 | orchestrator-investigation（標準と徹底） | 停-50 と同じ | 確認して続ける。停-50 の説明のため | 文言 |

`references/handoff.md:47` は、渡した先のプラグインが除外の設定を求めることがあるという説明で、件数に入れていない。

## 3. 複製の一致

### 3.1 `check-workspace.mjs`（8 本）

`references/scripts/setup/check-workspace.mjs` の SHA-256。7 本は 10 行目の `const plugin = '…'` だけが違い、この行をそろえると全て `809ffb16a40a65dedd9893dc936cdbced543398032f5265d830ea365b8c6bcd0` で一致する。project-harness の 1 本は別のプログラム（574 行。撮影環境用）で、未除外の判定は `git-boundary.mjs` に任せている。

| プラグイン | SHA-256 | 行数 | 10 行目を除く内容 |
|---|---|---:|---|
| connector | `2070e4c315a09955d81ad6ebb28e2bd08f1d7c32901dc057934f6fee9636f60d` | 141 | 同じ |
| convert-doc | `5b59efcae0d1d11caf048f7393bd124afef228bc61294e15be838f2aee35ca25` | 141 | 同じ |
| credentials-manager | `ee4046adc92678ac50381b9a6d8228d3f207e75f15a176671f54aa9aa01cfb1a` | 141 | 同じ |
| deep-test | `a889926619a51900352535132d71006c58f6f51cf73ef9d0bf5f17c6b6f561f8` | 141 | 同じ |
| extension-toolkit | `a9c2f1394a64d3779aa239b8909a2ebabf8b10e89723ca9d204af93abb36f041` | 141 | 同じ |
| meeting-minutes | `68388a9c216c094e50464b848dbde10d9a5f01f84dfe88ded11bf2a0084b23a0` | 141 | 同じ |
| skill-router | `e14a4b1c2b20ce9c37e1a58274f75920b1a3f0c4f36db98069b1193ca33e3c3f` | 141 | 同じ |
| project-harness | `fa05265e6030530d205866dc7ec16235128ab2c7c9c08a8d1313e789be5a7b54` | 574 | 別のプログラム |

### 3.2 一緒に直すことになるほかの複製と対

| 組 | 関係 |
|---|---|
| `setup_venv.sh`（上の 7 プラグイン） | 7 本とも一致（`e82c7fb7bebfe6800ac4887e0cf6adcfa402e20e50b759855e06c8361e94e981`）。project-harness と anaguma は別の内容 |
| `teardown_venv.sh`（上の 7 プラグイン） | 7 本とも一致（`2bbd1e6d24dd02a1c328c410b65875827099356f8aaa862850a5ede2de6149e6`）。project-harness と anaguma は別の内容 |
| 停-47 の `config_io.py` と停-48 の `toggle.sh` | 同じ規則の別の実装。`toggle.sh:27` に「`config_io.require_private_storage` に合わせる」とある |
| 停-07 の `convert.py` と停-31 の `local_minutes.py` | 同じ考え方の別の実装（利用者とシステムの Git 設定を読まずに確かめる） |
| 確-05 と確-08 | `execution-context.md` の同じ 1 行（deep-code-review の 19 行と deep-test の 15 行が一致） |
| `progress-anchor.mjs`（deep-code-review と project-harness） | 2 本とも一致（`9ec98c8aa786604e9a816fd87e646cf64de5934ee55a025686f55b6187f69d95`）。除外は見ないので、今回の変更では触らない |

## 4. 未確認の点

| # | 確かめられなかったこと | 何を見れば分かるか |
|---|---|---|
| 1 | 確認だけの 26 件で、未除外のときに実際に作業が止まるか。文言が動きを決めていないので、モデルの判断による | 未除外のリポジトリで該当のスキルを両ホストで動かし（`claude -p`、`codex exec`）、作業フォルダが作られるかを見る |
| 2 | 確-01 の「Git 管理外」が、未追跡で足りるのか、除外まで求めるのか。この行を入れたコミット 8491fb2a の説明にも、対になる `deep-code-review/skills/pr-review/SKILL.md:110` にも書かれていない | 規則を決めた人に確かめるか、新しい規則の側で決める |
| 3 | 確-17 の Codex の設定フォルダに、実際に `auth.json` が置かれるか。リポジトリの中の手がかりは、`maintenance/references/scripts/sync/sync-settings.mjs:18` が `auth.json` を秘密のファイルとして除いていることだけ | 案件の中に分けて置いた設定フォルダの中身と、Codex CLI の認証情報の保存方式の文書 |
| 4 | 停-07 と停-31 で、利用者の既定の除外ファイル（`~/.config/git/ignore`）が数えられるか。どちらも `GIT_CONFIG_GLOBAL` で設定ファイルの読み込みは止めているが、既定の除外ファイルの扱いは試していない | 一時のリポジトリで、`XDG_CONFIG_HOME` の下の `git/ignore` にだけ行を書いて動かす |
