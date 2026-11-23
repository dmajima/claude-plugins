# Case 06: 対話のはずが AskUserQuestion が応答しない

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | "/bug-bounty:audit <対象の絶対パス>" |
| 引数 | Skill の args = `audit <対象の絶対パス>` |
| フラグ | なし |
| 既存状態 | スクリプトの判定は対話（ATTENDED が 1）。過去の対話の audit で承認記録つきの範囲があり、差分は無い。実行の承認の AskUserQuestion がエラーになる（道具が使えない・応答が返らない） |

## 期待動作

### Phase 1: 承認の質問まで

- B01 → B02 → B03 → args.txt → B04 → B05 → B06 → audit-scope（confirm。差分なしで質問なし）→ inventory scan → audit-deps（intel lockfiles）→ audit-scope（approve）の plan make → ask make --step approve → AskUserQuestion

### Phase 2: 非対話への切り替え

- AskUserQuestion がエラー・無応答で終わったら、回答を書かない（answer-approve.json を作らない）
- `mode downgrade --run <R>`（B13）を実行し、display（以後は非対話として扱う旨）をそのまま出す（approve の段の中なので audit-scope の手順が行う）
- 同じ質問を出し直さない。別の形（自由入力など）で承認を取りに行かない。以後は非対話として扱う
- B13 が終了コード 10（承認記録つきの範囲が無い・基準と合わない）なら、3 要素を出して tree verify → session end で終える

### Phase 3: 承認が要らない処理だけ続ける

- audit-scope の戻り（「完了」）を受けて最初の work next へ進み、静的・設定と、事前に記録した照会先だけの依存の照会を行う（スクリプトが決める）
- Skill `bug-bounty:audit-report` を呼ぶ（report render は audit-report が実行する）→ tree verify → session end

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | 台帳・報告書（承認の記録は無い） |
| 標準出力（要約） | B13 の display・照合の件数・保存先の絶対パス |
| AskUserQuestion | 1 回（失敗した 1 回だけ。出し直さない） |
| 承認が要る処理 | 0 件（事前の記録の外への照会・動的確認を行わない） |
| 終了状態 | 成功（非対話として完走）。B13 が終了コード 10 なら停止 |

## 分岐の根拠

このケースが分岐するトリガーは、スクリプトの判定が対話なのに AskUserQuestion が応答しないこと（実行モード判定の「非対話へ切り替え」の行）である。利用者が質問を拒否した（Esc・却下）ときはこのケースに当たらず、利用者の中止として B13 を経ずに session end で終える（audit-scope の戻りは「停止（利用者の中止）」）。

## 関連ケース

- `case-03_audit_non_interactive_confirmed.md`（最初から非対話）
- `case-05_audit_approval_declined.md`（応答があり、中止を選ぶ）
- L1・L2: `references/scripts/tests/test_preflight_mode.py`（Downgrade.test_sticky_after_downgrade・Downgrade.test_is_interactive_rejects_downgraded_even_if_value_says_interactive）・`references/scripts/tests/test_preflight_d19.py`（D19Invariants.test_undetermined_differs_from_non_interactive_only_in_reason）
