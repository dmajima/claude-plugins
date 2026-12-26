# マーケットプレイスの検証手順

リポジトリのルートから実行する。ホスト固有のカタログとプラグイン本体を配布し、試験用のハーネスと進捗は配布物に含めない。実行環境と依存パッケージは [業務処理の比較試験](../tests/business/README.md) を参照。
[新構成への作り替え](restructure/README.md)の途中なので、旧構成（`plugins/`）と新構成（`sources/`・`client-adapters/`・`distributions/`）が並ぶ。検査器は両方に対応する。Node.js は 24 以上を使う。

## 何を確認するか

| 対象 | 検査内容 | 再現手順 |
|---|---|---|
| リポジトリの全体 | カタログの参照先が、プラグインの状態（旧構成か新構成か）に合い、マニフェスト・版・導入コマンド・台帳・配布物が一致する。基準のコミットから、版が上がり、公開範囲の拡大が台帳に書かれている | `node tooling/toolkit.mjs check --base "$(git merge-base HEAD origin/main)"`（PR の前は、宛先の枝の先頭を渡す） |
| 新構成の配布物 | 正本から作り直した結果と、パス・内容・mode が同じ。規格・配置・意味・安全・公開範囲・証跡の区分ごとの判定 | `node tooling/toolkit.mjs validate --all` と、検体の `node tooling/toolkit.mjs validate --root tests/fixtures/example --shared-root . --name example` |
| 新構成の試験（V100） | 生成器、参照用の読込器、模擬の MCP、ランチャー、フックの共通処理、作業 ID と進捗、同梱の Python | `node --test "tests/v100/*/*.test.mjs"` と [tests/v100](../tests/v100/README.md) の手順。実機の試験も同じ資料にある |
| 旧構成の生成と掲載 | 生成のプレビュー、登録・解除、README の同期、不整合時の停止 | `node tests/wave1/generation.mjs` と `node tests/wave1/checks.mjs` |
| プラグインの廃止 | 別のプラグインへの統合による廃止だけを認め、移管漏れ、片方のホストだけの切り替え、版の据え置き、案内の漏れ、無関係な削除を止める | `node tests/wave1/retirement.mjs`（カタログと版の検査に `--base` を付けて使う） |
| 進捗の引き継ぎ | 同じ作業 ID と成果物で両方向に再開し、複数候補、古い内容、リンク先の逸脱を拒否する | `node tests/wave0/handoff.mjs` と `node tests/wave0/handoff.mjs --generated` |
| 旧版の案件との互換性 | 旧版で作った[架空の利用先](../tests/fixtures/projects/README.md)で、ハーネスの検査と再初期化、両ホストの通知、作業の再開、保存版の確認・照合が変わらない。期待値は旧版の出力で固定する | `node tests/harness/compat.mjs <Bash の絶対パス>` |
| 画面の管理と更新漏れ | 台帳の形式、管理欄だけの書き換え、プレビューと適用、記録、画面ごとの判定と理由、改名・削除・競合・リンク経由の書き込みの停止、`validate_harness.sh` と `harness.mjs` の一致。検査を 1 つ外した写しが落ちることも確かめる | `node tests/harness/screens.mjs <Bash の絶対パス>` |
| 製品変更の数え方 | 登録した画面の資料を除いた件数、混在したコミット、管理外の同名フォルダ、改名、マージ、サブモジュール、作業ツリーの台帳で件数が変わらないこと、両ホストの通知と明示の検査の一致 | `node tests/harness/drift.mjs <Bash の絶対パス>` |
| 他人が用意したリポジトリ | 履歴の一部しかない複製や、取得先がコマンドの設定でも外部へ接続しない。小さなリポジトリに詰めた膨大な数のファイルと大きな台帳で、時間とメモリを使い続けない。案件に置かれた `git.exe` を起動しない。見えない文字を出力に残さない | `node tests/harness/hostile.mjs <Bash の絶対パス>` |
| 統合の受入条件 | [作業指示書](project-harness-design-bridge-integration.md)第 6 章の 01〜08。利用者とホストが呼ぶ入口だけを使い、期待値は指示書の文言から決める。撮影の分は、本物の構築・撮影スクリプトを、通信とブラウザの代わりの部品で動かす。09 は次の行の `switch-hosts.mjs` | `node tests/harness/acceptance.mjs <Bash の絶対パス>` と `node tests/harness/acceptance-capture.mjs <Python 3.12〜3.14> <Bash の絶対パス>` |
| 画面設計の 3 スキル | 版の保存・照合、撮影環境の構築と撤去の条件、撮影の入口、外部と送受信する経路と未知の実行ファイルがないこと | `tests/extra/` の `design.mjs`・`design-setup.mjs`・`design-capture.mjs`（引数は `plugins/project-harness`） |
| design-bridge からの切り替え | 旧版で作った撮影環境を作り直さずに使える。旧名だけの推薦の索引が新しい名前に作り直される。両 CLI で併存・旧版の削除・切り戻しができ、統合版だけで 7 スキルが 1 つずつ出る | `node tests/harness/capture-compat.mjs`、`node tests/harness/router-switch.mjs <仮想環境の Python>`、`node tests/extra/switch-hosts.mjs`（両 CLI が要る） |
| 操作名の対応 | [コマンド対応表](commands.md) と両ホストで公開されるスキルを照合する | `node tests/continuity/portability.mjs` と `node tests/repair/router.mjs` |
| 調査台帳 | 引用の照合、確度の計算、文字コード、伏せ字、敵対的なリポジトリ、過去の台帳との照合、手元の試験用サーバーからの複製 | `node --test "tests/investigation/*.test.mjs"` |
| 調査の実モデル評価 | 架空の通販リポジトリでの正答、引用の正確さ、時間と費用。モデルの利用枠を使うため、ローカルで明示したときだけ行う | [手順と測定結果](../tests/investigation/live/README.md) |
| 導入後の変換 | 合成した日本語、表、画像を含む Markdown を HTML に変換し、引き継ぎ後も内容と出力先を確認する | [手動 CLI 試験](../.github/workflows/plugin-checks.yml) の `tests/continuity/flow.mjs` |

