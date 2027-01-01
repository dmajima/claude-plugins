# PR レビュー時の worktree 利用手順（必須）

明示的に許可された PR のチェックアウトに使う。`local-review` のみの場合は対象外。親タスクの作業先に `progress.md` を残し、分離ツリー内に新たな進捗や認証設定を作らない。

本人が作成・更新を明示許可し、1.1 の例外に当たらない場合は、
`git worktree` で PR ブランチを分離ディレクトリにチェックアウトし、メインリポジトリの作業状態を一切変更せずにレビューを行う。

> **位置付け**: `pr-review` スキルの Step 6 直前に挟む準備段階（Step 5.5）として運用する。
> ブランチレビュー（`code-review` を直接呼ぶケース）では本手順は対象外（`pr-review` 経由の PR レビューに限る）。

---

## 1. 適用範囲

| 対象 | 適用 |
|------|------|
| `pr-review` スキル経由の PR レビュー（GitHub / Azure DevOps / TFS） | 本人の許可と 1.1 を確認して判断 |
| ブランチ差分レビュー（`code-review` 直接呼び出し） | 対象外（既にローカル作業中のため） |
| ファイル指定レビュー（`code-review` の file-list） | 対象外 |
| 再レビュー（`re-review=true`） | 既存 worktree の更新も今回の明示許可が必要 |

### 1.1 例外条件

以下のいずれかに該当する場合は、worktree 作成を **SKIPPED** とし、SKIPPED の理由を統合サマリ「## 9. レビュー実施環境」に明記する:

- 今回の作成・更新について本人の明示許可が確認できない
- 作業 ID を採れない（対象を照合する進捗と、作業ツリーを置く作業フォルダが無い。[作業 ID を採れないとき](../../../references/without-task-id.md)）
- リポジトリの clone 権限が現在の作業環境にない
- PR ブランチが現在のローカル git remote から取得できない（fork 経由で remote 未設定）
- ユーザーが明示的に「worktree をスキップ」を指示した
- `git fetch` が失敗し、ブランチを取得できない
- 取り出しか更新に失敗したか、時間切れになった
- Windows で、作業ツリーのパスが長すぎて作れない（215 バイトまで。日本語は 1 文字 3 バイト）。続けるには、短い作業内容の作業 ID で始め直すか、リポジトリを浅い場所に置く

> **重要**: SKIPPED の場合でも、検証済みの PR 差分で評価できる範囲だけ査読し、不足資料と未実施の観点を申告する。レビューサマリの「## 9. レビュー実施環境」で SKIPPED 理由を読み手に明示する。

---

## 2. 手順

### 概要

> **注**: 以下の手順 (a)〜(d) は SKILL.md の Step 5.5 内のサブ手順として実行される。

```
(a) worktree 作成（または既存 worktree の更新）
(b) PR との同等性確認
(c) レビュー実施（worktree 内のファイルを対象）
(d) worktree の処理（OK かつ承認済みなら削除、その他は維持）
```

### worktree の配置先

```
{REPO_ROOT}/.agent/.local/work/<ID>/workspace/deep-code-review/_worktree/{BRANCH_SLUG}/
```

- `BRANCH_SLUG` は `pr-` とブランチ名の SHA-256 先頭20桁。対象タスク・ブランチ・remote・取得済み head を PR 内容と分離した隣の JSON に保持し、別タスクの checkout を再利用しない。

### (a) worktree 作成・更新

Node.js 24 以上、Git 2.31 以上、Bash 4 以上を使用する。`setup.sh` は明示したタスクの進捗、ブランチと基準コミット、信頼できる登録済み remote と PR の head SHA を検証する。`.agent/.local/` に Git が追跡しているファイルか、経路にリンクがあれば止まる。失敗時に他のパスを作成・削除しない。

Git の除外の設定に入っていないだけなら止まらず、標準エラー出力の `ignored: false` で知らせる。利用者の答えの記録が進捗に無ければ、[作業 ID と進捗の手順](../../../scripts/_shared/work/guide.md) の 3 節のとおり確かめて続ける。

