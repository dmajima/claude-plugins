```sh
codex plugin marketplace add dmajima/claude-plugins
codex plugin add project-harness@dmajima-codex-plugins
```

導入の後、対象のプロジェクトで新しいセッションを開き、`/hooks` でフックの内容を確かめて承認します。承認するまで、下の通知は出ません。版が上がったときも、もう一度の承認が要ることがあります。

始めるには、コードのあるプロジェクトでは `$project-harness:harness-init`、これから作るプロジェクトでは `$project-harness:harness-define` を選びます。ほかのスキルも `$project-harness:<スキル名>` で起動できます。

公開リポジトリへ直接つなげない環境では、リポジトリを手元に複製し、その絶対パスを 1 行目の `dmajima/claude-plugins` の代わりに指定します。

### 自動の通知

セッションの開始と再開のときに、最後の同期からの製品の変更が閾値に達していると、`harness-update` を勧める文をモデルに渡します。利用者の画面には出ません。文に入るのは閾値の数だけです。止めたいときは、`.sync-state.json` の `threshold_commits` を十分大きい値にします。
ハーネスのないプロジェクトでは、Git も起動せずに終わります。ハーネスのあるプロジェクトでは、開いただけで利用者の Git が動き、そのプロジェクトの Git の設定（`.git/config`）を読みます。設定は、ほかの場所を読ませることができるので、他人から `.git` ごと受け取ったプロジェクトは、開く前に `.git/config` を確かめてください。
履歴が極端に大きい案件では、12 秒で打ち切り、何も出しません。

### `design-bridge` を取り除く

独立したプラグイン `design-bridge` を入れていた場合は、次の順に取り除きます。3 つのスキルは `$project-harness:local-design`・`$project-harness:bridge-mock`・`$project-harness:mock-capture` で使えます。

1. `codex plugin list` で、今の版を控えます。案件の `.agent/references/` はコミットしておきます。
2. `project-harness` を導入するか更新し、新しいセッションで上の 3 つが起動できることを確かめます。
3. `codex plugin remove design-bridge@dmajima-codex-plugins` で取り除きます。取り除くまでは、`codex plugin list` に出なくても使われ続け、同じ役割のスキルが両方の候補に出ます。
4. `CLAUDE.md`・`AGENTS.md`・手順書・権限の設定に `design-bridge:` で始まるスキルの名前があれば、`project-harness:` に直します。撮影環境を拒否する設定の `design-bridge` は、置き場所の名前なので、そのままにします。
5. ハーネスのある案件で画面も管理したい場合だけ、「画面を登録して」と頼みます。登録すると、更新していない人とホストでは検査が止まるので、全員が 1〜4 を済ませてから行います。

### 前の版に戻す

1. 画面の登録のあとに加えた変更を確かめます。画面を登録した案件で 3.x までの版に戻すなら、登録のコミットを取り消すか、`.sync-state.json` の `harness_spec_version`、`.agent/references/design/`、`references/README.md` と機能仕様の管理欄を、登録前の内容に一緒に戻します。3.x までの版は、構成仕様 `2.1` のハーネスを受け付けません。4.x までの版は、ルートの `.gitignore` に `/.agent/.local/` の行が無い案件では、検査・進捗・版の保存・撮影が止まるので、行を足してから戻します。
2. リポジトリを複製し、使いたい版のコミットを取り出します。直前の版 4.5.3 は、コミット `56618a56` です（画面の登録は、そのまま使えます）。`design-bridge` が独立していた最後の版は、コミット `f3de06bb`（`project-harness` 3.1.22 と `design-bridge` 0.8.0）です。複製した `.agents/plugins/marketplace.json` の先頭の `name` の末尾に `-old` を付けます。
3. `codex plugin remove project-harness@dmajima-codex-plugins` で今の版を取り除き、`codex plugin marketplace add <複製先>` で登録し、`codex plugin add project-harness@dmajima-codex-plugins-old`（要れば `design-bridge@dmajima-codex-plugins-old` も）で入れます。
4. 新しいセッションで、スキルが起動できることを確かめ、ハーネスの検査と保存した版の照合をやり直します。もう一度新しい版に上げるときは、先に `-old` のプラグインを取り除きます。

### 制限

- 4.x からの更新では、フックの承認をやり直します。Codex がこのプラグインに割り当てるデータ領域も変わりますが、このプラグインはその領域を使いません。
- 0.174.0 以前の Codex では、フックが警告なしに 0 件になります。
- Node.js 24 以上が見つからないと、通知は出ません。セッションの開始のときに、そのことと直し方が画面に出ます。
- 開いたフォルダの中に置かれた Node.js は使いません。利用者のホームに入れた Node.js（`~/.nvm` など）は、ホームを開いたときも使います。
- コマンドの入口はありません。スキルの名前で起動します。
- Windows で検証スクリプトと撮影を使うには、Git Bash が要ります。
