# references/ 読み込みガイド（プラグイン共通）

## 目的と範囲

`skill-router` プラグインの共通資料。手動推薦の手順（`suggestion.md`）と、設定テンプレート（`templates/`）を格納する。ホストで違うことは `host.md` にある。

実行コードは [scripts/](../scripts/CLAUDE.md) にある。フック（`scripts/hooks/`）・共通の部品（`scripts/lib/`）・ルーティングロジック（`scripts/routing/`）・操作（`scripts/commands/`）・依存の一覧（`scripts/setup/`）・設計時調査記録（`scripts/research/`）に分かれる。`skill-router` スキル（Claude Code 版と Codex 版だけにある）が担うのは利用者向けの操作・診断案内であり、`scripts/` は **実行される実体** を担う。

## 原則

両ホストで [共通操作](../scripts/commands/router.mjs) と [状態診断](../scripts/commands/router_ops.py) を使う。フックの入口はホストごとに置き、入力を同じ形に直して、同じ [索引作り](../scripts/hooks/build-index.mjs) と [推薦](../scripts/hooks/recommend.mjs) を呼ぶ。Codex の登録確認は [Codex 固有の照合](../scripts/routing/codex_registry.py) を使う。

- **フェイルオープンを最優先する**。フック（`scripts/hooks/`）はいかなる異常でも `exit 0` で透過し、ユーザのプロンプト送信・セッション開始を妨げない。呼ばれる側の `scripts/routing/route.py` / `build_index.py` は、失敗を終了コードで知らせ、フックが理由コードに直す
- **時間予算を守る**。打ち切りは、推薦が 30 秒、索引作りが 360 秒。入口は、それより短い上限（27 秒と 355 秒）で自分から終える。30 秒は異常時の上限であって運用値ではない。この幅は `embedding.enabled: true` の環境でセッション開始時の依存インストール（最大 240 秒）とプロンプト送信が競合した場合を吸収するために取っている（競合下では index 構築が通常の約 60 倍に悪化した実測がある）。プロンプト経路の Python プロセス起動は 1 回（`route.py`）に保つ
- **`<base>` / `<venv-base>` を決めるのは `scripts/lib/places.mjs` の `findPlaces()` だけにする**。両者の差（リポジトリ層を含むか否か）がセキュリティ境界そのものであるため、2 つを別レイヤに分けず、Python 側（`scripts/routing/config_io.py`）では決め直さない。Python は環境変数で受け取り、無ければ失敗する
- **操作もフックと同じ保存先を使う**。Claude Code はデータ領域の場所をフックにだけ渡すので、操作（`scripts/commands/router.mjs`）は自分の導入先から求める。確かめていない形では推測しない
- **`<base>` から読んだ文を、操作の答えに入れない**。リポジトリから配られた内容かもしれず、答えはエージェントが読む。出すのは、数・時刻・要約値・決まった語と、実インストールと照合した名前だけ
- 自動推薦用の仮想環境はリポジトリ配下に作らない。`<venv-base>` は利用者の領域だけから決める（[host.md](host.md)）。clone したリポジトリが同梱するインタプリタをフックが実行しないための境界であり、`<base>`（index / config / セッション）とは解決順が異なる
- **環境変数を信用しない**。開いたリポジトリの設定で上書きされ得る。ホームは OS のアカウント情報から求め、PATH からは開いたリポジトリの中を除き、Python には `scripts/lib/python.mjs` が選んだ変数だけを渡す。Python は `-I` で起こし、作業ディレクトリをリポジトリにしない
- **埋め込みモジュールはモジュール先頭で import しない**。`embedding_client` / `embedding_enrich` / `embedding_route` は `_load_embedding_stack()` による遅延ロードに限る。先頭に置くと numpy / fastembed の import 費用が既定構成（埋め込み無効）にも乗り、プロンプト経路ではソフト予算（1.5 秒）の判定が「費用を払い終えてから測る」ものになって無意味化する
- **プロンプト経路はインデクサに依存させない**。`route.py` が必要とするのは `<base>` 解決（`config_io`）とトークナイザ（`text_tokens`）だけであり、`build_index.py` を import してはならない
- `<base>` 配下では `config_io` の `open_append`（追記）、`open_write`（切り詰め）、`atomic_write`（専用の一時ファイルから置換）を使う。親ディレクトリのリンク検査も行う
- **未除外では止めない**。`<base>` が Git の除外の設定に入っていないことは、`router-status` の `ignored` で知らせるだけにする。追跡済みのファイルがある場合と、経路にリンクがある場合は書き込まない
- **モデルに渡す文の名前は実インストールと照合する**。`index-<scope>.json` はリポジトリ相対の `<base>` から来うるため、`qualified_name` の自己申告を信用しない（文字種の制限だけではハイフン区切りの英文が通る）。照合は `installed.is_installed()` が行い、`install_path` は、ホーム所有の導入の記録が **当該プラグインに対して** 持つ値と一致することを要求する。`skill_path` は `..` 成分を成分単位で拒否したうえで実パスへ解決して封じ込めを再確認する（`Path.relative_to` は `..` を正規化せず語彙的前方一致しかしないため、単独では検査にならない）
- **導入済みのパッケージの 2 つの形を読む**。標準（Agent Plugins v1.0.0）の `plugin.json` を持つものは `skills/` の全部、`.codex-plugin/plugin.json` を持つものは `skills` が選ぶ範囲を対象にする。手動推薦の `scripts/suggest.mjs` も同じ規則に従う。片方だけを変更しない
- **モデル ONNX のキャッシュは `<venv-base>` に置く**。ベクトル（`vectors.npz` / `manifest.json`）は `<base>` でよいが、onnxruntime が実行する `.onnx` はリポジトリ相対に解決されうる `<base>` から受け取らない
- 入力本文・作業パスを保存しない。言及のハッシュは `context.jsonl` に直近の設定件数だけを残す。判定ログは候補がない場合も記録する。保持件数が異なるため行数でタイムアウトを判断しない
- **venv を構築するのは `embedding.enabled: true` のときだけ**（標準ライブラリだけの軽量環境を除く）。ライフサイクル（構築・再構築上限・TTL 撤去・失敗バックオフ）は `scripts/routing/venv_lifecycle.py` が単独で所有する。TTL は `<venv-base>/.venv-last-used` の mtime（最終利用時刻）を基準とする
- **`python-bin` は副作用のない問い合わせとして保つ**。最終利用時刻の更新は venv 内で動くプロセス（`route.py` / `build_index.py`）が `touch_last_used_if_active()` で行う。フックの手順を並べ替えても TTL が壊れないようにするため
- **Python 実行時は UTF-8 を明示する**。スクリプト先頭で `sys.stdout.reconfigure(encoding='utf-8')`、`open()` では `encoding='utf-8'` を明示する
- **`scripts/routing/` を変更したら、正本の `scripts/tests/` の該当テストを更新する**。テストは標準ライブラリの `unittest` のみで動作し、`fastembed` 不在環境ではスキップされる設計を維持する
- **`scripts/research/` は履歴であり実行経路ではない**。フック・操作から参照してはならない
- 本ディレクトリのファイルを追加・改名した場合は、本ファイルのナビゲーション表と各サブフォルダの `CLAUDE.md` を同期する

