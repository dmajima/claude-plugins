# README の書き方

何を、どこに書くかの決まりは [README の方針](../policies/readme-policy.md) にある。ここでは、書き方と例を示す。

## 1. 雛形

| 書くもの | 元にするもの |
|---|---|
| 新構成の `core/README.md` | `create` が作る最小の README。書き足すときの見本は [plugin/README.md](../templates/plugin/README.md) |
| Claude Code の `readme.md` | [readme-claude-code.md](../templates/plugin/readme-claude-code.md)（A〜D の全部入り） |
| Codex・Copilot CLI・標準版の `readme.md` | 3 節の例 |
| Skill の README | `create` と `add-skill` が作る README。見本は [skill/README.md](../templates/skill/README.md) |
| ルートの README | [marketplace/README.md](../templates/marketplace/README.md) |
| そのほかのフォルダの README | [readme/README.md](../templates/readme/README.md) |

`create` と `import` が作る `readme.md` は、登録と導入のコマンドだけである。使える機能、再承認、制限は書き足す。

## 2. 共通の部分（`core/README.md`）

### 2.1 冒頭

何ができるかを、利用者の言葉で書く。部品の一覧や、内部の名前から始めない。

| | 例 |
|---|---|
| 良い | 「仕様書を読み、抜けと矛盾を一覧にするプラグイン。」 |
| 悪い | 「3 つのスキルと 2 つの役割定義で構成される、仕様検査の統合基盤。」 |

### 2.2 このドキュメントについて

```markdown
## このドキュメントについて

人向けの利用ガイド。AI エージェントは、実行のときにこの README を参照しない。
```

### 2.3 使い方

依頼の言葉と、得られるものを並べる。ホストごとの起動の書き方は `readme.md` に書く。

```markdown
## 使い方

| したいこと | 依頼の例 |
|---|---|
| 配布の前に確かめる | 「このプラグインを配布前に検査して」 |
| 結果を文書に残す | 「検査の結果を表にまとめて」 |
```

### 2.4 知っておくこと

利用者が後で驚くことを先に書く。

- 書き込む場所と、残るファイル
- 外部への送信の有無と、送る内容
- 止まる場合と、そのときにすること
- できないこと

## 3. ホスト別の部分（`readme.md`）

`## 導入手順` の中に差し込まれるので、見出しは `###` から始める。配布先に関係のないことは書かない。

### 3.1 Claude Code

雛形の A〜D を全て残す。依存するプラグインが無ければ、D には「依存するプラグインは無い」とだけ書く。
設定ファイルの場所は、利用者が開けるように、実際の名前で書く（[表記の対応](../notation.md)）。

### 3.2 Codex

````markdown
```sh
codex plugin marketplace add acme/plugins
codex plugin add example@acme-codex-plugins
```

導入の後、CLI では `/hooks`、desktop では **Settings > Hooks** で、同梱のフックを確かめて承認する。承認するまでフックは動かない。版が上がったときも、もう一度の承認が要ることがある。

始めるには `$example:inspect` を選び、確かめたいプラグインの場所を伝える。

### 制限

- コマンドの入口は無い。配布前の検査は `$example:inspect` に頼む。
````

フックの無いプラグインでは、承認の段落を消す。

### 3.3 Copilot CLI

````markdown
```sh
copilot plugin marketplace add acme/plugins
copilot plugin install example@acme-copilot-plugins
```

導入の後、`/skills list` で読み込まれたスキルを確かめ、`/inspect` で始める。

### 制限

- 編集の前の自動の案内は無い。編集の後に `/inspect` を呼んで確かめる。
````

実機で確かめていないことも、確かめた版の番号も書かない。どちらも、ルートの README の表に出る。

### 3.4 標準版

```markdown
カタログには載せていない。このディレクトリを、Agent Plugins v1.0.0 に対応したクライアントに指定して読み込む。

### 制限

- 自動の通知は無い。編集の後に `inspect` を呼んで確かめる。
```

### 3.5 旧構成から切り替えたとき

経緯ではなく、利用者がすることとして書く。

| | 例 |
|---|---|
| 良い | 「2.x からの更新では、フックの承認をやり直す。前の版が保存した状態は引き継がれないので、必要な設定をもう一度行う。」 |
| 悪い | 「3.0 で配布形式を標準形式に変更したため、承認の仕組みが変わりました。」 |

## 4. Skill の README

1 画面で読める長さにする。導入手順は書かず、プラグインの README へリンクする。

- 何をする Skill か（1〜2 文）
- このドキュメントについて
- 依頼の例と、得られるもの
- 知っておくこと（書き込む場所、止まる場合）
- 動作要件（道具が要るとき）

評価例（`evals/`）は配布物に入らないので、リンクしない。

## 5. 直すとき

1. 正本の今の内容（`plugin.json`、`targets.json`、`skills/`、アダプター）を読み、README の記述と見比べる。
2. 使えなくなった機能の説明と、経緯の記述を消す。
3. `build` で配布物を作り直し、**配布先ごとの README を、差し込みの後の形で通して読む**。正本の側だけを読むと、見出しの重なりや、その配布先に無い機能の説明に気付けない。

## 6. よくある誤り

| 誤り | 起きること | 直し方 |
|---|---|---|
| 起動の書き方を `core/README.md` に書く | 別のホストで、使えない書き方が表示される | `readme.md` に移す |
| 動作要件を文章でも書く | 生成された表と食い違う | `adapter.json` の値を直し、文章は消す |
| 動作を確認した版を書く | 検査で不合格になる | 台帳に試験の結果を残し、ルートの README に出す |
| 「実機では未確認」と書く | 確かめた後に消すと、配布物の内容が変わり、確かめた結果が使えなくなる | 書かない。ルートの README の表に任せる |
| Claude Code だけのコマンドへ、`core/README.md` からリンクする | ほかの配布物でリンク切れになる | Claude Code の `readme.md` に移す |
| 差し込み位置を消す、行の途中に書く | 生成が止まる | 単独の行に戻す |
