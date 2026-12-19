# design-bridge

Claude Code と Codex で画面設計書と HTML モックを同じ版として確認し、同じ作業 ID で引き継ぎます。外部の設計サービスには明示的に依頼した場合に連携します。

## Codex と Claude Code のローカル受け渡し

Codex で初めて使う場合は、配布元のリポジトリ直下で `codex plugin marketplace add .` を実行します。続けて `codex plugin add design-bridge@dmajima-codex-plugins` で導入します。

対象プロジェクトで `$design-bridge:local-design` にリポジトリ、作業 ID、画面 ID を指定します。Claude Code では `/design-bridge:local-design` で同じ操作ができます。

`specs/screens/S001_login.md` と `mocks/S001_login.html` のような組み合わせの変更確認、版ごとの新規保存、受け取った原文の再検証ができます。[操作方法](references/local-design.md) を参照してください。`bridge-init`、`bridge-mock`、`bridge-status`、`bridge-push`、`bridge-pull` の共通経路ではローカル資料を扱います。版の保存と検証にリモート連携は不要です。両ホストで [外部連携](references/connection.md) を選べます。編集と終了のフックは明示したプロジェクトに限り共通の未反映記録を使用します。

## このドキュメントについて

このファイルは **人間向けのリファレンス** です。Claude Code と Codex は実行時にこの README を参照せず、各スキルの `SKILL.md` と参照資料に従います。

## 導入手順

### 動作要件

| 操作 | 必要な環境 |
|---|---|
| ローカルでの確認・保存・再検証 | Node.js 22 以上、Git、利用するホスト。同じリポジトリと作業 ID を使います。 |
| 編集・終了時の通知 | Bash、`jq` とホストでのフックの利用許可。利用できない場合は変更を手動で確認します。 |
| 外部連携 | Claude Code では利用可能な DesignSync、Codex では接続済みの MCP、アプリまたは認可したブラウザ。選択したサービスで本人による認証と対象操作の権限が必要です。 |
| スクリーンショット生成 | Python 3.9 以上、Playwright と Chromium。初回取得にはネットワークと保存領域が必要です。 |

### A. マーケットプレイス経由インストール（推奨）

```text
/plugin marketplace add dmajima/claude-plugins
/plugin install design-bridge@dmajima-claude-plugins
```

### B. ローカル複製してインストール（オフライン・企業内環境向け）

```bash
git clone https://github.com/dmajima/claude-plugins <local-path>
cd <local-path>
git checkout main
```

```text
/plugin marketplace add <local-path>
/plugin install design-bridge@dmajima-claude-plugins
```

### C. 自動更新の有効化

`~/.claude/settings.json` の `extraKnownMarketplaces` で `autoUpdate: true` を設定すると、セッション起動時に自動更新されます。

```json
{
  "extraKnownMarketplaces": {
    "dmajima-claude-plugins": {
      "source": { "source": "github", "repo": "dmajima/claude-plugins" },
      "autoUpdate": true
    }
  }
}
```

### D. 依存関係と動作確認

追加のプラグイン依存関係なし。新しいセッションで「指定した作業 ID の S001_login の状態だけを確認」と依頼します。画面設計書とモックの有無や変更点が表示され、外部送信も版の保存も行いません。

### 作業用の Python 環境

[環境準備](references/scripts/setup/setup_venv.sh) を使う場合は Bash、Node.js 22 以上、Git と Python を用意します。`-WorkDir <workspace> -RequirementsPath <file>` で作業 ID の `workspace` と [依存定義](references/scripts/setup/requirements.txt) を指定します。スクリーンショット用の環境をプロジェクトに保持する場合は `-WorkDir` の代わりに `--project-root <project>` を使います。

既存の環境は保持します。依存を再導入する場合のみ `--install-existing` を指定してください。[整理](references/scripts/setup/teardown_venv.sh) は `-WorkDir <workspace>` で対象を確認できます。削除には所有印と `--apply` が必要です。

## 利用方法

### 共通のローカル操作

対象リポジトリの `.agent/.local/` が Git から除外され、追跡ファイルがないことを確認します。`.agent/.local/work/<ID>/progress.md` にある対象と目的に従い、同じ作業を再開します。

| 依頼 | 共通スキル | 結果 |
|---|---|---|
| 「S001_login の配置を準備」 | `bridge-init` | `specs/screens/` と `mocks/` の不足分を確認します。 |
| 「ログイン画面のモックを作って」 | `bridge-mock` | `specs/screens/S001_login.md` に基づき `mocks/S001_login.html` を生成します。 |
| 「設計書とモックの変更を確認」 | `bridge-status` | 状態だけを確認します。 |
| 「この組み合わせを第 2 版として保存」 | `bridge-push` | 新しい版をプレビューし、依頼の範囲で保存・検証します。 |
| 「受け取った第 2 版を確認」 | `bridge-pull` | 元の資料を上書きせず、指定した版を検証します。 |

