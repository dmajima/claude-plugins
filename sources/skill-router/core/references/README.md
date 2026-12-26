# プラグイン共通 references（人間向けインデックス）

`skill-router` プラグインの実行コード・調査記録・設定テンプレートを格納するディレクトリです。

この README は[導入ガイド](../README.md)を補う人間向けの索引です。Claude Code と Codex は実行時にこの README を参照せず、各スキルの手順と同梱資料を使います。

## ディレクトリ構成

| パス | 内容 |
|-----|------|
| [suggestion.md](suggestion.md) | [手動検索](../scripts/suggest.mjs) の使い方と制限 |
| [共通操作](../scripts/commands/router.sh) | 両ホストの索引再構築・トグルと[状態・キャッシュ管理](../scripts/commands/router_ops.py) |
| [Codex 導入確認](../scripts/routing/codex_registry.py) | 利用者が有効化したネイティブプラグインと配布スキルの照合 |
| `scripts/hooks/` | `SessionStart` / `UserPromptSubmit` フックのエントリポイント（Bash） |
| `scripts/routing/` | インデックス生成・スコアリング・埋め込み・セッション状態・venv ライフサイクルの実装（Python） |
| `scripts/commands/` | スラッシュコマンド（`/router-toggle` 等）の実体と `<base>` 解決の Bash 実装 |
| `scripts/setup/` | 開発・テスト用の venv 構築・撤去スクリプトと依存定義（`requirements.txt`） |
| `scripts/run/` | 手動実行用のラッパー（タイムアウト付き・UTF-8 強制）。フック経路は経由しません |
| `scripts/tests/` | 標準ライブラリ `unittest` による回帰テスト |
| `scripts/research/` | 設計時に Claude Code の実挙動を実測した調査スクリプト（手動実行用） |
| `templates/` | `config.json` の既定値テンプレート |


## 開発時の要点

Codex は [SessionStart](../scripts/hooks/codex_start.sh) と [UserPromptSubmit](../scripts/hooks/codex_prompt.sh) からホスト名を指定し、同じスクリプトへ渡します。状態データと実行環境は Codex の利用者用領域の `.local/plugins/skill-router/` に置きます。以下の3段階の解決は Claude Code に適用します。

- フック経路はフェイルオープンです。異常時も `exit 0` で透過し、プロンプト送信やセッション開始を妨げません
- `<base>` の解決順（`CLAUDE_PLUGIN_DATA` → リポジトリルート → ホーム）は Python 版（`scripts/routing/config_io.py`）と Bash 版（`scripts/commands/resolve_base.sh`）の 2 実装があります。片方だけを変更すると解決結果が食い違うため、`scripts/tests/test_resolve_base.py` が同一環境での出力を突き合わせています
- 実行時の venv は `scripts/routing/venv_lifecycle.py` が `<venv-base>/.venv` に管理します。`<venv-base>` は `${CLAUDE_PLUGIN_DATA}`、無ければホーム配下で、**リポジトリ配下は使いません**（clone したリポジトリが同梱するインタプリタをフックが実行しないための境界）。index / config / セッションを置く `<base>` はリポジトリ相対を含むため、両者は解決順が異なります
- `scripts/setup/setup_venv.sh` は開発・テスト時に作業領域へ venv を用意するための補助スクリプトで、実行時の venv 管理とは役割が異なります
- 埋め込み機能（`fastembed`）は既定で無効です。テストは `fastembed` 不在環境でもスキップにより完走します

## テストの実行方法

リポジトリルートから次を実行します。

```bash
"${VENV_PYTHON:?}" -m unittest discover -s sources/skill-router/core/scripts/tests -t sources/skill-router/core/scripts/tests -p "test_*.py"
```

## 編集時の注意

- ファイルを追加・改名した場合は、関係する索引も更新してください。
- `scripts/routing/` を変更した場合は `scripts/tests/` の該当テストも更新してください
- `scripts/research/` は調査記録です。実行経路（フック・コマンド・テスト）から参照しないでください
