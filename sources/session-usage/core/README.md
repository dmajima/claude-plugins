# session-usage

Claude Code と Codex でセッションのトークン使用量、モデル別内訳、期間を確認できます。

## このドキュメントについて

これは人間向けのリファレンスです。Claude Code と Codex は実行時にこの README を参照せず、各スキルの `SKILL.md` と参照資料に従います。

## 導入手順

<!-- generated:host -->

配布元のリポジトリ直下で利用するホストを選び、Node.js 22 以上を用意します。

| ホスト | カタログ追加 | インストール |
|---|---|---|
| Claude Code | `claude plugin marketplace add .` | `claude plugin install session-usage@dmajima-claude-plugins` |
| Codex | `codex plugin marketplace add .` | `codex plugin add session-usage@dmajima-codex-plugins` |

### Claude Code から直接追加

GitHub から導入する場合は Claude Code で次の順に実行します。

```text
/plugin marketplace add https://github.com/dmajima/claude-plugins
/plugin install session-usage@dmajima-claude-plugins
```

### ローカル複製から追加

`<local-path>` に複製先を指定します。複製済みなら、リポジトリ直下から上表の CLI を使えます。

```bash
git clone https://github.com/dmajima/claude-plugins <local-path>
cd <local-path>
```

Claude Code からローカルパスを指定する場合は次の手順です。

```text
/plugin marketplace add <local-path>
/plugin install session-usage@dmajima-claude-plugins
```

### 自動更新

Claude Code の自動更新を有効にする場合は、`~/.claude/settings.json` の `extraKnownMarketplaces` で対象の `autoUpdate` を `true` にします。以下は GitHub から追加した場合の例です。ローカル複製では既存の登録先を維持してください。

```json
{
  "extraKnownMarketplaces": {
    "dmajima-claude-plugins": { "source": { "source": "github", "repo": "dmajima/claude-plugins" }, "autoUpdate": true }
  }
}
```

### 依存関係

追加のプラグイン依存関係なし。Node.js 22 以上と利用するホストの CLI を用意します。ローカル複製には Git が必要です。

## 利用方法

| 目的 | Claude Code | Codex |
|---|---|---|
| 現在または指定セッション | `/session-usage:usage-report [UUID]` | `$session-usage:usage-report [UUID]` |
| 作業 ID と匿名 CSV を指定 | `/session-usage:local-usage` | `$session-usage:local-usage` |

[履歴の集計](skills/usage-report/references/procedures.md) は本人が指定したセッションだけをローカルで処理します。既定では整形結果を表示し、コピー、再集計、終了を選べます。セッション ID が判別できないときは対象を確認します。会話の内容や他の履歴を表示しません。

[匿名 CSV の集計](references/local-usage.md) は両ホストで同じファイルを使います。明示的に引き渡すときは `usage-report.mjs --host <claude|codex> --csv` で得た匿名の数値だけを同じ作業 ID の `inputs/` に置きます。ホスト間で履歴や承認は共有しません。合算できるのは期間・セッションの重複がない数値です。

## 動作要件

<!-- generated:requirements -->

## ライセンス

[MIT License](LICENSE)
