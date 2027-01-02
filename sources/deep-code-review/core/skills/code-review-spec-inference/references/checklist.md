# code-review-spec-inference 達成チェックリスト

`code-review-spec-inference` スキルが **出力 JSON を返却する前** に通過すべきルール群。
ID 体系・SSOT は `${PACKAGE_DIR}/references/skill-rules-matrix.md` を参照。

> **確認タイミング**: Step 5（矛盾事項の検出）完了後、出力 JSON 返却前。
> **未通過時**: 該当項目を解消してから返却する。

---

## A. Universal ルール（全スキル共通）

> 規範本文・達成基準は **`${PACKAGE_DIR}/references/universal-rules.md`** を参照（プラグイン内 SSOT）。
> 適用範囲は `${PACKAGE_DIR}/references/skill-rules-matrix.md` セクション8 を参照。

本スキルに適用される Universal ルールは **U1〜U8 / U12 / U14〜U16**（一覧・達成基準は `${PACKAGE_DIR}/references/universal-rules.md` の U マップ表）。**U9 / U10 / U11 / U13 は本スキル適用外**（`skill-rules-matrix.md` セクション8 脚注）。U15（信頼度付与）・U16（防御コード削除の回帰検出）はレビュー指摘生成・コード差分評価を行う場合のみ適用（本スキルは通常それらを行わないため実質対象外）。

---

## B. Inference ルール（推論支援スキル固有）

```
[ ] (I1)  情報源の優先順位（仕様書 > description 構造化見出し > 外部リンク > リポジトリ内資料 > 過去コメント > Bot 過去レビュー）に従っている
[ ] (I2)  外部 fetch は safe-external-fetch.md のドメインホワイトリスト方式に厳密準拠している
[ ] (I3)  取得結果に comment-sanitization.md のサニタイズ規則を適用している
[ ] (I4)  複数情報源間の矛盾を検出し、出力 JSON `conflicts` フィールドに格納している
[ ] (I5)  出力 JSON が 5 フィールド構造（expected_behavior_summary / requirements / acceptance_criteria / conflicts / sources_used）になっている
```

---

## C. 出力 JSON チェック

[出力検査](../../../scripts/validation/validate-output.mjs) で JSON 構文、必須キー、参照元の種別と優先度、外部リンクの取得状況、認証情報の混入候補を確認する。失敗時は出力内容を表示せず補正する。`node` を使えないか、その実行が許可されないときは、同じ項目を読んで確かめ、検査が未実施であることを JSON とは別に親へ伝える。

```bash
printf '%s' "$OUTPUT_JSON" | node "$PACKAGE_DIR/scripts/validation/validate-output.mjs" spec
```

---

## D. 未通過時の対応

| 未通過 ID | 対応 |
|----------|------|
| I1 | 情報源の優先順位を再評価し、出力の `sources_used` を並べ替え |
| I2 | ホワイトリスト不一致 URL を fetch 対象から除外、`sources_used.fetch_status` を "skipped" に |
| I3 | 取得資料に comment-sanitization.md セクション3-4 を再適用 |
| I4 | 矛盾検出ロジックを再実行し `conflicts` フィールドを更新 |
| I5 | 出力 JSON のスキーマを修正（5 フィールド構造） |
| U12 | 認証情報パターンを伏字化（comment-sanitization.md セクション3-4 参照） |

---

## E. 関連リファレンス

- `${PACKAGE_DIR}/references/skill-rules-matrix.md` — 全スキルのルール ID 体系
- `${PACKAGE_DIR}/references/safe-external-fetch.md` — 外部 fetch 安全方針
- `${PACKAGE_DIR}/references/comment-sanitization.md` — サニタイズ・機密文字列伏字化
- `${SKILL_DIR}/references/expected-behavior.md` — 期待挙動推論ロジック詳細
- `${SKILL_DIR}/SKILL.md` — 本スキルの実行フロー・出力フォーマット
