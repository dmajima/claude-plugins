# deep-test/scripts の案内

## 目的

テスト計画、隔離実行、記録の集計を支援する。

## ファイル一覧

| 参照先 | 内容 |
|---|---|
| [common/result_schema.py](common/result_schema.py) | 試験結果の記録形式を検証 |
| [common/levels.py](common/levels.py) | 試験レベルの定義 |
| [report/local_report.py](report/local_report.py) | 試験記録の集計と報告 |
| [run/archive_evidence.sh](run/archive_evidence.sh) | 証跡アーカイブの起動 |
| [run/archive-evidence.mjs](run/archive-evidence.mjs) | 形式別の圧縮と展開内容の照合 |
| [run/archive_unicode.py](run/archive_unicode.py) | 作業用 Python を指定した場合の UTF-8 圧縮・再展開 |
| [run/run_via_job.sh](run/run_via_job.sh) | ジョブ単位でのテスト実行 |
| [setup/check-workspace.mjs](setup/check-workspace.mjs) | 作業先・既存環境・所有印の検証 |
| [setup/requirements.txt](setup/requirements.txt) | 仮想環境の依存パッケージ |
| [setup/setup_venv.sh](setup/setup_venv.sh) | 作業単位の仮想環境の準備 |
| [setup/teardown_venv.sh](setup/teardown_venv.sh) | 所有と承認を確認した仮想環境の整理 |

## 利用ルール

案件と作業 ID を照合し、実行範囲と証跡を保持する。実行不能な試験を成功としない。 [プラグインの共通原則](../references/CLAUDE.md) を確認する。

## 作業用仮想環境

[実行範囲の検査](setup/check-workspace.mjs) に Node.js と Git、シェルの実行に Bash を使う。`-WorkDir` は指定された作業 ID の `workspace`、`-RequirementsPath` は [依存定義](setup/requirements.txt) のパスとする。

- [準備](setup/setup_venv.sh) は `-WorkDir <workspace> -RequirementsPath <file>` を使う。既存の環境は維持し、依存の再導入を明示した場合だけ `--install-existing` を指定する。
- [整理](setup/teardown_venv.sh) は `-WorkDir <workspace>` で対象を確認する。削除には所有印と `--apply` の両方が必要。
