# connector references/scripts/setup/

connector プラグイン共通の venv ライフサイクル管理スクリプト（作業単位で分離）。

## 目的と範囲

Python を使用するスキル（ailead / projectboard）の作業用 venv を共通スクリプトで構築・整理する。依存定義はプラグインで共有し、作業やプラグインの異なる環境は分ける。

## ファイル一覧

| ファイル | 用途 |
|---------|------|
| [setup_venv.sh](setup_venv.sh) | `-WorkDir <workspace> -RequirementsPath <file>` で構築。既存環境への再導入は `--install-existing` で明示 |
| [teardown_venv.sh](teardown_venv.sh) | `-WorkDir <workspace>` で対象を確認。削除には所有印と `--apply` が必要 |
| [check-workspace.mjs](check-workspace.mjs) | 作業先、既存環境、所有印の検査 |
| [requirements.txt](requirements.txt) | 全スキルの依存の統合リスト（ailead: requests / projectboard: 依存なし） |

## 利用ルール

- 各スキルは本スクリプトを呼び出すだけ（独自に venv を作成・破棄しない）
- 単独実行では `.agent/.local/work/<ID>/workspace/` を `-WorkDir` に指定し、直下の `.venv` を使う。
- [ailead の委譲](../../subagent-protocol.md)では、親と同じ作業 ID の `workspace/connector/workspace/` を `-WorkDir` に指定する。環境は `workspace/connector/workspace/.venv`、4ファイルの保存先は元の `workspace/` 直下とする。再開・整理でも同じ環境を指定し、親の venv は使用・変更しない。
- 依存を追加する場合は requirements.txt に追記し、由来スキルをコメントで明記する
