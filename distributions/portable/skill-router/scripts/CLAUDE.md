# scripts/ 利用ガイド

## 目的

`skill-router` の実行可能コード一式。フックの共通処理（`hooks/`）、共通の部品（`lib/`）、ルーティングとインデックスの実装（`routing/`）、操作の実体（`commands/`）、依存の一覧（`setup/`）、調査記録（`research/`）を業務単位で分割して配置する。入口・保存先の決定・Python の起動は Node.js、索引作り・採点・埋め込みは Python が受け持つ。

## ファイル一覧

| ファイル | 説明 |
|---|---|
| [suggest.mjs](suggest.mjs) | 指定したローカルカタログの検索。Python を使わない |
| [commands/router.mjs](commands/router.mjs) | 両ホスト共通の操作窓口。`router-toggle` の実体 |
| [commands/router_ops.py](commands/router_ops.py) | 状態診断と削除候補の表示 |
| [routing/codex_registry.py](routing/codex_registry.py) | Codex で有効なプラグインと公開範囲の確認。導入済みのパッケージの 2 つの形を読む |

### hooks/ — フックの共通処理（Node.js）

ホストごとの入口（`run.mjs`）が、入力を同じ形に直して呼ぶ。

| ファイル | 説明 |
|---------|------|
| `hooks/build-index.mjs` | セッションの開始時の処理。止める印の確認 → 軽量環境の準備 → `prepare`（`session-reset` → `cleanup-if-stale` → `ensure` → インタプリタ解決を 1 プロセスで実行）→ `build_index.py`。失敗時は env-error 判定 → `rebuild` → 再実行 |
| `hooks/recommend.mjs` | 入力ごとの処理。止める印の確認 → インタプリタ選択（埋め込みの環境、未準備時は軽量環境）→ `route.py` に入力とセッションの ID を渡し、モデルに渡す文を受け取る。環境は作らない |
| `hooks/result.mjs` | 結果の形と、理由コードの一覧 |

### lib/ — フックと操作が使う部品（Node.js）

| ファイル | 説明 |
|---------|------|
| `lib/places.mjs` | `<base>` / `<venv-base>` の解決（決めるのはここだけ）、操作から見たデータ領域、止める印の判定、書いてよい置き場かの確認 |
| `lib/python.mjs` | 軽量環境（`runtime/`）の準備、版の確認を含むインタプリタ選択、Python に渡す環境変数の選別と起動 |

### routing/ — ルーティング本体（Python）

| ファイル | 説明 |
|---------|------|
| `routing/build_index.py` | インストール済みスキルを走査して 索引と逆引きを一括で発行する |
| `routing/index_store.py` | 設定先ごとの `index-<scope>.json` を選択し、読み込む。操作では、見る索引（作業ディレクトリから上へ、いちばん近いもの）と、作り直す範囲を決める |
| `routing/route.py` | プロンプトのスコアリングと、モデルに渡す文の生成。high / mid / low の帯判定を行う |
| `routing/config_io.py` | `config.json` のローダと、`<base>` / `<venv-base>` の受け取り（`resolve_base_dir()` / `resolve_venv_base()`）。置き場の確認（追跡・リンク・除外の状態）と、使わないときの理由（`StorageRefused`）もここにある。`build_index` と `route` が共用 |
| `routing/text_tokens.py` | キーワード抽出。索引構築（`build_index`）と照合（`route`）が同一規則を使うための単一の出典 |
| `routing/installed.py` | index が自称する `qualified_name` を利用中のホストの実インストールと照合する。モデルに渡す名前の検証元 |
| `routing/parse_evals.py` | 各スキルの `evals/case-*.md` を共通スキーマ（`{id, prompt, expectations, kind}`）へパースする。評価例を同梱していないスキルでは空になる |
| `routing/session_state.py` | セッション履歴（`context.jsonl` / `route_decisions.jsonl`）の記録 |
| `routing/embedding_client.py` | ローカル埋め込みクライアント（fastembed ラッパー。インポート失敗時は no-op へフォールバック） |
| `routing/embedding_enrich.py` | セッション開始時のスキルベクトル化（content hash による差分再計算） |
| `routing/embedding_route.py` | 入力ごとのコサイン類似度によるスコア補正 |
| `routing/venv_lifecycle.py` | 埋め込み用 venv の構築・再構築・TTL 撤去・インタプリタ解決。`.venv-last-used` の管理元 |

