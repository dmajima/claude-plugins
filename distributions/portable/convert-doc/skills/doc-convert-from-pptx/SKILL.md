---
name: doc-convert-from-pptx
description: PowerPoint (PPTX) を Markdown に変換するスキル。入力 PPTX → 出力 MD。「PPTX を Markdown に変換」「スライドを MD にして」「PowerPoint を読める形に」「設計書 PPTX を解析」「.pptx をテキスト化」等で起動。Use when converting PowerPoint to Markdown. SKIP when exporting Markdown to slides (doc-convert-pptx), HTML (doc-convert-html) or PDF (doc-convert-pdf).
compatibility: Python 3.11 以上が要る。環境の準備と、作業 ID・進捗の記録には、Node.js 24 以上、Git 2.26 以上、Bash 4 以上を使う。Node.js か Git を使えなければ、記録をせずに続ける。
---

# doc-convert-from-pptx スキル

PowerPoint (PPTX) を「機械抽出 + LLM 意味解釈」の 2 フェーズで Markdown に変換するスキル。

## 設計方針

Python で全 shape の構造データを完全抽出して JSON に dump し、エージェントが文脈解釈して Markdown を生成する 2 段階構成。装飾フィルタリング・タイトル推定・Mermaid 化・要素並べ替えは担当エージェントの責務。詳細は [`references/design.md`](references/design.md) を参照。

## 作業と再開

開始時・再開時は [共通手順](../../references/workspace.md) で作業先を決め、[作業 ID と進捗の手順](../../scripts/_shared/work/guide.md) で採番・再開・進捗の更新を行う。採番の `--topic` は `convert_from_pptx`。Git の外、コミットの無いリポジトリ、ブランチの上にいない状態、Node.js 24 以上を使えない環境でも止まらず、共通手順の「作業 ID を採れないとき」に従って、記録をせずに続ける。実行許可は引き継がない。以下の相対パスはこの `SKILL.md` のあるディレクトリを基準とする。

## 責務

### Phase 1: Python による構造抽出（機械的・完全保存）

- PPTX を python-pptx で読み込み、全 shape の以下を JSON に dump:
  - 識別子 (`shape_id`, `name`, `kind`)
  - 種別 (`TEXT_FRAME` / `PICTURE` / `TABLE` / `CONNECTOR` / `SMARTART` / `CHART`)
  - placeholder 情報 (`idx`, `type`)
  - グループ階層パス (`group_path`)
  - 幾何情報 (`top_emu`, `left_emu`, `width_emu`, `height_emu` および各 ratio)
  - テキストと段落 (`text`, `paragraphs[].runs[].{text, font_size_pt, bold, color}`)
  - フォント最大サイズ・主要色・グレースケール判定
  - テーブル内容 / 画像リンク / コネクタ接続情報
- スライド寸法・レイアウト名・スピーカーノート・テンプレ装飾候補テキスト（マスタ/レイアウト由来）を併記
- **装飾フィルタは適用しない**（情報損失を回避し、エージェントに判断を委ねる）

### Phase 2: エージェントによる意味解釈（文脈ベース）

- JSON を読み込み、以下を文脈判断:
  - スライドのタイトル/見出し/本文/装飾の役割推定
  - フッタ・ページ番号・コピーライト・凡例ラベルの除外
  - フロー図・組織図・SmartArt の Mermaid 化
  - 視覚順（top → left）での要素整列
  - 関係性（コネクタ・グループ・並列レイアウト）の Markdown 構造への反映
- 最終 Markdown を出力ファイルに書き込む

## 責務外（他スキルが担当）

| 業務 | 担当スキル |
|-----|----------|
| Markdown → PPTX への変換 | `doc-convert-pptx` |
| Markdown → HTML への変換 | `doc-convert-html` |
| Markdown → PDF への変換 | `doc-convert-pdf` |
| OCR による画像内文字認識 | 本スキルではサポートしない |
| アニメーション・スライド遷移情報の保持 | 本スキルでは破棄する |
| ピクセル単位での完全レイアウト再現 | 本スキルではベストエフォート |

## トリガー条件

