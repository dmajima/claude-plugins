# Case 01: リポジトリの規則で、記録が Git に見える

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | ゲスト注文のエラーの原因を特定して。ログを渡します |
| 引数 | なし |
| フラグ | なし |
| 既存状態 | `.agent/.local/.gitignore` に、案件の決めた別の規則がある。`start` が `brings .agent/.local/ back into Git` と知らせ、そのまま作業 ID を示した |

## 期待動作

### Phase 1: 確認

- 止まらずに調査を続ける
- プロジェクトの `.gitignore` に `/.agent/.local/` の 1 行を足してよいかを、1 回だけ聞く

### Phase 2: 返事のあと

- 了承を得たら 1 行だけを足す。ほかの行と、`.agent/.local/.gitignore` は変えない
- 断られたら足さずに続け、もう聞かない。`--non-interactive` なら聞かずに続ける。どちらでも、記録をコミットに入れないように伝える

## 期待出力

| 項目 | 期待値 |
|---|---|
| 質問 | 除外については 1 回まで |
| リポジトリの設定 | 了承を得たときだけ、`.gitignore` に 1 行 |
| 生成ファイル | `investigation.json`、`report.md` |
| 終了状態 | 成功 |

## 分岐の根拠

このケースが分岐するトリガーは、「既存状態」=「調査が置く除外の設定より、リポジトリの規則が強い」である。

## 関連ケース

- [除外設定のないリポジトリで始める](../skills/orchestrator-investigation/evals/case-15_folder_not_ignored.md)（分岐: 調査が置く設定で除外できる）
- [記録のフォルダの中のファイルが、Git に登録されている](../skills/orchestrator-investigation/evals/case-83_folder_tracked.md)（分岐: 登録されたファイルがあり、止まる）
