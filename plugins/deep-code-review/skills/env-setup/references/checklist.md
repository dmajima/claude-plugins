# env-setup 達成チェックリスト

`env-setup` スキルが **完了報告を返却する前** に通過すべきルール群。
ID 体系・SSOT は `${PACKAGE_DIR}/references/skill-rules-matrix.md` を参照。

> **確認タイミング**: 確認モード or インストールモードの完了直前。
> **未通過時**: 該当項目を解消してから報告する。

---

## A. Universal ルール（全スキル共通）

> 規範本文・達成基準は **`${PACKAGE_DIR}/references/universal-rules.md`** を参照（プラグイン内 SSOT）。
> 適用範囲は `${PACKAGE_DIR}/references/skill-rules-matrix.md` セクション8 を参照。

本スキルに適用される Universal ルールは **U1〜U8 / U12〜U16**（一覧・達成基準は `${PACKAGE_DIR}/references/universal-rules.md` の U マップ表）。**U9 / U10 / U11 は本スキル適用外**（`skill-rules-matrix.md` セクション8 脚注）。U15（信頼度付与）・U16（防御コード削除の回帰検出）はレビュー指摘生成・コード差分評価を行う場合のみ適用（本スキルは通常それらを行わないため実質対象外）。

---

## B. Environment ルール（環境構築スキル固有）

```
[ ] (E1)  明示指示なしの場合は確認モード（存在確認のみ）で動作している
[ ] (E2)  インストール実行前に対話でユーザー承認を取っている
[ ] (E3)  管理者権限が必要な場合、自動昇格せず実行コマンドをユーザーに提示している
[ ] (E4)  OS と選択した操作、本人が承認した導入手段・範囲を照合している
[ ] (E5)  個別スキル経由の独自インストール（winget / npm install -g 等）が発生していない
[ ] (E6)  新規ツール追加時は references/tools-catalog.md を更新している
```

---

## C. 完了報告チェック

[出力検査](../../../references/scripts/validation/validate-output.mjs) で`## env-setup 結果` 内の結果見出しと本文、失敗時の同じ節内の推奨対応と本文、認証情報の混入候補を確認する。今回の実行記録も照合し、自動昇格を行っていないことを確認する。利用者の全シェル履歴は読み取らない。

```bash
printf '%s' "$REPORT" | node "$PACKAGE_DIR/references/scripts/validation/validate-output.mjs" env
```

---

## D. 未通過時の対応

| 未通過 ID | 対応 |
|----------|------|
| E1 | 確認モードへ切り替えて再実行（インストールはユーザー承認後のみ） |
| E2 | 対話で承認を取得してから再実行 |
| E3 | 管理者昇格が必要なコマンドはユーザーに案内し、自動実行を中止 |
| E4 | 対応する導入手段と承認範囲を確認し、無断で再試行・変更しない |
| E5 | 他スキルの独自インストールを禁止し、本スキル経由に統合する旨をユーザー報告 |
| E6 | tools-catalog.md に追加してから運用継続 |

---

## E. 関連リファレンス

- `${PACKAGE_DIR}/references/skill-rules-matrix.md` — 全スキルのルール ID 体系
- `${SKILL_DIR}/references/tools-catalog.md` — 管理対象ツールの詳細カタログ
- `${SKILL_DIR}/SKILL.md` — 本スキルの実行フロー・実行モード判定
