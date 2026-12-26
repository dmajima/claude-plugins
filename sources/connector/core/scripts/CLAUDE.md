# connector scripts/

connector プラグイン共通の実行可能スクリプト（ADR-024 / ADR-025）。スキル固有スクリプトは各 `skills/{skill}/scripts/` 配下にある。

## 目的と範囲

全スキルから参照されるプラグイン共通処理（venv 構築・認証情報の照合/保存・PowerShell ツール経由の Python 起動）を集約する。ドキュメント（`*.md`）への実装コードのインライン記載を避け、呼び出し例のみをドキュメントに残す。

## 利用ルール

1. 依存定義はプラグインで共有し、作業ごとに仮想環境を分ける。`setup/` のスクリプトと依存定義（`setup_venv.sh` / `teardown_venv.sh` / `requirements.txt`）でライフサイクルを管理する。スキル個別の venv・requirements.txt を作らない
2. 本人が指定した既存ストアのみを照合する。通常は有無だけを返し、値を会話・ログ・進捗に渡さない。非公開のパイプは本人の端末での明示操作に限る。
3. **仕様は SSOT 側に置く**: ストア一覧・保存先決定ルールは `../credentials-precheck.md`（セクション 2.1 / 4.5）が正典。スクリプトはその実装

## ファイル一覧

| スクリプト | 用途 | 仕様（SSOT） |
|-----------|------|-------------|
| [local-preflight.mjs](local-preflight.mjs) | 外部接続前の入力検査 | [実行前の確認](../references/local-preflight.md) |
| [credentials/store.mjs](credentials/store.mjs) | 指定済みストアの照合と承認済みの保存 | [取扱規則](credentials/CLAUDE.md) |
| [http/request-files.sh](http/request-files.sh) | 専用シェルでの非公開一時ファイル管理 | [安全な API 操作](../references/safe-api-access.md) |
| [setup/check-workspace.mjs](setup/check-workspace.mjs) | 作業先・既存環境・所有印の検証 | [作業用仮想環境](#作業用仮想環境) |
| [setup/setup_venv.sh](setup/setup_venv.sh) / [setup/teardown_venv.sh](setup/teardown_venv.sh) | セッション作業領域への venv 構築・削除 | 各スキルの `references/setup.md` |
| [setup/requirements.txt](setup/requirements.txt) | 全スキルの依存の統合リスト | [setup/CLAUDE.md](setup/CLAUDE.md) ・ ADR-024 |
| [credentials/cred_lookup.sh](credentials/cred_lookup.sh) | 本人が指定した既存ストアだけの照合（`--list-stores` / `--domain` / `--entry`） | `../credentials-precheck.md` セクション 2.1 |
| [credentials/cred_save.sh](credentials/cred_save.sh) | 承認済みの保存処理（指定済みストアと非公開の標準入力） | `../credentials-precheck.md` セクション 4.5 |
| [run_via_job.sh](run_via_job.sh) | PowerShell ツール経由で Python を起動する際の Start-Job ラッパー | グローバルルール `python-subprocess-hang-windows.md` |

## 作業用仮想環境

[実行範囲の検査](setup/check-workspace.mjs) に Node.js と Git、シェルの実行に Bash を使う。`-RequirementsPath` は [依存定義](setup/requirements.txt) のパスとする。

`-WorkDir` は単独実行では指定した作業 ID の `workspace/` とする。[ailead の取得を他プラグインから受ける場合](../references/subagent-protocol.md)は、同じ親タスクの `workspace/connector/workspace/` を指定する。取得用の仮想環境は `workspace/connector/workspace/.venv` に分け、4ファイルの保存先は親タスクの `workspace/` 直下を維持する。

- [準備](setup/setup_venv.sh) は `-WorkDir <workspace> -RequirementsPath <file>` を使う。既存の環境は維持し、依存の再導入を明示した場合だけ `--install-existing` を指定する。
- [整理](setup/teardown_venv.sh) は `-WorkDir <workspace>` で対象を確認する。削除には所有印と `--apply` の両方が必要。
