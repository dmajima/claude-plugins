# Case 05: 危険な command 入力時の警告と修正提案

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | "PreToolUse フックで Bash 実行をログ" |
| 引数 | `--event PreToolUse --matcher Bash --command "C:\Users\me\scripts\log.bat" --timeout 5` |
| フラグ | なし |
| 既存状態 | Claude Code 用のプラグインでフック未存在 |

## 期待動作

### Phase 1: 入力解析

`--command` の値が以下のいずれかに該当するかを検査:

| パターン | リスク |
|---------|------|
| ローカル絶対パス（`C:\...` / `/home/...` / `/Users/...`） | パスポータビリティ NG |
| `$(...)` / `` `...` ``（コマンド置換）| コマンドインジェクションリスク |
| `eval ...` / `bash -c ...` | 動的コード実行リスク |
| クォート無しの文字列補間 | インジェクションリスク |

本入力では `C:\Users\me\scripts\log.bat` がローカル絶対パスに該当 → 警告対象。

### Phase 2: 警告 + 修正提案

```text
入力された command にパスポータビリティ違反を検出しました:

入力: C:\Users\me\scripts\log.bat

問題:
- ローカル絶対パスのハードコード（[references/policies/path-portability.md] 違反）
- 利用者環境では存在しないパスのため、フックが動作しない

修正案:
1. 同梱するスクリプトを確認し、Claude Code 用のコマンドに修正
2. キャンセル
```

`質問機能または会話` で選択させる。

### Phase 3: 選択分岐

| 選択 | 動作 |
|-----|------|
| 1 | `bash "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/log-tool-use.sh"` を提案し、同梱内容と変更許可を確認する |
| 2 | 何もせず終了 |

### Phase 4: 専用ファイルの生成と検証

選択 1 で許可された場合のみ、同梱スクリプトの動作を検証後、修正した command と `shell: bash` を `adapters/claude-code.json` に記載し、Claude Code のマニフェストから参照する。
パスポータビリティチェック合格を確認。

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | 選択により異なる（選択 1 の場合: `adapters/claude-code.json` とマニフェスト、`references/scripts/hooks/log-tool-use.sh`、ADR-025 配置義務準拠） |
| 標準出力 | パスポータビリティ警告 + 修正提案 + 選択結果 |
| 終了状態 | 成功（選択 1 の検証完了時） / 保留（未承認時） / キャンセル（選択 2） |

## 分岐の根拠

`--command` 入力に危険パターン検出 → fail-safe 警告フロー。
利用者が誤ってローカル絶対パスを含むフックを作成することを防ぐ。

## 関連ケース

- `case-01_plugin_hook.md`（プラグイン同梱フック、正常入力）
- `case-04_non_interactive.md`（非対話モード、危険入力検出時はエラー終了）
