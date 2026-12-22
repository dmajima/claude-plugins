# extension-toolkit

Claude Code と Codex で共通スキルとプラグインを作成し、配布前にカタログ、版、参照先とフックを検査します。

## このドキュメントについて

この README は人間向けのリファレンスです。Claude Code と Codex は実行時にこの README を参照せず、各スキルの `SKILL.md` と参照資料に従います。

## Codex CLI

Git と Node.js 22 以上を用意し、このリポジトリ直下で実行します。

```sh
codex plugin marketplace add .
codex plugin add extension-toolkit@dmajima-codex-plugins
```

作成先のリポジトリで新しいセッションを開き、`$extension-toolkit:native-toolkit` を選びます。例えば「作者 Example、名前 demo、目的は仕様確認。雛形をプレビュー」と依頼します。既定で両ホストのマニフェストと共通の `skills/`、`references/` を生成できます。片側指定、スキル追加、配布物に含める進捗の雛形、掲載済みの版の同期、静的検査は [共通手順](references/native.md) を参照してください。

マーケットプレイスの README は [両ホストの共通表と従来のホスト別表](skills/marketplace-toolkit/references/readme-sync.md) に対応します。共通表の備考は版の同期後も維持されます。

両ホストから全12スキルを選べます。[生成と検査](skills/native-toolkit/README.md) と [拡張別の手順](references/authoring.md) を使用します。フックはホスト別に登録します。カタログ登録には対象ホストの明示が必要です。生成・登録はローカルで完結します。

## Claude Code の導入手順

### 前提

Claude Code、Git と Node.js 22 以上を用意します。追加のプラグインや外部マーケットプレイスは不要です。

### A. マーケットプレイス経由インストール（推奨）

```text
/plugin marketplace add https://github.com/dmajima/claude-plugins
/plugin install extension-toolkit@dmajima-claude-plugins
```

### B. ローカル複製してインストール（オフライン・企業内環境向け）

公開リポジトリにアクセスできない環境では、リポジトリをローカルに複製してから登録します。

```bash
# 1. リポジトリを複製
git clone https://github.com/dmajima/claude-plugins <local-path>

# 2. リリースタグ（推奨）またはブランチに切替
#    タグを使うと特定バージョンに固定でき、想定外の変更を取り込みません。
cd <local-path>
git checkout v{x.y.z}   # 推奨: 特定リリースタグを指定（最新タグは plugin.json の version、または `git tag --sort=-v:refname | head -1` を参照）
# 厳密な再現性が必要な場合はコミット SHA を直接指定: git checkout <commit-sha>
# タグの GPG 署名検証: git tag -v v{x.y.z}（任意、リリース時に署名されている場合）
# または: git checkout main   # 最新版を追従（注意: 上流の変更を取り込みます）
```

> **企業内環境では特定リリースタグの利用を推奨**: `main` を追従するとリポジトリの将来の変更を取り込みます。社内検証済みの版に固定したい場合はタグ指定 + 自動更新無効化（後述「C. 自動更新の有効化」で `autoUpdate: false`）が安全です。

```text
# 3. ローカルパスでマーケットプレイスを登録
/plugin marketplace add <local-path>

# 4. プラグインをインストール
/plugin install extension-toolkit@dmajima-claude-plugins
```

### C. 自動更新の有効化

`~/.claude/settings.json` の `extraKnownMarketplaces` で `autoUpdate: true` を設定すると、Claude Code セッション起動時にマーケットプレイス + インストール済みプラグインが自動更新されます。

```json
{
  "extraKnownMarketplaces": {
    "dmajima-claude-plugins": {
      "source": {
        "source": "github",
        "repo": "dmajima/claude-plugins"
      },
      "autoUpdate": true
    }
  }
}
```

`autoUpdate: false` の場合は `/plugin update` を手動実行することで最新化できます。

### D. 依存関係のインストール

両ホストとも、他のプラグインとは依存関係なしで導入できます。スキルの生成には同梱のテンプレートを使います。利用者が別のスキルを参考にしたいときだけ、現在のホストで利用できるものを[任意で参照](skills/skill-toolkit/references/external-dependencies.md)します。参照できない場合も、同梱の手順で作成と検査を続けられます。

**Python 等の外部ツール依存**

仮想環境の構築とレビューには、次のツールを用意します。

