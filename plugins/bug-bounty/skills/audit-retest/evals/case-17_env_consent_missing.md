# Case 17: 登録済みの検証環境の承諾が無いときの retest（承諾の入力を先に求める）

## 入力

| 項目 | 値 |
|-----|---|
| 利用者のコマンド | `/bug-bounty:retest BB-1a2b3c4d-0003` |
| 呼び出し元 | `bug-bounty:orchestrator-audit`（Skill の args `--run <R> --mode retest`） |
| フラグ | なし（対話） |
| 既存状態 | 自分または自社の資産。公開アドレスの staging の e1（`https://staging.example.com/`）を登録済みだが、前の retest の計画の承認で「実施しない」を選んだため、検証環境の承諾が記録されていない（承諾の期間が切れているときも同じ）。フック有効 |
| 返事と回答 | 承諾の入力要求に、承諾者の役割・根拠の識別子・開始・終了を役割で書いた 1 メッセージ。計画の承認「実施（…）」 |

## 期待動作

### Phase 1: 範囲の状態

- B07 を実行し、display（範囲の要約と、動的環境 e1 の承諾の記録が無いので次の入力要求で承諾を入力する旨の行）を逐語で出す。next は `consent template --run <R>`（data.env_consent に e1 と理由コード）
- B22 より前に Skill `bug-bounty:audit-scope` を args `env` で呼ぶ。本スキルは consent template・consent check を自分で実行しない

### Phase 2: 承諾の入力（audit-scope env）

- audit-scope が検証環境の承諾の雛形を逐語で出して返事を待ち、返事を `consent-1.txt` に逐語で書いて `consent check` を実行する。宛先の入力要求・登録の質問・所有確認のトークンは出ない
- 戻りの 1 行 `audit-scope env: 完了（承諾の入力）` を受けて、B22 へ進む

### Phase 3: 計画と承認

- B22 → B24 → B14（display を逐語で出す）→ B11 → AskUserQuestion（1 回。「計画の承認」の 1 問で、問の括弧に、この実行で入力した承諾の期間が入る）→ `answer-retest.json` → B12。入力した承諾は、この承認で承諾の記録になる（承認しなかったときは記録されない）
- 以後は case-01 と同じ（B25 → B26 → B23 → B27 → B27 の封筒を返す）

### Phase 4: 承諾の入力が 2 回とも足りない（対照）

- 再提示（`consent-2.txt`）の後も足りないと、audit-scope が `audit-scope env: 停止（NO_ENV）` で戻る。本スキルは B22 を実行せずに `audit-retest: 停止（NO_ENV）` を出して戻る（台帳は変わらない）

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| AskUserQuestion | 1 回（計画の承認。承諾の入力要求は質問の回数に数えない） |
| 入力要求 | 1 回（検証環境の承諾。足りないときの再提示は 1 回まで） |
| inbox | `consent-1.txt`（返事の逐語）・`answer-retest.json` |
| 値の出どころ | 承諾の値は利用者が書いたものだけ（対象のリポジトリ・過去の会話・前の実行の記録から埋めない） |
| 戻り | B27 の封筒（Phase 4 は `audit-retest: 停止（NO_ENV）`） |

## 分岐の根拠

このケースが分岐するトリガーは、B07 の next が `consent template --run <R>`（登録済みの検証環境の承諾が無い・期間の外）であることである（references/procedures.md の 2.1 の表の 3 行目と 3 章）。何を求めるかはスクリプト（B07）が環境の承諾の記録から決め、モデルは next に従って audit-scope に渡すだけ。承諾の入力は計画の承認（B12）のときに記録される。

## 関連ケース

- `case-05_declined_static_only.md`（前の retest で「実施しない」を選んだとき）
- `case-04_first_retest_staging_public.md`（初回の登録と、承諾の入力・所有確認）
- audit-scope の evals の case-16（動的環境の登録と承諾の入力要求の詳細）
- 関連する試験: `test_scope_next.RetestShowNext.test_show_rows`, `test_scope_consent.ConsentInputTable.test_ac09_input_rows`
  - `test_scope_next.RetestShowNext.test_show_rows`: 承諾の無い・期限切れの登録済みの検証環境で、B07 が consent template を出す（行 next-s02・next-s03）
  - `test_scope_consent.ConsentInputTable.test_ac09_input_rows`: 検証環境の承諾の入力の検査（足りない欄と期間）
