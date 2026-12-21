# skill-router

指定したローカルカタログを検索したり、作業に適した有効化済みのスキルを自動推薦したりできます。Claude Code と Codex は同じ索引作成・スコア計算・診断処理を使います。

## Codex CLI

Node.js 22 以上を用意し、このリポジトリ直下で次を実行します。

```sh
codex plugin marketplace add .
codex plugin add skill-router@dmajima-codex-plugins
```

新規セッションで `$skill-router:suggest-skill` を選び、対象リポジトリと「議事録 Markdown」などの短い用途語を渡します。Claude Code でも `/skill-router:suggest-skill` から[同じ手順](references/suggestion.md)を使えます。手動検索には Node.js 22 以上を使います。ローカルの掲載情報と操作名対応表（`docs/commands.md`、未配置時は `.agent/references/commands.md`）から、対象ホストで公開されている候補を選びます。導入や実行は行いません。

## 自動推薦を使う

Claude Code は `/skill-router:skill-router router-status`、Codex は `$skill-router:skill-router router-status` を使ってください。`router-status` 部分を `router-rebuild`、`router-toggle off`、`router-embedding-cache --show プラグイン名:スキル名` などに置き換えられます。全引数と診断方法は[共通操作手順](skills/skill-router/SKILL.md)を参照してください。

自動推薦には Bash 4 以上と Python が必要です。Windows では Git Bash を利用します。ホストのフック実行許可が必要な場合、利用者が内容を確認して信頼した後に機能します。無効な間も手動検索・診断を利用できます。

| ホスト | 要件と導入情報 | 状態データ |
|---|---|---|
| Claude Code | Python 3.10 以上。利用者・プロジェクトの有効化情報とインストール記録を照合 | 専用データ、プロジェクト、Claude 設定ディレクトリの順 |
| Codex | Python 3.11 以上。`CODEX_HOME/config.toml` の `plugins` と `plugins/cache/<市場>/<名前>/<版>` にあるネイティブマニフェストを照合 | `CODEX_HOME/.local/plugins/skill-router/`。ホーム指定がなければ `~/.codex` を使う |

Codex では複数版で特定できない候補、利用者が無効化したスキル、未選択のスキルは推薦しません。独自の配置や一時的なセッション設定は対象外です。両ホストとも自動推薦に使った入力本文と作業パスは履歴に保存しません。文脈の判定には、言及されたスキルに対応するハッシュ値をセッションごとに直近3ターン分だけ残します。候補のないターンも含み、件数は `candidate_filter.context_window` で変更できます。候補名・スコア・所要時間などの判定ログは別に追記します。旧版の `prompts.jsonl` には自由記述が残る場合があります。推薦時には読み書きせず、整理は明示承認時のみ行います。`router-toggle off` で自動推薦と新規記録を停止できます。進捗は同じ案件の `.agent/.local/work/<ID>/progress.md` と成果物を引き継ぎます。

Claude Code の利用者領域は `CLAUDE_CONFIG_DIR`（未指定時は `~/.claude`）を起点にします。専用データが未指定または書込不可の場合も、この設定先で利用者の無効化フラグと実行環境を確認します。指定には絶対パスを使ってください。リポジトリ内の設定と無効化フラグは従来どおり他のプロファイルからも参照されます。

`router-status` の `snapshot` は現在の索引のファイル名です。Claude Code は設定先と案件、Codex は利用者設定先ごとにファイルを分けます。逆引きも同じファイルに収め、同時に構築しても一組の索引として置き換えます。旧版の索引を使う場合は記録された設定先と案件を照合し、逆引きをメモリ上で作り直します。

## 埋め込みによる補助

**埋め込みによる意味的類似度の判定** は既定で無効です。有効にすると `fastembed` と多言語 MiniLM モデル（約 120 MB）で同義語や言い換えを判定します。推論はローカルで行います。初回の依存パッケージやモデルの取得には通信が発生します。詳細は「埋め込み判定」を参照してください。

## このドキュメントについて

この README は人間向けのリファレンスです。Claude Code と Codex は実行時にこの README を参照せず、各スキルの `SKILL.md` と参照資料に従います。

## 提供機能

