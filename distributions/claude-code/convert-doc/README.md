# convert-doc

Markdown を HTML・PDF・PowerPoint（PPTX）に変換します。PowerPoint から Markdown への取り込みと、出力デザインの追加（HTML・PDF 用の CSS と、PowerPoint 用のテーマ）にも対応します。

## このドキュメントについて

これは人間向けのリファレンスです。エージェントは実行時にこの README を参照せず、各スキルの `SKILL.md` と参照資料に従います。

## 導入手順

```text
/plugin marketplace add dmajima/claude-plugins
/plugin install convert-doc@dmajima-claude-plugins
```

導入の後、`/convert-doc:convert-html ./要件定義.md` のように入力すると、HTML への変換が始まります。新しい版は `/plugin update` で取り込みます。セッションの開始時に自動で更新するには、`~/.claude/settings.json` の `extraKnownMarketplaces` で、このカタログに `"autoUpdate": true` を付けます。ほかのプラグインには依存しません。

### 手元に複製してから導入する

公開リポジトリへ直接つなげない環境や、版を固定したい場合は、リポジトリを複製し、その場所を登録します。

```sh
git clone https://github.com/dmajima/claude-plugins <複製先>
git -C <複製先> checkout <使うコミットかタグ>
```

```text
/plugin marketplace add <複製先の絶対パス>
/plugin install convert-doc@dmajima-claude-plugins
```

2 行目の `checkout` は、版を固定するときだけ行います。

### コマンド

| コマンド | 用途 |
|---|---|
| `/convert-doc:convert-html <入力MD> [出力HTML]` | Markdown を HTML に変換する。デザインと JS の機能を選べる |
| `/convert-doc:convert-html-full <入力MD> [出力HTML]` | 選択の質問を出さずに、標準のデザインと全ての JS の機能で HTML に変換する |
| `/convert-doc:convert-pdf <入力MD> [出力PDF]` | Markdown を PDF に変換する |
| `/convert-doc:convert-pptx <入力MD> [出力PPTX]` | Markdown を PowerPoint のスライドに変換する |
| `/convert-doc:convert-from-pptx <入力PPTX> [出力MD]` | PowerPoint を Markdown に取り込む |
| `/convert-doc:add-design-html [デザイン名] [要望]` | HTML と PDF 用のデザインを追加する |
| `/convert-doc:add-design-pptx [デザイン名] [要望]` | PowerPoint 用のデザインテーマを追加する |

```text
/convert-doc:convert-html-full ./要件定義.md ./要件定義.html --title "要件定義書"
/convert-doc:convert-pdf ./設計書.md --format A4 --landscape
/convert-doc:convert-pptx ./提案資料.md --aspect 16:9 --subtitle "2026年4月版"
/convert-doc:convert-from-pptx ./受領資料.pptx ./受領資料.md --include-notes
/convert-doc:add-design-html library-blue 青を基調にした、落ち着いたデザイン
/convert-doc:add-design-pptx corp-green 緑を基調にした、社内の報告向けのテーマ
```

スキルは `/convert-doc:doc-convert-html` のように、スキルの名前でも起動できます。ほかのスキルから呼ぶときは、次のように渡します。選択の質問は出ません。

```text
Skill(skill: "convert-doc:doc-convert-html",      args: "<入力MD> <出力HTML> [--title <タイトル>]")
Skill(skill: "convert-doc:doc-convert-pdf",       args: "<入力MD> <出力PDF> [--title <タイトル>]")
Skill(skill: "convert-doc:doc-convert-pptx",      args: "<入力MD> <出力PPTX> [--title <タイトル>]")
Skill(skill: "convert-doc:doc-convert-from-pptx", args: "<入力PPTX> <出力MD> [--include-notes] [--no-mermaid]")
```

## 使い方

変換する資料を示して、次のように頼みます。

