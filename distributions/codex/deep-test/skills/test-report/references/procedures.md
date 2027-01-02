# 生成スクリプト実行手順（test-report）

> 環境構築（venv・依存パッケージ）は先に [setup.md](setup.md) を参照して完了させること。

報告書のフォーマット（シート構成・章立て・列定義・スタイル・免責注記）の SSOT は
`${PACKAGE_DIR}/references/report-format.md`。本ファイルには複製しない。
本ファイルはスクリプトの**起動方法**のみを定める。

## 1. スクリプトと引数

| スクリプト | 出力 |
|-----------|------|
| `${SKILL_DIR}/scripts/report/generate_excel.py` | Excel 報告書（.xlsx 1 ファイル） |
| `${SKILL_DIR}/scripts/report/generate_markdown.py` | Markdown 報告書（.md 1 ファイル） |
| `${SKILL_DIR}/scripts/report/report_model.py` | 共通データモデルモジュール（両スクリプトが import。**直接実行しない**。移動時は 3 ファイルを同ディレクトリに保つ） |

引数体系は両スクリプト共通:

| 引数 | 必須 | 内容 |
|------|------|------|
| `--results` | 必須 | `{target-slug}/test-results.yaml` のパス |
| `--cases` | 必須 | `{target-slug}/test-cases.yaml` のパス |
| `--output` | 必須 | 出力ファイルパス（`test-report_{target-slug}_{yyyyMMdd}.xlsx|.md`。出力先はセッション作業領域直下） |

## 2. 実行例（Bash シェル経由・venv Python 明示指定）

`SESSION_DIR` は同じタスクの `.agent/.local/work/{yyyyMMdd_nn_summary}`、`TARGET_DIR` はその下の `workspace/deep-test/{target-slug}` とする。`VENV_PY` は [環境確認](setup.md) で同一作業の所有と依存を検証した `WORKSPACE/.venv` の Windows では `Scripts/python.exe`、Unix では `bin/python` のパスを指定する。

Excel の生成

```bash
"$VENV_PY" -B "${SKILL_DIR}/scripts/report/generate_excel.py" \
  --results "$TARGET_DIR/test-results.yaml" \
  --cases "$TARGET_DIR/test-cases.yaml" \
  --output "$SESSION_DIR/test-report_{target-slug}_{yyyyMMdd}.xlsx"
```

Markdown の生成

```bash
"$VENV_PY" -B "${SKILL_DIR}/scripts/report/generate_markdown.py" \
  --results "$TARGET_DIR/test-results.yaml" \
  --cases "$TARGET_DIR/test-cases.yaml" \
  --output "$SESSION_DIR/test-report_{target-slug}_{yyyyMMdd}.md"
```

- `{target-slug}` ディレクトリの基準は `${PACKAGE_DIR}/references/data-locations.md` の解決フローに従う
- 終了コード 0 で成功。標準出力に出力パス・シート / 章構成・総合判定・集計値・NG 件数が表示される。**返却サマリにはこの出力値をそのまま転記する**（LLM の手計算禁止）
- 終了コード 2 は、報告書を作らずに断ったとき（引数の誤り、run が無い、2 つの YAML の対象の違い、型やスキーマの誤り、出力先に使えない場所）。標準エラー出力の理由を直してからやり直す。ほかの 0 以外は、書き込みの失敗など
- ケースの題名・手順・期待値と実行環境も、実際の結果と同じ規則で伏せる。伏せたケースは `[MASKED]` として標準出力と、報告書の未確認事項に出る
- 既存の同名報告書は上書きしてよい。ケース定義や実績と同じファイル、リンク、通常ファイル以外は出力先に使わない

## 3. 起動方式の実測記録（Windows ハング既知事象の確認）

python-pptx 等は PowerShell からの直接起動でハングする既知事象があるが、openpyxl は純 Python のため対象外。実装時に Bash シェルから venv Python を直接起動（Start-Job ラッパーなし）して実測し、`generate_excel.py` / `generate_markdown.py` とも 1 秒未満で正常終了・ハングなしを確認済み。

- 結論: **Bash シェル経由の直接起動でよい**（Start-Job ラッパー不要）
- PowerShell から起動する場合は、コンソールの入出力の文字コードを UTF-8 にしてから起動する
- 長時間実行や PowerShell しか使えない環境では、タイムアウト付き実行の選択肢として `${PACKAGE_DIR}/scripts/run/run_via_job.sh <venv-python> <script.py> [args...]` を利用できる（タイムアウト秒は環境変数 `RUN_VIA_JOB_TIMEOUT`、既定 300 秒）

## 4. トラブルシュート

| 症状 | 確認・対処 |
|------|-----------|
| `[ERROR] ... が見つかりません` | `--results` / `--cases` のパスと target-slug の解決結果を確認 |
| `[ERROR] test-results.yaml に run がありません` | 実行実績が未記録。report フェーズより前の run フェーズが完了しているか確認 |
| `ModuleNotFoundError: yaml / openpyxl` | venv 未構築またはシステム Python を誤って使用。[setup.md](setup.md) の手順で venv を構築し、venv Python を明示指定 |
| 日本語が文字化けする | スクリプトは stdout/stderr の UTF-8 再構成実装済み。呼び出し側のエンコーディング設定（PowerShell ならコンソールの文字コード）を確認 |
| `[WARN] 禁止記号（U+00A7）を N 箇所で置換` | 入力 YAML に禁止記号が含まれている。報告書には代替表現で出力済みだが、実績記録側の記載も見直す |
| 30 秒以上出力が 0 byte のまま固まる | 本スクリプトでは未再現（3 章の実測）。再現した場合は `${PACKAGE_DIR}/scripts/run/run_via_job.sh`（タイムアウト付き実行）または Start-Job 経由ラッパーでの起動へ切替えて切り分ける |
| `ModuleNotFoundError: report_model` | 生成スクリプトと `report_model.py` が同ディレクトリにない。3 ファイルを `scripts/report/` に揃えて配置 |