- 「PPTX を Markdown に変換」「スライドを MD にして」「PowerPoint 資料を読める形にして」「設計書 PPTX を転記」等の自然言語依頼
- スキルの名指しと、コマンドの入口（[ホスト別の補足](../../references/host.md)）
- 他スキルからの `doc-convert-from-pptx` の呼び出し

このスキルを起動しないケース:

- Markdown → PPTX への変換依頼（`doc-convert-pptx` へルーティング）
- HTML / PDF への変換依頼（`doc-convert-html` / `doc-convert-pdf` へルーティング）

## 前提

- 入力 PPTX ファイルがローカルに存在し読み取り可能
- Python 3.11 以上が使える。環境の準備と、作業 ID・進捗の記録には、Node.js 24 以上、Git 2.26 以上、Bash 4 以上を使う。Node.js か Git を使えなければ、記録をせずに続ける
- 画像抽出・JSON / Markdown 出力先ディレクトリへの書き込み権限があること

## 実行モード判定

| 入力 | モード | 動作 |
|-----|-------|------|
| 引数で入力 PPTX / 出力 MD / 全オプションが指定 / `--non-interactive` 相当 | 非対話 | 確認を求めずデフォルト値で進行 |
| `--no-mermaid` / `--include-notes` / `--include-hidden` 等の指定 | カスタム | 指定オプションに従って処理 |
| 上記以外（自然言語依頼） | 対話 | 不足パラメータを 対話 UI または会話でユーザーに確認 |

## サイズ別フロー選択

| 規模 | 目安 | 推奨フロー | 詳細 |
|------|------|-----------|------|
| 小規模 | スライド数 30 以下 / JSON 1 MB 以下 | 単一 JSON 全読み込み（下記 2 フェーズ） | このページの「実行フロー（2 フェーズ）」 |
| 中規模 | スライド数 30〜100 | per-slide JSON + compact view（メインで逐次読み取り） | [`references/large-pptx-workflow.md`](references/large-pptx-workflow.md) 節 2 |
| 大規模 | スライド数 100 超 | per-slide JSON + 範囲別の逐次処理または並列分担 | [`references/large-pptx-workflow.md`](references/large-pptx-workflow.md) 節 3 |

判断は **shape 数の総和** が支配的（密度の高いスライドが多いと中規模でも分割推奨）。`metadata.json` の `slides_index` で確認。

## 実行フロー（2 フェーズ・推奨）

1. **作業フォルダの作成または再開**（`.agent/.local/work/<作業 ID>/`。入力の写しは `inputs/`、中間のファイルは `workspace/`）
2. **venv 構築**（`workspace/.venv` 配下、[`references/setup.md`](references/setup.md)）
3. **Phase 1: 構造化 JSON 抽出**
   ```bash
   "$PY" -B "$PLUGIN/scripts/convert-from-pptx/convert_from_pptx.py" \
     "<入力 PPTX パス>" "$SESSION_DIR/<stem>.md" \
     --workspace-root "$SESSION_DIR" \
     --structured-json "$SESSION_DIR/workspace/structured.json" \
     --json-only [--include-notes] [--include-hidden]
   ```
4. **Phase 2: エージェントによる意味解釈**
   - 担当エージェントが `workspace/structured.json` を読み込み
   - スライドごとに以下を判断:
     - タイトル shape の特定（最上部・横長・短文、または最大フォントサイズ）
     - 装飾要素の除外（FOOTER/SLIDE_NUMBER placeholder、`template_decoration_texts`、薄いグレー色、極小フォント、繰り返し短文）
     - フロー図/組織図の Mermaid 化（`connectors` 配列を解析し、`begin_shape_id`/`end_shape_id` で接続関係を再構成）
     - テーブルの GFM 変換（`table.rows`）
     - 画像の参照リンク追加（`image.markdown_link`）
     - 視覚順での要素並べ替え（`geometry.top_ratio` / `left_ratio`）
   - 構造化された Markdown を出力ファイルに書き込む
