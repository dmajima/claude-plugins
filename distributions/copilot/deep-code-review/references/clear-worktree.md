# PR 用作業ツリーの整理

`PACKAGE_DIR` は本書のある references の親。利用者の指定と同じタスクだけを対象とする。

対象のタスク ID を明示し、元の作業先にある `progress.md` の対象ブランチ／基準コミットを照合する。旧領域と他タスクを探索・操作しない。Node.js 24 以上、Git 2.31 以上、Bash 4 以上を使う。

`.agent/.local/` に Git が追跡しているファイルか、経路にリンクがあれば止まる。Git の除外の設定に入っていないだけなら止まらず、`ignored` が `false` になる。一覧の取得では尋ねない。整理では、利用者の答えの記録が進捗に無いときだけ、[作業 ID と進捗の手順](../scripts/_shared/work/guide.md) の 3 節のとおり確かめてから続ける。

## 実行手順

### 1. 一覧取得

`REPO_ROOT` は対象リポジトリの確認済み絶対パスとする。

```bash
REVIEW_TASK_ID="<ID>" node "${PACKAGE_DIR}/scripts/worktree/review-tree.mjs" preview "${REPO_ROOT}"
```

終了値が 0 で有効な JSON を受け取れた場合だけ続ける。失敗時は一覧なしと扱わず停止する。理由コードで止まったときは、同じ手順の 5 節で引く。`sha256` は一覧の照合値。`rows` は改行で各行を分けたタブ区切り `branch_name\ttimestamp\tpath\thead`（古い順）。0 行なら「PR レビュー用の worktree はありません」と報告して終了。標準エラー出力の `途中の状態の作業ツリー` は、前の片付けが終わっていないもの。中身を使わず、そのことを添えて整理の対象に示す。

### 2. 削除対象の確認

`rows` を各行に展開して一覧に表示したブランチ・対象パス・head を示し、今回削除するものを質問機能または会話で確認する。全件は明示された場合に限る。件数が多い場合も全対象を提示し、省略しない。確認後に一覧が変わったら再度確認し、承認した一覧の `REVIEW_LIST_SHA` を再計算して勝手に置き換えない。

### 3. 削除実行

承認された作業 ID と手順 1 の `sha256` を、対象の呼び出しにだけ環境変数として渡す。シェルをまたぐ場合も以前の設定を流用しない。

```bash
# 一括削除
REVIEW_TASK_ID="<ID>" REVIEW_LIST_SHA="<承認した一覧のsha256>" bash "${PACKAGE_DIR}/scripts/worktree/teardown.sh" "${REPO_ROOT}" --all --apply

# 個別削除
REVIEW_TASK_ID="<ID>" REVIEW_LIST_SHA="<承認した一覧のsha256>" bash "${PACKAGE_DIR}/scripts/worktree/teardown.sh" "${REPO_ROOT}" "<branch_name>" --apply
```

### 4. 結果報告

終了値と削除済みの出力を照合し、確認できたブランチ名と件数を報告する。失敗時は自動で再実行せず、一覧を再確認して残件と未確認事項を区別する。`途中の状態で残っている` と出たら、消せないものが中にある。そのパスと、使っているアプリや端末を閉じてからもう一度頼めば続きから消えることを、利用者に伝える。