スラッシュコマンドは Claude Code での別名です。両ホストの操作スキルに同名の操作を指定できます。フック定義はホストごとの `adapters/claude-code.json` と `adapters/codex.json` に分離しています。

| 機能 | 種別 | 説明 |
|-----|------|------|
| `suggest-skill` | 共通スキル | ローカルカタログを用途語で検索 |
| `skill-router` | スキル | ルーティングロジック本体・検証用 evals の保持 |
| `/router-rebuild` | コマンド | インデックスを手動で再構築する（embedding 有効時はベクトルも差分更新） |
| `/router-status` | コマンド | 統計・直近のルーティング決定・スコア分布を表示する（`--clean` で30日超セッションの整理候補を確認）。`stats.embedding` を含む |
| `/router-toggle` | コマンド | プラグインを `on` / `off` に切り替える |
| `/router-embedding-cache` | コマンド | 埋め込みキャッシュの参照・クリア・スキル別詳細表示 |
| `SessionStart` フック | フック | `startup` / `resume` / `clear` 時にインデックス（`index-<scope>.json`）を自動構築する（`adapters/claude-code.json` timeout 360s）。venv ライフサイクル管理（TTL 超過分の撤去 → 必要時の構築）も同フックが担当する。初回は軽量 venv を用意します。追加の埋め込み用 venv は `embedding.enabled: true` のときだけ構築します。`embedding.enabled` 時は各スキルのベクトル化（fastembed ONNX 推論）も実施する。timeout 内訳の目安: venv create 60s + pip install 180s + index build 数 s + ベクトル化 100 スキルで 10s 程度 = 計 250s 程度（埋め込みの初回有効化時のみ） |
| `UserPromptSubmit` フック | フック | プロンプトを 5W1H 抽出 + 逆引き索引 + スコア閾値判定し、`high` / `mid` 帯のスキル候補を `additionalContext` で注入する（`adapters/claude-code.json` timeout 30s。平常時は 1 秒前後で完了する）。`embedding.enabled` 時はプロンプトを fastembed でベクトル化してコサイン類似度を heuristic スコアに加算する（ヒューリスティック処理が 1.5 秒を超えた場合は加算を省略して即応答する）。venv の撤去・構築はこのフックでは行わない |

## Claude Code の導入手順

### 前提

- Claude Code または Codex がインストール済み
- Python 3.10 以上が PATH 上で `python3` または `python` として解決できること
- Bash 4.0 以上（フックエントリポイント実行用）
- 依存プラグインなし（標準ライブラリのみで動作）

### A. マーケットプレイス経由インストール（推奨）

```text
/plugin marketplace add dmajima/claude-plugins
/plugin install skill-router@dmajima-claude-plugins
```

### B. ローカル複製してインストール（オフライン・企業内環境向け）

```bash
# 1. リポジトリを複製
git clone https://github.com/dmajima/claude-plugins.git <local-path>

# 2. 必要に応じてブランチ・タグ切替
cd <local-path>
git checkout main
```

```text
# 3. ローカルパスでマーケットプレイスを登録
/plugin marketplace add <local-path>

# 4. プラグインをインストール
/plugin install skill-router@dmajima-claude-plugins
```

### C. 自動更新の有効化

`~/.claude/settings.json` の `extraKnownMarketplaces` で `autoUpdate: true` を設定すると、セッション起動時に自動更新されます。

```json
{
  "extraKnownMarketplaces": {
    "dmajima-claude-plugins": {
      "source": { "source": "github", "repo": "dmajima/claude-plugins" },
      "autoUpdate": true
    }
  }
}
```

### D. 依存関係のインストール

**依存プラグインなし**（標準ライブラリのみで動作）。

`plugin.json` に `dependencies` の記載はなく、別マーケットプレイスのプラグインへの参照も持ちません。`anthropic-agent-skills` 等の追加マーケットプレイスを別途登録する必要はありません。

**Python 等の外部ツール依存**

利用者環境に以下の前提となる外部ツールが必要です:

- Python の venv モジュール（Claude Code は Python 3.10 以上、Codex は 3.11 以上。初回構築時に `python3` または `python` を信頼できる PATH 上で解決）
- Node.js 22 以上（手動検索時）
- Bash 4.0 以上（フックエントリポイント実行用）

**対応プラットフォーム**

