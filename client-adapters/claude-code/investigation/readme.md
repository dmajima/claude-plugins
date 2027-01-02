```text
/plugin marketplace add dmajima/claude-plugins
/plugin install investigation@dmajima-claude-plugins
```

導入の後、調べたいリポジトリで `/investigation:investigate 送料無料になる条件` と入力すると始まります。新しい版は `/plugin update` で取り込みます。セッションの開始時に自動で更新するには、`~/.claude/settings.json` の `extraKnownMarketplaces` で、このカタログに `"autoUpdate": true` を付けます。必須の依存プラグインはありません。

### 手元に複製してから導入する

公開リポジトリへ直接つなげない環境や、版を固定したい場合は、リポジトリを複製し、その場所を登録します。

```sh
git clone https://github.com/dmajima/claude-plugins <複製先>
git -C <複製先> checkout <使うコミットかタグ>
```

```text
/plugin marketplace add <複製先の絶対パス>
/plugin install investigation@dmajima-claude-plugins
```

2 行目の `checkout` は、版を固定するときだけ行います。

### コマンド

| コマンド | 用途 |
|---|---|
| `/investigation:investigate [調べたいこと] [depth=quick\|standard\|deep] [--non-interactive]` | 新しい調査と、過去の調査の再検証の入口。過去の調査は、作業 ID（例: `20260102_01_free-shipping`）だけでも指定できる |

スキルは `/investigation:orchestrator-investigation` と `/investigation:recheck-findings` でも起動できます。

ふだんは普通の言葉で始まります。始まらないことがあるのは、チケットの URL だけで頼むとき、「調べて、直して」と続けて頼むとき、プラグインを多く入れているときです。確実に始めるには、コマンドを使ってください。プラグインが多いと（このマーケットプレイスのものなら 8 個ほど）、使用回数の少ないスキルの説明文が、AI に渡る一覧から省かれます。`~/.claude/settings.json` に `"skillListingBudgetFraction": 0.02` を足すと、省かれにくくなります。

### デスクトップアプリで使う

ターミナルで入れたものが、デスクトップ版（ローカル）でもそのまま使えます。ターミナルを使わないなら、`extraKnownMarketplaces` の設定を書いてアプリを開き直し、入力欄の横の「+」の「Add plugins」で選びます。

```json
{ "extraKnownMarketplaces": { "dmajima-claude-plugins": {
  "source": { "source": "github", "repo": "dmajima/claude-plugins" }, "autoUpdate": true } } }
```

アプリは Node.js を同梱していません。[Node.js](https://nodejs.org/) を入れ、アプリを開き直してください。

### 調べるリポジトリに同梱する

プラグインを入れられない場所では、調べるリポジトリの `.claude/` に写して使えます。リポジトリのルートで、次を実行します。Windows では Git Bash で実行します。

```bash
to=.claude from=../claude-plugins/distributions/claude-code/investigation
git -C ../claude-plugins pull --ff-only || git clone --depth 1 https://github.com/dmajima/claude-plugins ../claude-plugins
mkdir -p "$to/references" && (cd "$from" && tar cf - agents scripts/*.mjs scripts/{ledger,_shared} skills/*/SKILL.md) | tar xf - -C "$to"
cp -r "$from"/references/{sources,templates,types} "$from"/references/[^CR]*.md "$from"/LICENSE "$to/references/"
```

始め方は `/orchestrator-investigation 送料無料になる条件` です（`investigation:` は付きません）。更新するときも同じ操作です。写し先に同じ名前のファイル（例: `references/report.md`、`scripts/fetch.mjs`）があると上書きされるので、コミットの前に `git status` と `git diff` で確かめてください。新しい版でなくなったファイルは残ります。`references/scripts/` と `references/hosts/` が残っていれば、消してかまいません。

### 対応する面の外で使うとき

[動作要件](#動作要件)にない面は、対応の対象外です。[Claude Code の説明書](https://code.claude.com/docs/en/plugins/install)によると、次の方法で読み込めます。

| 使う場所 | 読み込み方 | 違うところ |
|---|---|---|
| VS Code | ターミナルで入れたものが使われる | — |
| クラウド（Web、モバイル、デスクトップ版の Cloud） | [claude.ai のプラグインの画面](https://claude.ai/customize/plugins)で「Add」から `https://github.com/dmajima/claude-plugins` をマーケットプレイスに足し、`investigation` を入れる。次のセッションから使われる。端末に入れたものは届かない。同梱したものは、コミットして push すれば届く | 作業フォルダは後で消えるので、報告書のファイルを渡されるか、残し方を聞かれる。非公開のリポジトリは、セッションに接続されているものだけを読める |

### 制限

- Windows では Git Bash が要ります。Git Bash の無い Windows は対象外です。
- 担当の道具が制限されるのは、同梱の担当（`investigation:claim-refuter` など）を使うときです。代わりの担当を使うときは、依頼文での指示になります。