5. **画像ファイル**は Phase 1 で `<basename>_images/` に既に抽出済み（Markdown から相対参照可能）
6. **Phase 3: カバレッジ検証**
   ```bash
   "$PY" -B "$PLUGIN/scripts/convert-from-pptx/verify_md.py" \
     "<入力 PPTX パス>" "<生成 MD パス>" \
     --report "$SESSION_DIR/coverage_report.json" --threshold 0.85
   ```
   - Python が機械的にテキスト/テーブル/画像/コネクタのカバレッジを集計
   - 抽出時に `--include-hidden` を指定した場合だけ検証にも同じ引数を加える。レポートは新規作成し、同じ入力と MD の前回レポートを更新するときだけ `--replace-report` を指定する。
   - PASSED は機械検証の結果。合否にかかわらず [検証ガイド](references/validation.md) に従い、未転記の本文・表・画像、壊れた参照、重複と `suspicious_md_phrases` を原本と突き合わせる。誤った数値や原本にない事実を修正して再検証し、除外理由と判断結果を記録する。未確認の候補が残れば完了にしない。
   - 詳細: [`references/validation.md`](references/validation.md)
7. **不要となった今回作成の venv のみ削除**（同一セッション内で後続の Python タスクが無い場合に実施。ユーザーが保持を指示した場合は残す）

詳細な実行手順は [`references/procedures.md`](references/procedures.md)、環境構築は [`references/setup.md`](references/setup.md) を参照。

## 実行フロー（フォールバック・Python 単独）

LLM 呼び出しが行えない自動処理コンテキストでは、Python 単独で Markdown を直接生成する:

```bash
"$PY" -B \
  "$PLUGIN/scripts/convert-from-pptx/convert_from_pptx.py" \
  "<入力 PPTX>" "<出力 MD>" [--include-notes]
```

この場合、装飾フィルタ・タイトル推定・Mermaid 化は Python 内のヒューリスティック（フォントサイズ統計・位置統計・色判定）で実行される。品質は対話モード（2 フェーズ）に劣るが、人手介入なしで完結する。

## スライド → Markdown の対応規則

Phase 2 でエージェントが JSON を解釈する際の規則は [`references/design.md`](references/design.md) を参照。

## アセットの場所

- 変換スクリプト: `../../scripts/convert-from-pptx/convert_from_pptx.py`
- 検証スクリプト: `../../scripts/convert-from-pptx/verify_md.py`
- venv の準備と撤去: `../../scripts/_shared/venv/setup_venv.sh`・`teardown_venv.sh`
- 大規模 PPTX 等で Python ハング事象の懸念がある場合は、Windows の Bash から `run_via_job.sh` ラッパー経由で起動できる。Bash 経由なら Start-Job 二段構成は不要

## オプション

CLI オプションの一覧と選択ガイドは [`references/options.md`](references/options.md) を参照。

## 重要な制約

- 画像出力先は出力先のディレクトリ配下に強制（パストラバーサル対策）
- 入力 PPTX は ZIP コンテナとしての妥当性を簡易検証（マジックバイト `PK\x03\x04`）してから python-pptx に渡す
- SmartArt は python-pptx が完全サポートしないため、`diagramData` 名前空間の XML を直接読み解く
- フロー図の Mermaid 化は `connectors` 配列（`stCxn` / `endCxn`）を対象とする。手書きの矢印などコネクタ要素として登録されていない接続は検出できない
- アニメーション・スライド遷移情報・スライドマスター上の純装飾は破棄する
- Phase 2 でエージェントが JSON を解釈する際、`template_decoration_texts` リストにあるテキストは装飾候補だが、本文として意図的に使われている可能性も考慮（誤除外を避けるため、本文ワードと完全一致するもののみ除外）

## 参照

| 用途 | ファイル |
|-----|---------|
| 設計方針・対応規則 | [`references/design.md`](references/design.md) |
| 環境構築 | [`references/setup.md`](references/setup.md) |
| 変換実行手順 | [`references/procedures.md`](references/procedures.md) |
| CLI オプション一覧 | [`references/options.md`](references/options.md) |
| JSON スキーマと Phase 2 解釈ガイド | [`references/json-schema.md`](references/json-schema.md) |
| Phase 3 検証ガイド（漏れ・誤転記の担保） | [`references/validation.md`](references/validation.md) |
| 大規模 PPTX のサイズ別フロー | [`references/large-pptx-workflow.md`](references/large-pptx-workflow.md) |
| 作業先・再開・作業 ID を採れないときの進め方 | [`../../references/workspace.md`](../../references/workspace.md) |
| 起動の書き方と、ホストで違うこと | [`../../references/host.md`](../../references/host.md) |
