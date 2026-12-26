# credentials-manager/scripts の案内

## 目的

非機密の操作計画と認証情報の通知を扱う。

## ファイル一覧

| 参照先 | 内容 |
|---|---|
| [local_vault.py](local_vault.py) | ホスト別の操作計画と利用者本人の操作 |
| [requirements-vault.txt](requirements-vault.txt) | 本人操作に必要な依存パッケージ |
| [hooks/codex_start.sh](hooks/codex_start.sh) | Codex のセッション開始時の案内 |
| [hooks/detect_credentials_in_prompt.sh](hooks/detect_credentials_in_prompt.sh) | 入力に含まれる秘密値への注意喚起 |
| [hooks/install_rule_template.sh](hooks/install_rule_template.sh) | Claude Code のルールの初回配置 |
| [hooks/preempt_credentials_check.sh](hooks/preempt_credentials_check.sh) | ツール使用前の認証確認 |
| [setup/check-workspace.mjs](setup/check-workspace.mjs) | 作業先・既存環境・所有印の検証 |
| [setup/requirements.txt](setup/requirements.txt) | 仮想環境の依存パッケージ |
| [setup/setup_venv.sh](setup/setup_venv.sh) | 作業単位の仮想環境の準備 |
| [setup/teardown_venv.sh](setup/teardown_venv.sh) | 所有と承認を確認した仮想環境の整理 |
| [hooks/lib/credential_files.sh](hooks/lib/credential_files.sh) | 保護対象ファイルの判定 |
| [hooks/lib/credential_patterns.sh](hooks/lib/credential_patterns.sh) | 秘密値を検出する共通パターン |
| [hooks/tests/test_hooks.sh](hooks/tests/test_hooks.sh) | 通知と初期化の回帰試験 |

## 利用ルール

本人操作の値をツール、進捗、出力に渡さない。テストには合成入力だけを用いる。 [プラグインの共通原則](../references/CLAUDE.md) を確認する。

## 作業用仮想環境

[実行範囲の検査](setup/check-workspace.mjs) に Node.js と Git、シェルの実行に Bash を使う。`-WorkDir` は指定された作業 ID の `workspace`、`-RequirementsPath` は [依存定義](setup/requirements.txt) のパスとする。

- [準備](setup/setup_venv.sh) は `-WorkDir <workspace> -RequirementsPath <file>` を使う。既存の環境は維持し、依存の再導入を明示した場合だけ `--install-existing` を指定する。
- [整理](setup/teardown_venv.sh) は `-WorkDir <workspace>` で対象を確認する。削除には所有印と `--apply` の両方が必要。
