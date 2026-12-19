# プラグインの担当範囲とホストを切り替える手順

## 役割の確認

計画書第5節、基準版 `5c05d9a` の各 README、両マニフェスト、同梱された手順・コマンド・試験を照合した。カタログは [Claude Code](../../.claude-plugin/marketplace.json) と [Codex](../../.agents/plugins/marketplace.json) に分け、配布先は同じ `plugins/<名前>/` とする。共通スキルは双方が同じ `SKILL.md` と資料を使う。起動は Claude Code が `/プラグイン名:スキル名`、Codex が `$プラグイン名:スキル名`。互換インポートは使わない。

全13本の89スキルを両ホストで選択できる。必要なプラグインを個別に導入し、名前と引数は [コマンド57件の対応表](commands.md) で確認する。共通のスキルを直接呼べるため、相手のホストや互換インポートは不要。接続先の利用権限、ホストごとの承認、依存ソフトの有無で実行できる範囲は変わる。

| プラグイン | 共通スキル | 担当する業務 | 実行条件と境界 |
|---|---:|---|---|
| extension-toolkit | 12 | 拡張の作成、役割・コマンド・フックの設計、検査、登録、公開支援 | [配布物](../../plugins/extension-toolkit/references/authoring.md) が対象。案件の初期化や仕様同期は行わない。公開は別途許可が必要 |
| project-harness | 4 | 要件・仕様の整備、案件のコード差分の文書反映、鮮度通知、進捗管理 | 案件の文書が対象。プラグインの版や登録を変更しない |
| coding | 11 | 案件規約、設計・実装の進行と8言語の規約適用 | 必須の独立レビューを手配できない工程は保留する |
| maintenance | 3 | 作業整理、更新、設定の取得と反映 | 設定をホスト間で自動コピーしない。Codex の案件限定更新には案件別の既存プロファイルが必要。整理の共通処理は候補と保護理由の表示まで |
| convert-doc | 6 | HTML・PDF・PowerPoint の出力、PowerPoint 取り込み、デザイン追加 | 変換の外部送信には依頼ごとの許可が必要。PDF は Playwright と Chromium を使う |
| meeting-minutes | 6 | 文字起こし、構成、突合、Markdown・Word 出力 | 外部取得には対象のコネクタ、Word には python-docx が必要 |
| deep-test | 15 | 解析、設計、環境準備、テスト実行、結果検証、報告、再試験 | 実行の許可と環境を確認し、同じ実績 YAML と run を再開する |
| deep-code-review | 10 | 差分、観点別・PR レビュー、作業ツリー整理 | リモート操作には対象の権限、投稿・解決・削除には個別承認が必要 |
| connector | 9 | 7サービス18操作、事前確認、レンダリング確認 | 接続可能なサービス、対象、操作、権限を確認する。事前確認による実行許可の発行はない |
| credentials-manager | 3 | OS 保管手順、指定済み JSON の管理・照会、秘密値の入力注意 | 実操作は本人の非公開端末。旧ストアの自動選択、値や承認の共有はしない |
| design-bridge | 6 | 設計書・モックの作成、ローカル版管理、対象を指定した取得・送信、未反映通知 | [外部連携](../../plugins/design-bridge/references/connection.md)には実際に使える接続先と照合手段が必要。版保存だけでは送信済みにしない |
| session-usage | 2 | 現在または指定したセッションの使用量と匿名 CSV 集計 | ホスト固有の記録方式を区別し、履歴は統合しない |
| skill-router | 2 | 自動と手動の推薦、索引・キャッシュ・トグル管理 | Codex は Python 3.11 以上。標準の導入先で版を一意に特定できない場合は自動推薦を保留する |

## フックと担当の扱い