`embedding.enabled=true` を利用する場合、`fastembed` の依存 `onnxruntime` が動作する以下のプラットフォームをサポートします。

| プラットフォーム | 状態 |
|---|---|
| Windows x86_64 | サポート |
| Linux x86_64 | サポート |
| macOS x86_64 / arm64 | サポート |
| Linux ARM64 / aarch64 | `onnxruntime` バージョンによっては wheel 未配布。動作要確認 |
| Windows ARM64 | wheel 未配布のバージョンあり。動作要確認 |

未対応プラットフォームでは `pip install` が失敗し、venv 再構築が枯渇すると埋め込み機能が無効化されます（heuristic にフェイルオープン）。`embedding.enabled=false`（既定）であれば全プラットフォームで動作します。

### E. 動作確認

```text
/router-rebuild
/router-status
```

`/router-status` でインデックス生成統計とスコア分布ヒストグラムが表示されれば導入完了です。

### 作業用の Python 環境

[環境準備](references/scripts/setup/setup_venv.sh) を使う場合は Bash、Node.js 22 以上、Git と Python を用意します。`-WorkDir <workspace> -RequirementsPath <file>` で作業 ID の `workspace` と [依存定義](references/scripts/setup/requirements.txt) を指定します。この手順は開発とテスト用です。自動推薦で使う環境は別に管理します。

既存の環境は保持します。依存を再導入する場合のみ `--install-existing` を指定してください。[整理](references/scripts/setup/teardown_venv.sh) は `-WorkDir <workspace>` で対象を確認できます。削除には所有印と `--apply` が必要です。

## 使い方

### スラッシュコマンド

```text
/router-rebuild                       # インデックスを手動再構築（embedding 有効時はベクトルも差分更新）
/router-status                        # 統計と直近の決定を表示（stats.embedding を含む）
/router-status --clean                # 30 日超のセッション履歴の整理候補を表示
/router-toggle on                     # ルーティング有効化
/router-toggle off                    # ルーティング無効化（disabled フラグファイル生成）
/router-embedding-cache               # 埋め込みキャッシュ統計を表示
/router-embedding-cache --clear       # 埋め込みキャッシュの削除候補を表示
/router-embedding-cache --show <qn>   # 指定スキルのキャッシュ詳細を表示
```

履歴・キャッシュの削除候補と照合値 `digest` を確認します。利用者が対象を明示承認した場合だけ、同じ操作に `--apply <digest>` を追加します。ホスト、保存先、候補や内容が変わった場合は削除を止め、再確認します。

Codex の `disabled` フラグはホストの状態データ領域だけを使います。Claude Code の `route_prompt.sh` は以下の優先順位で参照します。

| 優先 | パス | スコープ |
|-----|------|---------|
| 1 | `${CLAUDE_PLUGIN_DATA}/disabled` | プラグイン永続データ領域（提供されていれば最優先） |
| 2 | `<repo-root>/.claude/.local/plugins/skill-router/disabled` | リポジトリスコープ |
| 3 | `<Claude 設定ディレクトリ>/.local/plugins/skill-router/disabled` | ユーザスコープ（最終フォールバック） |


### 自然言語

| 発話例 | 起動 |
|-------|-----|
| 「router のインデックスを再構築して」 | `/router-rebuild` |
| 「router の状態を確認したい」 | `/router-status` |
| 「skill-router を一時停止して」 | `/router-toggle off` |
| 「埋め込みキャッシュの状態を見せて」 | `/router-embedding-cache` |
| 「<plugin>:<skill> の埋め込みを確認したい」 | `/router-embedding-cache --show <qualified_name>` |

### 自動動作

ユーザがプロンプトを送信するたびに、`UserPromptSubmit` フックが自動発火し、適合度の高いスキルがある場合のみ `additionalContext` で推奨が注入されます。閾値未満（`low` 帯）では何も注入せず通常応答に進みます。

## 設定（高度な用途）

`<base>/config.json` で重み・閾値を調整できます。Codex の `<base>` と `<venv-base>` は上表の状態データ領域です。Claude Code の `<base>` は以下の優先順位で解決されます。

