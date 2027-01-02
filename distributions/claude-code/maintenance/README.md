# maintenance

指定の Git リポジトリとの設定の同期と、完了した作業フォルダの整理候補の確認を行います。Claude Code 版と Codex 版では、導入済みプラグインの更新もできます。どの操作も、対象と変更の内容を先に示し、承認を得てから変更します。

## このドキュメントについて

これは人間向けのリファレンスです。エージェントは実行時にこの README を参照せず、各スキルの `SKILL.md` と参照資料に従います。

## 導入手順

```text
/plugin marketplace add dmajima/claude-plugins
/plugin install maintenance@dmajima-claude-plugins
```

導入の後、`/maintenance:update-all --dry-run` と入力すると、更新の候補を確かめられます。新しい版は `/plugin update` で取り込みます。セッションの開始時に自動で更新するには、`~/.claude/settings.json` の `extraKnownMarketplaces` で、このカタログに `"autoUpdate": true` を付けます。ほかのプラグインには依存しません。

### 手元に複製してから導入する

公開リポジトリへ直接つなげない環境や、版を固定したい場合は、リポジトリを複製し、その場所を登録します。

```sh
git clone https://github.com/dmajima/claude-plugins <複製先>
git -C <複製先> checkout <使うコミットかタグ>
```

```text
/plugin marketplace add <複製先の絶対パス>
/plugin install maintenance@dmajima-claude-plugins
```

2 行目の `checkout` は、版を固定するときだけ行います。

### コマンド

| コマンド | 用途 |
|---|---|
| `/maintenance:update [--dry-run]` | 今のプロジェクトの、プロジェクトとローカルの範囲のプラグインを更新する。Git のリポジトリの中で使う |
| `/maintenance:update-all [--dry-run]` | 登録済みのカタログと、全ての範囲・全てのプロジェクトの有効なプラグインを更新する |
| `/maintenance:sync-map-list [--show]` | 設定と Git の対応の一覧 |
| `/maintenance:sync-map-set`・`/maintenance:sync-map-delete` | 対応の登録と解除。解除しても、同期先のファイルは残る |
| `/maintenance:sync-pull`・`/maintenance:sync-push` | Git 側から手元への差分と、手元から Git 側の複製への差分。送信と PR は、別に承認を求める |
| `/maintenance:cleanup-config [--show]` | 整理の閾値の表示と変更 |

スキルは、`/maintenance:plugin-updater`・`/maintenance:sync-settings`・`/maintenance:cleanup-workspace` に、操作を続けて書いても起動できます。

### プラグインの更新

上のコマンドのほか、「全プラグインの更新候補を確認して」「このプロジェクトのプラグインだけ更新して」のように頼めます。

- 対象は、Claude Code に導入済みで、有効なプラグインだけです。Codex のプラグインの更新や、無効にしたプラグインの再有効化はしません。範囲を限定できないときは、全体の更新に広げずに止まります。Git の外では、今のプロジェクトだけの更新は使えないので、全体の更新（`update-all`）を使ってください。
- 更新は公式の CLI（`claude`）で行うので、この命令を端末から使えることが要ります。アンインストール、履歴の巻き戻し、キャッシュの書き換えはしません。
- 更新で、新しいフックや MCP サーバーが加わることがあります。再起動の前に、`claude plugin details <プラグイン>@<カタログ>` で、更新したプラグインの内容を確かめてください。
- 前の版へ戻す操作はありません。戻すときは、配布元のリポジトリを手元に複製して前のコミットに切り替え、その場所をカタログとして登録し直します。

### 旧配置の設定

`~/.claude/.local/plugins/maintenance/` にある旧配置の対応、整理設定、複製、退避は、自動で移したり消したりしません。整理の閾値は、`/maintenance:cleanup-config` で、プロジェクトごとに設定し直します。設定の同期を初めて使うときは、対応を登録し直し、リポジトリの中の配置が違うこと（`claude/global/` か `claude/project/` の下）を、プレビューで確かめてください。

## 使い方

| 頼むこと | 使うスキル | 続けて書く操作 |
|---|---|---|
| 「設定の同期先を登録して」「同期マップを確認して」「登録を外して」 | `sync-settings` | `sync-map-set`・`sync-map-list`・`sync-map-delete` |
| 「Git にある設定との差分を見せて」 | `sync-settings` | `sync-pull --scope global --dry-run` |
| 「手元の設定を Git 側へ反映する準備をして」 | `sync-settings` | `sync-push --scope global --dry-run` |
| 「90 日より古い完了タスクを確認し、最新 3 件は残して」 | `cleanup-workspace` | なし |
| 「整理の閾値を見せて」 | `cleanup-workspace` | `cleanup-config --show` |

起動の書き方は、上の導入手順にあります。例えば、同期先の登録は次のように指定します。

```text
sync-map-set --scope global --repo https://example.invalid/team/settings --targets skills,rules
```

