# Case 16: フック未確認でも、登録した環境が local なら送る

## 入力

| 項目 | 値 |
|-----|---|
| 利用者のコマンド | `/anaguma:retest BB-1a2b3c4d-0002` |
| 呼び出し元 | `anaguma:orchestrator-audit`（Skill の args `--run <R> --mode retest`） |
| フラグ | なし（対話） |
| 既存状態 | 自分または自社の資産。B03 の data.hook が not_confirmed（診断区間が始まっていない）。動的環境は local の e1（`http://127.0.0.1:8080/`）だけを登録済み。指摘は開放リダイレクト（所見の経路 `GET /go`・パラメータ `to`）で未対応 |
| 回答 | 計画の承認「実施（…）」 |

## 期待動作

### Phase 1: 計画と承認

- B07 → B22 → B24 → B14。B14 の display（計画本文。7 行目の検査の状態にフック未確認の旨の固定文 FT-B2.hook）を逐語で出す。local はフックの記録を求めないので、B14 は動的確認の計画を作る（data.dynamic が null でない）
- 診断区間が無いので next が空の封筒が増える。[procedures.md](../references/procedures.md) の 1.4 の表で次の命令を決め、表に無い命令を作らない
- B11 → AskUserQuestion（1 回。「計画の承認」の 1 問）→ `answer-retest.json` → B12（承認を記録）

### Phase 2: 送信と判定

- B25 → display（停止ファイルの案内と、フック未確認〔local〕の注記の行）を逐語で出す → next の B26 を timeout = timeout_ms・背景なしで実行する。B26 の display にも同じ注記の行が出る。省かない・言い換えない
- B23 → B27 の display を逐語で出し、B27 の封筒を返す

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| AskUserQuestion | 1 回 |
| B26 の Bash | 1 回（timeout = timeout_ms・背景なし。送信先は 127.0.0.1 だけ） |
| 注記 | B25・B26 の display のフック未確認（local）の注記を省かない（記録と報告書にも残る。スクリプトが書く） |
| 戻り | B27 の封筒 |

## 分岐の根拠

このケースが分岐するトリガーは、B03 の data.hook が not_confirmed で、登録した環境の区分が local であることである。local 以外は、診断区間の中のフックが書く記録（witness）が無いと probe が送らず、フック未確認の実行では B14 が local 以外の動的確認の計画を作らない（case-08）。local は記録を求めずに送り、フック未確認（local）の注記を表示と記録に残す（references/probe.md の 1 章）。送るかどうかは送信路が決め、モデルは next に従うだけ。

## 関連ケース

- `case-08_hook_not_confirmed.md`（同じくフック未確認で、登録した環境が staging のとき。送らない）
- `case-02_local_variants_no_args.md`（フックが有効な実行の local）
- 関連する試験: `test_scope_flow.RetestPlan.test_hook_not_confirmed_still_plans_local`, `test_probe_run.HandshakeTable.test_ac11_handshake_rows`
  - `test_scope_flow.RetestPlan.test_hook_not_confirmed_still_plans_local`: フック未確認でも local の動的確認を計画し、計画本文の検査の状態の行に FT-B2.hook を出す
  - `test_probe_run.HandshakeTable.test_ac11_handshake_rows`: witness の無い local は送る（行 hs-013・hs-014。hs-013 は表示にフック未確認〔local〕の注記を出す）。local 以外は witness が無ければ送信 0（行 hs-002）
