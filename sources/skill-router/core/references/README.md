# プラグイン共通 references（人間向けインデックス）

`skill-router` プラグインの共通資料と設定テンプレートを格納するディレクトリです。

この README は[導入ガイド](../README.md)を補う人間向けの索引です。エージェントは実行時にこの README を参照せず、各スキルの手順と同梱資料を使います。

## ディレクトリ構成

| パス | 内容 |
|-----|------|
| [suggestion.md](suggestion.md) | [手動検索](../scripts/suggest.mjs) の使い方と制限 |
| [host.md](host.md) | ホストごとの対象・入口・フック・保存先 |
| `templates/` | `config.json` の既定値テンプレート |

実行コードは [scripts/](../scripts/) にあります。

| パス | 内容 |
|-----|------|
| [共通操作](../scripts/commands/router.mjs) | 両ホストの索引再構築・トグルと[状態・キャッシュ管理](../scripts/commands/router_ops.py) |
| [Codex 導入確認](../scripts/routing/codex_registry.py) | 利用者が有効化したプラグインと配布スキルの照合 |
| `scripts/hooks/` | 索引作りと推薦の共通処理（Node.js）。ホストごとの入口から呼ばれます |
| `scripts/lib/` | 保存先の決定と、Python の環境の準備・起動（Node.js） |
| `scripts/routing/` | インデックス生成・スコアリング・埋め込み・セッション状態・venv ライフサイクルの実装（Python） |
| `scripts/commands/` | 操作（`router-toggle` 等）の実体 |
| `scripts/setup/` | 依存の一覧（`requirements.txt`） |
| `scripts/research/` | 設計時にホストの実挙動を実測した調査スクリプト（手動実行用） |

## 開発時の要点

- フック経路はフェイルオープンです。異常時も `exit 0` で透過し、プロンプト送信やセッション開始を妨げません
- `<base>` の解決順は Python 版（`scripts/routing/config_io.py`）と Node.js 版（`scripts/lib/places.mjs`）の 2 実装があります。片方だけを変更すると解決結果が食い違うため、生成した配布物に向けた試験が、同一環境での出力を突き合わせています
- 埋め込み用の venv は `scripts/routing/venv_lifecycle.py` が `<venv-base>/.venv` に管理します。`<venv-base>` は利用者の領域だけから決まり、**リポジトリ配下は使いません**（clone したリポジトリが同梱するインタプリタをフックが実行しないための境界）。index / config / セッションを置く `<base>` はリポジトリ相対を含むことがあるため、両者は解決順が異なります
- 埋め込み機能（`fastembed`）は既定で無効です。テストは `fastembed` 不在環境でもスキップにより完走します

## テストの実行方法

試験は配布物に入りません。[公開リポジトリ](https://github.com/dmajima/claude-plugins)のルートから、次を実行します。

```bash
V100_PLUGIN_PYTHON="<Python の絶対パス>" node --test "tests/v100/plugins/skill-router/*.test.mjs"
```

## 編集時の注意

- ファイルを追加・改名した場合は、関係する索引も更新してください。
- `scripts/routing/` を変更した場合は、正本の `scripts/tests/` の該当テストも更新してください
- `scripts/research/` は調査記録です。実行経路（フック・操作・テスト）から参照しないでください
