```text
/plugin marketplace add dmajima/claude-plugins
/plugin install anaguma@dmajima-claude-plugins
```

ほかのプラグインには依存しません。始め方は「最短の手順」にあります。

### 手元に複製してから導入する

公開リポジトリへ直接つなげない環境や、版を固定したい場合は、リポジトリを複製し、その場所を登録します。

```sh
git clone https://github.com/dmajima/claude-plugins <複製先>
git -C <複製先> checkout <使うコミットの SHA>
```

```text
/plugin marketplace add <複製先の絶対パス>
/plugin install anaguma@dmajima-claude-plugins
```

2 行目の `checkout` は、版を固定するときだけ行います。複製先は、絶対パスか、`./`・`../` で始まるパスで書きます（「名前/名前」の形の相対パスは、GitHub のリポジトリとして読まれます）。この入れ方では、セッションは複製の場所からプラグインを読みます。複製で前の版のコミットを `checkout` すると、次のセッションの始まりからその版になります（版を戻すときの、いちばん確かな形。版ごとのコミットの探し方と手順は [障害時の手順の 9 章](references/ops/incident.md)）。

### 自動で更新する

`~/.claude/settings.json` の `extraKnownMarketplaces` で、このカタログに `"autoUpdate": true` を付けると、セッションが始まった後に、背景でカタログを新しくし、入れたプラグインを更新します。新しい版は、`/reload-plugins` の後か、次の起動から使われます。

```json
{
  "extraKnownMarketplaces": {
    "dmajima-claude-plugins": {
      "source": { "source": "github", "repo": "dmajima/claude-plugins" },
      "autoUpdate": true
    }
  }
}
```

自動で更新しないときは、`/plugin update` か、端末の `claude plugin update anaguma@dmajima-claude-plugins` で取り込みます。

- 顧客の環境を診断するときは、自動で更新せず、審査した版に固定してください（次の「版を固定する」か、手元の複製の `checkout`）。更新で通信や保存の挙動が変わると、承諾書の前提が変わることがあります。
- 診断の最中（診断を始めてから、そのセッションを終えるまで）は、更新と `/reload-plugins` をしないでください。自動の更新が有効なときは、診断の最中に別のセッションを始めると、その開始のときに更新が走ることがあります。診断の間は別のセッションを始めないか、先に自動の更新を切っておきます。版が混ざると、古い版は新しい版が書いた制御面の記録（診断区間の印・封印など）を壊れた記録として扱って止める側に倒れ、診断を続けられなくなります。

### 版を固定する

カタログを、公開したコミットの SHA に固定して追加すると、このプラグインの版も固定されます。同じカタログのほかのプラグインも、同じ版に固定されます。版ごとのタグは付けていないので、使う版のコミットは [障害時の手順の 9 章](references/ops/incident.md) の命令か、GitHub の `distributions/claude-code/anaguma/` の履歴で確かめます。

```text
/plugin marketplace add dmajima/claude-plugins#<コミットの SHA>
```

設定で固定するときは、`source` に `ref` を足します（端末の `claude plugin marketplace add` では、`dmajima/claude-plugins@<コミットの SHA>` の形も使えます）。

```json
{
  "extraKnownMarketplaces": {
    "dmajima-claude-plugins": {
      "source": { "source": "github", "repo": "dmajima/claude-plugins", "ref": "<コミットの SHA>" }
    }
  }
}
```

- `ref` に書けるのは、枝・タグ・コミットの完全な SHA（小文字の 40 桁。枝かタグに含まれるコミット）です。枝かタグのときは、更新と自動の更新が、その ref の最新のコミットに追従します。コミットの SHA のときは、更新でも動きません（Claude Code 2.1.324 より前の版は、SHA で固定したカタログを読めません）。
- 固定しないときは、リポジトリの既定の枝（main）を追います。手元の写しは、プラグインの版の番号が変わるまで新しくなりません。
- 前の版に戻す、自動の更新を止める、プラグインを無効にする手順は、[障害時の手順の 9 章](references/ops/incident.md) にあります。

### Claude Desktop で入れる

- Customize > Plugins で、カタログ（GitHub の `dmajima/claude-plugins`）を追加するか、プラグインのフォルダか .zip をアップロードします。Code の面のプロンプト欄の「+」の Add plugins からも入れられます。
- アップロードしたプラグインは `~/.claude/plugins/synced/` の下に同期され、CLI のセッションでも有効になります。CLI でも入れていて「anaguma が 2 つ有効です」と出たら、どちらか片方だけを有効にしてください。
- Windows の Code の面でも、Git for Windows（Git Bash）が要ります。無いと、bb.sh を起動できない旨の固定文を出して止まります。
- Code の面でも、作業領域を開いた新しい会話で、同じコマンドを使います。対話の印（CLAUDE_CODE_SESSION_ATTENDED）が無いときは、対話か非対話かを、最初の質問への回答で決めます（[limits.md](references/ops/limits.md) の 5 章）。

