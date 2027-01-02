```sh
codex plugin marketplace add dmajima/claude-plugins
codex plugin add investigation@dmajima-codex-plugins
```

調べたいリポジトリで `$investigation:orchestrator-investigation` を選び、「送料無料になる条件を調べて」のように依頼します。過去の調査を確かめるときは、`$investigation:recheck-findings 20260102_01_free-shipping` のように作業 ID を添えます。

公開リポジトリへ直接つなげない環境では、リポジトリを手元に複製し、その絶対パスを 1 行目の `dmajima/claude-plugins` の代わりに指定します。更新するときは、複製先で `git pull` を実行し、2 行目をもう一度実行します。

### デスクトップアプリで使う

CLI で入れてから、アプリを開き直します。出てこなければ、アプリの「Plugins」で `dmajima-codex-plugins` を選びます。CLI を使わないなら、次の同梱にします。アプリは Node.js を同梱していません。[Node.js](https://nodejs.org/) を入れ、アプリを開き直してください。

### 調べるリポジトリに同梱する

プラグインを入れられない場所では、調べるリポジトリの `.agents/` に写して使えます。リポジトリのルートで、次を実行します。Windows では Git Bash で実行します。

```bash
to=.agents from=../claude-plugins/distributions/codex/investigation
git -C ../claude-plugins pull --ff-only || git clone --depth 1 https://github.com/dmajima/claude-plugins ../claude-plugins
mkdir -p "$to/references" && (cd "$from" && tar cf - agents scripts/*.mjs scripts/{ledger,_shared} skills/*/SKILL.md) | tar xf - -C "$to"
cp -r "$from"/references/{sources,templates,types} "$from"/references/[^CR]*.md "$from"/LICENSE "$to/references/"
```

始め方は `$orchestrator-investigation 送料無料になる条件` です（`investigation:` は付きません）。更新するときも同じ操作です。写し先に同じ名前のファイル（例: `references/report.md`、`scripts/fetch.mjs`）があると上書きされるので、コミットの前に `git status` と `git diff` で確かめてください。新しい版でなくなったファイルは残ります。`references/scripts/` と `references/hosts/` が残っていれば、消してかまいません。

### 対応する面の外で使うとき

クラウドと IDE 拡張は、対応の対象外です。[Codex の説明書](https://learn.chatgpt.com/docs/plugins)によると、端末に入れたプラグインは届きません。上の同梱をコミットして push すれば、リポジトリのスキルとして読み込まれます。コミットできないリポジトリをクラウドで調べるなら、自分の作業用のリポジトリに同梱し、調べる対象はアドレスで渡します。クラウドでは質問できないことがあり、置いた前提が報告に載ります。アドレスから調べるには、環境の設定で通信を許可しておきます。

### 制限

- コマンドの入口はありません。上の 2 つのスキルを使います。
- 反証などを行う 3 つの担当は登録されません。スキルが役割定義の本文を渡して起動します。道具の制限はかからず、依頼文での指示になります。
- アドレスから調べるときに、通信の許可を求められます。