1. `${CLAUDE_PLUGIN_DATA}`（定義され書込可能なら最優先）
2. リポジトリ配下: `<repo-root>/.claude/.local/plugins/skill-router/`
3. ホーム配下: `<Claude 設定ディレクトリ>/.local/plugins/skill-router/`

主要パラメータ:

| キー | 既定値 | 説明 |
|-----|-------|------|
| `weights.keyword_overlap` | 1.0 | プロンプトトークンとスキル keywords の重なり係数 |
| `weights.trigger_phrase` | 2.0 | 発話例の部分一致1件あたりの係数。説明文にある一意の発話例との完全一致には、正の係数をもう1回加算 |
| `weights.eval_similarity` | 3.0 | evals プロンプトとの 3-gram Jaccard 係数 |
| `weights.skip_phrase_combo` | -5.0 | skip 動詞 + 名詞共起時の減点 |
| `thresholds.high_score` | 8.0 | high 帯閾値 |
| `thresholds.high_ratio` | 1.10 | top1/top2 相対比の高帯条件 |
| `thresholds.mid_score` | 4.0 | mid 帯閾値 |
| `candidate_filter.max_candidates_per_route` | 50 | スコア計算対象の最大候補数 |
| `candidate_filter.context_window` | 3 | 文脈継続性算出時の直近ターン数 |

## 埋め込み判定

埋め込み判定は `embedding.enabled` に JSON の真偽値 `true` を指定したときだけ有効になります。未設定や文字列の `"true"`、`"false"`、数値の `1` では依存パッケージの導入やモデル取得を開始しません。判定に使うプロンプトやスキル本文を外部の推論サービスへ送信しません。

### 仕組み

| Phase | タイミング | 役割 | コスト |
|-------|-----------|------|-------|
| **SessionStart** | スキル本文を結合して fastembed で 384 次元ベクトル化し `vectors.npz` に保存。content hash で差分のみ再計算 | 初回 100 スキル ≈ 3〜10s。2 回目以降はゼロ | ローカル CPU 推論 |
| **UserPromptSubmit** | プロンプトをベクトル化し、各候補とのコサイン類似度を heuristic スコアに加算 | プロンプトあたり 30〜100ms | ローカル CPU 推論 |

**外部通信は初回モデル DL のみ**（HuggingFace ハブから）。それ以降は完全オフライン。**フェイルオープン**: fastembed 未インストール・モデル未取得・推論失敗時は heuristic のみで動作します。

### 採用ライブラリ・モデル

| 項目 | 採用 | 補足 |
|---|---|---|
| 推論バックエンド | `fastembed`（ONNX Runtime） | `torch` 不要・約 400MB |
| 既定モデル | `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` | 50+ 言語対応、約 120MB、384 次元 |
| 軽量代替（英語） | `BAAI/bge-small-en-v1.5` | 約 130MB |

### 設定例

有効化スイッチ `embedding.enabled` は **`<venv-base>/config.json`** に記述します。Codex は上表の状態データ領域を、Claude Code は `${CLAUDE_PLUGIN_DATA}`、無ければ `<Claude 設定ディレクトリ>/.local/plugins/skill-router/` を使います。依存パッケージの導入を伴うため、リポジトリ配下の設定では有効化できません（clone したリポジトリが約 650MB の導入を誘発することを防ぐ境界）。

重み・閾値など導入を伴わないキーは、これまでどおり `<base>/config.json` で調整します。

```json
{
  "embedding": {
    "enabled": true
  }
}
```

モデルや係数を含めた全フィールドは次のとおりです（既定値の一覧は `references/templates/config.venv-base.default.json` を参照）。

```json
{
  "embedding": {
    "enabled": true,
    "model": "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
    "cache_dir": null,
    "weight": 3.0,
    "min_similarity": 0.3,
    "max_skills_per_run": 200
  }
}
```

- `cache_dir` が `null` の場合は `<venv-base>/embeddings_cache/models/` に保存（`<base>` ではありません。ONNX グラフは onnxruntime が実行するため、リポジトリ相対に解決されうる `<base>` には置きません）
- `weight`: コサイン類似度に乗じる係数（既定 3.0）
- `min_similarity`: この値未満の類似度は加算しない（ノイズ抑制）
- `max_skills_per_run`: 1 SessionStart で再ベクトル化するスキル数の上限

### リソース消費