## 知っておくこと

### 設定の同期

- 対象は、Claude Code か Codex の、明示した設定だけです。格納先は、ホストごと、全体とプロジェクトごとに分かれます。
- Git 側の複製は、プロジェクトの作業フォルダに取得します。ホストの設定の場所そのものか、その中のリポジトリで頼んだときは、そこには置けないので、置く場所を尋ねます。自分で用意した複製も使えます。複製には、取得元のファイルが全部入ります。同期では外す認証情報のファイルや、対象でないファイルも含みます。自動では消さないので、送っていない変更が無ければ、消してください。
- 書き換える前に、変更先のファイルを、ホストの設定の場所の `.local/plugins/maintenance/backup/` に退避します。
- 認証情報らしい名前のもの（`.env`、`.npmrc`、`.ssh`、鍵や証明書のファイルなど）は、同期しません。認証情報らしい内容や、信頼と認証の指定があると中止します。見つけられないものもあるので、送信の前に、内容を必ず確かめてください。
- 取得、手元への適用、Git への送信、PR の作成は、それぞれ別に承認を求めます。PR の作成には、ホストの連携か GitHub CLI を使います。詳しくは [設定同期の手順](references/portable-settings.md) にあります。

### 作業フォルダの整理

- 候補と、保護した理由を示すだけで、フォルダの削除や移動はしません。
- 候補になるのは、`progress.md` の最後の状態が「完了」で、指定の日数より古い作業だけです。進行中・保留・引き継ぎ待ち・競合中の作業と、状態の分からない作業は保護します。条件は [整理の手順](references/cleanup-preview.md) にあります。
- 保存した閾値は、使うように頼んだときだけ使います。頼まなければ、30 日、追加の保持 0 件、直近 5 分の保護で判定します。

### Git の外などで使うとき

Git の外（ホームなど）、コミットの無いリポジトリ、ブランチの上にいない状態（detached HEAD）でも使えます。作業 ID と進捗が残らないので、中断したところからの再開と、別の会話・ホスト・担当への引き継ぎはできません。

- 設定の同期で Git 側の複製が要るときは、リポジトリの中なら、`.agent/.local/work/` の下に `no-id-…` という名前のフォルダを作り、その中に取得します（ホストの設定の場所そのものか、その中のリポジトリでは、置く場所を尋ねます）。このフォルダは残り、整理の候補にも出ないので、要らなくなったら手で消してください。
- Git の外では、複製を置く場所を尋ねます。Git の管理下にないフォルダか、自分で用意した複製の場所を指定してください。認証情報や個人の設定が入り得るので、共有のフォルダ、クラウドと同期するフォルダ、ほかの利用者が読めるフォルダは避けてください。プロジェクトの設定を同期するときは、そのプロジェクトの外か、そのプロジェクトの `.agent/.local/work/` の下を指定してください。ホストの設定の場所の中は使えません。
- 上書きや削除の前の控えは、どこで使っても、ホストの設定の場所に残ります。戻すときは、最後の返事にある、対象のフォルダ、控えの場所、足したファイルの一覧も使うので、返事を残しておいてください。
- Node.js 24 以上が無い環境では、どの機能も使えません。

### 書き込む場所

- 整理の閾値は、プロジェクトの `.agent/.local/cleanup-config.json` に置きます。設定の複製と進捗は `.agent/.local/work/<作業 ID>/` に置きます（作業 ID を採れない場所では、上のとおり）。
- `.agent/.local/` が Git の除外の設定に入っていなければ、`.gitignore` に足すかを尋ねます。断っても続けられます。作業 ID を採れないリポジトリで設定を同期するときは、尋ねずに、複製が未追跡のファイルとして見えることをお知らせします。
- 同じ作業ツリーを別のホストで開くと、`.agent/.local/` の内容は、そのホストのモデルにも読まれます。

## 動作要件

| 項目 | 内容 |
| --- | --- |
| 配布先 | Claude Code 版 |
| ホスト | Claude Code（端末、デスクトップアプリ） 2.1.295 以上。機能上の下限で、この版での試験はしていない |
| 確かめた版 | マーケットプレイスの README に書く。下限との間の版は未確認 |
| 前提 | Windows では Git Bash が要る。Git Bash の無い Windows は対象外 |
| OS | Windows、Linux（macOS は対象外。未実測） |
| Node.js | 24 以上。導入済みプラグインの設定の読み取り（`plugin-updater`）、設定の差分と適用（`sync-settings`）、整理の候補と閾値（`cleanup-workspace`）、作業 ID・進捗に使う。確かめ方: `node --version` |
| Git | 2.26 以上。設定の複製の取得と検査（`sync-settings`）、案件のルートと Git の除外の設定の確認（`cleanup-workspace`・`plugin-updater`）、作業 ID・進捗に使う。確かめ方: `git --version` |
| 依存するプラグイン | なし |

## ライセンス

[MIT License](LICENSE)
