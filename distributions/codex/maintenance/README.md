# maintenance

指定の Git リポジトリとの設定の同期と、完了した作業フォルダの整理候補の確認を行います。Claude Code 版と Codex 版では、導入済みプラグインの更新もできます。どの操作も、対象と変更の内容を先に示し、承認を得てから変更します。

## このドキュメントについて

これは人間向けのリファレンスです。エージェントは実行時にこの README を参照せず、各スキルの `SKILL.md` と参照資料に従います。

## 導入手順

```sh
codex plugin marketplace add dmajima/claude-plugins
codex plugin add maintenance@dmajima-codex-plugins
```

始めるには、`$maintenance:plugin-updater`・`$maintenance:sync-settings`・`$maintenance:cleanup-workspace` のどれかを選び、操作を続けて書きます。例えば `$maintenance:plugin-updater update-all --dry-run` で、更新の候補を確かめられます。

公開リポジトリへ直接つなげない環境では、リポジトリを手元に複製し、その絶対パスを 1 行目の `dmajima/claude-plugins` の代わりに指定します。

### プラグインの更新

「全プラグインの更新候補を確認して」なら `update-all --dry-run`、「このプロジェクトのプラグインだけ更新して」なら `update` を、`$maintenance:plugin-updater` に続けて書きます。`update` を使える条件は、下の「制限」にあります。

- 対象は、Codex に導入済みで、有効なプラグインだけです。Claude Code のプラグインの更新や、無効にしたプラグインの再有効化はしません。範囲を限定できないときは、全体の更新に広げずに止まります。
- 更新は公式の CLI（`codex`）で行うので、この命令を端末から使えることが要ります。アンインストール、履歴の巻き戻し、キャッシュの書き換えはしません。
- 更新で、新しいフックや MCP サーバーが加わることがあります。再起動の前に、更新したプラグインの内容を確かめてください。
- 前の版へ戻す操作はありません。戻すときは、配布元のリポジトリを手元に複製して前のコミットに切り替え、その場所をカタログとして登録し直します。

### 制限

- コマンドの入口はありません。上の 3 つのスキルに、操作を続けて書きます。
- 今のプロジェクトだけの更新（`update`）は、そのプロジェクトの `.agent/.local/` の中に、Codex の設定フォルダ（`CODEX_HOME`）を分けて置いている場合だけ使えます。設定フォルダは認証情報を含み得るので、Git の除外の設定に入っていなければ、尋ねずに止まります。分けて置いた設定フォルダを使うなら、全体の更新（`update-all`）でも同じです。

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
- Git 側の複製は、プロジェクトの作業フォルダに取得します。Git の外では取得しないので、自分で用意した複製の場所を指定してください。
- 書き換える前に、変更先のファイルを、ホストの設定の場所の `.local/plugins/maintenance/backup/` に退避します。
- 認証情報らしい名前のもの（`.env`、`.npmrc`、`.ssh`、鍵や証明書のファイルなど）は、同期しません。認証情報らしい内容や、信頼と認証の指定があると中止します。見つけられないものもあるので、送信の前に、内容を必ず確かめてください。
- 取得、手元への適用、Git への送信、PR の作成は、それぞれ別に承認を求めます。PR の作成には、ホストの連携か GitHub CLI を使います。詳しくは [設定同期の手順](references/portable-settings.md) にあります。

### 作業フォルダの整理

- 候補と、保護した理由を示すだけで、フォルダの削除や移動はしません。
- 候補になるのは、`progress.md` の最後の状態が「完了」で、指定の日数より古い作業だけです。進行中・保留・引き継ぎ待ち・競合中の作業と、状態の分からない作業は保護します。条件は [整理の手順](references/cleanup-preview.md) にあります。
- 保存した閾値は、使うように頼んだときだけ使います。頼まなければ、30 日、追加の保持 0 件、直近 5 分の保護で判定します。

### 書き込む場所

- 整理の閾値は、プロジェクトの `.agent/.local/cleanup-config.json` に置きます。設定の複製と進捗は `.agent/.local/work/<作業 ID>/` に置きます。
- `.agent/.local/` が Git の除外の設定に入っていなければ、`.gitignore` に足すかを尋ねます。断っても続けられます。
- 同じ作業ツリーを別のホストで開くと、`.agent/.local/` の内容は、そのホストのモデルにも読まれます。

## 動作要件

| 項目 | 内容 |
| --- | --- |
| 配布先 | Codex 版 |
| ホスト | Codex（CLI、desktop（手動導入）） 0.175.0 以上。機能上の下限で、この版での試験はしていない |
| 確かめた版 | マーケットプレイスの README に書く。下限との間の版は未確認 |
| OS | Windows、Linux（macOS は対象外。未実測） |
| Node.js | 24 以上。更新の計画と適用（`plugin-updater`）、設定の差分と適用（`sync-settings`）、整理の候補と閾値（`cleanup-workspace`）、作業 ID・進捗に使う。確かめ方: `node --version` |
| Git | 2.26 以上。設定の複製の取得と検査（`sync-settings`）、案件のルートと Git の除外の設定の確認（`cleanup-workspace` と、`plugin-updater` の案件だけの更新）、作業 ID・進捗に使う。確かめ方: `git --version` |
| 依存するプラグイン | なし |

## ライセンス

[MIT License](LICENSE)