| 項目 | 目安 |
|---|---|
| ディスク（fastembed + onnxruntime + numpy） | 約 530MB |
| ディスク（モデル ONNX） | 約 120MB |
| メモリ（推論時） | 500MB〜1GB |
| 推論レイテンシ | 1 文 30〜100ms（CPU） |
| 初回 SessionStart 追加レイテンシ | 100 スキルで 3〜10s |
| 2 回目以降の SessionStart | 約 0s（キャッシュヒット） |
| ベクトルキャッシュサイズ | スキル 1000 件で約 1.5MB |

### オフライン環境向け（事前配置運用・推奨）

オフラインで利用する場合、信頼できる出所から取得し、ハッシュを確認した ONNX モデルを事前に配置します。設定時は対象ホストの `venv_base` を確認してください。

```bash
# オンライン環境で
# モデルと依存関係の取得を許可した環境で埋め込みを有効にし、セッションを開始する
# キャッシュを消す必要はない
# embeddings_cache/models/ を tar 等で持ち出してオフライン環境に配置

# 整合性確認用にモデルファイルの SHA-256 を控えておくことを推奨
sha256sum <embeddings_cache/models 配下の ONNX>
```

オフライン環境では `embedding.cache_dir` でディレクトリを直接指定できます。

**Windows MAX_PATH（260 文字）自動フォールバック**

Windows では `<venv-base>` が深いパスにあると、HuggingFace のモデルファイル名（`models--<org>--<name>/snapshots/<sha>/<file>` で 80〜150 文字）と合算して MAX_PATH を超え `[WinError 206] ファイル名または拡張子が長すぎます` で DL が失敗します。

これを避けるため、`embedding.cache_dir` が **未指定** の場合に自動解決されるパス（`<venv-base>/embeddings_cache/models/`）が 100 文字を超えると、自動的に以下にフォールバックします:

```text
~/AppData/Local/skill-router/models/
```

フォールバック時は `<base>/index.log` に WARNING ログが出力されます。

明示的に `embedding.cache_dir` を指定した場合は自動フォールバックは行わず、その値を尊重します。

```json
{
  "embedding": {
    "enabled": true,
    "cache_dir": "<短いパス>/sr-models"
  }
}
```

### トラブルシュート

| 症状 | 対処 |
|------|------|
| `embedding` 機能が動かない | `/router-status` の `stats.embedding` を確認。`enabled: false` の場合は config を見直す |
| キャッシュが空 | `/router-embedding-cache` で生成状況を確認。`/router-rebuild` を再実行 |
| 推論が遅い | モデルサイズを `BAAI/bge-small-en-v1.5` などに変更、または `max_skills_per_run` を絞る |
| モデル DL に失敗 | プロキシ設定・HuggingFace への到達性を確認。エアギャップなら事前配置 |
| 想定外の推奨 | `/router-embedding-cache --show <qualified_name>` で対象スキルがキャッシュにあるか確認 |
| リポジトリ配下に `.venv` が残っている | `<repo>/.claude/.local/plugins/skill-router/.venv` は参照されません。ディスクを解放する場合は手動で削除してください |
| 初回セッション開始が長い | `embedding.enabled: true` のとき venv 構築（最大 240 秒）が走ります。完了後のセッションでは発生しません |

### セキュリティ

**通信・データ保護**

- 仮想環境の構築・再構築時は pip が設定された配布元から依存パッケージを取得します。モデルの初回取得時は Hugging Face Hub と通信します。
- `embedding_client` は fastembed の読み込み前に `HF_HUB_DISABLE_TELEMETRY` と `DO_NOT_TRACK` を `1` に設定します。
- POSIX 環境では `vectors.npz` / `manifest.json` を `0o600` 権限で保存（Windows は ACL 制御なし）
- POSIX 環境ではセッション履歴も所有者のみに制限（`sessions/<id>/` は `0o700`、`context.jsonl` / `route_decisions.jsonl` は作成時 `0o600`。文脈ファイルは更新時に新規作成して置き換える）

**キャッシュ整合性**

