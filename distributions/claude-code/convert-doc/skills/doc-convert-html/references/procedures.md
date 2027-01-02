# doc-convert-html 実行手順

環境構築（venv・依存パッケージ）は `setup.md` を参照すること。

## 変換スクリプト実行

環境構築で設定した変数を使う。[変換スクリプト](../../../scripts/convert-html/convert.py) はインストール先の実体に対して実行する。`MD` は入力、`OUT` は新規 HTML の絶対パス。

```powershell
& chcp.com 65001 | Out-Null; [Console]::InputEncoding = [Console]::OutputEncoding = [System.Text.Encoding]::UTF8; $OutputEncoding = [System.Text.Encoding]::UTF8;
& $PY -B "$PLUGIN/scripts/convert-html/convert.py" "$MD" "$OUT" --offline --no-clobber
```

```bash
"$PY" -B "$PLUGIN/scripts/convert-html/convert.py" "$MD" "$OUT" --offline --no-clobber
```

- `--offline` は Mermaid の外部描画を送信前に停止し、標準 CSS から Google Fonts の読み込みを除く。入力や独自テンプレートに含まれる外部参照の除去や生 HTML の無害化は行わない。
- `--no-clobber` は既存の出力を排他的な新規作成で保護する。
- `.agent/.local/` 配下の出力では、変換前と書き込み直前にリンクと Git 境界を検査する。追跡済みのファイルがあるか、リンクを通るか、検査できなければ、終了コード 2 で停止する。Git の除外の設定に入っていないだけなら、`ignored: false` を含む警告を標準エラー出力に出して続ける。`.gitignore` に足すかは、[作業手順](../../../references/workspace.md)に従って利用者に確かめ（作業 ID を採れないときは尋ねない）、答えを得ていれば尋ね直さない。出力先の親も同じ手順に従い事前に準備する。
- `--title` は省略可能（省略時はMD内の最初のH1見出しを使用）
- `--html-template` は省略可能（省略時は skill→plugin の順で `assets/html/template.html` を解決）
- `--css-template` は省略可能（省略時は skill→plugin の順で `assets/css/template.css` を解決）
- `--js-features` は省略可能（省略時は `features.json` に登録された全機能を使用）
  - 例: `--js-features lightbox.js` （ライトボックスのみ）
  - 例: `--js-features lightbox.js,other.js` （複数指定、カンマ区切り）
  - 機能なし: `--js-features=` （JSなし）
- スキルは、既定の `$SESSION_DIR/<stem>.html` か、示された出力先（対象プロジェクトか作業先のフォルダの中）を必ず渡す。直接実行で出力引数を省いた場合だけ、入力の隣に出力される。

## convert.py の変換処理フロー

スクリプト内部で以下の順に処理する。

1. **コメントの除去** — コードの外の HTML コメント（`<!-- … -->`）の中身を取り除く。中の見出し・図・縦棒は、題名・目次・図の送信・表の区切りに関わらない
2. **打ち消し線前処理** — `~~text~~` → `<del>text</del>`（python-markdown非対応のため）
3. **手書き目次除去** — `## 目次` セクションを本文から削除（サイドバーTOCで代替）
4. **オンライン描画が許可された場合のみ、mermaid前処理** — `\n`（バックスラッシュ+n）を `<br/>` に変換してからAPIに送信
5. **mermaid → SVG変換** — `mermaid.ink` API に送信（最大3回リトライ・2秒間隔）
6. **Markdown → HTML変換** — python-markdown（tables / fenced_code / codehilite / toc / sane_lists）
7. **プレースホルダー復元** — SVGをbodyに埋め込み
8. **ローカル画像base64埋め込み**
9. **H1除去** — `doc-title` として別途表示するため本文から削除
10. **TOC制御** — 目次トグルの選択に応じて目次を出力
11. **HTML組み立て** — CSS + Pygments CSS + 選択されたJSフィーチャーをインライン埋め込み。CSS はコメントと余分な空白を（ライセンスのコメントは残す）、JS は字下げ・行末の空白・空行だけを取り除く。テンプレート文字列か、行末の `\` で続く行を含む JS は、そのまま埋め込む。テンプレートのコメントも、出力に残さない。資料の中に `{{BODY_HTML}}` などの記法があっても、文字のまま残る

## Mermaid 変換について

- `mermaid.ink` API（`https://mermaid.ink/svg/{base64url}`）を使用
- インターネット接続が必要
- 変換失敗時はエラーメッセージを `<div class="mermaid-error">` として出力
- 通常表示は横スクロール対応（SVGは縮小せず自然サイズで表示）
- クリックでライトボックスポップアップ（ズーム・パン可能）

## ライトボックス操作

生成されたHTMLにインラインで埋め込まれる。外部ライブラリ不要。

| 操作 | 動作 |
|---|---|
| 画像 / Mermaid図をクリック | ポップアップ表示 |
| マウスホイール | ズームイン/アウト |
| ドラッグ | 移動（パン） |
| ダブルクリック | ズームリセット |
| Esc / ×ボタン / 背景クリック | 閉じる |

## アセットの場所

以下のパスは `SKILL.md` のあるディレクトリを基準とする。convert.py は先に見つかったアセットを使う。

1. スキル側の同名パス（`assets/...`）— 上書き
2. プラグイン共通（`../../assets/...`）— フォールバック

| ファイル | 既定の配置 | 分類 |
|---|---|---|
| HTMLテンプレート | `../../assets/html/template.html` | プラグイン共通（PDF と共有） |
| CSSテンプレート | `../../assets/css/template.css` | プラグイン共通（PDF と共有） |
| ライトボックス JS | `assets/js/lightbox.js` | スキル固有（HTML 専用） |
| 目次トグル JS | `assets/js/toc-toggle.js` | スキル固有（HTML 専用） |
| JS 機能カタログ | `assets/js/features.json` | スキル固有（HTML 専用） |

- **HTMLテンプレート**: 生成 HTML の骨格。`{{PLACEHOLDER}}` 形式のプレースホルダーを使用。削除したプレースホルダーは挿入されない。
- **CSSテンプレート**: Wiki デザインを模倣したスタイルシート。デザイン変更はこのファイルを編集する（HTML/PDF 両方に反映）。
- **ライトボックス JS**: 画像・Mermaid 図のポップアップ表示用。IIFE 形式で単独動作。
- **共通のファイルを変えずに差し替えたい場合**: スキル側の同じ相対パス（例: `assets/css/template.css`）にファイルを置けば、そちらが使われる。PDF も `convert.py` を通るので、PDF にも効く。片方だけ変えるときは、`--css-template` で指定する。

## 目次サイドバーの仕様

- H2〜H6を対象に自動生成（H1はdoc-titleで表示するため除外）
- 右側に sticky 表示（スクロールに追随）
- 見出しへのアンカーリンク付き
- 幅24rem、フォント1.2rem
- 1024px以下でカラムレイアウトに切替（本文上部に移動）
