# credentials-manager

認証情報の登録・変更・有無の確認の手順を案内します。実値は本人が非公開の端末で扱い、エージェントには渡しません。

## このドキュメントについて

これは人間向けのリファレンスです。エージェントは実行時にこの README を参照せず、各スキルの `SKILL.md` と参照資料に従います。

## 導入手順

```sh
codex plugin marketplace add dmajima/claude-plugins
codex plugin add credentials-manager@dmajima-codex-plugins
```

導入の後、新しいセッションを開き、`/hooks` で 3 つのフックの内容を確かめて承認します。承認するまで、下の通知は出ません。版が上がったときも、もう一度の承認が要ることがあります。

始めるには、次のどれかを選びます。

| したいこと | 選ぶスキル |
|---|---|
| OS の保管先の操作をプレビューする | `$credentials-manager:local-vault` |
| 登録の有無を確認する | `$credentials-manager:credentials-reader` |
| 登録・更新・削除の手順を見る | `$credentials-manager:credentials-manager` |
| 既存の JSON 保管先の操作を選ぶ | `$credentials-manager:credentials-manager manage` |

公開リポジトリへ直接つなげない環境では、リポジトリを手元に複製し、その絶対パスを 1 行目の `dmajima/claude-plugins` の代わりに指定します。

### 自動の通知

| いつ | 知らせること |
|---|---|
| セッションの開始 | 認証情報の実値を扱わないことと、使うスキル |
| 入力を送ったとき | 秘密値の形をした文字列が、入力にあること |
| 道具を使う直前（`Bash`・`apply_patch`・MCP・`WebFetch`・`WebSearch`） | 外部への通信、認証情報のファイル、認証情報らしい環境変数の設定、秘密値の形をした文字列を、呼び出しが含むこと |

どれもモデルに知らせるだけで、実行を止めません。入力した文字列を消すこともできません。知らせる文には、値・パス・ファイル名を含めません。見つけるものと、見つけられないものは [検出する範囲](references/detection.md) にあります。

### 制限

- 3.x からの更新では、フックの承認をやり直します。Codex がこのプラグインに割り当てるデータ領域も変わりますが、このプラグインはその領域を使いません。
- 0.174.0 以前の Codex では、フックが警告なしに 0 件になります。
- Node.js 24 以上が無いと、通知は出ません。Node.js が全く無い場合は、出ていないことも知らされません。
- Node.js の入った場所が、開いたフォルダの中にあるときも、通知は出ず、出ていないことも知らされません。ホームを開いたときの、`~/.nvm` などに入れた Node.js が当たります。ホームが Git のリポジトリなら、その下の、リポジトリでないフォルダを開いたときも同じです。開いたフォルダに置かれたプログラムを動かさないためです。リポジトリのフォルダを開くか、ホームの外に入れた Node.js を `PATH` に足すと、通知が出ます。
- Windows では、道具を使う直前の通知のために、対象の道具を使うたびに 1 秒ほどかかります。混んでいる端末では、もっとかかることがあります。
- Codex の側で行う検索と、MCP アプリからの直接の呼び出しは、フックを通らないので、知らせません。
- コマンドの入口はありません。上のスキルを使います。

## 使い方

次のように頼みます。操作の名前と、公開しても困らない短い別名だけを伝え、値は書かないでください。

| 依頼の例 | 使うスキル | 動作 |
|---|---|---|
| 「example-dev の登録をプレビューして」 | `local-vault` | OS の保管先に登録する手順を示します。登録は行いません |
| 「example-dev が登録済みか確認する手順を教えて」 | `credentials-reader` | OS の保管先で有無を確認する手順を示します。プレビューでは有無を判定しません |
| 「example-dev の認証情報を更新したい」 | `credentials-manager` | 更新の手順を示します。登録・削除も同じです |
| 「既存の JSON 保管先の、プロジェクト範囲で example-dev を更新する手順を教えて」 | `credentials-manager` | 識別名と変更範囲を確認し、本人が非公開端末で行う手順を案内します |

実際の登録・更新・削除・確認は、示された手順に従って、本人が自分の端末で行います。手順の全体は [OS の保管先の操作](references/local-vault.md) にあります。

## できること

| スキル | 内容 |
|---|---|
| `local-vault` | ホスト別の OS の保管先を使う操作のプレビュー |
| `credentials-reader` | 指定名の有無、開示許可済みの別名の一覧、送信先の確認の手順 |
| `credentials-manager` | 追加（save）・編集（update）・削除（delete）・修復（repair）の手順。修復は、既存の JSON だけ |

