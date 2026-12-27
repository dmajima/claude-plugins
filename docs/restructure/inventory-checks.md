# 全プラグインかカタログを走査する検査の一覧

プラグインを 1 件ずつ切り替えると落ちる検査を洗い出し、1 件ごとに「付け替える」か「止める」かの提案を付けた。

- 対象: main の 56618a56 に、フェーズ 1 の枝の最初の変更（CI の契機に構造変更ブランチを足した 1 行）だけを加えた状態。プラグインは 13 件、カタログは Claude・Codex とも 13 項目
- 行番号: `.github/workflows/plugin-checks.yml` は、56618a56 の番号より 1 つ大きい（:6 から後ろ）。ほかのファイルは 56618a56 のもの
- 切替前の結果: この状態では、書き込みなしで動かせる A1、A2、A4、A5、A7、B5（`--integration` なし）が合格した
- 切替後の状態: `plugins/<名前>` が無く、カタログの参照先が `./distributions/claude-code/<名前>` と `./distributions/codex/<名前>` に変わっている状態
- 行の書き方: `パス:行`。同じ欄で同じファイルを続けて指すときは `:行` とだけ書く
- 設計書: 「Agent Plugins v1.0.0 準拠・マルチAIプラグイン目標構造設計書」第2版
- 調査日: 2026-12-26

走査する検査は 48 件ある。提案は、付け替えるが 33 件、止めるが 15 件。未確認の点は 6 件（4 章）。切替とは関係なく、今の木で落ちると分かったものが 2 件ある（1.5 節の 4 の `actions_policy.py` と、A23）。

## 調べた後に済んだこと

本文は調べた時点の記録で、下の分は、その後に直した。

