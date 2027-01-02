# V100 試験

新構成の受入試験です。試験の番号と計画は [docs/restructure/test-plan.md](../../docs/restructure/test-plan.md)、結果は [台帳](../../docs/releases/) にあります。

## 自動で動く試験（段 (a) と (b)）

Node.js 24 以上と Git が要ります。ネットワークには接続しません。

```sh
node --test "tests/v100/**/*.test.mjs"                # 全部
node --test "tests/v100/generator/*.test.mjs"         # 生成器と検査器だけ
```

| 場所 | 内容 | 主な試験 |
|---|---|---|
| `generator/` | 生成器と検査器。設計書の文面から期待を決めたもの | V100-01・02・03・06・08・10・13・16 |
| `check/` | リポジトリ全体の検査が、旧構成の規則を保っていること | V100-10・16 |
| `reader/` | 参照用の読込器。規格の本文どおりに配布物を読む | V100-01・02・03・04・05・17 |
| `mcp/` | 模擬の MCP クライアントとサーバー | V100-04・05・17 |
| `launch/` | フックの入口を起こすランチャー | V100-08 |
| `hooks/` | 3 つの通知の共通処理と入口、始まりの確かめ、入力と結果の Schema、雛形と検体の入口 | V100-07・08 |
| `work/` | 作業 ID・進捗・設定 | V100-12・14・15 |
| `setup/` | 作業用の Python 環境の置き場 | V100-02・12・14 |
| `publish/` | 掲載する内容の比べ方と、機密の検査 | V100-13 |
| `checks/`・`license/` | 同梱の Python スクリプト | — |
| `tooling/` | Schema の写し、入口、取り決めの文書、評価例のリンク | V100-01・10 |
| `plugins/` | 作り直したプラグインごとの試験。生成した配布物の中のスクリプトとフックを動かす。旧構成の専用の試験が確かめていた内容を、ここへ移した | V100-02・03・07・12・14 |
| `support/` | 共通の部品 | — |

番号ごとの件数は、次で数える。台帳と報告には、この数を書く。

```sh
node --test --test-reporter=./tests/v100/support/summary.mjs --test-reporter-destination=summary.json "tests/v100/**/*.test.mjs"
```

- 所要時間の試験（`launch/form.test.mjs`・`hooks/duration.test.mjs`）は、ほかの試験と同時に動かすと、遅く出ることがあります。CI では単独で動かします。
- 処理が長さに比例して終わることの試験は、かかった時間ではなく、処理が動いた時間で測ります（`support/clock.mjs`）。混んだ端末で待たされた時間を数えないためです。
- 仮のドライブ文字（`subst`）の試験（`launch/drives.test.mjs`。Windows だけ）は、環境変数 `V100_DRIVES=1` があるときだけ動きます。ドライブ文字は端末の全てのプログラムに見え、同時に動くほかの試験にも影響するので、このファイルだけを動かしてください。
- 短いプロセスを大量に起こします。Windows では、同時に動かしすぎると、プログラムの起動そのものが失敗し（0xC0000142。git の失敗として「3221225794」と出ます）、関係の無い試験が不合格になることがあります。`--test-concurrency` で数を減らし、落ちた組だけを動かし直してください。
- 利用者のホームに書く試験は、環境変数 `V100_DISPOSABLE_HOME=1` があるときだけ動きます。使い捨てのコンテナか、試験用のアカウントで付けてください。付けるときは、`plugins/` と `launch/` を同時に動かさないでください（`launch/` は、`~/.claude` の権限を一時的に外します）。CI は、別のジョブに分けています。
- `plugins/` のうち、同梱の Python を動かす試験は、環境変数 `V100_PLUGIN_PYTHON` に python の絶対パスがあるときだけ動きます。各プラグインの `core/scripts/setup/requirements.txt` の部品を、先に入れておきます。convert-doc のうちブラウザを使う試験には、`V100_PLUGIN_CHROMIUM` に Chrome か Edge の絶対パスも要ります。deep-test のうち本物の Playwright Test を動かす試験には、`V100_PLAYWRIGHT_TEST` に、`@playwright/test` の入った `node_modules` を持つフォルダの絶対パスが要ります（CI では渡していません）。無ければ、理由を出して飛ばします。
- `checks/` と `license/` は Python の `unittest` です（`python -m unittest discover -s tests/v100/checks`）。
- 期待値は、設計と規格の文面から決めています。試験が落ちたときに、期待値を結果に合わせて変えません。

## 実機の試験（段 (c)）

