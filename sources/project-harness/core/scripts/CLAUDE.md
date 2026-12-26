# scripts/

## 目的

`project-harness` プラグインの実行スクリプト。業務単位ごとにサブフォルダで分類する。

## ファイル一覧

| パス | 用途 | 呼び出し元 |
|------|------|-----------|
| [harness.mjs](harness.mjs) / [work.mjs](work.mjs) | 中立ハーネスの初期化・検査・基準からの差分の分類、作業進捗管理（Node.js 22 以上） | 全スキル |
| [screens.mjs](screens.mjs) | 画面の検査・候補の一覧・登録・解除・記録・管理欄の更新。書き込みはプレビューのあとに `--apply --expect` で行う | 全スキル |
| [screens/registry.mjs](screens/registry.mjs) | 台帳の形式の検査と書き出し、画面 ID から決まる固定のパス | screens.mjs、`screens/` のほかの処理 |
| [screens/links.mjs](screens/links.mjs) | 画面一覧・主仕様・画面設計書の管理欄の読み取りと書き換え | screens.mjs、screens/inspect.mjs |
| [screens/inspect.mjs](screens/inspect.mjs) | 台帳と作業ツリーの照合（画面ごとの状態・理由・次の操作） | screens.mjs、harness.mjs（validate_harness.sh は screens.mjs を通す） |
| [screens/drift.mjs](screens/drift.mjs) | 製品コードの乖離数と、基準からの差分の分類 | harness.mjs、hooks/count-drift.mjs |
| [project-files.mjs](project-files.mjs) | 案件のファイルの読み書き（リンクを通らない、確認後の変更で止まる）、案件の外を作業フォルダにして外部へ接続させない git の起動、見えない文字を書き出す JSON | harness.mjs、screens.mjs、work.mjs、sync-state.mjs、hooks/count-drift.mjs |
| [sync-state.mjs](sync-state.mjs) | 同期状態（構成仕様の版・基準・閾値）の検査と、新しいハーネスに書く版 | harness.mjs、screens.mjs |
| [local-design.mjs](local-design.mjs) | 画面設計書とモックの版の確認・保存・照合 | local-design、bridge-mock |
| [git-boundary.mjs](git-boundary.mjs) | リポジトリ情報（`.git`・Git ディレクトリ）の検査と、案件の Git の設定を読ませない git への確認 | local-design.mjs、setup/check-workspace.mjs |
| [setup/check-workspace.mjs](setup/check-workspace.mjs) | 撮影環境の構築・確認・撤去の本体（所有の記録、取得の制限、照合） | setup/ の入口、mock-capture の `launch.mjs` |
| `setup/setup_venv.sh` / `setup/teardown_venv.sh` | 撮影環境の構築 / 撤去の入口 | mock-capture |
| `setup/requirements.txt` / `setup/browsers.json` | 撮影環境の依存（版と SHA-256 を固定）/ headless shell の版と照合値（環境ごと） | setup/check-workspace.mjs |
| [legacy-preview.mjs](legacy-preview.mjs) | 明示した旧配置の読み取り専用診断 | harness-project |
| [progress-anchor.mjs](progress-anchor.mjs) | 旧形式・現行形式の基準と成果物リンクの照合 | work.mjs |
| [hooks/freshness_check.sh](hooks/freshness_check.sh) | SessionStart で乖離コミット数が閾値に達したときに harness-update を推奨する | `adapters/claude-code.json` と `hooks/codex_freshness.sh` |
| [hooks/codex_freshness.sh](hooks/codex_freshness.sh) | 共通の通知処理に固定引数 `codex` を渡す | `adapters/codex.json` |
| [hooks/read-state.mjs](hooks/read-state.mjs) | 通知用に JSON を検証し、基準と閾値を返す | hooks/freshness_check.sh |
| [hooks/count-drift.mjs](hooks/count-drift.mjs) | 閾値を上限に、製品コードの乖離数を数える | hooks/freshness_check.sh |
| [validate/check-state.mjs](validate/check-state.mjs) | 同期状態の形式と構成仕様の版を、harness.mjs と同じ検査で確かめる | validate/validate_harness.sh |
| [validate/validate_harness.sh](validate/validate_harness.sh) | 生成済みハーネスの健全性検証（索引一致・frontmatter・行数・プレースホルダ・秘匿値・到達性・state・status 妥当値・画面の不整合） | harness-init / harness-define / harness-update の検証フェーズ |

## 利用ルール

1. **フックはフェイルオープン**: `hooks/freshness_check.sh` は同期状態の解析失敗を含むいかなる失敗でも exit 0 で素通りし、セッション開始をブロックしない
2. **検証はフェイルクローズ**: `validate/` 配下は検証結果を終了コードで返す（0 = 合格 / 1 = 違反あり / 2 = 検査不能）。フックとは設計方針が異なる
3. **外部依存を持ち込まない**: Git・Bash・Node.js 22 以上の標準機能を使う。例外は撮影環境（`setup/`）だけで、利用者の承認を得てから固定の部品を取得する。通知用の同期基準は [JSON 検査](hooks/read-state.mjs) で読み取る
4. **状態ファイルの値を信頼しない**: `.sync-state.json` の値はシェルで評価せず、形式検証（SHA は 7〜40 桁の 16 進、閾値は 1 以上 9 桁以内の整数）を経てから使う
5. **ホストごとの起点**: 通知対象は Codex では cwd、Claude Code では `CLAUDE_PROJECT_DIR`（未設定時は cwd）から Git ルートを解決する
6. **対象プロジェクトを汚染しない**: 検査目的のスクリプトは一時ファイルを対象リポジトリ内に作らない
7. **仕様変更は sync-spec.md が先**: 判定ロジック・出力仕様を変える場合は [../sync-spec.md](../references/sync-spec.md) 節 3、検証項目を変える場合は [../authoring-spec.md](../references/authoring-spec.md) 節 6、画面の台帳・判定・操作を変える場合は [../screen-spec.md](../references/screen-spec.md) を先に更新し、スクリプトを追随させる
8. **新しく書くスクリプトは、案件のフォルダから子プロセスを起動しない**: git には対象のルートを `-C` で渡し、作業フォルダはスクリプトの場所にする。Windows で、案件に置かれた実行ファイルが代わりに起動されるのを防ぐ
9. **判定は 1 か所に置く**: 検査・通知・検証スクリプトで同じ条件を別々に書かない。画面の判定は `screens/`、乖離数は `screens/drift.mjs` を使う
10. **履歴と台帳は、第三者が書いたものとして扱う**: git は `project-files.mjs` の `gitAt` から起動し、案件の設定が決める取得先へ接続させない。一覧の件数・ファイルの大きさ・Git を待つ時間に上限を置き、フォルダの中を一度に列挙しない。端末に出す文は `visible`、JSON は `toJson` を通す。既知の制限として、Windows で PATH の先頭が `Git\cmd` のとき、期限で止まるのは包みの `git.exe` だけで、本体は自分の処理が終わるまで残ることがある
11. **スキル固有のスクリプトは置かない**: 撮影の実行（`run_via_job.sh`・`launch.mjs`・`capture.py`）は mock-capture の `scripts/capture/` にある

## 関連フォルダ

| フォルダ | 関係 |
|---------|------|
| [../](../references/) | スクリプトが実装する仕様（`sync-spec.md` 節 2.2・3 / `authoring-spec.md` 節 6 / `screen-spec.md` / `capture-environment.md` / `git-check.md`）の格納元 |
