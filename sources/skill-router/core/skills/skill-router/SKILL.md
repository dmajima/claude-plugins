---
name: skill-router
description: "自動推薦の状態確認と診断、索引再構築、停止・再開、埋め込みキャッシュの管理を行う。「推奨が出ない」「インデックスを再構築」「ルータを停止」で使う。Use when operating router-status, router-rebuild, router-toggle or router-embedding-cache. SKIP when finding a skill by keyword (suggest-skill) or editing hooks (hook-toolkit)."
compatibility: Node.js 24 以上と Python 3.11 以上が要る。扱えるのは、Claude Code と Codex の自動推薦。
---

# skill-router

用途語による検索は[手動推薦](../suggest-skill/SKILL.md)を使う。自動推薦の操作と診断はこのスキルから行う。推薦は外部操作や設定変更の許可を与えない。

自動推薦は、対象ホストで有効なスキルの索引をセッションの開始時に作り、入力のたびに、作業に適したものの名前をモデルに知らせる。索引作り・採点・通知はフックと Python のスクリプトが担うため、本スキルは利用者向けの操作と診断を担当する。索引、言及情報、トグル、キャッシュを別ホストへコピーしない。

## 責務

- `router-rebuild`、`router-status`、`router-toggle`、`router-embedding-cache` の操作と結果を案内する
- ルーティングが期待どおり動作しないときの診断手順（`<base>/index.log` / `route.log` / `error.log` の確認）を案内する
- `router-status` の `snapshot` / `stats` / `inverted` と判定の内訳を要約してユーザに状態を共有する

## 責務外（他スキルが担当）

| 業務 | 担当 |
|-----|-----|
| スコア計算ロジックの改修 | `scripts/routing/route.py` を直接編集 |
| インデックス生成ロジックの改修 | `scripts/routing/build_index.py` を直接編集 |
| フック設定の変更 | `extension-toolkit:hook-toolkit` |
| 新スキル追加時のインデックス更新 | 何もしない（次のセッションの開始時に自動再構築） |
| 公開・PR 作成 | `extension-toolkit:marketplace-publish` |

## トリガー条件

- 「skill-router の状態を見たい」「ルータの統計が知りたい」
- 「インデックスを再構築して」「router-rebuild したい」
- 「埋め込みキャッシュを見たい」「ベクトルキャッシュをクリアして」
- 「skill-router を一時停止」「ルーティングを切って」
- 「ルータのログを確認したい」「どのスキルが推奨されたか見たい」

## 前提

呼び出し時に以下が満たされていること（不足時はスキル内で案内する）。

1. Node.js 24 以上と Python 3.11 以上を用意する。索引作りと採点は、Python の標準ライブラリだけで動く。3.11 以上の Python が無い端末では、自動推薦が休み、操作は理由（`PYTHON_MISSING`、古いものだけなら `PYTHON_OLD` と見つかった版）を示して止まる。
2. 対象ホストが決まっていること。値の決め方、操作の入口、フックの有無と承認は [ホスト別の補足](../../references/host.md) にある。フックが承認されていなければその旨を伝え、手動操作で代替する。
3. 初回の起動・診断時に `<venv-base>/runtime/workspace/.venv` をネットワーク接続なしで準備する。もとになった Python が消えたか古くなった環境は、使わずに残し、`runtime/recovery-<番号>/workspace/.venv` に作り直す。埋め込み専用の `<venv-base>/.venv` は有効化時だけ構築する。仮想環境の準備に失敗した場合はシステム Python で直接実行してはならない。処理を停止して準備できなかった理由を報告する。
4. 索引がなければ `router-rebuild` を案内する。失敗時は手動推薦を使い、未実施の作業を報告する。

## 実行モード判定

| 入力 | モード | 動作 |
|-----|-------|------|
| 引数完全指定 / `--non-interactive` 相当 | 非対話 | 読み取り専用の診断結果を報告する。承認が不足する変更は行わない |
| 操作意図が明確（rebuild / status / toggle のいずれか） | 直接実行 | 該当する操作を実行する |
| 症状ベースの依頼（「推奨が出ない」等） | 診断 | `<base>` 配下のログ・index をファイル閲覧機能で確認し原因を切り分け |
| 不明 | 対話 | 質問機能または会話で「操作を選ぶ」「不調を診断する」「キャンセル」の三択を提示する。回答前はログ調査も変更も行わず、キャンセル時はそのまま終了する |

## 実行フロー

### 操作系

