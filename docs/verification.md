# マーケットプレイスの検証手順

リポジトリのルートから実行する。ホスト固有のカタログとプラグイン本体を配布し、試験用のハーネスと進捗は配布物に含めない。実行環境と依存パッケージは [業務処理の比較試験](../tests/business/README.md) を参照。

## 何を確認するか

| 対象 | 検査内容 | 再現手順 |
|---|---|---|
| カタログと版 | 両ホストから同じディレクトリを参照し、各マニフェスト、版、導入コマンドが一致する | `node plugins/extension-toolkit/references/scripts/native/check.mjs --root . --base "$(git rev-parse main)"` |
| 生成と掲載 | 生成のプレビュー、登録・解除、README の同期、不整合時の停止 | `node tests/wave1/generation.mjs` と `node tests/wave1/checks.mjs` |
| 進捗の引き継ぎ | 同じ作業 ID と成果物で両方向に再開し、複数候補、古い内容、リンク先の逸脱を拒否する | `node tests/wave0/handoff.mjs` と `node tests/wave0/handoff.mjs --generated` |
| 操作名の対応 | [コマンド対応表](commands.md) と両ホストで公開されるスキルを照合する | `node tests/continuity/portability.mjs` と `node tests/repair/router.mjs` |
| 調査台帳 | 引用の照合、確度の計算、文字コード、伏せ字、敵対的なリポジトリ、過去の台帳との照合、手元の試験用サーバーからの複製 | `node --test "tests/investigation/*.test.mjs"` |
| 調査の実モデル評価 | 架空の通販リポジトリでの正答、引用の正確さ、時間と費用。モデルの利用枠を使うため、ローカルで明示したときだけ行う | [手順と測定結果](../tests/investigation/live/README.md) |
| 導入後の変換 | 合成した日本語、表、画像を含む Markdown を HTML に変換し、引き継ぎ後も内容と出力先を確認する | [手動 CLI 試験](../.github/workflows/plugin-checks.yml) の `tests/continuity/flow.mjs` |

## 配布と試験の境界

- Claude Code は `.claude-plugin/plugin.json`、Codex は `.codex-plugin/plugin.json` を使用する。プラグイン直下に別の `plugin.json` を置くと Codex の選択が変わる。既定の `hooks/hooks.json` と明示設定の併用で Claude Code 側のフックが重複するため、ホスト別のファイルだけを明示する。[識別用サンプル](../tests/wave0/hosts.mjs) では検出と信頼付与後の実行を区別する。
- このリポジトリはルートの `/.agent/` を Git 管理から除外する。引き継ぎ試験は [サンプル用のハーネス](../tests/fixtures/harness/project.md) を隔離先に配置する。`--generated` では同じ試験を [project-harness](../plugins/project-harness/README.md) で初期化した案件で実行する。どちらも案件の仕様を Git 管理し、`/.agent/.local/` の進捗や成果物がコミットに含まれないことを検査する。
- [自動検査](../.github/workflows/plugin-checks.yml) は公開リポジトリの Windows と Ubuntu で実行する。手動の CLI 試験では両ホストの実行ファイルとループバックの模擬応答を使う。実モデルの判断と第三者査読はローカルで別に確認する。操作権限や実サービスの操作は引き継がない。