- 仮想環境の構築には Python 3.10 以上
- [自動検査](skills/extension-review/references/automated-checks.md) には Python 3.11 以上と PyYAML（Codex のエージェント定義の TOML 検査を含む）
- 標準ライブラリ `venv` モジュール（通常 Python に同梱）
- `git`（ローカル複製インストール時）

### 動作確認

```text
/extension-toolkit:extension
```

引数なしで呼び出すと対話モードで起動対象を確認します。

### 作業用の Python 環境

[環境準備](references/scripts/setup/setup_venv.sh) を使う場合は Bash、Node.js 22 以上、Git と Python を用意します。`-WorkDir <workspace> -RequirementsPath <file>` で作業 ID の `workspace` と [依存定義](references/scripts/setup/requirements.txt) を指定します。

既存の環境は保持します。依存を再導入する場合のみ `--install-existing` を指定してください。[整理](references/scripts/setup/teardown_venv.sh) は `-WorkDir <workspace>` で対象を確認できます。削除には所有印と `--apply` が必要です。

## Claude Code の利用方法

### スラッシュコマンド

```text
/extension-toolkit:extension <種別> [<引数>]
```

種別:

| 種別 | 起動スキル | 用途例 |
|-----|----------|-------|
| `native ...` | `native-toolkit` | `/extension native` から共通の生成・検査手順へ進む |
| `skill <name>` | `skill-toolkit` | スキル新規作成・改修 |
| `plugin <name>` | `plugin-toolkit` | プラグイン外形作成・既存資産移管 |
| `command <name>` | `command-toolkit` | スラッシュコマンド作成・改修 |
| `agent <name>` | `agent-toolkit` | サブエージェント単体作成 |
| `team <name>` | `agent-toolkit`（チームモード） | エージェントチーム編成 |
| `hook <event>` | `hook-toolkit` | フック設定作成 |
| `readme <target>` | `readme-toolkit` | プラグイン・スキル README 生成・更新 |
| `setup <work-dir>` | `environment-setup-toolkit` | Python venv 構築 |
| `marketplace <name>` | `marketplace-toolkit` | マーケットプレイス新規構築・本体管理 |
| `license <plugin>` | `mit-license-toolkit` | MIT LICENSE 配備・`plugin.json.license` 設定（ADR-029） |
| `review <target>` | `extension-review` | 多角レビュー |
| `publish <plugin>` | `marketplace-publish` | プラグイン公開ワークフロー |

### 自然言語起動

| 発話例 | 起動スキル |
|-------|----------|
| 「新しいスキル `foo` を作って」 | `skill-toolkit` |
| 「`bar` プラグインを作成」 | `plugin-toolkit` |
| 「`/baz` コマンドを作って」 | `command-toolkit` |
| 「コードレビュー用エージェントチームを設計」 | `agent-toolkit` |
| 「PreToolUse フックで X したい」 | `hook-toolkit` |
| 「`qux` スキルの README を書いて」 | `readme-toolkit` |
| 「Python venv 作って」 | `environment-setup-toolkit` |
| 「新しいマーケットプレイス `acme-claude-plugins` を作って」 | `marketplace-toolkit` |
| 「`grault` プラグインに MIT ライセンスを追加」 | `mit-license-toolkit` |
| 「`quux` プラグインをレビュー」 | `extension-review` |
| 「`corge` プラグインを公開」 | `marketplace-publish` |

### 最小例

ユーザ:
> 新しいプラグイン `dev-toolkit` を作って、`code-formatter` スキルも含めて

Claude（要約）:
> `plugin-toolkit` で外形作成 → `skill-toolkit` で `code-formatter` 雛形 →
> `extension-review` でレビュー → `marketplace-publish` で公開ハンドオフ。
> 確認が必要な工程では、利用中のホストの質問機能または会話で対象と操作を確認します。

## 動作要件

| 項目 | 要件 |
|-----|------|
| 共通の生成と検査 | Claude Code または Codex、Node.js 22 以上と Git |
| GitHub での PR 作成 | 承認済みの接続、または GitHub CLI（`gh`）が必要です。使えない場合は PR 本文案と未送信の状態を引き渡します。 |
| フックによる通知 | 版検査には Bash 4 以上と `jq` が必要です。Windows は Git Bash が選択されるか確認します。無効時や前提が不足した場合、通知がなくても対象スキルの選択とバージョン変更の要否を手動で確認してください。 |
| Python | 仮想環境の構築は 3.10 以上。レビューの自動検査は 3.11 以上と PyYAML |
| 他のプラグイン | 両ホストとも導入時の依存関係なし。外部スキルの参照は任意 |