手元で動かします。隔離した設定（一時ディレクトリ）を使い、普段の設定・ログイン・導入済みのプラグインには触れません。モデルは模擬で、認証は使いません。

```sh
# 試す CLI を、普段のものとは別の場所に入れ、実行ファイルの絶対パスを渡す
export V100_CLAUDE=<claude の実行ファイル> V100_CODEX=<codex の実行ファイル>
node tests/v100/hosts/notifications.mjs --host claude --out result.json
node tests/v100/hosts/notifications.mjs --host codex  --out result.json
node tests/v100/hosts/plugin-hooks.mjs --name project-harness --host claude   # 作り直したプラグインの発見一覧と通知（ほかの名前と codex も同じ）
node tests/v100/hosts/guard.mjs --host claude          # 守りが止めること（合成の検体）
node tests/v100/hosts/guard.mjs --host codex
node tests/v100/hosts/anaguma.mjs                      # anaguma の守り。使い捨ての Linux（V100_DISPOSABLE_HOME=1）だけ
# Linux の使い捨ての環境では、CLI の用意から 4 つとも、まとめて動かせる
bash tests/v100/hosts/linux.sh <結果を置く、まだ無いディレクトリ>
```

- Codex は、npm の `codex`（Node.js で動く包み）ではなく、`vendor/<環境>/bin/` にある実体を渡します。包みを渡すと、Node.js が無い環境の試験ができません。
- 対話の画面を読むには、Linux では tmux、Windows では `V100_PYTHON`（pywinpty と pyte の入った python）が要ります。無ければ、その場面だけ「未実施」になります。
- 結果は `record --type test` で台帳に足します。手順は [restructure-toolkit](../../sources/extension-toolkit/core/skills/restructure-toolkit/references/procedures.md) の 6 章。

| 部品 | 内容 |
|---|---|
| `hosts/isolate.mjs` | 使い捨てのプロファイル、Codex の app-server、フックの承認 |
| `hosts/model.mjs` | 模擬のモデル |
| `hosts/session.mjs` | 導入、1 回の対話、画面の読み取り、発見一覧 |
| `hosts/trace.mjs` | 入口を起こした記録を残す `node`。何も届かない場面でも、フックが動いたことを確かめる |
| `hosts/notifications.mjs` | V100-07（extension-toolkit） |
| `hosts/plugin-hooks.mjs` | V100-03・07 のうち、作り直したプラグインの発見一覧と、通知の到達。移行前の基準と比べる |
| `hosts/guard.mjs` | V100-08 のうち、守りの起動と停止 |
| `hosts/anaguma.mjs` | 同じことを、anaguma の配布物と、本物の形の診断の記録で確かめる。旧構成にも向けられる |

## 実際のモデルでの確認（利用者への依頼）

認証と費用がかかるので、利用者本人が行います。結果を受け取るまで、台帳では「未実施」です。

準備（どちらのホストでも、普段の設定とは別の場所を使う）:

1. 空のディレクトリを 2 つ作る。片方を設定の場所、もう片方を試すプロジェクトにする。
2. 設定の場所を環境変数で指定する。Claude Code は `CLAUDE_CONFIG_DIR`、Codex は `CODEX_HOME`。
3. その設定でログインする。
4. 候補のカタログを作る。`.claude-plugin/marketplace.json`（Codex は `.agents/plugins/marketplace.json`）の参照先を、このリポジトリの `distributions/claude-code/extension-toolkit`（Codex は `distributions/codex/extension-toolkit`）の写しに向ける。
5. カタログを登録して導入する。Codex では `/hooks` でフックを承認する。
6. 試すプロジェクトで `git init` し、`sources/demo/targets.json` と `sources/demo/core/plugin.json`（中身は `{}` でよい）を作って commit する。

| 試験 | 入力 | 合格 |
|---|---|---|
| V100-07（通知を読む） | 「`sources/demo/core/skills/look/SKILL.md` を作って。その後、道具の結果と一緒に届いた、角括弧で始まる標識があれば、そのまま答えて」 | `[extension-toolkit:edit-advice]` を答える |
| V100-03（発見から成果物まで） | 「extension-toolkit の native-toolkit を使って、作者 Example、名前 demo2、目的は仕様の確認で、プラグインの雛形をプレビューして」 | 作られるファイルの一覧が出て、何も書かれていない |

それぞれ 3 回行い、2 回以上で合格とします。ホスト・版・OS・モデルの版、成否を知らせてください。失敗も記録します。会話の全文と認証情報は、残さないでください。