### 外部連携と未反映の通知

外部と連携する場合は、サービス、プロジェクト、対象画面、操作を指定してください。たとえば「Claude Design で指定したプロジェクトの S001_login とローカル版の差分を確認」と依頼すると接続権限と版を照合します。送信やローカルへの取り込みは操作ごとに許可を確認します。必要な権限や接続手段がなければ未実施と報告します。[外部連携手順](references/connection.md) を参照してください。

| 対象 | プロジェクト設定 | 未反映記録 | 個人の通知設定 |
|---|---|---|---|
| 新規・併用案件 | `.agent/design-bridge.json` | `.agent/.local/plugins/design-bridge/` | `~/.agent/.local/plugins/design-bridge/user-config.json` |
| 旧設定だけを使う Claude Code 既存案件 | `.claude/design-bridge.json` | `.claude/.local/plugins/design-bridge/` | `~/.claude/.local/plugins/design-bridge/user-config.json` |

旧設定がある場合は新しい設定を作らず、未反映記録と設定を照合してから切り替え方法を決めます。自動で移行・複製する処理はありません。個人設定の例は `{"blockLimit": 1}` です。連続通知の上限は 1〜10 回で既定は 3 回です。プロジェクト設定から通知上限は読み取りません。

手動の `clear_pending.sh` を使うときは、送信前の `--snapshot` と送信後の `--expected` の両方に、呼び出したホストに応じて `--host claude` または `--host codex` を付けます。旧設定だけの案件では Claude Code のみが旧記録を扱います。旧案件で `--host` を指定しなければ記録を残して中断します。取得した値は世代と内容を照合するためにそのまま保存します。別のセッションが解除後に同じパスを編集しても、以前の値では解除できません。

[Claude Code のコマンド](adapters/claude-commands/) は対象のスキルを明示起動します。編集後の PostToolUse で未反映の変更を記録し、Stop で確認を促します。Claude Code には終了コード 2 と標準エラーで、Codex には終了コード 0 と JSON の `decision`（`block`）と `reason` で通知します。通知は外部送信の承認を兼ねません。

未反映一覧だけを確認する場合は `bridge-status --local` を使います。安全に表示できない名前は件数だけを示します。状態領域の `.pending.lock` が残る場合は、両ホストで同じ案件の編集・通知・解除がすべて停止したことを確認します。自動解除は行いません。停止を確認した管理者だけが、選択した状態領域内でリンクではない空のロックディレクトリを確認し、その空ディレクトリだけを取り除きます。停止や対象を確認できない場合は保持します。復旧後は記録されなかった変更を照合してください。

## ファイル構成

```text
plugins/design-bridge/
├── .claude-plugin/plugin.json
├── README.md
├── LICENSE
├── .codex-plugin/plugin.json
├── adapters/claude-commands/       # 既存の5コマンド
├── adapters/claude-code.json       # Claude Code のフック
├── adapters/codex.json             # Codex のフック
├── references/
│   ├── README.md
│   ├── connection.md
│   ├── local-design.md
│   ├── CLAUDE.md
│   └── scripts/
│       ├── local-design.mjs
│       ├── CLAUDE.md
│       ├── hooks/                  # 両ホストのフック、共通処理、回帰テスト
│       └── setup/                  # venv 構築・依存定義
└── skills/                         # 既存5スキルと共通の local-design
```

## 依存システム（External Dependencies）

| システム | 用途 | 参照箇所 |
|---------|------|---------|
| claude.ai/design | 画面モックを design-system プロジェクトのカードとして表示・承認する | `skills/bridge-push/`、`skills/bridge-pull/` |

## 注意事項

### 名前が似ている別機能との区別

| 対象 | 何をするもの | 本プラグインとの関係 |
|-----|------------|------------------|
| 別マーケットプレイスの `design-sync` という名のスキル | 本番サーバーからフロントのリソースを取り込む | 無関係。取り込み元も方向も異なります |
| `coding` プラグインの `/design` コマンド | 実装・アーキテクチャの設計ワークフロー | 無関係。画面モックは扱いません |

### 仕組み上の制約

- `DesignSync` にリモート変更の通知機構がないため、`bridge-pull` と `bridge-status` のドリフト検出は、セッション中の自動検知ではなく明示実行時の照合として動作します
- 変更の検出は Claude Code では Edit / Write / MultiEdit、Codex では `apply_patch` が対象です。`git pull` や `git checkout`、シェル経由の書き換えによる変更は記録されません
- スクリーンショット生成はオフラインのブラウザコンテキストで行うため、外部 CDN に依存するモックは画像化時にその部分が欠落します

## ライセンス

[MIT License](LICENSE) の下で配布されています。
