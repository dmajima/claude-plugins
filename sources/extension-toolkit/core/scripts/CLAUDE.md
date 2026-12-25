# scripts/

## 目的

プラグイン横断の **実行可能スクリプト** を管理する（ADR-025）。

## ファイル一覧

| パス | 内容 |
|------------|------|
| [native/hook-events.json](native/hook-events.json) | 両検査が参照するホスト別既知イベント |
| [native/check.mjs](native/check.mjs) | 両ホストの配布物とカタログの検査。手順は [native.md](../references/native.md) |
| [native/scaffold.mjs](native/scaffold.mjs) | スキル・プラグインの雛形の生成とカタログへの登録 |
| [native/files.mjs](native/files.mjs) | ファイルとディレクトリの検証・作成 |
| [native/layout.mjs](native/layout.mjs) | 配布物の構成と配置規則 |
| [setup/check-workspace.mjs](setup/check-workspace.mjs) | 作業先・既存環境・所有印の検証 |
| [setup/requirements.txt](setup/requirements.txt) | 仮想環境に入れる依存パッケージ |
| [setup/setup_venv.sh](setup/setup_venv.sh) / [setup/teardown_venv.sh](setup/teardown_venv.sh) | 作業用仮想環境の準備と整理 |
| [hooks/check_version_bump.sh](hooks/check_version_bump.sh) | ターン終了時の版の照合 |
| [hooks/check_version_bump_on_commit.sh](hooks/check_version_bump_on_commit.sh) | コミット操作の検出と版の照合 |
| [hooks/enforce_toolkit_routing.sh](hooks/enforce_toolkit_routing.sh) | Claude Code の編集対象から担当スキルを案内 |
| [hooks/codex_advice.sh](hooks/codex_advice.sh) | Codex のイベントを共通の照合処理に渡す |
| [evals/run_evals.py](evals/run_evals.py) | 評価ケースの実行 |

## 利用ルール

- 実行スクリプトは `scripts/` 配下にのみ配置する。プラグイン直下・スキル直下の `scripts/` は禁止（ADR-025）
- シェルスクリプトは Bash（`.sh`）標準。PowerShell はフォールバック適用時のみ
- venv 関連はプラグイン単位で統合する。スキルごとの個別 `requirements.txt` は禁止（ADR-024）
- フックスクリプトはフェイルオープン設計（exit 0）を必須とする
- Python スクリプトは `sys.stdout.reconfigure(encoding='utf-8')` を先頭に含める

## 関連フォルダ

- `setup/` の `requirements.txt` は全スキルの依存をマージしたもの
- `hooks/` のスクリプトは [Claude Code](../../adapters/claude-code.json) または [Codex](../../adapters/codex.json) の専用設定から参照される。Bash と jq がない場合は対象スキルと版の変更を手動確認する

## 作業用仮想環境

[実行範囲の検査](setup/check-workspace.mjs) に Node.js と Git、シェルの実行に Bash を使う。`-WorkDir` は指定された作業 ID の `workspace`、`-RequirementsPath` は [依存定義](setup/requirements.txt) のパスとする。

- [準備](setup/setup_venv.sh) は `-WorkDir <workspace> -RequirementsPath <file>` を使う。既存の環境は維持し、依存の再導入を明示した場合だけ `--install-existing` を指定する。
- [整理](setup/teardown_venv.sh) は `-WorkDir <workspace>` で対象を確認する。削除には所有印と `--apply` の両方が必要。
