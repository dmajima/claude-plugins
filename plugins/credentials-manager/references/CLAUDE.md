# credentials-manager の共通資料

## 目的と範囲

Claude Code と Codex の両方で使う。保管先と操作を明示した上で、認証情報の有無確認と管理手順を案内する。

## 原則

- 最初に利用中のホスト、保管先、操作と別名を確認する。
- OS の保管先はホスト別に区別し、従来の JSON は利用者が明示した場合だけ扱う。
- プレビューで値を要求しない。有無確認と変更は本人が非公開の対話端末で行う。
- 通知を登録・接続への許可とみなさない。
- 進捗と報告に秘密値、入力記録、再利用可能な許可を残さない。

## ナビゲーション

| 参照先 | 内容 |
|---|---|
| [completion-checklist.md](completion-checklist.md) | 管理・確認操作の完了判定 |
| [local-vault.md](local-vault.md) | OS 保管先のプレビューと本人による操作 |
| [scripts/](scripts/) | 同梱処理とその実行条件 |
| [templates/](templates/) | ルール文書の雛形 |
