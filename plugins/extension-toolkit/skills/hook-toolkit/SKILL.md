---
name: hook-toolkit
description: "両ホストのイベントに対応したフック設定と実行スクリプトを作成・修正し、入出力と起動条件を確認する。「フックを作って」「フック設定を修正」「編集時の通知を追加」で使う。Use when authoring plugin hooks and their handlers. SKIP when reviewing an existing extension (extension-review)."
---

# Hook Toolkit

[両ホストの作成・実行手順](../../references/authoring.md)で対象と作業 ID を確認する。以下の専用形式は該当する出力先だけに適用する。

[共通の生成・検査手順](../../references/native.md)を優先する。必須の検査は手動実行と CI でも可能にする。両対応では各マニフェストから adapters/ 内の専用ファイルを明示し、暗黙探索の対象に置かない。以下の設定ファイル操作は Claude Code 固有の依頼に限る。

Claude Code のフックを作成・改修する。設定の雛形は [共通テンプレート](../../references/templates/hook/hooks.json)、配置と検証は [ホスト別の手順](../../references/native.md) に従う。

## 責務

- フック設定ファイルの新規作成
- 既存フック設定への追加・更新
- イベント・matcher・command の設計支援
- フック内コマンドのパスポータビリティ確保

## 責務外（他スキルが担当）

| 業務 | 担当スキル |
|-----|----------|
| `settings.json` からフック抽出 → プラグイン化 | `plugin-toolkit`（移管シナリオ） |
| スキル/コマンド/エージェント生成 | 各 `*-toolkit` |
| マーケットプレイス公開 | `marketplace-publish` |

## トリガー条件

- 「`{event}` フックを作って」（例: `PreToolUse`、`Stop`、`SessionStart`）
- 「`{tool}` 実行前 / 後に {動作} を追加したい」
- 「{動作} の通知フックを作る」

このスキルを起動しないケース:

- 「`settings.json` のフックをプラグイン化したい」（→ `plugin-toolkit` の移管シナリオ）

## 前提

- 配置先と対象ホスト（プラグイン同梱、プロジェクト設定、個人設定）
- イベント名
- matcher（必要な場合）
- 実行コマンド

## 実行モード判定

| 入力 | モード | 動作 |
|-----|-------|------|
| `--non-interactive` フラグあり、または引数で全パラメータ指定 | 非対話 | デフォルト値・引数値で確定し進行 |
| 上記以外 | 対話 | 不足パラメータをユーザに確認 |

## 実行フロー

### 1. 配置先決定

| 配置先 | パス | 用途 |
|-------|-----|------|
| プロジェクト固有 | `<repo>/<Claude設定名>/settings.json` の `hooks` | リポジトリでのみ有効 |
| グローバル | `<Claude設定>/settings.json` の `hooks` | 全プロジェクトで有効 |
| Claude Code 用プラグイン同梱 | `plugins/{plugin}/adapters/claude-code.json` | `.claude-plugin/plugin.json` の `hooks` に `./adapters/claude-code.json` を明示 |
| Codex 用プラグイン同梱 | `plugins/{plugin}/adapters/codex.json` | `.codex-plugin/plugin.json` の `hooks` に `./adapters/codex.json` を明示 |
| 既存の Claude 専用プラグイン | `plugins/{plugin}/hooks/hooks.json` | 既定配置のまま改修可能 |

両対応では両ホストが探索する `hooks/hooks.json` を併置しない。既存の既定配置がある場合は移行対象と差分を示し、同じ処理の二重登録を避ける。Codex 側に Claude のフックを登録しない。プラグインの作成だけを依頼された場合は利用者設定を変更しない。

### 2. イベント選択

詳細は [references/hook-events.md](references/hook-events.md) を参照。

| カテゴリ | イベント | 用途例 |
|---------|---------|-------|
| ツール実行 | `PreToolUse` `PostToolUse` | コマンドログ・検証 |
| プロンプト | `UserPromptSubmit` | ユーザ入力前処理 |
| セッション | `SessionStart` `SessionEnd` | 初期化・後処理 |
| 応答 | `Stop` | 完了通知 |
| サブエージェント | `SubagentStop` | サブ完了処理 |
| 通知 | `Notification` | 通知時処理 |
| 圧縮 | `PreCompact` | 圧縮前処理 |

### 3. matcher 設計

| イベント | matcher の意味 |
|---------|--------------|
| `PreToolUse` / `PostToolUse` | ツール名の正規表現（例: `Bash`、`Edit\|Write`） |
| その他 | 通常不要、必要なら該当文字列の正規表現 |

### 4. command 設計

パッケージ起点の記号は[ホスト別のルート変数](../../references/hosts/claude-code.md)に置き換える。対象ホストで確認したイベント、ツール名、引数だけを使う。禁止された絶対パスなら同梱スクリプトへの切替を提案し、承認前は書き込まない。非対話時は設定を作成せずに `exit 1` とし、同梱先とルート変数の指定方法を報告する。

次の表とテンプレートは Claude Code 用。Codex では同梱の Codex アダプターの形式に従い、Claude Code 専用のフィールドは加えない。

