# 既存 JSON 保管先の管理への引き継ぎ（本人が指定した既存ストア）

[参照手順](claude-store.md) と [管理手順](../../credentials-manager/references/claude-store.md) を分ける。新規登録・変更・削除・修復を利用者が明示した場合に限り、元の依頼範囲を確認して管理手順に進む。候補がない、値を検知した、JSON が壊れているという理由だけで引き継がない。

操作名と公開できる別名だけを伝える。例は `credentials-manager:credentials-manager` に `Claude Code の既存 JSON 保管先 update name:example-dev` を渡す。Codex はスキル名にドル記号、Claude Code はスラッシュを付ける。値・マスクした断片・URL・入力履歴・生のエラー・承認は渡さない。受け手は保管先・操作・対象を再確認し、条件が不足していれば停止する。

実値が届いた場合は引き継がず終了する。管理側からも会話で値を要求しない。本人による入力は非公開端末の非表示入力に限る。
