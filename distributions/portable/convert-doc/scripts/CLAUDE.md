# convert-doc scripts/

## 目的

実行可能スクリプトの集約ディレクトリ。業務単位ごとにサブフォルダを切る。

## ファイル一覧

| パス | 役割 |
|------|------|
| [shared/doc_paths.py](shared/doc_paths.py) | 文書の入出力パスを検証 |
| [shared/md_comments.py](shared/md_comments.py) | Markdown の、コードの外の HTML コメントを見つけて置き換える（HTML と PowerPoint の変換で使う） |
| [setup/requirements.txt](setup/requirements.txt) | 全スキル分の依存をまとめた一覧（版と SHA-256 を固定） |
| [setup/requirements-html.txt](setup/requirements-html.txt) | Markdown から HTML だけを生成する場合の依存の一覧（同上） |
| [convert-html/convert.py](convert-html/convert.py) | Markdown → 自己完結 HTML 変換（`--css-template` / `--html-template` / `--js-features`） |
| [convert-pdf/convert_pdf.py](convert-pdf/convert_pdf.py) | Markdown → PDF（convert.py を subprocess 実行 + Playwright/Chromium） |
| [convert-pptx/convert_pptx.py](convert-pptx/convert_pptx.py) | Markdown → PPTX（`Theme` dataclass / `--theme` / `--dump-default-theme`） |
| [convert-pptx/run_via_job.sh](convert-pptx/run_via_job.sh) | convert_pptx.py の timeout 付き起動ラッパー（python-pptx ハング対策） |
| [convert-from-pptx/convert_from_pptx.py](convert-from-pptx/convert_from_pptx.py) | PPTX → Markdown / 構造化 JSON 抽出 |
| [convert-from-pptx/verify_md.py](convert-from-pptx/verify_md.py) | 変換カバレッジ検証 |
| [convert-from-pptx/run_via_job.sh](convert-from-pptx/run_via_job.sh) / [run_verify_via_job.sh](convert-from-pptx/run_verify_via_job.sh) | 同上の起動ラッパー |
| [add-design-html/validate_css.py](add-design-html/validate_css.py) | デザイン CSS のセレクタ契約・JS 契約検証 |
| [add-design-html/validate_html.py](add-design-html/validate_html.py) | HTML テンプレートペアのプレースホルダ・骨格 DOM 検証 |
| [add-design-pptx/validate_theme.py](add-design-pptx/validate_theme.py) | テーマ JSON 検証（convert_pptx.load_theme へ委譲。composition 含む） |
| [add-design-pptx/check_default_composition.py](add-design-pptx/check_default_composition.py) | theme-schema.md の既定構図リファレンスと `build_default_composition()` の同期照合（テーマ作成フローでは使わない。convert_pptx.py の構図関連コード変更時に実行する開発者向けチェック） |
| [ruff.toml](ruff.toml) | Python スクリプトの静的解析設定 |
| [_shared/work/guide.md](_shared/work/guide.md) | 作業 ID の採番・再開・進捗の更新（共有の部品と手順） |
| [_shared/venv/setup_venv.sh](_shared/venv/setup_venv.sh) / [teardown_venv.sh](_shared/venv/teardown_venv.sh) | 作業用 venv の構築 / 削除（共有の部品。`<work_dir>/.venv`） |

## 利用ルール

1. **起動は各スキルの `references/procedures.md` に従う**（venv の python を明示し、`-B` を付ける。導入先に `__pycache__` を書かない）
2. **python-pptx を使うスクリプト**（convert_pptx.py / convert_from_pptx.py）は Windows の PowerShell からの直接起動でハングする既知事象があるため、Bash またはタイムアウト付きの `Start-Job` で起動する
3. **エンコーディング**: 全スクリプトが stdout/stderr の UTF-8 再構成とファイル I/O の encoding 明示を実装済み。改修時も維持する
4. **静的解析**: [ruff.toml](ruff.toml) がこのディレクトリの全スクリプトに適用される
5. **パス解決**: `__file__` 相対で解決する。`convert_pdf.py` は `CONVERT_HTML_SCRIPT` による明示指定にも対応する。スクリプト位置を移動する場合は解決ロジックを併せて更新する

## 作業用仮想環境

共有の [setup_venv.sh](_shared/venv/setup_venv.sh) と [teardown_venv.sh](_shared/venv/teardown_venv.sh) を使う。実行範囲の検査に Node.js と Git、シェルの実行に Bash を使う。

- 準備は `-WorkDir <workspace>` を使う。`-RequirementsPath` を省くと [全スキル分の一覧](setup/requirements.txt)、HTML だけなら [専用の一覧](setup/requirements-html.txt) を渡す。既存の環境は維持し、依存の再導入を明示した場合だけ `--install-existing` を指定する。
- 整理は `-WorkDir <workspace>` で対象を確認する。削除には所有印と `--apply` の両方が必要。
- Git の外の、利用者が指定したフォルダでは、どちらにも `--outside-git` を付ける。
- Node.js が無いと、どちらも動かない。環境は[共通手順](../references/workspace.md#nodejs-を使えないとき)のとおり手で作り、整理は行わない。

## 依存を上げるとき

- 定期的に `pip-audit` または `osv-scanner` を実行し、各パッケージの CVE 公開状況を確認する。lxml と Pillow は特に注意して見る
- python-pptx 内部の lxml は直接ハードニングできないため、XML 攻撃対策は convert_from_pptx.py 側の ZIP bomb 検査と上限定数（`MAX_SLIDES` 等）で行う
- 版を上げるときは、2 つの一覧の版と SHA-256 をまとめて入れ替え、動作を確認する