## Claude Code で提供するスキル一覧

| スキル | 担当 |
|-------|------|
| `native-toolkit` | 両ホスト共通のプラグイン・スキル生成とカタログ検査 |
| `skill-toolkit` | スキル新規作成・改修 |
| `plugin-toolkit` | プラグイン外形作成・既存資産移管 |
| `command-toolkit` | スラッシュコマンド作成・改修 |
| `agent-toolkit` | サブエージェント・エージェントチーム作成 |
| `hook-toolkit` | フック設定作成 |
| `readme-toolkit` | プラグイン・スキル単位の README 生成・更新 |
| `environment-setup-toolkit` | Python venv 等の環境構築・撤去 |
| `marketplace-toolkit` | マーケットプレイス新規構築・本体管理（`marketplace.json` + マーケットプレイス README） |
| `mit-license-toolkit` | MIT LICENSE 配備・`plugin.json.license` 設定・`license-info.json` 管理（ADR-029） |
| `extension-review` | 拡張要素の多角レビュー（チーム起動） |
| `marketplace-publish` | プラグイン公開ワークフロー（git push / PR、`marketplace.json` 編集は `marketplace-toolkit` に委譲） |

## Claude Code の同梱フック

Codex は [ネイティブマニフェスト](.codex-plugin/plugin.json) と [専用の登録](adapters/codex.json) を使い、編集、シェル操作、終了時に [確認事項](references/scripts/hooks/codex_advice.sh) を案内します。

Claude Code は [マニフェスト](.claude-plugin/plugin.json) から [フック設定](adapters/claude-code.json) を明示して、2 イベントで 3 つの警告処理を登録します。CI でも静的検査を実行します。

| フック | タイミング | 動作 | 目的 |
|-----|---------|-----|-----|
| **PreToolUse Edit/Write/MultiEdit** | 編集直前 | exit 0 + stderr に推奨スキル名提示（**ブロックしない**） | Claude の自律判断材料、新規・大規模変更時に適切な `*-toolkit` を選択させる |
| **PreToolUse Bash・PowerShell** | コミット前 | `git commit` を検出すると版を照合 | 更新漏れを警告 |
| **Stop** | Claude のターン終了時 | `plugins/{name}/` の未コミット変更があり `plugin.json` の version が main から未更新の場合に stderr で警告（fail-open） | バージョン更新漏れの直接的な検出（コミット前に気付ける） |

| 配置 | 内容 |
|-----|-----|
| `adapters/claude-code.json` | フック設定（`PreToolUse Edit\|Write\|MultiEdit` + `PreToolUse Bash・PowerShell`（git commit 検出）+ `Stop`）。各 hook は `"shell": "bash"` を明示 |
| `references/scripts/hooks/enforce_toolkit_routing.sh` | PreToolUse Edit\|Write\|MultiEdit: 推奨スキル名の提示 |
| `references/scripts/hooks/check_version_bump_on_commit.sh` | PreToolUse Bash・PowerShell: `git commit` 検出時に check_version_bump.sh に委譲（ADR-027） |
| `references/scripts/hooks/check_version_bump.sh` | Stop: version 更新検証 |
| 除外パス | `.agent/.local/` / `.claude/.local/` / `.git/` / `/tmp/` 配下、git 利用不可環境、リポジトリ外 |

配布時の分離方法は [ADR-034](references/architecture/decisions-034.md) を参照してください。

## エージェント・チーム

プラグイン同梱の専門家エージェント（`agents/`）:

| ID | 担当観点 |
|----|---------|
| `plugin-structure-reviewer` | 規約準拠 |
| `evals-coverage-reviewer` | evals 網羅性 |
| `description-trigger-reviewer` | description のトリガー精度 |
| `marketplace-fit-reviewer` | マーケットプレイス適合 |

レビューチーム（`references/teams/`、ADR-002 / ADR-003 準拠）:

| チーム | 用途 | リード |
|-------|-----|-------|
| `plugin-review-team` | プラグイン横断 | `architect` |
| `skill-review-team` | スキル単体 | `plugin-structure-reviewer` |
| `hook-security-team` | フック安全性 | `security-engineer` |

