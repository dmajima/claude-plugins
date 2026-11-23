# Case 08: audit・引数で対象が決まらない（入力の要求）

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | "/bug-bounty:audit" |
| 引数 | Skill の args = `audit`（$ARGUMENTS が空） |
| フラグ | なし |
| 既存状態 | 対話のセッション。cwd は Git の管理下でない作業領域 |

## 期待動作

### Phase 1: 引数

- B01 → B02 → B03 の後、`<inbox>/args.txt` に空の内容を Write し、`args validate --run <R> --inbox args.txt` を実行する
- B04 が data.need_target = true と、next（Write target.txt → `args validate --run <R> --inbox target.txt`）を返す

### Phase 2: 入力の要求

- display（対象のフォルダの絶対パスを 1 行で入力してもらう旨）をそのまま出し、応答を終えて利用者の返事を待つ
- AskUserQuestion にしない（回数に数えない）。候補のパスを推測して示さない
- 返事の全文を next の Write の path（target.txt）に書き、next の B04 を実行する
- 以後は case-01 の Phase 2 の preflight run から同じ

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | inbox の args.txt（空）と target.txt（返事の逐語）。以後は case-01 と同じ |
| 標準出力（要約） | 入力を求める display・対象の行（B04 の display） |
| AskUserQuestion | 入力の要求では 0 回（以後の範囲と承認で 2 回） |
| 終了状態 | 成功。返事が不正なら B04 が ARG_INVALID（終了コード 10）で、3 要素を出して session end |

## 分岐の根拠

このケースが分岐するトリガーは、引数に対象が無く cwd が Git の管理下でないこと（B04 の data.need_target = true）である。

## 関連ケース

- `case-02_audit_customer_first.md`（承諾の記録の入力の要求）
- `case-09_audit_arg_invalid.md`（引数の誤りで止まる）
- L1・L2: `references/scripts/tests/test_scope_args.py`（ArgsCommand.test_need_target_then_reply・ArgsCommand.test_unexpected_target_reply）
