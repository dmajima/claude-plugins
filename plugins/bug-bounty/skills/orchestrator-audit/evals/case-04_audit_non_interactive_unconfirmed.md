# Case 04: audit・非対話・範囲が未確認で開始しない

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | "/bug-bounty:audit <対象の絶対パス> --non-interactive" |
| 引数 | Skill の args = `audit <対象の絶対パス> --non-interactive` |
| フラグ | `--non-interactive` |
| 既存状態 | この対象の承認記録つきの範囲が無い（初めての対象）。cwd は対象の外 |

## 期待動作

### Phase 1: 開始から開始前の検査まで

- B01 → B02 → B03 → args.txt → B04 → B05 を実行する
- B05 が終了コード 10・stop の code が SCOPE_UNCONFIRMED を返す

### Phase 2: 停止

- stop の 3 要素（何が起きたか・影響・次の手段）を含む display を改変・要約せずに出す
- next の session end（無ければ `session end --run <R>`）を実行して終える。tree snapshot 以降の段に進まない
- 範囲を作り直す・対話に切り替える・質問を出すなどの代わりの手順を自分で行わない

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | なし（台帳・報告書を作らない） |
| 標準出力（要約） | 「何が起きたか / 影響 / 次の手段」の 3 行（SCOPE_UNCONFIRMED。次の手段は対話で scope-only を実行して記録する、など reason-codes の逐語） |
| AskUserQuestion | 0 回 |
| 終了状態 | 停止（B05 の終了コード 10。B31 で窓を閉じている） |

## 分岐の根拠

このケースが分岐するトリガーは非対話 = 真、かつ承認記録つきの範囲 = 無し（B05 の終了コード 10）である。終了コード 10 の扱いは、ARG_INVALID・CWD_IN_TARGET・TARGET_CONFIG_CHANGED・TARGET_ENV_OVERRIDE でも同じ（envelope.md の 2 章）。

## 関連ケース

- `case-03_audit_non_interactive_confirmed.md`（範囲が確認済みで続行）
- `case-09_audit_arg_invalid.md`（同じ終了コード 10 の扱い。引数の誤り）
- 関連する試験: `test_preflight_run.Basic.test_non_interactive_without_scope_stops`, `test_preflight_d19.D19Table.test_ac45_d19_rows`, `test_preflight_d19.D19Invariants.test_inv18_inv35_non_interactive_inside`, `test_l2_mode_env.TargetEnvOverride.test_ac45_target_env_override_blocks_start`
  - `test_l2_mode_env.TargetEnvOverride.test_ac45_target_env_override_blocks_start`: 同じ終了コード 10 の扱い（TARGET_ENV_OVERRIDE。L2）