| 番号 | 済んだこと |
|---|---|
| A1・A2 | CI は、新旧の混在に対応した検査器（`tooling/toolkit.mjs` の `check`・`layout`）を呼ぶ。旧 `plugins/extension-toolkit` の検査器は、CI から呼ばない |
| T1〜T3 | 新構成の extension-toolkit では、`scaffold.mjs`・`run_checks.py`・版の照合を、新旧の両方に対応させた。旧 `plugins/extension-toolkit` の側は、撤去まで変えない |
| 1.5 節の 4 と 5 | `actions_policy.py` を、今の契機とジョブに合わせた |
| CI のジョブ | 旧構成の試験を `former`（1.1 節の手順のうち、全体の検査を除いたもの）に移し、`screens`・`investigation` と合わせて、構造変更ブランチに宛てた PR では動かさないようにした。`plugins/` が main の写しのままであることは、`packages` の検査が確かめる。main では今までどおり動く |
| 新構成の試験 | プラグインごとの試験を `tests/v100/plugins/` に置き、CI の `plugins` で動かす。生成した配布物だけを見るので、切り替えても落ちない |
| `tests/v100/work/` | 前の版との交互の書き込みを確かめる試験が `plugins/` を読んでいたのをやめ、検体の写し（`tests/v100/work/former/`）を持たせた |
| investigation | main に後から加わった。専用の試験は [3.1 節](#31-専用の試験) に足した。1 章と 2 章の件数には入れていない |

切り替えるときに止めてよい旧い試験は [3.3 節](#33-新しい試験と切り替えるときに止めてよい旧い試験) にまとめた。

## 用語

| 語 | 意味 |
|---|---|
| S・T・A・B | 番号の頭文字。S は複数の試験が読み込む共有の部品（5 件）、T はプラグインに入っている道具（4 件）、A は全件を走査する検査（23 件）、B は 2 件以上のプラグイン名を固定で持つ試験（16 件）。1 ファイルを 1 件と数える（A2 だけは CI の繰り返し） |
| 条件 | 一覧に載せる条件の番号。1 = カタログの項目を繰り返すか、参照先の形を確かめる。2 = `plugins/` の下を列挙する。3 = 2 件以上の名前か件数を固定で持つ。4 = プラグインかパスの消失を不合格にする |
| 凍結 | プラグインを取り込んだ時点で、旧 `plugins/<名前>` を、安全上の修正のほかは変えない状態にすること（設計書 11.1 節の 4）。切替より前に起きる |
| 専用 | 1 つのプラグインだけを見る試験。この一覧には載せず、3 章にまとめた |
| 模擬 | 56618a56 の木で、作業ツリーに何も書かず、Node.js の `fs` をメモリ上で差し替えて切替後の状態を作り、検査を起動して見た結果。書き込みと CLI の起動は止めたので、CLI を使う検査は CLI を起こす手前までの結果である（Windows 11、Node.js 24.16.0） |
| 読み取り | コードを読んで判断したもの。実行はしていない |
| 付け替える（新旧とも） | 切替済みは新しい参照先を、未切替は `plugins/<名前>` を見る形に改める |
| 付け替える（残りだけ） | `plugins/` に残るプラグインだけを見る。固定の件数は、プラグインごとの内訳（3.2 節）の合計に替える |
| 付け替える（分ける） | プラグインごとに切り離し、凍結した分だけを止められるようにする |
| 止める | 付け替えずに、かっこに書いた時点で実行をやめる |

## 1. CI の手順

`.github/workflows/plugin-checks.yml` の全ての手順。行番号はこのファイルのもの。契機は、main か構造変更ブランチ（`restructure/agent-plugins-v1`）に宛てた PR、main への push、手動（:2-8）。どのジョブも公開リポジトリのときだけ動く（:21、:137、:183）。手順は上から順に動き、落ちた手順より後ろは動かない。

### 1.1 `packages`（Ubuntu と Windows。制限は 30 分）

| 行 | 手順 | 見ているもの | 切替の影響 |
|---|---|---|---|
| :29-36 | チェックアウト（履歴は全部）、Node.js 24 | — | なし |
| :37-46 | `native/check.mjs --root .`。比較元のコミットが分かるときは `--base` を付ける（:42-45） | 全プラグイン、両カタログ、README | **A1** |
| :47 | `tests/business/paired/controls.mjs` | 9 プラグインの評価例 506 件 | **A7** |
| :48-49 | `transport.test.mjs`、`live/controls.test.mjs`、`local-only.test.mjs` | プラグインを読まない | なし |
| :50 | `tests/validation/usage.mjs` | session-usage | 専用 |
| :51 | `tests/wave1/generation.mjs` | extension-toolkit | 専用 |
| :52 | `tests/wave1/checks.mjs` | 全プラグイン、両カタログ、README。後半は extension-toolkit | **A3** |
| :53-56 | `tests/wave1/retirement.mjs`、`tests/wave0/handoff.mjs`（`--generated` なしとあり）、`tests/wave1/hooks.sh` | 順に extension-toolkit、project-harness、extension-toolkit | 専用 |
| :57-59 | `tests/wave2/work.mjs`、`coding.mjs`、`cleanup.mjs` | 順に project-harness、coding、maintenance | 専用 |
| :60-64 | `tests/wave2/harness.mjs`、`tests/wave3/handoff.mjs`、`tests/native/legacy.mjs`、`tests/continuity/legacy.mjs` | project-harness | 専用 |
| :65 | `tests/continuity/portability.mjs` | 全プラグイン、両カタログ、コマンドの対応表 | **A4** |
| :66 | `tests/parity/quality.mjs --integration` | connector、deep-code-review、deep-test、project-harness | **B5** |
| :67 | `tests/parity/operations.mjs` | session-usage、maintenance | **B8** |
| :68-69 | `tests/parity/hooks.mjs` | credentials-manager、extension-toolkit | **B7** |
| :70-71 | `tests/continuity/workspace.mjs` | extension-toolkit、maintenance | **B10** |
| :72-74 | Python 3.12 | — | なし |
| :75-117 | 合成の入力での試験。1 つの手順にまとまっている | 次の表 | 次の表 |
| :118-120 | `tests/wave4/credentials.mjs` | credentials-manager | 専用 |
| :121-122 | `tests/wave4/usage.mjs`、`router.mjs` | 順に session-usage、skill-router | 専用 |
| :123 | `tests/wave4/connector.mjs` | connector、deep-code-review | **B11** |
| :124 | `plugins/connector/skills/github/evals/check-routes.mjs` | connector | 専用 |
| :125 | `tests/native/standalone.test.mjs` | 両カタログの全項目 | **A6** |
| :126-132 | `tests/extra/design.mjs`、`design-capture.mjs`、`design-setup.mjs`、`tests/harness/capture-compat.mjs`、`tests/extra/capture-record.mjs` | project-harness | 専用 |

:75-117 の内訳（`set -eu` の 1 つのシェル）

| 行 | コマンド | 見ているもの | 切替の影響 |
|---|---|---|---|
| :83-89 | 仮想環境、PyYAML | — | なし |
| :90 | `tests/validation/actions_policy.py` | CI の定義 | 切替とは関係なく、**今の木で落ちる**（1.5 節の 4） |
| :91 | `pip install -r plugins/convert-doc/references/scripts/setup/requirements.txt` | convert-doc の依存の一覧 | convert-doc の切替で落ちる（1.5 節の 3） |
| :92-94 | `tests/validation/services_fetch.py`、`verify_offline.py` | connector | 専用 |
| :95 | `tests/repair/license.mjs` | extension-toolkit | 専用 |
| :96 | `tests/repair/setup.mjs` | 7 プラグイン | **B1** |
| :97 | `tests/repair/router.mjs` | 両カタログの全項目（T4 を通す） | **A5** |
| :98 | `tests/repair/checker.py` | extension-toolkit | 専用 |
| :99 | `tests/repair/checker.sh` | deep-code-review、connector、deep-test | **B2** |
| :100-101 | `tests/repair/archive.mjs`（2 回） | deep-test | 専用 |
| :102 | `tests/repair/portable-scripts.sh` | connector、session-usage、deep-test | **B3** |
| :103-105 | `plugins/*` を回して `native/layout.mjs` | 全プラグイン | **A2** |
| :106 | `tests/parity/documents.mjs` | convert-doc、meeting-minutes | **B6** |
| :107-108 | `tests/parity/router.mjs`、`tests/continuity/convert.mjs` | 順に skill-router、convert-doc | 専用 |
| :109 | `tests/continuity/flow.mjs` | convert-doc、project-harness | **B9** |
| :110-113 | `tests/wave3/minutes.mjs`、`review.mjs`、`report.mjs`、`tests/extra/vault.py` | 順に meeting-minutes、deep-code-review、deep-test、credentials-manager | 専用 |
| :114-116 | `tests/extra/capture_static.py`、`capture_unit.py`、`capture_flow.mjs` | project-harness | 専用 |
| :117 | `tests/harness/router-switch.mjs` | skill-router、project-harness | **B12** |

### 1.2 `screens`（Ubuntu と Windows。制限は 60 分。`packages` と並行）

| 行 | 手順 | 見ているもの | 切替の影響 |
|---|---|---|---|
| :156-163 | `tests/harness/compat.mjs`、`screens.mjs`、`drift.mjs`、`hostile.mjs` | project-harness | 専用 |
| :164-179 | `tests/harness/acceptance.mjs`、`acceptance-capture.mjs` | project-harness | 専用 |

### 1.3 `isolated-cli`（手動で起動したときだけ。Ubuntu だけ。制限は 40 分）

試験は 1 つの手順にまとまり（:202-244）、`set -euo pipefail`（:205）で動く。最初の切替では、先頭の A13 で止まる。

| 行 | コマンド | 見ているもの | 切替の影響 |
|---|---|---|---|
| :208-219 | 仮想環境、convert-doc の依存（:210）、Codex CLI 0.163.0 と Claude Code 2.1.346 の導入と版の確認 | — | convert-doc の切替で :210 が落ちる |
| :220 | `tests/wave0/hosts.mjs` | 両カタログ、convert-doc | **A13** |
| :221-222 | `tests/wave1/hosts.mjs`（`--candidate` なしとあり） | 両カタログ、extension-toolkit | **A14** |
| :223 | PyYAML | — | なし |
| :224-225 | `tests/wave3/hosts.mjs`（`--candidate` なしとあり） | 両カタログ、meeting-minutes、deep-test、deep-code-review | **A15** |
| :226 | `tests/extra/catalog.mjs` | 両カタログの全項目 | **A9** |
| :227 | `tests/extra/switch-hosts.mjs` | project-harness | 専用 |
| :228-229 | `tests/native/individual.mjs`（claude、codex） | 両カタログの全項目 | **A8** |
| :230-231 | `tests/parity/dispatch.mjs`（codex、claude） | 全 94 スキル | **A10** |
| :232 | `tests/continuity/flow.mjs --hosts` | convert-doc、project-harness | **B9** |
| :233 | `tests/native/release.mjs` | 両カタログ、convert-doc | **A12** |
| :234-235 | `tests/parity/dispatch.mjs --branches`（codex、claude） | 全 94 スキルと、分岐の評価例 222 件 | **A10** |
| :236-238 | convert-doc の依存、Chromium の確認 | — | convert-doc の切替で :236 が落ちる |
| :239-244 | 短いパスへ複製してから `tests/business/run.mjs` | 11 プラグインと、全部の評価例 | **A11** |

### 1.4 `docs/` に書かれた手順

| 場所 | 検査 | 番号 |
|---|---|---|
| `docs/verification.md:9` | `native/check.mjs --base` | A1 |
| `docs/verification.md:10` | `wave1/generation.mjs`、`wave1/checks.mjs` | 専用、A3 |
| `docs/verification.md:11-18` | `wave1/retirement.mjs`、`wave0/handoff.mjs`、`tests/harness/` の 6 本、`tests/extra/` の 3 本 | 専用 |
| `docs/verification.md:19` | `harness/capture-compat.mjs`、`harness/router-switch.mjs`、`extra/switch-hosts.mjs` | 専用、B12、専用 |
| `docs/verification.md:20` | `continuity/portability.mjs`、`repair/router.mjs` | A4、A5 |
| `docs/verification.md:21` | `continuity/flow.mjs` | B9 |
| `docs/project-harness-design-bridge-integration.md:191-198` | `native/check.mjs`、`continuity/portability.mjs`、project-harness の 6 本 | A1、A4、専用 |

`docs/commands.md` は手順ではないが、その 55 行の対応表を A4・A5・T4 が読む。`docs/continuity.md` には検査の手順が無い。

### 1.5 CI 全体に関わる注意

1. 最初の切替では `packages` が A1 で止まり、ほかの落ちる検査は表に出ない。A1 を直すと、A7（:47。9 件のどれかを切り替えた場合）、A3（:52）、A4（:65）、A5（:97）、A6（:125）が、この順に 1 つずつ現れる。B の試験が見るプラグインを切り替えた場合は、間に B も入る。
2. :75-117 は、22 本の試験と A2 を 1 つの手順にまとめている。1 本が落ちると、関係のないプラグインの試験も動かない。
3. convert-doc の依存の一覧（:91、:210、:236）は、ほかのプラグインの試験の前提にもなっている。convert-doc を切り替えると `pip install` が失敗し、その手順の残りが動かない。検査ではないが、置き場所を替える必要がある。
4. **`tests/validation/actions_policy.py`（:90）は、切替を待たずに、今の木で落ちる。** この検査は CI の契機を固定しており、PR の宛先は `main` だけを認める（`actions_policy.py:24-28`）。フェーズ 1 の最初の変更が契機に `restructure/agent-plugins-v1` を足した（:6）が、検査の側は変わっていない（読み取り。仮想環境が無いので、実行はしていない）。このままだと、CI は :90 で不合格になり、同じ手順の残り（21 本の試験と A2）と、その後ろの手順（:118-132）が動かない。
5. 同じ検査は、ワークフローのファイルが 1 つだけであること（`actions_policy.py:22-23`）、ジョブが今の 3 つだけであること（:30）、使う Action が 3 種類だけであること（:45）も固定している。再生成一致のジョブや 2 つ目のワークフローを足す場合は、同じ変更でここも直す。

## 2. 走査する検査

### 2.1 共有の部品（S）

単独では実行されない。複数の試験がここで落ちるので、直す場所はここになる。

| 番号・場所 | 条件 | 走査するもの | 切替後にどう落ちるか | 呼び出し元 | 提案と理由 |
|---|---|---|---|---|---|
| **S1** `tests/native/standalone.mjs:12-32` | 1 | 指定したホストのカタログの全項目（:18）。参照先が `./plugins/<名前>` と一致すること（:24-25）、Codex ではルートに `plugin.json` が無いこと（:26）、`plugins/<名前>/.<ホスト>-plugin/plugin.json` の名前と依存（:27-29） | どの 1 件の切替でも :25 で落ちる（模擬）。参照先の比較だけを直しても、ルートの `plugin.json` だけを持つ新しい Codex 版は :26 と :27 で落ちる（読み取り） | A6、A8、A9、A10、A11、A12、A13、A14。S3 を通して A15〜A19 | **付け替える（新旧とも）**。この 1 行のために 12 本（A6、A8〜A10、A12〜A19）が最初の切替から落ちるので、最初に直す |
| **S2** `tests/native/selection.mjs:7-46` | 2、3 | 13 件の名前と 94 スキルの固定の一覧（:7-21）。`plugins/<名前>/skills` の中身との一致（:27-28）、Codex のマニフェストの `skills` の値（:25）、フックの設定（:37） | 切り替えたプラグインについて呼ばれると、:27 でフォルダが無く落ちる。置き場所を直しても、標準形式のマニフェストは `skills` を持てない（設計書 2.2 節）ので :25 で落ちる（読み取り） | A3、A4、A8、A9、A10、A14、S3、`tests/extra/switch-hosts.mjs:114` | **付け替える（新旧とも）**。公開範囲が黙って広がるのを防ぐ一覧なので内容は残し、置き場所とマニフェストの読み方だけを替える |
| **S3** `tests/native/loader.mjs:15-109` | 1、3 | 渡された名前の組（:20、:40、:52）と、S1 を通したカタログの全項目（:49） | `--candidate` なしは、どの 1 件の切替でも :49 から S1 の :25 で落ちる（模擬）。`--candidate` ありは合成のカタログだけを見るので、組に無いプラグインの切替では落ちない（模擬で :43 まで進む）。extension-toolkit の切替では、生成器の場所（:13）が無くなり :45 で落ちる（読み取り） | A15〜A19、B9（`--hosts`） | **付け替える（残りだけ）**。S1 を直せば :49 は通るので、ここで直すのは生成器の場所（:13）だけでよい |
| **S4** `tests/validation/dispatch-cases.mjs:12-45` | 2、4 | `plugins/` を再帰で列挙した評価例（:14-16。今は 1,414 件）と、`branches.json` の 222 件との照合（:40-44） | 列挙は落ちず、件数が減るだけ。照合は、anaguma を除く 12 件のどれを切り替えても、件数が足りず :42 で落ちる（件数を模擬で確認。project-harness の切替では 83 / 222） | A10（`--cases`、`--branches`）、A11（`run.mjs:67`） | **付け替える（残りだけ）**。評価例は新しい配布物に入らない（設計書 1.2 節）ので、`plugins/` に残る分だけを数え、照合する一覧も同じ条件で絞る |
| **S5** `tests/business/paired/inputs.mjs:18-221` | 3、4 | `cases.json` のうち 9 プラグインの 506 件（:33-53）。Git で追跡されていること（:18、:38）、本文のハッシュ（:50、:192）、手順の文書（:108-133、:193-196） | coding、connector、credentials-manager、deep-code-review、deep-test、extension-toolkit、maintenance、project-harness、skill-router のどれを切り替えても、読み込んだ時点で :38 が落ちる。anaguma、convert-doc、meeting-minutes、session-usage の切替では落ちない（13 通りを模擬） | A7、A21、A22、A23、`tests/business/paired/verdict.mjs:2` | **付け替える（残りだけ）**。対象を `plugins/` に残るプラグインに絞り、506（:52-53）を内訳の合計に替える |

### 2.2 プラグインに入っている道具（T）

本体が `plugins/` にある。T1〜T3 は、`sources/extension-toolkit/` に作る新しい版で直すことになる。T4 だけは `plugins/skill-router` を直すので、`plugins/` を変えないフェーズ 1 では直せない。

| 番号・場所 | 条件 | 走査するもの | 切替後にどう落ちるか | 呼び出し元 | 提案と理由 |
|---|---|---|---|---|---|
| **T1** `plugins/extension-toolkit/references/scripts/native/scaffold.mjs:53-115`、`:216-281` | 1 | `register`、`unregister`、`sync-readme` のたびに、両カタログの全項目と README の共通の表を照合する（:61-80）。参照先は `./plugins/<名前>` に固定（:53-57） | 1 件でも切り替わっていると、どのプラグインを操作しても :74 の `Conflicting catalog or README: claude` で、書き込む前に止まる（模擬。coding の `sync-readme` と `register`、session-usage の `unregister`）。`add-skill` は止まらない（模擬） | 手動（native-toolkit、marketplace-toolkit）。A3 の後半、`wave1/generation.mjs`、S3 の :45、`business/toolkit.mjs` は合成のリポジトリで使う | **付け替える（新旧とも）**。直さないと、残る旧構成のプラグインの版を README に同期できない |
| **T2** `plugins/extension-toolkit/skills/extension-review/references/scripts/checks/run_checks.py:854-1150`、`:1612-1702`、`:1834-1879` | 1、2（対象にリポジトリのルートを渡した場合） | 対象の下の全てのカタログ（:967-994）とマニフェスト（:1010、:1331、:1616）。同じカタログの依存先は `./plugins/<名前>` だけを認める（:876-879） | 処理は止まらない（読み取り）。<br>(1) 新しい配置の `scripts/` を、「直下 scripts の旧配置」（High）として全部報告する（:1870-1871）<br>(2) 版を指定した依存があると、切替済みの依存先の版を読めず「要手動確認」（High）になる（:876-877、:1067-1069）。今は依存の宣言が 0 件なので出ない<br>(3) 版の検査は、比較元に無いマニフェストを飛ばす（:1686-1687）ので、切替と同時の版上げを見ない | 手動（extension-review の `automated-checks.md:21`、marketplace-publish）。`repair/checker.py` と `business/toolkit.mjs:204-213` は合成の入力で使う。CI は実物のリポジトリに掛けていない | **付け替える（新旧とも）**。直さないと、新しい配布物のレビューが誤った High で埋まる（設計書 10.2 節の改修対象） |
| **T3** `plugins/extension-toolkit/references/scripts/hooks/check_version_bump.sh:52-148` | 2（変更のあった分） | `plugins/` の下の変更からプラグイン名を集め（:52-99）、両ホストの版を比べる（:114-148） | 落ちない。常に終了コード 0 で、消えた `plugins/<名前>` は :129 と :132 で飛ばす。ただし対象が `plugins/` に固定（:57、:62、:69）なので、`sources/` や `distributions/` を変えても版の上げ忘れを知らせなくなる（読み取り） | フック（`adapters/claude-code.json` と `adapters/codex.json` の、コミット前と応答の終了時）。試験は `wave1/hooks.sh` | **付け替える（新旧とも）**。落ちずに黙って効かなくなるので、試験では気付けない |
| **T4** `plugins/skill-router/references/scripts/suggest.mjs:84-110` | 1 | 指定したホストのカタログの全項目。参照先が `./plugins/<名前>` であること（:94-95）、マニフェスト（:96-98）、スキル（:102-107） | 1 件でも切り替わっていると :94 で失敗し、候補を 1 つも返さずに終了コード 1 になる（模擬） | 利用者の手動の推薦（`suggest-skill`）、A5。`wave4/router.mjs` は合成のリポジトリで使う | **付け替える（新旧とも）**。利用者の手元でも推薦の全体が止まるので、最初の切替より前に、対応した版を掲載しておく（設計書 11.1 節の 3） |

### 2.3 全件を走査する検査（A）

| 番号・場所 | 条件 | 走査するもの | 切替後にどう落ちるか | 呼び出し元 | 提案と理由 |
|---|---|---|---|---|---|
| **A1** `plugins/extension-toolkit/references/scripts/native/check.mjs:219-324`（`files.mjs:12-17` を使う） | 1、2、4 | `plugins/` の下の全ディレクトリ（:269-272）、両カタログの全項目（:275-318）、README の表（:278、:317-319）、比較元からの `plugins/` の変更と消失（:237-261） | 1 件の切替で、3 つの関門に順に当たる（どれも模擬）。<br>(1) :294-295 `Missing claude manifest: <名前>`<br>(2) それを直しても :312-315 `Invalid source/policy`<br>(3) さらに `--base` 付きでは :243-246 から :184 の `Review deletion: <名前>`。廃止を認める表（:176-178）に無いため<br>extension-toolkit の切替では検査器そのものが無くなる。全件の切替で `plugins/` が無くなると :269 で落ちる（模擬）。また、版の増加は `plugins` の下だけを見る（:238-239）ので、切替済みの分は落ちずに対象から外れる | CI :46、`docs/verification.md:9`、`README.md:133`、`native.md:43`、extension-review、anaguma の `release-checks.md:31`。A3 の後半、`wave1/generation.mjs`、`wave1/retirement.mjs`、`business/toolkit.mjs` は合成のリポジトリで使う | **付け替える（新旧とも）**。版の増加、掲載、削除を PR ごとに見る唯一の検査なので、残る旧構成のためにも要る |
| **A2** `.github/workflows/plugin-checks.yml:103-105` と `plugins/extension-toolkit/references/scripts/native/layout.mjs:6-27` | 2 | `plugins/*` の全件。直下の許可名（`layout.mjs:23`）と、スキル直下の許可名（`layout.mjs:26`） | 1 件の切替では落ちない。切り替えた分が `plugins/*` に出なくなるだけである（読み取り）。extension-toolkit の切替では `layout.mjs` が無くなり、CI の手順（:81-117）ごと止まる（読み取り）。全件の切替では `plugins/*` が展開されず、`layout.mjs:7` で落ちる（模擬）。新しい配布物を渡すと、`scripts` や `plugin.json` が許可名に無く不合格になる（読み取り） | CI :103-105、`validation-rules.md:40-44` | **付け替える（新旧とも）**。切替済みの配布物の配置を、どこも見なくなるのを防ぐ。呼び出す場所も `plugins/` の外へ移す |
| **A3** `tests/wave1/checks.mjs:10-61` | 1、3 | 13 件の固定の一覧（:10-16、:43-51）、両カタログ（:28-29、:43）、README の表（:30-42）、名指しの設定（:17-27、:52-61）。:62 から後ろは、合成のリポジトリでの検査器の試験 | :39 が `plugins/<名前>/.codex-plugin/plugin.json` を読めずに落ちる。README の備考のリンクも新しい場所に替えていると、その前の :38 で落ちる。最初の繰り返しを直しても :46 で落ちる。extension-toolkit の切替では :18 から :17 で落ちる（いずれも模擬） | CI :52、`docs/verification.md:10`、anaguma の `release-checks.md:31` | **付け替える（新旧とも）**。説明文の一致（:49）、備考のリンク（:38）、両ホストのフックの対（:50）は A1 に無い検査なので、:10-61 を切り出して残す。:62 から後ろは extension-toolkit の凍結で止める |
| **A4** `tests/continuity/portability.mjs:8-68` | 1、3 | 両カタログの名前の一致（:9-11）、全件のマニフェスト、スキル、コマンド、役割、フック（:18-57）、`docs/commands.md` の対応表（:16、:65）、固定の件数 94・34・13・55（:61-66） | :20 がマニフェストを読めずに落ちる。繰り返しから外しても、:62 の 94 件で落ちる（どちらも模擬）。新しい Codex 版は `.codex-plugin/plugin.json`（:21）もコマンドも持たないので、読み方も替わる（読み取り） | CI :65、`docs/verification.md:20`、`docs/project-harness-design-bridge-integration.md:192`、anaguma の `release-checks.md:31` | **付け替える（新旧とも）**。コマンド 55 件の対応表と、両ホストのフックの並びを見るのはここだけ |
| **A5** `tests/repair/router.mjs:8-25` | 1、3 | `docs/commands.md` の 55 行（:9-11）を、両ホストで 1 行ずつ T4 に渡す（:12-23） | T4 が終了コード 1 を返し、:17 で落ちる。skill-router の切替では、:8 のスクリプトが無くて落ちる（どちらも模擬） | CI :97、`docs/verification.md:20` | **付け替える（新旧とも）**。T4 を直せば、替えるのはスクリプトの場所（:8）だけで済む |
| **A6** `tests/native/standalone.test.mjs:13-41` | 1 | 実物の両カタログ（:14）と、合成のカタログ（:15-41） | :14 から S1 の :25 で落ちる（模擬） | CI :125 | **付け替える（新旧とも）**。S1 と一緒に直し、合成の例に新しい参照先の正例と負例を足す |
| **A7** `tests/business/paired/controls.mjs:14-241` | 3 | S5 の 506 件の採点基準（:14-20）と入力の組み立て（:46-49）、採点器の反例 | S5 と同じ 9 件の切替で落ちる（模擬）。S5 を直しても、名指しの反例が残るので 5 件の切替では落ちる。project-harness は :29、deep-code-review は :60、deep-test は :95、extension-toolkit は :126、connector は :152（模擬） | CI :47、`tests/business/paired/README.md:12` | **付け替える（残りだけ）**。S5 に加えて、名指しの反例にも、対象が残っているときだけ動く条件を付ける |
| **A8** `tests/native/individual.mjs:12-54` | 1、3 | カタログの全項目を、1 件ずつ別の隔離した環境に導入する（:15-53）。13 件に固定（:13） | :12 から S1 の :25 で落ちる（模擬）。S1 を直しても、:19 と :37 が `plugins/<名前>` を読む（読み取り） | CI :228-229、`tests/business/README.md:3` | **付け替える（新旧とも）**。新旧が混ざったカタログから 1 件ずつ導入できることを、実機で確かめられる |
| **A9** `tests/extra/catalog.mjs:12-70` | 1、3 | 両ホストで、全項目を 1 つの環境にまとめて導入する（:17-25、:54-60）。13 件に固定（:29、:61） | :12 から S1 の :25 で落ちる（模擬）。S1 を直しても、:18、:20、:33、:68 が `plugins/<名前>` を前提にしている（読み取り） | CI :226 | **付け替える（新旧とも）**。新旧が混ざったカタログを 1 つの環境に全部入れる試験は、ほかに無い |
| **A10** `tests/parity/dispatch.mjs:24-54` | 1、3 | 全項目のスキルを写した合成のカタログ（:25-34）を導入し（:36-49）、94 スキル（:50）を 1 つずつ起動する。`--branches` では S4 も使う | :24 から S1 の :25 で落ちる（模擬）。S1 を直しても、:29、:33、:41 が `plugins/<名前>` を読み、`--branches` は S4 の :42 で落ちる（読み取り） | CI :230-231 と :234-235、`tests/business/README.md:7` | **付け替える（残りだけ）**。新しい配布物での起動は V100-03 と V100-09 が受け持つので、旧構成の残りに絞り、94 を内訳の合計に替える |
| **A11** `tests/business/run.mjs:35-138` | 1、2、3、4 | `cases.json` の 809 件（:35-56。11 プラグイン）、`branches.json` の 222 件（:61-81）、`plugins/` の全部の評価例（:67-91）。件数と一覧のハッシュを固定している | `cases.json` にある 11 件の切替では :50 で評価例が無く、anaguma と session-usage の切替では :68 で件数が合わず落ちる（13 通りを模擬） | CI :244、`tests/business/README.md:35`、`:41` | **付け替える（残りだけ）**。残る旧構成の業務処理 270 件を実際に動かす唯一の試験なので、件数と一覧の固定値（:38-41、:62、:65、:68、:89-91）をプラグインごとに分ける |
| **A12** `tests/native/release.mjs:10-110` | 1、3 | 両カタログ（:10）と、旧版の convert-doc 5.0.0 の時のカタログと今のカタログの、登録の全項目の比較（:32-60） | :10 から S1 の :25 で落ちる（模擬）。S1 を直しても、:60 の比較が参照先の違いで落ちる（読み取り） | CI :233 | **止める**（最初の切替の前）。旧構成どうしの更新と切り戻しを、参照先が変わらない前提で比べる試験で、新構成では V100-11 が受け持つ |
| **A13** `tests/wave0/hosts.mjs:13-162` | 1、3 | 両カタログ（:13）、Claude のカタログの 13 件（:26）、convert-doc の 6 通りの配置（:89） | :13 から S1 の :25 で落ちる（模擬）。convert-doc の切替では、S1 を直しても :22 で落ちる（読み取り） | CI :220。`docs/verification.md:25` に紹介がある | **付け替える（残りだけ）**。S1 を直せば手直しは要らない。convert-doc の凍結で止める |
| **A14** `tests/wave1/hosts.mjs:21-83` | 1 | `--candidate` なしは両カタログ（:36）と extension-toolkit。`--candidate` ありは extension-toolkit だけの合成のカタログ（:25-32） | なしは、どの 1 件の切替でも :36 から S1 の :25 で落ちる（模擬）。ありは、ほかのプラグインの切替では落ちない（模擬で :29 まで進む） | CI :221-222 | **止める**（extension-toolkit の凍結と同時）。extension-toolkit だけの導入試験である。ほかのプラグインを先に切り替える場合は、S1 を直せばそのまま動く |
| **A15** `tests/wave3/hosts.mjs:10-25` | 1、3 | meeting-minutes、deep-test、deep-code-review の組（:10-14）を S3 で導入する | `--candidate` なしは、どの 1 件の切替でも S3 の :49 から S1 の :25 で落ちる（模擬）。ありは、組の 3 件と extension-toolkit の切替でだけ落ちる（ほかの切替は模擬、組の分は読み取り） | CI :224-225 | **付け替える（残りだけ）**。S1 と S3 を直し、凍結した分を組（:10-14、:18）から外す |
| **A16** `tests/wave2/hosts.mjs:8-61` | 1、3 | coding、maintenance、project-harness の組（:8-12）を S3 で導入する | どの 1 件の切替でも S3 の :49 から S1 の :25 で落ちる（模擬） | なし（手動だけ） | **止める**（最初の切替の前）。CI にも手順書にも呼び出しが無く、付け替えても合否を確かめる機会が無い |
| **A17** `tests/wave4/hosts.mjs:6-21` | 1、3 | connector、session-usage、skill-router の組（:6-11）を S3 で導入する | A16 と同じ（模擬） | なし（手動だけ） | **止める**（最初の切替の前）。理由は A16 と同じ |
| **A18** `tests/extra/hosts.mjs:11-30` | 1 | credentials-manager（:11-16）を S3 で導入する | A16 と同じ（模擬） | なし（手動だけ） | **止める**（最初の切替の前）。理由は A16 と同じ |
| **A19** `tests/extra/design-hosts.mjs:10-61` | 1 | project-harness（:10-13）を S3 で導入する | A16 と同じ（模擬） | なし（手動だけ。`docs/project-harness-design-bridge-integration.md:147` に名前だけある） | **止める**（最初の切替の前）。理由は A16 と同じ |
| **A20** `tests/parity/router-examples.py:11-57` | 2 | `plugins/*/skills/*/SKILL.md` の説明文にある例文（:23-30）が、既定の採点で全部 1 位になること（:36-57） | 列挙は落ちず、切り替えたプラグインの例文が黙って外れる。skill-router の切替では、:14 の読み込みで落ちる（どちらも読み取り）。残る例文の順位が変わるかは未確認（4 章の 1） | なし（手動だけ） | **止める**（最初の切替の前）。呼び出し元が無く、対象が減っても気付けない |
| **A21** `tests/business/paired/run.mjs:9-36` | 3 | S5 の 506 件を、実モデルに渡す組に分ける（:28-30） | S5 と同じ 9 件の切替で、:9 の読み込みで落ちる（読み取り。S5 の結果による） | 手動（`tests/business/paired/README.md:16-25`） | **付け替える（残りだけ）**。S5 を直せば手直しは要らない |
| **A22** `tests/business/paired/grade.mjs:4-122` | 3 | S5 の 506 件の採点（:19、:43-94） | S5 と同じ 9 件の切替で、:4 の読み込みで落ちる（読み取り。S5 の結果による） | 手動（`tests/business/paired/README.md:26`） | **付け替える（残りだけ）**。S5 を直せば手直しは要らない |
| **A23** `tests/business/paired/handoff.mjs:9-212` | 3 | S5 の全件の引き継ぎ（:39-46）と、導入済みの project-harness（:115-130） | S5 と同じ 9 件の切替で、:9 の読み込みで落ちる（読み取り。S5 の結果による）。**切替を待たずに、今の木でも、正しい引数を渡しても :41 で必ず落ちる。** :41 は S5 の件数が 528 であることを求めるが、538de1e1（#68）で S5 の側だけが 506 に変わった（読み取り） | 手動（`tests/business/paired/README.md:44`） | **止める**（最初の切替の前）。今も通らず、CI からも呼ばれない |

### 2.4 固定の一覧を持つ試験（B）

名前のあるプラグインを切り替えたときだけ落ちる。ほかのプラグインの切替では落ちない（読み取り。B5 は anaguma の切替で合格することを模擬で確認）。条件は全て 3。

| 番号・場所 | 見ているプラグイン | 切替後にどう落ちるか | 呼び出し元 | 提案と理由 |
|---|---|---|---|---|
| **B1** `tests/repair/setup.mjs:12-83` | extension-toolkit、connector、credentials-manager、meeting-minutes、convert-doc、skill-router、deep-test（:12） | どの 1 件でも、:21 のスクリプトが無く、:23 の終了コードの比較で落ちる（読み取り） | CI :96 | **付け替える（残りだけ）**。一覧（:12）を、`plugins/` に残るものに絞るだけで済む |
| **B2** `tests/repair/checker.sh:5-106` | deep-code-review（:5-6）、connector（:7）、deep-test（:99） | 順に :9、:12、:99 で落ちる（読み取り） | CI :99 | **付け替える（分ける）**。落ちると、CI の同じ手順の後ろ（:100-117）が全部動かない |
| **B3** `tests/repair/portable-scripts.sh:5-42` | connector（:5）、session-usage（:6）、deep-test（:7） | どの 1 件でも :8 で落ちる（読み取り） | CI :102 | **付け替える（分ける）**。3 本の確認は互いに独立している |
| **B4** `tests/repair/public-fetch.sh:5-44` | deep-code-review（:7、:12、:38）、coding（:8） | :7 か :8 で落ちる（読み取り） | なし（手動だけ） | **止める**（どちらかの凍結と同時）。呼び出し元が無い |
| **B5** `tests/parity/quality.mjs:7-215` | project-harness（:7、:23-25、:72）、deep-code-review（:15-18、:33-37）、deep-test（:37、:65）、connector（:37、:86）。スキルの件数 9・15・10 も固定（:37） | project-harness は :7 の読み込みで、1 行も動かずに落ちる。deep-code-review は :15、deep-test と connector は :38 で落ちる（いずれも模擬） | CI :66 | **付け替える（分ける）**。project-harness の切替だけで、残る 3 件の検査まで動かなくなる |
| **B6** `tests/parity/documents.mjs:10-40` | convert-doc（:10）、meeting-minutes（:12、:31） | convert-doc は :24、meeting-minutes は :30 の実行が失敗し、:18 で落ちる（読み取り） | CI :106 | **付け替える（分ける）**。Word の出力（:29-32）を分ければ、片方の凍結がもう片方を止めない |
| **B7** `tests/parity/hooks.mjs:17-45` | credentials-manager（:33、:35）、extension-toolkit（:37、:40） | :19 でマニフェストが無くて落ちる（読み取り） | CI :68-69 | **付け替える（分ける）**。1 本のまま止めると、残る側の通知の検査まで止まる |
| **B8** `tests/parity/operations.mjs:14-199` | session-usage（:24）、maintenance（:57-58、:186） | maintenance の切替では、:57 の読み込みで 1 行も動かずに落ちる（模擬）。session-usage の切替では :18 で落ちる（読み取り） | CI :67 | **付け替える（分ける）**。maintenance の切替で、session-usage の検査まで動かなくなる |
| **B9** `tests/continuity/flow.mjs:14-87` | convert-doc、project-harness（:14-17）。`--hosts` では S3 を通して extension-toolkit も使う | project-harness は :46、convert-doc は :62 から `wave0/html.mjs:25` で落ちる（読み取り）。`--hosts` は、extension-toolkit の切替でも S3 の :45 で落ちる（読み取り） | CI :109 と :232、`docs/verification.md:21` | **止める**（convert-doc か project-harness の凍結と同時）。2 件を組み合わせた引き継ぎの通しで、新構成では V100-12 が受け持つ |
| **B10** `tests/continuity/workspace.mjs:11-50` | extension-toolkit（:11）、maintenance（:12） | extension-toolkit は :29、maintenance は :48 で落ちる。:25 と :27 は「不合格になること」を見るので、検査器が無くても通ってしまう（読み取り） | CI :70-71 | **付け替える（分ける）**。maintenance の分（:45-49）だけを残し、ほかは extension-toolkit の凍結で止める |
| **B11** `tests/wave4/connector.mjs:7-63` | connector（:7、:39）、deep-code-review（:10） | connector は :9、deep-code-review は :10 で落ちる（どちらも模擬） | CI :123、A17 | **付け替える（分ける）**。deep-code-review に頼るのは、GraphQL の写しの一致（:10）だけ |
| **B12** `tests/harness/router-switch.mjs:14-100` | skill-router（:14）、project-harness（:26） | skill-router は :57、project-harness は :78 から :45 で落ちる（読み取り） | CI :117、`docs/verification.md:19` | **止める**（どちらかの凍結と同時）。design-bridge から project-harness への、過去の 1 回の移行の回帰試験である |
| **B13** `tests/validation/services-local.mjs:10-134` | maintenance（:21）、project-harness（:116） | :14 の終了コードの比較で落ちる（読み取り） | なし（手動だけ。`docs/project-harness-design-bridge-integration.md:149` に名前だけある） | **止める**（どちらかの凍結と同時）。同じ対象を、`wave2/cleanup.mjs` と `extra/design.mjs` が CI で見ている |
| **B14** `tests/business/paired/hook-privacy.mjs:17-86` | credentials-manager（:18）、skill-router（:19） | :43 の終了コードの比較で落ちる（読み取り） | なし（手動だけ） | **止める**（どちらかの凍結と同時）。呼び出し元が無い |
| **B15** `tests/business/live/measure.mjs:39-47` | meeting-minutes、convert-doc（:40） | 渡した組の文書が切替済みなら、:42 の読み込みで落ちる（読み取り） | 手動（`tests/business/live/README.md:19-22`）、B16 | **止める**（どちらかの凍結と同時）。実モデルを使う手動の試験で、合否の条件に入っていない |
| **B16** `tests/business/live/outputs.mjs:18-24` | convert-doc（:54）、meeting-minutes（:78） | :19 でマニフェストが無くて落ちる（読み取り） | 手動（`tests/business/live/README.md:34-36`） | **止める**（どちらかの凍結と同時）。理由は B15 と同じ |

### 2.5 調べたうえで、走査に当たらないと判断したもの

| 場所 | 判断の理由 |
|---|---|
| `tests/wave4/credentials.mjs:10-11` | Codex のカタログに credentials-manager が 1 件あることだけを見る。参照先は見ない |
| `tests/extra/design.mjs:16`、`:21` と `tests/extra/design-profiles.mjs:435-444` | 両カタログから、project-harness の項目のキーと、design-bridge が無いことだけを見る。参照先の値は見ない |
| `tests/extra/switch-hosts.mjs:30-34` | 両カタログの項目を、写したフォルダの `plugins/<名前>` の有無で絞るだけ。ほかのプラグインの切替では落ちない |
| `tests/wave1/generation.mjs`、`tests/wave1/retirement.mjs`、`tests/repair/checker.py`、`tests/repair/license.mjs`、`tests/business/toolkit.mjs` | 合成のリポジトリのカタログとプラグインを使い、実物のカタログは読まない。ただし `retirement.mjs:150-151` と `:271-274` は `check.mjs` の本文の形まで見ているので、旧 `check.mjs` を直す場合は一緒に直す |
| `tests/wave1/hooks.sh:17-18`、`tests/parity/hooks.mjs:41` | ほかのプラグインのパスを、フックに渡す文字列として使うだけ |
| `plugins/extension-toolkit/references/scripts/hooks/enforce_toolkit_routing.sh:44-72` | 編集された 1 つのパスの綴りを見るだけ。ただし綴りが `plugins/` に固定なので、切替後は `sources/` などの編集を案内しなくなる |
| `plugins/extension-toolkit/references/scripts/evals/run_evals.py` | 引数で渡された 1 か所の評価例だけを集める |
| `plugins/skill-router/references/scripts/routing/codex_registry.py:36-46` | 利用者が導入したプラグインを読み、リポジトリのカタログは読まない。ただし導入先の `.codex-plugin/plugin.json` を前提にしている |

調べる範囲の外だが、評価例にも同じ理由で落ちるものがある。`plugins/skill-router/skills/suggest-skill/evals/` の case-02 と case-03 は、実物のリポジトリに T4 を掛ける。`plugins/extension-toolkit/skills/native-toolkit/evals/` の case-05 は、extension-toolkit と skill-router の両方の `plugins/<名前>` が要る。

## 3. プラグインごとの試験

プラグインを凍結するときに、一緒に止める候補である。

### 3.1 専用の試験

ファイル数は、`tests/` の中でそのプラグインだけを見るファイルの数（補助のファイルを含む）。CI の行は 1 章と同じファイルのもの。

| プラグイン | ファイル数 | 代表のパス | CI の行 | この切替で落ちる B | プラグインに同梱の試験 |
|---|---:|---|---|---|---|
| anaguma | 0 | — | なし | なし | `references/scripts/tests/` と `references/scripts/hooks/tests/` の 407 ファイルと `demo.sh` 1 本。入口は `bb.sh selftest` で、CI には登録せず手元で回す（`references/ops/release-checks.md:28-30`） |
| coding | 2 | `tests/wave2/coding.mjs` | :58 | B4 | なし |
| connector | 2 | `tests/validation/services_fetch.py` | :92、:93-94、:124 | B1、B2、B3、B5、B11 | `skills/github/evals/check-routes.mjs`、`skills/ailead/references/scripts/evals/verify_offline.py`、`demo.sh` 8 本 |
| convert-doc | 5 | `tests/continuity/convert.mjs` | :108 | B1、B6、B9、B15、B16 | `demo.sh` 6 本 |
| credentials-manager | 3 | `tests/wave4/credentials.mjs` | :113、:118-120 | B1、B7、B14 | `references/scripts/hooks/tests/test_hooks.sh` |
| deep-code-review | 2 | `tests/wave3/review.mjs` | :111 | B2、B4、B5、B11 | なし |
| deep-test | 3 | `tests/wave3/report.mjs` | :100-101、:112 | B1、B2、B3、B5 | なし |
| extension-toolkit | 5 | `tests/wave1/generation.mjs` | :51、:53、:55-56、:95、:98 | B1、B7、B9（`--hosts` だけ）、B10 | なし |
| investigation（`b6e8cfa4`） | 32（ほかに検体 5） | `tests/investigation/ledger.test.mjs` | ジョブ `investigation` の全部（2 つの OS、Node.js 22 と 24） | なし | `skills/orchestrator-investigation/evals/demo.sh` |
| maintenance | 3 | `tests/wave2/cleanup.mjs` | :59 | B8、B10、B13 | なし |
| meeting-minutes | 7 | `tests/wave3/minutes.mjs` | :110 | B1、B6、B15、B16 | なし |
| project-harness | 31（ほかに検体 73） | `tests/harness/compat.mjs`、`tests/extra/design.mjs` | :54、:57、:60-64、:114-116、:126-132、`screens` の全部、`isolated-cli` の :227 | B5、B9、B12、B13 | なし |
| session-usage | 2 | `tests/wave4/usage.mjs` | :50、:121 | B3、B8 | なし |
| skill-router | 4 | `tests/parity/router.mjs` | :107、:122 | B1、B12、B14 | `references/scripts/tests/` の 12 本 |

- `tests/wave0/handoff.mjs` のうち `--generated` なしの実行（CI :54 の前半）は、リポジトリの除外設定と `tests/fixtures/harness` だけを見る。project-harness を凍結しても残せる。
- `tests/` の 234 ファイルの内訳: 専用 142（検体 73 を含む）、S・A・B 42、A11 の部品 20、S5 の部品 15、共通の土台 6、プラグインを読まない試験 4、文書 4、B15 の設問 1（`tests/business/live/boundary.mjs`。meeting-minutes と convert-doc の両方を見る）。

専用の試験のうち、CI から呼ばれないもの（手動だけ。`tests/` からの相対パス）

| プラグイン | 試験 |
|---|---|
| coding | `validation/conventions-read.mjs` |
| connector | `business/paired/projectboard-safety.mjs` |
| convert-doc | `validation/doc_extract.py`、`validation/doc_render.py`、`business/live/design.mjs`、`business/live/links.py` |
| credentials-manager | `validation/services-hooks.mjs` |
| deep-code-review | `validation/quality-output.mjs` |
| deep-test | `validation/quality-report.mjs` |
| maintenance | `validation/services-sync.mjs`、`validation/services-updater.mjs` |
| meeting-minutes | `validation/services_subtitles.py`、`business/live/` の `compose.mjs`、`exchange.mjs`、`review.mjs`、`year.mjs`、`render_edges.py` |
| project-harness | `validation/conventions-freshness.mjs`、`extra/capture_network.py` |
| skill-router | `business/paired/router-safety.mjs`、`business/paired/router-toggle.mjs` |

`compose.mjs` と `review.mjs` は、CI の `live/controls.test.mjs`（:49）が採点の関数を読み込む。止めるときにファイルまで消すと、:49 が落ちる。

### 3.2 固定の件数の内訳

「残りだけ」に絞るときに使う、プラグインごとの数。合計は、今の試験が固定している値と一致する。

| プラグイン | スキル | 役割 | フック | コマンド | 業務試験の全件 | うち実行する分 | S5 の対象 | 分岐の評価例 | その他の評価例 | 評価例の計 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| anaguma | 8 | 4 | 4 | 3 | 0 | 0 | 0 | 0 | 123 | 123 |
| coding | 11 | 4 | 0 | 2 | 60 | 10 | 50 | 13 | 3 | 76 |
| connector | 9 | 0 | 0 | 18 | 90 | 42 | 48 | 6 | 0 | 96 |
| convert-doc | 6 | 0 | 0 | 7 | 63 | 50 | 0 | 15 | 98 | 176 |
| credentials-manager | 3 | 0 | 3 | 1 | 37 | 9 | 28 | 3 | 32 | 72 |
| deep-code-review | 10 | 13 | 0 | 3 | 130 | 19 | 111 | 19 | 7 | 156 |
| deep-test | 15 | 9 | 0 | 2 | 196 | 41 | 155 | 5 | 13 | 214 |
| extension-toolkit | 12 | 4 | 3 | 1 | 97 | 27 | 70 | 12 | 12 | 121 |
| maintenance | 3 | 0 | 0 | 8 | 29 | 14 | 15 | 5 | 57 | 91 |
| meeting-minutes | 6 | 0 | 0 | 2 | 42 | 22 | 0 | 3 | 0 | 45 |
| project-harness | 7 | 0 | 1 | 3 | 60 | 32 | 28 | 139 | 2 | 201 |
| session-usage | 2 | 0 | 0 | 1 | 0 | 0 | 0 | 1 | 13 | 14 |
| skill-router | 2 | 0 | 2 | 4 | 5 | 4 | 1 | 1 | 23 | 29 |
| **合計** | 94 | 34 | 13 | 55 | 809 | 270 | 506 | 222 | 383 | 1,414 |

固定している場所: スキル 94 は `portability.mjs:62` と `dispatch.mjs:50`、役割 34 は `portability.mjs:63`、フック 13 は `portability.mjs:64`、コマンド 55 は `portability.mjs:66` と `repair/router.mjs:11`、809 と 270（245 + 25）は `business/run.mjs:38-41`、506 は `inputs.mjs:52-53`、222 は `business/run.mjs:62` と `branches.json`、その他 383 は `business/run.mjs` の 260（:68、:89）と anaguma の 123（:65）の和。

### 3.3 新しい試験と、切り替えるときに止めてよい旧い試験

フェーズ 2 で、旧い試験の場面を新しい試験へ移した。移した先と、期待を変えた所は、[プラグインごとの記録](plugins/) にある。「自分の分」は、複数のプラグインを見る試験のうち、そのプラグインの場面だけ。

| プラグイン | 新しい試験（`tests/v100/plugins/` から） | 止めてよい旧い試験 | 自分の分だけ止めてよいもの |
|---|---|---|---|
| anaguma | `anaguma/` | 無い（CI に登録していない） | — |
| coding | `coding.test.mjs` | `tests/wave2/coding.mjs`、`tests/validation/conventions-read.mjs` | B4 |
| connector | `connector.test.mjs`、`connector/` | `tests/validation/services_fetch.py`、`verify_offline.py`、`check-routes.mjs`、`tests/business/paired/projectboard-safety.mjs` | B1、B2、B3、B5、B11、`tests/business/services.mjs` |
| convert-doc | `convert-doc.test.mjs`、`convert-doc/` | `tests/continuity/convert.mjs`、`tests/validation/doc_extract.py`・`doc_render.py` | B1、B6、B9 |
| credentials-manager | `credentials-manager/` | `tests/wave4/credentials.mjs`、`tests/validation/services-hooks.mjs`、`tests/extra/vault.py` | B1、B7、B14 |
| deep-code-review | `deep-code-review.test.mjs` | `tests/wave3/review.mjs`、`tests/validation/quality-output.mjs`、B4 | B2、B5、B11 |
| deep-test | `deep-test.test.mjs`、`deep-test/` | `tests/wave3/report.mjs`、`tests/repair/archive.mjs`、`tests/validation/quality-report.mjs` | B1、B2、B3、B5 |
| investigation | `investigation/` | `tests/investigation/` の全部、`demo.sh` | — |
| maintenance | `maintenance.test.mjs` | `tests/wave2/cleanup.mjs`、`tests/validation/services-sync.mjs`・`services-updater.mjs` | B8、B10、B13 |
| meeting-minutes | `meeting-minutes.test.mjs` | `tests/wave3/minutes.mjs`、`tests/validation/services_subtitles.py`、`tests/business/live/render_edges.py` | B1、B6 |
| project-harness | `project-harness/` | `tests/harness/` の全部、`tests/extra/` の `design*`・`capture*`（`design-hosts.mjs` を除く）、`tests/wave2/harness.mjs`・`work.mjs`、`tests/wave3/handoff.mjs`、`tests/wave0/handoff.mjs --generated`、`tests/continuity/legacy.mjs`、`tests/native/legacy.mjs`、`tests/validation/conventions-freshness.mjs` | B5、B9、B12、B13 |
| session-usage | `session-usage.test.mjs` | `tests/wave4/usage.mjs`、`tests/validation/usage.mjs` | B3、B8 |
| skill-router | `skill-router/` | `tests/parity/router.mjs`、`tests/business/paired/router-safety.mjs`・`router-toggle.mjs`、`tests/wave4/router.mjs` | B1、B12、B14 |

- 実際のモデルの応答を採点する試験（`tests/business/` の大半）と、実機の CLI で導入する試験（A8〜A19）は移していない。フェーズ 3 の段 (c) で決める。
- CI の convert-doc の依存の一覧（1.5 節の 3）は、`sources/convert-doc/core/scripts/setup/requirements.txt` に替わる。

## 4. 未確認の点

| # | 未確認の点 | 何を見れば分かるか |
|---|---|---|
| 1 | A20 で、残る例文の順位が変わるか。多くのスキルに現れる語は、索引の件数で除外が決まる（`plugins/skill-router/references/scripts/routing/index_store.py:82-87`）ので、スキルが減ると候補の選び方が変わり得る。今の木で合格するかも確かめていない | 仮想環境の Python で A20 を、今の木と切替後の木に対して実行し、最後の JSON の `first` と `examples` が同じ数かを見る |
| 2 | CLI を使う検査（A8〜A10、A12〜A19、B9 の `--hosts`）の、CLI を起こした後の期待値。新しい配布物を導入すると、スキルの表示件数（`loader.mjs:74` の 11、:77 の 4、:84 の 10、`wave0/hosts.mjs:143` の 13）が変わるか | 生成した配布物を隔離した環境に導入し、`claude plugin details` と Codex の `skills/list` の結果を見る |
| 3 | B のうち、模擬で落ちる行まで見たのは B5、B11 と、B8 の maintenance の分だけ。ほかはシェルや Python を起こすか、書き込みがあるので、読み取りで判断した | 切替後の木を別に作り、B の試験をそのまま実行する |
| 4 | Linux での落ち方。模擬は Windows だけで行った | 切替後の木を CI の Ubuntu に掛けるか、同じ模擬を Linux で行う |
| 5 | 切替のときの、ルート README の表の形。備考のリンク先だけを替えるなら、A3 の :38 が落ちる。列を増やすなら、A1 と T1 が使う `files.mjs:57-64` が `Invalid README table` で落ち、A3 の :37 も落ちる | 切替後の README の表の列が決まれば確定する（設計書 10.2 節の「ルート README の共通表」） |
| 6 | anaguma の `homepage` の値。自己試験は `/plugins/<名前>` で終わることを求める（`plugins/anaguma/references/scripts/checks/naming.py:97`）。新しい場所に替えると、この自己試験が落ちる | 新しい配布物の `homepage` をどの値にするかの決定 |
