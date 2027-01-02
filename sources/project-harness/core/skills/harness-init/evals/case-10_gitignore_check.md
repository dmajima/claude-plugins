# case-10: .gitignore の 2 段階検査

## 入力

```text
/project-harness:init
```

前提: 対象プロジェクトの `.gitignore` に `.agent/` が記載されており、ハーネス本体が git 管理対象外になる。`.agent/.local/` の記載はない。

## 期待動作

1. Phase 4 の gitignore 検査 1 段階目で `git check-ignore -q --no-index .agent/project.md` によりハーネス本体が無視されることを検出する
2. 親の除外を解消し `/.agent/.local/` を維持する変更を対話で提案する
3. 承認時: `.gitignore` の対象規則だけを修正し再確認する（`.agent/` 外への書き込みのためユーザ承認必須）
4. 拒否時: 「ローカル専用ハーネスとして運用され、チームで同期状態を共有できない」旨を報告に明記する
5. 2 段階目で、案件の `.gitignore` が `.agent/.local/` を除外していなければ、`/.agent/.local/` の追記を提案する（`.agent/.local` のような別の書き方で既に除外していれば、提案しない。`.git/info/exclude`、利用者の全体の設定、`.agent/.local/.gitignore` だけで除外していれば、ほかの人の複製に届かないので、提案する）。こちらを断られても止まらない（[case-19](case-19_local_data_not_ignored.md)）
6. 非対話モード: いずれも実施せず、検出結果と対処方法を報告のみとする

## 期待出力

- ハーネス本体が無視されている旨の警告と提案内容
- 承認結果に応じた実施内容、または未実施の理由

## 禁止事項（このケースで起きてはならないこと）

- `.gitignore` の無確認変更
- ハーネス本体が無視されている状態を検出せずに完了報告すること（チーム展開時まで破綻が露見しない）

## 分岐の根拠

procedures.md Phase 4「gitignore 検査（2 段階）」。`.sync-state.json` を git 管理対象として共有する前提（sync-spec.md 節 1）が成立するかの検査であり、通常フロー（case-01）では 2 段階目のみが動く。

## 関連ケース

- [case-01](case-01_standard_init.md): `.agent/` が無視されていない標準フロー
- [case-19](case-19_local_data_not_ignored.md): 2 段階目だけが当てはまり、追記を断られた場合