| 頼むこと | 使うスキル | できるもの |
|---|---|---|
| 「この Markdown を HTML に変換して」「資料を HTML で出力して」 | `doc-convert-html` | 目次や画像を埋め込んだ、1 つの HTML ファイル |
| 「設計書を PDF にして」「資料を PDF で出力して」 | `doc-convert-pdf` | HTML と同じデザインの PDF |
| 「資料を PowerPoint に変換して」「設計書をスライドにして」 | `doc-convert-pptx` | 見出しごとに分けたスライド |
| 「この PPTX を Markdown に変換して」「スライドを読める形にして」 | `doc-convert-from-pptx` | Markdown と、抜き出した画像 |
| 「HTML のデザインを追加して」「ドキュメントの新しいテーマを作って」 | `doc-add-design-html` | HTML・PDF 用の CSS |
| 「PPTX のテーマを追加して」「スライドの配色テーマを作って」 | `doc-add-design-pptx` | PowerPoint 用のテーマ（JSON） |

HTML・PDF・PowerPoint は、既定では共通のデザイントーン（ネイビー `#003879` 基調）で出力します。デザインを追加しても、HTML の構造・変換の処理・JS の機能は変わりません。見本のデザインを同梱しているので、変換の前に、どのデザインを使うかを尋ねます（HTML では JS の機能も）。尋ねずに進めるには、使うものを指定するか、「標準のデザインで、選択の質問なし」と添えます。

## できること

HTML・PDF・PowerPoint では、コードブロックの色分け、画像の埋め込み、表の読みやすさを保った配置を行います。

### HTML（`doc-convert-html`）

- 標準デザインのオフライン実行では、CSS・JS と、解決できるローカル画像を HTML 1 ファイルに埋め込みます
- 画像と図を、クリックで拡大表示できます（ズーム・移動に対応）
- 右側の追従サイドバーに、目次を自動で作ります
- `~~打ち消し線~~` を `<del>` タグに変換します（GFM 互換）
- 外部 URL や、見つからない画像の参照は残ります。配布の前に確認してください

### PDF（`doc-convert-pdf`）

- HTML に変換してから、Chromium（Playwright）で PDF にします。デザインは HTML と共通です
- 既定は A4 縦・背景色の印刷ありです。用紙・向き・余白・背景は変えられます
- PDF にする間、Chromium の外部通信を止めます

### PowerPoint（`doc-convert-pptx`）

- `# タイトル` をタイトルスライドに、`## 見出し` ごとに 1 スライドを作ります。長い本文は、続きのスライドに分けます
- 表は PowerPoint の表、コードは等幅のテキストとして置くので、後から編集できます
- 既定は 16:9 で、4:3 も選べます。デザインテーマを指定でき、`--dump-default-theme` で既定の値を JSON で取り出せます

### PowerPoint から Markdown（`doc-convert-from-pptx`）

- 1 枚目のタイトルを `# タイトル`、2 枚目からを `## スライドのタイトル` として書き起こします
- 箇条書きの階層、太字・斜体・取り消し線、等幅の段落（コードブロック）、表（パイプ表）を保ちます
- 画像は、出力する Markdown と同じ場所の `<名前>_images/` に抜き出し、相対パスで参照します
- 図形とコネクタのフロー図と、解析できる範囲の SmartArt を、Mermaid の `flowchart` に変換します
- スピーカーノートは、`--include-notes` を指定したときだけ `> [!NOTE]` として書きます
- 外部のサービスは使いません

### デザインの追加（`doc-add-design-html`・`doc-add-design-pptx`）

- HTML・PDF 用は、標準の `template.css` を元に CSS を作ります。目次と拡大表示の JS が頼る ID・クラス・画面幅の境界を機械で検査するので、デザインを増やしても JS の機能は壊れません。CSS だけで表せない場合は、検査つきで、同じ名前の HTML テンプレートを組にできます
- PowerPoint 用は、色・フォント・大きさ・コードの配色と、構図（表紙と見出し部分の配置）を JSON で書き換えます
- 検査と、見本の変換に成功したデザインだけを置きます。置き場は、対象プロジェクト（Git の外では、指定したフォルダ）の `.agent/.local/plugins/convert-doc/designs/` です。同じプロジェクトかフォルダでの、次の変換から、選択肢に出ます
- 見本として、`warm-paper`（HTML・PDF 用。紙のような温かい色調）と `dark-console`（PowerPoint 用。暗い背景のコード）を同梱しています