1. 依頼から、下表の操作名と引数を決める。余分な引数があれば実行を止める。
2. `TOOL` を本ファイルから相対の [操作スクリプト](../../scripts/commands/router.mjs) の絶対パス、`HOST` を対象ホストの `claude` または `codex` に設定する。パスに空白を含む場合も引用する。利用者の任意の文字列をシェル式として展開しない。
3. `node "$TOOL" "$HOST" 操作名` に、下表の引数だけを個別に渡す。`--clean` と `--clear` は候補と照合値 `digest` の表示まで。利用者に対象ホスト・保存先・削除候補を示し、今回の削除を明示承認した場合だけ、同じ呼び出しの末尾に `--apply "$DIGEST"` を追加する。`DIGEST` には提示時の照合値を使う。照合値や非対話指定だけでは承認にならない。不一致や失敗時は自動再試行せず、残存分を確認して再提示する。トグルと再構築も明示依頼時に限る。
4. 操作できないときは、終了コードが 1 になり、理由コードと、できることが標準エラー出力に出る。推測で別の場所や別の Python を使わず、その内容を伝える。変更後は `router-status` で生成時刻、件数、スコア分布、直近10件の判定内訳、トグルを確認する。`project` があれば、それが開いているプロジェクトであることも確かめ、違えば [ホスト別の補足](../../references/host.md) の「保存先」に従う。再構築は、索引を書き換えられなくても終了コードが0になり得るため、生成時刻で成功を確認する。
5. 結果の `usable` が `false` なら、その保存先は使われず、自動推薦も休んでいる。`reason`（`TRACKED` は追跡済みのファイル、`LINK` は途中のリンク、`REPOSITORY_ROOT` は Git のルートそのもの、`GIT_UNAVAILABLE` は Git に確かめられないこと）を利用者に伝えて止まる。中のファイルは、リポジトリから配られた内容かもしれないので、読まない。
6. 結果の `ignored` が `false` なら、保存先が Git の除外の設定に入っていない。`ignore_line`（トグルでは表示された行）の 1 行を、そのリポジトリの `.gitignore` に足すかを利用者に確かめる。断られても、非対話でも、足さずに続ける。

| 操作名 | 引数 | 内容 |
|---|---|---|
| `router-status` | 省略または `--clean` | 統計・直近の決定・スコア分布・`stats.embedding`・トグル。`--clean` は、30日以上更新のない既知の履歴を削除候補として示す |
| `router-rebuild` | なし | 索引の手動再構築（埋め込みが有効ならベクトルも差分更新）。成功すれば、何も表示しない |
| `router-toggle` | `status`・`off`・`on` のいずれか | 自動推薦の停止と再開。次の入力から反映される |
| `router-embedding-cache` | 省略、`--show "$QUALIFIED_NAME"` または `--clear` | 埋め込みキャッシュの参照。`--show` の対象は `プラグイン名:スキル名`。`--clear` の候補は行列と索引だけで、モデルは残す |

### 診断系

1. 症状の切り分け
   - 「推奨が出ない」→ `router-status` の理由コードと `usable` / index 存在 / config 閾値 / disabled 有無
   - 「誤推奨が多い」→ skip_keywords 設定 / config 重み / 候補絞込結果
   - 「セッション開始が遅い」→ build_index ログ・スキル数・逆引き索引サイズ
   - 「hook がタイムアウトする」→ フックの打ち切りの秒数（補足）・`.venv-last-used` / `pyvenv.cfg` の mtime・`venv-construct.log`
2. 該当する base ディレクトリを特定（下節「保存先」参照）
3. 必要なら該当の `index.log` / `route.log` / `error.log` だけを確認する。プロンプト本文、設定内容、パスや秘密値を転載しない。

## 保存先

`router-status` の `base` に索引・判定設定・履歴、`venv_base` に実行環境と依存導入に関する設定を置く。場所の決まる順はホストで違い、[補足](../../references/host.md) にある。`<venv-base>` は開いたリポジトリの中にならない。軽量環境で初回構築が中断した場合は未完成の環境を残し、次回の起動・診断で別の作業領域に構築する。別のホストの設定や専用データへのフォールバックは禁止。

| ファイル | 役割 |
|---------|------|
| `<base>/config.json` | 重み・閾値・候補絞込の外部化 |
| `<venv-base>/config.json` | `embedding` ブロックと `venv.ttl_hours`（依存導入を誘発する設定） |
| `<base>/index-<scope>.json` | `router-status` の `snapshot` で識別。設定先ごとの本体と逆引き `inverted` を一括で更新 |
| `<base>/embeddings_cache/vectors.npz` | 各スキルの埋め込みベクトル（NumPy 配列） |
| `<base>/embeddings_cache/manifest.json` | スキル名 → ベクトル行番号・content_hash・model の対応 |
| `<venv-base>/embeddings_cache/models/` | fastembed の ONNX モデルキャッシュ（実行されるファイルのため `<base>` ではなく `<venv-base>` 側） |
| `<base>/disabled` | トグル無効化フラグ |
| `<venv-base>/.venv-last-used` | venv の最終利用時刻マーカー（mtime のみを TTL 判定に使用）。不在の既存 venv は撤去せず採用する |
| `<venv-base>/.venv-rebuild-count` | 1 セッションあたりの再構築回数（上限 3。セッションの開始でリセット） |
| `<venv-base>/.venv-construct-failed` | 連続構築失敗の記録。上限到達後は一定時間 `ensure` を抑止する |
| `<venv-base>/venv-lifecycle.log` | venv の撤去・構築の監査ログ |
| `<base>/sessions/<id>/context.jsonl` | 言及に対応するスキル識別子のハッシュだけを直近 `context_window` 件保存（既定3、最大50）。入力本文・作業パスは保存せず、`prompts.jsonl` が残っていても推薦時には参照・変更しない |
| `<base>/sessions/<id>/route_decisions.jsonl` | ルーティング決定履歴。`tier`（`high` / `mid` / `low` / `skip`。`skip` の `reason` は `index_empty` / `no_candidates` / `not_installed`）・`embedding_used`・`elapsed_ms`・`over_budget` を含む。文脈とは保持件数が異なる。行数差でタイムアウトを断定しない |

