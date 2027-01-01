# doc-convert-from-pptx スキル

PowerPoint (PPTX) をエージェントが読み込める Markdown に変換するスキル。`convert-doc` プラグインに同梱されている。

起動の書き方はホストによって違います。[プラグインの README](../../README.md) の導入手順を見てください。

## このドキュメントについて

このファイルは **人間向けのリファレンス** です。エージェントがスキル動作中に参照することはありません。スキル動作の本体は `SKILL.md` および `references/` 配下を参照してください。

## 導入手順

[プラグインの導入手順](../../README.md) で、利用するホストと動作要件を確認してください。

依存パッケージ（python-pptx / Pillow / lxml）は、初回実行時に作業用の venv を構築してインストールします。依存導入後の変換処理は外部ネットワークアクセスを行いません（オフライン環境でも動作）。

## 使い方

### 最小例

```text
ユーザ:
> このPPTXをMarkdownに変換して

応答例（要約）:
> 入力PPTXを構造化JSONに抽出し、文脈解釈してMarkdownを生成しました。
> 出力: report.md、画像: report_images/
```

### 自然言語

- 「この PPTX を Markdown に変換して」
- 「スライドを読める形にして転記して」
- 「設計書 PPTX を MD で出力」

### スクリプト直接実行

[共通手順](../../references/workspace.md)で `PY` と `PLUGIN` を設定して Bash から実行します。

```bash
"$PY" -B \
  "$PLUGIN/scripts/convert-from-pptx/convert_from_pptx.py" \
  "<入力PPTX>" "<出力MD>" \
  [--images-dir DIR] [--no-mermaid] [--include-notes]
```

## 仕組み

1. 入力 PPTX を `python-pptx` で読み込み
2. 各スライドを順に巡回し、placeholder からタイトルを抽出
3. テキストフレームの段落・箇条書きを Markdown に変換（レベル・装飾を保持）
4. 表（`shape.has_table`）を Markdown パイプ表に変換
5. 画像（`MSO_SHAPE_TYPE.PICTURE`）をバイナリ抽出し、出力 MD と同階層の `<basename>_images/` に保存。Markdown では相対パス参照
6. 図形 + コネクタの構造を解析し Mermaid `flowchart` に変換
7. SmartArt は内部の `diagramData` XML を `lxml` で解析し、解析可能な階層を Mermaid 化
8. スピーカーノートは `--include-notes` 指定時のみ `> [!NOTE]` ブロックとして出力
9. Markdown を UTF-8 / LF で書き出し

## 技術スタック / 動作要件

| 項目 | 内容 |
|------|------|
| Python | 3.11 以上 |
| Node.js | 24 以上（Python の環境の準備と、作業 ID・進捗の記録に使う。無くても、記録を残さずに変換できる） |
| Git | 2.26 以上（Git の中で使うときだけ） |
| 主要依存 | `python-pptx` (PPTX パース), `lxml` (SmartArt XML 解析・XXE 対策), `Pillow` (画像メタ取得) |
| 依存リスト | `$PLUGIN/scripts/setup/requirements.txt`（版と SHA-256 を固定） |
| シェル | Bash 4 以上（Windows では Git for Windows に入っているもの） |
| 外部通信 | なし（オフライン動作） |
| 出力エンコーディング | UTF-8 / LF / BOM なし |

## ファイル構成

```
convert-doc/
├── scripts/
│   ├── setup/requirements.txt       # 全スキル分の依存の一覧（版と SHA-256 を固定）
│   ├── _shared/venv/                # 作業用 venv の準備と撤去
│   └── convert-from-pptx/           # 本スキルの業務スクリプト
│       ├── convert_from_pptx.py     # PPTX → Markdown / JSON 変換
│       ├── verify_md.py             # Phase 3 カバレッジ検証
│       ├── run_via_job.sh           # 時間切れ付きの起動ラッパー（Windows ハング対策）
│       └── run_verify_via_job.sh    # 検証用ラッパー
└── skills/doc-convert-from-pptx/
    ├── SKILL.md
    ├── README.md
    └── references/
        ├── design.md                # 設計方針・対応規則
        ├── procedures.md            # 標準実行手順
        ├── setup.md                 # 環境構築
        ├── options.md               # CLI オプション一覧
        ├── json-schema.md           # 構造化 JSON スキーマ
        ├── validation.md            # Phase 3 検証ガイド
        └── large-pptx-workflow.md   # 大規模 PPTX フロー
```

## カスタマイズ

- Mermaid 変換のしきい値（コネクタ最小本数、対象シェイプ種別など）は `$PLUGIN/scripts/convert-from-pptx/convert_from_pptx.py` 冒頭の定数を編集する
- モノスペース判定対象フォント名は `MONOSPACE_FONTS` 定数で管理する
- 画像の最大サイズや出力ファイル名規則は `--max-image-size` および `_image_filename` を編集する
- スピーカーノートのプレフィックス（`> [!NOTE]`）は `_format_notes` を編集する
- 抽出を許可する画像拡張子（既定: png/jpg/jpeg/gif/bmp/tiff/webp/emf/wmf）は `ALLOWED_IMAGE_EXTS` 定数で管理する。`emf` / `wmf` は Markdown レンダラ側で表示できない場合があるが、Office 文書由来の素材として原本保持の意義があるため allowlist に含めている
