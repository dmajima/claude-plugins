# scripts/

## 目的

診断の判定・記録・送信を行う実行スクリプトを、業務ごとのフォルダに置く。入口は `entry/bb.sh` の 1 本で、Python は標準ライブラリだけを使う。

bb は本プラグインの内部の識別子の接頭辞である（`bb.sh`・`bb-start.sh`・スキーマの名前〔`bb.packet/1` など〕・`BB_` の環境変数・`bb_` の識別子・`.bb-probe`）。プラグインの名前は `core/names.py` の `PLUGIN_NAME` の 1 か所に置き、表示の接頭辞・状態の置き場所・通信の製品名はそこから組み立てる（シェルは各ファイルの先頭の 1 つの変数。一致は `checks/naming.py` が確かめる）。

## ファイル一覧（業務フォルダ）

| フォルダ | 内容 |
|---|---|
| `entry/` | `bb.sh`（唯一の入口。B01 は入口のスキル〔orchestrator-audit・maintain-references〕の起動の部品〔各スキルの `references/scripts/start/bb-start.sh`〕が渡す）・`cli.py`・`dispatch.py`（サブコマンドの表） |
| `core/` | 共通の部品（プラグインの名前と名前から組み立てる綴り〔names〕・注入口・safe_io・パス・登録簿・窓・環境変数の扱い・JSON・スキーマ・理由コード・封筒・固定文・知識資産・宛先の判定・保持・retest の対象の指定の案内の文・AskUserQuestion の問の正規形と回答の記録の結び付け〔askbind〕・ネットワークや装置の場所を指す綴りの判定〔netspell〕・git の探索と .git の形の判定〔gitshape〕・作業ツリーの中の入れ子の .git の探りの確かめ〔gitprobe〕・表示と判定で共有する隠し文字の表〔hiddenchars〕・面の表と許可名の /2 の読み方と面の判定〔surface〕） |
| `scope/` | 引数の検証・範囲・承諾・計画と計画ダイジェスト・質問と回答と承認の記録 |
| `probe/` | 動的確認の唯一の送信路（GET・HEAD）・witness の照合・遮断器 |
| `runlog/` | 実行記録（連番と前の行の SHA-256 の連鎖）と照合の集計 |
| `intel/` | lockfile の解析・照会の結果の解釈・OSV・KEV・EPSS への照会 |
| `ledger/` | 指摘台帳の唯一の書き手・指紋・状態の写像・重大度・受容・網羅の閉包・NSM・回帰の判定 |
| `inventory/` | 在庫・seed 走査・囲むシンボル・packet の発行と予算・取り込みの待ちの判定（実行記録を読むだけ） |
| `tree/` | 対象の事前・事後の比較・git の読み取り専用の呼び出し |
| `preflight/` | 開始前の検査・設定の基準・対話か非対話かの判定・版の読み取り |
| `report/` | 報告書 2 ファイルの生成・マスク |
| `refresh/` | 鮮度の走査・点検の取得 |
| `hooks/` | フックの判定（guard.sh・guard.py）と試験 |
| `checks/` | 決定論の検査（lint） |
| `setup/` | venv の構築と破棄（`requirements.txt` は空） |
| `run/` | 開発者が手で試験などを回すときに任意で使う、時間の上限つきの起動のラッパー（`run_via_job.sh`。bash の timeout で包む。Python を PowerShell から起動しないので Start-Job は使わない。診断の手順からは使わない） |
| `tests/` | 試験（unittest）・表・fixture・スタブ |

## 利用ルール

1. モデルはスクリプトを直接起動しない。シェルの道具（Bash）では、bb.sh の封筒の `next` にある命令の文字列をそのまま実行する（最初の `session start` だけは SKILL.md の命令で、起動の部品 `bb-start.sh` を通して呼ぶ）。0.1.0 で使える面は CLI と Desktop の Code の面（Local のセッション）だけで、Cowork とチャットは対象の外（入口のシェルの道具の確かめ〔FT-SF1〕か、B01・B03 の SURFACE_UNSUPPORTED で止まる。`../safety/window.md` の 11 章）
2. bb.sh への引数に、利用者の文字列（パス・自由記入）を入れない。Write で inbox に書き、`--inbox <名前>` で渡す
3. Python は、bb.sh が記録した venv の python に `-I -B` を付けて起動する（`-B` はこのフォルダに __pycache__ を書かないため）。モデルが python を直接呼ばない。pip で何も入れない
4. ネットワークを使うのは `probe/probe_net.py`・`intel/intel_net.py`・`refresh/refresh_net.py` の 3 つだけ
5. git は `tree/git_ro.py` の固定の呼び出し表の読み取りだけを使う
6. 実行時にこのフォルダのファイルを書き換えない。修正はメンテナのレビューつきのコミットで行い、試験（`tests/`）と決定論の検査（`checks/`）を同じコミットで通す
7. 終了コードの扱い: 0 は完了（未実施・送信 0・遮断での停止も正当な終了）、1 は内部エラー、2 は使い方の誤り、10 は実行単位の停止（3 要素をそのまま出す）、12 は検査不能と対象の変化、13 は環境の不備。0 以外では手順を止めて封筒を示す。例外は B02（canary の発火）だけ: フックに道具の呼び出しを止められたとき（正常な自己試験）も、終了コード 13（フックが止めなかった）が返ったときも、止めずに封筒の next（B03）へ進む。B03 がフックの稼働の結果を記録し、止めなかったときは動的確認を HOOK_NOT_CONFIRMED で止める

## 関連フォルダ

| フォルダ | 関係 |
|---|---|
| `../safety/` | 範囲・窓・量の上限の規則と、スクリプトが読む JSON |
| `../evidence/`・`../severity/`・`../fixed-text/`・`../knowledge/` | スクリプトが読む機械可読の資産 |
| `../provenance/` | 出典台帳と、引き継ぎの検査に使うハッシュ一覧 |
