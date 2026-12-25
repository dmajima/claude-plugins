# templates/

## 目的

拡張要素の新規作成時にコピー元として使用する **ひな形ファイル** を管理する。

## ファイル一覧

| 相対パス | 用途 |
|---|---|
| `native/skill.md.tmpl` | 両ホストで利用するスキルの本文 |
| `native/procedures.md` | 生成したスキルから読む共通手順 |
| `native/progress.md` | 利用先の作業 ID に対応する進捗の雛形 |
| `native/AGENTS.md` | Codex の入口の記述例 |
| `native/CLAUDE.md` | Claude Code の入口の記述例 |
| `skill/SKILL.md` | スキルの構成例 |
| `skill/README.md` | 利用者向けのスキル案内の雛形 |
| `skill/references/procedures.md` | スキル固有の手順 |
| `skill/references/setup.md` | 実行環境の説明 |
| `skill/evals/README.md` | 評価手順の雛形 |
| `skill/evals/case-template.md` | 評価ケースの雛形 |
| `skill/evals/demo.sh` | 実演用のスクリプト例 |
| `plugin/.claude-plugin/plugin.json` | Claude Code 用のマニフェスト |
| `plugin/LICENSE` | MIT ライセンス本文 |
| `plugin/README.md` | プラグインの導入・利用案内の雛形 |
| `command/command.md` | コマンドの入力と委譲先 |
| `agent/agent.md` | 単独の役割定義 |
| `agent/team.md` | チームの構成と進め方 |
| `hook/hooks.json` | Claude Code 向けイベント設定の例 |
| `hook/README.md` | フックの利用案内の雛形 |
| `marketplace/.claude-plugin/marketplace.json` | Claude Code 向けカタログの雛形 |
| `marketplace/README.md` | 一覧表と導入方法の雛形 |
| `readme/README.md` | 汎用の案内文の雛形 |

## 利用ルール

- テンプレートは `*-toolkit` スキルがコピー・展開する。直接編集して成果物にしない
- テンプレート内の `{placeholder}` は展開時に置換される。プレースホルダの残存チェックは `run_checks.py` が担当
- テンプレート内の相対パス（`../../references/...`）は展開先で解決される。展開前の状態ではリンク切れが正常
- テンプレートの更新時は、対応する `*-toolkit` スキルの手順書も確認する
