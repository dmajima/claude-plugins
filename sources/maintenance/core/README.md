# maintenance

Claude Code と Codex で、導入済みプラグインの更新、指定の Git リポジトリとの設定同期、完了した作業の整理候補の確認を行います。Node.js 22 以上と Git が必要です。

## このドキュメントについて

これは人間向けのリファレンスです。Claude Code と Codex は実行時にこの README を参照せず、各スキルの `SKILL.md` と参照資料に従います。

## 導入手順

<!-- generated:host -->

配布元のリポジトリ直下で、使うホストの行を実行します。

| ホスト | カタログ追加 | インストール |
|---|---|---|
| Claude Code | `claude plugin marketplace add .` | `claude plugin install maintenance@dmajima-claude-plugins` |
| Codex | `codex plugin marketplace add .` | `codex plugin add maintenance@dmajima-codex-plugins` |

### Claude Code から直接追加

GitHub から導入する場合は Claude Code で次の順に実行します。

```text
/plugin marketplace add https://github.com/dmajima/claude-plugins
/plugin install maintenance@dmajima-claude-plugins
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
/plugin install maintenance@dmajima-claude-plugins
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

Node.js 22 以上、Git、利用するホストの CLI を用意してください。ほかのマーケットプレイスプラグインは不要です。設定の送信と PR 作成は、接続先と権限を個別に確認してから行います。

## 利用方法

| 目的 | Claude Code | Codex |
|---|---|---|
| 導入済みプラグイン | `/maintenance:plugin-updater` | `$maintenance:plugin-updater` |
| 設定と Git の同期 | `/maintenance:sync-settings` | `$maintenance:sync-settings` |
| 完了タスクの整理と閾値 | `/maintenance:cleanup-workspace` | `$maintenance:cleanup-workspace` |

スキル名に続けて操作と引数を指定します。Claude Code では `/maintenance:update --dry-run` や `/maintenance:sync-map-list` などの[操作別コマンド](commands/)からも起動できます。変更前に対象を確認します。自動的に別ホストの設定や更新処理に切り替わることはありません。

| 操作例 | 対象と確認方法 |
|---|---|
| `update-all --dry-run` | 利用中ホストの登録済み市場と有効なプラグイン |
| `update --dry-run` | 現在のプロジェクトのみ。Codex CLI 0.163.0 では既存のプロジェクト専用プロフィールが必要 |
| `sync-map-list` | 利用中ホストに明示登録した設定と Git の対応 |
| `sync-map-set --scope global --repo https://example.invalid/team/settings --targets skills,rules` | 対応を登録する前の確認 |
| `sync-map-delete --scope global` | 対応の解除を確認。同期先のファイルは残す |
| `sync-pull --scope global --dry-run` | 選択した設定の取得差分 |
| `sync-push --scope global --dry-run` | Git 側の作業コピーへの変更候補。送信と PR にはそれぞれ別の承認が必要 |
| `90 日より古い完了タスクを確認し、最新 3 件は残して` | `.agent/.local/work/` の候補と保護理由。タスクは削除しない |
| `cleanup-config --show` | 共通の整理設定を確認。設定は明示指定時だけ適用する |

## 利用上の注意

- [更新手順](skills/plugin-updater/SKILL.md) は [Claude Code](references/host.md) と [Codex](references/host.md) の公式 CLI に分かれます。対象を限定できないときは全体更新に拡大しません。
- [設定同期](references/portable-settings.md) の対象は明示した設定だけです。グローバルとプロジェクト、ホストごとに格納先が異なります。Git に送信する前に必ず内容を確認してください。設定の適用時は変更先の既存ファイルを退避します。
- [整理手順](references/cleanup-preview.md) は同じ作業 ID を参照し、進行中・引き継ぎ待ち・競合中の作業を保護します。
- [旧 Claude Code 設定の扱い](references/host.md) を参照してください。旧マッピング、旧設定、キャッシュやバックアップの自動移行・削除は行いません。初回利用時は新しいマッピングをプレビューし、従来とリポジトリ内の配置が異なることを確認してください。

## 動作要件

<!-- generated:requirements -->

## ライセンス

[MIT License](LICENSE)