## カスタマイズ・拡張

| やりたいこと | 編集対象 |
|------------|---------|
| 命名・配置規約 | `references/policies/conventions-structure.md` |
| AI 誤認回避ルール | `references/policies/ai-readability.md` |
| description 設計 | `references/guides/description-guide.md` |
| ポータブルパス規約 | `references/policies/path-portability.md` |
| evals 設計 | `references/guides/eval-guide.md` |
| 検証ルール | `references/checklists/validation-rules.md` |
| バージョン管理 | `references/policies/versioning.md` |
| 完了チェックリスト | `references/checklists/completion-checklist.md` |
| Claude UI 利用ルール | `references/guides/user-interaction.md` |
| 状態ファイル形式 | `references/policies/state-files.md` |
| README 規約（プラグイン・スキル・マーケットプレイス共通） | `references/policies/readme-policy.md` |
| ライセンスポリシー（MIT 必須化） | `references/policies/license-policy.md` |
| エージェント活用方針 | `references/guides/agent-utilization.md` |
| レビューフレッシュ起動原則（ADR-021） | `references/checklists/review-freshness.md` |
| プラグイン自己完結性・利用者環境非依存（ADR-022） | `references/policies/self-containment.md` |
| 依存関係宣言ルール | `references/policies/dependencies-policy.md` |
| 推奨構成テンプレート | `references/templates/{種別}/` |
| エージェントチーム定義 | `references/teams/{name}.md` |
| 新拡張要素対応 | `skills/` 配下に新スキル追加、`references/policies/conventions-structure.md` 追記、`/extension` ルーティング追加 |

## 関連リンク

- マーケットプレイス: `dmajima-claude-plugins`
- 公式仕様: https://code.claude.com/docs/en/plugins-reference.md
- 依存プラグイン仕様: https://code.claude.com/docs/en/plugin-dependencies.md

## ファイル構成

| 場所 | 内容 |
|---|---|
| `.codex-plugin/plugin.json` と `.claude-plugin/plugin.json` | 各ホストの公開範囲と共通の版 |
| `skills/native-toolkit/` と `references/native.md` | 共通の入口と手順 |
| `references/scripts/native/` と `references/templates/native/` | 生成・検査と雛形 |
| `adapters/codex.json` | Codex のフック登録 |
| `commands/`、`agents/`、`adapters/claude-code.json` | Claude Code 向けの拡張 |
| `LICENSE` | MIT ライセンス |

## 技術スタック・アーキテクチャ

### 採用技術

- Markdown / JSON / YAML
- Node.js 22 以上と Git（共通の生成と検査）
- Python 3.10 以上（仮想環境）、3.11 以上と PyYAML（レビューの自動検査）
- Bash（クロスプラットフォーム対応：Windows `Scripts/` / Unix `bin/`）
- `jq`（フックの入力解析）
- Claude Code と Codex のプラグイン、スキル、役割別の手順

### 設計原則

- **責務単一（1 スキル 1 責務）** — 各スキルは責務外を他スキルに委譲
- **SSOT** — 共通ナレッジはプラグイン直下の `references/` に集約
- **テンプレート明示管理** — 推奨構成は `references/templates/` で一元管理（生成物のムラ防止）
- **AI 誤認回避優先** — SKILL.md / references は AI が誤読しない断定表現を優先
- **対話・非対話での利用** — `--non-interactive` に対応するスキルでは質問を省略できます。共通の生成では変更内容をプレビューし、承認後に `--apply` で適用します。
- **動作分岐は evals 必須** — 条件分岐ありのスキルは `evals/` で期待動作を例示
- **トークン効率** — SKILL.md 200 行以内、詳細は `references/` に分離
- 対話が必要な場合は利用中のホストの質問機能または会話を使います。
- **作業完了前自己検証** — チェックリスト運用を全スキルに義務化

### アーキテクチャ判断

設計判断は時期と内容ごとに参照できます。

- [初期の構成、チーム、評価とフック](references/architecture/decisions-001-010.md)
- [バージョン、README、公開手順](references/architecture/decisions-011-020.md)
- [独立した査読、仮想環境と参照資料](references/architecture/decisions-021-033.md)
- [ホスト別の配布と共通の生成手順](references/architecture/decisions-034.md)

## ライセンス

[MIT License](LICENSE) の下で配布されています。