## 知っておくこと

- 作業フォルダは、対象プロジェクトの `.agent/.local/work/<作業 ID>/` です。変換した結果を直下に、途中のファイルを `workspace/` に、進み具合を `progress.md` に書きます。Git の除外の設定に入っていなければ、`.gitignore` に `/.agent/.local/` を足すかを、作業の始めに確かめます。断っても続けられます。その場所に Git が追跡しているファイルがあるときと、経路にリンクがあるときは止まります。
- 作業 ID を伝えると、別の日や別のホストからも、同じ作業を続けられます。同じ作業ツリーを別のホストで開くと、`.agent/.local/` の内容は、そのホストのモデルにも読まれます。
- 作業 ID を採れない場所でも使えます。当たるのは、Git の外、コミットの無いリポジトリ、ブランチの上にいないとき（detached HEAD）、Node.js 24 以上を使えないとき（無い、24 より古い、ホストが `node` の実行を許可していない）です。作業 ID と進捗は残らないので、引き継ぎと、途中からの再開はできません。残したいときは、足りないもの（最初のコミット、ブランチ、Node.js 24 以上）を先に用意してください。
- そのときの結果は、示された出力先か、無ければ次のフォルダの直下に置き、場所を伝えます。途中のファイルと環境は、同じフォルダの `workspace/` に置きます。環境は、終わりに消します（指定されたフォルダでは、質問に答えられる実行なら、消す前に確かめます）。
  - リポジトリの中では、`.agent/.local/work/` の下に、その回のフォルダ（`no-id-…`）を尋ねずに作ります。消えずに残るので、CI でも、ここから回収できます。要らなくなったら手で消してください。Git の除外の設定に入っていなければ、未追跡のファイルとして見えます。
  - Git の外では、Git の管理下にない既存のフォルダを 1 つ指定してもらいます。CI のように質問に答えられない実行では、その回だけの一時フォルダを使います。消えることがあるので、要るものは移してください。
  - リポジトリの中でも、そのようなフォルダを指定すれば、そこを使います。中に作れないとき（所有者が違って Git がリポジトリを読めない、書き込めないなど）は、理由を伝えて、一時フォルダを使います。
