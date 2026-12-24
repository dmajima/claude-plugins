# 共通ハーネスの操作

スキルから相対位置を確認し、`HARNESS` に [ハーネス操作](scripts/harness.mjs)、`WORK` に [進捗管理](scripts/work.mjs)、`SCREENS` に [画面の操作](scripts/screens.mjs) の絶対パスを指定する。`ROOT` は利用者が明示した Git リポジトリのルート。省略する場合はその worktree から実行する。別 worktree の進捗の自動共有は想定しない。

## プロジェクトの初期化と検査

```sh
node "$HARNESS" init --root "$ROOT" --host codex
node "$HARNESS" check --root "$ROOT" --host codex
```

1. 新規の `init` は初回コミットのある対象に限定する。選択したホストだけを指定する。`codex` は `AGENTS.md`、`claude` は `CLAUDE.md`、双方の依頼なら `both` を使う。既存本文を維持して索引へ誘導する。プレビューで対象を照合し、適用を依頼された場合だけ `init` に `--apply` を付ける。
2. `.agent/project.md` と `.agent/references/README.md` から仕様、詳細設計、導線、検証環境、規約、構成、決定、用語集に辿れる骨格を作成する。業務固有の内容は確認した資料に基づき追記する。規約は `.agent/references/conventions/README.md` を起点に読む。各フォルダの索引に文書を登録し、各文書には `title`、根拠となるパス `sources`、更新日 `updated` を記載する。未実装の仕様は `status: draft` と `sources: []` にする。秘密や個人設定を書かない。
3. `.agent/references/.sync-state.json` に開始時点のコミットを基準として記録する。初期化は文書の内容監査を含まない。既存の基準・閾値は書き換えない。既存の文書だけあり基準不在の場合、移行・復旧は停止し、元の基準の確認と全量監査を別途行う。移動だけで最新コミットに進めない。
4. `check` では索引、除外、基準 SHA の祖先関係を確認し、`drift` と `threshold`、`stale` を見る。`--host` で指定した入口の到達性も確認する。作業領域・管理ファイルのみのコミットを乖離数から除く。基準到達不能や不整合で失敗したら、再初期化せず報告する。鮮度は文書内容の正確さを保証しない。
5. `.agent/project.md` と `.agent/references/` は Git 管理する。`/.agent/.local/` は全体を除外し、既追跡の場合は作業を止める。不要なファイルをまとめて追加しない。

同期基準はこの案件の仕様書に反映したコード範囲を示す。プラグインの配布版、カタログの登録や個別タスクの完了に合わせて進めない。

## 基準からの差分と画面の状態

```sh
node "$HARNESS" changes --root "$ROOT"
node "$SCREENS" check --root "$ROOT"
```

- `changes` は、同期基準から HEAD までの差分を製品コード・画面の資料・管理ファイルに分けて出す。どちらも読み取り専用で、作業 ID もブラウザも要らない。
- 画面を登録した案件では、`harness.mjs check` の結果にも画面の状態が `screens` として加わる。台帳や画面設計書に不整合があれば失敗するが、乖離数は同じ出力で確認できる。画面を登録していない案件の結果は変わらない。
- 状態の読み方、登録・記録・修復の手順は[画面管理仕様](screen-spec.md)に従う。画面一覧は `.agent/references/design/README.md` にある。

## 作業の引き継ぎ

`work.mjs` は初回コミット済みの Git ルートで `.agent/.local/` 全体を除外し未追跡なら単体でも使える。別のプラグインで開始したタスクのために新たな索引や同期基準を作らない。成果物名はそのまま渡し、括弧や `#`、`%` はリンク生成時にエンコードする。

```sh
node "$WORK" start --root "$ROOT" --topic sample --goal "規約を確認し結果を保存する"
node "$WORK" resume --root "$ROOT" --task "$ID"
node "$WORK" update --root "$ROOT" --task "$ID" --sha "$SHA" --done "規約を確認した" --next "結果をレビューする" --status 引き継ぎ待ち --artifact "result.md"
```

- 新規依頼に限り `start` を使う。`start` と `update` はプレビュー後に、適用範囲が確定したら `--apply` を追加する。`.agent/.local/work/` 内の同じ作業フォルダに `progress.md` と成果物を置く。
- `resume` では指定された作業 ID、進捗の目的、ブランチ、基準、相対リンク先を確認し、進捗本文の読み取り時の SHA-256 を保持する。作業を特定できなければ停止する。別ホストの許可は再利用しない。
- [進捗の読み取り](scripts/progress-anchor.mjs) では `- 対象ブランチ／基準コミット　<branch> / <SHA>` または旧形式 `対象　<branch> / 基準コミット <SHA>` のいずれかを 1 行だけ記録する。現在のブランチに一致し、SHA が 7 桁以上で一意に確定できる HEAD 自身またはその祖先であることを確認する。複数の対象行やリンク先の欠落があれば停止する。旧形式は書き換えず、既存の `資料(1).md` と `資料%281%29.md` は同じ成果物として扱う。
- `update` は読み取り時のハッシュを `--sha` で渡し、完了事項、次の作業、状態（進行中・保留・引き継ぎ待ち・完了）を記録する。`--artifact` は任意で、タスク内に存在する成果物の相対パスのみを指定する。競合時は既存本文を保持し、下書きを照合してから作業を再開する。