### commands/ — 操作の実体

| ファイル | 説明 |
|---------|------|
| `commands/clean_old_sessions.py` | 30日超の履歴を検査する。明示承認後に提示時の `--apply <digest>` で整理する |
| [commands/cleanup_plan.py](commands/cleanup_plan.py) | 履歴・キャッシュの削除前にホスト、保存先、対象ファイルと内容を照合する |

### setup/ — 依存の一覧

| ファイル | 説明 |
|---------|------|
| [setup/requirements.txt](setup/requirements.txt) | 埋め込み機能の依存定義（`fastembed` / `numpy` / `onnxruntime` と、その先の依存）。版と SHA-256 を固定してある。変えると、有効にしている利用者の環境は次のセッションの開始で作り直される |

### research/ — 隔離環境での手動検証

| ファイル | 説明 |
|---|---|
| [research/CLAUDE.md](research/CLAUDE.md) | 調査スクリプトの使い方と制約 |
| [research/s1_session_id.py](research/s1_session_id.py) | プロンプト送信時のセッション ID の確認 |
| [research/s2_hook_concat.py](research/s2_hook_concat.py) | フックの追加情報を結合する順序の調査 |
| [research/s3_plugin_data_var.py](research/s3_plugin_data_var.py) | プラグイン用の環境変数の有無の確認 |
| [research/s4_session_start_clear.py](research/s4_session_start_clear.py) | 履歴消去後のセッション開始イベントの確認 |
| [research/s5_python_startup_latency.py](research/s5_python_startup_latency.py) | Python の起動とモジュールの読み込み時間の計測 |

## 利用ルール

