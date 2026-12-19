# doc-convert-pdf スキル

Markdown を Wiki デザインの PDF に変換するスキル。`convert-doc` プラグインに同梱されている。

Claude Code では `/convert-doc:doc-convert-pdf`、Codex では `$convert-doc:doc-convert-pdf` で同じ [スキル](SKILL.md) を指定できます。

## このドキュメントについて

このファイルは **人間向けのリファレンス** です。エージェントがスキル動作中に参照することはありません。スキル動作の本体は `SKILL.md` および `references/` 配下を参照してください。

## 導入手順

[プラグインの導入手順](../../README.md) で利用するホストと依存パッケージを確認してください。 以下は Claude Code 用の例です。

```text
/plugin install convert-doc@dmajima-claude-plugins
```

初回実行時に `../../references/scripts/setup/setup_venv.sh` が以下を自動で実行します。

1. `playwright / markdown / Pygments / rcssmin / rjsmin / Pillow` のインストール
2. `"$PY" -m playwright install chromium` による Chromium バイナリのダウンロード（~120MB）

`PLAYWRIGHT_BROWSERS_PATH` 環境変数で Chromium キャッシュを共有すると、再ダウンロードを避けられます。詳細は `references/setup.md` を参照。

## 使い方

既定では Mermaid 図を検出すると、外部に送信せずに変換を停止します。今回の図の内容と送信先 `mermaid.ink` について許可を得た場合だけ、`--allow-mermaid-upload` を指定して外部描画します。再開時は送信許可を改めて確認します。 PDF の印刷処理では Chromium の外部通信を無効にします。

### 自然言語

- 「MD を PDF に変換して」
- 「この設計書を PDF で出力して」

### スクリプト直接実行

[共通手順](../../references/workspace.md)で `PY` と `PLUGIN` を設定して Bash から実行します。

```bash
"$PY" \
  "$PLUGIN/references/scripts/convert-pdf/convert_pdf.py" \
  "<入力MD>" "<出力PDF>" [--title "タイトル"] [--format A4] [--landscape] \
  [--css-template "<デザインCSSの絶対パス>"]
```

## 動作例

```text
ユーザ:
> 設計書.md を PDF にして

応答例（要約）:
> convert-html 経由で中間 HTML を生成し、Chromium で PDF 化しました。
> （追加デザインがある環境では、変換前にデザイン選択を確認します）
> 出力: 設計書.pdf（A4 縦・背景色印刷あり）
```

## 仕組み

1. 入力 Markdown を同一プラグイン内の `doc-convert-html` スキルで HTML 化（自己完結型 HTML）
2. Playwright の Chromium で生成 HTML を読み込み
3. `page.pdf(...)` で PDF を出力

すべての変換処理は HTML 側で行うため、mermaid・シンタックスハイライト・表などのデザインは **HTML 版と一致** する。

## ファイル構成

```
skills/doc-convert-pdf/
├── SKILL.md
├── README.md
├── evals/                    # 動作分岐の期待挙動ケース
└── references/
    ├── procedures.md
    └── setup.md
```

変換スクリプト・venv スクリプトはプラグイン共通の `references/scripts/`（プラグインルート直下）に配置:

```
references/scripts/
├── convert-pdf/
│   └── convert_pdf.py
└── setup/
    ├── requirements.txt
    ├── setup_venv.sh
    └── teardown_venv.sh
```

## カスタマイズ

- **新しいデザインの追加（推奨）**: `doc-add-design-html` スキル（`/add-design-html`）を使う。convert-html と共有の CSS 資産として追加され、`--css-template` パススルーで PDF にも適用できる
- デフォルトデザイン自体の変更はプラグイン共通の `plugins/convert-doc/assets/css/template.css` を編集する（convert-html と共有）
- Playwright の PDF オプション（ヘッダー/フッター、印刷オプション）は `references/scripts/convert-pdf/convert_pdf.py` の `page.pdf(...)` 呼び出し箇所を編集する
