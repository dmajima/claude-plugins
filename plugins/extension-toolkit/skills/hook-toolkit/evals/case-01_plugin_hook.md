# Case 01: プラグイン同梱フック新規作成

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | "`dev-toolkit` プラグインに Bash ログ用 PreToolUse フックを追加" |
| 引数 | `--plugin dev-toolkit --event PreToolUse --matcher Bash --command "node \${PACKAGE_DIR}/references/scripts/logging/log-command.js" --timeout 5` |
| フラグ | なし |
| 既存状態 | `dev-toolkit` プラグイン既存、`hooks/` ディレクトリは未存在 |

## 期待動作

両ホスト用に各マニフェストから専用ファイルだけを指定し、暗黙探索用のフックを併置しない。各実行ホストで利用できるイベントと引数を照合する。

### Phase 1: 配置先決定

`plugins/dev-toolkit/adapters/claude-code.json` と `plugins/dev-toolkit/adapters/codex.json` を配置先として確定。

### Phase 2: テンプレート展開

`${PACKAGE_DIR}/references/templates/hook/hooks.json` をコピー、引数値を反映。Claude Code 側では Bash 指定を保持する。

### Phase 3: パスポータビリティ + shell 指定チェック

Claude Code は `${CLAUDE_PLUGIN_ROOT}` と `shell: bash`、Codex は `${PLUGIN_ROOT}` と同梱の Codex アダプターで許可されたフィールドを使用する。ホストごとの設定を相互に流用しない。

### Phase 4: 検証 + 引き渡し

JSON valid、timeout 指定あり、matcher 正規表現 valid、`shell` フィールド明示あり。

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | `plugins/dev-toolkit/adapters/claude-code.json` と `plugins/dev-toolkit/adapters/codex.json` |
| 標準出力 | 「PreToolUse フックを `dev-toolkit` プラグインに追加」+ 動作確認手順 |
| 終了状態 | 成功 |

## 分岐の根拠

`--plugin` 引数（プラグイン同梱配置） である。

## 関連ケース

- [case-02 settings.json への追加](case-02_settings_json.md)