- `manifest.json` に `vectors_sha256` を記録し、`load_vectors` で検証。`vectors.npz` が他プロセスに改竄されると不一致となり読み込みを拒否（heuristic にフォールバック）
- `manifest.json` の `schema_version` 不一致時はキャッシュ全件を破棄して安全側に倒す
- `np.load(allow_pickle=False)` 指定により pickle 経由 RCE リスクを排除
- 入力テキストは `_sanitise_input` で NUL バイト除去・8192 文字に上限カット

**サプライチェーン**

- `fastembed>=0.3,<1.0` `numpy>=1.24,<3.0` `onnxruntime>=1.17,<2.0` を `requirements.txt` でレンジ固定
- 月次の `pip-audit` 等で CVE 確認を推奨
- モデル ONNX は事前配置運用（オフライン環境向けセクション参照）が最も安全。ハッシュ確認は `sha256sum` で実施

### ハッシュ pinning（高セキュリティ運用向け）

メンテナアカウント侵害・タイポスクワッティングへの追加対策として、`pip install --require-hashes` 用の lock ファイルを生成して使うことを推奨します。

依存更新が明示的に承認された場合だけ、作業専用の仮想環境に `pip-tools` を導入します。作業用 Python の `-m piptools compile --generate-hashes` で同梱の `requirements.txt` からロックファイルを作業先に生成します。差分と配布先の確認を経てから配布元へ反映します。利用者の環境やインストール済みの配布物は変更しません。

`references/scripts/setup/requirements.lock` を配置すると、内蔵 venv ライフサイクル管理はそれを検出して `pip install --require-hashes -r requirements.lock` に切り替えます。lock が無い場合は `requirements.txt` を使います。いずれの場合も `--only-binary=:all:` を付与し、sdist の `setup.py` 実行経路を塞ぎます。`uv lock` でも同等の lock を生成できます。

### HuggingFace モデルの revision pinning

`fastembed` の `TextEmbedding(model_name=..., revision=...)` 引数（バージョンによってはサポート）でモデルのコミット SHA を pinning できます。`embedding_client.py` のラッパ経由では現状 revision 引数を渡していないため、HF Hub 上のモデル差し替えが反映される TOFU リスクが残ります。最高セキュリティが必要な環境では:

1. オンライン環境で 1 回モデルを DL し `sha256sum embeddings_cache/models/.../*.onnx` を控える
2. オフライン環境に `embeddings_cache/models/` ごと配置し、ハッシュ照合
3. 以後の `embedding.cache_dir` を当該パス固定にして HF への接続を一切させない

事前配置運用と組み合わせることで実効的に SHA pinning と同等の防御になります。

**悪意あるスキルからのルーティング誘導**

LLM 拡張は posting 一覧を増やすだけでなく、悪意あるスキルが description / use_when / evals に意味的"釣り文句"を埋め込むことで埋め込み類似度を吊り上げ、ユーザの無関係な発話で当該スキルを `high` 推奨させる攻撃が成立しえます。

**緩和策（運用手順）:**

1. **インストール前のレビュー**: `enabledPlugins` に追加するプラグインは信頼できるソースのみに限定する
2. **定期的な棚卸し**: `~/.claude/settings.json` の `enabledPlugins` を月次で確認し、不要なプラグインを除外する
3. **拡張内容の確認**: `/router-embedding-cache --show <qualified_name>` でスキル別のキャッシュ内容を確認できます。意図と乖離した内容なら `--clear` で削除候補を確認
4. **DoS 対策**: `embedding.max_skills_per_run` は最大 10000 にクランプされ、巨大設定による SessionStart ブロックを防止

## 動作概要

```text
[SessionStart]
  └─ build_index.py でホスト別のインストール情報と各 SKILL.md / evals を走査し
     index-<scope>.json に索引と逆引きを保存
     （installed_plugins.json schema v1 / v2 に対応。未対応バージョンは
      警告ログを残しフェイルオープン）
     │
     └─ [embedding.enabled のとき]
        embedding_enrich が除外句を除いた description + use_when +
        trigger_phrases + evals.prompt を結合して fastembed で 384 次元
        ベクトル化し、<base>/embeddings_cache/vectors.npz に保存
        （content hash で差分のみ再計算）

[UserPromptSubmit]
  └─ route.py が prompt を受け取り
     ├─ config.json の重み・閾値・embedding 設定ロード
     ├─ 逆引き索引で候補を最大 50 件に絞り込み
     ├─ keyword / trigger_phrase / eval / context / file_ext / skip_phrase でスコア計算
     ├─ [embedding.enabled のとき]
     │   embedding_route がプロンプトをベクトル化し、候補とのコサイン類似度を
     │   weight 倍して heuristic スコアに加算 → 再ソート
     ├─ top1 絶対値 + top1/top2 相対比で high / mid / low 判定
     └─ high → 確定推奨 1 件、mid → 候補上位 3 件を additionalContext に注入
```

