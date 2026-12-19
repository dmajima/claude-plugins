# convert-doc references/scripts/

## 目的

実行可能スクリプトの集約ディレクトリ（extension-toolkit ADR-025 準拠）。業務単位ごとにサブフォルダを切る。

## ファイル一覧

| パス | 役割 |
|------|------|
| [shared/doc_paths.py](shared/doc_paths.py) | 文書の入出力パスを検証 |
| [setup/check-workspace.mjs](setup/check-workspace.mjs) | 作業先・既存環境・所有印の検証 |
| `setup/setup_venv.sh` / `setup/teardown_venv.sh` | プラグイン共通 venv の構築 / 削除（`<work_dir>/.venv`） |
| [setup/requirements-html.txt](setup/requirements-html.txt) | Markdown から HTML だけを生成する場合の依存定義 |
| `setup/requirements.txt` | 全スキル分の依存をマージ（バージョン固定） |
| `convert-html/convert.py` | Markdown → 自己完結 HTML 変換（`--css-template` / `--html-template` / `--js-features`） |
| `convert-pdf/convert_pdf.py` | Markdown → PDF（convert.py を subprocess 実行 + Playwright/Chromium） |
| `convert-pptx/convert_pptx.py` | Markdown → PPTX（`Theme` dataclass / `--theme` / `--dump-default-theme`） |
| `convert-pptx/run_via_job.sh` | convert_pptx.py の timeout 付き起動ラッパー（python-pptx ハング対策） |
| `convert-from-pptx/convert_from_pptx.py` | PPTX → Markdown / 構造化 JSON 抽出 |
| `convert-from-pptx/verify_md.py` | 変換カバレッジ検証 |
| `convert-from-pptx/run_via_job.sh` / `convert-from-pptx/run_verify_via_job.sh` | 同上の起動ラッパー |
| `add-design-html/validate_css.py` | デザイン CSS のセレクタ契約・JS 契約検証 |
| `add-design-html/validate_html.py` | HTML テンプレートペアのプレースホルダ・骨格 DOM 検証 |
| `add-design-pptx/validate_theme.py` | テーマ JSON 検証（convert_pptx.load_theme へ委譲。composition 含む） |
| `add-design-pptx/check_default_composition.py` | theme-schema.md の既定構図リファレンスと `build_default_composition()` の同期照合（テーマ作成フローでは使わない。convert_pptx.py の構図関連コード変更時に実行する開発者向けチェック） |

## 利用ルール

1. **起動は各スキルの `references/procedures.md` に従う**（venv python の明示指定）
2. **python-pptx を使うスクリプト**（convert_pptx.py / convert_from_pptx.py）は Windows の PowerShell からの直接起動でハングする既知事象があるため、Bash またはタイムアウト付きの `Start-Job` で起動する
3. **エンコーディング**: 全スクリプトが stdout/stderr の UTF-8 再構成とファイル I/O の encoding 明示を実装済み。改修時も維持する
4. **静的解析**: `../ruff.toml`（references/ 直下）が全スクリプトに適用される
5. **パス解決**: `__file__` 相対で解決する。`convert_pdf.py` は `CONVERT_HTML_SCRIPT` による明示指定にも対応する。スクリプト位置を移動する場合は解決ロジックを併せて更新する

## 作業用仮想環境

[実行範囲の検査](setup/check-workspace.mjs) に Node.js と Git、シェルの実行に Bash を使う。`-WorkDir` は指定された作業 ID の `workspace`、`-RequirementsPath` は [依存定義](setup/requirements.txt) のパスとする。

- [準備](setup/setup_venv.sh) は `-WorkDir <workspace> -RequirementsPath <file>` を使う。既存の環境は維持し、依存の再導入を明示した場合だけ `--install-existing` を指定する。
- [整理](setup/teardown_venv.sh) は `-WorkDir <workspace>` で対象を確認する。削除には所有印と `--apply` の両方が必要。
