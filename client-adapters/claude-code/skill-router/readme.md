```text
/plugin marketplace add dmajima/claude-plugins
/plugin install skill-router@dmajima-claude-plugins
```

導入の後、新しいセッションを開くと、索引が作られ、自動推薦が始まります。確かめるには、`/skill-router:router-rebuild` と `/skill-router:router-status` を続けて入力します。`stats` にスキルの件数が出れば、導入は終わりです。新しい版は `/plugin update` で取り込みます。セッションの開始時に自動で更新するには、`~/.claude/settings.json` の `extraKnownMarketplaces` で、このカタログに `"autoUpdate": true` を付けます。ほかのプラグインには依存しません。

### 手元に複製してから導入する

公開リポジトリへ直接つなげない環境や、版を固定したい場合は、リポジトリを複製し、その場所を登録します。

```sh
git clone https://github.com/dmajima/claude-plugins <複製先>
git -C <複製先> checkout <使うコミットかタグ>
```

```text
/plugin marketplace add <複製先の絶対パス>
/plugin install skill-router@dmajima-claude-plugins
```

2 行目の `checkout` は、版を固定するときだけ行います。

### コマンド

| コマンド | 用途 |
|---|---|
| `/skill-router:router-status` | 統計、直近の判定、スコアの分布、停止の状態を表示する |
| `/skill-router:router-status --clean` | 30 日を超えて更新のない履歴の、整理の候補を表示する |
| `/skill-router:router-rebuild` | 索引を手動で作り直す |
| `/skill-router:router-toggle [on・off・status]` | 自動推薦を再開・停止する。省くと状態を表示する |
| `/skill-router:router-embedding-cache` | 埋め込みキャッシュの統計を表示する |
| `/skill-router:router-embedding-cache --show <プラグイン名:スキル名>` | 1 つのスキルの詳細を表示する |
| `/skill-router:router-embedding-cache --clear` | 埋め込みキャッシュの、削除の候補を表示する |

スキルは `/skill-router:skill-router router-status` のように操作名を付けるか、`/skill-router:suggest-skill` で起動できます。

### 自動推薦

| いつ | 動くこと | 打ち切り |
|---|---|---|
| セッションの開始（`startup`・`resume`・`clear`） | 索引の作り直し。初回は、推薦に使う Python の環境も作る | 360 秒 |
| 入力の送信（`UserPromptSubmit`） | 合うスキルがあれば、名前・信頼度・起動の書き方を Claude に知らせる | 30 秒 |

どちらも、失敗してもセッションと入力を止めません。

### 保存先

| 記号 | 場所（上から順に、使える最初のもの） |
|---|---|
| `<base>` | 1. `CLAUDE_PLUGIN_DATA`（Claude Code が割り当てる、このプラグインのデータ領域） 2. 開いたリポジトリの `.claude/.local/plugins/skill-router/` 3. 設定フォルダの `.local/plugins/skill-router/` |
| `<venv-base>` | 上の 1 と 3 だけ。リポジトリの中は使わない |

`router-status` などの操作も、同じ場所を見ます。Claude Code は `CLAUDE_PLUGIN_DATA` をフックにだけ渡すので、操作は、自分の導入先から `<設定フォルダ>/plugins/data/skill-router-<カタログの名前>/` を求めます。カタログの名前に英数字・`-`・`_` 以外があるときと、`--plugin-dir` で試しているときは求められず、2 から探すので、フックと違う場所を見ることがあります。索引は、開いたフォルダごとに分かれます。操作は、作業ディレクトリからいちばん近いものを見て、どのフォルダの索引かを `router-status` の `project` に示します。

設定フォルダは `CLAUDE_CONFIG_DIR` で、無ければ `~/.claude` です。指定には絶対パスを使います。2 の途中にリンクがあると、そこを使わず 3 を使います。1 か 3 を使うときに、その途中にリンクがあると、推薦を休みます。停止の印（`disabled`）は、3 つの場所のどれか 1 つにあれば効きます。リポジトリの中の設定と停止の印は、設定フォルダを切り替えても使われます。

推薦の対象は、利用者とプロジェクトの設定で有効にしたプラグインのうち、導入の記録（`installed_plugins.json`）があるものです。

### 制限

- Windows では Git Bash が要ります。Git Bash の無い Windows は対象外です。
- Node.js 24 以上か、3.11 以上の Python が無いと、推薦は出ません。Node.js が理由のときは、セッションの開始のときに、そのことと直し方が画面に出ます。Python が理由のときは、`router-status` に出ます。2.x は Python 3.10 でも動いていたので、3.10 だけの端末では、3.11 以上を入れるまで推薦が止まります。
- 開いたフォルダの中に置かれた Node.js は使いません。利用者のホームに入れた Node.js（`~/.nvm` など）は、ホームを開いたときも使います。
- 自動推薦は、スキルの名前と説明文から採点します。このカタログのプラグインは評価例を同梱しないので、2.x で効いていた、評価例の言い回しによる加点はありません。説明文に無い言い方では、推薦が出にくくなります。
- 2.x のままでは、配布物の置き場が変わったカタログを `suggest-skill` で検索できません。3.0.0 以上に更新してください。
- 2.x で埋め込みを有効にしていた場合は、更新した後の最初のセッションで、依存を入れ直します。数分かかることがあります。前の環境は、入れ直す前に消します。依存を取得できない端末では、埋め込みなしの判定に替わります。