詳細設計は本プラグインの `references/scripts/routing/` 配下の各モジュール docstring（`build_index.py` / `route.py` / `embedding_client.py` / `embedding_enrich.py` / `embedding_route.py`）を参照してください。

### venv のライフサイクル

標準機能には `<venv-base>/runtime/workspace/.venv` を使います。自動推薦が有効な `SessionStart`、または初めての手動診断・再構築で、外部通信なしに `venv --without-pip` で作成します。プロンプト処理中は構築しません。使用可能な仮想環境がなければ自動推薦を見送り、入力をそのまま通します。手動検索は引き続き利用できます。

軽量環境は `.venv` ディレクトリを新しく確保できた処理だけが構築します。所有印を先に書き、構築成功後に完了印を付けます。中断や競合時は相手の完了を短時間待ち、未完成なら既存ファイルを残したまま `runtime/recovery-<番号>/workspace/.venv` で再開します。旧版の完了済み環境も再利用できます。復旧先の準備にも失敗した場合は、選択中の利用者領域の空き容量、書込権限、リンクの有無と Python の導入状況を確認してください。

`SKIP when`、`SKIP if`、`SKIP for` 以降の除外句は、通常のキーワード・発話例・埋め込みには加えません。英語の動詞や日本語の複合語を共通の語彙で照合し、対応する動詞と名詞の両方が一致すると減点を強めます。`trigger` 配列も発話例に含めます。

入力全体が説明文の引用例に一致し、該当するスキルが一つだけなら、検索用の単語を抽出できないときも候補に含めます。引用例が複数スキルに重なる場合、同じ文が除外句にもある場合、一つの除外条件で動詞と対象が両方とも一致する場合はこの補正を行いません。たとえば、単体テストの実行を除外する条件は、結合テストの発話例と区別します。部分一致や `trigger` 配列だけの一致には通常の採点を使います。

次の表は任意の埋め込み用環境だけに適用します。`setup_venv.sh` と `teardown_venv.sh` は開発・テスト時の `.agent/.local/work/<ID>/workspace/` 専用です。両方の実行環境をこの手順で撤去することはできません。

| 項目 | 内容 |
|-----|------|
| 配置先 | `router-status` の `venv_base` 以下にある `.venv`。Codex は上表の状態データ領域、Claude Code は `${CLAUDE_PLUGIN_DATA}` または `<Claude 設定ディレクトリ>/.local/plugins/skill-router/` を使う |
| 構築契機 | `SessionStart` の `ensure`。`embedding.enabled: true` かつ venv 未構築のとき |
| 撤去契機 | `SessionStart` で所有印を確認し、明示的に `embedding.enabled` を `false` にした場合、依存定義が空になった場合、最終利用（`.venv-last-used` の更新時刻）から `venv.ttl_hours`（既定 168 時間）を超えた場合に撤去します。有効なまま期限を超えると再構築します。 |
| 再構築 | `ModuleNotFoundError` / `ImportError` の traceback 検出時、1 セッション最大 3 回 |
| 構築失敗時 | 連続 3 回失敗すると 6 時間は再試行しない（オフライン環境で毎セッション待たされないため） |
| 監査ログ | 撤去・構築の結果を `<venv-base>/venv-lifecycle.log` に記録（マスク適用・256KiB 上限） |

新規の専用環境には構築を始める前に `.venv/.skill-router-venv` を作ります。構築中に止まった場合はこの所有印を確認して再構築します。設定や依存定義の読み込みに失敗した場合、`embedding.enabled` が未設定または真偽値以外の場合、所有印のない旧環境や別用途のディレクトリは自動撤去しません。所有印のない既存環境で再構築が必要なときは、`router-status` の `venv_base` と保存内容を確認し、既存の `.venv` を退避してからセッションを再開してください。