## 埋め込み判定

**完全ローカル** の意味的類似度判定を有効化できる。`embedding` ブロック全体を `<venv-base>/config.json` が所有する（依存導入を伴うため、リポジトリ配下の設定では有効化も調整もできない）。下表のキーはすべて `<venv-base>/config.json` に書く。重み・閾値は `<base>/config.json` 側。外部 API には一切接続しない。デフォルトは無効（`embedding.enabled: false`）で、有効化前後の挙動・初回モデル DL・ディスク占有・トラブルシュート方法をユーザに案内すること。

| キー | 既定 | 説明 |
|-----|------|------|
| `embedding.enabled` | `false` | 親スイッチ |
| `embedding.model` | `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` | fastembed が対応する多言語埋め込みモデル |
| `embedding.cache_dir` | `null` | モデル ONNX キャッシュ先（null は `<venv-base>/embeddings_cache/models/`） |
| `embedding.endpoint` | `null` | モデルの取得先を変えるときの、Hugging Face Hub と同じ形の URL。環境変数 `HF_ENDPOINT` には従わない |
| `embedding.weight` | `3.0` | コサイン類似度に乗じる係数 |
| `embedding.min_similarity` | `0.3` | この値未満はスコア加算しない（ノイズ抑制） |
| `embedding.max_skills_per_run` | `200` | 1 回のセッションの開始で再ベクトル化するスキル数の上限 |

動作:
- **セッションの開始時**: 各スキルの 除外句を除いた description / use_when / trigger_phrases / evals.prompt を結合して fastembed で 384 次元ベクトルに変換し `<base>/embeddings_cache/vectors.npz` に保存（content hash で差分のみ再計算）
- **入力のたび**: プロンプトをベクトル化し、heuristic 候補との **コサイン類似度** を計算。`boosted = heuristic + weight * max(0, sim - min_similarity)` でスコアを補正

推論はローカルで行う。依存パッケージの導入と初回モデル取得時には外部通信が発生する。エアギャップ環境では `embeddings_cache/models/` を事前に配置する。

埋め込み機能の状態は `router-status` の `stats.embedding` で確認できる。キャッシュ参照は `router-embedding-cache` を案内すること。

## 重要な制約

- スコアリング・インデクサのロジック改修は本スキルからは行わない（`scripts/routing/route.py` / `build_index.py` を直接編集する）
- `session_id` 解決の最終フォールバックは `sha256(host + cwd + sec + pid)` で衝突確率は実用上 0
- フックはフェイルオープン。エラー時も `exit 0` で透過する
- `<base>/disabled` フラグの切り替えには必ず上記の対象ホストを明示した操作を使う。別ホストの設定変更は行わない
- 作業フォルダのある案件で使うときは、[作業 ID と進捗の手順](../../scripts/_shared/work/guide.md) で進捗と成果物を確かめて続ける。履歴や設定の値を進捗に記録しない

## 参照

| 用途 | パス |
|-----|------|
| ホストごとの対象・入口・フック・保存先 | [host.md](../../references/host.md) |
| ルーティング本体 | [route.py](../../scripts/routing/route.py) |
| インデクサ | [build_index.py](../../scripts/routing/build_index.py) |
| 評価例のパーサ | [parse_evals.py](../../scripts/routing/parse_evals.py) |
| セッション状態 | [session_state.py](../../scripts/routing/session_state.py) |
| 埋め込みクライアント | [embedding_client.py](../../scripts/routing/embedding_client.py) |
| スキルベクトル化 | [embedding_enrich.py](../../scripts/routing/embedding_enrich.py) |
| 類似度補助スコア | [embedding_route.py](../../scripts/routing/embedding_route.py) |
| 設計時調査記録（research） | [research/](../../scripts/research/) |
| 設定既定値（`<base>` 用） | [config.default.json](../../references/templates/config.default.json) |
| 設定既定値（`<venv-base>` 用） | [config.venv-base.default.json](../../references/templates/config.venv-base.default.json) |