### 使える面

| 面 | 扱い |
|---|---|
| Claude Code の CLI | 使えます |
| Claude Desktop の Code の面（Local のセッション） | 使えます（CLI と同じ手順、同じ保存先） |
| Cowork・チャット・クラウドのセッション・IDE の拡張・Code の面の SSH と WSL のセッション・シェルの道具の無い面 | 使えません。診断を始めずに止まるか、プラグインを読み込めません（[env-guide.md](references/ops/env-guide.md) の 2.6） |

### コマンド

```text
/anaguma:audit target="<対象の絶対パス>" [areas=static,deps,config | scope-only | report-only] [--non-interactive]
/anaguma:retest target="<対象の絶対パス>" [<指摘 ID> | ids=<ID,...> | report=<報告 ID>] [--non-interactive]
/anaguma:check-refs
```

| コマンド | 用途 |
|---|---|
| `/anaguma:audit` | 診断一式。報告書まで作ります |
| `/anaguma:retest` | 修正した後の再確認 |
| `/anaguma:check-refs` | 参照資料の鮮度の点検（メンテナ向け。引数なし） |

| 引数 | 意味 |
|---|---|
| `target=` | 対象のフォルダの絶対パス。省略すると作業ディレクトリの Git のルートが対象になります（推奨は指定） |
| `areas=` | audit の診断の種類を絞ります（static・deps・config。省略は全部） |
| `scope-only` | 範囲と承諾の登録と見直しだけを行います |
| `report-only` | 診断をせずに、指摘台帳の今の状態から報告書を作り直します |
| 指摘 ID・`ids=`・`report=` | retest の対象。省略すると、最新の報告の未解消の指摘から選びます。指摘 ID（`BB-…`）は、該当箇所の「判定の根拠」にあります（HTML と詳細で同じ）。報告 ID はその報告書を作った実行の ID（`r20261224T010203Z-1a2b3c4d` の形）で、HTML の表紙の「実行 ID」と、要約・詳細の初めの行にあります。HTML の各指摘の「修正後の確認方法」には、そのまま使える再確認の命令があります |
| `--non-interactive` | 質問を出しません。audit は承認の記録つきの範囲があるときだけ静的・設定・依存を行い、retest は静的の再検査だけを行います |

- 入力欄に出る引数の案内（argument-hint）は、上の形と同じ引数・同じ値を同じ並びで示します。
- コマンドが複数の引数を受けるのは、対象のパスと診断の種類（retest は対象の指摘）を、質問を出さない非対話（CI）でも渡せるようにするためです。引数の検証はスクリプトが行います。
- retest で別の対象の指摘 ID・報告 ID を併せると、引数の誤りとして止まります。未知の引数も黙って捨てずに止まり、有効な引数の一覧を示します。
- コマンドは、モデルからは起動しません。8 つのスキルは内部用で、コマンドか、anaguma の名前を出した依頼から起動します。

### 動作確認（自己試験）

プラグインのルートで次を実行すると、単体・結合の試験と、配布物の検査と、フックの試験を、順序を変えた 2 回で並列に回します（Windows で 20 分以上、Linux で数分から 10 分ほどかかります。1 回の上限は 60 分で、端末がとても混んでいると時間切れの失敗になるので、ほかの重い処理を止めてから動かします）。カタログから入れたときのルートは `~/.claude/plugins/cache/dmajima-claude-plugins/anaguma/<版>/` です。

```bash
bash scripts/entry/bb.sh selftest
```

結果は 1 行の JSON（件数・所要時間・未実施の試験の ID と理由・python と Claude Code の版）で、終了コード 0 が全件成功です。失敗したときは、試験の出力（`tmp/test_hooks.out`・`tmp/run_all.err`）を作業フォルダ（`~/.claude/.local/plugins/anaguma/work/<実行 ID>/`）に残し、場所を表示します。確かめた後に消してください。Windows では、シンボリックリンク・FIFO・POSIX の権限を作れない試験が「未実施（環境）」になります。

診断の開始と同じく、Python の仮想環境が有効な端末、PATH に空・相対の項目か仮想環境の中の項目がある端末、Node.js 24 以上を起動できない端末では、作業フォルダを作る前に終了コード 13 で止まります。仮想環境を無効にした（conda の base なら `conda deactivate` した）端末から実行してください。