## 配布と試験の境界

- Claude Code は `.claude-plugin/plugin.json`、Codex は `.codex-plugin/plugin.json` を使用する。プラグイン直下に別の `plugin.json` を置くと Codex の選択が変わる。既定の `hooks/hooks.json` と明示設定の併用で Claude Code 側のフックが重複するため、ホスト別のファイルだけを明示する。[識別用サンプル](../tests/wave0/hosts.mjs) では検出と信頼付与後の実行を区別する。
- このリポジトリはルートの `/.agent/` を Git 管理から除外する。引き継ぎ試験は [サンプル用のハーネス](../tests/fixtures/harness/project.md) を隔離先に配置する。`--generated` では同じ試験を [project-harness](../plugins/project-harness/README.md) で初期化した案件で実行する。どちらも案件の仕様を Git 管理し、`/.agent/.local/` の進捗や成果物がコミットに含まれないことを検査する。
- [自動検査](../.github/workflows/plugin-checks.yml) は公開リポジトリの Windows と Ubuntu で実行する。時間のかかる試験は、別のジョブに分けて並行させる。画面の管理と受入条件は `screens`、調査台帳は `investigation`（Node.js 22 と 24 で 1 回ずつ）、新構成の試験は `native`（生成器とそれ以外に分ける）で流す。`native-next` では、次の Node.js（26 系）でも同じ配布物になることを確かめる。手動の CLI 試験では両ホストの実行ファイルとループバックの模擬応答を使う。実モデルの判断と第三者査読はローカルで別に確認する。操作権限や実サービスの操作は引き継がない。
