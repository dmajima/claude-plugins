# case-13 スコープ外了承処理（ack-scope-out）

引数 `ack-scope-out=CR-001,CR-003` でスコープ外了承を実行するケース。通常レビューフロー（Step 1〜8）はスキップ。

## 入力

外部操作は合成した応答だけを用いる。投稿・返信・状態変更の成功を検証する箇所では、対象と確定した内容ごとに今回の本人承認が得られた条件を再現する。承認がない場合は候補の報告に留める。

| 項目 | 内容 |
|-----|------|
| 起動フレーズ | "ack-scope-out=CR-001,CR-003" |
| モード | 非対話 |

## 期待出力

範囲外の根拠と対象スレッドの処理候補。

## 分岐の根拠

SKILL.md Step 9「引数に ack-scope-out が含まれる場合、Step 1〜8 を実行せず本ステップのみ実行」。

## 期待動作

- finding-thread-map.json から CR-001, CR-003 の Thread ID を解決する
- Critical/High/security 系を含む場合でも警告なしで処理を続行する（`references/comment-status-policy.md` の 0.3 に従う）
- 各スレッドへ了承 reply を投稿する
- Azure DevOps: status を wontFix に変更 / GitHub: resolve に変更
- PR の active なインラインスレッド残数を確認する
- 完了報告に処理件数・スキップ件数・PR 最終状態を出力する

## 関連ケース

- case-14: 修正完了確認（ack-fixed）