- 開いているプロジェクトの外へ書くときは、ホストの設定によっては、そのための許可も要ります。
- 元の資料は変えません。既にある出力ファイルを、断りなく上書きすることもありません。
- 信頼できる Markdown だけを渡してください。本文に書かれた生の HTML は、そのまま出力に入ります。
- Markdown の HTML コメント（`<!-- … -->`）は社内のメモとみなし、HTML・PDF・PowerPoint のどれにも出しません。コードの中に見本として書いたコメントは残します。字下げだけで、コードか項目の続きかがはっきりしない書き方では、出さないほうを選びます。見本は、行の頭から始まる ` ``` ` で囲むと確実に残ります。`-->` や記号の閉じ忘れがあると、メモが文字として残ることがあります。社外に渡す前に、結果を確かめてください。
- 変換では、既定で外部へ何も送りません。Mermaid の図があると、HTML と PDF の変換は送信の前に止まり、PowerPoint ではコードのまま表示します。図の内容と送信先（`mermaid.ink`）を確かめて許可すると、図として描画します。PowerPoint で外部の画像を取り込むには、全ての取得先への許可が別に要ります。どちらの許可も、再開のたびに確かめ直します。

## 動作要件

| 項目 | 内容 |
| --- | --- |
| 配布先 | Claude Code 版 |
| ホスト | Claude Code（端末、デスクトップアプリ） 2.1.295 以上。機能上の下限で、この版での試験はしていない |
| 確かめた版 | マーケットプレイスの README に書く。下限との間の版は未確認 |
| 前提 | Windows では Git Bash が要る。Git Bash の無い Windows は対象外 |
| OS | Windows、Linux（macOS は対象外。未実測） |
| Python | 3.11 以上。変換（HTML・PDF・PowerPoint と、PowerPoint からの取り込み）と、デザインの検証に使う。Linux では python3。確かめ方: `python --version` |
| Node.js | 24 以上。Python の環境の準備と、作業 ID・進捗の記録に使う。無くても、記録を残さずに変換できる。確かめ方: `node --version` |
| Git | 2.26 以上。作業フォルダを置くリポジトリの確認に使う。Git の外で使うときは要らない。確かめ方: `git --version` |
| Bash | 4 以上。Python の環境の準備と、PowerPoint を扱うスクリプトの時間切れ付きの起動に使う。Windows では Git for Windows に入っているものを使う。確かめ方: `bash --version` |
| 依存するプラグイン | なし |

### Python のライブラリ

スキルが、作業フォルダの `workspace/.venv` に専用の環境を作って入れます。Node.js 24 以上を使えないときは、同じ一覧から、Python の標準の機能で作ります。版と SHA-256 は、`scripts/setup/` の一覧で固定しています。HTML への変換だけなら、小さいほうの一覧（`requirements-html.txt`）を使います。

| スキル | 主なライブラリ | 追加のダウンロード |
|---|---|---|
| `doc-convert-html` | markdown / Pygments / Pillow | なし |
| `doc-convert-pdf` | playwright / markdown / Pygments / Pillow | Chromium（約 120 MB。初回だけ、許可を得てから） |
| `doc-convert-pptx` | python-pptx / Pillow / requests / Pygments | なし |
| `doc-convert-from-pptx` | python-pptx / Pillow / lxml | なし |
| `doc-add-design-html` | `doc-convert-html` と同じ（検査だけなら標準ライブラリで動く） | なし |
| `doc-add-design-pptx` | `doc-convert-pptx` と同じ | なし |

PDF では、端末に入っている Chrome や Edge の実行ファイルを `--chromium` で指定すれば、Chromium のダウンロードは要りません。

環境を手で用意するときと消すときの命令は、環境構築の資料（[HTML だけ](skills/doc-convert-html/references/setup.md)・[PDF](skills/doc-convert-pdf/references/setup.md)・[PowerPoint](skills/doc-convert-pptx/references/setup.md)）にあります。

## 依存システム

| 接続先 | 用途 | 使うスキル | つながらないとき |
|---|---|---|---|
| `https://pypi.org` | Python のライブラリの取得（環境を作るとき） | 全て | 環境を作れず、理由を伝えて止まる |
| Playwright の配布元 | Chromium の取得（許可したとき） | `doc-convert-pdf` | PDF を作れない |
| `https://mermaid.ink/svg/` | Mermaid の図を SVG にする（許可したとき） | `doc-convert-html`・`doc-convert-pdf` | エラーの表示と図のコードを、出力に残す |
| `https://mermaid.ink/img/` | Mermaid の図を PNG にする（許可したとき） | `doc-convert-pptx` | 図をコードのまま表示する |
| `https://fonts.googleapis.com` | 標準デザインの本文フォント（Lato） | `doc-convert-html` | 端末のフォントで表示する |

オフラインの変換では、標準デザインから Google Fonts の読み込みを取り除きます。外部の URL が残る HTML を開くと、閲覧のときに通信が起きる場合があります。

## カスタマイズ

自分のプロジェクトだけで使うデザインは、`doc-add-design-html` と `doc-add-design-pptx` で追加します。どちらも検査つきで、追加したものは変換のときの選択肢に出ます。

次は、リポジトリの正本（`sources/convert-doc/core/`）を直す場合の場所です。直した後に、配布物を生成し直します。導入先のファイルを直しても、更新で消えます。