## ナビゲーション（どの場面でどれを読むか）

| 場面 / タスク | 参照先 |
|-------------|-------|
| 原則を確認する | 本ファイル（`CLAUDE.md`） |
| ホストごとの対象・入口・フック・保存先を確認する | [host.md](host.md) |
| 手動推薦の入力・検索範囲・停止条件を確認する | [suggestion.md](suggestion.md) |
| フックの実行順序・起動形態を確認する | `scripts/CLAUDE.md` → `scripts/hooks/build-index.mjs` / `recommend.mjs` |
| インデックス生成（走査対象・スキーマ）を確認する | `scripts/routing/build_index.py` の docstring |
| `<base>` / `<venv-base>` の解決順を確認する | `scripts/lib/places.mjs` の `findPlaces()` と `installedData()` |
| フックが使う Python の選び方・作り方を確認する | `scripts/lib/python.mjs` |
| キーワード抽出（索引側と照合側で共有する規則）を確認する | `scripts/routing/text_tokens.py` の docstring |
| 出力する名前の実インストール照合を確認する | `scripts/routing/installed.py` の docstring |
| 導入済みのパッケージの 2 つの形の読み方を確認する | `scripts/routing/codex_registry.py` の docstring |
| スコア計算・帯判定（high / mid / low）・モデルに渡す文の生成を確認する | `scripts/routing/route.py` の docstring |
| 埋め込み判定（ベクトル化・キャッシュ・類似度加算）を確認する | `scripts/routing/embedding_client.py` / `embedding_enrich.py` / `embedding_route.py` の docstring |
| venv の構築・再構築上限・TTL 撤去の仕様を確認する | `scripts/routing/venv_lifecycle.py` の docstring と `scripts/setup/requirements.txt` のヘッダ |
| `config.json` の既定値・キー構成を確認する | `templates/CLAUDE.md` → `templates/config.default.json`（`<base>` 用）/ `templates/config.venv-base.default.json`（`<venv-base>` 用）|
| 評価例のパース仕様を確認する | `scripts/routing/parse_evals.py` の docstring |
| セッション履歴（`context.jsonl` / `route_decisions.jsonl`）の形式を確認する | `scripts/routing/session_state.py` の docstring |
| 操作（`router-toggle` 等）の実体を確認する | `scripts/CLAUDE.md` → `scripts/commands/` |
| 変更後の回帰確認を行う | `scripts/CLAUDE.md` の「テスト実行」節 |
| 設計判断の経緯（session_id 解決・hook 連結・起動レイテンシ等）を調べる | `scripts/research/CLAUDE.md` |

## 禁止事項

- フック経路で例外を送出したまま終了すること（フェイルオープン違反）
- `scripts/routing/` のモジュールに、`<base>` 配下以外へ書き込む処理を追加すること
- `scripts/research/` 配下のスクリプトをフック・操作・テストから import すること
- `scripts/tests/` に標準ライブラリ以外への依存を必須として追加すること（`fastembed` 等はスキップ可能な任意依存として扱う）
- 本ファイルのナビゲーション表を更新せずに `references/` 配下のファイルを追加・改名すること
