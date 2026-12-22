---
description: Claude Code の既存 JSON 保管先の参照・登録・変更・削除・修復の手順を確認する。値は入力しない。
argument-hint: "[list|add|update|delete|repair] [公開可能な別名]"
---

# 既存の認証情報を管理する

引数 `$ARGUMENTS` は操作と公開可能な別名だけを受け付ける。入力に値があれば復唱・転送せず停止する。本人の専用端末以外で秘密値を求めない。

1. 対象を確認する。通常の OS 保管先の依頼は [共通手順](../../references/local-vault.md) を使い、旧保管先を調べない。既存 JSON 保管先を利用者が明示した場合のみ次に進む。
2. 引数が空なら、一覧・追加・編集・削除・修復・終了の選択肢を提示する。不明な入力は操作名だけを確認する。保管先のスコープと操作を確認できない場合は終了する。
3. [参照手順](../../skills/credentials-reader/references/claude-store.md) または [管理手順](../../skills/credentials-manager/references/claude-store.md) に引き継ぐ。次の引数に値や URL を足さない。

| 選択 | 委譲先 |
|---|---|
| 一覧 | `Skill(skill: "credentials-manager:credentials-reader", args: "Claude Code の既存 JSON 保管先 list")` |
| 追加 | `Skill(skill: "credentials-manager:credentials-manager", args: "Claude Code の既存 JSON 保管先 save")` |
| 編集 | `Skill(skill: "credentials-manager:credentials-manager", args: "Claude Code の既存 JSON 保管先 update")` |
| 削除 | `Skill(skill: "credentials-manager:credentials-manager", args: "Claude Code の既存 JSON 保管先 delete")` |
| 修復 | `Skill(skill: "credentials-manager:credentials-manager", args: "Claude Code の既存 JSON 保管先 repair")` |

4. 引数指定時も管理側で対象と操作範囲を確認し、削除・修復は直前に個別の明示承認を得る。実行は本人が非公開端末で行う。確認不能・非対話時は処置しない。
5. [完了前チェック](../../references/completion-checklist.md) で結果を照合し、必要ならメニューへ戻る。操作ごとに確認し、以前の承認を使い回さない。
