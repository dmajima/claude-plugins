# extension-toolkit

プラグイン・スキル・フック・役割定義・コマンドを、一組の正本から作り、Claude Code・Codex・GitHub Copilot CLI と標準版（Agent Plugins v1.0.0）へ配るための道具です。作成、検査、レビュー、掲載、旧構成からの移行までを扱います。

## このドキュメントについて

この README は、人が読むための説明です。エージェントは、実行のときにこの README を読まず、各スキルの `SKILL.md` と資料に従います。

## 導入手順

```sh
copilot plugin marketplace add dmajima/claude-plugins
copilot plugin install extension-toolkit@dmajima-copilot-plugins
```

導入の後、`/skills list` で読み込まれたスキルを確かめ、`/native-toolkit` から始めます。

### 制限

- 編集・commit・応答の終わりの自動の通知はありません。commit の前と作業の終わりに、手動で検査します。
- 以前に、Claude Code 用のカタログからこのリポジトリを登録していた場合は、カタログの名前が変わるので、登録し直します。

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
| 配布先 | Copilot CLI 版 |
| ホスト | GitHub Copilot CLI（CLI） 1.0.129 以上。機能上の下限で、この版での試験はしていない |
| 確かめた版 | マーケットプレイスの README に書く。下限との間の版は未確認 |
| OS | Windows、Linux（macOS は対象外。未実測） |
| Node.js | 24 以上。生成と検査、作業 ID と進捗に使う。確かめ方: `node --version` |
| Git | 2.26 以上。比較の基準の取得と、対象の確認に使う。確かめ方: `git --version` |
| Python | 3.11 以上。レビューの機械検査と、評価例の自動実行だけに使う。Bash 4 以上も要る。確かめ方: `python --version` |
| 依存するプラグイン | なし |

この配布先で使えない機能:

| 機能 | 理由 |
| --- | --- |
| フック `start-check` | 確かめる相手の通知を登録していない |
| フック `edit-advice` | 未実測。通知が届くことを実機で確かめるまで登録しない。同じ検査を手動で行う |
| フック `commit-check` | 未実測。通知が届くことを実機で確かめるまで登録しない。同じ検査を手動で行う |
| フック `stop-check` | 未実測。通知が届くことを実機で確かめるまで登録しない。同じ検査を手動で行う |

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
