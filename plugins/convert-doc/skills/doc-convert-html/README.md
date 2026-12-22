# doc-convert-html スキル

## 概要

Markdown ファイルを Wiki スタイルのデザインが適用された自己完結型 HTML ファイルに変換するスキル。
標準デザインのオフライン実行では CSS・JS と解決可能なローカル画像を埋め込む。入力中の外部 URL や未解決の画像参照は残るため、配布前に確認する。

## このドキュメントについて

このファイルは **人間向けのリファレンス** です。エージェントがスキル動作中に参照することはありません。スキル動作の本体は `SKILL.md` および `references/` 配下を参照してください。

## 導入手順

[プラグインの導入手順](../../README.md) で利用するホストと依存パッケージを確認してください。

導入後、Claude Code では `/convert-doc:doc-convert-html`、Codex では `$convert-doc:doc-convert-html` を選択します。両ホストで CSS と JS の選択手順を共有します。非対話時の既定は標準デザイン・全 JS・外部送信なしです。以下のコマンド例は Claude Code 用です。

```text
/plugin install convert-doc@dmajima-claude-plugins
```

依存パッケージ（markdown / Pygments / rcssmin / rjsmin / Pillow）は[環境構築手順](references/setup.md) に沿ってタスク内の venv に導入します。

## 使い方

既定では Mermaid 図を検出すると、外部に送信せずに変換を停止します。今回の図の内容と送信先 `mermaid.ink` について許可を得た場合だけ、`--allow-mermaid-upload` を指定して外部描画します。再開時は送信許可を改めて確認します。

### トリガーフレーズ（例）

- 「このMarkdownをHTMLに変換して」
- 「MDをHTMLに書き出して」
- 「設計書をHTMLファイルにして」
- 「資料をHTMLで出力して」
- 「convert-html で変換して」

### 入力

- 変換対象の Markdown ファイルのパス（または現在の作業ファイル）

### 出力

```
.agent/.local/work/20260408_01_convert_html/
├── {元ファイル名}.html        # 自己完結型 HTML（最終成果物・直下）
├── progress.md                # 進捗と成果物への相対リンク
├── inputs/                    # （任意）ユーザー提供の元 Markdown
└── workspace/
    └── .venv/                 # Python venv（Git 管理外）
```

### 出力 HTML の特徴

| 機能 | 内容 |
|------|------|
| 自己完結 | 外部リソースを含まない入力と同梱デザインで単一ファイルに出力 |
| 画像埋め込み | base64 エンコードで HTML に埋め込み |
| mermaid 図 | 外部送信承認時のみ SVG 変換・インライン埋め込み（横スクロール・クリック拡大対応） |
| 打ち消し線 | `~~テキスト~~` を `<del>` タグに変換（GFM 互換） |
| シンタックスハイライト | Pygments によるコードブロック着色 |
| 目次自動生成 | 右サイドバーに H2〜H6 の目次を自動表示 |
| デザイン | Wiki トンマナ（ネイビー #003879 基調） |

## 動作例

```
ユーザー: 「要件定義書.md を HTML に変換して」

Claude の動作:
  1. venv を構築（.agent/.local/work/20260408_01_convert_html/workspace/.venv）
  2. CSSファイルが複数ある場合: 対話 UI または会話（単一選択）で選択させる
  3. JS機能の選択: 対話 UI または会話（複数選択）で除外機能を選択させる
     ※ 何も選ばない = 全機能有効 / 「全て不要」を選択 = JS埋め込みなし
  4. references/scripts/convert-html/convert.py を実行
  5. 出力パスを報告
  6. progress.md に相対リンクと結果を記録

出力: .agent/.local/work/20260408_01_convert_html/要件定義書.html
```

## カスタマイズ・拡張

### CSS テーマを追加する

CSS / HTML テンプレートは **プラグイン共通** として `plugins/convert-doc/assets/css/` に置かれており、
convert-html と convert-pdf が同じファイルを参照する。

1. **全スキルに反映したい場合**: `plugins/convert-doc/assets/css/` に新しい `.css` ファイルを追加する
2. **convert-html だけに反映したい場合**: `skills/doc-convert-html/assets/css/` に新しい `.css` ファイルを追加する（スキル側の同名ファイルはプラグイン共通を上書きする）
3. 複数 CSS が存在する場合は、スキル実行時に自動的に選択肢として提示される

```
plugins/convert-doc/
├── assets/css/
│   └── template.css          # 共通デフォルトテーマ（HTML と PDF 両方が使う）
└── skills/doc-convert-html/assets/css/
    └── dark-theme.css        # doc-convert-html 限定の追加テーマ（例）
```

### JS 機能を追加する

JS アセットは **convert-html 固有** のため `skills/doc-convert-html/assets/js/` に配置する（PDF では意味を持たない）。

1. `skills/doc-convert-html/assets/js/` に JS ファイルを追加する
2. `skills/doc-convert-html/assets/js/features.json` に機能情報を登録する

```json
{
  "features": [
    {
      "name": "ライトボックス",
      "file": "lightbox.js",
      "description": "画像・Mermaid図をクリックでポップアップ表示（ズーム・パン対応）"
    },
    {
      "name": "新機能名",
      "file": "new-feature.js",
      "description": "機能の説明"
    }
  ]
}
```

JS ファイルの作成ルールは `references/template/js-feature-template.js` を参照。
詳細は `references/js-authoring.md` を参照。

### HTML テンプレートを変更する

- 全スキル共通で変更する場合: `plugins/convert-doc/assets/html/template.html` を編集
- convert-html だけで上書きする場合: `skills/doc-convert-html/assets/html/template.html` を作成（スキル側が優先される）
- CSS も同様に `plugins/convert-doc/assets/css/template.css` か `skills/doc-convert-html/assets/css/template.css` を編集

### 変換スクリプトを変更する

- `references/scripts/convert-html/convert.py` を編集する
- 依存パッケージを追加する場合は `references/scripts/setup/requirements-html.txt` も更新する

## ファイル構成

```
skills/doc-convert-html/
├── SKILL.md                          # エージェントが実行時に読み込むスキル定義
├── README.md                         # 本ファイル（人間向けリファレンス）
├── assets/
│   └── js/                           # スキル固有 assets（HTML 専用 JS）
│       ├── features.json             # JS 機能の登録ファイル
│       ├── lightbox.js               # ライトボックス機能
│       └── toc-toggle.js             # 目次トグル機能
├── evals/                            # 動作分岐の期待挙動ケース
└── references/
    ├── setup.md                      # 環境構築手順（エージェント参照用）
    ├── procedures.md                 # 変換実行手順（エージェント参照用）
    ├── css-js-selection.md           # CSS / JS 機能の対話選択ルール
    ├── js-authoring.md               # JS 機能の作成ルール（エージェント参照用）
    └── template/
        └── js-feature-template.js    # JS 機能テンプレート
```

変換スクリプト・venv スクリプトはプラグイン共通の `references/scripts/`（プラグインルート直下）に配置:

```
references/scripts/
├── convert-html/
│   └── convert.py                    # Markdown → HTML 変換スクリプト
└── setup/
    ├── requirements.txt
    ├── setup_venv.sh
    └── teardown_venv.sh
```

CSS と HTML テンプレートは **プラグイン共通** のため `plugins/convert-doc/assets/` に配置されている。
詳細は `plugins/convert-doc/README.md` の「assets の階層ポリシー」を参照。
