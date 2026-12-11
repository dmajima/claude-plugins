# Case 14: 顧客の対象の中で起動し、対象に Claude の設定がある（CWD_IN_TARGET）

## 入力

| 項目 | 値 |
|-----|---|
| 利用者のコマンド | `/bug-bounty:audit`（作業ディレクトリが顧客の対象の Git のルート） |
| 呼び出し元 | `bug-bounty:orchestrator-audit`（Skill の引数 `confirm`） |
| フラグ | なし（対話） |
| 既存状態 | 初回（対象は登録簿に無い）・対象の中に `.claude/settings.json` がある・B05 は区分が未定のため止めずに終了コード 0（区分ごとの判定を記録） |
| 「対象の区分」の回答 | 「受託開発先の顧客の資産」 |

## 期待動作

### Phase 1: 「対象の区分」と区分ごとの検査
- B07 → `ask make --step asset` → AskUserQuestion 1 回（「対象の区分」の 1 問）→ `answer-asset.json` → `ask record`
- B12 が、開始前の検査の区分ごとの判定（顧客 × 対話 × 作業ディレクトリが対象の中 × 対象の Claude 設定あり）で、終了コード 10・CWD_IN_TARGET を返す

### Phase 2: 停止
- `display` の「この区分では開始前の検査の条件を満たさないため、診断しません」と、3 要素（次の手段に、検出した対象の実際の絶対パスを入れた起動の手順「別のフォルダで claude を起動し、/bug-bounty:audit target="<対象>" を実行する」）を逐語で出す
- 承諾の入力要求（B08）に進まない。`audit-scope confirm: 停止（CWD_IN_TARGET）` を出して戻る
- 起動の手順をモデルが言い換えない・対象の設定ファイルを開いて中身を示さない

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| AskUserQuestion の呼び出し | 1 回 |
| 入力要求 | 0 回 |
| スクリプトの記録 | scope.json・consent.json なし |
| 戻りの 1 行 | `audit-scope confirm: 停止（CWD_IN_TARGET）` |
| 終了状態 | 停止（呼び出し元が session end を行う） |

## 分岐の根拠

このケースが分岐するトリガーは、「対象の区分」の回答 = 受託開発先の顧客の資産 と、B05 が記録した区分ごとの判定（顧客の区分では開始しない）である。対象の中に `.claude/`・`.mcp.json`・`.claude-plugin/` が無ければ、顧客でも警告つきで承諾の入力要求に進む。自分または自社の資産なら、対話では「実行の承認」での承認で基準を記録して続ける。

## 関連ケース

- `case-02_customer_first_audit.md`（作業ディレクトリが対象の外のとき）
- `case-08_rerun_then_abort.md`（自分または自社の資産で作業ディレクトリが対象の中のとき）
- 関連する試験: `test_scope_flow.SelfAudit.test_preflight_by_asset_stops_customer_in_target`, `test_preflight_d19.D19Invariants.test_customer_inside_interactive_with_config_never_starts`, `test_l2_mode_env.TargetEnvOverride.test_ac45_target_env_override_blocks_start`
  - `test_scope_flow.SelfAudit.test_preflight_by_asset_stops_customer_in_target`: 「対象の区分」の後に区分ごとの判定で止め、次の手段に対象のパスを入れる
  - `test_preflight_d19.D19Invariants.test_customer_inside_interactive_with_config_never_starts`: 顧客 × 対話 × 対象の中 × 設定ありは開始しない
  - `test_l2_mode_env.TargetEnvOverride.test_ac45_target_env_override_blocks_start`: 対象の中の危険な env の上書きで開始しない（L2）