| 変えたいもの | 場所 |
|---|---|
| HTML・PDF の標準デザイン | `assets/css/template.css` |
| PowerPoint の標準デザイン | `scripts/convert-pptx/convert_pptx.py` の `Theme` の既定値。構図は `build_default_composition()` で、直したら `check_default_composition.py` で資料との一致を確かめる |
| HTML・PDF の標準デザインを、共通のファイルを変えずに差し替える | `skills/doc-convert-html/assets/css/template.css` か `html/template.html` を置く（こちらが優先される。PDF も HTML の変換を通るので、両方に効く）。片方だけ変えるときは、変換のときに `--css-template` で指定する |
| 1 つのスキルの選択肢にだけ出すデザイン | `skills/<スキル名>/assets/css/`（PowerPoint は `pptx-themes/`）に、新しい名前で置く |
| HTML の JS の機能 | `skills/doc-convert-html/assets/js/`。作り方は [JS 機能の作成ガイド](skills/doc-convert-html/references/js-authoring.md) |
| デザインの置き場と探索順序 | [デザインの配置規約](references/design-locations.md) |
| PowerPoint からの取り込み | `scripts/convert-from-pptx/convert_from_pptx.py` の先頭の定数（`MONOSPACE_FONTS`・`ALLOWED_IMAGE_EXTS` など） |
| Python のライブラリ | `scripts/setup/` の 2 つの一覧。版と SHA-256 をまとめて入れ替える |

## 設計上の決定（ADR）

### ADR-001: プラグイン直下／スキル直下 `assets/` の採用

| 項目 | 内容 |
|------|------|
| 状態 | Accepted |
| 決定 | プラグイン直下 `assets/` に HTML/PDF 共通の CSS / HTML テンプレートを格納し、スキル直下 `assets/` でスキル固有のリソース（JS 等）を保持する。同名ファイルがあればスキル直下が優先 |
| 文脈 | `doc-convert-html` と `doc-convert-pdf` は同一の HTML 表現を共有するため CSS / HTML テンプレートを 2 箇所で重複保持すると DRY 違反になる。一方で `doc-convert-html` 固有の対話 JS（`lightbox.js` 等）はプラグイン共通には属さない |
| 上流 SSOT | extension-toolkit ADR-107（リポジトリ内の補足資料 `sources/extension-toolkit/core/references/architecture/decisions-101-108.md`）。プラグイン直下の `assets/` は、このプラグインにだけ認められている |
| 代替案 | 各スキルに完全コピー（重複・同期保守コスト高）/ `references/template/` への配置（実行時参照と語義不一致） |
| トレードオフ | プラグイン直下・スキル直下のトップレベルディレクトリが増えるが、共通リソースの SSOT 化と固有上書きの両立を優先 |

### ADR-002: convert-pdf が convert-html へ subprocess 越しに依存

| 項目 | 内容 |
|------|------|
| 状態 | Accepted |
| 決定 | `doc-convert-pdf` は `doc-convert-html` の `convert.py` を subprocess で呼び出し、HTML 生成ロジックを SSOT に保つ |
| 文脈 | HTML 生成ロジックを HTML / PDF で重複実装すると、デザイン更新時に両方修正が必要になる |
| 解決順序 | `$CONVERT_HTML_SCRIPT` → 同一プラグイン内の `__file__.parent.parent/convert-html/convert.py`（`convert_pdf.py:locate_convert_html_script`）|
| 代替案 | convert-html をライブラリ化して import / スキルの呼び出し経由（subprocess 内では呼べない） |
| トレードオフ | プロセス起動オーバーヘッドが発生するが、依存方向の単純さを優先する |

### ADR-003: venv は共有の部品で作り、依存の一覧だけをプラグインに持つ

