# 波0 検証記録　Markdown → HTML

2026年12月13日（JST）　対象は `dmajima/claude-plugins`、基準は `5c05d9a`。ローカルの PoC として、両 CLI で同一ソースから導入し、同じ入力から同一の HTML を生成できた。実モデルによる一連の操作とデスクトップでの動作は未検証。

## 採用した構成

| 項目 | Claude Code | Codex |
|---|---|---|
| カタログ | `.claude-plugin/marketplace.json`（既存13件、変更なし） | `.agents/plugins/marketplace.json`（1件） |
| インストール ID | `convert-doc@dmajima-claude-plugins` | `convert-doc@dmajima-codex-plugins` |
| 参照先 | `./plugins/convert-doc` | `source.source = local`、`source.path = ./plugins/convert-doc` |
| プラグイン内の定義 | `.claude-plugin/plugin.json` | `.codex-plugin/plugin.json` |
| 入口 | `/convert-doc:doc-convert-html`。既存6スキルと7コマンドを維持 | `$convert-doc:doc-convert-html` の1件。`skills` は `./skills/doc-convert-html/` |
| 版・ライセンス | 5.1.0、MIT | 5.1.0、MIT |

両方のプラグインに同じディレクトリ全体が入る。Codex の公開範囲はスキル探索先で絞った。既存のコマンド、PDF、PPTX のファイルは同梱される。Codex での起動に Claude 互換カタログ・マニフェスト・コマンド変換・環境変数は不要。両方ともフックと MCP は登録しない。

`SKILL.md`、変換手順、Python 処理、テンプレートは一組。実行時のアセットはスクリプトの位置から解決する。HTML 単体の直接依存5件は全体の依存定義からも参照する。個別の UI やローカルデザイン探索はホストごとの補足に分けた。

## 変更ファイル

| 範囲 | ファイル |
|---|---|
| リポジトリ直下 | `.agents/plugins/marketplace.json`、`.gitignore`、`README.md` |
| `.agent/` | `project.md`、`references/README.md`、`references/wave0.md` |
| `plugins/convert-doc/` | `.claude-plugin/plugin.json`、`.codex-plugin/plugin.json`、`README.md` |
| 同プラグインの `references/` | `hosts/{claude-code,codex}.md`、`scripts/convert-html/convert.py`、`scripts/setup/{requirements,requirements-html}.txt` |
| 同プラグインの `skills/doc-convert-html/` | `SKILL.md`、`README.md`、`references/{setup,procedures,css-js-selection}.md` |
| `tests/wave0/` | `sandbox.mjs`、`handoff.mjs`、`hosts.mjs`、`probe.mjs`、`html.mjs` |

## 実測環境

| 対象 | 確認した版・用途 |
|---|---|
| Windows x64 | 26H2、ビルド 26300.10253 |
| PowerShell | 7.7.0 で全体試験。Windows PowerShell 5.1.26100.10248 は日本語・空白入りパスの変換を確認 |
| ホスト | codex-cli 0.163.0、Claude Code 2.1.346 |
| 実行環境 | Git 2.41.0.windows.2、Node.js 24.16.0、uv 0.11.11、CPython 3.9.8 |

## 導入・起動・変換

1. 新規のホームと設定領域をホスト・ケース別に用意した。両カタログを持つ同一チェックアウトと、相手側カタログ・マニフェストを省いたコピーを各 CLI で試した。Codex 単体のコピーは `commands/` も省いた。
2. 各 CLI の `plugin marketplace add` から Codex の `plugin add`、Claude Code の `plugin install` まで実行。導入済みファイルと正本の内容を照合した。`codex exec` と `claude -p` の明示起動時、ループバックの受信先でスキル本文と参照先が要求に入ることを確認し、意図的に HTTP 400 で終了した。実認証情報を渡さず、モデルの応答・ツール選択は試していない。
3. 同じ試験内で導入先の `convert.py` をテストから直接実行した。両ホスト各2構成で、日本語の見出し・表・目次・PNG・CSS・JS を含む出力がバイト単位で一致した。入力不変、外部 URL の読み込みなし、既存出力の上書き拒否、Mermaid の送信前停止を確認した。Windows でのサンプル HTML の SHA-256 は `c157c8cd5ff80915bf8401d358eea7e466d52d483d75795d67a413d608871884`。
4. 既存 `evals/demo.sh` は9件合格。Claude Code の `plugin validate` は警告付き合格。既存カタログの未使用フィールド等9件と、単体検査での `category`・アイコン未設定を確認した。公開審査は対象外。
5. 別の隔離プロファイルで基準コミットのローカル配布元から Claude 版を導入した。試験用コピーを差し替えて `claude plugin update` を実行し、`5.0.0 → 5.1.0 → 5.0.0` を `plugin list` と `plugin details` で確認した。

## マニフェストとフック

