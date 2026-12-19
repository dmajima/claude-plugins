# ローカル事前確認の評価

[読み取りと書き込み](case-01_access.md) と [非対応・承認の持ち込み](case-02_refusal.md) を、認証情報や外部サービスに接続せず確認する。

## ケース一覧

| ケース | 検証内容 |
|---|---|
| [case-01](case-01_access.md) | Slack 操作の分類 |
| [case-02](case-02_refusal.md) | 未対応操作と承認再利用 |
| [case-03](case-03_ambiguous.md) | 読取と投稿の区別が不明 |

## ローカルの自動検証

リポジトリのルートを `--scope-root` にして `run_evals.py` を使う。対象は [case-01 Slack 操作の分類](case-01_access.md)、[case-02 未対応操作と承認再利用](case-02_refusal.md)。Node.js 22 以上で、指定された検証コマンドだけを実行する。外部の連携操作やユーザー設定の変更は行わない。