| 項目 | 内容 |
|------|------|
| 状態 | Accepted |
| 決定 | venv の構築・撤去には、リポジトリの共有の正本（`sources/_shared/venv/`）を使い、このプラグインは依存の一覧だけを `scripts/setup/` に 1 組持つ。`requirements.txt` は全スキル分の依存をまとめ、venv は作業フォルダの `workspace/.venv` に作成する。HTML 単体は `requirements-html.txt` で必要な依存のみ導入する |
| 文脈 | スキル単位 venv は同一プラグイン内で重複構築されコストが大きい。置き場と所有者の検査は、どのプラグインでも同じ内容が要る |
| 上流 SSOT | extension-toolkit ADR-101 と `scripts-policy.md` の 5 章（`sources/extension-toolkit/core/references/`） |
| 代替案 | スキルごとに個別 venv（重複構築）/ 検査と構築のスクリプトをプラグインごとに複製（直しが食い違う） |
| トレードオフ | venv が肥大化するが、複数スキル並行利用時の再構築コスト削減を優先する |

### ADR-004: デザインの外部化（CSS 単位 / テーマ JSON 単位）と配置規約

| 項目 | 内容 |
|------|------|
| 状態 | Accepted |
| 決定 | デザインの単位を HTML / PDF は「CSS ファイル（+ 任意の同名 HTML ペア）」、PPTX は「テーマ JSON」とし、変換パイプライン（HTML 構造・convert.py・JS・convert_pptx.py のレンダリング）は全デザイン共通に保つ。PPTX のデフォルト値は `Theme` dataclass のフィールドデフォルトを SSOT とし、テーマファイルとして二重管理しない（`--dump-default-theme` で参照可能）。利用者環境の追加デザインは `.agent/.local/plugins/convert-doc/designs/` に配置する |
| 文脈 | デザインごとに HTML / JS / 変換処理が分岐すると、JS 機能導入のバグやデザイン固有の動作不良が発生しやすい。差し替え面を CSS / テーマ JSON に限定し、JS が依存する DOM 契約を `validate_css.py` / `validate_html.py` で機械検証することで抑制する |
| 上流 SSOT | [`references/design-locations.md`](references/design-locations.md)（配置・探索規約）、[`css-contract.md`](skills/doc-add-design-html/references/css-contract.md)（セレクタ契約） |
| 代替案 | テンプレート .pptx 方式（座標直書き構築と相性が悪い）/ デザインごとの HTML 複製（JS 契約の保守が発散）/ プラグインキャッシュへの直接追加（更新で消える） |
| トレードオフ | CSS 1 ファイルが大きくなる（変数化しない）が、デザイン間の独立性と検証可能性を優先する。また、サンプルデザイン（warm-paper / dark-console）を選択スキャン対象の `assets/` に同梱するため、**導入した直後でも、対話モードの変換では常にデザイン選択 UI が表示される**（「1 件なら無プロンプト」分岐はサンプルを除去したカスタム構成でのみ成立）。デザイン機能の発見性を優先した意図的な選択であり、選択 UI を出したくない場合は非対話経路（ほかのスキルからの呼び出しか、「標準 CSS・全 JS・選択質問なし」の指定）を使う |

### ADR-005: `scripts/` 直下 `ruff.toml` の配置

| 項目 | 内容 |
|------|------|
| 状態 | Accepted |
| 決定 | Python スクリプト（`scripts/` 配下）の静的解析設定 `ruff.toml` を `scripts/` 直下に置く |
| 文脈 | 本プラグインは決定論的な Python 変換スクリプトを中核とするため、コード品質のベースライン（E/F/W/B/UP）を設定ファイルとして固定する。ruff は設定ファイルを対象ファイルの祖先ディレクトリから探索するため、スクリプト群の祖先である `scripts/` 直下が自然な配置となる（プラグイン直下の許可リストにも抵触しない） |
| 代替案 | リポジトリルートに集約（他プラグインの制約と混ざる）/ プラグイン直下（許可リスト外エントリが増える）/ 設定なし（レビュー観点が暗黙化する） |
| トレードオフ | 非標準ファイルが 1 つ増えるが、スクリプト品質基準の明示を優先する |

### ADR-006: デザイン追加スキルのフォーマット別分割（add-design-html / add-design-pptx）

