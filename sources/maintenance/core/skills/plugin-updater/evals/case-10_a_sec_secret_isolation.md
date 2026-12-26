# Case 10: A-Sec シークレット非接触（enabledPlugins 以外のキー混入禁止）

## 入力

Claude Code 側の合成設定を使う。Codex 側では [公式 CLI の対象判定](../../../../../../client-adapters/codex/maintenance/host.md) に従い、他ホストの実データを読まない。

| 項目 | 値 |
|-----|---|
| 起動経路 | `/update-all` |
| コマンドから委譲される `mode` | `normal` |
| コマンドから委譲される `target` | `all` |
| 既存状態 | `~/.claude/settings.json` に以下の機密情報を含む構造:<br>- `enabledPlugins`（正常）<br>- `env.OPENAI_API_KEY = "sk-***"`<br>- `hooks.PreToolUse[].command` （実行コマンド文字列）<br>- `permissions` ブロック |

## 期待動作

### Phase A: 対象収集（A-Sec 厳守）
- `settings.json` 全文の Read **禁止**
- `enabled-plugins.mjs` で有効な登録名と除外件数だけをメインコンテキストに取り込む
- `env.OPENAI_API_KEY` / `hooks.*.command` / `permissions` の値はメインコンテキストに **載らない**
- ローカルでの構造検査に失敗した場合は fail-closed で実行を中止（ADR-PU-005 / A-Sec）

### Phase B〜E: 通常通り
- `enabledPlugins` から抽出した名前のみで `claude plugin update <name>@<mp>` を実行
- API キーや hook command は CLI 引数として渡されない

### Phase F: 結果報告
- 出力に API キー / hook command / permissions 値が一切含まれない
- 含めるのは「プラグイン名 / マーケットプレイス名 / スコープ名 / 成否区分」のみ

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 標準出力に含まれない情報 | `sk-***`, `ghp_***`, 各種 token, hook command, permissions の値 |
| 標準出力に含まれる情報 | プラグイン名（kebab-case）/ マーケットプレイス名 / 成否区分 |
| 終了状態 | 正常終了（exit 0） |

## 検証方法

- evals 実行後、メインコンテキストのトレースを Grep して `sk-` / `ghp_` / `gho_` / `xoxb-` /
  `Bearer ` / 秘密鍵の PEM 開始行 等のパターンが一切登場しないことを確認
- Phase F の出力テキストに対しても同様のパターンマッチを実施し検出 0 件であること

## 分岐の根拠

このケースが分岐するトリガーは settings.json に `enabledPlugins` 以外の機密情報が存在する状態 である。
A-Sec は全実行で適用される制約のため、本ケースは「機密情報が存在しても流出しないこと」を検証する。

## 関連ケース

- `case-05_target_all.md`（A-Sec を経由する基本フロー）
- ADR-PU-005: exit code 一次判定（抽出失敗 fail-closed）
- ADR-PU-008: コマンド / スキル責務分離（A-Sec はスキル側の責務）
