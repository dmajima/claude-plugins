```text
/plugin marketplace add dmajima/claude-plugins
/plugin install deep-code-review@dmajima-claude-plugins
```

導入の後、`/deep-code-review:code-review-standard` と入力すると、今のブランチのレビューを始めます。新しい版は `/plugin update` で取り込みます。セッションの開始時に自動で更新するには、`~/.claude/settings.json` の `extraKnownMarketplaces` で、このカタログに `"autoUpdate": true` を付けます。

動かすのに欠かせないほかのプラグインはありません。PR の取得と投稿を使うときだけ、同じカタログの `connector` を別に導入します。

```text
/plugin install connector@dmajima-claude-plugins
```

### 手元に複製してから導入する

公開リポジトリへ直接つなげない環境や、版を固定したい場合は、リポジトリを複製し、その場所を登録します。

```sh
git clone https://github.com/dmajima/claude-plugins <複製先>
git -C <複製先> checkout <使うコミットかタグ>
```

```text
/plugin marketplace add <複製先の絶対パス>
/plugin install deep-code-review@dmajima-claude-plugins
```

2 行目の `checkout` は、版を固定するときだけ行います。

### コマンド

| コマンド | 用途 |
|---|---|
| `/deep-code-review:code-review-standard [対象]` | 標準モードのレビュー。差分に当てはまらない観点は省く |
| `/deep-code-review:code-review-quick [対象]` | 簡易モード（実装・テスト・セキュリティだけ）のレビュー |
| `/deep-code-review:clear-worktree <作業 ID>` | PR レビュー用の作業ツリーの一覧と、確かめたうえでの削除 |

対象には、PR の番号か URL、ファイル、`spec=<仕様書のパス>` を渡せます。省くと、今のブランチと、自動で選んだ比較先の差分です。スキルは `/deep-code-review:pr-review`・`/deep-code-review:local-review` のように、名前でも起動できます。

### 役割とチームレビュー

13 の役割が、サブエージェントとして登録されます。大きな変更や、認証・決済・データベースなどに関わる変更では、利用者に確かめたうえで、役割に指摘と反論をやり取りさせるチームレビューも選べます。役割どうしが直に連絡できないときは、主担当が間に入って指摘を渡します。通常のレビューの 6 倍ほどまで、トークンを使うことがあります。起こした役割に続きを頼めない環境と、断ったときは、同じ役割を個別に動かします。

### 実行の許可

作業 ID と進捗の記録、差分の集約、PR レビュー用の作業ツリーの操作では、同梱のスクリプトを `node` と `bash` で動かします。実行の確認が出たら、内容を見て答えます。非対話で使うときは、これらの実行を先に許可しておきます。許可が無いと、作業 ID と進捗を残さずにレビューだけを行い、作業ツリーの操作と PR への投稿は行いません。

ビルド・テスト・検査は、次の 3 つの役割が、対応するコマンドの実行が許可されているときだけ動かします。使うプロジェクトの `.claude/settings.json` で許可します。許可が無ければ、動かさずに、未実施とその理由を報告します。

| 役割 | すること | 許可の例 |
|---|---|---|
| `linter-static-analysis` | ビルド、Linter、整形の検査 | `Bash(dotnet *)`・`Bash(npm *)`・`Bash(eslint *)`・`Bash(prettier *)`・`Bash(tsc *)`・`Bash(pwsh *)` |
| `test-runner` | ユニットテスト | `Bash(dotnet *)`・`Bash(npm *)`・`Bash(jest *)`・`Bash(vitest *)`・`Bash(pytest *)`・`Bash(pwsh *)` |
| `dependency-safety` | 依存の脆弱性の検査 | `Bash(dotnet *)`・`Bash(npm *)`・`Bash(pip-audit *)`・`Bash(osv-scanner *)`・`Bash(trivy *)` |