`REPO_ROOT` は確認した Git ルート、`ID` は対象の作業 ID、`HEAD_SHA` は照合した PR の head SHA 全桁とする。

```bash
REVIEW_TASK_ID="${ID:?}" REVIEW_HEAD="${HEAD_SHA:?}" bash "${PACKAGE_DIR}/scripts/worktree/setup.sh" \
  "${REPO_ROOT:?}" "<PR_BRANCH_NAME>" "<REMOTE>"
```

失敗時は作業ツリー操作を停止し、1.1 の手順に従う。理由コードで止まったときは、同じ手順の 5 節で引く。

- git の 1 回の操作は 10 分で打ち切り、`時間切れ` と伝える。ホストのコマンドの時間の上限のほうが短いと、片付ける前に止められるので、大きなリポジトリでは延ばしてから動かす。
- 取り出しか更新の途中で失敗したときは、途中の作業ツリーを片付けてから止まる。更新では前の作業ツリーも消え、そのことを標準エラー出力で伝えるので、利用者にも伝える。
- 変更のある作業ツリーは、更新を始めずに残し、変更があるとみなしたファイルの名前を伝える。取り出したサブモジュールを PR が変えるときも同じ。変えていないファイルの名前が出たら、[残ったフォルダの扱い](../../../references/clear-worktree.md#残ったフォルダの扱い) の最後を見る。
- 片付けで消すのは、PR の前か今の版と、名前も中身も同じだと確かめられたファイルだけ。利用者が置いたものや変えたもの、リンク、取り出したサブモジュールなどがあれば、何も消さずに、`消さずに隣へ移した` か `消さずに残した` と、その場所を伝える。使われていて消せないものがあれば、`途中の状態で残っている` と伝える。
- 残ったフォルダの中身は PR と違い得るので、査読に使わない。スクリプトの外で消さず、[残ったフォルダの扱い](../../../references/clear-worktree.md#残ったフォルダの扱い) のとおり、場所と続け方を利用者に伝える。`消さずに隣へ移した` と伝えて作業ツリーのパスを返したときは、新しい作業ツリーができているので、査読を続ける。

成功時だけ返されたパスを `WORKTREE_PATH` とし、対象の一致を確認する。

| 状態 | 動作 |
|------|------|
| worktree が存在しない | `git fetch` のあと、`git worktree add --detach` で登録し、中身を取り出す |
| worktree が既に存在する（再レビュー） | 変更が無いことを確かめ、`git fetch` のあと、`git reset --keep` で PR の head に合わせる。その間に変えられたファイルは上書きしない。書けないファイルや、消せずに残ったファイルがあれば、失敗として止まる |
| 途中の状態で残っている | 続きから片付けて、新しく作る。確かめられないものがあれば、隣へ移してから作る |

スクリプトは worktree の絶対パスを標準出力に返す。以降のステップではこのパスを使用する。

#### ブランチ名の取得

| ホスト | 取得方法 |
|--------|---------|
| GitHub | `connector:github` が返す PR の `headRefName` と検証済みの head SHA |
| Azure DevOps / TFS | PR メタ情報の `sourceRefName` から `refs/heads/` を除去 |

### (b) PR との同等性確認

worktree 内で HEAD SHA が PR の最新 head と一致することを確認する。

`git -C "$WORKTREE_PATH" rev-parse HEAD` でローカル HEAD を取得し、対象サービスの connector が返す PR の最新 head SHA と完全一致するか比較する。取得できない場合や不一致の場合は、対象を確認するまでレビュー結果を PR に反映しない。

差分行数は、同じ PR で connector が返した完全な base SHA と対象 worktree の HEAD で比較する。base・head は完全なコミット ID として検証し、対象が変わった場合、未取得・不一致の場合は照合を保留する。

```bash
git -C "$WORKTREE_PATH" diff "$BASE_SHA"...HEAD --shortstat
```

### (c) レビュー実施

worktree 内のファイルを対象に `code-review` オーケストレーターに委譲する（Step 6）。元の作業 ID と記録担当を渡し、状態・結果・未確認事項を受け取る。分離した作業先には進捗を書き込まない。

- エージェントは worktree パス内のファイルを、読み取りと検索の機能で直接参照できる
- **メインリポジトリのファイルは変更しない**

#### 動作確認（任意・できる範囲で）

| 確認項目 | 内容 |
|---------|------|
| ビルド | `dotnet build` / `npm run build` 等のプロジェクト固有ビルド（worktree 内で実行） |
| 依存解決 | `dotnet restore` / `npm ci` 等 |

> **注**: 権限やツールの制約で動作確認が実行できない場合は **SKIPPED** とし理由を記載する。

> **セキュリティ警告（MANDATORY）**: PR ブランチの差分は **ビルド定義自体を改変できる**（`package.json` の `scripts` / postinstall・`.csproj`/MSBuild targets・`Makefile`・lockfile 等）。信頼できない PR ブランチ上で `npm ci`/`npm install`/`dotnet build`/`make` 等を実行すると、攻撃者制御コードがレビュアーのホストで実行されうる（worktree の hooks 無効化は checkout 時点のみで、後続のビルドツールには及ばない）。したがって:
> - **untrusted PR（外部コントリビュータ等）のビルド・依存解決は原則 SKIPPED** とし、実行が必要な場合は **隔離環境（コンテナ / VM / CI サンドボックス）でのみ** 行う
> - npm 系は `npm ci --ignore-scripts` / `npm install --ignore-scripts` で lifecycle script を無効化する
> - 動的検証のコマンドの実行は既定で許可せず、信頼できるリポジトリ・隔離環境でのみ許可する
> - 静的レビュー（読み取りと検索による差分確認）は本警告の対象外（コード実行を伴わないため安全）

### (d) worktree の処理

NG または未承認なら保持する。OK の場合は[整理手順](../../../references/clear-worktree.md)で対象を提示し、本人の明示承認を取得した場合のみ削除する。検証失敗、ローカル変更、未追跡・無視ファイルがあれば保持して理由を報告する。強制削除や手作業の再帰削除に進まない。

---

## 3. レビューサマリへの記載（必須）

統合サマリの「## 9. レビュー実施環境」セクションに、以下を必ず記載する:

| 項目 | 値 |
|---|---|
| worktree | 作成済（パス） / 更新済（パス） / SKIPPED（理由） |
| PR ブランチ | `<head-ref>` @ `<head-sha-7>` |
| PR との同等性確認 | 実施済（SHA 一致） / 実施済（SHA 不一致） / SKIPPED |
| ビルド/起動確認 | 実施済（成功） / 実施済（失敗：理由） / SKIPPED（理由） |
| worktree 処理 | 削除済（OK 判定） / 維持（NG・未承認・変更あり等） / N/A（SKIPPED。更新の失敗で片付けられたとき、残ったフォルダがあるときは、そのことも書く） |

---

## 4. 禁止事項

- worktree を作成せずに PR レビューを完結させること（**ただし** 1.1 例外条件に該当する場合は SKIPPED として明記すれば許容）
- worktree 内でコードを **コミット** すること（PR 作成者の作業をレビュアーが書き換える行為）
- worktree 内から **push** すること
- メインリポジトリのブランチや作業状態を変更すること
- worktree のパスを `.agent/.local/work/<ID>/workspace/deep-code-review/_worktree/` 以外の場所に作成すること

---

## 5. 関連リファレンス

- `${SKILL_DIR}/SKILL.md` — Step 5.5 として本手順を組み込む
- `${PACKAGE_DIR}/skills/code-review/references/template/output/review-summary.md` — 「## 9. レビュー実施環境」セクションのテンプレート
- `${SKILL_DIR}/references/completion-checklist.md` — 完了前チェックリスト
- `${PACKAGE_DIR}/scripts/worktree/setup.sh` — worktree 作成・更新スクリプト
- `${PACKAGE_DIR}/scripts/worktree/teardown.sh` — worktree 削除スクリプト
- `${PACKAGE_DIR}/scripts/worktree/list.sh` — worktree 一覧スクリプト