3 つのスキルは、同じ OS の保管先のプレビューを使います。保管先は、Windows の資格情報マネージャーか、Linux の Secret Service です。登録内容と承認を、領域（`codex` 用と `claude` 用）ごとに分けるので、もう一方の領域の登録は見えません。

### 既存の JSON 保管先

Claude Code 用に作成した JSON のファイルがある場合は、保管先・範囲・操作をはっきり指定したときだけ、[参照](skills/credentials-reader/references/claude-store.md) と [管理](skills/credentials-manager/references/claude-store.md) の手順を使えます。どのホストからでも、同じ保管先を扱います。

| 範囲 | 対象 |
|---|---|
| プロジェクト | `<repo_root>/.claude/.local/plugins/credentials-manager/credentials.json` |
| ユーザー | `~/.claude/.local/plugins/credentials-manager/credentials.json` |

指定された範囲だけを扱います。別の範囲への切り替えや、OS の保管先との移行は行いません。

## 知っておくこと

- 実値やその断片を、チャット・コマンドの引数・ログに含めないでください。値を受け取った場合は、復唱・保存・引き継ぎをせずに止まります。
- 認証情報の一覧や値の表示、URL への自動の適用はしません。「この URL の内容を取得して」と頼んでも、認証情報を探したり付けたりしません。
- 既存の JSON は平文です。本番用の秘密には使わず、ファイルや退避先を Git に登録しないでください。リポジトリの中では、保管先と退避先が Git の除外の対象で、`.claude/.local/` が追跡されていないことを確認できなければ、保管先を開かずに止まります。
- 既存の JSON の識別名や送信先が曖昧なら止まります。1 件だけ完全に一致しても、自動では適用しません。非対話のときと、承認を確認できないときは、処理を進めません。
- 作業の記録（進捗）に残すのは、「プレビュー済み」「本人確認待ち」などの工程だけです。同じ作業ツリーを別のホストで開くと、`.agent/.local/` の内容は、そのホストのモデルにも読まれます。
- 外部への送信はしません。本人の操作のための Python の環境を作るときだけ、版と SHA-256 を固定したパッケージを PyPI から取得します。プレビューだけなら、取得しません。

詳しくは [参照時の制約](skills/credentials-reader/references/security.md) と [管理時の制約](skills/credentials-manager/references/security.md) にあります。

## 動作要件

| 項目 | 内容 |
| --- | --- |
| 配布先 | Codex 版 |
| ホスト | Codex（CLI、desktop（手動導入）） 0.175.0 以上。機能上の下限で、この版での試験はしていない |
| 確かめた版 | マーケットプレイスの README に書く。下限との間の版は未確認 |
| OS | Windows、Linux（macOS は対象外。未実測） |
| Node.js | 24 以上。自動の通知、作業 ID・進捗、作業用の Python の環境の準備に使う。無いと、通知は出ない。確かめ方: `node --version` |
| Git | 2.26 以上。作業 ID・進捗と、作業用の Python の環境や既存 JSON の保管先が Git に入らないことの確認に使う。確かめ方: `git --version` |
| Bash | 4 以上。Linux での自動の通知の起動と、作業用の Python の環境の準備に使う。Windows では Git Bash。確かめ方: `bash --version` |
| Python | 3.11 以上。OS の保管先の操作のプレビューと、本人が端末で行う実際の操作（local_vault.py）だけに使う。確かめ方: `python --version` |
| 依存するプラグイン | なし |

OS の保管先を本人が操作するときは、Windows の資格情報マネージャーか、Linux のデスクトップの Secret Service も要ります。既存の JSON を使うときは、値を安全に扱える管理の機能を、本人が用意します。このプラグインには含まれません。

## 直し方

正本は、[配布元のリポジトリ](https://github.com/dmajima/claude-plugins) の `sources/credentials-manager/core/` にあります。下のパスは、その中の場所です。直したら、配布物を作り直します。

| 変えたいもの | 場所 |
|---|---|
| 検出する秘密値の形 | `scripts/hooks/secrets.mjs` |
| 検出するファイル | `scripts/hooks/files.mjs` |
| 検出する命令と道具 | `scripts/hooks/tool-check.mjs`。道具を増やすときは、フックの登録の `matcher` も直します |
| 知らせる語句 | `scripts/hooks/result.mjs`。開始時の文は `scripts/hooks/start-notice.mjs` |
| 検出の範囲の説明 | `references/detection.md` と、`references/templates/rules/security/credentials-management.md` の 1.2・1.3 節 |

検出の試験は、リポジトリの `tests/v100/plugins/credentials-manager/` にあります。道具の表と `matcher` と説明が合っていることと、大きな入力で遅くならないことも確かめます。

## ライセンス

[MIT License](LICENSE)
