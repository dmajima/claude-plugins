```text
/plugin marketplace add dmajima/claude-plugins
/plugin install project-harness@dmajima-claude-plugins
```

導入の後、対象のプロジェクトで新しいセッションを開きます。コードのあるプロジェクトでは `/project-harness:init`、これから作るプロジェクトでは `/project-harness:define` と入力すると始まります。新しい版は `/plugin update` で取り込みます。セッションの開始時に自動で更新するには、`~/.claude/settings.json` の `extraKnownMarketplaces` で、このカタログに `"autoUpdate": true` を付けます。ほかのプラグインには依存しません。

### 手元に複製してから導入する

公開リポジトリへ直接つなげない環境や、版を固定したい場合は、リポジトリを複製し、その場所を登録します。

```sh
git clone https://github.com/dmajima/claude-plugins <複製先>
git -C <複製先> checkout <使うコミットかタグ>
```

```text
/plugin marketplace add <複製先の絶対パス>
/plugin install project-harness@dmajima-claude-plugins
```

2 行目の `checkout` は、版を固定するときだけ行います。

### コマンド

| コマンド | 用途 |
|---|---|
| `/project-harness:init [対象パス] [--non-interactive]` | コードを解析してハーネスを作る（`harness-init`） |
| `/project-harness:define [対象パス] [資料パス...] [--non-interactive]` | 要件定義と仕様から先に作る（`harness-define`） |
| `/project-harness:update [--full] [--non-interactive]` | コードの変更を文書へ反映する（`harness-update`）。`--full` は全量監査 |

スキルは `/project-harness:<スキル名>` でも起動できます。組み込みの `/init` は、ルートの `CLAUDE.md` を作る別の機能です。`/project-harness:init` は `.agent/` に文書を作り、ルートの `CLAUDE.md` には `@.agent/project.md` の行を足すだけで、既存の記述を消しません。

### 自動の通知

セッションの開始と再開のときに、最後の同期からの製品の変更が閾値に達していると、`harness-update` を勧める文を Claude に渡します。利用者の画面には出ません。文に入るのは閾値の数だけです。止めたいときは、`.sync-state.json` の `threshold_commits` を十分大きい値にします。
ハーネスのないプロジェクトでは、Git も起動せずに終わります。ハーネスのあるプロジェクトでは、開いただけで利用者の Git が動き、そのプロジェクトの Git の設定（`.git/config`）を読みます。設定は、ほかの場所を読ませることができるので、他人から `.git` ごと受け取ったプロジェクトは、開く前に `.git/config` を確かめてください。
履歴が極端に大きい案件では、12 秒で打ち切り、何も出しません。出なかった理由は、`claude --debug` で起動すると `[project-harness:sync-notice] not checked: <理由コード>` の行で分かります。

### 撮影環境を権限の設定で守る

撮影は、同梱の `run_via_job.sh` だけが起動します。撮影環境の Python やブラウザをエージェントが直接実行しないように、設定で拒否することもできます。次は一例です。`cd` してから相対パスで実行する場合などは防げません。

```json
{
  "permissions": {
    "deny": [
      "Bash(*design-bridge*capture*.venv*)",
      "Bash(*design-bridge*capture*ms-playwright*)",
      "PowerShell(*design-bridge*capture*.venv*)",
      "PowerShell(*design-bridge*capture*ms-playwright*)"
    ]
  }
}
```

### `design-bridge` を取り除く

独立したプラグイン `design-bridge` を入れていた場合は、次の順に取り除きます。3 つのスキルは `/project-harness:local-design`・`/project-harness:bridge-mock`・`/project-harness:mock-capture` で使えます。

1. `claude plugin list` で、今の版を控えます。案件の `.agent/references/` はコミットしておきます。
2. `project-harness` を導入するか更新し、新しいセッションで上の 3 つが起動できることを確かめます。
3. `/plugin uninstall design-bridge@dmajima-claude-plugins` で取り除きます。案件の範囲に入れていた場合は、`claude plugin uninstall design-bridge@dmajima-claude-plugins --scope project` を使います（共有の `.claude/settings.json` が変わります）。取り除くまでは、読み込まれず、プラグインの一覧に「マーケットプレイスにない」というエラーが出ます。
4. `CLAUDE.md`・`AGENTS.md`・手順書・権限の設定に `design-bridge:` で始まるスキルの名前があれば、`project-harness:` に直します。撮影環境を拒否する設定の `design-bridge` は、置き場所の名前なので、そのままにします。
5. ハーネスのある案件で画面も管理したい場合だけ、「画面を登録して」と頼みます。登録すると、更新していない人とホストでは検査が止まるので、全員が 1〜4 を済ませてから行います。

### 前の版に戻す

1. 自動更新を使っている場合は `autoUpdate` を `false` にし、画面の登録のあとに加えた変更を確かめます。
2. 画面を登録した案件で 3.x までの版に戻すなら、登録のコミットを取り消すか、`.sync-state.json` の `harness_spec_version`、`.agent/references/design/`、`references/README.md` と機能仕様の管理欄を、登録前の内容に一緒に戻します。3.x までの版は、構成仕様 `2.1` のハーネスを受け付けません。4.x までの版は、ルートの `.gitignore` に `/.agent/.local/` の行が無い案件では、検査・進捗・版の保存・撮影が止まるので、行を足してから戻します。
3. リポジトリを複製し、使いたい版のコミットを取り出します。直前の版 4.5.3 は、コミット `56618a56` です（画面の登録は、そのまま使えます）。`design-bridge` が独立していた最後の版は、コミット `f3de06bb`（`project-harness` 3.1.22 と `design-bridge` 0.8.0）です。複製した `.claude-plugin/marketplace.json` の先頭の `name` の末尾に `-old` を付けます。同じ名前のまま今の登録を外すと、このマーケットプレイスから入れたほかのプラグインもすべて取り除かれます。
4. `/plugin uninstall project-harness@dmajima-claude-plugins` で今の版を取り除き、`/plugin marketplace add <複製先>` で登録し、`/plugin install project-harness@dmajima-claude-plugins-old`（要れば `design-bridge@dmajima-claude-plugins-old` も）で入れます。
5. 新しいセッションで、スキルが起動できることを確かめ、ハーネスの検査と保存した版の照合をやり直します。もう一度新しい版に上げるときは、先に `-old` のプラグインを取り除きます。

### 制限

- Windows では Git Bash が要ります。Git Bash の無い Windows は対象外です。
- Node.js 24 以上が見つからないと、通知は出ません。セッションの開始のときに、そのことと直し方が画面に出ます。スキルの手順の中の検査も動きません。
- 開いたフォルダの中に置かれた Node.js は使いません。利用者のホームに入れた Node.js（`~/.nvm` など）は、ホームを開いたときも使います。
