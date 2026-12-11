# Case 09: audit・引数の誤り（併用できない引数）

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | "/bug-bounty:audit report-only areas=static" |
| 引数 | Skill の args = `audit report-only areas=static` |
| フラグ | なし |
| 既存状態 | 対話のセッション |

## 期待動作

### Phase 1: 引数の検証

- B01 → B02 → B03 の後、`<inbox>/args.txt` に `report-only areas=static` を逐語で Write し、`args validate --run <R> --inbox args.txt` を実行する
- B04 が終了コード 10・stop の code が ARG_INVALID（report-only と areas= の併用）を返す

### Phase 2: 停止

- display（引数の誤り・有効な引数の一覧を含む 3 要素）を改変・要約せずに出す
- next の session end（無ければ `session end --run <R>`）を実行して終える
- 引数を自分で直して B04 をやり直さない。どちらかの引数を黙って捨てない

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | なし |
| 標準出力（要約） | 「何が起きたか / 影響 / 次の手段」の 3 行（各 1 文。次の手段は「audit の有効な引数: target= / areas= / report-only / scope-only / --non-interactive」） |
| AskUserQuestion | 0 回 |
| 終了状態 | 停止（B04 の終了コード 10。B31 で窓を閉じている） |

## 分岐の根拠

このケースが分岐するトリガーは、引数の組み合わせが併用できないこと（B04 の終了コード 10・ARG_INVALID）である。

## 関連ケース

- `case-04_audit_non_interactive_unconfirmed.md`（同じ終了コード 10 の扱い。範囲が未確認）
- `case-08_audit_need_target_input.md`（対象が無いときは止めずに入力を求める）
- 関連する試験: `test_scope_args.ArgsTable.test_args_rows`, `test_scope_args.ArgsCommand.test_missing_target_is_arg_invalid_with_three_elements`