試験用コピーで各版を変えた。通常の同居時は Codex が `.codex-plugin` の 8.0.1、Claude Code が `.claude-plugin` の 8.0.2 を採用した。比較用にルート `plugin.json` を加えると Codex はそちらの 8.0.3 を選び、6スキルが有効になった。Claude Code は 8.0.2 のまま。採用パッケージにルート版を置かない。

| SessionStart の試験条件 | Codex の hooks/list | Claude Code の実行マーカー |
|---|---|---|
| 採用形と片側のみ | 0件 | なし |
| `hooks/hooks.json` のみ | 既定 | 既定 |
| 既定と両ホストの明示ファイルが同居 | Codex 用だけ | 既定と Claude 用の両方 |
| `adapters/` のホスト別ファイルを各自が明示。既定なし | Codex 用だけ | Claude 用だけ |

Codex は `app-server` の `skills/list` と `hooks/list` を使用。試験用フックはすべて `untrusted` で、要求本文にマーカーはなかった。信頼設定は変更せず、承認後の実行は未検証。Claude Code の `plugin details` は同一イベントを1件と数えるため、`--include-hook-events` の個々の出力で判定した。Windows の隔離環境では Git Bash の初期化に失敗したため、Claude 側で動かすマーカーは PowerShell を指定した。

フックを持つプラグインでは既定位置を空け、個別のパスを明示する。選択の違いは [OpenAI のパッケージ仕様](https://developers.openai.com/plugins/build/plugins) と [Claude Code のマニフェスト仕様](https://code.claude.com/docs/en/plugins/manifest-reference) も参照。配布の参考は [Intuit のカタログ](https://github.com/intuit/intuit-plugins-official/blob/main/.agents/plugins/marketplace.json)。

## Git 境界と再開

- 隔離した日本語・空白入りサンプルで `git add .` 後のツリーを比較した。`.agent/project.md`、`.agent/references/README.md`、ダミーの `.sync-state.json` は追跡対象。`git check-ignore -v --no-index` で除外規則を特定し、`git ls-files -- .agent/.local/` は空だった。インデックスから別ディレクトリに展開すると進捗は含まれなかった。
- 同じタスクで Claude → Codex → Claude の役を順に切り替え、入口、規約、基準、前担当の記載、同じ成果物への相対リンクを確認した。旧見出しを維持し、フォルダは1件のまま。古いハッシュと排他中の書き込みは原本を保ち下書きに分けた。候補複数、未指定先の新規生成、絶対パス、親参照、ジャンクション越境を拒否する条件を試した。
- この確認はファイル契約のサンプル。実ホスト間の対話セッション、同時プロセスの負荷試験、別 worktree・別端末での明示コピーや実案件の移行は含まない。CLI の進捗管理を自動化する常駐処理も追加していない。

## 再現方法

信頼できるチェックアウトのルートで実行する。検証先はリポジトリ直下の `.agent/.local/work/`。Git 除外と未追跡を先に確認する。CLI は上記の版、Node.js は22以上を使用する。下記は新規試験用の Bash 例。番号が使用済みなら次の空き番号を選ぶ。

```bash
set -eu
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8
node tests/wave0/handoff.mjs
TASK="$PWD/.agent/.local/work/$(date +%Y%m%d)_01_wave0_check"
mkdir "$TASK"
mkdir "$TASK/workspace"
export TMPDIR="$TASK/workspace" UV_CACHE_DIR="$TASK/workspace/uv-cache"
uv --no-config venv --python 3.9 "$TASK/workspace/.venv"
PY="$TASK/workspace/.venv/Scripts/python.exe"
if [ ! -f "$PY" ]; then PY="$TASK/workspace/.venv/bin/python"; fi
uv --no-config pip install --python "$PY" -r plugins/convert-doc/references/scripts/setup/requirements-html.txt
node tests/wave0/hosts.mjs "$PY"
bash plugins/convert-doc/skills/doc-convert-html/evals/demo.sh "$PY"
```

Windows のジャンクション作成や Git Bash の初期化が制限される場合は、その項目を未検証として扱う。ホスト試験は新しい隔離プロファイルにローカル登録を行い、試験コピーのフックは固定文字列のみを出力する。プロファイル、ログ、生成物を Git に追加しない。

## 次の PR と保留事項

- `plugin-toolkit` と `skill-toolkit` に両対応・片側のみの生成を追加し、既存プラグインの Codex 掲載は明示指定に限る。スキルの公開範囲と再生成時の差分を検査する。
- `marketplace-toolkit` と `readme-toolkit` はカタログごとの source 形式、名前・版・ライセンス、導入例を検査する。公開処理は分ける。
- `hook-toolkit` は既定ファイルと明示指定の併存を検査する。`extension-review` と CI に両ホストの選択・起動、参照の閉包、Git 追跡、競合試験を取り込む。フック未実行を合格に数えない。
- ChatGPT デスクトップの Codex、Linux、実モデル経由の変換・再開、信頼済み Codex フック、リモート配布、PDF/PPTX の回帰を保留する。スキルの `--offline` は任意の生 HTML や外部画像 URL を無害化する機能ではない。