仕様の正本は `references/scripts/routing/venv_lifecycle.py` のモジュール docstring です。

リポジトリ配下（`<repo>/.claude/.local/plugins/skill-router/.venv`）に venv が残っている場合、それは参照されません。ディスクを解放する場合は手動で削除してください。

## ファイル構成

```text
plugins/skill-router/
├── .claude-plugin/
│   └── plugin.json
├── LICENSE
├── README.md
├── .codex-plugin/plugin.json
├── adapters/claude-code.json
├── adapters/codex.json
├── adapters/claude-commands/
│   ├── router-rebuild.md
│   ├── router-status.md
│   ├── router-toggle.md
│   └── router-embedding-cache.md   # 埋め込みキャッシュ管理
├── skills/
│   ├── suggest-skill/            # 共通の手動検索
│   └── skill-router/
│       ├── SKILL.md
│       ├── README.md
│       └── evals/                   # 動作例と期待結果
└── references/
    ├── suggestion.md             # 検索・入力・出力の仕様
    ├── CLAUDE.md                 # AI 向けナビゲーション
    ├── README.md                 # 人間向けインデックス
    ├── scripts/
    │   ├── suggest.mjs            # 共通の手動検索
    │   ├── CLAUDE.md
    │   ├── hooks/
    │   │   ├── codex_start.sh
    │   │   ├── codex_prompt.sh
    │   │   ├── build_index_on_start.sh
    │   │   └── route_prompt.sh
    │   ├── routing/
    │   │   ├── codex_registry.py     # Codex の公開範囲と有効化情報の照合
    │   │   ├── build_index.py        # インデックス生成 + <base> 解決
    │   │   ├── index_store.py        # 設定先別の索引・逆引きの一括読込
    │   │   ├── route.py              # スコアリング + additionalContext 生成
    │   │   ├── config_io.py          # config.json ローダ
    │   │   ├── session_state.py
    │   │   ├── parse_evals.py
    │   │   ├── venv_lifecycle.py     # venv 構築・撤去・TTL 判定
    │   │   ├── embedding_client.py   # fastembed ラッパー
    │   │   ├── embedding_enrich.py   # スキルベクトル化
    │   │   └── embedding_route.py    # コサイン類似度補助スコア
    │   ├── commands/
    │   │   ├── router.sh             # 両ホストの共通操作
    │   │   ├── router_ops.py         # 状態・キャッシュ診断
    │   │   ├── cleanup_plan.py       # 承認対象の照合と削除
    │   │   ├── resolve_base.sh       # <base> / <venv-base> 解決（実行時必須）
    │   │   ├── toggle.sh             # /router-toggle の実体
    │   │   ├── clear_embedding_cache.sh
    │   │   └── clean_old_sessions.py # /router-status --clean の実体
    │   ├── run/
    │   │   └── run_via_job.sh        # 手動実行用ラッパー（タイムアウト + UTF-8 強制）
    │   ├── setup/
    │   │   ├── requirements.txt      # fastembed + numpy + onnxruntime
    │   │   ├── setup_venv.sh         # 開発・テスト用（実行時の環境とは分離）
    │   │   └── teardown_venv.sh
    │   ├── research/                 # 隔離環境で手動実行する検証スクリプト
    │   │   ├── CLAUDE.md
    │   │   ├── s1_session_id.py
    │   │   ├── s2_hook_concat.py
    │   │   ├── s3_plugin_data_var.py
    │   │   ├── s4_session_start_clear.py
    │   │   └── s5_python_startup_latency.py
    │   └── tests/                    # ユニットテスト（Bash ヘルパの検証も含む）
    │       ├── test_build_index.py
    │       ├── test_route.py
    │       ├── test_session_state.py
    │       ├── test_parse_evals.py
    │       ├── test_venv_lifecycle.py
    │       ├── test_embedding_client.py
    │       ├── test_embedding_enrich.py
    │       └── test_embedding_route.py
    └── templates/
        ├── CLAUDE.md
        ├── config.default.json           # <base> 用（重み・閾値・候補絞込）
        └── config.venv-base.default.json # <venv-base> 用（venv・embedding）
```

## ライセンス

[MIT License](LICENSE) の下で配布されています。
