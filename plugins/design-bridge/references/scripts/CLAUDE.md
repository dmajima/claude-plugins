# design-bridge references/scripts/

## 目的

実行可能スクリプトの集約ディレクトリ（extension-toolkit ADR-025 準拠）。業務単位ごとにサブフォルダを切る。

## ファイル一覧

| パス | 役割 |
|------|------|
| [local-design.mjs](local-design.mjs) | ローカル版の確認・保存・検証 |
| [git-boundary.mjs](git-boundary.mjs) | リポジトリ情報（`.git`・Git ディレクトリ）の検査と、案件の Git の設定を読ませない git への確認（local-design と撮影環境の確認が使う） |
| [setup/check-workspace.mjs](setup/check-workspace.mjs) | 撮影環境の構築・確認・撤去の本体（所有の記録、取得の制限、照合） |
| `setup/setup_venv.sh` / `setup/teardown_venv.sh` | 撮影環境の構築 / 撤去の入口 |
| `setup/requirements.txt` | 撮影環境の依存（版と SHA-256 を固定） |
| `setup/browsers.json` | headless shell の版と照合値（環境ごと） |

## 利用ルール

- スキル固有のスクリプトはここに置かない。撮影の実行（`run_via_job.sh`・`launch.mjs`・`capture.py`）は mock-capture の `references/scripts/capture/` にある。
- 撮影環境の構築と撤去の規定は [撮影環境の構築と撤去](../capture-environment.md)、git を実行する前の検査と子プロセスの起動の規定は [git を実行する前の検査](../git-check.md) にある。