両マニフェストは [Codex のフック仕様](https://developers.openai.com/codex/hooks) にある暗黙探索を避けるためホスト別のファイルを指定する。Claude Code は `adapters/claude-code.json`、Codex は `adapters/codex.json` を使用する。Bash と jq が必要。Codex では `/hooks` で出所と内容を確認する。信頼付与や設定を引き継がない。通知なしを検査成功の根拠にしない。

| プラグイン | 各ホストの処理数 | 検査する契機 |
|---|---:|---|
| extension-toolkit | 3 | 編集時の担当案内、コミット前と停止時の版検査 |
| project-harness | 1 | 開始・再開時の案件仕様の鮮度 |
| credentials-manager | 3 | 開始時の注意、入力時と操作前の検査。Codex は設定ファイルを書かずセッションに案内 |
| design-bridge | 2 | 編集後の未反映記録と停止時の確認。Codex は複数ファイルを含むパッチを処理 |
| skill-router | 2 | 開始時の推薦索引と入力時の推薦 |

`agents/` の30件は担当の目的・禁止事項・期待する結果を定義した資料。登録された役割または利用できる委譲機能に同じ担当範囲を指定する。独立性の必須条件を一人での自己確認で代替しない。実際に使えるホスト機能と許可を先に確認する。

## 同じタスクを続ける

1. 対象の worktree で `.agent/project.md` と `.agent/references/` があれば、その仕事に必要な規約を読む。`.agent/.local/` 全体の Git 除外と未追跡を確認する。
2. [進捗の共通規約](README.md)に沿い、同じ `.agent/.local/work/<ID>/progress.md` と成果物を使う。再開時に新規採番しない。送る側が目的、完了・未完了、制約、成果物への相対リンク、次の作業を記録し、受ける側が対象ブランチ、基準コミット、リンク先を照合する。更新直前に排他中のハッシュを再確認し、競合時は下書きを残す。
3. [進捗操作](../../plugins/project-harness/references/project.md)の `work.mjs` は初回コミットのある Git 案件で単体利用できる。他のプラグインが作った進捗を再開する際に、案件の文書体系を新設する必要はない。別の worktree、端末へは許可した進捗と成果物だけを明示して渡す。
4. `.agent/references/.sync-state.json` は案件のコードと仕様書の照合基準。作業の完了やプラグインの版上げで更新しない。toolkit の旧 `init-project` は廃止した。過去に生成した資料はそのまま残し、基準が欠ける案件は監査まで停止する。

## 実測と再現

[業務処理の比較試験](../../tests/business/README.md) では、実際の CLI のツールから起動した結果と導入先から直接実行した結果を区別する。引き継ぎ時は `equivalence.json` の対象、版、未計測一覧と各行の比較範囲を確認する。

Windows 26H2 ビルド 26300、WSL Ubuntu 26.04 LTS。Codex CLI 0.163.0、Claude Code 2.1.346、Node.js 24.16.0、Python 3.12.13。Windows では PowerShell 7.7.0、Git 2.41.0.windows.2 を使用した。

- `tests/continuity/portability.mjs` は13本の全スキル、コマンドの対応先、担当資料の件数とフックのイベント構成を検査する。`tests/extra/catalog.mjs` は隔離した Codex CLI で同時導入し、89件の有効スキルと11件のフック、導入先に展開したパス、未信頼状態を確認する。
- `tests/parity/dispatch.mjs claude` と `tests/parity/dispatch.mjs codex` は Windows で各89件の導入後の本文一致と個別展開を確認した。現行の展開試験は導入時依存がないことを確認した上で、コマンドとフックだけを外した一時コピーを使用する。導入先のマニフェストの検査は [業務比較](../../tests/business/README.md) で別に行う。展開試験では通信をループバックの模擬 API で止めた。実モデルの業務判断を採点する試験ではない。
- `tests/parity/hooks.mjs` と `router.mjs` はホスト別の入力例を実スクリプトに渡し、設計変更の双方向の検出、認証値を含めない通知、編集時の案内、同じ推薦結果を確認した。`operations.mjs` と `quality.mjs --integration` は合成した履歴、設定、ストア、PR 作業ツリーを使用した。WSL の Windows マウントでは所有者限定の権限を確認できずストア参照を拒否した。Ubuntu のネイティブ領域で正常系も検証した。
- `tests/parity/documents.mjs` は Windows で CSS・テーマ検査、日本語 Markdown の PowerPoint 往復、議事録 Word 出力を確認した。第2引数に Chromium 実行ファイルを指定して PDF の生成と上書き拒否も確認した。
- `tests/continuity/flow.mjs <venv の Python> --hosts` は相手側のマニフェストを除いた隔離環境で導入し、実際の配布先のスクリプトを使う。各ホスト単独の開始・変換・進捗更新に続き、別ホストが同じ成果物を検収し、元のホストが完了を確認した。toolkit を必要としない。日本語・表・画像の HTML は LF で統一し、SHA-256 は `65b5909d8ac54e89748d379e7d1bfe3ec60236189ef1e05c62a766f787a3587e`。
- `tests/wave0/hosts.mjs` の識別用サンプルでは、既定のフックを両者が探索し、明示併用時に Claude Code では両方、Codex では明示側だけを検出した。ルートの `plugin.json` は Codex の選択を変えるため同梱しない。`tests/native/release.mjs` では Windows の Claude 版 convert-doc を 5.0.0 → 5.2.1 → 5.0.0 と切り替え、Codex 版の独立を確認した。
- [CI 設定](../../.github/workflows/plugin-checks.yml)は通常の試験と手動の CLI 試験を分けた。GitHub Actions 上の実行、信頼付与後に Codex が自動で起動する処理、デスクトップ、実モデル・実サービスへの接続、実認証、実案件の移行と外部公開は未検証。外部操作や担当者の判断を含む全業務の結果一致は未確認。未実施の工程を進捗に残す。