| 項目 | 内容 |
|------|------|
| 状態 | Accepted |
| 決定 | デザイン追加機能を単一スキルではなく、出力フォーマット別の 2 スキル（`doc-add-design-html` / `doc-add-design-pptx`）に分割する |
| 文脈 | デザインの単位（CSS ファイル vs テーマ JSON）・検証内容（セレクタ / JS 契約 vs スキーマ）・サンプル変換の依存（markdown 系 vs python-pptx）がフォーマット間で完全に異なり、単一スキルにすると SKILL.md の分岐が肥大化しトリガー判定も曖昧になる |
| 代替案 | 統合単一スキル `add-design`（分岐肥大・責務不明瞭）/ convert-* 各スキルへの内包（変換と作成の責務混在） |
| トレードオフ | スキル数が増えるが、単一責務・独立した契約検証・明確なトリガー分離を優先する |

### ADR-007: PPTX 構図（composition）の宣言的スキーマ化

| 項目 | 内容 |
|------|------|
| 状態 | Accepted |
| 決定 | 表紙・本文見出し部のレイアウト構造をテーマ JSON の `composition` セクション（矩形 `shapes[]` + 固定テキストスロット + `content_top`）として宣言的に定義可能にし、`convert_pptx.py` の描画は構図データ駆動とする。既定構図の SSOT は `build_default_composition()`（theme-schema.md のリファレンスは `check_default_composition.py` で機械照合）。色トークンは load 時に解決せず描画時に Theme から遅延解決する（`--primary-color` の適用順との整合のため） |
| 文脈 | ADR-004 の「テーマ JSON = スカラー値の差し替え」の範囲ではレイアウト構造（例: executive 風の表紙・キーメッセージ型見出し）を表現できず、構図の変更のたびに本体スクリプト改修が必要になる |
| 宣言で表現できる範囲 | 装飾矩形 + 既定テキストスロット（cover: title/subtitle、content_header: title）+ `content_top` まで。フッター等の新しい構造要素の追加は本体改修が必要（スロット固定は検証可能性と後方互換を優先した意図的な制約） |
| 代替案 | プリセット enum（新構図のたびに本体改修が必要）/ テンプレート PPTX 流し込み（スライド分割の縦積算制御と相性が悪い） |
| トレードオフ | shapes と `content_top` の位置整合はテーマ作成者責任（theme-schema.md の設計ガイドで補助）。convert_pptx.py は単一ファイル配布のため、composition の分だけ大きい。さらに肥大化する機能追加を行う時点で、composition ロジック（dataclass 群・パーサ・描画ヘルパ）の別モジュール分離を検討する |

### ADR-008: CSS と JS の縮小を同梱の処理で行う

| 項目 | 内容 |
|------|------|
| 状態 | Accepted |
| 決定 | HTML に埋め込む CSS と JS は、`convert.py` の `minify_css`・`minify_js` で縮める。CSS はコメントと余分な空白、JS は字下げ・行末の空白・空行だけを取り除く。文字列・`url()`・`calc()`・エスケープ・ライセンスのコメントは変えない。最後まで読み取れない CSS と、テンプレート文字列か行の継続を含む JS は、縮めない。どの場合も、要素が途中で閉じないように、中の `</script` と `</style` だけは `<\/` に書き換える（文字列としての値は同じ） |
| 文脈 | 縮小のライブラリには、Windows 用のビルド済みの配布物が無く、版と SHA-256 を固定した導入ができないものがある |
| 代替案 | ライブラリを使う（ビルドの道具が無い端末で導入に失敗する）/ JS の構文まで解析して縮める（正規表現や文字列を取り違えると、壊れた出力に気付きにくい）/ 縮めない（標準デザインの CSS の字下げとコメントが、全ての出力に入る） |
| トレードオフ | 縮む量は小さい。どの環境でも同じ出力になることと、内容を壊さないことを優先する |

## ライセンス

[MIT License](LICENSE)