| 観点 | 内容 |
|-----|------|
| パスポータビリティ | [ホスト別の変数名](../../references/hosts/claude-code.md)を使用。ローカル絶対パス禁止 |
| timeout | 秒単位、デフォルト 60、軽い処理は短く（5〜10） |
| 終了コード | `0` = 成功、`2` = ブロック、その他 = 失敗 |
| 実行環境 | 本マーケットプレイスは Bash 標準（`bash "...sh"` 形式）、PowerShell はフォールバック |
| 守りのフック | 許可の確認より前に止める Claude Code のフックは、`"shell": "bash"` のうえで先頭を `"$BASH" -p` にした形を勧める（PATH を探さず、一段目も環境の選択肢・関数の影響を受けない。綴りは[ホスト別の表記](../../references/hosts/claude-code.md)、ADR-035）。Codex は `bash` の形だけ |
| `shell` 指定 | **必須**: `"shell": "bash"` を `type: "command"` と同階層に明示する（フォールバック時は `"powershell"`） |

詳細は [references/hook-events.md](references/hook-events.md) の「command 設計」「shell 指定（MANDATORY）」を参照。

### 5. テンプレート展開

`../../references/templates/hook/hooks.json` をベースに、選択したイベント・matcher・command を反映。

settings.json への追加の場合は既存 `hooks` を Read してマージ書き戻し（既存エントリを破壊しないこと）。

### 6. 既存ファイル更新時のエンコーディング維持

`settings.json` を編集する場合、元ファイルのエンコーディング・改行コードを維持する（新規は UTF-8、既存は元の形式を維持）。

### 7. 検証

- [ ] JSON valid
- [ ] プラグイン同梱時はホスト別の読込元を検査し、対象外ホストでフックが探索・実行されないことを確認。未実行は未検証と記録
- [ ] イベント名が正規（`PreToolUse` 等の正確な綴り）
- [ ] matcher の正規表現が valid
- [ ] command にローカル絶対パスのハードコードなし
- [ ] プラグインに同梱するときは対象ホストごとにルートから同梱スクリプトを指定し、同じ検査を明示実行できる
- [ ] Claude Code 用では **`"shell": "bash"` が `type: "command"` と同階層に明示されている**（MANDATORY、フォールバック時は `"powershell"`）
- [ ] 先頭が `"$BASH"` か `"$BASH" -p` の command は、Claude Code 用で `"shell": "bash"` のときだけ使い、`-p` の重ねやほかの選択肢・引数を足していない（Codex 用は `bash` の形だけ）
- [ ] timeout が指定されている（デフォルト 60 秒）

### 8. 動作確認手順の提示

ユーザに対象ホストごとの動作確認手順を提示する。

```text
動作確認:
1. 対象ホストごとに隔離環境で設定を再読込し、読込元・有効状態・信頼を確認
2. {対象操作} を実行し、該当イベントの発火回数と出力を記録
3. {期待される動作} と照合し、未発火や重複を報告
```

### 9. 引き渡し

**作業完了報告の前に必須**: [`../../references/checklists/completion-checklist.md`](../../references/checklists/completion-checklist.md) 節 2.4 に従い、ユーザ向け動作デモ（フックの実発火確認・該当イベント発生時の挙動確認）を実施し、質問機能または会話で承認を取得する（ADR-032）。フックは登録のみでは検証不十分。

- 生成・変更したファイルパス提示
- プラグイン同梱なら `marketplace-publish` への接続を提案

## 重要な制約

- `settings.json` の既存エントリを **絶対に破壊しない**（マージ書き戻し）
- ローカル絶対パスのハードコード禁止
- timeout を必ず指定する（デフォルト 60 秒、軽い処理は短く）
- パスポータビリティチェック必須
- 利用者環境非依存性の維持（[`../../references/policies/self-containment.md`](../../references/policies/self-containment.md)、ADR-022）
- 第三者レビュー起動時はフレッシュ Agent インスタンスで起動（[`../../references/checklists/review-freshness.md`](../../references/checklists/review-freshness.md)、ADR-021）
- エンコーディング維持必須
- ユーザに選択を求める場合は 質問機能または会話（[`../../references/guides/user-interaction.md`](../../references/guides/user-interaction.md) + [`../../references/guides/askquestion-strategy.md`](../../references/guides/askquestion-strategy.md)）
- 生成する Bash スクリプトは Bash 標準方針 に従う。
- 作業完了報告前に [`../../references/checklists/completion-checklist.md`](../../references/checklists/completion-checklist.md) に基づく自己検証（ルール順守 + 要件適合 + 結果完全性）を実施

## 参照

| 用途 | ファイル |
|-----|---------|
| 命名・配置規約 | [`../../references/policies/conventions-structure.md`](../../references/policies/conventions-structure.md) |
| ポータブルパス | [`../../references/policies/path-portability.md`](../../references/policies/path-portability.md) |
| 検証ルール | [`../../references/checklists/validation-rules.md`](../../references/checklists/validation-rules.md)（節 1 + 2.6） |
| イベント詳細 | [`references/hook-events.md`](references/hook-events.md) |
| 動作例 | [`evals/`](evals/) |
