# scripts/

複数の Skill とフックが使うスクリプトの索引。置き方と書き方の決まりは [scripts-policy.md](../references/policies/scripts-policy.md)。

## 入口

| スクリプト | すること | 使い方 |
|---|---|---|
| [native/scaffold.mjs](native/scaffold.mjs) | 正本に対する操作、生成、検証、移行、掲載、台帳 | [native.md](../references/native.md)。`--help` で操作の一覧 |
| [native/check.mjs](native/check.mjs) | リポジトリ全体の検査。新旧の構成の混在に対応 | [native.md](../references/native.md) の 8 節 |
| [native/layout.mjs](native/layout.mjs) | 1 つのディレクトリの配置だけの検査 | 正本・アダプター・配布物・旧構成のどれかを引数に渡す |
| [hooks/cli.mjs](hooks/cli.mjs) | フックと同じ検査を、手動か CI で動かす | 標準入力か `--input` に JSON |
| [_shared/work/work.mjs](_shared/work/work.mjs) | 作業 ID の採番、続きの候補の一覧、進捗の再開と更新、設定の保存 | [authoring.md](../references/authoring.md) の 2 節、[説明](_shared/work/README.md) |
| [setup/setup_venv.sh](setup/setup_venv.sh)・[setup/teardown_venv.sh](setup/teardown_venv.sh) | 作業用の Python 環境の準備と撤去 | `-WorkDir <作業フォルダ>/workspace` |
| [evals/run_evals.py](evals/run_evals.py) | 評価例のうち、自動で動かせるものを動かす | [eval-guide.md](../references/guides/eval-guide.md) の 10 節 |

## 部品

| 場所 | 内容 |
|---|---|
| `native/` のほかの `.mjs` | 読み込み（`model`）、組み立て（`emit`）、検査（`inspect`・`validate`・`legacy`）、台帳（`ledger`）、公開範囲（`exposure`）、適用と復元（`apply`）、カタログ（`catalog`・`publish`）、取り込み（`convert`・`importer`）、操作（`operations`） |
| [native/reasons.mjs](native/reasons.mjs) | 理由コードの一覧と、終了コードの決まり |
| [native/hook-events.json](native/hook-events.json) | ホストごとのイベントと、フックの種類 |
| `native/schemas/` | 固定した公式の Schema（[出典](native/schemas/agent-plugins-1.0.0/SOURCE.json)）と、設定ファイル・フックの入力と結果の Schema |
| `hooks/` のほかの `.mjs` | 3 つの通知の共通処理。対象の確定、パスの分類、版の照合、文面。`start-check` は、これを読み込めることだけを確かめる |
| [setup/check-workspace.mjs](setup/check-workspace.mjs) | 作業フォルダと、環境の持ち主の確認 |
| [setup/requirements.txt](setup/requirements.txt) | Python の依存（版と要約値を固定） |
| `_shared/launch/` | フックの入口を起こすランチャー。`sources/_shared/` から複製される |

`_shared/` は生成した配布物の中だけにある。正本の木で動かすときは、`sources/_shared/` のものを使う。
生成器（`native/`）は、正本の木から直接動かすので、`_shared/` に依存させない。
