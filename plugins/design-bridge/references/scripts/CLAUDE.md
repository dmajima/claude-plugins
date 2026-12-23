# design-bridge references/scripts/

## 目的

実行可能スクリプトの集約ディレクトリ（extension-toolkit ADR-025 準拠）。業務単位ごとにサブフォルダを切る。

## ファイル一覧

| パス | 役割 |
|------|------|
| [local-design.mjs](local-design.mjs) | ローカル版の確認・保存・検証 |
| [setup/check-workspace.mjs](setup/check-workspace.mjs) | 作業先・既存環境・所有印の検証 |
| `setup/setup_venv.sh` / `setup/teardown_venv.sh` | 撮影環境の構築 / 撤去 |
| `setup/requirements.txt` | 撮影環境の依存（バージョン固定） |

スキル固有のスクリプトはここに置かない。

## 撮影環境の構築と撤去

[実行範囲の検査](setup/check-workspace.mjs) に Node.js と Git、シェルの実行に Bash を使う。`-WorkDir` は指定された作業 ID の `workspace`、`-RequirementsPath` は [依存定義](setup/requirements.txt) のパスとする。

- 構築は依存の取得を伴う。承認を得てから実行する。
- [準備](setup/setup_venv.sh) は `-WorkDir <workspace> -RequirementsPath <file>` を使う。既存の環境は維持し、依存の再導入を明示した場合だけ `--install-existing` を指定する。
- [整理](setup/teardown_venv.sh) は `-WorkDir <workspace>` で対象を確認する。削除には所有印と `--apply` の両方が必要。
- [実行範囲の検査](setup/check-workspace.mjs) と [local-design.mjs](local-design.mjs) は、git・python・pip などの子プロセスを `setup/` や `scripts/` のフォルダから起動し、対象のリポジトリは git の `-C` で渡す。Windows で案件内に置かれた実行ファイルが代わりに起動されるのを防ぐため。案件の `.python-version` などによる Python の版の選択は効かないので、版は `-MinPythonVersion` で確かめる。依存定義の中の相対パスも、起動元のフォルダが基準になる。
