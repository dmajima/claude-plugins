# doc-convert-pptx スキル

Markdown を Wiki デザインの PowerPoint (PPTX) に変換するスキル。`convert-doc` プラグインに同梱されている。

起動の書き方はホストによって違います。[プラグインの README](../../README.md) の導入手順を見てください。

## このドキュメントについて

このファイルは **人間向けのリファレンス** です。エージェントがスキル動作中に参照することはありません。スキル動作の本体は `SKILL.md` および `references/` 配下を参照してください。

## 導入手順

[プラグインの導入手順](../../README.md) で、利用するホストと動作要件を確認してください。

依存パッケージ（python-pptx / Pillow / requests / Pygments）は、初回実行時に作業用の venv を構築してインストールします。

## 使い方

既定では図を送信せず、Mermaid をコードで表示します。今回の図の内容と送信先 `mermaid.ink` について許可を得た場合だけ `--allow-mermaid-upload` を指定します。外部画像の取得は別の操作です。全画像 URL を検査し、すべての取得先への許可を得た場合だけ `--allow-remote-images` を指定します。再開時は両方の許可を改めて確認します。

### 自然言語

- 「この設計書を PowerPoint にして」
- 「MD をスライドに変換」

### スクリプト直接実行

[共通手順](../../references/workspace.md)で `PY` と `PLUGIN` を設定して Bash から実行します。

```bash
"$PY" -B \
  "$PLUGIN/scripts/convert-pptx/convert_pptx.py" \
  "<入力MD>" "<出力PPTX>" \
  [--title "主題"] [--subtitle "副題"] [--aspect 16:9] [--theme "<テーマJSONの絶対パス>"]
```

## 動作例

```text
ユーザ:
> 提案資料.md をスライドにして

応答例（要約）:
> テーマ選択: デフォルト / dark-console → デフォルトを選択
> 変換しました。出力: 提案資料.pptx（16:9・タイトルスライド + セクション別スライド）
```

## 仕組み

1. 入力 Markdown を行ベースでパース
2. `#` 見出しからタイトルスライドを構築
3. `##` 見出しごとに新規スライドを作成
4. 各スライドのコンテンツ領域にブロック要素（段落・箇条書き・コードブロック・表・mermaid・画像）を順番に配置
5. 外部描画が許可された場合だけ Mermaid 図を PNG に変換し、検証に成功した画像を埋め込み。未許可や取得・検証失敗時はコードで表示
6. `python-pptx` で PPTX として保存

## ファイル構成

```
skills/doc-convert-pptx/
├── SKILL.md
├── README.md
└── references/
    ├── procedures.md
    ├── setup.md
    └── theme-selection.md    # デザインテーマの対話選択ルール
```

変換スクリプト・venv スクリプトはプラグイン共通の `scripts/`（プラグインルート直下）に配置:

```
scripts/
├── convert-pptx/
│   └── convert_pptx.py
├── setup/
│   └── requirements.txt
└── _shared/venv/             # 作業用 venv の準備と撤去
```

## カスタマイズ

- **色・フォント・サイズ・レイアウトの変更（推奨）**: `doc-add-design-pptx` スキルでテーマ JSON を作成し `--theme` で適用する。既定値の一覧は `convert_pptx.py --dump-default-theme` で取得できる
- デフォルトデザイン自体の変更: `scripts/convert-pptx/convert_pptx.py` の `Theme` dataclass のフィールドデフォルトを編集する
- スライド分割規則の変更（例: H3 でもスライド分割する）は `split_into_slides` を編集する
- mermaid / 画像の最大サイズはテーマ JSON の `layout_in.mermaid_max_width` 等で変更できる
