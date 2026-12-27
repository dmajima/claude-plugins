# deep-test/scripts の案内

## 目的

テスト計画、隔離実行、記録の集計を支援する。

## ファイル一覧

| 参照先 | 内容 |
|---|---|
| [common/result_schema.py](common/result_schema.py) | 試験結果の記録形式を検証 |
| [common/levels.py](common/levels.py) | 試験レベルの定義 |
| [common/private_files.py](common/private_files.py) | 証跡に置かない物（パスワードやログイン状態が入り得る物）と、操作の記録にある入力した値の見分け。実績の記録・報告書・手順書が使う |
| [common/named_values.py](common/named_values.py) | 報告書と手順書に写す文の伏せ字。名前（パスワード・token・Cookie など）の後ろにある値を伏せる |
| [report/local_report.py](report/local_report.py) | 試験記録の集計と報告 |
| [run/run-playwright.mjs](run/run-playwright.mjs) | Playwright Test の実走の入口。置き場の確認（`check`）・実走（`run`）・後始末（`discard`） |
| [run/playwright-result.mjs](run/playwright-result.mjs) | 実走の結果から、証跡に残す項目だけを選ぶ処理 |
| [run/secret-values.mjs](run/secret-values.mjs) | 実走の結果に写す文の伏せ字。知っている値と、書かれ方で分かる値を伏せる |
| [run/named-values.mjs](run/named-values.mjs) | 上の伏せ字のうち、名前（password・token・Cookie など）の後ろにある値の分。値の範囲と、残してよい不合格の理由を決める |
| [run/playwright-notes.mjs](run/playwright-notes.mjs) | Playwright Test の中で動くレポーター。伏せる値と途中のテストを、入口に渡す |
| [run/private-files.mjs](run/private-files.mjs) | 証跡に置かない物の見分け（`private_files.py` と同じ規則）。アーカイブが使う |
| [run/local-path.mjs](run/local-path.mjs) | リンクや別名を通らない絶対パスの確認 |
| [run/archive_evidence.sh](run/archive_evidence.sh) | 証跡アーカイブの起動 |
| [run/archive-evidence.mjs](run/archive-evidence.mjs) | 形式別の圧縮と展開内容の照合 |
| [run/archive_unicode.py](run/archive_unicode.py) | 作業用 Python を指定した場合の UTF-8 圧縮・再展開 |
| [run/run_via_job.sh](run/run_via_job.sh) | 時間切れを付けた Python の実行 |
| [setup/requirements.txt](setup/requirements.txt) | 作業用の仮想環境の依存パッケージ（版とハッシュを固定） |
| [_shared/venv/](_shared/venv/) | 作業用の仮想環境の準備（`setup_venv.sh`）と整理（`teardown_venv.sh`） |
| [_shared/work/](_shared/work/) | 作業 ID の採番・再開と、進捗の更新。使い方は [手順](_shared/work/guide.md) |

スキルだけが使うスクリプトは、実績の操作が `skills/orchestrator-test/scripts/`、報告書の生成が `skills/test-report/scripts/`、計測の関数が `skills/test-run-performance/scripts/` にある。

## 利用ルール

案件と作業 ID を照合し、実行範囲と証跡を保持する。実行不能な試験を成功としない。[プラグインの共通原則](../references/CLAUDE.md) を確認する。
Python は、作業用の仮想環境の実行ファイルを絶対パスで指定し、`-B` を付けて起動する。配布物の中に `__pycache__` を作らない。

## 作業用仮想環境

環境の準備と整理には Node.js 24 以上、Git、Bash、Python 3.11 以上を使う。`-WorkDir` は指定された作業 ID の `workspace`。依存の一覧は、スクリプトが配布物の中の [setup/requirements.txt](setup/requirements.txt) を見つける。

- [準備](_shared/venv/setup_venv.sh) は `-WorkDir <workspace> -MinPythonVersion 3.11` を使う。既存の環境は維持し、依存の再導入を明示した場合だけ `--install-existing` を指定する。
- [整理](_shared/venv/teardown_venv.sh) は `-WorkDir <workspace>` で対象を確認する。削除には所有印と `--apply` の両方が必要。
- 作業フォルダが Git の除外の設定に入っていなければ、`ignored: false` と知らせるだけで続ける。追跡済みのファイルか、経路のリンクがあれば止まる。
