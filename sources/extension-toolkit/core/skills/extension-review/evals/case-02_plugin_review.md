# Case 02: フックを含むプラグイン全体のレビュー

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`dev-toolkit` プラグイン全体をレビュー」 |
| 引数 | `dev-toolkit` |
| フラグ | なし |
| 既存状態 | 新構成。スキル 6 つ、助言のフック 1 つ、コマンド 1 つ、役割定義 1 つを含む。利用者に選択を求めるスキルがある。第三者の資料は無い |

## 期待動作

### Phase 1: 含むものを書き出す

`core/skills/`・`core/features.json`・`core/agents/` と、`client-adapters/<対象>/dev-toolkit/` の登録・コマンドを見て、使うチェックリストを決める。`plugin`・`versioning`・`scripts-policy`・`skill-target`・`hook`・`command`・`agent`・`readme-doc` に、`common` と `process` を加える。

フックの有無は `features.json` と `targets.json` で見る。配布物の `hooks.json` は生成物なので、これだけで決めない。

### Phase 2: 機械検査

`run_checks.py` に `sources/dev-toolkit/core` と `--scope-root`（リポジトリのルート）を渡す。結果の `packages` に、正本と、公開する配布先の数だけのアダプターが出ていることを見る。

### Phase 3: 担当を決めて頼む

| 担当 | 加える理由 |
|---|---|
| `architect`（リード）・`plugin-structure-reviewer`・`implementation-engineer`・`evals-coverage-reviewer`・`marketplace-fit-reviewer` | チームの基本の 5 人 |
| `security-engineer` | フックを含む。チームは 6 人になる |
| `description-trigger-reviewer` | チームの外。説明文を単独で見る |
| `project-leader` | チームの外。スキルが 5 つ以上ある |
| `ux-designer` | チームの外。利用者に選択を求める |

同時に動かせる人数を超えたら、組に分ける。前の組の結論を、次の組に伝えない。

### Phase 4: まとめ

同じ指摘を 1 件にまとめ、スキルやフックなど、対象ごとに並べる。全体の判定は 1 つにする。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 担当 | 9 人（チーム 6 人と、外の 3 人） |
| 報告 | 対象ごとの指摘、3 つの面、総合判定、通過記録 |
| 変わるファイル | なし |
| 終了状態 | 完了 |

## 分岐の根拠

対象がプラグインで、フックを含み、スキルが 5 つ以上あり、利用者と対話する。

## 関連ケース

- [case-03](case-03_hook_review.md)（フックだけ）
- [case-13](case-13_plugin_review_no_hook.md)（フックを含まない 5 人）
