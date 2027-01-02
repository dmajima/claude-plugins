# デザインアセット配置規約（convert-doc 共通）

convert-doc プラグインのデザインアセット（HTML 用 CSS / HTML テンプレート / PPTX テーマ JSON）の
配置場所・探索順序・配置先決定ルールを定義する共通規約。
`doc-convert-html` / `doc-convert-pdf` / `doc-convert-pptx`（利用側）と
`doc-add-design-html` / `doc-add-design-pptx`（作成側）の全スキルがこの規約に従う。

[共通手順](workspace.md)の `SKILL_DIR` と `PLUGIN` を使用する。どのホストでも同じ探索順で、対象プロジェクトのデザインを利用する。

## 1. デザインの単位

| 対象 | デザイン 1 件の実体 | 適用方法 |
|------|-------------------|---------|
| HTML / PDF | `<design-name>.css`（+ 任意で同名 `<design-name>.html`） | `convert.py --css-template <絶対パス>`（HTML ペアがあれば `--html-template` も指定） |
| PPTX | `<design-name>.json`（テーマ JSON） | `convert_pptx.py --theme <絶対パス>` |

- HTML 構造は原則デフォルト共通（`assets/html/template.html`）とし、CSS のみで表現する
- CSS だけで表現できないデザインに限り、同名 `.html` をペアで持てる（JS 契約の検証必須）

## 2. 配置場所と探索順序

変換スキルはデザイン列挙時に以下を **上から順に走査し、和集合** を取る。
同名ファイルは先に見つかった側（上の行）を優先する。

| 順序 | 場所 | 用途 |
|-----|------|------|
| 1 | `$SKILL_DIR/assets/{css,html,pptx-themes}/` | スキル固有の上書き |
| 2 | `$PLUGIN/assets/{css,html,pptx-themes}/` | プラグイン同梱（配布物） |
| 3 | ローカルデザインディレクトリ（節 3） | 利用者環境で追加したデザイン |

- PPTX の「デフォルトデザイン」はテーマファイルとしては存在しない（`convert_pptx.py` 内蔵値が SSOT）。
  選択肢には常に「デフォルト」を先頭に含める
- HTML / PDF のデフォルトデザインは `$PLUGIN/assets/css/template.css`
- 補足（機構差）: 本表は **スキル（エージェント）がデザインを列挙する際の走査順**。
  HTML / PDF では `convert.py` 内部にも既定テンプレート用の解決（skill → plugin の 2 段、
  `--css-template` / `--html-template` 省略時のみ使用）が別途あり、ローカルデザインは
  明示指定でのみ使われる。PPTX にはランタイム解決は無く、列挙 → `--theme` 明示指定のみ
- 補足（既定ブランド色）: デフォルトデザインのネイビー `#003879` は HTML 側
  （`template.css`）と PPTX 側（`Theme` dataclass）に **独立して定義** されている。
  片方を変更する場合はもう片方も併せて更新すること（クロスフォーマットの自動同期は無い）

## 3. ローカルデザインディレクトリ

`<designs>` は対象プロジェクト直下の `.agent/.local/plugins/convert-doc/designs/` とする。作業 ID に関わらないので、コミットの無いリポジトリ、ブランチの上にいない状態、Node.js を使えない環境でも変わらない。Git の外では、利用者が指定したフォルダ（対象のプロジェクトを別に示されていれば、そのフォルダ）の下の、同じ相対位置とする。次の変換でも同じフォルダを指定したときだけ見つかるので、置くときに伝える。作業フォルダ（`.agent/.local/work/` の下）、その回だけの一時フォルダ、ホーム、プラグインキャッシュには永続デザインを保存しない。対象が不明なら、変換では同梱のデザインだけを使い、追加したデザインは置かずに未配置と伝える。

列挙・配置の前に [共通手順](workspace.md) のとおり実パスを確認し、追跡済みのファイルがある場合と、リンクやジャンクション経由の参照は停止する。リポジトリの中で、追跡済みのファイルが無いことを確かめられないとき（所有者が違うなどで、Git が答えられない）は、案件のデザインを使わず、新しく置くこともしない。変換では、同梱のデザインだけを使い、そのことを伝える。Git の除外の設定に入っていないだけなら、配置の前に `.gitignore` に足すかを利用者に確かめ、断られても続ける。答えを得ていれば尋ね直さない。ほかの場所に残る旧い資産は、今回指定されたファイルだけを読み取り専用で使える。旧ディレクトリの走査、同名ペアの自動探索、別ホストの設定参照、移動や移行は行わない。ペアも個別指定を受ける。

```
.agent/.local/plugins/convert-doc/designs/
├── css/                 # HTML 用デザイン CSS
│   └── <design-name>.css
├── html/                # HTML 構造ペア（任意・同名 CSS とペア）
│   └── <design-name>.html
└── pptx-themes/         # PPTX テーマ JSON
    └── <design-name>.json
```

## 4. 配置先の決定（add-design 系スキル実行時）

利用者が追加するデザインは常に共通のローカルディレクトリへ配置する。配布資産の開発は明示的に依頼された場合だけ区別する。

| 判定 | 条件 | 配置先 |
|------|------|--------|
| 開発モード | 対象が convert-doc の開発リポジトリで、配布資産としての追加が明示された | `<repo_root>/sources/convert-doc/core/assets/{css,html,pptx-themes}/`（正本に追加し、配布物を生成し直す） |
| 利用者モード | 上記以外 | 節 3 のローカルデザインディレクトリ |

- 判定結果と配置先はユーザーに提示し、今回明示された配置先のみへ書き込む。不明なら対話 UI または会話で確認する
- 既存の同名ファイルがある場合は無確認で上書きしない（別名提案 or 上書き確認）

## 5. 命名規則

- デザイン名は kebab-case（例: `dark-console`, `warm-paper`）
- 予約名（使用禁止）: `template`（デフォルト CSS / HTML の名前）、`default`（PPTX 内蔵デフォルトの表示名）
- HTML ペアは CSS と完全同名（拡張子のみ相違）: `dark-console.css` + `dark-console.html`

## 6. 検証（配置前必須）

| 対象 | 検証スクリプト | 内容 |
|------|--------------|------|
| CSS | `$PLUGIN/scripts/add-design-html/validate_css.py` | 必須セレクタ契約 + JS 契約（DOM ID・状態クラス・ブレークポイント）+ print 対応 |
| HTML ペア | `$PLUGIN/scripts/add-design-html/validate_html.py` | プレースホルダ完全性 + 必須 DOM 骨格 |
| PPTX テーマ | `$PLUGIN/scripts/add-design-pptx/validate_theme.py` | `convert_pptx.py` の load_theme によるスキーマ・色形式検証 |

検証 FAIL のデザインを配置してはならない。
プラグイン同梱のサンプルデザイン（`assets/` 配下）を変更した場合も、同じ検証スクリプトを通してから配置すること。
