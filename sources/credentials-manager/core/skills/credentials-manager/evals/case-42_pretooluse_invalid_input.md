# Case 42: 道具を使う直前の検出 — 命令の無い入力と、読めない入力（フェイルオープン）

## 入力

| 項目 | 値 |
|-----|---|
| トリガー | 道具を使う直前（`tool-check`） |
| フックへの入力（道具の部分） 例 1 | `{"tool_name":"PowerShell","tool_input":{}}`（`command` が無い） |
| フックへの入力（道具の部分） 例 2 | `{not json`（JSON として不正） |
| 既存状態 | 任意 |

## 期待動作

### Phase 1: 入力の解析

- 例 1: `tool_name` は `PowerShell` だが `tool_input.command` が取れないため、シェル系の検査を行わない
- 例 2: 入力を読めないので、判定に進まない

### Phase 2: 終了

- 例 1: 何も知らせず、終了コード 0 で終える
- 例 2: 調べられなかったことを、固定の文で知らせ、終了コード 0 で終える

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| Hook stdout | 例 1 は空。例 2 は `hookSpecificOutput.additionalContext` に `[credentials-manager:tool-check] 未検査（INPUT_INVALID）` を含む JSON |
| 終了コード | 0 |
| Claude のコンテキスト | 例 1 は追加されない。例 2 は、調べられなかったことだけが追加される |

## 分岐の根拠

フックは念押しのための仕組みであり、入力が想定外でもツールの実行を妨げない（フェイルオープン）。
何も知らせないと「見つからなかった」と区別できないので、調べられなかったときは、理由コードだけを知らせる。
標準入力が空のとき、共通の部品が欠けているとき、時間が切れたときも同じ（`case-50`・`case-58`）。

## 関連ケース

- `case-50_session_start_parts_missing_notify.md`（部品が欠けているとき）
- `case-58_pretooluse_unchecked_notice.md`（「未検査」を受けた後の進め方）
- `case-32_pretooluse_powershell_invoke_restmethod_trigger.md`（正常な PowerShell の入力）