- フック（`hooks/`）は、どんな失敗でも `exit 0` で透過する。`routing/route.py` と `routing/build_index.py` は、失敗を 0 以外の終了コードで知らせ（置き場を使わないときは 3）、フックが理由コードに直す。0 で終えると、失敗が「勧めるスキルが無い」に見える
- `<base>` と `<venv-base>` を決めるのは `lib/places.mjs` の `findPlaces()` だけにする。Python には環境変数（`SKILL_ROUTER_BASE` / `SKILL_ROUTER_VENV_BASE`）で渡し、無いときに別の場所を探させない。`<venv-base>` に **リポジトリ相対の階層を含めてはならない**（clone したリポジトリ同梱のインタプリタを実行しないための境界）
- `<base>` から読んだ文を、操作の答えに入れない。`commands/router_ops.py` が出すのは、数・時刻・要約値・決まった語と、実インストールと照合した名前だけにする
- Python は `lib/python.mjs` からだけ起こす。`-I -B` を付け、環境変数を選び、作業ディレクトリを開いたリポジトリにしない。PATH の Python は、軽量環境を作るときにだけ使う
- 埋め込み用 venv のライフサイクル判断（構築・再構築上限・TTL 撤去・失敗バックオフ）は `routing/venv_lifecycle.py` に集約する。Node.js 側で個別に venv を作成・削除しない
- 標準機能は `lib/python.mjs` の `runtimePython()` が管理する利用者領域の `runtime/workspace/.venv`（中断時と、もとの Python が消えたか 3.11 より古いときは `runtime/recovery-<番号>/workspace/.venv`）を使用する。作りかけの環境の続きを作らず、消さず、次の番号の場所で作り直す
- モデルの内容は固定していないので、取得先を環境変数（`HF_ENDPOINT`）から受け取らない。`<venv-base>/config.json` の `embedding.endpoint` だけに従う
- `routing/embedding_*.py` は `routing/route.py` / `routing/build_index.py` のモジュール先頭で import しない。両者が持つ `_load_embedding_stack()` 経由の遅延ロードに限る（既定構成では 1 度も読み込まれないことを維持する）
- `routing/route.py` から `routing/build_index.py` を import しない。プロンプト経路が必要とするのは `config_io`（`<base>` 解決）と `text_tokens`（トークナイザ）だけであり、インデクサへの依存は遅延ロード制約をプロンプト経路の外へ広げる
- モデル ONNX のキャッシュ解決には `<venv-base>` を渡す（`embedding_client.get_model` の第 2 引数）。`<base>` を渡してはならない
- `<base>` 配下への書き込みは必ず `config_io.open_append()`（追記）、`config_io.open_write()`（切り詰め）、`config_io.atomic_write()`（専用の一時ファイルから置換）のいずれかを通す。素の `open()` はリンクを追従し、作成時のモード指定も効かない
- モデルに渡す `qualified_name` は `installed.is_installed()` で実インストールと照合してから出力する。`index-<scope>.json` はリポジトリ相対の `<base>` から来うるため、自己申告の名前を信用しない
- モデルに渡すのは、固定文・点数・スキルの名前だけにする。先頭に `[skill-router:recommend]` を付ける
- 導入済みのパッケージの形（標準の `plugin.json` と `.codex-plugin/plugin.json`）を読む規則は、`routing/codex_registry.py` と `suggest.mjs` で同じにする
- Python スクリプトは先頭で `sys.stdout.reconfigure(encoding='utf-8')` を実施し、`open()` では `encoding='utf-8'` を明示する
- `routing/` を変更したら、正本の `tests/` の該当テストを更新する。`tests/` は標準ライブラリのみで完走できる状態を保つ
- 埋め込み用 venv のライフサイクルの手順順序は `prepare` サブコマンド内に閉じる。フック側に順序制約を露出させない
- `python-bin` は副作用のない問い合わせとして保つ。最終利用時刻の更新は venv 内で実行されるプロセス（`route.py` / `build_index.py`）が `touch_last_used_if_active()` で行う

## テスト実行

試験は配布物に入らない。公開リポジトリのルートで、生成した配布物に対して実行する。

```bash
V100_PLUGIN_PYTHON="${PYTHON:?}" node --test "tests/v100/plugins/skill-router/*.test.mjs"
```

正本の `tests/`（標準ライブラリの `unittest`）も、この中から、配布物の写しに対して起こされる。

## 関連フォルダ

| フォルダ | 関係 |
|---------|------|
| `../references/templates/` | `config.default.json` が `routing/route.py` の既定値と一致する |
| `research/` | 設計判断の裏付け記録（実行経路からは参照しない） |

## 作業用仮想環境

調査スクリプトを手動で動かすときだけ、作業フォルダに環境を作る。自動推薦の環境とは別で、[準備](_shared/venv/setup_venv.sh)と[整理](_shared/venv/teardown_venv.sh)に Bash・Node.js・Git・Python を使う。

- 準備は `-WorkDir <workspace>`（作業 ID の `workspace`）を渡す。作業 ID を採れない場所では、リポジトリの中なら、[リポジトリの中のフォルダ](_shared/work/guide.md#リポジトリの中のフォルダを使うとき)の `workspace` をそのまま渡す。Git の外なら、指定されたフォルダの `workspace` を渡し、準備にも整理にも `--outside-git` を付ける。`-RequirementsPath` を省くと [依存定義](setup/requirements.txt) の全部（約 650MB）を入れる。調査スクリプトのように標準ライブラリだけで足りるときは、`--no-packages` を付ける（何も取得しない）。既存の環境は維持し、依存の再導入を明示した場合だけ `--install-existing` を指定する
- 整理は `-WorkDir <workspace>` で対象を確認する。削除には所有印と `--apply` の両方が必要
