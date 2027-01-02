# extension-toolkit

プラグイン・スキル・フック・役割定義・コマンドを、一組の正本から作り、Claude Code・Codex・GitHub Copilot CLI と標準版（Agent Plugins v1.0.0）へ配るための道具です。作成、検査、レビュー、掲載、旧構成からの移行までを扱います。

## このドキュメントについて

この README は、人が読むための説明です。エージェントは、実行のときにこの README を読まず、各スキルの `SKILL.md` と資料に従います。

## 導入手順

```sh
codex plugin marketplace add dmajima/claude-plugins
codex plugin add extension-toolkit@dmajima-codex-plugins
```

導入の後、作成先のリポジトリで新しいセッションを開き、`/hooks` で 4 つのフックの内容を確かめて承認します。承認するまで、下の通知は出ません。版が上がったときも、もう一度の承認が要ることがあります。

始めるには `$extension-toolkit:native-toolkit` を選び、作りたいものを伝えます。

公開リポジトリへ直接つなげない環境では、リポジトリを手元に複製し、その絶対パスを 1 行目の `dmajima/claude-plugins` の代わりに指定します。

### 自動の通知

| いつ | 知らせること | 宛先 |
|---|---|---|
| 拡張のファイルを編集する直前（`apply_patch`） | 対象の種類と件数、対応するスキル | モデル |
| commit の直前 | 版の上がっていないプラグインの件数 | モデル |
| 応答の終わり | 版の上げ忘れ | 利用者の画面 |

どれも実行を止めません。知らせる文には、パスやファイル名を含めません。

### 制限

- 2.x からの更新では、フックの承認をやり直します。Codex がこのプラグインに割り当てるデータ領域も変わりますが、このプラグインはその領域を使いません。
- 0.174.0 以前の Codex では、フックが警告なしに 0 件になります。
- Node.js 24 以上が見つからないと、通知は出ません。代わりに、セッションの始まりに、そのことと直し方が画面に出ます。
- 開いたフォルダの中に置かれた Node.js は使いません。利用者のホームに入れた Node.js（`~/.nvm` など）は、ホームを開いたときも使います。
- コマンドの入口はありません。旧構成からの移行は `$extension-toolkit:restructure-toolkit` を使います。

## 最初の使い方

例えば、次のように頼みます。

> 作者は Example、名前は demo、目的は仕様書の確認。プラグインの雛形をプレビューして。

作られるファイルの一覧が示されます。内容を確かめて「適用して」と答えると、正本と、配布先ごとの配布物ができます。カタログへの登録と公開は、それぞれ別に頼んだときだけ行います。

## スキル一覧

| 種別 | スキル | すること |
|---|---|---|
| `native` | `native-toolkit` | 正本から 4 つの配布先への生成と、全体の検査 |
| `plugin` | `plugin-toolkit` | プラグインの作成、公開する範囲と版の管理、手元の資産からの移管 |
| `skill` | `skill-toolkit` | スキルの作成と改修 |
| `hook` | `hook-toolkit` | フックの作成と改修、宛先に届いたことの確認 |
| `agent`・`team` | `agent-toolkit` | 役割定義とチームの作成 |
| `command` | `command-toolkit` | Claude Code のコマンドと、ほかのホストで同じ入口になるスキル |
| `readme` | `readme-toolkit` | README の作成と更新 |
| `license` | `mit-license-toolkit` | ライセンスと、第三者の資料の台帳 |
| `setup` | `environment-setup-toolkit` | 作業用の Python 環境の準備と撤去 |
| `marketplace` | `marketplace-toolkit` | 3 つのカタログへの登録と解除 |
| `publish` | `marketplace-publish` | 公開の判定、掲載の取り下げ、記録 |
| `restructure` | `restructure-toolkit` | 旧構成（`plugins/<名前>/`）からの移行 |
| `review` | `extension-review` | 作った担当とは別の立場でのレビュー |

## 動作要件

| 項目 | 内容 |
| --- | --- |
| 配布先 | Codex 版 |
| ホスト | Codex（CLI、desktop（手動導入）） 0.175.0 以上。機能上の下限で、この版での試験はしていない |
| 確かめた版 | マーケットプレイスの README に書く。下限との間の版は未確認 |
| OS | Windows、Linux（macOS は対象外。未実測） |
| Node.js | 24 以上。生成と検査、作業 ID と進捗、フックに使う。無いと、通知は出ない。確かめ方: `node --version` |
| Git | 2.26 以上。比較の基準の取得と、対象の確認に使う。確かめ方: `git --version` |
| Python | 3.11 以上。レビューの機械検査と、評価例の自動実行だけに使う。Bash 4 以上も要る。確かめ方: `python --version` |
| 依存するプラグイン | なし |

GitHub への PR の作成まで頼む場合は、GitHub への接続（GitHub CLI など）が要ります。無ければ、本文の案までを作ります。

## 作るもの

| 場所 | 内容 | 直してよいか |
|---|---|---|
| `sources/<名前>/` | 共通の正本。スキル、資料、スクリプト、公開する範囲 | 直す |
| `client-adapters/<対象>/<名前>/` | ホストごとの登録、表示、補足 | 直す |
| `distributions/<対象>/<名前>/` | 利用者に届く一式 | 直さない。正本から作り直す |
| `docs/releases/<名前>.json` | 試験・承認・掲載の台帳 | 操作が足す |

詳しくは [生成と検査の手順](references/native.md) と [置き場の決まり](references/policies/conventions-structure.md) を見てください。

## データの扱い

- 進捗と成果物は、対象のプロジェクトの `.agent/.local/work/` に置きます。ライセンスの情報は `.agent/.local/plugins/extension-toolkit/` に置きます。どちらも Git の管理の外に置くものなので、`.gitignore` に `/.agent/.local/` を足すかを、作業の始めに確かめます。
- 同じプロジェクトを別のホストで開くと、そのホストのモデルも `.agent/.local/` の進捗と成果物を読めます。機密のある案件では、使うホストを分けてください。
- 外部への送信はしません。Python の環境を作るときだけ、PyPI から、要約値を固定したパッケージを取得します。

## 拡張するとき

| 変えたいもの | 場所（正本の中） |
|---|---|
| 決まり | `references/policies/`。先に `references/architecture/` に決定を書く |
| 雛形 | `references/templates/` |
| 生成と検査 | `scripts/native/` |
| レビューの項目 | `skills/extension-review/references/checklists/` |
| 役割とチーム | `agents/`、`references/teams/` |

## 出典

生成と検査に使う Schema は、[Agent Plugins](https://github.com/agentplugins/agent-plugins-spec) v1.0.0 のものです（Apache License 2.0）。[出典の台帳](THIRD_PARTY_NOTICES.md)を同梱しています。

## ライセンス

[MIT License](LICENSE)
