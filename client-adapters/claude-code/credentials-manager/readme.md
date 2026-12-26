```text
/plugin marketplace add dmajima/claude-plugins
/plugin install credentials-manager@dmajima-claude-plugins
```

導入の後、「example-dev の登録をプレビューして」と頼みます。値を尋ねられず、保管先を変えない手順だけが示されれば、使える状態です。新しい版は `/plugin update` で取り込みます。セッションの開始時に自動で更新するには、`~/.claude/settings.json` の `extraKnownMarketplaces` で、このカタログに `"autoUpdate": true` を付けます。ほかのプラグインには依存しません。

### 手元に複製してから導入する

公開リポジトリへ直接つなげない環境や、版を固定したい場合は、リポジトリを複製し、その場所を登録します。

```sh
git clone https://github.com/dmajima/claude-plugins <複製先>
git -C <複製先> checkout <使うコミットかタグ>
```

```text
/plugin marketplace add <複製先の絶対パス>
/plugin install credentials-manager@dmajima-claude-plugins
```

2 行目の `checkout` は、版を固定するときだけ行います。

### コマンド

| コマンド | 用途 |
|---|---|
| `/credentials-manager:manage [list\|add\|update\|delete\|repair] [公開可能な別名]` | 既存の JSON 保管先の、一覧・追加・編集・削除・修復の手順。引数を省くと、操作を選べる |

引数に書くのは、操作と公開可能な別名だけです。引数で指定しても、対象と承認の確認は省きません。スキルは `/credentials-manager:local-vault` のように、それぞれ直接にも起動できます。

### 自動の通知

| いつ | 知らせること |
|---|---|
| セッションの開始 | 認証情報を自動で適用しないことと、規則のひな形の扱い |
| 入力を送ったとき | 秘密値の形をした文字列が、入力にあること |
| 道具を使う直前 | 外部への通信、認証情報のファイル、認証情報らしい環境変数の設定、秘密値の形をした文字列を、呼び出しが含むこと |

どれも Claude に知らせるだけで、実行を止めません。入力した文字列を消すこともできません。知らせる文には、値・パス・ファイル名を含めません。道具の前の知らせを Claude が読むのは、その道具が動いた後です。見つけるものと、見つけられないものは [検出する範囲](references/detection.md) にあります。

通知だけを止める設定はありません。`~/.claude/settings.json` の `disableAllHooks` を `true` にすると、ほかのフックも含めて止まります。プラグインごと止めるには、`/plugin` で無効にします。

### 規則のひな形

認証情報の扱い方を、規則のファイルとしていつも読ませることもできます。[ひな形](references/templates/rules/security/credentials-management.md) の内容を確かめてから、置く先に合わせて、次のどちらかを入力します。

```text
/credentials-manager:credentials-manager 規則のひな形を、利用者の設定に置いて
/credentials-manager:credentials-manager 規則のひな形を、このプロジェクトに置いて
```

1 行目は `~/.claude/rules/security/` に、2 行目はプロジェクトの `.claude/rules/security/` に置きます。頼まれずに置くことはなく、既にあるファイルは変えません。

### 制限

- Node.js 24 以上が無いと、通知は出ません。Node.js が全く無い場合は、出ていないことも知らされません。
- Node.js の入った場所が、開いたフォルダの中にあるときも、通知は出ず、出ていないことも知らされません。ホームを開いたときの、`~/.nvm` などに入れた Node.js が当たります。ホームが Git のリポジトリなら、その下の、リポジトリでないフォルダを開いたときも同じです。開いたフォルダに置かれたプログラムを動かさないためです。リポジトリのフォルダを開くか、ホームの外に入れた Node.js を `PATH` に足すと、通知が出ます。
